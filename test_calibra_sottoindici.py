# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Test di edh_calibra_sottoindici (calibrazione dei range del modello multi) su dati sintetici con valori calcolati a mano. Nessuna rete, nessun dato EDH reale."""
import json
import warnings

import numpy as np
import pandas as pd
import pytest
import xarray as xr
from docx import Document

import edh_calibra_sottoindici as CS
import edh_metadata as MD
import edh_pipeline as P
import edh_report_sottoindici as RS
import edh_rischio_sottoindici as M
from test_rischio_sottoindici import sint_res, sint_zone

ANNI_H, ANNI_F = [2000, 2001, 2002], [2030, 2031, 2032]


def _ds(anni, valori, nlat, nlon):
    d = {k: (("year", "latitude", "longitude"), np.broadcast_to(np.asarray(v, float), (len(anni), nlat, nlon)).copy()) for k, v in valori.items()}
    return xr.Dataset(d, coords={"year": anni, "latitude": np.linspace(41.0, 42.0, nlat), "longitude": np.linspace(12.0, 13.0, nlon)})


def campione(vh, vf, nlat=6, nlon=6, mare=True, orog=None):
    """Campione sintetico: vh/vf = {indicatore: costante o matrice (nlat, nlon)}. Con mare=True la riga 0 e mare (maschera falsa) con valori enormi (1e6)."""
    def _p(v):
        a = np.broadcast_to(np.asarray(v, float), (nlat, nlon)).copy()
        if mare:
            a[0, :] = 1e6
        return a
    mask = np.ones((nlat, nlon), bool)
    if mare:
        mask[0, :] = False
    c = {"ind_h": _ds(ANNI_H, {k: _p(v) for k, v in vh.items()}, nlat, nlon), "ind_f": _ds(ANNI_F, {k: _p(v) for k, v in vf.items()}, nlat, nlon),
         "mask": xr.DataArray(mask, dims=("latitude", "longitude"), coords={"latitude": np.linspace(41.0, 42.0, nlat), "longitude": np.linspace(12.0, 13.0, nlon)}),
         "windows": ((2000, 2002), (2030, 2032))}
    if orog is not None:
        c["orog"] = xr.DataArray(np.asarray(orog, float), dims=("latitude", "longitude"), coords={"latitude": c["mask"].latitude, "longitude": c["mask"].longitude})
    return c


def riga(cal, k):
    return cal["tabella"].set_index("indicatore").loc[k]


# ---------------------------------------------------------------------------------------------------- decisioni
def test_spec_copre_tutti_gli_indicatori_del_modello():
    assert CS.spec_completa() == []
    t = CS.tabella_decisioni()
    assert set(t["indicatore"]) == set(M.indicatori_noti())
    assert (t["motivo"].str.len() > 20).all()


def test_classificazione_decisa():
    e = {k: v["esito"] for k, v in CS.SPEC.items()}
    for k in ("h_utci_ge32", "h_utci_ge38", "h_wbgt_ge28", "h_wbgt_ge31", "h_heat_index_ge32", "tropical_nights", "heatwave_days", "rx1day", "rx5day", "heavy_rain_days", "cdd_dry"):
        assert e[k] == "calibrabile", k
    for k in ("EHF_giorni", "lancet_giorni", "wind_max", "h_tmr_sun_ge55", "h_tmr_sun_ge60"):
        assert e[k] == "parziale", k
    for k in ("TN90p", "R95pTOT", "aridity_index", "cwb", "prcptot_etccdi", "heat_index_max", "wbgt_shade_max", "CDD", "HDD", "CDD_eurostat", "HDD_eurostat"):
        assert e[k] == "no", k
    # nessun indicatore a percentile con base propria e calibrabile; nessun range invertito e calibrato
    assert all(v["esito"] == "no" for k, v in CS.SPEC.items() if k in ("TN90p", "R95pTOT"))
    assert all(v["fonte"].startswith("https://") for v in CS.SPEC.values() if v["fonte"])


