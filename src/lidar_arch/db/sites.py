"""Table ``sites`` : sites connus de l'emprise, et requête spatiale autour d'un point.

Sources (v1 minimale) :

- générateurs AC1 (``AC1_GEOJSON``) → emprise des Monuments historiques de l'emprise ;
- export Mérimée (``MERIMEE_CSV``) → nom, dénomination, siècles de construction ;
- ``SITES_MANUELS`` (versionné) → sites absents de Mérimée, tracés sur le MNT d'après les plans
  archéologiques (rempart de l'oppidum, Castelveyre, voies à ornières, nécropole, Tholon).

Ensemble : groupe de sites à présenter ensemble (``ENSEMBLES_MONUMENTS`` pour les Monuments
historiques, colonne ``ensemble`` du fichier versionné pour les autres).

Période : années entières, négatives avant J.-C. ; le texte de la source est conservé dans
``periode_texte``. Mérimée donne des siècles (``11e s.;12e s.;Moyen Age``) : seuls les siècles
sont convertis, les mots de période (« Antiquité ») restent dans le texte.

Idempotent : un site déjà présent est mis à jour (``ON CONFLICT (id) DO UPDATE``).

Usage : ``python -m lidar_arch.db.sites`` (après ``explore/04_ac1.ipynb``).
"""

import argparse
from collections.abc import Sequence
from pathlib import Path

import duckdb
import geopandas as gpd
import pandas as pd
import shapely

from lidar_arch.constants import (
    AC1_GEOJSON,
    ANNEES_PAR_SIECLE,
    CRS_EPSG,
    ENSEMBLES_MONUMENTS,
    MERIMEE_CSV,
    MERIMEE_SEP,
    SITES_MANUELS,
    WKT_DECIMALES,
)
from lidar_arch.db.schema import DB_PATH, init_db
from lidar_arch.logging_config import configure_logging, get_logger

logger = get_logger("lidar_arch.db.sites")

# Colonnes de la table remplies par ce module, dans l'ordre d'insertion
SITES_COLONNES = (
    "id",
    "nom",
    "ensemble",
    "type",
    "debut",
    "fin",
    "periode_texte",
    "periode_source",
    "geometrie_wkt",
    "geometrie_source",
    "source",
    "confiance",
    "visible_mnt",
    "notes",
)
# Colonnes renvoyées par `sites_proches` (la géométrie reste dans la base)
COLONNES_REPONSE = (
    "id",
    "nom",
    "ensemble",
    "type",
    "debut",
    "fin",
    "periode_texte",
    "source",
    "confiance",
)

_MERIMEE_COLONNES = {
    "Reference": "reference",
    "Titre_editorial_de_la_notice": "nom",
    "Denomination_de_l_edifice": "type",
    "Format_abrege_du_siecle_de_construction": "periode_texte",
}
_MERIMEE_LISTE_SEP = ";"
# « 1er s. », « 12e s. », « 16è s. », « 20 s. » (variantes de l'export Mérimée)
_SIECLE = r"(\d+)\s*(?:er|e|è)?\s*s\."


def siecles_en_annees(siecles: pd.Series) -> pd.DataFrame:
    """Convertit les siècles d'un texte Mérimée en intervalle d'années [début, fin].

    Le Ne siècle couvre les années 100(N−1)+1 à 100N : « 11e s.;12e s. » donne [1001, 1200].
    Les mots de période (« Moyen Age ») sont ignorés.

    Parameters
    ----------
    siecles : pd.Series
        Textes Mérimée, ex. ``"11e s.;12e s.;Moyen Age"`` ; valeurs manquantes acceptées.

    Returns
    -------
    pd.DataFrame
        Colonnes ``debut`` et ``fin`` (``Int64``, même index) : début du premier siècle, fin du
        dernier ; ``<NA>`` si le texte ne contient aucun siècle.

    Examples
    --------
    >>> siecles_en_annees(pd.Series(["11e s.;12e s.;Moyen Age"])).iloc[0].tolist()
    [1001, 1200]
    """
    # Numéro de chaque siècle trouvé, une ligne par siècle (texte d'origine en premier niveau)
    numeros = siecles.str.extractall(_SIECLE)[0].astype(int)
    # Premier et dernier siècle de chaque texte
    bornes = numeros.groupby(level=0).agg(["min", "max"])
    annees = pd.DataFrame(
        {
            "debut": (bornes["min"] - 1) * ANNEES_PAR_SIECLE + 1,
            "fin": bornes["max"] * ANNEES_PAR_SIECLE,
        }
    )
    # Texte sans siècle : absent de `bornes`, il revient avec des bornes vides
    return annees.reindex(siecles.index).astype("Int64")


