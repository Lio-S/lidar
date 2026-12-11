"""Voies à ornières de Saint-Blaise : tracé relevé au creux du relief LiDAR à 0,25 m.

Produit la géométrie de `SB-VOIES-ORNIERES` (`sites_manuels.csv`) :

1. relief à 0,25 m (TIN des points sol) autour des voies, deux fois plus fin que le MNT de référence ;
2. points de passage lus à l'œil sur le relief local, ramenés au plus creux à ± 1,5 m ;
3. milieu de la voie est, illisible sur le relief : points lus sur la BD ORTHO (IGN).

Existence et direction des voies : Bessac 1980, Fig. 2 (CC BY-NC-SA 3.0). Propre à Saint-Blaise : les
points de passage sont à lire de nouveau pour un autre site.

Usage :
    uv run python explore/07_voies_ornieres.py > explore/reports/voies_ornieres.txt
"""

import numpy as np
import numpy.typing as npt
import pandas as pd
import shapely
from scipy.interpolate import LinearNDInterpolator
from scipy.ndimage import gaussian_filter, gaussian_filter1d, map_coordinates

from lidar_arch.constants import RAW_LIDAR_DIR, SITES_MANUELS
from lidar_arch.data.dtm import TileBounds, read_ground_points, tile_bounds_from_name

FloatArray = npt.NDArray[np.float64]

ORIGINE = np.array([860_000.0, 6_264_000.0])  # points ci-dessous : mètres depuis cette origine
X_MIN, Y_MIN, X_MAX, Y_MAX = 860_560, 6_264_170, 860_720, 6_264_560
PAS_M, MARGE_M, LISSAGE_PX = 0.25, 10.0, 1.2
RECHERCHE_M, ESPACEMENT_M = 1.5, 2.0
# fmt: off
VOIE_EST = [
    (589, 513), (592, 505), (597, 498.5), (602, 494), (606, 485), (609, 476), (611.5, 467),
    (616, 460.5), (622, 455), (625, 446), (628, 436), (631, 426), (634, 417), (638, 408),
    (641.5, 400), (645, 391), (648.5, 381), (650, 370), (650.5, 360), (649, 348), (647.5, 336),
    (648, 322), (646.5, 311), (644.5, 301), (642, 290), (640.5, 281), (639, 270), (638, 260),
    (637, 246), (636.5, 238),
]
VOIE_OUEST = [(619.5, 262), (620, 252), (622.5, 243), (624, 232), (625, 220), (626.5, 208)]
MILIEU_EST = [  # lu sur la BD ORTHO, du nord au sud
    (637, 410), (639.5, 404), (641, 401), (645, 396), (646.5, 391), (648, 385), (649, 378),
    (649.5, 373), (651, 368), (651, 361), (650.5, 353), (650, 348), (649.5, 341), (647, 336),
    (646.5, 331), (648, 326), (648.7, 322), (648.3, 316), (647.5, 310), (645.5, 304),
]
# fmt: on
RACCORD_NORD, RACCORD_SUD = 411, 303  # ordonnées entre lesquelles la BD ORTHO remplace le relief


def relief_fin() -> FloatArray:
    """Relief lissé à 0,25 m, première ligne au nord."""
    dalles = {chemin: tile_bounds_from_name(chemin) for chemin in RAW_LIDAR_DIR.rglob("*.laz")}
    points = read_ground_points(dalles, TileBounds(X_MIN, Y_MIN, X_MAX, Y_MAX).buffered(MARGE_M))
    x, y = np.meshgrid(
        np.arange(X_MIN + PAS_M / 2, X_MAX, PAS_M), np.arange(Y_MAX - PAS_M / 2, Y_MIN, -PAS_M)
    )
    z = LinearNDInterpolator(points[:, :2], points[:, 2])(x, y)
    return gaussian_filter(np.where(np.isnan(z), np.nanmedian(z), z), LISSAGE_PX)


