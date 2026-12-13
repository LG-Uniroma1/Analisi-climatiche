# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Test di edh_siccita (SPI e SPEI): valori a mano, ricostruzione di parametri noti, confronto con xclim, periodo di riferimento e serie brevi. Dati sintetici, nessuna rete."""
import warnings

import numpy as np
import pandas as pd
import pytest
import xarray as xr
from scipy import special, stats

import edh_siccita as S


def _giornaliera(inizio="1980-01-01", fine="2019-12-31", seed=1, scala=8.0, calendario="standard", coords=None):
    t = xr.date_range(inizio, fine, freq="D", calendar=calendario, use_cftime=calendario != "standard")
    rng = np.random.default_rng(seed)
    doy = np.asarray(t.day_of_year)
    p = np.where(rng.random(len(t)) < 0.25 + 0.1 * np.cos(doy / 365 * 2 * np.pi), rng.gamma(0.7, scala, len(t)), 0.0)
    return xr.DataArray(p, dims="time", coords={"time": t}, name="rr")


def _mensile(valori, inizio="1980-01"):
    t = pd.date_range(inizio + "-01", periods=len(valori), freq="MS")
    return xr.DataArray(np.asarray(valori, dtype=float), dims="time", coords={"time": t}, name="x")


# ---------------------------------------------------------------- serie mensili e accumuli
def test_mensile_somma_e_mesi_incompleti():
    rr = _giornaliera("2000-01-01", "2000-12-31", scala=5.0)
    m = S.mensile_da_giornaliera(rr)
    assert len(m) == 12
    assert float(m[0]) == pytest.approx(float(rr.sel(time="2000-01").sum()))
    parziale = rr.sel(time=slice("2000-01-15", "2000-12-31"))
    assert np.isnan(S.mensile_da_giornaliera(parziale)[0]) and not np.isnan(S.mensile_da_giornaliera(parziale)[1])
    buco = rr.copy()
    buco[40] = np.nan
    assert np.isnan(S.mensile_da_giornaliera(buco)[1])


@pytest.mark.parametrize("cal,giorni", [("noleap", 365), ("360_day", 360), ("standard", 366)])
def test_mensile_calendari(cal, giorni):
    rr = _giornaliera("2000-01-01", "2000-12-30" if cal == "360_day" else "2000-12-31", calendario=cal, scala=5.0)
    m = S.mensile_da_giornaliera(rr)
    assert len(m) == 12 and np.isfinite(m.values).all()
    assert float(m.sum()) == pytest.approx(float(rr.sum()))
    z = S.standardizza(m, 1, "gamma", avvisa=False)
    assert z.shape == m.shape


def test_accumula_somme_e_nan_iniziali():
    a = np.arange(1.0, 25.0).reshape(2, 12)
    r = S.accumula(a, 3)
    assert np.isnan(r.reshape(-1)[:2]).all()
    assert r[0, 2] == 6.0 and r[1, 0] == 11 + 12 + 13 and r[1, 11] == 22 + 23 + 24
    assert np.array_equal(S.accumula(a, 1), a)
    assert np.isnan(S.accumula(np.where(np.arange(24).reshape(2, 12) == 5, np.nan, a), 3).reshape(-1)[5:8]).all()


def test_griglia_serie_che_non_parte_da_gennaio():
    m = _mensile(np.arange(1.0, 9.0), "1999-10")     # ottobre 1999 - maggio 2000
    arr, y0, iy, im, sp, co = S._griglia(m)
    assert arr.shape == (2, 12) and y0 == 1999
    assert arr[0, 9] == 1.0 and arr[1, 4] == 8.0 and np.isnan(arr[0, :9]).all() and np.isnan(arr[1, 5:]).all()


# ---------------------------------------------------------------- gamma e SPI
def test_gamma_ricostruisce_parametri_e_zeri():
    rng = np.random.default_rng(3)
    x = rng.gamma(2.0, 30.0, 6000)
    x[rng.random(6000) < 0.2] = 0.0
    q, a, b = S.adatta_gamma(x)
    assert float(q) == pytest.approx(0.2, abs=0.02)
    assert float(a) == pytest.approx(2.0, rel=0.05) and float(b) == pytest.approx(30.0, rel=0.05)


