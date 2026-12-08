"""Cache condivisa dei dati Earth Data Hub: ogni anno di ogni dataset, area e insieme di variabili si scarica UNA sola volta e lo usano tutte le sezioni.

Problema risolto: edh_climate.extract salva un file per anno ma la cartella della cache dipende anche da 'start' e 'end'. La sezione 6 (1995-2014 e 2030-2049),
la serie continua facoltativa dei grafici della sezione 10 (1990-2014 e 2015-2049; con le impostazioni predefinite quei grafici usano invece i dati gia in memoria, vedi edh_cmcc_windows),
la validazione ERA5 e la calibrazione leggevano quindi la stessa area con cartelle diverse e scaricavano di nuovo
anni gia presenti. Qui la cartella dipende solo da esperimento, dataset (mode), variabili, rettangolo e tipo di geometria: un anno gia scaricato si rilegge da disco e
si scaricano solo gli anni mancanti. Un anno scaricato solo in parte (start o end a meta anno) ha un file proprio e non e mai scambiato per anno intero.
Altre modifiche: l'apertura del dataset si ricorda durante la sessione (una sola lettura dei metadati per esperimento e dataset) e le variabili statiche (lsm, orog)
si leggono una volta e restano su disco.

apply() sostituisce edh_climate.extract (quindi anche run_analysis, edh_radiation, era5_compare, che lo chiamano come E.extract) e edh_cmcc.build_series
(stessi valori, ma calcola solo Heat Index, Humidex e temperatura apparente, e anno per anno: meno tempo e memoria).
Le vecchie cartelle di cache (con le date nel nome) non vengono lette ne cancellate. Non verifica il contenuto di un file di cache gia presente: se un file e
corrotto va cancellato a mano. Provato solo con dati sintetici, non con il server Earth Data Hub.
"""
import hashlib
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

import edh_climate as E

_DS = {}
_ORIGINAL = {}
_STATS = {"anni_hit": 0, "anni_miss": 0, "statiche_hit": 0, "statiche_miss": 0, "dataset_hit": 0, "dataset_miss": 0}


def stats():
    """Copia dei contatori di cache dall'ultimo reset: anni letti da disco (hit) o scaricati (miss), variabili statiche, apertura del dataset (hit = gia aperto nella sessione)."""
    return dict(_STATS)


def reset_stats():
    for k in _STATS:
        _STATS[k] = 0


