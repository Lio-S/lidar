"""Tests des outils de l'agent sur les monuments et la BD TOPO : logique et serveur MCP."""

from pathlib import Path
from typing import Any

import anyio
import duckdb
import pandas as pd
import pytest
from mcp import Client
from mcp.types import CallToolResult, ListToolsResult
from shapely.geometry import LineString, Point, box

from lidar_arch.agent.outils_ign import objets_ign_autour
from lidar_arch.agent.outils_monuments import notice_monument
from lidar_arch.agent.serveur import creer_serveur
from lidar_arch.constants import POP_NOTICE_URL
from lidar_arch.db.images import SOURCES_COLONNES, inserer
from lidar_arch.db.monuments import MONUMENTS_COLONNES
from lidar_arch.db.objets_ign import OBJETS_COLONNES
from lidar_arch.db.schema import init_db
from lidar_arch.db.sites import SITES_COLONNES, upsert_sites

OPPIDUM = "PA00081436"
EMPRISE_OPPIDUM = box(860_400, 6_264_300, 860_500, 6_264_400)
DALLE = (860_000, 6_264_000, 861_000, 6_265_000)  # x_min, y_min, x_max, y_max
POINT = (860_450.0, 6_264_350.0)  # dans l'oppidum et dans la dalle
HORS_DALLES = (870_000.0, 6_264_350.0)
RAYON_M = 100.0
X, Y = POINT
# Objets autour du point : (id, couche, nature, toponyme, géométrie), distance dans le commentaire
OBJETS = [
    (
        "V1",
        "zone_d_activite_ou_d_interet",
        "Vestige archéologique",
        "Site archéologique",
        box(X - 10, Y - 10, X + 10, Y + 10),
    ),  # 0 m : le point est dedans
    (
        "T1",
        "troncon_de_route",
        "Chemin",
        None,
        LineString([(X + 5, Y - 50), (X + 5, Y + 50)]),
    ),  # 5 m
    (
        "R1",
        "construction_lineaire",
        "Ruines",
        None,
        LineString([(X + 10, Y - 5), (X + 10, Y + 5)]),
    ),  # 10
    ("B1", "batiment", "Indifférenciée", None, box(X + 15, Y - 5, X + 20, Y + 5)),  # 15 m
    (
        "R2",
        "construction_lineaire",
        "Ruines",
        None,
        LineString([(X + 20, Y - 5), (X + 20, Y + 5)]),
    ),  # 20
    (
        "M1",
        "construction_lineaire",
        "Mur",
        None,
        LineString([(X + 30, Y - 5), (X + 30, Y + 5)]),
    ),  # 30 m
    ("L1", "lieu_dit_non_habite", "Lieu-dit non habité", "Saint-Blaise", Point(X, Y + 40)),  # 40 m
    ("C1", "batiment", "Chapelle", None, box(X + 50, Y - 5, X + 60, Y + 5)),  # 50 m
    ("LOIN", "lieu_dit_non_habite", "Lieu-dit non habité", "Loin", Point(X + 900, Y)),  # 900 m
]
LISTES = ["V1", "R1", "M1", "L1", "C1"]  # R2 : Ruines déjà listées ; T1, B1 : comptés seulement


def _objets() -> pd.DataFrame:
    """Objets aux colonnes de la table `objets_ign`, rectangle englobant compris."""
    ids, couches, natures, toponymes, geometries = zip(*OBJETS, strict=True)
    bornes = pd.DataFrame(
        [g.bounds for g in geometries], columns=["x_min", "y_min", "x_max", "y_max"]
    )
    return pd.DataFrame(
        {
            "id": ids,
            "couche": couches,
            "nature": natures,
            "toponyme": toponymes,
            "precision_m": 2.5,
            "geometrie_wkt": [g.wkt for g in geometries],
        }
    ).join(bornes)[list(OBJETS_COLONNES)]


