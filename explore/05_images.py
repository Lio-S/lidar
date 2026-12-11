"""Images des Monuments historiques de l'emprise : métadonnées de Wikimedia Commons et de POP.

Pour chaque notice Mérimée de l'emprise (``explore/04_ac1.py``), le script liste :

- les fichiers Commons qui citent la référence Mérimée, plus ceux des catégories de
  ``CATEGORIES_COMMONS`` (API MediaWiki : auteur, licence, date, légende) ;
- les photographies de la base Mémoire liées à la notice (plateforme POP du ministère de
  la Culture : légende, photographe, date de prise de vue et mention de droits).

Seules les métadonnées sont enregistrées, aucun fichier image n'est téléchargé. La sortie est
une liste de **candidats** : le choix, le sujet et le site de chaque image sont relus à la main
avant d'entrer dans ``data/reference/saint_blaise/images.csv`` (voir DATA.md).

Bibliothèque standard seulement.

Usage ::

    uv run python explore/05_images.py > explore/reports/images.txt

Écrit ``data/external/images/candidats.csv``.
"""

import csv
import datetime as dt
import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter

from lidar_arch.constants import AC1_GEOJSON, EXTERNAL_DIR

API_COMMONS = "https://commons.wikimedia.org/w/api.php"
POP_MERIMEE = "https://pop.culture.gouv.fr/notice/merimee/{ref}"
POP_MEMOIRE = "https://pop.culture.gouv.fr/notice/memoire/{ref}"
USER_AGENT = "lidar-research-script/1.0"
TIMEOUT_S = 60
PAUSE_S = 5  # l'API Commons refuse les requêtes trop rapprochées (HTTP 429)
PAUSE_POP_S = 1
ATTENTE_429_S = 60
ESSAIS = 4
NB_MAX = 100
OUT_CSV = EXTERNAL_DIR / "images" / "candidats.csv"
# Catégories Commons vérifiées : leurs fichiers ne citent pas tous la référence Mérimée
CATEGORIES_COMMONS = {
    "PA00081275": ["Chapelle Notre-Dame-de-la-Mer (Fos-sur-Mer)"],
    "PA00081277": ["City walls of Fos-sur-Mer"],
    "PA00081434": ["Chapelle Saint-Blaise (Saint-Mitre-les-Remparts)"],
    "PA00081435": ["Chapelle Saint Michel à Saint-Mitre-les-Remparts"],
    "PA00081436": ["Oppidum de Saint-Blaise", "Gaulish inscriptions in Saint-Blaise"],
}
COLONNES = ["site_id", "origine", "titre", "legende", "date", "auteur", "licence", "licence_url",
            "page_url", "image_url", "largeur", "hauteur", "extrait_le"]
# Photographies liées à une notice Mérimée, dans les données JSON échappées de la page POP
_MEMOIRE = re.compile(r'\\"ref\\":\\"([A-Z0-9_]+)\\",\\"url\\":\\".*?\\",\\"copy\\":')
# Champ de la notice Mémoire → colonne du fichier
CHAMPS_POP = {"Légende": "legende", "Date de prise de vue": "date", "Photographe": "auteur",
              "Mentions légales": "licence"}


def telecharger(url: str) -> str:
    """Contenu d'une page ; attend et recommence si le serveur limite le débit (429)."""
    requete = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for essai in range(ESSAIS):
        try:
            with urllib.request.urlopen(requete, timeout=TIMEOUT_S) as reponse:
                return reponse.read().decode("utf-8")
        except urllib.error.HTTPError as erreur:
            if erreur.code != 429 or essai == ESSAIS - 1:
                raise
            time.sleep(int(erreur.headers.get("Retry-After") or ATTENTE_429_S))
    raise RuntimeError(url)


def texte(valeur: str) -> str:
    """Texte brut d'un champ HTML de Commons (une seule ligne)."""
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", valeur)).split())


