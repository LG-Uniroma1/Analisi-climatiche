# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Test di edh_indici_nuovi con valori calcolati a mano (sintetici). Nessuna rete, nessun dato EDH reale."""
import math

import numpy as np
import pandas as pd
import pytest
import xarray as xr

import edh_indici_nuovi as N


def serie(inizio, fine, valori=0.0, nome="x", **coords):
    t = pd.date_range(inizio, fine, freq="D")
    if callable(valori):
        v = np.asarray(valori(t), dtype=float)
    else:
        v = np.full(len(t), valori, dtype=float)
    return xr.DataArray(v, dims="time", coords={"time": t}, name=nome)


def _con(da, indici, valore):
    """Copia con `valore` ai giorni (0-based) `indici` del primo anno... (posizioni nella serie)."""
    v = da.values.copy()
    v[list(indici)] = valore
    return da.copy(data=v)


# ---------------------------------------------------------------- utilita
def test_controlla_giornaliero_rifiuta_buchi_e_dimensione():
    x = serie("2001-01-01", "2001-01-10")
    assert N.controlla_giornaliero(x) is x
    with pytest.raises(ValueError):
        N.controlla_giornaliero(x.isel(time=[0, 1, 3, 4]))
    with pytest.raises(ValueError):
        N.controlla_giornaliero(xr.DataArray([1.0, 2.0], dims="y"))
    orari = xr.DataArray([1.0, 2.0, 3.0], dims="time", coords={"time": pd.date_range("2001-01-01", periods=3, freq="12h")})
    with pytest.raises(ValueError):
        N.controlla_giornaliero(orari)


def test_giorno_calendario_29_febbraio():
    t = pd.to_datetime(["2000-02-28", "2000-02-29", "2000-03-01", "2001-02-28", "2001-03-01", "2000-12-31", "2001-12-31", "2001-01-01"])
    assert list(N.giorno_calendario(t)) == [59, 60, 61, 59, 61, 366, 366, 1]


def test_conta_sequenze_a_mano():
    m = serie("2001-01-01", "2001-01-11", 0.0).copy(data=np.array([1, 1, 0, 1, 1, 1, 0, 1, 1, 1, 1], dtype=bool))
    tot, ev, mx = N.conta_sequenze(m, 3)
    assert (int(tot), int(ev), int(mx)) == (7, 2, 4)
    tot, ev, mx = N.conta_sequenze(m, 5)
    assert (int(tot), int(ev), int(mx)) == (0, 0, 4)


# ---------------------------------------------------------------- ETCCDI senza percentili
def test_id_txn_dtr_a_mano():
    tx = _con(serie("2001-01-01", "2001-12-31", 5.0), [0, 1, 2], -1.0)
    tn = tx - 8.0
    tn = _con(tn, range(10, 15), tx.values[10:15] - 12.0)
    assert float(N.id_giorni(tx).sel(year=2001)) == 3
    assert float(N.txn(tx).sel(year=2001)) == -1.0
    assert float(N.dtr(tx, tn).sel(year=2001)) == pytest.approx((360 * 8 + 5 * 12) / 365)


def test_r10mm_sdii_cwd_a_mano():
    rr = serie("2001-01-01", "2001-12-31", 0.0)
    for i, v in enumerate([0.0, 0.5, 1.0, 3.0, 10.0, 20.0]):
        rr[i] = v
    assert float(N.r10mm(rr).sel(year=2001)) == 2           # 10 e 20 mm (>= 10)
    assert float(N.sdii(rr).sel(year=2001)) == pytest.approx(34 / 4)   # giorni umidi 1, 3, 10, 20
    rr2 = serie("2001-01-01", "2001-12-31", 0.0)
    rr2[[10, 11, 13, 14, 15]] = 2.0
    assert float(N.cwd(rr2).sel(year=2001)) == 3
    assert np.isnan(float(N.sdii(serie("2001-01-01", "2001-12-31", 0.5)).sel(year=2001)))


def test_gsl_a_mano():
    t = pd.date_range("2001-01-01", "2001-12-31")
    doy = t.day_of_year.values

    def f(warm, extra=None):
        v = np.where(warm(doy), 10.0, 0.0)
        if extra:
            extra(v)
        return serie("2001-01-01", "2001-12-31", lambda tt: v)
    g = N.gsl(f(lambda d: (d >= 20) & (d <= 300), lambda v: (v.__setitem__(slice(9, 14), 10.0), v.__setitem__(slice(199, 204), 0.0), v.__setitem__(slice(149, 170), 0.0))))
    # inizio doy 20 (la sequenza di 5 giorni a gennaio non conta), pausa fredda di 5 giorni in luglio e di 21 giorni a maggio ignorate, fine doy 300
    assert float(g.sel(year=2001)) == 281
    assert float(N.gsl(f(lambda d: d >= 20)).sel(year=2001)) == 346       # senza fine: fino al 31 dicembre
    assert float(N.gsl(f(lambda d: d < 0)).sel(year=2001)) == 0           # senza inizio
    # Tmedia esattamente 5 non e ne caldo ne freddo
    cinque = serie("2001-01-01", "2001-12-31", 5.0)
    assert float(N.gsl(cinque).sel(year=2001)) == 0


