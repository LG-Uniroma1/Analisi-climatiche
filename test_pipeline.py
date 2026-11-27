import json
import sys
import types
from pathlib import Path
import numpy as np
import pandas as pd
import xarray as xr
import geopandas as gpd
from shapely.geometry import box
import pytest

import edh_pipeline as P
import edh_climate as E


def _synthetic_ds(years, temp_offset=0.0):
    times = pd.date_range(f"{years[0]}-01-01", f"{years[-1]}-12-31 23:00", freq="h")
    lat = np.array([41.75, 41.80, 41.85, 41.90, 41.95])
    lon = np.array([12.35, 12.40, 12.45, 12.50, 12.55])
    nt, nla, nlo = len(times), len(lat), len(lon)
    rng = np.random.default_rng(42 + int(temp_offset))
    t2m = 295.15 + temp_offset + 8.0 * np.sin(2 * np.pi * np.arange(nt) / 24)[:, None, None] + rng.normal(0, 0.5, (nt, nla, nlo))
    d2m = t2m - 6.0
    u10 = np.full((nt, nla, nlo), 2.0)
    v10 = np.full((nt, nla, nlo), 1.0)
    pr = np.full((nt, nla, nlo), 1e-5)
    return xr.Dataset(
        {
            "t2m": (("time", "latitude", "longitude"), t2m.astype("float32")),
            "d2m": (("time", "latitude", "longitude"), d2m.astype("float32")),
            "u10": (("time", "latitude", "longitude"), u10.astype("float32")),
            "v10": (("time", "latitude", "longitude"), v10.astype("float32")),
            "avg_tprate": (("time", "latitude", "longitude"), pr.astype("float32")),
        },
        coords={"time": times, "latitude": lat, "longitude": lon},
    )


def _zones():
    return gpd.GeoDataFrame(
        {
            "name": ["Z1", "Z2"],
            "densita_ab_km2": [2500.0, 6000.0],
            "funzioni_sensibili": [2.0, 8.0],
            "anziani_pct": [18.0, 28.0],
            "impermeabilizzazione_pct": [45.0, 80.0],
            "verde_pct": [35.0, 10.0],
            "ombra_pct": [40.0, 10.0],
        },
        geometry=[box(12.40, 41.80, 12.45, 41.85), box(12.45, 41.85, 12.50, 41.90)],
        crs=4326,
    )


def test_prepare_zones_poligoni_e_punto():
    z = P.prepare_zones(_zones(), need_ev=False)
    assert list(z["zone_id"]) == ["Z1", "Z2"]
    assert z.crs.to_epsg() == 4326

    zp = P.prepare_zones((41.85, 12.45), buffer_km=1.0)
    assert list(zp["zone_id"]) == ["P01"]
    assert zp.geom_type.iloc[0] == "Polygon"
    assert zp.crs.to_epsg() == 4326


def test_prepare_zones_rifiuta_tipo_non_valido():
    with pytest.raises(TypeError):
        P.prepare_zones(12345)


def test_run_pipeline_end_to_end_e_salvataggio(tmp_path):
    ds_h = _synthetic_ds((2013, 2014), temp_offset=0.0)
    ds_f = _synthetic_ds((2030, 2031), temp_offset=2.5)
    hazard_cfg = {"caldo_sole": {"tropical_nights": (0.5, (0, 60)), "very_hot_days": (0.5, (0, 40))}}

    out = P.run_pipeline(
        _zones(),
        hist_window=(2013, 2014),
        fut_window=(2030, 2031),
        hazard="caldo_sole",
        hazard_cfg=hazard_cfg,
        with_sensitivity=True,
        sens_n=20,
        outdir=tmp_path / "out",
        cache_dir=tmp_path / "cache",
        ds_hist=ds_h,
        ds_fut=ds_f,
    )
    assert set(out) == {"zones", "climate", "risk", "env_checks", "outdir"}
    assert out["risk"]["risk"]["hazard"].iloc[0] == "caldo_sole"
    assert len(out["risk"]["sensitivity"]) == 2
    assert (tmp_path / "out" / "pipeline_manifest.json").exists()
    assert (tmp_path / "out" / "rischio_caldo_sole.gpkg").exists()
    assert (tmp_path / "out" / "rischio_caldo_sole_sensibilita.csv").exists()
    manifest = json.loads((tmp_path / "out" / "pipeline_manifest.json").read_text(encoding="utf-8"))
    assert manifest["contract"]["versione"] == "1.0"
    assert manifest["windows"] == [[2013, 2014], [2030, 2031]]
