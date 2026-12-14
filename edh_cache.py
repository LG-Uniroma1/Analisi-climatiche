# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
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
import threading
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path

import pandas as pd
import xarray as xr

import edh_cache_indice as IX
import edh_climate as E

_DS = {}
_ORIGINAL = {}
_STATS = {"anni_hit": 0, "anni_miss": 0, "statiche_hit": 0, "statiche_miss": 0, "dataset_hit": 0, "dataset_miss": 0,
          "secondi_download": 0.0, "secondi_download_parete": 0.0, "secondi_lettura_cache": 0.0, "mb_scaricati": 0.0, "file_quarantena": 0, "ritentativi": 0}
RISCARICA = False          # True: ignora la cache e riscarica (sostituisce i file); il notebook lo imposta dal parametro RISCARICA
PARALLELO_DOWNLOAD = 4     # download di anni in parallelo (1 = sequenziale come prima; massimo 4; predefinito 4 dal 14/12/2026, ridotto da solo dopo gli errori e se la RAM non basta)
RETRY = 3                  # tentativi per ogni lettura di rete
BACKOFF_S = 1.0            # attesa prima del tentativo n: BACKOFF_S * 2**(n-1)
_sleep = time.sleep
_NON_RIPROVARE = (MemoryError, ValueError, KeyError, TypeError, AttributeError, AssertionError, NotImplementedError)


def stats():
    """Copia dei contatori di cache dall'ultimo reset: anni letti da disco (hit) o scaricati (miss), variabili statiche, apertura del dataset (hit = gia aperto nella sessione)."""
    d = {k: (round(v, 3) if isinstance(v, float) else v) for k, v in _STATS.items()}
    d["file_quarantena"] = IX.CONTATORI["quarantena"] - _BASE_Q[0]
    return d


_BASE_Q = [0]


def reset_stats():
    _BASE_Q[0] = IX.CONTATORI["quarantena"]
    for k in _STATS:
        _STATS[k] = 0.0 if isinstance(_STATS[k], float) else 0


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


_LOCK_STATS = threading.Lock()
_VALIDATI = {}      # (percorso, byte, mtime) -> True: file gia controllato in questa sessione


def _somma(k, v):
    with _LOCK_STATS:
        _STATS[k] += v


def radice(cache_dir):
    """Le sottocartelle storiche 'std' (radiazione a griglia standard) e 'era5rad' (ERA5 per la radiazione) condividono l'indice della cartella madre:
    la griglia e l'esperimento sono nell'indice, non nel percorso, cosi ERA5, validazione e radiazione riusano gli stessi file."""
    p = Path(cache_dir)
    return str(p.parent) if p.name in ("std", "era5rad") else str(p)


def _intervallo(bbox, passo):
    """Intervallo delle celle scelte da select_region: [min - res, max + res] su latitudine e longitudine, con res il passo della griglia."""
    minx, miny, maxx, maxy = (float(x) for x in bbox)
    return (miny - passo, maxy + passo, minx - passo, maxx + passo)


def _ritaglia(d, iv, ys=None, ye=None):
    """Ritaglio di un Dataset sulla stessa selezione di select_region (e, se dati, sul periodo)."""
    d = d.sel(latitude=slice(iv[0], iv[1]), longitude=slice(iv[2], iv[3]))
    if ys is not None and "time" in d.dims:
        d = d.sel(time=slice(ys, ye))
    return d


def _file_valido(ix, rel, anno):
    """Controllo di coerenza una volta per sessione (e di nuovo se cambiano dimensione o data). Se il file e incoerente lo mette in quarantena (AC-07)."""
    p = ix.percorso_voce(rel)
    try:
        st = p.stat()
    except OSError:
        return False
    k = (str(p), st.st_size, round(st.st_mtime, 3))
    if _VALIDATI.get(k):
        return True
    ok, motivo = IX.valida_file(p, anno)
    if ok:
        _VALIDATI[k] = True
        return True
    ix.metti_in_quarantena(p, motivo)
    return False


