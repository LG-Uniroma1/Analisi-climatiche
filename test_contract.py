"""Test del contratto dei dati (dati sintetici; nessun modulo del progetto richiesto). Eseguire con: pytest test_contract.py"""
from types import SimpleNamespace as NS
import numpy as np
import pandas as pd
import xarray as xr
import geopandas as gpd
import pytest
from shapely.geometry import Point, box
import edh_contract as K


def zones(n=2, **cols):
    g = gpd.GeoDataFrame({"zone_id": [f"z{i}" for i in range(n)], **cols},
                         geometry=[box(12.4 + i * .1, 41.8, 12.45 + i * .1, 41.85) for i in range(n)], crs=4326)
    return g


def ind(years, lat=(41.8, 41.844), lon=(12.4, 12.444), **vars_):
    c = {"year": list(years), "latitude": list(lat), "longitude": list(lon)}
    shape = (len(c["year"]), len(lat), len(lon))
    data = vars_ or {"tropical_nights": 10.0}
    return xr.Dataset({k: (("year", "latitude", "longitude"), np.full(shape, v)) for k, v in data.items()}, coords=c)


def test_zone_id_da_name():
    g = gpd.GeoDataFrame({"name": ["a", "b"]}, geometry=[Point(0, 0), Point(1, 1)], crs=4326)
    assert list(K.ensure_zone_id(g)["zone_id"]) == ["a", "b"]


def test_zone_id_duplicati():
    g = gpd.GeoDataFrame({"name": ["a", "a"]}, geometry=[Point(0, 0), Point(1, 1)], crs=4326)
    with pytest.raises(ValueError, match="duplicati"):
        K.ensure_zone_id(g)


def test_zone_valide():
    assert K.check_zones(zones())


def test_zone_senza_zone_id():
    with pytest.raises(ValueError, match="zone_id"):
        K.check_zones(zones().drop(columns="zone_id"))


def test_zone_crs_errato():
    with pytest.raises(ValueError, match="CRS"):
        K.check_zones(zones().to_crs(32633))


def test_zone_punti_rifiutati():
    g = gpd.GeoDataFrame({"zone_id": ["a"]}, geometry=[Point(12.4, 41.8)], crs=4326)
    with pytest.raises(ValueError, match="poligoni"):
        K.check_zones(g)


def test_zone_ev_in_intervallo():
    z = zones(anziani_pct=[20.0, 30.0], verde_pct=[10.0, 90.0])
    assert K.check_zones(z, ev_cols=["anziani_pct", "verde_pct"])


def test_zone_ev_percentuale_oltre_100():
    z = zones(anziani_pct=[20.0, 130.0])
    with pytest.raises(ValueError, match="anziani_pct"):
        K.check_zones(z, ev_cols=["anziani_pct"])


def test_zone_ev_densita_negativa_e_colonna_assente():
    z = zones(densita_ab_km2=[-5.0, 10.0])
    with pytest.raises(ValueError) as e:
        K.check_zones(z, ev_cols=["densita_ab_km2", "verde_pct"])
    assert "densita_ab_km2" in str(e.value) and "verde_pct" in str(e.value)


def test_zone_ev_nan_ammessi():
    z = zones(verde_pct=[np.nan, 40.0])
    assert K.check_zones(z, ev_cols=["verde_pct"])


def test_bbox_copre_zone_con_margine():
    z = zones()
    b = K.extraction_bbox(z, pad_cells=1, res_deg=0.044)
    assert b.geometry.iloc[0].contains(z.geometry.union_all() if hasattr(z.geometry, "union_all") else z.unary_union)
    assert np.isclose(b.total_bounds[0], z.total_bounds[0] - 0.044)


def test_estrazione_copre():
    z = zones(1)
    f = ind([2000], lat=np.arange(41.76, 41.9, 0.044), lon=np.arange(12.36, 12.5, 0.044))
    assert K.check_extraction(z, f)


def test_estrazione_per_punti_rifiutata():
    f = xr.Dataset({"x": (("site", "time"), np.zeros((1, 3)))}, coords={"site": ["a"], "time": pd.date_range("2000", periods=3, freq="h")})
    with pytest.raises(ValueError, match="AREA"):
        K.check_extraction(zones(1), f)


