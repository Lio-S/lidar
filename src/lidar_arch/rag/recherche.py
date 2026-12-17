"""Recherche dans les passages du corpus : plein texte, vectorielle et hybride.

- Plein texte : BM25 de l'extension ``fts`` (mots exacts, noms propres, numéros de figure).
- Vectorielle : similarité cosinus exacte sur ``chunks.embedding`` (sens, reformulations, fautes
  d'OCR). Quelques milliers de passages : un parcours complet prend quelques millisecondes, un
  index approché (HNSW, extension ``vss``) n'apporterait rien.
- Hybride : fusion des deux classements par rang réciproque (RRF), sans pondération à régler.

Chaque résultat porte de quoi citer la source : titre, auteur, année, pages, licence, adresse.

Usage : ``python -m lidar_arch.rag.recherche "question"``.
"""

import argparse
import textwrap
from collections.abc import Sequence
from pathlib import Path

import duckdb
import numpy as np
import numpy.typing as npt
import pandas as pd

from lidar_arch.constants import EMBEDDING_DIM, RAG_PROFONDEUR, RAG_RESULTATS, RRF_K
from lidar_arch.db.schema import DB_PATH
from lidar_arch.rag.embeddings import Embedder, ModeleOuvert

RESULTATS_COLONNES = (
    "id",
    "source_id",
    "titre",
    "auteur",
    "annee",
    "licence",
    "url",
    "imprimee_debut",
    "imprimee_fin",
    "page_debut",
    "page_fin",
    "texte",
    "score",
)
# Caractères du passage affichés par la commande
_EXTRAIT = 400


def plein_texte(
    conn: duckdb.DuckDBPyConnection, question: str, k: int = RAG_PROFONDEUR
) -> list[str]:
    """Classe les passages par BM25 et renvoie les ``k`` premiers (aucun si aucun mot commun).

    BM25 : score plein texte qui compte les mots de la question présents dans le passage, en
    donnant plus de poids aux mots rares du corpus.

    Parameters
    ----------
    conn : duckdb.DuckDBPyConnection
        Connexion à la base DuckDB.
    question : str
        Question ou mots à chercher.
    k : int
        Nombre de passages gardés.

    Returns
    -------
    list[str]
        Identifiants des passages, du meilleur score au moins bon.
    """
    conn.execute("INSTALL fts; LOAD fts")
    # Score vide : aucun mot de la question dans le passage
    lignes = conn.execute(
        "SELECT id FROM (SELECT id, fts_main_chunks.match_bm25(id, ?) AS score FROM chunks) "
        "WHERE score IS NOT NULL ORDER BY score DESC, id LIMIT ?",
        [question, k],
    ).fetchall()
    return [ligne[0] for ligne in lignes]


def vectorielle(
    conn: duckdb.DuckDBPyConnection, vecteur: npt.NDArray[np.float32], k: int = RAG_PROFONDEUR
) -> list[str]:
    """Classe les passages par proximité de sens avec la question et renvoie les ``k`` premiers.

    Proximité : similarité cosinus entre l'embedding du passage et celui de la question. Le calcul
    est exact, sur tous les passages, sans index approché (``DECISIONS.md``, « Recherche RAG »).

    Parameters
    ----------
    conn : duckdb.DuckDBPyConnection
        Connexion à la base DuckDB.
    vecteur : npt.NDArray[np.float32]
        Embedding de la question, de norme 1.
    k : int
        Nombre de passages gardés.

    Returns
    -------
    list[str]
        Identifiants des passages, du plus proche au moins proche.
    """
    # Le vecteur passé en paramètre est converti au type de la colonne pour être comparé
    lignes = conn.execute(
        "SELECT id FROM chunks WHERE embedding IS NOT NULL "
        f"ORDER BY array_cosine_similarity(embedding, CAST(? AS FLOAT[{EMBEDDING_DIM}])) DESC, id "
        "LIMIT ?",
        [vecteur.tolist(), k],
    ).fetchall()
    return [ligne[0] for ligne in lignes]


def fusion_rrf(classements: Sequence[Sequence[str]], k: int = RRF_K) -> list[tuple[str, float]]:
    """Fusionne plusieurs classements par rang réciproque (RRF).

    Score d'un passage : somme de 1 / (k + rang) sur les classements où il figure. Seuls les rangs
    comptent, pas les scores d'origine, qui ne sont pas comparables (BM25 et cosinus) ; un passage
    bien placé dans les deux classements passe devant un passage premier d'un seul.

    Parameters
    ----------
    classements : Sequence[Sequence[str]]
        Classements d'identifiants, du meilleur au moins bon.
    k : int
        Constante du rang réciproque : plus elle est grande, moins les premiers rangs
        pèsent.

    Returns
    -------
    list[tuple[str, float]]
        (identifiant, score), du meilleur au moins bon ; à égalité, par identifiant.
    """
    scores: dict[str, float] = {}
    for classement in classements:
        for rang, identifiant in enumerate(classement, start=1):
            scores[identifiant] = scores.get(identifiant, 0.0) + 1.0 / (k + rang)
    return sorted(scores.items(), key=lambda paire: (-paire[1], paire[0]))


