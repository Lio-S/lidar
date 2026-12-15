"""Tests des tables `sources` et `images` (lidar_arch.db.images) et de leurs fichiers versionnés."""

from pathlib import Path

import duckdb
import pandas as pd
import pytest

from lidar_arch.constants import (
    COMMUNES,
    DEPARTEMENT,
    IMAGES_CSV,
    LICENCES_LIBRES,
    SITES_MANUELS,
    SOURCES_CSV,
)
from lidar_arch.db.images import (
    IMAGES_COLONNES,
    SOURCES_COLONNES,
    images_de_contexte,
    images_du_site,
    lire_images,
    lire_sources,
    main,
    populate_images,
)
from lidar_arch.db.schema import init_db
from lidar_arch.db.sites import SITES_COLONNES, upsert_sites

RACINE = Path(__file__).resolve().parents[1]
SITE, AUTRE_SITE = "SB-REMPART", "PA00081434"
REVUE = ["revue", "Article", "A. Auteur", "2026", "https://example.org", "x", "oui", "vérifiée"]
SOURCE = [*REVUE, "2026-12-10", ""]
LIEU = ["13098", "13"]  # commune, département
LIBRE = [
    "revue:2",
    SITE,
    *LIEU,
    "tour",
    "photo",
    "Photo libre",
    "2023",
    "B. Photo",
    "revue",
    "Fig. 2",
]
IMAGE_LIBRE = [*LIBRE, "https://example.org/2", "", "CC BY-SA 4.0", "2026-12-10"]
RESERVE = ["revue:1", SITE, *LIEU, "tour", "plan", "Plan réservé", "", "", "revue", "Fig. 1"]
IMAGE_RESERVEE = [*RESERVE, "", "", "droits réservés", "2026-12-10"]
LUES = [col for col in IMAGES_COLONNES if col != "affichable"]


def _image(
    identifiant: str, site: str, commune: str, departement: str = "13", **champs: str
) -> list[str]:
    """Image libre du test, à un autre lieu et avec d'autres champs si donnés."""
    image = dict(zip(LUES, IMAGE_LIBRE, strict=True))
    image |= {"id": identifiant, "site_id": site, "commune": commune, "departement": departement}
    return list((image | champs).values())


def _ecrire(dossier: Path, images: list[list[str]]) -> tuple[Path, Path]:
    """Fichiers `sources.csv` (une source) et `images.csv` du test."""
    sources_csv, images_csv = dossier / "sources.csv", dossier / "images.csv"
    pd.DataFrame([SOURCE], columns=list(SOURCES_COLONNES)).to_csv(sources_csv, index=False)
    pd.DataFrame(images, columns=LUES).to_csv(images_csv, index=False)
    return sources_csv, images_csv


def _sites() -> pd.DataFrame:
    """Deux sites minimaux, aux colonnes de la table `sites`."""
    sites = pd.DataFrame({"id": [SITE, AUTRE_SITE]}).reindex(columns=list(SITES_COLONNES))
    sites[["nom", "ensemble", "source", "confiance"]] = ["Rempart", "Essai", "test", "haute"]
    return sites.assign(geometrie_wkt="POINT (0 0)")


@pytest.fixture
def db(tmp_path: Path) -> Path:
    """Base contenant deux sites et aucune image."""
    chemin = tmp_path / "test.duckdb"
    conn = init_db(chemin)
    upsert_sites(conn, _sites())
    conn.close()
    return chemin


def test_affichable_deduit_de_la_licence(tmp_path: Path) -> None:
    _, images_csv = _ecrire(tmp_path, [IMAGE_LIBRE, IMAGE_RESERVEE])
    images = lire_images(images_csv).set_index("id")
    assert images["affichable"].to_dict() == {"revue:2": True, "revue:1": False}
    assert images.loc["revue:2", "annee"] == 2023
    assert pd.isna(images.loc["revue:1", "annee"])


def test_licence_inconnue_refusee(tmp_path: Path) -> None:
    _, images_csv = _ecrire(tmp_path, [[*LIBRE, "", "", "CC BY-SA", "2026-12-10"]])
    with pytest.raises(ValueError, match="licences inconnues"):
        lire_images(images_csv)


def test_colonnes_inattendues_refusees(tmp_path: Path) -> None:
    chemin = tmp_path / "images.csv"
    chemin.write_text("id,annee\nx,2020\n", encoding="utf-8")
    with pytest.raises(ValueError, match="attendues"):
        lire_images(chemin)


def test_images_du_site_libres_en_premier(tmp_path: Path, db: Path) -> None:
    populate_images(*_ecrire(tmp_path, [IMAGE_RESERVEE, IMAGE_LIBRE]), db)
    with duckdb.connect(str(db)) as conn:
        images = images_du_site(conn, SITE)
        assert images_du_site(conn, AUTRE_SITE).empty
    assert images["id"].tolist() == ["revue:2", "revue:1"]
    assert images["source"].unique().tolist() == ["Article"]


