"""Tests du téléchargement, de la vérification et de la mise à jour des pages Wikipédia du corpus.

L'API est imitée : aucun appel réseau.
"""

import io
import json
import time
from email.message import Message
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request

import pandas as pd
import pytest

from lidar_arch.constants import SOURCES_CSV, USER_AGENT, WIKIPEDIA_ATTENTE_S, WIKIPEDIA_ESSAIS
from lidar_arch.db.images import SOURCES_COLONNES, lire_sources
from lidar_arch.rag import wikipedia as module_wikipedia
from lidar_arch.rag.wikipedia import (
    Version,
    afficher_ecarts,
    lien_differences,
    lien_permanent,
    ligne_a_jour,
    mettre_a_jour,
    pages_wikipedia,
    sans_sections,
    telecharger_page,
    telecharger_tout,
    titre_et_version,
    verifier,
    version_courante,
)

RACINE = Path(__file__).resolve().parents[1]
LIEN = "https://fr.wikipedia.org/w/index.php?title=%C3%89tang_d%27Engrenier&oldid=42"
CITIS = "https://fr.wikipedia.org/w/index.php?title=Citis&oldid=42"
DATE = "2026-12-20"  # date de la version courante dans les réponses imitées
PAGE = """L'étang borde l'oppidum.

== Histoire ==
Des salines y sont exploitées.

=== Antiquité ===
Un mur antique barre la plage.
== Voir aussi ==
=== Bibliographie ===
Rolland 1951.
== Lieux ==
=== Notes ===
Une note.
=== Monuments ===
La chapelle.
"""


class ApiFactice:
    """Imite l'API : une version courante par titre, appels enregistrés."""

    def __init__(self, versions: dict[str, tuple[int, str]]) -> None:
        self.versions = versions
        self.appels: list[str] = []

    def __call__(self, titre: str) -> dict[str, Any]:
        self.appels.append(titre)
        if titre not in self.versions:
            return {"query": {"pages": [{"title": titre, "missing": True}]}}
        revid, texte = self.versions[titre]
        return reponse(titre, revid, texte)


def reponse(titre: str, revid: int, texte: str) -> dict[str, Any]:
    """Réponse de l'API pour une page existante, version du ``DATE``."""
    revisions = [{"revid": revid, "timestamp": f"{DATE}T10:42:31Z"}]
    return {"query": {"pages": [{"title": titre, "revisions": revisions, "extract": texte}]}}


def api_reseau(monkeypatch: pytest.MonkeyPatch, revid: int) -> None:
    """Remplace le réseau : toute page est en version ``revid`` ; pauses ignorées."""

    def urlopen(requete: Request, timeout: float) -> io.BytesIO:
        return io.BytesIO(json.dumps(reponse("x", revid, PAGE)).encode())

    monkeypatch.setattr(module_wikipedia, "urlopen", urlopen)
    monkeypatch.setattr(time, "sleep", lambda _: None)


def ecrire_sources(chemin: Path, lignes: list[tuple[str, str, str]], remarque: str = "") -> Path:
    """Registre minimal : (id, url, corpus) par ligne, autres colonnes remplies."""
    communes = {
        "auteur": "Contributeurs de Wikipédia",
        "annee": "2026",
        "licence": "CC BY-SA 4.0",
        "statut": "vérifiée",
        "verifiee_le": "2026-12-14",
        "remarque": remarque,
    }
    remplies = [
        {"id": i, "titre": i, "url": url, "corpus": corpus, **communes} for i, url, corpus in lignes
    ]
    pd.DataFrame(remplies, columns=list(SOURCES_COLONNES)).to_csv(chemin, index=False)
    return chemin


# --- Adresses et texte --------------------------------------------------------------------------


def test_titre_et_version_du_lien_permanent() -> None:
    assert titre_et_version(LIEN) == ("Étang d'Engrenier", 42)


