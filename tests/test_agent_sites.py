"""Tests des outils de l'agent sur les sites connus (lidar_arch.agent) : logique et serveur MCP."""

import os
import sys
from collections.abc import Callable, Coroutine
from pathlib import Path
from typing import Any

import anyio
import duckdb
import pandas as pd
import pytest
from mcp import Client, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.server import MCPServer
from mcp.types import CallToolResult, ListToolsResult
from shapely.geometry import box

from lidar_arch.agent import serveur as module_serveur
from lidar_arch.agent.outils_sites import (
    FicheSite,
    SiteProche,
    chercher_sites,
    fiche_site,
    mots_recherches,
    normaliser,
    sites_autour,
)
from lidar_arch.agent.serveur import NOM_SERVEUR, creer_serveur, main
from lidar_arch.db.images import IMAGES_COLONNES, SOURCES_COLONNES, inserer
from lidar_arch.db.schema import init_db
from lidar_arch.db.sites import SITES_COLONNES, upsert_sites

OPPIDUM, CHAPELLE, EGLISE = "PA00081436", "PA00081434", "PA00081520"
# Emprises fictives en Lambert 93, au voisinage réel de l'oppidum, dans une dalle de 1 km
EMPRISE_OPPIDUM = box(860_400, 6_264_300, 860_500, 6_264_400)
EMPRISE_CHAPELLE = box(860_490, 6_264_676, 860_505, 6_264_692)
EMPRISE_EGLISE = box(858_000, 6_263_000, 858_020, 6_263_030)
DALLE = (860_000, 6_264_000, 861_000, 6_265_000)  # x_min, y_min, x_max, y_max
DANS_OPPIDUM = (860_450.0, 6_264_350.0)
HORS_DALLES = (858_010.0, 6_263_010.0)  # dans l'église, hors de la seule dalle de la base
NOTE_PRIVEE = "note de travail sur le tracé"


def _sites() -> pd.DataFrame:
    """Trois sites aux colonnes de la table `sites` ; l'église n'est pas datée."""
    lignes = [
        (OPPIDUM, "Oppidum Saint-Blaise", "Saint-Blaise", "site archéologique, oppidum", 301, 500),
        (CHAPELLE, "Chapelle Saint-Blaise", "Saint-Blaise", "chapelle", 1001, 1600),
        (EGLISE, "Église Saint-Blaise", "Village de Saint-Mitre", "église", None, None),
    ]
    sites = pd.DataFrame(lignes, columns=["id", "nom", "ensemble", "type", "debut", "fin"])
    sites = sites.astype({"debut": "Int64", "fin": "Int64"}).reindex(columns=list(SITES_COLONNES))
    return sites.assign(
        periode_texte="texte de la source",
        periode_source="Mérimée, siècles de construction",
        geometrie_wkt=[g.wkt for g in (EMPRISE_OPPIDUM, EMPRISE_CHAPELLE, EMPRISE_EGLISE)],
        geometrie_source="AC1 (essai)",
        source="Mérimée " + sites["id"],
        confiance="haute",
        notes=NOTE_PRIVEE,
    )


def _sources() -> pd.DataFrame:
    """Une source vérifiée, une à vérifier."""
    lignes = [
        ("revue", "Article", "A. Auteur", 2026, "https://example.org", "CC BY 4.0", True),
        ("plan", "Plan ancien", "B. Auteur", 1970, "https://example.org/plan", "?", False),
    ]
    sources = pd.DataFrame(lignes, columns=list(SOURCES_COLONNES[:7]))
    return sources.assign(
        statut=["vérifiée", "à vérifier"], verifiee_le=["2026-12-10", None], remarque=None
    )


