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
    """Lit sur la couverture Persée la première et la dernière page imprimées ; None si absentes.

    Parameters
    ----------
    couverture : str
        Texte de la page de couverture Persée.

    Returns
    -------
    tuple[int, int] | None
        Première et dernière pages imprimées, ou ``None`` si la couverture ne les donne
        pas.
    """
    trouve = _PAGINATION.search(couverture)
    return (int(trouve.group(1)), int(trouve.group(2))) if trouve else None


def _nombres_entete(texte: str) -> set[int]:
    """Relève les nombres en début ou en fin des premières et dernières lignes d'une page.

    Ce sont les candidats au numéro imprimé, placé dans l'en-tête ou le pied de page.

    Parameters
    ----------
    texte : str
        Texte brut d'une page.

    Returns
    -------
    set[int]
        Nombres trouvés en premier ou dernier mot des ``_LIGNES_ENTETE`` premières et
        dernières lignes non vides.
    """
    # Mots de chaque ligne non vide ; lignes du haut et du bas de la page
    lignes = [ligne.split() for ligne in texte.strip().splitlines() if ligne.strip()]
    bords = lignes[:_LIGNES_ENTETE] + lignes[-_LIGNES_ENTETE:]
    return {int(mot) for mots in bords for mot in (mots[0], mots[-1]) if mot.isdecimal()}