def test_gamma_formula_di_thom_a_mano():
    x = np.array([10.0, 20.0, 30.0, 40.0, 50.0, 60.0, 70.0, 80.0, 90.0, 100.0, 0.0])
    q, a, b = S.adatta_gamma(x)
    pos = x[x > 0]
    A = np.log(pos.mean()) - np.log(pos).mean()
    alfa = (1 + np.sqrt(1 + 4 * A / 3)) / (4 * A)
    assert float(q) == pytest.approx(1 / 11) and float(a) == pytest.approx(alfa) and float(b) == pytest.approx(pos.mean() / alfa)


def test_gamma_a_spi_valori_noti():
    q, a, b = 0.1, 2.0, 30.0
    x = np.array([0.0, 20.0, 60.0, 200.0])
    z = S.gamma_a_spi(x, q, a, b)
    atteso = special.ndtri(q + (1 - q) * stats.gamma.cdf(x, a, scale=b))
    assert np.allclose(z, atteso)
    assert z[0] == pytest.approx(special.ndtri(0.1))        # x = 0: H = q
    assert np.all(np.diff(z) > 0)
    # un valore al 50 percentile della mista vale 0
    x50 = stats.gamma.ppf((0.5 - q) / (1 - q), a, scale=b)
    assert float(S.gamma_a_spi(x50, q, a, b)) == pytest.approx(0.0, abs=1e-9)
    assert np.isnan(S.gamma_a_spi(np.nan, q, a, b))


def test_gamma_pochi_dati_o_senza_variabilita_nan():
    assert np.isnan(S.adatta_gamma(np.arange(1.0, 9.0))[1])            # 8 anni < MIN_ANNI_RIF
    assert np.isnan(S.adatta_gamma(np.full(20, 5.0))[1])               # nessuna variabilita
    assert np.isnan(S.adatta_gamma(np.r_[np.zeros(18), 4.0, 5.0])[1])  # 2 valori positivi


def test_spi_sul_riferimento_ha_media_zero_e_deviazione_uno():
    rr = _giornaliera()
    for n in (1, 3, 6, 12):
        z = S.spi_mensile(rr, n, avvisa=False).values
        z = z[np.isfinite(z)]
        assert abs(z.mean()) < 0.05 and abs(z.std() - 1) < 0.05
        assert (z <= -1).mean() == pytest.approx(0.1587, abs=0.04)


def test_spi_scala_3_e_il_totale_di_3_mesi():
    rr = _giornaliera()
    m = S.mensile_da_giornaliera(rr)
    z3 = S.spi_mensile(rr, 3, avvisa=False)
    z1_su_somme = S.standardizza(m.rolling(time=3).sum(), 1, "gamma", avvisa=False)
    assert np.isnan(z3.values[:2]).all()
    assert np.allclose(z3.values[2:], z1_su_somme.values[2:], atol=1e-9)


def test_spi_differenziale_xclim():
    C = pytest.importorskip("xclim.compute")
    rr = _giornaliera(seed=5)
    m = S.mensile_da_giornaliera(rr)
    flusso = (m / m["time"].dt.days_in_month / 86400).assign_attrs(units="kg m-2 s-1")
    for n in (1, 3, 6, 12):
        mio = S.standardizza(m, n, "gamma", avvisa=False).values
        x = C.standardized_precipitation_index(flusso, freq="MS", window=n, dist="gamma", method="APP", fitkwargs={"floc": 0}).values
        ok = np.isfinite(mio) & np.isfinite(x)
        assert ok.sum() > 400
        assert np.corrcoef(mio[ok], x[ok])[0, 1] > 0.999
        assert np.abs(mio - x)[ok].max() < 0.2      # xclim non tratta i totali nulli e usa la media del flusso (non la somma) sui mesi di lunghezza diversa
        assert np.abs(mio - x)[ok].mean() < 0.04


