"""Validazione ERA5 a basso consumo di RAM (Blocco 1): finestra ridotta (ERA5_ANNI_MAX), sottoselezione spaziale PRIMA di ogni lettura,
controllo preventivo con i chunk reali (ds.chunks) e scelta del blocco di anni. Nessuna lettura di dati: solo metadati."""
import math
import shutil
import numpy as np
import edh_memoria as MEM

ANNI_MAX_PREDEFINITO = 10        # ultimi anni della finestra storica usati per la validazione delle distribuzioni
BLOCCO_MAX_ANNI = 5              # tetto del blocco automatico
ORE_ANNO = 8766.0
FATTORE_PICCO = 2.0              # un chunk compresso + il chunk decompresso/convertito
MB_DISCO_CELLA_ORA = 5 * 4 * 0.6 / 1e6     # variabili x 4 byte x ~60% (compressione netcdf non attiva: prudenza); usato solo per la stima del disco


def finestra_ridotta(hist_window, anni_max=ANNI_MAX_PREDEFINITO):
    """(finestra usata, dichiarazione). Prende gli ULTIMI `anni_max` anni della finestra storica; None = tutti. La dichiarazione va nel rapporto di validazione."""
    a0, a1 = int(hist_window[0]), int(hist_window[1])
    n = a1 - a0 + 1
    if anni_max is None or int(anni_max) >= n:
        usata = (a0, a1)
        testo = f"ERA5_ANNI_MAX={'None' if anni_max is None else int(anni_max)}: validati tutti i {n} anni della finestra storica {a0}-{a1}."
        ridotta = False
    else:
        if int(anni_max) < 1:
            raise ValueError("ERA5_ANNI_MAX deve essere >= 1 oppure None (tutti gli anni).")
        usata = (a1 - int(anni_max) + 1, a1)
        testo = (f"ERA5_ANNI_MAX={int(anni_max)}: validati gli ultimi {int(anni_max)} anni ({usata[0]}-{usata[1]}) su {n} della finestra storica {a0}-{a1}; "
                 "le distribuzioni, i quantili e le frequenze si riferiscono a questi anni, non all'intera finestra.")
        ridotta = True
    return usata, dict(anni_max=None if anni_max is None else int(anni_max), finestra_storica=(a0, a1), finestra_validata=usata,
                       anni_validati=usata[1] - usata[0] + 1, anni_finestra=n, ridotta=ridotta, testo=testo)


def _lonfix(lon):
    return ((np.asarray(lon, dtype=float) + 180.0) % 360.0) - 180.0


def sottoseleziona(ds, gdf, margine_celle=2):
    """Taglia il Dataset (dim latitude/longitude o lat/lon, longitudine anche 0-360) all'area di gdf piu `margine_celle` celle,
    con isel su indici (lazy): da usare PRIMA di standardize/sortby, che su una griglia globale dask lavorerebbero sull'intero globo.
    Le celle che select_region sceglie sul dataset ridotto sono le stesse di quelle scelte sul dataset intero."""
    la = "latitude" if "latitude" in ds.dims else "lat"
    lo = "longitude" if "longitude" in ds.dims else "lon"
    if la not in ds.dims or lo not in ds.dims:
        return ds
    lat, lon = np.asarray(ds[la].values, dtype=float), np.asarray(ds[lo].values, dtype=float)
    minx, miny, maxx, maxy = (float(x) for x in gdf.total_bounds)
    rl = float(np.abs(np.diff(lat)).mean()) if lat.size > 1 else 0.0
    ro = float(np.abs(np.diff(lon)).mean()) if lon.size > 1 else 0.0
    m = int(margine_celle)
    il = np.flatnonzero((lat >= miny - (m + 1) * rl) & (lat <= maxy + (m + 1) * rl))
    io = np.flatnonzero((_lonfix(lon) >= minx - (m + 1) * ro) & (_lonfix(lon) <= maxx + (m + 1) * ro))
    if il.size == 0 or io.size == 0:
        raise ValueError(f"L'area ({minx:.3f}, {miny:.3f}, {maxx:.3f}, {maxy:.3f}) non e coperta dal dataset: nessuna cella nel ritaglio.")
    f = lambda i: slice(int(i[0]), int(i[-1]) + 1) if np.all(np.diff(i) == 1) else [int(k) for k in i]
    return ds.isel({la: f(il), lo: f(io)})


def _max_chunk(da):
    """MB del chunk piu grande e lunghezza (in ore) del chunk piu lungo nel tempo, dai chunk REALI (da.chunks)."""
    ch = getattr(da, "chunks", None)
    if not ch:
        return None, None
    n = 1
    for c in ch:
        n *= int(max(c))
    t = None
    if "time" in da.dims:
        t = int(max(ch[da.dims.index("time")]))
    return n * da.dtype.itemsize / 1e6, t


