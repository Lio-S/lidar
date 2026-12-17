"""Tests du graphe de l'agent, avec un modèle à scénario et des outils factices (sans Ollama)."""

from collections.abc import Sequence
from typing import Any, cast

import anyio
import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import BaseTool

from lidar_arch.agent.graphe import (
    QUESTION_CLIC,
    REDIGER_SANS_OUTIL,
    REFUS_CONTROLE,
    REFUS_HORS_SUJET,
    REFUS_SANS_SOURCE,
    EtatAgent,
    Point,
    appels_ecrits_en_texte,
    construire_graphe,
    entree,
    sujet_de_recherche,
)
from lidar_arch.constants import AGENT_ETAPES_MAX, AGENT_SITES_RECHERCHES
from tests.factices import ModeleScenario, OutilFactice, appel, scenario

ROLLAND = {"id": "rolland1963", "titre": "La stratigraphie", "auteur": "Henri Rolland",
           "annee": 1963, "url": "https://example.org/r", "licence": "CC BY-NC-SA 3.0",
           "statut": "vérifiée"}  # fmt: skip
PASSAGES = {"passages": [{"source_id": "rolland1963", "pages": "p. 81", "texte": "…"}],
            "sources": [ROLLAND]}  # fmt: skip
CHAPELLE = {"id": "PA00081434", "nom": "Chapelle Saint-Blaise", "ensemble": "Saint-Blaise",
            "type": "chapelle", "debut": None, "fin": None, "periode_texte": None,
            "source": "Mérimée PA00081434", "confiance": "haute", "distance_m": 0.0}  # fmt: skip
BDTOPO = {**ROLLAND, "id": "ign-bdtopo", "auteur": "IGN", "titre": "BD TOPO"}


class Outils:
    """Outils factices de l'agent, chacun avec sa réponse."""

    def __init__(self, sites: list[dict[str, Any]] | None = None, passages: Any = None) -> None:
        self.passages = OutilFactice(
            "chercher_passages", PASSAGES if passages is None else passages
        )
        self.autour = OutilFactice("sites_autour", {"dans_emprise": True, "sites": sites or []})
        self.ign = OutilFactice("objets_ign_autour", {"objets": [], "source": BDTOPO})
        self.fiche = OutilFactice("fiche_site", CHAPELLE)

    def liste(self) -> Sequence[BaseTool]:
        return [o.outil() for o in (self.passages, self.autour, self.ign, self.fiche)]


def _lancer(modele: ModeleScenario, outils: Outils, etat: EtatAgent) -> EtatAgent:
    """Construit le graphe et le lance jusqu'à la réponse."""
    graphe = construire_graphe(modele, outils.liste())
    return cast(EtatAgent, anyio.run(graphe.ainvoke, etat))


def test_question_passages_cherches_puis_reponse_sourcee() -> None:
    outils, modele = Outils(), scenario("Le rempart est hellénistique [rolland1963].")
    etat = _lancer(modele, outils, entree("Que sait-on du rempart ?"))
    assert outils.passages.appels == [{"question": "Que sait-on du rempart ?"}]
    assert any(isinstance(m, ToolMessage) for m in modele.vus[0])  # passages lus avant de rédiger
    reponse = etat["reponse"]
    assert reponse is not None and not reponse.refus
    assert reponse.texte == "Le rempart est hellénistique [1]."
    assert [s.id for s in reponse.sources] == ["rolland1963"]
    assert (etat["etapes"], etat["essais"]) == (1, 0)


def test_clic_outils_du_point_puis_passages_des_sites_proches() -> None:
    sites = [{**CHAPELLE, "nom": f"Site {i}"} for i in range(AGENT_SITES_RECHERCHES + 1)]
    outils, modele = Outils(sites=sites), scenario("La chapelle [PA00081434].")
    etat = _lancer(modele, outils, entree(point=Point(1.0, 2.0, 50.0)))
    assert outils.autour.appels == outils.ign.appels == [{"x": 1.0, "y": 2.0, "rayon_m": 50.0}]
    noms = " ; ".join(f"Site {i}" for i in range(AGENT_SITES_RECHERCHES))
    assert outils.passages.appels == [{"question": noms}]  # les plus proches seulement
    assert etat["messages"][1].text == QUESTION_CLIC.format(rayon="50")
    assert etat["reponse"] is not None and etat["reponse"].texte == "La chapelle [1]."


def test_clic_sans_site_ne_cherche_pas_de_passages() -> None:
    outils, modele = (
        Outils(),
        scenario("Aucun site connu ici ; l'IGN ne cartographie rien [ign-bdtopo]."),
    )
    etat = _lancer(modele, outils, entree(point=Point(1.0, 2.0)))
    assert outils.passages.appels == []
    assert etat["reponse"] is not None and [s.id for s in etat["reponse"].sources] == ["ign-bdtopo"]


