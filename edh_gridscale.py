# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Scala dei colori comune a storico e futuro nella mappa interattiva per cella (edh_gridmap, sezione 7b).

Senza questo modulo la mappa calcola minimo e massimo della scala solo sulla combinazione variabile/periodo/statistica mostrata, quindi storico e futuro hanno scale diverse
e non si confrontano a colpo d'occhio. Con apply() i limiti si calcolano per ogni variabile sull'unione dei valori dei periodi da confrontare:
- "periodi" (predefinito): storico e futuro della STESSA statistica hanno gli stessi minimo e massimo (e la stessa tavolozza);
- "periodi_e_statistiche": anche le quattro statistiche (minimo, massimo, mediana, media) condividono la scala; confrontabili tra loro, ma i colori si comprimono perche i loro
  intervalli sono molto diversi;
- "singola": comportamento originale (una scala per ogni mappa).
La differenza (futuro meno storico) mantiene la scala simmetrica attorno a zero, calcolata sulla propria mappa. I valori nei file GeoJSON e CSV non cambiano; la legenda dice
quale scala e usata. edh_gridmap non viene riscritto: apply() avvolge make_stat_map_html e modifica il codice JavaScript della pagina con sostituzioni di testo controllate (se un punto di
aggancio manca solleva ValueError invece di produrre una mappa diversa da quella attesa). Non provato in un browser reale ne con dati EDH reali.
"""
import json

import numpy as np

import edh_gridmap as G

SCALE_MODES = ("singola", "periodi", "periodi_e_statistiche")
SCALE_NOTES = {
    "periodi": "Scala comune a storico e futuro (stessa statistica)",
    "periodi_e_statistiche": "Scala comune a storico, futuro e alle quattro statistiche",
}
DIFF_NOTE = "Scala simmetrica attorno a zero"

_ANCHOR_SEL = "  var sel = {v: DEF.v, p: DEF.p, s: DEF.s}, arr = [], lo = 0, hi = 1, pal = SEQ;"
_ANCHOR_RANGE = "    if (hi === lo) { hi = lo + 1e-9; }\n  }\n  function style"
_ANCHOR_REFRESH = "  function refresh() { recompute(); cells.setStyle(style); drawLegend(); }"

_state = {"mode": "periodi", "orig": None}


def _finite(a):
    a = np.asarray(a, dtype=float).ravel()
    return a[np.isfinite(a)]


def scale_ranges(cs, mode="periodi", ndigits=4):
    """Limiti [basso, alto] della scala per ogni variabile, periodo e statistica: {variabile: {periodo: {statistica: [lo, hi]}}}.
    cs e il risultato di edh_gridmap.cell_stats. Periodi senza valori finiti: (0, 1). Limiti uguali: alto = basso + 1e-9. Differenza: simmetrica attorno a zero."""
    if mode not in SCALE_MODES:
        raise ValueError(f"mode: {mode!r} non valido; usare uno tra {SCALE_MODES}")
    out = {}
    for key, _, _ in cs["vars"]:
        d = cs["data"][key]
        out[key] = {}
        for p in G.PERIODS:
            out[key][p] = {}
            for s in G.STATS:
                if p == "differenza" or mode == "singola":
                    arrs = [d[p][s]]
                else:
                    stats = G.STATS if mode == "periodi_e_statistiche" else (s,)
                    arrs = [d[q][t] for q in ("storico", "futuro") for t in stats]
                v = np.concatenate([_finite(a) for a in arrs])
                lo, hi = (round(float(v.min()), ndigits), round(float(v.max()), ndigits)) if v.size else (0.0, 1.0)
                if p == "differenza":
                    m = max(abs(lo), abs(hi))
                    lo, hi = -m, m
                if hi == lo:
                    hi = lo + 1e-9
                out[key][p][s] = [lo, hi]
    return out


def scale_notes(mode):
    """Testi della legenda per periodo (vuoto con 'singola')."""
    if mode == "singola":
        return {}
    return {"storico": SCALE_NOTES[mode], "futuro": SCALE_NOTES[mode], "differenza": DIFF_NOTE}


def _replace_once(html, old, new, nome):
    if html.count(old) != 1:
        raise ValueError(f"edh_gridscale: punto di aggancio '{nome}' non trovato esattamente una volta ({html.count(old)}): edh_gridmap e cambiato?")
    return html.replace(old, new)


def patch_html(html, cs, mode="periodi"):
    """Applica la scala comune alla pagina HTML prodotta da edh_gridmap.make_stat_map_html. Con mode 'singola' ritorna la pagina invariata."""
    if mode not in SCALE_MODES:
        raise ValueError(f"mode: {mode!r} non valido; usare uno tra {SCALE_MODES}")
    if mode == "singola":
        return html
    data = json.dumps({"range": scale_ranges(cs, mode), "notes": scale_notes(mode)}, allow_nan=False)
    html = _replace_once(html, _ANCHOR_SEL, f"  var SCALE = {data};\n  DATA.range = SCALE.range; DATA.scale_notes = SCALE.notes;\n" + _ANCHOR_SEL, "stato iniziale")
    html = _replace_once(
        html, _ANCHOR_RANGE,
        "    var rg = DATA.range && DATA.range[sel.v] && DATA.range[sel.v][sel.p] && DATA.range[sel.v][sel.p][sel.s];\n"
        "    if (rg) { lo = rg[0]; hi = rg[1]; }\n" + _ANCHOR_RANGE, "limiti della scala")
    html = _replace_once(
        html, _ANCHOR_REFRESH,
        "  function noteLegend() { var n = DATA.scale_notes && DATA.scale_notes[sel.p]; if (n) { legend._div.innerHTML += \"<div style='font-size:11px;color:#555;margin-top:3px'>\" + n + \"</div>\"; } }\n"
        "  function refresh() { recompute(); cells.setStyle(style); drawLegend(); noteLegend(); }", "aggiornamento")
    return html


def apply(mode="periodi"):
    """Attiva la scala comune in edh_gridmap.make_stat_map_html (e quindi save_stat_map). Chiamabile piu volte: aggiorna solo la modalita.
    Ritorna True se ha installato il gancio, False se era gia installato."""
    if mode not in SCALE_MODES:
        raise ValueError(f"mode: {mode!r} non valido; usare uno tra {SCALE_MODES}")
    _state["mode"] = mode
    if _state["orig"] is not None and G.make_stat_map_html is _wrapped:
        return False
    _state["orig"] = G.make_stat_map_html
    G.make_stat_map_html = _wrapped
    return True


def restore():
    """Ripristina edh_gridmap.make_stat_map_html originale."""
    if _state["orig"] is not None and G.make_stat_map_html is _wrapped:
        G.make_stat_map_html = _state["orig"]
    _state["orig"] = None


def _wrapped(cs, *args, **kwargs):
    return patch_html(_state["orig"](cs, *args, **kwargs), cs, _state["mode"])
