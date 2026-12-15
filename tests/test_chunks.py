"""Tests de la table `chunks`, des embeddings et de la recherche RAG.

Un embedder factice (sac de mots haché) remplace le modèle d'embeddings, et fastembed est imité :
aucun modèle téléchargé, aucun appel réseau sauf l'installation de l'extension `fts` de DuckDB.
"""

import zlib
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd
import pytest

from lidar_arch.constants import EMBEDDING_DIM, EMBEDDING_PREFIXES
from lidar_arch.db import chunks as module_chunks
from lidar_arch.db.chunks import empreinte, passages_du_corpus, populate_chunks
from lidar_arch.db.images import SOURCES_COLONNES, inserer
from lidar_arch.db.schema import init_db
from lidar_arch.rag import embeddings as module_embeddings
from lidar_arch.rag import recherche as module_recherche
from lidar_arch.rag.embeddings import ModeleOuvert, Vecteurs
from lidar_arch.rag.recherche import RESULTATS_COLONNES, fusion_rrf, pages, rechercher

REMPART = "Le rempart hellénistique entoure la ville basse. Ses tours carrées gardent la porte principale."
NECROPOLE = "La nécropole rupestre compte des tombes taillées dans la roche. Elles datent du haut Moyen Âge."
ETANG = "L'étang de Lavalduc baigne le pied des falaises. Son niveau a beaucoup varié."
PRIVE = "Texte sous droits : le rempart ne doit jamais apparaître dans l'index."


class EmbedderLocal:
    """Sac de mots haché, normalisé : des textes qui partagent des mots sont proches."""

    def __init__(self, modele: str = "local") -> None:
        self.modele = modele
        self.textes: list[str] = []

    def passages(self, textes: Sequence[str]) -> Vecteurs:
        self.textes += list(textes)
        vecteurs = np.zeros((len(textes), EMBEDDING_DIM), dtype=np.float32)
        for i, texte in enumerate(textes):
            for mot in texte.lower().split():
                vecteurs[i, zlib.crc32(mot.strip(".,:;'").encode()) % EMBEDDING_DIM] += 1.0
        normes = np.maximum(np.linalg.norm(vecteurs, axis=1, keepdims=True), 1e-9)
        unitaires: Vecteurs = vecteurs / normes
        return unitaires

    def question(self, texte: str) -> Vecteurs:
        vecteur: Vecteurs = self.passages([texte])[0]
        return vecteur


def _source(identifiant: str, corpus: str) -> list[str]:
    return [identifiant, f"Titre {identifiant}", "A. Auteur", "2001", f"https://example.org/{identifiant}",
            "CC BY-NC-SA 3.0", corpus, "à vérifier", "", ""]  # fmt: skip


@pytest.fixture
def corpus(tmp_path: Path) -> Path:
    """Dossier : trois textes admis, un texte sous droits, un fichier hors registre."""
    dossier = tmp_path / "corpus"
    dossier.mkdir()
    for nom, texte in [("rempart2001", REMPART), ("necropole2001", NECROPOLE), ("etang2001", ETANG),
                       ("prive2001", PRIVE), ("inconnu", REMPART)]:  # fmt: skip
        (dossier / f"{nom}.txt").write_text(texte, encoding="utf-8")
    return dossier


@pytest.fixture
def db(tmp_path: Path) -> Path:
    """Base avec quatre textes admis (dont un sans fichier) et un texte sous droits."""
    chemin = tmp_path / "test.duckdb"
    lignes = [
        _source(i, "oui") for i in ("rempart2001", "necropole2001", "etang2001", "absent2001")
    ]
    sources = pd.DataFrame([*lignes, _source("prive2001", "non")], columns=list(SOURCES_COLONNES))
    sources["corpus"] = sources["corpus"].map({"oui": True, "non": False})
    conn = init_db(chemin)
    inserer(conn, "sources", sources.replace({"": None}).astype({"annee": "Int64"}))
    conn.close()
    return chemin


def _lire(chemin: Path, sql: str) -> list[tuple[Any, ...]]:
    conn = duckdb.connect(str(chemin), read_only=True)
    try:
        return conn.execute(sql).fetchall()
    finally:
        conn.close()