# ---------------------------------------------------------------- percentili di calendario
def rampa(t):
    return N.giorno_calendario(t).astype(float)


def test_soglie_percentile_a_mano():
    x = serie("2001-01-01", "2005-12-31", rampa)
    s90 = N.soglie_percentile(x, (2001, 2003), 0.9)
    s10 = N.soglie_percentile(x, (2001, 2003), 0.1)
    # chiave 100: campioni {98..102} x 3 anni = 15 valori; tipo 8: h = 15.3333*p + 1/3 -> 14.13 (x14 = x15 = 102) e 1.87 (x1 = x2 = 98)
    assert float(s90.sel(giorno_cal=100)) == pytest.approx(102.0)
    assert float(s10.sel(giorno_cal=100)) == pytest.approx(98.0)
    assert s90.attrs["periodo_base"] == "2001-2003" and s90.attrs["metodo_quantile"] == "median_unbiased"
    assert s90.sizes["giorno_cal"] == 366


def test_percentuali_wsdi_csdi_a_mano():
    x = serie("2001-01-01", "2005-12-31", rampa)
    t = x["time"].dt
    y05 = (t.year == 2005).values
    pos = np.where(y05)[0]
    caldo = x.copy(data=np.where(np.isin(np.arange(len(x)), pos[62:162]), x.values + 3, x.values))   # 100 giorni (dal 4 marzo)
    freddo = x.copy(data=np.where(np.isin(np.arange(len(x)), pos[62:162]), x.values - 3, x.values))
    base = (2001, 2003)
    r = N.tx90p(caldo, base)
    assert float(r.sel(year=2005)) == pytest.approx(100 * 100 / 365)
    assert float(r.sel(year=2002)) == 0.0
    assert r.attrs["periodo_base"] == "2001-2003" and r.attrs["units"] == "%"
    assert float(N.tn90p(caldo, base).sel(year=2005)) == pytest.approx(100 * 100 / 365)
    assert float(N.tx10p(freddo, base).sel(year=2005)) == pytest.approx(100 * 100 / 365)
    assert float(N.tn10p(freddo, base).sel(year=2005)) == pytest.approx(100 * 100 / 365)
    # WSDI/CSDI: una sequenza di 10 giorni e una di 5 giorni: conta solo la prima (>= 6)
    w = x.values.copy()
    w[pos[100:110]] += 3
    w[pos[200:205]] += 3
    wx = x.copy(data=w)
    assert float(N.wsdi(wx, base).sel(year=2005)) == 10
    c = x.values.copy()
    c[pos[100:110]] -= 3
    c[pos[200:205]] -= 3
    assert float(N.csdi(x.copy(data=c), base).sel(year=2005)) == 10
    assert float(N.wsdi(wx, base, min_giorni=5).sel(year=2005)) == 15


def test_soglie_con_rif_valuta_il_futuro_con_le_soglie_del_passato():
    pass_ = serie("2001-01-01", "2003-12-31", rampa)
    fut = serie("2030-01-01", "2030-12-31", lambda t: rampa(t) + 3)
    r = N.tx90p(fut, (2001, 2003), rif=pass_)
    # tutti i giorni sono > soglia (k + 2) tranne i bordi d'anno dove la finestra contiene i valori dell'anno prima (soglia alta)
    assert float(r.sel(year=2030)) > 98.0
    with pytest.raises(ValueError):
        N.tx90p(fut, (2001, 2003))   # base non contenuta nella serie


def test_base_non_bisestile_usa_media_per_il_29_febbraio():
    s = N.soglie_percentile(serie("2001-01-01", "2003-12-31", rampa), (2001, 2003), 0.9)
    assert float(s.sel(giorno_cal=60)) == pytest.approx((float(s.sel(giorno_cal=59)) + float(s.sel(giorno_cal=61))) / 2)


def test_r95_r99_a_mano():
    rr = serie("2001-01-01", "2002-12-31", 0.0)
    rr[0:20] = np.arange(1, 21, dtype=float)            # 2001: giorni umidi 1..20 mm
    rr[365 + 0:365 + 4] = [25.0, 19.6, 30.0, 20.0]       # 2002
    # tipo 8, n = 20: p95 -> h = 20.3333*0.95 + 1/3 = 19.648: x19 + 0.648*(x20-x19) = 19.648; p99 -> h > n -> x20 = 20
    assert float(N.r95ptot(rr, (2001, 2001)).sel(year=2002)) == pytest.approx(25 + 30 + 20)
    assert float(N.r99ptot(rr, (2001, 2001)).sel(year=2002)) == pytest.approx(25 + 30)
    assert N.r95ptot(rr, (2001, 2001)).attrs["periodo_base"] == "2001-2001"


