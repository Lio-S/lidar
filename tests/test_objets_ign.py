"""Tests de la table `objets_ign` (lidar_arch.db.objets_ign) : objets de la BD TOPO sur les dalles."""

from pathlib import Path

import duckdb
import geopandas as gpd
import pytest
import shapely
from shapely.geometry import LineString, Point, Polygon, box

from lidar_arch.constants import CRS_EPSG
from lidar_arch.db import objets_ign as module
from lidar_arch.db.objets_ign import (
    OBJETS_COLONNES,
    chemin_bdtopo,
    emprise_des_dalles,
    lire_couche,
    lire_toponymes_exclus,
    objets_ign,
    populate_objets_ign,
)
from lidar_arch.db.schema import init_db

DALLE = (860_000, 6_264_000, 861_000, 6_265_000)  # x_min, y_min, x_max, y_max
EMPRISE = box(*DALLE)
COUCHES = ("batiment", "lieu_dit_non_habite", "plan_d_eau")
LIEU_PROTEGE = "Lieu Protégé"


def _ecrire_gpkg(chemin: Path) -> Path:
    """Trois couches : bâtiments (un hors de la dalle), lieux-dits, plan d'eau en 3D sans précision."""
    batiments = gpd.GeoDataFrame(
        {
            "cleabs": ["BAT1", "BAT2"],
            "nature": ["Chapelle", "Indifférenciée"],
            "precision_planimetrique": [2.5, 2.5],
        },
        geometry=[
            box(860_100, 6_264_100, 860_110, 6_264_110),
            box(870_000, 6_264_100, 870_010, 6_264_110),
        ],
        crs=CRS_EPSG,
    )
    lieux = gpd.GeoDataFrame(
        {
            "cleabs": ["LD1", "LD2"],
            "nature": "Lieu-dit non habité",
            "toponyme": ["Saint-Blaise", LIEU_PROTEGE],
            "precision_planimetrique": 30.0,
        },
        geometry=[Point(860_500, 6_264_500), Point(860_600, 6_264_600)],
        crs=CRS_EPSG,
    )
    eau = gpd.GeoDataFrame(
        {"cleabs": ["EAU1"], "nature": ["Retenue"], "toponyme": ["Étang de Citis"]},
        # Polygone 3D, comme dans la BD TOPO : passé en 2D dans la table
        geometry=[
            Polygon([(860_700, 6_264_700, 5), (860_800, 6_264_700, 5), (860_800, 6_264_800, 5)])
        ],
        crs=CRS_EPSG,
    )
    for nom, couche in zip(COUCHES, (batiments, lieux, eau), strict=True):
        couche.to_file(chemin, layer=nom, driver="GPKG")
    return chemin


@pytest.fixture
def gpkg(tmp_path: Path) -> Path:
    return _ecrire_gpkg(tmp_path / "bdtopo.gpkg")


@pytest.fixture
def db(tmp_path: Path) -> Path:
    """Base avec une seule dalle."""
    chemin = tmp_path / "test.duckdb"
    conn = init_db(chemin)
    conn.execute(
        "INSERT INTO dalles (id, nom, code, x_min, y_min, x_max, y_max) "
        "VALUES (8606265, 'dalle.laz', '0860_6265', ?, ?, ?, ?)",
        list(DALLE),
    )
    conn.close()
    return chemin


@pytest.fixture
def exclus(tmp_path: Path) -> Path:
    """Liste privée : un commentaire, une ligne vide, un toponyme en minuscules."""
    chemin = tmp_path / "toponymes_exclus.txt"
    chemin.write_text(f"# commentaire\n\n{LIEU_PROTEGE.lower()}\n", encoding="utf-8")
    return chemin


def test_chemin_bdtopo(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="BD TOPO absente"):
        chemin_bdtopo(tmp_path)
    attendu = tmp_path / "livraison" / "BDT_3-3_GPKG_LAMB93_D013-ED2023-03-15.gpkg"
    attendu.parent.mkdir()
    attendu.touch()
    assert chemin_bdtopo(tmp_path) == attendu