# ---------------------------------------------------------------- PWM e log-logistica
def test_pwm_non_distorti_a_mano():
    w0, w1, w2, n = S.pwm_non_distorti(np.array([3.0, 1.0, 2.0]))     # l'ordine non conta
    assert float(w0) == pytest.approx(2.0) and float(w1) == pytest.approx(2 / 3) and float(w2) == pytest.approx(1 / 3) and float(n) == 3
    w0, w1, w2, n = S.pwm_non_distorti(np.array([1.0, np.nan, 2.0, 3.0]))     # i NaN sono ignorati
    assert float(w0) == pytest.approx(2.0) and float(n) == 3
    assert np.isnan(S.pwm_non_distorti(np.array([1.0, 2.0]))[0])


def test_loglogistica_ricostruisce_parametri_noti():
    a, b, g = 60.0, 5.0, -80.0
    x = stats.fisk.rvs(c=b, loc=g, scale=a, size=6000, random_state=np.random.default_rng(2))
    al, be, ga = S.adatta_loglogistica(x)
    assert float(al) == pytest.approx(a, rel=0.08) and float(be) == pytest.approx(b, rel=0.08) and float(ga) == pytest.approx(g, rel=0.08)
    z = S.loglogistica_a_spei(x, al, be, ga)
    zt = special.ndtri(stats.fisk.cdf(x, c=b, loc=g, scale=a))
    assert np.abs(z - zt).max() < 0.2 and abs(z.mean()) < 0.05 and abs(z.std() - 1) < 0.05


def test_loglogistica_valori_di_funzione_noti():
    # F(gamma + alfa) = 1/2 per ogni beta
    assert float(S.loglogistica_a_spei(-80.0 + 60.0, 60.0, 5.0, -80.0)) == pytest.approx(0.0, abs=1e-12)
    # F = 1/(1 + (alfa/(x - gamma))^beta): per x - gamma = 2 alfa e beta = 2, F = 1/(1 + 1/4) = 0.8
    assert float(S.loglogistica_a_spei(120.0 + 0.0, 60.0, 2.0, 0.0)) == pytest.approx(special.ndtri(0.8))
    # sotto il limite inferiore gamma: probabilita ~ 0, valore molto negativo ma finito
    z = float(S.loglogistica_a_spei(-100.0, 60.0, 5.0, -80.0))
    assert np.isfinite(z) and z < -4


def test_loglogistica_senza_soluzione_e_nan():
    x = np.linspace(-1, 1, 40)               # simmetrica: asimmetria L nulla, beta non finito
    assert np.isnan(S.adatta_loglogistica(x)[0])
    assert np.isnan(S.adatta_loglogistica(np.arange(1.0, 8.0))[0])          # meno di MIN_ANNI_RIF anni


def test_spei_differenziale_xclim_massima_verosimiglianza():
    C = pytest.importorskip("xclim.compute")
    a, b, g = 60.0, 5.0, -80.0
    t = pd.date_range("1700-01-01", periods=12 * 250, freq="MS")
    xs = stats.fisk.rvs(c=b, loc=g, scale=a, size=len(t), random_state=np.random.default_rng(2))
    wb = xr.DataArray(xs, dims="time", coords={"time": t}, name="wb")
    mio = S.standardizza(wb, 1, "loglogistica", avvisa=False).values
    x = C.standardized_precipitation_evapotranspiration_index(wb=wb.assign_attrs(units="mm/d"), freq=None, window=1, dist="fisk", method="ML").values
    ok = np.isfinite(mio) & np.isfinite(x)
    assert ok.sum() > 2500
    d = np.abs(mio - x)[ok]
    zt = special.ndtri(stats.fisk.cdf(xs, c=b, loc=g, scale=a))
    assert np.median(d) < 0.05 and np.quantile(d, 0.95) < 0.2        # xclim: ML a 3 parametri; qui PWM non distorti (xclim non li ha senza lmoments3)
    assert np.corrcoef(mio[ok], x[ok])[0, 1] > 0.995
    assert np.median(np.abs(mio - zt)) < 0.1