def rechercher(
    conn: duckdb.DuckDBPyConnection,
    question: str,
    embedder: Embedder,
    n: int = RAG_RESULTATS,
    profondeur: int = RAG_PROFONDEUR,
) -> pd.DataFrame:
    """Cherche les passages les plus pertinents pour la question, avec leur source.

    Deux classements, plein texte (mots exacts) et vectoriel (sens), fusionnés par rang
    réciproque : le premier retrouve un nom propre rare, le second une question formulée
    autrement que le texte.

    Parameters
    ----------
    conn : duckdb.DuckDBPyConnection
        Base contenant ``chunks`` (index plein texte construit) et ``sources``.
    question : str
        Question en langage naturel.
    embedder : Embedder
        Le même modèle que celui des passages.
    n : int
        Nombre de passages rendus.
    profondeur : int
        Candidats lus dans chaque classement avant fusion.

    Returns
    -------
    pd.DataFrame
        ``RESULTATS_COLONNES``, du plus pertinent au moins pertinent ; textes admis dans le corpus
        seulement.
    """
    classements = [
        plein_texte(conn, question, profondeur),
        vectorielle(conn, embedder.question(question), profondeur),
    ]
    meilleurs = pd.DataFrame(fusion_rrf(classements)[:n], columns=["id", "score"])
    # Texte, pages et source des passages retenus ; `s.corpus` écarte un texte retiré du corpus
    detail = conn.execute(
        "SELECT c.id, c.source_id, s.titre, s.auteur, s.annee, s.licence, s.url, c.imprimee_debut, "
        "c.imprimee_fin, c.page_debut, c.page_fin, c.texte FROM chunks c "
        "JOIN sources s ON s.id = c.source_id WHERE s.corpus AND list_contains(?, c.id)",
        [meilleurs["id"].tolist()],
    ).df()
    # La jointure garde l'ordre de la fusion
    return meilleurs.merge(detail, on="id")[list(RESULTATS_COLONNES)]


def pages(ligne: pd.Series) -> str:
    """Écrit les pages d'un résultat : imprimées si connues, sinon du fichier ; vide sans pages.

    Parameters
    ----------
    ligne : pd.Series
        Résultat de recherche aux champs ``page_debut``, ``page_fin``, ``imprimee_debut``,
        ``imprimee_fin``.

    Returns
    -------
    str
        « p. 39 », « p. 39-40 », « page du fichier 3 », ou chaîne vide.
    """
    if pd.isna(ligne["page_debut"]):
        return ""
    if pd.notna(ligne["imprimee_debut"]):
        debut, fin, prefixe = int(ligne["imprimee_debut"]), int(ligne["imprimee_fin"]), "p."
    else:
        debut, fin, prefixe = int(ligne["page_debut"]), int(ligne["page_fin"]), "page du fichier"
    return f"{prefixe} {debut}" if debut == fin else f"{prefixe} {debut}-{fin}"


def main(argv: Sequence[str] | None = None) -> None:
    """Point d'entrée CLI : affiche les passages trouvés et leur source.

    Parameters
    ----------
    argv : Sequence[str] | None
        Arguments de la ligne de commande ; ``None`` pour ``sys.argv``.
    """
    parser = argparse.ArgumentParser(description="Recherche dans le corpus RAG")
    parser.add_argument("question")
    parser.add_argument("-n", type=int, default=RAG_RESULTATS)
    parser.add_argument("--db", type=Path, default=DB_PATH)
    args = parser.parse_args(argv)

    conn = duckdb.connect(str(args.db), read_only=True)
    try:
        resultats = rechercher(conn, args.question, ModeleOuvert(), args.n)
    finally:
        conn.close()
    # Pour chaque passage : score, citation et pages, licence et adresse, début du texte
    for _, ligne in resultats.iterrows():
        citation = f"{ligne['auteur']}, {ligne['titre']} ({ligne['annee']})"
        print(f"\n[{ligne['score']:.4f}] " + ", ".join(filter(None, [citation, pages(ligne)])))
        print(f"  {ligne['licence']} — {ligne['url']}")
        print(textwrap.indent(textwrap.fill(ligne["texte"][:_EXTRAIT] + "…", 100), "  "))


if __name__ == "__main__":
    main()
