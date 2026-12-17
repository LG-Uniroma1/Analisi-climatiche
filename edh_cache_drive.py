# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Cache dei dati su Google Drive (parametro CACHE_SU_DRIVE, spento di default): Drive e uno SPECCHIO incrementale, la cache viva resta sul disco locale.

Scelta di progetto (16/12/2026, estesa il 17/12/2026): la cache VIVA resta sul disco locale di Colab (/content/edh_cache); Drive montato (FUSE) e lento per molti file
piccoli e per le letture ripetute, e le scritture atomiche con os.replace non sono garantite su FUSE. Lo specchio e INCREMENTALE: se il runtime si ferma durante
un'estrazione di ore (caso reale: cache da circa 980 MB persa) restano su Drive tutti i file gia completi.
- all'avvio (cella 2, e comunque PRIMA del piano della cache) `avvia` monta Drive, crea la cartella dedicata (MyDrive/<CACHE_DRIVE_CARTELLA>), toglie i temporanei
  orfani di un'interruzione precedente e RIPRISTINA sul disco locale i file che mancano; stampa «ripristinati N file da Drive». Mai si sovrascrive un file locale.
- durante il lavoro un thread di sfondo copia su Drive (con un nome temporaneo, poi os.replace, ripiego su shutil.move, verifica della dimensione) ogni file
  appena finito: `notifica(percorso)` e chiamata da edh_cache dopo ogni anno scritto, e un secondo thread rilegge le cartelle ogni INTERVALLO_SCANSIONE_S secondi
  per le cache dei servizi (Sentinel con PU, CAMS, ISTAT, OSM, ...) che non hanno ganci. Il download non aspetta la copia; a fine estrazione `dopo_download`
  aspetta al massimo ATTESA_FINE_S secondi che la coda si svuoti (poi la copia prosegue in sfondo). Mai due copie contemporanee dello stesso file.
- Cosa si copia: (1) cache EDH (cartella /content/edh_cache) tutti i .nc (anni/, radiazione a griglia standard, ERA5 per la radiazione, serie per punto) e i JSON
  di quota_serie/ (risultati per coppia, piccoli); (2) con CACHE_DRIVE_DATI anche DATI_DIR (cache dei servizi esterni, compresi i contatori di PU e richieste di
  Sentinel e le cache di CAMS), sotto <cartella>/dati, con limiti: file oltre DATI_MAX_FILE_MB e totale oltre DATI_MAX_TOT_MB non si copiano (dichiarati).
- Cosa NON si copia: indice_cache.json e gli indici delle viste (si ricostruiscono dai file, che vengono validati), _viste, _quarantena, file temporanei
  (nome che inizia con «.» o con estensione .tmp/.part/.lock), cartelle di output (OUTDIR). Un file ancora in scrittura (modificato da meno di ETA_MIN_S secondi)
  non si copia finche non e fermo.
