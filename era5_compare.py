# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Confronto modello (IFS-NEMO Historical) vs ERA5 e correzione del bias (QDM) - richiede edh_climate.py"""
import os
import numpy as np
import pandas as pd
import xarray as xr
import matplotlib.pyplot as plt
import edh_climate as E

ERA5_URL = "https://edh:{token}@data.earthdatahub.destine.eu/era5/era5-single-levels-atmosphere-v0.zarr"
ERA5_VARS = ["t2m", "d2m", "u10", "v10", "tp"]          # tp: m accumulati nell'ora (da verificare) -> x1000 = mm/h
E.PERIODS["ERA5"] = ("1990-01-01", "2014-12-31")        # finestra di sovrapposizione con la Historical
RAW_VARS = ["t2m", "d2m", "u10", "v10", "avg_tprate"]
QS = np.array([0.01, 0.05, 0.25, 0.5, 0.75, 0.95, 0.99])
WET_MM_H = 0.1                                          # soglia ora piovosa
FIELDS = {"t2m_c": ("Temperatura 2 m", "degC"), "rh": ("Umidita relativa", "%"),
          "wind10": ("Vento 10 m", "m/s"), "pr_mm_h": ("Precipitazione", "mm/h")}


# ---------------------------- accesso ERA5 ----------------------------
def open_era5(token=None, gdf=None, margine_celle=2):
    """Apre ERA5 (lazy, chunk NATIVI dello zarr: chunks={} non li cambia ne li carica). Con gdf il dataset e ritagliato all'area (piu `margine_celle`)
    PRIMA di standardize/sortby, che altrimenti lavorerebbero sull'intera griglia globale (Blocco 1)."""
    token = token or os.environ.get("EDH_TOKEN")
    if not token:
        raise ValueError("Token EDH mancante (EDH_TOKEN).")
    ds = xr.open_dataset(ERA5_URL.format(token=token), chunks={}, engine="zarr")
    if gdf is not None:
        import edh_era5_memoria as EM
        ds = EM.sottoseleziona(ds, gdf, margine_celle)
    return E.standardize(ds)


class ApriUnaVolta:
    """Apertura pigra e memorizzata di un dataset remoto: callable senza argomenti, chiamata una sola volta."""

    def __init__(self, apri):
        self._apri, self.aperto = apri, None

    def __call__(self):
        if self.aperto is None:
            self.aperto = self._apri()
        return self.aperto


def _tutto_in_cache(gdf, finestra, cache_dir):
    """True se edh_cache e attivo e ERA5 e storico del modello sono interamente in cache per la finestra (anni): allora non serve aprire ERA5."""
    try:
        import edh_cache as K
        if E.extract is not K.extract:
            return False
        s0, s1 = f"{finestra[0]}-01-01", f"{finestra[1]}-12-31"
        return K.piano("ERA5", gdf, ERA5_VARS, s0, s1, "timeseries", cache_dir)["anni_da_scaricare"] == 0
    except Exception:
        return False


def era5_raw(gdf, start="1990-01-01", end="2014-12-31", token=None, cache_dir="/content/edh_cache", ds=None,
             land_only=False, lazy=False, blocco_anni=1, workers=None):
    """Estrae ERA5 con lo stesso formato del modello (t2m, d2m, u10, v10, avg_tprate in kg m-2 s-1).
    lazy=True (basso consumo): ritorna un edh_raw.RawAnnuale che converte tp in avg_tprate a ogni anno letto."""
    if ds is None:
        ds = ApriUnaVolta(lambda: open_era5(token, gdf=gdf))       # si apre solo se qualcosa va scaricato: con tutto in cache nessun accesso alla rete
    raw, mask, _ = E.extract("ERA5", gdf, variables=ERA5_VARS, start=start, end=end, mode="timeseries",
                             cache_dir=cache_dir, ds=ds, land_only=land_only, blocco_anni=blocco_anni, workers=workers,
                             **(dict(lazy=True) if lazy else {}))
    if lazy:
        raw.post = _tp_a_tprate
        raw.variabili = [("avg_tprate" if v == "tp" else v) for v in (raw.variabili or [])]
        return raw, mask
    raw = raw.assign(avg_tprate=raw["tp"] * 1000.0 / 3600.0).drop_vars("tp")
    return raw, mask