# ---------------------------------------------------------------------------------------------------- valori a mano
def test_grandezza_continua_quantili_a_mano():
    """rx1day: 10 nello storico, 30 nel futuro, 30 celle terrestri x 3 anni x 2 periodi = 180 righe, meta e meta: q05 = 10, q95 = 30."""
    cal = CS.calibra_sottoindici(campione({"rx1day": 10}, {"rx1day": 30}))
    assert cal["range"]["rx1day"] == (10.0, 30.0)
    r = riga(cal, "rx1day")
    assert (r.q_lo, r.q_hi, r.n_righe, r.n_celle) == (10.0, 30.0, 180, 30)
    assert r.applicato and r.ripiego == ""
    assert (r.lo_preimpostato, r.hi_preimpostato) == (20, 150)
    assert (r.sat_storico_hi, r.sat_futuro_hi) == (0.0, 1.0)            # il futuro vale il limite alto (quantile 95 = 30): saturo
    assert (r.sat_storico_lo, r.sat_futuro_lo) == (1.0, 0.0)            # lo storico vale il limite basso (10 <= lo): punteggio 0
    assert r.sat_futuro_hi_preimpostato == 0.0 and r.sat_storico_hi_preimpostato == 0.0     # con 150 come limite alto nessuna saturazione: 30 < 150


def test_conteggi_ancorati_a_zero():
    cal = CS.calibra_sottoindici(campione({"tropical_nights": 10, "heavy_rain_days": 1}, {"tropical_nights": 30, "heavy_rain_days": 3}))
    assert cal["range"]["tropical_nights"] == (0.0, 30.0)
    assert cal["range"]["heavy_rain_days"] == (0.0, 3.0)
    r = riga(cal, "tropical_nights")
    assert r.q_lo == 10.0                                                # il quantile basso e calcolato ma non usato come limite
    assert cal["parametri"]["ancoraggio_zero_conteggi"] is True


def _lsm(nlat=6, nlon=6, mare_riga0=True):
    a = np.ones((nlat, nlon))
    if mare_riga0:
        a[0, :] = 0.0
    return xr.DataArray(a, dims=("latitude", "longitude"), coords={"latitude": np.linspace(41.0, 42.0, nlat), "longitude": np.linspace(12.0, 13.0, nlon)})


def test_mare_escluso_con_la_sola_frazione_terra_lsm():
    """Senza la maschera di run_climate ma con lsm, le celle con lsm <= 0,5 sono mare e non entrano nei quantili (nessun avviso di mare incluso)."""
    c = campione({"rx1day": 10}, {"rx1day": 30}, mare=True)
    c["mask"] = None
    c["lsm"] = _lsm()
    cal = CS.calibra_sottoindici(c)
    assert cal["range"]["rx1day"][1] == 30.0
    assert cal["campione"]["n_celle"] == 30 and cal["campione"]["maschera_terra"] == "lsm"
    assert not any("senza maschera" in a for a in cal["avvisi"])


def test_mare_escluso_se_la_maschera_lo_include_ma_lsm_no():
    """Maschera tutta vera (land_only senza lsm al momento dell'estrazione) + lsm del campione: l'intersezione esclude il mare."""
    c = campione({"rx1day": 10}, {"rx1day": 30}, mare=True)
    c["mask"] = xr.ones_like(c["mask"], dtype=bool)
    c["lsm"] = _lsm()
    cal = CS.calibra_sottoindici(c)
    assert cal["range"]["rx1day"][1] == 30.0 and cal["campione"]["n_celle"] == 30 and cal["campione"]["maschera_terra"] == "mask+lsm"


def test_maschera_terra_dichiara_l_origine_e_l_assenza():
    c = campione({"rx1day": 10}, {"rx1day": 30}, mare=True)
    assert CS.maschera_terra(c)[1] == "mask"
    c["mask"] = None
    m, origine = CS.maschera_terra(c)
    assert m is None and origine == "assente"


def test_cella_mare_esclusa_dalla_maschera():
    cal = CS.calibra_sottoindici(campione({"rx1day": 10}, {"rx1day": 30}, mare=True))
    assert cal["campione"]["n_celle"] == 30 and cal["campione"]["celle_escluse_mare_o_fuori_area"] == 6
    assert cal["range"]["rx1day"][1] == 30.0                              # i 1e6 del mare non entrano
    c = campione({"rx1day": 10}, {"rx1day": 30}, mare=True)
    c["mask"] = None
    senza = CS.calibra_sottoindici(c)
    assert senza["range"]["rx1day"][1] == 1e6 and any("senza maschera" in a for a in senza["avvisi"])   # mare compreso: l'avviso lo dichiara


