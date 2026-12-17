"""Tables ``sources`` et ``images`` : documents cités, photos, plans, cartes et dessins.

Deux fichiers versionnés, une ligne par enregistrement :

- ``SOURCES_CSV`` : registre des sources (titre, auteur, adresse, licence, date de vérification) ;
- ``IMAGES_CSV`` : **métadonnées** des images (lieu, sujet, type, légende, année, auteur, source,
  adresses, licence). Les fichiers sous droits restent hors de Git.

Une image est rattachée au lieu le plus précis connu : un site de la table ``sites``, sinon une
commune (code INSEE), sinon le département seul, pour une image qui couvre plusieurs communes
(étang, carte régionale). Commune et département sont renseignés aussi pour les images de site.

``affichable`` est déduit de la licence : une image sous licence libre (``LICENCES_LIBRES``) est
montrée dans la vitrine avec son auteur et sa source, les autres par un lien vers leur page.

Idempotent : une ligne déjà présente est mise à jour, une ligne retirée du fichier est supprimée.

Usage : ``python -m lidar_arch.db.images`` (après ``python -m lidar_arch.db.sites``).
"""

import argparse
from collections.abc import Sequence
from pathlib import Path

import duckdb
import pandas as pd

from lidar_arch.constants import IMAGES_CSV, LICENCES_LIBRES, LICENCES_LIEN_SEUL, SOURCES_CSV
from lidar_arch.db.schema import DB_PATH, init_db
from lidar_arch.logging_config import configure_logging, get_logger

logger = get_logger("lidar_arch.db.images")

# Colonnes des tables, dans l'ordre d'insertion
SOURCES_COLONNES = (
    "id",
    "titre",
    "auteur",
    "annee",
    "url",
    "licence",
    "corpus",
    "statut",
    "verifiee_le",
    "remarque",
)
# `affichable` est calculée, les autres colonnes sont lues
IMAGES_COLONNES = (
    "id",
    "site_id",
    "commune",
    "departement",
    "sujet",
    "type",
    "legende",
    "annee",
    "auteur",
    "source_id",
    "repere",
    "page_url",
    "image_url",
    "licence",
    "affichable",
    "consulte_le",
)


def lire_csv(chemin: Path, colonnes: Sequence[str]) -> pd.DataFrame:
    """Lit un fichier versionné en texte et vérifie qu'il a exactement les colonnes attendues.

    Parameters
    ----------
    chemin : Path
        Fichier CSV versionné.
    colonnes : Sequence[str]
        Colonnes attendues, dans l'ordre.

    Returns
    -------
    pd.DataFrame
        Lignes du fichier, toutes les valeurs en texte.

    Raises
    ------
    ValueError
        Si les colonnes du fichier ne sont pas ``colonnes``, dans cet ordre.
    """
    # Tout en texte : pandas ne devine aucun type (un code « 01 » garde son zéro)
    lignes = pd.read_csv(chemin, dtype=str)
    if list(lignes.columns) != list(colonnes):
        raise ValueError(f"{chemin} : colonnes {list(lignes.columns)}, attendues {list(colonnes)}")
    return lignes


def lire_sources(chemin: Path) -> pd.DataFrame:
    """Lit le registre des sources (``SOURCES_COLONNES``) : année en entier, ``corpus`` en booléen.

    Parameters
    ----------
    chemin : Path
        Registre des sources (``sources.csv``).

    Returns
    -------
    pd.DataFrame
        Colonnes ``SOURCES_COLONNES`` ; ``annee`` en ``Int64``, ``corpus`` en booléen.

    Raises
    ------
    ValueError
        Si les colonnes du fichier ne sont pas celles attendues.
    """
    sources = lire_csv(chemin, SOURCES_COLONNES).astype({"annee": "Int64"})
    sources["corpus"] = sources["corpus"].map({"oui": True, "non": False})  # texte admis au RAG
    return sources


