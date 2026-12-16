# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Cache dei dati Earth Data Hub su Google Drive (parametro CACHE_SU_DRIVE, spento di default).

Scelta di progetto (16/12/2026): la cache VIVA resta sul disco locale di Colab (/content/edh_cache); Drive e uno SPECCHIO.
Motivi: Drive montato (FUSE) e lento per molti file piccoli e per le letture ripetute, le scritture atomiche con os.replace non sono garantite su FUSE
(la copia puo restare a meta o il rinomina puo fallire) e la pipeline legge e scrive l'indice e le viste di continuo. Con lo specchio:
- all'avvio (cella 2) `avvia` monta Drive, crea la cartella dedicata (MyDrive/<CACHE_DRIVE_CARTELLA>) e COPIA su disco locale i file annuali che mancano
  (stessa dimensione = gia presente): dopo un riavvio del runtime niente da riscaricare da Earth Data Hub;
- a fine di ogni estrazione che ha scaricato qualcosa `dopo_download` COPIA su Drive i file nuovi (prima con un nome temporaneo, poi rinomina; se il rinomina
  fallisce su Drive si ripiega su shutil.move; la dimensione e verificata): un riavvio non perde i download fatti;
- si copiano solo i file .nc sotto anni/ (esperimento_griglia). Non si copiano indice_cache.json (si ricostruisce dai file, che vengono validati), _viste,
  _quarantena e i file temporanei. Gli altri dati (OSM, ISTAT, ...) restano dove sono.
