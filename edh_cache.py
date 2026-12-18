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
import contextlib
import os
import threading
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path

import pandas as pd
import xarray as xr

import edh_cache_drive as DRV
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
AVANZAMENTO = None         # edh_avanzamento.Avanzamento attivo (impostato da con_avanzamento): se presente, ogni download riporta anni, MB e tempo residuo; mai cambia i risultati
_NON_RIPROVARE = (MemoryError, ValueError, KeyError, TypeError, AttributeError, AssertionError, NotImplementedError)


@contextlib.contextmanager
def con_avanzamento(av):
    """Attiva per la durata del blocco l'avanzamento a video dei download (edh_avanzamento.Avanzamento)."""
    global AVANZAMENTO
    prima = AVANZAMENTO
    AVANZAMENTO = av
    try:
        yield av
    finally:
        AVANZAMENTO = prima


def _avanza(nome, k=1):
    """Una unita di avanzamento del contatore `nome` per il recorder in ascolto (lettura per anno dalla cache). Non fa nulla senza ascoltatori."""
    try:
        import edh_performance as PF
        PF.avanza(nome, k)
    except Exception:
        pass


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


def piano(experiment, gdf, variables=None, start=None, end=None, mode="auto", cache_dir="/content/edh_cache", riscarica=None, diagnosi=True):
    """Piano senza scaricare nulla: per ogni anno le variabili che si leggono dalla cache e quelle da scaricare.
    Ritorna dict(anni_cache, anni_da_scaricare, per_anno={anno: (scelte, mancanti, ys, ye)}, griglia, mode, copertura {anno: {variabile: [file]}},
    parziali {anno: {variabile: [intervalli di celle da scaricare]}}, anni_parziali (anni con celle gia in cache: si scarica solo il resto), motivi {anno: [frasi]})."""
    variables = list(variables or E.CORE_VARS)
    p0, p1 = E.PERIODS[experiment]
    start, end = start or p0, end or p1
    plan = E.plan_request(gdf, variables, start, end, mode, 1e9)
    griglia = "era5" if experiment == "ERA5" else IX.classe_griglia(plan["mode"])
    cache_dir = radice(cache_dir)
    DRV.assicura(cache_dir)                                       # CACHE_SU_DRIVE: ripristino da Drive PRIMA di leggere l'indice (no-op se spento o gia fatto)
    ix = IX.indice(cache_dir)
    riscarica = RISCARICA if riscarica is None else riscarica
    per_anno, coperture, parziali, motivi = {}, {}, {}, {}
    for y in range(int(start[:4]), int(end[:4]) + 1):
        ys, ye = max(start, f"{y}-01-01"), min(end, f"{y}-12-31")
        for _ in range(4):                          # un file incoerente va in quarantena e il piano si rifa senza di lui
            if riscarica:
                cp = dict(scelte={}, copertura={}, mancanti=list(variables), parziali={}, celle={}, unione=[])
            else:
                cp = ix.copertura_anno(experiment, griglia, ys, ye, variables, gdf.total_bounds)
            voci_usate = {id(v): v for lista in cp["copertura"].values() for v in lista}
            cattivi = [v for v in voci_usate.values() if not _file_valido(ix, v["file"], v["anno"])]
            if not cattivi:
                break
        per_anno[y] = (cp["scelte"], cp["mancanti"], ys, ye)
        coperture[y], parziali[y] = cp["copertura"], cp["parziali"]
        if cp["mancanti"] and diagnosi:
            motivi[y] = ["RISCARICA attivo: la cache e ignorata"] if riscarica else ix.diagnosi_anno(experiment, griglia, ys, ye, variables, gdf.total_bounds, cp)
    da_scaricare = sorted(y for y, (sc, m, _, _) in per_anno.items() if m)
    solo_parte = [y for y in da_scaricare if parziali[y]]
    return dict(anni_cache=len(per_anno) - len(da_scaricare), anni_da_scaricare=len(da_scaricare), anni=da_scaricare, per_anno=per_anno, griglia=griglia,
                mode=plan["mode"], plan=plan, start=start, end=end, variables=variables, copertura=coperture, parziali=parziali, motivi=motivi,
                anni_parziali=solo_parte, usa_unione=any(len(lista) > 1 for cv in coperture.values() for lista in cv.values()))


