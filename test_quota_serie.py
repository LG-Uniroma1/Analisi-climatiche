# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Correzione di quota esatta per coppia (zona, cella) sulle serie orarie (edh_quota_serie). Solo dati sintetici: nessuna rete, nessun dato EDH reale."""
import json
import warnings

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import xarray as xr
from shapely.geometry import box

import edh_climate as E
import edh_indici_nuovi as IN
import edh_quota_serie as QS
import edh_raw as RAW
import edh_rischio_sottoindici as RM
import edh_risk_sun as S

LAT = np.array([41.80, 41.85])
LON = np.array([12.40, 12.45, 12.50])


def _raw(y0, y1, seed=1, off=0.0, con_orog=False):
    t = pd.date_range(f"{y0}-01-01", f"{y1}-12-31 23:00", freq="h")
    rng = np.random.default_rng(seed)
    n = (len(t), 2, 3)
    base = 288 + off + 10 * np.sin(2 * np.pi * (t.day_of_year.to_numpy() - 110) / 365.25) + 4 * np.sin(2 * np.pi * (t.hour.to_numpy() - 9) / 24)
    a = base[:, None, None] + np.array([0.0, 0.5, 1.0])[None, None, :] + rng.normal(0, 0.8, n)
    mk = lambda v: (("time", "latitude", "longitude"), v.astype("float32"))
    ds = xr.Dataset({"t2m": mk(a), "d2m": mk(a - 6), "u10": mk(np.full(n, 2.0)), "v10": mk(np.full(n, 1.0)), "avg_tprate": mk(np.full(n, 1e-5))},
                    coords={"time": t, "latitude": LAT, "longitude": LON})
    if con_orog:
        ds["orog"] = (("latitude", "longitude"), np.full((2, 3), 150.0, "float32"))
    return ds


def _zone():
    return gpd.GeoDataFrame({"zone_id": ["A", "B"], "quota_media_m": [600.0, 20.0]},
                            geometry=[box(12.41, 41.80, 12.47, 41.84), box(12.46, 41.82, 12.52, 41.86)], crs=4326)


def _orog(v=150.0):
    return xr.DataArray(np.full((2, 3), float(v)), dims=("latitude", "longitude"), coords={"latitude": LAT, "longitude": LON})


@pytest.fixture(scope="module")
def coppie():
    c = QS.coppie_zona_cella(_zone(), LAT, LON)
    return QS.quote_coppie(c, pd.Series({"A": 600.0, "B": 20.0}), _orog())


@pytest.fixture(scope="module")
def raw():
    return _raw(2010, 2011)


def _sel_cella(ds, c):
    return ds.isel(latitude=xr.DataArray(c["i_lat"].values, dims="coppia"), longitude=xr.DataArray(c["i_lon"].values, dims="coppia"))


# ------------------------------------------------------------------------------------------------------------------ coppie e quote
def test_coppie_pesi_e_celle(coppie):
    assert set(coppie["zone_id"]) == {"A", "B"}
    assert coppie.groupby("zone_id")["peso"].sum().tolist() == pytest.approx([1.0, 1.0])
    assert (coppie["area_m2"] > 0).all()
    assert len(coppie[coppie["zone_id"] == "A"]) == 4 and len(coppie[coppie["zone_id"] == "B"]) == 4


def test_delta_t_formula_esatta(coppie):
    # DT = -6,5 K/km x (quota zona - quota cella): zona A 600 m, cella 150 m -> -2,925 K; zona B 20 m -> +0,845 K
    assert coppie.loc[coppie["zone_id"] == "A", "delta_k"].tolist() == pytest.approx([-2.925] * 4)
    assert coppie.loc[coppie["zone_id"] == "B", "delta_k"].tolist() == pytest.approx([0.845] * 4)
    assert (coppie["stato"] == "applicata").all() and np.allclose(coppie["delta_k"], coppie["delta_k_usata"])


