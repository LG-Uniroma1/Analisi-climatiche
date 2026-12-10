# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Misura e controllo dell'uso di RAM (AC-11).

Solo lettura di /proc e /sys (nessuna dipendenza): `psutil` non serve. Funzioni:
- `rss_mb()`: memoria residua del processo in MB;
- `ram_disponibile_mb()`: RAM ancora disponibile al processo (limite del contenitore se esiste, altrimenti /proc/meminfo);
- `MonitorePicco`: contesto che campiona la RSS durante una fase e riporta inizio, picco e incremento;
- `stima_picco_mb(...)`: stima prudente del picco di una elaborazione, da anni x celle x variabili (fattori misurati in sandbox, vedi docs/MEMORIA.md);
- `controlla_ram(...)`: avviso chiaro prima di una operazione stimata oltre la soglia (predefinita 70% della RAM disponibile).
La stima e una regola empirica ottenuta con dati sintetici: non e una garanzia. Non provata in Colab.
"""
import os
import threading
import time
import warnings
from pathlib import Path

SOGLIA_RAM = 0.70
# Byte per (ora x cella x variabile) del PICCO misurato, per tipo di elaborazione (valori da docs/MEMORIA.md, arrotondati per eccesso)
FATTORI_BYTE = {"raw_orari": 4, "indicatori_annuali": 6 * 8 * 3, "orario_intero": 12 * 8 * 3}


def _pagesize():
    try:
        return os.sysconf("SC_PAGE_SIZE")
    except (ValueError, OSError, AttributeError):
        return 4096


def rss_mb():
    """RSS corrente del processo in MB (da /proc/self/statm; ripiego su resource: picco, non valore corrente). None se non disponibile."""
    try:
        with open("/proc/self/statm") as f:
            return int(f.read().split()[1]) * _pagesize() / 1e6
    except (OSError, ValueError, IndexError):
        pass
    try:
        import resource
        r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return r / 1e3 if os.uname().sysname != "Darwin" else r / 1e6
    except Exception:
        return None


def _meminfo_mb():
    out = {}
    try:
        with open("/proc/meminfo") as f:
            for riga in f:
                k, _, v = riga.partition(":")
                out[k.strip()] = float(v.split()[0]) / 1e3        # kB -> MB
    except (OSError, ValueError):
        pass
    return out


def _cgroup_mb():
    """(limite, usato) del contenitore in MB se esistono (cgroup v2 o v1), altrimenti (None, None)."""
    for lim, uso in (("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory.current"),
                     ("/sys/fs/cgroup/memory/memory.limit_in_bytes", "/sys/fs/cgroup/memory/memory.usage_in_bytes")):
        try:
            L = Path(lim).read_text().strip()
            if L == "max":
                continue
            L = int(L) / 1e6
            if L > 1e9:                                           # "illimitato" nel cgroup v1
                continue
            return L, int(Path(uso).read_text().strip()) / 1e6
        except (OSError, ValueError):
            continue
    return None, None


def ram_totale_mb():
    """RAM utilizzabile dal processo in MB: il minore fra RAM della macchina e limite del contenitore. None se sconosciuta."""
    tot = _meminfo_mb().get("MemTotal")
    lim, _ = _cgroup_mb()
    c = [x for x in (tot, lim) if x]
    return min(c) if c else None


def ram_disponibile_mb():
    """RAM ancora libera per il processo in MB (MemAvailable, ridotta dal limite del contenitore). None se sconosciuta."""
    mi = _meminfo_mb()
    disp = mi.get("MemAvailable")
    lim, uso = _cgroup_mb()
    c = [x for x in (disp, (lim - uso) if lim is not None else None) if x is not None]
    return min(c) if c else None


class MonitorePicco:
    """Contesto: campiona la RSS ogni `intervallo` secondi e registra inizio_mb, picco_mb, fine_mb e delta_mb (picco - inizio). Con tracemalloc=True
    registra anche il picco delle allocazioni Python/numpy (`tracemalloc_picco_mb`), piu lento ma indipendente dal sistema operativo."""

    def __init__(self, intervallo=0.01, tracemalloc=False):
        self.intervallo = float(intervallo)
        self._tm = bool(tracemalloc)
        self.inizio_mb = self.picco_mb = self.fine_mb = self.delta_mb = None
        self.tracemalloc_picco_mb = None
        self._stop = threading.Event()
        self._th = None
        self._tm_attivo = False

    def _campiona(self):
        while not self._stop.is_set():
            v = rss_mb()
            if v is not None and (self.picco_mb is None or v > self.picco_mb):
                self.picco_mb = v
            self._stop.wait(self.intervallo)

    def __enter__(self):
        if self._tm:
            import tracemalloc
            self._tm_attivo = not tracemalloc.is_tracing()
            if self._tm_attivo:
                tracemalloc.start()
            tracemalloc.reset_peak()
            self._tm_base = tracemalloc.get_traced_memory()[0]
        self.inizio_mb = self.picco_mb = rss_mb()
        self._stop.clear()
        self._th = threading.Thread(target=self._campiona, daemon=True)
        self._th.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        self._th.join()
        self.fine_mb = rss_mb()
        if self.fine_mb is not None and (self.picco_mb is None or self.fine_mb > self.picco_mb):
            self.picco_mb = self.fine_mb
        if self.inizio_mb is not None and self.picco_mb is not None:
            self.delta_mb = self.picco_mb - self.inizio_mb
        if self._tm:
            import tracemalloc
            self.tracemalloc_picco_mb = (tracemalloc.get_traced_memory()[1] - self._tm_base) / 1e6
            if self._tm_attivo:
                tracemalloc.stop()
        return False

    def to_dict(self, cifre=1):
        d = {"rss_inizio_mb": self.inizio_mb, "rss_picco_mb": self.picco_mb, "rss_fine_mb": self.fine_mb, "rss_incremento_picco_mb": self.delta_mb}
        if self.tracemalloc_picco_mb is not None:
            d["tracemalloc_picco_mb"] = self.tracemalloc_picco_mb
        return {k: (round(v, cifre) if v is not None else None) for k, v in d.items()}


def stima_picco_mb(anni, celle, n_variabili=5, tipo="raw_orari", anni_contemporanei=None):
    """Stima del picco di memoria in MB.
    raw_orari: anni x 8766 ore x celle x variabili x 4 byte (dati grezzi float32 tenuti in RAM, storico + futuro se anni e la somma).
    indicatori_annuali: lavoro su un anno alla volta (derive + indici biometeorologici in float64 con copie): anni_contemporanei (predefinito 1) x 8766 x celle x fattore.
    orario_intero: elaborazione dell'intera finestra in una volta (mappe e report orari legacy).
    La stima e prudente, non esatta."""
    ore = 8766.0
    if tipo not in FATTORI_BYTE:
        raise ValueError(f"tipo deve essere uno di {sorted(FATTORI_BYTE)}")
    if tipo == "raw_orari":
        return anni * ore * celle * n_variabili * FATTORI_BYTE[tipo] / 1e6
    if tipo == "indicatori_annuali":
        return (anni_contemporanei or 1) * ore * celle * FATTORI_BYTE[tipo] / 1e6
    return anni * ore * celle * FATTORI_BYTE[tipo] / 1e6


# Coefficienti MISURATI in sandbox con dati sintetici (vedi docs/MEMORIA.md): incremento di picco RSS rispetto alla base del processo.
# raw_mb = anni x 8766 ore x celle x variabili x 4 byte. Legacy: ~RAW_LEGACY x raw_mb. Basso consumo: ~RAW_BASSO x (raw di un anno) + parte per cella.
RAW_LEGACY = 5.0
RAW_BASSO = 6.0
MB_PER_CELLA_RADIAZIONE = 14.0      # radiazione e UTCI orari per anno: ~14 MB per cella, quasi indipendenti dal numero di anni
BASE_MB = 60.0


def celle_da_zone(zones, pad_cells=1, res_deg=0.044):
    """Numero di celle della griglia fine (0,044 gradi) coperte dall'estrazione: bbox delle zone + pad_cells, piu un margine di una cella per lato."""
    import math
    w, s, e, n = zones.to_crs(4326).total_bounds
    nlon = math.ceil((e - w) / res_deg) + 2 * int(pad_cells) + 2
    nlat = math.ceil((n - s) / res_deg) + 2 * int(pad_cells) + 2
    return max(1, nlon * nlat)


