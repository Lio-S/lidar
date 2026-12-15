"""Pages Wikipédia du corpus RAG : texte brut de la version citée, sections hors sujet retirées.

Chaque page est une ligne de ``sources.csv`` dont l'adresse est un lien permanent
(``https://fr.wikipedia.org/w/index.php?title=…&oldid=…``) : la version citée. Le texte est lu par
l'API (extension TextExtracts), qui ne sert que la version courante : si la page a changé depuis la
version citée, rien n'est écrit et l'écart est signalé.

Licence CC BY-SA 4.0 : la citation donne le titre, « Contributeurs de Wikipédia », le lien
permanent et la licence ; la colonne ``remarque`` signale les sections retirées.

Usage, avant ``python -m lidar_arch.db.images`` puis ``python -m lidar_arch.db.chunks`` :

- ``python -m lidar_arch.rag.wikipedia [--force]`` : texte des pages absentes du dossier (toutes
  avec ``--force``) ;
- ``--verifier`` : pages modifiées depuis la version citée, avec le lien qui montre les changements ;
  rien n'est écrit ;
- ``--maj ID [ID ...]``, après relecture des changements : version courante de ces pages reportée
  dans ``sources.csv`` (lien permanent, année, date de vérification, remarque) et texte écrit.

Code de sortie 1 si une page manque, a changé (``--verifier``) ou n'a pas pu être lue.
"""

import argparse
import csv
import io
import json
import re
import sys
import time
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from datetime import date
from http import HTTPStatus
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, urlencode, urlparse
from urllib.request import Request, urlopen

import pandas as pd

from lidar_arch.constants import (
    CORPUS_DIR,
    SOURCES_CSV,
    USER_AGENT,
    WIKIPEDIA_API,
    WIKIPEDIA_ATTENTE_S,
    WIKIPEDIA_DELAI_S,
    WIKIPEDIA_ESSAIS,
    WIKIPEDIA_HOTE,
    WIKIPEDIA_PAUSE_S,
    WIKIPEDIA_SECTIONS_EXCLUES,
)
from lidar_arch.db.images import SOURCES_COLONNES, lire_sources
from lidar_arch.logging_config import configure_logging, get_logger

logger = get_logger("lidar_arch.rag.wikipedia")

Interroger = Callable[[str], dict[str, Any]]

_TITRE = re.compile(r"^(=+)\s*(.*?)\s*=+\s*$")
_VERSION_DU = re.compile(r"Version du \d{4}-\d{2}-\d{2}")
_COLONNE = {nom: rang for rang, nom in enumerate(SOURCES_COLONNES)}


@dataclass(frozen=True)
class Version:
    """Version courante d'une page : numéro (``revid``), date (AAAA-MM-JJ) et texte brut."""

    revid: int
    date: str
    texte: str


@dataclass(frozen=True)
class Ecart:
    """Page modifiée depuis la version citée."""

    source_id: str
    titre: str
    citee: int
    courante: Version

    @property
    def lien(self) -> str:
        """Page Wikipédia qui montre les changements entre la version citée et la courante."""
        return lien_differences(self.titre, self.citee, self.courante.revid)


def titre_et_version(url: str) -> tuple[str, int]:
    """Titre et numéro de version (``oldid``) d'un lien permanent Wikipédia.

    Raises
    ------
    ValueError
        Si l'adresse n'est pas un lien permanent ``…/w/index.php?title=…&oldid=…``.
    """
    adresse = urlparse(url)
    requete = parse_qs(adresse.query)
    if adresse.hostname != WIKIPEDIA_HOTE or not {"title", "oldid"} <= requete.keys():
        raise ValueError(f"lien permanent attendu (…/w/index.php?title=…&oldid=…) : {url}")
    return requete["title"][0].replace("_", " "), int(requete["oldid"][0])


def _titre_url(titre: str) -> str:
    """Titre tel qu'il s'écrit dans une adresse Wikipédia (espaces en ``_``, encodé)."""
    return quote(titre.replace(" ", "_"), safe="")


def lien_permanent(titre: str, revid: int) -> str:
    """Lien permanent d'une version de la page, au format de ``sources.csv``."""
    return f"https://{WIKIPEDIA_HOTE}/w/index.php?title={_titre_url(titre)}&oldid={revid}"