def piano(experiment, gdf, variables=None, start=None, end=None, mode="auto", cache_dir="/content/edh_cache", riscarica=None):
    """Piano senza scaricare nulla: per ogni anno le variabili che si leggono dalla cache e quelle da scaricare.
    Ritorna dict(anni_cache, anni_da_scaricare, per_anno={anno: (scelte, mancanti)}, griglia, mode)."""
    variables = list(variables or E.CORE_VARS)
    p0, p1 = E.PERIODS[experiment]
    start, end = start or p0, end or p1
    plan = E.plan_request(gdf, variables, start, end, mode, 1e9)
    griglia = "era5" if experiment == "ERA5" else IX.classe_griglia(plan["mode"])
    cache_dir = radice(cache_dir)
    ix = IX.indice(cache_dir)
    riscarica = RISCARICA if riscarica is None else riscarica
    per_anno = {}
    for y in range(int(start[:4]), int(end[:4]) + 1):
        ys, ye = max(start, f"{y}-01-01"), min(end, f"{y}-12-31")
        for _ in range(4):                          # un file incoerente va in quarantena e il piano si rifa senza di lui
            scelte, manc = ({}, list(variables)) if riscarica else ix.piano_anno(experiment, griglia, ys, ye, variables, gdf.total_bounds)
            cattivi = [v for v in {id(v): v for v in scelte.values()}.values() if not _file_valido(ix, v["file"], v["anno"])]
            if not cattivi:
                break
        per_anno[y] = (scelte, manc, ys, ye)
    da_scaricare = sorted(y for y, (sc, m, _, _) in per_anno.items() if m)
    return dict(anni_cache=len(per_anno) - len(da_scaricare), anni_da_scaricare=len(da_scaricare), anni=da_scaricare, per_anno=per_anno, griglia=griglia,
                mode=plan["mode"], plan=plan, start=start, end=end, variables=variables)


def _annuncia(experiment, p, stampa=True):
    msg = (f"[cache] {experiment} ({p['griglia']}) {p['start'][:4]}-{p['end'][:4]}: da cache: {p['anni_cache']} anni, da scaricare: {p['anni_da_scaricare']} anni"
           + (f" ({', '.join(str(a) for a in p['anni'][:6])}{'...' if len(p['anni']) > 6 else ''})" if p["anni_da_scaricare"] else ""))
    if stampa:
        print(msg, flush=True)
    return msg


def _vista(ix, cache_dir, voci, variables, iv, ys, ye, nome):
    """Percorso di un file con ESATTAMENTE le celle, il periodo e le variabili richiesti: il file della cache se coincide, altrimenti una vista ritagliata
    (cache_dir/_viste/<impronta>/<nome>, scritta una volta e riusata). Nessun dato di rete."""
    voci = sorted(voci, key=lambda v: v["file"])
    uniche = {v["file"]: v for v in voci}
    if len(uniche) == 1:
        v = next(iter(uniche.values()))
        p = ix.percorso_voce(v["file"])
        if set(v["variabili"]) == set(variables) and (v["tipo"] == "statico" or (v["inizio"][:10] == ys[:10] and v["fine"][:10] == ye[:10])):
            with xr.open_dataset(p) as d:
                n = len(_ritaglia(d, iv, None, None).latitude), len(_ritaglia(d, iv, None, None).longitude)
                if n == (v["n_lat"], v["n_lon"]):
                    return p
    h = hashlib.md5(json.dumps([[v["file"], v["byte"], v["mtime"]] for v in uniche.values()] + [sorted(variables), [round(x, 6) for x in iv], ys, ye, nome],
                                default=str).encode()).hexdigest()[:12]
    dest = Path(cache_dir) / "_viste" / h / nome
    if dest.exists() and IX.valida_file(dest, None if nome.startswith("static") else int(ys[:4]))[0]:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    parti = []
    for v in uniche.values():
        with xr.open_dataset(ix.percorso_voce(v["file"])) as d:
            vs = [x for x in variables if x in d.data_vars]
            parti.append(_ritaglia(d[vs], iv, None if v["tipo"] == "statico" else ys, None if v["tipo"] == "statico" else ye).load())
    out = xr.merge(parti, compat="override") if len(parti) > 1 else parti[0]
    out = out[[x for x in variables if x in out.data_vars]]
    IX.scrivi_netcdf_atomico(out, dest)
    return dest