def test_lire_toponymes_exclus(exclus: Path, tmp_path: Path) -> None:
    assert lire_toponymes_exclus(exclus) == frozenset({LIEU_PROTEGE.casefold()})
    assert lire_toponymes_exclus(tmp_path / "absent.txt") == frozenset()


def test_lire_couche_garde_l_emprise(gpkg: Path) -> None:
    batiments = lire_couche(gpkg, "batiment", EMPRISE)
    assert list(batiments.columns) == list(OBJETS_COLONNES)
    assert batiments["id"].tolist() == ["BAT1"]  # BAT2 est hors de la dalle
    assert batiments["toponyme"].isna().all()  # la couche n'a pas de toponyme
    assert batiments.loc[0, ["x_min", "y_min", "x_max", "y_max"]].tolist() == [
        860_100,
        6_264_100,
        860_110,
        6_264_110,
    ]


def test_lire_couche_passe_en_2d_sans_precision(gpkg: Path) -> None:
    eau = lire_couche(gpkg, "plan_d_eau", EMPRISE)
    geometrie = shapely.from_wkt(eau.loc[0, "geometrie_wkt"])
    assert not shapely.has_z(geometrie)
    assert eau["precision_m"].isna().all()


def test_objets_ign_sans_les_toponymes_exclus(gpkg: Path, exclus: Path) -> None:
    objets = objets_ign(gpkg, EMPRISE, lire_toponymes_exclus(exclus), COUCHES)
    assert objets["id"].tolist() == ["BAT1", "LD1", "EAU1"]
    assert objets["couche"].tolist() == list(COUCHES)
    # Sans liste privée, le lieu reste
    assert "LD2" in objets_ign(gpkg, EMPRISE, frozenset(), COUCHES)["id"].tolist()


def test_populate_objets_ign_remplace_le_contenu(gpkg: Path, db: Path, exclus: Path) -> None:
    assert populate_objets_ign(gpkg, db, exclus, COUCHES) == 3
    assert populate_objets_ign(gpkg, db, exclus, COUCHES) == 3  # vidée puis remplie à nouveau
    with duckdb.connect(str(db), read_only=True) as conn:
        lignes = conn.execute("SELECT id, couche, toponyme FROM objets_ign ORDER BY id").fetchall()
    assert lignes == [
        ("BAT1", "batiment", None),
        ("EAU1", "plan_d_eau", "Étang de Citis"),
        ("LD1", "lieu_dit_non_habite", "Saint-Blaise"),
    ]


def test_emprise_des_dalles(db: Path, tmp_path: Path) -> None:
    with duckdb.connect(str(db), read_only=True) as conn:
        assert emprise_des_dalles(conn).equals(EMPRISE)
    with init_db(tmp_path / "vide.duckdb") as conn, pytest.raises(ValueError, match="dalles vide"):
        emprise_des_dalles(conn)


def test_main(gpkg: Path, db: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    appels: list[tuple[Path, Path]] = []

    def populate_factice(gpkg_lu: Path, db_lue: Path) -> int:
        """Remplace le chargement : note seulement les chemins reçus."""
        appels.append((gpkg_lu, db_lue))
        return 0

    monkeypatch.setattr(module, "populate_objets_ign", populate_factice)
    module.main(["--gpkg", str(gpkg), "--db", str(db)])
    assert appels == [(gpkg, db)]


def test_lire_couche_ligne(tmp_path: Path) -> None:
    """Une ligne qui sort de la dalle est gardée entière, avec son rectangle englobant."""
    chemin = tmp_path / "routes.gpkg"
    gpd.GeoDataFrame(
        {"cleabs": ["R1"], "nature": ["Chemin"], "precision_planimetrique": [2.5]},
        geometry=[LineString([(860_900, 6_264_500), (861_100, 6_264_500)])],
        crs=CRS_EPSG,
    ).to_file(chemin, layer="troncon_de_route", driver="GPKG")
    routes = lire_couche(chemin, "troncon_de_route", EMPRISE)
    assert routes.loc[0, ["x_min", "x_max"]].tolist() == [860_900, 861_100]
