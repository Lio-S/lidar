"""Zones ajoutées au masque bâti : terrains de sport à exclure, sites à protéger.

Produit `data/reference/saint_blaise/masque_zones.csv` (versionné, lu par
`lidar_arch.data.building_mask`), une ligne par zone :

- exclusion : terrains de sport de la BD TOPO, élargis de leur précision et du tampon du masque ;
- protection : oppidum (emprise AC1) et sites de `sites_manuels.csv`, moins les bâtiments de la BD TOPO
  (chapelle couverte, petites constructions), élargis de la même façon. L'IGN classe « bâtiment » les
  murs hauts : sans protection, une courtine du rempart serait masquée.

Pour une autre zone : changer `PROTEGES` et l'emprise (dalles de la table `dalles`).

Usage :
    uv run python explore/08_zones_masque.py > explore/reports/zones_masque.txt
"""

import csv

import duckdb
import geopandas as gpd
import pandas as pd
import shapely

from lidar_arch.constants import (
    AC1_GEOJSON,
    BDTOPO_DIR,
    BDTOPO_EDITION,
    BUILDING_BUFFER_M,
    CRS_EPSG,
    MASQUE_ZONES_CSV,
    SITES_MANUELS,
    WKT_DECIMALES,
)
from lidar_arch.db.schema import DB_PATH

# Sites dont le MNT montre les vestiges. La nécropole reste en dehors : zone large, peu sûre
PROTEGES = ("PA00081436", "SB-REMPART", "SB-CASTELVEYRE", "MA-THOLON")
BANDE_LIGNE_M = 3.0  # demi-largeur protégée autour d'un mur tracé en ligne

with duckdb.connect(str(DB_PATH), read_only=True) as conn:
    coins = conn.execute("SELECT x_min, y_min, x_max, y_max FROM dalles").fetchall()
emprise = shapely.union_all([shapely.box(*coin) for coin in coins])
bdtopo = next(BDTOPO_DIR.rglob("*.gpkg"))


def couche_elargie(nom: str) -> gpd.GeoDataFrame:
    """Couche de la BD TOPO sur l'emprise, élargie de sa précision et du tampon du masque."""
    couche = gpd.read_file(bdtopo, layer=nom, bbox=emprise.bounds)
    couche = couche[couche.intersects(emprise)].copy()
    marge = couche["precision_planimetrique"].fillna(0) + BUILDING_BUFFER_M
    couche["geometry"] = shapely.force_2d(couche.buffer(marge).to_numpy())
    return couche


sports, batiments = couche_elargie("terrain_de_sport"), couche_elargie("batiment")
monuments = gpd.read_file(AC1_GEOJSON).to_crs(CRS_EPSG).dissolve("reference").geometry
manuels = pd.read_csv(SITES_MANUELS).set_index("id")["geometrie_wkt"].map(shapely.from_wkt)

zones = [
    (t.cleabs, "exclusion", t.nature, BDTOPO_EDITION, t.geometry)
    for t in sports.sort_values("cleabs").itertuples()
]
for identifiant in PROTEGES:
    ac1 = identifiant in monuments.index
    site = monuments[identifiant] if ac1 else manuels[identifiant]
    if not site.area:
        site = site.buffer(BANDE_LIGNE_M)
    retires = batiments[batiments.intersects(site)]
    zone = site.difference(retires.union_all())
    zones.append(
        (identifiant, "protection", "site", AC1_GEOJSON.name if ac1 else SITES_MANUELS.name, zone)
    )
    print(
        f"{identifiant} : {zone.area:.0f} m² protégés, {len(retires)} bâtiment(s) BD TOPO laissé(s) exclu(s)"
    )

with MASQUE_ZONES_CSV.open("w", encoding="utf-8", newline="") as fichier:
    sortie = csv.writer(fichier, lineterminator="\n")
    sortie.writerow(["id", "role", "nature", "source", "geometrie_wkt"])
    for *champs, zone in zones:
        geometrie = shapely.set_precision(zone.simplify(0.1), 10**-WKT_DECIMALES)
        sortie.writerow([*champs, shapely.to_wkt(geometrie, rounding_precision=WKT_DECIMALES)])

print(f"Terrains de sport : {len(sports)}, {sports.area.sum() / 1e4:.1f} ha (marge comprise)")
print(sports["nature"].value_counts().to_string())
