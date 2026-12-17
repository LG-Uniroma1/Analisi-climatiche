# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Lettura da Earth Data Hub (zarr su HTTPS): diagnostica dei chunk, cache locale dei chunk, blocchi di anni allineati ai chunk e thread di I/O.

Perche (17/12/2026): nel caso reale della cella 6-1 (110 celle, 5 variabili, 4 anni in parallelo) gli anni arrivavano a gruppi di 4 ogni 17-18 minuti.
La causa piu probabile e l'amplificazione di lettura: ogni anno era una richiesta a se (blocco_anni = 1), lo zarr si legge a chunk interi (un chunk puo coprire
piu anni in tempo e un'area molto piu grande della regione in spazio) e non esisteva nessuna cache dei chunk, quindi 4 anni in parallelo scaricavano ciascuno
per se gli stessi chunk. Qui ci sono:
- `diagnostica_trasferimento` / `testo_trasferimento`: dai soli METADATI (nessun valore) chunk reali di ogni variabile, anni per chunk, celle per chunk, chunk e MB
  da trasferire per un anno contro i MB utili (fattore di amplificazione), richieste HTTP stimate per anno e per tutta l'estrazione contro la quota mensile;
- `apri_zarr`: apertura con la cache locale dei chunk di fsspec (simplecache) come raccomanda la documentazione di Earth Data Hub, con ripiego sull'apertura semplice;
- `ids_chunk_tempo` e `blocchi_allineati`: anni raggruppati per chunk in tempo, cosi gli anni dello stesso chunk non sono mai su worker diversi;
- `soglia_thread_io`: thread di I/O per la lettura di tutte le variabili insieme, limitati dalla RAM.
Nessuna di queste cose cambia i valori letti: cambia solo quante volte e come si leggono gli stessi chunk. Il layout reale dei chunk di Earth Data Hub non e
determinabile senza token: la diagnostica serve a leggerlo e il resto funziona con qualunque layout.
Fonte per la cache e la quota: https://earthdatahub.destine.eu/docs/data-access.html (500.000 richieste al mese, una richiesta HTTP per chunk, cache con fsspec simplecache)."""
import math
import os
import re
import shutil
import threading
import time
import warnings
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import numpy as np
import xarray as xr

ORE_ANNO = 8766.0
QUOTA_MENSILE = 500_000                       # richieste al mese (documentazione di Earth Data Hub)
CARTELLA_CHUNK = "/content/edh_chunk_cache"   # fuori da /content/edh_cache: lo specchio su Drive non la vede
IO_THREADS_MAX = 16
_CFG = {"cache": False, "cartella": CARTELLA_CHUNK, "max_gb": 20.0, "io_threads": 8}
_LOCK = threading.Lock()


def configura(cache_chunk=None, max_gb=None, io_threads=None, cartella=None):
    """Imposta cache dei chunk (True/False), tetto della cartella in GB, thread di I/O (1-16) e cartella. Ritorna la configurazione."""
    with _LOCK:
        if cache_chunk is not None:
            _CFG["cache"] = bool(cache_chunk)
        if max_gb is not None:
            _CFG["max_gb"] = float(max_gb)
        if io_threads is not None:
            _CFG["io_threads"] = int(min(max(1, int(io_threads)), IO_THREADS_MAX))
        if cartella is not None:
            _CFG["cartella"] = str(cartella)
        return dict(_CFG)


def configurazione():
    return dict(_CFG)


# ---------------------------------------------------------------------------------------------- apertura con cache dei chunk
def _senza_credenziali(url):
    """(url senza user:password, utente, password): la password non finisce nei nomi dei file della cache ne nei messaggi."""
    s = urlsplit(url)
    if s.username is None and s.password is None:
        return url, None, None
    host = s.hostname + (f":{s.port}" if s.port else "")
    return urlunsplit((s.scheme, host, s.path, s.query, s.fragment)), s.username, s.password


_PROTOCOLLO_CACHE = {"nome": None}


