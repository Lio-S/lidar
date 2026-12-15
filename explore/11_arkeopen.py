"""Enregistrements ArkeOpen des 56 dalles : attributs seulement (périodes, caractéristiques, bibliographie).

L'API GraphQL publique d'ArkeOpen (celle qu'utilise https://arkeopen.org) est interrogée sur
l'union des 56 dalles. La position ArkeOpen sert **seulement** à choisir les enregistrements de
l'emprise : aucune coordonnée n'est demandée, écrite ni affichée (DATA.md, « ArkeOpen »).

Pour chaque enregistrement : base (nom, licence, DOI), nom, commune, datations, caractéristiques
et bibliographie de chaque phase. Le rattachement à la table ``sites``, ou l'exclusion motivée, est
fait à la main dans ``data/reference/saint_blaise/arkeopen_correspondance.csv``.

Usage (conteneur, racine du dépôt) ::

    uv run python explore/11_arkeopen.py > explore/reports/arkeopen.txt

Écrit ``data/external/arkeopen/sites_emprise.json`` (hors Git).
"""

import json
import re
import urllib.request

import numpy as np
import shapely
from pyproj import Transformer
from shapely.geometry import box, mapping
from shapely.ops import unary_union

from lidar_arch.constants import EXTERNAL_DIR, USER_AGENT
from lidar_arch.data.download import DALLES

API = "https://arkeopen.org/gql/v1/graphql"
TIMEOUT_S = 120
DALLE_M = 1000
OUT_JSON = EXTERNAL_DIR / "arkeopen" / "sites_emprise.json"
# Nom de dalle IGN : X du bord ouest et Y du bord nord, en kilomètres Lambert 93
_DALLE = re.compile(r"_(\d{4})_(\d{4})_")

REQUETE = """
query($zone: geography!) {
  ako_site(where: {geom: {_st_d_within: {distance: 0, from: $zone}}},
           order_by: [{database_id: asc}, {name: asc}]) {
    id code name city_name database_id centroid occupation
    start_date1 start_date2 end_date1 end_date2
    site_ranges(order_by: {id: asc}) {
      start_date1 end_date2
      site_range__characs(order_by: {id: asc}) {
        exceptional knowledge_type
        charac { charac_trs(where: {lang_isocode: {_eq: "fr"}}) { name } }
        site_range__charac_trs(where: {lang_isocode: {_eq: "fr"}}) { bibliography comment }
      }
    }
    database {
      name
      license { name url }
      database_handles(order_by: {created_at: desc}, limit: 1) { identifier }
      database__authors { user { firstname lastname } }
    }
  }
}
"""


def emprise_wgs84() -> dict[str, object]:
    """Union des 56 dalles, en GeoJSON WGS84 (la zone de la requête ArkeOpen)."""
    dalles = []
    for nom in DALLES:
        x_km, y_km = (int(v) for v in _DALLE.search(nom).groups())  # type: ignore[union-attr]
        x, y = x_km * DALLE_M, y_km * DALLE_M
        dalles.append(box(x, y - DALLE_M, x + DALLE_M, y))
    vers_wgs84 = Transformer.from_crs(2154, 4326, always_xy=True)
    zone = shapely.transform(
        unary_union(dalles).segmentize(DALLE_M / 4),
        lambda xy: np.column_stack(vers_wgs84.transform(xy[:, 0], xy[:, 1])),
    )
    return {**mapping(zone), "crs": {"type": "name", "properties": {"name": "EPSG:4326"}}}


def interroger(zone: dict[str, object]) -> list[dict[str, object]]:
    """Enregistrements de la zone, sans géométrie."""
    corps = json.dumps({"query": REQUETE, "variables": {"zone": zone}}).encode()
    entetes = {"Content-Type": "application/json", "User-Agent": USER_AGENT}
    requete = urllib.request.Request(API, data=corps, headers=entetes)
    with urllib.request.urlopen(requete, timeout=TIMEOUT_S) as reponse:
        donnees = json.load(reponse)
    if "errors" in donnees:
        raise RuntimeError(donnees["errors"])
    return list(donnees["data"]["ako_site"])


def caracteristiques(site: dict) -> list[str]:  # type: ignore[type-arg]
    """Caractéristiques distinctes de toutes les phases, en français."""
    noms = {
        trs["name"]
        for phase in site["site_ranges"]
        for carac in phase["site_range__characs"]
        for trs in carac["charac"]["charac_trs"]
    }
    return sorted(noms)


def main() -> None:
    sites = interroger(emprise_wgs84())
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(sites, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(sites)} enregistrements ArkeOpen dans les 56 dalles → {OUT_JSON}")
    base = None
    for site in sites:
        if site["database_id"] != base:
            base, info = site["database_id"], site["database"]
            doi = (info["database_handles"] or [{}])[0].get("identifier")
            auteurs = ", ".join(
                f"{a['user']['firstname']} {a['user']['lastname']}"
                for a in info["database__authors"]
            )
            print(
                f"\n## {base} — {info['name']}\n   {info['license']['name']} ; DOI {doi} ; {auteurs}"
            )
        print(
            f"   {site['id']:<16} {site['name'][:38]:<38} | {site['city_name'][:24]:<24} | "
            f"{site['start_date1']} → {site['end_date2']} | {', '.join(caracteristiques(site))[:60]}"
        )


if __name__ == "__main__":
    main()