def test_seuls_les_textes_admis_sont_lus(db: Path, corpus: Path) -> None:
    conn = duckdb.connect(str(db))
    passages, absents = passages_du_corpus(conn, corpus)
    conn.close()
    assert sorted(passages["source_id"].unique()) == ["etang2001", "necropole2001", "rempart2001"]
    assert absents == ["absent2001"]
    assert passages.loc[passages["source_id"] == "rempart2001", "id"].tolist() == [
        "rempart2001:0000"
    ]


def test_table_remplie_avec_embeddings_et_index(db: Path, corpus: Path) -> None:
    embedder = EmbedderLocal()
    assert populate_chunks(db, corpus, embedder) == 3
    lignes = _lire(
        db, "SELECT id, modele, len(embedding), empreinte, texte FROM chunks ORDER BY id"
    )
    assert [ligne[:3] for ligne in lignes] == [
        ("etang2001:0000", "local", EMBEDDING_DIM),
        ("necropole2001:0000", "local", EMBEDDING_DIM),
        ("rempart2001:0000", "local", EMBEDDING_DIM),
    ]
    assert all(ligne[3] == empreinte(ligne[4]) for ligne in lignes)
    assert PRIVE not in embedder.textes


def test_embeddings_repris_si_le_texte_ne_change_pas(db: Path, corpus: Path) -> None:
    populate_chunks(db, corpus, EmbedderLocal())
    (corpus / "etang2001.txt").write_text(ETANG + " Il a été vidé en 1969.", encoding="utf-8")
    second = EmbedderLocal()
    populate_chunks(db, corpus, second)
    assert len(second.textes) == 1 and second.textes[0].startswith("L'étang")
    # Un autre modèle : tout est recalculé
    autre = EmbedderLocal("autre")
    populate_chunks(db, corpus, autre)
    assert len(autre.textes) == 3


def test_table_recreee_si_la_dimension_change(db: Path, corpus: Path) -> None:
    conn = duckdb.connect(str(db))
    conn.execute("DROP TABLE chunks")
    conn.execute("CREATE TABLE chunks (id VARCHAR, embedding FLOAT[8])")  # ancien modèle
    conn.close()
    populate_chunks(db, corpus, EmbedderLocal())
    assert _lire(db, "SELECT DISTINCT len(embedding) FROM chunks") == [(EMBEDDING_DIM,)]


def test_texte_retire_du_dossier(db: Path, corpus: Path) -> None:
    populate_chunks(db, corpus, EmbedderLocal())
    (corpus / "necropole2001.txt").unlink()
    populate_chunks(db, corpus, EmbedderLocal())
    assert _lire(db, "SELECT DISTINCT source_id FROM chunks ORDER BY 1") == [
        ("etang2001",),
        ("rempart2001",),
    ]


@pytest.fixture
def base_indexee(db: Path, corpus: Path) -> Iterator[duckdb.DuckDBPyConnection]:
    populate_chunks(db, corpus, EmbedderLocal())
    conn = duckdb.connect(str(db), read_only=True)
    yield conn
    conn.close()


@pytest.mark.parametrize(
    ("question", "attendu"),
    [
        ("remparts", "rempart2001:0000"),  # pluriel → même racine
        ("necropoles", "necropole2001:0000"),  # sans accent
        ("l'étang", "etang2001:0000"),
    ],
)
def test_plein_texte_en_francais(
    base_indexee: duckdb.DuckDBPyConnection, question: str, attendu: str
) -> None:
    assert module_recherche.plein_texte(base_indexee, question)[0] == attendu


def test_aucun_mot_commun(base_indexee: duckdb.DuckDBPyConnection) -> None:
    assert module_recherche.plein_texte(base_indexee, "aqueduc") == []


def test_vectorielle(base_indexee: duckdb.DuckDBPyConnection) -> None:
    vecteur = EmbedderLocal().question("tombes taillées dans la roche")
    assert module_recherche.vectorielle(base_indexee, vecteur)[0] == "necropole2001:0000"


def test_fusion_rrf() -> None:
    fusion = fusion_rrf([["a", "b", "c"], ["b", "d"]], k=60)
    assert [identifiant for identifiant, _ in fusion] == ["b", "a", "d", "c"]
    assert fusion[0][1] == pytest.approx(1 / 62 + 1 / 61)