def test_storico_e_futuro_insieme_dichiarato():
    cal = CS.calibra_sottoindici(campione({"rx1day": 10}, {"rx1day": 30}))
    assert cal["campione"]["mescola_storico_futuro"] is True
    assert "storico e futuro INSIEME" in cal["dichiarazione"]
    assert (cal["campione"]["anni_storico"], cal["campione"]["anni_futuro"]) == (3, 3)
    solo_storico = np.quantile(np.r_[np.full(90, 10.0)], 0.95)
    assert cal["range"]["rx1day"][1] != solo_storico                       # il futuro conta davvero


def test_sole_e_ombra_nel_pool():
    """h_utci_ge32 = miscela di sole (100 storico, 200 futuro) e ombra (20, 40): il pool ha il 25% di 20, 40, 100, 200 -> q95 = 200 (limite basso 0)."""
    vh = {"h_utci_sun_ge32": 100, "h_utci_shade_tmr_ge32": 20}
    vf = {"h_utci_sun_ge32": 200, "h_utci_shade_tmr_ge32": 40}
    cal = CS.calibra_sottoindici(campione(vh, vf))
    r = riga(cal, "h_utci_ge32")
    assert cal["range"]["h_utci_ge32"] == (0.0, 200.0)
    assert r.colonne == "h_utci_sun_ge32+h_utci_shade_tmr_ge32" and r.n_righe == 4 * 90
    # una sola delle due versioni: usata con avviso
    solo = CS.calibra_sottoindici(campione({"h_utci_sun_ge32": 100}, {"h_utci_sun_ge32": 200}))
    assert solo["range"]["h_utci_ge32"] == (0.0, 200.0)
    assert any("h_utci_ge32" in a and "manca" in a for a in solo["avvisi"])


def test_indici_nuovi_ehf_parziale():
    n = {"ind_h": _ds(ANNI_H, {"EHF_giorni": np.full((6, 6), 5.0)}, 6, 6), "ind_f": _ds(ANNI_F, {"EHF_giorni": np.full((6, 6), 15.0)}, 6, 6)}
    cal = CS.calibra_sottoindici(campione({"rx1day": 10}, {"rx1day": 30}), indici_nuovi=n)
    assert cal["range"]["EHF_giorni"] == (0.0, 15.0)
    assert riga(cal, "EHF_giorni").esito == "parziale"
    assert any("EHF_giorni: calibrazione parziale" in a for a in cal["avvisi"])
    # senza indici_nuovi l'indicatore non c'e: resta preimpostato con motivo
    senza = CS.calibra_sottoindici(campione({"rx1day": 10}, {"rx1day": 30}))
    assert not riga(senza, "EHF_giorni").applicato and "assente" in riga(senza, "EHF_giorni").ripiego
    # parziali esclusi su richiesta
    no = CS.calibra_sottoindici(campione({"rx1day": 10}, {"rx1day": 30}), indici_nuovi=n, includi_parziali=False)
    assert "EHF_giorni" not in no["range"] and "non incluso" in riga(no, "EHF_giorni").ripiego and "rx1day" in no["range"]


def test_vento_limite_alto_non_sotto_la_soglia_fisica():
    cal = CS.calibra_sottoindici(campione({"wind_max": 8}, {"wind_max": 12}))
    assert cal["range"]["wind_max"] == (8.0, 17.2)                          # quantili 8 e 12; il limite alto sale alla burrasca (forza 8 Beaufort)
    assert any("17.2" in a and "wind_max" in a for a in cal["avvisi"])
    forte = CS.calibra_sottoindici(campione({"wind_max": 15}, {"wind_max": 25}))
    assert forte["range"]["wind_max"] == (15.0, 25.0)                       # sopra la soglia fisica vale il quantile


