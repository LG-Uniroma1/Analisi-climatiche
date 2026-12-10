"""Pesi dell'analisi del rischio configurabili dalla cella di configurazione del notebook.

Il rischio e R = f(H, E, V) con H dagli indicatori di pericolo (edh_risk_sun.HAZARD_SUN_CFG[hazard]: indicatore -> (peso, (valore basso, valore alto))) ed E/V dalle
colonne delle zone (edh_risk_norm.EV_SPEC: colonna -> gruppo, peso, direzione, normalizzazione). Qui si costruiscono hazard_cfg ed ev_spec da pesi scelti dall'utente,
lasciando invariati i range e le normalizzazioni, e si passano a edh_pipeline.run_pipeline / run_risk (che li accettano gia).

I pesi sono relativi: edh_climate._hazard_score divide per la somma dei pesi del pericolo; edh_risk_norm.ev_scores divide per la somma dei pesi di ciascun gruppo (E, V).
Una somma diversa da 1 e quindi ammessa, ma viene dichiarata (normalizzazione). Un peso 0 toglie la componente. Pesi e range sono scelte del valutatore, non validate.
Non provato con dati EDH reali.
"""
import copy
import json
import math
from pathlib import Path

import pandas as pd

import edh_risk_norm as N
import edh_risk_sun as S

HAZARD = "caldo_sole"
# nome della variabile del notebook -> indicatore del pericolo
HAZARD_VARS = {
    "PESO_H_UTCI_GE32": "h_utci_ge32", "PESO_H_UTCI_GE38": "h_utci_ge38", "PESO_H_WBGT_GE28": "h_wbgt_ge28",
    "PESO_H_WBGT_GE31": "h_wbgt_ge31", "PESO_TROPICAL_NIGHTS": "tropical_nights", "PESO_HEATWAVE_DAYS": "heatwave_days",
}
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


def from_namespace(ns):
    """Pesi del pericolo e di E/V dalle variabili PESO_* di un namespace (per esempio globals() del notebook). Variabile mancante -> ValueError."""
    mancanti = [v for v in list(HAZARD_VARS) + list(EV_VARS) if v not in ns]
    if mancanti:
        raise ValueError(f"Variabili di configurazione mancanti: {mancanti}")
    return ({k: ns[v] for v, k in HAZARD_VARS.items()}, {k: ns[v] for v, k in EV_VARS.items()})


def build_hazard_cfg(weights, hazard=HAZARD):
    """hazard_cfg per run_pipeline/run_risk: {hazard: {indicatore: (peso, range)}} con i range invariati. Indicatore sconosciuto o pesi non validi -> ValueError.
    Indicatori con peso 0 esclusi. Ritorna (cfg, note)."""
    base = S.HAZARD_SUN_CFG[hazard]
    ignoti = sorted(set(weights) - set(base))
    if ignoti:
        raise ValueError(f"Indicatori di pericolo sconosciuti: {ignoti}. Disponibili: {sorted(base)}")
    _check_numbers(weights, "pericolo")
    w = {k: float(weights.get(k, base[k][0])) for k in base}
    usati = {k: v for k, v in w.items() if v > 0}
    if not usati:
        raise ValueError("pericolo: tutti i pesi sono zero")
    note = []
    tot = sum(usati.values())
    if abs(tot - 1.0) > 1e-9:
        note.append(f"pericolo: somma dei pesi {tot:.3f} diversa da 1; i pesi sono usati normalizzati (divisi per la somma)")
    nulli = [k for k, v in w.items() if v == 0]
    if nulli:
        note.append(f"pericolo: indicatori esclusi perche con peso 0: {nulli}")
    return {hazard: {k: (usati[k], tuple(base[k][1])) for k in base if k in usati}}, note


