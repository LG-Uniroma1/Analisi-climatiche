# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""AC-08 (parte 2): completezza e giorni validi, quality flag per tipo di indice, anni vuoti, unita sbagliate, soglie dal solo storico, coerenza orario/giornaliero.
Dati sintetici; valori calcolati a mano. Nessuna rete."""
import warnings

import numpy as np
import pandas as pd
import pytest
import xarray as xr

import edh_climate as E
import edh_indici_nuovi as N
import edh_qualita_dati as Q
from test_pipeline import _synthetic_ds

warnings.filterwarnings("ignore")


@pytest.fixture(scope="module")
def raw():
    return _synthetic_ds((2001, 2002)).isel(latitude=slice(0, 2), longitude=slice(0, 2))


def con_nan(raw, variabile, dal, al):
    """Copia di raw con la variabile mancante (NaN) tra le date `dal` e `al` (tutte le celle)."""
    d = raw.copy(deep=True)
    m = (pd.DatetimeIndex(d["time"].values) >= dal) & (pd.DatetimeIndex(d["time"].values) <= al)
    v = d[variabile].values.copy()
    v[m] = np.nan
    d[variabile] = d[variabile].copy(data=v)
    return d


# ------------------------------------------------------------------ asse temporale
def test_analizza_tempo_lacune_e_duplicati():
    t = pd.date_range("2001-01-01", periods=10, freq="h").delete([3, 4, 5])      # tre ore mancanti (03, 04, 05)
    t = t.append(pd.DatetimeIndex([t[0]])).sort_values()                       # un duplicato
    a = Q.analizza_tempo(t, "h")
    assert a["n_duplicati"] == 1 and a["n_mancanti"] == 3 and a["lacune"] == [("2001-01-01 03:00:00", "2001-01-01 05:00:00", 3)] and not a["completo"]
    ok = Q.analizza_tempo(pd.date_range("2001-01-01", periods=48, freq="h"), "h")
    assert ok["completo"] and ok["n_mancanti"] == 0
    g = Q.analizza_tempo(pd.date_range("2001-01-01", "2001-01-10").delete([4]), "D")
    assert g["n_mancanti"] == 1


def test_ora_mancante_rende_non_valido_il_giorno_e_si_conta():
    r = _synthetic_ds((2001, 2001)).isel(latitude=[0], longitude=[0])
    x = r["t2m"]
    x = x.isel(time=~np.isin(np.arange(x.sizes["time"]), [30]))        # un'ora in meno il 2 gennaio (indice 30 = 2001-01-02 06:00)
    ore = Q.ore_per_giorno(x)
    assert int(ore.sel(time="2001-01-02").squeeze()) == 23 and int(ore.sel(time="2001-01-01").squeeze()) == 24
    gv = Q.giorni_validi(x)
    assert int(gv.sum()) == 364 and not bool(gv.sel(time="2001-01-02").squeeze())
    assert int(Q.giorni_validi(x, min_ore=23).sum()) == 365
    c = Q.copertura_annuale(x)
    assert float(c["ore_disponibili"].squeeze()) == 8759 and float(c["ore_attese"].squeeze()) == 8760
    assert float(c["giorni_validi"].squeeze()) == 364 and not bool(c["anno_vuoto"].squeeze())


def test_duplicati_non_gonfiano_le_ore():
    x = _synthetic_ds((2001, 2001))["t2m"].isel(latitude=0, longitude=0)
    doppio = xr.concat([x, x.isel(time=slice(0, 5))], dim="time")
    assert int(Q.ore_per_giorno(doppio).sel(time="2001-01-01")) == 24
    assert Q.analizza_tempo(doppio["time"].values)["n_duplicati"] == 5


# ------------------------------------------------------------------ flag per tipo
def test_flag_per_tipo_a_mano():
    fr, vuoto = xr.DataArray([1.0, 0.995, 0.8, 0.0]), xr.DataArray([False, False, False, True])
    assert Q.flag_qualita("conteggio", fr, vuoto).values.tolist() == ["ok", "ok", "limite_inferiore", "non_calcolabile"]
    assert Q.flag_qualita("somma", fr, vuoto).values.tolist() == ["ok", "ok", "limite_inferiore", "non_calcolabile"]
    assert Q.flag_qualita("media", fr, vuoto).values.tolist() == ["ok", "ok", "copertura_bassa", "non_calcolabile"]
    assert Q.flag_qualita("sequenza", fr, vuoto).values.tolist() == ["ok", "sequenza_incerta", "sequenza_incerta", "non_calcolabile"]
    # estremo: anche con copertura 99,5 % il giorno dell'estremo incompleto lo rende incerto
    eg = xr.DataArray([True, False, True, True])
    assert Q.flag_qualita("estremo", fr, vuoto, estremo_completo=eg).values.tolist() == ["ok", "possibile_sottostima_estremo", "possibile_sottostima_estremo", "non_calcolabile"]
    with pytest.raises(ValueError):
        Q.flag_qualita("casuale", fr, vuoto)


def test_sequenza_con_giorno_mancante_e_incerta_anche_con_copertura_alta():
    fr = xr.DataArray([0.9997])
    assert Q.flag_qualita("sequenza", fr, xr.DataArray([False]), giorni_mancanti=xr.DataArray([1])).item() == "sequenza_incerta"
    assert Q.flag_qualita("sequenza", xr.DataArray([1.0]), xr.DataArray([False]), giorni_mancanti=xr.DataArray([0])).item() == "ok"


def test_estremo_giorno_completo():
    x = _synthetic_ds((2001, 2001))["t2m"].isel(latitude=0, longitude=0)
    k = int(x.argmax("time"))
    assert bool(Q.estremo_giorno_completo(x, "max").squeeze())
    senza = x.isel(time=~np.isin(np.arange(x.sizes["time"]), [k + 1]))          # manca l'ora dopo il massimo, nello stesso giorno (se non e mezzanotte)
    if (k + 1) % 24 != 0:
        assert not bool(Q.estremo_giorno_completo(senza, "max").squeeze())
    lontano = x.isel(time=~np.isin(np.arange(x.sizes["time"]), [(k + 24 * 50) % x.sizes["time"]]))
    assert bool(Q.estremo_giorno_completo(lontano, "max").squeeze())            # ora mancante in un altro giorno: il giorno dell'estremo e completo


def test_qualita_indicatori_per_tipo_e_nessuna_scalatura(raw):
    d = con_nan(raw, "t2m", "2001-07-01 04:00", "2001-07-01 08:00")             # 5 ore mancanti il 1 luglio 2001 (comprese quelle del massimo giornaliero)
    ind = E.compute_indicators(d)
    ref = E.compute_indicators(raw)
    q = Q.qualita_indicatori(ind, d)
    assert set(q.data_vars) >= {"summer_days", "HDD", "TXx", "tmean", "heatwave_days"}
    assert (q["summer_days"].sel(year=2001) == "ok").all()            # 5/8760 = 0,06 %: sopra il 99 %, nessun flag sul conteggio
    assert (q["heatwave_days"].sel(year=2001) == "sequenza_incerta").all() and (q["heatwave_days"].sel(year=2002) == "ok").all()
    # nessuna scalatura: la media e quella dei dati presenti, il conteggio e quello dei giorni con dato
    daily = (d["t2m"] - 273.15).resample(time="1D")
    np.testing.assert_allclose(ind["tmean"].sel(year=2001).values, daily.mean().sel(time=slice("2001-01-01", "2001-12-31")).mean("time").values, rtol=1e-5)
    assert (ind["tmean"].sel(year=2001).values != ref["tmean"].sel(year=2001).values).any()      # i dati mancanti cambiano il valore: non lo si corregge
    np.testing.assert_array_equal(ind["summer_days"].sel(year=2001).values, (daily.max().sel(time=slice("2001-01-01", "2001-12-31")) > 25.0).sum("time").values)


def test_conteggio_con_copertura_bassa_e_limite_inferiore(raw):
    d = con_nan(raw, "t2m", "2001-01-01 00:00", "2001-06-30 23:00")             # primo semestre 2001 senza dati
    ind = E.compute_indicators(d)
    q = Q.qualita_indicatori(ind, d)
    assert (q["summer_days"].sel(year=2001) == "limite_inferiore").all() and (q["summer_days"].sel(year=2002) == "ok").all()
    assert (q["tmean"].sel(year=2001) == "copertura_bassa").all()
    assert (q["TXx"].sel(year=2001) == "possibile_sottostima_estremo").all()


# ------------------------------------------------------------------ anno interamente NaN
def test_anno_interamente_nan_diventa_nan_non_zero(raw):
    d = con_nan(raw, "t2m", "2001-01-01 00:00", "2001-12-31 23:00")
    mascherato = E.compute_indicators(d)
    vecchio = E.compute_indicators(d, maschera_anni_vuoti=False)
    for v in ("summer_days", "tropical_nights", "frost_days", "HDD", "CDD", "TXx", "tmean", "heatwave_days", "heatwave_events"):
        assert bool(mascherato[v].sel(year=2001).isnull().all()), v
        assert float(vecchio["summer_days"].sel(year=2001).max()) == 0.0           # prima: zero (il difetto corretto)
    assert bool(mascherato["prcptot"].sel(year=2001).notnull().all())               # la pioggia ha i suoi dati: non e mascherata
    xr.testing.assert_equal(mascherato.sel(year=2002), vecchio.sel(year=2002))


def test_cella_senza_dati_solo_in_quella_cella(raw):
    d = raw.copy(deep=True)
    v = d["t2m"].values.copy()
    v[:, 0, 0] = np.nan
    d["t2m"] = d["t2m"].copy(data=v)
    ind = E.compute_indicators(d)
    assert bool(ind["summer_days"].isel(latitude=0, longitude=0).isnull().all()) and bool(ind["summer_days"].isel(latitude=1, longitude=1).notnull().all())


def test_regressione_dati_completi_identici(raw):
    xr.testing.assert_identical(E.compute_indicators(raw), E.compute_indicators(raw, maschera_anni_vuoti=False))


# ------------------------------------------------------------------ orario vs giornaliero
def test_indicatori_orari_e_nuovi_indici_giornalieri_coerenti(raw):
    ind = E.compute_indicators(raw)
    g = N.giornalieri_da_raw(raw)
    tx, tn = g["tx"], g["tn"]
    for y in (2001, 2002):
        sl = slice(f"{y}-01-01", f"{y}-12-31")
        np.testing.assert_array_equal(ind["summer_days"].sel(year=y).values, (tx.sel(time=sl) > 25.0).sum("time").values)
        np.testing.assert_array_equal(ind["tropical_nights"].sel(year=y).values, (tn.sel(time=sl) > 20.0).sum("time").values)
        np.testing.assert_allclose(ind["TXx"].sel(year=y).values, tx.sel(time=sl).max("time").values)
        np.testing.assert_allclose(ind["TNn"].sel(year=y).values, tn.sel(time=sl).min("time").values)
    nuovi = N.calcola_indici_nuovi(tx, tn, g["rr"], base=(2001, 2001), tmedia=g["tmedia"], famiglie=("etccdi",), avvisa=False)
    np.testing.assert_allclose(nuovi["TXn"].sel(year=2002).values, tx.sel(time="2002").min("time").values)
    assert float(nuovi["ID"].sel(year=2001).max()) == 0.0


# ------------------------------------------------------------------ unita sbagliate
def test_unita_sbagliate_rifiutate():
    tx = xr.DataArray(np.full(400, 300.0), dims="time", coords={"time": pd.date_range("2000-01-01", periods=400)})   # kelvin al posto di degC
    with pytest.raises(ValueError, match="unita sbagliata"):
        N.calcola_indici_nuovi(tx, tx - 8.0, base=(2000, 2000), famiglie=("etccdi",), avvisa=False)
    rr = xr.DataArray(np.full(400, 1e-5), dims="time", coords={"time": tx["time"]})
    ok = N.calcola_indici_nuovi(tx - 280.0, tx - 288.0, rr * 0 + 3.0, base=(2000, 2000), famiglie=("etccdi",), avvisa=False)
    assert "R10mm" in ok
    with pytest.raises(ValueError, match="rr"):
        Q.controlla_unita({"rr": rr * 0 - 5.0})
    with pytest.raises(ValueError, match="avg_tprate"):
        Q.controlla_unita({"avg_tprate": rr * 0 + 3.0})          # mm/h al posto di kg m-2 s-1
    assert Q.controlla_unita({"t2m": tx})
    N.calcola_indici_nuovi(tx - 280.0, tx - 288.0, base=(2000, 2000), famiglie=("etccdi",), avvisa=False, controlla_unita=False)


# ------------------------------------------------------------------ nessun dato futuro nelle soglie storiche
def _hist_fut():
    t = pd.date_range("2000-01-01", "2009-12-31")
    rng = np.random.default_rng(7)
    v = 20 + 5 * np.sin(2 * np.pi * (t.day_of_year - 100) / 365.25) + rng.normal(0, 1, len(t))
    return xr.DataArray(v, dims="time", coords={"time": t}), (2000, 2004)


def test_soglie_storiche_non_vedono_il_futuro():
    x, base = _hist_fut()
    s1 = N.soglie_percentile(x, base, 0.9)
    futuro_alterato = x.copy(data=np.where(np.asarray(x["time"].dt.year) >= 2005, x.values + 50.0, x.values))
    s2 = N.soglie_percentile(futuro_alterato, base, 0.9)
    xr.testing.assert_equal(s1, s2)
    # soglie dalla sola serie storica applicate al futuro: TX90p del futuro con rif=storico
    r = N.tx90p(futuro_alterato, base, rif=x)
    assert float(r.sel(year=2007)) == 100.0 and float(r.sel(year=2001)) < 20.0


def test_soglie_ehf_e_lancet_non_dipendono_dal_futuro():
    x, base = _hist_fut()
    alt = x.copy(data=np.where(np.asarray(x["time"].dt.year) >= 2005, x.values + 50.0, x.values))
    e1 = N.ehf(N.dmt(x, x - 10, "stesso_giorno"), base)["t95"]
    e2 = N.ehf(N.dmt(alt, alt - 10, "stesso_giorno"), base)["t95"]
    assert float(e1) == float(e2)
    a = N.ondata_lancet(x, x - 10, base)
    b = N.ondata_lancet(alt, alt - 10, base)
    for y in range(2000, 2005):
        assert float(a["lancet_giorni"].sel(year=y)) == float(b["lancet_giorni"].sel(year=y))
    with pytest.raises(ValueError):
        N.soglie_percentile(x, (2000, 2012), 0.9)       # base oltre la serie: errore, nessuna estensione silenziosa


# ------------------------------------------------------------------ identita della base
def test_impronta_base_cambia_se_cambiano_i_dati_della_base_non_quelli_fuori():
    x, base = _hist_fut()
    i1 = N.impronta_base(x, base)
    fuori = x.copy(data=np.where(np.asarray(x["time"].dt.year) >= 2005, 0.0, x.values))
    assert N.impronta_base(fuori, base) == i1
    dentro = x.copy(data=np.where(np.asarray(x["time"].dt.year) == 2002, 0.0, x.values))
    assert N.impronta_base(dentro, base) != i1 and N.impronta_base(x, (2000, 2003)) != i1


def test_base_automatica_non_cambia_in_silenzio_estendendo_il_dataset():
    t = pd.date_range("1990-01-01", "2049-12-31")
    x = xr.DataArray(np.linspace(10, 20, len(t)), dims="time", coords={"time": t})
    a = N.calcola_indici_nuovi(x.sel(time=slice("1990-01-01", "2014-12-31")), x.sel(time=slice("1990-01-01", "2014-12-31")) - 5, famiglie=("etccdi",), avvisa=False)
    b = N.calcola_indici_nuovi(x.sel(time=slice("1990-01-01", "2019-12-31")), x.sel(time=slice("1990-01-01", "2019-12-31")) - 5, famiglie=("etccdi",), avvisa=False)
    assert a.attrs["periodo_base"] == "1990-2014" and b.attrs["periodo_base"] == "1990-2019"
    with pytest.warns(UserWarning, match="base dei percentili e cambiata"):
        assert N.avvisa_se_base_cambiata(a.attrs, b.attrs)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert not N.avvisa_se_base_cambiata(a.attrs, dict(a.attrs))
    fissa = N.calcola_indici_nuovi(x.sel(time=slice("1990-01-01", "2019-12-31")), x.sel(time=slice("1990-01-01", "2019-12-31")) - 5, base=(1990, 2014), famiglie=("etccdi",), avvisa=False)
    assert fissa.attrs["periodo_base"] == "1990-2014" and fissa.attrs["periodo_base_origine"] == "manuale"
    assert fissa.attrs["periodo_base_impronta"] == a.attrs["periodo_base_impronta"]      # stessa base, stessi dati: stessa identita
