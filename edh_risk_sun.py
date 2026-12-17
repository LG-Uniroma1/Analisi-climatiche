# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Integrazione degli indici con il sole nel modulo di rischio EDH.

Dipende da edh_climate.py (E) ed edh_radiation.py (R) senza modificarli.
Flusso: raw fine (E.extract) + radiazione standard (R.extract_standard) -> indicatori orari con il sole
(Tmr, WBGT, UTCI) -> indicatori annuali -> unione in res['ind_h'/'ind_f'] -> indicatori sole/ombra per zona miscelati con la quota di
ombreggiamento (blend_tables; il rischio e in edh_rischio_sottoindici). Le funzioni del vecchio rischio a pericolo unico (compute_risk_sun, shade_scenarios, sensitivity_sun,
HAZARD_SUN_CFG) sono state rimosse il 10/12/2026.
"""
import warnings
import numpy as np
import pandas as pd
import xarray as xr
import edh_climate as E
import edh_radiation as R
import edh_raw as RAW
import edh_performance as PF

SUN_HOURS_THR = {"utci_sun": [32, 38], "utci_shade_tmr": [32, 38], "wbgt_sun": [28, 31], "tmr_sun": [55, 60]}

# chiave combinata -> (indicatore al sole, indicatore all'ombra). L'ombra WBGT proviene da edh_climate (Tg ~ T).
BLEND_PAIRS = {
    "h_utci_ge32": ("h_utci_sun_ge32", "h_utci_shade_tmr_ge32"),
    "h_utci_ge38": ("h_utci_sun_ge38", "h_utci_shade_tmr_ge38"),
    "h_wbgt_ge28": ("h_wbgt_sun_ge28", "h_wbgt_shade_ge28"),
    "h_wbgt_ge31": ("h_wbgt_sun_ge31", "h_wbgt_shade_ge31"),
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
                           kind="climate_dt", min_valid_frac=0.99, coppie=None, memoria_mb=400.0, albedo_zona=None):
    """Indicatori annuali con il sole, anno per anno (limita la memoria).

    raw: estrazione fine (E.extract); rad_raw: estrazione 'standard' (R.extract_standard).
    offset_min: None = automatico per tipo di dato (Climate DT: R.OFFSET_CLIMATE_DT = +30; ERA5: R.OFFSET_ERA5 = -30).
    Ritorna un Dataset (year, latitude, longitude | site). with_utci=False salta UTCI (richiede pythermalcomfort ed e costoso).
    Ore con radiazione mancante NON vengono contate come 'non sopra soglia': se mancano troppi dati, errore.
    coppie (facoltativo): DataFrame delle coppie zona-cella di edh_quota_serie con delta_k_usata: invece della griglia si calcola per coppia, con t2m e d2m della
    cella spostati di DT (la radiazione non e corretta per la quota); il risultato ha dimensioni (year, coppia), a lotti di coppie per la memoria.
    albedo_zona (facoltativo, dict zone_id -> albedo 0-1, da edh_albedo.prepara_zone): solo con `coppie`, la radiazione riflessa dal suolo diventa albedo_zona x GHI al posto di quella
    implicita della cella; le zone senza albedo mantengono quella del modello. Senza `coppie` e ignorato (la griglia non ha zone).
    """
    if offset_min is None:
        offset_min = R.OFFSET_CLIMATE_DT if kind == "climate_dt" else R.OFFSET_ERA5
    thr_hours = thr_hours or {k: v for k, v in SUN_HOURS_THR.items() if with_utci or "utci" not in k}
    out = []
    for y, g in PF.conta(RAW.per_anno(raw), "radiazione"):
        t0, t1 = pd.Timestamp(g.time.values[0]), pd.Timestamp(g.time.values[-1])
        rs = rad_raw.sel(time=slice(t0 - pd.Timedelta("2h"), t1 + pd.Timedelta("2h")))
        if rs.sizes.get("time", 0) == 0:
            raise ValueError(f"Anno {y}: nessun dato di radiazione nel periodo richiesto.")
        f = R.radiation_fields(R.to_fine_grid(rs, g), kind)
        if coppie is not None:
            out.append(_sun_coppie(g, f, coppie, offset_min, with_utci, svf_shade, thr_hours, y, min_valid_frac, memoria_mb, albedo_zona))
            continue
        d = R.add_sun_indices(E.compute_bio(E.derive(g)), f, offset_min, with_utci, svf_shade)
        _check_valid(f, d["tmr_sun"], y, min_valid_frac)
        out.append(R.sun_indicators(d, thr_hours))
    ris = xr.concat(out, dim="year")
    if coppie is not None:
        ris = ris.assign_coords(zone_id=("coppia", np.asarray(coppie["zone_id"].astype(str).to_numpy(dtype=object), dtype="U")), latitude=("coppia", coppie["latitude"].values),
                                longitude=("coppia", coppie["longitude"].values))
    return ris


def _sun_coppie(g, f, coppie, offset_min, with_utci, svf_shade, thr_hours, y, min_valid_frac, memoria_mb, albedo_zona=None):
    """Indicatori con il sole di un anno per le coppie zona-cella (lotti di coppie): serie di t2m e d2m spostate di DT, radiazione della cella."""
    import edh_quota_serie as QS
    lotto = QS._lotto_coppie(int(g.sizes["time"]), memoria_mb)
    parti = []
    for a in range(0, len(coppie), lotto):
        c = coppie.iloc[a:a + lotto]
        gp, fp = QS.serie_coppie(g, c), QS.seleziona_coppie(f, c)
        if albedo_zona:
            import edh_albedo as AL
            fp = AL.applica_albedo(fp, c, albedo_zona)
        d = R.add_sun_indices(E.compute_bio(E.derive(gp)), fp, offset_min, with_utci, svf_shade)
        _check_valid(fp, d["tmr_sun"], y, min_valid_frac)
        parti.append(R.sun_indicators(d, thr_hours).assign_coords(coppia=np.arange(a, a + len(c))))
    return xr.concat(parti, dim="coppia") if len(parti) > 1 else parti[0]


def effetto_albedo(raw, rad_raw, coppie, albedo_zona, offset_min=None, kind="climate_dt", with_utci=False, svf_shade=0.5, ghi_min=None, albedo_banda=None):
    """Confronto prima/dopo dell'albedo di Sentinel-2 sulla Tmr, UTCI e WBGT al sole per zona (edh_albedo.effetto_zone) sul PRIMO anno di `raw` (mesi giugno-agosto, ore con GHI alto).
    albedo_banda (facoltativo: dict basso/centro/alto -> dict zone_id -> albedo, dalla tabella per classe di superficie): aggiunge alla tabella le colonne tmr_tab_* e alpha_tab_* (edh_albedo.aggiungi_banda, senza UTCI).
    Ritorna (DataFrame oppure None, motivo). Non solleva: un problema diventa il motivo (il confronto e informativo, non deve fermare la pipeline)."""
    import edh_albedo as AL
    if offset_min is None:
        offset_min = R.OFFSET_CLIMATE_DT if kind == "climate_dt" else R.OFFSET_ERA5
    if coppie is None or not albedo_zona:
        return None, "senza coppie zona-cella o senza albedo di zona il confronto non e calcolabile"
    try:
        for y, g in RAW.per_anno(raw):
            t0, t1 = pd.Timestamp(g.time.values[0]), pd.Timestamp(g.time.values[-1])
            rs = rad_raw.sel(time=slice(t0 - pd.Timedelta("2h"), t1 + pd.Timedelta("2h")))
            if rs.sizes.get("time", 0) == 0:
                return None, f"anno {y}: nessun dato di radiazione"
            f = R.radiation_fields(R.to_fine_grid(rs, g), kind)
            tab = AL.effetto_zone(g, f, coppie, albedo_zona, offset_min, with_utci, svf_shade, **({} if ghi_min is None else {"ghi_min": ghi_min}))
            if tab is None:
                return None, f"anno {y}: nessuna ora di sole alto con albedo di zona"
            if albedo_banda:
                try:
                    AL.aggiungi_banda(tab, g, f, coppie, albedo_banda, offset_min, svf_shade, **({} if ghi_min is None else {"ghi_min": ghi_min}))
                except Exception as ex:   # la banda e un'aggiunta: se fallisce resta il confronto principale
                    tab.attrs["banda_errore"] = f"{type(ex).__name__}: {str(ex)[:120]}"
            tab.attrs["anno"] = int(y)
            return tab, None
    except Exception as ex:   # il confronto non deve fermare la pipeline
        return None, f"{type(ex).__name__}: {str(ex)[:120]}"
    return None, "nessun anno"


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