def test_estrazione_non_copre():
    f = ind([2000], lat=[41.80, 41.844], lon=[12.4, 12.444])
    with pytest.raises(ValueError, match="non copre"):
        K.check_extraction(zones(3), f)


def test_indicatori_validi_con_finestra():
    assert K.check_indicators(ind(range(2000, 2005), tropical_nights=12.0, h_wbgt_shade_ge28=300.0), (2000, 2004))


def test_indicatori_anni_mancanti():
    with pytest.raises(ValueError, match="mancanti"):
        K.check_indicators(ind([2000, 2001, 2003]), (2000, 2003))


def test_indicatori_anni_fuori_finestra():
    with pytest.raises(ValueError, match="fuori finestra"):
        K.check_indicators(ind(range(2000, 2006)), (2000, 2004))


def test_indicatori_chiave_derivata_vietata():
    with pytest.raises(ValueError, match="derivata"):
        K.check_indicators(ind([2000], h_utci_ge32=10.0))


def test_indicatori_ore_oltre_anno():
    with pytest.raises(ValueError, match="fuori"):
        K.check_indicators(ind([2000], h_wbgt_shade_ge28=9000.0))


def test_indicatori_giorni_negativi():
    with pytest.raises(ValueError, match="fuori"):
        K.check_indicators(ind([2000], tropical_nights=-1.0))


def test_indicatori_senza_year():
    ds = xr.Dataset({"x": (("latitude", "longitude"), np.zeros((2, 2)))}, coords={"latitude": [1, 2], "longitude": [1, 2]})
    with pytest.raises(ValueError, match="year"):
        K.check_indicators(ds)


def test_indicatori_latitudine_decrescente():
    with pytest.raises(ValueError, match="non crescente"):
        K.check_indicators(ind([2000], lat=(41.844, 41.8)))


def _res():
    return {"ind_h": ind(range(1995, 2015)), "ind_f": ind(range(2030, 2050)), "windows": ((1995, 2014), (2030, 2049))}


def test_res_valido():
    assert K.check_res(_res())


def test_res_chiavi_mancanti():
    r = _res(); r.pop("windows")
    with pytest.raises(ValueError, match="windows"):
        K.check_res(r)


def test_res_finestre_non_intere():
    r = _res(); r["windows"] = ((1995.5, 2014), (2030, 2049))
    with pytest.raises(ValueError, match="interi"):
        K.check_res(r)


def test_res_finestre_sovrapposte():
    r = _res(); r["windows"] = ((1995, 2035), (2030, 2049))
    with pytest.raises(ValueError, match="sovrapposte"):
        K.check_res(r)


def test_res_griglie_diverse():
    r = _res(); r["ind_f"] = ind(range(2030, 2050), lat=(41.8, 41.9))
    with pytest.raises(ValueError, match="griglia"):
        K.check_res(r)


def test_res_site_in_uno_solo():
    r = _res()
    r["ind_f"] = xr.Dataset({"x": (("year", "site"), np.zeros((20, 1)))}, coords={"year": list(range(2030, 2050)), "site": ["a"]})
    with pytest.raises(ValueError, match="uno solo"):
        K.check_res(r)


def test_pressione_atmosfera_standard():
    assert K.pressure_from_elevation(0) == pytest.approx(101325.0)
    assert K.pressure_from_elevation(1000) == pytest.approx(89875, abs=50)


def _site_data(n=48, site_dim=False):
    t = pd.date_range("2005-06-01", periods=n, freq="h")
    mk = lambda v: xr.DataArray(np.full(n, float(v)), coords={"time": t}, dims="time")
    d = xr.Dataset({"t2m_c": mk(25), "d2m_c": mk(15), "rh": mk(50), "wind10": mk(3), "wdir": mk(180)})
    f = xr.Dataset({"ghi": mk(500), "ld": mk(350)})
    geo = xr.Dataset({"bni": mk(600), "dif": mk(100)})
    return d, f, geo


def test_weather_frame_colonne_unita_e_stamp():
    df = K.weather_frame(*_site_data(), site_elev_m=100)
    assert list(df.columns) == K.WEATHER_COLUMNS and str(df.index.tz) == "UTC"
    assert df.attrs["stamp"] == "end" and df.attrs["units"]["pressure"] == "Pa"
    assert df["dni"].iloc[0] == 600 and df["dhi"].iloc[0] == 100 and df["infrared"].iloc[0] == 350
    assert df["pressure"].iloc[0] == pytest.approx(K.pressure_from_elevation(100))