def _monument() -> pd.DataFrame:
    """Notice de l'oppidum, aux colonnes de la table `monuments`."""
    valeurs = {
        "id": OPPIDUM,
        "titre": "Oppidum Saint-Blaise",
        "protection": "classé MH partiellement",
        "dates_protection": "1943/09/16 : classé MH",
        "precision_protection": "Champs de fouilles",
        "statut_juridique": "propriété de l'État",
        "observations": None,
        "historique": None,
        "siecles": "4e siècle;5e siècle",
        "domaine": None,
        "mise_a_jour": "2026-03-04",
        "notice_url": POP_NOTICE_URL.format(reference=OPPIDUM),
        "emprise_m2": 10_000.0,
        "emprise_source": "Servitude AC1, Géoportail de l'urbanisme, extraite le 2026-11-29",
    }
    return pd.DataFrame([valeurs])[list(MONUMENTS_COLONNES)]


def _sources() -> pd.DataFrame:
    """Sources citées par les deux outils."""
    lignes = [
        (
            "gpu-ac1",
            "Servitudes AC1",
            "GPU",
            None,
            "https://example.org/gpu",
            "Licence Ouverte",
            False,
        ),
        (
            "ign-bdtopo",
            "BD TOPO 3.3",
            "IGN",
            2023,
            "https://example.org/ign",
            "Licence Ouverte 2.0",
            False,
        ),
        (
            "merimee",
            "Base Mérimée",
            "Culture",
            None,
            "https://example.org/pop",
            "Licence Ouverte 2.0",
            False,
        ),
    ]
    sources = pd.DataFrame(lignes, columns=list(SOURCES_COLONNES[:7]))
    return sources.assign(statut="vérifiée", verifiee_le="2026-12-16", remarque=None)


@pytest.fixture
def db(tmp_path: Path) -> Path:
    """Base contenant une dalle, l'oppidum, sa notice, les sources et les objets IGN."""
    chemin = tmp_path / "test.duckdb"
    conn = init_db(chemin)
    try:
        conn.execute(
            "INSERT INTO dalles (id, nom, code, x_min, y_min, x_max, y_max) "
            "VALUES (8606265, 'dalle.laz', '0860_6265', ?, ?, ?, ?)",
            list(DALLE),
        )
        site = pd.DataFrame({"id": [OPPIDUM]}).reindex(columns=list(SITES_COLONNES))
        upsert_sites(
            conn,
            site.assign(
                nom="Oppidum Saint-Blaise",
                ensemble="Saint-Blaise",
                geometrie_wkt=EMPRISE_OPPIDUM.wkt,
                source="Mérimée " + OPPIDUM,
                confiance="haute",
            ),
        )
        inserer(conn, "sources", _sources())
        inserer(conn, "monuments", _monument())
        inserer(conn, "objets_ign", _objets())
    finally:
        conn.close()
    return chemin


@pytest.fixture
def conn(db: Path) -> duckdb.DuckDBPyConnection:
    """Connexion en lecture seule à la base de test."""
    return duckdb.connect(str(db), read_only=True)


# --- notice_monument ---------------------------------------------------------------


def test_notice_monument(conn: duckdb.DuckDBPyConnection) -> None:
    notice = notice_monument(conn, OPPIDUM)
    assert (notice.protection, notice.statut_juridique) == (
        "classé MH partiellement",
        "propriété de l'État",
    )
    assert notice.mise_a_jour == "2026-03-04"  # date rendue en texte
    assert notice.notice_url == POP_NOTICE_URL.format(reference=OPPIDUM)
    assert [source.id for source in notice.sources] == ["gpu-ac1", "merimee"]


def test_notice_monument_reference_inconnue(conn: duckdb.DuckDBPyConnection) -> None:
    with pytest.raises(ValueError, match="Monument historique inconnu : 'SB-REMPART'"):
        notice_monument(conn, "SB-REMPART")


# --- objets_ign_autour -------------------------------------------------------------


def test_objets_ign_autour_liste(conn: duckdb.DuckDBPyConnection) -> None:
    resultat = objets_ign_autour(conn, X, Y, RAYON_M)
    assert resultat.dans_emprise
    # Objets nommés, et le plus proche de chaque type sans nom ; ni route ni maison
    assert [(o.nature, o.distance_m) for o in resultat.objets] == [
        ("Vestige archéologique", 0),
        ("Ruines", 10),
        ("Mur", 30),
        ("Lieu-dit non habité", 40),
        ("Chapelle", 50),
    ]
    assert resultat.objets[0].couche == "lieu d'activité ou d'intérêt"  # libellé, pas la table
    assert resultat.objets_total == len(LISTES) + 1  # R2 compté, non listé
    assert resultat.source is not None and resultat.source.id == "ign-bdtopo"