def stima_pipeline_mb(anni_totali, celle, con_radiazione=True, risparmia=True, n_variabili=5):
    """Stima prudente (MB) del picco della pipeline da anni (storico + futuro) x celle x variabili. risparmia=True: modalita a basso consumo (un anno alla volta).
    E una regola empirica da dati sintetici: non e una garanzia e non include la memoria gia occupata dal kernel."""
    ore = 8766.0
    raw_anno = ore * celle * n_variabili * 4 / 1e6
    raw_tot = raw_anno * anni_totali
    rad = MB_PER_CELLA_RADIAZIONE * celle if con_radiazione else 0.0
    base = BASE_MB + (rss_mb() or 0.0)
    return base + (RAW_BASSO * raw_anno + rad if risparmia else RAW_LEGACY * raw_tot + rad)


def controlla_ram(stima_mb, descrizione="operazione", soglia=SOGLIA_RAM, disponibile_mb=None, avvisa=True):
    """Confronta la stima con la RAM disponibile. Ritorna dict {stima_mb, disponibile_mb, frazione, oltre_soglia, messaggio}.
    Se la stima supera `soglia` x disponibile emette un UserWarning (avvisa=True) con i rimedi: ridurre BUFFER_KM, finestre, PAD_CELLS, o riavviare con RAM elevata."""
    disp = ram_disponibile_mb() if disponibile_mb is None else disponibile_mb
    if disp is None or disp <= 0:
        return {"stima_mb": stima_mb, "disponibile_mb": None, "frazione": None, "oltre_soglia": False, "messaggio": "RAM disponibile sconosciuta: nessun controllo"}
    fr = stima_mb / disp
    over = fr > soglia
    msg = f"{descrizione}: stima di picco {stima_mb:,.0f} MB su {disp:,.0f} MB disponibili ({100 * fr:.0f}%)."
    if over:
        msg += (f" Oltre il {100 * soglia:.0f}%: il kernel potrebbe riavviarsi per RAM esaurita. Riduci BUFFER_KM, le finestre di anni o PAD_CELLS, "
                "oppure attiva RAM elevata (Runtime > Cambia tipo di runtime) e riesegui.")
        if avvisa:
            warnings.warn(msg, stacklevel=2)
    return {"stima_mb": stima_mb, "disponibile_mb": disp, "frazione": fr, "oltre_soglia": over, "messaggio": msg}