def test_coppia_senza_quota_resta_non_corretta():
    c = QS.coppie_zona_cella(_zone(), LAT, LON)
    q = QS.quote_coppie(c, pd.Series({"A": np.nan, "B": 20.0}), _orog())
    a = q[q["zone_id"] == "A"]
    assert a["delta_k"].isna().all() and (a["delta_k_usata"] == 0.0).all() and a["stato"].str.contains("manca la quota della zona").all()
    t = QS.tabella_zone_correzione(q, ["A", "B"])
    assert t.loc[0, "stato"].startswith("non applicata") and np.isnan(t.loc[0, "correzione_k"]) and t.loc[1, "stato"] == "applicata"
    o = _orog().copy()
    o[0, 0] = np.nan
    q2 = QS.quote_coppie(c, pd.Series({"A": 600.0, "B": 20.0}), o)
    t2 = QS.tabella_zone_correzione(q2, ["A", "B"])
    assert t2.loc[0, "stato"].startswith("parziale") and t2.loc[0, "correzione_k"] == pytest.approx(-2.925)


def test_tabella_zone_correzione_e_report(coppie):
    t = QS.tabella_zone_correzione(coppie, ["A", "B"])
    assert list(t.columns) == ["zone_id", "quota_zona_m", "quota_cella_m", "differenza_m", "correzione_k", "n_celle", "stato"]
    assert t["differenza_m"].tolist() == pytest.approx([450.0, -130.0]) and t["correzione_k"].tolist() == pytest.approx([-2.925, 0.845])
    r = QS.tabella_correzione_report(t)
    assert list(r.columns) == ["Zona", "Quota zona (m)", "Quota cella (m)", "Differenza (m)", "Correzione (K)", "Celle", "Stato"]
    assert r.loc[0, "Correzione (K)"] == "-2,92" or r.loc[0, "Correzione (K)"] == "−2,92" or "2,9" in r.loc[0, "Correzione (K)"]


# ------------------------------------------------------------------------------------------------------------------ spostamento delle serie
def test_sposta_serie_t2m_e_d2m_stesso_dt(raw, coppie):
    gp = QS.serie_coppie(raw, coppie)
    assert gp["t2m"].dims == ("time", "coppia") and gp["t2m"].dtype == np.float32
    cella = _sel_cella(raw, coppie)
    dk = coppie["delta_k_usata"].values
    np.testing.assert_allclose(gp["t2m"].values, cella["t2m"].values + dk[None, :], atol=1e-3)
    np.testing.assert_allclose(gp["d2m"].values, cella["d2m"].values + dk[None, :], atol=1e-3)
    np.testing.assert_array_equal(gp["u10"].values, cella["u10"].values)    # vento e precipitazione non cambiano
    np.testing.assert_array_equal(gp["avg_tprate"].values, cella["avg_tprate"].values)


def test_umidita_relativa_circa_costante_con_dt_fino_a_3k():
    t = np.linspace(0.0, 38.0, 80)
    for td_meno in (4.0, 8.0, 14.0):
        td = t - td_meno
        for dt in (-3.0, -1.0, 1.5, 3.0):
            r0 = E.rh_from_dewpoint(xr.DataArray(t), xr.DataArray(td))
            r1 = E.rh_from_dewpoint(xr.DataArray(t + dt), xr.DataArray(td + dt))
            assert float(np.abs(r1 - r0).max()) < 1.2, (td_meno, dt)   # punti percentuali, per |DT| <= 3 K


# ------------------------------------------------------------------------------------------------------------------ indicatori per coppia
def test_dt_zero_uguale_agli_indicatori_di_cella_e_alle_tabelle_di_zona(raw, coppie):
    c0 = coppie.assign(delta_k_usata=0.0)
    ic = QS.indicatori_coppie(raw, c0)
    ind = E.compute_indicators(raw)
    cella = _sel_cella(ind, c0)
    assert set(ic.data_vars) == set(ind.data_vars)
    for v in ic.data_vars:
        np.testing.assert_allclose(ic[v].transpose("year", "coppia").values, cella[v].transpose("year", "coppia").values, equal_nan=True, rtol=1e-5, atol=1e-6, err_msg=v)
    zones = _zone()
    tz = QS.tabella_zone(ic, c0, zones["zone_id"].tolist(), (2010, 2011), ["tmean", "TXx", "summer_days"])
    ref = E.hazard_to_zones(zones, E.window_mean(ind, 2010, 2011)[["tmean", "TXx", "summer_days"]])
    np.testing.assert_allclose(tz.values, ref.values, rtol=1e-6)
    assert list(tz.index) == ["A", "B"]


