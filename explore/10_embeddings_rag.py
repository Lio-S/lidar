"""Comparaison de modèles d'embeddings ouverts pour la recherche RAG (DECISIONS.md, « Recherche RAG »).

Un processus par modèle, pour mesurer sa mémoire. Passages des textes du corpus présents dans
``data/reference/corpus/`` ; 14 questions de visiteur, chacune avec les sources qui y répondent.
Recherche vectorielle seule (sans plein texte), pour comparer les modèles entre eux :

- succès@5 : une bonne source parmi les 5 premiers passages ;
- MRR@20 : moyenne de 1 / rang du premier passage d'une bonne source (0 au-delà de 20) ;
- temps d'indexation et d'une question sur 2 cœurs (comme Streamlit Community Cloud) ;
- mémoire maximale du processus, avant et après le chargement du modèle.

Usage (conteneur, racine du dépôt) : ``python explore/10_embeddings_rag.py <modèle>``.
Modèles téléchargés dans ``data/external/modeles/`` (hors Git).
"""

import resource
import sys
import time

import numpy as np
from fastembed import TextEmbedding
from fastembed.common.model_description import ModelSource, PoolingType

from lidar_arch.constants import CORPUS_DIR
from lidar_arch.rag.decoupage import decouper, lire_document

MODELES_DIR = "data/external/modeles"
FILS = 2  # cœurs de Streamlit Community Cloud (au plus)
# Modèles absents du catalogue de fastembed : export ONNX du dépôt Hugging Face, dimension
PERSONNALISES = {"intfloat/multilingual-e5-small": 384, "intfloat/multilingual-e5-base": 768}
E5 = ("query: ", "passage: ")  # préfixes attendus par les modèles E5
PREFIXES = {
    "intfloat/multilingual-e5-small": E5,
    "intfloat/multilingual-e5-base": E5,
    "intfloat/multilingual-e5-large": E5,
}
QUESTIONS = [
    ("En quelle année le village médiéval du plateau fut-il détruit ?", {"rolland1963"}),
    ("Avec quels outils taillait-on les pierres de l'enceinte grecque ?", {"bessac1980"}),
    ("Comment les blocs de la fortification étaient-ils extraits et posés ?", {"bessac1980"}),
    ("Pourquoi l'agglomération hellénistique a-t-elle cessé d'être habitée ?", {"arcelin1984"}),
    (
        "Quelles poteries venues d'Étrurie a-t-on retrouvées sur le site ?",
        {"bouloumie1979", "arcelin1984", "rolland1963"},
    ),
    ("Quelles fouilles ont été menées entre 1974 et 1978 dans la ville basse ?", {"bouloumie1979"}),
    ("De quelles ressources vivait la population de l'oppidum au haut Moyen Âge ?", {"duval1995"}),
    ("Combien de pièces de monnaie datent de la fin de l'Empire romain ?", {"duval1995"}),
    ("Comment les étangs ont-ils été aménagés par l'homme à l'époque moderne ?", {"trement1989"}),
    (
        "Combien de sites anciens les prospections autour des étangs ont-elles repérés ?",
        {"trement1989"},
    ),
    ("Quel bétail élevait-on dans la ferme romaine des Soires ?", {"trement1997"}),
    ("Où faut-il situer la ville antique de Maritima ?", {"chausserie2002"}),
    ("Quelles sont les grandes périodes d'occupation du plateau ?", {"rolland1963"}),
    ("Quelles villae romaines connaît-on autour de Martigues ?", {"chausserie2002"}),
]
PROFONDEUR = 20
PREMIERS = 5


def memoire_mo() -> float:
    """Mémoire maximale du processus jusqu'ici, en Mo."""
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


def passages() -> tuple[list[str], list[str]]:
    """Source et texte de chaque passage des fichiers <id>.pdf du corpus."""
    sources, textes = [], []
    for chemin in sorted(CORPUS_DIR.glob("*.pdf")):
        if chemin.stem[-4:].isdigit():
            for p in decouper(lire_document(chemin)):
                sources.append(chemin.stem)
                textes.append(p.texte)
    return sources, textes


def vecteurs(modele: TextEmbedding, textes: list[str]) -> np.ndarray:
    """Vecteurs normalisés, une ligne par texte."""
    v = np.array(list(modele.embed(textes, batch_size=16)), dtype=np.float32)
    return v / np.linalg.norm(v, axis=1, keepdims=True)


def main(nom: str) -> None:
    sources, textes = passages()
    avant = memoire_mo()
    if nom in PERSONNALISES:
        TextEmbedding.add_custom_model(
            model=nom,
            pooling=PoolingType.MEAN,
            normalization=True,
            sources=ModelSource(hf=nom),
            dim=PERSONNALISES[nom],
            model_file="onnx/model.onnx",
        )
    question, passage = PREFIXES.get(nom, ("", ""))
    modele = TextEmbedding(nom, cache_dir=MODELES_DIR, threads=FILS)
    debut = time.perf_counter()
    p = vecteurs(modele, [passage + t for t in textes])
    duree_index = time.perf_counter() - debut
    debut = time.perf_counter()
    q = np.vstack([vecteurs(modele, [question + texte]) for texte, _ in QUESTIONS])
    duree_question = (time.perf_counter() - debut) / len(QUESTIONS)
    ordre = np.argsort(-(q @ p.T), axis=1)[:, :PROFONDEUR]
    succes, rangs = 0, []
    for (texte, attendues), lignes in zip(QUESTIONS, ordre, strict=True):
        trouvees = [sources[i] for i in lignes]
        rang = next((r for r, s in enumerate(trouvees, start=1) if s in attendues), None)
        succes += rang is not None and rang <= PREMIERS
        rangs.append(rang)
        print(f"  {rang or '-':>3}  {texte[:70]}  → {trouvees[0]}")
    mrr = float(np.mean([1 / r if r else 0.0 for r in rangs]))
    print(
        f"{nom} | succès@{PREMIERS} {succes}/{len(QUESTIONS)} | MRR@{PROFONDEUR} {mrr:.2f} | "
        f"{len(textes)} passages en {duree_index:.0f} s | question {duree_question * 1000:.0f} ms | "
        f"mémoire {avant:.0f} → {memoire_mo():.0f} Mo"
    )


if __name__ == "__main__":
    main(sys.argv[1])