Un errore di Drive non ferma mai la pipeline: si stampa un avviso e si continua con la cache locale. Fuori da Colab (nessun modulo google.colab) non si fa
nulla e lo si dichiara. Non e provato su un Drive reale: solo con un Drive simulato (cartelle locali e modulo google.colab finto).
"""
import os
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ATTIVO = False
CARTELLA = "edh_cache_clima"
MONTAGGIO = "/content/drive"
BASE = "MyDrive"
COPIE_PARALLELE = 4
_STATO = {"drive_dir": None, "cache_dir": None, "avviato": False}
_ESCLUSE = ("_viste", "_quarantena")


def configura(attivo=False, cartella=None):
    """Imposta il parametro (CACHE_SU_DRIVE, CACHE_DRIVE_CARTELLA). Spegnendolo si dimentica lo specchio avviato."""
    global ATTIVO, CARTELLA
    ATTIVO = bool(attivo)
    if cartella:
        CARTELLA = str(cartella)
    if not ATTIVO or _STATO["drive_dir"] is None or Path(_STATO["drive_dir"]).name != CARTELLA:
        _STATO.update(drive_dir=None, cache_dir=None, avviato=False)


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
    except Exception as e:
        return False, f"Drive non montato ({type(e).__name__}: {str(e)[:120]}); la cache resta sul disco locale", None
    if not base.is_dir():
        return False, f"Drive montato ma {base} non esiste; la cache resta sul disco locale", None
    return True, f"Drive montato in {MONTAGGIO}", base


def _da_copiare(radice):
    """File .nc sotto <radice>/anni (percorso relativo, byte): senza viste, quarantena e temporanei."""
    out = []
    anni = Path(radice) / "anni"
    if not anni.is_dir():
        return out
    for f in sorted(anni.rglob("*.nc")):
        rel = f.relative_to(radice)
        if set(rel.parts) & set(_ESCLUSE) or ".tmp" in f.name or f.name.startswith("."):
            continue
        try:
            out.append((rel, f.stat().st_size))
        except OSError:
            continue
    return out


def _copia(src, dst):
    """Copia src in dst con nome temporaneo e rinomina; ripiego su shutil.move se il rinomina atomico fallisce; verifica la dimensione. Ritorna True se copiato."""
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(f".{dst.name}.tmp{os.getpid()}")
    try:
        shutil.copyfile(src, tmp)
        try:
            os.replace(tmp, dst)
        except OSError:
            shutil.move(str(tmp), str(dst))
        if dst.stat().st_size != Path(src).stat().st_size:
            dst.unlink(missing_ok=True)
            return False
        try:
            st = Path(src).stat()
            os.utime(dst, (st.st_atime, st.st_mtime))
        except OSError:
            pass
        return True
    finally:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass


def sincronizza_cartelle(da, a, stampa=True, etichetta="copia"):
    """Copia i file mancanti (o di dimensione diversa) di `da` in `a`. Ritorna dict(copiati, gia_presenti, errori, mb)."""
    dest = {str(r): s for r, s in _da_copiare(a)}
    lavori = [(r, s) for r, s in _da_copiare(da) if dest.get(str(r)) != s]
    gia = len(_da_copiare(da)) - len(lavori)
    esiti = {"copiati": 0, "gia_presenti": gia, "errori": 0, "mb": 0.0}

    def _uno(rs):
        r, s = rs
        try:
            return s, _copia(Path(da) / r, Path(a) / r)
        except Exception:
            return s, False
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


def mb_occupati(cartella):
    """MB dei file .nc della cache in `cartella` (solo quelli copiati su Drive)."""
    return round(sum(s for _, s in _da_copiare(cartella)) / 1e6, 1)


def dichiara(cache_dir=None, stampa=True):
    """Riga con MB occupati su disco locale e su Drive e spazio libero (dichiarato, non stimato)."""
    cache_dir = cache_dir or _STATO["cache_dir"]
    righe = []
    if cache_dir:
        righe.append(f"cache locale {mb_occupati(cache_dir)} MB in {cache_dir}")
        try:
            righe.append(f"disco locale libero {shutil.disk_usage(cache_dir if Path(cache_dir).exists() else '/').free / 1e9:.1f} GB")
        except OSError:
            pass
    if _STATO["drive_dir"]:
        righe.append(f"Drive {mb_occupati(_STATO['drive_dir'])} MB in {_STATO['drive_dir']}")
        try:
            righe.append(f"Drive libero {shutil.disk_usage(_STATO['drive_dir']).free / 1e9:.1f} GB (spazio del disco montato)")
        except OSError:
            pass
    msg = "[drive] " + "; ".join(righe) if righe else "[drive] non attivo"
    if stampa:
        print(msg, flush=True)
    return msg


def avvia(cache_dir="/content/edh_cache", stampa=True):
    """Se CACHE_SU_DRIVE e attivo: monta Drive, crea la cartella dedicata e porta su disco locale i file che mancano. Ritorna dict(attivo, messaggio, ...)."""
    cache_dir = str(cache_dir)
    if not ATTIVO:
        return dict(attivo=False, messaggio="CACHE_SU_DRIVE spento: cache solo sul disco locale")
    ok, msg, base = monta()
    if not ok:
        _STATO.update(drive_dir=None, cache_dir=None, avviato=False)
        if stampa:
            print(f"[drive] {msg}", flush=True)
        return dict(attivo=False, messaggio=msg)
    try:
        drive_dir = Path(base) / CARTELLA
        drive_dir.mkdir(parents=True, exist_ok=True)
        _STATO.update(drive_dir=str(drive_dir), cache_dir=cache_dir, avviato=True)
        if stampa:
            print(f"[drive] {msg}; cartella dedicata {drive_dir}", flush=True)
        es = sincronizza_cartelle(drive_dir, cache_dir, stampa, "da Drive al disco locale")
        if es["copiati"]:
            try:
                import edh_cache_indice as IX
                IX.dimentica()                                   # i file nuovi si indicizzano (e validano) alla prossima richiesta
            except Exception:
                pass
    except Exception as e:
        _STATO.update(drive_dir=None, cache_dir=None, avviato=False)
        msg = f"Drive non utilizzabile ({type(e).__name__}: {str(e)[:120]}); la cache resta sul disco locale"
        if stampa:
            print(f"[drive] {msg}", flush=True)
        return dict(attivo=False, messaggio=msg)
    dichiara(cache_dir, stampa)
    return dict(attivo=True, messaggio=msg, drive_dir=str(drive_dir), copiati=es["copiati"], errori=es["errori"])


def salva(cache_dir=None, stampa=True):
    """Copia su Drive i file nuovi del disco locale. Non solleva mai: un errore e un avviso."""
    if not ATTIVO or not _STATO["avviato"] or not _STATO["drive_dir"]:
        return None
    cache_dir = cache_dir or _STATO["cache_dir"]
    try:
        es = sincronizza_cartelle(cache_dir, _STATO["drive_dir"], stampa, "dal disco locale a Drive")
        if es["copiati"] and stampa:
            dichiara(cache_dir, stampa)
        return es
    except Exception as e:
        if stampa:
            print(f"[drive] copia su Drive non riuscita ({type(e).__name__}: {str(e)[:120]}): la cache locale e intatta, si continua", flush=True)
        return None


def dopo_download(cache_dir, stampa=True):
    """Chiamata da edh_cache.extract dopo un download: se CACHE_SU_DRIVE e attivo (e Drive non e ancora avviato, lo avvia) copia i file nuovi su Drive."""
    if not ATTIVO:
        return None
    if not _STATO["avviato"]:
        r = avvia(cache_dir, stampa)
        if not r["attivo"]:
            return None
    return salva(cache_dir, stampa)
