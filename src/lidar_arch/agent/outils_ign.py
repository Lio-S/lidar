"""Outil de l'agent sur la BD TOPO : objets cartographiés par l'IGN autour d'un point.

- ``objets_ign_autour`` : liste les lieux nommés, constructions, reliefs et points d'eau à moins
  d'un rayon d'un point Lambert 93, du plus proche au plus loin : chaque objet nommé, et pour les
  objets sans nom le plus proche de chaque type et nature. Tous sont comptés ; les maisons, les
  routes et les voies ferrées le sont sans être listées. Dit aussi si le point est dans la zone
  étudiée.

Lecture seule des tables ``objets_ign``, ``dalles`` et ``sources``. Ce que l'IGN cartographie aide
à lire un clic : un nom de lieu, une ruine, un mur de soutènement, ou un objet moderne qui explique
le relief (route, stade). Chaque objet porte la précision de position annoncée par l'IGN : 2,5 m
pour la plupart des constructions, 30 m pour un lieu-dit.
"""

import duckdb
import pandas as pd
import shapely
from pydantic import BaseModel, Field

from lidar_arch.agent.outils_sites import (
    COLONNES_SOURCE,
    SourceDocument,
    enregistrements,
    point_dans_emprise,
)
from lidar_arch.constants import (
    BDTOPO_BATIMENTS_COMPTES,
    BDTOPO_COUCHES,
    BDTOPO_COUCHES_COMPTEES,
    OBJETS_IGN_MAX,
    SOURCE_BDTOPO,
)

# --- Réponses des outils (schémas publiés par le serveur MCP) -------------------------------------


class ObjetIGN(BaseModel):
    """Objet cartographié par l'IGN, sans sa géométrie."""

    couche: str = Field(description="Type d'objet de la BD TOPO, ex. « construction linéaire »")
    nature: str | None = Field(description="Nature donnée par l'IGN, ex. « Ruines »")
    toponyme: str | None = Field(description="Nom du lieu ou de l'objet ; vide : sans nom")
    distance_m: float = Field(description="Distance du point à l'objet, 0 à l'intérieur")
    precision_m: float | None = Field(description="Précision de position annoncée par l'IGN (m)")


class CompteIGN(BaseModel):
    """Nombre d'objets d'un type et d'une nature dans le rayon."""

    couche: str
    nature: str | None
    nombre: int


class ObjetsIGN(BaseModel):
    """Objets de la BD TOPO autour d'un point."""

    dans_emprise: bool = Field(
        description="Point dans une dalle LiDAR étudiée ; ailleurs, aucun objet n'a été lu"
    )
    objets: list[ObjetIGN] = Field(
        description="Objets nommés, et le plus proche des objets sans nom de chaque type et "
        "nature, du plus proche au plus loin"
    )
    objets_total: int = Field(
        description="Objets du rayon hors maisons et routes, y compris ceux non listés"
    )
    comptes: list[CompteIGN] = Field(
        description="Tous les objets du rayon par type et nature, maisons et routes comprises"
    )
    source: SourceDocument | None = Field(description="BD TOPO : édition, licence, adresse")


# --- Fonctions internes ---------------------------------------------------------------------------


def objets_proches(
    conn: duckdb.DuckDBPyConnection, x: float, y: float, rayon_m: float
) -> pd.DataFrame:
    """Lit les objets de la BD TOPO à moins de ``rayon_m`` d'un point, du plus proche au plus loin.

    Premier tri en SQL sur le rectangle englobant (un objet dont le rectangle ne touche pas le
    carré de côté 2 × rayon est trop loin), puis distance exacte avec shapely.

    Parameters
    ----------
    conn : duckdb.DuckDBPyConnection
        Connexion à la base (table ``objets_ign``).
    x, y : float
        Point en Lambert 93 (m).
    rayon_m : float
        Distance maximale à l'objet (m).

    Returns
    -------
    pd.DataFrame
        Colonnes ``couche``, ``nature``, ``toponyme``, ``precision_m``, ``distance_m``.

    Raises
    ------
    ValueError
        Si le rayon est négatif (message sans les coordonnées).
    """
    if rayon_m < 0:
        raise ValueError(f"Rayon négatif : {rayon_m}")
    objets = conn.execute(
        "SELECT couche, nature, toponyme, precision_m, geometrie_wkt FROM objets_ign "
        "WHERE x_max >= ? AND x_min <= ? AND y_max >= ? AND y_min <= ?",
        [x - rayon_m, x + rayon_m, y - rayon_m, y + rayon_m],
    ).df()
    # Distance de chaque géométrie au point (0 dedans), d'un seul appel vectorisé
    distances = shapely.distance(
        shapely.from_wkt(objets["geometrie_wkt"].to_numpy()), shapely.Point(x, y)
    )
    return (
        objets.assign(distance_m=distances)
        .loc[distances <= rayon_m]
        .drop(columns="geometrie_wkt")
        .sort_values(["distance_m", "couche", "nature"])
        .reset_index(drop=True)
    )