def test_objets_ign_autour_comptes(conn: duckdb.DuckDBPyConnection) -> None:
    comptes = {
        (c.couche, c.nature): c.nombre for c in objets_ign_autour(conn, X, Y, RAYON_M).comptes
    }
    assert comptes[("construction linéaire", "Ruines")] == 2
    assert comptes[("route ou chemin", "Chemin")] == 1
    assert comptes[("bâtiment", "Indifférenciée")] == 1
    assert sum(comptes.values()) == len(OBJETS) - 1  # tous sauf le lieu-dit lointain


def test_objets_ign_autour_nombre_limite(conn: duckdb.DuckDBPyConnection) -> None:
    resultat = objets_ign_autour(conn, X, Y, RAYON_M, nb_objets=2)
    assert [o.nature for o in resultat.objets] == ["Vestige archéologique", "Ruines"]
    assert resultat.objets_total == len(LISTES) + 1


def test_objets_ign_autour_hors_dalles(conn: duckdb.DuckDBPyConnection) -> None:
    resultat = objets_ign_autour(conn, *HORS_DALLES, RAYON_M)
    assert not resultat.dans_emprise
    assert resultat.objets == [] and resultat.comptes == []


@pytest.mark.parametrize(("rayon_m", "nb_objets"), [(-1.0, 5), (RAYON_M, -1)])
def test_objets_ign_autour_refus_sans_coordonnees(
    conn: duckdb.DuckDBPyConnection, rayon_m: float, nb_objets: int
) -> None:
    with pytest.raises(ValueError, match="négatif") as refus:
        objets_ign_autour(conn, X, Y, rayon_m, nb_objets)
    assert str(int(X)) not in str(refus.value) and str(int(Y)) not in str(refus.value)


# --- Serveur MCP ---------------------------------------------------------------------


def _executer(db: Path, outil: str | None, arguments: dict[str, Any] | None = None) -> Any:
    """Liste les outils (``outil`` vide) ou appelle un outil, par un client MCP en mémoire."""

    async def session() -> Any:
        async with Client(creer_serveur(db)) as client:
            if outil is None:
                return await client.list_tools()
            return await client.call_tool(outil, arguments or {})

    return anyio.run(session)


def test_serveur_publie_les_deux_outils(db: Path) -> None:
    outils: ListToolsResult = _executer(db, None)
    par_nom = {outil.name: outil for outil in outils.tools}
    assert {"notice_monument", "objets_ign_autour"} <= set(par_nom)
    assert par_nom["objets_ign_autour"].input_schema["required"] == ["x", "y", "rayon_m"]
    assert all(par_nom[nom].output_schema for nom in ("notice_monument", "objets_ign_autour"))


def test_serveur_notice_monument(db: Path) -> None:
    resultat: CallToolResult = _executer(db, "notice_monument", {"reference": OPPIDUM})
    assert resultat.structured_content is not None
    assert resultat.structured_content["protection"] == "classé MH partiellement"


def test_serveur_notice_inconnue_lisible_par_le_modele(db: Path) -> None:
    resultat: CallToolResult = _executer(db, "notice_monument", {"reference": "SB-REMPART"})
    assert resultat.is_error
    assert "Monument historique inconnu" in str(resultat.content)


def test_serveur_objets_ign_autour(db: Path, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level("DEBUG"):
        resultat: CallToolResult = _executer(
            db, "objets_ign_autour", {"x": X, "y": Y, "rayon_m": RAYON_M, "nb_objets": 3}
        )
    assert resultat.structured_content is not None
    assert [o["nature"] for o in resultat.structured_content["objets"]] == [
        "Vestige archéologique",
        "Ruines",
        "Mur",
    ]
    assert str(int(X)) not in caplog.text and str(int(Y)) not in caplog.text
