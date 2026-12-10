# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
import tempfile
from pathlib import Path
import numpy as np, pandas as pd, xarray as xr, geopandas as gpd
from shapely.geometry import box
import edh_climate as E

def test_config_control_e_res_deg():
    assert E.RES_DEG["maps"] == 0.044
    assert E.RES_DEG["standard"] == 0.35
    assert E.EXPERIMENTS["control"] == "cont"
    assert E.PERIODS["control"] == ("1990-01-01", "1999-12-31")

def test_plan_request_auto_e_standard():
    small = E.geom_from_bbox(12.4, 41.8, 12.5, 41.9)
    p1 = E.plan_request(small, E.CORE_VARS, "2020-01-01", "2020-12-31", mode="auto")
    assert p1["mode"] == "timeseries" and "gb_standard" in p1
    big = E.geom_from_bbox(11.0, 41.0, 13.0, 43.0)
    p2 = E.plan_request(big, E.CORE_VARS, "2020-01-01", "2020-12-31", mode="auto")
    assert p2["mode"] == "maps"
    p3 = E.plan_request(small, E.CORE_VARS, "2020-01-01", "2020-12-31", mode="standard")
    assert p3["mode"] == "standard"

def test_utci_shade_naming_senza_conflitto(monkeypatch):
    monkeypatch.setattr(E, "utci_shade", lambda t, rh, w, tr=None: (t + 5.0).rename("utci"))
    t = pd.date_range("2001-07-01", periods=48, freq="h")
    raw = xr.Dataset({
        "t2m": (("time", "latitude", "longitude"), np.full((48, 2, 2), 305.15)),
        "d2m": (("time", "latitude", "longitude"), np.full((48, 2, 2), 293.15)),
        "u10": (("time", "latitude", "longitude"), np.full((48, 2, 2), 2.0)),
        "v10": (("time", "latitude", "longitude"), np.full((48, 2, 2), 1.0)),
    }, coords={"time": t, "latitude": [41.8, 41.844], "longitude": [12.4, 12.444]})
    ind = E.indicators_year(raw, with_utci=True)
    assert "h_utci_shade_ge32" in ind.data_vars
    assert "h_utci_ge32" not in ind.data_vars

def test_save_risk_con_hazard_col():
    z = gpd.GeoDataFrame({
        "zone_id": ["Z1"], "R_storico": [0.2], "R_futuro": [0.4],
        "classe_storico": ["basso"], "classe_futuro": ["medio"], "hazard": ["caldo_sole"]
    }, geometry=[box(12.4, 41.8, 12.45, 41.85)], crs=4326)
    with tempfile.TemporaryDirectory() as d:
        out = E.save_risk(z, outdir=d)
        assert (Path(out) / "rischio_caldo_sole.gpkg").exists()
        assert (Path(out) / "rischio_caldo_sole.csv").exists()