def rilascia(trim=True):
    """Rilascio esplicito (AC-11): gc.collect() e, su Linux/glibc, malloc_trim(0) per restituire al sistema le pagine libere dell'heap (la RSS di un kernel
    Python non scende da sola dopo grandi allocazioni temporanee: frammentazione). Ritorna i MB di RSS recuperati (None se non misurabile). Mai un errore."""
    import gc
    prima = rss_mb()
    gc.collect()
    if trim:
        try:
            import ctypes
            ctypes.CDLL("libc.so.6").malloc_trim(0)
        except Exception:
            pass
    dopo = rss_mb()
    return None if prima is None or dopo is None else prima - dopo


def riga_ram(etichetta=""):
    """Riga di testo con RAM usata e disponibile (per stampe nel notebook)."""
    r, d, t = rss_mb(), ram_disponibile_mb(), ram_totale_mb()
    f = lambda x: "n/d" if x is None else f"{x:,.0f}"
    return f"[RAM] {etichetta}: processo {f(r)} MB, disponibile {f(d)} MB di {f(t)} MB"


def stampa_ram(etichetta=""):
    s = riga_ram(etichetta)
    print(s)
    return s


# ---------------------------------------------------------------- diagnostica di lettura dei dati remoti (zarr/dask)

def _chunk_info(da):
    """(chunk_mb, forma_chunk) del dato come e memorizzato: dimensione del chunk piu grande (dask) o None se i dati non sono dask."""
    data = getattr(da, "data", None)
    if not hasattr(data, "chunksize"):
        return None, None
    n = 1
    for c in data.chunksize:
        n *= int(c)
    return n * da.dtype.itemsize / 1e6, tuple(int(c) for c in data.chunksize)


