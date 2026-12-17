"""Outils de l'agent sur les sites connus : recherche par mots, sites autour d'un point, fiche.

- ``chercher_sites`` : trouve les sites à partir de mots, sans tenir compte des accents ni des
  majuscules, et ne garde que ceux qui en contiennent le plus ;
- ``sites_autour`` : liste les sites autour d'un point Lambert 93, du plus proche au plus loin,
  et dit si le point est dans l'une des 56 dalles étudiées ;
- ``fiche_site`` : donne la nature d'un site, sa période et sa source, la confiance, ses images
  et les sources de ces images.

Lecture seule des tables ``sites``, ``images``, ``sources`` et ``dalles`` ; jamais de détection.
Les réponses sont des modèles pydantic, dont le serveur MCP (``agent.serveur``) publie le schéma.

Champs transmis : nature, période (texte de la source et années), source, confiance, images et
sources des images. ``notes`` et ``geometrie_source`` restent dans la base : ce sont des notes de
travail sur le tracé, pas des sources citables (``DECISIONS.md``, « Rempart de l'oppidum »).

Images : une image sous licence libre est donnée avec son adresse (``image_url``) ; les autres
seulement par le lien vers leur page (``page_url``), jamais par l'adresse du fichier.
"""

import re
from collections.abc import Hashable
from typing import Any, Literal

import duckdb
import pandas as pd
from pydantic import BaseModel, Field

from lidar_arch.constants import IMAGES_PAR_FICHE, MOT_RECHERCHE_LONGUEUR_MIN
from lidar_arch.db.images import images_du_site
from lidar_arch.db.sites import COLONNES_REPONSE, sites_proches

# Colonnes de `sites` données dans la fiche, en plus de `COLONNES_REPONSE`
COLONNES_FICHE = (*COLONNES_REPONSE, "periode_source", "visible_mnt")
# Colonnes de `sources` données pour les images d'un site
COLONNES_SOURCE = ("id", "titre", "auteur", "annee", "url", "licence", "statut")


# --- Réponses des outils (schémas publiés par le serveur MCP) -------------------------------------


class SiteResume(BaseModel):
    """Site connu, sans sa géométrie."""

    id: str = Field(description="Identifiant : référence Mérimée (PA…), sinon SB-… ou MA-…")
    nom: str
    ensemble: str = Field(description="Groupe de sites présentés ensemble")
    type: str | None = Field(description="Dénomination donnée par la source")
    debut: int | None = Field(description="Première année, négative avant J.-C. ; vide : non daté")
    fin: int | None = Field(description="Dernière année ; vide : non daté")
    periode_texte: str | None = Field(description="Datation telle que la source la donne")
    source: str = Field(description="Notice ou document de référence du site")
    confiance: Literal["haute", "moyenne", "faible"] = Field(
        description="Confiance dans l'emprise du site"
    )


class SiteProche(SiteResume):
    """Site connu et sa distance au point demandé."""

    distance_m: float = Field(description="Distance du point à l'emprise, 0 à l'intérieur")


class SitesAutour(BaseModel):
    """Sites connus autour d'un point."""

    dans_emprise: bool = Field(
        description="Point dans une dalle LiDAR étudiée ; ailleurs, aucun site n'est inventorié"
    )
    sites: list[SiteProche] = Field(description="Du plus proche au plus loin")


class ImageSite(BaseModel):
    """Photo, plan, carte ou dessin d'un site."""

    id: str
    sujet: str = Field(description="Partie du site montrée")
    type: str
    legende: str
    annee: int | None
    auteur: str | None
    source_id: str = Field(description="Source de l'image, détaillée dans `sources` de la fiche")
    repere: str = Field(description="Figure, page ou fichier dans la source")
    licence: str
    affichable: bool = Field(description="Licence libre : image montrable, avec auteur et licence")
    page_url: str | None = Field(description="Page de l'image, à donner en lien")
    image_url: str | None = Field(description="Fichier de l'image, seulement si affichable")


