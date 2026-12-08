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
import edh_raw as RAW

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


def _check_valid(f, d_t, year, min_frac=0.99):
    for name, arr in (("ghi", f["ghi"]), ("ld", f["ld"]), ("tmr_sun", d_t)):
        frac = float(np.isfinite(arr).mean())
        if frac < min_frac:
            raise ValueError(f"Anno {year}: {name} valido solo nel {100 * frac:.1f}% delle ore/celle "
                             f"(minimo {100 * min_frac:.0f}%): dati di radiazione incompleti o tempi non allineati.")


def compute_sun_indicators(raw, rad_raw, thr_hours=None, with_utci=False, offset_min=None, svf_shade=0.5,
                           kind="climate_dt", min_valid_frac=0.99):
    """Indicatori annuali con il sole, anno per anno (limita la memoria).

    raw: estrazione fine (E.extract); rad_raw: estrazione 'standard' (R.extract_standard).
    offset_min: None = automatico per tipo di dato (Climate DT: R.OFFSET_CLIMATE_DT = +30; ERA5: R.OFFSET_ERA5 = -30).
    Ritorna un Dataset (year, latitude, longitude | site). with_utci=False salta UTCI (richiede pythermalcomfort ed e costoso).
    Ore con radiazione mancante NON vengono contate come 'non sopra soglia': se mancano troppi dati, errore.
    """
    if offset_min is None:
        offset_min = R.OFFSET_CLIMATE_DT if kind == "climate_dt" else R.OFFSET_ERA5
    thr_hours = thr_hours or {k: v for k, v in SUN_HOURS_THR.items() if with_utci or "utci" not in k}
    out = []
    for y, g in RAW.per_anno(raw):
        t0, t1 = pd.Timestamp(g.time.values[0]), pd.Timestamp(g.time.values[-1])
        rs = rad_raw.sel(time=slice(t0 - pd.Timedelta("2h"), t1 + pd.Timedelta("2h")))
        if rs.sizes.get("time", 0) == 0:
            raise ValueError(f"Anno {y}: nessun dato di radiazione nel periodo richiesto.")
        f = R.radiation_fields(R.to_fine_grid(rs, g), kind)
        d = R.add_sun_indices(E.compute_bio(E.derive(g)), f, offset_min, with_utci, svf_shade)
        _check_valid(f, d["tmr_sun"], y, min_valid_frac)
        out.append(R.sun_indicators(d, thr_hours))
    return xr.concat(out, dim="year")


def merge_sun(res, ind_sun_h, ind_sun_f):
    """Copia di res con gli indicatori con il sole uniti a quelli standard. Allineamento ESATTO (nessun NaN silenzioso)."""
    new = dict(res)
    for key, sun in (("ind_h", ind_sun_h), ("ind_f", ind_sun_f)):
        dup = set(res[key].data_vars) & set(sun.data_vars)
        if dup:
            raise ValueError(f"Indicatori gia presenti in res['{key}']: {sorted(dup)}")
        try:
            new[key] = xr.merge([res[key], sun], join="exact")
        except ValueError as e:
            raise ValueError(f"Griglia o anni di '{key}' non coincidono con gli indicatori con il sole: {e}")
    return new