# ---------------------------------------------------------------- EHF
def test_dmt_modi():
    tx = serie("2001-01-01", "2001-01-03", 0.0)
    tx[:] = [10.0, 20.0, 30.0]
    tn = tx.copy(data=[0.0, 2.0, 4.0])
    d = N.dmt(tx, tn).values
    assert d[0] == 6.0 and d[1] == 12.0 and np.isnan(d[2])
    assert list(N.dmt(tx, tn, "stesso_giorno").values) == [5.0, 11.0, 17.0]
    with pytest.raises(ValueError):
        N.dmt(tx, tn, "oraria")
    with pytest.raises(ValueError):
        N.dmt(tx, tn, "boh")


def test_ehf_a_mano():
    rif = serie("2000-01-01", "2001-12-31", 20.0)               # T95 = 20 esatto
    d = serie("2002-01-01", "2002-12-31", 20.0)
    d[99:102] = [26.0, 27.0, 28.0]
    e = N.ehf(d, (2000, 2001), rif=rif)
    assert float(e["t95"]) == pytest.approx(20.0)
    f = e["ehf"].values
    # giorno 99 (0-based): media3 = 27, sig = 7, accl = 7 -> 7 * 7 = 49
    assert f[99] == pytest.approx(49.0)
    assert f[98] == pytest.approx((73 / 3 - 20) ** 2)          # media3 = 73/3, sig = accl = 13/3 -> 169/9
    assert f[97] == pytest.approx(4.0)                          # media3 = 22, sig = accl = 2
    assert f[100] == pytest.approx(5.0 * (25 - 20.2))           # media3 = 25; media30 = (26 + 29*20)/30 = 20.2
    assert f[101] == pytest.approx((68 / 3 - 20) * (68 / 3 - 613 / 30))   # media3 = 68/3; media30 = (26+27+28*20)/30 = 613/30
    assert f[102] == pytest.approx(0.0) and f[96] == pytest.approx(0.0)
    assert np.isnan(f[0]) and np.isnan(f[-1])                    # prima dei 30 giorni e ultimi 2 giorni non calcolabili
    a = N.ehf_annuale(e["ehf"], soglia_ehf85=20.0)
    assert float(a["EHF_max"].sel(year=2002)) == pytest.approx(49.0)
    assert float(a["EHF_giorni"].sel(year=2002)) == 7           # giorni 97-101 positivi, ciascuno copre se stesso e i 2 successivi
    assert float(a["EHF_severi"].sel(year=2002)) == 2           # 49 e 24 >= 20 (169/9 = 18.8 no)
    assert float(a["EHF_estremi"].sel(year=2002)) == 0           # nessuno >= 60


def test_ehf_acclimatazione_minima_vale_uno():
    rif = serie("2000-01-01", "2001-12-31", 20.0)
    d = serie("2002-01-01", "2002-03-31", 20.0)
    d[0:60] = 21.0
    f = N.ehf(d, (2000, 2001), rif=rif)["ehf"].values
    # giorno 40: media3 = media30 = 21, accl = 0 < 1 -> EHF = sig * 1 = 1
    assert f[40] == pytest.approx(1.0)


def test_ehf85_a_mano():
    e = serie("2001-01-01", "2001-12-31", 0.0)
    e[0:10] = np.arange(1, 11, dtype=float)
    # tipo 8, n = 10 positivi: h = 10.3333*0.85 + 1/3 = 9.1167 -> 9 + 0.1167
    assert float(N.ehf85(e, (2001, 2001))) == pytest.approx(9.0 + (10.3333333 * 0.85 + 1 / 3 - 9))


# ---------------------------------------------------------------- Lancet
def test_ondata_lancet_a_mano():
    base_tx = serie("2001-01-01", "2001-12-31", 20.0)
    base_tx[355:] = 30.0       # 10 giorni a 30: il 95 percentile (tipo 8, h = 347.4) cade sui 355 giorni a 20
    base_tn = serie("2001-01-01", "2001-12-31", 10.0)
    base_tn[355:] = 15.0
    tx = serie("2002-01-01", "2002-12-31", 20.0)
    tn = serie("2002-01-01", "2002-12-31", 10.0)
    tx[9:12], tn[9:12] = 25.0, 12.0                   # evento A: 3 giorni
    tx[49], tn[49] = 25.0, 12.0                       # evento B: 1 giorno
    tx[99:101], tn[99:101] = 25.0, 12.0               # evento C: 2 giorni
    tx[199:205] = 25.0                                # solo Tmax: non conta
    tn[102:104] = 12.0                                # solo Tmin
    r2 = N.ondata_lancet(tx, tn, (2001, 2001), base_tx, base_tn, min_giorni=2)
    assert (float(r2["lancet_giorni"].sel(year=2002)), float(r2["lancet_eventi"].sel(year=2002))) == (5.0, 2.0)
    r3 = N.ondata_lancet(tx, tn, (2001, 2001), base_tx, base_tn, min_giorni=3)
    assert (float(r3["lancet_giorni"].sel(year=2002)), float(r3["lancet_eventi"].sel(year=2002))) == (3.0, 1.0)
    assert N.LANCET_MIN_GIORNI == {"2022-2025": 2, "2026": 3}
    assert r3.attrs["min_giorni"] == 3 and r3.attrs["periodo_base"] == "2001-2001"