def _images() -> pd.DataFrame:
    """Trois images de l'oppidum : une libre, une réservée avec l'adresse du fichier, un plan."""
    communes = ["13098", "13"]
    lignes = [
        ("revue:1", OPPIDUM, *communes, "tour", "photo", "Tour", 2020, "C. Photo", "revue"),
        ("revue:2", OPPIDUM, *communes, "rempart", "photo", "Rempart", 2021, "D. Photo", "revue"),
        ("plan:1", OPPIDUM, *communes, "site", "plan", "Plan du site", 1970, None, "plan"),
    ]
    images = pd.DataFrame(lignes, columns=list(IMAGES_COLONNES[:10]))
    return images.assign(
        repere=["Fig. 1", "Fig. 2", "pl. 3"],
        page_url=["https://example.org/1", "https://example.org/2", "https://example.org/plan"],
        image_url=["https://example.org/1.jpg", "https://example.org/2.jpg", None],
        licence=["CC BY-SA 4.0", "droits réservés", "à vérifier"],
        affichable=[True, False, False],
        consulte_le="2026-12-10",
    )[list(IMAGES_COLONNES)]


@pytest.fixture
def db(tmp_path: Path) -> Path:
    """Base contenant une dalle, trois sites, deux sources et trois images de l'oppidum."""
    chemin = tmp_path / "test.duckdb"
    conn = init_db(chemin)
    try:
        conn.execute(
            "INSERT INTO dalles (id, nom, code, x_min, y_min, x_max, y_max) "
            "VALUES (8606265, 'dalle.laz', '0860_6265', ?, ?, ?, ?)",
            list(DALLE),
        )
        upsert_sites(conn, _sites())
        inserer(conn, "sources", _sources())
        inserer(conn, "images", _images())
    finally:
        conn.close()
    return chemin


@pytest.fixture
def conn(db: Path) -> duckdb.DuckDBPyConnection:
    """Connexion en lecture seule à la base de test."""
    return duckdb.connect(str(db), read_only=True)


def _ids(sites: list[Any]) -> list[str]:
    return [site.id for site in sites]


# --- Logique des outils ------------------------------------------------------------


def test_normaliser_retire_accents_majuscules_et_ponctuation() -> None:
    textes = pd.Series(["Église Saint-Blaise (ruines)", "l'Oppidum"])
    assert normaliser(textes).tolist() == ["eglise saint blaise ruines", "l oppidum"]


def test_mots_recherches_sans_mots_courts_ni_doublons() -> None:
    assert mots_recherches("La chapelle de l'oppidum, chapelle") == ["chapelle", "oppidum"]
    assert mots_recherches("de la") == []


@pytest.mark.parametrize(
    ("texte", "attendus"),
    [
        ("chapelle de Saint-Blaise", [CHAPELLE]),  # le meilleur score seul
        ("EGLISE", [EGLISE]),  # accents et majuscules ignorés
        ("oppid", [OPPIDUM]),  # début de mot
        ("Saint-Blaise", [OPPIDUM, CHAPELLE, EGLISE]),  # égalité : par identifiant
        ("saint mitre", [EGLISE]),  # l'ensemble est cherché
        ("pa00081520", [EGLISE]),  # l'identifiant aussi
        ("blaisette", []),  # un mot du site ne retrouve pas un mot plus long
    ],
)
def test_chercher_sites(conn: duckdb.DuckDBPyConnection, texte: str, attendus: list[str]) -> None:
    assert _ids(chercher_sites(conn, texte)) == sorted(attendus)


def test_chercher_sites_sans_mot_utile_rend_tout_par_ensemble(
    conn: duckdb.DuckDBPyConnection,
) -> None:
    # Saint-Blaise (chapelle, oppidum), puis Village de Saint-Mitre
    assert _ids(chercher_sites(conn, "de")) == [CHAPELLE, OPPIDUM, EGLISE]


def test_sites_autour_du_plus_proche_au_plus_loin(conn: duckdb.DuckDBPyConnection) -> None:
    reponse = sites_autour(conn, *DANS_OPPIDUM, rayon_m=500)
    assert reponse.dans_emprise
    assert _ids(reponse.sites) == [OPPIDUM, CHAPELLE]
    assert reponse.sites[0].distance_m == 0
    assert "geometrie_wkt" not in SiteProche.model_fields