def _tp_a_tprate(d):
    return d.assign(avg_tprate=d["tp"] * 1000.0 / 3600.0).drop_vars("tp")


def reduce_fields(raw, mask=None):
    """Campi orari ridotti ad una serie (media d'area pesata) o per sito: t2m_c, rh, wind10, pr_mm_h."""
    import edh_raw as RAW
    if RAW.e_lazy(raw):      # basso consumo: un anno alla volta (la media d'area e per istante)
        return RAW.riduci_per_anno(raw, lambda g: reduce_fields(g, mask))
    d = E.derive(raw)
    return xr.Dataset({v: E.area_mean(d[v], mask) for v in FIELDS if v in d})


def reduce_raw(raw, mask=None):
    """Variabili grezze ridotte (per la correzione del bias)."""
    import edh_raw as RAW
    if RAW.e_lazy(raw):
        return RAW.riduci_per_anno(raw, lambda g: reduce_raw(g, mask))
    return xr.Dataset({v: E.area_mean(raw[v], mask) for v in RAW_VARS if v in raw})


def _s(x, site=None):
    return (x.sel(site=site) if site is not None else x.isel(site=0)) if "site" in x.dims else x


def _quantiles(x, q=QS):
    """Quantili dei soli valori finiti; NaN se non ce ne sono (per esempio nessuna ora piovosa nel periodo)."""
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    return np.quantile(x, q) if x.size else np.full(len(q), np.nan)


# ---------------------------- diagnostica ----------------------------
def diagnostics(m, o, site=None):
    """m, o: Dataset di campi ridotti (reduce_fields). Confronto di DISTRIBUZIONI, non di serie giorno per giorno:
    la Historical e una simulazione libera e non riproduce il tempo meteorologico osservato."""
    rows, monthly, diurnal, quant = [], [], [], []
    for v, (lab, un) in FIELDS.items():
        if v not in m or v not in o:
            continue
        xm, xo = _s(m[v], site).dropna("time"), _s(o[v], site).dropna("time")
        if v == "pr_mm_h":
            pm = xm.groupby("time.month").sum() / xm.time.dt.year.to_series().nunique()
            po = xo.groupby("time.month").sum() / xo.time.dt.year.to_series().nunique()
            monthly.append(pd.DataFrame({"var": v, "month": pm.month.values, "model": pm.values, "era5": po.values,
                                         "bias": (pm - po).values, "bias_pct": (100 * (pm - po) / po).values}))
            wm, wo = xm.where(xm >= WET_MM_H).dropna("time"), xo.where(xo >= WET_MM_H).dropna("time")
            rows += [dict(var=v, metrica="totale annuo [mm]", model=float(xm.sum() / xm.time.dt.year.to_series().nunique()),
                          era5=float(xo.sum() / xo.time.dt.year.to_series().nunique())),
                     dict(var=v, metrica="frequenza ore piovose [%]", model=100 * float((xm >= WET_MM_H).mean()),
                          era5=100 * float((xo >= WET_MM_H).mean())),
                     dict(var=v, metrica="intensita media ore piovose [mm/h]", model=float(wm.mean()) if wm.size else np.nan,
                          era5=float(wo.mean()) if wo.size else np.nan)]
            qm, qo = _quantiles(wm), _quantiles(wo)
        else:
            mm, mo = xm.groupby("time.month").mean(), xo.groupby("time.month").mean()
            monthly.append(pd.DataFrame({"var": v, "month": mm.month.values, "model": mm.values, "era5": mo.values,
                                         "bias": (mm - mo).values, "bias_pct": np.nan}))
            dm, do = xm.groupby("time.hour").mean(), xo.groupby("time.hour").mean()
            diurnal.append(pd.DataFrame({"var": v, "hour": dm.hour.values, "model": dm.values, "era5": do.values,
                                         "bias": (dm - do).values}))
            rows += [dict(var=v, metrica="media", model=float(xm.mean()), era5=float(xo.mean())),
                     dict(var=v, metrica="dev. std.", model=float(xm.std()), era5=float(xo.std()))]
            qm, qo = _quantiles(xm), _quantiles(xo)
        quant.append(pd.DataFrame({"var": v, "q": QS, "model": qm, "era5": qo, "bias": qm - qo}))
        rows.append(dict(var=v, metrica="errore medio assoluto sui quantili", model=float(np.mean(np.abs(qm - qo))), era5=0.0))
    summ = pd.DataFrame(rows)
    summ["bias"] = summ.model - summ.era5
    summ["bias_pct"] = np.where(summ.era5 != 0, 100 * summ.bias / summ.era5, np.nan)
    cat = lambda L: pd.concat(L, ignore_index=True) if L else pd.DataFrame()
    return dict(summary=summ.round(3), monthly=cat(monthly).round(3), diurnal=cat(diurnal).round(3),
                quantiles=cat(quant).round(3))