def test_rechargement_met_a_jour_et_supprime(tmp_path: Path, db: Path) -> None:
    populate_images(*_ecrire(tmp_path, [IMAGE_RESERVEE, IMAGE_LIBRE]), db)
    modifiee = [IMAGE_LIBRE[0], AUTRE_SITE, *IMAGE_LIBRE[2:]]
    assert populate_images(*_ecrire(tmp_path, [modifiee]), db) == 1
    with duckdb.connect(str(db)) as conn:
        lignes = conn.execute("SELECT id, site_id FROM images").fetchall()
    assert lignes == [("revue:2", AUTRE_SITE)]


def test_sites_rechargeables_avec_des_images(tmp_path: Path, db: Path) -> None:
    populate_images(*_ecrire(tmp_path, [IMAGE_LIBRE]), db)
    with duckdb.connect(str(db)) as conn:
        upsert_sites(conn, _sites().assign(nom="Rempart renommé"))
        assert conn.execute("SELECT DISTINCT nom FROM sites").fetchall() == [("Rempart renommé",)]


def test_image_libre_sans_auteur_refusee(tmp_path: Path, db: Path) -> None:
    sans_auteur = _image("revue:3", SITE, "13098", auteur="")
    with pytest.raises(duckdb.ConstraintException):
        populate_images(*_ecrire(tmp_path, [sans_auteur]), db)


def test_images_de_contexte_commune_puis_departement(tmp_path: Path, db: Path) -> None:
    images = [
        _image("revue:site", SITE, "13098"),
        _image("revue:departement", "", "", type="carte"),
        _image("revue:commune", "", "13098", type="peinture"),
        _image("revue:fos", "", "13039"),
        _image("revue:autre", "", "", "84"),
    ]
    populate_images(*_ecrire(tmp_path, images), db)
    with duckdb.connect(str(db)) as conn:
        contexte = images_de_contexte(conn, "13098", "13")
        assert images_du_site(conn, SITE)["id"].tolist() == ["revue:site"]
    assert contexte["id"].tolist() == ["revue:commune", "revue:departement"]


@pytest.mark.parametrize(
    ("site", "commune", "departement"),
    [(SITE, "", "13"), ("", "84007", "13"), ("", "", "")],
)
def test_lieu_incoherent_refuse(
    tmp_path: Path, db: Path, site: str, commune: str, departement: str
) -> None:
    """Site sans commune, commune hors du département, département absent."""
    image = _image("revue:3", site, commune, departement)
    with pytest.raises(duckdb.ConstraintException):
        populate_images(*_ecrire(tmp_path, [image]), db)


def test_image_d_un_site_inconnu_refusee(tmp_path: Path, db: Path) -> None:
    with pytest.raises(duckdb.ConstraintException):
        populate_images(*_ecrire(tmp_path, [["revue:3", "SB-ABSENT", *IMAGE_LIBRE[2:]]]), db)


def test_main(tmp_path: Path, db: Path) -> None:
    sources_csv, images_csv = _ecrire(tmp_path, [IMAGE_LIBRE])
    main(["--sources", str(sources_csv), "--images", str(images_csv), "--db", str(db)])
    with duckdb.connect(str(db)) as conn:
        assert conn.execute("SELECT count(*) FROM images").fetchall() == [(1,)]


# --- Fichiers versionnés ------------------------------------------------------------------


def test_fichiers_versionnes_coherents() -> None:
    sources, images = lire_sources(RACINE / SOURCES_CSV), lire_images(RACINE / IMAGES_CSV)
    manuels = pd.read_csv(RACINE / SITES_MANUELS)["id"]
    assert images["id"].is_unique
    assert sources["id"].is_unique
    assert sources["corpus"].notna().all()
    assert set(images["source_id"]) <= set(sources["id"])
    sites = images["site_id"].dropna()
    assert (sites.isin(manuels) | sites.str.startswith("PA")).all()
    assert images["commune"].dropna().isin(list(COMMUNES)).all()
    assert (images["departement"] == DEPARTEMENT).all()
    assert images.loc[images["site_id"].notna(), "commune"].notna().all()


def test_corpus_licences_admises() -> None:
    """Ni pas de modification (ND), ni droits réservés, ni autorisation HAL, ni licence inconnue."""
    sources = lire_sources(RACINE / SOURCES_CSV)
    textes = sources[sources["corpus"]]
    admise = r"(?:texte |notices )?(?:CC BY(?:-NC)?(?:-SA)? \d\.0|Licence Ouverte)"
    assert textes["licence"].str.match(admise).all()
    assert textes["url"].notna().all()


def test_images_libres_creditees() -> None:
    images = lire_images(RACINE / IMAGES_CSV)
    libres = images[images["affichable"]]
    assert libres[["auteur", "page_url", "image_url"]].notna().all().all()
    assert set(libres["licence"]) <= set(LICENCES_LIBRES)


def test_figures_gallia_jamais_affichables() -> None:
    images = lire_images(RACINE / IMAGES_CSV)
    figures = images[images["source_id"] == "gallia2026"]
    assert len(figures) == 38
    assert not figures["affichable"].any()
