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
import os
import queue
import shutil
import sys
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
_ESCLUSE = ("_viste", "_quarantena")
_SUFFISSI_TEMP = (".tmp", ".part", ".partial", ".lock")
_LOCK = threading.RLock()
_COND = threading.Condition(_LOCK)
_PENDENTI = {}                        # chiave (percorso locale) -> lavoro, dalla messa in coda alla fine
_IN_CORSO = set()                     # percorsi di destinazione in copia in questo momento
_VISTI = {}                           # percorso locale -> (dimensione, mtime) gia sullo specchio
_CODA = queue.Queue()
_THREAD = {"stop": None, "lavoratori": [], "sorvegliante": None}
_CONT = {"copiati": 0, "mb": 0.0, "errori": 0, "saltati": 0, "saltati_mb": 0.0, "ultimo_msg": 0.0, "avvisi": 0, "dati_mb": 0.0}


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
    with _LOCK:
        _PENDENTI.clear()
        _IN_CORSO.clear()
        _VISTI.clear()
    while True:
        try:
            _CODA.get_nowait()
        except queue.Empty:
            break
    _CONT.update(copiati=0, mb=0.0, errori=0, saltati=0, saltati_mb=0.0, ultimo_msg=0.0, avvisi=0, dati_mb=0.0)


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


def _elenca(radice, tipo):
    """[(percorso relativo, byte, mtime)] dei file da specchiare sotto `radice`. tipo 'edh': .nc (ovunque) e JSON di quota_serie; tipo 'dati': tutti i file dei servizi."""
    out = []
    radice = str(radice)
    if not os.path.isdir(radice):
        return out
    for dp, dn, fn in os.walk(radice):
        dn[:] = sorted(d for d in dn if d not in _ESCLUSE and not d.startswith("."))
        rel_dir = Path(dp).relative_to(radice)
        for n in sorted(fn):
            if _temporaneo(n):
                continue
            if tipo == "edh":
                if not (n.endswith(".nc") or (n.endswith(".json") and "quota_serie" in rel_dir.parts)):
                    continue
            f = Path(dp) / n
            try:
                st = f.stat()
            except OSError:
                continue
            out.append((rel_dir / n, st.st_size, st.st_mtime))
    return out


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


def _ammesso_dati(rel, size):
    """Limiti della copia di DATI_DIR; True se si puo copiare. I saltati sono contati e dichiarati."""
    if size / 1e6 > DATI_MAX_FILE_MB or _CONT["dati_mb"] + size / 1e6 > DATI_MAX_TOT_MB:
        with _LOCK:
            if ("saltato", str(rel)) not in _VISTI:
                _VISTI[("saltato", str(rel))] = size
                _CONT["saltati"] += 1
                _CONT["saltati_mb"] += size / 1e6
        return False
    return True


# ---------------------------------------------------------------- coda e thread di sfondo
def _metti_in_coda(tipo, loc, drv, rel, size, mtime):
    src = Path(loc) / rel
    k = str(src)
    dst = Path(drv) / rel
    with _LOCK:
        if k in _PENDENTI or _STATO["sospeso"]:
            return False
        delta = 0.0
        if tipo == "dati":                                            # i MB di DATI_DIR si prenotano subito: il limite totale vale anche per la coda
            try:
                prima = os.stat(dst).st_size
            except OSError:
                prima = 0
            delta = (size - prima) / 1e6
            _CONT["dati_mb"] += delta
        _PENDENTI[k] = (tipo, src, dst, size, mtime, delta)
    _CODA.put(k)
    _avvia_thread()
    return True


def _stampa_riepilogo(forza=False):
    ora = time.monotonic()
    with _LOCK:
        if not forza and (ora - _CONT["ultimo_msg"] < 20.0 or _PENDENTI):
            return
        _CONT["ultimo_msg"] = ora
        c = dict(_CONT)
    if c["copiati"] or c["errori"]:
        print(f"[drive] in sfondo: {c['copiati']} file copiati su Drive ({c['mb']:.1f} MB)" + (f", {c['errori']} errori (la cache locale e intatta)" if c["errori"] else ""), flush=True)


def _esegui(k):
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
    """Chiamata da edh_cache dopo ogni file scritto: lo mette subito in coda di copia. Non solleva mai e non aspetta."""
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
        if tipo == "dati" and not _ammesso_dati(rel, st.st_size):
            return False
        return _metti_in_coda(tipo, loc, drv, rel, st.st_size, st.st_mtime)
    except Exception:
        return False


def _scansiona(forza=False):
    """Rilegge le cartelle locali e mette in coda i file nuovi o cambiati. Ritorna (candidati, in coda)."""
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
            if not _serve(Path(drv) / rel, size, mtime):
                _VISTI[k] = (size, mtime)
                continue
            if tipo == "dati" and not _ammesso_dati(rel, size):
                continue
            if _metti_in_coda(tipo, loc, drv, rel, size, mtime):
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


