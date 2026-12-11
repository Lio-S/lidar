"""Couches QGIS des sites : lignes et zones séparées, avec leur style.

« Texte délimité » de QGIS n'affiche qu'un type de géométrie par fichier : chargé ainsi,
`sites_manuels.csv` montre les lignes (rempart, voies) et cache les zones (Tholon, nécropole,
Castelveyre). Ce script écrit dans `data/external/qgis/` (non versionné) :

- `sites_lignes.fgb` : rempart, voies à ornières, route supposée d'Itiner-e ;
- `sites_zones.fgb` : Castelveyre, nécropole, Tholon, avec leur nom ;
- un fichier de style `.qml` du même nom, que QGIS applique à l'ouverture.

Les voies sont dessinées en double trait, à l'écartement donné par H. Rolland (1,50 à 1,70 m). C'est une
représentation : les deux ornières ne se séparent pas sur le LiDAR, la donnée est l'axe de la voie.

Usage (à relancer après chaque changement des CSV) :
    uv run python explore/09_couches_qgis.py
"""

from xml.sax.saxutils import quoteattr

import geopandas as gpd
import pandas as pd
import shapely

from lidar_arch.constants import CRS_EPSG, EXTERNAL_DIR, ITINERAIRES_CSV, SITES_MANUELS

SORTIE = EXTERNAL_DIR / "qgis"
COLONNES = ["id", "nom", "type", "periode_texte", "geometrie_wkt"]
ROUTE = "route supposée"
DEMI_ECARTEMENT_M = 0.8

Trait = dict[str, str]


def trait(couleur: str, largeur_mm: float, style: str = "solid", decalage_m: float = 0.0) -> Trait:
    """Trait simple ; le décalage est en mètres sur le terrain."""
    return {
        "line_color": f"{couleur},255",
        "line_width": str(largeur_mm),
        "line_width_unit": "MM",
        "line_style": style,
        "offset": str(decalage_m),
        "offset_unit": "MapUnit",
        "capstyle": "round",
        "joinstyle": "round",
    }


# type de site → libellé de la légende et traits, du fond vers le dessus
LIGNES = {
    "rempart": ("Rempart", [trait("255,255,255", 1.5), trait("200,30,30", 0.9)]),
    "voie": (
        "Voie à ornières (double trait : représentation)",
        [trait("0,110,220", 0.35, decalage_m=d) for d in (-DEMI_ECARTEMENT_M, DEMI_ECARTEMENT_M)],
    ),
    ROUTE: ("Route antique supposée (Itiner-e)", [trait("130,60,180", 0.6, "dash")]),
}
ZONES = {
    "agglomération": ("Agglomération antique (Tholon)", [trait("255,215,0", 0.8)]),
    "castrum": ("Village médiéval (Castelveyre)", [trait("30,150,70", 0.8)]),
    "nécropole": ("Nécropole, zone large", [trait("240,130,0", 0.6, "dash")]),
}


def balise_options(valeurs: Trait) -> str:
    """Propriétés d'un trait au format QML."""
    options = "".join(
        f'<Option name="{nom}" type="QString" value={quoteattr(valeur)}/>'
        for nom, valeur in valeurs.items()
    )
    return f'<Option type="Map">{options}</Option>'


def style_qml(categories: dict[str, tuple[str, list[Trait]]], zones: bool) -> str:
    """Style QGIS : une couleur par type de site ; les zones portent leur nom."""
    legende, symboles = "", ""
    for numero, (type_site, (libelle, traits)) in enumerate(categories.items()):
        legende += (
            f'<category symbol="{numero}" value={quoteattr(type_site)} label={quoteattr(libelle)} '
            'type="string" render="true"/>'
        )
        couches = "".join(
            f'<layer class="SimpleLine" enabled="1" locked="0" pass="0">{balise_options(t)}</layer>'
            for t in traits
        )
        genre = "fill" if zones else "line"
        symboles += f'<symbol type="{genre}" name="{numero}" alpha="1" clip_to_extent="1">{couches}</symbol>'
    etiquettes = (
        '<labeling type="simple"><settings calloutType="simple">'
        '<text-style fieldName="nom" fontSize="9" fontSizeUnit="Point" textColor="20,20,20,255">'
        '<text-buffer bufferDraw="1" bufferSize="1" bufferSizeUnits="MM" bufferColor="255,255,255,255"/>'
        '</text-style><placement placement="1" priority="10"/>'
        '<rendering obstacle="0" scaleVisibility="0" displayAll="1"/></settings></labeling>'
    )
    return (
        "<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>\n"
        f'<qgis version="3.34" styleCategories="Symbology|Labeling" labelsEnabled="{int(zones)}">'
        '<renderer-v2 type="categorizedSymbol" attr="type" symbollevels="0" enableorderby="0">'
        f"<categories>{legende}</categories><symbols>{symboles}</symbols></renderer-v2>"
        f"{etiquettes if zones else ''}</qgis>\n"
    )


sites = pd.read_csv(SITES_MANUELS)[COLONNES]
routes = pd.read_csv(ITINERAIRES_CSV)[COLONNES].assign(type=ROUTE)
table = pd.concat([sites, routes], ignore_index=True)
couche = gpd.GeoDataFrame(
    table.drop(columns="geometrie_wkt"),
    geometry=shapely.from_wkt(table["geometrie_wkt"].to_numpy()),
    crs=CRS_EPSG,
)
en_zone = couche.geometry.area > 0

SORTIE.mkdir(parents=True, exist_ok=True)
for nom, selection, categories in (
    ("sites_lignes", couche[~en_zone], LIGNES),
    ("sites_zones", couche[en_zone], ZONES),
):
    sans_style = set(selection["type"]) - set(categories)
    if sans_style:
        raise ValueError(f"{nom} : type sans style {sorted(sans_style)}")
    selection.to_file(SORTIE / f"{nom}.fgb", driver="FlatGeobuf", promote_to_multi=True)
    style = style_qml(categories, zones=nom == "sites_zones")
    (SORTIE / f"{nom}.qml").write_text(style, encoding="utf-8")
    print(f"{nom}.fgb : {', '.join(selection['id'])}")