def _protocollo_cache():
    """Nome del protocollo fsspec della cache dei chunk: «edhcache» (simplecache con UNA sola richiesta per chunk nuovo) o, se non disponibile, «simplecache».
    La simplecache di fsspec, su un chunk non ancora in cache, chiede prima `exists` (che con HTTP e un GET completo) e poi scarica con un secondo GET: due richieste
    contro la quota per ogni chunk. Qui si scarica direttamente, in un file temporaneo rinominato a fine scarico (un trasferimento interrotto non lascia un chunk a meta
    nella cache); un chunk assente (404) resta FileNotFoundError, come per zarr senza cache. Stessa cartella, stessi nomi di file di simplecache."""
    if _PROTOCOLLO_CACHE["nome"]:
        return _PROTOCOLLO_CACHE["nome"]
    try:
        import fsspec
        from fsspec.implementations.cached import SimpleCacheFileSystem

        class EdhCacheFileSystem(SimpleCacheFileSystem):
            protocol = "edhcache"

            def _get_cached_file_before_open(self, path, **kwargs):
                fn = os.path.join(self.storage[-1], self._mapper(path))
                self._mkcache()
                self._cache_size = None
                tmp = f"{fn}.{os.getpid()}.{threading.get_ident()}.part"
                try:
                    self.fs.get_file(path, tmp)
                    os.replace(tmp, fn)
                except BaseException:
                    try:
                        os.remove(tmp)
                    except OSError:
                        pass
                    raise

            def _open(self, path, mode="rb", **kwargs):
                path = self._strip_protocol(path)
                if "r" in mode and "+" not in mode and not self._check_file(path):
                    self._get_cached_file_before_open(path, **kwargs)
                    fn = self._check_file(path)
                    if fn is None:
                        raise FileNotFoundError(path)
                    return open(fn, mode)
                return super()._open(path, mode=mode, **kwargs)

        fsspec.register_implementation("edhcache", EdhCacheFileSystem, clobber=True)
        _PROTOCOLLO_CACHE["nome"] = "edhcache"
    except Exception:
        _PROTOCOLLO_CACHE["nome"] = "simplecache"
    return _PROTOCOLLO_CACHE["nome"]


def _senza_token(testo):
    """Toglie user:password da ogni URL del testo (i messaggi di errore di rete possono contenere l'URL con il token)."""
    return re.sub(r"(https?://)[^/@\s]+@", r"\1***@", testo)


def apri_zarr(url, zarr_format=None, cartella=None, **kw):
    """xr.open_dataset(url, chunks={}, engine="zarr") con, se la cache dei chunk e accesa, la catena fsspec
    `asyncwrapper::simplecache::URL` della documentazione di Earth Data Hub: ogni chunk si scarica una sola volta nella cartella locale anche se serve a piu anni,
    a piu variabili o a piu thread in momenti diversi. Le credenziali dell'URL passano come autenticazione di base della sessione (non nei nomi dei file della cache).
    Qualunque errore nell'apertura con cache e un avviso e ripiega sull'apertura semplice (stessi dati, nessuna cache)."""
    zf = {} if zarr_format is None else {"zarr_format": zarr_format}
    if not _CFG["cache"] and cartella is None:
        return xr.open_dataset(url, chunks={}, engine="zarr", **zf, **kw)
    cart = str(cartella or _CFG["cartella"])
    try:
        pulito, utente, pw = _senza_credenziali(url)
        os.makedirs(cart, exist_ok=True)
        client = {"trust_env": True}
        if utente is not None:
            import aiohttp
            if hasattr(aiohttp, "encode_basic_auth"):
                client["headers"] = {"Authorization": aiohttp.encode_basic_auth(utente, pw or "")}
            else:
                client["auth"] = aiohttp.BasicAuth(utente, pw or "")
        proto = urlsplit(pulito).scheme
        pc = _protocollo_cache()
        so = {proto: {"client_kwargs": client}, pc: {"cache_storage": cart}, "asyncwrapper": {"asynchronous": True}}
        return xr.open_dataset(f"asyncwrapper::{pc}::{pulito}", storage_options=so, chunks={}, engine="zarr", **zf, **kw)
    except Exception as e:
        warnings.warn(f"Cache locale dei chunk non disponibile ({type(e).__name__}: {_senza_token(str(e))[:120]}): apertura senza cache (stessi dati).")
        return xr.open_dataset(url, chunks={}, engine="zarr", **zf, **kw)


