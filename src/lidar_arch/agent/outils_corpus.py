"""Outil de l'agent sur le corpus : passages des textes qui répondent à une question.

- ``chercher_passages`` : cherche dans les passages du corpus (articles, notices, pages
  Wikipédia) ceux qui répondent à une question, par la recherche hybride de ``rag.recherche`` ;
  rend chaque passage avec ses pages, et la source de chaque passage (licence, adresse, statut).

Lecture seule des tables ``chunks`` et ``sources`` ; seuls les textes admis dans le corpus sont
lus. Les passages sont cités par l'identifiant de leur source : l'agent vérifie ensuite que chaque
citation de sa réponse désigne une source rendue par un outil (``agent.citations``).
"""

import duckdb
from pydantic import BaseModel, Field

from lidar_arch.agent.outils_sites import COLONNES_SOURCE, SourceDocument, enregistrements
from lidar_arch.rag.embeddings import Embedder
from lidar_arch.rag.recherche import pages, rechercher

# --- Réponses des outils (schémas publiés par le serveur MCP) -------------------------------------


class Passage(BaseModel):
    """Extrait d'un texte du corpus."""

    source_id: str = Field(description="Identifiant de la source, à citer entre crochets")
    pages: str | None = Field(description="Pages imprimées, sinon du fichier ; vide : sans pages")
    texte: str


class Passages(BaseModel):
    """Passages trouvés et leurs sources."""

    passages: list[Passage] = Field(description="Du plus pertinent au moins pertinent")
    sources: list[SourceDocument] = Field(description="Source de chaque passage")


# --- Outils de l'agent : une fonction par outil MCP, enregistrée dans agent/serveur.py ------------


def chercher_passages(
    conn: duckdb.DuckDBPyConnection, embedder: Embedder, question: str, n: int
) -> Passages:
    """Outil MCP ``chercher_passages``.

    Cherche les ``n`` passages du corpus les plus pertinents pour une question.

    Parameters
    ----------
    conn : duckdb.DuckDBPyConnection
        Base contenant ``chunks`` (index plein texte construit) et ``sources``.
    embedder : Embedder
        Le modèle d'embeddings des passages.
    question : str
        Question en langage naturel.
    n : int
        Nombre maximal de passages.

    Returns
    -------
    Passages
        Passages du plus pertinent au moins pertinent, et leurs sources par identifiant.

    Raises
    ------
    ValueError
        Si la question est vide.
    """
    if not question.strip():
        raise ValueError("Question vide : donner des mots ou une phrase à chercher")
    resultats = rechercher(conn, question, embedder, n)
    passages = [
        Passage(source_id=ligne["source_id"], pages=pages(ligne) or None, texte=ligne["texte"])
        for _, ligne in resultats.iterrows()
    ]
    sources = conn.execute(
        f"SELECT {', '.join(COLONNES_SOURCE)} FROM sources WHERE list_contains(?, id) ORDER BY id",
        [resultats["source_id"].unique().tolist()],
    ).df()
    return Passages.model_validate({"passages": passages, "sources": enregistrements(sources)})