def test_sites_autour_hors_des_dalles(conn: duckdb.DuckDBPyConnection) -> None:
    reponse = sites_autour(conn, *HORS_DALLES, rayon_m=0)
    assert not reponse.dans_emprise
    assert _ids(reponse.sites) == [EGLISE]
    assert reponse.sites[0].debut is None  # valeur manquante de DuckDB rendue vide


def test_sites_autour_rayon_negatif_sans_coordonnees(conn: duckdb.DuckDBPyConnection) -> None:
    with pytest.raises(ValueError, match="Rayon négatif") as erreur:
        sites_autour(conn, *DANS_OPPIDUM, rayon_m=-1)
    assert "860" not in str(erreur.value)


def test_fiche_site_sans_notes_de_travail(conn: duckdb.DuckDBPyConnection) -> None:
    fiche = fiche_site(conn, OPPIDUM).model_dump()
    assert fiche["periode_source"] == "Mérimée, siècles de construction"
    assert fiche["debut"] == 301
    assert fiche["visible_mnt"] is None
    assert "notes" not in fiche and "geometrie_source" not in fiche
    assert NOTE_PRIVEE not in str(fiche)


def test_fiche_site_images_affichables_d_abord(conn: duckdb.DuckDBPyConnection) -> None:
    fiche = fiche_site(conn, OPPIDUM)
    # Affichables d'abord, puis par sujet (« rempart » avant « site »)
    assert [image.id for image in fiche.images] == ["revue:1", "revue:2", "plan:1"]
    assert fiche.images_total == len(fiche.images)


def test_fiche_site_image_reservee_par_sa_page_seulement(conn: duckdb.DuckDBPyConnection) -> None:
    images = {image.id: image for image in fiche_site(conn, OPPIDUM).images}
    assert images["revue:1"].image_url == "https://example.org/1.jpg"
    assert images["revue:2"].image_url is None
    assert images["revue:2"].page_url == "https://example.org/2"


def test_fiche_site_sources_des_images(conn: duckdb.DuckDBPyConnection) -> None:
    sources = fiche_site(conn, OPPIDUM).sources
    assert [(source.id, source.statut) for source in sources] == [
        ("plan", "à vérifier"),
        ("revue", "vérifiée"),
    ]


def test_fiche_site_nombre_d_images_limite(conn: duckdb.DuckDBPyConnection) -> None:
    fiche = fiche_site(conn, OPPIDUM, nb_images=1)
    assert [image.id for image in fiche.images] == ["revue:1"]
    assert fiche.images_total == len(_images())
    assert len(fiche.sources) == len(_sources())  # sources de toutes les images


def test_fiche_site_sans_image(conn: duckdb.DuckDBPyConnection) -> None:
    fiche = fiche_site(conn, CHAPELLE)
    assert (fiche.images, fiche.images_total, fiche.sources) == ([], 0, [])


