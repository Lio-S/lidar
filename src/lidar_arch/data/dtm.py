"""Génération du MNT de référence 0.5 m depuis la classification sol IGN.

Chaîne par dalle (1 km²) :

1. Lecture des points sol (classes 2 + 65) de la dalle **et** d'un tampon de 20 m pris sur
   les dalles voisines (lecture spatiale COPC) → pas d'artefact aux raccords.
2. Décimation : moyenne des points par cellule de 0.5 m (mémoire de la triangulation ÷ ~3).
3. Interpolation TIN linéaire (triangulation de Delaunay) aux centres des pixels.
4. Masque nodata des triangles dont une arête dépasse 20 m (plans d'eau, points isolés).
5. Écriture GeoTIFF Lambert 93, puis mosaïque virtuelle `.vrt` de toutes les dalles.

Usage : ``python -m lidar_arch.data.dtm [--tile 0860_6265 ...] [--overwrite]``

Choix justifiés dans `meta/DECISIONS.md` (2026-11 — MNT de référence : TIN linéaire).
"""

import argparse
import re
import time
import xml.etree.ElementTree as ET
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import numpy.typing as npt
import rasterio
from laspy import Bounds, CopcReader
from rasterio.crs import CRS
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from scipy.spatial import Delaunay
from tqdm import tqdm

from lidar_arch.constants import (
    CRS_EPSG,
    DECIMATION_CELL_M,
    DTM_DIR,
    DTM_NODATA,
    DTM_OVERVIEW_FACTORS,
    DTM_RESOLUTION_M,
    DTM_VRT_NAME,
    GROUND_CLASSES,
    KM_TO_M,
    MAX_TIN_EDGE_M,
    RAW_LIDAR_DIR,
    TILE_BUFFER_M,
    TILE_GLOB,
    TILE_SIZE_M,
)
from lidar_arch.logging_config import configure_logging, get_logger

# Nom explicite : lancé via `python -m`, __name__ vaudrait "__main__" (logs non filtrables)
logger = get_logger("lidar_arch.data.dtm")

FloatArray = npt.NDArray[np.float64]

_TILE_NAME_RE = re.compile(r"LHD_FXX_(?P<x>\d{4})_(?P<y>\d{4})_")
_MIN_TIN_POINTS = 3  # une triangulation nécessite au moins 3 points
# Type numpy (rasterio) → nom de type GDAL dans le .vrt
_GDAL_DTYPES = {"float32": "Float32", "uint8": "Byte"}


@dataclass(frozen=True)
class TileBounds:
    """Emprise rectangulaire en Lambert 93 (mètres)."""

    xmin: float
    ymin: float
    xmax: float
    ymax: float

    def buffered(self, distance: float) -> "TileBounds":
        """Renvoie l'emprise agrandie de ``distance`` mètres de chaque côté.

        Parameters
        ----------
        distance : float
            Marge ajoutée de chaque côté (m).

        Returns
        -------
        TileBounds
            Nouvelle emprise.
        """
        return TileBounds(
            self.xmin - distance, self.ymin - distance, self.xmax + distance, self.ymax + distance
        )

    def intersects(self, other: "TileBounds") -> bool:
        """Dit si les deux emprises se chevauchent (bords exclus : deux dalles voisines, non).

        Parameters
        ----------
        other : TileBounds
            Autre emprise.

        Returns
        -------
        bool
            ``True`` si les intérieurs se recoupent.
        """
        return (
            self.xmin < other.xmax
            and other.xmin < self.xmax
            and self.ymin < other.ymax
            and other.ymin < self.ymax
        )

    def contains(self, x: FloatArray, y: FloatArray) -> npt.NDArray[np.bool_]:
        """Marque les points (x, y) situés dans l'emprise (bords inclus).

        Parameters
        ----------
        x, y : FloatArray
            Coordonnées Lambert 93 des points, de même forme.

        Returns
        -------
        npt.NDArray[np.bool_]
            Masque de même forme que ``x``.
        """
        return (x >= self.xmin) & (x <= self.xmax) & (y >= self.ymin) & (y <= self.ymax)


