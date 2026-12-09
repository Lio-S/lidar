"""Tests de la table `sites` (lidar_arch.db.sites) et du fichier versionné des sites manuels."""

import re
from pathlib import Path

import duckdb
import geopandas as gpd
import pandas as pd
import pytest
import shapely
from shapely.geometry import box

from lidar_arch.constants import CRS_EPSG, SITES_MANUELS, WGS84_EPSG
from lidar_arch.db.schema import init_db
from lidar_arch.db.sites import (
    COLONNES_REPONSE,
    SITES_COLONNES,
    lire_ac1,
    lire_merimee,
    lire_sites_manuels,
    main,
    populate_sites,
    siecles_en_annees,
    sites_monuments,
    sites_proches,
)

RACINE = Path(__file__).resolve().parents[1]
OPPIDUM, CHAPELLE = "PA00081436", "PA00081434"
# Emprises fictives en Lambert 93, au voisinage réel de l'oppidum
EMPRISE_OPPIDUM = box(860_400, 6_264_300, 860_500, 6_264_400)
PARTIE_OPPIDUM = box(860_500, 6_264_300, 860_520, 6_264_320)
EMPRISE_CHAPELLE = box(860_490, 6_264_676, 860_505, 6_264_692)
MERIMEE_ENTETE = (
    "Reference|Titre_editorial_de_la_notice|Denomination_de_l_edifice|"
    "Format_abrege_du_siecle_de_construction|Autre_colonne"
)
# Rempart hellénistique : « plus de 400 m » (dépliant 2012), « plus de 450 m » (Gallia 2026)
LONGUEUR_MIN_REMPART_M = 400


def _ecrire_merimee(chemin: Path, nom_oppidum: str = "Oppidum Saint-Blaise") -> Path:
    lignes = [
        MERIMEE_ENTETE,
        f"{OPPIDUM}|{nom_oppidum}|site archéologique;oppidum|4e s.;5e s.|x",
        f"{CHAPELLE}|Chapelle Saint-Blaise|chapelle|11e s.;16e s.|x",
        "PA00000001|Hors emprise|église|12e s.|x",
    ]
    chemin.write_text("\n".join(lignes) + "\n", encoding="utf-8")
    return chemin


def _ecrire_ac1(chemin: Path) -> Path:
    """Générateurs AC1 en WGS84 (comme l'API Carto) ; l'oppidum en deux parties."""
    references = [OPPIDUM, OPPIDUM, CHAPELLE]
    geometries = [EMPRISE_OPPIDUM, PARTIE_OPPIDUM, EMPRISE_CHAPELLE]
    ac1 = gpd.GeoDataFrame(
        {
            "reference": references,
            "idgen": [f"AC1-{i}" for i in range(len(references))],
            "srcgeogen": "RGE",
            "datesrcgen": "20180101",
            "extrait_le": "2026-11-29",
        },
        geometry=geometries,
        crs=CRS_EPSG,
    ).to_crs(WGS84_EPSG)
    ac1.to_file(chemin, driver="GeoJSON")
    return chemin


@pytest.fixture
def sources(tmp_path: Path) -> dict[str, Path]:
    """AC1 et Mérimée synthétiques, sites manuels versionnés, base temporaire."""
    return {
        "ac1_path": _ecrire_ac1(tmp_path / "ac1.geojson"),
        "merimee_csv": _ecrire_merimee(tmp_path / "merimee.csv"),
        "manuels_path": RACINE / SITES_MANUELS,
        "db_path": tmp_path / "test.duckdb",
    }


def _nb_manuels() -> int:
    return len(lire_sites_manuels(RACINE / SITES_MANUELS))


# --- Siècles → années ---------------------------------------------------------------------


def test_siecles_en_annees_variantes_merimee() -> None:
    textes = pd.Series(
        [
            "11e s.;12e s.;Moyen Age;Antiquité",
            "4e s.;5e s.",
            "1er s.",
            "limite 15e s. 16e s.",
            "16è s.",
            "20 s.",
        ]
    )
    annees = siecles_en_annees(textes)
    assert annees.to_numpy().tolist() == [
        [1001, 1200],
        [301, 500],
        [1, 100],
        [1401, 1600],
        [1501, 1600],
        [1901, 2000],
    ]


def test_siecles_en_annees_sans_siecle() -> None:
    annees = siecles_en_annees(pd.Series(["Préhistoire", None], index=[7, 9]))
    assert list(annees.index) == [7, 9]
    assert annees.isna().all().all()


# --- Lecture des sources -----------------------------------------------------------------


def test_lire_ac1_lambert93_et_parties_fusionnees(sources: dict[str, Path]) -> None:
    ac1 = lire_ac1(sources["ac1_path"])
    assert sorted(ac1.index) == [CHAPELLE, OPPIDUM]
    assert ac1.crs.to_epsg() == CRS_EPSG
    assert ac1.loc[OPPIDUM, "idgen"] == "AC1-0, AC1-1"
    attendue = EMPRISE_OPPIDUM.area + PARTIE_OPPIDUM.area
    assert ac1.loc[OPPIDUM, "geometry"].area == pytest.approx(attendue, rel=1e-3)


def test_lire_merimee_filtre_les_references(sources: dict[str, Path]) -> None:
    merimee = lire_merimee(sources["merimee_csv"], [OPPIDUM])
    assert list(merimee.index) == [OPPIDUM]
    assert list(merimee.columns) == ["nom", "type", "periode_texte"]