N_CELLE_AVVISO = 4          # oltre questo numero di celle del modello per cella ERA5 il confronto per cella e quello su serie d'area divergono (soglie non lineari)
METODO_CELLE = "media dei conteggi per cella"
METODO_SERIE = "conteggio sulla serie d'area"


def _n_celle(ind, mask):
    """Celle (o siti) che entrano nella media d'area di un dataset di indicatori: celle con il centro nella geometria; per i punti, il numero di siti."""
    if "latitude" not in ind.dims:
        return int(ind.sizes.get("site", 1))
    if mask is not None:
        return int(np.asarray(mask.values if hasattr(mask, "values") else mask).sum())
    return int(ind.sizes["latitude"] * ind.sizes["longitude"])


def _tabella_bias(am, ao, suffisso, metodo, n_m, n_o):
    """Tabella modello contro ERA5 da due dataset di indicatori annui gia ridotti a una sola serie per area (o per sito): media nel periodo, bias e dev. std. interannua.
    Le colonne portano il suffisso del metodo (`_celle`, `_serie`) cosi le due tabelle non si confondono."""
    rows = []
    for v in am.data_vars:
        for s in (am["site"].values if "site" in am[v].dims else [None]):
            a = am[v] if s is None else am[v].sel(site=s)
            b = ao[v] if s is None else ao[v].sel(site=s)
            ma, mb = float(a.mean("year")), float(b.mean("year"))
            rows.append({"site": s or "area", "indicatore": v, "metodo": metodo, "n_celle_modello": int(n_m), "n_celle_era5": int(n_o),
                         f"model{suffisso}": ma, f"era5{suffisso}": mb, f"bias{suffisso}": ma - mb,
                         f"bias_pct{suffisso}": 100 * (ma - mb) / mb if mb else np.nan,
                         f"std_inter_model{suffisso}": float(a.std("year")), f"std_inter_era5{suffisso}": float(b.std("year"))})
    d = pd.DataFrame(rows).round(3)
    d.attrs.update(metodo=metodo, n_celle_modello=int(n_m), n_celle_era5=int(n_o))
    return d


def indicator_bias(raw_m, raw_o, mask_m=None, mask_o=None, thr=E.THR):
    """Indicatori annuali (stessa definizione, soglie `>` di E.THR) calcolati su modello e ERA5 CELLA PER CELLA e poi mediati sull'area (cos(lat), celle con il centro nella geometria):
    media nel periodo, bias e dev. std. interannua DELLA MEDIA DEI CONTEGGI PER CELLA (e la grandezza usata dagli indicatori del rischio, indicators_year per cella). Colonne con suffisso `_celle`,
    colonne `n_celle_modello` e `n_celle_era5`. Con piu celle del modello per cella ERA5 NON e confrontabile con il rapporto di validazione (soglie sulla serie mediata): vedi indicator_bias_serie_area.
    Nessuna correzione di quota da nessuna delle due parti."""
    im, io = E.compute_indicators(raw_m, thr), E.compute_indicators(raw_o, thr)
    n_m, n_o = _n_celle(im, mask_m), _n_celle(io, mask_o)
    am, ao = E.area_mean(im, mask_m) if "latitude" in im.dims else im, E.area_mean(io, mask_o) if "latitude" in io.dims else io
    return _tabella_bias(am, ao, "_celle", METODO_CELLE, n_m, n_o)


