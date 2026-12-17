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
    """Sac de mots haché, normalisé : des textes qui partagent des mots sont proches.

    Parameters
    ----------
    modele : str
        Nom du modèle, enregistré avec les embeddings de la table ``chunks``.
    """

    def __init__(self, modele: str = "local") -> None:
        self.modele = modele
        self.textes: list[str] = []

    def passages(self, textes: Sequence[str]) -> Vecteurs:
        """Calcule les vecteurs des passages et garde les textes reçus dans ``textes``.

        Parameters
        ----------
        textes : Sequence[str]
            Textes des passages.

        Returns
        -------
        Vecteurs
            Tableau (nombre de passages, ``EMBEDDING_DIM``) de vecteurs de norme 1 (nuls
            pour un texte sans mot).
        """
        self.textes += list(textes)
        vecteurs = np.zeros((len(textes), EMBEDDING_DIM), dtype=np.float32)
        for i, texte in enumerate(textes):
            for mot in texte.lower().split():
                vecteurs[i, zlib.crc32(mot.strip(".,:;'").encode()) % EMBEDDING_DIM] += 1.0
        normes = np.maximum(np.linalg.norm(vecteurs, axis=1, keepdims=True), 1e-9)
        unitaires: Vecteurs = vecteurs / normes
        return unitaires

    def question(self, texte: str) -> Vecteurs:
        """Calcule le vecteur d'une question, comme celui d'un passage.

        Parameters
        ----------
        texte : str
            Question.

        Returns
        -------
        Vecteurs
            Vecteur de dimension ``EMBEDDING_DIM``.
        """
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
        """Garde la conversation reçue dans ``vus``, puis rend le message prévu suivant.

        Parameters
        ----------
        messages : list[BaseMessage]
            Conversation envoyée au modèle.
        stop : list[str] | None
            Mots d'arrêt (ignorés).
        run_manager : CallbackManagerForLLMRun | None
            Gestionnaire des rappels de LangChain.
        **kwargs : Any
            Autres options de génération (ignorées).

        Returns
        -------
        ChatResult
            Message prévu suivant.
        """
        self.vus.append(list(messages))
        return super()._generate(messages, stop, run_manager, **kwargs)

    def bind_tools(
        self,
        tools: Sequence[dict[str, Any] | type | Callable[..., Any] | BaseTool],
        *,
        tool_choice: str | None = None,
        **kwargs: Any,
    ) -> Runnable[LanguageModelInput, AIMessage]:
        """Ignore les outils : le scénario fixe déjà les appels d'outils.

        Parameters
        ----------
        tools : Sequence[dict[str, Any] | type | Callable[..., Any] | BaseTool]
            Outils proposés (ignorés).
        tool_choice : str | None
            Outil imposé (ignoré).
        **kwargs : Any
            Autres options (ignorées).

        Returns
        -------
        Runnable[LanguageModelInput, AIMessage]
            Le modèle lui-même.
        """
        return self


def scenario(*reponses: AIMessage | str) -> ModeleScenario:
    """Modèle factice qui rend ``reponses`` dans l'ordre.

    Parameters
    ----------
    *reponses : AIMessage | str
        Messages rendus aux appels successifs du modèle.

    Returns
    -------
    ModeleScenario
        Modèle factice.
    """
    return ModeleScenario(messages=iter(reponses))


def appel(nom: str, **arguments: Any) -> AIMessage:
    """Message du modèle qui appelle un outil.

    Parameters
    ----------
    nom : str
        Nom de l'outil appelé.
    **arguments : Any
        Arguments de l'appel d'outil.

    Returns
    -------
    AIMessage
        Message vide à un appel d'outil, d'identifiant ``id-<nom>``.
    """
    return AIMessage(content="", tool_calls=[{"name": nom, "args": arguments, "id": f"id-{nom}"}])


class OutilFactice:
    """Outil de l'agent qui rend une réponse fixe en JSON et garde les arguments reçus.

    Parameters
    ----------
    nom : str
        Nom de l'outil.
    reponse : Any
        Réponse rendue à chaque appel, sérialisable en JSON.
    """

    def __init__(self, nom: str, reponse: Any) -> None:
        self.nom = nom
        self.reponse = reponse
        self.appels: list[dict[str, Any]] = []

    async def __call__(self, **arguments: Any) -> str:
        """Garde les arguments reçus dans ``appels`` et rend la réponse fixe.

        Parameters
        ----------
        **arguments : Any
            Arguments de l'appel d'outil.

        Returns
        -------
        str
            Réponse sérialisée en JSON.
        """
        self.appels.append(arguments)
        return json.dumps(self.reponse, ensure_ascii=False)

    def outil(self) -> StructuredTool:
        """Outil LangChain, au schéma d'arguments libre.

        Returns
        -------
        StructuredTool
            Outil asynchrone nommé ``nom``, qui appelle cet objet.
        """

        async def appeler(**arguments: Any) -> str:
            """Appelle l'outil factice (une coroutine doit être une fonction).

            Parameters
            ----------
            **arguments : Any
                Arguments de l'appel d'outil.

            Returns
            -------
            str
                Réponse sérialisée en JSON.
            """
            return await self(**arguments)

        return StructuredTool(
            name=self.nom,
            description=f"Outil factice {self.nom}",
            args_schema={"type": "object", "properties": {}},
            coroutine=appeler,
        )


def base_corpus(dossier: Path) -> Path:
    """Crée une base de test : ``TEXTES`` admis dans le corpus, découpés en passages et indexés.

    Parameters
    ----------
    dossier : Path
        Dossier temporaire du test.

    Returns
    -------
    Path
        Base DuckDB aux tables ``sources`` et ``chunks`` remplies.
    """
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