def dimensione_cache_mb(cartella=None):
    tot = 0
    for p, _d, fs in os.walk(str(cartella or _CFG["cartella"])):
        for f in fs:
            try:
                tot += os.stat(os.path.join(p, f)).st_size
            except OSError:
                pass
    return tot / 1e6


def pota_cache(max_gb=None, cartella=None):
    """Se la cartella dei chunk supera `max_gb` toglie i file piu vecchi (per orario di modifica) fino a meta del tetto. Un chunk tolto si riscarica se serve:
    nessun risultato cambia. Ritorna i MB liberati."""
    cart = Path(cartella or _CFG["cartella"])
    tetto = float(max_gb if max_gb is not None else _CFG["max_gb"]) * 1e3
    if not cart.is_dir():
        return 0.0
    voci = []
    for p, _d, fs in os.walk(cart):
        for f in fs:
            fp = os.path.join(p, f)
            try:
                st = os.stat(fp)
                voci.append((st.st_mtime, st.st_size, fp))
            except OSError:
                pass
    tot = sum(v[1] for v in voci) / 1e6
    if tot <= tetto:
        return 0.0
    liberati = 0.0
    for _m, sz, fp in sorted(voci):
        if tot - liberati <= tetto / 2:
            break
        try:
            os.remove(fp)
            liberati += sz / 1e6
        except OSError:
            pass
    return liberati


# ---------------------------------------------------------------------------------------------- chunk in tempo, blocchi
def _asse(da, nome):
    return da.dims.index(nome) if nome in da.dims else None


def _bordi_tempo(da):
    """Indici di inizio dei chunk dask lungo il tempo (None se non dask o senza tempo)."""
    ax = _asse(da, "time")
    ch = getattr(da, "chunks", None)
    if ax is None or not ch:
        return None
    return np.concatenate([[0], np.cumsum(ch[ax])])


def ids_chunk_tempo(da, ys, ye):
    """Insieme degli indici dei chunk (lungo il tempo) toccati dal periodo [ys, ye]: solo metadati. Vuoto se i dati non sono dask."""
    bordi = _bordi_tempo(da)
    if bordi is None:
        return set()
    t = da.indexes["time"]
    i0 = int(t.searchsorted(np.datetime64(ys), side="left"))
    i1 = int(t.searchsorted(np.datetime64(ye) + np.timedelta64(1, "D"), side="left"))   # ye e un giorno (fine anno): include tutte le ore di quel giorno
    if i1 <= i0:
        return set()
    return set(range(int(np.searchsorted(bordi, i0, side="right") - 1), int(np.searchsorted(bordi, i1 - 1, side="right") - 1) + 1))


def anni_per_chunk(da):
    """Anni (ore / 8766) del chunk piu lungo nel tempo (0 se non dask)."""
    bordi = _bordi_tempo(da)
    if bordi is None or len(bordi) < 2:
        return 0.0
    return float(np.max(np.diff(bordi))) / ORE_ANNO


def blocchi_allineati(anni, riferimento, intervallo, tetto=5):
    """Raggruppa gli anni (ordinati) in blocchi di anni CONSECUTIVI allineati ai chunk in tempo di `riferimento` (DataArray dask): gli anni il cui punto di mezzo
    cade nello stesso chunk stanno nello stesso blocco (il chunk si legge una volta sola per blocco); un blocco non supera `tetto` anni. `intervallo(anno)` ritorna
    (inizio, fine) come testi 'AAAA-MM-GG'. Con dati non dask, o chunk piu corti di un anno, ogni anno e un blocco a se (come prima)."""
    anni = sorted(anni)
    bordi = _bordi_tempo(riferimento)
    if bordi is None or anni_per_chunk(riferimento) <= 1.0 + 1e-9:
        return [[y] for y in anni]
    t = riferimento.indexes["time"]

    def cid(y):
        a, b = intervallo(y)
        meta = np.datetime64(a) + (np.datetime64(b) - np.datetime64(a)) // 2
        return int(np.searchsorted(bordi, int(t.searchsorted(meta)), side="right") - 1)
    blocchi, cur, ck = [], [], None
    for y in anni:
        c = cid(y)
        if cur and (y != cur[-1] + 1 or c != ck or len(cur) >= tetto):
            blocchi.append(cur)
            cur = []
        cur.append(y)
        ck = c
    if cur:
        blocchi.append(cur)
    return blocchi


