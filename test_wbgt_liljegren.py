# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""WBGT di Liljegren (edh_wbgt_liljegren): confronto con thermofeel (riferimento indipendente, saltato se manca), proprieta fisiche, metodo selezionabile, xarray.

Dati sintetici, nessuna rete. thermofeel e solo un riferimento di test (Apache-2.0), non una dipendenza.
"""
import numpy as np
import pandas as pd
import pytest
import xarray as xr

import edh_climate as E
import edh_radiation as R
import edh_wbgt_liljegren as WL


@pytest.fixture(autouse=True)
def _metodo():
    prima = WL.metodo_corrente()
    yield
    WL.imposta_metodo(prima)


def _campione(n=2000, seed=1):
    rng = np.random.default_rng(seed)
    cz = rng.uniform(0.02, 1, n)
    sw = np.where(cz < 0.05, 0.0, rng.uniform(0, 1000, n))
    return dict(t=rng.uniform(-5, 42, n), rh=rng.uniform(10, 100, n), p=rng.uniform(850, 1020, n), v2=rng.uniform(0.3, 6, n), sw=sw, fd=rng.uniform(0, 0.8, n), cz=cz)


def test_uguale_a_thermofeel():
    L = pytest.importorskip("thermofeel.liljegren")
    c = _campione()
    ta = c["t"] + 273.15
    rif = L.wbgt(ta, c["rh"], c["p"], c["v2"], c["sw"], c["fd"], c["cz"]) - 273.15
    tg = WL.temperatura_globo(ta, c["rh"] / 100, c["p"], c["v2"], c["sw"], c["fd"], c["cz"]) - 273.15
    tn = WL.bulbo_umido_naturale(ta, c["rh"] / 100, c["p"], c["v2"], c["sw"], c["fd"], c["cz"]) - 273.15
    mio = 0.7 * tn + 0.2 * tg + 0.1 * c["t"]
    assert not np.isnan(mio).any()
    assert np.nanmax(np.abs(mio - rif)) < 1e-6


def test_vento_2m_uguale_a_thermofeel_sopra_il_minimo():
    L = pytest.importorskip("thermofeel.liljegren")
    c = _campione()
    va = np.random.default_rng(2).uniform(0.7, 15, c["t"].size)
    assert np.nanmax(np.abs(WL.vento_2m(va, c["cz"], c["sw"]) - L.wind_speed_2m(va, c["cz"], c["sw"]))) < 1e-9


def test_wbgt_np_completo_uguale_a_thermofeel():
    L = pytest.importorskip("thermofeel.liljegren")
    c = _campione(500, 3)
    v10 = np.random.default_rng(4).uniform(1, 10, 500)
    dirh = c["fd"] * c["sw"]
    mio = WL.wbgt_np(c["t"], c["rh"], v10, c["p"], c["sw"], dirh, c["cz"])
    v2 = L.wind_speed_2m(v10, c["cz"], c["sw"])
    rif = L.wbgt(c["t"] + 273.15, c["rh"], c["p"], v2, c["sw"], dirh / np.where(c["sw"] > 0, c["sw"], 1), c["cz"]) - 273.15
    assert np.nanmax(np.abs(mio - rif)) < 1e-6


def test_sole_alza_la_wbgt_e_l_ombra_e_piu_bassa():
    t, rh, v, p = 32.0, 40.0, 3.0, 1013.25
    sole = WL.wbgt_np(t, rh, v, p, 900.0, 700.0, 0.9)
    notte = WL.wbgt_np(t, rh, v, p, 0.0, 0.0, 0.0)
    ombra = WL.wbgt_np(t, rh, v, p, 0, 0, 0, con_sole=False)
    assert sole > ombra + 2.0
    assert abs(notte - ombra) < 1.0
    assert ombra < t        # aria non satura: il bulbo umido e sotto la T
    assert 27.0 < sole < 31.0     # ordine di grandezza atteso (T 32, RH 40, sole pieno): circa 29 °C; valore del modello, non misurato


def test_umidita_vento_e_pressione_hanno_il_segno_atteso():
    base = dict(t_c=30.0, rh_pct=50.0, v10=2.0, pressione_hpa=1013.25, sw=800.0, dirh=600.0, cosz=0.8)
    w0 = WL.wbgt_np(**base)
    assert WL.wbgt_np(**{**base, "rh_pct": 80.0}) > w0
    assert WL.wbgt_np(**{**base, "v10": 6.0}) < w0
    assert WL.wbgt_np(**{**base, "sw": 400.0, "dirh": 300.0}) < w0


def test_pressione_da_quota_isa():
    assert WL.pressione_da_quota(0) == pytest.approx(1013.25)
    assert WL.pressione_da_quota(np.nan) == pytest.approx(1013.25)
    assert WL.pressione_da_quota(1000) == pytest.approx(898.7, abs=0.5)


def test_metodo_non_valido_e_commutazione():
    with pytest.raises(ValueError):
        WL.imposta_metodo("altro")
    assert WL.imposta_metodo("approssimato") == "approssimato"
    assert WL.metodo_corrente() == "approssimato"


def _serie(n=48):
    tempi = pd.date_range("2020-07-01", periods=n, freq="h")
    t = xr.DataArray(30.0 + 5 * np.sin(np.arange(n) / 24 * 2 * np.pi), coords={"time": tempi}, dims="time")
    return t, xr.full_like(t, 45.0), xr.full_like(t, 2.5)


def test_wbgt_shade_commuta_tra_metodi():
    t, rh, v = _serie()
    WL.imposta_metodo("approssimato")
    a = E.wbgt_shade(t, rh, v)
    assert np.allclose(a, 0.7 * E.wet_bulb_stull(t, rh) + 0.3 * t)
    WL.imposta_metodo("liljegren")
    b = E.wbgt_shade(t, rh, v)
    assert b.dims == a.dims and b.name == "wbgt_shade" and bool(np.isfinite(b).all())
    assert float(abs(b - a).max()) < 3.0          # a ombra i due metodi sono vicini
    assert np.allclose(E.wbgt_shade(t, rh), a)   # senza vento: formula approssimata di ripiego


def test_wbgt_xr_dask_e_numpy_coincidono():
    pytest.importorskip("dask")
    t, rh, v = _serie()
    ghi = xr.where(t > 31, 700.0, 0.0)
    dirh, cosz = ghi * 0.6, xr.where(t > 31, 0.8, 0.0)
    a = WL.wbgt_xr(t, rh, v, ghi, dirh, cosz)
    b = WL.wbgt_xr(t.chunk(), rh.chunk(), v.chunk(), ghi.chunk(), dirh.chunk(), cosz.chunk()).compute()
    assert np.allclose(a, b, equal_nan=False)
    assert a.dtype == np.float32