def _scarica_blocchi(compiti, scrivi, parallelo, stampa=True):
    """Esegue le letture di rete `compiti` = [(chiave, funzione)] con al piu `parallelo` thread; la SCRITTURA su disco avviene solo nel thread chiamante
    (un solo writer). Ritentativi con backoff; a ogni errore la concorrenza scende di uno. `scrivi(chiave, risultato)` e chiamata in ordine di completamento;
    il risultato finale non dipende dall'ordine (un file per anno)."""
    n = max(1, min(int(parallelo or 1), 4))
    try:
        import dask.base, dask.array   # noqa: F401,E401  importati qui, nel thread chiamante: la prima importazione contemporanea dai thread di rete puo dare un deadlock dei blocchi di importazione
    except ImportError:
        pass
    coda = list(compiti)
    tentativi = {c[0]: 0 for c in coda}
    in_corso = {}
    with ThreadPoolExecutor(max_workers=4) as ex:
        while coda or in_corso:
            while coda and len(in_corso) < n:
                chiave, fn = coda.pop(0)

                def _run(f=fn):
                    t = time.perf_counter()
                    r = f()
                    return r, time.perf_counter() - t
                in_corso[ex.submit(_run)] = (chiave, fn)
            fatti, _ = wait(list(in_corso), return_when=FIRST_COMPLETED)
            for fu in sorted(fatti, key=lambda f: str(in_corso[f][0])):
                chiave, fn = in_corso.pop(fu)
                try:
                    ris, dt = fu.result()
                except _NON_RIPROVARE:
                    for altro in in_corso:
                        altro.cancel()
                    raise
                except Exception as e:
                    tentativi[chiave] += 1
                    if tentativi[chiave] >= RETRY:
                        for altro in in_corso:
                            altro.cancel()
                        raise RuntimeError(f"lettura di {chiave} fallita dopo {RETRY} tentativi: {type(e).__name__}: {str(e)[:160]}") from e
                    _somma("ritentativi", 1)
                    n = max(1, n - 1)                       # meno concorrenza dopo un errore
                    if stampa:
                        print(f"[cache] errore su {chiave} ({type(e).__name__}); tentativo {tentativi[chiave] + 1} di {RETRY}, concorrenza {n}", flush=True)
                    _sleep(BACKOFF_S * 2 ** (tentativi[chiave] - 1))
                    coda.insert(0, (chiave, fn))
                    continue
                _somma("secondi_download", dt)
                scrivi(chiave, ris)