def build_ev_spec(weights):
    """ev_spec per run_pipeline/run_risk: copia di edh_risk_norm.EV_SPEC con i pesi scelti (normalizzazioni, range e direzioni invariati). Componenti con peso 0 escluse;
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


def build_all(ns, hazard=HAZARD):
    """Dalle variabili PESO_*/RISK_METHOD del notebook: (hazard_cfg, ev_spec, method, note)."""
    hw, ew = from_namespace(ns)
    if "PERICOLO_OLTRE_SATURAZIONE" in ns or "PERICOLO_CAP" in ns:   # parametri avanzati della scala del pericolo (predefiniti True e 3,0), validi per il rischio di libreria e per il modello a sotto-indici
        import edh_scala_pericolo as SP
        SP.imposta(ns.get("PERICOLO_OLTRE_SATURAZIONE", SP.stato()[0]), ns.get("PERICOLO_CAP", SP.stato()[1]))
    cfg, n1 = build_hazard_cfg(hw, hazard)
    spec, n2 = build_ev_spec(ew)
    return cfg, spec, check_method(ns.get("RISK_METHOD", "geometric")), n1 + n2


def build_ev(ns):
    """Dalle variabili PESO_E_*, PESO_V_*, RISK_METHOD e dalla scala del pericolo del notebook: (ev_spec, method, note). I pesi del pericolo non servono: con il modello a sotto-indici
    (sezione 6d) H si compone dai sotto-indici. Applica anche la scala del pericolo (PERICOLO_OLTRE_SATURAZIONE, PERICOLO_CAP), come build_all."""
    mancanti = [v for v in EV_VARS if v not in ns]
    if mancanti:
        raise ValueError(f"Variabili di configurazione mancanti: {mancanti}")
    if "PERICOLO_OLTRE_SATURAZIONE" in ns or "PERICOLO_CAP" in ns:
        import edh_scala_pericolo as SP
        SP.imposta(ns.get("PERICOLO_OLTRE_SATURAZIONE", SP.stato()[0]), ns.get("PERICOLO_CAP", SP.stato()[1]))
    spec, note = build_ev_spec({k: ns[v] for v, k in EV_VARS.items()})
    return spec, check_method(ns.get("RISK_METHOD", "geometric")), note


def weights_table(hazard_cfg, ev_spec, hazard=HAZARD):
    """Tabella dei pesi inseriti e normalizzati (gruppo, componente, peso, peso normalizzato, range/normalizzazione). hazard_cfg=None: solo E e V."""
    hz = {} if hazard_cfg is None else (hazard_cfg[hazard] if hazard in hazard_cfg else hazard_cfg)
    rows = []
    tot = sum(v[0] for v in hz.values())
    for k, (w, rng) in hz.items():
        rows.append(dict(gruppo="Pericolo (H)", componente=k, peso=w, peso_normalizzato=w / tot, range_o_norma=f"{rng[0]:g}-{rng[1]:g}"))
    for g, nome in (("E", "Esposizione (E)"), ("V", "Vulnerabilita (V)")):
        ks = [k for k, v in ev_spec.items() if v["group"] == g]
        tg = sum(ev_spec[k]["weight"] for k in ks)
        for k in ks:
            v = ev_spec[k]
            norma = f"assoluta {v['lo']:g}-{v['hi']:g}" if v["norm"] == "absolute" else "relativa tra le zone"
            rows.append(dict(gruppo=nome, componente=k, peso=v["weight"], peso_normalizzato=v["weight"] / tg, range_o_norma=norma + (" (inversa)" if v["direction"] < 0 else "")))
    return pd.DataFrame(rows)


def weights_used(risk):
    """Pesi effettivamente usati da un rischio calcolato (da risk.attrs): {'pericolo': {indicatore: peso normalizzato}, 'ev': {colonna: peso}}.
    I pesi del pericolo sono quelli di attrs['hazard_used'] (normalizzati sugli indicatori presenti), quelli di E/V sono i pesi di attrs['ev_spec']."""
    return {"pericolo": dict(risk.attrs.get("hazard_used", {})), "ev": {k: v["weight"] for k, v in risk.attrs.get("ev_spec", {}).items()}}


def save_json(path, hazard_cfg, ev_spec, method, extra=None, hazard=HAZARD):
    """Salva pesi e range usati (scelte del valutatore, non validate) in un file JSON. Ritorna il percorso."""
    hz = hazard_cfg[hazard] if hazard in hazard_cfg else hazard_cfg
    doc = {"nota": "Pesi e range sono scelte del valutatore e non sono stati validati.", "metodo": method, "hazard": hazard,
           "pericolo": {k: {"peso": v[0], "range": list(v[1])} for k, v in hz.items()},
           "esposizione_vulnerabilita": {k: {kk: vv for kk, vv in v.items()} for k, v in ev_spec.items()}}
    if extra:
        doc["extra"] = extra
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(doc, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    return p


def recompute_sensitivity(out, n=500, spread=0.4, seed=0):
    """Rifa l'analisi di sensibilita Monte Carlo con uno scarto diverso da quello usato (run_pipeline espone sens_spread; serve per rifarla su risultati gia calcolati, senza rieseguire la pipeline) e la mette in out['risk']['sensitivity'].
    Non riscrive i file gia salvati da run_pipeline."""
    risk_out = out.get("risk")
    if not risk_out or risk_out.get("risk") is None:
        raise ValueError("out['risk'] assente: il rischio non e stato calcolato")
    if not (0 < spread <= 2):
        raise ValueError("SENS_SPREAD deve essere tra 0 (escluso) e 2")
    risk_out["sensitivity"] = N.sensitivity_abs(out["zones"], risk_out["risk"], n=int(n), spread=float(spread), seed=int(seed))
    return risk_out["sensitivity"]
