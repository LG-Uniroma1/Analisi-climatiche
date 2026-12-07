import json
from pathlib import Path
import numpy as np
import pandas as pd
import xarray as xr
import geopandas as gpd
from shapely.geometry import box, Point
import pytest

import edh_pipeline as P
import edh_weather_years as W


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


def _synthetic_std_rad(years):
    times = pd.date_range(f"{years[0]}-01-01", f"{years[-1]}-12-31 23:00", freq="h")
    lat = np.array([41.5, 42.0])
    lon = np.array([12.0, 12.7])
    nt, nla, nlo = len(times), len(lat), len(lon)
    hr = times.hour.values
    sw = np.maximum(0.0, 600.0 * np.sin(np.pi * (hr - 6) / 12.0))[:, None, None] * np.ones((1, nla, nlo))
    lw = np.full((nt, nla, nlo), 350.0)
    skt = np.full((nt, nla, nlo), 296.15)
    return xr.Dataset(
        {
            "avg_sdswrf": (("time", "latitude", "longitude"), sw.astype("float32")),
            "avg_sdlwrf": (("time", "latitude", "longitude"), lw.astype("float32")),
            "skt": (("time", "latitude", "longitude"), skt.astype("float32")),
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


def test_enrich_zones_socio():
    z = P.prepare_zones(gpd.GeoDataFrame({"name": ["Z1", "Z2"]}, geometry=[box(12.40, 41.80, 12.45, 41.85), box(12.45, 41.85, 12.50, 41.90)], crs=4326))
    demo_src = gpd.GeoDataFrame({"pop": [1000.0, 2000.0], "over65": [200.0, 500.0]}, geometry=[box(12.40, 41.80, 12.45, 41.85), box(12.45, 41.85, 12.50, 41.90)], crs=4326)
    sens_off = gpd.GeoDataFrame({"categoria": ["scuola"]}, geometry=[Point(12.42, 41.82)], crs=4326)
    tbl = P.enrich_zones_socio(z, demo_src, "pop", "over65", sensitive_official=sens_off)
    assert {"densita_ab_km2", "anziani_pct", "funzioni_sensibili"} <= set(tbl.columns)
    assert tbl.loc[tbl["zone_id"] == "Z1", "funzioni_sensibili"].iloc[0] == 1.0


def test_calibrate_hazard_ahp():
    rng = np.random.default_rng(0)
    tab = pd.DataFrame({"a": rng.uniform(0, 50, 40), "b": rng.uniform(0, 100, 40)})
    res = P.calibrate_hazard(tab, ahp_matrix=[[1, 2], [0.5, 1]], names=["a", "b"])
    assert set(res["cfg"]) == {"a", "b"}
    assert res["cr"] == 0.0
    assert "quota_sotto" in res["saturation"].columns


def test_run_pipeline_con_radiazione_e_salvataggio(tmp_path):
    ds_h = _synthetic_ds((2013, 2014), temp_offset=0.0)
    ds_f = _synthetic_ds((2030, 2031), temp_offset=2.5)
    std_h = _synthetic_std_rad((2013, 2014))
    std_f = _synthetic_std_rad((2030, 2031))
    hazard_cfg = {"caldo_sole": {"tropical_nights": (0.5, (0, 60)), "very_hot_days": (0.5, (0, 40))}}

    out = P.run_pipeline(
        _zones(),
        hist_window=(2013, 2014),
        fut_window=(2030, 2031),
        hazard="caldo_sole",
        hazard_cfg=hazard_cfg,
        with_radiation=True,
        with_sensitivity=True,
        sens_n=20,
        outdir=tmp_path / "out",
        cache_dir=tmp_path / "cache",
        ds_hist=ds_h,
        ds_fut=ds_f,
        ds_std_hist=std_h,
        ds_std_fut=std_f,
    )
    assert "h_wbgt_sun_ge28" in out["climate"]["ind_h"].data_vars
    assert "h_wbgt_sun_ge28" in out["climate"]["ind_f"].data_vars   # gli indicatori con il sole sono uniti a entrambe le finestre
    assert out["risk"]["risk"]["hazard"].iloc[0] == "caldo_sole"
    assert (tmp_path / "out" / "pipeline_manifest.json").exists()
    assert (tmp_path / "out" / "rischio_caldo_sole.gpkg").exists()


def test_run_pipeline_sens_spread(tmp_path, monkeypatch):
    """sens_spread arriva a sensitivity_abs; il predefinito resta 0.4 (stesso risultato di 0.4 esplicito, diverso da 1.0)."""
    hazard_cfg = {"caldo_sole": {"tropical_nights": (0.5, (0, 60)), "very_hot_days": (0.5, (0, 40))}}
    base = dict(hist_window=(2013, 2014), fut_window=(2030, 2031), hazard="caldo_sole", hazard_cfg=hazard_cfg,
                with_sensitivity=True, sens_n=30, cache_dir=tmp_path / "cache", ds_hist=_synthetic_ds((2013, 2014)), ds_fut=_synthetic_ds((2030, 2031), temp_offset=2.5))
    res = P.run_climate(P.prepare_zones(_zones()), hist_window=(2013, 2014), fut_window=(2030, 2031), cache_dir=tmp_path / "cache",
                        ds_hist=base["ds_hist"], ds_fut=base["ds_fut"])
    visti = []
    orig = P.N.sensitivity_abs
    monkeypatch.setattr(P, "run_climate", lambda *a, **k: res)
    monkeypatch.setattr(P.N, "sensitivity_abs", lambda *a, **k: (visti.append(k["spread"]), orig(*a, **k))[1])
    pochi = {k: v for k, v in base.items() if k in ("hist_window", "fut_window", "hazard", "hazard_cfg", "with_sensitivity", "sens_n")}
    d = P.run_pipeline(_zones(), **pochi)["risk"]["sensitivity"]
    e = P.run_pipeline(_zones(), sens_spread=0.4, **pochi)["risk"]["sensitivity"]
    f = P.run_pipeline(_zones(), sens_spread=1.0, **pochi)["risk"]["sensitivity"]
    assert visti == [0.4, 0.4, 1.0]
    pd.testing.assert_frame_equal(d, e)
    assert not d.equals(f)


def test_run_era5_validation(tmp_path):
    z = P.prepare_zones(_zones())
    ds_h = _synthetic_ds((2013, 2014), temp_offset=0.0)
    ds_f = _synthetic_ds((2030, 2031), temp_offset=2.0)
    ds_e = ds_h.drop_vars("avg_tprate").assign(tp=ds_h["avg_tprate"] * 3.6)
    res = P.run_era5_validation(z, hist_window=(2013, 2014), fut_window=(2030, 2031), cache_dir=tmp_path / "c",
                                ds_hist=ds_h, ds_fut=ds_f, ds_era5=ds_e)
    assert "indicator_bias" in res and "windows_info" in res


def test_restamp_flussi_climate_dt_sposta_di_un_ora():
    t = pd.date_range("2013-01-01 00:00", periods=6, freq="h")
    raw = xr.Dataset({"t2m": ("time", np.arange(6.0))}, coords={"time": t})
    rad = xr.Dataset({"avg_sdswrf": ("time", np.arange(10.0, 16.0))}, coords={"time": t})
    raw2, rad2 = P._restamp_climate_dt_fluxes(raw, rad)
    assert raw2.time.values[0] == t[1].to_datetime64() and rad2.time.values[0] == t[1].to_datetime64()
    assert len(raw2.time) == 5 and len(rad2.time) == 6
    assert float(rad2["avg_sdswrf"].sel(time=t[1])) == 10.0      # flusso con timestamp 00:00 -> ora che termina alle 01:00
    assert float(raw2["t2m"].sel(time=t[1])) == 1.0               # la temperatura istantanea resta al suo timestamp


def test_run_epw_da_serie_sito(tmp_path):
    times = pd.date_range("2013-01-01 00:00", "2015-01-01 00:00", freq="h")
    nt = len(times)
    t2m = 290.15 + 6.0 * np.sin(2 * np.pi * np.arange(nt) / 24)
    raw_site = xr.Dataset(
        {
            "t2m": ("time", t2m.astype("float32")),
            "d2m": ("time", (t2m - 5.0).astype("float32")),
            "u10": ("time", np.full(nt, 2.0, dtype="float32")),
            "v10": ("time", np.full(nt, 1.0, dtype="float32")),
        },
        coords={"time": times, "latitude": 41.85, "longitude": 12.45},
    )
    site = W.Site(name="Roma_Test", latitude=41.85, longitude=12.45, timezone=1, elevation=50.0, country="ITA")
    # flusso con timestamp t (UTC) = media sull'ora UTC [t, t+1h) = ora locale standard che inizia a t + fuso (convenzione Climate DT)
    cosz = W.solar_cosine(pd.DatetimeIndex(times) + pd.Timedelta(hours=site.timezone), site)
    ghi = (700.0 * cosz).astype("float32")
    rad_site = xr.Dataset(
        {
            "avg_sdswrf": ("time", ghi),
            "avg_sdlwrf": ("time", np.full(nt, 340.0, dtype="float32")),
        },
        coords={"time": times, "latitude": 41.85, "longitude": 12.45},
    )
    res = P.run_epw(raw_site, rad_site, site, tmp_path / "epw", selection="extreme", extreme_mode="hot")
    assert res["epw_path"].exists()
    assert res["epw_path"].with_suffix(".json").exists()
    assert res["epw_path"].with_suffix(".sources.csv").exists()
    assert res["details"]["provenance"]["fluxes_restamped_plus_1h"] is True