def lien_differences(titre: str, ancienne: int, nouvelle: int) -> str:
    """Page Wikipédia qui montre les changements entre deux versions."""
    return (
        f"https://{WIKIPEDIA_HOTE}/w/index.php?title={_titre_url(titre)}"
        f"&diff={nouvelle}&oldid={ancienne}"
    )


def interroger_api(titre: str) -> dict[str, Any]:
    """Texte brut, numéro et date de la version courante de la page, par l'API (réponse JSON).

    Une réponse 429 (trop de requêtes) est retentée après l'attente demandée, jusqu'à
    ``WIKIPEDIA_ESSAIS`` essais en tout.
    """
    parametres = {
        "action": "query",
        "prop": "extracts|revisions",
        "explaintext": 1,
        "exsectionformat": "wiki",
        "rvprop": "ids|timestamp",
        "titles": titre,
        "format": "json",
        "formatversion": 2,
    }
    requete = Request(
        f"{WIKIPEDIA_API}?{urlencode(parametres)}", headers={"User-Agent": USER_AGENT}
    )
    for _ in range(WIKIPEDIA_ESSAIS - 1):
        try:
            return _lire_json(requete)
        except HTTPError as erreur:
            if erreur.code != HTTPStatus.TOO_MANY_REQUESTS:
                raise
            attente = _attente_demandee(erreur)
            logger.info("%s : trop de requêtes, nouvel essai dans %.0f s", titre, attente)
            time.sleep(attente)
    return _lire_json(requete)


def _lire_json(requete: Request) -> dict[str, Any]:
    """Réponse JSON de la requête."""
    with urlopen(requete, timeout=WIKIPEDIA_DELAI_S) as reponse:
        donnees: dict[str, Any] = json.load(reponse)
    return donnees


def _attente_demandee(erreur: HTTPError) -> float:
    """Attente demandée par l'en-tête ``Retry-After`` en secondes, sinon ``WIKIPEDIA_ATTENTE_S``."""
    valeur = erreur.headers.get("Retry-After", "") if erreur.headers else ""
    return float(valeur) if valeur.isdecimal() else WIKIPEDIA_ATTENTE_S


def version_courante(titre: str, interroger: Interroger = interroger_api) -> Version:
    """Version courante de la page.

    Raises
    ------
    ValueError
        Si la page n'existe pas.
    """
    page = interroger(titre)["query"]["pages"][0]
    if page.get("missing"):
        raise ValueError(f"page absente de Wikipédia : {titre}")
    revision = page["revisions"][0]
    return Version(int(revision["revid"]), str(revision["timestamp"])[:10], str(page["extract"]))


def sans_sections(texte: str, exclues: Collection[str] = WIKIPEDIA_SECTIONS_EXCLUES) -> str:
    """Texte sans les sections exclues ni leurs sous-sections, lignes vides retirées.

    Les titres gardés deviennent des phrases (« Le rempart hellénistique. ») : ils restent en
    tête des passages qu'ils introduisent sans se fondre dans la phrase suivante.
    """
    lignes: list[str] = []
    niveau_exclu: int | None = None
    for ligne in texte.splitlines():
        titre = _TITRE.match(ligne)
        if titre is None:
            if niveau_exclu is None and ligne.strip():
                lignes.append(ligne.strip())
            continue
        niveau = len(titre[1])
        if niveau_exclu is not None and niveau > niveau_exclu:
            continue
        niveau_exclu = niveau if titre[2] in exclues else None
        if niveau_exclu is None:
            lignes.append(f"{titre[2]}.")
    return "\n".join(lignes) + "\n"


def telecharger_page(
    source_id: str,
    url: str,
    dossier: Path,
    interroger: Interroger = interroger_api,
    force: bool = False,
) -> bool:
    """Écrit ``<source_id>.txt`` si la version courante est la version citée.

    Returns
    -------
    bool
        True si le texte de la page est présent dans le dossier à la fin.
    """
    chemin = dossier / f"{source_id}.txt"
    if chemin.is_file() and not force:
        return True
    titre, citee = titre_et_version(url)
    try:
        version = version_courante(titre, interroger)
    except (URLError, ValueError) as erreur:
        logger.warning("%s : %s", source_id, erreur)
        return chemin.is_file()
    if version.revid != citee:
        logger.warning(
            "%s : page modifiée depuis la version citée (oldid %d, courante %d) : relire les "
            "changements (--verifier), puis --maj %s",
            source_id,
            citee,
            version.revid,
            source_id,
        )
        return chemin.is_file()
    ecrire_texte(chemin, titre, version)
    return True


