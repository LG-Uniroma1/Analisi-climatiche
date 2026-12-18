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
- `ids_chunk_tempo`, `blocchi_allineati` e `unita_lettura`: anni raggruppati per chunk in tempo; le unita di lettura sono tratti di chunk consecutivi (non anni), letti una volta sola;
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
BLOCCO_MAX_ANNI = 5                           # come edh_era5_memoria.BLOCCO_MAX_ANNI: tetto in anni di una unita di lettura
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
                if "r" in mode and "+" not in mode:
                    fn = self._check_file(path)
                    if not fn:
                        self._get_cached_file_before_open(path, **kwargs)
                        fn = self._check_file(path)
                        if fn is None:
                            raise FileNotFoundError(path)
                    else:
                        try:
                            os.utime(fn)                  # chunk riusato: orario di modifica aggiornato, la potatura toglie prima i chunk non usati da piu tempo
                        except OSError:
                            pass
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


def pota_cache(max_gb=None, cartella=None, frazione=0.7, proteggi_s=1800.0):
    """Se la cartella dei chunk supera `max_gb` toglie i file piu vecchi (per orario di modifica, aggiornato a ogni riuso) fino a `frazione` del tetto (70 %).
    Non toglie mai i file modificati o riusati negli ultimi `proteggi_s` secondi (30 minuti): sono i chunk dell'unita di lettura in corso, che servono ancora; per lo stesso motivo
    il tetto puo essere superato temporaneamente. Un chunk tolto si riscarica se serve: nessun risultato cambia. Ritorna i MB liberati."""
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
    limite = time.time() - float(proteggi_s)
    for m, sz, fp in sorted(voci):
        if tot - liberati <= tetto * float(frazione) or m > limite:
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