def diagnostica_dataset(ds, variabili=None, sub=None, ys=None, ye=None):
    """Elenco (uno per variabile) di: dimensioni, forma dei chunk, MB per chunk, MB totali e, se `sub` (regione scelta) e `ys`/`ye` (periodo),
    quanti chunk vanno letti e decompressi per quel periodo e la dimensione del risultato. Serve a capire in Colab perche una lettura occupa molta RAM
    (chunk molto lunghi nel tempo: ogni anno richiede la decompressione di chunk piu grandi dell'anno).
    Non scarica dati: usa solo i metadati (nessun calcolo dask)."""
    out = []
    for v in (variabili or list(ds.data_vars)):
        if v not in ds.data_vars:
            continue
        da = ds[v]
        cmb, forma = _chunk_info(da)
        r = {"variabile": v, "dim": dict(da.sizes), "dtype": str(da.dtype), "chunk": dict(zip(da.dims, forma)) if forma else None,
             "chunk_mb": cmb, "totale_mb": da.size * da.dtype.itemsize / 1e6, "chunk_letti": None, "decompressi_mb": None, "risultato_mb": None}
        if sub is not None and v in sub.data_vars and ys is not None and cmb is not None:
            sv = sub[v]
            if "time" in sv.dims:
                sv = sv.sel(time=slice(ys, ye))
            ch = getattr(sv.data, "chunks", None)
            if ch is not None:
                n = 1
                for c in ch:
                    n *= max(1, len(c))
                r["chunk_letti"] = n
                r["decompressi_mb"] = n * cmb
            r["risultato_mb"] = sv.size * sv.dtype.itemsize / 1e6
        out.append(r)
    return out


def stampa_diagnostica(righe, titolo="Diagnostica dataset"):
    """Testo leggibile della diagnostica (e lo stampa)."""
    f = lambda x: "n/d" if x is None else f"{x:,.1f}"
    L = [titolo]
    for r in righe:
        L.append(f"  {r['variabile']}: dim {r['dim']}, dtype {r['dtype']}, chunk {r['chunk']}, {f(r['chunk_mb'])} MB/chunk, totale {f(r['totale_mb'])} MB"
                 + (f"; per il periodo: {r['chunk_letti']} chunk da leggere ({f(r['decompressi_mb'])} MB decompressi) per {f(r['risultato_mb'])} MB utili" if r["chunk_letti"] else ""))
    t = "\n".join(L)
    print(t)
    return t


def controlla_lettura(ds, sub, variabili, ys, ye, workers=2, soglia=SOGLIA_RAM, avvisa=True):
    """Prima di leggere un periodo: stima del picco di RAM dovuto ai chunk (ogni variabile e letta da sola, con al piu `workers` chunk in parallelo).
    Avviso se oltre `soglia` x RAM disponibile; MemoryError con messaggio chiaro se oltre il 100%. Ritorna il dict di controlla_ram (o None se i dati non sono dask)."""
    righe = diagnostica_dataset(ds, variabili, sub, ys, ye)
    righe = [r for r in righe if r["chunk_mb"] is not None]
    if not righe:
        return None
    picco = 0.0
    for r in righe:
        simult = min(max(1, int(workers)), r["chunk_letti"] or 1)
        picco = max(picco, simult * (r["chunk_mb"] * 2) + (r["risultato_mb"] or 0.0))
    picco += sum((r["risultato_mb"] or 0.0) for r in righe)      # risultati di tutte le variabili dell'anno gia letti
    ris = controlla_ram(picco, f"lettura {ys}..{ye} di {len(righe)} variabili", soglia=soglia, avvisa=avvisa)
    if ris.get("disponibile_mb") and picco > ris["disponibile_mb"]:
        peggiore = max(righe, key=lambda r: r["chunk_mb"])
        raise MemoryError(f"Lettura {ys}..{ye}: servirebbero circa {picco:,.0f} MB ma ne restano {ris['disponibile_mb']:,.0f}. Il chunk piu grande ({peggiore['variabile']}: "
                          f"{peggiore['chunk']}, {peggiore['chunk_mb']:,.0f} MB) e troppo grande: riduci periodo, area (BUFFER_KM, PAD_CELLS) o usa RAM elevata. "
                          "Esegui la cella diagnostica per vedere i chunk del dataset.")
    return ris


