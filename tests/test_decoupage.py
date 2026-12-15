"""Tests du découpage des textes du corpus en passages (lidar_arch.rag.decoupage)."""

from pathlib import Path

from lidar_arch.constants import PASSAGE_CIBLE, PASSAGE_MAX, RECOUVREMENT
from lidar_arch.rag.decoupage import (
    Page,
    decalage,
    decouper,
    lire_document,
    nettoyer,
    pages_du_document,
    pagination,
)

COUVERTURE = (
    "Revue\nCiter ce document / Cite this document :\nAuteur. Titre. In: Revue, 1963. pp. 81-83;"
)


def _phrases(n: int, debut: int = 0) -> str:
    """n phrases distinctes d'environ 60 caractères."""
    return " ".join(
        f"La phrase numéro {i} décrit le rempart et la tour du plateau."
        for i in range(debut, debut + n)
    )


def test_pagination_lue_sur_la_couverture() -> None:
    assert pagination(COUVERTURE) == (81, 83)
    assert pagination("Archéologie médiévale, p. 313-316") == (313, 316)
    assert pagination("Sans pagination") is None


def test_couverture_retiree_pages_imprimees_et_entetes() -> None:
    textes = [
        COUVERTURE,
        "LA STRATIGRAPHIE DE SAINT-BLAISE 81\nPremier texte.",
        "82 COMPTES RENDUS DE L'ACADÉMIE\nDeuxième texte.",
        "LA STRATIGRAPHIE DE SAINT-BLAISE 83\nTroisième texte.",
    ]
    pages = pages_du_document(textes)
    assert [(p.numero, p.imprimee, p.texte) for p in pages] == [
        (2, 81, "Premier texte."),
        (3, 82, "Deuxième texte."),
        (4, 83, "Troisième texte."),
    ]


def test_decalage_vote_quand_une_page_est_en_trop() -> None:
    # Page de résumé ajoutée : 4 pages de contenu pour 3 pages imprimées
    pages = [
        (2, "Résumé\nTexte."),
        (3, "TITRE\nTexte."),
        (4, "82 AUTEUR\nTexte."),
        (5, "TITRE 83\nTexte."),
    ]
    assert decalage(pages, (81, 83)) == 78


def test_decalage_par_le_nombre_de_pages_sinon_inconnu() -> None:
    sans_entete = [(2, "Texte."), (3, "Texte."), (4, "Texte.")]
    assert decalage(sans_entete, (81, 83)) == 79
    assert decalage(sans_entete, (81, 90)) is None
    # Un seul en-tête lu : pas assez pour voter, et le nombre de pages ne concorde pas
    assert decalage([(2, "Texte."), (3, "82 AUTEUR\nTexte.")], (81, 90)) is None


def test_document_sans_couverture_garde_ses_lignes() -> None:
    pages = pages_du_document(["TITRE 12\nTexte.", "Suite."])
    assert [(p.numero, p.imprimee, p.texte) for p in pages] == [
        (1, None, "TITRE 12 Texte."),
        (2, None, "Suite."),
    ]


def test_nettoyer_recolle_les_mots_coupes() -> None:
    assert nettoyer("les fortifi-\ncations de l'oppidum") == "les fortifications de l'oppidum"
    assert nettoyer("à Saint-\nBlaise") == "à Saint-Blaise"
    assert nettoyer("ﬁn  du   107ᵉ\nsiècle") == "fin du 107e siècle"


def test_passages_de_phrases_entieres_avec_recouvrement() -> None:
    pages = [Page(2, 81, _phrases(30)), Page(3, 82, _phrases(30, 30))]
    passages = decouper(pages)
    assert len(passages) > 2
    assert [p.rang for p in passages] == list(range(len(passages)))
    for p in passages:
        assert p.texte.startswith("La phrase") and p.texte.endswith(".")
        assert len(p.texte) <= PASSAGE_CIBLE + PASSAGE_MAX
    # Toutes les phrases sont reprises, et chaque passage reprend la fin du précédent
    for i in range(60):
        assert any(f"numéro {i} " in p.texte for p in passages)
    for avant, apres in zip(passages, passages[1:], strict=False):
        reprise = apres.texte.split(". ")[0] + "."
        assert len(reprise) <= RECOUVREMENT and reprise in avant.texte


def test_passage_a_cheval_sur_deux_pages() -> None:
    passages = decouper([Page(2, 81, "Une phrase qui commence"), Page(3, 82, "et finit ici.")])
    assert len(passages) == 1
    p = passages[0]
    assert (p.page_debut, p.page_fin, p.imprimee_debut, p.imprimee_fin) == (2, 3, 81, 82)
    assert p.texte == "Une phrase qui commence et finit ici."


def test_phrase_trop_longue_coupee_entre_deux_mots() -> None:
    passages = decouper([Page(1, None, " ".join(["mot"] * 2000))])
    assert len(passages) > 1
    assert all(len(p.texte) <= PASSAGE_MAX and not p.texte.startswith(" ") for p in passages)


def test_dernier_passage_trop_court_rattache() -> None:
    longue = " ".join(["mot"] * 320) + "."  # une phrase de plus de PASSAGE_CIBLE caractères
    passages = decouper([Page(1, None, f"{longue} Fin.")])
    assert len(passages) == 1 and passages[0].texte.endswith("mot. Fin.")


def test_rien_a_decouper() -> None:
    assert decouper([]) == []
    assert decouper([Page(1, None, "")]) == []


def test_fichier_texte(tmp_path: Path) -> None:
    chemin = tmp_path / "notice2000.txt"
    chemin.write_text("Notice de fouille.\nDeux lignes.", encoding="utf-8")
    assert lire_document(chemin) == [Page(None, None, "Notice de fouille. Deux lignes.")]