Un errore di Drive non ferma mai la pipeline: avviso e si continua con la cache locale; dopo ERRORI_MAX_DI_FILA errori di fila la copia si sospende (dichiarato) e
non si riprova il montaggio durante l'esecuzione. Fuori da Colab (nessun modulo google.colab) non si fa nulla e lo si dichiara.
Non e provato su un Drive reale (velocita, quote, FUSE): solo con un Drive simulato (cartelle locali e modulo google.colab finto)."""
import io
import os
import queue
import re
import shutil
import sys
import tarfile
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ATTIVO = False
CARTELLA = "edh_cache_clima"
CON_DATI = True                       # CACHE_DRIVE_DATI: copia anche DATI_DIR (cache dei servizi esterni)
DATI_DIR = None                       # cartella dei dati dei servizi (impostata da configura/avvia)
MONTAGGIO = "/content/drive"
BASE = "MyDrive"
SOTTO_DATI = "dati"                   # sottocartella su Drive per DATI_DIR
COPIE_PARALLELE = 4                   # copie in parallelo nel ripristino all'avvio
LAVORATORI = 2                        # thread di copia in sfondo
INTERVALLO_SCANSIONE_S = 60.0         # ogni quanto si rileggono le cartelle (servizi senza ganci)
ETA_MIN_S = 5.0                       # un file modificato da meno di cosi non si copia (puo essere in scrittura)
ATTESA_FINE_S = 300.0                 # attesa massima a fine estrazione perche la coda si svuoti
ERRORI_MAX_DI_FILA = 8                # dopo tanti errori consecutivi la copia si sospende
TMP_ORFANI_ETA_S = 600.0              # temporanei piu vecchi di cosi, su Drive, sono residui di un'interruzione
DATI_MAX_FILE_MB = 500.0
DATI_MAX_TOT_MB = 3000.0
TOLLERANZA_MTIME_S = 3.0              # Drive puo arrotondare l'orario di modifica
_STATO = {"drive_dir": None, "cache_dir": None, "dati_dir": None, "avviato": False, "fallito": False, "sospeso": False, "errori_di_fila": 0}
ARCHIVI_DIR = "_archivi"              # su Drive: archivi tar dei file piccoli (uno per sezione e per aggiornamento)
SOGLIA_PICCOLI_MB = 16.0              # i file piu piccoli di cosi (di DATI_DIR, e i JSON di quota_serie) si raggruppano in archivi tar; 0 = un file per file
ARCHIVIO_INTERVALLO_S = 300.0         # i file piccoli in attesa si archiviano ogni tanti secondi, a fine fase (salva) e a fine cella
ARCHIVI_MAX = 10                      # oltre tanti archivi per sezione si compattano in uno
INTERVALLO_MSG_S = 60.0               # mai piu di una riga di avanzamento al minuto
ATTESA_CELLA_S = 120.0                # attesa massima a fine cella (gancio di IPython) perche la coda si svuoti
_ESCLUSE = ("_viste", "_quarantena", ARCHIVI_DIR)
_SUFFISSI_TEMP = (".tmp", ".part", ".partial", ".lock")
_LOCK = threading.RLock()
_COND = threading.Condition(_LOCK)
_PENDENTI = {}                        # chiave (percorso locale) -> lavoro, dalla messa in coda alla fine
_IN_CORSO = set()                     # percorsi di destinazione in copia in questo momento
_VISTI = {}                           # percorso locale -> (dimensione, mtime) gia sullo specchio
_PICCOLI = {}                         # percorso locale -> (tipo, locale, drive, rel, byte, mtime): piccoli in attesa di essere archiviati
_ARCHIVIATI = {}                      # percorso locale -> (byte, mtime) gia contenuto in un archivio su Drive
_RISERVATO = {}                       # percorso locale (DATI_DIR) -> byte contati nel limite totale
_ARCH_JOBS = {}                       # chiave del lavoro di archivio -> (tipo, locale, drive, sezione, voci)
_SEQ = {}                             # (cartella archivi, base) -> ultimo numero di sequenza usato
_FASE = {"t0": None, "copiati0": 0, "mb0": 0.0, "errori0": 0, "archivi0": 0, "in_archivi0": 0}
_GANCIO = {"ipy": None, "fn": None}
_CODA = queue.Queue()
_THREAD = {"stop": None, "lavoratori": [], "sorvegliante": None}
_CONT = {"copiati": 0, "mb": 0.0, "errori": 0, "saltati": 0, "saltati_mb": 0.0, "ultimo_msg": 0.0, "avvisi": 0, "dati_mb": 0.0, "archivi": 0, "in_archivi": 0, "ultimo_flush": 0.0}


def configura(attivo=False, cartella=None, con_dati=None, dati_dir=None):
    """Imposta i parametri (CACHE_SU_DRIVE, CACHE_DRIVE_CARTELLA, CACHE_DRIVE_DATI, DATI_DIR). Spegnendolo (o cambiando cartella) si dimentica lo specchio avviato."""
    global ATTIVO, CARTELLA, CON_DATI, DATI_DIR
    prima = (ATTIVO, CARTELLA, CON_DATI, DATI_DIR)
    ATTIVO = bool(attivo)
    if cartella:
        CARTELLA = str(cartella)
    if con_dati is not None:
        CON_DATI = bool(con_dati)
    if dati_dir:
        DATI_DIR = str(dati_dir)
    if not ATTIVO:
        ferma(0)
        _azzera_stato()
    elif _STATO["drive_dir"] is None or Path(_STATO["drive_dir"]).name != CARTELLA or prima[2:] != (CON_DATI, DATI_DIR):
        if _STATO["avviato"]:
            ferma(0)
        _azzera_stato()


def _azzera_stato():
    _STATO.update(drive_dir=None, cache_dir=None, dati_dir=None, avviato=False, fallito=False, sospeso=False, errori_di_fila=0)
    _rimuovi_gancio()
    with _LOCK:
        _PENDENTI.clear()
        _IN_CORSO.clear()
        _VISTI.clear()
        _PICCOLI.clear()
        _ARCHIVIATI.clear()
        _RISERVATO.clear()
        _ARCH_JOBS.clear()
        _SEQ.clear()
        _FASE.update(t0=None, copiati0=0, mb0=0.0, errori0=0, archivi0=0, in_archivi0=0)
    while True:
        try:
            _CODA.get_nowait()
        except queue.Empty:
            break
    _CONT.update(copiati=0, mb=0.0, errori=0, saltati=0, saltati_mb=0.0, ultimo_msg=0.0, avvisi=0, dati_mb=0.0, archivi=0, in_archivi=0, ultimo_flush=0.0)


def in_colab():
    return "google.colab" in sys.modules or _importabile("google.colab")


def _importabile(nome):
    try:
        __import__(nome)
        return True
    except Exception:
        return False


def monta():
    """Monta Drive in Colab. Ritorna (ok, messaggio, percorso di MyDrive). Fuori da Colab: (False, messaggio, None)."""
    base = Path(MONTAGGIO) / BASE
    if not in_colab():
        return False, "Drive non disponibile: non siamo in Colab (modulo google.colab assente); la cache resta sul disco locale", None
    if base.is_dir():
        return True, f"Drive gia montato in {MONTAGGIO}", base
    try:
        from google.colab import drive
        drive.mount(MONTAGGIO)
    except Exception as e:                                           # un'interruzione manuale (KeyboardInterrupt) invece non si nasconde
        return False, f"Drive non montato ({type(e).__name__}: {str(e)[:120]}); la cache resta sul disco locale", None
    if not base.is_dir():
        return False, f"Drive montato ma {base} non esiste; la cache resta sul disco locale", None
    return True, f"Drive montato in {MONTAGGIO}", base


# ---------------------------------------------------------------- elenco dei file da specchiare
def _temporaneo(nome):
    return nome.startswith(".") or ".tmp" in nome or nome.endswith(_SUFFISSI_TEMP)


def _cammina(radice, tipo, con_stat=True, escludi_top=()):
    """Genera (percorso relativo, byte, mtime) dei file da specchiare sotto `radice`. tipo 'edh': .nc (ovunque) e JSON di quota_serie; tipo 'dati': tutti i file dei servizi.
    con_stat=False: una sola lettura delle cartelle, nessuna chiamata per file (byte e mtime None): serve a elencare Drive senza una chiamata per ogni file."""
    radice = str(radice)
    if not os.path.isdir(radice):
        return
    for dp, dn, fn in os.walk(radice):
        rel_dir = Path(dp).relative_to(radice)
        dn[:] = sorted(d for d in dn if d not in _ESCLUSE and not d.startswith(".") and not (str(rel_dir) == "." and d in escludi_top))
        for n in sorted(fn):
            if _temporaneo(n):
                continue
            if tipo == "edh":
                if not (n.endswith(".nc") or (n.endswith(".json") and "quota_serie" in rel_dir.parts)):
                    continue
            if not con_stat:
                yield rel_dir / n, None, None
                continue
            try:
                st = (Path(dp) / n).stat()
            except OSError:
                continue
            yield rel_dir / n, st.st_size, st.st_mtime


def _elenca(radice, tipo):
    """[(percorso relativo, byte, mtime)] dei file da specchiare sotto `radice` (con una stat per file: solo per cartelle locali)."""
    return list(_cammina(radice, tipo))


def _da_copiare(radice):
    """[(percorso relativo, byte)] dei file della cache EDH sotto <radice> (senza viste, quarantena e temporanei)."""
    return [(r, s) for r, s, _ in _elenca(radice, "edh")]


def _serve(dst, size, mtime):
    """True se la destinazione manca o e diversa/piu vecchia."""
    try:
        st = os.stat(dst)
    except OSError:
        return True
    return st.st_size != size or mtime > st.st_mtime + TOLLERANZA_MTIME_S


# ---------------------------------------------------------------- copia di un file
def _copia_esito(src, dst):
    """'ok' | 'occupato' (la stessa destinazione e in copia ora) | 'errore'. Nome temporaneo unico, rinomina atomica con ripiego su shutil.move, verifica della
    dimensione e che l'origine non sia cambiata durante la copia."""
    src, dst = Path(src), Path(dst)
    chiave = str(dst)
    with _LOCK:
        if chiave in _IN_CORSO:
            return "occupato"
        _IN_CORSO.add(chiave)
    tmp = None
    try:
        s0 = src.stat()
        dst.parent.mkdir(parents=True, exist_ok=True)
        tmp = dst.with_name(f".{dst.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp")
        shutil.copyfile(src, tmp)
        try:
            os.replace(tmp, dst)
        except OSError:
            shutil.move(str(tmp), str(dst))
        s1 = src.stat()
        if dst.stat().st_size != s0.st_size or s1.st_size != s0.st_size or s1.st_mtime != s0.st_mtime:
            dst.unlink(missing_ok=True)                              # troncato, o l'origine e cambiata mentre si copiava: si riprova alla scansione seguente
            return "errore"
        try:
            os.utime(dst, (s0.st_atime, s0.st_mtime))
        except OSError:
            pass
        return "ok"
    except Exception:
        return "errore"
    finally:
        try:
            if tmp is not None and tmp.exists():
                tmp.unlink()
        except OSError:
            pass
        with _LOCK:
            _IN_CORSO.discard(chiave)