def test_con_dt_la_serie_corretta_da_gli_stessi_indicatori_dello_spostamento_a_mano(raw, coppie):
    ic = QS.indicatori_coppie(raw, coppie)
    k = int(np.where(coppie["zone_id"].values == "A")[0][0])
    c = coppie.iloc[k]
    cella = raw.isel(latitude=int(c["i_lat"]), longitude=int(c["i_lon"]))
    man = cella.assign(t2m=cella["t2m"] + np.float32(c["delta_k_usata"]), d2m=cella["d2m"] + np.float32(c["delta_k_usata"]))
    ref = E.compute_indicators(man.expand_dims(latitude=[0.0], longitude=[0.0]))
    for v in ic.data_vars:
        np.testing.assert_allclose(ic[v].isel(coppia=k).values, ref[v].isel(latitude=0, longitude=0).values, rtol=1e-5, atol=1e-5, equal_nan=True, err_msg=v)


def test_indicatore_a_soglia_non_lineare_e_temperatura_media_lineare(raw, coppie):
    ic = QS.indicatori_coppie(raw, coppie)
    ind = E.compute_indicators(raw)
    cella = _sel_cella(ind, coppie)
    dk = coppie["delta_k_usata"].values
    np.testing.assert_allclose(ic["tmean"].values, cella["tmean"].values + dk[None, :], atol=1e-4)
    a = np.where(coppie["zone_id"].values == "A")[0]
    b = np.where(coppie["zone_id"].values == "B")[0]
    assert (ic["summer_days"].values[:, a] < cella["summer_days"].values[:, a]).all()     # zona piu alta: meno giorni caldi
    assert (ic["summer_days"].values[:, b] >= cella["summer_days"].values[:, b]).all()    # zona piu bassa: piu giorni caldi
    assert (ic["TXx"].values[:, a] < cella["TXx"].values[:, a]).all()


def test_lotti_piccoli_stesso_risultato(raw, coppie):
    a = QS.indicatori_coppie(raw, coppie, memoria_mb=1e6)
    b = QS.indicatori_coppie(raw, coppie, memoria_mb=0.001)
    assert QS._lotto_coppie(8760, 0.001) == 1 and QS._lotto_coppie(8760, 1e6) == 512
    xr.testing.assert_allclose(a, b)


def test_file_annuali_come_dataset_in_ram(tmp_path, raw, coppie):
    files = {}
    for y, g in raw.groupby("time.year"):
        f = tmp_path / f"y{y}.nc"
        g.to_netcdf(f)
        files[int(y)] = f
    lazy = RAW.RawAnnuale(files, variabili=list(raw.data_vars))
    a, b = QS.indicatori_coppie(raw, coppie), QS.indicatori_coppie(lazy, coppie)
    xr.testing.assert_allclose(a, b)
    assert lazy.caricamenti_completi == 0


# ------------------------------------------------------------------------------------------------------------------ cache
def test_cache_per_coppia_riuso_e_invalidazione(tmp_path, raw, coppie):
    info = {}
    a = QS.indicatori_coppie(raw, coppie, cache_dir=tmp_path, info=info)
    assert info["calcolate"] == len(coppie) * 2 and info["da_cache"] == 0
    files = sorted(p.name for p in (tmp_path / "quota_serie").rglob("*.json"))
    assert files == ["2010.json", "2011.json"]
    info = {}
    b = QS.indicatori_coppie(raw, coppie, cache_dir=tmp_path, info=info)
    assert info["calcolate"] == 0 and info["da_cache"] == len(coppie) * 2
    xr.testing.assert_allclose(a, b)
    # una sola zona con un DT diverso: si ricalcolano solo le sue coppie
    c2 = coppie.copy()
    c2.loc[c2["zone_id"] == "A", "delta_k_usata"] = -1.0
    info = {}
    QS.indicatori_coppie(raw, c2, cache_dir=tmp_path, info=info)
    assert info["calcolate"] == 4 * 2 and info["da_cache"] == 4 * 2
    # dati diversi (stessa forma): niente cache vecchia
    info = {}
    QS.indicatori_coppie(_raw(2010, 2011, seed=99), coppie, cache_dir=tmp_path, info=info)
    assert info["da_cache"] == 0
    # una soglia diversa e una configurazione diversa
    info = {}
    thr = dict(E.THR)
    thr["summer_days"] = 20 if "summer_days" in thr else None
    QS.indicatori_coppie(raw, coppie, thr=thr, cache_dir=tmp_path, info=info)
    assert info["da_cache"] == 0