# ---------------------------------------------------------------- periodo di riferimento
def test_storico_applicato_al_futuro_stessi_totali_stesso_indice():
    mh = S.mensile_da_giornaliera(_giornaliera("1990-01-01", "2019-12-31", seed=4))
    mf = mh.assign_coords(time=mh["time"].to_index() + pd.DateOffset(years=60))        # futuro con gli stessi totali mensili del passato
    for dist in ("gamma",):
        zh = S.standardizza(mh, 6, dist, avvisa=False)
        zf = S.standardizza(mf, 6, dist, rif_m=mh, avvisa=False)
        assert np.allclose(zh.values, zf.values, equal_nan=True) and np.isfinite(zf.values[5:]).all()
        assert zf.attrs["siccita_rif_periodo"] == zh.attrs["siccita_rif_periodo"] == "1990-2019"


def test_futuro_piu_secco_ha_indice_piu_basso_e_parametri_dello_storico():
    hist = _giornaliera("1990-01-01", "2019-12-31", seed=4)
    f_ = _giornaliera("2050-01-01", "2079-12-31", seed=9)
    secco = f_ * 0.6
    z_sec = S.spi_mensile(secco, 6, rif_rr=hist, avvisa=False)
    z_pari = S.spi_mensile(f_, 6, rif_rr=hist, avvisa=False)
    assert np.nanmean(z_sec.values) < np.nanmean(z_pari.values) - 0.3
    assert abs(np.nanmean(z_pari.values)) < 0.6        # stesso clima del riferimento: indice quasi centrato (30 anni con altro seme: errore di campionamento)
    assert np.nanmean(z_sec.values) < -0.8
    # senza il riferimento storico il futuro secco sarebbe ricentrato su 0: e proprio cio che il riferimento evita
    z_auto = S.spi_mensile(secco, 6, avvisa=False)
    assert abs(np.nanmean(z_auto.values)) < 0.05


def test_rif_anni_restringe_il_campione():
    rr = _giornaliera()
    z = S.spi_mensile(rr, 3, rif_anni=(1985, 2004), avvisa=False)
    assert z.attrs["siccita_rif_periodo"] == "1985-2004" and z.attrs["siccita_rif_anni"] == 20
    tutti = S.spi_mensile(rr, 3, avvisa=False)
    assert z.attrs["siccita_rif_anni"] < tutti.attrs["siccita_rif_anni"]
    assert not np.allclose(z.values[2:], tutti.values[2:])


def test_meno_di_30_anni_avvisa_e_sotto_10_da_nan():
    rr20 = _giornaliera("2000-01-01", "2019-12-31")
    with pytest.warns(UserWarning, match="almeno 30"):
        z = S.spi_mensile(rr20, 1)
    assert "30" in z.attrs["siccita_avviso"] and z.attrs["siccita_rif_anni"] == 20 and np.isfinite(z.values).all()
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        S.spi_mensile(rr20, 1, avvisa=False)       # nessun avviso se non richiesto
        S.spi_mensile(_giornaliera(), 1)             # 40 anni: nessun avviso
    rr8 = _giornaliera("2010-01-01", "2017-12-31")
    with pytest.warns(UserWarning, match="minimo"):
        z8 = S.spi_mensile(rr8, 1)
    assert np.isnan(z8.values).all() and "minimo" in z8.attrs["siccita_avviso"]