def chunk_per_unita(da, tetto_anni=BLOCCO_MAX_ANNI):
    """Quanti chunk consecutivi in tempo al massimo in una unita di lettura (almeno 1): `tetto_anni` anni di ore, in chunk interi."""
    bordi = _bordi_tempo(da)
    if bordi is None or len(bordi) < 2:
        return 1
    return max(1, int(float(tetto_anni) * ORE_ANNO // float(np.max(np.diff(bordi)))))


def unita_lettura(riferimento, anni, intervallo, max_chunk=None):
    """Unita di lettura ALLINEATE AI CHUNK in tempo (non agli anni): i chunk in tempo toccati dagli `anni` si dividono in tratti di chunk CONSECUTIVI (al piu `max_chunk`),
    e ogni tratto si legge una sola volta, per intero, anche se copre pezzi di anni diversi; poi gli anni si scrivono (un anno a cavallo di due unita si assembla dai due pezzi).
    Due unita non hanno mai un chunk in comune: ogni chunk si legge una volta anche senza cache e le unita possono andare in parallelo.
    `intervallo(anno)` ritorna (inizio, fine) come testi 'AAAA-MM-GG'. Ritorna una lista ordinata di dict(chunk=[id], inizio=Timestamp, fine=Timestamp, anni=[anni toccati]),
    oppure None se i dati non sono dask o un anno non ha ore (si usa allora il percorso per anni)."""
    bordi = _bordi_tempo(riferimento)
    if bordi is None or len(bordi) < 2:
        return None
    t = riferimento.indexes["time"]
    per_anno = {}
    for y in sorted(anni):
        a, b = intervallo(y)
        i0 = int(t.searchsorted(np.datetime64(a), side="left"))
        i1 = int(t.searchsorted(np.datetime64(b) + np.timedelta64(1, "D"), side="left"))
        if i1 <= i0:
            return None
        per_anno[y] = (i0, i1)
    cid = lambda i: int(np.searchsorted(bordi, i, side="right") - 1)
    ids = sorted({c for i0, i1 in per_anno.values() for c in range(cid(i0), cid(i1 - 1) + 1)})
    mx = max(1, int(max_chunk or len(ids)))
    tratti, cur = [], []
    for c in ids:
        if cur and (c != cur[-1] + 1 or len(cur) >= mx):
            tratti.append(cur)
            cur = []
        cur.append(c)
    if cur:
        tratti.append(cur)
    unita = []
    for tr in tratti:
        lo_c, hi_c = int(bordi[tr[0]]), int(bordi[tr[-1] + 1])           # ore del tratto: [lo_c, hi_c)
        toccati = [(y, max(i0, lo_c), min(i1, hi_c)) for y, (i0, i1) in per_anno.items() if min(i1, hi_c) > max(i0, lo_c)]
        lo, hi = min(x[1] for x in toccati), max(x[2] for x in toccati)
        unita.append(dict(chunk=tr, inizio=t[lo], fine=t[hi - 1], anni=[x[0] for x in toccati]))
    return unita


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


ULTIMA_ORIGINE = {}


def info_coordinate(ds):
    """Solo metadati: com'e la griglia di `ds` PRIMA di `standardize` (nomi lat/lon o latitude/longitude): primo, ultimo, passo, ordine, uniformita, e per la longitudine
    se l'intervallo e 0-360 e quanti punti si sovrappongono dopo la mappatura a -180..180 (con 8193 punti su 0-360 il punto 360 coincide con lo 0: un duplicato)."""
    out = {}
    for ch, nomi in (("latitudine", ("latitude", "lat")), ("longitudine", ("longitude", "lon"))):
        nome = next((n for n in nomi if n in ds.coords or n in ds.dims), None)
        if nome is None:
            continue
        x = np.asarray(ds[nome].values, dtype="float64")
        d = np.diff(x)
        passo = float(np.median(d)) if len(d) else None
        r = dict(nome=nome, n=int(len(x)), primo=float(x[0]), ultimo=float(x[-1]), passo=passo,
                 ordine=("crescente" if len(d) and np.all(d > 0) else "decrescente" if len(d) and np.all(d < 0) else "non monotono"),
                 uniforme=bool(len(d) == 0 or np.allclose(d, passo, rtol=1e-4, atol=1e-9)))
        if ch == "longitudine":
            r["intervallo_0_360"] = bool(np.nanmax(x) > 180)
            m = ((x + 180.0) % 360.0) - 180.0 if r["intervallo_0_360"] else x
            r["duplicati_dopo_mappatura"] = int(len(m) - len(np.unique(np.round(m, 6))))
            r["punto_ripetuto_360"] = bool(r["intervallo_0_360"] and abs((x[-1] - x[0]) - 360.0) < 1e-6)
        out[ch] = r
    return out


def registra_origine(ds):
    """Chiamata da `standardize` sul dataset grezzo: ricorda com'e la griglia (solo per la diagnostica; nessun attributo aggiunto ai dati)."""
    try:
        ULTIMA_ORIGINE.clear()
        ULTIMA_ORIGINE.update(info_coordinate(ds))
    except Exception:
        ULTIMA_ORIGINE.clear()


def testo_coordinate(info):
    if not info:
        return ""
    f = lambda x: "n/d" if x is None else f"{x:.6g}"
    L = []
    for ch, r in info.items():
        t = f"  {ch} ({r['nome']}): {r['n']:,} punti da {f(r['primo'])} a {f(r['ultimo'])}, passo {f(r['passo'])}, {r['ordine']}, {'uniforme' if r['uniforme'] else 'NON uniforme'}"
        if ch == "longitudine":
            t += f"; intervallo {'0-360' if r['intervallo_0_360'] else '-180..180'}"
            if r["duplicati_dopo_mappatura"]:
                t += f"; {r['duplicati_dopo_mappatura']} punto/i duplicato/i dopo la mappatura a -180..180" + (" (il punto 360 coincide con lo 0)" if r["punto_ripetuto_360"] else "")
        L.append(t)
    return "\n".join(L)


def _chunk_sorgente(sv):
    """Chunk zarr SPAZIALI realmente letti da `sv` (DataArray dask): si taglia il grafo dask su un solo istante e si contano i compiti del livello che legge dal dataset
    (dipende da un oggetto «original-...»). Solo metadati, nessun valore letto. Include l'effetto di riordino/mappatura della longitudine fatti da `standardize`.
    Ritorna {dim: [indici di chunk]} oppure None se non determinabile (allora si usano i chunk dask della regione)."""
    try:
        import dask
        dims = sv.dims
        x = (sv.isel(time=slice(0, 1)) if "time" in dims else sv).data
        g = x.__dask_graph__()
        gc = g.cull(set(dask.core.flatten(x.__dask_keys__())))
        layers = gc.layers
        cand_orig = []
        for nome, lay in layers.items():
            if f"original-{nome}" not in layers:                # il livello che legge dal dataset ha accanto l'oggetto «original-<nome>» (zarr, from_array)
                continue
            ks = [k for k in lay if isinstance(k, tuple) and len(k) == x.ndim + 1]
            if ks:
                cand_orig.append((len(ks), ks))
        pool = cand_orig                                  # solo il livello che legge da un oggetto «original-...» (zarr/from_array); altrimenti non si indovina
        if not pool:
            return None
        ks = max(pool, key=lambda t: t[0])[1]
        return {d: sorted({int(k[1 + i]) for k in ks}) for i, d in enumerate(dims) if d != "time"}
    except Exception:
        return None


def _riga_variabile(ds, sub, v, anni):
    da, sv = ds[v], sub[v]
    if not hasattr(sv.data, "chunks") or not hasattr(da.data, "chunksize"):
        return dict(variabile=v, dask=False, dim=dict(da.sizes))
    dims = da.dims
    ax_t = dims.index("time") if "time" in dims else None
    dim_sp = [d for d in dims if d != "time"]
    csz = dict(zip(dims, (int(c) for c in da.data.chunksize)))
    isz = da.dtype.itemsize
    enc = da.encoding or {}
    cod, shards = enc.get("chunks"), enc.get("shards")
    cz = dict(zip(dims, (int(c) for c in cod))) if cod and len(cod) == len(dims) else csz         # il chunk letto e quello zarr (i chunk dask possono essere piu piccoli dopo riordino della longitudine)
    chunk_mb = _prodotto(cz.values()) * isz / 1e6
    celle_chunk = _prodotto(cz[d] for d in dim_sp) if dim_sp else 1
    celle_reg = _prodotto(sv.sizes[d] for d in dim_sp) if dim_sp else 1
    ch_sp = [len(sv.chunks[dims.index(d)]) for d in dim_sp]
    n_sp = _prodotto(ch_sp) if ch_sp else 1
    ids_sp = _chunk_sorgente(sv) if dim_sp else None
    if ids_sp:
        n_sp = _prodotto(len(x) for x in ids_sp.values())
    ore_chunk = cz.get("time")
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
    cpu = chunk_per_unita(sv)
    ws_unita = cpu * n_sp * chunk_mb                          # MB non compressi dei chunk di una unita di lettura (una variabile)
    chunk_t_anno = (sum(a["chunk_tempo"] for a in per_anno.values()) / len(per_anno)) if per_anno else None
    return dict(variabile=v, dask=True, dim=dict(da.sizes), chunk_dask=csz, chunk_codifica=dict(zip(dims, (int(c) for c in cod))) if cod else None,
                shards=dict(zip(dims, (int(c) for c in shards))) if shards else None, dtype=str(da.dtype), chunk_mb=chunk_mb,
                ore_per_chunk=ore_chunk, anni_per_chunk=(ore_chunk / ORE_ANNO if ore_chunk else None), celle_per_chunk=celle_chunk, celle_regione=celle_reg,
                chunk_tempo_unici=len(ids_tot), chunk_tempo_per_anno=chunk_t_anno, chunk_per_unita=cpu, mb_unita=ws_unita, chunk_spaziali=n_sp, chunk_spaziali_ids=ids_sp, chunk_spaziali_dask=_prodotto(ch_sp) if ch_sp else 1, per_anno=per_anno, chunk_anno_somma=tot_chunk_anno, chunk_unici=unici,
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
    ws = sum(r["mb_unita"] for r in dk)
    cache = dict(mb_unici=nuo_mb, mb_unita=ws, max_gb=float(_CFG["max_gb"]), attiva=bool(_CFG["cache"]),
                 entra_tutto=bool(nuo_mb <= float(_CFG["max_gb"]) * 1000.0), unita_entrano=bool(ws <= float(_CFG["max_gb"]) * 1000.0))
    return dict(righe=righe, anni=anni, parallelo=parallelo, quota=quota, primo_anno=primo, cache=cache, coordinate=dict(ULTIMA_ORIGINE),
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
        ids = r.get("chunk_spaziali_ids")
        L.append(f"     chunk {f(r['chunk_mb'])} MB non compressi; {f(r['ore_per_chunk'], 0)} ore = {f(r['anni_per_chunk'], 2)} anni per chunk in tempo; "
                 f"{r['celle_per_chunk']:,} celle per chunk contro {r['celle_regione']:,} celle della regione ({r['chunk_spaziali']} chunk in spazio"
                 + (", indici " + ", ".join(f"{k} {v[0]}-{v[-1]}" if len(v) > 1 else f"{k} {v[0]}" for k, v in ids.items()) if ids else "") + "); "
                 f"amplificazione in spazio {f(r['chunk_spaziali'] * r['celle_per_chunk'] / max(1, r['celle_regione']), 0)} volte; {r['chunk_tempo_unici']} chunk in tempo per tutto il periodo, {f(r['chunk_tempo_per_anno'], 2)} per anno")
    if d.get("coordinate"):
        L.append("  Griglia del dataset (prima di standardize):")
        L.append(testo_coordinate(d["coordinate"]))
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
    c = d.get("cache")
    if c:
        L.append(f"  Cache dei chunk ({'accesa' if c['attiva'] else 'spenta'}, tetto {f(c['max_gb'], 0)} GB): tutti i chunk dell'estrazione {f(c['mb_unici'] / 1000.0)} GB non compressi "
                 f"({'entrano' if c['entra_tutto'] else 'NON entrano: la potatura elimina i piu vecchi e puo far riscaricare'}); una unita di lettura (chunk consecutivi x chunk spaziali x variabili) {f(c['mb_unita'] / 1000.0, 2)} GB. "
                 "Su disco i chunk sono compressi: il peso reale e minore.")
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
