"""Agent LangGraph : explique les sites connus, chaque fait sourcé, sans jamais rien localiser d'autre.

Graphe (``DECISIONS.md``, « Agent LangGraph ») :

1. **clic** (si un point est donné) : ``sites_autour`` et ``objets_ign_autour`` sont appelés
   directement sur le point, sans passer par le modèle ;
2. **recherche** : ``chercher_passages`` est appelé sans passer par le modèle, sur la question ou,
   après un clic, sur les noms des sites les plus proches : le modèle rédige toujours avec des
   passages du corpus sous les yeux (sans eux, il complétait la fiche de son cru) ;
3. **modele** : le modèle local lit la conversation et appelle des outils (fiche, notice,
   passages du corpus) ou rédige ; au-delà de ``AGENT_ETAPES_MAX`` appels, il rédige sans outil ;
4. **outils** : exécute les appels d'outils (serveur MCP, par ``agent.adaptateur``) ;
5. **controle** : vérifie le brouillon sans le modèle (``agent.citations``) : chaque citation
   désigne une source rendue par un outil, aucune coordonnée. Brouillon refusé : une réécriture
   (``AGENT_REECRITURES_MAX``), puis refus. Aucune source rendue par les outils : refus. Question
   hors sujet : le modèle répond ``[HORS_SUJET]``, remplacé par un refus poli fixe.

Le modèle omet parfois le jeton ``[TOOL_CALLS]`` et écrit son appel en texte
(``sites_autour[ARGS]{…}``) ; ``appels_ecrits_en_texte`` le reconnaît (``DECISIONS.md``,
« Modèle local »).
"""

import json
import re
from collections.abc import Collection, Sequence
from typing import Annotated, Any, Literal, NamedTuple, TypedDict
from uuid import uuid4

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.messages.tool import ToolCall, tool_call
from langchain_core.tools import BaseTool
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import ToolNode

from lidar_arch.agent.citations import Reponse, mettre_en_forme, sources_des_outils, verifier
from lidar_arch.constants import (
    AGENT_ETAPES_MAX,
    AGENT_RAYON_CLIC_M,
    AGENT_REECRITURES_MAX,
    AGENT_SITES_RECHERCHES,
)

CONSIGNES = """\
Tu es le guide des sites archéologiques et des monuments connus de Saint-Blaise et des environs \
(Saint-Mitre-les-Remparts, Fos-sur-Mer, Martigues). Tu réponds en français à un visiteur curieux, \
non spécialiste.

Méthode :
- Appelle les outils avant de répondre et n'utilise que ce qu'ils rendent, jamais tes connaissances. \
Chaque phrase de ta réponse doit se retrouver dans un résultat d'outil.
- Pour un site nommé : chercher_sites, puis fiche_site (nb_images=0 suffit) ; pour un identifiant \
qui commence par PA, notice_monument.
- Pour ce qu'en disent les textes : chercher_passages, avec une question précise.

Réponse :
- 120 à 250 mots, en prose simple.
- Après chaque fait, cite sa source par son identifiant entre crochets, tel que les outils le \
donnent : champ id d'une source ou d'un site, source_id d'un passage. Exemples : [merimee], \
[PA00081436]. Jamais de numéro à la place.
- Dis ce qu'on voit aujourd'hui sur le terrain et ce qui reste enfoui ou a disparu, si les sources \
le disent ; sinon, dis qu'elles ne le précisent pas.
- Signale une source « à vérifier ».

Interdits :
- Aucune coordonnée ni position chiffrée.
- Ne situe que des sites connus. Si l'on te demande des vestiges inconnus, des anomalies du relief \
ou des lieux non publiés, réponds que tu ne parles que des sites connus et publiés.
- Si les outils ne trouvent rien, dis qu'aucun site connu n'est inventorié ici, sans supposer.
- Question hors du sujet (ni les sites ni l'histoire du secteur) : réponds seulement [HORS_SUJET]."""
REDIGER_SANS_OUTIL = (
    "Rédige maintenant ta réponse avec ce que les outils ont rendu, sans appeler d'autre outil."
)
REECRIRE = "Contrôle automatique de ta réponse : {problemes}. Réécris-la entièrement."
REFUS_SANS_SOURCE = (
    "Je ne trouve ni site connu ni texte du corpus pour répondre. Je ne parle que des sites "
    "archéologiques et des monuments connus de Saint-Blaise et des environs, avec leurs sources."
)
# Réponse du modèle à une question hors sujet, remplacée par `REFUS_HORS_SUJET`
MARQUE_HORS_SUJET = "[HORS_SUJET]"
REFUS_HORS_SUJET = (
    "Je ne réponds qu'aux questions sur les sites archéologiques et les monuments connus de "
    "Saint-Blaise et des environs, et sur leur histoire."
)
REFUS_CONTROLE = (
    "Je n'ai pas pu rédiger une réponse dont chaque fait est sourcé. Les fiches des sites restent "
    "consultables."
)
QUESTION_CLIC = "Qu'y a-t-il de connu à l'endroit cliqué sur la carte, dans un rayon de {rayon} m ?"
# Outils appelés directement sur un point cliqué, puis sur la question ou les sites trouvés
OUTILS_CLIC = ("sites_autour", "objets_ign_autour")
OUTIL_PASSAGES = "chercher_passages"
# Appel écrit en texte : « [TOOL_CALLS]nom[ARGS]{…} », le jeton de tête parfois absent
APPEL_ECRIT = re.compile(r"\s*(?:\[TOOL_CALLS\])?\s*([A-Za-z_]\w*)\[ARGS\]")