def test_non_calibrabili_restano_preimpostati_anche_se_presenti():
    vh = {k: 0.3 for k in ("TN90p", "aridity_index", "cwb", "R95pTOT", "heat_index_max", "prcptot_etccdi", "CDD")}
    vf = {k: 0.9 for k in vh}
    cal = CS.calibra_sottoindici(campione({**vh, "rx1day": 10}, {**vf, "rx1day": 30}))
    for k in vh:
        r = riga(cal, k)
        assert r.esito == "no" and not r.applicato and k not in cal["range"] and r.ripiego.startswith("non calibrabile")
        assert pd.isna(r.lo_calibrato)


# ---------------------------------------------------------------------------------------------------- casi degeneri
def test_range_degenere_ripiego_con_avviso():
    cal = CS.calibra_sottoindici(campione({"h_utci_sun_ge38": 0, "h_utci_shade_tmr_ge38": 0, "rx1day": 10}, {"h_utci_sun_ge38": 0, "h_utci_shade_tmr_ge38": 0, "rx1day": 30}))
    r = riga(cal, "h_utci_ge38")
    assert not r.applicato and "degenere" in r.ripiego and "h_utci_ge38" not in cal["range"]
    assert (r.lo_preimpostato, r.hi_preimpostato) == (0, 300)
    assert any("h_utci_ge38" in a and "degenere" in a for a in cal["avvisi"])
    # quantili uguali per una grandezza continua
    costante = CS.calibra_sottoindici(campione({"rx1day": 50}, {"rx1day": 50}))
    assert "rx1day" not in costante["range"] and "degenere" in riga(costante, "rx1day").ripiego


def test_range_troppo_stretto_ripiego():
    cal = CS.calibra_sottoindici(campione({"rx5day": 100}, {"rx5day": 101}))
    r = riga(cal, "rx5day")
    assert not r.applicato and "troppo stretto" in r.ripiego                 # 1 mm contro 210 mm preimpostati
    largo = CS.calibra_sottoindici(campione({"rx5day": 100}, {"rx5day": 101}), ampiezza_min_frac=0.001)
    assert largo["range"]["rx5day"] == (100.0, 101.0)


def test_zero_inflato_quantile_alto_zero_e_ripiego():
    m = np.zeros((6, 6)); m[1, 1] = 40                                         # una sola cella su 30 ha valori: sotto il 5%
    cal = CS.calibra_sottoindici(campione({"heatwave_days": m}, {"heatwave_days": m}))
    assert "heatwave_days" not in cal["range"] and "degenere" in riga(cal, "heatwave_days").ripiego


def test_campione_piccolo():
    cal = CS.calibra_sottoindici(campione({"rx1day": 10}, {"rx1day": 30}, nlat=3, nlon=2, mare=False))
    assert cal["range"] == {} and any("sole 6 celle" in a for a in cal["avvisi"])
    assert "troppo piccolo" in riga(cal, "rx1day").ripiego
    ok = CS.calibra_sottoindici(campione({"rx1day": 10}, {"rx1day": 30}, nlat=3, nlon=2, mare=False), min_celle=6)
    assert "rx1day" in ok["range"]
    pochi = CS.calibra_sottoindici(campione({"rx1day": 10}, {"rx1day": 30}), min_righe=1000)
    assert "rx1day" not in pochi["range"] and "solo 180 valori" in riga(pochi, "rx1day").ripiego


def test_input_non_validi():
    with pytest.raises(ValueError, match="lo_q"):
        CS.calibra_sottoindici(campione({"rx1day": 10}, {"rx1day": 30}), quantili=(0.9, 0.1))
    c = campione({"rx1day": 10}, {"rx1day": 30})
    punti = {"ind_h": c["ind_h"].isel(latitude=0, longitude=0), "ind_f": c["ind_f"].isel(latitude=0, longitude=0), "windows": c["windows"]}
    with pytest.raises(ValueError, match="AREA"):
        CS.calibra_sottoindici(punti)


def test_saturazione_futura_segnalata():
    cal = CS.calibra_sottoindici(campione({"rx1day": 10}, {"rx1day": 30}))
    # con un range preimpostato stretto il futuro sta oltre il limite alto: la saturazione del preimpostato e dichiarata accanto a quella calibrata
    c = campione({"rx1day": 10}, {"rx1day": 200})
    r = riga(CS.calibra_sottoindici(c), "rx1day")
    assert r.sat_futuro_hi_preimpostato == 1.0 and r.sat_storico_hi_preimpostato == 0.0
    assert cal["tabella"].shape[0] == len(CS.SPEC)


