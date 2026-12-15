"""Découpage des textes du corpus en passages.

Un PDF Persée commence par une couverture (« Citer ce document ») qui donne la pagination de la
publication (« pp. 81-89 ») : elle est retirée, et chaque page reçoit son numéro imprimé, déduit des
en-têtes courants (« 82 COMPTES RENDUS… », « LA STRATIGRAPHIE DE SAINT-BLAISE 81 »). Ces en-têtes
sont ensuite retirés du texte.

Les passages sont faits de phrases entières : un passage se termine à la première fin de phrase
au-delà de ``PASSAGE_CIBLE`` caractères, et reprend les dernières phrases du précédent
(``RECOUVREMENT``) pour qu'une idée coupée reste lisible.
"""

import bisect
import re
import unicodedata
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader

from lidar_arch.constants import (
    COUVERTURE_PERSEE,
    PASSAGE_CIBLE,
    PASSAGE_MAX,
    PASSAGE_MIN,
    RECOUVREMENT,
)

# « pp. 81-89 » ou « p. 313-316 » sur la couverture Persée
_PAGINATION = re.compile(r"pp?\.\s?(\d+)\s*-\s*(\d+)")
# Fin de phrase : ponctuation, espace, puis majuscule, chiffre ou guillemet ouvrant
_FIN_PHRASE = re.compile(r"(?<=[.!?…])\s+(?=[«\"(\[0-9A-ZÀ-ÖØ-Þ])")
# Mot coupé en fin de ligne : « fortifi-\ncation » → « fortification »
_COUPURE = re.compile(r"(\w)-[ \t]*\n[ \t]*(?=[a-zà-öø-ÿ])")
# Mot composé coupé au trait d'union : « Saint-\nBlaise » → « Saint-Blaise »
_COMPOSE = re.compile(r"(\w)-[ \t]*\n[ \t]*(?=[A-ZÀ-ÖØ-Þ])")
# Lignes d'en-tête examinées en haut et en bas de page pour y lire le numéro imprimé
_LIGNES_ENTETE = 2
# Un décalage page du fichier → page imprimée doit être lu sur au moins deux pages
_VOTES_MIN = 2


@dataclass(frozen=True)
class Page:
    """Page de contenu d'un document."""

    numero: int | None  # page du fichier, 1 = première (couverture comprise) ; None : texte brut
    imprimee: int | None  # pagination de la publication ; None si non retrouvée
    texte: str


@dataclass(frozen=True)
class Passage:
    """Passage d'un document, prêt à indexer."""

    rang: int
    page_debut: int | None
    page_fin: int | None
    imprimee_debut: int | None
    imprimee_fin: int | None
    texte: str


def pagination(couverture: str) -> tuple[int, int] | None:
    """Première et dernière page imprimées lues sur la couverture Persée, ou None."""
    trouve = _PAGINATION.search(couverture)
    return (int(trouve.group(1)), int(trouve.group(2))) if trouve else None


def _nombres_entete(texte: str) -> set[int]:
    """Nombres placés en début ou en fin des premières et dernières lignes d'une page."""
    lignes = [ligne.split() for ligne in texte.strip().splitlines() if ligne.strip()]
    bords = lignes[:_LIGNES_ENTETE] + lignes[-_LIGNES_ENTETE:]
    return {int(mot) for mots in bords for mot in (mots[0], mots[-1]) if mot.isdecimal()}


def decalage(pages: Sequence[tuple[int, str]], bornes: tuple[int, int]) -> int | None:
    """Décalage entre page du fichier et page imprimée, voté sur les en-têtes courants.

    Parameters
    ----------
    pages : Sequence[tuple[int, str]]
        Pages de contenu : (numéro dans le fichier, texte brut).
    bornes : tuple[int, int]
        Première et dernière page imprimées de la publication.

    Returns
    -------
    int | None
        Décalage le plus fréquent (lu sur au moins deux pages) ; à défaut, celui qui fait commencer
        la publication à la première page de contenu si le nombre de pages concorde ; sinon None.
    """
    premiere, derniere = bornes
    votes = Counter(
        nombre - numero
        for numero, texte in pages
        for nombre in _nombres_entete(texte)
        if premiere <= nombre <= derniere
    )
    if votes:
        valeur, nombre_votes = votes.most_common(1)[0]
        if nombre_votes >= _VOTES_MIN:
            return valeur
    if pages and len(pages) == derniere - premiere + 1:
        return premiere - pages[0][0]
    return None


def sans_entete(texte: str, imprimee: int | None) -> str:
    """Texte sans sa première ligne si elle commence ou finit par le numéro de page imprimé."""
    lignes = texte.strip().splitlines()
    if imprimee is not None and lignes:
        mots = lignes[0].split()
        if mots and str(imprimee) in (mots[0], mots[-1]):
            lignes = lignes[1:]
    return "\n".join(lignes)