def test_cache_corrotta_si_ricalcola(tmp_path, raw, coppie):
    a = QS.indicatori_coppie(raw, coppie, cache_dir=tmp_path)
    for p in (tmp_path / "quota_serie").rglob("*.json"):
        p.write_text("{non json", encoding="utf-8")
    info = {}
    b = QS.indicatori_coppie(raw, coppie, cache_dir=tmp_path, info=info)
    assert info["da_cache"] == 0
    xr.testing.assert_allclose(a, b)


def test_cache_con_file_annuali_non_rilegge_il_file(tmp_path, monkeypatch, raw, coppie):
    files = {}
    for y, g in raw.groupby("time.year"):
        f = tmp_path / f"y{y}.nc"
        g.to_netcdf(f)
        files[int(y)] = f
    lazy = RAW.RawAnnuale(files, variabili=list(raw.data_vars))
    cache = tmp_path / "cache"
    a = QS.indicatori_coppie(lazy, coppie, cache_dir=cache)
    monkeypatch.setattr(RAW.RawAnnuale, "anno", lambda self, y: (_ for _ in ()).throw(AssertionError("file riletto")))
    info = {}
    b = QS.indicatori_coppie(lazy, coppie, cache_dir=cache, info=info)
    assert info["calcolate"] == 0
    xr.testing.assert_allclose(a, b)


def test_cache_non_scrivibile_non_blocca(tmp_path, raw, coppie):
    (tmp_path / "file").write_text("x")
    with pytest.warns(UserWarning, match="Cache della correzione di quota non scrivibile"):
        a = QS.indicatori_coppie(raw, coppie, cache_dir=tmp_path / "file" / "sotto")
    xr.testing.assert_allclose(a, QS.indicatori_coppie(raw, coppie))


# ------------------------------------------------------------------------------------------------------------------ indici nuovi
@pytest.fixture(scope="module")
def clima_nuovi():
    return {"raw_h": _raw(2000, 2005), "raw_f": _raw(2030, 2032, seed=2, off=2.0)}


def test_indici_nuovi_dt_zero_uguali_alla_cella(clima_nuovi, coppie):
    c0 = coppie.assign(delta_k_usata=0.0)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        r = IN.indici_nuovi_da_clim(clima_nuovi, base=(2000, 2005), coppie=c0)
    cella = _sel_cella(r["ind_h"], c0)
    assert set(r["ind_h_coppie"].data_vars) == set(r["ind_h"].data_vars) - set(IN._FWI.INDICI)   # il FWI (dati orari) non si calcola per le coppie
    for v in r["ind_h_coppie"].data_vars:
        np.testing.assert_allclose(r["ind_h_coppie"][v].transpose("year", "coppia").values, cella[v].transpose("year", "coppia").values, equal_nan=True, rtol=1e-5, atol=1e-6, err_msg=v)


def test_indici_nuovi_percentili_ricalcolati_invarianti_e_non_invarianti(clima_nuovi, coppie):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        r = IN.indici_nuovi_da_clim(clima_nuovi, base=(2000, 2005), coppie=coppie)
    cella = _sel_cella(r["ind_h"], coppie)
    p = r["ind_h_coppie"]
    for v in ("TX10p", "TN10p", "TX90p", "TN90p", "WSDI", "CSDI", "DTR", "EHF_giorni", "lancet_giorni"):
        if v in p:
            np.testing.assert_allclose(p[v].transpose("year", "coppia").values, cella[v].transpose("year", "coppia").values, atol=1e-5, equal_nan=True, err_msg=v)   # soglie ricalcolate: invarianti
    dk = coppie["delta_k_usata"].values
    for v in ("TXn", "GDD_winkler"):
        assert not np.allclose(p[v].values, cella[v].transpose("year", "coppia").values), v
    np.testing.assert_allclose(p["TXn"].transpose("year", "coppia").values, cella["TXn"].transpose("year", "coppia").values + dk[None, :], atol=1e-4)
    # futuro: soglie dello storico corretto della stessa coppia -> il riscaldamento resta quello della cella
    pf, cf = r["ind_f_coppie"], _sel_cella(r["ind_f"], coppie)
    np.testing.assert_allclose(pf["TX90p"].transpose("year", "coppia").values, cf["TX90p"].transpose("year", "coppia").values, atol=1e-9)


