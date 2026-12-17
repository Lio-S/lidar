"""Tests de la commande de l'agent : traces locales, modèle local, parcours complet sans Ollama.

Le parcours complet passe par le vrai serveur MCP (en mémoire, base de corpus de test) et par un
modèle à scénario à la place d'Ollama.
"""

import sys
from pathlib import Path
from typing import Any

import anyio
import pytest
from langsmith import utils as langsmith_utils

from lidar_arch.agent import repondre
from lidar_arch.agent.graphe import REFUS_SANS_SOURCE
from lidar_arch.agent.serveur import creer_serveur
from lidar_arch.constants import LLM_TEMPERATURE, OLLAMA_CONTEXTE, OLLAMA_MODELE, OLLAMA_URL
from tests.factices import EmbedderLocal, base_corpus, scenario

POINT = (860496.75, 6264684.69)


@pytest.fixture
def db(tmp_path: Path) -> Path:
    return base_corpus(tmp_path)


@pytest.mark.parametrize("variable", ["LANGSMITH_TRACING", "LANGCHAIN_TRACING_V2"])
def test_refus_si_langsmith_active(monkeypatch: pytest.MonkeyPatch, variable: str) -> None:
    monkeypatch.setenv(variable, "true")
    langsmith_utils.get_env_var.cache_clear()  # LangSmith garde l'environnement en cache
    with pytest.raises(RuntimeError, match="LangSmith est activé"):
        repondre.verifier_traces_locales()


def test_traces_locales_sans_langsmith(monkeypatch: pytest.MonkeyPatch) -> None:
    for variable in ("LANGSMITH_TRACING", "LANGCHAIN_TRACING_V2", "LANGSMITH_TRACING_V2"):
        monkeypatch.delenv(variable, raising=False)
    langsmith_utils.get_env_var.cache_clear()
    repondre.verifier_traces_locales()


def test_modele_local() -> None:
    modele = repondre.modele_local()
    assert (modele.model, modele.base_url, modele.num_ctx, modele.temperature) == (
        OLLAMA_MODELE,
        OLLAMA_URL,
        OLLAMA_CONTEXTE,
        LLM_TEMPERATURE,
    )


def test_serveur_stdio(db: Path) -> None:
    parametres = repondre.serveur_stdio(db)
    assert parametres.command == sys.executable
    assert parametres.args == ["-m", "lidar_arch.agent.serveur", "--db", str(db)]


def test_interroger_par_le_vrai_serveur(db: Path) -> None:
    modele = scenario("Le rempart a des tours carrées [rempart2001].")
    etat = anyio.run(
        repondre.interroger,
        creer_serveur(db, EmbedderLocal()),
        modele,
        "Les tours du rempart ?",
        None,
    )
    reponse = etat["reponse"]
    assert reponse is not None and reponse.texte == "Le rempart a des tours carrées [1]."
    assert "CC BY-NC-SA 3.0" in reponse.markdown()
    # Les instructions du serveur MCP complètent les consignes
    assert "Lambert 93" in modele.vus[0][0].text


def _commande(
    db: Path, monkeypatch: pytest.MonkeyPatch, reponses: tuple[str, ...], argv: list[str]
) -> None:
    """Lance ``main`` avec le serveur en mémoire et un modèle à scénario."""
    monkeypatch.setattr(repondre, "stdio_client", lambda _: creer_serveur(db, EmbedderLocal()))
    monkeypatch.setattr(repondre, "modele_local", lambda: scenario(*reponses))
    repondre.main([*argv, "--db", str(db)])


def test_main_question(
    db: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level("INFO"):
        _commande(db, monkeypatch, ("Tours carrées [rempart2001].",), ["Les tours du rempart ?"])
    sortie = capsys.readouterr().out
    assert sortie.startswith("Tours carrées [1].\n\nSources :\n1. A. Auteur, Titre rempart2001")
    journal = caplog.text
    assert "1 source(s) citée(s)" in journal and "chercher_passages" in journal
    assert "tours du rempart" not in journal  # jamais la question


def test_main_point_sans_coordonnees_dans_le_journal(
    db: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    argv = ["--point", *map(str, POINT), "--rayon", "50"]
    with caplog.at_level("DEBUG"):
        _commande(db, monkeypatch, ("Rien ici [x].",), argv)
    assert capsys.readouterr().out.strip() == REFUS_SANS_SOURCE  # base sans site ni objet IGN
    assert "refus" in caplog.text
    assert all(str(int(c)) not in caplog.text for c in POINT)


def test_main_sans_question_ni_point(db: Path) -> None:
    with pytest.raises(SystemExit):
        repondre.main(["--db", str(db)])


def test_journaliser_sans_reponse(caplog: pytest.LogCaptureFixture) -> None:
    etat: Any = {"messages": [], "essais": 0, "reponse": None}
    with caplog.at_level("INFO"):
        repondre.journaliser(etat, 1.0)
    assert "refus" in caplog.text
