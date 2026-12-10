# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Test del sotto-indice «accessibilita e mobilita» (edh_rischio_sottoindici; attivo per default nel notebook, spento per default nella libreria):
valori a mano su zone sintetiche di test_rischio_sottoindici, pesi rivisti il 09/12/2026 (docs/MOBILITA.md)."""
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
    assert cfg["mobilita"]["attiva"] is False and cfg["mobilita"]["peso_in_E"] == 0.05 and cfg["mobilita"]["peso_in_V"] == 0.10
    pesi = {k: v["peso"] for k, v in cfg["mobilita"]["indicatori"].items()}
    assert pesi == {"mob_strade_km_km2": 0.70, "mob_sosta_stalli_noti_km2": 0.30, "impermeabilizzazione_pct": 0.0, "mob_tpl_cop500_pct": 0.40, "mob_tpl_cop300_pct": 0.20,
                    "mob_tpl_fermate_km2": 0.15, "mob_ricarica_n_km2": 0.10, "mob_taxi_n_km2": 0.05, "mob_tpl_partenze_ora": 0.10}
    for g in M.MOBILITA_GRUPPI:                     # pesi del gruppo a somma 1 (senza l'impermeabilizzazione, solo contesto)
        assert sum(v["peso"] for v in cfg["mobilita"]["indicatori"].values() if v["gruppo"] == g) == pytest.approx(1.0)
    assert M.da_namespace({}) == cfg
    base = valuta(basi["senza"])
    v = valuta(basi["con"])                       # colonne di mobilita presenti ma sotto-indice spento
    assert "SI_mobilita" not in v["tab"].columns and v["mobilita"] is None
    pd.testing.assert_frame_equal(base["tab"], v["tab"])


def test_diagnostico_con_valori_a_mano_e_rischio_invariato(basi):
    base = valuta(basi["con"])
    v = valuta(basi["con"], mobilita_attiva=True, peso_mob_E=0.0, peso_mob_V=0.0)
    t = v["tab"]
    esp = [0.7 * 0 + 0.3 * 0, 0.7 * 0.5 + 0.3 * 0.5, 0.7 * 1 + 0.3 * 1]          # impermeabilizzazione con peso 0: e gia in V, nessun doppio conteggio
    assert t["SI_mobilita_esposizione"].iloc[:3].tolist() == pytest.approx(esp)
    assert t["SI_mobilita_capacita"].iloc[:3].tolist() == pytest.approx([0.0, 0.5, 1.0])     # range invertito: piu copertura = punteggio piu basso
    assert t["SI_mobilita"].iloc[:3].tolist() == pytest.approx([(esp[0] + 0) / 2, (esp[1] + 0.5) / 2, (esp[2] + 1.0) / 2])
    for c in ("E", "V", "R_futuro", "R_storico", "H_futuro"):                                 # nessun peso in E/V: il rischio non cambia
        pd.testing.assert_series_equal(t[c], base["tab"][c])
    assert v["mobilita"]["usati"]["capacita"]["mob_tpl_cop500_pct"] == pytest.approx(0.40 / 0.90)   # senza GTFS il peso delle partenze si ridistribuisce
    assert "mob_tpl_partenze_ora" in v["mobilita"]["esclusi"]["capacita"]                      # nessun GTFS: colonna assente
    assert v["mobilita"]["esclusi"]["esposizione"]["impermeabilizzazione_pct"] == "peso 0"
    assert not any("doppio conteggio" in a for a in v["_avvisi"])


def test_pesi_predefiniti_entrano_in_E_con_0_05_e_in_V_con_0_10(basi):
    base = valuta(basi["con"])["tab"]
    v = valuta(basi["con"], mobilita_attiva=True)           # come il notebook: MOBILITA_NEL_RISCHIO = True, pesi 0,05 e 0,10
    t = v["tab"]
    assert t["E"].tolist() == pytest.approx(((base["E"] + 0.05 * t["SI_mobilita_esposizione"]) / 1.05).tolist())
    assert t["V"].tolist() == pytest.approx(((base["V"] + 0.10 * t["SI_mobilita_capacita"]) / 1.10).tolist())
    assert not any("doppio conteggio" in a for a in v["_avvisi"])
    ns = M.da_namespace({"MOBILITA_NEL_RISCHIO": True, "MOBILITA_PESO_E": 0.05, "MOBILITA_PESO_V": 0.10})
    assert ns["mobilita"]["attiva"] and ns["mobilita"]["peso_in_E"] == 0.05 and ns["mobilita"]["peso_in_V"] == 0.10


def test_mobilita_e_ndvi_in_V_insieme():
    """Correzione: con il verde NDVI in V (opt-in) e la mobilita attiva, ev_spec contiene entrambi (prima la mobilita ripartiva da cfg['ev'] e perdeva l'NDVI)."""
    import edh_sentinel_analisi as SN
    r, n = sint_res()
    z = sint_zone().assign(**MOB)
    z["sat_verde_ndvi_pct"] = np.linspace(10, 60, len(z))
    cfg = M.applica_override(M.config_predefinita(), mobilita_attiva=True)
    cfg["sentinel"] = SN.parametri_modello(peso_ndvi_in_v=0.5)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        v = M.valuta(M.prepara_contesto(z, r, n), cfg)
    assert {"sat_verde_ndvi_pct", "SI_mobilita_capacita", "SI_mobilita_esposizione"} <= set(v["ev_spec"])


def test_opt_in_in_E_e_V(basi):
    base = valuta(basi["con"])["tab"]
    v = valuta(basi["con"], mobilita_attiva=True, peso_mob_E=0.5, peso_mob_V=1.0)
    t = v["tab"]
    assert t["E"].tolist() == pytest.approx(((base["E"] + 0.5 * t["SI_mobilita_esposizione"]) / 1.5).tolist())
    assert t["V"].tolist() == pytest.approx(((base["V"] + 1.0 * t["SI_mobilita_capacita"]) / 2.0).tolist())
    assert (t["R_futuro"] != base["R_futuro"]).any()
    assert not any("doppio conteggio" in a for a in v["_avvisi"])
    dop = valuta(basi["con"], mobilita_attiva=True, peso_mob_E=0.5, pesi_mobilita={"impermeabilizzazione_pct": 0.35})
    assert any("doppio conteggio" in a for a in dop["_avvisi"])                             # impermeabilizzazione rimessa a mano: doppio conteggio dichiarato
    assert "SI_mobilita_esposizione" in v["ev_spec"] and "SI_mobilita_esposizione" not in M.config_predefinita()["ev"]
    solo_v = valuta(basi["con"], mobilita_attiva=True, peso_mob_E=0.0, peso_mob_V=1.0)["tab"]
    pd.testing.assert_series_equal(solo_v["E"], base["E"])


def test_senza_dati_di_mobilita_nan_e_nessun_effetto(basi):
    base = valuta(basi["senza"])["tab"]
    v = valuta(basi["senza"], mobilita_attiva=True, peso_mob_E=1.0, peso_mob_V=1.0, pesi_mobilita={"impermeabilizzazione_pct": 0.35})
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
        cfg = M.applica_override(M.config_predefinita(), mobilita_attiva=True, peso_mob_E=0.0, peso_mob_V=0.5)
        acceso = M.calcola_rischio_multi(zm, r, n, config=cfg, ctx=basi["con"])
    assert not any(str(x).startswith("mobilita") for x in M.tabella_pesi(spento)["Gruppo"]) and "mobilita" not in spento.attrs
    tp = M.tabella_pesi(acceso)
    m = tp[tp["Gruppo"].str.startswith("mobilita_")]
    assert set(m["Gruppo"]) == {"mobilita_esposizione", "mobilita_capacita"} and (m["Stato"] == "usato").sum() == 7 and "mob_tpl_partenze_ora" in set(m["Voce"])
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