def test_weather_frame_pressione_data():
    df = K.weather_frame(*_site_data(), pressure_pa=99000.0)
    assert (df["pressure"] == 99000.0).all() and "valore dato" in df.attrs["pressure_source"]


def test_weather_frame_senza_pressione():
    with pytest.raises(ValueError, match="Pressione"):
        K.weather_frame(*_site_data())


def test_weather_frame_variabile_mancante():
    d, f, g = _site_data()
    with pytest.raises(ValueError, match="rh"):
        K.weather_frame(d.drop_vars("rh"), f, g, site_elev_m=0)


def test_weather_frame_area_rifiutata():
    d, f, g = _site_data()
    d = d.expand_dims(latitude=[41.8, 41.9])
    with pytest.raises(ValueError, match="UN solo sito"):
        K.weather_frame(d, f, g, site_elev_m=0)


def test_weather_frame_serie_con_buco():
    d, f, g = _site_data()
    sel = lambda ds: ds.isel(time=[i for i in range(48) if i != 10])
    with pytest.raises(ValueError, match="oraria"):
        K.weather_frame(sel(d), sel(f), sel(g), site_elev_m=0)


def test_weather_frame_un_sito_con_dimensione_site():
    d, f, g = _site_data()
    d, f, g = (x.expand_dims(site=["a"]) for x in (d, f, g))
    assert len(K.weather_frame(d, f, g, site_elev_m=0)) == 48


def _mods(**over):
    E = NS(PERIODS={"historical": ("1990-01-01", "2014-12-31"), "SSP3-7.0": ("2015-01-01", "2049-12-31")},
           EXPERIMENTS={"historical": "hist", "SSP3-7.0": "SSP3-7.0"}, RES_DEG={"timeseries": 0.044, "maps": 0.44},
           EV_CFG={"popolazione": 1, "funzioni_sensibili": 1, "anziani_pct": 1, "impermeabilizzazione_pct": 1, "verde_pct": 1})
    W = NS(REQUIRED=list(K.WEATHER_COLUMNS))
    S = NS(BLEND_PAIRS={k: () for k in K.COMBINED_KEYS},
           HAZARD_SUN_CFG={"caldo_sole": {k: 0 for k in list(K.COMBINED_KEYS) + ["tropical_nights", "heatwave_days"]}})
    WR = NS(RANGE_SPEC={k: {} for k in list(K.COMBINED_KEYS) + ["tropical_nights", "heatwave_days"]},
            COVERAGE={"ERA5": (1940, None), "historical": (1990, 2014), "SSP3-7.0": (2015, 2049), "control": (1990, 1999)})
    N = NS(EV_SPEC={"densita_ab_km2": 1, "funzioni_sensibili": 1, "anziani_pct": 1, "impermeabilizzazione_pct": 1, "verde_pct": 1})
    m = dict(E=E, W=W, S=S, WR=WR, N=N)
    m.update(over)
    return m


def test_verifica_moduli_valori_letti_nei_file():
    out = K.verify_against_modules(_mods())
    msgs = " | ".join(o["messaggio"] for o in out)
    assert not [o for o in out if o["livello"] == "errore"]
    assert "control" in msgs and "popolazione" in msgs and "0.44" in msgs


def test_verifica_moduli_colonne_meteo_diverse():
    out = K.verify_against_modules(_mods(W=NS(REQUIRED=["temp_air"])))
    assert any(o["livello"] == "errore" and "REQUIRED" in o["messaggio"] for o in out)


def test_verifica_moduli_periodi_diversi():
    m = _mods()
    m["WR"].COVERAGE["historical"] = (1990, 2015)
    assert any(o["livello"] == "errore" and "historical" in o["messaggio"] for o in K.verify_against_modules(m))


def test_verifica_moduli_chiavi_derivate_diverse():
    m = _mods(S=NS(BLEND_PAIRS={"h_x": ()}, HAZARD_SUN_CFG={"caldo_sole": {}}))
    assert any(o["livello"] == "errore" and "BLEND_PAIRS" in o["messaggio"] for o in K.verify_against_modules(m))


def test_manifest_serializzabile():
    import json
    assert json.loads(json.dumps(K.manifest(), default=str))["versione"] == K.CONTRACT_VERSION