def _copia(src, dst):
    """Come _copia_esito, ma True/False."""
    return _copia_esito(src, dst) == "ok"


# ---------------------------------------------------------------- radici da specchiare
def _radici():
    """[(tipo, cartella locale, cartella su Drive)] in uso."""
    if not _STATO["drive_dir"] or not _STATO["cache_dir"]:
        return []
    dd = Path(_STATO["drive_dir"])
    out = [("edh", Path(_STATO["cache_dir"]), dd)]
    dati = _STATO["dati_dir"]
    if CON_DATI and dati:
        a, b = Path(dati).resolve(), Path(_STATO["cache_dir"]).resolve()
        if a != b and a not in b.parents and b not in a.parents and Path(MONTAGGIO).resolve() not in a.parents:
            out.append(("dati", Path(dati), dd / SOTTO_DATI))
    return out


def _radice_di(percorso):
    """(tipo, locale, drive, relativo) per un file locale, oppure None."""
    p = Path(percorso)
    for tipo, loc, drv in _radici():
        try:
            return tipo, loc, drv, p.relative_to(loc)
        except ValueError:
            continue
    return None


def _ammesso_dati(rel, size, k=None):
    """Limiti della copia di DATI_DIR; True se si puo copiare. I saltati sono contati e dichiarati. `k`: percorso locale (un file gia contato non si conta due volte)."""
    gia = _RISERVATO.get(k, 0) if k else 0
    if size / 1e6 > DATI_MAX_FILE_MB or _CONT["dati_mb"] + (size - gia) / 1e6 > DATI_MAX_TOT_MB:
        with _LOCK:
            if ("saltato", str(rel)) not in _VISTI:
                _VISTI[("saltato", str(rel))] = size
                _CONT["saltati"] += 1
                _CONT["saltati_mb"] += size / 1e6
        return False
    return True


# ---------------------------------------------------------------- fasi, messaggi
def _inizia_fase():
    """Chiamata con _LOCK preso alla messa in coda: se non c'e una fase in corso ne apre una (i contatori della fase si leggono per differenza)."""
    if _FASE["t0"] is None:
        _FASE.update(t0=time.monotonic(), copiati0=_CONT["copiati"], mb0=_CONT["mb"], errori0=_CONT["errori"], archivi0=_CONT["archivi"], in_archivi0=_CONT["in_archivi"])
        _CONT["ultimo_msg"] = _FASE["t0"]                              # la prima riga di avanzamento non prima di INTERVALLO_MSG_S


def _conta_fase():
    with _LOCK:
        return dict(copiati=_CONT["copiati"] - _FASE["copiati0"], mb=_CONT["mb"] - _FASE["mb0"], errori=_CONT["errori"] - _FASE["errori0"],
                    archivi=_CONT["archivi"] - _FASE["archivi0"], in_archivi=_CONT["in_archivi"] - _FASE["in_archivi0"],
                    durata=0.0 if _FASE["t0"] is None else time.monotonic() - _FASE["t0"])


def _stampa_riepilogo(forza=False):
    """Riga di avanzamento: mai piu di una ogni INTERVALLO_MSG_S secondi, nessuna riga per file."""
    ora = time.monotonic()
    with _LOCK:
        if not forza and ora - _CONT["ultimo_msg"] < INTERVALLO_MSG_S:
            return
        _CONT["ultimo_msg"] = ora
    c = _conta_fase()
    if c["copiati"] or c["errori"]:
        print(f"[drive] in sfondo: {c['copiati']} file copiati su Drive ({c['mb']:.1f} MB)" + (f", {c['errori']} errori (la cache locale e intatta)" if c["errori"] else ""), flush=True)


def riepilogo_fase(stampa=True, in_coda=0):
    """Riepilogo di fine fase «copiati N file, M MB su Drive in T s; errori E» (una sola riga) e azzeramento dei contatori della fase. Ritorna il dict o None se non c'e stata attivita."""
    c = _conta_fase()
    with _LOCK:
        _FASE["t0"] = None
        _CONT["ultimo_msg"] = time.monotonic()
    if not (c["copiati"] or c["errori"]):
        return None
    if stampa:
        print(f"[drive] copiati {c['copiati']} file, {c['mb']:.1f} MB su Drive in {c['durata']:.0f} s; errori {c['errori']}"
              + (f"; {c['in_archivi']} file raggruppati in {c['archivi']} archivi" if c["archivi"] else "")
              + (f"; {in_coda} file ancora in coda" if in_coda else ""), flush=True)
    return c


# ---------------------------------------------------------------- coda e thread di sfondo
def _piccolo(tipo, rel, size):
    """True se il file si raggruppa in un archivio: file di DATI_DIR e JSON di quota_serie fino a SOGLIA_PICCOLI_MB (i .nc della cache EDH restano un file per anno)."""
    if SOGLIA_PICCOLI_MB <= 0 or size / 1e6 > SOGLIA_PICCOLI_MB:
        return False
    return tipo == "dati" or Path(rel).suffix == ".json"


def _sezione(tipo, rel):
    parts = Path(rel).parts
    if tipo == "dati":
        return parts[0] if len(parts) > 1 else "_radice"
    return "quota_serie"


def _base(sezione):
    return re.sub(r"[^A-Za-z0-9_-]", "_", str(sezione)) or "_"


def _metti_in_coda(tipo, loc, drv, rel, size, mtime):
    src = Path(loc) / rel
    k = str(src)
    dst = Path(drv) / rel
    with _LOCK:
        if k in _PENDENTI or _STATO["sospeso"]:
            return False
        delta = 0.0
        if tipo == "dati":                                            # i MB di DATI_DIR si prenotano subito: il limite totale vale anche per la coda
            prima = _RISERVATO.get(k)
            if prima is None:
                try:
                    prima = os.stat(dst).st_size
                except OSError:
                    prima = 0
            delta = (size - prima) / 1e6
            _CONT["dati_mb"] += delta
            _RISERVATO[k] = size
        _inizia_fase()
        _PENDENTI[k] = (tipo, src, dst, size, mtime, delta)
    _CODA.put(k)
    _avvia_thread()
    return True


def _metti_in_piccoli(tipo, loc, drv, rel, size, mtime):
    """Un file piccolo non si copia da solo: aspetta nell'insieme dei piccoli e parte in un archivio (ogni ARCHIVIO_INTERVALLO_S, a fine fase, a fine cella)."""
    k = str(Path(loc) / rel)
    with _LOCK:
        if _STATO["sospeso"]:
            return False
        a = _ARCHIVIATI.get(k)
        if a and a[0] == size and mtime <= a[1] + TOLLERANZA_MTIME_S:
            return False                                              # gia in un archivio su Drive
        p = _PICCOLI.get(k)
        if p and p[4] == size and p[5] == mtime:
            return False                                              # gia in attesa
        if tipo == "dati":
            _CONT["dati_mb"] += (size - _RISERVATO.get(k, 0)) / 1e6
            _RISERVATO[k] = size
        if not _PICCOLI:
            _CONT["ultimo_flush"] = time.monotonic()                  # l'intervallo si conta dal primo file in attesa
        _inizia_fase()
        _PICCOLI[k] = (tipo, loc, drv, rel, size, mtime)
    return True


