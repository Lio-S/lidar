"""Citations de l'agent : sources rendues par les outils, contrôle du brouillon, mise en forme.

Le modèle cite chaque fait par un identifiant entre crochets : ``[merimee]`` pour une source,
``[PA00081436]`` pour la fiche d'un site. Le contrôle ne fait pas appel au modèle :

- **citables** : identifiants présents dans les résultats d'outils de la conversation, sources
  (table ``sources`` : titre, auteur, licence, adresse, statut) et sites (fiche, source du site) ;
- **brouillon refusé** s'il est vide, ne cite rien, cite un identifiant qu'aucun outil n'a rendu,
  ou contient un nombre qui ressemble à une coordonnée (``CLAUDE.md`` : aucune position d'anomalie
  inconnue ; le point cliqué peut en être une) ;
- **réponse** : chaque citation devient un numéro, dans l'ordre d'apparition, et la liste des
  sources donne pour chacune la citation, la licence, l'adresse et le statut « à vérifier »
  (``CLAUDE.md`` : licence affichée à chaque citation).
"""

import json
import re
from collections.abc import Iterator, Mapping, Sequence
from typing import Any

from langchain_core.messages import BaseMessage, ToolMessage
from pydantic import BaseModel

# Groupe entre crochets, sauf le texte d'un lien Markdown « [texte](adresse) »
CROCHETS = re.compile(r"\[([^\[\]\n]{1,200})\](?!\()")
# Identifiant : lettres, chiffres, tirets (merimee, trement1997, wiki-lavalduc, PA00081436, SB-…)
IDENTIFIANT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_\-]*")
# Nombres qui ressemblent à une coordonnée : 6 chiffres ou plus (Lambert 93), d'affilée ou groupés
# par trois ; degrés décimaux à 4 décimales ou plus. Années, distances et surfaces en ont moins. Un
# nombre collé à une lettre fait partie d'un identifiant (PA00081434) : ignoré.
_SEP = r"[ \u00a0\u202f]"  # espace, espace insécable, espace fine
COORDONNEE = re.compile(
    rf"(?<!\w)(?:\d{{6,}}|\d{{3}}(?:{_SEP}\d{{3}})+|\d{{1,2}}(?:{_SEP}\d{{3}}){{2,}}|\d{{1,3}}[.,]\d{{4,}})"
)
# Clés qui reconnaissent une source (`SourceDocument`), un site (`SiteResume`) et un passage
CLES_SOURCE = frozenset({"id", "titre", "auteur", "licence", "statut"})
CLES_SITE = frozenset({"id", "nom", "ensemble", "source"})
CLES_PASSAGE = frozenset({"source_id", "pages", "texte"})
SEPARATEUR = " · "


class SourceCitee(BaseModel):
    """Source citable : source documentaire ou fiche d'un site."""

    id: str
    citation: str
    licence: str | None = None
    url: str | None = None
    a_verifier: bool = False


class SourceNumerotee(SourceCitee):
    """Source citée dans la réponse, avec son numéro."""

    numero: int


class Reponse(BaseModel):
    """Réponse de l'agent : texte aux citations numérotées et liste des sources, ou refus."""

    texte: str
    sources: list[SourceNumerotee] = []
    refus: bool = False

    def markdown(self) -> str:
        """Écrit la réponse en Markdown : texte, puis sources numérotées avec leur licence.

        Returns
        -------
        str
            Texte de la réponse ; s'il y a des sources, « Sources : » puis une ligne par source :
            numéro, citation, licence, adresse et « à vérifier » le cas échéant.
        """
        lignes = [self.texte]
        if self.sources:
            lignes += ["", "Sources :"]
        for source in self.sources:
            elements = [source.citation, source.licence, source.url]
            elements.append("à vérifier" if source.a_verifier else None)
            lignes.append(f"{source.numero}. " + SEPARATEUR.join(e for e in elements if e))
        return "\n".join(lignes)


def _objets(valeur: Any) -> Iterator[dict[str, Any]]:
    """Parcourt une réponse JSON et rend chaque objet (dictionnaire), à toute profondeur.

    Parameters
    ----------
    valeur : Any
        Valeur JSON décodée (dictionnaire, liste ou scalaire).

    Yields
    ------
    dict[str, Any]
        Chaque dictionnaire rencontré, parent avant enfants.
    """
    if isinstance(valeur, dict):
        yield valeur
        for enfant in valeur.values():
            yield from _objets(enfant)
    elif isinstance(valeur, list):
        for enfant in valeur:
            yield from _objets(enfant)


def _resultats(messages: Sequence[BaseMessage]) -> Iterator[Any]:
    """Rend le contenu JSON de chaque résultat d'outil réussi ; ignore erreurs et texte brut.

    Parameters
    ----------
    messages : Sequence[BaseMessage]
        Messages de la conversation.

    Yields
    ------
    Any
        Contenu JSON décodé de chaque ``ToolMessage`` sans erreur.
    """
    for message in messages:
        if isinstance(message, ToolMessage) and message.status != "error":
            try:
                yield json.loads(message.text)
            except json.JSONDecodeError:
                continue


