# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
import numpy as np, pandas as pd, xarray as xr, geopandas as gpd
from shapely.geometry import box
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from docx import Document
import pytest
import edh_climate as E
import edh_report as R


def _raw(y0, y1, off, seed):
    t = pd.date_range(f"{y0}-01-01", f"{y1}-12-31 23:00", freq="h")
    rng = np.random.default_rng(seed)
    n = (len(t), 2, 3)
    base = 288 + off + 9 * np.sin(2 * np.pi * (t.dayofyear.to_numpy() - 110) / 365.25) + 4 * np.sin(2 * np.pi * (t.hour.to_numpy() - 9) / 24)
    a = base[:, None, None] + np.array([0.0, 0.5, 1.0])[None, None, :] + rng.normal(0, 0.8, n)
    mk = lambda v: (("time", "latitude", "longitude"), v.astype("float32"))
    return xr.Dataset({"t2m": mk(a), "d2m": mk(a - 6), "u10": mk(np.full(n, 2.0)), "v10": mk(np.full(n, 1.0)), "avg_tprate": mk(np.full(n, 1e-5))},
                      coords={"time": t, "latitude": [41.8, 41.85], "longitude": [12.4, 12.45, 12.5]})


@pytest.fixture(scope="module")
def out():
    rh, rf = _raw(2008, 2013, 0.0, 1), _raw(2030, 2035, 3.0, 2)
    ih, if_ = E.compute_indicators(rh), E.compute_indicators(rf)
    zones = gpd.GeoDataFrame({"zone_id": ["Z1", "Z2"]}, geometry=[box(12.38, 41.78, 12.45, 41.84), box(12.45, 41.84, 12.52, 41.88)], crs=4326)
    risk = gpd.GeoDataFrame({"zone_id": ["Z1", "Z2"], "R_storico": [0.3, 0.5], "R_futuro": [0.55, 0.62], "dR": [0.25, 0.12],
                             "classe_storico": ["basso", "medio"], "classe_futuro": ["medio", "alto"]}, geometry=zones.geometry, crs=4326)
    sens = pd.DataFrame({"R_p5": [0.4, 0.5], "R_p95": [0.7, 0.75]}, index=["Z1", "Z2"])
    delta = if_.mean("year") - ih.mean("year")
    return {"zones": zones, "risk": {"risk": risk, "sensitivity": sens},
            "climate": {"raw_h": rh, "raw_f": rf, "ind_h": ih, "ind_f": if_, "delta": delta, "mask": None, "windows": ((2008, 2013), (2030, 2035))}}


def test_tabella_e_highlight(out):
    tab = R.indicator_table(out["climate"])
    assert {"tmean", "tropical_nights", "TXx"} <= set(tab.index)
    r = tab.loc["tmean"]
    assert r.delta == pytest.approx(r.f_mean - r.h_mean) and np.isnan(r.delta_pct) and r.delta > 2.0
    assert r.h_min <= r.h_med <= r.h_max
    hl = R.highlights(tab, out["risk"]["risk"])
    assert any("Temperatura media" in s for s in hl) and any("Z2" in s for s in hl) and "validati" in hl[-1]
    assert not any("%" in s for s in hl if s.startswith("Temperatura media"))


def test_rumore_segnalato():
    tab = pd.DataFrame({"unita": ["giorni/anno"], "h_mean": [10.0], "f_mean": [10.5], "delta": [0.5], "delta_pct": [5.0], "rumore": [True]}, index=["tropical_nights"])
    assert any("variabilità interannua" in s for s in R.highlights(tab))


def test_docx_completo(out, tmp_path):
    figs = []
    for nm in ("radar_T_x.png", "soglie_temperatura_x.png", "heat_index_massimi_annui_trend.png", "rosa_venti_x.png"):
        fig, ax = plt.subplots(figsize=(4, 3)); ax.plot([1, 2, 3]); p = tmp_path / nm; fig.savefig(p); plt.close(fig); figs.append(p)
    p = R.build_report(out, tmp_path / "report.docx", location="Test", figures=figs, per_variable=False)
    d = Document(p)
    heads = [x.text for x in d.paragraphs if x.style.name.startswith("Heading")]
    assert any("Sintesi esecutiva" in h for h in heads) and any("Criticità per l'adattamento" in h for h in heads) and any("Limiti" in h for h in heads)
    assert len(d.inline_shapes) >= 2 + 4
    assert len(d.tables) >= 4
    txt = "\n".join(x.text for x in d.paragraphs)
    assert "Stato di validazione: nessun rapporto di validazione ERA5" in "".join(c.text for t in d.tables for r in t.rows for c in r.cells) and "Figura 1." in txt