def images_commons(generateur: dict[str, str]) -> list[dict[str, str]]:
    """Fichiers Commons d'une recherche ou d'une catégorie, avec auteur et licence."""
    params = {"action": "query", "format": "json", "prop": "imageinfo",
              "iiprop": "url|size|extmetadata", "iiextmetadatalanguage": "fr"} | generateur
    reponse = json.loads(telecharger(API_COMMONS + "?" + urllib.parse.urlencode(params)))
    time.sleep(PAUSE_S)
    lignes = []
    for page in reponse.get("query", {}).get("pages", {}).values():
        info = page["imageinfo"][0]
        meta = {cle: texte(str(val["value"])) for cle, val in info["extmetadata"].items()}
        lignes.append({
            "origine": "Wikimedia Commons",
            "titre": page["title"].split(":", 1)[1],
            "legende": meta.get("ImageDescription", ""),
            "date": meta.get("DateTimeOriginal", ""),
            "auteur": meta.get("Artist", ""),
            "licence": meta.get("LicenseShortName", ""),
            "licence_url": meta.get("LicenseUrl", ""),
            "page_url": info["descriptionurl"],
            "image_url": info["url"].split("?")[0],
            "largeur": str(info["width"]),
            "hauteur": str(info["height"]),
        })
    return lignes


def notice_pop(reference: str) -> dict[str, str]:
    """Champs utiles d'une notice Mémoire (``CHAMPS_POP``), chaîne vide si non renseignés."""
    page = telecharger(POP_MEMOIRE.format(ref=reference))
    time.sleep(PAUSE_POP_S)
    page = re.sub(r"<(script|style).*?</\1>", "", page, flags=re.DOTALL)
    textes = [t.strip() for t in html.unescape(re.sub(r"<[^>]+>", "\n", page)).split("\n")]
    textes = [t for t in textes if t]
    notice = textes[textes.index("Référence de la notice"):]
    return {
        colonne: notice[notice.index(champ) + 1] if champ in notice else ""
        for champ, colonne in CHAMPS_POP.items()
    }


def images_pop(reference: str) -> list[dict[str, str]]:
    """Photographies de la base Mémoire liées à une notice Mérimée."""
    trouvees = sorted(set(_MEMOIRE.findall(telecharger(POP_MERIMEE.format(ref=reference)))))
    return [
        {"origine": "POP, base Mémoire", "titre": ref, "page_url": POP_MEMOIRE.format(ref=ref)}
        | notice_pop(ref)
        for ref in trouvees
    ]


def main() -> None:
    extrait_le = dt.date.today().isoformat()
    monuments = {
        f["properties"]["reference"]: f["properties"]["titre"]
        for f in json.loads(AC1_GEOJSON.read_text(encoding="utf-8"))["features"]
    }
    candidats: dict[tuple[str, str], dict[str, str]] = {}
    for ref in sorted(monuments):
        trouvees = images_commons({"generator": "search", "gsrsearch": f"insource:{ref}",
                                   "gsrnamespace": "6", "gsrlimit": str(NB_MAX)})
        for categorie in CATEGORIES_COMMONS.get(ref, []):
            trouvees += images_commons({"generator": "categorymembers", "gcmtype": "file",
                                        "gcmtitle": f"Category:{categorie}",
                                        "gcmlimit": str(NB_MAX)})
        for image in trouvees + images_pop(ref):
            candidats[ref, image["page_url"]] = image | {"site_id": ref, "extrait_le": extrait_le}

    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUT_CSV.open("w", newline="", encoding="utf-8") as f:
        ecrivain = csv.DictWriter(f, COLONNES, restval="", lineterminator="\n")
        ecrivain.writeheader()
        ecrivain.writerows(candidats.values())

    print(f"Images candidates (Wikimedia Commons, POP), extraites le {extrait_le}\n")
    nombres = Counter((ref, image["origine"]) for (ref, _), image in candidats.items())
    for ref, titre in sorted(monuments.items()):
        commons, pop = nombres[ref, "Wikimedia Commons"], nombres[ref, "POP, base Mémoire"]
        print(f"{ref}  {titre[:36]:36s}  Commons {commons:3d}   POP {pop:3d}")
    print(f"\n{len(candidats)} image(s) → {OUT_CSV}")


if __name__ == "__main__":
    main()
