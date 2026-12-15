"""Contrôle de la table de correspondance ArkeOpen → `sites` (versionnée dans Git).

Chaque enregistrement ArkeOpen est soit rattaché à une entité `sites` (périodes, types et
bibliographie repris), soit exclu avec un motif. Les coordonnées ArkeOpen ne sont jamais
utilisées : la table ne les contient pas (voir meta/DATA.md).
"""

import csv
import re
from pathlib import Path

from lidar_arch.constants import (
    ARKEOPEN_CORRESPONDANCE,
    ENSEMBLES_MONUMENTS,
    SITES_MANUELS,
    SOURCES_CSV,
)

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
    """Identifiant `sites` : référence Mérimée (PA + 8 chiffres) ou site manuel (SB-…, MA-…)."""
    _, lignes = _lire()
    site_ids = [ligne["site_id"].strip() for ligne in lignes if ligne["site_id"].strip()]
    assert all(re.fullmatch(r"PA\d{8}|(SB|MA)-[A-Z0-9-]+", site_id) for site_id in site_ids)


def test_site_id_connu() -> None:
    """Chaque rattachement vise un Monument historique de l'emprise ou un site manuel."""
    _, lignes = _lire()
    with (RACINE / SITES_MANUELS).open(encoding="utf-8", newline="") as fichier:
        manuels = {ligne["id"] for ligne in csv.DictReader(fichier)}
    connus = set(ENSEMBLES_MONUMENTS) | manuels
    site_ids = {ligne["site_id"].strip() for ligne in lignes if ligne["site_id"].strip()}
    assert site_ids <= connus


def test_identifiant_prefixe_par_la_base() -> None:
    """`<base>-<identifiant>` : le numéro de base renvoie à sa ligne `arkeopen-<base>` des sources."""
    _, lignes = _lire()
    with (RACINE / SOURCES_CSV).open(encoding="utf-8", newline="") as fichier:
        sources = {ligne["id"] for ligne in csv.DictReader(fichier)}
    bases = [re.fullmatch(r"(\d+)-\S+", ligne["arkeopen_id"]) for ligne in lignes]
    assert all(bases)
    assert {f"arkeopen-{base.group(1)}" for base in bases if base} <= sources