# ---------------------------------------------------------------- Hargreaves e aridita
def test_ra_fao56_esempio_e_casi_limite():
    # FAO-56 esempio 8: 3 settembre (J = 246) a 20 gradi S, Ra = 32.2 MJ m-2 giorno-1 (valore pubblicato, riportato dal documento FAO)
    ra = float(N.radiazione_extraterrestre(-20.0, pd.to_datetime(["2001-09-03"])).squeeze())
    assert ra == pytest.approx(32.2, abs=0.1)
    # calcolo a mano all'equatore a J = 81: ws = pi/2, Ra = 1440/pi * 0.082 * dr * cos(delta)
    j = 81
    dr = 1 + 0.033 * math.cos(2 * math.pi * j / 365)
    de = 0.409 * math.sin(2 * math.pi * j / 365 - 1.39)
    atteso = 1440 / math.pi * 0.082 * dr * math.cos(de)
    ra0 = float(N.radiazione_extraterrestre(0.0, pd.to_datetime(["2001-03-22"])).squeeze())
    assert ra0 == pytest.approx(atteso, rel=1e-9) and 37.7 < ra0 < 38.0
    # notte polare (89 N, 21 dicembre): nessun NaN e Ra = 0
    polare = float(N.radiazione_extraterrestre(89.0, pd.to_datetime(["2001-12-21"])).squeeze())
    assert polare == pytest.approx(0.0, abs=1e-9)


def test_et0_hargreaves_a_mano():
    tx = serie("2001-09-03", "2001-09-03", 30.0)
    tn = serie("2001-09-03", "2001-09-03", 14.0)
    ra_mm = 0.408 * float(N.radiazione_extraterrestre(-20.0, tx["time"]).squeeze())
    atteso = 0.0023 * ra_mm * (22.0 + 17.8) * math.sqrt(16.0)
    assert float(N.et0_hargreaves(tx, tn, -20.0).squeeze()) == pytest.approx(atteso)
    assert float(N.et0_hargreaves(tx, tn, -20.0).squeeze()) == pytest.approx(4.81, abs=0.03)
    # Tmax < Tmin per errore: radice di zero, nessun NaN
    assert float(N.et0_hargreaves(tn, tx, -20.0).squeeze()) == 0.0


def test_classi_aridita_unep():
    c = N.classe_aridita(xr.DataArray([0.03, 0.05, 0.19, 0.2, 0.5, 0.64, 0.65, 1.2, np.nan]))
    assert list(c.values[:-1]) == [0, 1, 1, 2, 3, 3, 4, 4] and np.isnan(c.values[-1])
    assert [N.nome_classe_aridita(i) for i in range(5)] == ["iperarido", "arido", "semiarido", "subumido secco", "umido"]


# ---------------------------------------------------------------- GDD, Huglin, Winkler
def test_gdd_huglin_winkler_a_mano():
    tx, tn = serie("2001-01-01", "2001-12-31", 20.0), serie("2001-01-01", "2001-12-31", 10.0)
    tm = (tx + tn) / 2
    # aprile-ottobre = 30+31+30+31+31+30+31 = 214 giorni, (15 - 10) = 5 al giorno
    assert float(N.gdd(tm).sel(year=2001)) == 5 * 214
    assert float(N.gdd(tm, mesi=(4, 4)).sel(year=2001)) == 5 * 30
    # Huglin: ((15 - 10) + (20 - 10))/2 = 7.5 per 183 giorni (aprile-settembre) = 1372.5, per k
    assert float(N.huglin(tx, tn, 40.0).sel(year=2001)) == pytest.approx(1372.5)
    assert float(N.huglin(tx, tn, 45.0).sel(year=2001)) == pytest.approx(1372.5 * 1.04)
    assert float(N.huglin(tx, tn, 47.0).sel(year=2001)) == pytest.approx(1372.5 * 1.05)
    assert np.isnan(float(N.huglin(tx, tn, 51.0).sel(year=2001)))
    freddo = N.huglin(tx - 12, tn - 12, 45.0)           # (3-10 + 8-10)/2 < 0 -> 0 ogni giorno
    assert float(freddo.sel(year=2001)) == 0.0
    caldo = N.gdd((tx + 10 + tn + 10) / 2)
    assert float(N.classe_winkler(caldo).sel(year=2001)) == 5       # 15 * 214 = 3210
    assert float(N.classe_winkler(N.gdd(tm)).sel(year=2001)) == 1   # 1070