def test_liens_permanent_et_des_changements() -> None:
    assert lien_permanent("Étang d'Engrenier", 42) == LIEN
    assert titre_et_version(lien_permanent("Henri Rolland (archéologue)", 7)) == (
        "Henri Rolland (archéologue)",
        7,
    )
    assert lien_differences("Étang d'Engrenier", 42, 43) == (
        "https://fr.wikipedia.org/w/index.php?title=%C3%89tang_d%27Engrenier&diff=43&oldid=42"
    )


@pytest.mark.parametrize(
    "url",
    [
        "https://fr.wikipedia.org/wiki/%C3%89tang_d%27Engrenier",
        "https://en.wikipedia.org/w/index.php?title=Engrenier&oldid=42",
        "https://fr.wikipedia.org/w/index.php?title=Engrenier",
    ],
)
def test_lien_non_permanent_refuse(url: str) -> None:
    with pytest.raises(ValueError, match="lien permanent"):
        titre_et_version(url)


def test_sections_exclues_avec_leurs_sous_sections() -> None:
    attendu = [
        "L'étang borde l'oppidum.",
        "Histoire.",
        "Des salines y sont exploitées.",
        "Antiquité.",
        "Un mur antique barre la plage.",
        "Lieux.",
        "Monuments.",
        "La chapelle.",
    ]
    assert sans_sections(PAGE) == "\n".join(attendu) + "\n"


def test_version_courante_page_absente() -> None:
    with pytest.raises(ValueError, match="page absente"):
        version_courante("Inconnue", ApiFactice({}))


# --- Téléchargement ----------------------------------------------------------------------------


def test_version_citee_ecrite_sans_sections(tmp_path: Path) -> None:
    api = ApiFactice({"Étang d'Engrenier": (42, PAGE)})
    assert telecharger_page("wiki-engrenier", LIEN, tmp_path, api)
    texte = (tmp_path / "wiki-engrenier.txt").read_text(encoding="utf-8")
    assert texte == sans_sections(PAGE)
    assert "Rolland 1951" not in texte


def test_page_modifiee_rien_ecrit(tmp_path: Path) -> None:
    api = ApiFactice({"Étang d'Engrenier": (43, PAGE)})
    assert not telecharger_page("wiki-engrenier", LIEN, tmp_path, api)
    assert not (tmp_path / "wiki-engrenier.txt").exists()


def test_page_modifiee_texte_present_garde(tmp_path: Path) -> None:
    chemin = tmp_path / "wiki-engrenier.txt"
    chemin.write_text("version citée\n", encoding="utf-8")
    api = ApiFactice({"Étang d'Engrenier": (43, PAGE)})
    assert telecharger_page("wiki-engrenier", LIEN, tmp_path, api, force=True)
    assert chemin.read_text(encoding="utf-8") == "version citée\n"


def test_texte_present_non_retelecharge(tmp_path: Path) -> None:
    (tmp_path / "wiki-engrenier.txt").write_text("déjà là\n", encoding="utf-8")
    api = ApiFactice({"Étang d'Engrenier": (42, PAGE)})
    assert telecharger_page("wiki-engrenier", LIEN, tmp_path, api)
    assert api.appels == []
    assert telecharger_page("wiki-engrenier", LIEN, tmp_path, api, force=True)
    assert api.appels == ["Étang d'Engrenier"]


def test_page_absente_ou_reseau_indisponible(tmp_path: Path) -> None:
    assert not telecharger_page("wiki-engrenier", LIEN, tmp_path, ApiFactice({}))

    def hors_ligne(titre: str) -> dict[str, Any]:
        raise URLError("hors ligne")

    assert not telecharger_page("wiki-engrenier", LIEN, tmp_path, hors_ligne)


