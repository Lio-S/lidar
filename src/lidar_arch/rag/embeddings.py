"""Embeddings des passages et des questions, par un modèle ouvert exécuté en local.

``Embedder`` est l'interface commune : l'indexation et la recherche reçoivent un embedder, ce qui
permet aux tests d'en fournir un sans télécharger de modèle. ``ModeleOuvert`` fait tourner
``EMBEDDING_MODELE`` sur processeur (ONNX, sans PyTorch) : le même modèle sert à l'indexation et aux
questions posées à l'agent, sur le poste (``DECISIONS.md``, « Recherche RAG », « Vitrine : montage
mixte »). Il est téléchargé au premier usage dans ``MODELES_DIR``.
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
        """Calcule les vecteurs des passages, une ligne par passage, dans l'ordre.

        Parameters
        ----------
        textes : Sequence[str]
            Textes des passages.

        Returns
        -------
        Vecteurs
            Tableau (nombre de passages, ``EMBEDDING_DIM``) de vecteurs de norme 1.
        """
        ...

    def question(self, texte: str) -> Vecteurs:
        """Calcule le vecteur d'une question (tableau à une dimension).

        Parameters
        ----------
        texte : str
            Question.

        Returns
        -------
        Vecteurs
            Vecteur de norme 1, de dimension ``EMBEDDING_DIM``.
        """
        ...


def declarer(modele: str) -> None:
    """Déclare à fastembed un modèle absent de son catalogue, à partir de son export ONNX.

    fastembed ne charge que les modèles de sa liste : celui-ci y est ajouté avec ses réglages
    (moyenne des vecteurs de mots, normalisation, dimension, fichier ONNX du dépôt Hugging Face).

    Parameters
    ----------
    modele : str
        Dépôt Hugging Face du modèle (export ONNX).
    """
    # Rien à faire si le modèle est déjà dans le catalogue, ou déjà déclaré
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
    """Calcule les embeddings avec un modèle ouvert, en préfixant chaque texte par son rôle.

    Les modèles E5 sont entraînés avec « query: » devant une question et « passage: » devant un
    passage (``EMBEDDING_PREFIXES``) : sans ces préfixes, questions et passages se comparent moins
    bien.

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
        """Déclare le modèle s'il le faut et le charge ; il est téléchargé au premier usage."""
        declarer(modele)
        self.modele = modele
        self._question, self._passage = EMBEDDING_PREFIXES
        self._onnx = TextEmbedding(modele, cache_dir=str(dossier), threads=fils)

    def _vecteurs(self, textes: list[str]) -> Vecteurs:
        """Calcule des vecteurs de norme 1, une ligne par texte (préfixes déjà ajoutés).

        Parameters
        ----------
        textes : list[str]
            Textes préfixés par leur rôle.

        Returns
        -------
        Vecteurs
            Tableau (nombre de textes, ``EMBEDDING_DIM``) ; vide mais de la bonne largeur
            sans texte.

        Raises
        ------
        ValueError
            Si les vecteurs n'ont pas la dimension attendue (autre modèle).
        """
        # Aucun texte : tableau vide, mais de la bonne largeur
        if not textes:
            return np.zeros((0, EMBEDDING_DIM), dtype=np.float32)
        v = np.asarray(list(self._onnx.embed(textes, batch_size=EMBEDDING_LOT)), dtype=np.float32)
        # Contrôle : un autre modèle donnerait une autre dimension
        if v.shape != (len(textes), EMBEDDING_DIM):
            raise ValueError(
                f"{self.modele} : vecteurs {v.shape}, attendus {(len(textes), EMBEDDING_DIM)}"
            )
        # Norme 1 : le produit scalaire de deux vecteurs est alors leur similarité cosinus
        normes: Vecteurs = np.linalg.norm(v, axis=1, keepdims=True)
        return v / normes

    def passages(self, textes: Sequence[str]) -> Vecteurs:
        """Calcule les vecteurs des passages, une ligne par passage, dans l'ordre.

        Parameters
        ----------
        textes : Sequence[str]
            Textes des passages.

        Returns
        -------
        Vecteurs
            Tableau (nombre de passages, ``EMBEDDING_DIM``) de vecteurs de norme 1.
        """
        return self._vecteurs([self._passage + texte for texte in textes])

    def question(self, texte: str) -> Vecteurs:
        """Calcule le vecteur d'une question (tableau à une dimension).

        Parameters
        ----------
        texte : str
            Question.

        Returns
        -------
        Vecteurs
            Vecteur de norme 1, de dimension ``EMBEDDING_DIM``.
        """
        # Seule ligne du tableau
        vecteur: Vecteurs = self._vecteurs([self._question + texte])[0]
        return vecteur