def extract(experiment, gdf, variables=None, start=None, end=None, mode="auto", token=None,
            cache_dir="/content/edh_cache", ds=None, max_gb=3.0, land_only=False, lazy=False, blocco_anni=1, workers=None,
            parallelo=None, riscarica=None, stampa=True):
    """Come edh_climate.extract (stessi argomenti e risultato: raw, mask, plan) con la cache per anno INDIPENDENTE da finestra, area e ordine delle variabili.
    Per ogni anno e variabile si cerca nell'indice (edh_cache_indice) un file che contenga il periodo e l'area richiesti (anche piu grande: si ritaglia) e si
    scaricano SOLO gli anni, le variabili e l'area che mancano. Prima di partire stampa 'da cache: N anni, da scaricare: M anni'.
    ds puo essere un Dataset o una funzione senza argomenti che lo apre solo se serve scaricare (con tutto in cache non si tocca la rete).
    parallelo: letture di rete in parallelo (predefinito PARALLELO_DOWNLOAD, massimo 4; la scrittura su disco e di un solo thread); riscarica=True ignora la cache.
    Per i punti (dim 'site') si usa la cartella con chiave esatta, come prima. lazy, blocco_anni, workers come in edh_climate.extract."""
    if E.is_points(gdf):
        return _extract_chiave(experiment, gdf, variables, start, end, mode, token, cache_dir, ds if not callable(ds) or hasattr(ds, "data_vars") else ds(),
                               max_gb, land_only, lazy, blocco_anni, workers)
    variables = list(variables or E.CORE_VARS)
    cache_dir = radice(cache_dir)
    p = piano(experiment, gdf, variables, start, end, mode, cache_dir, riscarica)
    start, end, plan, griglia = p["start"], p["end"], p["plan"], p["griglia"]
    ix = IX.indice(cache_dir, sincronizza=False)
    _annuncia(experiment, p, stampa)
    bbox = gdf.total_bounds
    holder = {"ds": None}

    def _ds():
        if holder["ds"] is None:
            d = ds() if callable(ds) and not hasattr(ds, "data_vars") else ds
            holder["ds"] = d if d is not None else _open(experiment, plan["mode"], token)
        return holder["ds"]

    # ---- statiche (lsm, orog)
    t_lett = time.perf_counter()
    t_rete = 0.0           # tempo di parete passato in rete (apertura del dataset, download dei blocchi, statiche): NON e lettura dalla cache
    note = ix.statiche_note(experiment, griglia)
    sv = ix.statico(experiment, griglia, bbox) if not (RISCARICA if riscarica is None else riscarica) else None
    static = [v for v in E.STATIC_VARS if (sv and v in sv["variabili"])]
    if sv is None and note != []:
        if p["anni_da_scaricare"] or note is None or (land_only and note):
            t0 = time.perf_counter()
            dsx = _ds()
            t_rete += time.perf_counter() - t0
            nomi = [v for v in E.STATIC_VARS if v in dsx.data_vars]
            ix.imposta_statiche(experiment, griglia, nomi)
            note = nomi
    sub = mask = None
    # ---- download dei mancanti
    if p["anni_da_scaricare"]:
        t_blocco = time.perf_counter()
        dsx = _ds()
        stat_ds = [v for v in E.STATIC_VARS if v in dsx.data_vars]
        manc_tot = sorted({v for (_, m, _, _) in p["per_anno"].values() for v in m}, key=variables.index)
        sub, mask = E.select_region(dsx[manc_tot + stat_ds], gdf, land_only)
        anni_m = p["anni"]
        E.controllo_volume(sub, manc_tot, f"{anni_m[0]}-01-01", f"{anni_m[-1]}-12-31", lazy=True, max_gb=max_gb, anni_blocco=blocco_anni)
        lat, lon = sub.latitude.values, sub.longitude.values
        ha = hashlib.md5(json.dumps([round(float(lat.min()), 5), round(float(lat.max()), 5), int(lat.size), round(float(lon.min()), 5),
                                      round(float(lon.max()), 5), int(lon.size)]).encode()).hexdigest()[:8]
        cartella = Path(cache_dir) / "anni" / f"{experiment}_{griglia}"
        cartella.mkdir(parents=True, exist_ok=True)
        # raggruppa per insieme di variabili mancanti e per blocchi di anni consecutivi
        gruppi = {}
        for y in anni_m:
            gruppi.setdefault(tuple(p["per_anno"][y][1]), []).append(y)
        B = max(1, int(blocco_anni or 1))
        compiti, meta = [], {}
        for vs, ys_ in sorted(gruppi.items()):
            blocchi, cur = [], []
            for y in ys_:
                if cur and (y != cur[-1] + 1 or len(cur) >= B):
                    blocchi.append(cur)
                    cur = []
                cur.append(y)
            if cur:
                blocchi.append(cur)
            for b in blocchi:
                chiave = f"{vs}:{b[0]}-{b[-1]}"
                bs, be = p["per_anno"][b[0]][2], p["per_anno"][b[-1]][3]
                meta[chiave] = (list(vs), b)
                compiti.append((chiave, (lambda vs=list(vs), bs=bs, be=be: E.carica_anno(sub, vs, bs, be, ds=dsx, workers=workers))))
        par = PARALLELO_DOWNLOAD if parallelo is None else parallelo
        try:
            import edh_era5_memoria as EM
            st = EM.stima_lettura(sub, manc_tot, max(1, int(blocco_anni or 1)), 1)
            disp = __import__("edh_memoria").ram_disponibile_mb()
            while par > 1 and disp and par * st["picco_mb"] > 0.6 * disp:
                par -= 1                                          # troppa RAM per tanti blocchi insieme
        except Exception:
            pass

        def _scrivi(chiave, blocco):
            vs, anni_b = meta[chiave]
            _somma("mb_scaricati", float(blocco.nbytes) / 1e6)
            for y in anni_b:
                _, _, ys, ye = p["per_anno"][y]
                anno = blocco.sel(time=slice(ys, ye))
                hv = hashlib.md5(",".join(sorted(vs)).encode()).hexdigest()[:8]
                f = cartella / f"{y}_{ys[5:]}_{ye[5:]}_{hv}_{ha}.nc"
                IX.scrivi_netcdf_atomico(anno, f)
                ix.registra(f, experiment, griglia, origine="nuovo", hash_contenuto=True)
                _somma("anni_miss", 1)
                del anno
            ix.salva()

        _scarica_blocchi(compiti, _scrivi, par, stampa)
        # statiche non ancora in cache: una sola lettura
        if stat_ds and (ix.statico(experiment, griglia, bbox) is None or (RISCARICA if riscarica is None else riscarica)):
            _somma("statiche_miss", 1)
            st_ = sub[stat_ds]
            st_ = (st_.isel(time=0, drop=True) if "time" in st_.dims else st_).load()
            f = Path(cache_dir) / "anni" / f"{experiment}_{griglia}" / f"static_{ha}.nc"
            IX.scrivi_netcdf_atomico(st_, f)
            ix.registra(f, experiment, griglia, origine="nuovo")
            ix.salva()
        sv = ix.statico(experiment, griglia, bbox)
        static = [v for v in E.STATIC_VARS if (sv and v in sv["variabili"])]
        t_rete += time.perf_counter() - t_blocco
    for y, (sc, m, _, _) in p["per_anno"].items():
        if not m:
            _somma("anni_hit", 1)
    # ---- viste (file con esattamente area, periodo e variabili richiesti)
    ix_pass = IX.indice(cache_dir, sincronizza=False)
    p2 = piano(experiment, gdf, variables, start, end, mode, cache_dir, riscarica=False) if p["anni_da_scaricare"] else p
    if any(m for (_, m, _, _) in p2["per_anno"].values()):
        raise RuntimeError("cache incompleta dopo il download: " + str([y for y, (_, m, _, _) in p2["per_anno"].items() if m]))
    res0 = None
    files = {}
    for y, (sc, m, ys, ye) in p2["per_anno"].items():
        res = sc[variables[0]]["passo_lat"]
        iv = _intervallo(bbox, res)
        files[y] = _vista(ix_pass, cache_dir, list(sc.values()), variables, iv, ys, ye, f"{y}.nc")
        res0 = res
    sf = None
    if static:
        sf = _vista(ix_pass, cache_dir, [sv], static, _intervallo(bbox, res0), None, None, "static.nc")
        _somma("statiche_hit" if not p["anni_da_scaricare"] else "dataset_hit", 0)
        _somma("statiche_hit", 1)
    # ---- maschera dalle celle del file (select_region e un'operazione sulle coordinate)
    with xr.open_dataset(files[min(files)]) as d0:
        ref = d0.isel(time=0, drop=True).load()
    if sf is not None:
        with xr.open_dataset(sf) as ds_:
            ref = ref.assign({v: ds_[v].load() for v in ds_.data_vars})
    _, mask = E.select_region(ref, gdf, land_only)
    # tempo di lettura dalla cache = tempo totale della funzione meno il tempo passato in rete (prima contava anche il download); il tempo di parete in rete e a parte
    _somma("secondi_download_parete", t_rete)
    _somma("secondi_lettura_cache", max(0.0, time.perf_counter() - t_lett - t_rete))
    attrs = dict(experiment=experiment, mode=plan["mode"], start=start, end=end)
    if lazy:
        import edh_raw as RAW
        return RAW.RawAnnuale(files, static=sf, attrs=attrs, variabili=list(variables) + list(static)), mask, plan
    parts = []
    for y in sorted(files):
        with xr.open_dataset(files[y]) as d:
            parts.append(d.load())
    raw = xr.concat(parts, dim="time")
    del parts
    if sf is not None:
        with xr.open_dataset(sf) as d:
            raw = raw.assign({v: d[v].load() for v in static})
    raw.attrs.update(attrs)
    return raw, mask, plan


