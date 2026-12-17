"""Masque d'exclusion : bâti moderne + tampon et terrains de sport, sur la grille du MNT.

Chaîne par dalle (1 km²) :

1. Lecture des points classe 6 (bâtiment IGN) de la dalle **et** d'une marge prise sur
   les dalles voisines (tampon + fermeture) → masque continu aux raccords.
2. Rastérisation à 0.5 m : pixel occupé si au moins un point bâtiment.
3. Fermeture morphologique (1 m) : relie les pixels de toit restés vides.
4. Suppression des emprises < 10 m² : points isolés mal classés.
5. Tampon de 2 m (bords de toit, pied des murs), puis découpe à l'emprise de la dalle.
6. Zones de ``masque_zones.csv`` : les sites protégés (oppidum, rempart…) sortent du masque,
   les terrains de sport y entrent.
7. Écriture GeoTIFF ``uint8`` (1 = exclu, 0 = conservé) et mosaïque ``.vrt``.

Le masque n'est **pas** appliqué au MNT : il sert à la construction du dataset
(Phase 3). Voir `meta/DECISIONS.md` (2026-11 — Zones urbaines).

Usage : ``python -m lidar_arch.data.building_mask [--tile 0860_6265 ...] [--overwrite]``
"""

import argparse
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import NamedTuple

import numpy as np
import numpy.typing as npt
import pandas as pd
import rasterio
import shapely
from rasterio.crs import CRS
from rasterio.enums import Resampling
from rasterio.features import geometry_mask
from rasterio.transform import from_origin
from scipy import ndimage
from tqdm import tqdm

from lidar_arch.constants import (
    BUILDING_BUFFER_M,
    BUILDING_CLASSES,
    BUILDING_CLOSING_M,
    BUILDING_MASK_DIR,
    BUILDING_MASK_VRT_NAME,
    CRS_EPSG,
    DTM_OVERVIEW_FACTORS,
    DTM_RESOLUTION_M,
    MASK_EXCLUDED,
    MASQUE_ZONES_CSV,
    MIN_BUILDING_AREA_M2,
    RAW_LIDAR_DIR,
)
from lidar_arch.data.dtm import (
    FloatArray,
    TileBounds,
    build_vrt,
    read_class_points,
    select_tiles,
    tile_id,
)
from lidar_arch.logging_config import configure_logging, get_logger

logger = get_logger("lidar_arch.data.building_mask")

BoolArray = npt.NDArray[np.bool_]


class Zones(NamedTuple):
    """Zones ajoutées au masque (Lambert 93)."""

    exclusion: shapely.Geometry
    protection: shapely.Geometry


def read_zones(path: Path) -> Zones:
    """Lit ``masque_zones.csv`` et fusionne les zones de chaque rôle en une seule géométrie.

    Rôle ``exclusion`` : zone ajoutée au masque (terrain de sport) ; rôle ``protection`` : zone
    retirée du masque (site connu qui doit rester visible).

    Parameters
    ----------
    path : Path
        Fichier ``masque_zones.csv`` (colonnes ``role`` et géométrie WKT).

    Returns
    -------
    Zones
        Union des zones de chaque rôle (géométrie vide si le rôle n'a aucune zone).

    Raises
    ------
    ValueError
        Si un rôle du fichier n'est ni ``exclusion`` ni ``protection``.
    """
    table = pd.read_csv(path)
    inconnus = set(table["role"]) - set(Zones._fields)
    if inconnus:
        raise ValueError(f"{path} : rôle inconnu {sorted(inconnus)}")
    geometries = shapely.from_wkt(table["geometrie_wkt"].to_numpy())
    # Une géométrie par rôle, dans l'ordre des champs de `Zones`
    return Zones(*(shapely.union_all(geometries[table["role"] == role]) for role in Zones._fields))


def building_mask_path(out_dir: Path, code: str) -> Path:
    """Renvoie le chemin du GeoTIFF masque d'une dalle (``code`` = ``XXXX_YYYY``).

    Parameters
    ----------
    out_dir : Path
        Dossier des masques.
    code : str
        Code de la dalle.

    Returns
    -------
    Path
        ``<out_dir>/masque_bati_<code>.tif``.
    """
    return out_dir / f"masque_bati_{code}.tif"


