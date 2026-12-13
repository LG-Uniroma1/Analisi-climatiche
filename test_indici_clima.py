# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Test di edh_indici_clima con valori calcolati a mano (serie sintetiche): BIO1-BIO19, De Martonne, Lang, Emberger e classi, precipitazione
stagionale e regime pluviometrico, indici mensili, bootstrap di Zhang et al. 2005. Nessuna rete, nessun dato EDH reale.

Caso di riferimento (un anno, valori costanti in ogni mese):
  Tmax mensile = 5 6 8 12 16 20 24 26 22 16 10 6; Tmin = Tmax - 10; Tmedia = Tmax - 5 = 0 1 3 7 11 15 19 21 17 11 5 1 (somma 111);
  P mensile = 80 70 60 50 40 20 10 20 50 90 100 90 (somma 680) ripartita in parti uguali sui giorni del mese.
  BIO1 = 111/12 = 9.25; BIO2 = 10; BIO5 = 26; BIO6 = -5; BIO7 = 31; BIO3 = 100*10/31; BIO12 = 680; BIO13 = 100; BIO14 = 10.
  BIO4 = sqrt(616.25/12) = 7.1662 (somma dei quadrati degli scarti da 9.25 = 616.25).
  BIO15 = 100*sqrt(10066.67/12)/(1 + 680/12) = 50.226.
  Trimestri di P (riavvolti): il più piovoso è ottobre-dicembre (90+100+90 = 280), il più secco giugno-agosto (20+10+20 = 50).
  Trimestri di T: il più caldo è luglio-settembre ((19+21+17)/3 = 19), il più freddo dicembre-febbraio ((1+0+1)/3 = 2/3).
  BIO8 = (11+5+1)/3 = 17/3; BIO9 = (15+19+21)/3 = 55/3; BIO10 = 19; BIO11 = 2/3; BIO16 = 280; BIO17 = 50; BIO18 = 50+20+10 = 80; BIO19 = 90+80+70 = 240.
  De Martonne = 680/19.25 = 35.32 (molto umido); Lang = 680/9.25 = 73.5 (semiumido); Emberger = 2000*680/(299.15^2 - 268.15^2) = 77.33 (subumido).
  Stagioni: I = 90+80+70 = 240, P = 150, E = 50, A = 240: parità I = A, vale l'ordine I, P, E, A -> IAPE, mediterraneo.