def anni_per_chunk(ds, variabili=None):
    """Quanti anni copre il chunk piu lungo nel tempo (0 se i dati non sono dask)."""
    t = 0
    for v in (variabili or list(ds.data_vars)):
        if v in ds.data_vars:
            _, ct = _max_chunk(ds[v])
            t = max(t, ct or 0)
    return t / ORE_ANNO


def blocco_automatico(ds, variabili=None, tetto=BLOCCO_MAX_ANNI):
    """Anni per blocco di lettura: quanti anni copre il chunk in tempo (almeno 1, al piu `tetto`): un blocco allineato ai chunk li legge una volta sola."""
    return int(min(max(1, math.ceil(anni_per_chunk(ds, variabili) - 1e-9)), tetto))


def stima_lettura(sub, variabili, anni_blocco, workers=1):
    """Dict con picco stimato (MB) per la lettura di un blocco di `anni_blocco` anni, dai chunk reali di `sub` (regione scelta, chunk dask).
    Picco = chunk che leggono insieme (workers) x FATTORE_PICCO + risultati del blocco di tutte le variabili. Non tocca i dati."""
    chunk_mb, chunk_ore, per_var = 0.0, 0, []
    celle = int(np.prod([sub.sizes[d] for d in ("latitude", "longitude", "site") if d in sub.sizes]) or 1)
    ore_blocco = ORE_ANNO * max(1, anni_blocco)
    ris = 0.0
    for v in variabili:
        if v not in sub.data_vars:
            continue
        cm, ct = _max_chunk(sub[v])
        r = celle * ore_blocco * sub[v].dtype.itemsize / 1e6
        ris += r
        per_var.append(dict(variabile=v, chunk_mb=cm, chunk_ore=ct, risultato_mb=r))
        if cm:
            chunk_mb, chunk_ore = max(chunk_mb, cm), max(chunk_ore, ct or 0)
    simult = max(1, int(workers))
    picco = simult * chunk_mb * FATTORE_PICCO + ris
    return dict(picco_mb=picco, chunk_mb=chunk_mb, chunk_ore=chunk_ore, risultato_mb=ris, celle=celle, per_variabile=per_var, anni_blocco=int(anni_blocco), workers=simult)


def preflight(sub, variabili, finestra, anni_blocco=1, workers=1, n_dataset=2, disponibile_mb=None, disco_libero_mb=None, cartella=None, anni_max=None):
    """Controllo PREVENTIVO (prima di qualsiasi download): stima la RAM con i chunk reali e lo spazio su disco della cache annuale (n_dataset x anni).
    MemoryError con messaggio che propone ERA5_ANNI_MAX (e le altre leve) se non basta. Ritorna il dict della stima (con 'disco_mb')."""
    anni = int(finestra[1]) - int(finestra[0]) + 1
    st = stima_lettura(sub, variabili, anni_blocco, workers)
    disp = MEM.ram_disponibile_mb() if disponibile_mb is None else disponibile_mb
    disco_anno = st["celle"] * ORE_ANNO * len(st["per_variabile"]) * 4 / 1e6
    st["disco_mb"] = disco_anno * anni * n_dataset
    if disco_libero_mb is None and cartella is not None:
        try:
            disco_libero_mb = shutil.disk_usage(cartella).free / 1e6
        except OSError:
            disco_libero_mb = None
    st["disco_libero_mb"] = disco_libero_mb
    st["disponibile_mb"] = disp
    prop = (f"Riduci ERA5_ANNI_MAX (ora {'None' if anni_max is None else anni_max}, validati {anni} anni; consigliato 10 o meno)" if anni > 3 else "Riduci l'area (BUFFER_KM, PAD_CELLS)")
    if disp and st["picco_mb"] > disp:
        pezzo = max(st["per_variabile"], key=lambda r: r["chunk_mb"] or 0, default=None)
        raise MemoryError(
            f"Validazione ERA5 rifiutata prima di partire: la lettura di un blocco di {anni_blocco} anni richiede circa {st['picco_mb']:,.0f} MB (chunk piu grande "
            f"{st['chunk_mb']:,.0f} MB, lungo {st['chunk_ore']:,} ore" + (f", variabile {pezzo['variabile']}" if pezzo else "") + f") e ne restano {disp:,.0f}. "
            + prop + "; porta ERA5_BLOCCO_ANNI a 1 e ERA5_WORKERS a 1; se un solo chunk supera la RAM serve ridurre l'area o una sessione con piu RAM. "
            "Esegui la cella 13a per vedere i chunk.")
    if disco_libero_mb is not None and st["disco_mb"] > 0.8 * disco_libero_mb:
        raise MemoryError(
            f"Validazione ERA5 rifiutata prima di partire: la cache annuale di {anni} anni x {n_dataset} dataset occuperebbe circa {st['disco_mb']:,.0f} MB, "
            f"ne restano {disco_libero_mb:,.0f} su disco. {prop}.")
    return st
