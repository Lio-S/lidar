"""Table ``chunks`` : passages des textes du corpus RAG, embeddings et index plein texte.

Seuls les textes admis (``sources.corpus``) sont lus, sous ``CORPUS_DIR/<id>.pdf`` ou ``<id>.txt`` :
les autres fichiers du dossier sont ignorés, et un texte admis sans fichier est signalé.

Idempotent : la table est réécrite à chaque lancement, mais un embedding déjà calculé pour le même
texte et le même modèle (empreinte SHA-256) est repris ; seuls les passages nouveaux ou modifiés sont
calculés. L'index plein texte (extension ``fts``, racines françaises, sans accents) est
reconstruit à chaque fois.

Usage : ``python -m lidar_arch.db.chunks``, après ``python -m lidar_arch.db.images`` (table
``sources``). Le modèle d'embeddings est téléchargé au premier lancement (``MODELES_DIR``).
"""

import argparse
import hashlib
from collections.abc import Sequence
from pathlib import Path

import duckdb
import pandas as pd

from lidar_arch.constants import CORPUS_DIR, EMBEDDING_DIM, FTS_STEMMER, MOTS_VIDES
from lidar_arch.db.schema import DB_PATH, init_db
from lidar_arch.logging_config import configure_logging, get_logger
from lidar_arch.rag.decoupage import decouper, lire_document
from lidar_arch.rag.embeddings import Embedder, ModeleOuvert

logger = get_logger("lidar_arch.db.chunks")

# Colonnes lues dans les documents ; `embedding` et `modele` sont ajoutées à l'indexation
PASSAGES_COLONNES = (
    "id",
    "source_id",
    "rang",
    "page_debut",
    "page_fin",
    "imprimee_debut",
    "imprimee_fin",
    "texte",
    "empreinte",
)
EXTENSIONS = (".pdf", ".txt")


def empreinte(texte: str) -> str:
    """Empreinte SHA-256 du texte d'un passage."""
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()


def fichier_du_texte(dossier: Path, source_id: str) -> Path | None:
    """Fichier ``<source_id>.pdf`` ou ``<source_id>.txt`` du dossier, ou None."""
    chemins = [dossier / f"{source_id}{ext}" for ext in EXTENSIONS]
    return next((chemin for chemin in chemins if chemin.is_file()), None)


def passages_du_corpus(
    conn: duckdb.DuckDBPyConnection, dossier: Path
) -> tuple[pd.DataFrame, list[str]]:
    """Passages des textes admis dans le corpus et présents dans le dossier.

    Parameters
    ----------
    conn : duckdb.DuckDBPyConnection
        Base contenant la table ``sources``.
    dossier : Path
        Dossier des textes, nommés d'après l'identifiant de leur source.

    Returns
    -------
    tuple[pd.DataFrame, list[str]]
        Passages (``PASSAGES_COLONNES``), et identifiants des textes admis sans fichier.
    """
    admis = [
        ligne[0]
        for ligne in conn.execute("SELECT id FROM sources WHERE corpus ORDER BY id").fetchall()
    ]
    lignes: list[tuple[object, ...]] = []
    absents: list[str] = []
    for source_id in admis:
        chemin = fichier_du_texte(dossier, source_id)
        if chemin is None:
            absents.append(source_id)
            continue
        lignes += [
            (f"{source_id}:{p.rang:04d}", source_id, p.rang, p.page_debut, p.page_fin)
            + (p.imprimee_debut, p.imprimee_fin, p.texte, empreinte(p.texte))
            for p in decouper(lire_document(chemin))
        ]
    passages = pd.DataFrame(lignes, columns=list(PASSAGES_COLONNES))
    pages = ["page_debut", "page_fin", "imprimee_debut", "imprimee_fin"]
    return passages.astype(dict.fromkeys(pages, "Int64")), absents