"""
import warnings

import numpy as np
import pandas as pd
import pytest
import xarray as xr

import edh_indici_clima as C
import edh_indici_nuovi as N

TX_M = np.array([5, 6, 8, 12, 16, 20, 24, 26, 22, 16, 10, 6], dtype=float)
P_M = np.array([80, 70, 60, 50, 40, 20, 10, 20, 50, 90, 100, 90], dtype=float)


def _giorni(anni, tx_m=TX_M, p_m=P_M, delta_anno=0.0):
    t = pd.date_range(f"{anni[0]}-01-01", f"{anni[-1]}-12-31", freq="D")
    m, y = t.month.values - 1, t.year.values
    giorni_mese = pd.Series(1, index=t).groupby([t.year, t.month]).transform("size").values
    tx = tx_m[m] + delta_anno * (y - anni[0])
    mk = lambda v: xr.DataArray(np.asarray(v, dtype=float), dims="time", coords={"time": t})
    return mk(tx), mk(tx - 10.0), mk(p_m[m] / giorni_mese)


def test_medie_mensili_e_tmedia_come_media_di_tmax_e_tmin():
    tx, tn, rr = _giorni([2001])
    m = C.medie_mensili(tx, tn, rr).sel(year=2001)
    np.testing.assert_allclose(m["tm"].values, TX_M - 5)
    np.testing.assert_allclose(m["pr"].values, P_M)
    assert m["tm"].dims == ("month",) and list(m["month"].values) == list(range(1, 13))


def test_bio1_bio19_valori_a_mano_su_un_anno():
    tx, tn, rr = _giorni([2001])
    b = C.indici_annuali(tx, tn, rr).sel(year=2001)
    attesi = {"BIO1": 9.25, "BIO2": 10.0, "BIO3": 1000 / 31, "BIO4": (616.25 / 12) ** 0.5, "BIO5": 26.0, "BIO6": -5.0, "BIO7": 31.0,
              "BIO8": 17 / 3, "BIO9": 55 / 3, "BIO10": 19.0, "BIO11": 2 / 3, "BIO12": 680.0, "BIO13": 100.0, "BIO14": 10.0,
              "BIO15": 100 * (10066.6666667 / 12) ** 0.5 / (1 + 680 / 12), "BIO16": 280.0, "BIO17": 50.0, "BIO18": 80.0, "BIO19": 240.0}
    for k, v in attesi.items():
        assert float(b[k]) == pytest.approx(v, rel=1e-6), k
    assert float(b["demartonne"]) == pytest.approx(680 / 19.25)
    assert float(b["lang"]) == pytest.approx(680 / 9.25)
    assert float(b["emberger_q2"]) == pytest.approx(2000 * 680 / (299.15 ** 2 - 268.15 ** 2))


def test_trimestri_attraversano_il_capodanno_con_l_anno_dopo():
    # anno 2002 più caldo di 6 degC: il trimestre dicembre 2001-febbraio 2002 vale (1 + 6 + 7)/3 = 14/3, non più il più freddo del 2001;
    # il più freddo del 2001 diventa gennaio-marzo ((0+1+3)/3 = 4/3). Nel 2002 (ultimo anno) i trimestri si riavvolgono: DJF = (7+6+7)/3.
    tx, tn, rr = _giorni([2001, 2002], delta_anno=6.0)
    b = C.indici_annuali(tx, tn, rr)
    assert float(b["BIO11"].sel(year=2001)) == pytest.approx(4 / 3)
    assert float(b["BIO11"].sel(year=2002)) == pytest.approx(20 / 3)
    assert float(b["BIO19"].sel(year=2001)) == pytest.approx(80 + 70 + 60)


def test_mese_mancante_rende_nan_i_bio_che_lo_usano():
    tx, tn, rr = _giorni([2001])
    tx = tx.where(tx["time"].dt.month != 3)
    b = C.indici_annuali(tx, tn, rr).sel(year=2001)
    assert np.isnan(float(b["BIO1"])) and np.isnan(float(b["BIO5"])) and np.isnan(float(b["BIO10"]))
    assert float(b["BIO12"]) == pytest.approx(680.0) and float(b["BIO6"]) == pytest.approx(-5.0)   # P e Tmin intatte


def test_senza_precipitazione_solo_bio_di_temperatura():
    tx, tn, _ = _giorni([2001])
    b = C.indici_annuali(tx, tn, None)
    assert set(b.data_vars) == {"BIO1", "BIO2", "BIO3", "BIO4", "BIO5", "BIO6", "BIO7", "BIO10", "BIO11"}


def test_aridita_classica_limiti_di_definizione_e_classi():
    assert float(C.de_martonne(400.0, 10.0)) == pytest.approx(20.0)
    assert np.isnan(float(C.de_martonne(400.0, -10.0)))
    assert float(C.lang(600.0, 10.0)) == pytest.approx(60.0) and np.isnan(float(C.lang(600.0, 0.0)))
    assert np.isnan(float(C.emberger(500.0, 5.0, 5.0)))
    # De Martonne: limiti inferiori inclusi, 55 resta «molto umido» (Baltas 2007)
    v = np.array([9.99, 10.0, 20.0, 24.0, 28.0, 35.0, 55.0, 55.01, np.nan])
    np.testing.assert_array_equal(C.classe_de_martonne(v).values, [0, 1, 2, 3, 4, 5, 5, 6, np.nan])
    np.testing.assert_array_equal(C.classe_lang(np.array([0, 19.9, 20, 40, 60, 100, 160, 300.0])).values, [0, 0, 1, 2, 3, 4, 5, 5])
    np.testing.assert_array_equal(C.classe_emberger(np.array([29.9, 30, 50, 90, 200.0])).values, [0, 1, 2, 3, 3])
    assert C.variante_invernale(-4.0) == "inverno molto freddo" and C.variante_invernale(0.0) == "inverno fresco"
    assert C.variante_invernale(12.0) == "inverno molto caldo" and C.variante_invernale(float("nan")) == "non disponibile"


def test_regime_sigla_tipi_e_parita():
    assert C.sigla_regime({"I": 240, "P": 150, "E": 50, "A": 240}) == "IAPE"
    assert C.tipo_regime("IAPE") == "mediterraneo" and C.tipo_regime("AIPE") == "submediterraneo"
    assert C.tipo_regime("PAEI") == "prealpino" and C.tipo_regime("EAPI") == "continentale" and C.tipo_regime("EPAI") == "altro"
    assert C.sigla_regime({"I": np.nan, "P": 1, "E": 1, "A": 1}) is None and np.isnan(C.codice_regime(None))
    assert C.codice_regime("AEPI") == C.REGIME_CLASSI.index("subcontinentale")


def test_climatologia_classi_e_regime_sulla_finestra():
    tx, tn, rr = _giorni([2001, 2002, 2003])
    mens = C.medie_mensili(tx, tn, rr)
    cl = C.indici_climatologia(C.climatologia(mens, [2001, 2002]))
    assert float(cl["BIO11"]) == pytest.approx(2 / 3)                      # trimestre climatologico dicembre-febbraio
    assert float(cl["demartonne_class"]) == 5 and float(cl["lang_class"]) == 3 and float(cl["emberger_class"]) == 2
    assert C.REGIME_CLASSI[int(cl["regime_pluviometrico"])] == "mediterraneo"
    assert float(cl["P_inverno"]) == pytest.approx(240.0) and float(cl["P_autunno"]) == pytest.approx(240.0)


def test_precipitazione_stagionale_usa_il_dicembre_precedente():
    tx, tn, rr = _giorni([2001, 2002])
    st = C.indici_annuali(tx, tn, rr, ("stagioni",))
    assert np.isnan(float(st["P_inverno"].sel(year=2001)))
    assert float(st["P_inverno"].sel(year=2002)) == pytest.approx(90 + 80 + 70)
    assert float(st["P_estate"].sel(year=2001)) == pytest.approx(50.0) and float(st["P_primavera"].sel(year=2002)) == pytest.approx(150.0)


def test_indici_mensili_estremi_e_rx5day_tra_due_mesi():
    t = pd.date_range("2001-01-01", "2001-12-31", freq="D")
    tx = xr.DataArray(np.full(len(t), 10.0), dims="time", coords={"time": t})
    tx[40] = 25.0                                   # 10 febbraio
    tn = tx - 5.0
    tn[100] = -3.0                                  # 11 aprile
    rr = xr.DataArray(np.zeros(len(t)), dims="time", coords={"time": t})
    rr[29:34] = 10.0                                # 30 gennaio - 3 febbraio
    m = C.indici_mensili(tx, tn, rr).sel(year=2001)
    assert float(m["TXx"].sel(month=2)) == 25.0 and float(m["TXx"].sel(month=1)) == 10.0
    assert float(m["TNn"].sel(month=4)) == -3.0 and float(m["TNx"].sel(month=2)) == 20.0 and float(m["TXn"].sel(month=2)) == 10.0
    assert float(m["DTR"].sel(month=4)) == pytest.approx((5.0 * 29 + 13.0) / 30)
    assert float(m["Rx1day"].sel(month=1)) == 10.0
    assert float(m["Rx5day"].sel(month=1)) == 20.0 and float(m["Rx5day"].sel(month=2)) == 50.0   # somma attribuita al suo ultimo giorno
    assert float(m["pr"].sel(month=1)) == 20.0 and float(m["pr"].sel(month=2)) == 30.0
    assert "TX90p" not in m                         # senza base nessun indice a percentile


def _costante_per_anno(valori):
    anni = sorted(valori)
    t = pd.date_range(f"{anni[0]}-01-01", f"{anni[-1]}-12-31", freq="D")
    v = np.array([valori[y] for y in t.year], dtype=float)
    return xr.DataArray(v, dims="time", coords={"time": t})


def test_bootstrap_a_mano_su_due_anni_di_base():
    # Base 2001-2002 con Tmax costante 1 (2001) e 2 (2002); 2003 fuori base con 1.5.
    # Bootstrap: per il 2001 la base diventa {2002, 2002} -> soglia 2 ovunque: TX90p = 0 %, TX10p = 100 %; per il 2002 la base è {2001, 2001}
    # -> soglia 1: TX90p = 100 %, TX10p = 0 %. Il 2003 resta col confronto semplice, uguale con e senza bootstrap.
    x = _costante_per_anno({2001: 1.0, 2002: 2.0, 2003: 1.5})
    con = C.indice_percentile("TX90p", x, (2001, 2002), bootstrap=True)
    senza = C.indice_percentile("TX90p", x, (2001, 2002), bootstrap=False)
    np.testing.assert_allclose(con.sel(year=[2001, 2002]).values, [0.0, 100.0])
    assert float(con.sel(year=2003)) == pytest.approx(float(senza.sel(year=2003)))
    dieci = C.indice_percentile("TX10p", x, (2001, 2002), bootstrap=True)
    np.testing.assert_allclose(dieci.sel(year=[2001, 2002]).values, [100.0, 0.0])
    assert con.attrs["bootstrap_zhang_2005"] == "attivo"


def test_senza_bootstrap_uguale_a_edh_indici_nuovi_e_mensili_coerenti():
    rng = np.random.default_rng(3)
    t = pd.date_range("2001-01-01", "2004-12-31", freq="D")
    x = xr.DataArray(15 + 8 * np.sin(2 * np.pi * t.day_of_year.values / 365) + rng.normal(0, 3, len(t)), dims="time", coords={"time": t})
    np.testing.assert_allclose(C.indice_percentile("TX90p", x, (2001, 2003)).values, N.tx90p(x, (2001, 2003)).values)
    np.testing.assert_allclose(C.indice_percentile("TN10p", x, (2001, 2003)).values, N.tn10p(x, (2001, 2003)).values)
    m = C.indici_mensili(x, x - 8, None, (2001, 2003))
    giorni = xr.DataArray(pd.Series(1, index=t).groupby([t.year, t.month]).size().values.reshape(4, 12), dims=("year", "month"))
    annuo = (m["TX90p"] * giorni).sum("month") / giorni.sum("month")      # media pesata dei mesi = percentuale annua
    np.testing.assert_allclose(annuo.values, N.tx90p(x, (2001, 2003)).values)


def test_bootstrap_solo_sulla_serie_delle_soglie():
    x = _costante_per_anno({2001: 1.0, 2002: 2.0, 2003: 1.5})
    fut = _costante_per_anno({2001: 3.0, 2002: 3.0, 2003: 3.0})
    a = C.indice_percentile("TX90p", fut, (2001, 2002), rif=x, bootstrap=True)
    b = C.indice_percentile("TX90p", fut, (2001, 2002), rif=x, bootstrap=False)
    np.testing.assert_allclose(a.values, b.values)
    assert a.attrs["bootstrap_zhang_2005"].startswith("non applicato")


def test_calcola_indici_nuovi_integra_famiglie_e_bootstrap():
    rng = np.random.default_rng(5)
    t = pd.date_range("2001-01-01", "2004-12-31", freq="D")
    base = 15 + 8 * np.sin(2 * np.pi * (t.day_of_year.values - 110) / 365)
    mk = lambda v: xr.DataArray(v, dims=("time", "latitude"), coords={"time": t, "latitude": [44.0]})
    tx = mk((base + 5 + rng.normal(0, 2, len(t)))[:, None])
    tn = mk((base - 5 + rng.normal(0, 2, len(t)))[:, None])
    rr = mk(np.where(rng.random(len(t)) < 0.3, 5.0, 0.0)[:, None])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        ds = N.calcola_indici_nuovi(tx, tn, rr, base=(2001, 2003))
        dsb = N.calcola_indici_nuovi(tx, tn, rr, base=(2001, 2003), famiglie=("etccdi",), bootstrap=True)
    assert set(C.ETICHETTE) <= set(ds.data_vars)
    assert ds["BIO12"].attrs["long_name"] == N.ETICHETTE["BIO12"] and ds["BIO12"].attrs["units"] == "mm"
    assert ds.attrs["bootstrap_zhang_2005"].startswith("non attivo") and dsb.attrs["bootstrap_zhang_2005"].startswith("attivo")
    np.testing.assert_allclose(dsb["TX90p"].sel(year=2004).values, ds["TX90p"].sel(year=2004).values)   # fuori base invariato
    assert not np.allclose(dsb["TX90p"].sel(year=2001).values, ds["TX90p"].sel(year=2001).values)


def test_nome_mensile_e_etichette():
    assert C.nome_mensile("tm_mese_07") == "Temperatura media mensile, luglio"
    assert C.nome_mensile("xx_mese_07") is None and C.nome_mensile("tm_mese_13") is None
    for k in C.ETICHETTE:
        assert len(C.NOMI_BREVI[k]) <= len(C.ETICHETTE[k]) and C.UNITA[k] is not None and C.DESCRIZIONI[k]


def test_opzioni_nelle_avanzate_6c_e_passate_al_calcolo():
    import json
    from pathlib import Path
    import edh_config as CFG
    pre = CFG.predefiniti("6c")
    assert pre["INDICI_BOOTSTRAP_ZHANG"] is False and pre["INDICI_MENSILI"] is True     # bootstrap spento per default
    assert not CFG.controlla(dict(pre), "6c")
    assert any("INDICI_BOOTSTRAP_ZHANG" in e for e in CFG.controlla(dict(pre, INDICI_BOOTSTRAP_ZHANG="si"), "6c"))
    nb = json.loads((Path(__file__).parent / "pipeline_unica_edh.ipynb").read_text(encoding="utf-8"))
    src = {c["id"]: "".join(c["source"]) for c in nb["cells"]}
    assert "bootstrap=INDICI_BOOTSTRAP_ZHANG, mensili=INDICI_MENSILI" in src["c6c000002"]
    assert 'indici_nuovi=globals().get("indici_nuovi")' in src["c18e79ab3"]                  # Excel con i fogli degli indici aggiuntivi
    assert "non è implementato" not in src["c6c000001"]
