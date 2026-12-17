"""Outil de l'agent sur les Monuments historiques : notice Mérimée et emprise protégée.

- ``notice_monument`` : donne la protection d'un monument (classé ou inscrit, date de l'arrêté,
  parties protégées), son propriétaire, ses siècles de construction, la surface protégée et le
  lien vers sa notice publique.

Lecture seule des tables ``monuments`` et ``sources``. La réponse cite ses deux sources : la base
Mérimée pour la notice, la servitude AC1 pour l'emprise.
"""

import duckdb
from pydantic import BaseModel, Field

from lidar_arch.agent.outils_sites import COLONNES_SOURCE, SourceDocument, enregistrements
from lidar_arch.constants import SOURCES_MONUMENT
from lidar_arch.db.monuments import MONUMENTS_COLONNES

# --- Réponses des outils (schémas publiés par le serveur MCP) -------------------------------------


class NoticeMonument(BaseModel):
    """Notice Mérimée d'un Monument historique et emprise protégée."""

    id: str = Field(description="Référence Mérimée (PA…)")
    titre: str
    protection: str = Field(
        description="Classé ou inscrit au titre des Monuments historiques, en tout ou en partie"
    )
    dates_protection: str = Field(description="Date de chaque arrêté et protection décidée")
    precision_protection: str | None = Field(
        description="Parties protégées, parcelles cadastrales et arrêté, texte de la notice"
    )
    statut_juridique: str | None = Field(description="Propriétaire")
    observations: str | None = Field(description="Protections antérieures ou voisines")
    historique: str | None
    siecles: str | None = Field(description="Siècles de la campagne principale de construction")
    domaine: str | None
    mise_a_jour: str | None = Field(description="Dernière mise à jour de la notice (AAAA-MM-JJ)")
    notice_url: str = Field(description="Page publique de la notice (POP), à donner en lien")
    emprise_m2: float = Field(description="Surface de l'emprise protégée (servitude AC1)")
    emprise_source: str = Field(description="Servitude AC1 et date d'extraction")
    sources: list[SourceDocument] = Field(
        description="Base Mérimée et servitude AC1 : titre, licence, adresse"
    )


# --- Outils de l'agent : une fonction par outil MCP, enregistrée dans agent/serveur.py ------------


def notice_monument(conn: duckdb.DuckDBPyConnection, reference: str) -> NoticeMonument:
    """Outil MCP ``notice_monument``.

    Donne la notice Mérimée d'un Monument historique et la surface de son emprise protégée.

    Parameters
    ----------
    conn : duckdb.DuckDBPyConnection
        Base contenant les tables ``monuments`` et ``sources``.
    reference : str
        Référence Mérimée, identifiant du monument dans la table ``sites``.

    Returns
    -------
    NoticeMonument
        Champs de la table ``monuments`` et sources de la notice et de l'emprise.

    Raises
    ------
    ValueError
        Si la référence n'est pas celle d'un Monument historique de la base.
    """
    # Date rendue en texte (AAAA-MM-JJ) : pydantic n'aurait qu'un horodatage pandas
    colonnes = [
        "CAST(mise_a_jour AS VARCHAR) AS mise_a_jour" if col == "mise_a_jour" else col
        for col in MONUMENTS_COLONNES
    ]
    notice = conn.execute(
        f"SELECT {', '.join(colonnes)} FROM monuments WHERE id = ?", [reference]
    ).df()
    if notice.empty:
        raise ValueError(
            f"Monument historique inconnu : {reference!r} (références : sites dont "
            "l'identifiant commence par PA, outil chercher_sites)"
        )
    sources = conn.execute(
        f"SELECT {', '.join(COLONNES_SOURCE)} FROM sources WHERE list_contains(?, id) ORDER BY id",
        [list(SOURCES_MONUMENT)],
    ).df()
    return NoticeMonument.model_validate(
        # Une seule ligne : `id` est la clé de `monuments`
        {**enregistrements(notice)[0], "sources": enregistrements(sources)}
    )
