"""Tests de la table `monuments` (lidar_arch.db.monuments) : notices Mérimée, emprises AC1."""

import datetime
from pathlib import Path

import duckdb
import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import box

from lidar_arch.constants import CRS_EPSG, POP_NOTICE_URL, SITES_MANUELS, WGS84_EPSG
from lidar_arch.db.monuments import (
    MONUMENTS_COLONNES,
    emprises,
    lignes_monuments,
    lire_notices,
    main,
    populate_monuments,
)
from lidar_arch.db.sites import lire_ac1, populate_sites

RACINE = Path(__file__).resolve().parents[1]
OPPIDUM, CHAPELLE, HORS_EMPRISE = "PA00081436", "PA00081434", "PA00000001"
# Emprises fictives en Lambert 93 : 100 m × 100 m et 15 m × 16 m
EMPRISE_OPPIDUM = box(860_400, 6_264_300, 860_500, 6_264_400)
EMPRISE_CHAPELLE = box(860_490, 6_264_676, 860_505, 6_264_692)
SURFACES = {OPPIDUM: 10_000.0, CHAPELLE: 240.0}


def _notices() -> pd.DataFrame:
    """Trois notices aux colonnes de l'export Mérimée ; la chapelle n'a pas de date de mise à jour."""
    return pd.DataFrame(
        {
            "Reference": [OPPIDUM, CHAPELLE, HORS_EMPRISE],
            "Titre_editorial_de_la_notice": ["Oppidum Saint-Blaise", "Chapelle Saint-Blaise", "x"],
            "Denomination_de_l_edifice": ["oppidum", "chapelle", "église"],
            "Format_abrege_du_siecle_de_construction": ["4e s.;5e s.", "11e s.", "12e s."],
            "Typologie_de_la_protection": ["classé MH partiellement", "classé MH", "inscrit MH"],
            "Date_et_typologie_de_la_protection": [
                "1943/09/16 : classé MH",
                "1939/11/17 : classé MH",
                "1990/01/01 : inscrit MH",
            ],
            "Precision_de_la_protection": ["Champs de fouilles", None, None],
            "Statut_juridique_de_l_edifice": [
                "propriété de l'État",
                "propriété de la commune",
                None,
            ],
            "Observations": ["Site inscrit 08 06 1967 (arrêté).", None, None],
            "Historique": [None, None, None],
            "Siecle_de_la_campagne_principale_de_construction": ["4e siècle", "11e siècle", None],
            "Domaine": [None, "architecture religieuse", None],
            "Date_de_la_derniere_mise_a_jour": ["2026-03-04", None, "2026-01-01"],
            "Autre_colonne": "x",
        }
    )


def _ecrire_merimee(chemin: Path) -> Path:
    _notices().to_csv(chemin, sep="|", index=False)
    return chemin


def _ecrire_ac1(chemin: Path) -> Path:
    """Générateurs AC1 en WGS84 (comme l'API Carto), un par monument de l'emprise."""
    ac1 = gpd.GeoDataFrame(
        {
            "reference": [OPPIDUM, CHAPELLE],
            "idgen": ["AC1-1", "AC1-2"],
            "srcgeogen": "RGE",
            "datesrcgen": "20180101",
            "extrait_le": "2026-11-29",
        },
        geometry=[EMPRISE_OPPIDUM, EMPRISE_CHAPELLE],
        crs=CRS_EPSG,
    ).to_crs(WGS84_EPSG)
    ac1.to_file(chemin, driver="GeoJSON")
    return chemin


@pytest.fixture
def fichiers(tmp_path: Path) -> dict[str, Path]:
    """AC1 et Mérimée synthétiques, base temporaire."""
    return {
        "ac1": _ecrire_ac1(tmp_path / "ac1.geojson"),
        "merimee": _ecrire_merimee(tmp_path / "merimee.csv"),
        "db": tmp_path / "test.duckdb",
    }