# ---------------------------------------------------------------- registro continuo su file (sopravvive al riavvio del kernel)
class RegistroRam:
    """Thread che ogni `intervallo` secondi aggiunge una riga a `percorso` con ora, cella in esecuzione, RSS del kernel, RAM usata dall'intera macchina
    (comprende i processi figli, per esempio pytest della sezione 14) e RAM disponibile. Il file e su disco: dopo il riavvio del kernel per RAM esaurita
    le ultime righe mostrano in quale cella e con quanta memoria e avvenuto. Il file e troncato alle ultime `max_righe` righe. Nessuna dipendenza."""

    def __init__(self, percorso, intervallo=3.0, max_righe=5000):
        self.percorso = Path(percorso)
        self.intervallo = float(intervallo)
        self.max_righe = int(max_righe)
        self.cella = "(avvio)"
        self._stop = threading.Event()
        self._th = None
        self._n = 0

    def riga(self):
        mi = _meminfo_mb()
        tot, disp = mi.get("MemTotal"), mi.get("MemAvailable")
        usata = (tot - disp) if tot is not None and disp is not None else None
        f = lambda x: "n/d" if x is None else f"{x:.0f}"
        ora = time.strftime("%H:%M:%S")
        return f"{ora} | kernel {f(rss_mb())} MB | macchina usata {f(usata)} MB, disponibile {f(disp)} MB di {f(tot)} MB | cella: {self.cella}"

    def _scrivi(self):
        try:
            self.percorso.parent.mkdir(parents=True, exist_ok=True)
            with open(self.percorso, "a", encoding="utf-8") as f:
                f.write(self.riga() + "\n")
            self._n += 1
            if self._n % 500 == 0:
                righe = self.percorso.read_text(encoding="utf-8").splitlines()
                if len(righe) > self.max_righe:
                    self.percorso.write_text("\n".join(righe[-self.max_righe:]) + "\n", encoding="utf-8")
        except OSError:
            pass

    def _ciclo(self):
        while not self._stop.is_set():
            self._scrivi()
            self._stop.wait(self.intervallo)

    def avvia(self):
        if self._th is None or not self._th.is_alive():
            self._stop.clear()
            self._th = threading.Thread(target=self._ciclo, daemon=True, name="registro_ram")
            self._th.start()
        return self

    def ferma(self):
        self._stop.set()
        if self._th is not None:
            self._th.join(timeout=5)
        self._scrivi()


_REGISTRO = None


def _titolo_cella(testo):
    for r in (testo or "").splitlines():
        r = r.strip()
        if r:
            return r.replace("#@title", "").strip()[:80]
    return "(vuota)"


def attiva_registro(percorso="/content/ram_log.txt", intervallo=3.0, ip=None):
    """Avvia (una sola volta) il registro RAM su file e, se si e in IPython/Colab, registra la cella in esecuzione (titolo della cella) nelle righe.
    Ritorna il RegistroRam. Sicuro da richiamare piu volte."""
    global _REGISTRO
    if _REGISTRO is not None:
        return _REGISTRO
    _REGISTRO = RegistroRam(percorso, intervallo).avvia()
    try:
        ip = ip or __import__("IPython").get_ipython()
        if ip is not None:
            def _pre(info):
                _REGISTRO.cella = _titolo_cella(getattr(info, "raw_cell", ""))
            def _post(result=None):
                _REGISTRO.cella = "(fra le celle) dopo: " + _REGISTRO.cella.replace("(fra le celle) dopo: ", "")
            ip.events.register("pre_run_cell", _pre)
            ip.events.register("post_run_cell", _post)
    except Exception:
        pass
    return _REGISTRO


def ultime_righe(percorso="/content/ram_log.txt", n=15):
    """Ultime n righe del registro (da stampare dopo un riavvio del kernel e incollare nella segnalazione)."""
    try:
        return Path(percorso).read_text(encoding="utf-8").splitlines()[-n:]
    except OSError:
        return []
