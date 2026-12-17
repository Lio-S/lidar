"""Filtre Git des notebooks : sorties retirées, sauf pour un notebook marqué.

Un notebook enregistre ses sorties (tableaux, figures) dans le fichier. Une figure de détection ne doit
jamais entrer dans Git (modèle de menace, ``meta/DECISIONS.md``). Par défaut, le filtre retire donc
les sorties de la version commitée ; le fichier de travail garde les siennes. Un notebook qui ne
montre que des données connues et publiées peut les garder, marqué dans ses métadonnées :
``"lidar_arch": {"sorties_versionnees": true}``.

Bibliothèque standard seulement : Git appelle ce fichier sous WSL comme dans le conteneur.

Configuration, une fois par clone (``.gitattributes`` associe ``*.ipynb`` au filtre) ::

    git config filter.sans-sorties.clean "python3 src/lidar_arch/sorties_notebook.py"
    git config filter.sans-sorties.required true

Contrôle (CI) : ``python3 src/lidar_arch/sorties_notebook.py --verifier <notebooks>``.
"""

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

Notebook = dict[str, Any]

CLE_PROJET = "lidar_arch"
CLE_SORTIES = "sorties_versionnees"
# Format d'écriture de Jupyter (nbformat) : diffs identiques à ceux d'un enregistrement normal
INDENTATION_JSON = 1


def sorties_versionnees(notebook: Notebook) -> bool:
    """Dit si le notebook est marqué pour garder ses sorties dans Git.

    Marque : ``"lidar_arch": {"sorties_versionnees": true}`` dans les métadonnées du notebook.

    Parameters
    ----------
    notebook : Notebook
        Notebook décodé (JSON ``.ipynb``).

    Returns
    -------
    bool
        ``True`` si la marque est présente et vraie.
    """
    return bool(notebook.get("metadata", {}).get(CLE_PROJET, {}).get(CLE_SORTIES, False))


def a_des_sorties(notebook: Notebook) -> bool:
    """Dit si une cellule de code a des sorties ou un numéro d'exécution.

    Parameters
    ----------
    notebook : Notebook
        Notebook décodé (JSON ``.ipynb``).

    Returns
    -------
    bool
        ``True`` si au moins une cellule de code a des sorties ou un numéro.
    """
    return any(
        cellule.get("outputs") or cellule.get("execution_count") is not None
        for cellule in notebook.get("cells", [])
        if cellule.get("cell_type") == "code"
    )


def sans_sorties(notebook: Notebook) -> Notebook:
    """Renvoie une copie du notebook sans sorties, numéros ni horodatages d'exécution.

    Parameters
    ----------
    notebook : Notebook
        Notebook décodé (JSON ``.ipynb``).

    Returns
    -------
    Notebook
        Copie ; le notebook reçu n'est pas modifié.
    """
    cellules = []
    for cellule in notebook.get("cells", []):
        if cellule.get("cell_type") == "code":
            # Horodatages : clé `execution` des métadonnées de la cellule (ajoutée par JupyterLab)
            metadonnees = {k: v for k, v in cellule.get("metadata", {}).items() if k != "execution"}
            # `|` crée une copie modifiée : le notebook reçu n'est pas changé
            cellule = cellule | {"outputs": [], "execution_count": None, "metadata": metadonnees}
        cellules.append(cellule)
    return notebook | {"cells": cellules}


def ecrire(notebook: Notebook) -> str:
    """Écrit le notebook en texte JSON, au format d'enregistrement de Jupyter.

    Parameters
    ----------
    notebook : Notebook
        Notebook décodé (JSON ``.ipynb``).

    Returns
    -------
    str
        JSON indenté, clés triées, accents conservés, retour à la ligne final.
    """
    texte = json.dumps(notebook, indent=INDENTATION_JSON, ensure_ascii=False, sort_keys=True)
    return texte + "\n"


def filtrer(texte: str) -> str:
    """Prépare la version commitée d'un notebook : inchangée s'il est marqué, sinon sans sorties.

    Git l'appelle à chaque ``git add`` d'un notebook (filtre ``clean``, ``.gitattributes``).

    Parameters
    ----------
    texte : str
        Contenu du notebook dans l'arbre de travail.

    Returns
    -------
    str
        Contenu à enregistrer dans Git.
    """
    # Fichier vide (notebook en cours de création) : rendu tel quel
    if not texte.strip():
        return texte
    notebook = json.loads(texte)
    # Rien à retirer : le texte est rendu à l'identique, sans réécrire le JSON
    if sorties_versionnees(notebook) or not a_des_sorties(notebook):
        return texte
    return ecrire(sans_sorties(notebook))


def fautifs(chemins: Sequence[Path]) -> list[Path]:
    """Liste les notebooks qui ont des sorties sans être marqués (contrôle de la CI).

    Parameters
    ----------
    chemins : Sequence[Path]
        Notebooks à contrôler.

    Returns
    -------
    list[Path]
        Notebooks avec sorties et sans marque, dans l'ordre reçu.
    """
    return [
        chemin
        for chemin in chemins
        if a_des_sorties(notebook := json.loads(chemin.read_text(encoding="utf-8")))
        and not sorties_versionnees(notebook)
    ]


def main(argv: Sequence[str] | None = None) -> int:
    """Point d'entrée : filtre Git (entrée → sortie standard), ou contrôle avec ``--verifier``.

    Parameters
    ----------
    argv : Sequence[str] | None
        Arguments de la ligne de commande ; ``None`` pour ``sys.argv``.

    Returns
    -------
    int
        Code de sortie : 1 si ``--verifier`` trouve un notebook fautif, sinon 0.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--verifier", nargs="*", type=Path, metavar="NOTEBOOK")
    args = parser.parse_args(argv)
    # Sans `--verifier` : appelé par Git comme filtre
    if args.verifier is None:
        sys.stdout.write(filtrer(sys.stdin.read()))
        return 0
    trouves = fautifs(args.verifier)
    for chemin in trouves:
        print(f"{chemin} : sorties présentes, notebook non marqué {CLE_SORTIES}", file=sys.stderr)
    return 1 if trouves else 0


if __name__ == "__main__":
    sys.exit(main())