def a_lister(objets: pd.DataFrame) -> pd.DataFrame:
    """Choisit les objets à lister : chaque objet nommé, et le plus proche de chaque type sans nom.

    Sur l'oppidum, une vingtaine de tracés « Ruines » sans nom rempliraient sinon la liste et
    cacheraient les objets nommés plus loin. Les objets reçus sont déjà triés par distance.

    Parameters
    ----------
    objets : pd.DataFrame
        Objets de ``objets_proches``, triés par distance.

    Returns
    -------
    pd.DataFrame
        Objets nommés et premier objet de chaque couple (couche, nature) sans nom, triés
        par distance, couche et nature.
    """
    nommes = objets[objets["toponyme"].notna()]
    # Premier de chaque couple (couche, nature) : le plus proche, puisque la liste est triée
    sans_nom = objets[objets["toponyme"].isna()].drop_duplicates(["couche", "nature"])
    return pd.concat([nommes, sans_nom]).sort_values(["distance_m", "couche", "nature"])


def comptes_seulement(objets: pd.DataFrame) -> pd.Series:
    """Repère les objets seulement comptés : routes, voies ferrées, maisons et bâtiments courants.

    Parameters
    ----------
    objets : pd.DataFrame
        Objets aux colonnes ``couche`` et ``nature``.

    Returns
    -------
    pd.Series
        Booléens, même index : ``True`` pour un objet compté sans être listé.
    """
    batiment_courant = (objets["couche"] == "batiment") & objets["nature"].isin(
        BDTOPO_BATIMENTS_COMPTES
    )
    return objets["couche"].isin(BDTOPO_COUCHES_COMPTEES) | batiment_courant


# --- Outils de l'agent : une fonction par outil MCP, enregistrée dans agent/serveur.py ------------


def objets_ign_autour(
    conn: duckdb.DuckDBPyConnection,
    x: float,
    y: float,
    rayon_m: float,
    nb_objets: int = OBJETS_IGN_MAX,
) -> ObjetsIGN:
    """Outil MCP ``objets_ign_autour``.

    Liste les objets de la BD TOPO autour d'un point Lambert 93 et compte tous ceux du rayon.

    Parameters
    ----------
    conn : duckdb.DuckDBPyConnection
        Base contenant les tables ``objets_ign``, ``dalles`` et ``sources``.
    x, y : float
        Point en Lambert 93 (mètres).
    rayon_m : float
        Distance maximale à l'objet.
    nb_objets : int
        Nombre maximal d'objets listés, les plus proches d'abord.

    Returns
    -------
    ObjetsIGN
        ``dans_emprise``, objets listés (``a_lister``), nombre d'objets hors maisons et routes,
        comptes par type et nature, source.

    Raises
    ------
    ValueError
        Si le rayon ou ``nb_objets`` est négatif (message sans les coordonnées).
    """
    if nb_objets < 0:
        raise ValueError(f"Nombre d'objets négatif : {nb_objets}")
    objets = objets_proches(conn, x, y, rayon_m)
    listables = objets[~comptes_seulement(objets)]
    listes = a_lister(listables).head(nb_objets)
    # Libellé lisible de la couche (« construction linéaire ») au lieu du nom de table
    objets = objets.assign(couche=objets["couche"].map(BDTOPO_COUCHES))
    listes = listes.assign(couche=listes["couche"].map(BDTOPO_COUCHES))
    # Nombre d'objets par couche et nature, les plus nombreux d'abord ; nature vide gardée
    comptes = (
        objets.groupby(["couche", "nature"], dropna=False)
        .size()
        .rename("nombre")
        .reset_index()
        .sort_values(["nombre", "couche"], ascending=[False, True])
    )
    source = conn.execute(
        f"SELECT {', '.join(COLONNES_SOURCE)} FROM sources WHERE id = ?", [SOURCE_BDTOPO]
    ).df()
    return ObjetsIGN(
        dans_emprise=point_dans_emprise(conn, x, y),
        objets=[
            ObjetIGN.model_validate(objet)
            for objet in enregistrements(listes[list(ObjetIGN.model_fields)])
        ],
        objets_total=len(listables),
        comptes=[CompteIGN.model_validate(compte) for compte in enregistrements(comptes)],
        source=SourceDocument.model_validate(enregistrements(source)[0]) if len(source) else None,
    )