def test_sites_monuments(sources: dict[str, Path]) -> None:
    ac1 = lire_ac1(sources["ac1_path"])
    monuments = sites_monuments(ac1, lire_merimee(sources["merimee_csv"], list(ac1.index)))
    assert list(monuments.columns) == list(SITES_COLONNES)
    oppidum = monuments.set_index("id").loc[OPPIDUM]
    assert oppidum["nom"] == "Oppidum Saint-Blaise"
    assert oppidum["type"] == "site archéologique, oppidum"
    assert (oppidum["debut"], oppidum["fin"]) == (301, 500)
    assert oppidum["periode_texte"] == "4e s.;5e s."
    assert oppidum["source"] == f"Mérimée {OPPIDUM}"
    assert oppidum["confiance"] == "haute"
    assert oppidum["geometrie_source"].startswith("AC1 AC1-0, AC1-1 (GPU, RGE 20180101")
    geometrie = shapely.from_wkt(oppidum["geometrie_wkt"])
    assert geometrie.contains(shapely.Point(860_450, 6_264_350))


def test_sites_monuments_emprise_sans_notice(sources: dict[str, Path]) -> None:
    ac1 = lire_ac1(sources["ac1_path"])
    with pytest.raises(ValueError, match=CHAPELLE):
        sites_monuments(ac1, lire_merimee(sources["merimee_csv"], [OPPIDUM]))


def test_lire_sites_manuels_colonnes_invalides(tmp_path: Path) -> None:
    chemin = tmp_path / "manuels.csv"
    chemin.write_text("id,nom\nSB-X,x\n", encoding="utf-8")
    with pytest.raises(ValueError, match="colonnes"):
        lire_sites_manuels(chemin)


# --- Fichier versionné des sites manuels ----------------------------------------------------


def test_sites_manuels_versionnes() -> None:
    manuels = lire_sites_manuels(RACINE / SITES_MANUELS)
    assert manuels["id"].is_unique
    assert all(re.fullmatch(r"SB-[A-Z0-9-]+", site_id) for site_id in manuels["id"])
    assert manuels[["nom", "source", "geometrie_wkt"]].notna().all().all()
    assert manuels["confiance"].isin(["haute", "moyenne", "faible"]).all()
    datees = manuels.dropna(subset=["debut", "fin"])
    assert (datees["debut"] <= datees["fin"]).all()
    geometries = shapely.from_wkt(manuels["geometrie_wkt"].to_numpy())
    assert shapely.is_valid(geometries).all()


def test_rempart_hellenistique() -> None:
    manuels = lire_sites_manuels(RACINE / SITES_MANUELS).set_index("id")
    rempart = manuels.loc["SB-REMPART-HELLENISTIQUE"]
    assert (rempart["debut"], rempart["fin"]) == (-200, -101)  # IIe s. av. J.-C.
    trace = shapely.from_wkt(rempart["geometrie_wkt"])
    assert trace.length > LONGUEUR_MIN_REMPART_M


# --- Remplissage et requête spatiale --------------------------------------------------------


def test_populate_sites_idempotent(sources: dict[str, Path]) -> None:
    attendu = 2 + _nb_manuels()
    assert populate_sites(**sources) == attendu
    _ecrire_merimee(sources["merimee_csv"], nom_oppidum="Oppidum de Saint-Blaise")
    assert populate_sites(**sources) == attendu
    conn = duckdb.connect(str(sources["db_path"]))
    lignes = conn.execute("SELECT id, nom FROM sites ORDER BY id").fetchall()
    conn.close()
    assert len(lignes) == attendu
    assert (OPPIDUM, "Oppidum de Saint-Blaise") in lignes


def test_sites_proches(sources: dict[str, Path]) -> None:
    populate_sites(**sources)
    conn = duckdb.connect(str(sources["db_path"]))
    dans_oppidum = sites_proches(conn, 860_450, 6_264_350, rayon_m=0)
    autour = sites_proches(conn, 860_450, 6_264_350, rayon_m=400)
    conn.close()
    assert list(dans_oppidum.columns) == [*COLONNES_REPONSE, "distance_m"]
    assert dans_oppidum["id"].tolist() == [OPPIDUM]
    assert dans_oppidum["distance_m"].tolist() == [0.0]
    assert autour["id"].iloc[0] == OPPIDUM
    assert CHAPELLE in set(autour["id"])
    assert autour["distance_m"].is_monotonic_increasing


def test_sites_proches_base_vide(tmp_path: Path) -> None:
    conn = init_db(tmp_path / "vide.duckdb")
    assert sites_proches(conn, 0, 0, rayon_m=100).empty
    conn.close()


def test_sites_proches_rayon_negatif(tmp_path: Path) -> None:
    conn = init_db(tmp_path / "vide.duckdb")
    with pytest.raises(ValueError, match="négatif"):
        sites_proches(conn, 0, 0, rayon_m=-1)
    conn.close()


def test_main(sources: dict[str, Path]) -> None:
    main(
        [
            "--ac1", str(sources["ac1_path"]),
            "--merimee", str(sources["merimee_csv"]),
            "--manuels", str(sources["manuels_path"]),
            "--db", str(sources["db_path"]),
        ]
    )  # fmt: skip
    conn = duckdb.connect(str(sources["db_path"]))
    (nombre,) = conn.execute("SELECT count(*) FROM sites").fetchall()[0]
    conn.close()
    assert nombre == 2 + _nb_manuels()