def lire_ac1(chemin: Path) -> gpd.GeoDataFrame:
    """Lit les générateurs AC1 (emprises des Monuments historiques), un par monument.

    AC1 : servitude d'utilité publique de protection des monuments, publiée par le Géoportail de
    l'urbanisme (GPU). Un monument en plusieurs parties a plusieurs générateurs, fusionnés ici ;
    les géométries sont passées en Lambert 93.

    Parameters
    ----------
    chemin : Path
        GeoJSON des générateurs AC1 extrait du GPU.

    Returns
    -------
    gpd.GeoDataFrame
        Index ``reference`` (Mérimée) ; colonnes ``idgen``, ``srcgeogen``, ``datesrcgen``,
        ``extrait_le`` et la géométrie.
    """
    ac1 = gpd.read_file(chemin).to_crs(CRS_EPSG)
    # Le pilote GeoJSON lit les dates (« 2026-11-29 ») et les nombres (« 20180101 ») comme tels
    ac1["extrait_le"] = pd.to_datetime(ac1["extrait_le"]).dt.strftime("%Y-%m-%d")
    ac1["datesrcgen"] = ac1["datesrcgen"].astype(str)
    colonnes = ["reference", "idgen", "srcgeogen", "datesrcgen", "extrait_le", "geometry"]
    # Une ligne par monument : géométries réunies, identifiants des parties mis bout à bout
    return ac1[colonnes].dissolve(
        by="reference",
        aggfunc={
            "idgen": ", ".join,
            "srcgeogen": "first",
            "datesrcgen": "first",
            "extrait_le": "first",
        },
    )


def lire_merimee(chemin: Path, references: Sequence[str]) -> pd.DataFrame:
    """Lit dans l'export Mérimée les notices des références demandées (index ``reference``).

    Parameters
    ----------
    chemin : Path
        Export CSV de la base Mérimée.
    references : Sequence[str]
        Références Mérimée à garder (PA…).

    Returns
    -------
    pd.DataFrame
        Index ``reference`` ; colonnes renommées par ``_MERIMEE_COLONNES``.
    """
    # Seules les colonnes utiles sont lues, renommées (`_MERIMEE_COLONNES`)
    merimee = pd.read_csv(
        chemin, sep=MERIMEE_SEP, dtype=str, usecols=list(_MERIMEE_COLONNES)
    ).rename(columns=_MERIMEE_COLONNES)
    return merimee[merimee["reference"].isin(references)].set_index("reference")