def tile_id(path: Path) -> str:
    """Extrait l'identifiant ``XXXX_YYYY`` d'une dalle IGN de son nom de fichier.

    ``XXXX`` et ``YYYY`` : coin nord-ouest de la dalle, en kilomètres Lambert 93.

    Parameters
    ----------
    path : Path
        Fichier de dalle IGN (``LHD_FXX_XXXX_YYYY_….copc.laz``).

    Returns
    -------
    str
        ``XXXX_YYYY``.

    Raises
    ------
    ValueError
        Si le nom ne suit pas la convention IGN LiDAR HD.
    """
    match = _TILE_NAME_RE.search(path.name)
    if match is None:
        raise ValueError(f"Nom de dalle IGN non reconnu : {path.name}")
    return f"{match['x']}_{match['y']}"


def tile_bounds_from_name(path: Path) -> TileBounds:
    """Déduit l'emprise d'une dalle de son nom (coin nord-ouest en km).

    Parameters
    ----------
    path : Path
        Fichier de dalle IGN.

    Returns
    -------
    TileBounds
        Carré de ``TILE_SIZE_M`` mètres de côté, en Lambert 93.

    Examples
    --------
    >>> tile_bounds_from_name(Path("LHD_FXX_0860_6265_PTS_C_LAMB93_IGN69.copc.laz"))
    TileBounds(xmin=860000.0, ymin=6264000.0, xmax=861000.0, ymax=6265000.0)
    """
    x_km, y_km = (int(v) for v in tile_id(path).split("_"))
    # Le nom donne le coin nord-ouest : la dalle s'étend vers l'est et vers le sud
    xmin, ymax = x_km * KM_TO_M, y_km * KM_TO_M
    return TileBounds(xmin, ymax - TILE_SIZE_M, xmin + TILE_SIZE_M, ymax)


def read_tile_points(path: Path, bounds: TileBounds) -> FloatArray:
    """Lit les points (x, y, z, classe) d'une dalle COPC situés dans ``bounds``.

    COPC : fichier LAZ rangé en octree (cubes emboîtés), qui permet de ne lire qu'une zone. La
    requête renvoie des cubes entiers, qui débordent de la zone : un filtrage exact suit.

    Parameters
    ----------
    path : Path
        Dalle COPC.
    bounds : TileBounds
        Zone lue, en Lambert 93.

    Returns
    -------
    FloatArray
        Tableau (n, 4) : x, y, z, code de classification (en flottant).
    """
    query = Bounds(
        mins=np.array([bounds.xmin, bounds.ymin]), maxs=np.array([bounds.xmax, bounds.ymax])
    )
    with CopcReader.open(path) as reader:
        points = reader.query(query)
    # Un seul tableau : la classe y est stockée en flottant
    xyzc = np.column_stack(
        [
            np.asarray(points.x, dtype=np.float64),
            np.asarray(points.y, dtype=np.float64),
            np.asarray(points.z, dtype=np.float64),
            np.asarray(points.classification, dtype=np.float64),
        ]
    )
    return xyzc[bounds.contains(xyzc[:, 0], xyzc[:, 1])]  # filtrage exact


def read_class_points(
    tiles: Mapping[Path, TileBounds], bounds: TileBounds, classes: Sequence[int]
) -> FloatArray:
    """Lit les points (x, y, z) des ``classes`` voulues dans les dalles qui recoupent ``bounds``.

    Parameters
    ----------
    tiles : Mapping[Path, TileBounds]
        Dalles disponibles et leur emprise.
    bounds : TileBounds
        Zone lue, en Lambert 93.
    classes : Sequence[int]
        Codes de classification gardés.

    Returns
    -------
    FloatArray
        Tableau (n, 3) : x, y, z.
    """
    # Seules les dalles qui recoupent la zone sont ouvertes
    chunks = [
        read_tile_points(path, bounds)
        for path, tile_bounds in tiles.items()
        if tile_bounds.intersects(bounds)
    ]
    if not chunks:
        return np.empty((0, 3))
    xyzc = np.concatenate(chunks)
    # Garde les classes voulues, puis retire la colonne de classe
    return xyzc[np.isin(xyzc[:, 3], classes), :3]


