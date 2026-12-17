"""Doublures partagées par les tests : embeddings, modèle de conversation, outils de l'agent.

Aucun modèle téléchargé ni appelé : les tests tournent sans Ollama ni fastembed (CI).
"""

import json
import zlib
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import LanguageModelInput
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatResult
from langchain_core.runnables import Runnable
from langchain_core.tools import BaseTool, StructuredTool
from pydantic import Field

from lidar_arch.constants import EMBEDDING_DIM
from lidar_arch.db.chunks import populate_chunks
from lidar_arch.db.images import SOURCES_COLONNES, inserer
from lidar_arch.db.schema import init_db
from lidar_arch.rag.embeddings import Vecteurs

# Textes du corpus de test, par identifiant de source
TEXTES = {
    "rempart2001": "Le rempart hellénistique entoure la ville basse. Ses tours carrées gardent la porte.",
    "etang2001": "L'étang de Lavalduc baigne le pied des falaises. Son niveau a beaucoup varié.",
}


class EmbedderLocal:
    """Sac de mots haché, normalisé : des textes qui partagent des mots sont proches."""

    def __init__(self, modele: str = "local") -> None:
        self.modele = modele
        self.textes: list[str] = []

    def passages(self, textes: Sequence[str]) -> Vecteurs:
        self.textes += list(textes)
        vecteurs = np.zeros((len(textes), EMBEDDING_DIM), dtype=np.float32)
        for i, texte in enumerate(textes):
            for mot in texte.lower().split():
                vecteurs[i, zlib.crc32(mot.strip(".,:;'").encode()) % EMBEDDING_DIM] += 1.0
        normes = np.maximum(np.linalg.norm(vecteurs, axis=1, keepdims=True), 1e-9)
        unitaires: Vecteurs = vecteurs / normes
        return unitaires

    def question(self, texte: str) -> Vecteurs:
        vecteur: Vecteurs = self.passages([texte])[0]
        return vecteur


class ModeleScenario(GenericFakeChatModel):
    """Modèle de conversation factice : rend les messages prévus, dans l'ordre.

    ``vus`` garde la conversation reçue à chaque appel ; ``bind_tools`` rend le modèle lui-même.
    """

    vus: list[list[BaseMessage]] = Field(default_factory=list)

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.vus.append(list(messages))
        return super()._generate(messages, stop, run_manager, **kwargs)

    def bind_tools(
        self,
        tools: Sequence[dict[str, Any] | type | Callable[..., Any] | BaseTool],
        *,
        tool_choice: str | None = None,
        **kwargs: Any,
    ) -> Runnable[LanguageModelInput, AIMessage]:
        return self


def scenario(*reponses: AIMessage | str) -> ModeleScenario:
    """Modèle factice qui rend ``reponses`` dans l'ordre."""
    return ModeleScenario(messages=iter(reponses))


def appel(nom: str, **arguments: Any) -> AIMessage:
    """Message du modèle qui appelle un outil."""
    return AIMessage(content="", tool_calls=[{"name": nom, "args": arguments, "id": f"id-{nom}"}])


class OutilFactice:
    """Outil de l'agent qui rend une réponse fixe en JSON et garde les arguments reçus."""

    def __init__(self, nom: str, reponse: Any) -> None:
        self.nom = nom
        self.reponse = reponse
        self.appels: list[dict[str, Any]] = []

    async def __call__(self, **arguments: Any) -> str:
        self.appels.append(arguments)
        return json.dumps(self.reponse, ensure_ascii=False)

    def outil(self) -> StructuredTool:
        """Outil LangChain, au schéma d'arguments libre."""

        async def appeler(**arguments: Any) -> str:
            return await self(**arguments)

        return StructuredTool(
            name=self.nom,
            description=f"Outil factice {self.nom}",
            args_schema={"type": "object", "properties": {}},
            coroutine=appeler,
        )


def base_corpus(dossier: Path) -> Path:
    """Crée une base de test : ``TEXTES`` admis dans le corpus, découpés en passages et indexés."""
    chemin = dossier / "corpus.duckdb"
    textes = dossier / "corpus"
    textes.mkdir()
    lignes = []
    for identifiant, texte in TEXTES.items():
        (textes / f"{identifiant}.txt").write_text(texte, encoding="utf-8")
        lignes.append([identifiant, f"Titre {identifiant}", "A. Auteur", "2001",
                       f"https://example.org/{identifiant}", "CC BY-NC-SA 3.0", True, "vérifiée",
                       "2026-12-01", ""])  # fmt: skip
    sources = pd.DataFrame(lignes, columns=list(SOURCES_COLONNES))
    conn = init_db(chemin)
    inserer(conn, "sources", sources.replace({"": None}).astype({"annee": "Int64"}))
    conn.close()
    populate_chunks(chemin, textes, EmbedderLocal())
    return chemin