def _n_file_pendenti():
    """File ancora da copiare: in coda o in copia, piu i piccoli in attesa di un archivio."""
    with _LOCK:
        return sum(j[3] if j[0] == "archivio" else 1 for j in _PENDENTI.values()) + len(_PICCOLI)


def _flush_piccoli(forza=False):
    """Trasforma i piccoli in attesa in lavori di archivio (uno per sezione; una sezione con un lavoro in corso aspetta). Ritorna il numero di lavori creati."""
    ora = time.monotonic()
    nuovi = []
    with _LOCK:
        if not _PICCOLI or _STATO["sospeso"]:
            return 0
        if not forza and ora - _CONT["ultimo_flush"] < ARCHIVIO_INTERVALLO_S:
            return 0
        gruppi = {}
        for k, v in list(_PICCOLI.items()):
            tipo, loc, drv, rel, size, mtime = v
            sez = _sezione(tipo, rel)
            kk = f"arch|{tipo}|{sez}"
            if kk in _PENDENTI:
                continue
            gruppi.setdefault(kk, (tipo, loc, drv, sez, {}))[4][k] = v
            del _PICCOLI[k]
        for kk, (tipo, loc, drv, sez, voci) in gruppi.items():
            _ARCH_JOBS[kk] = (tipo, loc, drv, sez, voci)
            _PENDENTI[kk] = ("archivio", None, None, len(voci), 0, 0.0)
            nuovi.append(kk)
        _CONT["ultimo_flush"] = ora
    for kk in nuovi:
        _CODA.put(kk)
    if nuovi:
        _avvia_thread()
    return len(nuovi)


# ---------------------------------------------------------------- archivi tar dei file piccoli
def _elenco_archivi(drv):
    """{base: [(seq, nome)]} degli archivi in <drv>/_archivi: una sola lettura della cartella."""
    out = {}
    try:
        nomi = os.listdir(Path(drv) / ARCHIVI_DIR)
    except OSError:
        return out
    for n in nomi:
        m = re.fullmatch(r"(.+)\.(\d{6})\.tar", n)
        if m:
            out.setdefault(m.group(1), []).append((int(m.group(2)), n))
    for v in out.values():
        v.sort()
    return out


def _prossimo_seq(drv, base):
    key = (str(drv), base)
    with _LOCK:
        if key not in _SEQ:
            ex = _elenco_archivi(drv).get(base, [])
            _SEQ[key] = ex[-1][0] if ex else 0
        _SEQ[key] += 1
        return _SEQ[key]


def _cartella_temp():
    d = Path(_STATO["cache_dir"] or ".") / ".drive_tmp"                # sul disco locale, nascosta: non si copia e non si indicizza
    d.mkdir(parents=True, exist_ok=True)
    return d


def _verifica_tar(percorso, attesi):
    """True se l'archivio locale contiene esattamente i membri attesi {nome: byte}."""
    try:
        with tarfile.open(percorso, "r") as tf:
            visti = {m.name: m.size for m in tf}
        return visti == attesi
    except Exception:
        return False


def _scrivi_archivio(tipo, drv, base, voci):
    """Costruisce un archivio tar (non compresso) sul disco locale con i file `voci` e lo copia su Drive con le stesse garanzie di ogni altra copia (nome temporaneo,
    rinomina atomica con ripiego, verifica della dimensione): una sola scrittura invece di una per file. Ritorna (esito, {k: (byte, mtime)}, rimandati{k: voce})."""
    tmp_loc = _cartella_temp() / f".{base}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp"
    aggiunti, rimandati, membri = {}, {}, {}
    try:
        with tarfile.open(tmp_loc, "w", format=tarfile.PAX_FORMAT) as tf:
            for k, v in voci.items():
                rel = v[3]
                try:
                    s0 = os.stat(k)
                    with open(k, "rb") as f:
                        dati = f.read()
                    s1 = os.stat(k)
                except OSError:
                    continue                                             # sparito: non c'e piu nulla da copiare
                if len(dati) != s0.st_size or (s1.st_size, s1.st_mtime) != (s0.st_size, s0.st_mtime):
                    rimandati[k] = v                                     # modificato mentre lo si leggeva: alla prossima
                    continue
                ti = tarfile.TarInfo(Path(rel).as_posix())
                ti.size, ti.mtime, ti.mode = len(dati), s0.st_mtime, 0o644
                tf.addfile(ti, io.BytesIO(dati))
                aggiunti[k] = (s0.st_size, s0.st_mtime)
                membri[ti.name] = s0.st_size
        if not aggiunti:
            return "vuoto", aggiunti, rimandati
        if not _verifica_tar(tmp_loc, membri):
            return "errore", {}, dict(voci)
        seq = _prossimo_seq(drv, base)
        dst = Path(drv) / ARCHIVI_DIR / f"{base}.{seq:06d}.tar"
        esito = _copia_esito(tmp_loc, dst)
        if esito != "ok":
            return "errore", {}, dict(voci)
        return "ok", aggiunti, rimandati
    except Exception:
        return "errore", {}, dict(voci)
    finally:
        try:
            tmp_loc.unlink(missing_ok=True)
        except OSError:
            pass


def _compatta(drv, base):
    """Se gli archivi di una sezione superano ARCHIVI_MAX li riunisce in uno (l'ultima versione di ogni file) e toglie i vecchi solo dopo che il nuovo e su Drive.
    Ritorna True se ha compattato. Non solleva mai."""
    try:
        elenco = _elenco_archivi(drv).get(base, [])
        if len(elenco) <= ARCHIVI_MAX:
            return False
        tmpdir = _cartella_temp()
        unito = tmpdir / f".{base}.unito.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp"
        visti = set()
        try:
            with tarfile.open(unito, "w", format=tarfile.PAX_FORMAT) as out:
                for seq, nome in reversed(elenco):                       # dal piu nuovo: la versione piu recente vince
                    loc = tmpdir / f".{nome}.{uuid.uuid4().hex[:8]}.tmp"
                    try:
                        if _copia_esito(Path(drv) / ARCHIVI_DIR / nome, loc) != "ok":
                            return False
                        with tarfile.open(loc, "r") as tf:
                            for m in tf:
                                if not m.isfile() or m.name in visti:
                                    continue
                                visti.add(m.name)
                                out.addfile(m, tf.extractfile(m))
                    finally:
                        loc.unlink(missing_ok=True)
            seq = _prossimo_seq(drv, base)
            dst = Path(drv) / ARCHIVI_DIR / f"{base}.{seq:06d}.tar"
            if _copia_esito(unito, dst) != "ok":
                return False
        finally:
            unito.unlink(missing_ok=True)
        for _, nome in elenco:
            try:
                (Path(drv) / ARCHIVI_DIR / nome).unlink()
            except OSError:
                pass
        return True
    except Exception:
        return False