def test_glo_ripiego_con_asimmetria_negativa_parametri_noti():
    # logistica generalizzata con k = 0,3 (asimmetria negativa), xi = 50, alfa = 20: x = xi + alfa (1 - exp(-k y)) / k, y logistica standard
    rng = np.random.default_rng(8)
    y = rng.logistic(size=6000)
    xi, al, k = 50.0, 20.0, 0.3
    x = xi + al * (1.0 - np.exp(-k * y)) / k
    tipo, p1, p2, p3 = S.adatta_spei(x)
    assert int(tipo) == 1 and float(p1) == pytest.approx(xi, rel=0.1) and float(p2) == pytest.approx(al, rel=0.1) and float(p3) == pytest.approx(k, abs=0.06)
    z = S.spei_da_parametri(x, tipo, p1, p2, p3)
    zt = special.ndtri(1 / (1 + np.exp(-y)))
    assert np.abs(z - zt).max() < 0.35 and abs(z.mean()) < 0.05 and abs(z.std() - 1) < 0.05
    # k = 0: logistica: F = 1/(1 + exp(-(x - xi)/alfa)), mediana = xi
    assert float(S.spei_da_parametri(10.0, 1, 10.0, 5.0, 0.0)) == pytest.approx(0.0, abs=1e-12)
    assert float(S.spei_da_parametri(15.0, 1, 10.0, 5.0, 0.0)) == pytest.approx(special.ndtri(1 / (1 + np.exp(-1.0))))
    # oltre il limite superiore xi + alfa/k la probabilita e 1: valore alto ma finito
    zz = float(S.spei_da_parametri(1000.0, 1, 10.0, 5.0, 0.5))
    assert np.isfinite(zz) and zz > 4
    # il tipo 0 (log-logistica) resta quello dell'articolo quando l'asimmetria e positiva
    x2 = stats.fisk.rvs(c=5, loc=-80, scale=60, size=300, random_state=np.random.default_rng(1))
    assert int(S.adatta_spei(x2)[0]) == 0 and np.allclose(S.adatta_spei(x2)[1:], S.adatta_loglogistica(x2))


def test_ripiego_e_fit_falliti_dichiarati():
    t = pd.date_range("1980-01-01", periods=12 * 30, freq="MS")
    x = np.tile(np.linspace(-1, 1, 30), 12).reshape(12, 30).T.reshape(-1)     # ogni mese del calendario ha un campione simmetrico: tau3 = 0
    z = S.standardizza(xr.DataArray(x, dims="time", coords={"time": t}), 1, "loglogistica", avvisa=False)
    assert np.isfinite(z.values).all() and z.attrs["siccita_ripiego_glo"] == 1.0 and z.attrs["siccita_fit_falliti"] == 0.0
    assert abs(float(z.mean())) < 1e-6
    costante = S.standardizza(xr.DataArray(np.ones(12 * 30), dims="time", coords={"time": t}), 1, "loglogistica", avvisa=False)
    assert np.isnan(costante.values).all() and costante.attrs["siccita_fit_falliti"] == 1.0
    ok = S.standardizza(_mensile(stats.fisk.rvs(c=5, loc=-80, scale=60, size=12 * 40, random_state=np.random.default_rng(1))), 1, "loglogistica", avvisa=False)
    assert ok.attrs["siccita_fit_falliti"] == 0.0


def test_errori():
    m = _mensile(np.arange(60.0))
    with pytest.raises(ValueError):
        S.standardizza(m, 3, "weibull")
    with pytest.raises(ValueError):
        S.standardizza(m, 0, "gamma")
    with pytest.raises(ValueError):
        S.standardizza(m, 1.5, "gamma")
    with pytest.raises(ValueError):
        S.spei_mensile(_giornaliera(), _giornaliera(), 3, rif_rr=_giornaliera())
    g = m.expand_dims(lat=2).transpose("time", "lat")
    with pytest.raises(ValueError):
        S.standardizza(g, 1, "gamma", rif_m=m)


