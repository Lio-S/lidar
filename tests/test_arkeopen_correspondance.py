"""Contrôle de la table de correspondance ArkeOpen → `sites` (versionnée dans Git).

Chaque enregistrement ArkeOpen est soit rattaché à une entité `sites` (périodes, types et
bibliographie repris), soit exclu avec un motif. Les coordonnées ArkeOpen ne sont jamais
utilisées : la table ne les contient pas (voir meta/DATA.md).
"""

import csv
import re
from pathlib import Path

from lidar_arch.constants import ARKEOPEN_CORRESPONDANCE

RACINE = Path(__file__).resolve().parents[1]
COLONNES = ["arkeopen_id", "site_id", "motif_exclusion"]


def _lire() -> tuple[list[str], list[dict[str, str]]]:
    with (RACINE / ARKEOPEN_CORRESPONDANCE).open(encoding="utf-8", newline="") as fichier:
        lecteur = csv.DictReader(fichier)
        lignes = list(lecteur)
        return list(lecteur.fieldnames or []), lignes


def test_colonnes() -> None:
    colonnes, _ = _lire()
    assert colonnes == COLONNES


def test_identifiants_arkeopen_uniques_et_renseignes() -> None:
    _, lignes = _lire()
    ids = [ligne["arkeopen_id"].strip() for ligne in lignes]
    assert all(ids)
    assert len(ids) == len(set(ids))


def test_rattache_ou_exclu_avec_motif() -> None:
    _, lignes = _lire()
    invalides = [
        ligne["arkeopen_id"]
        for ligne in lignes
        if bool(ligne["site_id"].strip()) == bool(ligne["motif_exclusion"].strip())
    ]
    assert invalides == []


def test_site_id_format() -> None:
    """Identifiant `sites` : référence Mérimée (PA + 8 chiffres) ou site manuel (SB-…)."""
    _, lignes = _lire()
    site_ids = [ligne["site_id"].strip() for ligne in lignes if ligne["site_id"].strip()]
    assert all(re.fullmatch(r"PA\d{8}|SB-[A-Z0-9-]+", site_id) for site_id in site_ids)
