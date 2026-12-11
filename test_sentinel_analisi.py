# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Test di edh_sentinel_analisi: anomalia pesata per area, tabella per zona, modulatore opzionale del pericolo (spento di default), uso nel modello a sotto-indici
(NDVI nel verde descrittivo, opt-in in V), correlazioni, etichette e strati della mappa. Dati sintetici: nessuna chiamata a Copernicus Data Space."""
import warnings

import numpy as np
import pandas as pd
import pytest
from shapely.geometry import box
import geopandas as gpd

import edh_labels as LB
import edh_rischio_sottoindici as M
import edh_sentinel_analisi as SN
from test_rischio_sottoindici import sint_res, sint_zone


def _tab(zones, lst=None, notte=None, ndvi=None):
    n = len(zones)
    ids = zones["zone_id"].astype(str).tolist()
    t = pd.DataFrame(index=pd.Index(ids, name="zone_id"))
    t["ndvi_estivo"] = np.linspace(0.65, 0.25, n) if ndvi is None else ndvi
    t["lst_giorno_c"] = np.linspace(33, 45, n) if lst is None else lst
    t["lst_notte_c"] = np.linspace(19, 23, n) if notte is None else notte
    for c in ("ndvi", "lst_giorno", "lst_notte"):
        t[f"{c}_giorni"], t[f"{c}_anni"] = 5.0, 3.0
    return t


def _ctx(zones):
    r, n = sint_res()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return M.prepara_contesto(zones, r, n)


@pytest.fixture(scope="module")
def z_sat():
    z = sint_zone()
    return SN.aggiungi_a_zone(z, _tab(z))


# ---------------------------------------------------------------- anomalia e tabella
def test_anomalia_media_semplice_e_pesata_per_area():
    v = pd.Series([30.0, 40.0, 50.0], index=["a", "b", "c"])
    a = SN.anomalia(v)
    assert a.tolist() == pytest.approx([-10, 0, 10])
    w = pd.Series([1.0, 1.0, 2.0], index=["a", "b", "c"])          # media pesata = (30 + 40 + 100) / 4 = 42,5
    assert SN.anomalia(v, w).tolist() == pytest.approx([-12.5, -2.5, 7.5])
    assert SN.anomalia(pd.Series([np.nan, np.nan])).isna().all()


def test_anomalia_ignora_i_mancanti_e_non_li_trasforma_in_zero():
    v = pd.Series([30.0, np.nan, 50.0], index=["a", "b", "c"])
    a = SN.anomalia(v, pd.Series([1.0, 5.0, 1.0], index=["a", "b", "c"]))
    assert a["a"] == pytest.approx(-10) and a["c"] == pytest.approx(10) and np.isnan(a["b"])        # la zona senza dato non pesa nella media


def test_tabella_zone_e_aggiungi_a_zone():
    z = sint_zone()
    t = SN.tabella_zone(_tab(z), z)
    assert set(SN.COLONNE) <= set(t.columns) and t.index.tolist() == z["zone_id"].tolist()
    assert t["sat_verde_ndvi_pct"].iloc[0] == pytest.approx(100 * ((0.65 - 0.2) / 0.6) ** 2) and t["sat_verde_ndvi_pct"].iloc[-1] == pytest.approx(100 * ((0.25 - 0.2) / 0.6) ** 2)
    assert abs((t["sat_suhi_giorno_k"] * 1).mean()) < 3 and t["sat_suhi_giorno_k"].iloc[0] < 0 < t["sat_suhi_giorno_k"].iloc[-1]
    zz = SN.aggiungi_a_zone(z, _tab(z))
    assert zz["sat_lst_giorno_c"].tolist() == pytest.approx(np.linspace(33, 45, len(z)).tolist()) and "sat_ndvi_estivo" in zz.columns
    assert "sat_lst_giorno_c" not in z.columns                                                         # l'originale non cambia
    z2 = SN.aggiungi_a_zone(z, t)                                                                     # anche da tabella gia in forma sat_*
    assert z2["sat_suhi_notte_k"].tolist() == pytest.approx(zz["sat_suhi_notte_k"].tolist())


def test_zona_senza_dato_resta_nan():
    z = sint_zone()
    t = _tab(z, lst=[33, np.nan, 36, 38, 40, 41])
    zz = SN.aggiungi_a_zone(z, t)
    assert np.isnan(zz["sat_lst_giorno_c"].iloc[1]) and np.isnan(zz["sat_suhi_giorno_k"].iloc[1])
    assert SN.disponibili(zz) and "sat_lst_giorno_c" in SN.disponibili(zz)
    vuota = SN.aggiungi_a_zone(z, pd.DataFrame(np.nan, index=_tab(z).index, columns=_tab(z).columns))
    assert SN.disponibili(vuota) == []


def test_sintesi_valori_min_mediana_media_max(z_sat):
    s = SN.sintesi_valori(z_sat)
    r = s[s["Indicatore"] == SN.ETICHETTE["sat_lst_giorno_c"]].iloc[0]
    v = np.linspace(33, 45, 6)
    assert r["Zone con dato"] == 6 and r["Min"] == pytest.approx(33) and r["Max"] == pytest.approx(45) and r["Mediana"] == pytest.approx(np.median(v)) and r["Media"] == pytest.approx(v.mean())


# ---------------------------------------------------------------- etichette
def test_etichette_italiane_e_unita():
    for c in SN.COLONNE:
        assert LB.indicator_label(c) == SN.ETICHETTE[c] and "sat_" not in LB.indicator_label(c)
        assert SN.ETICHETTE[c] and SN.DESCRIZIONI[c]
    assert "[K]" in LB.indicator_label_unit("sat_suhi_giorno_k") and "[°C]" in LB.indicator_label_unit("sat_lst_notte_c") or "°C" in LB.indicator_label_unit("sat_lst_notte_c")
    assert "Landsat" in SN.ETICHETTE["sat_lst_giorno_c"] and "Sentinel-3" in SN.ETICHETTE["sat_lst_notte_c"] and "Sentinel-2" in SN.ETICHETTE["sat_ndvi_estivo"]


# ---------------------------------------------------------------- uso nel modello a sotto-indici
def test_parametri_e_validazione():
    p = SN.parametri_modello()
    assert p == {"peso_ndvi_suolo_verde": 0.30, "peso_ndvi_in_V": 0.0}
    cfg = M.config_predefinita()
    assert "sentinel" not in cfg
    cfg["sentinel"] = SN.parametri_modello(peso_ndvi_in_v=0.2)
    M.valida_config(cfg)
    for k, v in (("peso_ndvi_in_V", -1), ("peso_ndvi_suolo_verde", -0.1)):
        c = M.config_predefinita()
        c["sentinel"] = dict(SN.parametri_modello(), **{k: v})
        with pytest.raises(ValueError):
            M.valida_config(c)


def test_da_namespace_sat():
    assert "sentinel" not in M.da_namespace({})
    c = M.da_namespace({"NDVI_PESO_IN_V": 0.1})
    assert c["sentinel"] == {"peso_ndvi_suolo_verde": 0.30, "peso_ndvi_in_V": 0.1}
    with pytest.raises(ValueError):
        M.da_namespace({"NDVI_PESO_IN_V": -0.5})


def test_modulatore_lst_rimosso_dal_rischio():
    """10/12/2026: la LST non entra nel rischio (decisione del proprietario): nessun modulatore, nessuna opzione, nessun metodo di pesi da LST."""
    import edh_config as CFG
    import edh_pesi_ottimizzazione as OP
    assert not hasattr(SN, "modula_H") and not hasattr(SN, "PESO_MODULATORE") and not hasattr(SN, "SCALA_SUHI_K") and not hasattr(SN, "TESTO_MODULATORE")
    assert not hasattr(OP, "lst_riferimento") and "lst_riferimento" not in OP.METODI_PESI
    for nome in ("LST_MODULA_PERICOLO", "LST_PESO_MODULATORE", "LST_SCALA_SUHI_K"):
        assert nome not in CFG.predefiniti()
    z = sint_zone()
    zs = SN.aggiungi_a_zone(z, _tab(z))
    base = _val(zs)
    modificata = zs.copy()
    for c in ("sat_lst_giorno_c", "sat_lst_notte_c", "sat_suhi_giorno_k", "sat_suhi_notte_k"):
        modificata[c] = modificata[c] * 3 + 5.0
    con = _val(modificata)
    for c in ("H_storico", "H_futuro", "E", "V", "R_storico", "R_futuro"):
        assert con[c].tolist() == pytest.approx(base[c].tolist()), c   # cambiare LST e SUHI non cambia il rischio
    assert "modulatore_lst" not in con.attrs


def _val(z, cfg=None):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return M.calcola_rischio_multi(z, *sint_res(), config=cfg)


def test_default_invariato_con_o_senza_dati_satellitari():
    z = sint_zone()
    base = _val(z)
    con = _val(SN.aggiungi_a_zone(z, _tab(z)))
    for c in ("H_storico", "H_futuro", "E", "V", "R_storico", "R_futuro"):
        assert con[c].tolist() == pytest.approx(base[c].tolist()), c                       # con il peso del verde da NDVI in V a zero il rischio non cambia


def test_ndvi_in_suolo_verde_descrittivo_e_peso_in_v():
    z = sint_zone()
    zs = SN.aggiungi_a_zone(z, _tab(z))
    base, con = _val(z), _val(zs)
    assert con["SI_suolo_verde"].notna().all() and con["SI_suolo_verde"].tolist() != base["SI_suolo_verde"].tolist()   # il verde da NDVI affianca la copertura arborea
    cfg = M.config_predefinita()
    cfg["sentinel"] = SN.parametri_modello(peso_ndvi_in_v=0.5)
    v = _val(zs, cfg)
    assert "sat_verde_ndvi_pct" in v.attrs["ev_spec"] and v.attrs["ev_spec"]["sat_verde_ndvi_pct"]["group"] == "V" and v.attrs["ev_spec"]["sat_verde_ndvi_pct"]["direction"] == -1
    assert v["V"].tolist() != con["V"].tolist() and "sat_verde_ndvi_pct" not in con.attrs["ev_spec"]
    cfg["sentinel"] = SN.parametri_modello(peso_ndvi_suolo_verde=0.0)
    zero = _val(zs, cfg)
    assert zero["SI_suolo_verde"].tolist() == pytest.approx(base["SI_suolo_verde"].tolist(), nan_ok=True)


# ---------------------------------------------------------------- correlazioni e strati
def test_correlazioni_spearman_e_soglia_n_minima(z_sat):
    c = SN.correlazioni(z_sat)
    r = c[(c["LST"] == "sat_lst_giorno_c") & (c["Variabile"] == "sat_ndvi_estivo")].iloc[0]
    assert r["rho"] == pytest.approx(-1.0) and r["Zone"] == 6                                  # NDVI decresce quando la LST cresce
    r = c[(c["LST"] == "sat_lst_giorno_c") & (c["Variabile"] == "impermeabilizzazione_pct")].iloc[0]
    assert r["rho"] == pytest.approx(1.0)
    piccole = z_sat.iloc[:3]
    c3 = SN.correlazioni(piccole)
    assert c3["rho"].isna().all() and c3["p"].isna().all() and (c3["Zone"] == 3).all()           # meno di 5 zone: nessuna correlazione
    assert (c3["Stato"] == "non calcolabile: servono almeno 5 zone").all() and (c["Stato"] == "ok").all()
    t = SN.tabella_correlazioni_testo(c)
    assert "Confrontata con" in t.columns and t["rho di Spearman"].str.contains(",").any() and not t["Temperatura superficiale"].str.contains("sat_").any()


def test_correlazioni_senza_variazione_non_calcola():
    z = sint_zone()
    zs = SN.aggiungi_a_zone(z, _tab(z, lst=[40.0] * 6))
    c = SN.correlazioni(zs)
    assert c[c["LST"] == "sat_lst_giorno_c"]["rho"].isna().all()
    assert (c[c["LST"] == "sat_lst_giorno_c"]["Stato"] == "non calcolabile: valori tutti uguali").all()


def test_correlazioni_una_zona_nessun_nan_in_tabella(z_sat):
    c1 = SN.correlazioni(z_sat.iloc[:1])
    assert c1["rho"].isna().all() and (c1["Stato"] == "non calcolabile: servono almeno 5 zone").all() and (c1["Zone"] == 1).all()
    t = SN.tabella_correlazioni_testo(c1)
    assert (t["rho di Spearman"] == "non calcolabile: servono almeno 5 zone").all() and (t["p"] == "—").all()
    assert "n.d." not in " ".join(t["rho di Spearman"]) and "nan" not in " ".join(t.astype(str).values.ravel()).lower()
    fr = SN.frase_non_calcolabili(c1)
    assert fr.startswith("Non calcolabile: servono almeno 5 zone") and "nessun valore sostitutivo" in fr
    assert SN.frase_non_calcolabili(SN.correlazioni(z_sat)) is None                      # con zone sufficienti nessuna frase


def test_strati_zone_per_mappa_7b(z_sat):
    st = SN.strati_zone(z_sat)
    ch = {s["key"]: s for s in st}
    assert set(ch) == set(SN.COLONNE) and ch["sat_suhi_giorno_k"]["lo"] == -ch["sat_suhi_giorno_k"]["hi"] and ch["sat_verde_ndvi_pct"]["hi"] == 100
    assert len(ch["sat_lst_giorno_c"]["values"]) == 6 and ch["sat_lst_giorno_c"]["label"] == SN.ETICHETTE["sat_lst_giorno_c"] and len(ch["sat_ndvi_estivo"]["pal"]) == 9
    assert SN.strati_zone(sint_zone()) == []