def test_indici_nuovi_auto_usa_le_coppie_del_clima(clima_nuovi, coppie):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        senza = IN.indici_nuovi_da_clim(clima_nuovi, base=(2000, 2005))
        con = IN.indici_nuovi_da_clim(dict(clima_nuovi, correzione_quota={"applicata": True, "coppie": coppie}), base=(2000, 2005))
        non = IN.indici_nuovi_da_clim(dict(clima_nuovi, correzione_quota={"applicata": False, "coppie": coppie}), base=(2000, 2005))
    assert "ind_h_coppie" not in senza and "ind_h_coppie" not in non and "ind_h_coppie" in con and "ind_f_coppie" in con


# ------------------------------------------------------------------------------------------------------------------ sole (Tmr da radiazione)
def _rad(y0, y1):
    t = pd.date_range(f"{y0}-01-01", f"{y1}-12-31 23:00", freq="h")
    lat, lon = np.array([41.7, 41.95]), np.array([12.3, 12.6])
    sole = np.clip(np.sin(2 * np.pi * (t.hour.to_numpy() - 6) / 24), 0, None) * (600 + 250 * np.sin(2 * np.pi * (t.day_of_year.to_numpy() - 80) / 365.25))
    n = (len(t), 2, 2)
    mk = lambda v: (("time", "latitude", "longitude"), np.broadcast_to(v[:, None, None], n).astype("float32").copy())
    return xr.Dataset({"avg_sdswrf": mk(sole), "avg_sdlwrf": mk(np.full(len(t), 340.0)), "avg_snswrf": mk(sole * 0.8), "avg_snlwrf": mk(np.full(len(t), -60.0))},
                      coords={"time": t, "latitude": lat, "longitude": lon})


def test_sole_per_coppia_dt_zero_uguale_alla_cella_e_dt_negativo_riduce_le_ore(coppie):
    r, rad = _raw(2010, 2010), _rad(2010, 2010)
    c0 = coppie.assign(delta_k_usata=0.0)
    cella = S.compute_sun_indicators(r, rad, kind="climate_dt")
    zero = S.compute_sun_indicators(r, rad, kind="climate_dt", coppie=c0)
    atteso = _sel_cella(cella, c0)
    assert set(zero.data_vars) == set(cella.data_vars) and zero["wbgt_sun_max"].dims == ("year", "coppia")
    for v in zero.data_vars:
        np.testing.assert_allclose(zero[v].transpose("year", "coppia").values, atteso[v].transpose("year", "coppia").values, equal_nan=True, rtol=1e-6, err_msg=v)
    corr = S.compute_sun_indicators(r, rad, kind="climate_dt", coppie=coppie, memoria_mb=0.001)    # un lotto per coppia
    a = np.where(coppie["zone_id"].values == "A")[0]
    assert (corr["wbgt_sun_max"].values[:, a] < zero["wbgt_sun_max"].values[:, a]).all()
    np.testing.assert_allclose(corr["tmr_sun_max"].values, zero["tmr_sun_max"].values)    # la Tmr dai flussi radiativi non dipende dalla quota (limite dichiarato)


# ------------------------------------------------------------------------------------------------------------------ prepara
def _clima(**statiche):
    ds = E.compute_indicators(_raw(2010, 2010))
    return {"ind_h": ds, **statiche}