def ecrire_texte(chemin: Path, titre: str, version: Version) -> None:
    """Écrit le texte de la version, sans les sections exclues."""
    texte = sans_sections(version.texte)
    chemin.write_text(texte, encoding="utf-8")
    logger.info("%s, version du %s : %d caractères → %s", titre, version.date, len(texte), chemin)


def pages_wikipedia(sources: pd.DataFrame) -> pd.DataFrame:
    """Sources admises dans le corpus dont l'adresse est sur Wikipédia."""
    hote = sources["url"].map(lambda url: urlparse(str(url)).hostname)
    return sources[sources["corpus"] & (hote == WIKIPEDIA_HOTE)]


def telecharger_tout(
    sources_csv: Path,
    dossier: Path,
    interroger: Interroger = interroger_api,
    force: bool = False,
    pause_s: float = WIKIPEDIA_PAUSE_S,
) -> tuple[int, int]:
    """Télécharge les pages Wikipédia du corpus, une à la fois.

    Returns
    -------
    tuple[int, int]
        Pages présentes à la fin, et pages listées.
    """
    pages = pages_wikipedia(lire_sources(sources_csv))
    dossier.mkdir(parents=True, exist_ok=True)
    presentes, requetes = 0, 0
    for source_id, url in zip(pages["id"], pages["url"], strict=True):
        if force or not (dossier / f"{source_id}.txt").is_file():
            if requetes:
                time.sleep(pause_s)
            requetes += 1
        presentes += telecharger_page(source_id, url, dossier, interroger, force)
    logger.info("%d/%d pages Wikipédia présentes dans %s", presentes, len(pages), dossier)
    return presentes, len(pages)


def verifier(
    sources_csv: Path, interroger: Interroger = interroger_api, pause_s: float = WIKIPEDIA_PAUSE_S
) -> tuple[list[Ecart], list[str]]:
    """Pages du corpus modifiées depuis leur version citée ; rien n'est écrit.

    Returns
    -------
    tuple[list[Ecart], list[str]]
        Pages modifiées, et identifiants des pages qui n'ont pas pu être lues.
    """
    pages = pages_wikipedia(lire_sources(sources_csv))
    ecarts, non_lues = [], []
    for rang, (source_id, url) in enumerate(zip(pages["id"], pages["url"], strict=True)):
        if rang:
            time.sleep(pause_s)
        titre, citee = titre_et_version(url)
        try:
            version = version_courante(titre, interroger)
        except (URLError, ValueError) as erreur:
            logger.warning("%s : %s", source_id, erreur)
            non_lues.append(source_id)
            continue
        if version.revid != citee:
            ecarts.append(Ecart(source_id, titre, citee, version))
    logger.info("%d/%d pages Wikipédia modifiées depuis la version citée", len(ecarts), len(pages))
    return ecarts, non_lues


def afficher_ecarts(ecarts: Sequence[Ecart]) -> None:
    """Pages modifiées, lien des changements, puis commande de mise à jour."""
    for ecart in ecarts:
        print(
            f"{ecart.source_id} : version citée {ecart.citee}, courante {ecart.courante.revid} "
            f"du {ecart.courante.date}\n  changements : {ecart.lien}"
        )
    if ecarts:
        ids = " ".join(ecart.source_id for ecart in ecarts)
        print(f"\nAprès relecture : python -m lidar_arch.rag.wikipedia --maj {ids}")


def ligne_a_jour(ligne: Sequence[str], titre: str, version: Version, verifiee_le: str) -> list[str]:
    """Ligne du registre pour la version donnée : lien permanent, année, vérification, remarque."""
    nouvelle = list(ligne)
    nouvelle[_COLONNE["url"]] = lien_permanent(titre, version.revid)
    nouvelle[_COLONNE["annee"]] = version.date[:4]
    nouvelle[_COLONNE["statut"]] = "vérifiée"
    nouvelle[_COLONNE["verifiee_le"]] = verifiee_le
    remarque, mention = ligne[_COLONNE["remarque"]], f"Version du {version.date}"
    nouvelle[_COLONNE["remarque"]] = (
        _VERSION_DU.sub(mention, remarque)
        if _VERSION_DU.search(remarque)
        else " ; ".join(filter(None, [mention, remarque]))
    )
    return nouvelle