def lire_images(chemin: Path) -> pd.DataFrame:
    """Lit les images du fichier versionné et déduit ``affichable`` de leur licence.

    Parameters
    ----------
    chemin : Path
        Fichier des images (``images.csv``).

    Returns
    -------
    pd.DataFrame
        Colonnes ``IMAGES_COLONNES`` ; ``affichable`` vrai pour une licence libre.

    Raises
    ------
    ValueError
        Si les colonnes ne sont pas celles attendues, ou si une licence est inconnue.
    """
    # `affichable` est calculée, jamais saisie dans le fichier
    lues = [col for col in IMAGES_COLONNES if col != "affichable"]
    images = lire_csv(chemin, lues).astype({"annee": "Int64"})
    # Une licence doit être classée (libre ou lien seul) avant qu'une image puisse l'utiliser
    inconnues = set(images["licence"]) - {*LICENCES_LIBRES, *LICENCES_LIEN_SEUL}
    if inconnues:
        raise ValueError(f"{chemin} : licences inconnues {sorted(map(str, inconnues))}")
    # Licence libre : image montrée avec son auteur et sa licence ; sinon, lien vers sa page
    images["affichable"] = images["licence"].isin(list(LICENCES_LIBRES))
    return images[list(IMAGES_COLONNES)]


def supprimer_absents(conn: duckdb.DuckDBPyConnection, table: str, ids: pd.Series) -> None:
    """Supprime les lignes dont l'identifiant n'est plus dans le fichier.

    Parameters
    ----------
    conn : duckdb.DuckDBPyConnection
        Connexion à la base DuckDB.
    table : str
        Table à aligner (``sources`` ou ``images``).
    ids : pd.Series
        Identifiants lus dans le fichier.
    """
    # `list_contains(?, id)` : l'identifiant est-il dans la liste lue dans le fichier ?
    conn.execute(f"DELETE FROM {table} WHERE NOT list_contains(?, id)", [ids.tolist()])


def inserer(conn: duckdb.DuckDBPyConnection, table: str, lignes: pd.DataFrame) -> None:
    """Insère les lignes, ou met à jour celles déjà présentes (même id).

    Parameters
    ----------
    conn : duckdb.DuckDBPyConnection
        Connexion à la base DuckDB.
    table : str
        Table cible (``sources`` ou ``images``).
    lignes : pd.DataFrame
        Lignes aux colonnes de la table, dont ``id``.
    """
    if lignes.empty:
        return
    colonnes = list(lignes.columns)
    # ON CONFLICT : ligne déjà présente (même id) → toutes ses colonnes sauf l'id remplacées
    maj = ", ".join(f"{col} = excluded.{col}" for col in colonnes if col != "id")
    sql = (
        f"INSERT INTO {table} ({', '.join(colonnes)}) VALUES ({', '.join('?' * len(colonnes))}) "
        f"ON CONFLICT (id) DO UPDATE SET {maj}"
    )
    # Valeurs manquantes de pandas (NaN, <NA>) → None, écrit NULL par DuckDB
    valeurs = lignes.astype(object).where(lignes.notna(), None)
    conn.executemany(sql, valeurs.to_numpy().tolist())


def aligner_tables(
    conn: duckdb.DuckDBPyConnection, sources: pd.DataFrame, images: pd.DataFrame
) -> None:
    """Aligne les deux tables sur les fichiers : ajoute, met à jour, supprime les absents.

    Parameters
    ----------
    conn : duckdb.DuckDBPyConnection
        Connexion à la base DuckDB.
    sources : pd.DataFrame
        Registre des sources (``lire_sources``).
    images : pd.DataFrame
        Images (``lire_images``).
    """
    # Ordre imposé par la clé étrangère images → sources : une source encore citée par une
    # image ne peut pas être supprimée, une image ne peut pas citer une source pas encore écrite
    supprimer_absents(conn, "images", images["id"])
    supprimer_absents(conn, "sources", sources["id"])
    inserer(conn, "sources", sources)
    inserer(conn, "images", images)


