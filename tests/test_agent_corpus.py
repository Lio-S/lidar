"""Tests de l'outil de l'agent sur le corpus : passages et sources, par la fonction et par MCP."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import anyio
import duckdb
import pytest
from mcp import Client
from mcp.types import CallToolResult

from lidar_arch.agent import serveur as module_serveur
from lidar_arch.agent.outils_corpus import Passages, chercher_passages
from lidar_arch.agent.serveur import creer_serveur
from tests.factices import EmbedderLocal, base_corpus


@pytest.fixture
def db(tmp_path: Path) -> Path:
    """Base : deux textes admis dans le corpus, découpés en passages et indexés."""
    return base_corpus(tmp_path)


@pytest.fixture
def conn(db: Path) -> Iterator[duckdb.DuckDBPyConnection]:
    connexion = duckdb.connect(str(db), read_only=True)
    yield connexion
    connexion.close()


def test_chercher_passages_rend_passages_et_sources(conn: duckdb.DuckDBPyConnection) -> None:
    resultat = chercher_passages(conn, EmbedderLocal(), "les tours du rempart", 1)
    assert [p.source_id for p in resultat.passages] == ["rempart2001"]
    assert resultat.passages[0].pages is None  # texte brut : pas de pages
    assert "tours carrées" in resultat.passages[0].texte
    assert [(s.id, s.licence, s.statut) for s in resultat.sources] == [
        ("rempart2001", "CC BY-NC-SA 3.0", "vérifiée")
    ]


def test_chercher_passages_question_vide(conn: duckdb.DuckDBPyConnection) -> None:
    with pytest.raises(ValueError, match="Question vide"):
        chercher_passages(conn, EmbedderLocal(), "  ", 3)


def _appeler(serveur: Any, arguments: dict[str, Any]) -> CallToolResult:
    """Appelle ``chercher_passages`` par un client MCP en mémoire."""

    async def session() -> CallToolResult:
        async with Client(serveur) as client:
            return await client.call_tool("chercher_passages", arguments)

    return anyio.run(session)


def test_serveur_chercher_passages(db: Path) -> None:
    resultat = _appeler(creer_serveur(db, EmbedderLocal()), {"question": "étang de Lavalduc"})
    assert not resultat.is_error and resultat.structured_content is not None
    passages = Passages.model_validate(resultat.structured_content)
    assert passages.passages[0].source_id == "etang2001"


def test_serveur_charge_le_modele_au_premier_appel_seulement(
    db: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    charges: list[EmbedderLocal] = []

    def charger() -> EmbedderLocal:
        charges.append(EmbedderLocal())
        return charges[-1]

    monkeypatch.setattr(module_serveur, "ModeleOuvert", charger)
    serveur = creer_serveur(db)
    assert charges == []  # rien de chargé à la création

    async def deux_appels() -> None:
        async with Client(serveur) as client:
            for question in ("rempart", "étang"):
                await client.call_tool("chercher_passages", {"question": question})

    anyio.run(deux_appels)
    assert len(charges) == 1


def test_serveur_question_vide_lisible_par_le_modele(db: Path) -> None:
    resultat = _appeler(creer_serveur(db, EmbedderLocal()), {"question": ""})
    assert resultat.is_error
    assert "Question vide" in str(resultat.content)
