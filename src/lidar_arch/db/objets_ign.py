"""Table ``objets_ign`` : objets de la BD TOPO sur les dalles étudiées, pour l'agent.

Couches lues : ``BDTOPO_COUCHES`` (lieux nommés, constructions, relief, eau, bâti, routes). Un
objet est gardé s'il touche l'une des dalles de la table ``dalles`` ; sa géométrie est gardée
entière, passée en 2D et arrondie au centimètre, avec son rectangle englobant pour un premier tri
en SQL. Source : BD TOPO 3.3, édition 2023-03-15 (Licence Ouverte 2.0), la première publiée après
la fin du vol LiDAR.

Toponymes exclus : un objet dont le nom figure dans la liste privée ``TOPONYMES_EXCLUS`` (hors Git)
n'entre pas dans la table. Le journal donne leur nombre, jamais leur nom.

La table est vidée puis remplie à chaque exécution (environ 18 000 objets).

Usage : ``python -m lidar_arch.db.objets_ign`` (après ``python -m lidar_arch.db.dalles``).
"""

import argparse
import warnings
from collections.abc import Sequence
from pathlib import Path

import duckdb
import geopandas as gpd
import pandas as pd
import shapely

from lidar_arch.constants import (
    BDTOPO_COUCHES,
    BDTOPO_DIR,
    BDTOPO_GPKG_GLOB,
    TOPONYMES_EXCLUS,
    WKT_DECIMALES,
)
from lidar_arch.db.schema import DB_PATH, init_db
from lidar_arch.logging_config import configure_logging, get_logger

logger = get_logger("lidar_arch.db.objets_ign")

# Colonnes de la table, dans l'ordre de sa définition
OBJETS_COLONNES = (
    "id",
    "couche",
    "nature",
    "toponyme",
    "precision_m",
    "geometrie_wkt",
    "x_min",
    "y_min",
    "x_max",
    "y_max",
)
# Colonnes de la BD TOPO lues, et leur nom dans la table ; une couche sans l'une d'elles la
# laisse vide (`plan_d_eau` n'a pas de précision, `batiment` pas de toponyme)
_COLONNES_BDTOPO = {
    "cleabs": "id",
    "nature": "nature",
    "toponyme": "toponyme",
    "precision_planimetrique": "precision_m",
}


def chemin_bdtopo(dossier: Path = BDTOPO_DIR) -> Path:
    """Trouve le GeoPackage de l'édition retenue dans le dossier de la BD TOPO.

    Parameters
    ----------
    dossier : Path
        Dossier de la BD TOPO téléchargée.

    Returns
    -------
    Path
        Premier GeoPackage trouvé (ordre alphabétique) qui correspond à
        ``BDTOPO_GPKG_GLOB``.

    Raises
    ------
    FileNotFoundError
        Si le dossier ne contient pas de GeoPackage de cette édition.
    """
    trouves = sorted(dossier.rglob(BDTOPO_GPKG_GLOB))
    if not trouves:
        raise FileNotFoundError(f"BD TOPO absente : aucun {BDTOPO_GPKG_GLOB} dans {dossier}")
    return trouves[0]


def lire_toponymes_exclus(chemin: Path = TOPONYMES_EXCLUS) -> frozenset[str]:
    """Lit la liste privée des toponymes exclus, en minuscules ; vide si le fichier est absent.

    Une ligne par toponyme ; les lignes vides et celles qui commencent par ``#`` sont ignorées.

    Parameters
    ----------
    chemin : Path
        Fichier privé des toponymes exclus (hors Git).

    Returns
    -------
    frozenset[str]
        Toponymes en ``casefold`` ; ensemble vide sans fichier.
    """
    if not chemin.is_file():
        return frozenset()
    lignes = (ligne.strip() for ligne in chemin.read_text(encoding="utf-8").splitlines())
    # casefold : comparaison sans majuscules, même pour les lettres accentuées
    return frozenset(ligne.casefold() for ligne in lignes if ligne and not ligne.startswith("#"))


def lire_couche(gpkg: Path, couche: str, emprise: shapely.Geometry) -> pd.DataFrame:
    """Lit les objets d'une couche de la BD TOPO qui touchent l'emprise, aux colonnes de la table.

    Parameters
    ----------
    gpkg : Path
        GeoPackage de la BD TOPO.
    couche : str
        Nom de la table dans le GeoPackage, ex. ``construction_lineaire``.
    emprise : shapely.Geometry
        Zone étudiée en Lambert 93 (réunion des dalles).

    Returns
    -------
    pd.DataFrame
        Colonnes ``OBJETS_COLONNES`` ; vide si la couche n'a aucun objet dans l'emprise.
    """
    with warnings.catch_warnings():
        # Types de champs PostgreSQL du GeoPackage IGN, lus comme du texte : sans effet ici
        warnings.filterwarnings("ignore", message="Field format", category=RuntimeWarning)
        # `bbox` : seuls les objets du rectangle englobant sont lus, puis le filtre est exact
        objets = gpd.read_file(gpkg, layer=couche, bbox=emprise.bounds)
    objets = objets[objets.intersects(emprise)]
    geometries = shapely.force_2d(objets.geometry.to_numpy())
    bornes = shapely.bounds(geometries)  # une ligne par objet : x_min, y_min, x_max, y_max
    lignes = objets.reindex(columns=list(_COLONNES_BDTOPO)).rename(columns=_COLONNES_BDTOPO)
    return lignes.assign(
        couche=couche,
        geometrie_wkt=shapely.to_wkt(geometries, rounding_precision=WKT_DECIMALES),
        x_min=bornes[:, 0],
        y_min=bornes[:, 1],
        x_max=bornes[:, 2],
        y_max=bornes[:, 3],
    )[list(OBJETS_COLONNES)].reset_index(drop=True)


