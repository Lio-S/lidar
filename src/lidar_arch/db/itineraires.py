"""Table ``itineraires`` : routes antiques supposées, pour la carte et l'agent.

Source : Itiner-e (CC BY 4.0), extrait versionné dans ``ITINERAIRES_CSV``. Table séparée de ``sites`` :
un tracé supposé n'est pas une vérité terrain et ne retire aucun terrain de l'apprentissage.

Usage : ``python -m lidar_arch.db.itineraires`` (après ``python -m lidar_arch.db.images``, qui
remplit ``sources``).
"""

import argparse
from collections.abc import Sequence
from pathlib import Path

from lidar_arch.constants import ITINERAIRES_CSV
from lidar_arch.db.images import inserer, lire_csv, supprimer_absents
from lidar_arch.db.schema import DB_PATH, init_db
from lidar_arch.logging_config import configure_logging, get_logger

logger = get_logger("lidar_arch.db.itineraires")

ITINERAIRES_COLONNES = (
    "id",
    "nom",
    "type",
    "certitude",
    "periode_texte",
    "periode_source",
    "source_id",
    "notes",
    "geometrie_wkt",
)


def populate_itineraires(itineraires_csv: Path, db_path: Path) -> int:
    """Aligne la table ``itineraires`` sur le fichier versionné : ajoute, met à jour, supprime.

    Parameters
    ----------
    itineraires_csv : Path
        Fichier versionné des itinéraires (``itineraires.csv``).
    db_path : Path
        Base DuckDB, créée si besoin.

    Returns
    -------
    int
        Nombre d'itinéraires enregistrés.
    """
    itineraires = lire_csv(itineraires_csv, ITINERAIRES_COLONNES)
    conn = init_db(db_path)
    try:
        supprimer_absents(conn, "itineraires", itineraires["id"])
        inserer(conn, "itineraires", itineraires)
    finally:
        conn.close()
    logger.info("Table itineraires : %d → %s", len(itineraires), db_path)
    return len(itineraires)


def main(argv: Sequence[str] | None = None) -> None:
    """Point d'entrée CLI : remplit la table ``itineraires``.

    Parameters
    ----------
    argv : Sequence[str] | None
        Arguments de la ligne de commande ; ``None`` pour ``sys.argv``.
    """
    parser = argparse.ArgumentParser(description="Remplit la table `itineraires`")
    parser.add_argument("--itineraires", type=Path, default=ITINERAIRES_CSV)
    parser.add_argument("--db", type=Path, default=DB_PATH)
    args = parser.parse_args(argv)

    configure_logging()
    populate_itineraires(args.itineraires, args.db)


if __name__ == "__main__":
    main()