def rasterize_points(points: FloatArray, bounds: TileBounds, resolution: float) -> BoolArray:
    """Marque les pixels qui contiennent au moins un point (grille booléenne, nord en haut).

    Parameters
    ----------
    points : FloatArray
        Points (n, 2 ou plus) : x, y en premières colonnes.
    bounds : TileBounds
        Emprise de la grille, en Lambert 93.
    resolution : float
        Taille des pixels (m).

    Returns
    -------
    BoolArray
        Grille (lignes, colonnes) ; ``True`` : au moins un point dans le pixel.
    """
    n_cols = round((bounds.xmax - bounds.xmin) / resolution)
    n_rows = round((bounds.ymax - bounds.ymin) / resolution)
    grid = np.zeros((n_rows, n_cols), dtype=bool)
    # Pixel de chaque point : colonne comptée depuis le bord ouest, ligne depuis le bord nord
    cols = np.floor((points[:, 0] - bounds.xmin) / resolution).astype(np.int64)
    rows = np.floor((bounds.ymax - points[:, 1]) / resolution).astype(np.int64)
    # Les points hors de la grille sont ignorés
    inside = (cols >= 0) & (cols < n_cols) & (rows >= 0) & (rows < n_rows)
    grid[rows[inside], cols[inside]] = True
    return grid


def _disk(radius_px: int) -> BoolArray:
    """Construit un disque de rayon ``radius_px`` pixels, forme utilisée par la fermeture.

    Parameters
    ----------
    radius_px : int
        Rayon en pixels.

    Returns
    -------
    BoolArray
        Carré de côté ``2 × radius_px + 1``, ``True`` dans le disque.
    """
    offsets = np.arange(-radius_px, radius_px + 1)
    # Vrai pour chaque décalage (dx, dy) à moins de `radius_px` du centre
    return np.hypot(*np.meshgrid(offsets, offsets)) <= radius_px


def building_footprint(
    occupancy: BoolArray, resolution: float, closing_m: float, min_area_m2: float
) -> BoolArray:
    """Comble les trous des toits, puis retire les emprises trop petites pour être du bâti.

    La fermeture morphologique (dilatation puis érosion par un disque de ``closing_m``) relie les
    pixels de toit restés vides : à 0,5 m, les points ne tombent pas dans chaque pixel. Une emprise
    de moins de ``min_area_m2`` vient de points isolés mal classés (rocher, muret) : retirée.

    Parameters
    ----------
    occupancy : BoolArray
        Pixels qui contiennent au moins un point bâtiment (``rasterize_points``).
    resolution : float
        Taille des pixels (m).
    closing_m : float
        Rayon du disque de fermeture (m).
    min_area_m2 : float
        Surface minimale d'une emprise gardée (m²).

    Returns
    -------
    BoolArray
        Emprises du bâti, de même forme que ``occupancy``.
    """
    closed = ndimage.binary_closing(occupancy, structure=_disk(round(closing_m / resolution)))
    # Numérote les emprises (pixels voisins, diagonales comprises) et mesure leur surface
    labels, _ = ndimage.label(closed, structure=np.ones((3, 3), dtype=bool))
    areas_m2 = np.bincount(labels.ravel()) * resolution**2
    keep = areas_m2 >= min_area_m2
    keep[0] = False  # étiquette 0 = fond
    # Chaque pixel reçoit la décision prise pour son emprise
    return np.asarray(keep[labels], dtype=bool)


def buffer_mask(footprint: BoolArray, resolution: float, buffer_m: float) -> BoolArray:
    """Élargit l'emprise de ``buffer_m`` mètres dans toutes les directions (tampon).

    Le tampon est rond : un angle de bâtiment devient un arc de cercle dans le masque.

    Parameters
    ----------
    footprint : BoolArray
        Emprises du bâti.
    resolution : float
        Taille des pixels (m).
    buffer_m : float
        Largeur du tampon (m).

    Returns
    -------
    BoolArray
        Pixels à moins de ``buffer_m`` d'une emprise, emprises comprises.
    """
    # Sans bâti, la distance n'aurait aucun pixel de départ : masque vide
    if not footprint.any():
        return np.zeros_like(footprint)
    # Distance de chaque pixel au pixel d'emprise le plus proche, en mètres
    distance_m = ndimage.distance_transform_edt(~footprint, sampling=resolution)
    return np.asarray(distance_m <= buffer_m, dtype=bool)