def nettoyer(texte: str) -> str:
    """Ligatures et exposants normalisés (NFKC), mots coupés en fin de ligne recollés, blancs réduits."""
    texte = _COUPURE.sub(r"\1", unicodedata.normalize("NFKC", texte))
    texte = _COMPOSE.sub(r"\1-", texte)
    return " ".join(texte.split())


def pages_du_document(textes: Sequence[str]) -> list[Page]:
    """Pages de contenu : couverture Persée retirée, pagination imprimée retrouvée, en-têtes retirés.

    Parameters
    ----------
    textes : Sequence[str]
        Texte brut de chaque page du fichier, dans l'ordre.
    """
    persee = bool(textes) and COUVERTURE_PERSEE in textes[0]
    contenu = [(i + 1, texte) for i, texte in enumerate(textes) if not (persee and i == 0)]
    bornes = pagination(textes[0]) if persee else None
    ecart = decalage(contenu, bornes) if bornes else None
    pages = []
    for numero, texte in contenu:
        imprimee = numero + ecart if ecart is not None else None
        pages.append(Page(numero, imprimee, nettoyer(sans_entete(texte, imprimee))))
    return pages


def lire_document(chemin: Path) -> list[Page]:
    """Pages de contenu d'un PDF (texte extrait par pypdf), ou texte d'un fichier texte, sans pages."""
    if chemin.suffix.lower() == ".pdf":
        return pages_du_document([page.extract_text() or "" for page in PdfReader(chemin).pages])
    return [Page(None, None, nettoyer(chemin.read_text(encoding="utf-8")))]


def _phrases(texte: str) -> list[tuple[int, int]]:
    """Phrases du texte en (début, fin) ; une phrase plus longue que PASSAGE_MAX est coupée entre deux mots."""
    spans: list[tuple[int, int]] = []
    debut = 0
    for fin in [m.start() for m in _FIN_PHRASE.finditer(texte)] + [len(texte)]:
        while fin - debut > PASSAGE_MAX:
            coupe = texte.rfind(" ", debut, debut + PASSAGE_MAX)
            coupe = coupe if coupe > debut else debut + PASSAGE_MAX
            spans.append((debut, coupe))
            debut = coupe + 1 if texte[coupe : coupe + 1] == " " else coupe
        if fin > debut:
            spans.append((debut, fin))
        debut = fin + 1
    return spans


def _groupes(phrases: Sequence[tuple[int, int]]) -> list[tuple[int, int]]:
    """Indices [premier, dernier] des phrases de chaque passage, avec recouvrement."""
    groupes = []
    premier = 0
    while premier < len(phrases):
        dernier = premier
        while (
            dernier + 1 < len(phrases) and phrases[dernier][1] - phrases[premier][0] < PASSAGE_CIBLE
        ):
            dernier += 1
        groupes.append((premier, dernier))
        if dernier + 1 >= len(phrases):
            break
        suivant = dernier
        while (
            suivant > premier + 1 and phrases[dernier][1] - phrases[suivant - 1][0] <= RECOUVREMENT
        ):
            suivant -= 1
        reprise = phrases[dernier][1] - phrases[suivant][0] <= RECOUVREMENT and suivant > premier
        premier = suivant if reprise else dernier + 1
    # Dernier passage trop court : rattaché au précédent
    if len(groupes) > 1 and phrases[groupes[-1][1]][1] - phrases[groupes[-1][0]][0] < PASSAGE_MIN:
        groupes[-2:] = [(groupes[-2][0], groupes[-1][1])]
    return groupes


def decouper(pages: Sequence[Page]) -> list[Passage]:
    """Passages de phrases entières, chacun avec ses pages de début et de fin.

    Les pages sont mises bout à bout : une phrase à cheval sur deux pages reste entière.
    """
    pages = [page for page in pages if page.texte]
    debuts = []
    position = 0
    for page in pages:
        debuts.append(position)
        position += len(page.texte) + 1
    texte = " ".join(page.texte for page in pages)
    phrases = _phrases(texte)

    def page_de(caractere: int) -> Page:
        return pages[bisect.bisect_right(debuts, caractere) - 1]

    passages = []
    for rang, (premier, dernier) in enumerate(_groupes(phrases)):
        debut, fin = phrases[premier][0], phrases[dernier][1]
        page_a, page_b = page_de(debut), page_de(fin - 1)
        passages.append(
            Passage(
                rang,
                page_a.numero,
                page_b.numero,
                page_a.imprimee,
                page_b.imprimee,
                texte[debut:fin],
            )
        )
    return passages
