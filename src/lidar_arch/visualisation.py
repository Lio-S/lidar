"""Fonds de carte des notebooks : relief ombré tiré du MNT.

Le MNT est lu sur une emprise, au pas demandé (moyenne des pixels), puis ombré par une lumière
venant du nord-ouest (``OMBRAGE_AZIMUT_DEG``, ``OMBRAGE_HAUTEUR_DEG``).
"""

from pathlib import Path

import numpy as np
import numpy.typing as npt
import rasterio
from matplotlib.axes import Axes
from rasterio.enums import Resampling
from rasterio.windows import from_bounds

from lidar_arch.constants import DTM_DIR, DTM_VRT_NAME, OMBRAGE_AZIMUT_DEG, OMBRAGE_HAUTEUR_DEG

Grille = npt.NDArray[np.float64]
Emprise = tuple[float, float, float, float]  # x_min, y_min, x_max, y_max (Lambert 93)
Etendue = tuple[float, float, float, float]  # gauche, droite, bas, haut (``imshow``)

MNT_VRT = DTM_DIR / DTM_VRT_NAME


def ombrage(
    z: Grille,
    pas_m: float,
    azimut_deg: float = OMBRAGE_AZIMUT_DEG,
    hauteur_deg: float = OMBRAGE_HAUTEUR_DEG,
) -> Grille:
    """Calcule l'éclairement du relief par une lumière lointaine : 0 dans l'ombre, 1 face à elle.

    Première ligne de ``z`` au nord ; NaN là où le MNT n'a pas de valeur. ``azimut_deg`` : direction
    d'où vient la lumière, en degrés depuis le nord vers l'est ; ``hauteur_deg`` : sa hauteur
    au-dessus de l'horizon.

    Parameters
    ----------
    z : Grille
        Altitudes (m), première ligne au nord.
    pas_m : float
        Taille des pixels (m).
    azimut_deg : float
        Direction d'où vient la lumière (degrés, depuis le nord vers l'est).
    hauteur_deg : float
        Hauteur de la lumière au-dessus de l'horizon (degrés).

    Returns
    -------
    Grille
        Éclairement entre 0 et 1, de même forme que ``z`` ; NaN là où ``z`` l'est.
    """
    # Pentes : les lignes vont du nord au sud, les colonnes de l'ouest à l'est
    vers_sud, vers_est = np.gradient(z, pas_m)
    azimut, hauteur = np.radians(azimut_deg), np.radians(hauteur_deg)
    # Produit scalaire de la normale au sol (−pente est, pente sud, 1) et de la direction de la
    # lumière (est, nord, haut)
    lumiere = (
        -vers_est * np.sin(azimut) * np.cos(hauteur)
        + vers_sud * np.cos(azimut) * np.cos(hauteur)
        + np.sin(hauteur)
    )
    # Divisé par la longueur de la normale ; une face tournée à l'opposé (négatif) vaut 0
    eclairement = np.clip(lumiere / np.sqrt(vers_est**2 + vers_sud**2 + 1), 0.0, 1.0)
    return np.where(np.isnan(z), np.nan, eclairement)


def lire_mnt(emprise: Emprise, pas_m: float, chemin: Path = MNT_VRT) -> tuple[Grille, Etendue]:
    """Lit le MNT sur l'emprise, moyenné au pas demandé, et renvoie la grille et son étendue.

    NaN là où le MNT n'a pas de valeur ; l'étendue (gauche, droite, bas, haut) sert à ``imshow``.

    Parameters
    ----------
    emprise : Emprise
        x_min, y_min, x_max, y_max en Lambert 93.
    pas_m : float
        Taille des pixels voulue (m).
    chemin : Path
        MNT lu (mosaïque ``.vrt`` par défaut).

    Returns
    -------
    tuple[Grille, Etendue]
        Altitudes moyennées au pas demandé, et étendue (gauche, droite, bas, haut).
    """
    x_min, y_min, x_max, y_max = emprise
    # Taille de la grille voulue : lignes, colonnes
    forme = (round((y_max - y_min) / pas_m), round((x_max - x_min) / pas_m))
    # Fenêtre de l'emprise réduite à cette taille par moyenne ; `masked` : nodata masqué
    with rasterio.open(chemin) as source:
        fenetre = from_bounds(x_min, y_min, x_max, y_max, transform=source.transform)
        z = source.read(
            1, window=fenetre, out_shape=forme, resampling=Resampling.average, masked=True
        )
    # Pixels masqués → NaN
    return np.ma.filled(z.astype(np.float64), np.nan), (x_min, x_max, y_min, y_max)


def fond_ombre(ax: Axes, emprise: Emprise, pas_m: float, chemin: Path = MNT_VRT) -> None:
    """Dessine le relief ombré de l'emprise en fond d'un graphique en Lambert 93.

    Parameters
    ----------
    ax : Axes
        Graphique matplotlib, en coordonnées Lambert 93.
    emprise : Emprise
        x_min, y_min, x_max, y_max en Lambert 93.
    pas_m : float
        Taille des pixels (m).
    chemin : Path
        MNT lu (mosaïque ``.vrt`` par défaut).
    """
    z, etendue = lire_mnt(emprise, pas_m, chemin)
    ax.imshow(ombrage(z, pas_m), cmap="gray", vmin=0, vmax=1, extent=etendue)
    ax.set_aspect("equal")  # même échelle en x et en y : les distances ne sont pas déformées
