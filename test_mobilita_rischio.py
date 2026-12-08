"""Test del sotto-indice diagnostico opt-in «accessibilita e mobilita» (edh_rischio_sottoindici): valori a mano su zone sintetiche di test_rischio_sottoindici."""
import copy
import json
import warnings

import numpy as np
import pandas as pd
import pytest

import edh_pesi_ottimizzazione as PO
import edh_report_sottoindici as RS
import edh_rischio_sottoindici as M
from test_rischio_sottoindici import sint_res, sint_zone

MOB = {"mob_tpl_cop500_pct": [100, 50, 0, 100, 50, 0], "mob_tpl_cop300_pct": [100, 50, 0, 100, 50, 0], "mob_tpl_fermate_km2": [20, 10, 0, 20, 10, 0],
       "mob_ricarica_n_km2": [5, 2.5, 0, 5, 2.5, 0], "mob_taxi_n_km2": [1, 0.5, 0, 1, 0.5, 0],
       "mob_strade_km_km2": [5, 15, 25, 5, 15, 25], "mob_sosta_stalli_noti_km2": [0, 2500, 5000, 0, 2500, 5000]}
IMPERM = [40, 49, 58, 67, 76, 85]    # linspace(40, 85, 6) di sint_zone


@pytest.fixture(scope="module")
def basi():
    r, n = sint_res()
    z = sint_zone()
    zm = z.assign(**MOB)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return {"con": M.prepara_contesto(zm, r, n), "senza": M.prepara_contesto(z, r, n)}


def valuta(ctx, **kw):
    cfg = M.applica_override(M.config_predefinita(), **kw)
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        v = M.valuta(ctx, cfg)
    v["_avvisi"] = list(v["avvisi"])
    return v


def test_predefinito_spento_e_nessun_effetto(basi):
    cfg = M.config_predefinita()
    assert cfg["mobilita"]["attiva"] is False and cfg["mobilita"]["peso_in_E"] == 0 and cfg["mobilita"]["peso_in_V"] == 0
    assert M.da_namespace({}) == cfg
    base = valuta(basi["senza"])
    v = valuta(basi["con"])                       # colonne di mobilita presenti ma sotto-indice spento
    assert "SI_mobilita" not in v["tab"].columns and v["mobilita"] is None
    pd.testing.assert_frame_equal(base["tab"], v["tab"])


def test_diagnostico_con_valori_a_mano_e_rischio_invariato(basi):
    base = valuta(basi["con"])
    v = valuta(basi["con"], mobilita_attiva=True)
    t = v["tab"]
    esp = [0.4 * 0 + 0.25 * 0 + 0.35 * IMPERM[0] / 100, 0.4 * 0.5 + 0.25 * 0.5 + 0.35 * IMPERM[1] / 100, 0.4 * 1 + 0.25 * 1 + 0.35 * IMPERM[2] / 100]
    assert t["SI_mobilita_esposizione"].iloc[:3].tolist() == pytest.approx(esp)
    assert t["SI_mobilita_capacita"].iloc[:3].tolist() == pytest.approx([0.0, 0.5, 1.0])     # range invertito: piu copertura = punteggio piu basso
    assert t["SI_mobilita"].iloc[:3].tolist() == pytest.approx([(esp[0] + 0) / 2, (esp[1] + 0.5) / 2, (esp[2] + 1.0) / 2])
    for c in ("E", "V", "R_futuro", "R_storico", "H_futuro"):                                 # nessun peso in E/V: il rischio non cambia
        pd.testing.assert_series_equal(t[c], base["tab"][c])
    assert v["mobilita"]["usati"]["capacita"]["mob_tpl_cop500_pct"] == pytest.approx(0.30 / 0.95)
    assert "mob_tpl_partenze_ora" in v["mobilita"]["esclusi"]["capacita"]                      # peso 0 e nessun GTFS


def test_opt_in_in_E_e_V(basi):
    base = valuta(basi["con"])["tab"]
    v = valuta(basi["con"], mobilita_attiva=True, peso_mob_E=0.5, peso_mob_V=1.0)
    t = v["tab"]
    assert t["E"].tolist() == pytest.approx(((base["E"] + 0.5 * t["SI_mobilita_esposizione"]) / 1.5).tolist())
    assert t["V"].tolist() == pytest.approx(((base["V"] + 1.0 * t["SI_mobilita_capacita"]) / 2.0).tolist())
    assert (t["R_futuro"] != base["R_futuro"]).any()
    assert any("doppio conteggio" in a for a in v["_avvisi"])
    assert "SI_mobilita_esposizione" in v["ev_spec"] and "SI_mobilita_esposizione" not in M.config_predefinita()["ev"]
    solo_v = valuta(basi["con"], mobilita_attiva=True, peso_mob_V=1.0)["tab"]
    pd.testing.assert_series_equal(solo_v["E"], base["E"])


def test_senza_dati_di_mobilita_nan_e_nessun_effetto(basi):
    base = valuta(basi["senza"])["tab"]
    v = valuta(basi["senza"], mobilita_attiva=True, peso_mob_E=1.0, peso_mob_V=1.0)
    t = v["tab"]
    assert t["SI_mobilita_capacita"].isna().all() and t["SI_mobilita_esposizione"].isna().all()    # la sola impermeabilizzazione non basta
    assert t["SI_mobilita"].isna().all()
    pd.testing.assert_series_equal(t["E"], base["E"])
    pd.testing.assert_series_equal(t["V"], base["V"])
    assert any("nessun indicatore disponibile" in a for a in v["_avvisi"]) and any("da solo non basta" in str(v["mobilita"]["esclusi"]) for _ in [0])


