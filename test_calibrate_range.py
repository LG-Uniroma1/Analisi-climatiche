import json
import numpy as np
import pandas as pd
import pytest
import xarray as xr

import edh_calibrate_range as CR


def _ds(vals_a, vals_b, years):
    n = len(years)
    lat, lon = [41.9, 42.0], [12.4, 12.5]
    shape = (n, 2, 2)
    return xr.Dataset(
        {"a": (("year", "latitude", "longitude"), np.reshape(vals_a, shape)),
         "b": (("year", "latitude", "longitude"), np.reshape(vals_b, shape))},
        coords={"year": years, "latitude": lat, "longitude": lon})


def _res(const_b=False):
    ha = np.arange(40, dtype=float)                 # 10 anni x 4 celle
    fa = np.arange(40, dtype=float) + 100.0         # futuro piu alto
    hb = np.full(40, 5.0) if const_b else np.arange(40, dtype=float) * 2
    fb = np.full(40, 5.0) if const_b else np.arange(40, dtype=float) * 2 + 50
    return {"ind_h": _ds(ha, hb, list(range(2000, 2010))), "ind_f": _ds(fa, fb, list(range(2030, 2040)))}


def test_samples_shape_and_columns():
    h, f, pool = CR.climate_samples(_res(), ["a", "b"])
    assert list(pool.columns) == ["a", "b"] and len(h) == 40 and len(f) == 40 and len(pool) == 80


def test_samples_missing_indicator():
    with pytest.raises(KeyError, match="assenti"):
        CR.climate_samples(_res(), ["a", "zzz"])


def test_ranges_are_quantiles_of_pooled_hist_and_future():
    out = CR.calibrate_from_climate(_res(), {"a": 0.6, "b": 0.4})
    pool_a = np.concatenate([np.arange(40.0), np.arange(40.0) + 100.0])
    lo, hi = out["cfg"]["a"][1]
    assert lo == pytest.approx(np.quantile(pool_a, 0.05)) and hi == pytest.approx(np.quantile(pool_a, 0.95))
    assert hi > 39.0, "il massimo deve superare il massimo storico (storico + futuro insieme)"
    assert sum(w for w, _ in out["cfg"].values()) == pytest.approx(1.0)
    assert out["params"]["n_righe"] == 80 and out["scartati"] == []


def test_constant_indicator_dropped_and_weights_renormalized():
    out = CR.calibrate_from_climate(_res(const_b=True), {"a": 0.5, "b": 0.5})
    assert list(out["cfg"]) == ["a"] and out["cfg"]["a"][0] == pytest.approx(1.0)
    assert out["scartati"][0][0] == "b"


def test_all_degenerate_raises():
    r = _res(const_b=True)
    for k in ("ind_h", "ind_f"):
        r[k]["a"][:] = 3.0
    with pytest.raises(ValueError, match="Nessun indicatore"):
        CR.calibrate_from_climate(r, {"a": 0.5, "b": 0.5})


def test_saturation_and_redundancy_present():
    out = CR.calibrate_from_climate(_res(), {"a": 0.5, "b": 0.5})
    assert set(out["saturation"].index) == {"a", "b"}
    assert not out["redundancy"].empty, "a e b sono perfettamente correlate"


def test_save_calibration_json(tmp_path):
    out = CR.calibrate_from_climate(_res(), {"a": 0.5, "b": 0.5})
    p = CR.save_calibration(tmp_path / "x" / "cal.json", out, meta={"raggio_km": 30})
    doc = json.loads(p.read_text(encoding="utf-8"))
    assert doc["meta"]["raggio_km"] == 30 and set(doc["hazard_cfg"]) == {"a", "b"}
    assert len(doc["hazard_cfg"]["a"]["range"]) == 2 and "Non sono soglie validate" in doc["note"]
