# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Scala del pericolo oltre la saturazione (decisione dell'utente, 09/12/2026).

Il punteggio di un indicatore di pericolo non si tronca piu a 1 sopra il limite alto del range: prosegue in modo lineare con la stessa pendenza,

    n = max(0, (x - lo) / (hi - lo)),   n <= PERICOLO_CAP

con minimo 0 e nessun massimo, salvo un tetto tecnico di sicurezza PERICOLO_CAP (predefinito 3,0) che evita che un solo indicatore domini. Il tetto e una
scelta di progetto, non una soglia scientifica. Vale solo per il pericolo (H): esposizione E, vulnerabilita V, i punteggi di mobilita e le normalizzazioni dei
metodi di pesatura (entropia, CRITIC, Monte Carlo) restano in [0, 1]. Con PERICOLO_OLTRE_SATURAZIONE = False si torna al troncamento a 1.

Il pericolo H e la media pesata dei punteggi, quindi anche H puo superare 1; il rischio R = f(H, E, V) (geometrico: (max(H, eps) E V)^(1/3); prodotto; somma) usa
H cosi com'e: con E e V in [0, 1] e H <= PERICOLO_CAP, R <= PERICOLO_CAP^(1/3) nel metodo geometrico (1,44 con il tetto 3,0), <= PERICOLO_CAP nel prodotto.

Classi di H e di R: fino a 1 le cinque classi esistenti (passo 0,2); sopra 1: «alto (oltre il range)» (1; 1,25], «severo» (1,25; 1,5], «estremo» (1,5; 2], «critico» > 2.
"""
from contextlib import contextmanager

import numpy as np
import pandas as pd

PERICOLO_OLTRE_SATURAZIONE = True    # predefinito (parametro avanzato del notebook)
PERICOLO_CAP = 3.0                   # tetto tecnico del punteggio di un indicatore di pericolo (scelta di progetto)
_STATO = {"oltre": PERICOLO_OLTRE_SATURAZIONE, "cap": PERICOLO_CAP}

CLASSI_BASE = ["molto basso", "basso", "medio", "alto", "molto alto"]
CLASSI_OLTRE = ["alto (oltre il range)", "severo", "estremo", "critico"]
CLASSI_ETICHETTE = CLASSI_BASE + CLASSI_OLTRE
CLASSI_BINS = [-1e-9, .2, .4, .6, .8, 1 + 1e-9, 1.25, 1.5, 2.0, np.inf]
SOGLIE_OLTRE = (1.0, 1.25, 1.5, 2.0)
VMAX_COLORBAR = 2.5                  # estremo massimo della scala colore (oltre: stesso colore dell'estremo)
COLORI_OLTRE = ("#a50f15", "#67000d", "#3f007d", "#000000")   # solo per legende discrete (alto oltre il range, severo, estremo, critico)


def valida(oltre, cap):
    if not isinstance(oltre, (bool, np.bool_)):
        raise ValueError("PERICOLO_OLTRE_SATURAZIONE: True o False")
    if isinstance(cap, bool) or not isinstance(cap, (int, float, np.integer, np.floating)) or not np.isfinite(float(cap)) or float(cap) < 1.0:
        raise ValueError(f"PERICOLO_CAP: numero finito >= 1 (ricevuto {cap!r})")
    return bool(oltre), float(cap)


def stato():
    """(oltre, cap) in uso."""
    return _STATO["oltre"], _STATO["cap"]


def imposta(oltre=None, cap=None):
    """Imposta il predefinito del processo (usato da edh_weights.build_ev con le variabili del notebook). None = invariato. Ritorna (oltre, cap)."""
    o, c = valida(_STATO["oltre"] if oltre is None else oltre, _STATO["cap"] if cap is None else cap)
    _STATO["oltre"], _STATO["cap"] = o, c
    return o, c


@contextmanager
def usa(oltre=None, cap=None):
    """Imposta temporaneamente (oltre, cap) e ripristina all'uscita, anche con errore."""
    prima = dict(_STATO)
    try:
        imposta(oltre, cap)
        yield stato()
    finally:
        _STATO.update(prima)


def norma_pericolo(x, lo, hi, oltre=None, cap=None):
    """Punteggio di pericolo: (x - lo)/(hi - lo) con minimo 0; con oltre = True nessun massimo salvo il tetto cap, con oltre = False troncato a 1.
    lo > hi ammesso (basso = peggio). NaN resta NaN."""
    o, c = valida(_STATO["oltre"] if oltre is None else oltre, _STATO["cap"] if cap is None else cap)
    z = (pd.Series(x, dtype=float) - lo) / (hi - lo)
    return z.clip(lower=0.0, upper=c if o else 1.0)


def classifica(r):
    """Classe di H o di R (Categorical ordinata con le nove etichette). Fino a 1 le cinque classi esistenti."""
    return pd.cut(pd.Series(r, dtype=float), CLASSI_BINS, labels=CLASSI_ETICHETTE)