# ---------------------------------------------------------------- indici annuali
def test_indici_annuali_da_mensile_min_conteggio_e_anni_incompleti():
    t = pd.date_range("2000-01-01", periods=36, freq="MS")
    v = np.zeros(36)
    v[[1, 5, 9]] = [-1.0, -2.5, -0.99]        # 2000: -1,  -2.5, -0,99 -> min -2.5, 2 mesi <= -1
    v[14] = -1.2                              # 2001
    v[30] = -3.0                              # 2002
    z = xr.DataArray(v, dims="time", coords={"time": t}).where(~((t.year == 2002) & (t.month == 12)))
    ds = S.indici_annuali_da_mensile(z, "SPI3")
    assert list(ds["year"].values) == [2000, 2001, 2002]
    assert float(ds["SPI3_min"].sel(year=2000)) == -2.5 and float(ds["SPI3_mesi_secchi"].sel(year=2000)) == 2
    assert float(ds["SPI3_min"].sel(year=2001)) == -1.2 and float(ds["SPI3_mesi_secchi"].sel(year=2001)) == 1
    assert np.isnan(ds["SPI3_min"].sel(year=2002)) and np.isnan(ds["SPI3_mesi_secchi"].sel(year=2002))


def test_indici_siccita_nomi_anni_e_primo_anno():
    rr = _giornaliera()
    et0 = xr.DataArray(2.5 + 2.2 * np.sin((np.asarray(rr["time"].dt.dayofyear) - 100) / 365 * 2 * np.pi), dims="time", coords={"time": rr["time"]})
    ds = S.indici_siccita(rr, et0, avvisa=False)
    spei_ok = [v for v in S.INDICI if v in ds]
    assert set(ds.data_vars) <= set(S.INDICI) and "SPI3_min" in spei_ok and "SPI12_mesi_secchi" in spei_ok
    assert list(ds["year"].values) == list(range(1980, 2020))
    assert np.isfinite(ds["SPI1_min"].values).all()
    assert np.isnan(ds["SPI3_min"].sel(year=1980)) and np.isfinite(ds["SPI3_min"].sel(year=1981))
    assert np.isnan(ds["SPI12_min"].sel(year=1980)) and np.isfinite(ds["SPI12_min"].sel(year=1981))
    assert ds["SPI1_min"].attrs["units"] == "" and ds["SPI1_mesi_secchi"].attrs["units"] == "mesi/anno" and ds["SPI1_min"].attrs["long_name"].startswith("SPI a 1 mese")
    assert ds.attrs["siccita_rif_periodo"] == "1980-2019" and ds.attrs["siccita_rif_anni"] == 40
    # in media circa 1,9 mesi all'anno con SPI <= -1 sul periodo di riferimento
    assert float(ds["SPI1_mesi_secchi"].mean()) == pytest.approx(12 * 0.1587, abs=0.5)


def test_indici_siccita_senza_et0_solo_spi_e_con_griglia():
    rr = _giornaliera("1985-01-01", "2014-12-31", seed=2)
    g = xr.concat([rr, _giornaliera("1985-01-01", "2014-12-31", seed=3)], dim=pd.Index([12.0, 13.0], name="longitude"))
    g = g.expand_dims(latitude=[42.0]).transpose("time", "latitude", "longitude")
    ds = S.indici_siccita(g, None, scale=(1, 3), avvisa=False)
    assert set(ds.data_vars) == {"SPI1_min", "SPI1_mesi_secchi", "SPI3_min", "SPI3_mesi_secchi"}
    assert ds["SPI3_min"].dims == ("year", "latitude", "longitude")
    uno = S.indici_siccita(rr, None, scale=(3,), avvisa=False)
    assert np.allclose(ds["SPI3_min"].isel(longitude=0, latitude=0).values, uno["SPI3_min"].values, equal_nan=True)


def test_indici_siccita_con_riferimento_storico_su_serie_futura():
    hist = _giornaliera("1985-01-01", "2014-12-31", seed=2)
    fut = _giornaliera("2040-01-01", "2059-12-31", seed=7) * 0.7
    et = lambda r: xr.DataArray(np.full(r["time"].size, 3.0), dims="time", coords={"time": r["time"]})
    ds = S.indici_siccita(fut, et(fut), rif_rr=hist, rif_et0=et(hist), avvisa=False)
    assert ds.attrs["siccita_rif_periodo"] == "1985-2014" and list(ds["year"].values) == list(range(2040, 2060))
    assert float(ds["SPI3_min"].mean()) < -1.0 and float(ds["SPI3_mesi_secchi"].mean()) > 3.0
    assert float(ds["SPEI3_mesi_secchi"].mean()) > 3.0