def test_k_huglin_soglie():
    lat = xr.DataArray([39.9, 40.0, 40.1, 42.0, 42.1, 44.0, 46.0, 48.0, 48.1, 50.0, 50.1, -45.0])
    k = N.k_huglin(lat).values
    attesi = [1.0, 1.0, 1.02, 1.02, 1.03, 1.03, 1.04, 1.05, 1.06, 1.06, np.nan, 1.04]
    assert np.allclose(k, attesi, equal_nan=True)


def test_classe_winkler_limiti_da_fahrenheit():
    assert N.WINKLER_LIMITI == pytest.approx((1388.889, 1666.667, 1944.444, 2222.222), abs=1e-3)
    c = N.classe_winkler(xr.DataArray([1000, 1388.8, 1388.9, 1666, 1667, 1944, 1945, 2222, 2223, np.nan]))
    assert list(c.values[:-1]) == [1, 1, 2, 2, 3, 3, 4, 4, 5] and np.isnan(c.values[-1])


# ---------------------------------------------------------------- assemblaggio ed etichette
def _cella(seed, lat, lon):
    rng = np.random.default_rng(seed)
    t = pd.date_range("2001-01-01", "2006-12-31", freq="D")
    stag = 12 * np.sin(2 * np.pi * (t.day_of_year.values - 110) / 365)
    tn = 10 + stag + rng.normal(0, 2, len(t))
    tx = tn + 8 + rng.normal(0, 1, len(t))
    rr = np.where(rng.random(len(t)) < 0.3, rng.gamma(1.5, 5.0, len(t)), 0.0)
    return t, tx, tn, rr


def test_calcola_indici_nuovi_coerenza_celle_ed_etichette():
    t, tx1, tn1, rr1 = _cella(1, 41.0, 12.0)
    _, tx2, tn2, rr2 = _cella(2, 45.0, 12.5)
    mk = lambda a, b: xr.DataArray(np.stack([a, b], axis=1), dims=("time", "latitude"), coords={"time": t, "latitude": [41.0, 45.0]})
    tx, tn, rr = mk(tx1, tx2), mk(tn1, tn2), mk(rr1, rr2)
    ds = N.calcola_indici_nuovi(tx, tn, rr, base=(2001, 2004))
    attesi = set(N.ETICHETTE) - set(N._FWI.INDICI)      # il FWI richiede i dati orari: non e nelle serie giornaliere
    assert attesi <= set(ds.data_vars)
    assert set(ds["TX90p"].dims) == {"year", "latitude"} and list(ds["year"].values) == list(range(2001, 2007))
    # una cella da sola da lo stesso risultato
    una = N.calcola_indici_nuovi(tx.isel(latitude=1), tn.isel(latitude=1), rr.isel(latitude=1), base=(2001, 2004))
    for v in ("TX90p", "WSDI", "GSL", "EHF_max", "EHF_giorni", "lancet_giorni", "R95pTOT", "huglin", "et0_hargreaves", "GDD_winkler", "DTR", "SDII"):
        np.testing.assert_allclose(ds[v].isel(latitude=1).values, una[v].values, equal_nan=True, err_msg=v)
    for v in ds.data_vars:
        assert ds[v].attrs["long_name"] == N.ETICHETTE[v] and ds[v].attrs["units"] == N.UNITA[v]
    assert ds["TX90p"].attrs["periodo_base"] == "2001-2004" and ds.attrs["bootstrap_zhang_2005"].startswith("non attivo")
    # valori plausibili
    assert float(ds["TX90p"].sel(year=slice(2001, 2004)).mean()) == pytest.approx(10.0, abs=3.0)
    assert (ds["winkler_class"].values >= 1).all() and (ds["winkler_class"].values <= 5).all()


def test_dizionari_coerenti_e_senza_collisioni():
    assert set(N.ETICHETTE) == set(N.UNITA) == set(N.DESCRIZIONI)
    import edh_labels
    base_originale = {"tmean", "TXx", "TNx", "TNn", "summer_days", "hot_days", "very_hot_days", "tropical_nights", "frost_days", "HDD", "CDD",
                      "HDD_eurostat", "CDD_eurostat", "heatwave_events", "heatwave_days", "heatwave_maxlen", "rh_mean", "wind_mean", "wind_max",
                      "prcptot", "prcptot_etccdi", "rx1day", "rx5day", "wet_days", "heavy_rain_days", "cdd_dry", "heat_index_max", "wbgt_shade_max"}
    assert not (set(N.ETICHETTE) & base_originale)
    for k, v in N.ETICHETTE.items():
        assert edh_labels.indicator_label(k) == v


def test_solo_senza_precipitazione_ne_latitudine():
    t, tx1, tn1, _ = _cella(3, 41.0, 12.0)
    tx = xr.DataArray(tx1, dims="time", coords={"time": t})
    tn = xr.DataArray(tn1, dims="time", coords={"time": t})
    ds = N.calcola_indici_nuovi(tx, tn, None, base=(2001, 2004), famiglie=("etccdi", "ehf", "lancet"))
    assert "R95pTOT" not in ds and "TX90p" in ds
    with pytest.raises(ValueError):
        N.calcola_indici_nuovi(tx, tn, None, base=(2001, 2004), famiglie=("et0",))
    ds = N.calcola_indici_nuovi(tx, tn, None, base=(2001, 2004), famiglie=("et0", "vite"), lat=41.0)
    assert "et0_hargreaves" in ds and "aridity_index" not in ds


