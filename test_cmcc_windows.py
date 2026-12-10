# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""edh_cmcc_windows: grafici CMCC dai dati gia scaricati (nessun download) e gestione degli anni mancanti tra le due finestre. Dati sintetici, nessuna rete."""
import warnings
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest
import xarray as xr

import edh_cmcc as C
import edh_cmcc_windows as CW

W1, W2 = (1995, 2014), (2030, 2049)
X = Path("x_non_scritto")   # i grafici di edh_cmcc vogliono un Path (outdir / "Grafici"); save e sostituita nei test, nessun file viene scritto


@pytest.fixture(autouse=True)
def _pulito():
    yield
    CW.restore()
    plt.close("all")


def _serie(windows=(W1, W2), seed=0):
    rng = np.random.default_rng(seed)
    parts = []
    for a, b in windows:
        idx = pd.date_range(f"{a}-01-01", f"{b}-12-31 23:00", freq="h")
        parts.append(pd.Series(15 + 10 * np.sin((idx.dayofyear - 80) / 365 * 2 * np.pi) + 0.05 * (idx.year - 1990) + rng.normal(0, 1, len(idx)), index=idx))
    return pd.concat(parts)


def _cattura(monkeypatch):
    figs = []
    monkeypatch.setattr(C, "save", lambda fig, base, transparent=False, extra=None: figs.append(fig) or [])
    return figs


def _raw(a, b):
    t = pd.date_range(f"{a}-01-01", f"{b}-12-31 23:00", freq="h")
    return xr.Dataset({"t2m": ("time", np.zeros(len(t)))}, coords={"time": t})


def test_serie_dai_dati_in_memoria_senza_download(monkeypatch):
    visto = {}
    monkeypatch.setattr(C, "build_series", lambda raw_list, mask=None, site=None: visto.update(n=len(raw_list), raw=raw_list, mask=mask) or {"ok": 1})
    clim = {"raw_h": _raw(*W1), "raw_f": _raw(*W2), "mask": "maschera", "windows": (W1, W2)}
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert CW.series_from_climate(clim) == {"ok": 1}
    assert visto["n"] == 2 and visto["raw"][0] is clim["raw_h"] and visto["raw"][1] is clim["raw_f"] and visto["mask"] == "maschera"
    clim2 = dict(clim, raw_f=_raw(2030, 2045))
    with pytest.warns(UserWarning, match="futuro"):
        CW.series_from_climate(clim2)
    with pytest.raises(ValueError, match="raw_h"):
        CW.series_from_climate({"raw_f": clim["raw_f"], "windows": (W1, W2)})


def test_warming_stripes_non_dipingono_gli_anni_mancanti(monkeypatch):
    s = _serie()
    y_orig, v_orig, _ = C.stripes_values(s)
    assert len(y_orig) == 55 and np.isnan(v_orig).sum() == 15
    figs = _cattura(monkeypatch)
    CW.apply()
    y, v, _ = C.stripes_values(s)
    assert len(y) == 40 and not np.isnan(v).any() and 2016 not in y and y[0] == 1995 and y[-1] == 2049
    C.plot_stripes(s, "SSP3-7.0", "Roma", X)
    ax = figs[-1].axes[0]
    xs = sorted(round(p.get_x() + p.get_width() / 2) for p in ax.patches)
    assert len(xs) == 40 and not any(2015 <= x <= 2029 for x in xs)


def test_serie_annuali_con_linea_interrotta_e_trend_invariato(monkeypatch):
    s = _serie()
    figs = _cattura(monkeypatch)
    _, slopes_orig = C.plot_annual_max({"SSP3-7.0": s}, C.HI_CLASSES, "Heat Index", "Roma", X)
    CW.apply()
    _, slopes = C.plot_annual_max({"SSP3-7.0": s}, C.HI_CLASSES, "Heat Index", "Roma", X)
    C.plot_apparent({"SSP3-7.0": s}, "Roma", X)
    for fig in figs[-2:]:
        linee = [l for l in fig.axes[0].get_lines() if len(l.get_xdata()) > 10]
        serie, trend = linee[0], linee[1]
        x, y = np.asarray(serie.get_xdata()), np.asarray(serie.get_ydata(), float)
        assert x[0] == 1995 and x[-1] == 2049 and len(x) == 55
        assert np.isnan(y[(x >= 2015) & (x <= 2029)]).all() and np.isfinite(y[(x < 2015) | (x > 2029)]).all()
        assert np.isfinite(np.asarray(trend.get_ydata(), float)).all()
    assert slopes == pytest.approx(slopes_orig)


def test_dati_continui_identici_agli_originali(monkeypatch):
    s = _serie(windows=((2000, 2030),))
    figs = _cattura(monkeypatch)
    y0, v0, n0 = C.stripes_values(s)
    C.plot_stripes(s, "SSP3-7.0", "Roma", X)
    C.plot_annual_max({"SSP3-7.0": s}, C.HI_CLASSES, "Heat Index", "Roma", X)
    C.plot_apparent({"SSP3-7.0": s}, "Roma", X)
    prima = figs[:]
    figs.clear()
    CW.apply()
    y1, v1, n1 = C.stripes_values(s)
    C.plot_stripes(s, "SSP3-7.0", "Roma", X)
    C.plot_annual_max({"SSP3-7.0": s}, C.HI_CLASSES, "Heat Index", "Roma", X)
    C.plot_apparent({"SSP3-7.0": s}, "Roma", X)
    assert y0 == y1 and n0 == n1 and np.allclose(v0, v1)
    assert len(prima) == len(figs) == 3
    for a, b in zip(prima, figs):
        la, lb = a.axes[0].get_lines(), b.axes[0].get_lines()
        assert len(la) == len(lb)
        for p, q in zip(la, lb):
            assert np.allclose(np.asarray(p.get_xdata(), float), np.asarray(q.get_xdata(), float))
            assert np.allclose(np.asarray(p.get_ydata(), float), np.asarray(q.get_ydata(), float), equal_nan=True)
        assert a.axes[0].get_title() == b.axes[0].get_title() and a.axes[0].get_xlim() == b.axes[0].get_xlim()


def test_apply_idempotente_e_restore():
    orig = (C.stripes_values, C.plot_annual_max, C.plot_apparent)
    assert CW.apply() is True and CW.apply() is False
    assert C.stripes_values is CW.stripes_values and C.plot_annual_max is CW.plot_annual_max and C.plot_apparent is CW.plot_apparent
    CW.restore()
    assert (C.stripes_values, C.plot_annual_max, C.plot_apparent) == orig