def _anni_testo(anni):
    """'1990-2014' per anni consecutivi, altrimenti l'elenco (al massimo 8 anni)."""
    a = sorted(anni)
    if len(a) > 2 and a[-1] - a[0] + 1 == len(a):
        return f"{a[0]}-{a[-1]}"
    return ", ".join(str(x) for x in a[:8]) + ("..." if len(a) > 8 else "")


def motivi_raggruppati(p):
    """[(testo anni, frase)] dei motivi per cui gli anni non sono in cache, con gli anni che hanno lo stesso motivo raggruppati."""
    per_frase = {}
    for y, frasi in sorted(p.get("motivi", {}).items()):
        for f in frasi:
            per_frase.setdefault(f, []).append(y)
    return [(_anni_testo(a), f) for f, a in per_frase.items()]


def _annuncia(experiment, p, stampa=True):
    msg = (f"[cache] {experiment} ({p['griglia']}) {p['start'][:4]}-{p['end'][:4]}: da cache: {p['anni_cache']} anni, da scaricare: {p['anni_da_scaricare']} anni"
           + (f" ({', '.join(str(a) for a in p['anni'][:6])}{'...' if len(p['anni']) > 6 else ''})" if p["anni_da_scaricare"] else ""))
    if p.get("anni_parziali"):
        msg += f"; di questi {len(p['anni_parziali'])} hanno gia una parte delle celle in cache: si scaricano solo le celle mancanti"
    if stampa:
        print(msg, flush=True)
        for anni, frase in motivi_raggruppati(p):
            print(f"[cache]   motivo ({anni}): {frase}", flush=True)
    return msg


def _hash_coord(d):
    lat, lon = d.latitude.values, d.longitude.values
    return hashlib.md5(json.dumps([round(float(lat.min()), 5), round(float(lat.max()), 5), int(lat.size), round(float(lon.min()), 5),
                                   round(float(lon.max()), 5), int(lon.size)]).encode()).hexdigest()[:8]


def _pezzo(dsx, vs, iv):
    """Rettangolo di celle (intervallo reale lat_a, lat_b, lon_a, lon_b) delle variabili vs: la parte mancante da scaricare."""
    return dsx[vs].sel(latitude=slice(iv[0], iv[1]), longitude=slice(iv[2], iv[3]))