def test_registrazione_unita_e_descrizioni_nei_moduli_esistenti():
    import edh_excel
    import edh_report_vars
    for k in N.ETICHETTE:
        assert edh_excel.indicator_unit(k) == N.UNITA[k]
        assert edh_report_vars.DESCR[k] == N.DESCRIZIONI[k]
    # gli indicatori esistenti non cambiano
    assert edh_excel.indicator_unit("frost_days") == "giorni/anno" and edh_excel.indicator_unit("TXx") == "degC"
    assert "R95pTOT" in edh_report_vars.RAIN


def _raw_orario(inizio, fine, offset=0.0):
    t = pd.date_range(inizio, fine + " 23:00", freq="h")
    lat = np.array([41.0, 45.0])
    ore = np.asarray(t.hour)
    doy = np.asarray(t.day_of_year)
    t2m = 288.15 + offset + 10 * np.sin(2 * np.pi * (doy - 110) / 365) + 4 * np.sin(2 * np.pi * (ore - 9) / 24)
    shape = (len(t), 2, 1)
    mk = lambda v: xr.DataArray(np.broadcast_to(np.asarray(v, dtype=float).reshape(-1, 1, 1), shape).copy(), dims=("time", "latitude", "longitude"),
                                coords={"time": t, "latitude": lat, "longitude": [12.0]})
    pr = np.where(doy % 3 == 0, 2.0 / 3600, 0.0)
    ds = xr.Dataset({"t2m": mk(t2m), "d2m": mk(t2m - 5), "u10": mk(1.0), "v10": mk(1.0), "avg_tprate": mk(pr)})
    return ds


def test_indici_nuovi_da_clim_con_dati_orari_sintetici():
    clim = {"raw_h": _raw_orario("2001-01-01", "2003-12-31"), "raw_f": _raw_orario("2030-01-01", "2031-12-31", offset=3.0)}
    g = N.giornalieri_da_raw(clim["raw_h"])
    assert g["tx"].sizes["time"] == 365 * 3 and float(g["tx"].isel(time=0, latitude=0, longitude=0)) > float(g["tn"].isel(time=0, latitude=0, longitude=0))
    # pr_mm_h = tprate * 3600 = 2 mm/h per 24 ore nei giorni con doy multiplo di 3: 48 mm/giorno
    assert float(g["rr"].max()) == pytest.approx(48.0)
    r = N.indici_nuovi_da_clim(clim, base=(2001, 2003))
    assert list(r["ind_h"]["year"].values) == [2001, 2002, 2003] and list(r["ind_f"]["year"].values) == [2030, 2031]
    # il futuro piu caldo di 3 K rispetto alla base: quasi tutti i giorni sopra il 90 percentile del passato
    assert float(r["ind_f"]["TX90p"].min()) > 95.0
    assert float(r["ind_f"]["TX10p"].max()) < 1.0
    assert float(r["ind_f"]["GDD_winkler"].mean()) > float(r["ind_h"]["GDD_winkler"].mean())
    assert "clim" not in r and set(clim) == {"raw_h", "raw_f"}   # clim non viene modificato
    with pytest.raises(ValueError):
        N.indici_nuovi_da_clim(clim, base=(1995, 2014))


# ---------------------------------------------------------------- periodo di base dinamico e durata minima Lancet
import warnings


def _senza_avvisi(f, *a, **k):
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        return f(*a, **k)


@pytest.mark.parametrize("anni, atteso, n, avviso", [
    (range(2013, 2015), (2013, 2014), 2, True),          # 2 anni: intero storico, con avviso
    (range(1990, 2015), (1990, 2014), 25, True),         # 25 anni: intero storico, con avviso
    (range(1995, 2025), (1995, 2024), 30, False),        # esattamente 30: nessun avviso
    (range(1990, 2026), (1996, 2025), 30, False),        # 36 anni: ultimi 30
    (range(1950, 2026), (1996, 2025), 30, False),        # 76 anni: ultimi 30
])
def test_risolvi_base_automatica_su_range_diversi(anni, atteso, n, avviso):
    if avviso:
        with pytest.warns(UserWarning, match="meno dei 30"):
            r = N.risolvi_base(anni)
        assert "meno dei 30" in r["avviso"] and str(n) in r["avviso"]
    else:
        r = _senza_avvisi(N.risolvi_base, anni)
        assert r["avviso"] == ""
    assert r["base"] == atteso and r["n_anni"] == n and r["origine"] == "automatico" and r["storico"] == (min(anni), max(anni))