def test_etichette_complete():
    assert len(S.INDICI) == 16
    for d in (S.ETICHETTE, S.NOMI_BREVI, S.UNITA, S.DESCRIZIONI):
        assert set(d) == set(S.INDICI)


# ---------------------------------------------------------------- integrazione in edh_indici_nuovi
def _tx_tn(rr, lat=42.0):
    doy = np.asarray(rr["time"].dt.dayofyear)
    base = 14 + 11 * np.sin(2 * np.pi * (doy - 110) / 365.25)
    mk = lambda v: xr.DataArray(v, dims="time", coords={"time": rr["time"]})
    return mk(base + 5), mk(base - 5)


def test_calcola_indici_nuovi_famiglia_siccita_con_riferimento_dichiarato():
    import edh_indici_nuovi as N
    rr = _giornaliera("1990-01-01", "2024-12-31", seed=11).expand_dims(latitude=[42.0]).transpose("time", "latitude")
    tx, tn = _tx_tn(rr)
    tx, tn = tx.expand_dims(latitude=[42.0]).transpose("time", "latitude"), tn.expand_dims(latitude=[42.0]).transpose("time", "latitude")
    ds = N.calcola_indici_nuovi(tx, tn, rr, base=(1991, 2020), famiglie=("siccita",), avvisa=False)
    assert set(ds.data_vars) == set(S.INDICI) and ds.attrs["siccita_rif_periodo"] == "1991-2020" and ds.attrs["siccita_rif_anni"] == 30
    assert ds["SPI3_min"].attrs["units"] == "" and ds["SPEI3_mesi_secchi"].attrs["units"] == "mesi/anno"
    assert ds["SPI12_min"].attrs["tipo_indice"] == "estremo" and ds["SPEI1_mesi_secchi"].attrs["tipo_indice"] == "conteggio" and ds["SPI1_min"].attrs["versione_definizione"] == "1"
    # il SPI sul periodo di riferimento ha media circa zero
    sel = ds["SPI1_min"].sel(year=slice(1991, 2020))
    assert np.isfinite(sel.values).all()
    # con serie di riferimento storico e futuro piu secco: indice piu basso
    fut = rr.sel(time=slice("2010-01-01", "2024-12-31")) * 0.6
    txf, tnf = tx.sel(time=fut["time"]), tn.sel(time=fut["time"])
    dsf = N.calcola_indici_nuovi(txf, tnf, fut, base=(1991, 2020), rif={"tx": tx, "tn": tn, "rr": rr}, famiglie=("siccita",), avvisa=False)
    assert float(dsf["SPI6_mesi_secchi"].mean()) > float(ds["SPI6_mesi_secchi"].sel(year=slice(2010, 2024)).mean()) + 2


def test_siccita_senza_pioggia_o_con_base_corta_e_famiglie_predefinite():
    import edh_indici_nuovi as N
    assert "siccita" in N.FAMIGLIE_PREDEFINITE and "fwi" not in N.FAMIGLIE_PREDEFINITE and "fwi" in N.FAMIGLIE_ORARIE
    rr = _giornaliera("2000-01-01", "2005-12-31", seed=3).expand_dims(latitude=[42.0]).transpose("time", "latitude")
    tx, tn = _tx_tn(rr)
    tx, tn = tx.expand_dims(latitude=[42.0]).transpose("time", "latitude"), tn.expand_dims(latitude=[42.0]).transpose("time", "latitude")
    assert not any(v.startswith("SPI") for v in N.calcola_indici_nuovi(tx, tn, None, base=(2000, 2005), famiglie=("siccita",), avvisa=False).data_vars)
    with pytest.warns(UserWarning, match="minimo"):
        ds = N.calcola_indici_nuovi(tx, tn, rr, base=(2000, 2005), famiglie=("siccita",), avvisa=True)
    assert np.isnan(ds["SPI3_min"].values).all() and "minimo" in ds.attrs["siccita_avviso"]
