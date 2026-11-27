"""Integrazione degli indici con il sole nel modulo di rischio EDH.

Dipende da edh_climate.py (E) ed edh_radiation.py (R) senza modificarli.
Flusso: raw fine (E.extract) + radiazione standard (R.extract_standard) -> indicatori orari con il sole
(Tmr, WBGT, UTCI) -> indicatori annuali -> unione in res['ind_h'/'ind_f'] -> rischio per zona con quota di
ombreggiamento per zona. Segnala sempre quali indicatori e pesi sono stati effettivamente usati.
"""
import warnings
import numpy as np
import pandas as pd
import xarray as xr
import geopandas as gpd
import edh_climate as E
import edh_radiation as R

SUN_HOURS_THR = {"utci_sun": [32, 38], "utci_shade_tmr": [32, 38], "wbgt_sun": [28, 31], "tmr_sun": [60, 70]}

# chiave combinata -> (indicatore al sole, indicatore all'ombra). L'ombra WBGT proviene da edh_climate (Tg ~ T).
BLEND_PAIRS = {
    "h_utci_ge32": ("h_utci_sun_ge32", "h_utci_shade_tmr_ge32"),
    "h_utci_ge38": ("h_utci_sun_ge38", "h_utci_shade_tmr_ge38"),
    "h_wbgt_ge28": ("h_wbgt_sun_ge28", "h_wbgt_shade_ge28"),
    "h_wbgt_ge31": ("h_wbgt_sun_ge31", "h_wbgt_shade_ge31"),
}

# RANGE E PESI SEGNAPOSTO: non calibrati su dati reali, da tarare sul sito prima di usare i risultati.
HAZARD_SUN_CFG = {
    "caldo_sole": {
        "h_utci_ge32": (0.25, (0, 900)), "h_utci_ge38": (0.15, (0, 300)),
        "h_wbgt_ge28": (0.20, (0, 400)), "h_wbgt_ge31": (0.10, (0, 100)),
        "tropical_nights": (0.15, (0, 60)), "heatwave_days": (0.15, (0, 40)),
    }
}


def needed_indicators(hazard_cfg):
    """Indicatori grezzi da leggere dai risultati per calcolare le chiavi di una configurazione."""
    need = []
    for k in hazard_cfg:
        need += list(BLEND_PAIRS[k]) if k in BLEND_PAIRS else [k]
    return list(dict.fromkeys(need))


def _shade_fraction(zones, shade_col, default, override):
    ids = zones["zone_id"].astype(str)
    if override is not None:
        s = pd.Series(float(override), index=ids)
    elif shade_col in zones.columns:
        s = pd.Series(zones[shade_col].astype(float).values / 100.0, index=ids)
        if s.isna().any():
            raise ValueError(f"Valori mancanti in '{shade_col}': completare le zone.")
    else:
        warnings.warn(f"Colonna '{shade_col}' assente: tutte le zone trattate con ombreggiamento {default:.0%}.")
        s = pd.Series(float(default), index=ids)
    if ((s < 0) | (s > 1)).any():
        raise ValueError(f"'{shade_col}' deve essere compreso tra 0 e 100 (%).")
    return s


def blend_tables(tables, s, keys):
    """(1 - s) * sole + s * ombra per ogni chiave con entrambe le componenti; ritorna (tabelle, chiavi_usate)."""
    out, used = {}, set(keys)
    for sc, tab in tables.items():
        t = tab.copy()
        sv = s.reindex(t.index)
        for k in keys:
            if k not in BLEND_PAIRS:
                continue
            a, b = BLEND_PAIRS[k]
            if a in t.columns and b in t.columns:
                t[k] = (1 - sv) * t[a] + sv * t[b]
            else:
                used.discard(k)
        out[sc] = t
    return out, used