def aligner_chunks(
    conn: duckdb.DuckDBPyConnection, passages: pd.DataFrame, embedder: Embedder
) -> int:
    """Réécrit la table ``chunks`` ; embeddings repris s'ils sont connus, calculés sinon.

    Les embeddings sont calculés avant toute écriture : en cas d'erreur, la table reste inchangée.

    Returns
    -------
    int
        Nombre d'embeddings calculés.
    """
    connus: dict[str, list[float]] = dict(
        conn.execute(
            "SELECT empreinte, embedding FROM chunks WHERE modele = ?", [embedder.modele]
        ).fetchall()
    )
    nouveaux = passages.loc[~passages["empreinte"].isin(list(connus))].drop_duplicates("empreinte")
    vecteurs = embedder.passages(nouveaux["texte"].tolist())
    connus.update(zip(nouveaux["empreinte"], vecteurs.tolist(), strict=True))
    lignes = passages.assign(embedding=passages["empreinte"].map(connus), modele=embedder.modele)
    conn.execute("DELETE FROM chunks")
    conn.register("lignes_chunks", lignes)
    colonnes = ", ".join(PASSAGES_COLONNES)
    conn.execute(
        f"INSERT INTO chunks ({colonnes}, embedding, modele) "
        f"SELECT {colonnes}, CAST(embedding AS FLOAT[{EMBEDDING_DIM}]), modele FROM lignes_chunks"
    )
    conn.unregister("lignes_chunks")
    return len(nouveaux)


def indexer_plein_texte(conn: duckdb.DuckDBPyConnection) -> None:
    """(Re)construit l'index plein texte de ``chunks`` : racines françaises, sans accents, mots vides retirés."""
    conn.execute("INSTALL fts; LOAD fts")
    conn.execute("CREATE OR REPLACE TABLE mots_vides (sw VARCHAR)")
    conn.executemany("INSERT INTO mots_vides VALUES (?)", [(mot,) for mot in MOTS_VIDES])
    conn.execute(
        f"PRAGMA create_fts_index('chunks', 'id', 'texte', stemmer='{FTS_STEMMER}', "
        "stopwords='mots_vides', strip_accents=1, lower=1, overwrite=1)"
    )


def type_embedding(conn: duckdb.DuckDBPyConnection) -> str | None:
    """Type de la colonne ``chunks.embedding`` (ex. ``FLOAT[384]``), ou None sans table."""
    ligne = conn.execute(
        "SELECT data_type FROM information_schema.columns "
        "WHERE table_name = 'chunks' AND column_name = 'embedding'"
    ).fetchone()
    return str(ligne[0]) if ligne else None


def populate_chunks(db_path: Path, dossier: Path, embedder: Embedder) -> int:
    """Remplit la table ``chunks`` et son index plein texte depuis les textes du corpus.

    Si la dimension des vecteurs a changé (autre modèle), la table, dérivée, est recréée.

    Returns
    -------
    int
        Nombre de passages enregistrés.
    """
    conn = init_db(db_path)
    if type_embedding(conn) != f"FLOAT[{EMBEDDING_DIM}]":
        logger.info("Dimension des embeddings changée : table chunks recréée")
        conn.execute("DROP TABLE chunks")
        conn.close()
        conn = init_db(db_path)
    try:
        passages, absents = passages_du_corpus(conn, dossier)
        calcules = aligner_chunks(conn, passages, embedder)
        indexer_plein_texte(conn)
    finally:
        conn.close()
    logger.info(
        "Table chunks : %d passages de %d textes, %d embeddings calculés (%s) → %s",
        len(passages),
        passages["source_id"].nunique(),
        calcules,
        embedder.modele,
        db_path,
    )
    if absents:
        logger.warning(
            "%d textes admis sans fichier dans %s : %s", len(absents), dossier, ", ".join(absents)
        )
    return len(passages)


def main(argv: Sequence[str] | None = None) -> None:
    """Point d'entrée CLI."""
    parser = argparse.ArgumentParser(
        description="Remplit la table `chunks` (passages du corpus RAG)"
    )
    parser.add_argument("--corpus", type=Path, default=CORPUS_DIR)
    parser.add_argument("--db", type=Path, default=DB_PATH)
    args = parser.parse_args(argv)

    configure_logging()
    populate_chunks(args.db, args.corpus, ModeleOuvert())


if __name__ == "__main__":
    main()
