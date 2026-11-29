"""Emprises des Monuments historiques de l'emprise : servitudes AC1 (Géoportail de l'urbanisme).

Mérimée ne donne qu'un point par monument. La servitude d'utilité publique AC1
(protection des Monuments historiques) a un « générateur » : la géométrie du monument
lui-même (l'« assiette », périmètre de 500 m, n'est pas utilisée ici). Pour chaque
notice Mérimée dans l'emprise des dalles (``explore/03_merimee.py``), le script
interroge l'API Carto IGN (module GPU) autour du point et garde les générateurs AC1
dont le nom contient l'identifiant agrégé Mérimée (ex. ``I0XDOM``).

Prérequis : ``data/external/merimee/merimee_emprise_l93.gpkg`` (sortie de
``explore/03_merimee.py``) et l'export Mérimée (voir DATA.md). Bibliothèque standard
seulement (lecture du GeoPackage par sqlite3).

Usage ::

    uv run python explore/04_ac1.py > explore/reports/ac1.txt

Écrit les emprises dans ``data/external/ac1/ac1_generateurs_emprise.geojson``
(WGS84, reprojeté à la volée par QGIS).
"""

import csv
import datetime as dt
import json
import math
import sqlite3
import sys
import urllib.parse
import urllib.request

from lidar_arch.constants import EXTERNAL_DIR, MERIMEE_CSV, MERIMEE_DIR

API = "https://apicarto.ign.fr/api/gpu/generateur-sup-{kind}"
KINDS = {"s": "surface", "l": "ligne", "p": "point"}
SUPTYPE = "ac1"
# Demi-côté du carré de recherche autour du point Mérimée (±170 m N-S, ±120 m E-O) : le
# point peut tomber hors d'un générateur étroit (rempart) ; seuls les générateurs portant
# l'identifiant du monument sont gardés, les voisins captés par le carré sont écartés
SEARCH_HALF_SIDE_DEG = 0.0015
TIMEOUT_S = 60
MERIMEE_GPKG = MERIMEE_DIR / "merimee_emprise_l93.gpkg"
OUT_GEOJSON = EXTERNAL_DIR / "ac1" / "ac1_generateurs_emprise.geojson"
# Surfaces du rapport : projection équirectangulaire locale (écart < 0,1 % à cette échelle)
EARTH_M_PER_DEG_LAT = 110_574.0
EARTH_M_PER_DEG_LON_EQUATOR = 111_320.0
KEEP = ["idgen", "nomgen", "nomsuplitt", "typegen", "type", "modegenere", "srcgeogen",
        "datesrcgen", "fichier", "gpu_timestamp"]


def monuments_emprise() -> list[dict[str, str]]:
    """Notices Mérimée dans l'emprise (sortie de 03_merimee.py) + identifiant et coordonnées."""
    con = sqlite3.connect(f"file:{MERIMEE_GPKG}?mode=ro", uri=True)
    dalles = dict(con.execute("select reference, dalle from merimee where dalle is not null"))
    csv.field_size_limit(sys.maxsize)
    with MERIMEE_CSV.open(newline="", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f, delimiter="|") if r["Reference"] in dalles]
    return [
        {
            "reference": r["Reference"],
            "identifiant": r["Identifiant_Agregee"],
            "titre": r["Titre_editorial_de_la_notice"],
            "dalle": dalles[r["Reference"]],
            "coord_wgs84": r["coordonnees_au_format_WGS84"],
        }
        for r in sorted(rows, key=lambda r: (dalles[r["Reference"]], r["Reference"]))
    ]


def generateurs(lat: float, lon: float, kind: str) -> list[dict]:
    """Générateurs de servitudes (tous types) qui intersectent un carré autour du point."""
    d = SEARCH_HALF_SIDE_DEG
    square = {
        "type": "Polygon",
        "coordinates": [[[lon - d, lat - d], [lon + d, lat - d], [lon + d, lat + d],
                         [lon - d, lat + d], [lon - d, lat - d]]],
    }
    url = API.format(kind=kind) + "?" + urllib.parse.urlencode({"geom": json.dumps(square)})
    with urllib.request.urlopen(url, timeout=TIMEOUT_S) as resp:
        return json.load(resp)["features"]


def surface_m2(geometry: dict) -> float:
    """Surface approchée d'un (Multi)Polygon WGS84 : anneaux extérieurs moins trous."""
    polys = geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]
    total = 0.0
    for poly in polys:
        for k, ring in enumerate(poly):
            lat0 = sum(la for _, la in ring) / len(ring)
            kx = math.cos(math.radians(lat0)) * EARTH_M_PER_DEG_LON_EQUATOR
            xy = [(lo * kx, la * EARTH_M_PER_DEG_LAT) for lo, la in ring]
            a = abs(sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(xy, xy[1:]))) / 2
            total += a if k == 0 else -a
    return total


def main() -> None:
    extrait_le = dt.date.today().isoformat()
    features, lignes = [], []
    for m in monuments_emprise():
        lat, lon = (float(v) for v in m["coord_wgs84"].split(","))
        trouves = [
            (kind, f)
            for kind in KINDS
            for f in generateurs(lat, lon, kind)
            if f["properties"].get("suptype") == SUPTYPE
            and m["identifiant"] in (f["properties"].get("nomgen") or "") + (f["properties"].get("fichier") or "")
        ]
        if not trouves:
            lignes.append(f"{m['dalle']}  {m['titre'][:34]:34s}  {m['identifiant']}  AUCUN générateur AC1")
        for kind, f in trouves:
            p = f["properties"]
            props = {k: m[k] for k in ("reference", "identifiant", "titre", "dalle")}
            props |= {k: p.get(k) for k in KEEP} | {"geometrie_ac1": KINDS[kind], "extrait_le": extrait_le}
            features.append({"type": "Feature", "properties": props, "geometry": f["geometry"]})
            geom = f["geometry"]
            n = len(geom["coordinates"]) if geom["type"].startswith("Multi") else 1
            surf = f"{surface_m2(geom):9.0f} m²" if kind == "s" else " " * 12
            lignes.append(
                f"{m['dalle']}  {m['titre'][:34]:34s}  {m['identifiant']}  {KINDS[kind]:7s} {n} partie(s) "
                f"{surf}  {p.get('modegenere')} / {p.get('srcgeogen')} {p.get('datesrcgen')}  « {p.get('nomsuplitt')} »"
            )

    print(f"Générateurs AC1 (API Carto IGN, module GPU), extraits le {extrait_le}")
    print(f"Notices Mérimée de l'emprise : {MERIMEE_GPKG}\n")
    print("\n".join(lignes))
    OUT_GEOJSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_GEOJSON.write_text(
        json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"\n{len(features)} générateur(s) → {OUT_GEOJSON}")


if __name__ == "__main__":
    main()