def read_ground_points(tiles: Mapping[Path, TileBounds], bounds: TileBounds) -> FloatArray:
    """Lit les points sol (classes 2 et 65) des dalles qui recoupent ``bounds``.

    Parameters
    ----------
    tiles : Mapping[Path, TileBounds]
        Dalles disponibles et leur emprise.
    bounds : TileBounds
        Zone lue, en Lambert 93.

    Returns
    -------
    FloatArray
        Tableau (n, 3) : x, y, z.
    """
    return read_class_points(tiles, bounds, GROUND_CLASSES)


def decimate_points(points: FloatArray, cell_size: float) -> FloatArray:
    """Remplace les points de chaque cellule carrée par un seul : leur barycentre (x, y, z moyens).

    Moins de points à trianguler : la mémoire de la triangulation est divisée par 3 environ.

    Parameters
    ----------
    points : FloatArray
        Tableau (n, 3) : x, y, z.
    cell_size : float
        Côté des cellules (m).

    Returns
    -------
    FloatArray
        Tableau (m, 3), un barycentre par cellule occupée.
    """
    if len(points) == 0:
        return points
    # Cellule (i, j) de chaque point, indices ramenés à partir de 0
    ij = np.floor(points[:, :2] / cell_size).astype(np.int64)
    ij -= ij.min(axis=0)
    # Un numéro par cellule : i × (nombre de valeurs de j) + j
    keys = ij[:, 0] * (ij[:, 1].max() + 1) + ij[:, 1]
    # `inverse` : rang de la cellule de chaque point ; `counts` : nombre de points par cellule
    _, inverse, counts = np.unique(keys, return_inverse=True, return_counts=True)
    # Somme de x, de y et de z par cellule, divisée par son nombre de points : la moyenne
    sums = np.column_stack([np.bincount(inverse, weights=points[:, k]) for k in range(3)])
    result: FloatArray = sums / counts[:, np.newaxis]
    return result


def pixel_centers(bounds: TileBounds, resolution: float) -> tuple[FloatArray, FloatArray]:
    """Calcule les centres de pixels : x par colonne (ouest → est), y par ligne (nord → sud).

    Parameters
    ----------
    bounds : TileBounds
        Emprise de la grille.
    resolution : float
        Taille des pixels (m).

    Returns
    -------
    tuple[FloatArray, FloatArray]
        ``xs`` (une valeur par colonne) et ``ys`` (une valeur par ligne).
    """
    n_cols = round((bounds.xmax - bounds.xmin) / resolution)
    n_rows = round((bounds.ymax - bounds.ymin) / resolution)
    # + 0,5 : centre du pixel, pas son coin
    xs = bounds.xmin + (np.arange(n_cols, dtype=np.float64) + 0.5) * resolution
    ys = bounds.ymax - (np.arange(n_rows, dtype=np.float64) + 0.5) * resolution
    return xs, ys


