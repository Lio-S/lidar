"""Métriques d'évaluation : courbe et gain de Kvamme, kappa de Cohen.

Définitions, exemples et règles du projet : `meta/THEORY.md` §5.
"""

import numpy as np
import numpy.typing as npt

from lidar_arch.constants import BUDGET_SURFACE, SEUIL_EMPRISE

FloatArray = npt.NDArray[np.float64]


def courbe_gain(
    score: npt.ArrayLike,
    aire: npt.ArrayLike,
    emprise: npt.ArrayLike,
    seuil: float = SEUIL_EMPRISE,
) -> tuple[FloatArray, FloatArray]:
    """Calcule la courbe de gain : part de surface retenue contre part de structures retrouvées.

    Les patches sont retenus par score décroissant. Après chaque patch, ``pa`` est la part
    cumulée de la surface utile retenue et ``ps`` la part des structures connues dont au
    moins ``seuil`` de l'emprise tombe dans cette surface.

    Parameters
    ----------
    score : array_like, forme (n,)
        Score d'anomalie de chaque patch (plus élevé = plus anormal).
    aire : array_like, forme (n,)
        Surface utile de chaque patch en m² (hors masque bâti).
    emprise : array_like, forme (n, m)
        Surface de chaque structure connue dans chaque patch, en m².
    seuil : float, optional
        Part minimale de l'emprise d'une structure pour qu'elle compte comme retrouvée.

    Returns
    -------
    pa : ndarray, forme (n,)
        Part cumulée de la surface utile retenue, croissante jusqu'à 1.
    ps : ndarray, forme (n,)
        Part des structures retrouvées pour chaque valeur de ``pa``.

    Raises
    ------
    ValueError
        Formes incompatibles, aucune structure, surface utile nulle ou structure sans
        emprise.
    """
    score_ = np.asarray(score, dtype=np.float64)
    aire_ = np.asarray(aire, dtype=np.float64)
    emprise_ = np.asarray(emprise, dtype=np.float64)
    if emprise_.ndim != 2 or not score_.shape == aire_.shape == emprise_.shape[:1]:
        raise ValueError("formes attendues : score (n,), aire (n,), emprise (n, m)")
    emprise_totale = emprise_.sum(axis=0)
    if emprise_.shape[1] == 0 or aire_.sum() <= 0 or np.any(emprise_totale <= 0):
        raise ValueError("aucune structure, surface utile nulle ou structure sans emprise")
    # Patches du plus anormal au moins anormal ; à score égal, ordre d'origine
    ordre = np.argsort(-score_, kind="stable")
    # Surface retenue après chaque patch, en part de la surface utile
    pa = np.cumsum(aire_[ordre]) / aire_.sum()
    # Part de l'emprise de chaque structure couverte après chaque patch, forme (n, m)
    part_retenue = np.cumsum(emprise_[ordre], axis=0) / emprise_totale
    # Part des structures couvertes à au moins `seuil` de leur emprise
    ps = (part_retenue >= seuil).mean(axis=1)
    return pa.astype(np.float64), ps.astype(np.float64)


def gain_kvamme(pa: npt.ArrayLike, ps: npt.ArrayLike, budget: float = BUDGET_SURFACE) -> float:
    """Calcule le gain de Kvamme ``G = 1 - pa / ps`` au budget de surface donné.

    Le point retenu est le premier de la courbe où ``pa`` atteint ``budget`` (le dernier si
    la courbe ne l'atteint pas).

    Parameters
    ----------
    pa : array_like, forme (n,)
        Part cumulée de surface retenue, croissante (sortie de `courbe_gain`).
    ps : array_like, forme (n,)
        Part des structures retrouvées (sortie de `courbe_gain`).
    budget : float, optional
        Part de la surface utile inspectée, dans ]0, 1].

    Returns
    -------
    float
        Gain : au plus 1, 0 pour un score au hasard, négatif s'il fait pire que le hasard ;
        ``-inf`` si aucune structure n'est retrouvée à ce budget.

    Raises
    ------
    ValueError
        Budget hors de ]0, 1] ou courbe vide.
    """
    if not 0 < budget <= 1:
        raise ValueError(f"budget hors de ]0, 1] : {budget}")
    pa_ = np.asarray(pa, dtype=np.float64)
    ps_ = np.asarray(ps, dtype=np.float64)
    if pa_.size == 0 or pa_.shape != ps_.shape:
        raise ValueError("courbe vide ou pa et ps de formes différentes")
    # Premier point où `pa` atteint le budget ; le dernier si la courbe ne l'atteint pas
    i = min(int(np.searchsorted(pa_, budget)), pa_.size - 1)
    # Aucune structure retrouvée : division par zéro, gain infiniment mauvais
    if ps_[i] == 0:
        return float("-inf")
    return float(1.0 - pa_[i] / ps_[i])


def kappa_cohen(a: npt.ArrayLike, b: npt.ArrayLike) -> float:
    """Calcule le kappa de Cohen, accord entre deux relectures des mêmes anomalies.

    ``κ = (po - pe) / (1 - pe)`` : ``po`` est l'accord observé, ``pe`` l'accord attendu
    par hasard d'après la fréquence de chaque catégorie chez chaque relecteur.

    Parameters
    ----------
    a, b : array_like, forme (n,)
        Labels des deux relectures, dans le même ordre ; nombre quelconque de catégories.

    Returns
    -------
    float
        Kappa, de -1 à 1 ; ``nan`` si les deux relectures n'utilisent qu'une seule et même
        catégorie (accord attendu par hasard égal à 1, kappa non défini).

    Raises
    ------
    ValueError
        Séries vides, non unidimensionnelles ou de longueurs différentes.
    """
    a_ = np.asarray(a)
    b_ = np.asarray(b)
    if a_.ndim != 1 or a_.shape != b_.shape or a_.size == 0:
        raise ValueError("deux séries de labels non vides et de même longueur attendues")
    # Catégories numérotées de 0 à k − 1, les mêmes pour les deux séries
    _, codes = np.unique(np.concatenate([a_, b_]), return_inverse=True)
    n = a_.size
    k = int(codes.max()) + 1
    # Table de contingence k × k en proportions : ligne = label de `a`, colonne = label de `b`
    table = np.bincount(codes[:n] * k + codes[n:], minlength=k * k).reshape(k, k) / n
    po = float(np.trace(table))  # diagonale : même label chez les deux relecteurs
    pe = float(table.sum(axis=1) @ table.sum(axis=0))  # produit des fréquences de chacun
    if pe == 1.0:
        return float("nan")
    return (po - pe) / (1.0 - pe)