def cache_key(experiment, mode, variables, gdf):
    """Chiave della cartella: nessuna data, quindi condivisa da tutte le richieste sulla stessa area e variabili."""
    parts = (experiment, mode, list(variables), [round(float(x), 4) for x in gdf.total_bounds], list(gdf.geom_type))
    return hashlib.md5(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()[:12]


def _open(experiment, mode, token):
    k = (experiment, mode, bool(token or os.environ.get("EDH_TOKEN")))
    if k not in _DS:
        _STATS["dataset_miss"] += 1
        _DS[k] = E.open_edh(experiment, mode, token)
    else:
        _STATS["dataset_hit"] += 1
    return _DS[k]


def _year_file(folder, y, ys, ye):
    full = ys == f"{y}-01-01" and ye == f"{y}-12-31"
    return folder / (f"{y}.nc" if full else f"{y}_{ys}_{ye}.nc")


def extract(experiment, gdf, variables=None, start=None, end=None, mode="auto", token=None,
            cache_dir="/content/edh_cache", ds=None, max_gb=3.0, land_only=False, lazy=False, blocco_anni=1, workers=None):
    """Come edh_climate.extract (stessi argomenti e risultato: raw, mask, plan), con cache per anno condivisa tra richieste con date diverse.
    lazy=True (basso consumo, AC-11): scrive/legge solo i file annuali e ritorna un edh_raw.RawAnnuale invece del Dataset in RAM.
    blocco_anni, workers (Blocco 1): come in edh_climate.extract (anni consecutivi mancanti letti con una sola richiesta; 1 worker = scheduler sincrono)."""
    variables = list(variables or E.CORE_VARS)
    p0, p1 = E.PERIODS[experiment]
    start, end = start or p0, end or p1
    plan = E.plan_request(gdf, variables, start, end, mode, max_gb)
    if ds is None:
        ds = _open(experiment, plan["mode"], token)
    static = [v for v in E.STATIC_VARS if v in ds.data_vars]
    sub, mask = E.select_region(ds[variables + static], gdf, land_only)
    E.controllo_volume(sub, variables, start, end, lazy=lazy, max_gb=max_gb, anni_blocco=blocco_anni)
    folder = Path(cache_dir) / cache_key(experiment, plan["mode"], variables, gdf)
    folder.mkdir(parents=True, exist_ok=True)
    parts, files, da_leggere = [], {}, []
    for y in range(int(start[:4]), int(end[:4]) + 1):
        ys, ye = max(start, f"{y}-01-01"), min(end, f"{y}-12-31")
        f = _year_file(folder, y, ys, ye)
        files[y] = f
        if f.exists():
            _STATS["anni_hit"] += 1
            if not lazy:
                with xr.open_dataset(f) as d:
                    parts.append((y, d.load()))
            continue
        da_leggere.append(y)
    B = max(1, int(blocco_anni or 1))
    gruppi, corrente = [], []
    for y in da_leggere:                      # blocchi di anni consecutivi mancanti, lunghi al piu B
        if corrente and (y != corrente[-1] + 1 or len(corrente) >= B):
            gruppi.append(corrente)
            corrente = []
        corrente.append(y)
    if corrente:
        gruppi.append(corrente)
    for g in gruppi:
        bs, be = max(start, f"{g[0]}-01-01"), min(end, f"{g[-1]}-12-31")
        blocco = E.carica_anno(sub, variables, bs, be, ds=ds, workers=workers)
        for y in g:
            _STATS["anni_miss"] += 1
            anno = blocco.sel(time=slice(max(start, f"{y}-01-01"), min(end, f"{y}-12-31")))
            tmp = files[y].with_suffix(".tmp")
            anno.to_netcdf(tmp)
            os.replace(tmp, files[y])
            if not lazy:
                parts.append((y, anno))
            del anno
        del blocco
    parts = [p for _, p in sorted(parts, key=lambda t: t[0])]
    if lazy:
        sf = folder / "static.nc"
        if static:
            if sf.exists():
                _STATS["statiche_hit"] += 1
            else:
                _STATS["statiche_miss"] += 1
                st = sub[static]
                st = (st.isel(time=0, drop=True) if "time" in st.dims else st).load()
                tmp = sf.with_suffix(".tmp")
                st.to_netcdf(tmp)
                os.replace(tmp, sf)
        import edh_raw as RAW
        attrs = dict(experiment=experiment, mode=plan["mode"], start=start, end=end)
        return RAW.RawAnnuale(files, static=sf if static else None, attrs=attrs, variabili=list(variables) + list(static)), mask, plan
    raw = xr.concat(parts, dim="time")
    del parts
    if static:
        sf = folder / "static.nc"
        if sf.exists():
            _STATS["statiche_hit"] += 1
            with xr.open_dataset(sf) as d:
                st = d.load()
        else:
            _STATS["statiche_miss"] += 1
            st = sub[static]
            st = (st.isel(time=0, drop=True) if "time" in st.dims else st).load()
            tmp = sf.with_suffix(".tmp")
            st.to_netcdf(tmp)
            os.replace(tmp, sf)
        raw = raw.assign({v: st[v] for v in static})
    raw.attrs.update(experiment=experiment, mode=plan["mode"], start=start, end=end)
    return raw, mask, plan


def build_series(raw_list, mask=None, site=None):
    """Come edh_cmcc.build_series (serie orarie continue, media d'area pesata cos(lat), indici cella per cella) ma calcola solo cio che serve
    ai grafici (Heat Index, Humidex, temperatura apparente) e un anno alla volta: niente bulbo umido e WBGT, meno memoria."""
    parts = {}

    def put(name, x):
        x = E.area_mean(x, mask)
        if "site" in x.dims:
            x = x.sel(site=site) if site is not None else x.isel(site=0)
        parts.setdefault(name, []).append(x.to_series())

    import edh_raw as RAW
    for raw in raw_list:
        for _, r in RAW.per_anno(raw):
            d = E.derive(r)
            t, td, rh, w = d["t2m_c"], d["d2m_c"], d["rh"], d["wind10"]
            vals = {"t2m_c": t, "d2m_c": td, "rh": rh, "heat_index": E.heat_index_nws(t, rh), "humidex": E.humidex(t, td),
                    "apparent_t": E.apparent_temperature(t, rh, w), "wind10": w}
            if "pr_mm_h" in d:
                vals["pr_mm_h"] = d["pr_mm_h"]
            for k, x in vals.items():
                put(k, x)
            for k in ("u10", "v10"):
                put(k, r[k])
    return {k: pd.concat(v).sort_index().loc[lambda s: ~s.index.duplicated()] for k, v in parts.items()}


def apply():
    """Attiva la cache condivisa (edh_climate.extract) e la costruzione veloce delle serie (edh_cmcc.build_series). Sicuro da richiamare piu volte."""
    _ORIGINAL.setdefault("extract", E.extract)
    E.extract = extract
    try:
        import edh_cmcc
        _ORIGINAL.setdefault("build_series", edh_cmcc.build_series)
        edh_cmcc.build_series = build_series
    except ImportError:
        pass
    return True


def restore():
    """Ripristina le funzioni originali (per i confronti nei test)."""
    if "extract" in _ORIGINAL:
        E.extract = _ORIGINAL["extract"]
    if "build_series" in _ORIGINAL:
        import edh_cmcc
        edh_cmcc.build_series = _ORIGINAL["build_series"]
    _DS.clear()
    return True


def cache_report(cache_dir="/content/edh_cache"):
    """Riepilogo della cache su disco: numero di file e MB per cartella (per vedere cosa e stato scaricato)."""
    rows = []
    for d in sorted(Path(cache_dir).rglob("*")):
        if d.is_dir() and any(d.glob("*.nc")):
            fs = list(d.glob("*.nc"))
            rows.append(dict(cartella=str(d.relative_to(cache_dir)), file=len(fs), mb=round(sum(f.stat().st_size for f in fs) / 1e6, 1)))
    return pd.DataFrame(rows)