def compute_building_mask(points: FloatArray, bounds: TileBounds, resolution: float) -> BoolArray:
    """Calcule le masque d'exclusion d'une dalle à partir de ses points bâtiment.

    ``points`` doit couvrir ``bounds`` élargi de la marge (tampon + fermeture) : la
    grille de calcul est élargie d'autant, puis découpée à ``bounds``. Un bâtiment de la dalle
    voisine déborde ainsi par son tampon, et le masque reste continu d'une dalle à l'autre.

    Parameters
    ----------
    points : FloatArray
        Points bâtiment (n, 3) de la dalle et de la marge.
    bounds : TileBounds
        Emprise de la grille, en Lambert 93.
    resolution : float
        Taille des pixels (m).

    Returns
    -------
    BoolArray
        Grille booléenne, nord en haut ; ``True`` : pixel exclu.
    """
    margin_px = round((BUILDING_BUFFER_M + BUILDING_CLOSING_M) / resolution)
    extended = bounds.buffered(margin_px * resolution)
    occupancy = rasterize_points(points, extended, resolution)
    footprint = building_footprint(occupancy, resolution, BUILDING_CLOSING_M, MIN_BUILDING_AREA_M2)
    mask = buffer_mask(footprint, resolution, BUILDING_BUFFER_M)
    # Retire la marge : retour à l'emprise de la dalle
    n_rows, n_cols = mask.shape[0] - 2 * margin_px, mask.shape[1] - 2 * margin_px
    return mask[margin_px : margin_px + n_rows, margin_px : margin_px + n_cols]


def apply_zones(mask: BoolArray, bounds: TileBounds, resolution: float, zones: Zones) -> BoolArray:
    """Retire du masque les sites protégés, puis y ajoute les zones à exclure.

    Un pixel à la fois dans une zone protégée et dans une zone à exclure est exclu.

    Parameters
    ----------
    mask : BoolArray
        Masque bâti de la dalle.
    bounds : TileBounds
        Emprise de la grille, en Lambert 93.
    resolution : float
        Taille des pixels (m).
    zones : Zones
        Zones à exclure et sites à protéger (``read_zones``).

    Returns
    -------
    BoolArray
        Grille booléenne, nord en haut ; ``True`` : pixel exclu.
    """
    # Position des pixels : coin nord-ouest de la dalle et taille du pixel
    transform = from_origin(bounds.xmin, bounds.ymax, resolution, resolution)

    def inside(zone: shapely.Geometry) -> BoolArray:
        """Marque les pixels dont le centre est dans la zone.

        Parameters
        ----------
        zone : shapely.Geometry
            Zone en Lambert 93.

        Returns
        -------
        BoolArray
            Grille de la forme du masque.
        """
        # Zone vide ou hors de la dalle : aucun pixel, sans passer par `geometry_mask`
        if not zone.intersects(shapely.box(bounds.xmin, bounds.ymin, bounds.xmax, bounds.ymax)):
            return np.zeros_like(mask)
        return np.asarray(geometry_mask([zone], mask.shape, transform, invert=True), dtype=bool)

    return (mask & ~inside(zones.protection)) | inside(zones.exclusion)