def interpolate_tin(
    points: FloatArray, xs: FloatArray, ys: FloatArray, max_edge: float
) -> npt.NDArray[np.float32]:
    """Interpole l'altitude aux centres de pixels par des triangles (TIN linéaire).

    Les points sont reliés en triangles (triangulation de Delaunay) ; l'altitude d'un pixel est
    lue sur le plan du triangle qui le contient.

    Les pixels hors de l'enveloppe convexe des points, ou situés dans un triangle dont
    une arête dépasse ``max_edge``, valent NaN : un point isolé (retour parasite sur
    l'eau) n'est relié que par de longs triangles et disparaît, sans créer de plage plate.

    Parameters
    ----------
    points : FloatArray
        Points sol (n, 3) : x, y, z.
    xs, ys : FloatArray
        Centres des pixels, par colonne et par ligne (``pixel_centers``).
    max_edge : float
        Longueur maximale d'une arête de triangle (m).

    Returns
    -------
    numpy.ndarray
        Grille float32 de forme ``(len(ys), len(xs))``.
    """
    shape = (len(ys), len(xs))
    # Moins de 3 points : aucun triangle, toute la grille en nodata
    if len(points) < _MIN_TIN_POINTS:
        return np.full(shape, np.nan, dtype=np.float32)
    # Coordonnées recentrées : Lambert 93 (~10⁶ m) dégrade la précision de Qhull
    origin = points[:, :2].min(axis=0)
    xy = points[:, :2] - origin
    grid_x, grid_y = np.meshgrid(xs - origin[0], ys - origin[1])
    query = np.column_stack([grid_x.ravel(), grid_y.ravel()])

    tri = Delaunay(xy)
    # Plus grande arête de chaque triangle (chaque sommet moins le précédent : les 3 arêtes)
    corners = xy[tri.simplices]  # (triangles, 3 sommets, 2)
    longest_edge = np.linalg.norm(corners - np.roll(corners, 1, axis=1), axis=2).max(axis=1)

    # Triangle qui contient chaque pixel ; -1 hors de l'enveloppe convexe des points
    simplex = tri.find_simplex(query)
    inside = simplex >= 0
    # Pixel dans un triangle trop grand : écarté (nodata)
    inside[inside] = longest_edge[simplex[inside]] <= max_edge
    kept = simplex[inside]

    # Coordonnées barycentriques (transformation affine précalculée par scipy)
    transform = tri.transform[kept]
    bary2 = np.einsum("nij,nj->ni", transform[:, :2], query[inside] - transform[:, 2])
    bary = np.column_stack([bary2, 1.0 - bary2.sum(axis=1)])

    # Altitude : moyenne des z des trois sommets, pondérée par les coordonnées barycentriques
    z = np.full(len(query), np.nan)
    z[inside] = (points[tri.simplices[kept], 2] * bary).sum(axis=1)
    return z.astype(np.float32).reshape(shape)


