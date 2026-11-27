import datetime as dt
import warnings
import numpy as np
import pandas as pd

COVERAGE = {"ERA5": (1940, None), "historical": (1990, 2014), "SSP3-7.0": (2015, 2049), "control": (1990, 1999)}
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
PROVISIONAL_HEAT_WEIGHTS = {"h_utci_ge32": 0.25, "tropical_nights": 0.20, "heatwave_days": 0.20,
                            "h_wbgt_ge28": 0.15, "h_utci_ge38": 0.10, "h_wbgt_ge31": 0.10}

def last_complete_year(today=None):
    today = today or dt.date.today()
    return today.year - 1

def validate_window(source, y0, y1, today=None, coverage=None, warn_below=20):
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

def daylight_hours(lat, season=(6, 8), year=2001):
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
    cfg = {**STRUCTURAL_MAX, **(config or {})}
    if kind not in ("hours", "days"):
        raise ValueError("kind: 'hours' | 'days'")
    if cfg[kind] is not None:
        if cfg[kind] <= 0:
            raise ValueError("Il massimo imposto deve essere positivo")
        return float(cfg[kind])
    return daylight_hours(lat, cfg["season"]) if kind == "hours" else float(season_days(cfg["season"]))

def resolve_ranges(spec, lat, resolution="hourly", structural=None, ind_h=None, ind_f=None, overrides=None,
                   lo_q=0.05, hi_q=0.95, scope="both", min_samples=30):
    ranges, prov = {}, {}
    for k, s in spec.items():
        if overrides and k in overrides:
            lo, hi = overrides[k]
            ranges[k], prov[k] = (float(lo), float(hi)), "manuale"
        elif s["mode"] == "absolute":
            if "hi" in s:
                lo, hi, how = s.get("lo", 0.0), s["hi"], "assoluto"
            else:
                kind = "days" if (s["kind"] == "days" or resolution == "daily") else "hours"
                lo, hi = 0.0, structural_max(kind, lat, structural)
                how = f"assoluto strutturale: {kind}"
            ranges[k], prov[k] = (float(lo), float(hi)), how
        else:
            raise ValueError("test: relativi non inclusi in questa copia ridotta")
    return ranges, prov

def heat_cfg(ranges, weights=None):
    weights = weights or PROVISIONAL_HEAT_WEIGHTS
    missing = sorted(set(weights) - set(ranges))
    if missing:
        raise ValueError(f"Range mancanti per: {missing}")
    tw = sum(weights.values())
    return {k: (w / tw, tuple(ranges[k])) for k, w in weights.items()}
