"""Embeddings des passages et des questions, par un modèle ouvert exécuté en local.

``Embedder`` est l'interface commune : l'indexation et la recherche reçoivent un embedder, ce qui
permet aux tests d'en fournir un sans télécharger de modèle. ``ModeleOuvert`` fait tourner
``EMBEDDING_MODELE`` sur processeur (ONNX, sans PyTorch) : le même modèle sert à l'indexation, sur la
machine de développement, et aux questions des visiteurs, sur Streamlit Community Cloud
(``DECISIONS.md``, « Recherche RAG »). Il est téléchargé au premier usage dans ``MODELES_DIR``.
"""

from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

import numpy as np
import numpy.typing as npt
from fastembed import TextEmbedding
from fastembed.common.model_description import ModelSource, PoolingType

from lidar_arch.constants import (
    EMBEDDING_DIM,
    EMBEDDING_LOT,
    EMBEDDING_MODELE,
    EMBEDDING_ONNX,
    EMBEDDING_PREFIXES,
    MODELES_DIR,
)

Vecteurs = npt.NDArray[np.float32]


class Embedder(Protocol):
    """Transforme passages et questions en vecteurs normalisés de dimension ``EMBEDDING_DIM``."""

    modele: str

    def passages(self, textes: Sequence[str]) -> Vecteurs:
        """Vecteurs des passages, une ligne par passage, dans l'ordre."""
        ...

    def question(self, texte: str) -> Vecteurs:
        """Vecteur d'une question (une dimension)."""
        ...


def declarer(modele: str) -> None:
    """Déclare à fastembed un modèle absent de son catalogue : export ONNX de son dépôt Hugging Face."""
    if modele not in {
        description["model"] for description in TextEmbedding.list_supported_models()
    }:
        TextEmbedding.add_custom_model(
            model=modele,
            pooling=PoolingType.MEAN,
            normalization=True,
            sources=ModelSource(hf=modele),
            dim=EMBEDDING_DIM,
            model_file=EMBEDDING_ONNX,
        )


class ModeleOuvert:
    """Modèle d'embeddings ouvert, préfixes « question » et « passage » ajoutés au texte.

    Parameters
    ----------
    modele : str
        Dépôt Hugging Face du modèle.
    dossier : Path
        Cache des modèles téléchargés (hors Git).
    fils : int | None
        Fils de calcul ; par défaut, tous les cœurs.
    """

    def __init__(
        self, modele: str = EMBEDDING_MODELE, dossier: Path = MODELES_DIR, fils: int | None = None
    ) -> None:
        declarer(modele)
        self.modele = modele
        self._question, self._passage = EMBEDDING_PREFIXES
        self._onnx = TextEmbedding(modele, cache_dir=str(dossier), threads=fils)

    def _vecteurs(self, textes: list[str]) -> Vecteurs:
        if not textes:
            return np.zeros((0, EMBEDDING_DIM), dtype=np.float32)
        v = np.asarray(list(self._onnx.embed(textes, batch_size=EMBEDDING_LOT)), dtype=np.float32)
        if v.shape != (len(textes), EMBEDDING_DIM):
            raise ValueError(
                f"{self.modele} : vecteurs {v.shape}, attendus {(len(textes), EMBEDDING_DIM)}"
            )
        normes: Vecteurs = np.linalg.norm(v, axis=1, keepdims=True)
        return v / normes

    def passages(self, textes: Sequence[str]) -> Vecteurs:
        """Vecteurs des passages, une ligne par passage, dans l'ordre."""
        return self._vecteurs([self._passage + texte for texte in textes])

    def question(self, texte: str) -> Vecteurs:
        """Vecteur d'une question (une dimension)."""
        vecteur: Vecteurs = self._vecteurs([self._question + texte])[0]
        return vecteur