def _vista(ix, cache_dir, voci, variables, iv, ys, ye, nome, per_var=None):
    """Percorso di un file con ESATTAMENTE le celle, il periodo e le variabili richiesti: il file della cache se coincide, altrimenti una vista ritagliata
    (cache_dir/_viste/<impronta>/<nome>, scritta una volta e riusata). Nessun dato di rete."""
    voci = sorted(voci, key=lambda v: v["file"])
    uniche = {v["file"]: v for v in voci}
    per_var = {x: {v["file"] for v in l} for x, l in (per_var or {}).items()}      # file da usare per ciascuna variabile (copertura per unione)
    if len(uniche) == 1:
        v = next(iter(uniche.values()))
        p = ix.percorso_voce(v["file"])
        if set(v["variabili"]) == set(variables) and (v["tipo"] == "statico" or (v["inizio"][:10] == ys[:10] and v["fine"][:10] == ye[:10])):
            with xr.open_dataset(p) as d:
                n = len(_ritaglia(d, iv, None, None).latitude), len(_ritaglia(d, iv, None, None).longitude)
                if n == (v["n_lat"], v["n_lon"]):
                    return p
    h = hashlib.md5(json.dumps([[v["file"], v["byte"], v["mtime"]] for v in uniche.values()] + [sorted(variables), [round(x, 6) for x in iv], ys, ye, nome] + ([sorted((x, sorted(f)) for x, f in per_var.items())] if len(uniche) > 1 else []),
                                default=str).encode()).hexdigest()[:12]
    dest = Path(cache_dir) / "_viste" / h / nome
    if dest.exists() and IX.valida_file(dest, None if nome.startswith("static") else int(ys[:4]))[0]:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    pezzi, attrs_glob = {}, None
    for v in uniche.values():
        with xr.open_dataset(ix.percorso_voce(v["file"])) as d:
            attrs_glob = dict(d.attrs) if attrs_glob is None else attrs_glob
            vs = [x for x in variables if x in d.data_vars and (x not in per_var or v["file"] in per_var[x])]
            taglio = _ritaglia(d[vs], iv, None if v["tipo"] == "statico" else ys, None if v["tipo"] == "statico" else ye).load()
            for x in vs:
                pezzi.setdefault(x, []).append(taglio[x])
    parti = {}
    for x, lista in pezzi.items():
        # un solo file: il ritaglio com'e; piu file (area coperta dall'unione): le celle di uno riempiono quelle che mancano all'altro (valori identici dove si sovrappongono)
        r = lista[0]
        for altro in lista[1:]:
            r = r.combine_first(altro)
        r.attrs = lista[0].attrs
        parti[x] = r.astype(lista[0].dtype, copy=False) if r.dtype != lista[0].dtype else r
    out = xr.Dataset(parti, attrs=attrs_glob)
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
    risorse = {c[0]: (frozenset(c[2]) if len(c) > 2 and c[2] else frozenset()) for c in compiti}   # chunk che un blocco usa: due blocchi con risorse in comune non partono insieme
    coda = [(c[0], c[1]) for c in compiti]
    tentativi = {c[0]: 0 for c in coda}
    in_corso = {}
    with ThreadPoolExecutor(max_workers=4) as ex:
        while coda or in_corso:
            occupate = set().union(*[risorse[v[0]] for v in in_corso.values()]) if in_corso else set()
            while coda and len(in_corso) < n:
                k = next((i for i, c in enumerate(coda) if not (risorse[c[0]] & occupate)), None)
                if k is None:
                    break                                           # tutti i blocchi in coda toccano chunk in lettura: si aspetta
                chiave, fn = coda.pop(k)
                occupate |= risorse[chiave]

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
                        if AVANZAMENTO is not None:
                            AVANZAMENTO.a_capo()
                        print(f"[cache] errore su {chiave} ({type(e).__name__}); tentativo {tentativi[chiave] + 1} di {RETRY}, concorrenza {n}", flush=True)
                    _sleep(BACKOFF_S * 2 ** (tentativi[chiave] - 1))
                    coda.insert(0, (chiave, fn))
                    continue
                _somma("secondi_download", dt)
                scrivi(chiave, ris)


def _tetto_blocco(sub, variabili, frazione=0.3):
    """Anni massimi di un blocco di lettura: BLOCCO_MAX_ANNI (5) ridotti finche il picco stimato dai chunk reali (edh_era5_memoria.stima_lettura) sta in `frazione` della RAM disponibile."""
    import edh_era5_memoria as EM
    import edh_memoria as MEM
    tetto = EM.BLOCCO_MAX_ANNI
    try:
        disp = MEM.ram_disponibile_mb()
        while tetto > 1 and disp and EM.stima_lettura(sub, variabili, tetto, 1)["picco_mb"] > frazione * disp:
            tetto -= 1
    except Exception:
        pass
    return tetto