def indicator_bias_serie_area(raw_m, raw_o, mask_m=None, mask_o=None, thr=E.THR):
    """Tabella gemella di indicator_bias: STESSE soglie (E.THR, `>`) ma conteggiate sulla serie oraria ridotta a una sola media d'area (cos(lat), stessa maschera), come fa il rapporto
    di validazione (edh_validazione.frequenze, che usa `>=` e giorni con 24 ore). Il supporto spaziale del modello e quello di ERA5 coincidono (una serie ciascuno): e il confronto piu
    omogeneo per il bias, ma sottostima gli estremi del modello a risoluzione fine perche la media spaziale li smorza. Per i punti (dim site) coincide con indicator_bias.
    Colonne con suffisso `_serie`. Nessuna correzione di quota."""
    rm, ro = reduce_raw(raw_m, mask_m), reduce_raw(raw_o, mask_o)
    im, io = E.compute_indicators(rm, thr), E.compute_indicators(ro, thr)
    n_m, n_o = _conta_celle(raw_m, mask_m), _conta_celle(raw_o, mask_o)
    return _tabella_bias(im, io, "_serie", METODO_SERIE, n_m, n_o)


def _conta_celle(raw, mask):
    """Numero di celle (o siti) di un raw, anche lazy (legge solo il primo anno)."""
    import edh_raw as RAW
    return _n_celle(RAW.primo_anno(raw), mask)


def avvisi_celle(n_modello, n_era5, soglia=N_CELLE_AVVISO):
    """Frasi sul confronto per celle: numero di celle, soglie sulla serie mediata, differenza con il conteggio per cella del rischio, assenza di correzione di quota; avviso se le
    celle del modello sono piu di `soglia`."""
    t = [f"Celle nella media d'area: modello {int(n_modello)}, ERA5 {int(n_era5)}.",
         "I conteggi sopra soglia di questo rapporto (frequenze, giorni per anno) sono calcolati sulla serie oraria ridotta a una sola media d'area (cos(lat)), non cella per cella: "
         "la media spaziale smorza gli estremi, quindi i giorni oltre soglie alte (per esempio Tmax 30 gradi) e le notti tropicali risultano meno numerosi del conteggio per cella.",
         "Gli indicatori del rischio usano invece il conteggio per cella (indicators_year per cella, poi aggregazione per zona): la tabella «media dei conteggi per cella» (indicator_bias) e quella "
         "«conteggio sulla serie d'area» (indicator_bias_serie_area) non sono confrontabili tra loro se le celle del modello sono piu di una per cella ERA5; la differenza e effetto di risoluzione, non solo bias.",
         "Nessuna correzione di quota ne di orografia e applicata al confronto, ne al modello ne a ERA5 (la correzione di 6,5 K/km vale solo per le coppie zona-cella del rischio)."]
    if int(n_modello) > int(soglia):
        t.append(f"Avviso: il modello ha {int(n_modello)} celle contro {int(n_era5)} di ERA5 (oltre {int(soglia)}): i due metodi di conteggio possono differire molto sugli indici a soglia; "
                 "confrontare i soli valori sulla serie d'area con ERA5 e leggere i conteggi per cella solo come esposizione locale.")
    return t


def confronto_celle(raw_m, raw_o, mask_m, mask_o, thr=E.THR):
    """Dict con le due tabelle (record), il numero di celle e le frasi di dichiarazione: serve a edh_validazione.valida_da_confronto e al report."""
    pc = indicator_bias(raw_m, raw_o, mask_m, mask_o, thr)
    ps = indicator_bias_serie_area(raw_m, raw_o, mask_m, mask_o, thr)
    n_m, n_o = int(pc.attrs["n_celle_modello"]), int(pc.attrs["n_celle_era5"])
    return {"n_celle_modello": n_m, "n_celle_era5": n_o, "per_cella": pc, "serie_area": ps, "avvisi": avvisi_celle(n_m, n_o)}


