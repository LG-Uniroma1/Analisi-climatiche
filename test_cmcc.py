# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
import numpy as np, pandas as pd, xarray as xr
import matplotlib; matplotlib.use("Agg")
import pytest
import edh_cmcc as C


def _raw(y0, y1, off, seed):
    t = pd.date_range(f"{y0}-01-01", f"{y1}-12-31 23:00", freq="h")
    rng = np.random.default_rng(seed)
    base = 288 + off + 10 * np.sin(2 * np.pi * (t.dayofyear.to_numpy() - 110) / 365.25) + 5 * np.sin(2 * np.pi * (t.hour.to_numpy() - 9) / 24)
    n = (len(t), 2, 2)
    a = base[:, None, None] + rng.normal(0, 0.5, n)
    mk = lambda v: (("time", "latitude", "longitude"), v.astype("float32"))
    pr = np.where(rng.random(n) < 0.08, rng.exponential(2e-3, n), 0.0)
    return xr.Dataset({"t2m": mk(a), "d2m": mk(a - 6), "u10": mk(rng.normal(1, 2, n)), "v10": mk(rng.normal(0.5, 2, n)), "avg_tprate": mk(pr)},
                      coords={"time": t, "latitude": [41.8, 41.85], "longitude": [12.4, 12.45]})


@pytest.fixture(scope="module")
def S():
    return C.build_series([_raw(1990, 1996, 0.0, 1), _raw(2015, 2021, 2.0, 2)])


def test_serie_continua_e_variabili(S):
    assert {"t2m_c", "heat_index", "humidex", "apparent_t", "u10", "v10", "pr_mm_h"} <= set(S)
    assert S["t2m_c"].index.is_monotonic_increasing and S["t2m_c"].index.year.min() == 1990 and S["t2m_c"].index.year.max() == 2021


def test_soglie_stripes_e_classi(S):
    c, tot = C.threshold_climatology(S["t2m_c"], 1990, 1996)
    assert c.shape == (12, 3) and tot["caldi"] > 0
    yrs, vals, norm = C.stripes_values(S["t2m_c"])
    assert len(yrs) == len(vals) == 32 and norm == (1990, 1999)
    d = C.class_days(S["humidex"].resample("D").max().dropna(), C.HX_CLASSES)
    assert d[[c for _, _, c in C.HX_CLASSES]].sum().sum() == int((S["humidex"].resample("D").max().dropna() >= 30).sum())


def test_intervalli_log10_e_vento(S):
    e = C.log10_bins(25.0)
    assert e[0] == 0 and e[1] == pytest.approx(0.01) and e[-1] >= 100
    d = C._wind_df(S["u10"], S["v10"], 1990, 1996)
    b, labs = C._wind_pct(d, C.wind_cutoffs(d))
    assert b.shape == (16, 4) and b.to_numpy().sum() == pytest.approx(100.0)


def test_run_cmcc_tutti_i_file(S, tmp_path):
    files = C.run_cmcc({"SSP3-7.0": S}, (1990, 1996), (2015, 2021), tmp_path, location="Test")
    names = {p.name for p in files}
    for stem in ("radar_T_", "soglie_temperatura_", "Anomalia_T_", "rosa_venti_", "precipitazioni_medie_mensili_", "intensita_precipitazioni_",
                 "heat_index_massimi_annui_trend", "humidex_giorni_superamento", "temperatura_apparente_massimi_trend"):
        assert any(n.startswith(stem) and n.endswith(".png") for n in names), stem
    assert all(p.stat().st_size > 0 for p in files)
    txt = (tmp_path / "cmcc" / "Tabelle" / "differenze_soglie_temperatura.csv").read_text(encoding="utf-8-sig")
    assert ";" in txt.splitlines()[0] and "," in txt.splitlines()[1]