def extract(experiment, gdf, variables=None, start=None, end=None, mode="auto", token=None,
            cache_dir="/content/edh_cache", ds=None, max_gb=3.0, land_only=False, lazy=False, blocco_anni=None, workers=None,
            parallelo=None, riscarica=None, stampa=True, solo_scarico=False):
    """Come edh_climate.extract (stessi argomenti e risultato: raw, mask, plan) con la cache per anno INDIPENDENTE da finestra, area e ordine delle variabili.
    Per ogni anno e variabile si cerca nell'indice (edh_cache_indice) un file che contenga il periodo e l'area richiesti (anche piu grande: si ritaglia) e si
    scaricano SOLO gli anni, le variabili e l'area che mancano. Prima di partire stampa 'da cache: N anni, da scaricare: M anni'.
    ds puo essere un Dataset o una funzione senza argomenti che lo apre solo se serve scaricare (con tutto in cache non si tocca la rete).
    parallelo: letture di rete in parallelo (predefinito PARALLELO_DOWNLOAD, massimo 4; la scrittura su disco e di un solo thread); riscarica=True ignora la cache.
    Per i punti (dim 'site') si usa la cartella con chiave esatta, come prima. lazy, workers come in edh_climate.extract (workers=None: tutte le variabili insieme, thread di I/O).
    blocco_anni=None (predefinito; dal 18/12/2026 unita di lettura): i chunk in tempo toccati si leggono a tratti di chunk CONSECUTIVI (edh_lettura.unita_lettura, al piu BLOCCO_MAX_ANNI anni di ore
    e entro la RAM), ognuno una sola volta e per intero anche se non e allineato agli anni; poi si scrivono i file annuali (un anno a cavallo di due unita si assembla dai due pezzi).
    Unita diverse non hanno chunk in comune: nessun chunk si rilegge e le unita vanno in parallelo. Un numero (1 = un anno per richiesta come prima) impone blocchi di anni. I valori scritti non cambiano.
    solo_scarico=True: scarica e salva in cache SOLO quanto manca (stesso piano, stesse variabili) e ritorna (None, None, plan) senza costruire viste ne leggere i dati: RAM minima,
    serve alla cella «6-1 Scarica i dati del modello» del notebook."""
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
    if sv is None and note and p["usa_unione"] and not p["anni_da_scaricare"]:
        # anni coperti dall'unione di piu file ma nessun file statico copre tutta l'area: le statiche (senza tempo, pochi KB) si leggono una volta sull'intera area
        t0 = time.perf_counter()
        dsx = _ds()
        t_rete += time.perf_counter() - t0
        nomi = [v for v in note if v in dsx.data_vars]
        if nomi:
            st_, _m = E.select_region(dsx[nomi], gdf, False)
            st_ = (st_.isel(time=0, drop=True) if "time" in st_.dims else st_).load()
            f = Path(cache_dir) / "anni" / f"{experiment}_{griglia}" / f"static_{_hash_coord(st_)}.nc"
            f.parent.mkdir(parents=True, exist_ok=True)
            IX.scrivi_netcdf_atomico(st_, f)
            ix.registra(f, experiment, griglia, origine="nuovo")
            DRV.notifica(f)
            ix.salva()
            _somma("statiche_miss", 1)
            sv = ix.statico(experiment, griglia, bbox)
            static = [v for v in E.STATIC_VARS if (sv and v in sv["variabili"])]
    sub = mask = None
    # ---- download dei mancanti
    if p["anni_da_scaricare"]:
        t_blocco = time.perf_counter()
        dsx = _ds()
        stat_ds = [v for v in E.STATIC_VARS if v in dsx.data_vars]
        manc_tot = sorted({v for (_, m, _, _) in p["per_anno"].values() for v in m}, key=variables.index)
        sub, mask = E.select_region(dsx[manc_tot + stat_ds], gdf, land_only)
        anni_m = p["anni"]
        cartella = Path(cache_dir) / "anni" / f"{experiment}_{griglia}"
        cartella.mkdir(parents=True, exist_ok=True)
        # lavori di ogni anno: (variabili, rettangolo) con rettangolo None = intera area richiesta, altrimenti il solo rettangolo di celle mancanti
        gruppi = {}
        for y in anni_m:
            per_rett = {}
            parz = p["parziali"].get(y, {})
            for x in p["per_anno"][y][1]:
                for key in (parz.get(x) or [None]):
                    per_rett.setdefault(key, []).append(x)
            for key, vs in per_rett.items():
                gruppi.setdefault((tuple(vs), key), []).append(y)
        import edh_lettura as LET
        auto = blocco_anni is None
        B = max(1, int(blocco_anni or 1))
        if auto:
            B = _tetto_blocco(sub, manc_tot)
        compiti, meta, unita_meta, stato_gr = [], {}, {}, {}
        sfx = lambda key: "" if key is None else f":celle {tuple(round(x, 4) for x in key)}"
        for gi, ((vs, key), ys_) in enumerate(sorted(gruppi.items(), key=lambda kv: (kv[0][0], str(kv[0][1])))):
            pezzo = sub if key is None else _pezzo(dsx, list(vs), key)
            unita, blocchi = None, []
            if auto:
                ref = max((pezzo[v] for v in vs if v in pezzo.data_vars), key=LET.anni_per_chunk, default=None)
                if ref is not None:
                    unita = LET.unita_lettura(ref, ys_, lambda y: (p["per_anno"][y][2], p["per_anno"][y][3]), LET.chunk_per_unita(ref, B))
                    if unita is None:
                        blocchi = LET.blocchi_allineati(ys_, ref, lambda y: (p["per_anno"][y][2], p["per_anno"][y][3]), tetto=B)
                else:
                    blocchi = [[y] for y in sorted(ys_)]
            else:
                cur = []
                for y in ys_:
                    if cur and (y != cur[-1] + 1 or len(cur) >= B):
                        blocchi.append(cur)
                        cur = []
                    cur.append(y)
                if cur:
                    blocchi.append(cur)
            if unita is not None:
                stato_gr[gi] = dict(attesi={y: {i for i, u in enumerate(unita) if y in u["anni"]} for y in ys_}, pezzi={}, vuoto=False, vs=list(vs))
                for i, u in enumerate(unita):
                    chiave = f"{vs}:{u['anni'][0]}-{u['anni'][-1]}:chunk {u['chunk'][0]}-{u['chunk'][-1]}" + sfx(key)
                    meta[chiave] = (list(vs), u["anni"], key)
                    unita_meta[chiave] = (gi, i)
                    ris = frozenset((v, c) for v in vs if v in pezzo.data_vars for c in u["chunk"])         # chunk letti dall'unita: unita diverse non ne condividono, quindi partono tutte insieme
                    compiti.append((chiave, (lambda vs=list(vs), u=u, pezzo=pezzo: E.carica_anno(pezzo, vs, u["inizio"], u["fine"], ds=dsx, workers=workers)), ris))
                continue
            for b in blocchi:
                chiave = f"{vs}:{b[0]}-{b[-1]}" + sfx(key)
                bs, be = p["per_anno"][b[0]][2], p["per_anno"][b[-1]][3]
                meta[chiave] = (list(vs), b, key)
                ris = frozenset((v, c) for v in vs if v in pezzo.data_vars for c in LET.ids_chunk_tempo(pezzo[v], bs, be))   # chunk in tempo toccati: due blocchi con un chunk in comune non partono insieme
                compiti.append((chiave, (lambda vs=list(vs), bs=bs, be=be, pezzo=pezzo: E.carica_anno(pezzo, vs, bs, be, ds=dsx, workers=workers)), ris))
        if any(k is None for (_, k) in gruppi):
            E.controllo_volume(sub, manc_tot, f"{anni_m[0]}-01-01", f"{anni_m[-1]}-12-31", lazy=True, max_gb=max_gb, anni_blocco=B)
        else:                                                    # solo pezzi: il volume e quello del pezzo piu grande
            gr = max((_pezzo(dsx, list(vs), key) for (vs, key) in gruppi), key=lambda d: d.sizes["latitude"] * d.sizes["longitude"])
            E.controllo_volume(gr, manc_tot, f"{anni_m[0]}-01-01", f"{anni_m[-1]}-12-31", lazy=True, max_gb=max_gb, anni_blocco=B)
        blk = None
        if AVANZAMENTO is not None:
            pezzi, visti = {}, set()
            for _c, (_vs, _b, _k) in meta.items():
                for y in _b:
                    if _c in unita_meta:
                        if (unita_meta[_c][0], y) in visti:
                            continue                                  # un anno a cavallo di piu unita dello stesso gruppo conta una volta
                        visti.add((unita_meta[_c][0], y))
                    pezzi[y] = pezzi.get(y, 0) + 1
            blk = AVANZAMENTO.blocco(f"{experiment} griglia {griglia}", pezzi)
        par = PARALLELO_DOWNLOAD if parallelo is None else parallelo
        try:
            import edh_era5_memoria as EM
            st = EM.stima_lettura(sub, manc_tot, B, 1)
            disp = __import__("edh_memoria").ram_disponibile_mb()
            while par > 1 and disp and par * st["picco_mb"] > 0.6 * disp:
                par -= 1                                          # troppa RAM per tanti blocchi insieme
        except Exception:
            pass

        def _scrivi_anno(y, vs, anno, ha):
            _, _, ys, ye = p["per_anno"][y]
            hv = hashlib.md5(",".join(sorted(vs)).encode()).hexdigest()[:8]
            f = cartella / f"{y}_{ys[5:]}_{ye[5:]}_{hv}_{ha}.nc"
            IX.scrivi_netcdf_atomico(anno, f)
            ix.registra(f, experiment, griglia, origine="nuovo", hash_contenuto=True)
            DRV.notifica(f)                                       # CACHE_SU_DRIVE: copia in sfondo subito dopo ogni anno (non aspetta)
            _somma("anni_miss", 1)

        def _dopo_scrittura():
            ix.salva()
            if LET.configurazione()["cache"]:
                LET.pota_cache()                                  # cache dei chunk: oltre il tetto in GB si tolgono i file piu vecchi (un chunk tolto si riscarica se serve)

        def _scrivi(chiave, blocco):
            vs, anni_b, key = meta[chiave]
            mb_blocco = float(blocco.nbytes) / 1e6
            _somma("mb_scaricati", mb_blocco)
            vuoto = not blocco.sizes.get("latitude") or not blocco.sizes.get("longitude")      # rettangolo fuori dal dominio del dataset: niente da scrivere
            if chiave in unita_meta:                              # unita allineata ai chunk: gli anni si scrivono quando hanno tutti i pezzi
                gi, i = unita_meta[chiave]
                st = stato_gr[gi]
                st["vuoto"] = st["vuoto"] or vuoto
                if blk is not None:
                    blk.scritto([], mb_blocco)
                scritti = False
                for y in anni_b:
                    st["attesi"][y].discard(i)
                    if not vuoto:
                        st["pezzi"].setdefault(y, {})[i] = blocco
                    if st["attesi"][y]:
                        continue
                    pz = st["pezzi"].pop(y, {})
                    if pz and not st["vuoto"]:
                        _, _, ys, ye = p["per_anno"][y]
                        parti = [pz[k].sel(time=slice(ys, ye)) for k in sorted(pz)]
                        anno = parti[0] if len(parti) == 1 else xr.concat(parti, dim="time", combine_attrs="override")
                        lat, lon = anno.latitude.values, anno.longitude.values
                        ha = hashlib.md5(json.dumps([round(float(lat.min()), 5), round(float(lat.max()), 5), int(lat.size), round(float(lon.min()), 5),
                                                      round(float(lon.max()), 5), int(lon.size)]).encode()).hexdigest()[:8]
                        _scrivi_anno(y, vs_gr(gi), anno, ha)
                        scritti = True
                        del anno, parti
                    del pz
                    if blk is not None:
                        blk.scritto([y], 0.0)
                if scritti:
                    _dopo_scrittura()
                return
            if vuoto:
                if blk is not None:
                    blk.scritto(anni_b, mb_blocco)
                return
            lat, lon = blocco.latitude.values, blocco.longitude.values
            ha = hashlib.md5(json.dumps([round(float(lat.min()), 5), round(float(lat.max()), 5), int(lat.size), round(float(lon.min()), 5),
                                          round(float(lon.max()), 5), int(lon.size)]).encode()).hexdigest()[:8]
            for y in anni_b:
                _, _, ys, ye = p["per_anno"][y]
                anno = blocco.sel(time=slice(ys, ye))
                _scrivi_anno(y, vs, anno, ha)
                del anno
            _dopo_scrittura()
            if blk is not None:
                blk.scritto(anni_b, mb_blocco)

        vs_gr = lambda gi: stato_gr[gi]["vs"]

        try:
            _scarica_blocchi(compiti, _scrivi, par, stampa)
        except BaseException:
            if blk is not None:
                blk.chiudi(errore=True)
            raise
        if blk is not None:
            blk.chiudi()
        # statiche non ancora in cache: una sola lettura
        if stat_ds and (ix.statico(experiment, griglia, bbox) is None or (RISCARICA if riscarica is None else riscarica)):
            _somma("statiche_miss", 1)
            st_ = sub[stat_ds]
            st_ = (st_.isel(time=0, drop=True) if "time" in st_.dims else st_).load()
            f = Path(cache_dir) / "anni" / f"{experiment}_{griglia}" / f"static_{_hash_coord(st_)}.nc"
            IX.scrivi_netcdf_atomico(st_, f)
            ix.registra(f, experiment, griglia, origine="nuovo")
            DRV.notifica(f)
            ix.salva()
        sv = ix.statico(experiment, griglia, bbox)
        static = [v for v in E.STATIC_VARS if (sv and v in sv["variabili"])]
        t_rete += time.perf_counter() - t_blocco
        t0 = time.perf_counter()
        DRV.dopo_download(cache_dir, stampa)                      # CACHE_SU_DRIVE: specchio su Drive dei file nuovi (errori = solo avviso)
        t_rete += time.perf_counter() - t0
    if solo_scarico:
        return None, None, plan                                   # cella 6-1: nessuna vista, nessuna lettura, nessun calcolo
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
        cop = p2["copertura"][y]
        voci_y = list({v["file"]: v for lista in cop.values() for v in lista}.values())
        files[y] = _vista(ix_pass, cache_dir, voci_y, variables, iv, ys, ye, f"{y}.nc", per_var=cop if len(voci_y) > 1 else None)
        _avanza("lettura")                                        # N/49 nella cella 6 (recorder con progresso)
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
    DRV.assicura(cache_dir)                                       # CACHE_SU_DRIVE: ripristino da Drive prima di cercare i file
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
            DRV.notifica(files[y])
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
                DRV.notifica(sf)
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
            DRV.notifica(sf)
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