def _esegui_archivio(k):
    with _LOCK:
        job = _ARCH_JOBS.get(k)
    if job is None:
        return
    tipo, loc, drv, sez, voci = job
    base = _base(sez)
    esito, aggiunti, rimandati = "errore", {}, dict(voci)
    try:
        if _STATO["sospeso"]:
            return
        esito, aggiunti, rimandati = _scrivi_archivio(tipo, drv, base, voci)
        with _LOCK:
            if esito == "ok":
                mb = sum(a[0] for a in aggiunti.values()) / 1e6
                _CONT["copiati"] += len(aggiunti)
                _CONT["mb"] += mb
                _CONT["archivi"] += 1
                _CONT["in_archivi"] += len(aggiunti)
                _STATO["errori_di_fila"] = 0
                _ARCHIVIATI.update(aggiunti)
            elif esito == "errore":
                _CONT["errori"] += len(voci)
                _STATO["errori_di_fila"] += 1
                if _CONT["avvisi"] < 5:
                    _CONT["avvisi"] += 1
                    print(f"[drive] archivio «{base}» ({len(voci)} file) su Drive non riuscito: la cache locale e intatta, si continua (si riprovera)", flush=True)
                if _STATO["errori_di_fila"] >= ERRORI_MAX_DI_FILA and not _STATO["sospeso"]:
                    _STATO["sospeso"] = True
                    print(f"[drive] {ERRORI_MAX_DI_FILA} errori di fila: copia su Drive SOSPESA per questa esecuzione (spazio esaurito o Drive non raggiungibile?); "
                          "la cache locale e intatta, la pipeline continua", flush=True)
        if esito == "ok":
            _compatta(drv, base)
    except Exception:
        pass
    finally:
        with _COND:
            for kk, v in rimandati.items():
                if kk in voci and not _STATO["sospeso"]:
                    _PICCOLI.setdefault(kk, v)                           # da riprovare (modificato durante la lettura, o copia non riuscita)
            for kk in voci:
                if kk not in aggiunti and kk not in rimandati and not os.path.exists(kk):
                    _CONT["dati_mb"] -= _RISERVATO.pop(kk, 0) / 1e6      # sparito: la prenotazione si restituisce
            _PENDENTI.pop(k, None)
            _ARCH_JOBS.pop(k, None)
            _COND.notify_all()
        _stampa_riepilogo()


def _esegui(k):
    if k.startswith("arch|"):
        return _esegui_archivio(k)
    with _LOCK:
        job = _PENDENTI.get(k)
    if job is None:
        return
    tipo, src, dst, size, mtime, delta = job
    ok = False
    try:
        if _STATO["sospeso"] or not src.exists():
            return
        if not _serve(dst, size, mtime):
            _VISTI[k] = (size, mtime)
            return
        esito = _copia_esito(src, dst)
        with _LOCK:
            if esito == "ok":
                ok = True
                _CONT["copiati"] += 1
                _CONT["mb"] += size / 1e6
                _STATO["errori_di_fila"] = 0
                _VISTI[k] = (size, mtime)
            elif esito == "errore":
                _CONT["errori"] += 1
                _STATO["errori_di_fila"] += 1
                if _CONT["avvisi"] < 5:
                    _CONT["avvisi"] += 1
                    print(f"[drive] copia di {src.name} su Drive non riuscita: la cache locale e intatta, si continua (si riprovera)", flush=True)
                if _STATO["errori_di_fila"] >= ERRORI_MAX_DI_FILA and not _STATO["sospeso"]:
                    _STATO["sospeso"] = True
                    print(f"[drive] {ERRORI_MAX_DI_FILA} errori di fila: copia su Drive SOSPESA per questa esecuzione (spazio esaurito o Drive non raggiungibile?); "
                          "la cache locale e intatta, la pipeline continua", flush=True)
    except Exception:
        pass
    finally:
        with _COND:
            _PENDENTI.pop(k, None)
            if not ok:
                _CONT["dati_mb"] -= delta                              # la prenotazione si restituisce se non si e copiato
                if tipo == "dati":
                    prima = size - delta * 1e6
                    if prima > 0:
                        _RISERVATO[k] = prima
                    else:
                        _RISERVATO.pop(k, None)
            _COND.notify_all()
        _stampa_riepilogo()


def _lavoratore(stop):
    while not stop.is_set():
        try:
            k = _CODA.get(timeout=0.2)
        except queue.Empty:
            continue
        _esegui(k)


def _sorvegliante(stop):
    while not stop.wait(max(0.05, float(INTERVALLO_SCANSIONE_S))):
        try:
            if _STATO["avviato"] and not _STATO["sospeso"]:
                _scansiona()
                _flush_piccoli()
        except Exception:
            pass


def _avvia_thread():
    with _LOCK:
        stop = _THREAD["stop"]
        if stop is not None and not stop.is_set() and any(t.is_alive() for t in _THREAD["lavoratori"]):
            return
        stop = threading.Event()
        _THREAD["stop"] = stop
        _THREAD["lavoratori"] = [threading.Thread(target=_lavoratore, args=(stop,), daemon=True, name=f"edh_drive_{i}") for i in range(max(1, int(LAVORATORI)))]
        _THREAD["sorvegliante"] = threading.Thread(target=_sorvegliante, args=(stop,), daemon=True, name="edh_drive_scan")
        for t in _THREAD["lavoratori"] + [_THREAD["sorvegliante"]]:
            t.start()


def ferma(attesa_s=0.0):
    """Ferma i thread di sfondo (le copie ancora in coda sono perse, come in un'interruzione del runtime; quelle in corso finiscono). attesa_s: attesa massima della fine."""
    with _LOCK:
        stop = _THREAD["stop"]
        ts = list(_THREAD["lavoratori"]) + ([_THREAD["sorvegliante"]] if _THREAD["sorvegliante"] else [])
        _THREAD.update(stop=None, lavoratori=[], sorvegliante=None)
    if stop is not None:
        stop.set()
    for t in ts:
        t.join(timeout=max(0.0, attesa_s) if attesa_s else 5.0)
    with _COND:
        _PENDENTI.clear()
        _COND.notify_all()
    while True:
        try:
            _CODA.get_nowait()
        except queue.Empty:
            break


def attendi(timeout_s=None):
    """Aspetta che la coda di copia si svuoti. Ritorna il numero di file ancora in coda o in copia (0 = tutto copiato)."""
    fine = None if timeout_s is None else time.monotonic() + max(0.0, timeout_s)
    with _COND:
        while _PENDENTI:
            resto = None if fine is None else fine - time.monotonic()
            if resto is not None and resto <= 0:
                break
            if not any(t.is_alive() for t in _THREAD["lavoratori"]):
                break                                                # nessun thread: niente avanza
            _COND.wait(timeout=0.2 if resto is None else min(0.2, resto))
        return len(_PENDENTI)