# ---------------------------------------------------------------------------------------------------- eterogeneita altimetrica
def test_quota_eterogenea_e_zone_fuori_intervallo():
    quota = np.tile(np.linspace(0, 2000, 6), (6, 1))
    cal = CS.calibra_sottoindici(campione({"rx1day": 10}, {"rx1day": 30}, orog=quota))
    assert any("eterogeneita altimetrica" in a and "6.5" in a for a in cal["avvisi"])
    assert cal["campione"]["quota"]["q95_m"] > cal["campione"]["quota"]["q05_m"] + 500
    piatta = np.full((6, 6), 40.0)
    ok = CS.calibra_sottoindici(campione({"rx1day": 10}, {"rx1day": 30}, orog=piatta))
    assert not any("altimetrica" in a for a in ok["avvisi"])
    zone_res = {"orog": xr.DataArray([[900.0, 950.0]], dims=("latitude", "longitude"), coords={"latitude": [41.5], "longitude": [12.5, 12.6]}), "mask": None}
    f = CS.calibra_sottoindici(campione({"rx1day": 10}, {"rx1day": 30}, orog=piatta), zone_res=zone_res)
    assert any("fuori dall'intervallo del campione" in a for a in f["avvisi"])
    assert f["campione"]["quota_zone"] == {"min_m": 900.0, "max_m": 950.0}
    senza = CS.calibra_sottoindici(campione({"rx1day": 10}, {"rx1day": 30}))
    assert any("quota (orog) non disponibile" in a for a in senza["avvisi"])


# ---------------------------------------------------------------------------------------------------- applicazione in configurazione
def test_applica_copia_e_rispetta_range_a_mano():
    cal = CS.calibra_sottoindici(campione({"rx1day": 10, "rx5day": 20}, {"rx1day": 30, "rx5day": 60}))
    base = M.config_predefinita()
    prima = json.dumps(base, sort_keys=True)
    cfg, det = CS.applica(base, cal)
    assert json.dumps(base, sort_keys=True) == prima                          # la configurazione di partenza non cambia
    assert cfg["indicatori"]["precipitazioni"]["rx1day"]["lo"] == 10.0 and cfg["indicatori"]["precipitazioni"]["rx1day"]["hi"] == 30.0
    assert det["applicati"]["rx1day"] == (10.0, 30.0, 20.0, 150.0)
    assert cfg["indicatori"]["precipitazioni"]["heavy_rain_days"]["hi"] == 10.0   # non calibrato: invariato
    manuale = M.applica_override(base, range_indicatori={"rx1day": (25, 120)})
    cfg2, det2 = CS.applica(manuale, cal)
    assert cfg2["indicatori"]["precipitazioni"]["rx1day"]["hi"] == 120.0 and det2["utente"] == {"rx1day": (25.0, 120.0)}
    assert "rx5day" in det2["applicati"]
    ripristinata = CS.con_range_preimpostati(cfg)
    assert ripristinata["indicatori"]["precipitazioni"]["rx1day"]["hi"] == 150.0


# ---------------------------------------------------------------------------------------------------- integrazione con run_risk_multi
@pytest.fixture(scope="module")
def integ():
    r, n = sint_res()
    z = sint_zone()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        cal = CS.calibra_sottoindici(r, indici_nuovi=n, min_celle=6, ampiezza_min_frac=0.0)
        base = P.run_risk_multi(z, r, n)
        optin_no = P.run_risk_multi(z, r, n, calibrazione=cal)
        optin_si = P.run_risk_multi(z, r, n, calibrazione=cal, applica_calibrati=True, with_sensitivity=True, sens_n=20)
        sens_pre = P.run_risk_multi(z, r, n, calibrazione=cal, with_sensitivity=True, sens_n=20)
    return dict(r=r, n=n, z=z, cal=cal, base=base, no=optin_no, si=optin_si, sens_pre=sens_pre)