def test_interroger_api_envoie_le_nom_du_projet(monkeypatch: pytest.MonkeyPatch) -> None:
    requetes: list[Request] = []

    def urlopen(requete: Request, timeout: float) -> io.BytesIO:
        requetes.append(requete)
        return io.BytesIO(json.dumps({"query": {"pages": []}}).encode())

    monkeypatch.setattr(module_wikipedia, "urlopen", urlopen)
    assert module_wikipedia.interroger_api("Étang d'Engrenier") == {"query": {"pages": []}}
    assert requetes[0].get_header("User-agent") == USER_AGENT
    assert "titles=%C3%89tang+d%27Engrenier" in requetes[0].full_url


def erreur_http(code: int, retry_after: str | None = None) -> HTTPError:
    """Erreur HTTP, avec l'en-tête ``Retry-After`` si donné."""
    entetes = Message()
    if retry_after is not None:
        entetes["Retry-After"] = retry_after
    return HTTPError("https://fr.wikipedia.org/w/api.php", code, "erreur", entetes, None)


def api_qui_refuse(
    monkeypatch: pytest.MonkeyPatch, erreurs: list[HTTPError]
) -> tuple[list[float], list[Request]]:
    """L'API lève les erreurs données une à une, puis répond ; pauses et requêtes enregistrées."""
    pauses: list[float] = []
    requetes: list[Request] = []

    def urlopen(requete: Request, timeout: float) -> io.BytesIO:
        requetes.append(requete)
        if erreurs:
            raise erreurs.pop(0)
        return io.BytesIO(b'{"query": {"pages": []}}')

    monkeypatch.setattr(module_wikipedia, "urlopen", urlopen)
    monkeypatch.setattr(time, "sleep", pauses.append)
    return pauses, requetes


@pytest.mark.parametrize(
    ("retry_after", "attente"),
    [("3", 3.0), (None, WIKIPEDIA_ATTENTE_S), ("demain", WIKIPEDIA_ATTENTE_S)],
)
def test_trop_de_requetes_nouvel_essai_apres_l_attente(
    monkeypatch: pytest.MonkeyPatch, retry_after: str | None, attente: float
) -> None:
    pauses, requetes = api_qui_refuse(monkeypatch, [erreur_http(429, retry_after)])
    assert module_wikipedia.interroger_api("Citis") == {"query": {"pages": []}}
    assert pauses == [attente] and len(requetes) == 2


def test_trop_de_requetes_abandon_apres_le_dernier_essai(monkeypatch: pytest.MonkeyPatch) -> None:
    erreurs = [erreur_http(429) for _ in range(WIKIPEDIA_ESSAIS)]
    pauses, requetes = api_qui_refuse(monkeypatch, erreurs)
    with pytest.raises(HTTPError):
        module_wikipedia.interroger_api("Citis")
    assert len(requetes) == WIKIPEDIA_ESSAIS and len(pauses) == WIKIPEDIA_ESSAIS - 1


def test_autre_erreur_http_sans_nouvel_essai(monkeypatch: pytest.MonkeyPatch) -> None:
    pauses, requetes = api_qui_refuse(monkeypatch, [erreur_http(500)])
    with pytest.raises(HTTPError):
        module_wikipedia.interroger_api("Citis")
    assert pauses == [] and len(requetes) == 1


