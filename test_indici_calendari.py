# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""AC-08 (parte 1): anni senza dati, calendari CF (standard, noleap, 360_day), sequenze a cavallo d'anno con regola di attribuzione esplicita.
Dati sintetici, valori calcolati a mano. Nessuna rete."""
import warnings

import numpy as np
import pandas as pd
import pytest
import xarray as xr

import edh_indici_nuovi as N

warnings.filterwarnings("ignore")


def serie(inizio, fine, valore=0.0, calendario=None, nome="x"):
    if calendario is None:
        t = pd.date_range(inizio, fine, freq="D")
    else:
        t = xr.date_range(inizio, fine, freq="D", calendar=calendario, use_cftime=True)
    return xr.DataArray(np.full(len(t), float(valore)), dims="time", coords={"time": t}, name=nome)


def imposta(da, dal, al, valore):
    """Copia con `valore` ai giorni compresi tra le date `dal` e `al` (stringhe aaaa-mm-gg, solo calendari gregoriani)."""
    t = pd.DatetimeIndex(da["time"].values)
    v = da.values.copy()
    v[(t >= dal) & (t <= al)] = valore
    return da.copy(data=v)


# ------------------------------------------------------------------ anno interamente NaN
@pytest.fixture(scope="module")
def tre_anni_con_vuoto():
    tx = serie("2000-01-01", "2002-12-31", 25.0)
    tx = imposta(tx, "2000-07-01", "2000-07-10", 35.0)
    tx = imposta(tx, "2002-07-01", "2002-07-10", 35.0)
    tx = imposta(tx, "2001-01-01", "2001-12-31", np.nan)
    return tx, tx - 12.0


def test_anno_nan_non_diventa_zero_nei_conteggi_e_nelle_sequenze(tre_anni_con_vuoto):
    tx, tn = tre_anni_con_vuoto
    ghiaccio = N.id_giorni(tx - 40.0)
    assert float(ghiaccio.sel(year=2000)) == 366 and np.isnan(float(ghiaccio.sel(year=2001)))
    w = N.wsdi(tx, (2000, 2000), attribuzione=None)
    assert float(w.sel(year=2000)) == 0.0 and np.isnan(float(w.sel(year=2001))) and float(w.sel(year=2002)) >= 0
    c = N.cwd(tx.copy(data=np.where(np.isnan(tx.values), np.nan, 5.0)))
    assert np.isnan(float(c.sel(year=2001))) and float(c.sel(year=2000)) == 366
    la = N.ondata_lancet(tx, tn, (2000, 2000), min_giorni=2)
    assert np.isnan(float(la["lancet_giorni"].sel(year=2001))) and np.isnan(float(la["lancet_eventi"].sel(year=2001)))
    assert float(la["lancet_giorni"].sel(year=2000)) == 10.0 and float(la["lancet_eventi"].sel(year=2000)) == 1.0
    piatta = N.ondata_lancet(tx * 0 + 25.0, tn * 0 + 13.0, (2000, 2000), min_giorni=2)
    assert float(piatta["lancet_giorni"].sel(year=2002)) == 0.0     # anno con dati e nessuna ondata: zero vero, non NaN


def test_anno_nan_ehf_e_somme_non_sono_zero(tre_anni_con_vuoto):
    tx, tn = tre_anni_con_vuoto
    d = N.dmt(tx, tn, "stesso_giorno")
    e = N.ehf(d, (2000, 2000))
    ann = N.ehf_annuale(e["ehf"], 1.0)
    for v in ("EHF_giorni", "EHF_severi", "EHF_estremi"):
        assert np.isnan(float(ann[v].sel(year=2001))), v
        assert np.isfinite(float(ann[v].sel(year=2000))), v
    et = N.calcola_indici_nuovi(tx, tn, serie("2000-01-01", "2002-12-31", 1.0), base=(2000, 2000), lat=42.0, famiglie=("et0",), avvisa=False)
    assert np.isnan(float(et["et0_hargreaves"].sel(year=2001))) and np.isnan(float(et["cwb"].sel(year=2001)))
    assert float(et["et0_hargreaves"].sel(year=2000)) > 0


def test_risultati_invariati_con_dati_completi():
    """Regressione: senza NaN i risultati sono quelli di prima (conteggi e sequenze a mano)."""
    tx = imposta(serie("2000-01-01", "2002-12-31", 25.0), "2001-03-01", "2001-03-08", 35.0)
    r = N.wsdi(tx, (2000, 2000))
    assert [float(r.sel(year=y)) for y in (2000, 2001, 2002)] == [0.0, 8.0, 0.0]


# ------------------------------------------------------------------ 29 febbraio e chiavi di calendario
def test_chiavi_29_febbraio_gregoriano_e_cftime_standard():
    t = pd.to_datetime(["2000-02-28", "2000-02-29", "2000-03-01", "2001-03-01", "2001-12-31"])
    ref = [59, 60, 61, 61, 366]
    assert list(N.giorno_calendario(t)) == ref
    tc = xr.date_range("2000-02-28", periods=3, freq="D", calendar="standard", use_cftime=True)
    assert list(N.giorno_calendario(tc)) == [59, 60, 61]


def test_chiavi_noleap_e_360_day():
    tn = xr.date_range("2001-02-27", periods=4, freq="D", calendar="noleap", use_cftime=True)    # 27, 28 feb, 1, 2 mar
    assert list(N.giorno_calendario(tn)) == [58, 59, 61, 62]
    t3 = xr.date_range("2001-01-29", periods=4, freq="D", calendar="360_day", use_cftime=True)   # 29, 30 gen, 1, 2 feb
    assert list(N.giorno_calendario(t3)) == [29, 30, 31, 32]
    assert N.giorno_calendario(xr.date_range("2001-12-30", periods=1, freq="D", calendar="360_day", use_cftime=True))[0] == 360


def test_giorni_nell_anno_per_calendario():
    assert N.giorni_nell_anno("360_day", 2000) == 360 and N.giorni_nell_anno("noleap", 2000) == 365
    assert N.giorni_nell_anno("standard", 2000) == 366 and N.giorni_nell_anno("proleptic_gregorian", 1900) == 365


def test_calendario_non_supportato_o_misto_e_rifiutato():
    jul = serie("2000-01-01", "2000-01-10", 1.0, calendario="julian")
    with pytest.raises(ValueError, match="non supportato"):
        N.controlla_giornaliero(jul)
    a = serie("2000-01-01", "2004-12-31", 1.0)
    b = serie("2000-01-01", "2004-12-30", 1.0, calendario="360_day")
    with pytest.raises(ValueError, match="calendari diversi"):
        N.soglie_percentile(a, (2000, 2004), 0.9, rif=b)


def test_cftime_serie_con_buco_o_ora_non_mezzanotte_rifiutata():
    s = serie("2000-01-01", "2000-01-10", 1.0, calendario="noleap")
    with pytest.raises(ValueError):
        N.controlla_giornaliero(s.isel(time=[0, 1, 3, 4]))


# ------------------------------------------------------------------ indici nei calendari non gregoriani
@pytest.mark.parametrize("cal,giorni", [("noleap", 365), ("360_day", 360), ("standard", 366)])
def test_conteggio_annuo_usa_i_giorni_del_calendario(cal, giorni):
    tx = serie("2000-01-01", "2000-12-30" if cal == "360_day" else "2000-12-31", -1.0, calendario=cal)
    assert float(N.id_giorni(tx).sel(year=2000)) == giorni


def test_percentili_e_tx90p_in_noleap_senza_giorno_29_feb():
    t = xr.date_range("2000-01-01", "2004-12-31", freq="D", calendar="noleap", use_cftime=True)
    base = np.linspace(10, 20, len(t))
    tx = xr.DataArray(base, dims="time", coords={"time": t})
    s = N.soglie_percentile(tx, (2000, 2002), 0.9)
    assert np.isnan(float(s.sel(giorno_cal=60)))   # nessun 29 febbraio nel calendario: nessuna soglia inventata
    assert np.isfinite(float(s.sel(giorno_cal=59))) and np.isfinite(float(s.sel(giorno_cal=61)))
    r = N.tx90p(tx, (2000, 2002))
    assert float(r.sel(year=2004)) == 100.0   # serie crescente: ogni giorno 2004 sopra la soglia del 2000-2002
    assert int(tx.sizes["time"]) == 5 * 365


def test_wsdi_360_day_a_mano():
    tx = serie("2000-01-01", "2004-12-30", 20.0, calendario="360_day")
    v = tx.values.copy()
    v[(3 * 360 + 10):(3 * 360 + 18)] = 30.0      # 8 giorni nell'anno 2003
    tx = tx.copy(data=v)
    r = N.wsdi(tx, (2000, 2002))
    assert float(r.sel(year=2003)) == 8.0 and float(r.sel(year=2001)) == 0.0


def test_et0_360_day_calcolabile_e_finita():
    tx = serie("2000-01-01", "2000-12-30", 25.0, calendario="360_day")
    et = N.et0_hargreaves(tx, tx - 10.0, 42.0)
    assert bool(np.isfinite(et).all()) and float(et.min()) > 0


# ------------------------------------------------------------------ sequenze a cavallo d'anno: 28 dic - 5 gen
def maschera_evento(inizio="2003-12-28", fine="2004-01-05"):
    m = serie("2003-01-01", "2004-12-31", 0.0)
    return imposta(m, inizio, fine, 1.0).astype(bool)


def test_taglio_a_fine_anno_perde_l_evento_di_9_giorni():
    m = maschera_evento()
    legacy = [int(N.conta_sequenze(m.sel(time=str(y)), 6)[0]) for y in (2003, 2004)]
    assert legacy == [0, 0]    # 4 + 5 giorni: nessuna delle due parti raggiunge 6


def test_attribuzione_inizio_e_giorni():
    m = maschera_evento()
    g, e, mx = N.conta_sequenze_continue(m, 6, "inizio")
    assert [float(g.sel(year=y)) for y in (2003, 2004)] == [9.0, 0.0]
    assert [float(e.sel(year=y)) for y in (2003, 2004)] == [1.0, 0.0] and [float(mx.sel(year=y)) for y in (2003, 2004)] == [9.0, 0.0]
    g, e, mx = N.conta_sequenze_continue(m, 6, "giorni")
    assert [float(g.sel(year=y)) for y in (2003, 2004)] == [4.0, 5.0]
    assert [float(e.sel(year=y)) for y in (2003, 2004)] == [1.0, 0.0] and [float(mx.sel(year=y)) for y in (2003, 2004)] == [9.0, 0.0]
    with pytest.raises(ValueError):
        N.conta_sequenze_continue(m, 6, "casuale")


def test_sequenze_continue_senza_cavallo_coincidono_con_il_taglio():
    m = imposta(serie("2003-01-01", "2004-12-31", 0.0), "2003-06-01", "2003-06-07", 1.0).astype(bool)
    legacy = [int(N.conta_sequenze(m.sel(time=str(y)), 6)[0]) for y in (2003, 2004)]
    for regola in N.ATTRIBUZIONI_SEQUENZE:
        g = N.conta_sequenze_continue(m, 6, regola)[0]
        assert [int(g.sel(year=y)) for y in (2003, 2004)] == legacy == [7, 0]


def test_sequenze_continue_con_celle_diverse():
    m = maschera_evento()
    due = xr.concat([m, m.copy(data=np.zeros(m.sizes["time"], bool))], dim=pd.Index([0, 1], name="cella")).transpose("time", "cella")
    g = N.conta_sequenze_continue(due, 6, "inizio")[0]
    assert g.sel(year=2003).values.tolist() == [9.0, 0.0]


def test_wsdi_e_lancet_con_attribuzione_a_cavallo():
    tx = serie("2000-01-01", "2004-12-31", 20.0)
    tx = imposta(tx, "2003-12-28", "2004-01-05", 30.0)
    assert [float(N.wsdi(tx, (2000, 2002)).sel(year=y)) for y in (2003, 2004)] == [0.0, 0.0]
    assert float(N.wsdi(tx, (2000, 2002), attribuzione="inizio").sel(year=2003)) == 9.0
    r = N.wsdi(tx, (2000, 2002), attribuzione="giorni")
    assert [float(r.sel(year=y)) for y in (2003, 2004)] == [4.0, 5.0]
    tn = tx - 10.0
    la = N.ondata_lancet(tx, tn, (2000, 2002), min_giorni=2, attribuzione="giorni")
    assert float(la["lancet_giorni"].sel(year=2003)) == 4.0 and float(la["lancet_giorni"].sel(year=2004)) == 5.0
    assert float(la["lancet_eventi"].sel(year=2003)) == 1.0 and float(la["lancet_eventi"].sel(year=2004)) == 0.0
