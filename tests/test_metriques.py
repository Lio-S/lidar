"""Tests des métriques d'évaluation (lidar_arch.evaluation.metriques)."""

import math

import numpy as np
import pytest

from lidar_arch.constants import BUDGET_SURFACE, SEUIL_EMPRISE
from lidar_arch.evaluation.metriques import courbe_gain, gain_kvamme, kappa_cohen

GRAINE = 20261207
N_PATCHES = 1000
N_TIRAGES = 20


def _labels(table: list[list[int]], categories: list[str]) -> tuple[np.ndarray, np.ndarray]:
    """Deux relectures reproduisant une table de contingence (A en lignes, B en colonnes)."""
    k = len(categories)
    effectifs = np.asarray(table).ravel()
    cats = np.asarray(categories)
    a = cats[np.repeat(np.repeat(np.arange(k), k), effectifs)]
    b = cats[np.repeat(np.tile(np.arange(k), k), effectifs)]
    return a, b


def _une_structure_par_patch(patches: np.ndarray) -> np.ndarray:
    """Matrice d'emprise (patch × structure) : la structure j occupe 1 m² du patch patches[j]."""
    emprise = np.zeros((N_PATCHES, patches.size))
    emprise[patches, np.arange(patches.size)] = 1.0
    return emprise


# --- Kappa de Cohen -------------------------------------------------------------


def test_kappa_exemple_deux_relecteurs() -> None:
    # Exemple de THEORY.md §5 : po = 0,80, pe ≈ 0,55
    a, b = _labels([[12, 4], [6, 28]], ["anthropique", "non"])
    assert kappa_cohen(a, b) == pytest.approx(0.555, abs=1e-3)


def test_kappa_categorie_rare_accord_brut_trompeur() -> None:
    # 90 % de « non » chacun, aucun « anthropique » en commun
    a, b = _labels([[0, 10], [10, 80]], ["anthropique", "non"])
    assert np.mean(a == b) == pytest.approx(0.80)
    assert kappa_cohen(a, b) == pytest.approx(-0.111, abs=1e-3)


def test_kappa_accord_parfait_plusieurs_categories() -> None:
    labels = ["naturel", "artefact_mnt", "anthropique_ancien", "naturel", "indecidable"]
    assert kappa_cohen(labels, labels) == pytest.approx(1.0)


def test_kappa_une_seule_categorie_non_defini() -> None:
    assert math.isnan(kappa_cohen(["naturel"] * 5, ["naturel"] * 5))


def test_kappa_longueurs_differentes() -> None:
    with pytest.raises(ValueError):
        kappa_cohen(["naturel", "naturel"], ["naturel"])


# --- Courbe et gain de Kvamme --------------------------------------------------


def test_courbe_gain_score_parfait() -> None:
    # 10 structures dans 10 patches distincts (1 % de la surface), en tête du classement
    rng = np.random.default_rng(GRAINE)
    emprise = _une_structure_par_patch(rng.choice(N_PATCHES, size=10, replace=False))
    pa, ps = courbe_gain(emprise.sum(axis=1), np.ones(N_PATCHES), emprise)
    assert pa[-1] == pytest.approx(1.0)
    assert gain_kvamme(pa, ps, budget=0.01) == pytest.approx(0.99)


def test_courbe_gain_score_au_hasard() -> None:
    rng = np.random.default_rng(GRAINE)
    gains = [
        gain_kvamme(
            *courbe_gain(
                rng.random(N_PATCHES),
                np.ones(N_PATCHES),
                _une_structure_par_patch(rng.integers(0, N_PATCHES, size=N_PATCHES)),
            ),
            budget=BUDGET_SURFACE,
        )
        for _ in range(N_TIRAGES)
    ]
    assert np.mean(gains) == pytest.approx(0.0, abs=0.1)


def test_courbe_gain_seuil_emprise() -> None:
    # Une structure à cheval sur deux patches : 20 % dans le premier retenu, 80 % dans le second
    score = np.array([3.0, 2.0, 1.0])
    emprise = np.array([[2.0], [0.0], [8.0]])
    _, ps = courbe_gain(score, np.ones(3), emprise, seuil=SEUIL_EMPRISE)
    assert ps.tolist() == [0.0, 0.0, 1.0]
    _, ps_seuil_bas = courbe_gain(score, np.ones(3), emprise, seuil=0.1)
    assert ps_seuil_bas.tolist() == [1.0, 1.0, 1.0]


def test_gain_aucune_structure_retrouvee() -> None:
    pa, ps = courbe_gain([3.0, 2.0, 1.0], np.ones(3), [[0.0], [0.0], [1.0]])
    assert gain_kvamme(pa, ps, budget=0.3) == float("-inf")


def test_courbe_gain_structure_sans_emprise() -> None:
    with pytest.raises(ValueError):
        courbe_gain([1.0, 2.0], [1.0, 1.0], [[1.0, 0.0], [1.0, 0.0]])


def test_courbe_gain_formes_incompatibles() -> None:
    with pytest.raises(ValueError):
        courbe_gain([1.0, 2.0], [1.0], [[1.0], [1.0]])


def test_gain_budget_invalide() -> None:
    with pytest.raises(ValueError):
        gain_kvamme([0.5, 1.0], [0.5, 1.0], budget=0.0)


def test_gain_courbe_vide() -> None:
    with pytest.raises(ValueError):
        gain_kvamme([], [])
