"""Relief ombré des cartes des notebooks (``visualisation``)."""

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from lidar_arch.visualisation import fond_ombre, lire_mnt, ombrage

NODATA = -9999.0


def test_ombrage_plat_et_pentes() -> None:
    plat = ombrage(np.zeros((5, 5)), 1.0)
    assert np.allclose(plat, np.sin(np.radians(45)))
    colonnes = np.tile(np.arange(5, dtype=float), (5, 1))
    vers_ouest = ombrage(colonnes, 1.0)  # monte vers l'est : pente tournée vers l'ouest
    vers_est = ombrage(-colonnes, 1.0)
    assert np.allclose(vers_ouest, (0.5 + np.sqrt(0.5)) / np.sqrt(2))
    assert vers_est.max() < plat.min() < vers_ouest.min()
    lignes = colonnes.T  # monte vers le sud : pente tournée vers le nord, éclairée
    assert ombrage(lignes, 1.0).min() > plat.max()


def test_ombrage_sans_donnee() -> None:
    z = np.zeros((4, 4))
    z[1, 1] = np.nan
    assert np.isnan(ombrage(z, 1.0)[1, 1])


@pytest.fixture
def mnt(tmp_path: Path) -> Path:
    chemin = tmp_path / "mnt.tif"
    z = np.arange(100, dtype=np.float32).reshape(10, 10)
    z[0, 0] = NODATA
    with rasterio.open(
        chemin,
        "w",
        driver="GTiff",
        height=10,
        width=10,
        count=1,
        dtype="float32",
        crs="EPSG:2154",
        transform=from_origin(1000, 2010, 1, 1),
        nodata=NODATA,
    ) as dst:
        dst.write(z, 1)
    return chemin


def test_lire_mnt_moyenne_et_sans_donnee(mnt: Path) -> None:
    z, etendue = lire_mnt((1000, 2002, 1004, 2010), 2.0, mnt)
    assert etendue == (1000, 1004, 2002, 2010)
    assert z.shape == (4, 2)
    assert z[0, 1] == pytest.approx(np.mean([2, 3, 12, 13]))
    assert z[0, 0] == pytest.approx(np.mean([1, 10, 11]))  # pixel sans donnée ignoré
    tout_vide, _ = lire_mnt((1000, 2009, 1001, 2010), 1.0, mnt)
    assert np.isnan(tout_vide[0, 0])


def test_fond_ombre(mnt: Path) -> None:
    figure, ax = plt.subplots()
    fond_ombre(ax, (1000, 2000, 1010, 2010), 1.0, mnt)
    assert len(ax.images) == 1
    assert list(ax.images[0].get_extent()) == [1000, 1010, 2000, 2010]
    plt.close(figure)