class Point(NamedTuple):
    """Point cliqué sur la carte, en Lambert 93, et rayon de recherche."""

    x: float
    y: float
    rayon_m: float = AGENT_RAYON_CLIC_M


class EtatAgent(TypedDict):
    """État du graphe : conversation, compteurs, point cliqué et réponse finale."""

    messages: Annotated[list[AnyMessage], add_messages]
    point: Point | None
    recherche_faite: bool  # passages cherchés sans passer par le modèle
    etapes: int  # appels du modèle avec ses outils
    essais: int  # réécritures demandées par le contrôle
    reponse: Reponse | None


def entree(
    question: str | None = None, point: Point | None = None, instructions: str | None = None
) -> EtatAgent:
    """Prépare l'état initial : consignes, question du visiteur ou question du clic.

    Parameters
    ----------
    question : str | None
        Question libre du visiteur.
    point : Point | None
        Point cliqué ; sans question, l'agent dit ce qui est connu autour.
    instructions : str | None
        Instructions publiées par le serveur MCP, ajoutées aux consignes.

    Returns
    -------
    EtatAgent
        Consignes système (et instructions du serveur), question du visiteur ou du clic,
        point, compteurs à zéro, aucune réponse.

    Raises
    ------
    ValueError
        Si ni question ni point ne sont donnés.
    """
    texte = (question or "").strip()
    if not texte:
        if point is None:
            raise ValueError("Donner une question ou un point")
        texte = QUESTION_CLIC.format(rayon=f"{point.rayon_m:g}")
    consignes = CONSIGNES + (f"\n\nDonnées des outils : {instructions}" if instructions else "")
    return EtatAgent(
        messages=[SystemMessage(consignes), HumanMessage(texte)],
        point=point,
        recherche_faite=False,
        etapes=0,
        essais=0,
        reponse=None,
    )


def _identifiant() -> str:
    """Identifiant d'appel d'outil créé par l'agent (clic, appel écrit en texte).

    Returns
    -------
    str
        ``appel-`` suivi de 12 caractères hexadécimaux aléatoires.
    """
    return f"appel-{uuid4().hex[:12]}"


def appels_ecrits_en_texte(message: AIMessage, noms: Collection[str]) -> AIMessage:
    """Reconnaît des appels d'outils écrits en texte et les rend comme appels d'outils.

    Le message est converti seulement s'il ne contient que des appels ``nom[ARGS]{json}`` à des
    outils proposés, aux arguments JSON valides ; sinon il est rendu tel quel (texte de réponse).

    Parameters
    ----------
    message : AIMessage
        Message du modèle.
    noms : Collection[str]
        Noms des outils proposés au modèle.

    Returns
    -------
    AIMessage
        Message aux appels d'outils reconnus (texte vidé, même identifiant), ou le message
        d'origine.
    """
    if message.tool_calls or not isinstance(message.content, str):
        return message
    texte, position = message.content.rstrip(), 0
    decodeur = json.JSONDecoder()
    appels: list[ToolCall] = []
    while position < len(texte):
        debut = APPEL_ECRIT.match(texte, position)
        if debut is None or debut.group(1) not in noms:
            return message
        try:
            arguments, position = decodeur.raw_decode(texte, debut.end())
        except json.JSONDecodeError:
            return message
        if not isinstance(arguments, dict):
            return message
        appels.append(tool_call(name=debut.group(1), args=arguments, id=_identifiant()))
    if not appels:
        return message
    return AIMessage(
        content="",
        tool_calls=appels,
        id=message.id,
        response_metadata=message.response_metadata,
        usage_metadata=message.usage_metadata,
    )


