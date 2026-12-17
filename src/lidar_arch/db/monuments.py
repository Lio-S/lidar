"""Table ``monuments`` : notice Mérimée de chaque Monument historique de la table ``sites``.

La table ``sites`` ne garde de Mérimée que le nom, la dénomination et les siècles. La notice donne
en plus la protection (classé ou inscrit, date de l'arrêté, parties protégées), le propriétaire,
les observations et l'historique ; l'emprise AC1 donne la surface protégée. Ces champs servent
l'outil ``notice_monument`` de l'agent.

Sources : export Mérimée (``MERIMEE_CSV``, Licence Ouverte 2.0) et générateurs AC1
(``AC1_GEOJSON``). Un monument a une ligne dans ``monuments`` s'il en a une dans ``sites`` (même
référence) : la table ``sites`` doit être remplie avant.

Usage : ``python -m lidar_arch.db.monuments`` (après ``python -m lidar_arch.db.sites``).
"""

import argparse
from collections.abc import Sequence
from pathlib import Path

import geopandas as gpd
import pandas as pd

from lidar_arch.constants import AC1_GEOJSON, MERIMEE_CSV, MERIMEE_SEP, POP_NOTICE_URL
from lidar_arch.db.images import inserer, supprimer_absents
from lidar_arch.db.schema import DB_PATH, init_db
from lidar_arch.db.sites import lire_ac1
from lidar_arch.logging_config import configure_logging, get_logger

logger = get_logger("lidar_arch.db.monuments")

# Colonnes de l'export Mérimée lues, et leur nom dans la table
_NOTICE_COLONNES = {
    "Reference": "id",
    "Titre_editorial_de_la_notice": "titre",
    "Typologie_de_la_protection": "protection",
    "Date_et_typologie_de_la_protection": "dates_protection",
    "Precision_de_la_protection": "precision_protection",
    "Statut_juridique_de_l_edifice": "statut_juridique",
    "Observations": "observations",
    "Historique": "historique",
    "Siecle_de_la_campagne_principale_de_construction": "siecles",
    "Domaine": "domaine",
    "Date_de_la_derniere_mise_a_jour": "mise_a_jour",
}
# Colonnes de la table, dans l'ordre d'insertion
MONUMENTS_COLONNES = (
    *_NOTICE_COLONNES.values(),
    "notice_url",
    "emprise_m2",
    "emprise_source",
)


def lire_notices(chemin: Path, references: Sequence[str]) -> pd.DataFrame:
    """Lit dans l'export Mérimée les notices des références demandées, aux noms de la table.

    Parameters
    ----------
    chemin : Path
        Export CSV de la base Mérimée.
    references : Sequence[str]
        Références Mérimée demandées (PA…).

    Returns
    -------
    pd.DataFrame
        Une ligne par notice, colonnes renommées par ``_NOTICE_COLONNES``.

    Raises
    ------
    ValueError
        Si une référence demandée n'a pas de notice dans l'export.
    """
    # Tout en texte ; seules les colonnes utiles sont lues
    notices = pd.read_csv(chemin, sep=MERIMEE_SEP, dtype=str, usecols=list(_NOTICE_COLONNES))
    notices = notices.rename(columns=_NOTICE_COLONNES)
    notices = notices[notices["id"].isin(references)]
    manquantes = sorted(set(references) - set(notices["id"]))
    if manquantes:
        raise ValueError(f"Références sans notice Mérimée : {manquantes}")
    return notices.reset_index(drop=True)


def emprises(ac1: gpd.GeoDataFrame) -> pd.DataFrame:
    """Surface de l'emprise AC1 de chaque monument et provenance de cette emprise.

    Parameters
    ----------
    ac1 : gpd.GeoDataFrame
        Sortie de ``lire_ac1`` : une ligne par monument, index ``reference``, Lambert 93.

    Returns
    -------
    pd.DataFrame
        Index ``reference`` ; colonnes ``emprise_m2`` et ``emprise_source``.
    """
    return pd.DataFrame(
        {
            # Lambert 93 est en mètres : l'aire est en m²
            "emprise_m2": ac1.geometry.area.round(),
            "emprise_source": "Servitude AC1, Géoportail de l'urbanisme, extraite le "
            + ac1["extrait_le"],
        },
        index=ac1.index,
    )


def lignes_monuments(notices: pd.DataFrame, ac1: gpd.GeoDataFrame) -> pd.DataFrame:
    """Assemble les lignes de la table : notice, lien POP, emprise AC1.

    Parameters
    ----------
    notices : pd.DataFrame
        Notices (``lire_notices``).
    ac1 : gpd.GeoDataFrame
        Emprises AC1, index ``reference`` (``sites.lire_ac1``).

    Returns
    -------
    pd.DataFrame
        Colonnes ``MONUMENTS_COLONNES`` : notice, surface protégée, lien POP, date de
        mise à jour.

    Raises
    ------
    ValueError
        Si une notice n'a pas d'emprise AC1.
    """
    sans_emprise = sorted(set(notices["id"]) - set(ac1.index))
    if sans_emprise:
        raise ValueError(f"Notices sans emprise AC1 : {sans_emprise}")
    # Emprise de chaque notice, dans l'ordre des notices
    surfaces = emprises(ac1).loc[notices["id"]].reset_index(drop=True)
    lignes = pd.concat([notices, surfaces], axis=1).assign(
        notice_url=notices["id"].map(lambda reference: POP_NOTICE_URL.format(reference=reference)),
        # « 2026-06-02 » → date ; une date absente reste vide
        mise_a_jour=pd.to_datetime(notices["mise_a_jour"]).dt.date,
    )
    return lignes[list(MONUMENTS_COLONNES)]


def populate_monuments(ac1_path: Path, merimee_csv: Path, db_path: Path) -> int:
    """Aligne la table ``monuments`` sur les Monuments historiques de la table ``sites``.

    Monuments historiques : sites dont l'identifiant est une référence Mérimée (``PA…``). Un
    monument retiré de ``sites`` est retiré d'ici.

    Parameters
    ----------
    ac1_path : Path
        GeoJSON des générateurs AC1.
    merimee_csv : Path
        Export CSV de la base Mérimée.
    db_path : Path
        Base DuckDB (table ``sites`` remplie).

    Returns
    -------
    int
        Nombre de monuments enregistrés.
    """
    conn = init_db(db_path)
    try:
        references = [
            ligne[0]
            for ligne in conn.execute("SELECT id FROM sites WHERE id LIKE 'PA%'").fetchall()
        ]
        lignes = lignes_monuments(lire_notices(merimee_csv, references), lire_ac1(ac1_path))
        supprimer_absents(conn, "monuments", lignes["id"])
        inserer(conn, "monuments", lignes)
    finally:
        conn.close()
    logger.info("Table monuments : %d → %s", len(lignes), db_path)
    return len(lignes)


def main(argv: Sequence[str] | None = None) -> None:
    """Point d'entrée CLI : remplit la table ``monuments``.

    Parameters
    ----------
    argv : Sequence[str] | None
        Arguments de la ligne de commande ; ``None`` pour ``sys.argv``.
    """
    parser = argparse.ArgumentParser(description="Remplit la table `monuments`")
    parser.add_argument("--ac1", type=Path, default=AC1_GEOJSON)
    parser.add_argument("--merimee", type=Path, default=MERIMEE_CSV)
    parser.add_argument("--db", type=Path, default=DB_PATH)
    args = parser.parse_args(argv)

    configure_logging()
    populate_monuments(args.ac1, args.merimee, args.db)


if __name__ == "__main__":
    main()