def test_risolvi_base_override_manuale_e_parziale():
    anni = range(1990, 2026)
    r = _senza_avvisi(N.risolvi_base, anni, 1990, 2019)
    assert r["base"] == (1990, 2019) and r["n_anni"] == 30 and r["origine"] == "manuale"
    with pytest.warns(UserWarning):
        r = N.risolvi_base(anni, 2000, 2010)
    assert r["base"] == (2000, 2010) and r["n_anni"] == 11 and r["origine"] == "manuale" and r["avviso"]
    r = _senza_avvisi(N.risolvi_base, anni, inizio=1996)          # solo inizio: fine = ultimo anno
    assert r["base"] == (1996, 2025) and r["origine"] == "manuale"
    with pytest.warns(UserWarning):
        r = N.risolvi_base(anni, fine=2010)                       # solo fine: inizio = max(primo, fine - 29)
    assert r["base"] == (1990, 2010) and r["n_anni"] == 21
    r = _senza_avvisi(N.risolvi_base, anni, fine=2020)
    assert r["base"] == (1991, 2020)
    for bad in ((2000, 1999), (1980, 2000), (2000, 2030)):
        with pytest.raises(ValueError):
            N.risolvi_base(anni, *bad)
    with pytest.raises(ValueError):
        N.risolvi_base([])


def test_risolvi_base_conta_gli_anni_presenti_nei_dati():
    with pytest.warns(UserWarning):
        r = N.risolvi_base([1990, 1991, 1995, 2020])
    assert r["base"] == (1991, 2020) and r["n_anni"] == 3 and r["storico"] == (1990, 2020)


def _clim_anni(a0, a1):
    return {"raw_h": _raw_orario(f"{a0}-01-01", f"{a1}-12-31"), "raw_f": _raw_orario("2030-01-01", "2030-12-31", offset=2.0)}


@pytest.mark.parametrize("a0, a1, atteso, n", [(2013, 2014, (2013, 2014), 2), (2011, 2014, (2011, 2014), 4)])
def test_da_clim_base_automatica_dichiarata_nei_risultati(a0, a1, atteso, n):
    clim = _clim_anni(a0, a1)
    with pytest.warns(UserWarning, match="meno dei 30"):
        r = N.indici_nuovi_da_clim(clim, famiglie=("etccdi", "ehf", "lancet"))
    assert r["base"]["base"] == atteso and r["base"]["n_anni"] == n and r["base"]["origine"] == "automatico"
    for k in ("ind_h", "ind_f"):
        ds = r[k]
        assert ds.attrs["periodo_base"] == f"{atteso[0]}-{atteso[1]}" and ds.attrs["periodo_base_anni"] == n
        assert ds.attrs["periodo_base_origine"] == "automatico" and "meno dei 30" in ds.attrs["periodo_base_avviso"]
        for v in ("TX90p", "WSDI", "R95pTOT", "EHF_giorni", "lancet_giorni"):
            assert ds[v].attrs["periodo_base"] == f"{atteso[0]}-{atteso[1]}", v


def test_da_clim_override_manuale_e_conflitti():
    clim = _clim_anni(2011, 2014)
    r = N.indici_nuovi_da_clim(clim, base_inizio=2012, base_fine=2013, famiglie=("etccdi",))
    assert r["base"]["base"] == (2012, 2013) and r["base"]["origine"] == "manuale"
    assert r["ind_h"].attrs["periodo_base"] == "2012-2013" and r["ind_h"].attrs["periodo_base_origine"] == "manuale"
    r2 = N.indici_nuovi_da_clim(clim, base=(2011, 2014), famiglie=("etccdi",))
    assert r2["base"]["base"] == (2011, 2014) and r2["base"]["origine"] == "manuale"
    with pytest.raises(ValueError):
        N.indici_nuovi_da_clim(clim, base=(2011, 2014), base_inizio=2012)
    with pytest.raises(ValueError):
        N.indici_nuovi_da_clim(clim, base_inizio=2005, base_fine=2013)       # fuori dallo storico
    # base diversa => soglie diverse => risultati diversi
    a = N.indici_nuovi_da_clim(clim, base=(2011, 2012), famiglie=("etccdi",))["ind_f"]["TX90p"]
    b = N.indici_nuovi_da_clim(clim, base=(2013, 2014), famiglie=("etccdi",))["ind_f"]["TX90p"]
    assert a.attrs["periodo_base"] != b.attrs["periodo_base"]


def test_calcola_base_none_usa_la_serie_di_riferimento():
    t_h = serie("2001-01-01", "2003-12-31", 20.0)
    tx_f = serie("2010-01-01", "2010-12-31", 25.0)
    tn_f = serie("2010-01-01", "2010-12-31", 12.0)
    with pytest.warns(UserWarning):
        ds = N.calcola_indici_nuovi(tx_f, tn_f, base=None, rif={"tx": t_h, "tn": t_h - 10}, famiglie=("etccdi",))
    assert ds.attrs["periodo_base"] == "2001-2003" and ds.attrs["periodo_base_origine"] == "automatico"