def test_mancanti_non_sono_zero(basi):
    ctx = copy.deepcopy(basi["con"])
    ctx["attrs"].loc["Z1", "mob_tpl_cop500_pct"] = np.nan
    t = valuta(ctx, mobilita_attiva=True)["tab"]
    # Z1 senza cop500: la capacita usa gli altri indicatori (tutti a 0): ancora 0, ma il peso del mancante non conta come 0
    assert t["SI_mobilita_capacita"].iloc[0] == pytest.approx(0.0)
    ctx["attrs"].loc["Z2", ["mob_tpl_cop500_pct", "mob_tpl_cop300_pct", "mob_tpl_fermate_km2", "mob_ricarica_n_km2", "mob_taxi_n_km2"]] = np.nan
    t = valuta(ctx, mobilita_attiva=True)["tab"]
    assert np.isnan(t["SI_mobilita_capacita"].iloc[1]) and t["SI_mobilita_esposizione"].iloc[1] > 0
    assert t["SI_mobilita"].iloc[1] == pytest.approx(t["SI_mobilita_esposizione"].iloc[1])      # un solo gruppo disponibile: nessun zero inventato


def test_override_e_validazione():
    c = M.applica_override(M.config_predefinita(), mobilita_attiva=True, pesi_mobilita={"mob_ricarica_n_km2": 0.5}, range_mobilita={"mob_taxi_n_km2": (2, 0)}, peso_mob_E=0.2)
    assert c["mobilita"]["attiva"] and c["mobilita"]["indicatori"]["mob_ricarica_n_km2"]["peso"] == 0.5 and c["mobilita"]["indicatori"]["mob_taxi_n_km2"]["lo"] == 2 and c["mobilita"]["peso_in_E"] == 0.2
    for kw in ({"pesi_mobilita": {"mob_inesistente": 1}}, {"range_mobilita": {"mob_taxi_n_km2": (1, 1)}}, {"pesi_mobilita": {"mob_taxi_n_km2": -1}}, {"peso_mob_E": -0.1}):
        with pytest.raises(ValueError):
            M.applica_override(M.config_predefinita(), **kw)
    ns = {"MOBILITA_NEL_RISCHIO": True, "PESI_MOBILITA": {"mob_taxi_n_km2": 0.2}, "MOBILITA_PESO_E": 0.3, "MOBILITA_PESO_V": 0.4}
    c2 = M.da_namespace(ns)
    assert c2["mobilita"]["attiva"] and c2["mobilita"]["peso_in_V"] == 0.4 and c2["mobilita"]["indicatori"]["mob_taxi_n_km2"]["peso"] == 0.2


def test_tabella_pesi_report_e_ottimizzazione(basi):
    r, n = sint_res()
    zm = sint_zone().assign(**MOB)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        spento = M.calcola_rischio_multi(zm, r, n, ctx=basi["con"])
        cfg = M.applica_override(M.config_predefinita(), mobilita_attiva=True, peso_mob_V=0.5)
        acceso = M.calcola_rischio_multi(zm, r, n, config=cfg, ctx=basi["con"])
    assert not any(str(x).startswith("mobilita") for x in M.tabella_pesi(spento)["Gruppo"]) and "mobilita" not in spento.attrs
    tp = M.tabella_pesi(acceso)
    m = tp[tp["Gruppo"].str.startswith("mobilita_")]
    assert set(m["Gruppo"]) == {"mobilita_esposizione", "mobilita_capacita"} and (m["Stato"] == "usato").sum() == 8 and "mob_tpl_partenze_ora" in set(m["Voce"])
    assert acceso.attrs["mobilita"]["entra_in_V"] and not acceso.attrs["mobilita"]["entra_in_E"]
    assert "SI mobilita (diagnostico)" in M.tabella_riepilogo(acceso).columns and "SI mobilita (diagnostico)" not in M.tabella_riepilogo(spento).columns
    d = RS.pesi_dict(acceso)
    assert json.loads(json.dumps(d))["mobilita"]["entra_in_V"] is True and "mobilita" not in RS.pesi_dict(spento)
    # ottimizzazione: gruppi solo se attivo; pesi uguali e entropia
    assert not any("mobilita" in g for g in PO._gruppi(M.config_predefinita()))
    ctx = basi["con"]
    uguali, _ = PO.ottimizza(ctx, cfg, "uguali")
    esp = [v["peso"] for v in uguali["mobilita"]["indicatori"].values() if v["gruppo"] == "esposizione"]
    assert esp == pytest.approx([1 / 3] * 3)
    ent, rap = PO.ottimizza(ctx, cfg, "entropia")
    assert any(g.startswith("indicatori mobilita") for g in rap["confronto"]["Gruppo"])
    assert M.valida_config(ent)["mobilita"]["attiva"]
    mc = PO.monte_carlo(ctx, cfg, n=5, seed=1, limite=0.3)
    assert mc["sens"].shape[0] == 6
