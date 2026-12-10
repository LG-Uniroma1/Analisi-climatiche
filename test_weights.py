# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""edh_weights: pesi del rischio configurabili dal notebook. Dati finti, nessuna rete."""
import json
import re
from pathlib import Path

import pandas as pd
import pytest

import edh_risk_norm as N
import edh_weights as W

ROOT = Path(__file__).parent
NB = ROOT / "pipeline_unica_edh.ipynb"


def _cella_config():
    """Pesi del rischio: dal 10/12/2026 sono tutti nella sezione «Pesi» della cella di configurazione (c00cfg001); RISK_METHOD e SENS_* restano in «Avanzate – sezione 6» (cav006000)."""
    celle = {c["id"]: "".join(c["source"]) for c in json.loads(NB.read_text(encoding="utf-8"))["cells"] if c["cell_type"] == "code"}
    assert "PESO_E_DENSITA" in celle["c00cfg001"] and "PESO_SI_CALDO_DIURNO" in celle["c00cfg001"] and "PESO_H_UTCI_GE32" not in celle["c00cfg001"], "sezione Pesi non trovata nel notebook"
    assert "PESO_E_DENSITA" not in celle["cav006000"] and "PESO_SI_CALDO_DIURNO" not in celle["cav06d000"], "pesi duplicati nelle celle Avanzate"
    return celle["c00cfg001"] + "\n" + celle["cav006000"]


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
    assert set(W.EV_VARS.values()) == set(N.EV_SPEC)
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
    assert list(W.weights_table(spec)["gruppo"].unique()) == ["Esposizione (E)", "Vulnerabilita (V)"]
    with pytest.raises(ValueError):
        W.build_ev({k: v for k, v in ns.items() if k != "PESO_V_VERDE"})
    with pytest.raises(ValueError):
        W.build_ev(dict(ns, RISK_METHOD="altro"))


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


def test_tabella_pesi_ev():
    spec, _ = W.build_ev_spec({})
    t = W.weights_table(spec)
    assert t.groupby("gruppo")["peso_normalizzato"].sum().round(9).eq(1.0).all() and len(t) == 5
    assert t.loc[t.componente == "verde_pct", "peso_normalizzato"].iloc[0] == pytest.approx(0.30)
    assert t.loc[t.componente == "verde_pct", "range_o_norma"].iloc[0].endswith("(inversa)")


def test_valori_notebook_del_modello_multi_coincidono_con_il_codice():
    import edh_rischio_sottoindici as RS
    vals, _ = _valori_notebook()
    cfg = RS.config_predefinita()
    assert vals["PESO_SI_CALDO_DIURNO"] == pytest.approx(cfg["pesi_H_caldo"]["caldo_diurno"])
    assert vals["PESO_SI_CALDO_NOTTURNO"] == pytest.approx(cfg["pesi_H_caldo"]["caldo_notturno"])
    for var, cat in (("PESO_CAT_OSPEDALE", "ospedale"), ("PESO_CAT_SCUOLA", "scuola"), ("PESO_CAT_STRUTTURA_ANZIANI", "struttura_anziani")):
        assert vals[var] == pytest.approx(cfg["category_weights"][cat]), var