class SourceDocument(BaseModel):
    """Document ou base d'où viennent des images ou des données (licence, adresse, statut)."""

    id: str
    titre: str
    auteur: str
    annee: int | None
    url: str | None
    licence: str
    statut: Literal["vérifiée", "à vérifier"] = Field(
        description="« à vérifier » : lien et licence non contrôlés, à signaler comme tels"
    )


class FicheSite(SiteResume):
    """Site connu : nature, période et sources, images."""

    periode_source: str | None = Field(description="Source de la datation")
    visible_mnt: bool | None = Field(
        description="Lisible sur le relief LiDAR ; vide : pas encore contrôlé"
    )
    images: list[ImageSite] = Field(description="Images du site, les affichables d'abord")
    images_total: int = Field(description="Nombre d'images du site, y compris celles non données")
    sources: list[SourceDocument] = Field(description="Sources de toutes les images du site")


# --- Fonctions internes ---------------------------------------------------------------------------


def enregistrements(lignes: pd.DataFrame) -> list[dict[Hashable, Any]]:
    """Convertit les lignes en dictionnaires, valeurs manquantes remplacées par ``None``.

    DuckDB rend une valeur manquante en ``NaN`` (texte, flottant) ou ``<NA>`` (entier) ; pydantic
    les refuse pour un champ ``str | None`` ou ``int | None``, il attend ``None``.

    Parameters
    ----------
    lignes : pd.DataFrame
        Résultat d'une requête DuckDB.

    Returns
    -------
    list[dict[Hashable, Any]]
        Un dictionnaire par ligne, colonne → valeur Python ou ``None``.
    """
    # Passage en `object` d'abord : dans une colonne numérique, `where` remettrait `NaN`
    lignes_python: list[dict[Hashable, Any]] = (
        lignes.astype(object).where(lignes.notna(), None).to_dict("records")
    )
    return lignes_python


def normaliser(textes: pd.Series) -> pd.Series:
    """Met les textes sans accents ni majuscules, mots séparés par une espace.

    Recherche et sites passent par la même mise en forme : « Église » et « eglise », « Saint-Blaise »
    et « saint blaise » deviennent identiques.

    Parameters
    ----------
    textes : pd.Series
        Textes à mettre en forme.

    Returns
    -------
    pd.Series
        Textes en minuscules ASCII, mots séparés par une seule espace (même index).

    Examples
    --------
    >>> normaliser(pd.Series(["Église Saint-Blaise (ruines)"])).tolist()
    ['eglise saint blaise ruines']
    """
    return (
        textes.str.normalize("NFKD")  # « é » → « e » suivi de l'accent, stocké à part
        .str.encode("ascii", "ignore")  # accents retirés (hors de l'ASCII)
        .str.decode("ascii")
        .str.lower()
        .str.replace(r"[^a-z0-9]+", " ", regex=True)  # tirets, apostrophes, parenthèses → espace
        .str.strip()
    )


def mots_recherches(texte: str) -> list[str]:
    """Extrait les mots d'une recherche, normalisés, sans doublon ni mots trop courts.

    Un mot de moins de ``MOT_RECHERCHE_LONGUEUR_MIN`` lettres (« de », « la », le « l » de
    « l'oppidum ») retrouverait presque tous les sites : il est ignoré.

    Parameters
    ----------
    texte : str
        Recherche saisie (nom, type ou ensemble d'un site).

    Returns
    -------
    list[str]
        Mots normalisés d'au moins ``MOT_RECHERCHE_LONGUEUR_MIN`` lettres, triés, sans
        doublon.

    Examples
    --------
    >>> mots_recherches("La chapelle de l'oppidum, chapelle")
    ['chapelle', 'oppidum']
    """
    mots = normaliser(pd.Series([texte])).iloc[0].split()
    return sorted({mot for mot in mots if len(mot) >= MOT_RECHERCHE_LONGUEUR_MIN})


