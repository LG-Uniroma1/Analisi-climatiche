# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""edh_scale: scala dei colori sempre visibile nelle mappe statiche. Sfondo satellitare simulato con un'immagine scura: nessuna rete."""
import io

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pytest
import xarray as xr
from PIL import Image

import edh_climate as E
import edh_maplegend as ML
import edh_scale as SC


@pytest.fixture(autouse=True)
def _pulito():
    # impostazioni matplotlib predefinite: altri test (per esempio edh_cmcc.set_style, font a 16-18 pt) le modificano e spostano il riquadro misurato da _luminanza_riquadro
    with matplotlib.rc_context():
        matplotlib.rcdefaults()
        yield
    SC.restore()
    plt.close("all")


def _mappa(basemap_z=None, legenda=False):
    lat, lon = np.arange(41.85, 41.95, 0.01), np.arange(12.45, 12.60, 0.01)
    da = xr.DataArray(np.random.default_rng(1).random((len(lat), len(lon))), coords={"latitude": lat, "longitude": lon}, dims=("latitude", "longitude"))
    g = E.grid_gdf(da)
    fig, ax = plt.subplots(figsize=(7, 6))
    g.plot(column="value", ax=ax, cmap="YlOrRd", vmin=0, vmax=1, alpha=0.7, edgecolor="black", linewidth=0.3, legend=False)
    b = g.total_bounds
    if basemap_z is not None:
        ax.imshow(np.random.default_rng(2).random((40, 40, 3)) * 0.4, extent=[b[0], b[2], b[1], b[3]], zorder=basemap_z, aspect="auto")
    ax.set_xlim(b[0], b[2]); ax.set_ylim(b[1], b[3]); ax.set_aspect(1 / np.cos(np.deg2rad(41.9)))
    ax.set_title("tmean: futuro - storico")
    if legenda:
        ML.add_inset_colorbar(ax, ML.scalar_mappable("YlOrRd", 0, 1), label="tmean")
    return fig, ax


def _luminanza_riquadro(fig):
    buf = io.BytesIO(); fig.savefig(buf, format="png", dpi=100, bbox_inches="tight"); buf.seek(0)
    a = np.asarray(Image.open(buf).convert("RGB")); h, w, _ = a.shape
    return float(a[int(0.12 * h):int(0.18 * h), int(0.12 * w):int(0.30 * w)].mean())


def test_senza_scala_la_aggiunge_con_stessi_dati_e_riquadro_chiaro():
    fig, ax = _mappa(basemap_z=0)
    assert not ax.child_axes
    r = SC.ensure_scale(fig)
    assert r == {"aggiunte": 1, "sollevate": 0} and len(ax.child_axes) == 1
    cb_ax = ax.child_axes[0]
    ticks = [t.get_text() for t in cb_ax.get_xticklabels()]
    fig.canvas.draw()
    assert [t.get_text() for t in cb_ax.get_xticklabels()] == ["0.00", "0.50", "1.00"] and _luminanza_riquadro(fig) > 150


def test_scala_nascosta_da_uno_sfondo_alto_viene_portata_sopra():
    fig, ax = _mappa(basemap_z=30, legenda=True)
    assert _luminanza_riquadro(fig) < 100, "prima: la scala e coperta dallo sfondo"
    r = SC.ensure_scale(fig)
    assert r["sollevate"] == 1 and r["aggiunte"] == 0 and _luminanza_riquadro(fig) > 150


def test_scala_gia_visibile_non_viene_duplicata_ne_modificata():
    fig, ax = _mappa(basemap_z=0, legenda=True)
    z = [a.get_zorder() for a in ax.child_axes]
    r = SC.ensure_scale(fig)
    assert r == {"aggiunte": 0, "sollevate": 0} and [a.get_zorder() for a in ax.child_axes] == z and len(ax.child_axes) == 1


def test_non_tocca_figure_con_piu_assi_cmcc_e_grafici_senza_colori():
    fig, ax = plt.subplots(); ax.plot([0, 1])
    assert SC.ensure_scale(fig) == {"aggiunte": 0, "sollevate": 0}
    fig2, ax2 = _mappa(basemap_z=0)
    fig2.add_axes([0.1, 0.1, 0.1, 0.1])
    assert SC.ensure_scale(fig2)["aggiunte"] == 0
    fig3, ax3 = _mappa(basemap_z=0)
    fig3._plain_skip = True
    assert SC.ensure_scale(fig3)["aggiunte"] == 0 and not ax3.child_axes


def test_apply_agisce_al_salvataggio_ed_e_idempotente(tmp_path):
    fig, ax = _mappa(basemap_z=0)
    assert SC.apply() is True and SC.apply() is False
    fig.savefig(tmp_path / "m.png", dpi=100, bbox_inches="tight")
    assert len(ax.child_axes) == 1 and (tmp_path / "m.png").stat().st_size > 5000
    SC.restore()
    fig2, ax2 = _mappa(basemap_z=0)
    fig2.savefig(tmp_path / "n.png")
    assert not ax2.child_axes