def notifica(percorso):
    """Chiamata da edh_cache dopo ogni file scritto: lo mette subito in coda di copia (i file piccoli in attesa di un archivio). Non solleva mai e non aspetta."""
    try:
        if not ATTIVO or not _STATO["avviato"] or _STATO["sospeso"]:
            return False
        r = _radice_di(percorso)
        if r is None:
            return False
        tipo, loc, drv, rel = r
        if _temporaneo(rel.name):
            return False
        st = os.stat(percorso)
        if tipo == "dati" and not _ammesso_dati(rel, st.st_size, str(Path(loc) / rel)):
            return False
        if _piccolo(tipo, rel, st.st_size):
            return _metti_in_piccoli(tipo, loc, drv, rel, st.st_size, st.st_mtime)
        return _metti_in_coda(tipo, loc, drv, rel, st.st_size, st.st_mtime)
    except Exception:
        return False


def _scansiona(forza=False):
    """Rilegge le cartelle locali e mette in coda i file nuovi o cambiati (i piccoli in attesa di un archivio). Ritorna (candidati, messi in coda)."""
    cand = coda = 0
    ora = time.time()
    for tipo, loc, drv in _radici():
        for rel, size, mtime in _elenca(loc, tipo):
            k = str(Path(loc) / rel)
            cand += 1
            if _VISTI.get(k) == (size, mtime):
                continue
            if not forza and ora - mtime < ETA_MIN_S:
                continue                                              # puo essere ancora in scrittura: alla prossima scansione
            piccolo = _piccolo(tipo, rel, size)
            if not piccolo and not _serve(Path(drv) / rel, size, mtime):
                _VISTI[k] = (size, mtime)
                continue
            if tipo == "dati" and not _ammesso_dati(rel, size, k):
                continue
            if (_metti_in_piccoli if piccolo else _metti_in_coda)(tipo, loc, drv, rel, size, mtime):
                coda += 1
    return cand, coda


# ---------------------------------------------------------------- ripristino da Drive e sincronizzazione
def sincronizza_cartelle(da, a, stampa=True, etichetta="copia", tipo="edh"):
    """Copia (in parallelo) i file mancanti o piu recenti di `da` in `a`. Ritorna dict(copiati, gia_presenti, errori, mb)."""
    elenco = _elenca(da, tipo)
    lavori = [(r, s, m) for r, s, m in elenco if _serve(Path(a) / r, s, m)]
    esiti = {"copiati": 0, "gia_presenti": len(elenco) - len(lavori), "errori": 0, "mb": 0.0}

    def _uno(lav):
        r, s, _ = lav
        return s, _copia(Path(da) / r, Path(a) / r)
    if lavori:
        with ThreadPoolExecutor(max_workers=max(1, int(COPIE_PARALLELE))) as ex:
            for s, ok in ex.map(_uno, lavori):
                if ok:
                    esiti["copiati"] += 1
                    esiti["mb"] += s / 1e6
                else:
                    esiti["errori"] += 1
    esiti["mb"] = round(esiti["mb"], 1)
    if stampa and (lavori or esiti["gia_presenti"]):
        print(f"[drive] {etichetta}: {esiti['copiati']} file copiati ({esiti['mb']} MB), {esiti['gia_presenti']} gia presenti"
              + (f", {esiti['errori']} errori (si continua con la cache locale)" if esiti["errori"] else ""), flush=True)
    return esiti


