"""Tests de l'adaptateur : outils du serveur MCP présentés comme outils LangChain."""

import json
from pathlib import Path

import anyio
import pytest
from langchain_core.messages import ToolMessage
from mcp import Client
from mcp.types import CallToolResult, TextContent

from lidar_arch.agent.adaptateur import outils_langchain, texte_du_resultat
from lidar_arch.agent.serveur import creer_serveur
from lidar_arch.db.schema import init_db
from tests.factices import EmbedderLocal


@pytest.fixture
def db(tmp_path: Path) -> Path:
    """Base vide : les outils répondent sans rien trouver."""
    chemin = tmp_path / "vide.duckdb"
    init_db(chemin).close()
    return chemin


def test_un_outil_langchain_par_outil_du_serveur(db: Path) -> None:
    async def lister() -> None:
        async with Client(creer_serveur(db, EmbedderLocal())) as client:
            outils = await outils_langchain(client)
            publies = await client.list_tools()
        assert [o.name for o in outils] == [o.name for o in publies.tools]
        par_nom = {o.name: o for o in outils}
        assert "fiche_site" in par_nom and "chercher_passages" in par_nom
        # Schéma des arguments et description : ceux du serveur, lus par le modèle
        assert (
            par_nom["sites_autour"].args_schema
            == {o.name: o for o in publies.tools}["sites_autour"].input_schema
        )
        assert par_nom["sites_autour"].description.startswith("Liste les sites connus")

    anyio.run(lister)


def test_appel_rend_le_contenu_structure_en_json(db: Path) -> None:
    async def appeler() -> str:
        async with Client(creer_serveur(db, EmbedderLocal())) as client:
            outils = {o.name: o for o in await outils_langchain(client)}
            resultat: str = await outils["chercher_sites"].ainvoke({"texte": "chapelle"})
            return resultat

    assert json.loads(anyio.run(appeler)) == {"result": []}


def test_erreur_d_outil_rendue_au_modele(db: Path) -> None:
    async def appeler() -> ToolMessage:
        async with Client(creer_serveur(db, EmbedderLocal())) as client:
            outils = {o.name: o for o in await outils_langchain(client)}
            appel = {
                "name": "fiche_site",
                "args": {"site_id": "PA0"},
                "id": "1",
                "type": "tool_call",
            }
            message: ToolMessage = await outils["fiche_site"].ainvoke(appel)
            return message

    message = anyio.run(appeler)
    assert message.status == "error"
    assert "Site inconnu : 'PA0'" in message.text


def test_texte_du_resultat_sans_contenu_structure() -> None:
    resultat = CallToolResult(
        content=[TextContent(type="text", text="un"), TextContent(type="text", text="deux")]
    )
    assert texte_du_resultat(resultat) == "un\ndeux"