def write_mask(mask: BoolArray, bounds: TileBounds, resolution: float, path: Path) -> None:
    """Écrit le masque en GeoTIFF ``uint8`` Lambert 93 compressé, avec aperçus internes.

    Parameters
    ----------
    mask : BoolArray
        Masque à écrire (1 : exclu, 0 : gardé).
    bounds : TileBounds
        Emprise de la grille, en Lambert 93.
    resolution : float
        Taille des pixels (m).
    path : Path
        Fichier écrit ; ses dossiers sont créés si besoin.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    profile = {
        "driver": "GTiff",
        "height": mask.shape[0],
        "width": mask.shape[1],
        "count": 1,
        "dtype": "uint8",
        "crs": CRS.from_epsg(CRS_EPSG),
        "transform": from_origin(bounds.xmin, bounds.ymax, resolution, resolution),
        "compress": "deflate",
        "tiled": True,
    }
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(np.where(mask, MASK_EXCLUDED, 0).astype(np.uint8), 1)
        # Aperçus pour l'affichage à petite échelle (QGIS) ; pas plus grands que la grille
        factors = [f for f in DTM_OVERVIEW_FACTORS if f <= min(mask.shape)]
        if factors:
            dst.build_overviews(factors, Resampling.mode)  # valeur majoritaire : reste 0/1


def generate_tile_mask(
    tile_path: Path,
    tiles: Mapping[Path, TileBounds],
    out_dir: Path,
    zones: Zones,
    overwrite: bool = False,
) -> Path:
    """Génère le masque d'une dalle et renvoie le chemin du GeoTIFF.

    Un masque déjà écrit est gardé, sauf avec ``overwrite``. ``tiles`` donne l'emprise de toutes
    les dalles : les points de la marge sont lus dans les dalles voisines.

    Parameters
    ----------
    tile_path : Path
        Dalle à traiter.
    tiles : Mapping[Path, TileBounds]
        Toutes les dalles disponibles et leur emprise.
    out_dir : Path
        Dossier des masques.
    zones : Zones
        Zones à exclure et sites à protéger.
    overwrite : bool
        Régénère un masque déjà écrit.

    Returns
    -------
    Path
        GeoTIFF du masque de la dalle.
    """
    out_path = building_mask_path(out_dir, tile_id(tile_path))
    if out_path.exists() and not overwrite:
        logger.info("Masque déjà présent, ignoré : %s", out_path.name)
        return out_path

    start = time.perf_counter()
    bounds = tiles[tile_path]
    # Points bâtiment de la dalle et d'une marge prise sur ses voisines
    margin_m = BUILDING_BUFFER_M + BUILDING_CLOSING_M
    points = read_class_points(tiles, bounds.buffered(margin_m), BUILDING_CLASSES)
    mask = compute_building_mask(points, bounds, DTM_RESOLUTION_M)
    mask = apply_zones(mask, bounds, DTM_RESOLUTION_M, zones)
    write_mask(mask, bounds, DTM_RESOLUTION_M, out_path)

    logger.info(
        "Masque %s : %d points bâtiment, %.1f %% exclu, %.0f s",
        out_path.name,
        len(points),
        100 * mask.mean(),
        time.perf_counter() - start,
    )
    return out_path


def generate_building_mask(
    raw_dir: Path,
    out_dir: Path,
    overwrite: bool = False,
    tile_ids: Sequence[str] | None = None,
    zones_csv: Path = MASQUE_ZONES_CSV,
) -> Path:
    """Génère le masque des dalles demandées (toutes par défaut), puis la mosaïque .vrt.

    Parameters
    ----------
    raw_dir : Path
        Dossier des dalles LiDAR.
    out_dir : Path
        Dossier des masques.
    overwrite : bool
        Régénère les masques déjà écrits.
    tile_ids : Sequence[str] | None
        Codes des dalles à traiter ; ``None`` pour toutes.
    zones_csv : Path
        Fichier des zones (``masque_zones.csv``).

    Returns
    -------
    pathlib.Path
        Chemin de la mosaïque virtuelle (tous les masques présents dans ``out_dir``).
    """
    tiles, selected = select_tiles(raw_dir, tile_ids)
    zones = read_zones(zones_csv)
    for path in tqdm(selected, "Masque bâti"):
        generate_tile_mask(path, tiles, out_dir, zones, overwrite)

    # La mosaïque reprend tous les masques du dossier, pas seulement ceux générés ici
    tif_paths = sorted(out_dir.glob("masque_bati_*.tif"))
    vrt_path = out_dir / BUILDING_MASK_VRT_NAME
    build_vrt(tif_paths, vrt_path)
    logger.info("Mosaïque : %s (%d dalles)", vrt_path, len(tif_paths))
    return vrt_path


def main(argv: Sequence[str] | None = None) -> None:
    """Point d'entrée CLI : génère les masques des dalles demandées et la mosaïque.

    Parameters
    ----------
    argv : Sequence[str] | None
        Arguments de la ligne de commande ; ``None`` pour ``sys.argv``.
    """
    parser = argparse.ArgumentParser(description="Masque d'exclusion bâti (classe 6 + tampon)")
    parser.add_argument("--raw-dir", type=Path, default=RAW_LIDAR_DIR)
    parser.add_argument("--out-dir", type=Path, default=BUILDING_MASK_DIR)
    parser.add_argument("--overwrite", action="store_true", help="régénère les dalles existantes")
    parser.add_argument(
        "--tile",
        dest="tile_ids",
        action="append",
        metavar="XXXX_YYYY",
        help="dalle à traiter (répétable, ex. --tile 0860_6265) ; toutes par défaut",
    )
    args = parser.parse_args(argv)

    configure_logging()
    generate_building_mask(args.raw_dir, args.out_dir, args.overwrite, args.tile_ids)


if __name__ == "__main__":
    main()