# ---------------------------- grafici ----------------------------
def plot_qq(m, o, var, site=None, ax=None, wet_only=False):
    lab, un = FIELDS[var]
    ax = ax or plt.subplots(figsize=(4.5, 4.5))[1]
    xm, xo = _s(m[var], site).values.ravel(), _s(o[var], site).values.ravel()
    if wet_only:
        xm, xo = xm[xm >= WET_MM_H], xo[xo >= WET_MM_H]
    q = np.linspace(0.005, 0.995, 199)
    qm, qo = np.nanquantile(xm, q), np.nanquantile(xo, q)
    ax.plot(qo, qm, ".", ms=3); lim = [min(qo.min(), qm.min()), max(qo.max(), qm.max())]
    ax.plot(lim, lim, "k--", lw=1); ax.set_xlabel(f"ERA5 [{un}]"); ax.set_ylabel(f"Modello [{un}]")
    ax.set_title(f"Q-Q {lab}"); ax.grid(alpha=0.3)
    return ax


def plot_monthly_bias(diag, var, ax=None):
    lab, un = FIELDS[var]
    d = diag["monthly"].query("var == @var")
    ax = ax or plt.subplots(figsize=(6, 3.5))[1]
    ax.bar(d.month, d.bias_pct if var == "pr_mm_h" else d.bias, color="tab:red")
    ax.axhline(0, color="k", lw=0.8); ax.set_xticks(range(1, 13)); ax.grid(alpha=0.3, axis="y")
    ax.set_ylabel("bias %" if var == "pr_mm_h" else f"bias [{un}]"); ax.set_title(f"{lab}: bias mensile (modello - ERA5)")
    return ax


def plot_diurnal_bias(diag, var, ax=None):
    lab, un = FIELDS[var]
    d = diag["diurnal"].query("var == @var")
    ax = ax or plt.subplots(figsize=(6, 3.5))[1]
    ax.plot(d.hour, d.bias, marker="o"); ax.axhline(0, color="k", lw=0.8); ax.grid(alpha=0.3)
    ax.set_xlabel("Ora (UTC)"); ax.set_ylabel(f"bias [{un}]"); ax.set_title(f"{lab}: bias del ciclo diurno")
    return ax


