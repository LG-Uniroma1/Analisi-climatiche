"""Calibrazione dei range del pericolo da un campione di celle climatiche (quantili di storico + futuro insieme).

Perche storico e futuro insieme: con i soli valori storici i valori futuri superano il massimo e il punteggio si satura a 1, cosi
la variazione climatica scompare dal rischio. Perche piu celle: i quantili di una sola cella descrivono solo la variabilita
tra anni. Il risultato dipende dal campione (raggio, anni, scenario, celle terrestri): va documentato nel report (save_calibration).
I range da quantili sono uno strumento di supporto, non una soglia validata. Usa edh_risk_calibration.
"""
import json
import datetime
import warnings
from pathlib import Path

import pandas as pd

import edh_risk_calibration as CAL


def climate_samples(res, cols):
    """Campione degli indicatori `cols` da res['ind_h'] e res['ind_f'] (Dataset xarray). Righe = anno x cella.
    Ritorna (storico, futuro, insieme) come DataFrame con le sole colonne `cols`. Errore se un indicatore manca."""
    cols = list(cols)
    parts = {}
    for key in ("ind_h", "ind_f"):
        ds = res[key]
        miss = [c for c in cols if c not in ds.data_vars]
        if miss:
            raise KeyError(f"Indicatori assenti in {key}: {miss}. Variabili disponibili: {list(ds.data_vars)[:30]}")
        parts[key] = ds[cols].to_dataframe().reset_index()[cols]
    pool = pd.concat([parts["ind_h"], parts["ind_f"]], ignore_index=True)
    return parts["ind_h"], parts["ind_f"], pool


def calibrate_from_climate(res, weights, lo_q=0.05, hi_q=0.95, min_n=30, flag_sat=0.5, red_thr=0.9):
    """Range {indicatore: (peso, (basso, alto))} dai quantili del campione storico + futuro.
    Gli indicatori costanti nel campione (range degenere) sono scartati e i pesi rinormalizzati.
    Ritorna dict(cfg, scartati, hist, pool, saturation, redundancy, params)."""
    cols = list(weights)
    hist, fut, pool = climate_samples(res, cols)
    ranges, scartati = {}, []
    for k in cols:
        try:
            ranges.update(CAL.quantile_ranges({k: pool[k]}, lo_q, hi_q, min_n))
        except ValueError as ex:
            scartati.append((k, str(ex)))
    if not ranges:
        raise ValueError(f"Nessun indicatore con range valido: {scartati}")
    cfg = CAL.calibrate_cfg(pool, {k: weights[k] for k in ranges}, lo_q, hi_q, min_n=min_n)
    return {
        "cfg": cfg, "scartati": scartati, "hist": hist, "pool": pool,
        "saturation": CAL.saturation_report(pool, cfg, flag=flag_sat),
        "redundancy": CAL.redundancy(pool, list(cfg), thr=red_thr),
        "params": {"lo_q": lo_q, "hi_q": hi_q, "min_n": min_n, "n_righe": int(len(pool)), "n_righe_storico": int(len(hist))},
    }


def save_calibration(path, result, meta=None):
    """Salva la configurazione calibrata (JSON) con i metadati del campione, da citare nel report."""
    doc = {
        "data": datetime.date.today().isoformat(),
        "params": result["params"],
        "scartati": result["scartati"],
        "hazard_cfg": {k: {"peso": round(w, 6), "range": [lo, hi]} for k, (w, (lo, hi)) in result["cfg"].items()},
        "note": "Range da quantili del campione storico + futuro; dipendono dal campione. Non sono soglie validate.",
    }
    if meta:
        doc["meta"] = meta
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(doc, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    return p