def sites_monuments(ac1: gpd.GeoDataFrame, merimee: pd.DataFrame) -> pd.DataFrame:
    """Prépare les lignes ``sites`` des Monuments historiques : emprise AC1, attributs Mérimée.

    Nom, type et siècles viennent de la notice Mérimée, l'emprise du générateur AC1 ; l'ensemble
    est donné par ``ENSEMBLES_MONUMENTS``. Confiance haute : emprise officielle.

    Parameters
    ----------
    ac1 : gpd.GeoDataFrame
        Emprises AC1, index ``reference`` (``lire_ac1``).
    merimee : pd.DataFrame
        Notices Mérimée, index ``reference`` (``lire_merimee``).

    Returns
    -------
    pd.DataFrame
        Une ligne par monument, colonnes de la table ``sites`` (``SITES_COLONNES``),
        géométrie en WKT Lambert 93.

    Raises
    ------
    ValueError
        Si une emprise AC1 n'a pas de notice Mérimée, ou si un monument n'a pas d'ensemble.
    """
    sans_notice = sorted(set(ac1.index) - set(merimee.index))
    if sans_notice:
        raise ValueError(f"Emprises AC1 sans notice Mérimée : {sans_notice}")
    sans_ensemble = sorted(set(ac1.index) - set(ENSEMBLES_MONUMENTS))
    if sans_ensemble:
        raise ValueError(f"Monuments sans ensemble (ENSEMBLES_MONUMENTS) : {sans_ensemble}")
    # Notices dans l'ordre des emprises
    notices = merimee.loc[ac1.index]
    annees = siecles_en_annees(notices["periode_texte"])
    # Provenance de l'emprise, ex. « AC1 AC1-… (GPU, RGE 20180101, extrait le 2026-11-29) »
    geometrie_source = (
        "AC1 "
        + ac1["idgen"]
        + " (GPU, "
        + ac1["srcgeogen"]
        + " "
        + ac1["datesrcgen"]
        + ", extrait le "
        + ac1["extrait_le"]
        + ")"
    )
    return pd.DataFrame(
        {
            "id": ac1.index,
            "nom": notices["nom"],
            "ensemble": ac1.index.map(ENSEMBLES_MONUMENTS),
            "type": notices["type"].str.replace(_MERIMEE_LISTE_SEP, ", "),  # liste Mérimée
            "debut": annees["debut"],
            "fin": annees["fin"],
            "periode_texte": notices["periode_texte"],
            "periode_source": "Mérimée, siècles de construction",
            # Coordonnées arrondies au centimètre
            "geometrie_wkt": shapely.to_wkt(
                ac1.geometry.to_numpy(), rounding_precision=WKT_DECIMALES
            ),
            "geometrie_source": geometrie_source,
            "source": "Mérimée " + ac1.index,
            "confiance": "haute",
            "visible_mnt": None,  # contrôlé en S4
            "notes": None,
        },
        index=ac1.index,
    ).reset_index(drop=True)


def lire_sites_manuels(chemin: Path) -> pd.DataFrame:
    """Lit les sites hors Mérimée du fichier versionné, aux colonnes de la table.

    ``visible_mnt`` n'est pas dans le fichier : il reste vide jusqu'au contrôle sur le MNT (S4).

    Parameters
    ----------
    chemin : Path
        Fichier des sites manuels (``sites_manuels.csv``).

    Returns
    -------
    pd.DataFrame
        Colonnes ``SITES_COLONNES``, dans l'ordre ; ``visible_mnt`` vide.

    Raises
    ------
    ValueError
        Si les colonnes du fichier ne sont pas celles attendues.
    """
    manuels = pd.read_csv(chemin, dtype={"debut": "Int64", "fin": "Int64"})
    attendues = [col for col in SITES_COLONNES if col != "visible_mnt"]
    # Toutes les colonnes, dans n'importe quel ordre ; remises dans l'ordre de la table ensuite
    if sorted(manuels.columns) != sorted(attendues):
        raise ValueError(f"{chemin} : colonnes {list(manuels.columns)}, attendues {attendues}")
    return manuels.assign(visible_mnt=None)[list(SITES_COLONNES)]


def upsert_sites(conn: duckdb.DuckDBPyConnection, sites: pd.DataFrame) -> None:
    """Insère les sites, ou met à jour ceux déjà présents (même id).

    Parameters
    ----------
    conn : duckdb.DuckDBPyConnection
        Connexion à la base DuckDB.
    sites : pd.DataFrame
        Sites aux colonnes ``SITES_COLONNES``.
    """
    if sites.empty:
        return
    colonnes = list(SITES_COLONNES)
    # ON CONFLICT : site déjà présent (même id) → toutes ses colonnes sauf l'id remplacées
    maj = ", ".join(f"{col} = excluded.{col}" for col in colonnes if col != "id")
    sql = (
        f"INSERT INTO sites ({', '.join(colonnes)}) VALUES ({', '.join('?' * len(colonnes))}) "
        f"ON CONFLICT (id) DO UPDATE SET {maj}"
    )
    # Valeurs manquantes de pandas (NaN, <NA>) → None, écrit NULL par DuckDB
    valeurs = sites[colonnes].astype(object).where(sites[colonnes].notna(), None)
    conn.executemany(sql, valeurs.to_numpy().tolist())