def objets_ign(
    gpkg: Path,
    emprise: shapely.Geometry,
    exclus: frozenset[str] = frozenset(),
    couches: Sequence[str] = tuple(BDTOPO_COUCHES),
) -> pd.DataFrame:
    """Lit les couches de la BD TOPO sur l'emprise, sans les objets aux toponymes exclus.

    ``couches`` : toutes celles de ``BDTOPO_COUCHES`` par défaut ; les tests en donnent moins.

    Parameters
    ----------
    gpkg : Path
        GeoPackage de la BD TOPO.
    emprise : shapely.Geometry
        Zone lue, en Lambert 93 (``emprise_des_dalles``).
    exclus : frozenset[str]
        Toponymes exclus, en ``casefold`` (``lire_toponymes_exclus``).
    couches : Sequence[str]
        Couches lues.

    Returns
    -------
    pd.DataFrame
        Colonnes ``OBJETS_COLONNES``, couches dans l'ordre de ``couches``.
    """
    objets = pd.concat(
        [lire_couche(gpkg, couche, emprise) for couche in couches], ignore_index=True
    )
    retires = objets["toponyme"].str.casefold().isin(exclus)
    if retires.any():
        logger.info("Objets retirés (liste privée de toponymes) : %d", retires.sum())
    return objets[~retires].reset_index(drop=True)


def emprise_des_dalles(conn: duckdb.DuckDBPyConnection) -> shapely.Geometry:
    """Réunit les dalles de la table ``dalles`` en une seule géométrie.

    Parameters
    ----------
    conn : duckdb.DuckDBPyConnection
        Connexion à la base DuckDB.

    Returns
    -------
    shapely.Geometry
        Union des carrés des dalles, en Lambert 93.

    Raises
    ------
    ValueError
        Si la table ``dalles`` est vide.
    """
    coins = conn.execute("SELECT x_min, y_min, x_max, y_max FROM dalles").fetchall()
    if not coins:
        raise ValueError("Table dalles vide : python -m lidar_arch.db.dalles d'abord")
    return shapely.union_all([shapely.box(*coin) for coin in coins])


def populate_objets_ign(
    gpkg: Path,
    db_path: Path,
    exclus_path: Path = TOPONYMES_EXCLUS,
    couches: Sequence[str] = tuple(BDTOPO_COUCHES),
) -> int:
    """Vide la table ``objets_ign`` et la remplit avec les objets de la BD TOPO sur les dalles.

    Parameters
    ----------
    gpkg : Path
        GeoPackage de la BD TOPO.
    db_path : Path
        Base DuckDB (table ``dalles`` remplie).
    exclus_path : Path
        Fichier privé des toponymes exclus.
    couches : Sequence[str]
        Couches lues (``BDTOPO_COUCHES`` par défaut ; les tests en donnent moins).

    Returns
    -------
    int
        Nombre d'objets enregistrés.
    """
    conn = init_db(db_path)
    try:
        exclus = lire_toponymes_exclus(exclus_path)
        objets = objets_ign(gpkg, emprise_des_dalles(conn), exclus, couches)
        conn.execute("DELETE FROM objets_ign")
        # DuckDB lit le DataFrame enregistré sous ce nom : insertion en bloc, sans boucle
        conn.register("objets_lus", objets)
        conn.execute(f"INSERT INTO objets_ign SELECT {', '.join(OBJETS_COLONNES)} FROM objets_lus")
        conn.unregister("objets_lus")
    finally:
        conn.close()
    logger.info("Table objets_ign : %d → %s", len(objets), db_path)
    return len(objets)


def main(argv: Sequence[str] | None = None) -> None:
    """Point d'entrée CLI : remplit la table ``objets_ign``.

    Parameters
    ----------
    argv : Sequence[str] | None
        Arguments de la ligne de commande ; ``None`` pour ``sys.argv``.
    """
    parser = argparse.ArgumentParser(description="Remplit la table `objets_ign`")
    parser.add_argument("--gpkg", type=Path, help="GeoPackage BD TOPO (défaut : édition retenue)")
    parser.add_argument("--db", type=Path, default=DB_PATH)
    args = parser.parse_args(argv)

    configure_logging()
    populate_objets_ign(args.gpkg or chemin_bdtopo(), args.db)


if __name__ == "__main__":
    main()