def sources_des_outils(messages: Sequence[BaseMessage]) -> dict[str, SourceCitee]:
    """Relève les sources et les sites rendus par les outils, par identifiant.

    Une source documentaire reçoit les pages des passages lus (« p. 81-82 ; p. 90 ») ; un site est
    cité par sa fiche et la source que la fiche donne.

    Parameters
    ----------
    messages : Sequence[BaseMessage]
        Conversation de l'agent ; seuls les résultats d'outils (``ToolMessage``) sont lus.

    Returns
    -------
    dict[str, SourceCitee]
        Sources citables, dans l'ordre où les outils les ont rendues.
    """
    citables: dict[str, SourceCitee] = {}
    pages: dict[str, list[str]] = {}
    for objet in (o for resultat in _resultats(messages) for o in _objets(resultat)):
        cles = objet.keys()
        if CLES_PASSAGE <= cles and objet["pages"]:
            pages.setdefault(objet["source_id"], []).append(objet["pages"])
        elif CLES_SOURCE <= cles:
            auteur_titre = f"{objet['auteur']}, {objet['titre']}"
            annee = f" ({objet['annee']})" if objet.get("annee") else ""
            citables.setdefault(
                objet["id"],
                SourceCitee(
                    id=objet["id"],
                    citation=auteur_titre + annee,
                    licence=objet["licence"],
                    url=objet.get("url"),
                    a_verifier=objet["statut"] == "à vérifier",
                ),
            )
        elif CLES_SITE <= cles:
            citation = (
                f"Fiche du site « {objet['nom']} » ({objet['ensemble']}), d'après {objet['source']}"
            )
            citables.setdefault(objet["id"], SourceCitee(id=objet["id"], citation=citation))
    for identifiant, lues in pages.items():
        if identifiant in citables:
            source = citables[identifiant]
            uniques = " ; ".join(dict.fromkeys(lues))
            citables[identifiant] = source.model_copy(
                update={"citation": f"{source.citation}, {uniques}"}
            )
    return citables


def citations(texte: str) -> Iterator[tuple[re.Match[str], list[str]]]:
    """Rend chaque groupe entre crochets et les identifiants qu'il contient (séparés par , ou ;).

    Les parties qui ne sont pas des identifiants (« p. 39 ») sont ignorées.

    Parameters
    ----------
    texte : str
        Brouillon ou réponse du modèle.

    Yields
    ------
    tuple[re.Match[str], list[str]]
        Groupe entre crochets (hors texte de lien Markdown) et ses identifiants, dans
        l'ordre ; liste vide si le groupe n'en contient aucun.
    """
    for groupe in CROCHETS.finditer(texte):
        parties = (partie.strip() for partie in re.split(r"[,;]", groupe.group(1)))
        yield groupe, [partie for partie in parties if IDENTIFIANT.fullmatch(partie)]


def verifier(brouillon: str, citables: Mapping[str, SourceCitee]) -> list[str]:
    """Contrôle un brouillon de réponse ; rend la liste des problèmes, vide s'il est accepté.

    Parameters
    ----------
    brouillon : str
        Texte rédigé par le modèle, citations entre crochets.
    citables : Mapping[str, SourceCitee]
        Sources rendues par les outils (``sources_des_outils``).

    Returns
    -------
    list[str]
        Problèmes, formulés pour être renvoyés au modèle.
    """
    if not brouillon.strip():
        return ["la réponse est vide"]
    problemes = []
    if COORDONNEE.search(brouillon):
        problemes.append(
            "la réponse contient un nombre qui ressemble à une coordonnée : aucune coordonnée ni "
            "position chiffrée"
        )
    cites = [identifiant for _, ids in citations(brouillon) for identifiant in ids]
    inconnus = list(dict.fromkeys(i for i in cites if i not in citables))
    if inconnus:
        problemes.append(
            "identifiants cités qu'aucun outil n'a rendus : "
            + ", ".join(f"[{i}]" for i in inconnus)
            + " ; citer seulement le champ id d'une source ou d'un site, ou le source_id d'un passage"
        )
    if not any(i in citables for i in cites):
        problemes.append(
            "aucune source citée : citer chaque fait par l'identifiant de sa source entre "
            "crochets, par exemple [merimee]"
        )
    return problemes


def mettre_en_forme(brouillon: str, citables: Mapping[str, SourceCitee]) -> Reponse:
    """Numérote les sources citées dans l'ordre d'apparition et remplace chaque citation.

    ``[merimee]`` devient ``[1]``, ``[trement1997; merimee]`` devient ``[2, 1]`` ; les parties
    qui ne sont pas des identifiants connus sont retirées (les pages lues figurent dans la liste
    des sources).

    Parameters
    ----------
    brouillon : str
        Brouillon accepté par ``verifier``.
    citables : Mapping[str, SourceCitee]
        Sources rendues par les outils, par identifiant (``sources_des_outils``).

    Returns
    -------
    Reponse
        Texte aux citations numérotées et sources citées, dans l'ordre de leur numéro.
    """
    numeros: dict[str, int] = {}

    def numeroter(groupe: re.Match[str]) -> str:
        """Remplace un groupe entre crochets par les numéros de ses sources connues.

        Parameters
        ----------
        groupe : re.Match[str]
            Groupe entre crochets trouvé par ``CROCHETS``.

        Returns
        -------
        str
            Numéros des sources connues entre crochets (``[2, 1]``), ou le groupe inchangé s'il
            n'en cite aucune.
        """
        connus = [i for _, ids in citations(groupe.group(0)) for i in ids if i in citables]
        if not connus:
            return groupe.group(0)
        for identifiant in connus:
            numeros.setdefault(identifiant, len(numeros) + 1)
        return "[" + ", ".join(str(numeros[i]) for i in dict.fromkeys(connus)) + "]"

    texte = CROCHETS.sub(numeroter, brouillon.strip())
    sources = [
        SourceNumerotee(**citables[identifiant].model_dump(), numero=numero)
        for identifiant, numero in numeros.items()
    ]
    return Reponse(texte=texte, sources=sources)
