"""edh_weights: pesi del rischio configurabili dal notebook. Dati finti, nessuna rete."""
import json
import re
from pathlib import Path

import pandas as pd
import pytest

import edh_risk_norm as N
import edh_risk_sun as S
import edh_weights as W

ROOT = Path(__file__).parent
NB = ROOT / "pipeline_unica_edh.ipynb"
HZ = S.HAZARD_SUN_CFG["caldo_sole"]


def _cella_config():
    """Pesi del rischio: dal 09/12/2026 sono nelle celle «Avanzate – sezione 6» (cav006000) e «Avanzate – sezione 6d» (cav06d000)."""
    celle = {c["id"]: "".join(c["source"]) for c in json.loads(NB.read_text(encoding="utf-8"))["cells"] if c["cell_type"] == "code"}
    assert "PESO_E_DENSITA" in celle["cav006000"] and "PESO_H_UTCI_GE32" not in celle["cav006000"] and "PESO_SI_CALDO_DIURNO" in celle["cav06d000"], "celle Avanzate con i pesi non trovate nel notebook"
    return celle["cav006000"] + "\n" + celle["cav06d000"]


def _valori_notebook():
    s = _cella_config()
    vals = {m.group(1): float(m.group(2)) for m in re.finditer(r"^(PESO_[A-Z0-9_]+) = ([0-9.]+)", s, re.M)}
    return vals, s


def test_variabili_e_valori_predefiniti_del_notebook_coincidono_con_il_codice():
    vals, s = _valori_notebook()
    multi = {k for k in vals if k.startswith(("PESO_SI_", "PESO_CAT_"))}                      # pesi del modello a sotto-indici (opt-in): testati in test_rischio_sottoindici.py
    assert multi == {"PESO_SI_CALDO_DIURNO", "PESO_SI_CALDO_NOTTURNO", "PESO_CAT_OSPEDALE", "PESO_CAT_SCUOLA", "PESO_CAT_STRUTTURA_ANZIANI"}
    vals = {k: v for k, v in vals.items() if k not in multi}
    assert set(vals) == set(W.EV_VARS)     # dal 10/12/2026 il notebook non ha piu i pesi del pericolo standard (PESO_H_*): H viene dai sotto-indici
    assert set(W.HAZARD_VARS.values()) == set(HZ) and set(W.EV_VARS.values()) == set(N.EV_SPEC)
    for var, k in W.EV_VARS.items():
        assert vals[var] == pytest.approx(N.EV_SPEC[k]["weight"]), var
    m = re.search(r'^RISK_METHOD = "([a-z]+)"', s, re.M)
    assert m and m.group(1) in W.METHODS and "SENS_N" in s and "SENS_SPREAD" in s


def test_build_ev_senza_pesi_del_pericolo_applica_la_scala_e_valida():
    import edh_scala_pericolo as SP
    ns = {v: N.EV_SPEC[k]["weight"] for v, k in W.EV_VARS.items()}
    ns.update(RISK_METHOD="sum", PERICOLO_OLTRE_SATURAZIONE=True, PERICOLO_CAP=2.5)
    prima = SP.stato()
    try:
        spec, metodo, note = W.build_ev(ns)
        assert metodo == "sum" and set(spec) == set(N.EV_SPEC) and SP.stato() == (True, 2.5)
    finally:
        SP.imposta(*prima)
    assert list(W.weights_table(None, spec)["gruppo"].unique()) == ["Esposizione (E)", "Vulnerabilita (V)"]
    with pytest.raises(ValueError):
        W.build_ev({k: v for k, v in ns.items() if k != "PESO_V_VERDE"})
    with pytest.raises(ValueError):
        W.build_ev(dict(ns, RISK_METHOD="altro"))