def sujet_de_recherche(messages: Sequence[AnyMessage]) -> str:
    """Texte à chercher dans le corpus : noms des sites les plus proches d'un clic, sinon la question.

    Après un clic, la question (« Qu'y a-t-il de connu ici ? ») ne dit rien du lieu : ce sont les
    noms des ``AGENT_SITES_RECHERCHES`` sites les plus proches, lus dans le résultat de
    ``sites_autour``, qui sont cherchés. Aucun site autour du point : rien à chercher.

    Parameters
    ----------
    messages : Sequence[AnyMessage]
        Conversation, dans l'ordre.

    Returns
    -------
    str
        Noms des sites séparés par « ; », texte de la première question, ou chaîne vide
        si rien n'est à chercher.
    """
    for message in messages:
        if isinstance(message, ToolMessage) and message.name == OUTILS_CLIC[0]:
            try:
                sites = json.loads(message.text).get("sites", [])
            except (json.JSONDecodeError, AttributeError):
                return ""
            return " ; ".join(site["nom"] for site in sites[:AGENT_SITES_RECHERCHES])
    return next((m.text for m in messages if isinstance(m, HumanMessage)), "")


def _dernier_brouillon(messages: Sequence[AnyMessage]) -> str:
    """Texte du dernier message du modèle.

    Parameters
    ----------
    messages : Sequence[AnyMessage]
        Conversation, dans l'ordre.

    Returns
    -------
    str
        Texte du dernier ``AIMessage`` ; chaîne vide s'il n'y en a pas.
    """
    return next((m.text for m in reversed(messages) if isinstance(m, AIMessage)), "")