@pytest.mark.parametrize(
    ("site_id", "nb_images", "message"),
    [("PA00000000", 1, "Site inconnu"), (OPPIDUM, -1, "Nombre d'images négatif")],
)
def test_fiche_site_refus(
    conn: duckdb.DuckDBPyConnection, site_id: str, nb_images: int, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        fiche_site(conn, site_id, nb_images)


# --- Serveur MCP --------------------------------------------------------------------


def _executer[T](appel: Callable[[Client], Coroutine[Any, Any, T]], cible: Any) -> T:
    """Exécute ``appel`` avec un client MCP connecté à ``cible`` (serveur ou transport)."""

    async def session() -> T:
        async with Client(cible) as client:
            return await appel(client)

    return anyio.run(session)


def _appeler(db: Path, outil: str, arguments: dict[str, Any]) -> CallToolResult:
    """Appel d'un outil par un client MCP en mémoire."""
    return _executer(lambda client: client.call_tool(outil, arguments), creer_serveur(db))


def test_serveur_publie_ses_outils_en_lecture_seule(db: Path) -> None:
    outils: ListToolsResult = _executer(lambda client: client.list_tools(), creer_serveur(db))
    par_nom = {outil.name: outil for outil in outils.tools}
    assert sorted(par_nom) == [
        "chercher_passages",
        "chercher_sites",
        "fiche_site",
        "notice_monument",
        "objets_ign_autour",
        "sites_autour",
    ]
    assert all(outil.annotations and outil.annotations.read_only_hint for outil in outils.tools)
    assert all(outil.output_schema for outil in outils.tools)
    assert par_nom["sites_autour"].input_schema["required"] == ["x", "y", "rayon_m"]


def test_serveur_sites_autour(db: Path) -> None:
    x, y = DANS_OPPIDUM
    resultat = _appeler(db, "sites_autour", {"x": x, "y": y, "rayon_m": 500})
    assert not resultat.is_error
    assert resultat.structured_content is not None
    assert resultat.structured_content["dans_emprise"] is True
    assert [site["id"] for site in resultat.structured_content["sites"]] == [OPPIDUM, CHAPELLE]


def test_serveur_fiche_site(db: Path) -> None:
    resultat = _appeler(db, "fiche_site", {"site_id": OPPIDUM, "nb_images": 2})
    assert resultat.structured_content is not None
    fiche = FicheSite.model_validate(resultat.structured_content)
    assert (len(fiche.images), fiche.images_total) == (2, len(_images()))


def test_serveur_chercher_sites(db: Path) -> None:
    resultat = _appeler(db, "chercher_sites", {"texte": "chapelle"})
    assert resultat.structured_content is not None
    assert [site["id"] for site in resultat.structured_content["result"]] == [CHAPELLE]


def test_serveur_site_inconnu_lisible_par_le_modele(db: Path) -> None:
    resultat = _appeler(db, "fiche_site", {"site_id": "PA00000000"})
    assert resultat.is_error
    assert "Site inconnu : 'PA00000000'" in str(resultat.content)


def test_serveur_ne_journalise_pas_les_coordonnees(
    db: Path, caplog: pytest.LogCaptureFixture
) -> None:
    x, y = DANS_OPPIDUM
    with caplog.at_level("DEBUG"):
        refus = _appeler(db, "sites_autour", {"x": x, "y": y, "rayon_m": -1})
        _appeler(db, "sites_autour", {"x": x, "y": y, "rayon_m": 10})
    assert refus.is_error
    assert caplog.records  # le refus est bien journalisé
    assert str(int(x)) not in caplog.text and str(int(y)) not in caplog.text


def test_serveur_base_absente(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="Base DuckDB absente"):
        creer_serveur(tmp_path / "absente.duckdb")


def test_main_lance_le_serveur_en_stdio(db: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lances: list[tuple[str, str]] = []
    monkeypatch.setattr(
        MCPServer, "run", lambda serveur, transport: lances.append((serveur.name, transport))
    )
    main(["--db", str(db)])
    assert lances == [(NOM_SERVEUR, "stdio")]


def test_serveur_en_sous_processus_stdio(db: Path, tmp_path: Path) -> None:
    """Lancement réel (``python -m``), journaux en DEBUG sans les coordonnées demandées."""
    parametres = StdioServerParameters(
        command=sys.executable,
        args=["-m", module_serveur.__name__, "--db", str(db)],
        env={**os.environ, "LOG_LEVEL": "DEBUG"},
    )
    x, y = DANS_OPPIDUM
    journal = tmp_path / "stderr.log"
    with journal.open("w") as erreurs:
        resultat: CallToolResult = _executer(
            lambda client: client.call_tool("sites_autour", {"x": x, "y": y, "rayon_m": 0}),
            stdio_client(parametres, errlog=erreurs),
        )
    assert resultat.structured_content is not None
    assert [site["id"] for site in resultat.structured_content["sites"]] == [OPPIDUM]
    erreurs_lues = journal.read_text()
    assert NOM_SERVEUR in erreurs_lues  # le journal DEBUG est bien écrit
    assert str(int(x)) not in erreurs_lues and str(int(y)) not in erreurs_lues
