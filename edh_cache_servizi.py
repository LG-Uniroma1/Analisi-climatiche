# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Cache su disco per i servizi esterni (ISTAT, Overture, Overpass, ISPRA, Copernicus, PUN, NAP, GBA, ...) con scadenza configurabile e flag RISCARICA.

Requisito del proprietario: non riscaricare se non e necessario. Ogni servizio ha una scadenza in giorni (SCADENZE_GIORNI, modificabile con
configura()); finche il file in cache e piu giovane della scadenza, integro e RISCARICA e False, la rete non viene toccata. Con RISCARICA=True si
ignora la cache (e il file nuovo la sostituisce). Un file illeggibile non e cancellato: va in `_quarantena` della cartella del servizio e solo quello e riscaricato.
Un registro `registro_servizi.json` per cartella annota servizio, chiave, data, byte e URL senza parametri (nessun segreto): serve al rapporto.
Scrittura atomica con file temporaneo unico. Nessun dato personale.
Limiti: la scadenza e a tempo (non si accorge di aggiornamenti della fonte prima della scadenza); non provato con le fonti reali."""
import hashlib
import json
import os
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

RISCARICA = False
CACHE_DIR = None             # cartella predefinita (configura()); None = nessuna cache se non passata
SCADENZE_GIORNI = {          # scelte conservative: dati che cambiano poco -> scadenza lunga
    "istat": 365, "overture": 90, "overpass": 30, "osm": 30, "ispra": 180, "copernicus": 30, "cdse": 30,
    "pun": 30, "nap": 30, "gba": 365, "ministero_salute": 180, "dati_gov": 7, "gtfs": 30, "predefinito": 30,
}
_ASSENTE = object()
_ORIGINALI = {}               # valori che imposta_scadenze() ha sostituito (servizio -> valore precedente), per ripristinarli alla chiamata successiva
_LOCK = threading.Lock()
STATS = {"hit": 0, "miss": 0, "scaduti": 0, "quarantena": 0}


def configura(cache_dir=None, riscarica=None, scadenze=None):
    """Imposta cartella, RISCARICA e scadenze (giorni) per tutti i servizi."""
    global CACHE_DIR, RISCARICA
    if cache_dir is not None:
        CACHE_DIR = str(cache_dir)
    if riscarica is not None:
        RISCARICA = bool(riscarica)
    if scadenze:
        for k, v in dict(scadenze).items():
            SCADENZE_GIORNI[str(k)] = None if v is None else float(v)


def imposta_scadenze(scadenze=None):
    """Scadenze in vigore = quelle di prima della chiamata precedente piu quelle indicate (None o {} = nessuna modifica). A differenza di configura() toglie le scadenze
    impostate da una chiamata precedente di questa funzione: serve alla cella Avanzate 2, che si puo rieseguire dopo aver cambiato o svuotato SCADENZE_SERVIZI_GIORNI.
    Le scadenze che altri moduli aggiungono da soli (per esempio overture_release) non si toccano."""
    for k, v in _ORIGINALI.items():
        if v is _ASSENTE:
            SCADENZE_GIORNI.pop(k, None)
        else:
            SCADENZE_GIORNI[k] = v
    _ORIGINALI.clear()
    for k in dict(scadenze or {}):
        _ORIGINALI[str(k)] = SCADENZE_GIORNI.get(str(k), _ASSENTE)
    configura(scadenze=scadenze)
    return dict(SCADENZE_GIORNI)


def scadenza(servizio):
    return SCADENZE_GIORNI.get(servizio, SCADENZE_GIORNI["predefinito"])


def url_pulito(url):
    """URL senza query ne frammento (niente token nei registri)."""
    return str(url).split("?")[0].split("#")[0]


def chiave(*parti):
    return hashlib.sha1(json.dumps(parti, sort_keys=True, default=str).encode()).hexdigest()[:16]


def _cartella(servizio, cache_dir):
    d = cache_dir if cache_dir is not None else CACHE_DIR
    return None if d is None else Path(d) / "servizi" / servizio


def _registro(cartella):
    return cartella / "registro_servizi.json"


def _leggi_registro(cartella):
    try:
        return json.loads(_registro(cartella).read_text(encoding="utf-8"))
    except Exception:
        return {}


def _annota(cartella, nome, servizio, **extra):
    with _LOCK:
        reg = _leggi_registro(cartella)
        reg[nome] = dict(servizio=servizio, scaricato_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"), **extra)
        tmp = cartella / f".registro.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp"
        tmp.write_text(json.dumps(reg, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, _registro(cartella))


def fresco(percorso, servizio, riscarica=None, scadenza_giorni=None, ora=None):
    """True se il file esiste, non e vuoto, non e scaduto e non si forza il riscarico."""
    if RISCARICA if riscarica is None else riscarica:
        return False
    p = Path(percorso)
    try:
        st = p.stat()
    except OSError:
        return False
    if st.st_size <= 0:
        return False
    g = scadenza(servizio) if scadenza_giorni is None else scadenza_giorni
    if g is None:
        return True
    et = ((ora if ora is not None else time.time()) - st.st_mtime) / 86400
    if et > g:
        with _LOCK:
            STATS["scaduti"] += 1
        return False
    return True


def presente(servizio, nome, cache_dir=None, riscarica=None, scadenza_giorni=None):
    """True se `nome` (file della cache del servizio) e fresco, cioe una richiesta con quel nome non farebbe rete. Non legge il file e non tocca i contatori."""
    cart = _cartella(servizio, cache_dir)
    return cart is not None and fresco(cart / nome, servizio, riscarica, scadenza_giorni)


def _quarantena(cartella, percorso, motivo):
    q = cartella / "_quarantena"
    q.mkdir(parents=True, exist_ok=True)
    dest = q / f"{Path(percorso).name}.{uuid.uuid4().hex[:6]}"
    try:
        os.replace(percorso, dest)
    except OSError:
        return None
    with _LOCK:
        STATS["quarantena"] += 1
    return dest


def ottieni(servizio, id_richiesta, scarica, leggi, scrivi, estensione=".bin", cache_dir=None, riscarica=None, scadenza_giorni=None, url=None, stampa=True,
            ora=None):
    """Risultato di una richiesta a un servizio esterno con cache.
    scarica() -> oggetto (solo se serve la rete); scrivi(oggetto, percorso_tmp); leggi(percorso) -> oggetto.
    Se il file e fresco ed e leggibile: 'da cache', nessuna chiamata a scarica(). Se e illeggibile: quarantena e un solo nuovo scarico.
    Senza cartella (cache_dir e CACHE_DIR None): chiama sempre scarica()."""
    cart = _cartella(servizio, cache_dir)
    if cart is None:
        return scarica()
    cart.mkdir(parents=True, exist_ok=True)
    nome = f"{servizio}_{id_richiesta}{estensione}"
    p = cart / nome
    if fresco(p, servizio, riscarica, scadenza_giorni, ora):
        try:
            ogg = leggi(p)
            with _LOCK:
                STATS["hit"] += 1
            if stampa:
                print(f"[cache] {servizio}: da cache ({nome}), nessuna richiesta al servizio", flush=True)
            return ogg
        except Exception as e:
            _quarantena(cart, p, f"{type(e).__name__}")
    with _LOCK:
        STATS["miss"] += 1
    if stampa:
        print(f"[cache] {servizio}: da scaricare ({nome})", flush=True)
    ogg = scarica()
    tmp = cart / f".{nome}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp"
    try:
        scrivi(ogg, tmp)
        os.replace(tmp, p)
        _annota(cart, nome, servizio, byte=p.stat().st_size, url=url_pulito(url) if url else None)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
    return ogg


# ------------------------------------------------------------------ scorciatoie per i formati usati dal progetto
def ottieni_dataframe(servizio, id_richiesta, scarica, **kw):
    """DataFrame (anche con colonne lista, come Overture) in parquet."""
    import pandas as pd
    return ottieni(servizio, id_richiesta, scarica, leggi=pd.read_parquet, scrivi=lambda d, p: d.to_parquet(p), estensione=".parquet", **kw)


def ottieni_geodataframe(servizio, id_richiesta, scarica, **kw):
    import geopandas as gpd
    return ottieni(servizio, id_richiesta, scarica, leggi=gpd.read_parquet, scrivi=lambda d, p: d.to_parquet(p), estensione=".parquet", **kw)


def ottieni_json(servizio, id_richiesta, scarica, **kw):
    return ottieni(servizio, id_richiesta, scarica, leggi=lambda p: json.loads(Path(p).read_text(encoding="utf-8")),
                   scrivi=lambda d, p: Path(p).write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8"), estensione=".json", **kw)


def ottieni_file(servizio, nome_file, scarica_in, cache_dir=None, riscarica=None, scadenza_giorni=None, url=None, stampa=True, controlla=None):
    """File scaricato (ZIP, CSV, ...) nella cartella del servizio. scarica_in(percorso_tmp) lo scrive; controlla(percorso) puo sollevare se e corrotto.
    Ritorna il percorso del file in cache."""
    cart = _cartella(servizio, cache_dir)
    if cart is None:
        raise ValueError("ottieni_file richiede una cartella di cache (cache_dir o configura())")
    cart.mkdir(parents=True, exist_ok=True)
    p = cart / nome_file
    if fresco(p, servizio, riscarica, scadenza_giorni):
        try:
            if controlla:
                controlla(p)
            with _LOCK:
                STATS["hit"] += 1
            if stampa:
                print(f"[cache] {servizio}: da cache ({nome_file}), nessuna richiesta al servizio", flush=True)
            return p
        except Exception:
            _quarantena(cart, p, "controllo fallito")
    with _LOCK:
        STATS["miss"] += 1
    if stampa:
        print(f"[cache] {servizio}: da scaricare ({nome_file})", flush=True)
    tmp = cart / f".{nome_file}.{os.getpid()}.{uuid.uuid4().hex[:8]}.part"
    try:
        scarica_in(tmp)
        if controlla:
            controlla(tmp)
        os.replace(tmp, p)
        _annota(cart, nome_file, servizio, byte=p.stat().st_size, url=url_pulito(url) if url else None)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
    return p


def riepilogo(cache_dir=None):
    """{servizio: {file, mb, scadenza_giorni}} dai registri; per il rapporto."""
    base = Path(cache_dir if cache_dir is not None else CACHE_DIR or ".") / "servizi"
    out = {}
    if not base.exists():
        return out
    for d in sorted(p for p in base.iterdir() if p.is_dir()):
        reg = _leggi_registro(d)
        out[d.name] = dict(file=len(reg), mb=round(sum(v.get("byte", 0) for v in reg.values()) / 1e6, 2), scadenza_giorni=scadenza(d.name))
    return out


def reset_stats():
    with _LOCK:
        for k in STATS:
            STATS[k] = 0