def _ripristina(drive_radice, locale, tipo):
    """Da Drive al disco locale SOLO i file che localmente mancano (il locale e vivo e validato). Ritorna dict(copiati, errori, mb)."""
    elenco = _elenca(drive_radice, tipo)
    lavori = [(r, s) for r, s, _ in elenco if not (Path(locale) / r).exists()]
    es = {"copiati": 0, "errori": 0, "mb": 0.0, "su_drive": len(elenco)}

    def _uno(lav):
        r, s = lav
        return s, _copia(Path(drive_radice) / r, Path(locale) / r)
    if lavori:
        with ThreadPoolExecutor(max_workers=max(1, int(COPIE_PARALLELE))) as ex:
            for s, ok in ex.map(_uno, lavori):
                if ok:
                    es["copiati"] += 1
                    es["mb"] += s / 1e6
                else:
                    es["errori"] += 1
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
        mb = mb_occupati(_STATO["drive_dir"])
        if (Path(_STATO["drive_dir"]) / SOTTO_DATI).is_dir():
            righe.append(f"Drive {mb} MB di cache EDH + {mb_occupati(Path(_STATO['drive_dir']) / SOTTO_DATI, 'dati')} MB di dati dei servizi in {_STATO['drive_dir']}")
        else:
            righe.append(f"Drive {mb} MB in {_STATO['drive_dir']}")
        try:
            righe.append(f"Drive libero {shutil.disk_usage(_STATO['drive_dir']).free / 1e9:.1f} GB (spazio del disco montato)")
        except OSError:
            pass
        if _PENDENTI:
            righe.append(f"{len(_PENDENTI)} file ancora in coda di copia")
        if _CONT["saltati"]:
            righe.append(f"{_CONT['saltati']} file di DATI_DIR non copiati ({_CONT['saltati_mb']:.0f} MB, oltre i limiti {DATI_MAX_FILE_MB:.0f} MB per file e {DATI_MAX_TOT_MB:.0f} MB in totale)")
        if _STATO["sospeso"]:
            righe.append("copia SOSPESA per errori ripetuti")
    msg = "[drive] " + "; ".join(righe) if righe else "[drive] non attivo"
    if stampa:
        print(msg, flush=True)
    return msg


def stato():
    """Contatori dello specchio: dict(attivo, avviato, sospeso, in_coda, copiati, mb, errori, saltati)."""
    with _LOCK:
        return dict(attivo=ATTIVO, avviato=_STATO["avviato"], sospeso=_STATO["sospeso"], in_coda=len(_PENDENTI), copiati=_CONT["copiati"], mb=round(_CONT["mb"], 1),
                    errori=_CONT["errori"], saltati=_CONT["saltati"])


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
        tot = dict(copiati=0, errori=0, mb=0.0, su_drive=0)
        for tipo, loc, drv in _radici():
            es = _ripristina(drv, loc, tipo)
            for k in ("copiati", "errori", "mb", "su_drive"):
                tot[k] += es[k]
            if tipo == "dati":
                _CONT["dati_mb"] = mb_occupati(drv, "dati")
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
    """Copia su Drive i file nuovi del disco locale e aspetta (al massimo ATTESA_FINE_S) che la coda si svuoti. Non solleva mai: un errore e un avviso.
    Ritorna dict(copiati, gia_presenti, errori, mb, in_coda)."""
    if not ATTIVO or not _STATO["avviato"] or not _STATO["drive_dir"]:
        return None
    try:
        prima = dict(_CONT)
        cand, coda = _scansiona(forza=True)
        resto = attendi(ATTESA_FINE_S if attesa_s is None else attesa_s)
        es = {"copiati": _CONT["copiati"] - prima["copiati"], "gia_presenti": max(0, cand - coda), "errori": _CONT["errori"] - prima["errori"],
              "mb": round(_CONT["mb"] - prima["mb"], 1), "in_coda": resto}
        if stampa and (es["copiati"] or es["errori"] or resto or cand):
            print(f"[drive] dal disco locale a Drive: {es['copiati']} file copiati ({es['mb']} MB), {es['gia_presenti']} gia presenti"
                  + (f", {es['errori']} errori (si continua con la cache locale)" if es["errori"] else "")
                  + (f"; {resto} file ancora in copia in sfondo (la pipeline prosegue)" if resto else ""), flush=True)
        if es["copiati"] and stampa:
            dichiara(cache_dir or _STATO["cache_dir"], stampa)
        return es
    except Exception as e:
        if stampa:
            print(f"[drive] copia su Drive non riuscita ({type(e).__name__}: {str(e)[:120]}): la cache locale e intatta, si continua", flush=True)
        return None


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