def test_pericolo_pesi_scelti_range_invariati_e_note():
    cfg, note = W.build_hazard_cfg({"h_utci_ge32": 0.5, "tropical_nights": 0.0})
    hz = cfg["caldo_sole"]
    assert "tropical_nights" not in hz and hz["h_utci_ge32"][0] == 0.5
    assert all(hz[k][1] == tuple(HZ[k][1]) for k in hz) and hz["h_wbgt_ge28"][0] == HZ["h_wbgt_ge28"][0]
    assert any("normalizzati" in n for n in note) and any("peso 0" in n for n in note)
    cfg2, note2 = W.build_hazard_cfg({})
    assert {k: v[0] for k, v in cfg2["caldo_sole"].items()} == {k: v[0] for k, v in HZ.items()} and note2 == []
    for bad, msg in (({"xx": 1.0}, "sconosciuti"), ({"h_utci_ge32": -1}, "negativo"), ({"h_utci_ge32": float("nan")}, "numero"), ({"h_utci_ge32": True}, "numero"),
                     ({k: 0.0 for k in HZ}, "zero")):
        with pytest.raises(ValueError, match=msg):
            W.build_hazard_cfg(bad)


def test_ev_pesi_scelti_normalizzazioni_invariate():
    spec, note = W.build_ev_spec({"densita_ab_km2": 0.8, "funzioni_sensibili": 0.2, "verde_pct": 0.0})
    assert spec["densita_ab_km2"]["weight"] == 0.8 and "verde_pct" not in spec
    assert spec["densita_ab_km2"]["hi"] == N.EV_SPEC["densita_ab_km2"]["hi"] and spec["anziani_pct"]["direction"] == 1
    assert any("componente V" in n and "normalizzati" in n for n in note) and not any("componente E" in n for n in note)
    assert N.EV_SPEC["densita_ab_km2"]["weight"] == 0.5 and "verde_pct" in N.EV_SPEC, "EV_SPEC originale non deve cambiare"
    with pytest.raises(ValueError, match="componente V"):
        W.build_ev_spec({"anziani_pct": 0, "impermeabilizzazione_pct": 0, "verde_pct": 0})
    with pytest.raises(ValueError, match="sconosciute"):
        W.build_ev_spec({"altro": 1})


def test_i_pesi_cambiano_davvero_E_e_V():
    attrs = pd.DataFrame({"densita_ab_km2": [5000.0, 10000.0], "funzioni_sensibili": [0.0, 10.0], "anziani_pct": [20.0, 40.0],
                          "impermeabilizzazione_pct": [50.0, 100.0], "verde_pct": [50.0, 0.0]}, index=["Z1", "Z2"])
    base, _ = N.ev_scores(attrs)
    assert base.loc["Z1", "E"] == pytest.approx(0.5 * 0.5 + 0.5 * 0.0)
    spec, _ = W.build_ev_spec({"densita_ab_km2": 1.0, "funzioni_sensibili": 0.0})
    ev, _ = N.ev_scores(attrs, spec)
    assert ev.loc["Z1", "E"] == pytest.approx(0.5) and ev.loc["Z2", "E"] == pytest.approx(1.0)
    spec2, _ = W.build_ev_spec({"densita_ab_km2": 3.0, "funzioni_sensibili": 1.0})   # somma 4: normalizzata
    ev2, _ = N.ev_scores(attrs, spec2)
    assert ev2.loc["Z1", "E"] == pytest.approx(0.75 * 0.5 + 0.25 * 0.0)
    assert ev2.loc["Z1", "V"] == pytest.approx(base.loc["Z1", "V"])


def test_pesi_del_pericolo_effetto_sul_punteggio():
    import edh_climate as E
    tab = pd.DataFrame({"h_utci_ge32": [300.0], "tropical_nights": [30.0]}, index=["Z1"])
    cfg, _ = W.build_hazard_cfg({"h_utci_ge32": 3.0, "tropical_nights": 1.0, "h_utci_ge38": 0, "h_wbgt_ge28": 0, "h_wbgt_ge31": 0, "heatwave_days": 0})
    hz = cfg["caldo_sole"]
    zz = lambda k, x: min(max((x - HZ[k][1][0]) / (HZ[k][1][1] - HZ[k][1][0]), 0), 1)
    atteso = 0.75 * zz("h_utci_ge32", 300.0) + 0.25 * zz("tropical_nights", 30.0)
    assert float(E._hazard_score(tab, hz).iloc[0]) == pytest.approx(atteso)


