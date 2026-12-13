# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Test di edh_rischio_sottoindici (modello multi): valori attesi calcolati a mano su dati sintetici (griglia 2 x 3 celle, una zona per cella).
Le funzioni sintetiche (res, zones) sono usate anche da test_pesi_ottimizzazione e test_report_sottoindici. Nessun dato EDH reale."""
import warnings

import numpy as np
import pandas as pd
import xarray as xr
import geopandas as gpd
import pytest
from shapely.geometry import box

import edh_climate as E
import edh_rischio_sottoindici as M
import edh_socio as SO

CLIMA = {"h_utci_sun_ge32": (100, 50), "h_utci_shade_tmr_ge32": (60, 30), "h_utci_sun_ge38": (10, 10), "h_utci_shade_tmr_ge38": (5, 5),
         "h_wbgt_sun_ge28": (80, 30), "h_wbgt_shade_ge28": (50, 20), "h_wbgt_sun_ge31": (5, 5), "h_wbgt_shade_ge31": (2, 2),
         "h_heat_index_ge32": (100, 40), "h_tmr_sun_ge55": (250, 40), "h_tmr_sun_ge60": (150, 40), "heat_index_max": (36, 0.5), "wbgt_shade_max": (27, 0.3),
         "tropical_nights": (10, 5), "heatwave_days": (5, 3),
         "rx1day": (40, 5), "rx5day": (80, 8), "heavy_rain_days": (2, 0.5), "cdd_dry": (40, 6), "prcptot_etccdi": (800, -40), "wind_max": (12, 1),
         "CDD": (100, 40), "HDD": (1500, -50), "CDD_eurostat": (120, 40), "HDD_eurostat": (1400, -50)}
NUOVI = {"EHF_giorni": (5, 3), "lancet_giorni": (8, 4), "TN90p": (15, 3), "R95pTOT": (150, 10), "aridity_index": (0.5, -0.03), "cwb": (-300, -20),
         "SPEI12_mesi_secchi": (3, 0.5), "SPEI12_min": (-1.2, -0.1), "FWI_giorni_alto": (30, 5), "FWI_max": (35, 4)}
FUT = 1.3   # il futuro vale il storico x 1,3


def _ds(years, vals):
    d = {}
    for k, (base, grad) in vals.items():
        a = np.zeros((len(years), 2, 3))
        for i in range(2):
            for j in range(3):
                a[:, i, j] = base + grad * (i * 3 + j)    # cella k = riga*3 + colonna
        d[k] = (("year", "latitude", "longitude"), a)
    return xr.Dataset(d, coords={"year": list(years), "latitude": [41.80, 41.90], "longitude": [12.40, 12.50, 12.60]})


def sint_res(con_nuovi=True):
    r = {"ind_h": _ds(range(2000, 2005), CLIMA), "ind_f": _ds(range(2030, 2035), CLIMA) * FUT, "windows": ((2000, 2004), (2030, 2034))}
    n = {"ind_h": _ds(range(2000, 2005), NUOVI), "ind_f": _ds(range(2030, 2035), NUOVI) * FUT} if con_nuovi else None
    return r, n


def sint_zone(n=6):
    lats, lons = [41.80, 41.90], [12.40, 12.50, 12.60]
    cel = [(a, b) for a in lats for b in lons][:n]
    k = np.arange(n)
    z = gpd.GeoDataFrame({"zone_id": [f"Z{i + 1}" for i in range(n)], "densita_ab_km2": np.linspace(2500, 9000, n),
                          "anziani_pct": np.linspace(18, 30, n)[::-1] + k % 3, "impermeabilizzazione_pct": np.linspace(40, 85, n),
                          "verde_pct": np.linspace(35, 8, n), "n_ospedale": (k * 7) % 3, "n_scuola": (k * 5) % 4, "n_struttura_anziani": (k * 3) % 3,
                          "ombra_pct": np.linspace(40, 0, n)},
                         geometry=[box(b - 0.02, a - 0.02, b + 0.02, a + 0.02) for a, b in cel], crs=4326)
    z["funzioni_sensibili"] = z.n_ospedale + z.n_scuola + z.n_struttura_anziani
    return z


@pytest.fixture(scope="module")
def dati():
    r, n = sint_res()
    return r, n, sint_zone()


@pytest.fixture(scope="module")
def rischio(dati):
    r, n, z = dati
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return M.calcola_rischio_multi(z, r, n)


def _solo(cfg_pesi):
    """Configurazione con soli gli indicatori indicati (peso > 0): {indicatore: peso}."""
    cfg = M.config_predefinita()
    ps = {k: 0.0 for d in cfg["indicatori"].values() for k in d}
    ps.update(cfg_pesi)
    return M.applica_override(cfg, pesi_indicatori=ps)


# ---------------------------------------------------------------------------------------------------- punteggi
def test_norma_e_range_invertito():
    assert M.norma([5, -1, 20], 0, 10).tolist() == [0.5, 0.0, 1.0]
    assert M.norma([800, 1200, 300, 2000], 1200, 300).round(6).tolist() == [0.444444, 0.0, 1.0, 0.0]   # precipitazione totale: basso = peggio
    assert M.norma([0.35], 0.65, 0.05).iloc[0] == pytest.approx(0.5)                                      # indice di aridita


def test_media_pesata_rinormalizza_i_mancanti():
    Z = pd.DataFrame({"a": [1.0, 0.5, np.nan], "b": [0.0, np.nan, np.nan]})
    h = M.media_pesata(Z, pd.Series({"a": 0.75, "b": 0.25}))
    assert h.iloc[0] == pytest.approx(0.75) and h.iloc[1] == pytest.approx(0.5) and np.isnan(h.iloc[2])


def test_punteggio_sottoindice_esclude_e_rinormalizza():
    tab = pd.DataFrame({"x": [0.0, 10.0], "y": [5.0, np.nan], "z": [np.nan, np.nan]}, index=["A", "B"])
    ind = {"x": {"peso": 0.6, "lo": 0, "hi": 10}, "y": {"peso": 0.4, "lo": 0, "hi": 10}, "z": {"peso": 0.5, "lo": 0, "hi": 1},
           "w": {"peso": 0.5, "lo": 0, "hi": 1}, "v": {"peso": 0.0, "lo": 0, "hi": 1}}
    s, Z, usati, esclusi = M.punteggio_sottoindice(tab, ind)
    assert esclusi == {"z": "senza valori nelle zone", "w": "non disponibile", "v": "peso 0"}
    assert usati == {"x": pytest.approx(0.6), "y": pytest.approx(0.4)}
    assert s["A"] == pytest.approx(0.6 * 0 + 0.4 * 0.5)         # = 0,2
    assert s["B"] == pytest.approx(1.0)                          # y mancante in B: resta solo x, rinormalizzato


def test_valore_funzioni_per_categoria_e_dato_mancante():
    a = pd.DataFrame({"n_ospedale": [1, 0, np.nan], "n_scuola": [2, 3, np.nan], "n_struttura_anziani": [0, 1, np.nan]}, index=["A", "B", "C"])
    av = []
    v, prov = M.valore_funzioni(a, M.CATEGORY_WEIGHTS, av)
    assert v["A"] == pytest.approx(1 * 1.5 + 2 * 1.0 + 0 * 1.5) and v["B"] == pytest.approx(0 + 3 + 1.5)
    assert np.isnan(v["C"])                                       # dato mancante non e zero strutture
    assert any("non e zero" in x for x in av) and prov["pesi_categoria"]["ospedale"] == 1.5


def test_valore_funzioni_senza_conteggi_usa_il_totale_con_avviso():
    a = pd.DataFrame({"funzioni_sensibili": [2.0, 4.0]}, index=["A", "B"])
    av = []
    v, prov = M.valore_funzioni(a, M.CATEGORY_WEIGHTS, av)
    assert v.tolist() == [2.0, 4.0] and av and not prov["conteggi_per_categoria"]


# ---------------------------------------------------------------------------------------------------- configurazione
def test_default_e_pesi_proposti():
    c = M.config_predefinita()
    assert not hasattr(M, "MODELLO_PREDEFINITO") and not hasattr(M, "MODELLI")   # il modello legacy non esiste piu
    assert c["pesi_H_caldo"] == {"caldo_diurno": 0.6, "caldo_notturno": 0.4}
    assert {k: v["peso"] for k, v in c["indicatori"]["caldo_notturno"].items()} == {"tropical_nights": 0.30, "heatwave_days": 0.25, "EHF_giorni": 0.15, "lancet_giorni": 0.15, "TN90p": 0.15}
    for s in ("caldo_diurno", "caldo_notturno", "precipitazioni", "siccita"):
        assert sum(v["peso"] for v in c["indicatori"][s].values()) == pytest.approx(1.0)
    assert c["category_weights"] == {"ospedale": 1.5, "scuola": 1.0, "struttura_anziani": 1.5}
    assert {k: v["weight"] for k, v in c["ev"].items()} == {"densita_ab_km2": 0.5, "funzioni_sensibili": 0.5, "anziani_pct": 0.35, "impermeabilizzazione_pct": 0.35, "verde_pct": 0.30}


def test_override_validazione_e_nessuna_modifica_silenziosa():
    c = M.config_predefinita()
    c2 = M.applica_override(c, pesi_indicatori={"rx1day": 0.5}, range_indicatori={"rx1day": (10, 100)}, category_weights={"scuola": 2.0}, pesi_sottoindici={"caldo_diurno": 0.5})
    assert c2["indicatori"]["precipitazioni"]["rx1day"]["peso"] == 0.5 and c2["indicatori"]["precipitazioni"]["rx1day"]["hi"] == 100
    assert c["indicatori"]["precipitazioni"]["rx1day"]["peso"] == 0.3 and c["category_weights"]["scuola"] == 1.0     # l'originale non cambia
    with pytest.raises(ValueError, match="sconosciuto"):
        M.applica_override(c, pesi_indicatori={"xyz": 1})
    with pytest.raises(ValueError, match="rischio complessivo"):
        M.applica_override(c, pesi_sottoindici={"vento": 1})
    with pytest.raises(ValueError, match="coincidono"):
        M.applica_override(c, range_indicatori={"rx1day": (5, 5)})
    with pytest.raises(ValueError, match="negativo"):
        M.applica_override(c, category_weights={"scuola": -1})
    with pytest.raises(ValueError, match="non e un numero"):
        M.applica_override(c, pesi_indicatori={"rx1day": float("nan")})


def test_da_namespace():
    ns = {"PESO_SI_CALDO_DIURNO": 0.7, "PESO_SI_CALDO_NOTTURNO": 0.3, "PESO_CAT_SCUOLA": 2.0, "PESI_INDICATORI": {"wind_max": 2.0}, "RANGE_INDICATORI": {"wind_max": (5, 25)}, "RISK_METHOD": "sum"}
    c = M.da_namespace(ns)
    assert c["pesi_H_caldo"] == {"caldo_diurno": 0.7, "caldo_notturno": 0.3} and c["category_weights"]["scuola"] == 2.0
    assert c["indicatori"]["vento"]["wind_max"] == {"peso": 2.0, "lo": 5, "hi": 25} and c["metodo"] == "sum"
    assert M.da_namespace({}) == M.config_predefinita()


# ---------------------------------------------------------------------------------------------------- valori calcolati a mano
def test_sottoindice_notturno_a_mano(dati):
    r, n, z = dati
    cfg = _solo({"tropical_nights": 0.3, "heatwave_days": 0.25})
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        g = M.calcola_rischio_multi(z, r, None, config=cfg)
    for k in range(6):
        tn, hw = (10 + 5 * k) * FUT / 60, (5 + 3 * k) * FUT / 40
        assert g.loc[k, "SI_caldo_notturno_futuro"] == pytest.approx((0.3 * tn + 0.25 * hw) / 0.55, abs=1e-6)
        tn0, hw0 = (10 + 5 * k) / 60, (5 + 3 * k) / 40
        assert g.loc[k, "SI_caldo_notturno_storico"] == pytest.approx((0.3 * tn0 + 0.25 * hw0) / 0.55, abs=1e-6)
    assert g.attrs["sottoindici"]["caldo_notturno"]["usati"] == {"tropical_nights": pytest.approx(0.3 / 0.55), "heatwave_days": pytest.approx(0.25 / 0.55)}


def test_indicatori_mancanti_esclusi_con_avviso(dati):
    r, _, z = dati
    with pytest.warns(UserWarning, match="indicatori esclusi"):
        g = M.calcola_rischio_multi(z, r, None)                # senza indici nuovi: niente EHF, Lancet, TN90p, R95pTOT, aridita, cwb
    u = g.attrs["sottoindici"]["caldo_notturno"]
    assert u["usati"] == {"tropical_nights": pytest.approx(0.3 / 0.55), "heatwave_days": pytest.approx(0.25 / 0.55)}
    assert set(u["esclusi"]) == {"EHF_giorni", "lancet_giorni", "TN90p"} and set(u["esclusi"].values()) == {"non disponibile"}
    assert {"EHF_giorni", "lancet_giorni", "TN90p"} <= set(g.attrs["hazard_missing"])
    assert any("caldo_notturno" in a for a in g.attrs["avvisi"])
    assert g.attrs["sottoindici"]["siccita"]["usati"].keys() == {"cdd_dry", "prcptot_etccdi"}


def _area_km2(z):
    return z.to_crs(z.estimate_utm_crs()).area / 1e6


def test_servizi_assoluti_per_km2_e_conteggi_separati(rischio):
    # funzioni pesate = 1,5 x ospedali + 1,0 x scuole + 1,5 x strutture: [0; 2,5; 5; 3; 1,5; 4]; scala assoluta: (pesate / km2 della zona) / 16,5, saturata a 1
    z = sint_zone()
    area = _area_km2(z).to_numpy()
    assert rischio["funzioni_sensibili_pesate"].tolist() == [0.0, 2.5, 5.0, 3.0, 1.5, 4.0]
    attese = np.clip(np.array([0.0, 2.5, 5.0, 3.0, 1.5, 4.0]) / area / 16.5, 0, 1)
    assert rischio["Z_funzioni_sensibili"].to_numpy() == pytest.approx(attese)
    assert rischio["funzioni_sensibili_km2"].to_numpy() == pytest.approx(np.array([0.0, 2.5, 5.0, 3.0, 1.5, 4.0]) / area)
    assert rischio["n_ospedale"].tolist() == [0, 1, 2, 0, 1, 2] and rischio["n_scuola"].tolist() == [0, 1, 2, 3, 0, 1] and rischio["n_struttura_anziani"].tolist() == [0] * 6
    # E = 0,5 densita/10000 + 0,5 servizi assoluti (zona 1: densita 2500)
    assert rischio.loc[0, "E"] == pytest.approx(0.5 * 0.25 + 0.5 * 0.0) and rischio.loc[2, "E"] == pytest.approx(0.5 * 0.51 + 0.5 * attese[2])
    # V: 0,35 anziani/40 + 0,35 impermeabilizzazione/100 + 0,30 (1 - verde/100)
    v0 = 0.35 * z.anziani_pct[0] / 40 + 0.35 * z.impermeabilizzazione_pct[0] / 100 + 0.30 * (1 - z.verde_pct[0] / 100)
    assert rischio.loc[0, "V"] == pytest.approx(v0)


def test_servizi_indipendenti_dalle_altre_zone(dati):
    # la stessa zona ha lo stesso punteggio con 6 zone, con 3 o con una sola (scala assoluta: nessun minimo-massimo tra zone)
    r, n, z = dati
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        g6 = M.calcola_rischio_multi(z, r, n)
        g1 = M.calcola_rischio_multi(z.iloc[[2]].reset_index(drop=True), r, n)
    assert g1.loc[0, "Z_funzioni_sensibili"] == pytest.approx(g6.loc[2, "Z_funzioni_sensibili"])
    assert g1.loc[0, "E_n"] == 2 and g1.loc[0, "E"] == pytest.approx(g6.loc[2, "E"])


def test_servizi_range_da_namespace_e_saturazione(dati):
    r, n, z = dati
    cfg = M.da_namespace({"RANGE_FUNZIONI_SENSIBILI": (0.0, 0.2)})
    assert (cfg["ev"]["funzioni_sensibili"]["lo"], cfg["ev"]["funzioni_sensibili"]["hi"]) == (0.0, 0.2)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        g = M.calcola_rischio_multi(z, r, n, config=cfg)
    area = _area_km2(z).to_numpy()
    assert g["Z_funzioni_sensibili"].to_numpy() == pytest.approx(np.clip(np.array([0.0, 2.5, 5.0, 3.0, 1.5, 4.0]) / area / 0.2, 0, 1))
    assert M.config_predefinita()["ev"]["funzioni_sensibili"]["hi"] == 16.5 and M.config_predefinita()["ev"]["funzioni_sensibili"]["norm"] == "absolute"
    for r_ in ((1.0, 1.0), (5.0, 1.0), (0.0,), "ab"):
        with pytest.raises(ValueError, match="RANGE_FUNZIONI_SENSIBILI"):
            M.da_namespace({"RANGE_FUNZIONI_SENSIBILI": r_})


def test_servizi_zona_piccola_avviso_e_area_mancante(dati):
    r, n, z = dati
    # zona molto piccola: avviso, valore non modificato (saturato)
    zp = z.iloc[[2]].copy().reset_index(drop=True)
    c = zp.geometry.iloc[0].centroid
    zp["geometry"] = [box(c.x - 0.001, c.y - 0.001, c.x + 0.001, c.y + 0.001)]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        gp = M.calcola_rischio_multi(zp, r, n)
    assert gp.loc[0, "Z_funzioni_sensibili"] == 1.0 and any("sotto 0,1 km2" in a or "sotto 0.1 km2" in a for a in gp.attrs["avvisi"])
    # senza area (colonna area_km2 non utilizzabile e geometria senza CRS): componente esclusa, dichiarata, il conteggio grezzo non entra nella scala per km2
    ctx = M.prepara_contesto(z, r, n)
    ctx2 = dict(ctx, crs=None, area_km2=None, attrs=pd.DataFrame(ctx["attrs"].drop(columns="geometry")))
    ctx2["attrs"]["funzioni_sensibili"] = 99.0      # conteggio grezzo: non deve finire nella scala per km2
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        v = M.valuta(ctx2)
    assert any("area delle zone non disponibile" in a for a in v["avvisi"])
    assert "funzioni_sensibili" not in v["attrs_ev"].columns and v["tab"]["SI_servizi"].isna().all() and (v["tab"]["E_n"] == 1).all()


def test_category_weights_cambiano_solo_e(dati, rischio):
    r, n, z = dati
    cfg = M.applica_override(M.config_predefinita(), category_weights={"ospedale": 1.0, "scuola": 1.0, "struttura_anziani": 1.0})
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        g = M.calcola_rischio_multi(z, r, n, config=cfg)
    assert g["funzioni_sensibili_pesate"].tolist() == (z.n_ospedale + z.n_scuola + z.n_struttura_anziani).astype(float).tolist()
    assert g["H_futuro"].tolist() == pytest.approx(rischio["H_futuro"].tolist())     # H non dipende dai pesi di categoria
    assert g["E"].tolist() != rischio["E"].tolist()


def test_h_caldo_e_r_a_mano(rischio):
    g = rischio
    for sc in ("storico", "futuro"):
        h = 0.6 * g[f"SI_caldo_diurno_{sc}"] + 0.4 * g[f"SI_caldo_notturno_{sc}"]
        assert g[f"H_{sc}"].tolist() == pytest.approx(h.tolist())
        h2, e, v = g[f"H_{sc}"], g["E"], g["V"]
        atteso = E.risk_index(h2, e, v, "geometric")
        assert g[f"R_{sc}"].tolist() == pytest.approx(atteso.tolist())
    # un punto: media geometrica con minimo 0,02 sui fattori (come il legacy)
    i = 2
    assert g.loc[i, "R_futuro"] == pytest.approx((max(g.loc[i, "H_futuro"], .02) * max(g.loc[i, "E"], .02) * max(g.loc[i, "V"], .02)) ** (1 / 3))
    assert (g["R_futuro"] > g["R_storico"]).all()


def test_pericoli_a_parte_non_entrano_nel_complessivo(dati, rischio):
    r, n, z = dati
    cfg = M.applica_override(M.config_predefinita(), pesi_indicatori={"rx1day": 5.0, "wind_max": 9.0, "cdd_dry": 7.0}, range_indicatori={"wind_max": (0, 5)})
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        g = M.calcola_rischio_multi(z, r, n, config=cfg)
    for c in ("H_storico", "H_futuro", "R_storico", "R_futuro", "E", "V"):
        assert g[c].tolist() == pytest.approx(rischio[c].tolist())           # il rischio complessivo non cambia
    assert g["SI_vento_futuro"].tolist() != rischio["SI_vento_futuro"].tolist()
    assert g["R_vento_futuro"].tolist() == pytest.approx(E.risk_index(g["SI_vento_futuro"], g["E"], g["V"], "geometric").tolist())
    # vento: wind_max (12 + k) x 1,3 su range (8, 30) del predefinito
    assert rischio.loc[0, "SI_vento_futuro"] == pytest.approx((12 * FUT - 8) / 22)


def test_siccita_basso_e_peggio(rischio):
    # prcptot_etccdi (800 - 40 k) x 1,3 su range (1200, 300): decresce con k, quindi il punteggio cresce con k
    t = M.tabella_sottoindice(rischio, "siccita", "futuro")
    assert t["prcptot_etccdi"].is_monotonic_increasing
    assert t.loc["Z1", "prcptot_etccdi"] == pytest.approx((1200 - 800 * FUT) / 900)
    assert t.loc["Z1", "aridity_index"] == pytest.approx((0.65 - 0.5 * FUT) / 0.6)


def test_metodi_di_combinazione(dati):
    r, n, z = dati
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        res = {m: M.calcola_rischio_multi(z, r, n, method=m) for m in M.METODI}
    g = res["product"]
    assert g["R_futuro"].tolist() == pytest.approx((g["H_futuro"] * g["E"] * g["V"]).tolist())
    s = res["sum"]
    assert s["R_futuro"].tolist() == pytest.approx(((s["H_futuro"] + s["E"] + s["V"]) / 3).tolist())
    assert res["geometric"].attrs["method"] == "geometric"


def test_senza_nessun_indicatore_del_caldo_errore(dati):
    r, _, z = dati
    r2 = {**r, "ind_h": r["ind_h"][["rx1day", "wind_max"]], "ind_f": r["ind_f"][["rx1day", "wind_max"]]}
    with pytest.raises(ValueError, match="caldo"):
        M.calcola_rischio_multi(z, r2, None)


def test_alias_tree_canopy_pct(dati, rischio):
    r, n, z = dati
    z2 = z.rename(columns={"verde_pct": "tree_canopy_pct"})
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        g = M.calcola_rischio_multi(z2, r, n)
    assert g["V"].tolist() == pytest.approx(rischio["V"].tolist())


def test_ombra_modifica_h_non_v(dati, rischio):
    r, n, z = dati
    z2 = z.copy(); z2["ombra_pct"] = 100.0 - z2["ombra_pct"]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        g = M.calcola_rischio_multi(z2, r, n)
    assert g["V"].tolist() == pytest.approx(rischio["V"].tolist()) and g["H_futuro"].tolist() != rischio["H_futuro"].tolist()


def test_tabelle_pesi_e_riepilogo(rischio):
    tp = M.tabella_pesi(rischio)
    assert set(tp["Stato"]) == {"usato"} and not tp.empty
    caldo = tp[tp["Gruppo"] == "caldo_notturno"]
    assert caldo["Peso normalizzato usato"].sum() == pytest.approx(1.0)
    cat = tp[tp["Livello"] == "Funzioni sensibili: peso per punto"].set_index("Voce")["Peso configurato"]
    assert cat.to_dict() == {"ospedale": 1.5, "scuola": 1.0, "struttura_anziani": 1.5}
    ti = M.tabella_riepilogo(rischio, "futuro")
    assert {"H caldo_diurno", "H precipitazioni", "H siccita", "H vento", "E", "V", "H caldo", "R caldo (complessivo)", "R precipitazioni", "R siccita", "R vento"} <= set(ti.columns)
    assert "R_sub = H_sub x E x V" in M.tabella_sottoindice(rischio, "vento", "futuro").columns


def test_energia_e_descrittivi_fuori_dal_rischio(rischio):
    assert {"SI_energia_raffrescamento_futuro", "SI_energia_riscaldamento_futuro", "SI_popolazione", "SI_servizi", "SI_suolo_verde"} <= set(rischio.columns)
    assert not any(c.startswith("R_energia") for c in rischio.columns)
    assert "HDD" not in rischio.attrs["hazard_cfg"] and "CDD" not in rischio.attrs["hazard_cfg"]
    # energia: CDD (100 + 40 k) x 1,3 e CDD_eurostat (120 + 40 k) x 1,3 su (0, 700), pesi predefiniti del sotto-indice, solo informativa
    w = M.INDICATORI_PREDEFINITI["energia_raffrescamento"]
    atteso = sum(w[k][0] * (b0 * FUT) / 700 for k, b0 in (("CDD", 100), ("CDD_eurostat", 120))) / sum(w[k][0] for k in ("CDD", "CDD_eurostat"))
    assert rischio.loc[0, "SI_energia_raffrescamento_futuro"] == pytest.approx(atteso, abs=1e-6)


def test_hazard_cfg_piatto_somma_a_uno(rischio):
    assert sum(v[0] for v in rischio.attrs["hazard_cfg"].values()) == pytest.approx(1.0, abs=1e-3)
    assert rischio.attrs["hazard_cfg"]["tropical_nights"][0] == pytest.approx(0.4 * 0.3, abs=1e-5)       # 0,40 x 0,30
    # indicatori del diurno usati: pesi 0,25 + 0,15 + 0,20 + 0,10 + 0,10 + 0,10 + 0,05 + 0,05 = 1,00 (tutti presenti nella fixture)
    assert rischio.attrs["hazard_cfg"]["h_utci_ge32"][0] == pytest.approx(0.6 * 0.25, abs=1e-5)


# ---------------------------------------------------------------------------------------------------- rischio senza modello e conteggi
def rischio_senza_modello(multi):
    """Rischio nella forma 'standard' (senza attrs del modello multi e senza colonne SI_*): serve a provare il comportamento di riserva del report,
    ora che il modello a pericolo unico (run_risk) e stato rimosso. Ritorna {'risk': GeoDataFrame, 'sensitivity': None}."""
    g = multi["risk"].drop(columns=[c for c in multi["risk"].columns if str(c).startswith("SI_")]).copy()
    g.attrs = {k: v for k, v in multi["risk"].attrs.items() if k not in ("modello", "config", "sottoindici", "modulatore_lst")}
    return {"risk": g, "sensitivity": None}


def test_rischio_senza_modello_non_ha_attrs_multi(rischio):
    o = rischio_senza_modello({"risk": rischio})
    assert "modello" not in o["risk"].attrs and "SI_caldo_diurno_futuro" not in o["risk"].columns
    assert "modello" in rischio.attrs and "SI_caldo_diurno_futuro" in rischio.columns


def _punti(rows):
    from shapely.geometry import Point
    return gpd.GeoDataFrame({"categoria": [r[0] for r in rows], "fonte": [r[1] for r in rows]}, geometry=[Point(r[2], r[3]) for r in rows], crs=4326)


def test_n_categoria_in_sensitive_counts_e_build_zone_table():
    z = sint_zone(3)
    pts = _punti([("ospedale", "ufficiale", 12.400, 41.800), ("scuola", "ufficiale", 12.400, 41.801), ("scuola", "OSM", 12.401, 41.800), ("struttura_anziani", "OSM", 12.500, 41.800)])
    c = SO.sensitive_counts(z, pts)
    assert c.loc["Z1", ["n_ospedale", "n_scuola", "n_struttura_anziani"]].tolist() == [1, 2, 0]
    assert c.loc["Z2", ["n_ospedale", "n_scuola", "n_struttura_anziani"]].tolist() == [0, 0, 1]
    assert c.loc["Z3", "funzioni_sensibili"] == 0 and "n_ufficiale" in c.columns
    cp = SO.sensitive_counts(z, pts, category_weights=M.CATEGORY_WEIGHTS)
    assert cp.loc["Z1", "funzioni_sensibili"] == pytest.approx(1.5 + 2.0)          # un ospedale (1,5) e due scuole (1,0)
    t = SO.build_zone_table(z[["zone_id", "geometry"]], pd.DataFrame({"popolazione": [100.0] * 3, "anziani_pct": [20.0] * 3}, index=z.zone_id), sensitive=cp)
    assert {"n_ospedale", "n_scuola", "n_struttura_anziani", "funzioni_sensibili"} <= set(t.columns) and "n_OSM" not in t.columns


def test_punti_mostrati_uguali_ai_punti_contati():
    """Deduplicazione OSM/ufficiali: i punti della mappa (punti_funzioni) sono gli stessi che entrano nel conteggio (merge_sensitive + sensitive_counts)."""
    import edh_mappe_esposizione as ME
    z = sint_zone(3)
    uff = _punti([("ospedale", "x", 12.400, 41.800), ("scuola", "x", 12.500, 41.800)])
    osm = _punti([("ospedale", "x", 12.4002, 41.8001),    # a circa 25 m dall'ospedale ufficiale: duplicato
                  ("scuola", "x", 12.4002, 41.8001),      # stessa posizione ma altra categoria: tenuto
                  ("scuola", "x", 12.5100, 41.8000)])     # lontano: tenuto
    merged, rep = SO.merge_sensitive(official=uff, osm=osm, dedupe_m=50)
    mostrati = ME.punti_funzioni(uff, osm, dedupe_m=50)
    assert rep["OSM_duplicati_scartati"] == 1 and len(mostrati) == len(merged) == 4
    contati = SO.sensitive_counts(z, merged)
    # tutti i punti mostrati cadono nelle zone Z1 e Z2: i conteggi per categoria sommano ai punti mostrati
    assert int(contati[[c for c in contati.columns if c in ("n_ospedale", "n_scuola", "n_struttura_anziani")]].sum().sum()) == len(mostrati)
    assert contati.loc["Z1", "n_ospedale"] == 1 and contati.loc["Z1", "n_scuola"] == 1 and contati.loc["Z2", "n_scuola"] == 2   # il duplicato dell'ospedale non e contato
    assert sorted(mostrati["categoria"].astype(str)) == sorted(merged["categoria"].astype(str))
    # senza deduplicazione (comportamento precedente) la mappa mostra il duplicato
    assert len(ME.punti_funzioni(uff, osm, dedupe_m=None)) == 5


# ---------------------------------------------------------------------------------------------------- una sola zona


def _una_zona(modo=None):
    r, n = sint_res()
    z = sint_zone(1)
    cfg = M.config_predefinita()
    if modo:
        cfg["norm_relativa_degenere"] = modo
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        g = M.calcola_rischio_multi(z, r, n, config=cfg)
    return g, [str(x.message) for x in w]


def test_una_zona_servizi_calcolabili_con_scala_assoluta():
    # dall'11/12/2026 i servizi hanno scala assoluta: una sola zona non e piu un caso degenere (E_n = 2, SI_servizi definito)
    g, w = _una_zona()
    assert len(g) == 1 and g.loc[0, "E_n"] == 2
    area = _area_km2(sint_zone(1)).iloc[0]
    # zona Z1 senza funzioni sensibili (0 pesate): punteggio 0, non NaN
    assert g.loc[0, "SI_servizi"] == pytest.approx(0.0) and g.loc[0, "E"] == pytest.approx(0.5 * 0.25 + 0.5 * 0.0) and area > 1
    assert not any("non calcolabile" in m for m in w) and not any("non calcolabile" in a for a in g.attrs["avvisi"])


def test_norm_relativa_degenere_non_valido_e_da_namespace():
    cfg = M.config_predefinita()
    assert cfg["norm_relativa_degenere"] == "esclusa"
    cfg["norm_relativa_degenere"] = "zero"
    with pytest.raises(ValueError, match="norm_relativa_degenere"):
        M.valida_config(cfg)
    assert M.da_namespace({"NORM_RELATIVA_DEGENERE": "neutro"})["norm_relativa_degenere"] == "neutro"


def test_report_nessun_avviso_una_zona():
    import edh_report_sottoindici as RS
    g, _ = _una_zona()
    assert RS.avvisi_normalizzazione(g) == []    # scala assoluta: nessun avviso di normalizzazione con una sola zona


# ---------------------------------------------------------------------------------------------------- indicatori sempre nulli (11/12/2026)
def _res_zero(chiavi, storico=True, futuro=True, n=6):
    """Come sint_res ma con gli indicatori `chiavi` uguali a 0 in tutte le zone nel periodo storico e/o futuro."""
    def ds(anni, vals, zero):
        v = {k: ((0.0, 0.0) if (k in chiavi and zero) else x) for k, x in vals.items()}
        return _ds(anni, v)
    r = {"ind_h": ds(range(2000, 2005), CLIMA, storico), "ind_f": ds(range(2030, 2035), CLIMA, futuro), "windows": ((2000, 2004), (2030, 2034))}
    nn = {"ind_h": ds(range(2000, 2005), NUOVI, storico), "ind_f": ds(range(2030, 2035), NUOVI, futuro)}
    if futuro:
        r["ind_f"] = r["ind_f"] * FUT
        nn["ind_f"] = nn["ind_f"] * FUT
    return r, nn


def _calcola(r, n, z=None, config=None):
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        g = M.calcola_rischio_multi(z if z is not None else sint_zone(), r, n, config=config)
    return g, [str(x.message) for x in w]


def test_indicatore_sempre_nullo_escluso_da_h_con_pesi_rinormalizzati():
    r, n = _res_zero({"tropical_nights", "EHF_giorni"})
    g, w = _calcola(r, n)
    inf = g.attrs["sottoindici"]["caldo_notturno"]
    assert inf["esclusi"]["tropical_nights"] == "sempre nullo nell'area" and inf["esclusi"]["EHF_giorni"] == "sempre nullo nell'area"
    assert "tropical_nights" not in inf["usati"] and abs(sum(inf["usati"].values()) - 1.0) < 1e-12
    # equivale ad avere peso 0 su quegli indicatori (pesi rinormalizzati sugli altri)
    r0, n0 = sint_res()
    cfg = M.config_predefinita()
    for k in ("tropical_nights", "EHF_giorni"):
        cfg["indicatori"]["caldo_notturno"][k]["peso"] = 0.0
    g0, _ = _calcola(r0, n0, config=cfg)
    assert g["SI_caldo_notturno_futuro"].to_numpy() == pytest.approx(g0["SI_caldo_notturno_futuro"].to_numpy())
    assert g["H_futuro"].to_numpy() == pytest.approx(g0["H_futuro"].to_numpy())
    # dichiarato: avviso nel notebook (warnings e attrs), riga nella tabella dei pesi e nel JSON
    assert any("sempre nullo nell'area" in a and "tropical_nights" in a for a in g.attrs["avvisi"]) and any("sempre nullo nell'area" in m for m in w)
    t = M.tabella_pesi(g)
    assert (t.loc[t["Voce"] == "tropical_nights", "Stato"] == "escluso: sempre nullo nell'area").all()
    assert (t.loc[t["Voce"] == "TN90p", "Stato"] == "usato").all()
    import edh_report_sottoindici as RS
    import json
    d = json.loads(json.dumps(RS.pesi_dict(g)))
    assert d["sottoindici"]["caldo_notturno"]["indicatori"]["tropical_nights"]["stato"] == "escluso: sempre nullo nell'area"
    assert d["sottoindici"]["caldo_notturno"]["indicatori"]["tropical_nights"]["sempre_nullo"] is True and d["sottoindici"]["caldo_notturno"]["indicatori"]["TN90p"]["sempre_nullo"] is False
    # manifesto (edh_metadata): gli indicatori sempre nulli restano elencati con peso inserito, peso usato 0 e stato
    import edh_metadata as MD
    pe = MD.weights_dict(g)["pericolo"]
    for k in ("tropical_nights", "EHF_giorni"):
        assert pe[k]["peso_usato"] == 0.0 and pe[k]["peso_inserito"] > 0 and pe[k]["stato"] == "escluso: sempre nullo nell'area" and len(pe[k]["intervallo"]) == 2
    assert "stato" not in pe["TN90p"] and pe["TN90p"]["peso_usato"] > 0
    assert sum(v["peso_usato"] for v in pe.values()) == pytest.approx(1.0, abs=1e-3)


def test_indicatore_nullo_solo_in_un_periodo_o_costante_non_nullo_non_e_escluso():
    r, n = _res_zero({"tropical_nights"}, futuro=False)          # 0 solo nello storico: nel futuro c'e il pericolo
    g, _ = _calcola(r, n)
    assert "tropical_nights" in g.attrs["sottoindici"]["caldo_notturno"]["usati"]
    r, n = _res_zero({"tropical_nights"}, storico=False)         # 0 solo nel futuro
    g, _ = _calcola(r, n)
    assert "tropical_nights" in g.attrs["sottoindici"]["caldo_notturno"]["usati"]
    # costante ma diverso da zero tra le zone: non escluso (la scala e assoluta)
    r, n = sint_res()
    for ds in (r["ind_h"], r["ind_f"]):
        ds["tropical_nights"] = ds["tropical_nights"] * 0 + 25.0
    g, _ = _calcola(r, n)
    assert "tropical_nights" in g.attrs["sottoindici"]["caldo_notturno"]["usati"]
    # una sola zona con valori non nulli: ogni indicatore e costante tra le zone ma nessuno e escluso
    r, n = sint_res()
    g, _ = _calcola(r, n, z=sint_zone(1))
    assert all(not m == "sempre nullo nell'area" for s in g.attrs["sottoindici"].values() for m in s["esclusi"].values())


def test_sottoindice_interamente_nullo_h_n_d_e_gli_altri_sotto_indici_restano():
    notturni = {"tropical_nights", "heatwave_days", "EHF_giorni", "lancet_giorni", "TN90p"}
    r, n = _res_zero(notturni)
    g, w = _calcola(r, n)
    inf = g.attrs["sottoindici"]["caldo_notturno"]
    assert inf["usati"] == {} and set(inf["esclusi"].values()) == {"sempre nullo nell'area"}
    assert g["SI_caldo_notturno_futuro"].isna().all()                      # n.d., non zero
    assert g.attrs["pesi_H_caldo_usati"].get("caldo_notturno", 0) == 0 and g["H_futuro"].notna().all()
    assert any("tutti gli indicatori disponibili sono sempre nulli" in a and "n.d., non zero" in a for a in g.attrs["avvisi"])
    # H = solo caldo diurno (pesi rinormalizzati)
    assert g["H_futuro"].to_numpy() == pytest.approx(g["SI_caldo_diurno_futuro"].to_numpy())


def test_tutto_il_caldo_nullo_errore_chiaro():
    r, n = _res_zero(set(CLIMA) | set(NUOVI))
    with pytest.raises(ValueError, match="sempre nullo nell'area"):
        _calcola(r, n)


# ---------------------------------------------------------------------------------------------------- SPEI a 12 mesi e pericolo «incendi» (13/12/2026)
def test_incendi_sottoindice_e_default_dichiarati():
    assert "incendi" in M.SOTTOINDICI and M.SOTTOINDICI["incendi"][1] == "pericolo" and "incendi" in M.PERICOLI_A_PARTE and "incendi" not in M.CALDO
    c = M.config_predefinita()
    assert {k: (v["peso"], v["lo"], v["hi"]) for k, v in c["indicatori"]["incendi"].items()} == {"FWI_giorni_alto": (0.60, 0, 90), "FWI_max": (0.40, 11.2, 70)}
    sic = {k: (v["peso"], v["lo"], v["hi"]) for k, v in c["indicatori"]["siccita"].items()}
    assert sic["SPEI12_mesi_secchi"] == (0.12, 2, 8) and sic["SPEI12_min"] == (0.08, -1, -2)
    assert sum(v[0] for v in sic.values()) == pytest.approx(1.0) and sum(v["peso"] for v in c["indicatori"]["incendi"].values()) == pytest.approx(1.0)
    assert M.PESI_H_CALDO == {"caldo_diurno": 0.60, "caldo_notturno": 0.40}      # l'incendio non entra nel rischio complessivo


def test_incendi_valori_a_mano(rischio):
    # cella 0: FWI_giorni_alto 30 (storico), FWI_max 35; futuro x 1,3
    s0 = 0.6 * (30 / 90) + 0.4 * ((35 - 11.2) / (70 - 11.2))
    f0 = 0.6 * (39 / 90) + 0.4 * ((45.5 - 11.2) / (70 - 11.2))
    assert rischio["SI_incendi_storico"].iloc[0] == pytest.approx(s0) and rischio["SI_incendi_futuro"].iloc[0] == pytest.approx(f0)
    assert rischio["R_incendi_futuro"].notna().all()                    # R_incendi = H_incendi x E x V, a parte
    assert not rischio["SI_incendi_futuro"].isna().any() and (rischio["SI_incendi_futuro"] > rischio["SI_incendi_storico"]).all()


def test_il_rischio_complessivo_non_cambia_con_gli_incendi(dati, rischio):
    r, n, z = dati
    n2 = {"ind_h": n["ind_h"].drop_vars(["FWI_max", "FWI_giorni_alto"]), "ind_f": n["ind_f"].drop_vars(["FWI_max", "FWI_giorni_alto"])}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        g = M.calcola_rischio_multi(z, r, n2)
    assert g["R_futuro"].tolist() == pytest.approx(rischio["R_futuro"].tolist()) and g["H_futuro"].tolist() == pytest.approx(rischio["H_futuro"].tolist())
    assert g["SI_incendi_futuro"].isna().all() and rischio["SI_incendi_futuro"].notna().all()     # senza FWI: n.d., mai zero
    assert "incendi" in g.attrs["sottoindici"] and not g.attrs["sottoindici"]["incendi"]["usati"]


def test_siccita_senza_spei_e_identica_a_prima(dati, rischio):
    r, n, z = dati
    n2 = {"ind_h": n["ind_h"].drop_vars(["SPEI12_mesi_secchi", "SPEI12_min"]), "ind_f": n["ind_f"].drop_vars(["SPEI12_mesi_secchi", "SPEI12_min"])}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        g = M.calcola_rischio_multi(z, r, n2)
    pesi_prima = {"cdd_dry": 0.40, "prcptot_etccdi": 0.20, "aridity_index": 0.25, "cwb": 0.15}
    assert {k: round(v, 6) for k, v in g.attrs["sottoindici"]["siccita"]["usati"].items()} == pesi_prima            # rinormalizzazione: stessi pesi di prima
    assert set(g.attrs["sottoindici"]["siccita"]["esclusi"]) == {"SPEI12_mesi_secchi", "SPEI12_min"}
    u = rischio.attrs["sottoindici"]["siccita"]["usati"]
    assert set(u) == set(pesi_prima) | {"SPEI12_mesi_secchi", "SPEI12_min"} and u["SPEI12_mesi_secchi"] == pytest.approx(0.12) and u["SPEI12_min"] == pytest.approx(0.08)
    assert g["SI_siccita_futuro"].tolist() != rischio["SI_siccita_futuro"].tolist()


def test_spei12_valori_a_mano():
    ind = {k: dict(peso=v[0], lo=v[1], hi=v[2]) for k, v in {"SPEI12_mesi_secchi": (0.12, 2, 8), "SPEI12_min": (0.08, -1, -2)}.items()}
    tab = pd.DataFrame({"SPEI12_mesi_secchi": [2.0, 5.0, 11.0], "SPEI12_min": [-1.0, -1.5, -2.0]}, index=["A", "B", "C"])
    s, Z, usati, esclusi = M.punteggio_sottoindice(tab, ind)
    assert Z["SPEI12_mesi_secchi"].iloc[:2].tolist() == pytest.approx([0.0, 0.5]) and Z["SPEI12_min"].tolist()[:3] == pytest.approx([0.0, 0.5, 1.0])   # basso = peggio
    assert Z["SPEI12_mesi_secchi"].iloc[2] >= 1.0      # oltre il range: saturato (oltre 1 solo dentro valuta(), scala del pericolo)
    assert usati == {"SPEI12_mesi_secchi": pytest.approx(0.6), "SPEI12_min": pytest.approx(0.4)} and not esclusi


def test_spei_con_base_sotto_10_anni_escluso_con_avviso(dati):
    r, n, z = dati
    vuoto = lambda d: d.assign(SPEI12_mesi_secchi=d["SPEI12_mesi_secchi"] * np.nan, SPEI12_min=d["SPEI12_min"] * np.nan)
    ih, i_f = vuoto(n["ind_h"]), vuoto(n["ind_f"])
    ih.attrs.update(siccita_rif_anni=8, siccita_avviso="periodo di riferimento di 8 anni: sotto il minimo di 10 anni, SPEI non stimato")
    nn = {"ind_h": ih, "ind_f": i_f}
    with warnings.catch_warnings(record=True) as wl:
        warnings.simplefilter("always")
        g = M.calcola_rischio_multi(z, r, nn)
    testo = " ".join(str(w.message) for w in wl)
    assert "SPEI a 12 mesi" in testo and "8 anni" in testo and "minimo 10" in testo
    es = g.attrs["sottoindici"]["siccita"]["esclusi"]
    assert es["SPEI12_mesi_secchi"] == es["SPEI12_min"] == "senza valori nelle zone"
    assert g["SI_siccita_futuro"].notna().all()                       # la siccita resta calcolata sugli altri indicatori
    assert not {"SPEI12_mesi_secchi", "SPEI12_min"} & set(g.attrs["sottoindici"]["siccita"]["usati"])


def test_spei_e_fwi_sempre_nulli_esclusi_automaticamente(dati):
    r, n, z = dati
    nulli = lambda d: d.assign(SPEI12_mesi_secchi=d["SPEI12_mesi_secchi"] * 0, FWI_giorni_alto=d["FWI_giorni_alto"] * 0)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        g = M.calcola_rischio_multi(z, r, {"ind_h": nulli(n["ind_h"]), "ind_f": nulli(n["ind_f"])})
    assert g.attrs["sottoindici"]["siccita"]["esclusi"]["SPEI12_mesi_secchi"] == M.MOTIVO_NULLO
    assert g.attrs["sottoindici"]["incendi"]["esclusi"]["FWI_giorni_alto"] == M.MOTIVO_NULLO
    assert set(g.attrs["sottoindici"]["incendi"]["usati"]) == {"FWI_max"} and g["SI_incendi_futuro"].notna().all()


def test_avvisi_del_contesto_arrivano_in_valuta(dati):
    r, n, z = dati
    C = M.prepara_contesto(z, r, n)
    assert C["avvisi_contesto"] == []
    C2 = dict(C, avvisi_contesto=["nota di prova"])
    assert "nota di prova" in M.valuta(C2)["avvisi"]


def test_pesi_ottimizzazione_comprende_incendi(dati, rischio):
    import edh_pesi_ottimizzazione as PO
    g = PO._gruppi(M.config_predefinita())
    assert [p[2] for p in g["indicatori incendi"]] == ["FWI_giorni_alto", "FWI_max"]
    u = PO.pesi_uguali(M.config_predefinita())
    assert {k: v["peso"] for k, v in u["indicatori"]["incendi"].items()} == {"FWI_giorni_alto": 0.5, "FWI_max": 0.5}
