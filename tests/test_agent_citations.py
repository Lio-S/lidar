"""Tests des citations de l'agent : sources rendues par les outils, contrôle, mise en forme."""

import json
from typing import Any

import pytest
from langchain_core.messages import HumanMessage, ToolMessage

from lidar_arch.agent.citations import (
    COORDONNEE,
    Reponse,
    SourceNumerotee,
    citations,
    mettre_en_forme,
    sources_des_outils,
    verifier,
)

ROLLAND = {"id": "rolland1963", "titre": "La stratigraphie", "auteur": "Henri Rolland",
           "annee": 1963, "url": "https://example.org/r", "licence": "CC BY-NC-SA 3.0",
           "statut": "vérifiée"}  # fmt: skip
BESSAC = {**ROLLAND, "id": "bessac1980", "auteur": "J.-C. Bessac", "titre": "Ornières",
          "annee": None, "statut": "à vérifier"}  # fmt: skip
CHAPELLE = {"id": "PA00081434", "nom": "Chapelle Saint-Blaise", "ensemble": "Saint-Blaise",
            "type": "chapelle", "debut": None, "fin": None, "periode_texte": None,
            "source": "Mérimée PA00081434", "confiance": "haute", "distance_m": 0.0}  # fmt: skip


def _resultat(contenu: Any, statut: str = "success") -> ToolMessage:
    """Résultat d'outil en JSON, comme le rend l'adaptateur."""
    return ToolMessage(content=json.dumps(contenu), tool_call_id="1", status=statut)


@pytest.fixture
def citables() -> dict[str, Any]:
    passages = {
        "passages": [
            {"source_id": "rolland1963", "pages": "p. 81-82", "texte": "…"},
            {"source_id": "rolland1963", "pages": "p. 85", "texte": "…"},
            {"source_id": "rolland1963", "pages": "p. 81-82", "texte": "…"},  # déjà lue
            {"source_id": "bessac1980", "pages": None, "texte": "…"},
        ],
        "sources": [ROLLAND, BESSAC],
    }
    messages = [
        HumanMessage("question"),
        _resultat(passages),
        _resultat({"dans_emprise": True, "sites": [CHAPELLE]}),
        _resultat({"id": "PA00081436", "nom": "x", "ensemble": "x", "source": "x"}, "error"),
        ToolMessage(content="texte brut", tool_call_id="2"),
    ]
    return dict(sources_des_outils(messages))


def test_sources_des_outils(citables: dict[str, Any]) -> None:
    assert list(citables) == ["rolland1963", "bessac1980", "PA00081434"]  # erreur ignorée
    rolland = citables["rolland1963"]
    assert rolland.citation == "Henri Rolland, La stratigraphie (1963), p. 81-82 ; p. 85"
    assert (rolland.licence, rolland.url, rolland.a_verifier) == (
        "CC BY-NC-SA 3.0",
        "https://example.org/r",
        False,
    )
    assert citables["bessac1980"].citation == "J.-C. Bessac, Ornières"  # sans année ni pages
    assert citables["bessac1980"].a_verifier
    chapelle = citables["PA00081434"]
    assert chapelle.citation == (
        "Fiche du site « Chapelle Saint-Blaise » (Saint-Blaise), d'après Mérimée PA00081434"
    )
    assert chapelle.licence is None


@pytest.mark.parametrize(
    ("texte", "coordonnee"),
    [
        ("x = 860496", True),
        ("860 496", True),  # six chiffres groupés par trois
        ("6 264 684", True),
        ("6264684,69", True),
        ("43.4182", True),  # degrés décimaux
        ("[PA00081434]", False),  # identifiant Mérimée
        ("abandonné en 1390", False),
        ("près de 300 tombes", False),
        ("1 200 m", False),
        ("12 000 ans", False),
    ],
)
def test_coordonnees(texte: str, coordonnee: bool) -> None:
    assert bool(COORDONNEE.search(texte)) is coordonnee


def test_citations_identifiants_et_parties_ignorees() -> None:
    texte = "A [rolland1963, p. 39]. B [x; y]. Voir [la notice](https://example.org)."
    assert [ids for _, ids in citations(texte)] == [["rolland1963"], ["x", "y"]]


def test_verifier_accepte(citables: dict[str, Any]) -> None:
    assert verifier("La chapelle est romane [PA00081434].", citables) == []


@pytest.mark.parametrize(
    ("brouillon", "debuts"),
    [
        ("  ", ["la réponse est vide"]),
        ("Sans citation.", ["aucune source citée"]),
        ("Le site [1] [rolland1963].", ["identifiants cités qu'aucun outil n'a rendus : [1]"]),
        ("Au point 860496 [PA00081434].", ["la réponse contient un nombre"]),
        ("Inventé [x].", ["identifiants cités qu'aucun outil n'a rendus : [x]", "aucune source"]),
    ],
)
def test_verifier_refuse(citables: dict[str, Any], brouillon: str, debuts: list[str]) -> None:
    problemes = verifier(brouillon, citables)
    assert len(problemes) == len(debuts)
    assert all(p.startswith(d) for p, d in zip(problemes, debuts, strict=True))


def test_mettre_en_forme_numerote_dans_l_ordre(citables: dict[str, Any]) -> None:
    reponse = mettre_en_forme(
        " A [rolland1963]. B [PA00081434; rolland1963, p. 39]. C [lien](https://e) [sic]. ",
        citables,
    )
    assert reponse.texte == "A [1]. B [2, 1]. C [lien](https://e) [sic]."  # inconnu : laissé
    assert [(s.numero, s.id) for s in reponse.sources] == [(1, "rolland1963"), (2, "PA00081434")]
    assert not reponse.refus


def test_markdown_licence_et_statut() -> None:
    source = SourceNumerotee(
        numero=1, id="b", citation="J.-C. Bessac, Ornières", licence="CC BY-NC-SA 3.0",
        url="https://example.org/b", a_verifier=True,
    )  # fmt: skip
    assert Reponse(texte="T [1].", sources=[source]).markdown() == (
        "T [1].\n\nSources :\n"
        "1. J.-C. Bessac, Ornières · CC BY-NC-SA 3.0 · https://example.org/b · à vérifier"
    )
    assert Reponse(texte="Refus.", refus=True).markdown() == "Refus."