def remplacer_lignes(chemin: Path, nouvelles: dict[str, list[str]]) -> None:
    """Réécrit les lignes du registre dont l'identifiant est donné ; les autres restent identiques."""
    sortie = []
    for brute in chemin.read_text(encoding="utf-8").splitlines(keepends=True):
        champs = next(csv.reader([brute]), [])
        if champs and champs[0] in nouvelles:
            tampon = io.StringIO()
            csv.writer(tampon, lineterminator="\n").writerow(nouvelles[champs[0]])
            brute = tampon.getvalue()
        sortie.append(brute)
    chemin.write_text("".join(sortie), encoding="utf-8")


def mettre_a_jour(
    sources_csv: Path,
    dossier: Path,
    ids: Sequence[str],
    interroger: Interroger = interroger_api,
    verifiee_le: str | None = None,
    pause_s: float = WIKIPEDIA_PAUSE_S,
) -> int:
    """Reporte la version courante des pages dans le registre et écrit leur texte.

    À lancer après avoir relu les changements (lien donné par ``--verifier``) : c'est la version
    courante au moment de l'appel qui est enregistrée.

    Returns
    -------
    int
        Nombre de pages mises à jour.
    """
    admises = set(pages_wikipedia(lire_sources(sources_csv))["id"])
    with sources_csv.open(encoding="utf-8", newline="") as fichier:
        lignes = {champs[0]: champs for champs in csv.reader(fichier) if champs}
    dossier.mkdir(parents=True, exist_ok=True)
    nouvelles: dict[str, list[str]] = {}
    requetes = 0
    for source_id in ids:
        if source_id not in admises:
            logger.warning("%s : pas une page Wikipédia du corpus (%s)", source_id, sources_csv)
            continue
        if requetes:
            time.sleep(pause_s)
        requetes += 1
        titre, citee = titre_et_version(lignes[source_id][_COLONNE["url"]])
        try:
            version = version_courante(titre, interroger)
        except (URLError, ValueError) as erreur:
            logger.warning("%s : %s", source_id, erreur)
            continue
        ecrire_texte(dossier / f"{source_id}.txt", titre, version)
        nouvelles[source_id] = ligne_a_jour(
            lignes[source_id], titre, version, verifiee_le or date.today().isoformat()
        )
        logger.info("%s : oldid %d → %d dans %s", source_id, citee, version.revid, sources_csv)
    if nouvelles:
        remplacer_lignes(sources_csv, nouvelles)
    return len(nouvelles)


def main(argv: Sequence[str] | None = None) -> None:
    """Point d'entrée CLI : code de sortie 1 si une page manque, a changé ou n'a pas pu être lue."""
    parser = argparse.ArgumentParser(description="Pages Wikipédia du corpus RAG")
    parser.add_argument("--sources", type=Path, default=SOURCES_CSV)
    parser.add_argument("--corpus", type=Path, default=CORPUS_DIR)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--force", action="store_true", help="retélécharge les textes présents")
    mode.add_argument(
        "--verifier",
        action="store_true",
        help="liste les pages modifiées depuis la version citée, sans rien écrire",
    )
    mode.add_argument(
        "--maj",
        nargs="+",
        metavar="ID",
        help="après relecture : version courante reportée dans sources.csv, texte écrit",
    )
    args = parser.parse_args(argv)

    configure_logging()
    if args.verifier:
        ecarts, non_lues = verifier(args.sources)
        afficher_ecarts(ecarts)
        complet = not ecarts and not non_lues
    elif args.maj:
        complet = mettre_a_jour(args.sources, args.corpus, args.maj) == len(args.maj)
    else:
        presentes, listees = telecharger_tout(args.sources, args.corpus, force=args.force)
        complet = presentes == listees
    if not complet:
        sys.exit(1)


if __name__ == "__main__":
    main()