def altitude(relief: FloatArray, xy: FloatArray) -> FloatArray:
    """Altitude du relief à des coordonnées Lambert 93."""
    lignes, colonnes = (Y_MAX - xy[:, 1]) / PAS_M - 0.5, (xy[:, 0] - X_MIN) / PAS_M - 0.5
    return np.asarray(map_coordinates(relief, [lignes, colonnes], order=1))


def normales(xy: FloatArray) -> FloatArray:
    """Vecteurs unitaires perpendiculaires à la ligne."""
    tangentes = np.gradient(xy, axis=0)
    tangentes /= np.hypot(tangentes[:, 0], tangentes[:, 1])[:, None]
    return np.column_stack([-tangentes[:, 1], tangentes[:, 0]])


def echantillonner(ligne: shapely.LineString) -> FloatArray:
    """Points de la ligne tous les ``ESPACEMENT_M``."""
    return shapely.get_coordinates(
        shapely.line_interpolate_point(ligne, np.arange(0, ligne.length, ESPACEMENT_M))
    )


def ramener_au_creux(relief: FloatArray, passages: list[tuple[float, float]]) -> FloatArray:
    """Ligne passant au plus creux du sillon, à ± ``RECHERCHE_M`` des points de passage."""
    ligne = shapely.LineString(np.array(passages) + ORIGINE)
    decalages = np.arange(-RECHERCHE_M, RECHERCHE_M + 0.01, PAS_M)
    for _ in range(2):
        xy = echantillonner(ligne)
        cotes = normales(xy)
        profils = np.array([altitude(relief, xy + d * cotes) for d in decalages])
        ecart = gaussian_filter1d(decalages[profils.argmin(axis=0)], 1.5)
        ligne = shapely.LineString(xy + ecart[:, None] * cotes)
    return echantillonner(ligne).round(1)


def profondeur(relief: FloatArray, xy: FloatArray) -> FloatArray:
    """Profondeur du sillon sous le plus bas de ses deux bords, cherchés à 1,5 – 3 m."""
    cotes = normales(xy)
    bords = [
        np.max([altitude(relief, xy + sens * d * cotes) for d in (1.5, 2, 2.5, 3)], axis=0)
        for sens in (1, -1)
    ]
    return np.asarray(np.minimum(*bords) - altitude(relief, xy))


def arrondir(xy: FloatArray) -> shapely.LineString:
    """Ligne simplifiée à 0,4 m, coordonnées au décimètre."""
    return shapely.set_precision(shapely.LineString(xy).simplify(0.4), 0.1)


relief = relief_fin()
est, ouest = (ramener_au_creux(relief, voie) for voie in (VOIE_EST, VOIE_OUEST))
nord = est[est[:, 1] > ORIGINE[1] + RACCORD_NORD]
sud = est[est[:, 1] < ORIGINE[1] + RACCORD_SUD]
milieu = np.array(MILIEU_EST) + ORIGINE
voies = shapely.MultiLineString([arrondir(np.vstack([nord, milieu, sud])), arrondir(ouest)])

for nom, troncon in (("est, nord", nord), ("est, sud", sud), ("ouest", ouest)):
    print(f"Voie {nom} : sillon de {100 * np.median(profondeur(relief, troncon)):.0f} cm (médiane)")
print(f"Milieu de la voie est, sur la BD ORTHO : {shapely.LineString(milieu).length:.0f} m")
print("Longueurs :", " et ".join(f"{voie.length:.0f} m" for voie in voies.geoms))

versionnee = shapely.from_wkt(
    pd.read_csv(SITES_MANUELS).set_index("id").loc["SB-VOIES-ORNIERES", "geometrie_wkt"]
)
print(f"Écart avec sites_manuels.csv : {voies.hausdorff_distance(versionnee):.2f} m")
print(shapely.to_wkt(voies, rounding_precision=1))