def _estensione_file(vs):
    if not vs:
        return "-"
    return (f"lat {min(v['lat_min'] for v in vs):.3f}-{max(v['lat_max'] for v in vs):.3f}, "
            f"lon {min(v['lon_min'] for v in vs):.3f}-{max(v['lon_max'] for v in vs):.3f}")


def diagnostica(zones, cache_dir="/content/edh_cache", hist_window=(1990, 2014), fut_window=(2026, 2049), variabili=None, variabili_standard=None,
                pad_cells=1, standard=True, stampa=True, buffer_km=1.0):
    """Riepilogo della cache e confronto con l'area richiesta, senza scaricare nulla e senza aprire il dataset: per ogni finestra e griglia dice quanti anni sono in cache,
    quanti hanno solo una parte delle celle (si scaricano le sole celle mancanti) e quanti si scaricano per intero, con il MOTIVO (variabili mancanti, area non coperta con
    lat/lon richiesti e del file, nessun file per l'esperimento o il periodo, file in quarantena o non classificabili). zones: GeoDataFrame delle zone (come nella
    sezione 6); l'area richiesta e quella dell'estrazione della pipeline (zone piu pad_cells celle da 0,044 gradi, come edh_contract.extraction_bbox; la radiazione standard usa lo stesso rettangolo). Ritorna dict(riepilogo, blocchi, motivi, testo).
    Provato con cache sintetiche; l'esito sui dati EDH reali dipende dal contenuto della cache dell'utente."""
    import edh_contract as CT
    cache_dir = radice(cache_dir)
    root = Path(cache_dir)
    righe = []
    ix = IX.indice(cache_dir)
    files = [f for f in root.rglob("*.nc") if not ({"_viste", "_quarantena"} & set(f.relative_to(root).parts))] if root.exists() else []
    mb = sum(f.stat().st_size for f in files) / 1e6
    indicizzati = {v["file"] for v in ix.voci.values()}
    n_ind = sum(1 for f in files if str(f.relative_to(root)) in indicizzati or str(f) in indicizzati)
    q = root / "_quarantena"
    n_q = len(list(q.glob("*"))) if q.exists() else 0
    n_nc = sum(1 for v in ix.voci.values() if v["tipo"] == "anno" and v["esperimento"] is None)
    righe.append(f"Cache: {cache_dir} - {'esiste' if root.exists() else 'NON ESISTE'}; {len(files)} file .nc, {mb:.1f} MB; indicizzati {n_ind}; "
                 f"in quarantena {n_q}; non classificabili (mai riusati) {n_nc}")
    rep = cache_indice_report(cache_dir)
    for _, r in rep.iterrows():
        righe.append(f"  {r['esperimento']}|{r['griglia']}: {r['file']} file, anni {r['anni']}, variabili {r['variabili']}, {r['mb']} MB")
    vf = list(variabili or E.CORE_VARS)
    vs_std = list(variabili_standard) if variabili_standard else None
    if standard and vs_std is None:
        try:
            import edh_radiation as RAD
            vs_std = list(RAD.STD_WANTED)
        except Exception:
            vs_std = ["skt", "avg_sdswrf", "avg_sdlwrf", "avg_snswrf", "avg_snlwrf", "avg_tdswrf", "tcc"]
    blocchi, motivi = [], {}
    try:
        import edh_pipeline as PIPE
        zone = PIPE.prepare_zones(zones, buffer_km=buffer_km)
    except Exception:
        zone = zones
    bbox = CT.extraction_bbox(zone, pad_cells=pad_cells, res_deg=E.RES_DEG["timeseries"])
    for esp, (a0, a1) in (("historical", hist_window), ("SSP3-7.0", fut_window)):
        for modo, vv in (("timeseries", vf),) + ((("standard", vs_std),) if standard else ()):
            try:
                p = piano(esp, bbox, vv, f"{int(a0)}-01-01", f"{int(a1)}-12-31", modo, cache_dir, riscarica=False)
            except Exception as e:                           # es. periodo fuori dai limiti dell'esperimento
                righe.append(f"{esp} ({modo}) {a0}-{a1}: piano non calcolabile: {type(e).__name__}: {str(e)[:160]}")
                continue
            w, s_, e_, n_ = (float(x) for x in bbox.total_bounds)
            n_anni = len(p["per_anno"])
            parz = len(p["anni_parziali"])
            interi = p["anni_da_scaricare"] - parz
            ixc = IX.indice(cache_dir, sincronizza=False)
            fv = [v for v in ixc.voci.values() if v["tipo"] == "anno" and v["esperimento"] == esp and v["griglia"] == p["griglia"]]
            righe.append(f"{esp} ({p['griglia']}) {a0}-{a1}: richiesta lat {s_:.3f}-{n_:.3f}, lon {w:.3f}-{e_:.3f}; variabili {', '.join(vv)}")
            righe.append(f"  anni {n_anni}: in cache {p['anni_cache']}, con solo una parte delle celle {parz}, da scaricare per intero {interi}; file in cache: {_estensione_file(fv)}")
            for anni, frase in motivi_raggruppati(p):
                righe.append(f"  motivo ({anni}): {frase}")
            motivi[f"{esp}|{p['griglia']}"] = motivi_raggruppati(p)
            blocchi.append(dict(esperimento=esp, griglia=p["griglia"], anni=n_anni, in_cache=p["anni_cache"], parziali=parz, da_scaricare_interi=interi,
                                area_richiesta=f"lat {s_:.3f}-{n_:.3f}, lon {w:.3f}-{e_:.3f}", area_file=_estensione_file(fv)))
    testo = "\n".join(righe)
    if stampa:
        print(testo, flush=True)
    return dict(riepilogo=rep, blocchi=pd.DataFrame(blocchi), motivi=motivi, testo=testo)