def test_range_a_mano_sul_campione_sintetico(integ):
    """rx1day: storico 40..65 (passo 5 per cella), futuro x 1,3; 6 celle x 5 anni: il range e il quantile 5-95 del pool (calcolato qui in modo indipendente)."""
    v = np.array([40 + 5 * i for i in range(6)], float)
    pool = np.concatenate([np.repeat(v, 5), np.repeat(v * 1.3, 5)])
    assert integ["cal"]["range"]["rx1day"] == pytest.approx((np.quantile(pool, 0.05), np.quantile(pool, 0.95)))
    assert integ["cal"]["campione"]["n_celle"] == 6 and integ["cal"]["campione"]["mescola_storico_futuro"]


def test_senza_calibrazione_output_identico(integ):
    assert integ["base"]["risk_range_calibrati"] is None and integ["base"]["risk_range_preimpostati"] is None
    assert "calibrazione" not in integ["base"]["risk"].attrs
    # con la calibrazione fornita ma non applicata il rischio e identico al preimpostato (mai in silenzio)
    pd.testing.assert_frame_equal(pd.DataFrame(integ["no"]["risk"]).drop(columns=[], errors="ignore"), pd.DataFrame(integ["base"]["risk"]))
    assert integ["no"]["risk"].attrs["config"] == integ["base"]["risk"].attrs["config"]
    assert integ["no"]["risk"].attrs["calibrazione"]["applicata"] is False


def test_opt_in_applica_i_calibrati_e_dichiara_entrambi(integ):
    si, no = integ["si"], integ["no"]
    assert si["risk"].attrs["calibrazione"]["applicata"] is True
    assert si["risk"].attrs["config"]["indicatori"]["precipitazioni"]["rx1day"]["hi"] == pytest.approx(integ["cal"]["range"]["rx1day"][1])
    assert si["risk_range_calibrati"] is si["risk"] and no["risk_range_preimpostati"] is no["risk"]
    # i due calcoli sono coerenti fra le due chiamate
    pd.testing.assert_frame_equal(pd.DataFrame(si["risk_range_preimpostati"]), pd.DataFrame(integ["base"]["risk"]))
    pd.testing.assert_frame_equal(pd.DataFrame(no["risk_range_calibrati"]), pd.DataFrame(si["risk"]))
    assert not np.allclose(si["risk"]["R_futuro"], integ["base"]["risk"]["R_futuro"])        # i range calibrati cambiano davvero il punteggio
    assert si["config_preimpostata"]["indicatori"]["precipitazioni"]["rx1day"]["hi"] == pytest.approx(integ["cal"]["range"]["rx1day"][1])


def test_sensibilita_con_range_calibrati(integ):
    for k in ("si", "sens_pre"):
        s = integ[k]["sensitivity"]
        assert s is not None and len(s) > 0
    # la sensibilita usa i range in vigore: con i calibrati applicati differisce da quella con i preimpostati
    assert not np.allclose(integ["si"]["sensitivity"].select_dtypes("number").to_numpy(float), integ["sens_pre"]["sensitivity"].select_dtypes("number").to_numpy(float), equal_nan=True)


def test_range_a_mano_nella_config_non_sostituito():
    r, n = sint_res()
    cal = CS.calibra_sottoindici(r, indici_nuovi=n, min_celle=6, ampiezza_min_frac=0.0)
    cfg = M.applica_override(M.config_predefinita(), range_indicatori={"rx1day": (25, 120)})
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        o = P.run_risk_multi(sint_zone(), r, n, config=cfg, calibrazione=cal, applica_calibrati=True)
    assert o["risk"].attrs["config"]["indicatori"]["precipitazioni"]["rx1day"]["hi"] == 120.0
    assert any("rx1day e impostato a mano" in str(x.message) for x in w)
    assert o["risk"].attrs["calibrazione"]["range_utente"] == {"rx1day": (25.0, 120.0)}