def test_namespace_build_all_e_metodo():
    ns = {**{v: HZ[k][0] for v, k in W.HAZARD_VARS.items()}, **{v: N.EV_SPEC[k]["weight"] for v, k in W.EV_VARS.items()}, "RISK_METHOD": "geometric"}
    cfg, spec, method, note = W.build_all(ns)
    assert method == "geometric" and note == [] and set(spec) == set(N.EV_SPEC) and set(cfg["caldo_sole"]) == set(HZ)
    with pytest.raises(ValueError, match="mancanti"):
        W.build_all({"PESO_H_UTCI_GE32": 1})
    with pytest.raises(ValueError, match="RISK_METHOD"):
        W.build_all({**ns, "RISK_METHOD": "media"})


def test_tabella_pesi_usati_e_json(tmp_path):
    cfg, _ = W.build_hazard_cfg({"h_utci_ge32": 1.0, "h_utci_ge38": 1.0, "h_wbgt_ge28": 1.0, "h_wbgt_ge31": 1.0, "tropical_nights": 1.0, "heatwave_days": 1.0})
    spec, _ = W.build_ev_spec({})
    t = W.weights_table(cfg, spec)
    assert t.groupby("gruppo")["peso_normalizzato"].sum().round(9).eq(1.0).all() and len(t) == 6 + 5
    assert t.loc[t.componente == "h_utci_ge32", "peso_normalizzato"].iloc[0] == pytest.approx(1 / 6)

    class R:
        attrs = {"hazard_used": {"h_utci_ge32": 0.25}, "ev_spec": spec}

    u = W.weights_used(R)
    assert u["pericolo"] == {"h_utci_ge32": 0.25} and u["ev"]["verde_pct"] == pytest.approx(0.30)
    p = W.save_json(tmp_path / "sub" / "pesi.json", cfg, spec, "geometric", extra={"sens_n": 500})
    d = json.loads(p.read_text(encoding="utf-8"))
    assert d["metodo"] == "geometric" and d["pericolo"]["h_utci_ge32"]["peso"] == 1.0 and d["extra"]["sens_n"] == 500 and "non sono stati validati" in d["nota"]


def test_sensibilita_con_scarto_diverso(monkeypatch):
    visto = {}
    monkeypatch.setattr(N, "sensitivity_abs", lambda zones, risk, n=500, spread=0.4, seed=0: visto.update(n=n, spread=spread, seed=seed) or pd.DataFrame({"R_media": [0.5]}))
    out = {"zones": "Z", "risk": {"risk": "R", "sensitivity": None}}
    s = W.recompute_sensitivity(out, n=200, spread=0.7)
    assert visto == {"n": 200, "spread": 0.7, "seed": 0} and out["risk"]["sensitivity"] is s
    with pytest.raises(ValueError, match="SENS_SPREAD"):
        W.recompute_sensitivity(out, spread=0)
    with pytest.raises(ValueError, match="assente"):
        W.recompute_sensitivity({"zones": "Z", "risk": None})


def test_valori_notebook_del_modello_multi_coincidono_con_il_codice():
    import edh_rischio_sottoindici as RS
    vals, _ = _valori_notebook()
    cfg = RS.config_predefinita()
    assert vals["PESO_SI_CALDO_DIURNO"] == pytest.approx(cfg["pesi_H_caldo"]["caldo_diurno"])
    assert vals["PESO_SI_CALDO_NOTTURNO"] == pytest.approx(cfg["pesi_H_caldo"]["caldo_notturno"])
    for var, cat in (("PESO_CAT_OSPEDALE", "ospedale"), ("PESO_CAT_SCUOLA", "scuola"), ("PESO_CAT_STRUTTURA_ANZIANI", "struttura_anziani")):
        assert vals[var] == pytest.approx(cfg["category_weights"][cat]), var

