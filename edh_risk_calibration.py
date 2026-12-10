# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Taratura di range e pesi del pericolo: range da quantili, pesi AHP con rapporto di consistenza, diagnostica.

Strumenti di supporto, non verita: i range da quantili dipendono dal campione scelto (sito, finestra, scenario) e i giudizi AHP sono
soggettivi. Nessuna soglia qui e validata su dati EDH reali. Autonomo: usa solo numpy e pandas.
"""
import warnings
import numpy as np
import pandas as pd
import edh_scala_pericolo as SP

# Indice casuale di Saaty per matrici n x n (tabella classica); per n <= 2 la consistenza e sempre perfetta.
SAATY_RI = {1: 0.0, 2: 0.0, 3: 0.58, 4: 0.90, 5: 1.12, 6: 1.24, 7: 1.32, 8: 1.41, 9: 1.45, 10: 1.49}


def quantile_ranges(samples, lo_q=0.05, hi_q=0.95, min_n=30):
    """{indicatore: (basso, alto)} dai quantili del campione (array o Series). NaN ignorati. Errore se il range e degenere."""
    if not 0 <= lo_q < hi_q <= 1:
        raise ValueError("Servono 0 <= lo_q < hi_q <= 1")
    out = {}
    for k, v in samples.items():
        a = np.asarray(v, float).ravel()
        a = a[np.isfinite(a)]
        if a.size == 0:
            raise ValueError(f"'{k}': nessun valore finito")
        if a.size < min_n:
            warnings.warn(f"'{k}': solo {a.size} valori (< {min_n}): quantili poco affidabili")
        lo, hi = float(np.quantile(a, lo_q)), float(np.quantile(a, hi_q))
        if hi - lo <= 1e-12:
            raise ValueError(f"'{k}': range degenere ({lo}, {hi}): indicatore costante nel campione")
        out[k] = (lo, hi)
    return out


def ahp_weights(matrix, names, cr_max=0.10):
    """Pesi AHP (autovettore principale) e rapporto di consistenza CR. Matrice positiva e reciproca (a_ij = 1 / a_ji).
    Avviso se CR > cr_max. Ritorna (pesi come Series che sommano a 1, CR)."""
    A = np.asarray(matrix, float)
    n = len(names)
    if A.shape != (n, n):
        raise ValueError(f"Matrice {A.shape} incompatibile con {n} criteri")
    if not np.isfinite(A).all() or (A <= 0).any():
        raise ValueError("La matrice deve contenere solo valori positivi e finiti")
    if not np.allclose(A * A.T, 1.0, rtol=1e-6) or not np.allclose(np.diag(A), 1.0):
        raise ValueError("La matrice deve essere reciproca (a_ij * a_ji = 1, diagonale 1)")
    if n > max(SAATY_RI):
        raise ValueError(f"Al massimo {max(SAATY_RI)} criteri")
    vals, vecs = np.linalg.eig(A)
    i = int(np.argmax(vals.real))
    w = np.abs(vecs[:, i].real)
    w = w / w.sum()
    lam = float(vals[i].real)
    cr = 0.0 if n <= 2 else (lam - n) / (n - 1) / SAATY_RI[n]
    cr = max(cr, 0.0)
    if cr > cr_max:
        warnings.warn(f"Giudizi AHP poco consistenti: CR = {cr:.3f} > {cr_max}")
    return pd.Series(w, index=list(names)), float(cr)


def hazard_score(table, cfg):
    """Punteggio di pericolo per riga: somma pesata dei valori normalizzati; sopra il limite alto del range il punteggio prosegue oltre 1 (tetto PERICOLO_CAP) se la scala
    oltre la saturazione e attiva (predefinito, edh_scala_pericolo), altrimenti e limitato a 1. cfg = {indicatore: (peso, (basso, alto))}."""
    use = {k: v for k, v in cfg.items() if k in table.columns}
    if not use:
        raise ValueError("Nessun indicatore del cfg e presente nella tabella")
    tw = sum(v[0] for v in use.values())
    return sum((v[0] / tw) * SP.norma_pericolo(table[k], v[1][0], v[1][1]) for k, v in use.items())


def calibrate_cfg(table, weights, lo_q=0.05, hi_q=0.95, overrides=None, min_n=30):
    """Configurazione {indicatore: (peso normalizzato, (basso, alto))}: range da quantili di 'table' salvo overrides {k: (lo, hi)}."""
    miss = sorted(set(weights) - set(table.columns))
    if miss:
        raise ValueError(f"Colonne mancanti nella tabella: {miss}")
    if any(w < 0 for w in weights.values()) or sum(weights.values()) <= 0:
        raise ValueError("Pesi non validi")
    rng = quantile_ranges({k: table[k] for k in weights if not (overrides and k in overrides)}, lo_q, hi_q, min_n)
    if overrides:
        for k, (lo, hi) in overrides.items():
            if k in weights:
                if hi <= lo:
                    raise ValueError(f"Override non valido per '{k}'")
                rng[k] = (float(lo), float(hi))
    tw = sum(weights.values())
    return {k: (weights[k] / tw, rng[k]) for k in weights}


def saturation_report(table, cfg, flag=0.5):
    """Quota di righe sotto il limite basso o sopra quello alto per indicatore; 'problema' se una delle due supera 'flag'."""
    rows = []
    for k, (w, (lo, hi)) in cfg.items():
        if k not in table.columns:
            continue
        x = table[k].dropna()
        below, above = float((x <= lo).mean()), float((x >= hi).mean())
        rows.append({"indicatore": k, "peso": round(w, 4), "quota_sotto": round(below, 3), "quota_sopra": round(above, 3),
                     "problema": bool(max(below, above) > flag)})
    return pd.DataFrame(rows).set_index("indicatore")


def redundancy(table, cols, thr=0.9):
    """Coppie di indicatori con |correlazione di Spearman| > thr: candidati a pesare due volte la stessa informazione."""
    c = table[list(cols)].corr(method="spearman")
    out = [{"a": a, "b": b, "rho": round(float(c.loc[a, b]), 3)} for i, a in enumerate(c.columns) for b in c.columns[i + 1:]
           if abs(c.loc[a, b]) > thr]
    return pd.DataFrame(out, columns=["a", "b", "rho"])