def test_pesi_json_e_manifest_dichiarano_i_due_range(integ, tmp_path):
    for k, applicata in (("si", True), ("no", False)):
        risk = integ[k]["risk"]
        d = RS.pesi_dict(risk)
        ind = d["sottoindici"]["precipitazioni"]["indicatori"]["rx1day"]
        assert ind["range_preimpostato"] == [20.0, 150.0]
        assert ind["range_calibrato"] == pytest.approx(list(integ["cal"]["range"]["rx1day"]))
        assert ind["origine_range"] == ("calibrato" if applicata else "preimpostato")
        assert ind["range"] == (ind["range_calibrato"] if applicata else [20.0, 150.0])
        assert d["calibrazione"]["applicata"] is applicata and d["calibrazione"]["campione"]["mescola_storico_futuro"]
        assert "range_calibrato" not in d["sottoindici"]["precipitazioni"]["indicatori"]["R95pTOT"] and d["sottoindici"]["precipitazioni"]["indicatori"]["R95pTOT"]["origine_range"] == "preimpostato"
        p = RS.salva_pesi(tmp_path / f"pesi_{k}.json", risk)
        assert json.loads(p.read_text(encoding="utf-8"))["calibrazione"]["indicatori"]
        assert MD.weights_dict(risk)["multi"]["calibrazione"]["applicata"] is applicata
    base = RS.pesi_dict(integ["base"]["risk"])
    assert "calibrazione" not in base and "range_preimpostato" not in base["sottoindici"]["precipitazioni"]["indicatori"]["rx1day"]


def test_tabella_pesi_colonne_extra_solo_con_calibrazione(integ):
    t0 = M.tabella_pesi(integ["base"]["risk"])
    assert list(t0.columns) == ["Livello", "Gruppo", "Voce", "Peso configurato", "Peso normalizzato usato", "Range", "Stato"]
    t = M.tabella_pesi(integ["si"]["risk"]).set_index("Voce")
    assert t.loc["rx1day", "Origine range"] == "calibrato (campione ampio)" and t.loc["rx1day", "Range preimpostato"] == "[20, 150]"
    assert t.loc["R95pTOT", "Origine range"] == "preimpostato"
    assert M.tabella_pesi(integ["no"]["risk"]).set_index("Voce").loc["rx1day", "Origine range"] == "preimpostato"


def test_csv_e_sezione_del_report(integ, tmp_path):
    files = RS.tabelle(integ["si"]["risk"], tmp_path)
    csv = tmp_path / "sottoindici_calibrazione_range.csv"
    assert csv in files and "rx1day" in pd.read_csv(csv)["indicatore"].tolist()
    assert not any(f.name == "sottoindici_calibrazione_range.csv" for f in RS.tabelle(integ["base"]["risk"], tmp_path / "b"))
    doc = Document()
    RS.add_section(doc, {}, 9, integ["si"]["risk"])
    testo = "\n".join(p.text for p in doc.paragraphs)
    assert "APPLICATI al rischio" in testo and "storico e futuro insieme" in testo
    doc2 = Document()
    RS.add_section(doc2, {}, 9, integ["no"]["risk"])
    assert "NON applicati" in "\n".join(p.text for p in doc2.paragraphs)
    doc3 = Document()
    RS.add_section(doc3, {}, 9, integ["base"]["risk"])
    assert "Range calibrati" not in "\n".join(p.text for p in doc3.paragraphs)


def test_a_dict_serializzabile(integ):
    d = CS.a_dict(integ["cal"])
    json.dumps(d, allow_nan=False)
    assert len(d["indicatori"]) == len(CS.SPEC)


def test_quota_da_raw_in_ram_e_da_raw_annuale_senza_caricare_i_dati(tmp_path):
    """La quota (orog) si legge dal Dataset in RAM e dal file statico di RawAnnuale, senza leggere i file orari (caricamenti_completi resta 0)."""
    import edh_raw as RAW
    c = campione({"rx1day": 10}, {"rx1day": 30})
    lat, lon = c["mask"].latitude.values, c["mask"].longitude.values
    quota = np.tile(np.linspace(0, 2000, 6), (6, 1))
    stat = xr.Dataset({"orog": (("latitude", "longitude"), quota)}, coords={"latitude": lat, "longitude": lon})
    c["raw_h"] = stat.expand_dims(time=[np.datetime64("2000-01-01")])
    ram = CS.calibra_sottoindici(c)
    assert any("eterogeneita altimetrica" in a for a in ram["avvisi"])
    f = tmp_path / "statiche.nc"
    stat.to_netcdf(f)
    c["raw_h"] = RAW.RawAnnuale({2000: tmp_path / "inesistente.nc"}, static=f)
    lazy = CS.calibra_sottoindici(c)
    assert lazy["campione"]["quota"] == ram["campione"]["quota"] and c["raw_h"].caricamenti_completi == 0