def vmax_scala(valori, minimo=1.0, massimo=VMAX_COLORBAR):
    """Estremo alto della scala colore: 1 se nessun valore supera 1, altrimenti il massimo osservato arrotondato per eccesso a 0,25, al piu `massimo` (2,5)."""
    v = pd.to_numeric(pd.Series(np.asarray(valori, dtype=float).ravel()), errors="coerce").dropna()
    if v.empty or float(v.max()) <= minimo + 1e-12:
        return float(minimo)
    return float(min(max(np.ceil(float(v.max()) * 4.0 - 1e-9) / 4.0, minimo), massimo))


def ticks_scala(vmax):
    """Etichette della barra colore per la scala del pericolo: None se la scala e 0-1 (barra predefinita); altrimenti 0, 0,5, 1 (limite alto del range) e le soglie delle
    classi oltre il range fino a vmax (compreso)."""
    if vmax <= 1.0 + 1e-12:
        return None
    t = [0.0, 0.5, 1.0] + [x for x in (1.25, 1.5, 2.0, 2.5) if x < vmax - 1e-9] + [float(vmax)]
    return sorted(set(t))


def quota_oltre(table, cfg):
    """Per ogni indicatore del pericolo (cfg {indicatore: (peso, (lo, hi))} o {indicatore: {lo, hi}}) la quota di righe (zone o celle) con punteggio > 1, cioe valore
    oltre il limite alto del range. DataFrame (indicatore, n, n_oltre, quota_oltre, massimo_punteggio, cap_raggiunto)."""
    righe = []
    _, cap = stato()
    for k, v in cfg.items():
        if k not in table.columns:
            continue
        lo, hi = (v[1] if isinstance(v, (tuple, list)) else (v["lo"], v["hi"]))
        x = pd.to_numeric(table[k], errors="coerce").dropna()
        if x.empty:
            continue
        s = (x - lo) / (hi - lo)
        righe.append({"indicatore": k, "n": int(len(s)), "n_oltre": int((s > 1.0 + 1e-12).sum()), "quota_oltre": float((s > 1.0 + 1e-12).mean()),
                      "massimo_punteggio": float(s.max()), "cap_raggiunto": int((s >= cap - 1e-12).sum())})
    return pd.DataFrame(righe, columns=["indicatore", "n", "n_oltre", "quota_oltre", "massimo_punteggio", "cap_raggiunto"])


def avvisi_oltre(table, cfg, etichetta=None, unita="zone"):
    """Un avviso in italiano per ogni indicatore con valori oltre il limite alto del range (quota di zone o celle con punteggio > 1), con il suggerimento della calibrazione.
    etichetta: funzione nome -> testo (predefinita: nome tecnico). Lista vuota se nessun indicatore supera il range o se la scala oltre la saturazione e spenta."""
    oltre, cap = stato()
    q = quota_oltre(table, cfg)
    q = q[q["n_oltre"] > 0]
    avv = []
    for _, r in q.iterrows():
        nome = etichetta(r["indicatore"]) if etichetta else r["indicatore"]
        txt = f"{nome}: {r['n_oltre']} {unita} su {r['n']} ({100 * r['quota_oltre']:.0f} %) oltre il limite alto del range (punteggio massimo {r['massimo_punteggio']:.2f})"
        if oltre:
            txt += f"; il punteggio prosegue oltre 1 fino al tetto {cap:g}" + (f" (raggiunto in {int(r['cap_raggiunto'])})" if r["cap_raggiunto"] else "")
        else:
            txt += "; il punteggio e troncato a 1 (scala oltre la saturazione spenta)"
        txt += ". Se il range e stato scelto prima di vedere i dati, valuta la calibrazione dei range (opzionale, sezione 6b) o un limite alto piu elevato"
        avv.append(txt)
    return avv


def da_attrs(risk):
    """(oltre, cap) con cui e stato calcolato un rischio (risk.attrs['scala_pericolo']); se manca, quelli in uso."""
    a = getattr(risk, "attrs", {}).get("scala_pericolo")
    return (bool(a["oltre"]), float(a["cap"])) if a else stato()


def avvisi_periodi(tables, cfg, etichetta=None, unita="zone"):
    """avvisi_oltre per ciascun periodo (tables = {'storico': DataFrame, 'futuro': DataFrame}), con il periodo davanti."""
    out = []
    for sc, t in tables.items():
        out += [f"[{sc}] {a}" for a in avvisi_oltre(t, cfg, etichetta, unita)]
    return out


def descrizione():
    """Testo breve per il report: regola e tetto in uso."""
    oltre, cap = stato()
    if oltre:
        return (f"Scala del pericolo: punteggio dell'indicatore = max(0, (x − lo)/(hi − lo)), senza massimo oltre il limite alto del range ma con tetto tecnico {cap:g} (scelta di progetto, "
                "parametro avanzato PERICOLO_CAP); un valore oltre il range ha punteggio oltre 1 e fa crescere H e R. E, V e i punteggi di mobilità restano in [0, 1].")
    return "Scala del pericolo troncata a 1 oltre il limite alto del range (PERICOLO_OLTRE_SATURAZIONE = False)."