def test_rechercher_rend_la_source_et_la_licence(base_indexee: duckdb.DuckDBPyConnection) -> None:
    resultats = rechercher(base_indexee, "Les tours du rempart", EmbedderLocal(), n=2)
    assert list(resultats.columns) == list(RESULTATS_COLONNES)
    assert resultats["id"].iloc[0] == "rempart2001:0000"
    assert len(resultats) == 2 and resultats["score"].is_monotonic_decreasing
    assert resultats["licence"].iloc[0] == "CC BY-NC-SA 3.0"
    assert resultats["url"].iloc[0] == "https://example.org/rempart2001"
    assert not resultats["texte"].str.contains("droits").any()


def test_pages_d_un_resultat() -> None:
    imprimee = pd.Series({"imprimee_debut": 81, "imprimee_fin": 82, "page_debut": 2, "page_fin": 3})
    assert pages(imprimee) == "p. 81-82"
    fichier = pd.Series(
        {"imprimee_debut": pd.NA, "imprimee_fin": pd.NA, "page_debut": 4, "page_fin": 4}
    )
    assert pages(fichier) == "page du fichier 4"
    texte_brut = pd.Series(
        {"imprimee_debut": pd.NA, "imprimee_fin": pd.NA, "page_debut": pd.NA, "page_fin": pd.NA}
    )
    assert pages(texte_brut) == ""


def test_commandes(
    db: Path, corpus: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for module in (module_chunks, module_recherche):
        monkeypatch.setattr(module, "ModeleOuvert", EmbedderLocal)
    module_chunks.main(["--corpus", str(corpus), "--db", str(db)])
    module_recherche.main(["nécropole rupestre", "-n", "1", "--db", str(db)])
    sortie = capsys.readouterr().out
    assert (
        "Titre necropole2001" in sortie
        and "CC BY-NC-SA 3.0" in sortie
        and "page du fichier" not in sortie
    )
    assert "Titre necropole2001 (2001)\n" in sortie


class _OnnxFactice:
    """Imite `fastembed.TextEmbedding` : catalogue, modèles déclarés, vecteurs de norme 2."""

    catalogue = [{"model": "catalogue/modele"}]
    declares: list[str] = []

    def __init__(self, modele: str, cache_dir: str, threads: int | None) -> None:
        self.textes: list[str] = []
        self.dimension = EMBEDDING_DIM

    @classmethod
    def list_supported_models(cls) -> list[dict[str, str]]:
        return cls.catalogue + [{"model": m} for m in cls.declares]

    @classmethod
    def add_custom_model(cls, model: str, **_: Any) -> None:
        cls.declares.append(model)

    def embed(self, textes: list[str], batch_size: int) -> Iterator[Vecteurs]:
        self.textes += textes
        return iter(np.full((len(textes), self.dimension), 2.0, dtype=np.float32))


@pytest.fixture
def onnx(monkeypatch: pytest.MonkeyPatch) -> type[_OnnxFactice]:
    monkeypatch.setattr(module_embeddings, "TextEmbedding", _OnnxFactice)
    monkeypatch.setattr(_OnnxFactice, "declares", [])
    return _OnnxFactice


def test_modele_ouvert_prefixes_et_normes(onnx: type[_OnnxFactice], tmp_path: Path) -> None:
    modele = ModeleOuvert("depot/modele", tmp_path)
    passages = modele.passages(["un", "deux"])
    question = modele.question("trois")
    question_prefixe, passage_prefixe = EMBEDDING_PREFIXES
    assert modele._onnx.textes == [  # type: ignore[attr-defined]
        passage_prefixe + "un",
        passage_prefixe + "deux",
        question_prefixe + "trois",
    ]
    assert passages.shape == (2, EMBEDDING_DIM) and question.shape == (EMBEDDING_DIM,)
    assert np.allclose(np.linalg.norm(passages, axis=1), 1.0)
    assert modele.passages([]).shape == (0, EMBEDDING_DIM)
    # Déclaré une seule fois, même avec deux instances ; un modèle du catalogue ne l'est pas
    ModeleOuvert("depot/modele", tmp_path)
    ModeleOuvert("catalogue/modele", tmp_path)
    assert onnx.declares == ["depot/modele"]


def test_modele_ouvert_dimension_inattendue(onnx: type[_OnnxFactice], tmp_path: Path) -> None:
    modele = ModeleOuvert("depot/modele", tmp_path)
    modele._onnx.dimension = 8  # type: ignore[attr-defined]
    with pytest.raises(ValueError, match="attendus"):
        modele.passages(["texte"])