def _estrai_membro(tf, m, dest):
    """Scrive su `dest` il membro `m` dell'archivio `tf` (nome temporaneo, verifica della dimensione, rinomina atomica)."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(f".{dest.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp")
    try:
        with open(tmp, "wb") as out:
            shutil.copyfileobj(tf.extractfile(m), out)
        if tmp.stat().st_size != m.size:
            return False
        os.replace(tmp, dest)
        os.utime(dest, (m.mtime, m.mtime))
        return True
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass


def _nome_sicuro(nome):
    p = Path(nome)
    return bool(nome) and not p.is_absolute() and ".." not in p.parts and not any(x.startswith(".") for x in p.parts) and not _temporaneo(p.name)


def _ripristina_archivi(drv, locale, tipo):
    """Ripristina dagli archivi tar su Drive i file che localmente mancano. Una sola lettura della cartella degli archivi; ogni archivio si copia sul disco locale e si legge
    in sequenza (dal piu nuovo: la versione piu recente di un file vince). Un file locale mai si sovrascrive. Ritorna dict(copiati, errori, mb, membri, noti{k: byte})."""
    es = {"copiati": 0, "errori": 0, "mb": 0.0, "membri": 0, "noti": {}}
    elenco = _elenco_archivi(drv)
    if not elenco:
        return es
    visti = set()
    tmpdir = _cartella_temp()
    for base, lista in sorted(elenco.items()):
        with _LOCK:
            _SEQ[(str(drv), base)] = max(_SEQ.get((str(drv), base), 0), lista[-1][0])
        for seq, nome in reversed(lista):
            loc_tar = tmpdir / f".{nome}.{uuid.uuid4().hex[:8]}.tmp"
            try:
                if _copia_esito(Path(drv) / ARCHIVI_DIR / nome, loc_tar) != "ok":
                    es["errori"] += 1
                    continue
                with tarfile.open(loc_tar, "r") as tf:
                    for m in tf:
                        if not m.isfile() or m.name in visti or not _nome_sicuro(m.name):
                            continue
                        visti.add(m.name)
                        es["membri"] += 1
                        dest = Path(locale) / m.name
                        k = str(dest)
                        try:
                            if dest.exists():
                                if dest.stat().st_size == m.size:
                                    with _LOCK:
                                        _ARCHIVIATI[k] = (m.size, m.mtime)
                                    es["noti"][k] = m.size
                                continue
                            if _estrai_membro(tf, m, dest):
                                es["copiati"] += 1
                                es["mb"] += m.size / 1e6
                                es["noti"][k] = m.size
                                with _LOCK:
                                    _ARCHIVIATI[k] = (m.size, m.mtime)
                            else:
                                es["errori"] += 1
                        except Exception:
                            es["errori"] += 1
            except Exception:
                es["errori"] += 1
            finally:
                try:
                    loc_tar.unlink(missing_ok=True)
                except OSError:
                    pass
    return es


def _ripristina(drive_radice, locale, tipo):
    """Da Drive al disco locale SOLO i file che localmente mancano (il locale e vivo e validato): prima i file singoli (una sola lettura delle cartelle di Drive, nessuna
    chiamata per i file gia presenti), poi gli archivi dei file piccoli. Ritorna dict(copiati, errori, mb, su_drive)."""
    nomi = [r for r, _, _ in _cammina(drive_radice, tipo, con_stat=False, escludi_top=(SOTTO_DATI,) if tipo == "edh" else ())]
    lavori = [r for r in nomi if not (Path(locale) / r).exists()]
    es = {"copiati": 0, "errori": 0, "mb": 0.0, "su_drive": len(nomi)}

    def _uno(r):
        ok = _copia(Path(drive_radice) / r, Path(locale) / r)
        try:
            return os.stat(Path(locale) / r).st_size if ok else 0, ok
        except OSError:
            return 0, False
    if lavori:
        with ThreadPoolExecutor(max_workers=max(1, int(COPIE_PARALLELE))) as ex:
            for s, ok in ex.map(_uno, lavori):
                if ok:
                    es["copiati"] += 1
                    es["mb"] += s / 1e6
                else:
                    es["errori"] += 1
    ea = _ripristina_archivi(drive_radice, locale, tipo)
    for kk in ("copiati", "errori", "mb"):
        es[kk] += ea[kk]
    es["su_drive"] += ea["membri"]
    if tipo == "dati":                                                  # file di DATI_DIR gia su Drive: contano nel limite totale (dimensioni dal disco locale, nessuna chiamata a Drive)
        noti = dict(ea["noti"])
        for r in nomi:
            try:
                noti[str(Path(locale) / r)] = os.stat(Path(locale) / r).st_size
            except OSError:
                pass
        with _LOCK:
            _RISERVATO.update(noti)
            _CONT["dati_mb"] = sum(_RISERVATO.values()) / 1e6
    es["mb"] = round(es["mb"], 1)
    return es


def _pulisci_temporanei(drive_dir):
    """Toglie da Drive i temporanei orfani (residui di un'interruzione a meta copia): file nascosti .tmp piu vecchi di TMP_ORFANI_ETA_S."""
    n = 0
    ora = time.time()
    for dp, dn, fn in os.walk(str(drive_dir)):
        for nome in fn:
            if nome.startswith(".") and ".tmp" in nome:
                f = Path(dp) / nome
                try:
                    if ora - f.stat().st_mtime >= TMP_ORFANI_ETA_S:
                        f.unlink()
                        n += 1
                except OSError:
                    continue
    return n


def mb_occupati(cartella, tipo="edh"):
    """MB dei file specchiati in `cartella`."""
    return round(sum(s for _, s, _ in _elenca(cartella, tipo)) / 1e6, 1)


def _mb_drive(radice, massimo=50, escludi_top=()):
    """(MB, troncato) dei file sotto una cartella di Drive; le chiamate a Drive si fermano dopo `massimo` file (su FUSE una chiamata per file costa: con gli archivi i file
    sono pochi e il totale e esatto, con migliaia di file singoli e un minimo, dichiarato «oltre»)."""
    tot = n = 0
    for dp, dn, fn in os.walk(str(radice)):
        if Path(dp) == Path(radice):
            dn[:] = [d for d in dn if d not in escludi_top]
        for nome in fn:
            if _temporaneo(nome):
                continue
            if n >= massimo:
                return round(tot / 1e6, 1), True
            try:
                tot += os.stat(Path(dp) / nome).st_size
                n += 1
            except OSError:
                continue
    return round(tot / 1e6, 1), False


def dichiara(cache_dir=None, stampa=True):
    """Riga con MB occupati su disco locale e su Drive, spazio libero (dichiarato, non stimato) e file in coda."""
    cache_dir = cache_dir or _STATO["cache_dir"]
    righe = []
    if cache_dir:
        righe.append(f"cache locale {mb_occupati(cache_dir)} MB in {cache_dir}")
        try:
            righe.append(f"disco locale libero {shutil.disk_usage(cache_dir if Path(cache_dir).exists() else '/').free / 1e9:.1f} GB")
        except OSError:
            pass
    if _STATO["drive_dir"]:
        dd = Path(_STATO["drive_dir"])
        mb, tr = _mb_drive(dd, escludi_top=(SOTTO_DATI,))
        if (dd / SOTTO_DATI).is_dir():
            mbd, trd = _mb_drive(dd / SOTTO_DATI)
            righe.append(f"Drive {'oltre ' if tr else ''}{mb} MB di cache EDH + {'oltre ' if trd else ''}{mbd} MB di dati dei servizi in {dd}")
        else:
            righe.append(f"Drive {'oltre ' if tr else ''}{mb} MB in {dd}")
        try:
            righe.append(f"Drive libero {shutil.disk_usage(_STATO['drive_dir']).free / 1e9:.1f} GB (spazio del disco montato)")
        except OSError:
            pass
        if _n_file_pendenti():
            righe.append(f"{_n_file_pendenti()} file ancora in coda di copia")
        if _CONT["saltati"]:
            righe.append(f"{_CONT['saltati']} file di DATI_DIR non copiati ({_CONT['saltati_mb']:.0f} MB, oltre i limiti {DATI_MAX_FILE_MB:.0f} MB per file e {DATI_MAX_TOT_MB:.0f} MB in totale)")
        if _STATO["sospeso"]:
            righe.append("copia SOSPESA per errori ripetuti")
    msg = "[drive] " + "; ".join(righe) if righe else "[drive] non attivo"
    if stampa:
        print(msg, flush=True)
    return msg


def stato():
    """Contatori dello specchio: dict(attivo, avviato, sospeso, in_coda [file], copiati, mb, errori, saltati, archivi)."""
    with _LOCK:
        return dict(attivo=ATTIVO, avviato=_STATO["avviato"], sospeso=_STATO["sospeso"], in_coda=_n_file_pendenti(), copiati=_CONT["copiati"], mb=round(_CONT["mb"], 1),
                    errori=_CONT["errori"], saltati=_CONT["saltati"], archivi=_CONT["archivi"])


def _radice_cache(cache_dir):
    p = Path(str(cache_dir))
    return str(p.parent) if p.name in ("std", "era5rad") else str(p)


def avvia(cache_dir="/content/edh_cache", stampa=True, dati_dir=None):
    """Se CACHE_SU_DRIVE e attivo: monta Drive, crea la cartella dedicata, RIPRISTINA sul disco locale i file che mancano (stampa «ripristinati N file da Drive»), poi
    avvia la copia incrementale in sfondo. Ritorna dict(attivo, messaggio, ...). Un errore non solleva mai: si continua con la cache locale."""
    cache_dir = _radice_cache(cache_dir)
    if not ATTIVO:
        return dict(attivo=False, messaggio="CACHE_SU_DRIVE spento: cache solo sul disco locale")
    dati_dir = str(dati_dir) if dati_dir else DATI_DIR
    ok, msg, base = monta()
    if not ok:
        ferma(0)
        _STATO.update(drive_dir=None, cache_dir=None, dati_dir=None, avviato=False, fallito=True)
        if stampa:
            print(f"[drive] {msg}", flush=True)
        return dict(attivo=False, messaggio=msg)
    try:
        drive_dir = Path(base) / CARTELLA
        drive_dir.mkdir(parents=True, exist_ok=True)
        _azzera_stato()
        _STATO.update(drive_dir=str(drive_dir), cache_dir=cache_dir, dati_dir=dati_dir, avviato=False, fallito=False)
        if stampa:
            print(f"[drive] {msg}; cartella dedicata {drive_dir}", flush=True)
        orfani = _pulisci_temporanei(drive_dir)
        shutil.rmtree(Path(cache_dir) / ".drive_tmp", ignore_errors=True)    # residui locali di un'interruzione
        tot = dict(copiati=0, errori=0, mb=0.0, su_drive=0)
        for tipo, loc, drv in _radici():
            es = _ripristina(drv, loc, tipo)
            for k in ("copiati", "errori", "mb", "su_drive"):
                tot[k] += es[k]
        if stampa:
            print(f"[drive] ripristinati {tot['copiati']} file da Drive ({round(tot['mb'], 1)} MB, {tot['su_drive']} su Drive)"
                  + (f", {tot['errori']} non riusciti (si continua con la cache locale)" if tot["errori"] else "")
                  + (f"; tolti {orfani} temporanei di un'interruzione precedente" if orfani else ""), flush=True)
        if tot["copiati"]:
            try:
                import edh_cache_indice as IX
                IX.dimentica()                                   # i file ripristinati si indicizzano (e validano) alla prossima richiesta
            except Exception:
                pass
        _STATO["avviato"] = True
        _avvia_thread()
        _installa_gancio()
        _scansiona(forza=True)                                   # i file locali non ancora su Drive si copiano in sfondo
    except Exception as e:
        ferma(0)
        _STATO.update(drive_dir=None, cache_dir=None, dati_dir=None, avviato=False, fallito=True)
        msg = f"Drive non utilizzabile ({type(e).__name__}: {str(e)[:120]}); la cache resta sul disco locale"
        if stampa:
            print(f"[drive] {msg}", flush=True)
        return dict(attivo=False, messaggio=msg)
    dichiara(cache_dir, stampa)
    return dict(attivo=True, messaggio=msg, drive_dir=str(drive_dir), copiati=tot["copiati"], ripristinati=tot["copiati"], errori=tot["errori"])


def assicura(cache_dir, stampa=True):
    """Chiamata da edh_cache.piano PRIMA di leggere l'indice: se CACHE_SU_DRIVE e acceso e il ripristino non e ancora avvenuto (cella 2 non rieseguita) lo fa ora.
    Un tentativo fallito non si ripete. Non solleva mai."""
    try:
        if ATTIVO and not _STATO["avviato"] and not _STATO["fallito"]:
            avvia(cache_dir, stampa)
    except Exception:
        _STATO["fallito"] = True


def salva(cache_dir=None, stampa=True, attesa_s=None):
    """Fine fase: copia su Drive i file nuovi del disco locale (i piccoli in archivi tar) e aspetta (al massimo ATTESA_FINE_S) che la coda si svuoti, con un messaggio
    «attendo il completamento della copia su Drive (N file)» e a fine un solo riepilogo «copiati N file, M MB su Drive in T s; errori E». Se il tempo finisce, la copia prosegue
    in sfondo: nessun file va perso (restano sul disco locale e si ricopiano alla prossima esecuzione). Non solleva mai.
    Ritorna dict(copiati, gia_presenti, errori, mb, in_coda) per questa chiamata, oppure None."""
    if not ATTIVO or not _STATO["avviato"] or not _STATO["drive_dir"]:
        return None
    try:
        prima = dict(_CONT)
        cand, coda = _scansiona(forza=True)
        limite = ATTESA_FINE_S if attesa_s is None else attesa_s
        fine = time.monotonic() + max(0.0, limite)
        _flush_piccoli(forza=True)
        n = _n_file_pendenti()
        if n and stampa:
            print(f"[drive] attendo il completamento della copia su Drive ({n} file, al massimo {limite:.0f} s)", flush=True)
        for _ in range(50):
            err0 = _CONT["errori"]
            attendi(max(0.0, fine - time.monotonic()))
            if _STATO["sospeso"] or time.monotonic() >= fine or not (_PICCOLI or _PENDENTI) or _CONT["errori"] > err0:
                break                                               # finito, scaduto il tempo o un errore (si riprova alla prossima fase, non in un ciclo stretto)
            _flush_piccoli(forza=True)                              # piccoli rimasti indietro perche la loro sezione era in lavorazione
        resto = _n_file_pendenti()
        es = {"copiati": _CONT["copiati"] - prima["copiati"], "gia_presenti": max(0, cand - coda), "errori": _CONT["errori"] - prima["errori"],
              "mb": round(_CONT["mb"] - prima["mb"], 1), "in_coda": resto}
        if resto and stampa:
            print(f"[drive] dopo {limite:.0f} s mancano ancora {resto} file: la copia prosegue in sfondo e nulla va perso (la cache locale e intatta; quanto manca si ricopia alla prossima esecuzione)", flush=True)
        riepilogo_fase(stampa, resto)
        if es["copiati"] and stampa:
            dichiara(cache_dir or _STATO["cache_dir"], stampa)
        return es
    except KeyboardInterrupt:
        if stampa:
            print("[drive] attesa della copia interrotta: la copia prosegue in sfondo, la cache locale e intatta", flush=True)
        return None
    except Exception as e:
        if stampa:
            print(f"[drive] copia su Drive non riuscita ({type(e).__name__}: {str(e)[:120]}): la cache locale e intatta, si continua", flush=True)
        return None


# ---------------------------------------------------------------- fine cella (IPython)
def _installa_gancio():
    """Registra in IPython/Colab un gancio di fine cella: i file nuovi si mettono in coda e si aspetta (al massimo ATTESA_CELLA_S) che la copia finisca. Fuori da IPython non fa nulla."""
    try:
        if _GANCIO["fn"] is not None:
            return True
        ip = sys.modules.get("IPython")
        ipy = ip.get_ipython() if ip is not None and hasattr(ip, "get_ipython") else None
        if ipy is None or not hasattr(getattr(ipy, "events", None), "register"):
            return False

        def _fine_cella(*a, **k):
            try:
                if ATTIVO and _STATO["avviato"] and not _STATO["sospeso"]:
                    salva(attesa_s=ATTESA_CELLA_S)
            except BaseException:
                pass
        ipy.events.register("post_run_cell", _fine_cella)
        _GANCIO.update(ipy=ipy, fn=_fine_cella)
        return True
    except Exception:
        return False


def _rimuovi_gancio():
    try:
        if _GANCIO["fn"] is not None:
            _GANCIO["ipy"].events.unregister("post_run_cell", _GANCIO["fn"])
    except Exception:
        pass
    _GANCIO.update(ipy=None, fn=None)


def dopo_download(cache_dir, stampa=True):
    """Chiamata da edh_cache.extract dopo i download: se CACHE_SU_DRIVE e attivo (e Drive non e ancora avviato, lo avvia) controlla che tutto sia in coda e aspetta
    la fine della copia al massimo ATTESA_FINE_S secondi."""
    if not ATTIVO or _STATO["fallito"]:
        return None
    if not _STATO["avviato"]:
        r = avvia(cache_dir, stampa)
        if not r["attivo"]:
            return None
    return salva(cache_dir, stampa)