def test_prepara_applicata_con_orografia_reale():
    c = QS.prepara(_zone(), _clima(orog=_orog(150.0)), True)
    assert c["applicata"] and len(c["coppie"]) == 8 and c["origine_quota_cella"].startswith("orografia")
    assert c["tabella"]["correzione_k"].tolist() == pytest.approx([-2.925, 0.845])
    assert "APPLICATA" in c["messaggio"] and "esatto per coppia" in c["messaggio"] and "dopo la correzione QDM" in c["ordine_qdm"]
    assert len(c["limiti"]) >= 4


def test_prepara_con_geopotenziale_diviso_g():
    z = _orog(150.0) * 9.80665
    c = QS.prepara(_zone(), _clima(z=z), True)
    assert c["applicata"] and "geopotenziale" in c["origine_quota_cella"]


def test_prepara_senza_quota_di_cella_salta_con_messaggio_chiaro():
    c = QS.prepara(_zone(), {"ind_h": E.compute_indicators(_raw(2010, 2010))}, True)
    assert not c["applicata"] and "NON applicata" in c["messaggio"] and "mai una quota assunta" in c["messaggio"] and c["coppie"] is None


def test_prepara_disattivata_senza_quota_zone_e_orografia_incoerente():
    assert "disattivata" in QS.prepara(_zone(), _clima(orog=_orog()), False)["messaggio"]
    z = _zone().drop(columns="quota_media_m")
    assert "manca la quota delle zone" in QS.prepara(z, _clima(orog=_orog()), True)["messaggio"]
    z = _zone()
    z["quota_media_m"] = np.nan
    assert not QS.prepara(z, _clima(orog=_orog()), True)["applicata"]
    assert "non è plausibile" in QS.prepara(_zone(), _clima(orog=_orog(99999.0)), True)["messaggio"]
    o = xr.DataArray(np.full((2, 2), 100.0), dims=("latitude", "longitude"), coords={"latitude": LAT, "longitude": LON[:2]})
    assert "stessa griglia" in QS.prepara(_zone(), _clima(orog=o), True)["messaggio"]


def test_prepara_zona_senza_quota_resta_non_corretta():
    z = _zone()
    z.loc[0, "quota_media_m"] = np.nan
    c = QS.prepara(z, _clima(orog=_orog()), True)
    assert c["applicata"] and c["tabella"].loc[0, "stato"].startswith("non applicata") and "restano non corrette" in c["messaggio"]


def test_ordine_con_qdm_correzione_di_quota_dopo_la_qdm():
    """La QDM additiva e invariante a uno spostamento uniforme di storico e futuro: correggere per quota PRIMA verrebbe annullato."""
    import era5_compare as EC
    t_h = pd.date_range("2000-01-01", "2004-12-31 23:00", freq="h")
    t_f = pd.date_range("2030-01-01", "2034-12-31 23:00", freq="h")
    rng = np.random.default_rng(3)
    mk = lambda t, off, s: xr.DataArray(285 + off + 8 * np.sin(2 * np.pi * (t.day_of_year.to_numpy() - 110) / 365.25) + rng.normal(0, s, len(t)), dims="time", coords={"time": t})
    obs, mh, mf = mk(t_h, 0.0, 1.0), mk(t_h, 1.5, 1.4), mk(t_f, 3.5, 1.4)
    base = EC.qdm(obs, mh, mf, kind="add")
    spostata = EC.qdm(obs, mh - 2.925, mf - 2.925, kind="add")
    np.testing.assert_allclose(np.asarray(base), np.asarray(spostata), atol=1e-9)
    dopo = np.asarray(base) - 2.925         # dopo la QDM: la correzione di quota resta
    assert abs(float(np.mean(dopo) - np.mean(np.asarray(base))) + 2.925) < 1e-12