def test_seules_les_pages_admises_telechargees(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pauses: list[float] = []
    monkeypatch.setattr(time, "sleep", pauses.append)
    sources = ecrire_sources(
        tmp_path / "sources.csv",
        [
            ("wiki-engrenier", LIEN, "oui"),
            ("wiki-citis", LIEN.replace("%C3%89tang_d%27Engrenier", "Citis"), "oui"),
            ("wiki-refusee", LIEN.replace("%C3%89tang_d%27Engrenier", "Autre"), "non"),
            ("rolland1963", "https://www.persee.fr/doc/crai", "oui"),
        ],
    )
    api = ApiFactice({"Étang d'Engrenier": (42, PAGE), "Citis": (42, PAGE), "Autre": (42, PAGE)})
    corpus = tmp_path / "corpus"
    assert telecharger_tout(sources, corpus, api, pause_s=1.5) == (2, 2)
    assert api.appels == ["Étang d'Engrenier", "Citis"]
    assert pauses == [1.5]
    assert telecharger_tout(sources, corpus, api, pause_s=1.5) == (2, 2)
    assert len(api.appels) == 2 and pauses == [1.5]


def test_commande_sortie_en_erreur_si_page_manquante(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sources = ecrire_sources(tmp_path / "sources.csv", [("wiki-engrenier", LIEN, "oui")])
    corpus = tmp_path / "corpus"

    api_reseau(monkeypatch, 41)
    with pytest.raises(SystemExit) as sortie:
        module_wikipedia.main(["--sources", str(sources), "--corpus", str(corpus)])
    assert sortie.value.code == 1
    (corpus / "wiki-engrenier.txt").write_text("version citée\n", encoding="utf-8")
    module_wikipedia.main(["--sources", str(sources), "--corpus", str(corpus)])


# --- Vérification et mise à jour ---------------------------------------------------------------


def test_verifier_signale_les_pages_modifiees_sans_rien_ecrire(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pauses: list[float] = []
    monkeypatch.setattr(time, "sleep", pauses.append)
    absente = "https://fr.wikipedia.org/w/index.php?title=Absente&oldid=42"
    sources = ecrire_sources(
        tmp_path / "sources.csv",
        [("wiki-engrenier", LIEN, "oui"), ("wiki-citis", CITIS, "oui"), ("wiki-x", absente, "oui")],
    )
    avant = sources.read_bytes()
    api = ApiFactice({"Étang d'Engrenier": (43, PAGE), "Citis": (42, PAGE)})
    ecarts, non_lues = verifier(sources, api, pause_s=1.5)
    assert [(e.source_id, e.citee, e.courante.revid, e.courante.date) for e in ecarts] == [
        ("wiki-engrenier", 42, 43, DATE)
    ]
    assert ecarts[0].lien == lien_differences("Étang d'Engrenier", 42, 43)
    assert non_lues == ["wiki-x"]
    assert pauses == [1.5, 1.5]
    assert sources.read_bytes() == avant
    assert list(tmp_path.iterdir()) == [sources]


def test_afficher_ecarts(capsys: pytest.CaptureFixture[str]) -> None:
    afficher_ecarts([])
    assert capsys.readouterr().out == ""
    ecart = module_wikipedia.Ecart("wiki-engrenier", "Étang d'Engrenier", 42, Version(43, DATE, ""))
    afficher_ecarts([ecart])
    sortie = capsys.readouterr().out
    assert ecart.lien in sortie
    assert "python -m lidar_arch.rag.wikipedia --maj wiki-engrenier" in sortie


@pytest.mark.parametrize(
    ("remarque", "attendue"),
    [
        ("Version du 2026-02-13 (oldid de l'adresse) ; texte brut", f"Version du {DATE} (oldid de l'adresse) ; texte brut"),
        ("texte brut", f"Version du {DATE} ; texte brut"),
        ("", f"Version du {DATE}"),
    ],
)  # fmt: skip
def test_ligne_a_jour(remarque: str, attendue: str) -> None:
    ligne = [
        "wiki-engrenier",
        "t",
        "a",
        "2025",
        LIEN,
        "CC BY-SA 4.0",
        "oui",
        "à vérifier",
        "",
        remarque,
    ]
    nouvelle = ligne_a_jour(ligne, "Étang d'Engrenier", Version(43, DATE, ""), "2026-12-21")
    assert nouvelle == [
        "wiki-engrenier", "t", "a", "2026", lien_permanent("Étang d'Engrenier", 43),
        "CC BY-SA 4.0", "oui", "vérifiée", "2026-12-21", attendue,
    ]  # fmt: skip


def test_maj_reporte_la_version_courante_et_ecrit_le_texte(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pauses: list[float] = []
    monkeypatch.setattr(time, "sleep", pauses.append)
    sources = ecrire_sources(
        tmp_path / "sources.csv",
        [
            ("wiki-engrenier", LIEN, "oui"),
            ("rolland1963", "https://www.persee.fr/doc/crai", "oui"),
            ("wiki-citis", CITIS, "oui"),
        ],
        remarque="Version du 2026-02-13 ; texte brut, sections retirées",
    )
    avant = sources.read_text(encoding="utf-8").splitlines()
    api = ApiFactice({"Étang d'Engrenier": (43, PAGE), "Citis": (44, PAGE)})
    corpus = tmp_path / "corpus"
    ids = ["wiki-engrenier", "wiki-citis"]
    assert mettre_a_jour(sources, corpus, ids, api, "2026-12-21", pause_s=1.5) == 2
    assert pauses == [1.5]
    apres = sources.read_text(encoding="utf-8").splitlines()
    assert [apres[0], apres[2]] == [avant[0], avant[2]]
    registre = lire_sources(sources).set_index("id")
    assert titre_et_version(registre.loc["wiki-citis", "url"]) == ("Citis", 44)
    engrenier = registre.loc["wiki-engrenier"]
    assert titre_et_version(engrenier["url"]) == ("Étang d'Engrenier", 43)
    assert (engrenier["annee"], engrenier["verifiee_le"]) == (2026, "2026-12-21")
    assert engrenier["remarque"] == f"Version du {DATE} ; texte brut, sections retirées"
    assert (corpus / "wiki-engrenier.txt").read_text(encoding="utf-8") == sans_sections(PAGE)


def test_maj_ignore_les_autres_sources_et_les_pages_illisibles(tmp_path: Path) -> None:
    sources = ecrire_sources(
        tmp_path / "sources.csv",
        [
            ("wiki-engrenier", LIEN, "oui"),
            ("wiki-refusee", CITIS, "non"),
            ("rolland1963", "https://www.persee.fr/doc/crai", "oui"),
        ],
    )
    avant = sources.read_bytes()
    api = ApiFactice({})
    ids = ["wiki-refusee", "rolland1963", "inconnue", "wiki-engrenier"]
    assert mettre_a_jour(sources, tmp_path / "corpus", ids, api) == 0
    assert api.appels == ["Étang d'Engrenier"]
    assert sources.read_bytes() == avant


def test_commandes_verifier_et_maj(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    sources = ecrire_sources(tmp_path / "sources.csv", [("wiki-engrenier", LIEN, "oui")])
    options = ["--sources", str(sources), "--corpus", str(tmp_path / "corpus")]
    api_reseau(monkeypatch, 42)
    module_wikipedia.main([*options, "--verifier"])
    api_reseau(monkeypatch, 43)
    with pytest.raises(SystemExit) as sortie:
        module_wikipedia.main([*options, "--verifier"])
    assert sortie.value.code == 1
    assert "--maj wiki-engrenier" in capsys.readouterr().out
    module_wikipedia.main([*options, "--maj", "wiki-engrenier"])
    assert titre_et_version(lire_sources(sources)["url"][0])[1] == 43
    module_wikipedia.main([*options, "--verifier"])
    with pytest.raises(SystemExit):
        module_wikipedia.main([*options, "--maj", "inconnue"])


# --- Fichier versionné -------------------------------------------------------------------------


def test_pages_du_registre_citees_par_lien_permanent() -> None:
    pages = pages_wikipedia(lire_sources(RACINE / SOURCES_CSV))
    assert len(pages) > 0
    assert pages["id"].str.startswith("wiki-").all()
    assert (pages["licence"] == "CC BY-SA 4.0").all()
    assert (pages["auteur"] == "Contributeurs de Wikipédia").all()
    for url in pages["url"]:
        titre_et_version(url)
