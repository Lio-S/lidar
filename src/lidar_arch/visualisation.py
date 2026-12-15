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
    """Éclairement de 0 (ombre) à 1, première ligne au nord ; NaN là où le MNT n'a pas de valeur."""
    vers_sud, vers_est = np.gradient(z, pas_m)
    azimut, hauteur = np.radians(azimut_deg), np.radians(hauteur_deg)
    lumiere = (
        -vers_est * np.sin(azimut) * np.cos(hauteur)
        + vers_sud * np.cos(azimut) * np.cos(hauteur)
        + np.sin(hauteur)
    )
    eclairement = np.clip(lumiere / np.sqrt(vers_est**2 + vers_sud**2 + 1), 0.0, 1.0)
    return np.where(np.isnan(z), np.nan, eclairement)


def lire_mnt(emprise: Emprise, pas_m: float, chemin: Path = MNT_VRT) -> tuple[Grille, Etendue]:
    """MNT moyenné au pas demandé sur l'emprise, NaN hors données, et son étendue."""
    x_min, y_min, x_max, y_max = emprise
    forme = (round((y_max - y_min) / pas_m), round((x_max - x_min) / pas_m))
    with rasterio.open(chemin) as source:
        fenetre = from_bounds(x_min, y_min, x_max, y_max, transform=source.transform)
        z = source.read(
            1, window=fenetre, out_shape=forme, resampling=Resampling.average, masked=True
        )
    return np.ma.filled(z.astype(np.float64), np.nan), (x_min, x_max, y_min, y_max)


def fond_ombre(ax: Axes, emprise: Emprise, pas_m: float, chemin: Path = MNT_VRT) -> None:
    """Relief ombré de l'emprise en fond d'un graphique en Lambert 93."""
    z, etendue = lire_mnt(emprise, pas_m, chemin)
    ax.imshow(ombrage(z, pas_m), cmap="gray", vmin=0, vmax=1, extent=etendue)
    ax.set_aspect("equal")