def _extract_chiave(experiment, gdf, variables=None, start=None, end=None, mode="auto", token=None,
                    cache_dir="/content/edh_cache", ds=None, max_gb=3.0, land_only=False, lazy=False, blocco_anni=1, workers=None):
    """[Per punti (dim site) e come ripiego] Come edh_climate.extract (stessi argomenti e risultato: raw, mask, plan), con cache per anno condivisa tra richieste con date diverse.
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


def cache_indice_report(cache_dir="/content/edh_cache"):
    """Cosa c'e nell'indice della cache: per esperimento e griglia, i file, gli anni coperti (primo-ultimo e quanti), le variabili e i MB; e i file in quarantena."""
    cache_dir = radice(cache_dir)
    ix = IX.indice(cache_dir)
    rows = []
    for k, o in sorted(ix.riepilogo().items()):
        esp, gr = k.split("|")
        a = o["anni"]
        rows.append(dict(esperimento=esp, griglia=gr, file=o["file"], anni=(f"{a[0]}-{a[-1]} ({len(a)})" if a else "-"), variabili=",".join(o["variabili"]), mb=o["mb"]))
    q = Path(cache_dir) / "_quarantena"
    df = pd.DataFrame(rows, columns=["esperimento", "griglia", "file", "anni", "variabili", "mb"])
    df.attrs["quarantena"] = len(list(q.glob("*"))) if q.exists() else 0
    return df