def point_dans_emprise(conn: duckdb.DuckDBPyConnection, x: float, y: float) -> bool:
    """Dit si le point Lambert 93 est dans l'une des dalles de la table ``dalles``.

    Hors des dalles, aucun site n'a été inventorié : « aucun site connu ici » n'y voudrait rien
    dire.

    Parameters
    ----------
    conn : duckdb.DuckDBPyConnection
        Connexion à la base (table ``dalles``).
    x, y : float
        Point en Lambert 93 (m).

    Returns
    -------
    bool
        ``True`` si le point est dans les bornes d'au moins une dalle.
    """
    # Une dalle est un carré de 1 km aligné sur les axes : ses bornes suffisent, sans géométrie
    ligne = conn.execute(
        "SELECT count(*) > 0 FROM dalles WHERE ? BETWEEN x_min AND x_max AND ? BETWEEN y_min AND y_max",
        [x, y],
    ).fetchone()
    return bool(ligne and ligne[0])


def images_et_sources(
    conn: duckdb.DuckDBPyConnection, site_id: str
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Lit les images d'un site et les sources de ces images.

    Parameters
    ----------
    conn : duckdb.DuckDBPyConnection
        Connexion à la base (tables ``images`` et ``sources``).
    site_id : str
        Identifiant du site.

    Returns
    -------
    tuple[pd.DataFrame, pd.DataFrame]
        Images aux colonnes de ``ImageSite``, les affichables d'abord (tri de ``images_du_site``) ;
        sources de toutes les images du site, aux colonnes ``COLONNES_SOURCE``.
    """
    images = images_du_site(conn, site_id)
    # Image sous droits : l'adresse du fichier est retirée, pour que ni l'agent ni la vitrine ne
    # l'affichent ; le lien vers sa page (`page_url`) reste
    images = images.assign(image_url=images["image_url"].where(images["affichable"]))
    colonnes = ", ".join(f"s.{col}" for col in COLONNES_SOURCE)
    # DISTINCT : une source compte une fois, quel que soit son nombre d'images
    sources = conn.execute(
        f"SELECT DISTINCT {colonnes} FROM sources s JOIN images i ON i.source_id = s.id "
        "WHERE i.site_id = ? ORDER BY s.annee NULLS LAST, s.id",
        [site_id],
    ).df()
    return images[list(ImageSite.model_fields)], sources


# --- Outils de l'agent : une fonction par outil MCP, enregistrée dans agent/serveur.py ------------


def chercher_sites(conn: duckdb.DuckDBPyConnection, texte: str) -> list[SiteResume]:
    """Outil MCP ``chercher_sites``.

    Trouve les sites à partir de mots et ne garde que ceux qui en contiennent le plus.

    Chaque site est décrit par son identifiant, son nom, son type et son ensemble, mis sous la même
    forme que la recherche (``normaliser``). Son **score** est le nombre de mots de la recherche
    qu'on y retrouve au début d'un mot : « rempart » retrouve « Remparts », « blaise » retrouve
    « Saint-Blaise », mais « blaisette » ne retrouve pas « blaise ». Un mot compte une seule fois,
    même s'il revient dans le nom et dans l'ensemble.

    Seuls les sites du meilleur score sont rendus. Pour « chapelle de Saint-Blaise » (mots
    retenus : blaise, chapelle, saint) :

    - Chapelle Saint-Blaise : 3 mots, rendue ;
    - Oppidum Saint-Blaise, Église Saint-Blaise : 2 mots (blaise, saint) ;
    - Chapelle Saint-Michel, ensemble Village de Saint-Mitre : 2 mots (chapelle, saint).

    À égalité, tous les sites du meilleur score sont rendus : « rempart » donne les remparts de
    Fos-sur-Mer et celui de l'oppidum.

    Parameters
    ----------
    conn : duckdb.DuckDBPyConnection
        Base contenant la table ``sites``.
    texte : str
        Mots recherchés ; sans mot retenu (texte vide, « de la »), tous les sites sont rendus.

    Returns
    -------
    list[SiteResume]
        Sites du meilleur score, par identifiant ; vide si aucun mot n'est retrouvé. Sans mot
        retenu : tous les sites, par ensemble puis par nom.
    """
    sites = conn.execute(f"SELECT {', '.join(COLONNES_REPONSE)} FROM sites").df()
    mots = mots_recherches(texte)
    if mots:
        # Texte où chercher, une ligne par site : « pa00081434 chapelle saint blaise chapelle … »
        index = normaliser(
            sites["id"]
            + " "
            + sites["nom"]
            + " "
            + sites["type"].fillna("")
            + " "
            + sites["ensemble"]
        )
        # Une colonne vrai / faux par mot cherché (`\b` : le mot doit commencer un mot du site) ;
        # leur somme donne, pour chaque site, le nombre de mots retrouvés
        score = sum(index.str.contains(rf"\b{re.escape(mot)}") for mot in mots)
        # Meilleur score seulement ; `score > 0` écarte tout quand aucun mot n'est retrouvé
        sites = sites[(score > 0) & (score == score.max())].sort_values("id")
    else:
        sites = sites.sort_values(["ensemble", "nom"])
    return [
        SiteResume.model_validate(site) for site in enregistrements(sites[list(COLONNES_REPONSE)])
    ]


def sites_autour(
    conn: duckdb.DuckDBPyConnection, x: float, y: float, rayon_m: float
) -> SitesAutour:
    """Outil MCP ``sites_autour``.

    Liste les sites à moins de ``rayon_m`` d'un point Lambert 93, du plus proche au plus loin.

    Dit aussi si le point est dans l'une des dalles étudiées (``point_dans_emprise``).

    Parameters
    ----------
    conn : duckdb.DuckDBPyConnection
        Base contenant les tables ``sites`` et ``dalles``.
    x, y : float
        Point en Lambert 93 (mètres).
    rayon_m : float
        Distance maximale à l'emprise du site.

    Returns
    -------
    SitesAutour
        ``dans_emprise`` et les sites, du plus proche au plus loin.

    Raises
    ------
    ValueError
        Si le rayon est négatif (message sans les coordonnées).
    """
    # Distance à l'emprise du site (0 si le point est dedans), géométries non rendues
    proches = sites_proches(conn, x, y, rayon_m)
    return SitesAutour(
        dans_emprise=point_dans_emprise(conn, x, y),
        sites=[SiteProche.model_validate(site) for site in enregistrements(proches)],
    )


def fiche_site(
    conn: duckdb.DuckDBPyConnection, site_id: str, nb_images: int = IMAGES_PAR_FICHE
) -> FicheSite:
    """Outil MCP ``fiche_site``.

    Donne la nature d'un site, sa période et sa source, la confiance, ses images, leurs sources.

    Parameters
    ----------
    conn : duckdb.DuckDBPyConnection
        Base contenant les tables ``sites``, ``images`` et ``sources``.
    site_id : str
        Identifiant de la table ``sites``.
    nb_images : int
        Nombre maximal d'images données, les affichables d'abord.

    Returns
    -------
    FicheSite
        Champs ``COLONNES_FICHE``, images, nombre total d'images, sources des images.

    Raises
    ------
    ValueError
        Si le site est inconnu ou si ``nb_images`` est négatif.
    """
    if nb_images < 0:
        raise ValueError(f"Nombre d'images négatif : {nb_images}")
    site = conn.execute(
        f"SELECT {', '.join(COLONNES_FICHE)} FROM sites WHERE id = ?", [site_id]
    ).df()
    if site.empty:
        raise ValueError(f"Site inconnu : {site_id!r} (identifiants : outil chercher_sites)")
    images, sources = images_et_sources(conn, site_id)
    return FicheSite.model_validate(
        {
            **enregistrements(site)[0],  # une seule ligne : `id` est la clé de `sites`
            # Les premières images seulement (affichables d'abord) ; le total dit s'il en reste
            "images": enregistrements(images.head(nb_images)),
            "images_total": len(images),
            # Sources de toutes les images, même de celles qui ne sont pas données
            "sources": enregistrements(sources),
        }
    )
