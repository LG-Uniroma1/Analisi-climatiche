# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Il raster disegnato prima dello sfondo (copertura arborea, consumo di suolo) resta visibile sopra lo sfondo scaricato (mappe vuote, p182-183 del report reale)."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

import edh_export as X
import edh_figure as F
import edh_mappe_esposizione as ME


def _finto_sfondo(ax, crs, sorgente):
    ax.imshow(np.ones((4, 4, 3)), extent=(*ax.get_xlim(), *ax.get_ylim()), zorder=1, aspect="auto")   # sfondo opaco bianco
    return True


def test_sfondo_non_copre_i_raster_gia_disegnati(monkeypatch):
    monkeypatch.setattr(X, "_add_basemap", _finto_sfondo)
    est = F.estensione([12.0, 41.0, 12.1, 41.1], margine=0.1)
    fig, ax = plt.subplots()
    try:
        rosso = np.zeros((10, 10, 4)); rosso[..., 0] = 1.0; rosso[..., 3] = 1.0
        ax.imshow(rosso, extent=(12.0, 12.1, 41.0, 41.1), zorder=2, aspect="auto")
        F.limiti(ax, est)
        assert F.sfondo(ax, est, True) is True
        zs = sorted(im.get_zorder() for im in ax.images)
        assert zs == [0, 2]
        fig.canvas.draw()
        buf = np.asarray(fig.canvas.buffer_rgba())
        assert (buf[..., 0] > 200).any() and ((buf[..., 1] < 60) & (buf[..., 0] > 200)).any()    # pixel rossi visibili (non coperti dallo sfondo bianco)
    finally:
        plt.close(fig)


def test_png_tema_verde_raster_ha_pixel_colorati(tmp_path, monkeypatch):
    import geopandas as gpd
    from shapely.geometry import box
    monkeypatch.setattr(X, "_add_basemap", _finto_sfondo)
    zone = gpd.GeoDataFrame({"zone_id": ["P01"]}, geometry=[box(12.0, 41.0, 12.05, 41.05)], crs=4326)
    v = np.full((40, 40), 80.0)
    ov = {"nome": "Copertura arborea", "valori": v, "bounds": (12.0, 41.0, 12.05, 41.05), "unita": "%", "vmin": 0.0, "vmax": 100.0, "cmap": "Greens"}
    p = ME.png_tema({"zone": zone, "verde": ov}, "verde", tmp_path / "v.png", dpi=60, basemap=True)
    from PIL import Image
    a = np.asarray(Image.open(p).convert("RGB")).astype(int)
    h, w = a.shape[:2]
    mappa = a[int(h * 0.2):int(h * 0.5), int(w * 0.3):int(w * 0.7)]        # centro della mappa (la barra dei colori e piu in basso)
    verdi = (mappa[..., 1] > mappa[..., 0] + 25) & (mappa[..., 1] > mappa[..., 2] + 25)
    assert verdi.sum() > 200          # il raster verde e visibile (con lo sfondo bianco opaco davanti non si vedrebbe)
