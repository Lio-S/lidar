"""Interroge l'agent en local : question libre, ou point de la carte en Lambert 93.

Le serveur MCP ``lidar-arch`` est lancé en sous-processus (stdio) ; le modèle est celui d'Ollama,
dans le conteneur de ``docker/ollama.sh`` (``DECISIONS.md``, « Modèle local »).

Traces : la commande refuse de démarrer si LangSmith est activé (variable ``LANGSMITH_TRACING``) :
les questions, les coordonnées et les résultats des outils partiraient hors du poste
(``DECISIONS.md``, « Traces de l'agent »). Le journal donne le nombre d'appels du modèle, les outils
appelés, les réécritures, les tokens et la durée ; jamais la question ni les coordonnées.

Usage :
``python -m lidar_arch.agent.repondre "Que sait-on du rempart de Saint-Blaise ?"``
``python -m lidar_arch.agent.repondre --point X Y [--rayon 200]``
"""

import argparse
import logging
import os
import sys
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any, cast

import anyio
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langchain_ollama import ChatOllama
from langsmith.utils import tracing_is_enabled
from mcp import Client, StdioServerParameters
from mcp.client.stdio import stdio_client

from lidar_arch.agent import serveur as module_serveur
from lidar_arch.agent.adaptateur import outils_langchain
from lidar_arch.agent.graphe import EtatAgent, Point, construire_graphe, entree
from lidar_arch.constants import (
    AGENT_RAYON_CLIC_M,
    LLM_TEMPERATURE,
    OLLAMA_CONTEXTE,
    OLLAMA_MODELE,
    OLLAMA_URL,
)
from lidar_arch.db.schema import DB_PATH
from lidar_arch.logging_config import configure_logging

logger = logging.getLogger(__name__)


def verifier_traces_locales() -> None:
    """Refuse de continuer si LangSmith est activé : ses traces partent hors du poste.

    Raises
    ------
    RuntimeError
        Si le traçage LangSmith est activé par l'environnement.
    """
    if tracing_is_enabled():
        raise RuntimeError(
            "LangSmith est activé (LANGSMITH_TRACING ou LANGCHAIN_TRACING_V2) : les traces de "
            "l'agent partiraient hors du poste. Désactiver la variable."
        )


def modele_local() -> ChatOllama:
    """Modèle local servi par Ollama, contexte et température de ``constants``.

    Returns
    -------
    ChatOllama
        Client de ``OLLAMA_MODELE`` à ``OLLAMA_URL``.
    """
    return ChatOllama(
        model=OLLAMA_MODELE,
        base_url=OLLAMA_URL,
        num_ctx=OLLAMA_CONTEXTE,
        temperature=LLM_TEMPERATURE,
    )


def serveur_stdio(db_path: Path) -> StdioServerParameters:
    """Paramètres de lancement du serveur MCP en sous-processus, avec le même Python.

    Parameters
    ----------
    db_path : Path
        Base DuckDB ouverte par le serveur.

    Returns
    -------
    StdioServerParameters
        Commande ``python -m lidar_arch.agent.serveur --db …`` et environnement courant.
    """
    return StdioServerParameters(
        command=sys.executable,
        args=["-m", module_serveur.__name__, "--db", str(db_path)],
        env=dict(os.environ),
    )


async def interroger(
    cible: Any, modele: BaseChatModel, question: str | None, point: Point | None
) -> EtatAgent:
    """Ouvre une session MCP, construit l'agent et le lance sur la question ou le point.

    Parameters
    ----------
    cible : Any
        Ce que ``mcp.Client`` sait joindre : transport stdio ou serveur en mémoire.
    modele : BaseChatModel
        Modèle de conversation capable d'appeler des outils.
    question : str | None
        Question libre.
    point : Point | None
        Point cliqué.

    Returns
    -------
    EtatAgent
        État final : conversation, compteurs et ``reponse``.
    """
    async with Client(cible) as client:
        outils = await outils_langchain(client)
        graphe = construire_graphe(modele, outils)
        etat = cast(EtatAgent, await graphe.ainvoke(entree(question, point, client.instructions)))
        return etat


def journaliser(etat: EtatAgent, duree_s: float) -> None:
    """Résume l'exécution dans le journal, sans question ni arguments d'outils.

    Parameters
    ----------
    etat : EtatAgent
        État final du graphe.
    duree_s : float
        Durée de l'exécution (s).
    """
    messages = etat["messages"]
    outils = [m.name for m in messages if isinstance(m, ToolMessage)]
    usages = [m.usage_metadata for m in messages if isinstance(m, AIMessage) and m.usage_metadata]
    reponse = etat["reponse"]
    logger.info(
        "Agent : %d appels du modèle, outils %s, %d réécriture(s), %d tokens lus, %d écrits, "
        "%.1f s, %s",
        sum(isinstance(m, AIMessage) for m in messages),
        outils,
        etat["essais"],
        sum(u["input_tokens"] for u in usages),
        sum(u["output_tokens"] for u in usages),
        duree_s,
        "refus"
        if reponse is None or reponse.refus
        else f"{len(reponse.sources)} source(s) citée(s)",
    )


def main(argv: Sequence[str] | None = None) -> None:
    """Point d'entrée CLI : affiche la réponse de l'agent en Markdown.

    Parameters
    ----------
    argv : Sequence[str] | None
        Arguments de la ligne de commande ; ``None`` pour ``sys.argv``.
    """
    parser = argparse.ArgumentParser(description="Interroge l'agent avec le modèle local")
    parser.add_argument("question", nargs="?", help="Question libre")
    parser.add_argument("--point", nargs=2, type=float, metavar=("X", "Y"), help="Lambert 93")
    parser.add_argument("--rayon", type=float, default=AGENT_RAYON_CLIC_M, help="mètres")
    parser.add_argument("--db", type=Path, default=DB_PATH)
    args = parser.parse_args(argv)
    if not args.question and args.point is None:
        parser.error("donner une question ou --point X Y")

    configure_logging()
    verifier_traces_locales()
    point = Point(args.point[0], args.point[1], args.rayon) if args.point else None
    debut = time.perf_counter()
    etat = anyio.run(
        interroger, stdio_client(serveur_stdio(args.db)), modele_local(), args.question, point
    )
    journaliser(etat, time.perf_counter() - debut)
    reponse = etat["reponse"]
    print(reponse.markdown() if reponse is not None else "")


if __name__ == "__main__":
    main()