def sites_proches(
    conn: duckdb.DuckDBPyConnection, x: float, y: float, rayon_m: float
) -> pd.DataFrame:
    """Liste les sites connus à moins de ``rayon_m`` d'un point Lambert 93, du plus proche.

    La distance est mesurée jusqu'au bord de l'emprise ou du tracé du site, pas jusqu'à son
    centre : un point dans l'emprise est à 0 m. La table est petite : toutes les géométries sont
    lues et mesurées avec shapely, sans index spatial.

    Parameters
    ----------
    conn : duckdb.DuckDBPyConnection
        Base contenant la table ``sites``.
    x, y : float
        Point en Lambert 93 (mètres).
    rayon_m : float
        Distance maximale à la géométrie du site (0 si le point est dans l'emprise).

    Returns
    -------
    pd.DataFrame
        Colonnes ``COLONNES_REPONSE`` + ``distance_m``.

    Raises
    ------
    ValueError
        Si le rayon est négatif.
    """
    if rayon_m < 0:
        raise ValueError(f"Rayon négatif : {rayon_m}")
    sites = conn.execute(f"SELECT {', '.join(COLONNES_REPONSE)}, geometrie_wkt FROM sites").df()
    geometries = shapely.from_wkt(sites["geometrie_wkt"].to_numpy())
    # Distance de chaque géométrie au point, d'un seul appel vectorisé
    distances = shapely.distance(geometries, shapely.Point(x, y))
    return (
        sites.assign(distance_m=distances)
        .loc[distances <= rayon_m, [*COLONNES_REPONSE, "distance_m"]]
        .sort_values(["distance_m", "id"])
        .reset_index(drop=True)
    )


def populate_sites(ac1_path: Path, merimee_csv: Path, manuels_path: Path, db_path: Path) -> int:
    """Remplit la table ``sites`` : Monuments historiques (AC1 + Mérimée) et sites manuels.

    Parameters
    ----------
    ac1_path : Path
        GeoJSON des générateurs AC1.
    merimee_csv : Path
        Export CSV de la base Mérimée.
    manuels_path : Path
        Fichier des sites manuels.
    db_path : Path
        Base DuckDB, créée si besoin.

    Returns
    -------
    int
        Nombre de sites enregistrés.
    """
    ac1 = lire_ac1(ac1_path)
    monuments = sites_monuments(ac1, lire_merimee(merimee_csv, list(ac1.index)))
    sites = pd.concat([monuments, lire_sites_manuels(manuels_path)], ignore_index=True)
    conn = init_db(db_path)
    try:
        upsert_sites(conn, sites)
    finally:
        conn.close()
    logger.info(
        "Table sites : %d sites (%d Monuments historiques) → %s",
        len(sites),
        len(monuments),
        db_path,
    )
    return len(sites)


def main(argv: Sequence[str] | None = None) -> None:
    """Point d'entrée CLI : remplit la table ``sites``.

    Parameters
    ----------
    argv : Sequence[str] | None
        Arguments de la ligne de commande ; ``None`` pour ``sys.argv``.
    """
    parser = argparse.ArgumentParser(description="Remplit la table DuckDB `sites`")
    parser.add_argument("--ac1", type=Path, default=AC1_GEOJSON)
    parser.add_argument("--merimee", type=Path, default=MERIMEE_CSV)
    parser.add_argument("--manuels", type=Path, default=SITES_MANUELS)
    parser.add_argument("--db", type=Path, default=DB_PATH)
    args = parser.parse_args(argv)

    configure_logging()
    populate_sites(args.ac1, args.merimee, args.manuels, args.db)


if __name__ == "__main__":
    main()