def run_sun_analysis(gdf, res, token=None, cache_dir="/content/edh_cache", with_utci=False, offset_min=None,
                     svf_shade=0.5, ds_std_hist=None, ds_std_fut=None):
    """Estrae la radiazione standard per le finestre di res, calcola gli indicatori con il sole e li unisce a res.
    offset_min=None: +30 min (Climate DT).
    NON TESTATA su dati EDH reali: richiede token e dataset 'standard' accessibili."""
    (h0, h1), (f0, f1) = res["windows"]
    rad_h, _ = R.extract_standard("historical", gdf, f"{h0}-01-01", f"{h1}-12-31", token=token, cache_dir=cache_dir, ds=ds_std_hist)
    rad_f, _ = R.extract_standard("SSP3-7.0", gdf, f"{f0}-01-01", f"{f1}-12-31", token=token, cache_dir=cache_dir, ds=ds_std_fut)
    kw = dict(with_utci=with_utci, offset_min=offset_min, svf_shade=svf_shade)
    out = merge_sun(res, compute_sun_indicators(res["raw_h"], rad_h, **kw), compute_sun_indicators(res["raw_f"], rad_f, **kw))
    out["radiazione_risoluzione"] = R.dichiarazione_risoluzione(rad_h, RAW.primo_anno(res["raw_h"]))   # risoluzione nativa e ricampionamento dichiarati (AC-09)
    return out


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


def compute_risk_sun(zones, res, hazard="caldo_sole", hazard_cfg=None, ev_cfg=None, method="geometric", ev_norm="minmax",
                     shade_col="ombra_pct", shade_default=0.0, shade_override=None):
    """Rischio caldo con indici al sole/ombra. Interpretazione di ombra_pct (0-100): quota media di tempo/spazio in ombra;
    la pericolosita di zona e la combinazione lineare delle ore sopra soglia al sole e all'ombra (non un modello di ombreggiamento).
    Gli indicatori mancanti vengono esclusi con avviso e i pesi rinormalizzati: vedi risk.attrs['hazard_used']."""
    hazard_cfg = hazard_cfg or HAZARD_SUN_CFG
    ev_cfg = ev_cfg or E.EV_CFG
    hz = hazard_cfg[hazard]
    tables = E.prepare_hazard_tables(zones, res["ind_h"], res["ind_f"], res["windows"], needed_indicators(hz))
    s = _shade_fraction(zones, shade_col, shade_default, shade_override)
    tables, used = blend_tables(tables, s, list(hz))
    present = [k for k in hz if k in used and all(k in t.columns for t in tables.values())]
    missing = [k for k in hz if k not in present]
    if not present:
        raise ValueError(f"Nessun indicatore disponibile per '{hazard}'. Mancanti: {missing}")
    if missing:
        warnings.warn(f"Indicatori non disponibili, esclusi e pesi rinormalizzati: {missing}")
    tw = sum(hz[k][0] for k in present)
    used_w = {k: round(hz[k][0] / tw, 4) for k in present}
    sc = E._score(zones.set_index("zone_id"), tables, hz, ev_cfg, method, ev_norm)
    det = tables["storico"].add_prefix("storico_").join(tables["futuro"].add_prefix("futuro_"))
    out = zones.set_index("zone_id")[["geometry"]].join(sc).join(det)
    out["hazard"] = hazard
    out["ombra_frac"] = s.reindex(out.index).values
    out = gpd.GeoDataFrame(out.reset_index(), geometry="geometry", crs=zones.crs)
    out.attrs["tables"] = tables
    out.attrs["hazard_used"] = used_w
    out.attrs["hazard_missing"] = missing
    return out


def shade_scenarios(zones, res, fractions=(0.0, 0.5, 1.0), **kw):
    """R_futuro per zona con ombreggiamento uniforme (0 = sole pieno, 1 = ombra): mostra il campo di variazione dovuto all'ombra."""
    cols = {}
    for fr in fractions:
        r = compute_risk_sun(zones, res, shade_override=fr, **kw)
        cols[f"R_futuro_ombra{int(round(fr * 100))}"] = r.set_index("zone_id")["R_futuro"]
    return pd.DataFrame(cols)


def sensitivity_sun(zones, risk, hazard="caldo_sole", hazard_cfg=None, **kw):
    """Monte Carlo sui pesi (E.sensitivity) usando le tabelle gia miscelate in risk.attrs['tables']."""
    return E.sensitivity(zones, risk, hazard=hazard, hazard_cfg=hazard_cfg or HAZARD_SUN_CFG, **kw)