def test_lire_notices_filtre_et_renomme(fichiers: dict[str, Path]) -> None:
    notices = lire_notices(fichiers["merimee"], [CHAPELLE, OPPIDUM])
    assert sorted(notices["id"]) == [CHAPELLE, OPPIDUM]
    # Colonnes de la notice, aux noms de la table (sans le lien ni l'emprise)
    assert list(notices.columns) == list(MONUMENTS_COLONNES[: len(notices.columns)])
    assert "Autre_colonne" not in notices


def test_lire_notices_reference_absente(fichiers: dict[str, Path]) -> None:
    with pytest.raises(ValueError, match="sans notice Mérimée : \\['PA99999999'\\]"):
        lire_notices(fichiers["merimee"], [OPPIDUM, "PA99999999"])


def test_emprises_surface_et_source(fichiers: dict[str, Path]) -> None:
    surfaces = emprises(lire_ac1(fichiers["ac1"]))
    # Aller-retour Lambert 93 → WGS84 → Lambert 93 : surface au m² près
    assert surfaces["emprise_m2"].to_dict() == pytest.approx(SURFACES, abs=1)
    assert surfaces["emprise_source"].str.endswith("extraite le 2026-11-29").all()


def test_lignes_monuments(fichiers: dict[str, Path]) -> None:
    notices = lire_notices(fichiers["merimee"], [OPPIDUM, CHAPELLE])
    lignes = lignes_monuments(notices, lire_ac1(fichiers["ac1"])).set_index("id")
    assert list(lignes.reset_index().columns) == list(MONUMENTS_COLONNES)
    assert lignes.loc[OPPIDUM, "notice_url"] == POP_NOTICE_URL.format(reference=OPPIDUM)
    assert lignes.loc[OPPIDUM, "mise_a_jour"] == datetime.date(2026, 3, 4)
    assert pd.isna(lignes.loc[CHAPELLE, "mise_a_jour"])
    assert lignes["emprise_m2"].to_dict() == pytest.approx(SURFACES, abs=1)


def test_lignes_monuments_notice_sans_emprise(fichiers: dict[str, Path]) -> None:
    notices = lire_notices(fichiers["merimee"], [OPPIDUM, HORS_EMPRISE])
    with pytest.raises(ValueError, match="sans emprise AC1 : \\['PA00000001'\\]"):
        lignes_monuments(notices, lire_ac1(fichiers["ac1"]))


def _remplir_sites(fichiers: dict[str, Path]) -> None:
    populate_sites(fichiers["ac1"], fichiers["merimee"], RACINE / SITES_MANUELS, fichiers["db"])


def test_populate_monuments_seulement_les_monuments_de_sites(fichiers: dict[str, Path]) -> None:
    _remplir_sites(fichiers)
    assert populate_monuments(fichiers["ac1"], fichiers["merimee"], fichiers["db"]) == 2
    # Relancé : même contenu, et `sites` peut encore être mis à jour malgré la clé étrangère
    assert populate_monuments(fichiers["ac1"], fichiers["merimee"], fichiers["db"]) == 2
    _remplir_sites(fichiers)
    with duckdb.connect(str(fichiers["db"]), read_only=True) as conn:
        lignes = conn.execute("SELECT id, protection, statut_juridique FROM monuments").fetchall()
    assert sorted(lignes) == [
        (CHAPELLE, "classé MH", "propriété de la commune"),
        (OPPIDUM, "classé MH partiellement", "propriété de l'État"),
    ]


def test_main(fichiers: dict[str, Path]) -> None:
    _remplir_sites(fichiers)
    main(
        [
            "--ac1",
            str(fichiers["ac1"]),
            "--merimee",
            str(fichiers["merimee"]),
            "--db",
            str(fichiers["db"]),
        ]
    )
    with duckdb.connect(str(fichiers["db"]), read_only=True) as conn:
        assert conn.execute("SELECT count(*) FROM monuments").fetchone() == (2,)
