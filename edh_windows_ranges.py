# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Finestre di analisi (anni solari completi) e range di normalizzazione assoluti/relativi per il rischio EDH.

I massimi 'strutturali' (giorni e ore della stagione calda) sono parametri configurabili, non valori climatici:
si modificano in STRUCTURAL_MAX o passando un dizionario a resolve_ranges. Nessun valore e tarato su dati reali.
"""
import datetime as dt
import warnings
import numpy as np
import pandas as pd

# Copertura per sorgente (anni solari). I valori sono quelli noti dal lavoro precedente (modello) e vanno VERIFICATI
# con i metadati del dataset effettivo. ERA5: fine = ultimo anno solare concluso; inizio da verificare su EDH.
COVERAGE = {"ERA5": (1940, None), "historical": (1990, 2014), "SSP3-7.0": (2015, 2049), "control": (1990, 1999)}

# Stagione calda (mesi inclusi) e massimi strutturali; None = calcolato dal sito, numero = valore imposto.
STRUCTURAL_MAX = {"season": (6, 8), "days": None, "hours": None}

RANGE_SPEC = {
    "h_utci_ge32": {"mode": "absolute", "kind": "hours"},
    "h_utci_ge38": {"mode": "absolute", "kind": "hours"},
    "h_wbgt_ge28": {"mode": "absolute", "kind": "hours"},
    "h_wbgt_ge31": {"mode": "absolute", "kind": "hours"},
    "tropical_nights": {"mode": "absolute", "kind": "days"},
    "heatwave_days": {"mode": "absolute", "kind": "days"},
    "wind_max": {"mode": "absolute", "lo": 8.0, "hi": 30.0, "note": "valori ereditati da edh_climate, non verificati"},
    "rx1day": {"mode": "relative", "direction": 1},
    "rx5day": {"mode": "relative", "direction": 1},
    "heavy_rain_days": {"mode": "relative", "direction": 1},
    "cdd_dry": {"mode": "relative", "direction": 1},
    "prcptot": {"mode": "relative", "direction": -1},
}

# Pesi provvisori del pericolo caldo (giudizio motivato dalla letteratura, NON da dati calcolati): da rivedere con dati reali.
PROVISIONAL_HEAT_WEIGHTS = {"h_utci_ge32": 0.25, "tropical_nights": 0.20, "heatwave_days": 0.20,
                            "h_wbgt_ge28": 0.15, "h_utci_ge38": 0.10, "h_wbgt_ge31": 0.10}


def last_complete_year(today=None):
    """Ultimo anno solare concluso alla data indicata (oggi se omessa)."""
    today = today or dt.date.today()
    return today.year - 1


def validate_window(source, y0, y1, today=None, coverage=None, warn_below=20):
    """Intervallo di anni interi [y0, y1] per una sorgente. Ritorna start/end ISO. Errore se non valido."""
    cov = coverage or COVERAGE
    if source not in cov:
        raise ValueError(f"Sorgente sconosciuta '{source}'. Disponibili: {sorted(cov)}")
    for name, v in (("anno iniziale", y0), ("anno finale", y1)):
        if isinstance(v, bool) or not isinstance(v, (int, np.integer)):
            raise ValueError(f"{name} deve essere un intero (anno solare), ricevuto {v!r}")
    if y0 > y1:
        raise ValueError(f"Anno iniziale {y0} successivo all'anno finale {y1}")
    lo, hi = cov[source]
    hi = last_complete_year(today) if hi is None else hi
    if lo is not None and y0 < lo:
        raise ValueError(f"{source}: anno iniziale {y0} prima dell'inizio dei dati ({lo})")
    if y1 > hi:
        raise ValueError(f"{source}: anno finale {y1} oltre l'ultimo anno disponibile/concluso ({hi})")
    n = int(y1 - y0 + 1)
    if n < warn_below:
        warnings.warn(f"Finestra di soli {n} anni (< {warn_below}): variabilita interannuale poco campionata")
    return {"source": source, "start": f"{y0}-01-01", "end": f"{y1}-12-31", "years": n}


def expected_steps(year, freq="h", calendar="standard"):
    """Numero atteso di passi in un anno per frequenza oraria ('h') o giornaliera ('D') e calendario."""
    if calendar in ("standard", "gregorian", "proleptic_gregorian"):
        days = 366 if (year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)) else 365
    elif calendar in ("noleap", "365_day"):
        days = 365
    elif calendar == "360_day":
        days = 360
    else:
        raise ValueError(f"Calendario non supportato: {calendar}")
    if freq not in ("h", "D"):
        raise ValueError("freq: 'h' o 'D'")
    return days * (24 if freq == "h" else 1)


def check_complete_years(times, y0, y1, freq="h", calendar="standard"):
    """Verifica che ogni anno in [y0, y1] abbia esattamente i passi attesi (nessun buco, nessun duplicato)."""
    years = np.array([t.year for t in times])
    bad = {}
    counts = {}
    for y in range(y0, y1 + 1):
        n, exp = int((years == y).sum()), expected_steps(y, freq, calendar)
        counts[y] = n
        if n != exp:
            bad[y] = (n, exp)
    out_of_range = sorted(set(years.tolist()) - set(range(y0, y1 + 1)))
    if bad:
        raise ValueError("Anni incompleti (osservati, attesi): " + ", ".join(f"{y}: {a}/{b}" for y, (a, b) in bad.items()))
    if out_of_range:
        warnings.warn(f"Dati anche fuori finestra: anni {out_of_range[:5]}")
    return counts


def daylight_hours(lat, season=(6, 8), year=2001):
    """Ore diurne geometriche (senza rifrazione) nei mesi della stagione, per latitudine (gradi). Anno non bisestile."""
    if not -90 <= lat <= 90:
        raise ValueError("Latitudine fuori intervallo")
    m0, m1 = season
    days = pd.date_range(f"{year}-{m0:02d}-01", pd.Timestamp(f"{year}-{m1:02d}-01") + pd.offsets.MonthEnd(0), freq="D")
    g = 2 * np.pi * (days.dayofyear.to_numpy() - 1) / 365
    dec = (0.006918 - 0.399912 * np.cos(g) + 0.070257 * np.sin(g) - 0.006758 * np.cos(2 * g)
           + 0.000907 * np.sin(2 * g) - 0.002697 * np.cos(3 * g) + 0.00148 * np.sin(3 * g))
    x = np.clip(-np.tan(np.deg2rad(lat)) * np.tan(dec), -1, 1)
    return float((24 / np.pi * np.arccos(x)).sum())


def season_days(season=(6, 8), year=2001):
    m0, m1 = season
    return int(len(pd.date_range(f"{year}-{m0:02d}-01", pd.Timestamp(f"{year}-{m1:02d}-01") + pd.offsets.MonthEnd(0), freq="D")))


def structural_max(kind, lat, config=None):
    """Massimo strutturale per 'hours' (ore diurne della stagione) o 'days' (giorni/notti della stagione). Un numero in config lo impone."""
    cfg = {**STRUCTURAL_MAX, **(config or {})}
    if kind not in ("hours", "days"):
        raise ValueError("kind: 'hours' | 'days'")
    if cfg[kind] is not None:
        if cfg[kind] <= 0:
            raise ValueError("Il massimo imposto deve essere positivo")
        return float(cfg[kind])
    return daylight_hours(lat, cfg["season"]) if kind == "hours" else float(season_days(cfg["season"]))


def _relative(ind_h, ind_f, key, direction, lo_q, hi_q, scope, min_samples):
    parts = []
    if scope in ("both", "hist"):
        parts.append(np.asarray(ind_h[key].values, float).ravel())
    if scope in ("both", "fut"):
        parts.append(np.asarray(ind_f[key].values, float).ravel())
    a = np.concatenate(parts)
    a = a[np.isfinite(a)]
    if a.size == 0:
        raise ValueError(f"'{key}': nessun valore finito")
    if a.size < min_samples:
        warnings.warn(f"{key}: solo {a.size} valori (< {min_samples}): percentili poco affidabili")
    lo, hi = float(np.quantile(a, lo_q)), float(np.quantile(a, hi_q))
    return ((lo, hi) if direction > 0 else (hi, lo)), int(a.size)


def resolve_ranges(spec, lat, resolution="hourly", structural=None, ind_h=None, ind_f=None, overrides=None,
                   lo_q=0.05, hi_q=0.95, scope="both", min_samples=30):
    """Range (basso, alto) per indicatore + provenienza. Assoluti dove la specifica lo prevede, altrimenti percentili
    del campione (richiede ind_h/ind_f). overrides {indicatore: (basso, alto)} ha la precedenza. resolution='daily' usa giorni al posto di ore."""
    if resolution not in ("hourly", "daily"):
        raise ValueError("resolution: hourly | daily")
    ranges, prov, skipped = {}, {}, []
    for k, s in spec.items():
        if overrides and k in overrides:
            lo, hi = overrides[k]
            ranges[k], prov[k] = (float(lo), float(hi)), "manuale"
        elif s["mode"] == "absolute":
            if "hi" in s:
                lo, hi, how = s.get("lo", 0.0), s["hi"], "assoluto" + (f" ({s['note']})" if "note" in s else "")
            else:
                kind = "days" if (s["kind"] == "days" or resolution == "daily") else "hours"
                lo, hi = 0.0, structural_max(kind, lat, structural)
                how = f"assoluto strutturale: {kind} della stagione {(structural or STRUCTURAL_MAX).get('season', STRUCTURAL_MAX['season'])}"
            ranges[k], prov[k] = (float(lo), float(hi)), how
        else:
            if ind_h is None or ind_f is None:
                raise ValueError(f"'{k}' richiede un range relativo: passare ind_h e ind_f (o un override)")
            (lo, hi), n = _relative(ind_h, ind_f, k, s.get("direction", 1), lo_q, hi_q, scope, min_samples)
            if abs(hi - lo) <= 1e-9:
                skipped.append(k)
                continue
            ranges[k], prov[k] = (lo, hi), f"relativo: percentili {lo_q:.0%}-{hi_q:.0%} su {n} valori ({scope})"
        if abs(ranges[k][1] - ranges[k][0]) <= 1e-9:
            raise ValueError(f"Range degenere per '{k}': {ranges[k]}")
    if skipped:
        warnings.warn(f"Distribuzione degenere, indicatori esclusi: {skipped}")
    return ranges, prov


def heat_cfg(ranges, weights=None):
    """Configurazione {indicatore: (peso, (basso, alto))} per il pericolo 'caldo_sole' di edh_risk_sun (pesi normalizzati)."""
    weights = weights or PROVISIONAL_HEAT_WEIGHTS
    missing = sorted(set(weights) - set(ranges))
    if missing:
        raise ValueError(f"Range mancanti per: {missing}")
    if any(w < 0 for w in weights.values()) or sum(weights.values()) <= 0:
        raise ValueError("Pesi non validi")
    tw = sum(weights.values())
    return {k: (w / tw, tuple(ranges[k])) for k, w in weights.items()}