# ---------------------------- correzione del bias (QDM) ----------------------------
def _group_keys(time, hour_blocks):
    t = pd.DatetimeIndex(time)
    return t.month.values * 100 + (t.hour.values // (24 // hour_blocks))


def qdm(obs, mod_h, mod_f, kind="add", hour_blocks=1, wet=None, ratio_cap=10.0, min_n=200):
    """Quantile Delta Mapping (Cannon et al. 2015) per mese (e blocchi orari). obs, mod_h, mod_f: DataArray 1D con 'time'.
    kind='add' (T, Td) o 'mul' (precipitazione, vento).
    Se wet (soglia) e indicata: adattamento della frequenza delle ore piovose (la frequenza futura = frequenza ERA5 x
    rapporto di frequenza futuro/storico del modello) e QDM moltiplicativa solo sulle ore piovose."""
    xo, xh, xf = obs.values.astype(float), mod_h.values.astype(float), mod_f.values.astype(float)
    ko, kh, kf = (_group_keys(a.time.values, hour_blocks) for a in (obs, mod_h, mod_f))
    out = xf.copy()
    for k in np.unique(kf):
        i = np.where(kf == k)[0]
        so, sh, sf = xo[ko == k], xh[kh == k], xf[i]
        if len(so) < min_n or len(sh) < min_n or len(sf) < 2:
            continue
        if wet is not None:
            p_o, p_h, p_f = (np.mean(s >= wet) for s in (so, sh, sf))
            if p_h <= 0 or p_o <= 0:
                continue
            p_t = min(p_f, p_o * p_f / p_h)
            thr_f = max(np.quantile(sf, 1 - p_t), wet) if p_t > 0 else np.inf
            thr_h = max(np.quantile(sh, 1 - min(p_o, p_h)), wet)
            so, sh = so[so >= wet], sh[sh >= thr_h]
            keep = sf >= thr_f
            out[i[~keep]] = 0.0
            idx, vals = i[keep], sf[keep]
            if len(so) < 20 or len(sh) < 20 or len(vals) < 2:
                continue
        else:
            idx, vals = i, sf
        tau = (pd.Series(vals).rank(method="average").values - 0.5) / len(vals)
        qh, qo = np.quantile(sh, tau), np.quantile(so, tau)
        out[idx] = qo + (vals - qh) if kind == "add" else qo * np.clip(vals / np.maximum(qh, 1e-12), 0, ratio_cap)
    return xr.DataArray(out, coords=mod_f.coords, dims=mod_f.dims, name=mod_f.name)


def correct_raw(o_hist, m_hist, m_fut, hour_blocks=1):
    """Corregge m_fut (Dataset ridotto con RAW_VARS) con QDM calibrata su ERA5 (o_hist) e Historical (m_hist).
    T e Td additive (Td <= T dopo la correzione); vento: fattore moltiplicativo su u e v; precipitazione: solo ore
    piovose con adattamento della frequenza (vedi qdm)."""
    if "site" in m_fut.dims:
        return xr.concat([correct_raw(o_hist.sel(site=s) if "site" in o_hist.dims else o_hist, m_hist.sel(site=s),
                                      m_fut.sel(site=s), hour_blocks) for s in m_fut.site.values], dim="site"
                         ).assign_coords(site=m_fut.site.values)
    out = m_fut.copy()
    out["t2m"] = qdm(o_hist["t2m"], m_hist["t2m"], m_fut["t2m"], "add", hour_blocks)
    out["d2m"] = qdm(o_hist["d2m"], m_hist["d2m"], m_fut["d2m"], "add", hour_blocks)
    out["d2m"] = xr.where(out["d2m"] > out["t2m"], out["t2m"], out["d2m"])
    ws = lambda d: np.hypot(d["u10"], d["v10"])
    wc = qdm(ws(o_hist), ws(m_hist), ws(m_fut), "mul", hour_blocks)
    f = xr.where(ws(m_fut) > 0, wc / ws(m_fut).where(ws(m_fut) > 0), 1.0)
    out["u10"], out["v10"] = m_fut["u10"] * f, m_fut["v10"] * f
    if "avg_tprate" in m_fut:
        thr = WET_MM_H / 3600.0
        out["avg_tprate"] = qdm(o_hist["avg_tprate"], m_hist["avg_tprate"], m_fut["avg_tprate"], "mul",
                                hour_blocks, wet=thr)
    return out


def split_sample_validation(o_hist, m_hist, hour_blocks=1, split_year=None):
    """Valida la correzione: calibra su <split_year, applica al modello >=split_year e confronta i quantili con ERA5 >=split_year."""
    y = o_hist.time.dt.year.values
    split_year = split_year or int(y.min() + (y.max() - y.min() + 1) // 2)
    sp = lambda x, a: x.sel(time=slice(None, f"{split_year-1}-12-31")) if a else x.sel(time=slice(f"{split_year}-01-01", None))
    cor = correct_raw(sp(o_hist, 1), sp(m_hist, 1), sp(m_hist, 0), hour_blocks)
    f_raw, f_cor, f_o = (reduce_fields_from_raw(x) for x in (sp(m_hist, 0), cor, sp(o_hist, 0)))
    rows = []
    for v in FIELDS:
        if v not in f_o:
            continue
        for lab, f in (("non corretto", f_raw), ("corretto", f_cor)):
            a, b = _s(f[v], None).values.ravel(), _s(f_o[v], None).values.ravel()
            if v == "pr_mm_h":
                a, b = a[a >= WET_MM_H], b[b >= WET_MM_H]
            rows.append(dict(var=v, versione=lab, errore_quantili=float(np.mean(np.abs(_quantiles(a) - _quantiles(b)))),
                             bias_medio=float(np.nanmean(a) - np.nanmean(b)) if a.size and b.size else np.nan))
    return pd.DataFrame(rows).round(3)


def reduce_fields_from_raw(red):
    """Da Dataset ridotto (RAW_VARS) ai campi derivati (t2m_c, rh, wind10, pr_mm_h)."""
    return E.derive(red)[[v for v in FIELDS if v in E.derive(red)]]


# ---------------------------- pipeline ----------------------------
def _confronto_storico(gdf, hist_window, token, cache_dir, ds_hist, ds_era5, thr, lz, blocco_anni=1, workers=None):
    """Parte comune: storico modello e ERA5 sulla STESSA area e finestra; campi ridotti, diagnostica e scarti degli indicatori. Il futuro non e toccato."""
    s0, s1 = f"{hist_window[0]}-01-01", f"{hist_window[1]}-12-31"
    kw = dict(blocco_anni=blocco_anni, workers=workers) if lz else {}
    raw_m, mask_m, _ = E.extract("historical", gdf, start=s0, end=s1, cache_dir=cache_dir, token=token, ds=ds_hist, **lz, **kw)
    raw_o, mask_o = era5_raw(gdf, s0, s1, token, cache_dir, ds_era5, **lz, **kw)
    fm, fo = reduce_fields(raw_m, mask_m), reduce_fields(raw_o, mask_o)
    sites = list(fm.site.values) if "site" in fm.dims else [None]
    diag = {s or "area": diagnostics(fm, fo, s) for s in sites}
    cel = confronto_celle(raw_m, raw_o, mask_m, mask_o, thr)
    return raw_m, mask_m, raw_o, mask_o, fm, fo, diag, cel["per_cella"], cel


def _area_descrizione(gdf):
    """Coordinate dell'area d'analisi per il campo «Area» del rapporto di validazione (edh_validazione.descrivi_area)."""
    import edh_validazione as V
    return V.descrivi_area(gdf)


def run_era5_validazione(gdf, hist_window=(1990, 2014), token=None, cache_dir="/content/edh_cache", ds_hist=None, ds_era5=None,
                         thr=E.THR, retain_raw=False, anni_max=10, blocco_anni=None, workers=1, controllo=True):
    """SOLA validazione: storico del modello contro ERA5 sull'area d'analisi (AC-11, cella 13 del notebook).
    NON estrae il futuro, non calcola la correzione QDM ne gli indicatori futuri. Ritorna diag, indicator_bias, fields_m, fields_o (gli unici
    ingressi di edh_validazione.valida_da_confronto); correction_effect, validation, raw_corrected e raw_future sono None.
    anni_max (ERA5_ANNI_MAX, predefinito 10; None = tutti): si usano gli ULTIMI anni della finestra storica; la scelta e in `anni_validazione` e nel rapporto.
    blocco_anni: anni letti insieme (None = automatico: allineato al chunk in tempo di ERA5, al piu 5); workers: thread dask (1 = sincrono).
    controllo=True: prima di qualsiasi download stima RAM (chunk reali) e disco e rifiuta con un messaggio che propone ERA5_ANNI_MAX (edh_era5_memoria.preflight).
    Con retain_raw=False (predefinito) anno per anno su disco e riduzione immediata a serie d'area. Stessi numeri di run_era5_comparison sulla finestra usata."""
    import edh_era5_memoria as EM
    finestra, dich = EM.finestra_ridotta(hist_window, anni_max)
    in_cache = ds_era5 is None and _tutto_in_cache(gdf, finestra, cache_dir)
    if ds_era5 is None and not in_cache:
        ds_era5 = open_era5(token, gdf=gdf)
    blocco = blocco_anni if blocco_anni else (1 if in_cache else EM.blocco_automatico(ds_era5, ERA5_VARS))
    blocco = max(1, min(int(blocco), finestra[1] - finestra[0] + 1))
    if in_cache:
        dich["stima"] = dict(nota="ERA5 gia interamente in cache: nessun accesso alla rete, nessun download")
    elif controllo:
        sub, _ = E.select_region(ds_era5[[v for v in ERA5_VARS if v in ds_era5.data_vars]], gdf)
        dich["stima"] = EM.preflight(sub, [v for v in ERA5_VARS if v in sub.data_vars], finestra, blocco, workers, cartella=_cartella_esistente(cache_dir),
                                     anni_max=anni_max)
    dich.update(blocco_anni=blocco, workers=int(workers))
    lz = {} if retain_raw else dict(lazy=True)
    raw_m, _, raw_o, _, fm, fo, diag, ind_bias, cel = _confronto_storico(gdf, finestra, token, cache_dir, ds_hist, ds_era5, thr, lz, blocco, workers)
    del raw_m, raw_o
    import gc
    gc.collect()
    return dict(diag=diag, indicator_bias=ind_bias, indicator_bias_serie_area=cel["serie_area"], confronto_celle=cel, correction_effect=None, validation=None, fields_m=fm, fields_o=fo,
                raw_corrected=None, raw_future=None, completo=False, anni_validazione=dich, area_descrizione=_area_descrizione(gdf))


def _cartella_esistente(p):
    from pathlib import Path
    q = Path(p)
    while not q.exists() and q != q.parent:
        q = q.parent
    return str(q)


def run_era5_comparison(gdf, hist_window=(1990, 2014), fut_window=(2030, 2049), token=None,
                        cache_dir="/content/edh_cache", hour_blocks=1, ds_hist=None, ds_fut=None, ds_era5=None,
                        thr=E.THR, retain_raw=True, completo=True, anni_max=10, blocco_anni=None, workers=1):
    """Storico modello vs ERA5, correzione QDM del futuro e confronto degli indicatori prima/dopo.
    retain_raw=False (basso consumo, AC-11): i tre raw (modello storico, ERA5, modello futuro) restano su disco e sono letti un anno alla volta; stessi risultati.
    completo=False: solo la validazione storica (vedi run_era5_validazione, che usa anni_max/blocco_anni/workers): nessuna estrazione del futuro ne correzione.
    Con completo=True la finestra storica resta INTERA (la correzione QDM la richiede): anni_max e ignorato."""
    if not completo:
        return run_era5_validazione(gdf, hist_window, token, cache_dir, ds_hist, ds_era5, thr, retain_raw, anni_max, blocco_anni, workers)
    lz = {} if retain_raw else dict(lazy=True)
    raw_m, mask_m, raw_o, mask_o, fm, fo, diag, ind_bias, cel = _confronto_storico(gdf, hist_window, token, cache_dir, ds_hist, ds_era5, thr, lz)
    raw_f, _, _ = E.extract("SSP3-7.0", gdf, start=f"{fut_window[0]}-01-01", end=f"{fut_window[1]}-12-31",
                            cache_dir=cache_dir, token=token, ds=ds_fut, **lz)
    rm, ro, rf = reduce_raw(raw_m, mask_m), reduce_raw(raw_o, mask_o), reduce_raw(raw_f, mask_m)
    rf_cor = correct_raw(ro, rm, rf, hour_blocks)
    ind_f_raw, ind_f_cor = E.compute_indicators(rf, thr), E.compute_indicators(rf_cor, thr)
    ind_h_o = E.compute_indicators(ro, thr)
    hw, fw = (hist_window, fut_window)
    tab = _indicator_effect(E.window_mean(E.compute_indicators(rm, thr), *hw), E.window_mean(ind_h_o, *hw),
                            E.window_mean(ind_f_raw, *fw), E.window_mean(ind_f_cor, *fw))
    val = split_sample_validation(ro, rm, hour_blocks) if (hist_window[1] - hist_window[0]) >= 9 else None
    return dict(diag=diag, indicator_bias=ind_bias, indicator_bias_serie_area=cel["serie_area"], confronto_celle=cel, correction_effect=tab, validation=val, fields_m=fm, fields_o=fo,
                raw_corrected=rf_cor, raw_future=rf, area_descrizione=_area_descrizione(gdf))


def _indicator_effect(m_h, o_h, f_raw, f_cor):
    rows = []
    for v in m_h.data_vars:
        sites = m_h["site"].values if "site" in m_h[v].dims else [None]
        for s in sites:
            g = (lambda d: float(d[v] if s is None else d[v].sel(site=s)))
            rows.append(dict(site=s or "area", indicatore=v, modello_storico=g(m_h), era5_storico=g(o_h),
                             futuro_non_corretto=g(f_raw), futuro_corretto=g(f_cor),
                             delta_non_corretto=g(f_raw) - g(m_h), delta_corretto=g(f_cor) - g(o_h)))
    return pd.DataFrame(rows).round(3)
