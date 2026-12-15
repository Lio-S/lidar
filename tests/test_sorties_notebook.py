"""Filtre Git des notebooks : sorties retirées sauf notebook marqué (``sorties_notebook``)."""

import io
import json
from pathlib import Path
from typing import Any

import pytest

from lidar_arch.sorties_notebook import (
    CLE_PROJET,
    CLE_SORTIES,
    a_des_sorties,
    ecrire,
    fautifs,
    filtrer,
    main,
    sans_sorties,
    sorties_versionnees,
)

FIGURE = {"output_type": "display_data", "data": {"image/png": "iVBOR"}, "metadata": {}}


def _notebook(marque: bool = False, sorties: bool = True) -> dict[str, Any]:
    code = {
        "cell_type": "code",
        "id": "c1",
        "source": "print(1)",
        "metadata": {"execution": {"iopub.status.busy": "2026-12-15"}, "tags": ["a"]},
        "outputs": [FIGURE] if sorties else [],
        "execution_count": 3 if sorties else None,
    }
    texte = {"cell_type": "markdown", "id": "m1", "source": "# Titre", "metadata": {}}
    metadonnees: dict[str, Any] = {"kernelspec": {"name": "python3"}}
    if marque:
        metadonnees[CLE_PROJET] = {CLE_SORTIES: True}
    return {"cells": [texte, code], "metadata": metadonnees, "nbformat": 4, "nbformat_minor": 5}


def test_sans_sorties_garde_le_code_et_le_texte() -> None:
    propre = sans_sorties(_notebook())
    texte, code = propre["cells"]
    assert texte == _notebook()["cells"][0]
    assert code["outputs"] == [] and code["execution_count"] is None
    assert code["metadata"] == {"tags": ["a"]}
    assert code["source"] == "print(1)"
    assert not a_des_sorties(propre)


def test_marque_et_detection_des_sorties() -> None:
    assert sorties_versionnees(_notebook(marque=True))
    assert not sorties_versionnees(_notebook())
    assert a_des_sorties(_notebook())
    assert not a_des_sorties(_notebook(sorties=False))


def test_filtrer_retire_les_sorties_d_un_notebook_non_marque() -> None:
    filtre = filtrer(json.dumps(_notebook()))
    assert not a_des_sorties(json.loads(filtre))
    assert filtrer(filtre) == filtre  # idempotent


def test_filtrer_laisse_intact_un_notebook_marque_ou_sans_sorties() -> None:
    marque = json.dumps(_notebook(marque=True), indent=2)
    vide = json.dumps(_notebook(sorties=False), indent=2)
    assert filtrer(marque) == marque
    assert filtrer(vide) == vide
    assert filtrer("") == ""


def test_ecrire_au_format_jupyter() -> None:
    texte = ecrire({"b": "é", "a": 1})
    assert texte == '{\n "a": 1,\n "b": "é"\n}\n'


def test_fautifs_et_verifier(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    chemins = {nom: tmp_path / f"{nom}.ipynb" for nom in ("detection", "marque", "vide")}
    chemins["detection"].write_text(json.dumps(_notebook()), encoding="utf-8")
    chemins["marque"].write_text(json.dumps(_notebook(marque=True)), encoding="utf-8")
    chemins["vide"].write_text(json.dumps(_notebook(sorties=False)), encoding="utf-8")
    assert fautifs(list(chemins.values())) == [chemins["detection"]]

    assert main(["--verifier", str(chemins["marque"]), str(chemins["vide"])]) == 0
    assert main(["--verifier"]) == 0
    assert main(["--verifier", str(chemins["detection"])]) == 1
    assert "detection.ipynb : sorties présentes" in capsys.readouterr().err


def test_main_filtre_l_entree_standard(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(_notebook())))
    assert main([]) == 0
    assert not a_des_sorties(json.loads(capsys.readouterr().out))