# ------------------------------------------------------------------------------------------------------------------ rischio
def test_tabelle_clima_usano_le_coppie_e_il_resto_la_cella():
    zones = _zone()
    rh, rf = _raw(2010, 2011), _raw(2030, 2031, seed=2, off=2.0)
    ih, i_f = E.compute_indicators(rh), E.compute_indicators(rf)
    res = {"raw_h": rh, "raw_f": rf, "ind_h": ih, "ind_f": i_f, "windows": ((2010, 2011), (2030, 2031))}
    c = QS.prepara(zones, {"ind_h": ih, "orog": _orog(150.0)}, True)
    c = QS.calcola_clima_coppie(res, c)
    noti = RM.indicatori_noti()
    base = RM._tabelle_clima(zones, res, None, noti)
    con = RM._tabelle_clima(zones, dict(res, correzione_quota=c), None, noti)
    comuni = [v for v in con["storico"].columns if v in ("tmean", "summer_days", "TXx", "hot_days", "tropical_nights") and v in base["storico"].columns]
    assert comuni
    assert list(con["storico"].columns) == list(base["storico"].columns)
    for v in comuni:
        assert con["storico"].loc["A", v] != pytest.approx(base["storico"].loc["A", v])
    if "summer_days" in comuni:
        assert con["storico"].loc["A", "summer_days"] < base["storico"].loc["A", "summer_days"] < con["storico"].loc["B", "summer_days"] + 1e9
        assert con["storico"].loc["B", "summer_days"] >= base["storico"].loc["B", "summer_days"]
    # correzione non applicata: tabelle identiche alla cella
    non = RM._tabelle_clima(zones, dict(res, correzione_quota=dict(c, applicata=False)), None, noti)
    pd.testing.assert_frame_equal(non["storico"], base["storico"])
    cc = RM.prepara_contesto(zones.assign(ombra_pct=0.0), dict(res, correzione_quota=c), None)
    assert cc["correzione_quota"]["metodo"].startswith("esatto per coppia") and cc["correzione_quota"]["delta_k"]["A"] == pytest.approx(-2.925)
    assert RM.prepara_contesto(zones.assign(ombra_pct=0.0), res, None)["correzione_quota"] is None
    json.dumps(cc["correzione_quota"]["delta_k"])


def test_fwi_con_correzione_di_quota_usa_la_cella_e_lo_dichiara():
    """Il FWI e calcolato sulle serie orarie della cella: non esiste per coppia zona-cella; si usa il valore della cella, dichiarato (13/12/2026)."""
    zones = _zone()
    rh, rf = _raw(2010, 2011), _raw(2030, 2031, seed=2, off=2.0)
    ih, i_f = E.compute_indicators(rh), E.compute_indicators(rf)
    res = {"raw_h": rh, "raw_f": rf, "ind_h": ih, "ind_f": i_f, "windows": ((2010, 2011), (2030, 2031))}
    c = QS.calcola_clima_coppie(res, QS.prepara(zones, {"ind_h": ih, "orog": _orog(150.0)}, True))
    mk = lambda ref, v: xr.Dataset({"FWI_max": ref["tropical_nights"] * 0 + v, "FWI_giorni_alto": ref["tropical_nights"] * 0 + v / 2})
    nuovi = {"ind_h": mk(ih, 30.0), "ind_f": mk(i_f, 45.0)}
    cc = RM.prepara_contesto(zones.assign(ombra_pct=0.0), dict(res, correzione_quota=c), nuovi)
    assert cc["correzione_quota"]["indicatori_senza_correzione"] == ["FWI_giorni_alto", "FWI_max"]
    assert any("incendi" in a and "FWI non e disponibile per coppia" in a for a in cc["avvisi_contesto"])
    assert cc["tabelle"]["futuro"]["FWI_max"].tolist() == pytest.approx([45.0] * len(zones))     # valore della cella, non corretto
    assert cc["tabelle"]["storico"]["FWI_giorni_alto"].tolist() == pytest.approx([15.0] * len(zones))
    nc = RM.prepara_contesto(zones.assign(ombra_pct=0.0), res, nuovi)         # senza correzione di quota: nessuna nota
    assert nc["correzione_quota"] is None and not nc["avvisi_contesto"]


# ------------------------------------------------------------------------------------------------------------------ da capo a fondo (run_climate / run_pipeline)
@pytest.fixture(scope="module")
def e2e_dati():
    import os
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools"))
    import bench_memoria as B
    hw, fw = (2013, 2014), (2048, 2049)
    h, f = B.dataset_fine(*hw, 6, 6, 1), B.dataset_fine(*fw, 6, 6, 2)
    og = np.random.default_rng(1).uniform(20, 200, (6, 6)).astype("float32")
    for d in (h, f):
        d["orog"] = (("latitude", "longitude"), og)
    return dict(hw=hw, fw=fw, hist=h, fut=f)