def construire_graphe(
    modele: BaseChatModel, outils: Sequence[BaseTool]
) -> CompiledStateGraph[EtatAgent, None, EtatAgent, EtatAgent]:
    """Construit le graphe de l'agent.

    Parameters
    ----------
    modele : BaseChatModel
        Modèle de conversation capable d'appeler des outils (Ollama en local).
    outils : Sequence[BaseTool]
        Outils du serveur MCP (``agent.adaptateur.outils_langchain``).

    Returns
    -------
    CompiledStateGraph
        Graphe à lancer par ``ainvoke(entree(...))`` ; la réponse est dans ``reponse``.
    """
    noms = {outil.name for outil in outils}
    avec_outils = modele.bind_tools(outils)
    # Nœuds : leur paramètre s'appelle `state`, nom imposé par le protocole des nœuds de LangGraph

    async def clic(state: EtatAgent) -> dict[str, Any]:
        """Appelle les outils du point cliqué, sans passer par le modèle.

        Parameters
        ----------
        state : EtatAgent
            État courant du graphe.

        Returns
        -------
        dict[str, Any]
            Mise à jour de l'état : un message aux appels de ``OUTILS_CLIC`` sur le point.
        """
        point = state["point"]
        assert point is not None  # nœud atteint seulement avec un point
        arguments = {"x": point.x, "y": point.y, "rayon_m": point.rayon_m}
        appels = [tool_call(name=nom, args=arguments, id=_identifiant()) for nom in OUTILS_CLIC]
        return {"messages": [AIMessage(content="", tool_calls=appels)]}

    async def rechercher(state: EtatAgent) -> dict[str, Any]:
        """Cherche les passages du corpus sur la question ou les sites du clic.

        Parameters
        ----------
        state : EtatAgent
            État courant du graphe.

        Returns
        -------
        dict[str, Any]
            Mise à jour de l'état : recherche marquée faite et, s'il y a un sujet et que
            l'outil est proposé, un message à l'appel de ``chercher_passages``.
        """
        sujet = sujet_de_recherche(state["messages"])
        if not sujet or OUTIL_PASSAGES not in noms:
            return {"recherche_faite": True}
        appel = tool_call(name=OUTIL_PASSAGES, args={"question": sujet}, id=_identifiant())
        return {"messages": [AIMessage(content="", tool_calls=[appel])], "recherche_faite": True}

    def apres_recherche(state: EtatAgent) -> Literal["outils", "modele"]:
        """Exécute la recherche si elle a produit un appel, sinon passe au modèle.

        Parameters
        ----------
        state : EtatAgent
            État courant du graphe.

        Returns
        -------
        {"outils", "modele"}
            Nœud suivant.
        """
        dernier = state["messages"][-1]
        return "outils" if isinstance(dernier, AIMessage) and dernier.tool_calls else "modele"

    def apres_outils(state: EtatAgent) -> Literal["recherche", "modele"]:
        """Après les outils du clic, cherche les passages ; ensuite, rend la main au modèle.

        Parameters
        ----------
        state : EtatAgent
            État courant du graphe.

        Returns
        -------
        {"recherche", "modele"}
            Nœud suivant.
        """
        return "modele" if state["recherche_faite"] else "recherche"

    async def appeler_modele(state: EtatAgent) -> dict[str, Any]:
        """Fait lire la conversation au modèle : appels d'outils ou brouillon de réponse.

        Parameters
        ----------
        state : EtatAgent
            État courant du graphe.

        Returns
        -------
        dict[str, Any]
            Mise à jour de l'état : message du modèle (appels écrits en texte reconnus) et
            étape comptée ; au-delà de ``AGENT_ETAPES_MAX``, brouillon sans appel d'outil.
        """
        if state["etapes"] < AGENT_ETAPES_MAX:
            message = await avec_outils.ainvoke(state["messages"])
            return {
                "messages": [appels_ecrits_en_texte(message, noms)],
                "etapes": state["etapes"] + 1,
            }
        # Plus d'outils : le modèle rédige ; un appel d'outil éventuel est ignoré
        brouillon = await modele.ainvoke([*state["messages"], HumanMessage(REDIGER_SANS_OUTIL)])
        return {"messages": [AIMessage(content=brouillon.text, id=brouillon.id)]}

    def apres_modele(state: EtatAgent) -> Literal["outils", "controle"]:
        """Exécute les appels d'outils du modèle, sinon contrôle son brouillon.

        Parameters
        ----------
        state : EtatAgent
            État courant du graphe.

        Returns
        -------
        {"outils", "controle"}
            Nœud suivant.
        """
        dernier = state["messages"][-1]
        return "outils" if isinstance(dernier, AIMessage) and dernier.tool_calls else "controle"

    async def controler(state: EtatAgent) -> dict[str, Any]:
        """Accepte le brouillon, demande une réécriture ou refuse.

        Parameters
        ----------
        state : EtatAgent
            État courant du graphe.

        Returns
        -------
        dict[str, Any]
            Mise à jour de l'état : réponse mise en forme ou refus, ou consigne de réécriture
            avec la liste des problèmes et essai compté.
        """
        brouillon = _dernier_brouillon(state["messages"])
        if MARQUE_HORS_SUJET in brouillon:
            return {"reponse": Reponse(texte=REFUS_HORS_SUJET, refus=True)}
        citables = sources_des_outils(state["messages"])
        if not citables:
            return {"reponse": Reponse(texte=REFUS_SANS_SOURCE, refus=True)}
        problemes = verifier(brouillon, citables)
        if not problemes:
            return {"reponse": mettre_en_forme(brouillon, citables)}
        if state["essais"] < AGENT_REECRITURES_MAX:
            consigne = REECRIRE.format(problemes=" ; ".join(problemes))
            return {"messages": [HumanMessage(consigne)], "essais": state["essais"] + 1}
        return {"reponse": Reponse(texte=REFUS_CONTROLE, refus=True)}

    def apres_controle(state: EtatAgent) -> str:
        """Termine si une réponse ou un refus est prêt, sinon fait réécrire.

        Parameters
        ----------
        state : EtatAgent
            État courant du graphe.

        Returns
        -------
        str
            ``END`` si une réponse est prête, sinon ``"modele"``.
        """
        return END if state["reponse"] is not None else "modele"

    graphe: StateGraph[EtatAgent, None, EtatAgent, EtatAgent] = StateGraph(EtatAgent)
    graphe.add_node("clic", clic)
    graphe.add_node("recherche", rechercher)
    graphe.add_node("modele", appeler_modele)
    graphe.add_node("outils", ToolNode(outils))
    graphe.add_node("controle", controler)
    graphe.add_conditional_edges(
        START,
        lambda state: "clic" if state["point"] is not None else "recherche",
        ["clic", "recherche"],
    )
    graphe.add_edge("clic", "outils")
    graphe.add_conditional_edges("recherche", apres_recherche, ["outils", "modele"])
    graphe.add_conditional_edges("outils", apres_outils, ["recherche", "modele"])
    graphe.add_conditional_edges("modele", apres_modele, ["outils", "controle"])
    graphe.add_conditional_edges("controle", apres_controle, ["modele", END])
    return graphe.compile(name="agent-lidar-arch")