def test_appel_ecrit_en_texte_execute() -> None:
    outils = Outils()
    modele = scenario('fiche_site[ARGS]{"site_id": "PA00081434"}', "La chapelle [PA00081434].")
    etat = _lancer(modele, outils, entree("La chapelle ?"))
    assert outils.fiche.appels == [{"site_id": "PA00081434"}]
    assert etat["etapes"] == 2
    assert etat["reponse"] is not None and not etat["reponse"].refus


def test_reecriture_demandee_puis_reponse() -> None:
    outils, modele = Outils(), scenario("Sans source.", "Avec source [rolland1963].")
    etat = _lancer(modele, outils, entree("Le rempart ?"))
    consigne = modele.vus[1][-1]
    assert isinstance(consigne, HumanMessage)
    assert consigne.text.startswith("Contrôle automatique de ta réponse : aucune source citée")
    assert etat["essais"] == 1
    assert etat["reponse"] is not None and etat["reponse"].texte == "Avec source [1]."


def test_refus_apres_reecriture() -> None:
    etat = _lancer(scenario("Sans source.", "Toujours sans."), Outils(), entree("Le rempart ?"))
    assert etat["reponse"] is not None
    assert (etat["reponse"].texte, etat["reponse"].refus) == (REFUS_CONTROLE, True)


def test_hors_sujet() -> None:
    etat = _lancer(scenario("[HORS_SUJET]"), Outils(), entree("Quel temps fait-il ?"))
    assert etat["reponse"] is not None
    assert (etat["reponse"].texte, etat["reponse"].refus) == (REFUS_HORS_SUJET, True)


def test_aucune_source_rendue_refus() -> None:
    outils = Outils(passages={"passages": [], "sources": []})
    etat = _lancer(scenario("Réponse inventée [x]."), outils, entree("Le rempart ?"))
    assert etat["reponse"] is not None and etat["reponse"].texte == REFUS_SANS_SOURCE


def test_au_dela_des_etapes_le_modele_redige_sans_outil() -> None:
    appels = [appel("fiche_site", site_id="PA00081434") for _ in range(AGENT_ETAPES_MAX)]
    outils, modele = Outils(), scenario(*appels, "Fin [PA00081434].")
    etat = _lancer(modele, outils, entree("La chapelle ?"))
    assert len(outils.fiche.appels) == AGENT_ETAPES_MAX
    assert modele.vus[-1][-1].text == REDIGER_SANS_OUTIL
    assert etat["reponse"] is not None and etat["reponse"].texte == "Fin [1]."


def test_entree() -> None:
    etat = entree("  Le rempart ?  ", instructions="Coordonnées en Lambert 93.")
    systeme, question = etat["messages"]
    assert isinstance(systeme, SystemMessage) and systeme.text.endswith(
        "Coordonnées en Lambert 93."
    )
    assert question.text == "Le rempart ?"
    assert (etat["point"], etat["recherche_faite"], etat["reponse"]) == (None, False, None)
    with pytest.raises(ValueError, match="question ou un point"):
        entree(" ")


@pytest.mark.parametrize(
    ("texte", "attendus"),
    [
        ('[TOOL_CALLS]fiche_site[ARGS]{"site_id": "A"}', [("fiche_site", {"site_id": "A"})]),
        (
            'fiche_site[ARGS]{"site_id": "A"}\nfiche_site[ARGS]{"site_id": "B"} ',
            [("fiche_site", {"site_id": "A"}), ("fiche_site", {"site_id": "B"})],
        ),  # fmt: skip
        ("inconnu[ARGS]{}", None),  # outil non proposé
        ("Voici : fiche_site[ARGS]{}", None),  # texte avant l'appel
        ("fiche_site[ARGS]{invalide", None),  # JSON invalide
        ("fiche_site[ARGS][1, 2]", None),  # arguments qui ne sont pas un objet
        ("", None),
    ],
)
def test_appels_ecrits_en_texte(texte: str, attendus: list[tuple[str, Any]] | None) -> None:
    message = AIMessage(content=texte)
    rendu = appels_ecrits_en_texte(message, {"fiche_site"})
    if attendus is None:
        assert rendu is message
    else:
        assert rendu.content == ""
        assert [(c["name"], c["args"]) for c in rendu.tool_calls] == attendus


def test_appels_ecrits_en_texte_message_deja_outille() -> None:
    message = appel("fiche_site", site_id="A")
    assert appels_ecrits_en_texte(message, {"fiche_site"}) is message


def test_sujet_de_recherche() -> None:
    question = [HumanMessage("Le rempart ?")]
    assert sujet_de_recherche(question) == "Le rempart ?"
    clic = ToolMessage(content='{"sites": [{"nom": "A"}, {"nom": "B"}]}', name="sites_autour",
                       tool_call_id="1")  # fmt: skip
    assert sujet_de_recherche([*question, clic]) == "A ; B"
    illisible = ToolMessage(content="erreur", name="sites_autour", tool_call_id="1")
    assert sujet_de_recherche([*question, illisible]) == ""
