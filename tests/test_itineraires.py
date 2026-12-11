"""Tests de la table `itineraires` (lidar_arch.db.itineraires) et de son fichier versionné."""

from pathlib import Path

import duckdb
import pandas as pd
import pytest
import shapely

from lidar_arch.constants import ITINERAIRES_CSV, SITES_MANUELS, SOURCES_CSV
from lidar_arch.db.images import inserer, lire_csv, lire_sources
from lidar_arch.db.itineraires import ITINERAIRES_COLONNES, main, populate_itineraires
from lidar_arch.db.schema import init_db

RACINE = Path(__file__).resolve().parents[1]


@pytest.fixture
def db(tmp_path: Path) -> Path:
    """Base contenant les sources versionnées et aucun itinéraire."""
    chemin = tmp_path / "test.duckdb"
    conn = init_db(chemin)
    inserer(conn, "sources", lire_sources(RACINE / SOURCES_CSV))
    conn.close()
    return chemin


def _itineraires() -> pd.DataFrame:
    return lire_csv(RACINE / ITINERAIRES_CSV, ITINERAIRES_COLONNES)


def test_fichier_versionne() -> None:
    itineraires = _itineraires()
    sources = lire_sources(RACINE / SOURCES_CSV).set_index("id")["licence"]
    assert itineraires["id"].is_unique
    assert (itineraires["source_id"].map(sources) == "CC BY 4.0").all()
    traces = shapely.from_wkt(itineraires["geometrie_wkt"].to_numpy())
    assert (shapely.get_type_id(traces) == shapely.GeometryType.LINESTRING).all()
    assert shapely.box(850_000, 6_250_000, 880_000, 6_280_000).contains(traces).all()


def test_route_supposee_absente_des_sites() -> None:
    """Un tracé supposé ne devient ni vérité terrain ni zone retirée de l'apprentissage."""
    manuels = pd.read_csv(RACINE / SITES_MANUELS)
    assert not set(_itineraires()["id"]) & set(manuels["id"])
    assert not manuels["geometrie_wkt"].isin(_itineraires()["geometrie_wkt"]).any()


def test_remplissage_idempotent(db: Path, tmp_path: Path) -> None:
    main(["--itineraires", str(RACINE / ITINERAIRES_CSV), "--db", str(db)])
    attendu = len(_itineraires())
    assert populate_itineraires(RACINE / ITINERAIRES_CSV, db) == attendu
    vide = tmp_path / "vide.csv"
    _itineraires().head(0).to_csv(vide, index=False)
    with duckdb.connect(str(db)) as conn:
        assert conn.execute("SELECT count(*) FROM itineraires").fetchall() == [(attendu,)]
    assert populate_itineraires(vide, db) == 0


def test_certitude_inconnue_refusee(db: Path, tmp_path: Path) -> None:
    chemin = tmp_path / "itineraires.csv"
    _itineraires().assign(certitude="probable").to_csv(chemin, index=False)
    with pytest.raises(duckdb.ConstraintException):
        populate_itineraires(chemin, db)
