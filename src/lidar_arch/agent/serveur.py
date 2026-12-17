"""Serveur MCP des outils de l'agent (SDK ``mcp``) : sites connus, monuments, objets IGN.

Outils, en lecture seule, sans aucune détection :

- ``chercher_sites`` : sites dont le nom, le type ou l'ensemble contient des mots ;
- ``sites_autour`` : sites à moins d'un rayon d'un point Lambert 93 ;
- ``fiche_site`` : nature, période et sources, images d'un site (``agent.outils_sites``) ;
- ``notice_monument`` : protection et emprise d'un Monument historique
  (``agent.outils_monuments``) ;
- ``objets_ign_autour`` : objets de la BD TOPO autour d'un point (``agent.outils_ign``) ;
- ``chercher_passages`` : passages du corpus qui répondent à une question
  (``agent.outils_corpus``).

La base DuckDB est ouverte en lecture seule à chaque appel : les outils synchrones tournent chacun
dans un fil d'exécution, et une connexion DuckDB ne se partage pas entre fils. Le modèle
d'embeddings de ``chercher_passages`` n'est chargé qu'au premier appel de cet outil.

Transport stdio : le client (l'agent LangGraph par ``agent.adaptateur``, ou un inspecteur MCP)
lance le serveur depuis la racine du projet et lui parle par l'entrée et la sortie standard ; les
journaux vont sur la sortie d'erreur. Aucune coordonnée n'est journalisée ni reprise dans un
message d'erreur : le point demandé peut être celui d'une anomalie inconnue (``CLAUDE.md``).

Usage : ``python -m lidar_arch.agent.serveur [--db data/lidar_arch.duckdb]``
"""

import argparse
import threading
from collections.abc import Generator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated

import duckdb
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from lidar_arch.agent import outils_corpus, outils_ign, outils_monuments, outils_sites
from lidar_arch.agent.outils_corpus import Passages
from lidar_arch.agent.outils_ign import ObjetsIGN
from lidar_arch.agent.outils_monuments import NoticeMonument
from lidar_arch.agent.outils_sites import FicheSite, SiteResume, SitesAutour
from lidar_arch.constants import IMAGES_PAR_FICHE, OBJETS_IGN_MAX, RAG_RESULTATS
from lidar_arch.db.schema import DB_PATH
from lidar_arch.logging_config import configure_logging
from lidar_arch.rag.embeddings import Embedder, ModeleOuvert

NOM_SERVEUR = "lidar-arch"
# Envoyées au client à la connexion : consignes communes aux outils, lues par le modèle
INSTRUCTIONS = (
    "Sites archéologiques et monuments connus autour de l'oppidum de Saint-Blaise "
    "(Saint-Mitre-les-Remparts, Bouches-du-Rhône) : Monuments historiques (Mérimée) et sites "
    "publiés ; objets cartographiés par l'IGN (BD TOPO) : noms de lieux, constructions en service "
    "ou en ruine, sans datation ; passages des textes du corpus (articles, notices, Wikipédia). "
    "Coordonnées en Lambert 93 (EPSG:2154, mètres). Citer la source de chaque fait ; une image non "
    "affichable se donne par le lien vers sa page, une source « à vérifier » est signalée comme "
    "telle."
)
# Outils sans effet sur la base, au résultat fixé par leurs arguments, sans accès extérieur
LECTURE_SEULE = ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False)


@contextmanager
def lecture(db_path: Path) -> Generator[duckdb.DuckDBPyConnection, None, None]:
    """Ouvre la base en lecture seule le temps d'un appel d'outil, puis la ferme.

    Une ``ValueError`` levée par l'outil (argument refusé, site inconnu) devient une ``ToolError`` :
    le SDK transmet son message au modèle, qui peut corriger son appel. Toute autre exception
    n'arrive au modèle que sous la forme « Error executing tool … », sans son message.

    Parameters
    ----------
    db_path : Path
        Base DuckDB.

    Yields
    ------
    duckdb.DuckDBPyConnection
        Connexion en lecture seule, fermée à la sortie du bloc.

    Raises
    ------
    ToolError
        Si l'outil lève une ``ValueError`` (argument refusé, site inconnu).
    """
    conn = duckdb.connect(str(db_path), read_only=True)
    try:
        yield conn
    except ValueError as erreur:
        raise ToolError(str(erreur)) from erreur
    finally:
        conn.close()


