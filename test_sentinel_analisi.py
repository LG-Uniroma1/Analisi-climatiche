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


# ---------------------------------------------------------------- modulatore
def test_modula_H_peso_zero_clip_e_nan():
    H = pd.Series([0.5, 0.5, 0.95, 0.5, 0.5], index=list("abcde"))
    s = pd.Series([3.0, -3.0, 3.0, np.nan, 0.0], index=list("abcde"))
    assert SN.modula_H(H, s, peso=0.0).tolist() == H.tolist()                                  # peso 0: invariato
    import edh_scala_pericolo as SP
    with SP.usa(False, 3.0):   # scala troncata a 1
        m = SN.modula_H(H, s, peso=0.10, scala_k=3.0)
        assert m["a"] == pytest.approx(0.55) and m["b"] == pytest.approx(0.45) and m["c"] == 1.0 and m["d"] == 0.5 and m["e"] == 0.5     # clip a 1, NaN invariato
        assert SN.modula_H(H, pd.Series([30.0] * 5, index=list("abcde")), 0.1, 3.0)["a"] == pytest.approx(0.55)                       # SUHI limitata a +-scala
        assert (m >= 0).all() and (m <= 1).all()
    with SP.usa(True, 3.0):   # scala oltre la saturazione: tetto 3,0 al posto di 1
        m2 = SN.modula_H(H, s, peso=0.10, scala_k=3.0)
        assert m2["c"] == pytest.approx(0.95 * 1.1) and m2["a"] == pytest.approx(0.55) and (m2 <= 3.0).all()
        assert SN.modula_H(pd.Series([2.9]), pd.Series([3.0]), 0.5, 3.0).iloc[0] == 3.0


def _legacy_risk(z):
    ids = z["zone_id"].astype(str)
    r = pd.DataFrame({"zone_id": ids, "H_storico": np.linspace(.3, .6, len(z)), "H_futuro": np.linspace(.5, .9, len(z)), "E": np.linspace(.4, .8, len(z)), "V": np.linspace(.8, .3, len(z))})
    import edh_climate as E
    for sc in ("storico", "futuro"):
        r[f"R_{sc}"] = E.risk_index(r[f"H_{sc}"], r["E"], r["V"], "geometric")
    return r


def test_modula_rischio_legacy(z_sat):
    r = _legacy_risk(z_sat)
    out, d = SN.modula_rischio_legacy(r, z_sat, peso=0.1, scala_k=3.0)
    assert d["applicato"] and out["H_futuro"].iloc[-1] > r["H_futuro"].iloc[-1] and out["H_futuro"].iloc[0] < r["H_futuro"].iloc[0]
    assert (out["R_futuro"] != r["R_futuro"]).any() and "dR" in out.columns and out.attrs["modulatore_lst"]["applicato"]
    assert r["H_futuro"].tolist() == _legacy_risk(z_sat)["H_futuro"].tolist()                   # l'originale non e toccato
    out0, d0 = SN.modula_rischio_legacy(r, z_sat.drop(columns=["sat_suhi_giorno_k"]))
    assert not d0["applicato"] and out0 is r and "non disponibile" in d0["motivo"]


# ---------------------------------------------------------------- uso nel modello a sotto-indici
def test_parametri_e_validazione():
    p = SN.parametri_modello()
    assert p["modula_pericolo"] is False and p["peso_modulatore"] == 0.10 and p["scala_suhi_k"] == 3.0 and p["peso_ndvi_in_V"] == 0.0 and p["peso_ndvi_suolo_verde"] == 0.30
    cfg = M.config_predefinita()
    assert "sentinel" not in cfg or not cfg["sentinel"].get("modula_pericolo")
    cfg["sentinel"] = SN.parametri_modello(modula_pericolo=True)
    M.valida_config(cfg)
    for k, v in (("modula_pericolo", "si"), ("peso_modulatore", -1), ("scala_suhi_k", 0)):
        c = M.config_predefinita()
        c["sentinel"] = dict(SN.parametri_modello(), **{k: v})
        with pytest.raises(ValueError):
            M.valida_config(c)