def _zona_e2e(quota):
    import edh_pipeline as P
    z = P.prepare_zones((41.8902, 12.4922), buffer_km=3.0)
    if quota is not None:
        z["quota_media_m"] = [quota]
    return z


def test_run_climate_da_capo_a_fondo_con_e_senza_basso_consumo(tmp_path, e2e_dati):
    import edh_pipeline as P
    d = e2e_dati
    z = _zona_e2e(500.0)
    risultati = []
    for retain in (True, False):
        r = P.run_climate(z, hist_window=d["hw"], fut_window=d["fw"], cache_dir=str(tmp_path / f"c{retain}"), ds_hist=d["hist"], ds_fut=d["fut"],
                          retain_raw=retain, correzione_quota=True)
        risultati.append(r)
    c = risultati[0]["correzione_quota"]
    assert c["applicata"] and c["tabella"].loc[0, "n_celle"] == 4 and c["tabella"].loc[0, "correzione_k"] < -2.0
    assert "orog" in c["origine_quota_cella"]
    assert set(c["ind_h"].dims) >= {"year", "coppia"} and c["ind_h"].sizes["coppia"] == 4
    xr.testing.assert_allclose(c["ind_h"], risultati[1]["correzione_quota"]["ind_h"])   # stessi risultati con le serie in RAM o i file annuali
    # la zona e piu alta della cella: i massimi della serie corretta sono piu bassi di quelli della cella (circa 2,6 K)
    cella = risultati[0]["ind_h"]["TXx"].mean().item()
    assert c["ind_h"]["TXx"].mean().item() < cella - 2.0


def test_run_climate_senza_quota_di_cella_non_corregge_e_avvisa(tmp_path, e2e_dati):
    import edh_pipeline as P
    d = e2e_dati
    h, f = d["hist"].drop_vars("orog"), d["fut"].drop_vars("orog")
    with pytest.warns(UserWarning, match="quota"):
        r = P.run_climate(_zona_e2e(500.0), hist_window=d["hw"], fut_window=d["fw"], cache_dir=str(tmp_path), ds_hist=h, ds_fut=f, correzione_quota=True)
    assert r["correzione_quota"]["applicata"] is False and "NON applicata" in r["correzione_quota"]["messaggio"]
    assert "ind_h" not in r["correzione_quota"] or r["correzione_quota"].get("ind_h") is None
    r2 = P.run_climate(_zona_e2e(500.0), hist_window=d["hw"], fut_window=d["fw"], cache_dir=str(tmp_path / "b"), ds_hist=d["hist"], ds_fut=d["fut"])
    assert "correzione_quota" not in r2   # senza richiesta: nessuna chiave, risultati come prima


def test_run_pipeline_salva_e_il_rischio_usa_le_coppie(tmp_path, e2e_dati):
    import edh_pipeline as P
    import edh_rischio_sottoindici as RMi
    d = e2e_dati
    z = _zona_e2e(500.0)
    out = P.run_pipeline(z, hist_window=d["hw"], fut_window=d["fw"], outdir=str(tmp_path / "out"), cache_dir=str(tmp_path / "c"), ds_hist=d["hist"], ds_fut=d["fut"],
                         correzione_quota=True)
    assert out["climate"]["correzione_quota"]["applicata"] and (tmp_path / "out").exists()
    noti = RMi.indicatori_noti()
    con = RMi._tabelle_clima(out["zones"], out["climate"], None, noti)
    senza = RMi._tabelle_clima(out["zones"], {k: v for k, v in out["climate"].items() if k != "correzione_quota"}, None, noti)
    zid = out["zones"]["zone_id"].iloc[0]
    comuni = [v for v in con["storico"].columns if v in ("summer_days", "hot_days", "tropical_nights", "heat_index_max", "wbgt_max")]
    assert comuni
    assert all(con["storico"].loc[zid, v] <= senza["storico"].loc[zid, v] for v in comuni)   # zona piu alta della cella: meno caldo
    assert any(con["storico"].loc[zid, v] < senza["storico"].loc[zid, v] for v in comuni)