# ---------------------------------------------------------------------------------------------- thread di I/O limitati dalla RAM
def soglia_thread_io(righe_diag, disponibile_mb=None, max_thread=None, frazione=0.5):
    """Quanti thread di I/O usare: al massimo `max_thread` (predefinito la configurazione), ma tali che i chunk in lettura insieme (thread x chunk piu grande x 2:
    compresso e decompresso) stiano in `frazione` della RAM disponibile. Almeno 1. `righe_diag` = edh_memoria.diagnostica_dataset."""
    n = int(max_thread or _CFG["io_threads"])
    grandi = [r["chunk_mb"] for r in righe_diag if r.get("chunk_mb")]
    if not grandi or not disponibile_mb:
        return max(1, n)
    cm = max(grandi) * 2.0
    return int(max(1, min(n, int(frazione * disponibile_mb // cm))))


# ---------------------------------------------------------------------------------------------- diagnostica del trasferimento
def _prodotto(xs):
    p = 1
    for x in xs:
        p *= int(x)
    return p


def _pezzi_periodo(sv, ys, ye):
    """Chunk dask per asse di `sv` ritagliato su [ys, ye] (solo metadati)."""
    return sv.sel(time=slice(ys, ye)).chunks if "time" in sv.dims else sv.chunks


def _riga_variabile(ds, sub, v, anni):
    da, sv = ds[v], sub[v]
    if not hasattr(sv.data, "chunks") or not hasattr(da.data, "chunksize"):
        return dict(variabile=v, dask=False, dim=dict(da.sizes))
    dims = da.dims
    ax_t = dims.index("time") if "time" in dims else None
    dim_sp = [d for d in dims if d != "time"]
    csz = dict(zip(dims, (int(c) for c in da.data.chunksize)))
    isz = da.dtype.itemsize
    chunk_mb = _prodotto(csz.values()) * isz / 1e6
    enc = da.encoding or {}
    cod, shards = enc.get("chunks"), enc.get("shards")
    celle_chunk = _prodotto(csz[d] for d in dim_sp) if dim_sp else 1
    celle_reg = _prodotto(sv.sizes[d] for d in dim_sp) if dim_sp else 1
    ch_sp = [len(sv.chunks[dims.index(d)]) for d in dim_sp]
    n_sp = _prodotto(ch_sp) if ch_sp else 1
    ore_chunk = csz.get("time")
    # per anno: chunk toccati in tempo, richieste HTTP stimate, MB utili
    per_anno, ids_tot = {}, set()
    for y in anni:
        ys, ye = f"{y}-01-01", f"{y}-12-31"
        pz = _pezzi_periodo(sv, ys, ye)
        n_t = len(pz[ax_t]) if ax_t is not None else 1
        ids = ids_chunk_tempo(sv, ys, ye)
        ids_tot |= ids
        if shards and cod:                                   # lettura per blocchi interni (zarr v3 con sharding): una richiesta per chunk interno piu l'indice
            inner = dict(zip(dims, (int(c) for c in cod)))
            ric = _prodotto(sum(math.ceil(n / inner[d]) for n in pz[i]) for i, d in enumerate(dims)) + _prodotto(len(pz[i]) for i in range(len(dims)))
        else:
            ric = n_t * n_sp
        utili = _prodotto(sum(pz[i]) for i in range(len(dims))) * isz / 1e6
        per_anno[y] = dict(chunk_tempo=n_t, chunk=n_t * n_sp, richieste=ric, mb_utili=utili)
    tot_chunk_anno = sum(a["chunk"] for a in per_anno.values())
    unici = len(ids_tot) * n_sp if ax_t is not None else n_sp
    return dict(variabile=v, dask=True, dim=dict(da.sizes), chunk_dask=csz, chunk_codifica=dict(zip(dims, (int(c) for c in cod))) if cod else None,
                shards=dict(zip(dims, (int(c) for c in shards))) if shards else None, dtype=str(da.dtype), chunk_mb=chunk_mb,
                ore_per_chunk=ore_chunk, anni_per_chunk=(ore_chunk / ORE_ANNO if ore_chunk else None), celle_per_chunk=celle_chunk, celle_regione=celle_reg,
                chunk_spaziali=n_sp, per_anno=per_anno, chunk_anno_somma=tot_chunk_anno, chunk_unici=unici,
                richieste_anno_somma=sum(a["richieste"] for a in per_anno.values()), mb_utili=sum(a["mb_utili"] for a in per_anno.values()))


def diagnostica_trasferimento(ds, sub, variabili, anni, parallelo=4, blocco=None, quota=QUOTA_MENSILE):
    """Solo metadati (nessun valore letto). Per ogni variabile: chunk dask e di codifica (encoding chunks e shards), anni per chunk in tempo, celle per chunk in spazio,
    chunk toccati da un anno della regione `sub`, MB da trasferire (non compressi: il trasferito reale e minore in proporzione alla compressione) contro i MB utili.
    `anni` = anni da scaricare. Confronto tra due strategie sull'intera estrazione:
    - «attuale»: un anno per richiesta e nessuna cache dei chunk (ogni anno rilegge i chunk che lo coprono, e anni diversi in parallelo li rileggono ciascuno per se);
    - «nuova»: blocchi allineati ai chunk e cache locale dei chunk (ogni chunk si scarica una volta).
    Le richieste HTTP sono una per chunk (o per chunk interno con sharding, piu l'indice); i metadati zarr aggiungono qualche decina di richieste."""
    anni = sorted(anni)
    righe = [_riga_variabile(ds, sub, v, anni) for v in variabili if v in ds.data_vars and v in sub.data_vars]
    dk = [r for r in righe if r.get("dask")]
    att_ch = sum(r["chunk_anno_somma"] for r in dk)
    att_mb = sum(r["chunk_anno_somma"] * r["chunk_mb"] for r in dk)
    att_ric = sum(r["richieste_anno_somma"] for r in dk)
    nuo_ch = sum(r["chunk_unici"] for r in dk)
    nuo_mb = sum(r["chunk_unici"] * r["chunk_mb"] for r in dk)
    nuo_ric = sum(r["chunk_unici"] * (r["richieste_anno_somma"] / max(1, r["chunk_anno_somma"])) for r in dk)
    utili = sum(r["mb_utili"] for r in dk)
    ann = lambda r: r["per_anno"][anni[0]]["chunk"] if anni else 0
    primo = {}
    if anni and dk:
        primo = dict(chunk=sum(ann(r) for r in dk), mb=sum(ann(r) * r["chunk_mb"] for r in dk), mb_utili=sum(r["per_anno"][anni[0]]["mb_utili"] for r in dk),
                     richieste=sum(r["per_anno"][anni[0]]["richieste"] for r in dk))
        primo["fattore"] = primo["mb"] / primo["mb_utili"] if primo["mb_utili"] else None
    return dict(righe=righe, anni=anni, parallelo=parallelo, quota=quota, primo_anno=primo,
                attuale=dict(chunk=att_ch, mb=att_mb, richieste=att_ric, fattore=(att_mb / utili if utili else None), quota_pct=100.0 * att_ric / quota),
                nuova=dict(chunk=nuo_ch, mb=nuo_mb, richieste=nuo_ric, fattore=(nuo_mb / utili if utili else None), quota_pct=100.0 * nuo_ric / quota),
                mb_utili=utili, richieste_per_chunk_lette=att_ric / att_ch if att_ch else None)


def testo_trasferimento(d, titolo="Trasferimento da Earth Data Hub"):
    """Testo leggibile della diagnostica, adatto a essere incollato in una segnalazione (nessun valore dei dati, nessun token)."""
    f = lambda x, n=1: "n/d" if x is None else f"{x:,.{n}f}"
    L = [titolo]
    for r in d["righe"]:
        if not r.get("dask"):
            L.append(f"  {r['variabile']}: dati non dask (gia in memoria), dim {r['dim']}")
            continue
        L.append(f"  {r['variabile']}: dim {r['dim']}, {r['dtype']}; chunk dask {r['chunk_dask']}; codifica zarr chunks {r['chunk_codifica']} shards {r['shards']}")
        L.append(f"     chunk {f(r['chunk_mb'])} MB non compressi; {f(r['ore_per_chunk'], 0)} ore = {f(r['anni_per_chunk'], 2)} anni per chunk in tempo; "
                 f"{r['celle_per_chunk']:,} celle per chunk contro {r['celle_regione']:,} celle della regione ({r['chunk_spaziali']} chunk in spazio)")
    p = d["primo_anno"]
    if p:
        L.append(f"  Un anno ({d['anni'][0]}), tutte le variabili: {p['chunk']} chunk, {f(p['mb'])} MB da trasferire (non compressi) contro {f(p['mb_utili'])} MB utili, "
                 f"fattore di amplificazione {f(p['fattore'])}; richieste HTTP stimate {p['richieste']}")
    a, n = d["attuale"], d["nuova"]
    L.append(f"  Intera estrazione ({len(d['anni'])} anni da scaricare, {d['parallelo']} in parallelo), MB utili {f(d['mb_utili'])}:")
    L.append(f"     attuale (un anno per richiesta, senza cache dei chunk): {a['chunk']:,} chunk, {f(a['mb'], 0)} MB, fattore {f(a['fattore'])}, richieste stimate {f(a['richieste'], 0)} = {f(a['quota_pct'], 1)} % della quota mensile di {d['quota']:,}")
    L.append(f"     nuova (blocchi allineati ai chunk e cache dei chunk):   {n['chunk']:,} chunk, {f(n['mb'], 0)} MB, fattore {f(n['fattore'])}, richieste stimate {f(n['richieste'], 0)} = {f(n['quota_pct'], 1)} %")
    if a["richieste"] and n["richieste"]:
        L.append(f"     richieste attuali / nuove: {f(a['richieste'] / n['richieste'])}")
    return "\n".join(L)


def diagnostica_notebook(zones, hist_window, fut_window, pad_cells=1, with_radiation=False, cache_dir="/content/edh_cache", buffer_km=1.0, confronta_modi=True, stampa=True):
    """Cella 6-0: apre (solo metadati) i dataset del modello che la sezione 6 leggerebbe e stampa la diagnostica del trasferimento per gli anni che mancano in cache,
    per il modo scelto da «auto» e, con `confronta_modi`, anche per l'altro (serie temporali contro mappe). Nessun valore dei dati e nessun token nella stampa.
    Richiede EDH_TOKEN nell'ambiente; senza token o senza rete un dataset non apribile e dichiarato e saltato."""
    import edh_climate as E
    import edh_scarico as SC
    pm = SC.piano_modello(zones, hist_window, fut_window, pad_cells, with_radiation, cache_dir, buffer_km=buffer_km)
    out, testi = [], []
    for b in pm["blocchi"]:
        if not b["anni_da_scaricare"]:
            testi.append(f"[{b['esperimento']} {b['modo']}] niente da scaricare: gia in cache.")
            continue
        import edh_cache as K
        p = K.piano(b["esperimento"], pm["bbox"], b["variabili"], b["start"], b["end"], b["modo"], cache_dir, diagnosi=False)
        modi = [p["mode"]] if b["standard"] else ([p["mode"]] + ([m for m in ("timeseries", "maps") if m != p["mode"]] if confronta_modi else []))
        variabili = list(b["variabili"] or E.CORE_VARS)
        for modo in modi:
            etic = f"{b['esperimento']} modo {modo}" + (" (quello usato da «auto»)" if modo == p["mode"] and not b["standard"] else "") + f", {len(p['anni'])} anni da scaricare"
            try:
                ds = E.open_edh(b["esperimento"], modo)
                sub, _ = E.select_region(ds[[v for v in variabili if v in ds.data_vars]], pm["bbox"])
                d = diagnostica_trasferimento(ds, sub, variabili, p["anni"], parallelo=getattr(K, "PARALLELO_DOWNLOAD", 4))
                d["etichetta"] = etic
                out.append(d)
                testi.append(testo_trasferimento(d, f"[{etic}]"))
            except Exception as e:
                testi.append(f"[{etic}] dataset non apribile o non leggibile ({type(e).__name__}: {_senza_token(str(e))[:150]}): nessuna diagnostica.")
    t = "\n".join(testi)
    if stampa:
        print("=== DA INCOLLARE (solo metadati, nessun valore dei dati ne token) ===")
        print(t)
        print("=== FINE ===")
    return out