def decalage(pages: Sequence[tuple[int, str]], bornes: tuple[int, int]) -> int | None:
    """Calcule l'écart entre numéro de page du fichier et numéro imprimé, par vote sur les en-têtes.

    Sur chaque page, un nombre d'en-tête compris dans la pagination de la publication vote pour
    l'écart « nombre − numéro de la page dans le fichier ».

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
    # Écart le plus voté, s'il est lu sur au moins `_VOTES_MIN` pages
    if votes:
        valeur, nombre_votes = votes.most_common(1)[0]
        if nombre_votes >= _VOTES_MIN:
            return valeur
    # À défaut, autant de pages que la pagination : la première page de contenu est la première
    # page imprimée
    if pages and len(pages) == derniere - premiere + 1:
        return premiere - pages[0][0]
    return None


def sans_entete(texte: str, imprimee: int | None) -> str:
    """Retire la première ligne d'une page si elle commence ou finit par le numéro imprimé.

    Cette ligne est l'en-tête courant (« 82 COMPTES RENDUS… ») : laissé dans le texte, il couperait
    les phrases qui passent d'une page à la suivante.

    Parameters
    ----------
    texte : str
        Texte brut d'une page.
    imprimee : int | None
        Numéro imprimé de la page ; ``None`` : rien n'est retiré.

    Returns
    -------
    str
        Texte de la page, sans sa ligne d'en-tête le cas échéant.
    """
    lignes = texte.strip().splitlines()
    if imprimee is not None and lignes:
        mots = lignes[0].split()
        if mots and str(imprimee) in (mots[0], mots[-1]):
            lignes = lignes[1:]
    return "\n".join(lignes)


def nettoyer(texte: str) -> str:
    """Nettoie le texte extrait : ligatures, mots coupés en fin de ligne, blancs.

    La normalisation NFKC remplace ligatures et exposants (« ﬁ » → « fi »). Un mot coupé en fin de
    ligne est recollé (« fortifi- » / « cation »), un mot composé garde son trait d'union
    (« Saint- » / « Blaise »). Tous les blancs deviennent une seule espace.

    Parameters
    ----------
    texte : str
        Texte extrait d'une page ou d'un fichier texte.

    Returns
    -------
    str
        Texte normalisé (NFKC), mots coupés recollés, blancs réduits à une espace.
    """
    # Mot coupé : tiret et retour à la ligne retirés
    texte = _COUPURE.sub(r"\1", unicodedata.normalize("NFKC", texte))
    # Mot composé : retour à la ligne retiré, trait d'union gardé
    texte = _COMPOSE.sub(r"\1-", texte)
    return " ".join(texte.split())


def pages_du_document(textes: Sequence[str]) -> list[Page]:
    """Prépare les pages de contenu : sans couverture Persée ni en-têtes, avec leur numéro imprimé.

    Parameters
    ----------
    textes : Sequence[str]
        Texte brut de chaque page du fichier, dans l'ordre.

    Returns
    -------
    list[Page]
        Pages de contenu, dans l'ordre : numéro dans le fichier, numéro imprimé s'il est
        retrouvé, texte nettoyé.
    """
    persee = bool(textes) and COUVERTURE_PERSEE in textes[0]
    # Numéro de page du fichier à partir de 1 ; la couverture Persée n'est pas du contenu
    contenu = [(i + 1, texte) for i, texte in enumerate(textes) if not (persee and i == 0)]
    # Pagination imprimée : seulement pour un PDF Persée, dont la couverture la donne
    bornes = pagination(textes[0]) if persee else None
    ecart = decalage(contenu, bornes) if bornes else None
    pages = []
    for numero, texte in contenu:
        imprimee = numero + ecart if ecart is not None else None
        pages.append(Page(numero, imprimee, nettoyer(sans_entete(texte, imprimee))))
    return pages


def lire_document(chemin: Path) -> list[Page]:
    """Lit les pages d'un PDF (texte extrait par pypdf), ou un fichier texte en une page.

    Parameters
    ----------
    chemin : Path
        Fichier PDF ou texte (UTF-8).

    Returns
    -------
    list[Page]
        Pages de contenu d'un PDF ; une seule page sans numéro pour un fichier texte.
    """
    # Page d'un PDF sans texte extractible (image seule) : texte vide
    if chemin.suffix.lower() == ".pdf":
        return pages_du_document([page.extract_text() or "" for page in PdfReader(chemin).pages])
    return [Page(None, None, nettoyer(chemin.read_text(encoding="utf-8")))]


def _phrases(texte: str) -> list[tuple[int, int]]:
    """Repère les phrases du texte, en positions (début, fin) dans le texte.

    Une phrase plus longue que ``PASSAGE_MAX`` est coupée en morceaux de ``PASSAGE_MAX`` caractères
    au plus, entre deux mots (au milieu d'un mot seulement s'il n'y a aucune espace).

    Parameters
    ----------
    texte : str
        Texte nettoyé des pages mises bout à bout.

    Returns
    -------
    list[tuple[int, int]]
        (début, fin) de chaque phrase ou morceau de phrase, dans l'ordre.
    """
    spans: list[tuple[int, int]] = []
    debut = 0
    # Fins de phrase (espace qui suit la ponctuation), puis fin du texte
    for fin in [m.start() for m in _FIN_PHRASE.finditer(texte)] + [len(texte)]:
        # Phrase trop longue : coupée à la dernière espace avant `PASSAGE_MAX` caractères
        while fin - debut > PASSAGE_MAX:
            coupe = texte.rfind(" ", debut, debut + PASSAGE_MAX)
            coupe = coupe if coupe > debut else debut + PASSAGE_MAX
            spans.append((debut, coupe))
            # Le morceau suivant commence après l'espace de la coupe
            debut = coupe + 1 if texte[coupe : coupe + 1] == " " else coupe
        if fin > debut:
            spans.append((debut, fin))
        debut = fin + 1  # phrase suivante : après l'espace
    return spans


def _groupes(phrases: Sequence[tuple[int, int]]) -> list[tuple[int, int]]:
    """Regroupe les phrases en passages : indices [premier, dernier] des phrases de chacun.

    Un passage s'arrête à la première fin de phrase au-delà de ``PASSAGE_CIBLE`` caractères. Le
    suivant reprend les dernières phrases du précédent, tant qu'elles font ensemble au plus
    ``RECOUVREMENT`` caractères ; une dernière phrase plus longue n'est pas reprise.

    Parameters
    ----------
    phrases : Sequence[tuple[int, int]]
        Positions des phrases (``_phrases``).

    Returns
    -------
    list[tuple[int, int]]
        Indices (premier, dernier) des phrases de chaque passage ; un dernier passage
        plus court que ``PASSAGE_MIN`` est rattaché au précédent.
    """
    groupes = []
    premier = 0
    while premier < len(phrases):
        # Ajoute des phrases tant que le passage fait moins de `PASSAGE_CIBLE` caractères
        dernier = premier
        while (
            dernier + 1 < len(phrases) and phrases[dernier][1] - phrases[premier][0] < PASSAGE_CIBLE
        ):
            dernier += 1
        groupes.append((premier, dernier))
        if dernier + 1 >= len(phrases):
            break
        # Recule depuis la fin du passage tant que les phrases reprises tiennent dans
        # `RECOUVREMENT`, sans revenir à `premier` : le passage suivant doit avancer
        suivant = dernier
        while (
            suivant > premier + 1 and phrases[dernier][1] - phrases[suivant - 1][0] <= RECOUVREMENT
        ):
            suivant -= 1
        # Reprise si au moins la dernière phrase tient ; sinon, le suivant commence après celui-ci
        reprise = phrases[dernier][1] - phrases[suivant][0] <= RECOUVREMENT and suivant > premier
        premier = suivant if reprise else dernier + 1
    # Dernier passage trop court : rattaché au précédent
    if len(groupes) > 1 and phrases[groupes[-1][1]][1] - phrases[groupes[-1][0]][0] < PASSAGE_MIN:
        groupes[-2:] = [(groupes[-2][0], groupes[-1][1])]
    return groupes


def decouper(pages: Sequence[Page]) -> list[Passage]:
    """Découpe les pages en passages de phrases entières, chacun avec ses pages de début et de fin.

    Les pages sont mises bout à bout : une phrase à cheval sur deux pages reste entière.

    Parameters
    ----------
    pages : Sequence[Page]
        Pages de contenu du document, dans l'ordre ; les pages vides sont ignorées.

    Returns
    -------
    list[Passage]
        Passages numérotés à partir de 0, avec pages du fichier et pages imprimées de
        début et de fin.
    """
    pages = [page for page in pages if page.texte]
    # Position de début de chaque page dans le texte mis bout à bout (+ 1 : espace de jonction)
    debuts = []
    position = 0
    for page in pages:
        debuts.append(position)
        position += len(page.texte) + 1
    texte = " ".join(page.texte for page in pages)
    phrases = _phrases(texte)

    def page_de(caractere: int) -> Page:
        """Renvoie la page qui contient le caractère à cette position du texte.

        Parameters
        ----------
        caractere : int
            Position dans le texte des pages mises bout à bout.

        Returns
        -------
        Page
            Page qui contient cette position.
        """
        # Dernière page qui commence avant ou à cette position
        return pages[bisect.bisect_right(debuts, caractere) - 1]

    passages = []
    for rang, (premier, dernier) in enumerate(_groupes(phrases)):
        debut, fin = phrases[premier][0], phrases[dernier][1]
        # Pages du premier et du dernier caractère du passage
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
