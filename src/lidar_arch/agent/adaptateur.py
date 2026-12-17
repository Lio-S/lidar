"""Outils MCP présentés à LangGraph : un outil LangChain par outil du serveur.

``langchain-mcp-adapters`` ne prend pas en charge le SDK ``mcp`` 2.x du serveur
(``DECISIONS.md``, « Agent LangGraph ») : cet adaptateur le remplace. Pour chaque outil publié
par le serveur, il crée un outil LangChain asynchrone :

- nom, description et schéma des arguments : ceux du serveur, lus par le modèle ;
- appel : transmis au serveur par la session MCP ouverte ;
- réponse : contenu structuré du serveur en JSON (le modèle de réponse de l'outil) ;
- erreur (argument refusé, site inconnu) : message du serveur rendu au modèle, qui peut corriger
  son appel, au lieu d'arrêter l'agent.

Les outils ne valent que le temps de la session : ils sont créés dans ``async with Client(…)``.
"""

import json
from typing import Any

from langchain_core.tools import BaseTool, StructuredTool, ToolException
from mcp import Client
from mcp.types import CallToolResult, TextContent, Tool


def texte_du_resultat(resultat: CallToolResult) -> str:
    """Renvoie le texte d'un résultat d'outil : contenu structuré en JSON, sinon blocs de texte.

    Parameters
    ----------
    resultat : CallToolResult
        Résultat d'un appel d'outil MCP.

    Returns
    -------
    str
        Contenu structuré sérialisé en JSON (accents conservés) ; à défaut, ou pour une
        erreur, les blocs de texte joints par des retours à la ligne.
    """
    if resultat.structured_content is not None and not resultat.is_error:
        return json.dumps(resultat.structured_content, ensure_ascii=False)
    return "\n".join(bloc.text for bloc in resultat.content if isinstance(bloc, TextContent))


def outil_langchain(client: Client, outil: Tool) -> StructuredTool:
    """Crée l'outil LangChain qui appelle ``outil`` sur le serveur par la session ``client``.

    Parameters
    ----------
    client : Client
        Session MCP ouverte sur le serveur ``lidar-arch``.
    outil : Tool
        Description de l'outil publiée par le serveur (nom, description, schéma d'entrée).

    Returns
    -------
    StructuredTool
        Outil LangChain asynchrone, de même nom et de même schéma d'entrée ; une erreur
        d'outil revient au modèle comme résultat.
    """

    async def appeler(**arguments: Any) -> str:
        """Appelle l'outil sur le serveur ; une erreur d'outil devient une ``ToolException``.

        Parameters
        ----------
        **arguments : Any
            Arguments de l'outil, validés par LangChain contre le schéma d'entrée.

        Returns
        -------
        str
            Texte du résultat (``texte_du_resultat``).

        Raises
        ------
        ToolException
            Si le serveur signale une erreur d'outil.
        """
        resultat = await client.call_tool(outil.name, arguments)
        if resultat.is_error:
            raise ToolException(texte_du_resultat(resultat))
        return texte_du_resultat(resultat)

    return StructuredTool(
        name=outil.name,
        description=outil.description or "",
        args_schema=outil.input_schema,
        coroutine=appeler,
        # Message de la `ToolException` rendu au modèle comme résultat de l'outil
        handle_tool_error=True,
    )


async def outils_langchain(client: Client) -> list[BaseTool]:
    """Liste les outils du serveur et les présente comme outils LangChain.

    Parameters
    ----------
    client : Client
        Session MCP ouverte sur le serveur ``lidar-arch``.

    Returns
    -------
    list[BaseTool]
        Un outil par outil du serveur, dans l'ordre du serveur.
    """
    publies = await client.list_tools()
    return [outil_langchain(client, outil) for outil in publies.tools]
