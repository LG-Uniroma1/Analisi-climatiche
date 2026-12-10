# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Grafici CMCC coerenti con i dati del notebook: le serie si costruiscono dai dati gia scaricati dalla pipeline (finestre storico e futuro), senza nuovi download.

Problema: la sezione 10 estraeva 1990-2014 e 2015-2049 (60 anni) mentre la pipeline usa due finestre (per esempio 1995-2014 e 2030-2049). Gli anni in piu, da scaricare,
rendevano la sezione lentissima e i grafici lunghi (trend, warming stripes) non coincidevano con i periodi di confronto delle altre sezioni.
series_from_climate(clim) costruisce le serie orarie da clim['raw_h'] e clim['raw_f'] (gia in memoria) con la stessa maschera di celle: l'intervallo dei grafici e quindi dal minimo al
massimo delle due finestre di confronto, e le etichette dei periodi sono clim['windows'].
Con due finestre separate (anni intermedi non presenti) le funzioni originali di edh_cmcc si comportano male: (1) le warming stripes dipingono gli anni mancanti con il colore della classe
piu alta (resample produce NaN e BoundaryNorm li assegna all'ultima classe); (2) le serie annuali uniscono l'ultimo anno della prima finestra al primo della seconda con un segmento retto.
apply() sostituisce in edh_cmcc stripes_values (anni mancanti non disegnati), plot_annual_max e plot_apparent (linea interrotta negli anni mancanti; il trend resta calcolato sugli anni presenti
e disegnato su tutto l'intervallo). Con dati continui il risultato e identico agli originali. Gli altri grafici non cambiano. Provato con dati sintetici, non con dati EDH reali.
"""
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.ticker import MultipleLocator

import edh_cmcc as C

_ORIG = {}


def window_years(raw):
    """(primo anno, ultimo anno) coperti da una estrazione grezza."""
    import edh_raw as RAW
    return RAW.anni_coperti(raw)


def series_from_climate(clim):
    """Serie orarie per run_cmcc dai dati gia scaricati dalla pipeline (clim = out['climate']): nessun download. ValueError se mancano raw_h, raw_f o la maschera."""
    for k in ("raw_h", "raw_f"):
        if clim.get(k) is None:
            raise ValueError(f"clim['{k}'] mancante: la pipeline non ha conservato i dati orari. Riesegui la sezione 6 oppure usa la serie continua (scarica gli anni mancanti).")
    (h0, h1), (f0, f1) = clim["windows"]
    for nome, raw, w in (("storico", clim["raw_h"], (h0, h1)), ("futuro", clim["raw_f"], (f0, f1))):
        a, b = window_years(raw)
        if (a, b) != (int(w[0]), int(w[1])):
            warnings.warn(f"Dati {nome}: anni {a}-{b} diversi dalla finestra {w[0]}-{w[1]}: i grafici seguono i dati presenti.")
    return C.build_series([clim["raw_h"], clim["raw_f"]], clim.get("mask"))


def stripes_values(s):
    """Come edh_cmcc.stripes_values ma gli anni senza dati non compaiono (niente classe massima)."""
    ann = s.resample("YE").mean().dropna()
    years = ann.index.year.tolist()
    y0 = years[0]
    norm = ann[(ann.index.year >= y0) & (ann.index.year <= y0 + 9)]
    clim = ann[(ann.index.year >= y0 + 10)].mean()
    return years, ((ann - clim) / (norm.std() * 3.0)).to_numpy(), (y0, y0 + 9)


def _full_years(m):
    """(anni da primo a ultimo, valori con NaN dove manca l'anno): matplotlib interrompe la linea sui NaN."""
    yrs = m.index.year.to_numpy()
    yf = np.arange(yrs.min(), yrs.max() + 1)
    return yf, pd.Series(m.values, index=yrs).reindex(yf).to_numpy(float)


def plot_annual_max(series_by_scen, classes, label, location, outdir, size=C.FONT_SIZE, pos=C.LEGEND_POS, key="annual"):
    """Come edh_cmcc.plot_annual_max, con la linea interrotta negli anni mancanti."""
    C.set_style(size); f = C.fs(size)
    import matplotlib.pyplot as plt
    pal = {0: ("#00A6A6", "#007A7A"), 1: ("#FF4D6D", "#C1121F")}
    mx = {k: v.resample("YE").max().dropna() for k, v in series_by_scen.items()}
    top = max(float(m.max()) for m in mx.values()); yup = max(top + 2, classes[-1][0] + 2)
    fig, ax = plt.subplots(figsize=(12, 8))
    for (lo, hi, lab), c, a in zip(classes, C.BAND_COLORS, C.BAND_ALPHA):
        rng = f"{lo:g}–{hi:g}" if np.isfinite(hi) else f"≥ {lo:g}"
        ax.axhspan(lo, min(hi, yup), color=c, alpha=a, label=f"{lab} ({rng} °C)")
    slopes = {}
    for i, (name, m) in enumerate(mx.items()):
        c1, c2 = pal[min(i, 1)] if len(mx) > 1 else pal[1]
        k, b = C._trend(m); slopes[name] = k
        yf, vf = _full_years(m)
        ax.plot(yf, vf, label=f"{name} massimo annuo", color=c1, alpha=0.8, ls="-", lw=1.8)
        ax.plot(yf, k * yf + b, label=f"Trend {name} ({k:+.3f} °C/anno)", color=c2, ls="-.", lw=2.4)
    miny = min(m.index.year.min() for m in mx.values()); maxy = max(m.index.year.max() for m in mx.values())
    ax.set_title(f"Andamento indice {label} — {location} {miny}–{maxy}\nMassimi annuali, trend lineari e fasce di rischio", fontsize=f["titolo"], fontweight="bold", pad=15)
    ax.set_xlabel("Anno", fontsize=f["label"]); ax.set_ylabel(f"Indice {label} [°C]", fontsize=f["label"])
    ax.grid(True, linestyle=":", alpha=0.6); ax.set_ylim(top=yup)
    ax.set_xlim(min(1980, miny - 1), max(2070, maxy)); ax.xaxis.set_major_locator(MultipleLocator(10)); ax.tick_params(axis="both", labelsize=f["tick"])
    leg = C._legend(ax, pos, f["legenda"])
    fig.tight_layout()
    return C.save(fig, Path(outdir) / "Grafici" / f"{key}_massimi_annui_trend", extra=(leg,)), slopes


def plot_apparent(series_by_scen, location, outdir, size=C.FONT_SIZE, pos=C.LEGEND_POS):
    """Come edh_cmcc.plot_apparent, con la linea interrotta negli anni mancanti."""
    C.set_style(size); f = C.fs(size)
    import matplotlib.pyplot as plt
    mx = {k: v.resample("YE").max().dropna() for k, v in series_by_scen.items()}
    fig, ax = plt.subplots(figsize=(12, 7))
    for i, (name, m) in enumerate(mx.items()):
        k, b = C._trend(m); c = ("limegreen", "salmon")[min(i, 1)] if len(mx) > 1 else "salmon"
        yf, vf = _full_years(m)
        ax.plot(yf, vf, label=f"{name} — massima annuale", color=c, alpha=0.8, lw=1.8)
        ax.plot(yf, k * yf + b, label=f"Trend {name} ({k:+.3f} °C/anno)", color=c, ls="-.", lw=2.4)
    miny = min(m.index.year.min() for m in mx.values()); maxy = max(m.index.year.max() for m in mx.values())
    ax.set_title(f"{location}: temperatura apparente — massimi annuali e trend", fontsize=f["titolo"], fontweight="bold", pad=15)
    ax.set_xlabel("Anno", fontsize=f["label"]); ax.set_ylabel("Temperatura apparente [°C]", fontsize=f["label"]); ax.grid(True, linestyle=":", alpha=0.6)
    ax.set_xlim(min(1980, miny - 1), max(2070, maxy)); ax.xaxis.set_major_locator(MultipleLocator(10)); ax.tick_params(axis="both", labelsize=f["tick"])
    leg = C._legend(ax, pos, f["legenda"], below=(0.5, -0.15)); fig.tight_layout()
    return C.save(fig, Path(outdir) / "Grafici" / "temperatura_apparente_massimi_trend", extra=(leg,))


_REPL = {"stripes_values": stripes_values, "plot_annual_max": plot_annual_max, "plot_apparent": plot_apparent}


def apply():
    """Sostituisce in edh_cmcc le tre funzioni (richiamabile piu volte). Ritorna True se installate ora."""
    if _ORIG:
        return False
    for nome, nuova in _REPL.items():
        _ORIG[nome] = getattr(C, nome)
        setattr(C, nome, nuova)
    return True


def restore():
    for nome, vecchia in list(_ORIG.items()):
        setattr(C, nome, vecchia)
    _ORIG.clear()
    return True