def images_du_site(conn: duckdb.DuckDBPyConnection, site_id: str) -> pd.DataFrame:
    """Lit les images d'un site et le titre de leur source : affichables d'abord, puis par sujet.

    Parameters
    ----------
    conn : duckdb.DuckDBPyConnection
        Base contenant les tables ``images`` et ``sources``.
    site_id : str
        Identifiant de la table ``sites``.

    Returns
    -------
    pd.DataFrame
        Colonnes de ``images`` sauf ``site_id``, plus ``source`` (titre) ; vide si aucune image.
    """
    colonnes = [f"i.{col}" for col in IMAGES_COLONNES if col != "site_id"]
    return conn.execute(
        f"SELECT {', '.join(colonnes)}, s.titre AS source "
        "FROM images i JOIN sources s ON s.id = i.source_id WHERE i.site_id = ? "
        "ORDER BY i.affichable DESC, i.sujet, i.annee NULLS LAST, i.id",
        [site_id],
    ).df()


def images_de_contexte(
    conn: duckdb.DuckDBPyConnection, commune: str, departement: str
) -> pd.DataFrame:
    """Lit les images sans site d'une commune, puis celles qui couvrent tout le département.

    Parameters
    ----------
    conn : duckdb.DuckDBPyConnection
        Base contenant les tables ``images`` et ``sources``.
    commune : str
        Code INSEE de la commune.
    departement : str
        Code du département de la commune.

    Returns
    -------
    pd.DataFrame
        Colonnes de ``images`` sauf ``site_id``, plus ``source`` (titre) ; vide si aucune image.
        Dans chaque lieu, les affichables d'abord, puis par sujet et par année.
    """
    colonnes = [f"i.{col}" for col in IMAGES_COLONNES if col != "site_id"]
    return conn.execute(
        f"SELECT {', '.join(colonnes)}, s.titre AS source "
        "FROM images i JOIN sources s ON s.id = i.source_id WHERE i.site_id IS NULL "
        "AND (i.commune = ? OR (i.commune IS NULL AND i.departement = ?)) "
        "ORDER BY i.commune NULLS LAST, i.affichable DESC, i.sujet, i.annee NULLS LAST, i.id",
        [commune, departement],
    ).df()


def populate_images(sources_csv: Path, images_csv: Path, db_path: Path) -> int:
    """Remplit les tables ``sources`` et ``images`` à partir des fichiers versionnés.

    Parameters
    ----------
    sources_csv : Path
        Registre des sources.
    images_csv : Path
        Fichier des images.
    db_path : Path
        Base DuckDB, créée si besoin.

    Returns
    -------
    int
        Nombre d'images enregistrées.
    """
    sources, images = lire_sources(sources_csv), lire_images(images_csv)
    conn = init_db(db_path)
    try:
        aligner_tables(conn, sources, images)
    finally:
        conn.close()
    logger.info(
        "Tables sources (%d) et images (%d, dont %d affichables, %d sites) → %s",
        len(sources),
        len(images),
        images["affichable"].sum(),
        images["site_id"].nunique(),
        db_path,
    )
    return len(images)


def main(argv: Sequence[str] | None = None) -> None:
    """Point d'entrée CLI : remplit les tables ``sources`` et ``images``.

    Parameters
    ----------
    argv : Sequence[str] | None
        Arguments de la ligne de commande ; ``None`` pour ``sys.argv``.
    """
    parser = argparse.ArgumentParser(description="Remplit les tables `sources` et `images`")
    parser.add_argument("--sources", type=Path, default=SOURCES_CSV)
    parser.add_argument("--images", type=Path, default=IMAGES_CSV)
    parser.add_argument("--db", type=Path, default=DB_PATH)
    args = parser.parse_args(argv)

    configure_logging()
    populate_images(args.sources, args.images, args.db)


if __name__ == "__main__":
    main()