def test_lancet_durata_minima_configurabile_e_attributi():
    base_tx = serie("2001-01-01", "2001-12-31", 20.0); base_tx[355:] = 30.0
    base_tn = serie("2001-01-01", "2001-12-31", 10.0); base_tn[355:] = 15.0
    tx = serie("2002-01-01", "2002-12-31", 20.0)
    tn = serie("2002-01-01", "2002-12-31", 10.0)
    tx[9:12], tn[9:12] = 25.0, 12.0
    tx[49], tn[49] = 25.0, 12.0
    tx[99:101], tn[99:101] = 25.0, 12.0
    rif = {"tx": base_tx, "tn": base_tn}
    d2 = N.calcola_indici_nuovi(tx, tn, base=(2001, 2001), rif=rif, famiglie=("lancet",))       # predefinito 2 giorni
    d3 = N.calcola_indici_nuovi(tx, tn, base=(2001, 2001), rif=rif, famiglie=("lancet",), lancet_min_giorni=3)
    assert float(d2["lancet_giorni"].sel(year=2002)) == 5.0 and d2.attrs["lancet_min_giorni"] == 2
    assert float(d3["lancet_giorni"].sel(year=2002)) == 3.0 and d3.attrs["lancet_min_giorni"] == 3
    for bad in (0, -1, 2.5, None):
        with pytest.raises(ValueError):
            N.calcola_indici_nuovi(tx, tn, base=(2001, 2001), rif=rif, famiglie=("lancet",), lancet_min_giorni=bad)


def _celle_notebook():
    import json
    from pathlib import Path
    nb = json.loads((Path(__file__).parent / "pipeline_unica_edh.ipynb").read_text(encoding="utf-8"))
    return {c["id"]: "".join(c["source"]) for c in nb["cells"]}, [("".join(c["source"])) for c in nb["cells"]]


def test_notebook_parametri_lancet_e_base_nella_cella_avanzate_6c():
    celle, tutte = _celle_notebook()
    prima = next(s for s in tutte if "#@param" in s)              # configurazione: solo gli interruttori
    av = celle["cav06c000"]                                       # dal 09/12/2026 i parametri sono in «Avanzate – sezione 6c»
    assert 'INDICI_LANCET_MIN_GIORNI = 2  #@param [2, 3]' in av
    assert 'INDICI_BASE_INIZIO = ""  #@param {type:"string"}' in av and 'INDICI_BASE_FINE = ""  #@param {type:"string"}' in av
    assert "RUN_INDICI_NUOVI = True" in prima and "INDICI_NEL_REPORT = True  #@param" in av and "RUN_MAPPE_DATI = True" in prima      # default True per decisione del proprietario (costo: docs/MEMORIA.md)


def _esegui_6c(tmp_path, **cfg):
    celle, _ = _celle_notebook()
    codice = celle["c6c000002"]
    clim = _clim_anni(2011, 2014)
    clim.setdefault("windows", ((2011, 2012), (2013, 2014)))   # la cella 6c scrive anche le statistiche tra celle, che usano le finestre di clim
    g = {"RUN_INDICI_NUOVI": True, "out": {"climate": clim}, "OUTDIR": str(tmp_path), "INDICI_BASE_INIZIO": "", "INDICI_BASE_FINE": "",
         "INDICI_LANCET_MIN_GIORNI": 2, "INDICI_BOOTSTRAP_ZHANG": False, "INDICI_MENSILI": True, "_richiede": lambda *n: None, "display": lambda x: None}
    g.update(cfg)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        exec(compile(codice, "cella_6c", "exec"), g)
    import json
    return g, json.loads((tmp_path / "indici_nuovi_periodo_base.json").read_text(encoding="utf-8"))


def test_cella_6c_passa_base_e_durata_lancet_al_modulo(tmp_path):
    g, j = _esegui_6c(tmp_path)
    assert j["base"] == [2011, 2014] and j["origine"] == "automatico" and j["n_anni"] == 4 and j["avviso"] and j["lancet_min_giorni"] == 2
    assert g["indici_nuovi"]["ind_h"].attrs["lancet_min_giorni"] == 2
    b = tmp_path / "b"; b.mkdir()
    g, j = _esegui_6c(b, INDICI_BASE_INIZIO="2012", INDICI_BASE_FINE=" 2013 ", INDICI_LANCET_MIN_GIORNI=3)
    assert j["base"] == [2012, 2013] and j["origine"] == "manuale" and j["lancet_min_giorni"] == 3
    assert g["indici_nuovi"]["ind_f"].attrs["lancet_min_giorni"] == 3 and g["indici_nuovi"]["ind_f"].attrs["periodo_base"] == "2012-2013"
    assert (b / "indici_nuovi_storico.csv").exists() and (b / "indici_nuovi_futuro.csv").exists()
    assert (b / "indici_nuovi_statistiche_spaziali.csv").exists() and (b / "indici_nuovi_classi.csv").exists()   # statistiche tra celle e classi
