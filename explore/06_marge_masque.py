"""Marge du masque bâti : relief retiré et perturbation du relief selon la distance aux bâtiments.

Pour chaque dalle de la table `dalles`, distance de chaque pixel du MNT au bâtiment le plus proche
(points classe 6), puis deux mesures cumulées sur toutes les dalles :

- part du relief retirée par une marge de 1 à 10 m ;
- écart local moyen (|MNT - moyenne gaussienne|) à une distance donnée. Si un bâtiment perturbe le
  relief autour de lui, cet écart baisse quand on s'éloigne ; la marge utile s'arrête où il ne baisse
  plus.

Sans paramètre propre à Saint-Blaise : à relancer tel quel sur une autre zone, une fois les dalles, le
MNT et la table `dalles` en place. Limite : mesure le relief moyen, pas les jardins ni les terrasses.

Usage :
    uv run python explore/06_marge_masque.py > explore/reports/marge_masque.txt
"""

from collections import defaultdict

import duckdb
import laspy
import numpy as np
import rasterio
from scipy.ndimage import distance_transform_edt, gaussian_filter

from lidar_arch.constants import BUILDING_CLASSES
from lidar_arch.db.schema import DB_PATH

MARGES_M = (1, 2, 3, 4, 5, 6, 8, 10)
DISTANCES_M = (0.5, 1, 1.5, 2, 3, 4, 5, 6, 8, 10, 15, 20)
LISSAGE_M = 3.0  # écart type de la moyenne gaussienne : échelle des murs et des fossés
POINTS_PAR_LOT = 5_000_000

with duckdb.connect(str(DB_PATH), read_only=True) as conn:
    dalles = conn.execute(
        "SELECT code, chemin_laz, chemin_mnt, x_min, y_max FROM dalles ORDER BY code"
    ).fetchall()

nb_sol = 0
retires = dict.fromkeys(MARGES_M, 0)
cumuls: dict[float, list[float]] = defaultdict(lambda: [0.0, 0.0])  # distance → [pixels, écart]

for _, chemin_laz, chemin_mnt, x_min, y_max in dalles:
    with rasterio.open(chemin_mnt) as src:
        mnt, pas = src.read(1).astype(float), src.res[0]
        valide = mnt != src.nodata
    nb_sol += int(valide.sum())

    bati = np.zeros(mnt.shape, dtype=bool)
    with laspy.open(chemin_laz) as laz:
        for lot in laz.chunk_iterator(POINTS_PAR_LOT):
            garde = np.isin(np.asarray(lot.classification), BUILDING_CLASSES)
            ligne = ((y_max - np.asarray(lot.y)[garde]) / pas).astype(int)
            colonne = ((np.asarray(lot.x)[garde] - x_min) / pas).astype(int)
            bati[ligne.clip(0, mnt.shape[0] - 1), colonne.clip(0, mnt.shape[1] - 1)] = True
    if not bati.any():
        continue

    distance = distance_transform_edt(~bati) * pas
    for marge in MARGES_M:
        retires[marge] += int(((distance <= marge) & valide).sum())

    sigma = LISSAGE_M / pas
    poids = np.maximum(gaussian_filter(valide.astype(float), sigma), 1e-3)
    moyenne = gaussian_filter(np.where(valide, mnt, 0.0), sigma) / poids
    ecart = np.abs(np.where(valide, mnt, 0.0) - moyenne)
    for debut in DISTANCES_M:
        anneau = (distance >= debut) & (distance < debut + pas) & valide
        cumuls[debut][0] += float(anneau.sum())
        cumuls[debut][1] += float(ecart[anneau].sum())

print(f"{len(dalles)} dalles\n\nMarge   relief retiré")
for marge, nb in retires.items():
    print(f"{marge:>4} m   {100 * nb / nb_sol:.1f} %")
print("\nDistance au bâtiment   écart local moyen")
for debut, (nb, somme) in cumuls.items():
    print(f"{debut:>6} m               {100 * somme / nb:.1f} cm")
