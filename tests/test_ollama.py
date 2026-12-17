"""Tests du script de lancement d'Ollama : accord avec les constantes, modèle gardé en local."""

import re
from pathlib import Path

from lidar_arch.constants import OLLAMA_CONTEXTE, OLLAMA_MODELE, OLLAMA_URL

SCRIPT = Path(__file__).parents[1] / "docker" / "ollama.sh"


def _variable(nom: str) -> str:
    """Renvoie la valeur d'une affectation ``NOM=valeur`` du script."""
    trouve = re.search(rf"^{nom}=(\S+)", SCRIPT.read_text(encoding="utf-8"), re.MULTILINE)
    assert trouve is not None, f"{nom} absent de {SCRIPT.name}"
    return trouve.group(1)


def test_modele_et_contexte_du_script_egaux_aux_constantes() -> None:
    """L'agent demande le modèle et le contexte que le script prépare."""
    assert _variable("MODELE") == OLLAMA_MODELE
    assert int(_variable("CONTEXTE")) == OLLAMA_CONTEXTE


def test_script_garde_ollama_en_local() -> None:
    """Port sur 127.0.0.1, aucun modèle distant, pas de journal des tokens générés."""
    texte = SCRIPT.read_text(encoding="utf-8")
    port = OLLAMA_URL.rsplit(":", 1)[1]
    assert OLLAMA_URL.startswith("http://127.0.0.1:")
    assert f"-p 127.0.0.1:{port}:{port}" in texte
    assert "-e OLLAMA_NO_CLOUD=1" in texte
    assert "-e OLLAMA_DEBUG" not in texte