def test_da_namespace_sat():
    assert "sentinel" not in M.da_namespace({}) or not M.da_namespace({}).get("sentinel")
    c = M.da_namespace({"LST_MODULA_PERICOLO": True, "LST_PESO_MODULATORE": 0.2, "LST_SCALA_SUHI_K": 4.0, "NDVI_PESO_IN_V": 0.1})
    assert c["sentinel"]["modula_pericolo"] is True and c["sentinel"]["peso_modulatore"] == 0.2 and c["sentinel"]["scala_suhi_k"] == 4.0 and c["sentinel"]["peso_ndvi_in_V"] == 0.1
    with pytest.raises(ValueError):
        M.da_namespace({"LST_MODULA_PERICOLO": False, "LST_PESO_MODULATORE": -0.5})


def _val(z, cfg=None):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return M.calcola_rischio_multi(z, *sint_res(), config=cfg)


def test_default_invariato_con_o_senza_dati_satellitari():
    z = sint_zone()
    base = _val(z)
    con = _val(SN.aggiungi_a_zone(z, _tab(z)))
    for c in ("H_storico", "H_futuro", "E", "V", "R_storico", "R_futuro"):
        assert con[c].tolist() == pytest.approx(base[c].tolist()), c                       # con modulatore e peso in V spenti il rischio non cambia
    assert "modulatore_lst" not in con.attrs


def test_modulatore_opt_in_cambia_solo_h():
    z = sint_zone()
    zs = SN.aggiungi_a_zone(z, _tab(z))
    base = _val(zs)
    cfg = M.config_predefinita()
    cfg["sentinel"] = SN.parametri_modello(modula_pericolo=True, peso_modulatore=0.10)
    m = _val(zs, cfg)
    assert m.attrs["modulatore_lst"]["applicato"] and m.attrs["modulatore_lst"]["peso"] == 0.10
    suhi = zs["sat_suhi_giorno_k"].values
    f = 1 + 0.10 * np.clip(suhi / 3.0, -1, 1)
    assert m["H_futuro"].tolist() == pytest.approx(np.clip(base["H_futuro"].values * f, 0, 1).tolist())
    assert m["E"].tolist() == pytest.approx(base["E"].tolist()) and m["V"].tolist() == pytest.approx(base["V"].tolist())
    assert any("LST" in str(a) for a in m.attrs["avvisi"])
    # senza dati satellitari il modulatore acceso non fa nulla e lo dichiara
    s = _val(z, cfg)
    assert not s.attrs["modulatore_lst"]["applicato"] and s["H_futuro"].tolist() == pytest.approx(_val(z)["H_futuro"].tolist())
    assert any("non disponibile" in str(a) for a in s.attrs["avvisi"])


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
    t = SN.tabella_correlazioni_testo(c)
    assert "Confrontata con" in t.columns and t["rho di Spearman"].str.contains(",").any() and not t["Temperatura superficiale"].str.contains("sat_").any()


def test_correlazioni_senza_variazione_non_calcola():
    z = sint_zone()
    zs = SN.aggiungi_a_zone(z, _tab(z, lst=[40.0] * 6))
    c = SN.correlazioni(zs)
    assert c[c["LST"] == "sat_lst_giorno_c"]["rho"].isna().all()


def test_strati_zone_per_mappa_7b(z_sat):
    st = SN.strati_zone(z_sat)
    ch = {s["key"]: s for s in st}
    assert set(ch) == set(SN.COLONNE) and ch["sat_suhi_giorno_k"]["lo"] == -ch["sat_suhi_giorno_k"]["hi"] and ch["sat_verde_ndvi_pct"]["hi"] == 100
    assert len(ch["sat_lst_giorno_c"]["values"]) == 6 and ch["sat_lst_giorno_c"]["label"] == SN.ETICHETTE["sat_lst_giorno_c"] and len(ch["sat_ndvi_estivo"]["pal"]) == 9
    assert SN.strati_zone(sint_zone()) == []