def write_geotiff(
    dtm: npt.NDArray[np.float32], bounds: TileBounds, resolution: float, path: Path
) -> None:
    """Écrit le MNT en GeoTIFF Lambert 93 compressé (NaN → nodata) avec aperçus internes.

    Les aperçus (÷2 … ÷16, moyenne hors nodata) évitent à QGIS de lire la pleine
    résolution de toutes les dalles en vue d'ensemble ; le .vrt les utilise automatiquement.

    Parameters
    ----------
    dtm : npt.NDArray[np.float32]
        Grille d'altitudes, NaN pour nodata.
    bounds : TileBounds
        Emprise de la grille.
    resolution : float
        Taille des pixels (m).
    path : Path
        Fichier écrit ; ses dossiers sont créés si besoin.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    profile = {
        "driver": "GTiff",
        "height": dtm.shape[0],
        "width": dtm.shape[1],
        "count": 1,
        "dtype": "float32",
        "crs": CRS.from_epsg(CRS_EPSG),
        "transform": from_origin(bounds.xmin, bounds.ymax, resolution, resolution),
        "nodata": DTM_NODATA,
        "compress": "deflate",
        "predictor": 3,  # prédicteur flottant : meilleure compression des altitudes
        "tiled": True,
    }
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(np.where(np.isnan(dtm), DTM_NODATA, dtm).astype(np.float32), 1)
        # Un aperçu plus petit que 1 pixel est refusé par GDAL (petits rasters)
        factors = [f for f in DTM_OVERVIEW_FACTORS if f <= min(dtm.shape)]
        if factors:
            dst.build_overviews(factors, Resampling.average)


def build_vrt(tif_paths: Sequence[Path], vrt_path: Path) -> None:
    """Écrit une mosaïque virtuelle GDAL (.vrt) de GeoTIFF jointifs, de même résolution et type.

    Le .vrt ne contient que des références (chemins relatifs) : ouvrable dans QGIS
    comme un raster unique, sans dupliquer les données.

    Parameters
    ----------
    tif_paths : Sequence[Path]
        GeoTIFF de la mosaïque.
    vrt_path : Path
        Fichier ``.vrt`` écrit.
    """
    # Emprise, taille et résolution de chaque GeoTIFF ; type et nodata, les mêmes pour tous
    metas = []
    for path in tif_paths:
        with rasterio.open(path) as src:
            metas.append((path, src.bounds, src.width, src.height, src.res[0]))
            dtype, nodata = src.dtypes[0], src.nodata
    # Emprise de la mosaïque : réunion des emprises ; taille en pixels
    resolution = metas[0][4]
    xmin = min(m[1].left for m in metas)
    ymax = max(m[1].top for m in metas)
    width = round((max(m[1].right for m in metas) - xmin) / resolution)
    height = round((ymax - min(m[1].bottom for m in metas)) / resolution)

    # Description XML lue par GDAL : projection, puis coin nord-ouest et taille du pixel
    # (hauteur négative : y décroît d'une ligne à la suivante)
    root = ET.Element("VRTDataset", rasterXSize=str(width), rasterYSize=str(height))
    ET.SubElement(root, "SRS").text = CRS.from_epsg(CRS_EPSG).to_wkt()
    ET.SubElement(root, "GeoTransform").text = f"{xmin}, {resolution}, 0, {ymax}, 0, {-resolution}"
    band = ET.SubElement(root, "VRTRasterBand", dataType=_GDAL_DTYPES[dtype], band="1")
    if nodata is not None:
        ET.SubElement(band, "NoDataValue").text = str(nodata)
    # Chaque GeoTIFF placé dans la mosaïque : tout le fichier (SrcRect) → sa place (DstRect)
    for path, bounds, src_width, src_height, _ in metas:
        source = ET.SubElement(band, "SimpleSource")
        ET.SubElement(source, "SourceFilename", relativeToVRT="1").text = path.name
        ET.SubElement(source, "SourceBand").text = "1"
        x_size, y_size = str(src_width), str(src_height)
        ET.SubElement(source, "SrcRect", xOff="0", yOff="0", xSize=x_size, ySize=y_size)
        x_off = str(round((bounds.left - xmin) / resolution))
        y_off = str(round((ymax - bounds.top) / resolution))
        ET.SubElement(source, "DstRect", xOff=x_off, yOff=y_off, xSize=x_size, ySize=y_size)

    vrt_path.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(root).write(vrt_path, encoding="utf-8")


def tile_dtm_path(out_dir: Path, code: str) -> Path:
    """Renvoie le chemin du GeoTIFF MNT d'une dalle (``code`` = ``XXXX_YYYY``).

    Parameters
    ----------
    out_dir : Path
        Dossier des MNT.
    code : str
        Code de la dalle.

    Returns
    -------
    Path
        ``<out_dir>/mnt_<code>.tif``.
    """
    return out_dir / f"mnt_{code}.tif"


def generate_tile_dtm(
    tile_path: Path, tiles: Mapping[Path, TileBounds], out_dir: Path, overwrite: bool = False
) -> Path:
    """Génère le MNT 0.5 m d'une dalle et renvoie le chemin du GeoTIFF.

    Parameters
    ----------
    tile_path : Path
        Dalle à traiter.
    tiles : Mapping[Path, TileBounds]
        Toutes les dalles disponibles et leur emprise (sources du tampon).
    out_dir : Path
        Dossier de sortie.
    overwrite : bool
        Si faux, une dalle déjà générée est conservée (reprise après interruption).

    Returns
    -------
    Path
        GeoTIFF du MNT de la dalle.
    """
    out_path = tile_dtm_path(out_dir, tile_id(tile_path))
    if out_path.exists() and not overwrite:
        logger.info("MNT déjà présent, ignoré : %s", out_path.name)
        return out_path

    start = time.perf_counter()
    bounds = tiles[tile_path]
    # Étapes 1 à 5 de la chaîne (docstring du module) ; le tampon est lu dans les voisines
    ground = read_ground_points(tiles, bounds.buffered(TILE_BUFFER_M))
    decimated = decimate_points(ground, DECIMATION_CELL_M)
    xs, ys = pixel_centers(bounds, DTM_RESOLUTION_M)
    dtm = interpolate_tin(decimated, xs, ys, MAX_TIN_EDGE_M)
    write_geotiff(dtm, bounds, DTM_RESOLUTION_M, out_path)

    logger.info(
        "MNT %s : %d points sol → %d après décimation, %.1f %% nodata, %.0f s",
        out_path.name,
        len(ground),
        len(decimated),
        100 * np.isnan(dtm).mean(),
        time.perf_counter() - start,
    )
    return out_path


def select_tiles(
    raw_dir: Path, tile_ids: Sequence[str] | None = None
) -> tuple[dict[Path, TileBounds], list[Path]]:
    """Liste les dalles de ``raw_dir`` avec leur emprise et choisit celles à traiter.

    Toutes les dalles sont rendues, même celles qu'on ne traite pas : elles fournissent les
    points du tampon de leurs voisines.

    Parameters
    ----------
    raw_dir : Path
        Dossier des dalles COPC.
    tile_ids : Sequence[str] | None
        Dalles à traiter (ex. ``["0860_6265"]``) ; toutes si ``None``.

    Returns
    -------
    tuple[dict[Path, TileBounds], list[Path]]
        ``{chemin: emprise}`` de toutes les dalles (sources des tampons) et la liste
        des chemins à traiter.

    Raises
    ------
    FileNotFoundError
        Si aucune dalle n'est trouvée (penser à ``dvc pull``).
    ValueError
        Si un identifiant de ``tile_ids`` ne correspond à aucune dalle.
    """
    all_paths = sorted(raw_dir.glob(TILE_GLOB))
    if not all_paths:
        raise FileNotFoundError(f"Aucune dalle {TILE_GLOB} dans {raw_dir} (dvc pull ?)")
    tiles = {path: tile_bounds_from_name(path) for path in all_paths}
    if tile_ids is None:
        return tiles, all_paths

    # Dalles demandées, retrouvées par leur identifiant XXXX_YYYY
    by_id = {tile_id(path): path for path in all_paths}
    unknown = sorted(set(tile_ids) - by_id.keys())
    if unknown:
        raise ValueError(f"Dalles inconnues dans {raw_dir} : {', '.join(unknown)}")
    return tiles, [by_id[tid] for tid in tile_ids]


def generate_dtm(
    raw_dir: Path,
    out_dir: Path,
    overwrite: bool = False,
    tile_ids: Sequence[str] | None = None,
) -> Path:
    """Génère le MNT des dalles demandées (toutes par défaut), puis la mosaïque .vrt.

    Parameters
    ----------
    raw_dir : Path
        Dossier des dalles COPC.
    out_dir : Path
        Dossier de sortie.
    overwrite : bool
        Régénère les dalles déjà présentes.
    tile_ids : Sequence[str] | None
        Dalles à traiter (ex. ``["0860_6265"]``) ; toutes si ``None``. Les voisines
        restent lues pour le tampon.

    Returns
    -------
    pathlib.Path
        Chemin de la mosaïque virtuelle (toutes les dalles présentes dans ``out_dir``).

    Raises
    ------
    FileNotFoundError
        Si aucune dalle n'est trouvée (penser à ``dvc pull``).
    ValueError
        Si un identifiant de ``tile_ids`` ne correspond à aucune dalle.
    """
    tiles, selected = select_tiles(raw_dir, tile_ids)

    for path in tqdm(selected, "MNT"):
        generate_tile_dtm(path, tiles, out_dir, overwrite)

    # La mosaïque reprend tous les MNT du dossier, pas seulement ceux générés ici
    tif_paths = sorted(out_dir.glob("mnt_*.tif"))
    vrt_path = out_dir / DTM_VRT_NAME
    build_vrt(tif_paths, vrt_path)
    logger.info("Mosaïque : %s (%d dalles)", vrt_path, len(tif_paths))
    return vrt_path


def main(argv: Sequence[str] | None = None) -> None:
    """Point d'entrée CLI : génère le MNT des dalles demandées et la mosaïque.

    Parameters
    ----------
    argv : Sequence[str] | None
        Arguments de la ligne de commande ; ``None`` pour ``sys.argv``.
    """
    parser = argparse.ArgumentParser(description="MNT de référence 0.5 m (TIN, sol IGN)")
    parser.add_argument("--raw-dir", type=Path, default=RAW_LIDAR_DIR)
    parser.add_argument("--out-dir", type=Path, default=DTM_DIR)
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
    generate_dtm(args.raw_dir, args.out_dir, args.overwrite, args.tile_ids)


if __name__ == "__main__":
    main()
