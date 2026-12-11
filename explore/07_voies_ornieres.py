"""Voies à ornières de Saint-Blaise : tracé relevé au creux du relief LiDAR à 0,25 m.

Produit la géométrie de `SB-VOIES-ORNIERES` (`sites_manuels.csv`) :

1. relief à 0,25 m (TIN des points sol), deux fois plus fin que le MNT de référence ;
2. relief local : on retire la moyenne à 2 m, ce qui efface la pente et garde les sillons étroits ;
3. points de passage lus à l'œil sur ce relief local, ramenés au plus creux à ± 1 m ;
4. vérification : un tronçon est « lisible » si son creux dépasse celui des lignes témoins, parallèles,
   à 5, 7 et 9 m de chaque côté ;
5. seuls 20 m de la voie est, où aucun sillon ne se lit, suivent la BD ORTHO (IGN).

Les deux ornières d'une même voie (écartement de 1,50 à 1,70 m selon H. Rolland, larges de 8 à 25 cm) ne
se séparent pas sur le LiDAR : le tracé est l'axe de la voie.

Propre à Saint-Blaise : les points de passage sont à lire de nouveau pour un autre site.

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
X_MIN, Y_MIN, X_MAX, Y_MAX = 860_460, 6_264_180, 860_720, 6_264_560
PAS_M, MARGE_M = 0.25, 10.0
LISSAGE_M, FOND_M = 0.4, 2.0  # écarts types : bruit des points effacé, forme générale retirée
RECHERCHE_M, ESPACEMENT_M = 1.0, 2.0
TEMOINS_M = (-9, -7, -5, 5, 7, 9)
# fmt: off
TRONCONS = {
    "est, nord": [
        (588.5, 513), (589.5, 507), (593, 501.5), (598, 498), (602, 495), (605, 487), (608, 478),
        (610, 470), (612, 465), (616, 460), (620.5, 456), (623, 450), (625, 443), (627, 436),
        (629.5, 428), (632, 419), (634, 412), (636, 406), (640, 400), (645.5, 393.5),
    ],
    "est, sud": [
        (651, 372), (651.5, 362), (651, 355), (649.5, 349), (648.5, 343), (648, 335), (648, 326),
        (648, 315), (646, 307), (643.5, 300), (642, 292), (640.5, 281), (638.5, 270), (637, 260),
        (637, 250), (637, 240), (636.5, 230), (635, 222), (633, 213),
    ],
    "branche est": [(633, 416.5), (636.5, 414), (640, 411), (645, 407), (650, 401), (654, 396)],
    "ouest": [(618.5, 264), (618, 256), (621.5, 246), (623.5, 235), (623.5, 222), (625.5, 212)],
    "porte principale": [(508, 497), (507.5, 487), (505.5, 475), (504.5, 465), (506, 455)],
}
JONCTION_EST = [(647, 388), (648.5, 382), (649.5, 377)]  # lu sur la BD ORTHO, du nord au sud
# fmt: on


def relief_local() -> FloatArray:
    """Relief à 0,25 m moins sa moyenne à ``FOND_M``, première ligne au nord (mètres)."""
    dalles = {chemin: tile_bounds_from_name(chemin) for chemin in RAW_LIDAR_DIR.rglob("*.laz")}
    points = read_ground_points(dalles, TileBounds(X_MIN, Y_MIN, X_MAX, Y_MAX).buffered(MARGE_M))
    x, y = np.meshgrid(
        np.arange(X_MIN + PAS_M / 2, X_MAX, PAS_M), np.arange(Y_MAX - PAS_M / 2, Y_MIN, -PAS_M)
    )
    z = LinearNDInterpolator(points[:, :2], points[:, 2])(x, y)
    z = np.where(np.isnan(z), np.nanmedian(z), z)
    return gaussian_filter(z, LISSAGE_M / PAS_M) - gaussian_filter(z, FOND_M / PAS_M)


def valeurs(relief: FloatArray, xy: FloatArray) -> FloatArray:
    """Relief local à des coordonnées Lambert 93."""
    lignes, colonnes = (Y_MAX - xy[:, 1]) / PAS_M - 0.5, (xy[:, 0] - X_MIN) / PAS_M - 0.5
    return np.asarray(map_coordinates(relief, [lignes, colonnes], order=1))


def normales(xy: FloatArray) -> FloatArray:
    """Vecteurs unitaires perpendiculaires à la ligne."""
    tangentes = np.gradient(xy, axis=0)
    tangentes /= np.hypot(tangentes[:, 0], tangentes[:, 1])[:, None]
    return np.column_stack([-tangentes[:, 1], tangentes[:, 0]])


def ramener_au_creux(relief: FloatArray, xy: FloatArray) -> FloatArray:
    """Ligne passant au plus creux du sillon, à ± ``RECHERCHE_M`` des points de passage."""
    ligne = shapely.LineString(xy)
    xy = shapely.get_coordinates(
        shapely.line_interpolate_point(
            ligne, np.append(np.arange(0, ligne.length, ESPACEMENT_M), ligne.length)
        )
    )
    decalages = np.arange(-RECHERCHE_M, RECHERCHE_M + 0.01, PAS_M)
    cotes = normales(xy)
    profils = np.array([valeurs(relief, xy + d * cotes) for d in decalages])
    ecart = gaussian_filter1d(decalages[profils.argmin(axis=0)], 1.5)
    return xy + ecart[:, None] * cotes


def creux_cm(relief: FloatArray, xy: FloatArray) -> float:
    """Creux médian sous la moyenne à 2 m, une fois la ligne ramenée au plus creux."""
    return float(-100 * np.median(valeurs(relief, ramener_au_creux(relief, xy))))


def arrondir(*morceaux: FloatArray) -> shapely.LineString:
    """Ligne simplifiée à 0,3 m, coordonnées au décimètre."""
    return shapely.set_precision(shapely.LineString(np.vstack(morceaux)).simplify(0.3), 0.1)


relief = relief_local()
traces = {}
for nom, passages in TRONCONS.items():
    depart = np.array(passages) + ORIGINE
    traces[nom] = ramener_au_creux(relief, depart)
    cotes = normales(depart)
    temoins = [creux_cm(relief, depart + d * cotes) for d in TEMOINS_M]
    creux = creux_cm(relief, depart)
    print(
        f"{nom} : {shapely.LineString(traces[nom]).length:.0f} m, creux {creux:.0f} cm, "
        f"témoins {min(temoins):.0f} à {max(temoins):.0f} cm → "
        f"{'lisible' if creux > max(temoins) else 'NON LISIBLE'}"
    )

jonction = np.array(JONCTION_EST) + ORIGINE
voies = shapely.MultiLineString(
    [
        arrondir(traces["est, nord"], jonction, traces["est, sud"]),
        arrondir(traces["branche est"]),
        arrondir(traces["ouest"]),
        arrondir(traces["porte principale"]),
    ]
)
sans_relief = np.vstack([traces["est, nord"][-1], jonction, traces["est, sud"][0]])
print(f"Voie est suivie sur la BD ORTHO : {shapely.LineString(sans_relief).length:.0f} m")
print("Longueurs :", ", ".join(f"{voie.length:.0f} m" for voie in voies.geoms))

versionnee = shapely.from_wkt(
    pd.read_csv(SITES_MANUELS).set_index("id").loc["SB-VOIES-ORNIERES", "geometrie_wkt"]
)
print(f"Écart avec sites_manuels.csv : {voies.hausdorff_distance(versionnee):.2f} m")
print(shapely.to_wkt(voies, rounding_precision=1))
