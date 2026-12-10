# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Pesi di esposizione (E) e vulnerabilita (V) configurabili dalla cella di configurazione del notebook.

Il rischio e R = f(H, E, V): H si compone dai sotto-indici (edh_rischio_sottoindici), E/V dalle colonne delle zone (edh_risk_norm.EV_SPEC: colonna -> gruppo, peso,
direzione, normalizzazione). Qui si costruisce ev_spec da pesi scelti dall'utente, lasciando invariati i range e le normalizzazioni.
I pesi sono relativi: edh_risk_norm.ev_scores divide per la somma dei pesi di ciascun gruppo (E, V). Una somma diversa da 1 e ammessa, ma viene dichiarata (normalizzazione).
Un peso 0 toglie la componente. Pesi e range sono scelte del valutatore, non validate. Non provato con dati EDH reali.
Rimossi il 10/12/2026 (rischio a pericolo unico): HAZARD, HAZARD_VARS, from_namespace, build_hazard_cfg, build_all, weights_used, save_json, recompute_sensitivity.
"""
import copy
import math

import pandas as pd

import edh_risk_norm as N

# nome della variabile del notebook -> colonna di esposizione (E) o vulnerabilita (V)
EV_VARS = {
    "PESO_E_DENSITA": "densita_ab_km2", "PESO_E_FUNZIONI_SENSIBILI": "funzioni_sensibili",
    "PESO_V_ANZIANI": "anziani_pct", "PESO_V_IMPERMEABILIZZAZIONE": "impermeabilizzazione_pct", "PESO_V_VERDE": "verde_pct",
}
METHODS = ("geometric", "product", "sum")


def _check_numbers(weights, nome):
    for k, w in weights.items():
        if isinstance(w, bool) or not isinstance(w, (int, float)) or not math.isfinite(w):
            raise ValueError(f"{nome}: il peso di {k} non e un numero ({w!r})")
        if w < 0:
            raise ValueError(f"{nome}: il peso di {k} e negativo ({w:g})")


def build_ev_spec(weights):
    """ev_spec per run_risk_multi: copia di edh_risk_norm.EV_SPEC con i pesi scelti (normalizzazioni, range e direzioni invariati). Componenti con peso 0 escluse;
    ogni gruppo (E, V) deve conservare almeno una componente. Ritorna (spec, note)."""
    base = N.EV_SPEC
    ignote = sorted(set(weights) - set(base))
    if ignote:
        raise ValueError(f"Componenti E/V sconosciute: {ignote}. Disponibili: {sorted(base)}")
    _check_numbers(weights, "E/V")
    spec, note = {}, []
    for k, v in base.items():
        w = float(weights.get(k, v["weight"]))
        if w > 0:
            spec[k] = {**copy.deepcopy(v), "weight": w}
    for g in ("E", "V"):
        ks = [k for k, v in spec.items() if v["group"] == g]
        if not ks:
            raise ValueError(f"componente {g}: tutti i pesi sono zero")
        tot = sum(spec[k]["weight"] for k in ks)
        if abs(tot - 1.0) > 1e-9:
            note.append(f"componente {g}: somma dei pesi {tot:.3f} diversa da 1; i pesi sono usati normalizzati (divisi per la somma del gruppo)")
    nulle = [k for k in base if k not in spec]
    if nulle:
        note.append(f"E/V: componenti escluse perche con peso 0: {nulle}")
    return spec, note


def check_method(method):
    if method not in METHODS:
        raise ValueError(f"RISK_METHOD: {method!r} non valido; usare uno tra {METHODS}")
    return method


def build_ev(ns):
    """Dalle variabili PESO_E_*, PESO_V_*, RISK_METHOD e dalla scala del pericolo del notebook: (ev_spec, method, note). I pesi del pericolo non servono: con il modello a sotto-indici
    (sezione 6d) H si compone dai sotto-indici. Applica anche la scala del pericolo (PERICOLO_OLTRE_SATURAZIONE, PERICOLO_CAP)."""
    mancanti = [v for v in EV_VARS if v not in ns]
    if mancanti:
        raise ValueError(f"Variabili di configurazione mancanti: {mancanti}")
    if "PERICOLO_OLTRE_SATURAZIONE" in ns or "PERICOLO_CAP" in ns:
        import edh_scala_pericolo as SP
        SP.imposta(ns.get("PERICOLO_OLTRE_SATURAZIONE", SP.stato()[0]), ns.get("PERICOLO_CAP", SP.stato()[1]))
    spec, note = build_ev_spec({k: ns[v] for v, k in EV_VARS.items()})
    return spec, check_method(ns.get("RISK_METHOD", "geometric")), note


def weights_table(ev_spec):
    """Tabella dei pesi E e V inseriti e normalizzati (gruppo, componente, peso, peso normalizzato, normalizzazione)."""
    rows = []
    for g, nome in (("E", "Esposizione (E)"), ("V", "Vulnerabilita (V)")):
        ks = [k for k, v in ev_spec.items() if v["group"] == g]
        tg = sum(ev_spec[k]["weight"] for k in ks)
        for k in ks:
            v = ev_spec[k]
            norma = f"assoluta {v['lo']:g}-{v['hi']:g}" if v["norm"] == "absolute" else "relativa tra le zone"
            rows.append(dict(gruppo=nome, componente=k, peso=v["weight"], peso_normalizzato=v["weight"] / tg, range_o_norma=norma + (" (inversa)" if v["direction"] < 0 else "")))
    return pd.DataFrame(rows)