def creer_serveur(db_path: Path = DB_PATH, embedder: Embedder | None = None) -> MCPServer:
    """Crée le serveur MCP et y enregistre les outils : sites connus, monuments, objets IGN, corpus.

    Parameters
    ----------
    db_path : Path
        Base DuckDB remplie (tables ``sites``, ``images``, ``sources``, ``dalles``,
        ``monuments``, ``objets_ign``, ``chunks``).
    embedder : Embedder | None
        Modèle d'embeddings des passages ; ``None`` : ``ModeleOuvert``, chargé au premier appel de
        ``chercher_passages``.

    Returns
    -------
    MCPServer
        Serveur prêt à lancer (``run("stdio")``) ou à tester en mémoire (``mcp.Client``).

    Raises
    ------
    FileNotFoundError
        Si la base n'existe pas.
    """
    if not db_path.is_file():
        raise FileNotFoundError(f"Base DuckDB absente : {db_path}")
    serveur = MCPServer(name=NOM_SERVEUR, instructions=INSTRUCTIONS)
    # Modèle d'embeddings partagé par les appels : chargé une fois, sous verrou (outils en fils)
    modele: list[Embedder] = [embedder] if embedder is not None else []
    verrou = threading.Lock()

    def embeddings() -> Embedder:
        """Renvoie le modèle d'embeddings, chargé au premier appel.

        Returns
        -------
        Embedder
            Modèle donné à ``creer_serveur``, sinon ``ModeleOuvert`` chargé une seule fois.
        """
        with verrou:
            if not modele:
                modele.append(ModeleOuvert())
            return modele[0]

    # Chaque outil : sa docstring est la description que lit le modèle pour le choisir, chaque
    # `Field(description=…)` décrit un argument ; le type de retour (pydantic) donne le schéma de
    # la réponse. Le travail est fait dans les modules `outils_*`, testables sans MCP, où entrées et
    # sorties sont décrites. Ici, pas de sections Parameters ni Returns : elles allongeraient la
    # description envoyée au modèle à chaque appel.

    @serveur.tool(annotations=LECTURE_SEULE)
    def chercher_sites(
        texte: Annotated[
            str, Field(description="Mots du nom, du type ou de l'ensemble ; vide : tous les sites")
        ] = "",
    ) -> list[SiteResume]:
        """Trouve les sites connus à partir de mots (accents et majuscules ignorés).

        Ne garde que les sites qui contiennent le plus de ces mots.
        """
        with lecture(db_path) as conn:
            return outils_sites.chercher_sites(conn, texte)

    @serveur.tool(annotations=LECTURE_SEULE)
    def sites_autour(
        x: Annotated[float, Field(description="Abscisse Lambert 93 (m)")],
        y: Annotated[float, Field(description="Ordonnée Lambert 93 (m)")],
        rayon_m: Annotated[float, Field(ge=0, description="Distance maximale au site (m)")],
    ) -> SitesAutour:
        """Liste les sites connus à moins de rayon_m mètres d'un point Lambert 93.

        Du plus proche au plus loin ; dit aussi si le point est dans la zone étudiée.
        """
        with lecture(db_path) as conn:
            return outils_sites.sites_autour(conn, x, y, rayon_m)

    @serveur.tool(annotations=LECTURE_SEULE)
    def fiche_site(
        site_id: Annotated[str, Field(description="Identifiant donné par chercher_sites")],
        nb_images: Annotated[
            int, Field(ge=0, description="Nombre maximal d'images, les affichables d'abord")
        ] = IMAGES_PAR_FICHE,
    ) -> FicheSite:
        """Donne la nature d'un site connu, sa période et sa source, la confiance.

        Donne aussi ses images, les affichables d'abord, et les sources de ces images.
        """
        with lecture(db_path) as conn:
            return outils_sites.fiche_site(conn, site_id, nb_images)

    @serveur.tool(annotations=LECTURE_SEULE)
    def notice_monument(
        reference: Annotated[
            str, Field(description="Référence Mérimée (PA…), identifiant donné par chercher_sites")
        ],
    ) -> NoticeMonument:
        """Donne la protection d'un Monument historique : classé ou inscrit, date, parties.

        Donne aussi son propriétaire, ses siècles de construction, la surface protégée et le
        lien vers sa notice publique.
        """
        with lecture(db_path) as conn:
            return outils_monuments.notice_monument(conn, reference)

    @serveur.tool(annotations=LECTURE_SEULE)
    def objets_ign_autour(
        x: Annotated[float, Field(description="Abscisse Lambert 93 (m)")],
        y: Annotated[float, Field(description="Ordonnée Lambert 93 (m)")],
        rayon_m: Annotated[float, Field(ge=0, description="Distance maximale à l'objet (m)")],
        nb_objets: Annotated[
            int, Field(ge=0, description="Nombre maximal d'objets listés, les plus proches d'abord")
        ] = OBJETS_IGN_MAX,
    ) -> ObjetsIGN:
        """Liste ce que l'IGN cartographie autour d'un point Lambert 93 (BD TOPO).

        Lieux nommés, ruines, murs, chapelles, reliefs et points d'eau, du plus proche au plus
        loin ; maisons et routes comptées sans être listées. La BD TOPO ne date rien :
        « Ruines » ou « Vestige archéologique » ne dit pas l'époque de l'objet.
        """
        with lecture(db_path) as conn:
            return outils_ign.objets_ign_autour(conn, x, y, rayon_m, nb_objets)

    @serveur.tool(annotations=LECTURE_SEULE)
    def chercher_passages(
        question: Annotated[str, Field(description="Question ou mots à chercher, en français")],
        n: Annotated[
            int, Field(ge=1, le=10, description="Nombre maximal de passages")
        ] = RAG_RESULTATS,
    ) -> Passages:
        """Cherche dans les textes du corpus les passages qui répondent à une question.

        Articles, notices et pages Wikipédia sur les sites du secteur ; chaque passage est rendu
        avec ses pages et l'identifiant de sa source, à citer.
        """
        with lecture(db_path) as conn:
            return outils_corpus.chercher_passages(conn, embeddings(), question, n)

    return serveur


def main(argv: Sequence[str] | None = None) -> None:
    """Point d'entrée CLI : lance le serveur MCP en stdio.

    Parameters
    ----------
    argv : Sequence[str] | None
        Arguments de la ligne de commande ; ``None`` pour ``sys.argv``.
    """
    parser = argparse.ArgumentParser(description="Serveur MCP des outils de l'agent (stdio)")
    parser.add_argument("--db", type=Path, default=DB_PATH)
    args = parser.parse_args(argv)

    configure_logging()
    creer_serveur(args.db).run("stdio")


if __name__ == "__main__":
    main()
