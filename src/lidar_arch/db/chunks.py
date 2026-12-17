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
    """Calcule l'empreinte SHA-256 du texte d'un passage, qui reconnaît un passage inchangé.

    Parameters
    ----------
    texte : str
        Texte du passage.

    Returns
    -------
    str
        Empreinte hexadécimale (64 caractères).
    """
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()


def fichier_du_texte(dossier: Path, source_id: str) -> Path | None:
    """Cherche le fichier ``<source_id>.pdf`` ou ``<source_id>.txt`` ; None s'il manque.

    Parameters
    ----------
    dossier : Path
        Dossier des textes du corpus.
    source_id : str
        Identifiant de la source.

    Returns
    -------
    Path | None
        Fichier du texte, le PDF d'abord ; ``None`` si aucun des deux n'existe.
    """
    # Le PDF d'abord, s'il y a les deux
    chemins = [dossier / f"{source_id}{ext}" for ext in EXTENSIONS]
    return next((chemin for chemin in chemins if chemin.is_file()), None)


def passages_du_corpus(
    conn: duckdb.DuckDBPyConnection, dossier: Path
) -> tuple[pd.DataFrame, list[str]]:
    """Découpe en passages les textes admis dans le corpus et présents dans le dossier.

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
        # Identifiant d'un passage : source et rang sur 4 chiffres (« gallia2026:0012 »)
        lignes += [
            (f"{source_id}:{p.rang:04d}", source_id, p.rang, p.page_debut, p.page_fin)
            + (p.imprimee_debut, p.imprimee_fin, p.texte, empreinte(p.texte))
            for p in decouper(lire_document(chemin))
        ]
    passages = pd.DataFrame(lignes, columns=list(PASSAGES_COLONNES))
    # Pages en entiers qui acceptent le vide : un texte brut n'a pas de pages
    pages = ["page_debut", "page_fin", "imprimee_debut", "imprimee_fin"]
    return passages.astype(dict.fromkeys(pages, "Int64")), absents


def aligner_chunks(
    conn: duckdb.DuckDBPyConnection, passages: pd.DataFrame, embedder: Embedder
) -> int:
    """Réécrit la table ``chunks`` : embeddings repris s'ils sont connus, calculés sinon.

    Les embeddings sont calculés avant toute écriture : en cas d'erreur, la table reste inchangée.

    Parameters
    ----------
    conn : duckdb.DuckDBPyConnection
        Connexion à la base DuckDB.
    passages : pd.DataFrame
        Passages du corpus (``PASSAGES_COLONNES``, ``passages_du_corpus``).
    embedder : Embedder
        Modèle d'embeddings des passages.

    Returns
    -------
    int
        Nombre d'embeddings calculés.
    """
    # Embeddings déjà calculés par ce modèle, par empreinte du texte
    connus: dict[str, list[float]] = dict(
        conn.execute(
            "SELECT empreinte, embedding FROM chunks WHERE modele = ?", [embedder.modele]
        ).fetchall()
    )
    # Passages sans embedding connu ; un texte présent deux fois n'est calculé qu'une fois
    nouveaux = passages.loc[~passages["empreinte"].isin(list(connus))].drop_duplicates("empreinte")
    vecteurs = embedder.passages(nouveaux["texte"].tolist())
    connus.update(zip(nouveaux["empreinte"], vecteurs.tolist(), strict=True))
    # Chaque passage reçoit l'embedding de son empreinte
    lignes = passages.assign(embedding=passages["empreinte"].map(connus), modele=embedder.modele)
    conn.execute("DELETE FROM chunks")
    # Insertion depuis le DataFrame, vu comme une table par DuckDB (`register`) ; la liste de
    # flottants devient un tableau de taille fixe (CAST)
    conn.register("lignes_chunks", lignes)
    colonnes = ", ".join(PASSAGES_COLONNES)
    conn.execute(
        f"INSERT INTO chunks ({colonnes}, embedding, modele) "
        f"SELECT {colonnes}, CAST(embedding AS FLOAT[{EMBEDDING_DIM}]), modele FROM lignes_chunks"
    )
    conn.unregister("lignes_chunks")
    return len(nouveaux)


def indexer_plein_texte(conn: duckdb.DuckDBPyConnection) -> None:
    """Reconstruit l'index plein texte de ``chunks``, interrogé par BM25 (``rag.recherche``).

    Les mots sont réduits à leur racine française (« remparts » → « rempart »), sans accents ni
    majuscules ; les mots vides (``MOTS_VIDES`` : « le », « de »…) ne sont pas indexés.

    Parameters
    ----------
    conn : duckdb.DuckDBPyConnection
        Connexion à la base DuckDB.
    """
    conn.execute("INSTALL fts; LOAD fts")
    # L'extension lit les mots vides dans une table
    conn.execute("CREATE OR REPLACE TABLE mots_vides (sw VARCHAR)")
    conn.executemany("INSERT INTO mots_vides VALUES (?)", [(mot,) for mot in MOTS_VIDES])
    conn.execute(
        f"PRAGMA create_fts_index('chunks', 'id', 'texte', stemmer='{FTS_STEMMER}', "
        "stopwords='mots_vides', strip_accents=1, lower=1, overwrite=1)"
    )


def type_embedding(conn: duckdb.DuckDBPyConnection) -> str | None:
    """Lit le type de la colonne ``chunks.embedding`` (ex. ``FLOAT[384]``) ; None sans table.

    La taille du tableau est la dimension des vecteurs : elle change avec le modèle.

    Parameters
    ----------
    conn : duckdb.DuckDBPyConnection
        Connexion à la base DuckDB.

    Returns
    -------
    str | None
        Type DuckDB de la colonne, ou ``None`` si la table ``chunks`` n'existe pas.
    """
    ligne = conn.execute(
        "SELECT data_type FROM information_schema.columns "
        "WHERE table_name = 'chunks' AND column_name = 'embedding'"
    ).fetchone()
    return str(ligne[0]) if ligne else None


def populate_chunks(db_path: Path, dossier: Path, embedder: Embedder) -> int:
    """Remplit la table ``chunks`` et son index plein texte à partir des textes du corpus.

    Si la dimension des vecteurs a changé (autre modèle), la table, dérivée, est recréée.

    Parameters
    ----------
    db_path : Path
        Base DuckDB, créée si besoin (table ``sources`` remplie).
    dossier : Path
        Dossier des textes du corpus.
    embedder : Embedder
        Modèle d'embeddings des passages.

    Returns
    -------
    int
        Nombre de passages enregistrés.
    """
    conn = init_db(db_path)
    # La colonne a une taille fixe : un modèle d'une autre dimension impose de recréer la table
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
    """Point d'entrée CLI : remplit la table ``chunks`` avec le modèle ouvert d'embeddings.

    Parameters
    ----------
    argv : Sequence[str] | None
        Arguments de la ligne de commande ; ``None`` pour ``sys.argv``.
    """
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
