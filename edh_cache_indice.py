# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Indice della cache EDH per (esperimento, griglia, anno, variabili) con copertura spaziale (Blocco 2).

Problema: la cartella di cache attuale dipende da esperimento, modalita, ELENCO ORDINATO delle variabili e rettangolo (bbox arrotondato): cambiare BUFFER_KM,
PAD_CELLS o l'ordine delle variabili, o chiedere una calibrazione con area piu grande, rende la cache inutilizzabile e riscarica anni gia presenti.

Qui ogni file annuale .nc e descritto in un manifest (`indice_cache.json` nella cartella di cache) con: esperimento, griglia ('fine' = timeseries e maps, stessa
griglia ~0,044 gradi; 'standard' ~0,35; ERA5), anno, intervallo di tempo, variabili, copertura spaziale (celle latitudine/longitudine e passo), dimensione e data.
Le cache gia esistenti NON sono invalidate ne spostate: i file sono indicizzati leggendone i metadati (esperimento e griglia dedotti con regole dichiarate;
un file che non si riesce a classificare non e mai riusato).

Copertura: un file contiene TUTTE le celle della griglia globale il cui centro cade nell'intervallo scelto al momento del download; una richiesta e coperta se il suo
intervallo [min - passo, max + passo] sta dentro il rettangolo delle celle del file (piu un passo); il ritaglio e quindi esatto e riproduce `select_region`.
Variabili: l'anno e coperto variabile per variabile (anche da file diversi); si scaricano solo le variabili mancanti. Tempo: un file copre una richiesta se il suo
intervallo di date la contiene (un anno intero copre anche una richiesta parziale).
Validazione di coerenza (AC-07): un file illeggibile, troncato o incoerente e spostato in `_quarantena` (mai cancellato) e rigenerato da solo.
Nessuna rete: solo file locali. Provato con dati sintetici; non in Colab.
"""
import hashlib
import json
import math
import os
import shutil
import threading
import time
import uuid
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

SCHEMA = "edh_cache_indice/1"
NOME_INDICE = "indice_cache.json"
CARTELLE_ESCLUSE = ("_quarantena", "_viste")
PASSO_PREDEFINITO = {"fine": 0.044, "standard": 0.35, "era5": 0.25}
EPS = 1e-6
STATICHE = ("lsm", "orog")
MAX_PEZZI = 4              # oltre questi rettangoli di celle mancanti si scarica il rettangolo che li contiene
SOGLIA_INTERA = 0.9        # se i pezzi mancanti sono almeno questa quota dell'area richiesta si scarica l'intera area (come prima)


def classe_griglia(mode):
    """'timeseries' e 'maps' hanno la stessa griglia fine (~0,044 gradi): stessa classe. 'standard' e a parte."""
    return "standard" if mode == "standard" else "fine"


def _passo(coord, predefinito):
    v = np.sort(np.asarray(coord, dtype=float))
    return float(np.median(np.diff(v))) if v.size > 1 else float(predefinito)


def _scrivi_json(percorso, dati):
    percorso = Path(percorso)
    percorso.parent.mkdir(parents=True, exist_ok=True)
    tmp = percorso.with_name(f".{percorso.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp")
    tmp.write_text(json.dumps(dati, indent=1, sort_keys=True, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, percorso)


def nome_tmp(percorso):
    """Nome temporaneo UNICO (processo + uuid): due scrittori non si pestano mai i piedi e un file a meta non ha mai il nome definitivo."""
    percorso = Path(percorso)
    return percorso.with_name(f".{percorso.name}.{os.getpid()}.{uuid.uuid4().hex[:10]}.tmp")


def scrivi_netcdf_atomico(ds, percorso):
    tmp = nome_tmp(percorso)
    try:
        ds.to_netcdf(tmp)
        os.replace(tmp, percorso)
    finally:
        if Path(tmp).exists():
            Path(tmp).unlink()


def sha256_file(percorso, blocco=1 << 20):
    h = hashlib.sha256()
    with open(percorso, "rb") as f:
        for b in iter(lambda: f.read(blocco), b""):
            h.update(b)
    return h.hexdigest()


# ------------------------------------------------------------------ validazione di coerenza (AC-07)
def valida_file(percorso, anno=None):
    """(ok, motivo). Controlli: il file si apre; ha le coordinate latitude, longitude e time; il tempo e crescente, senza duplicati e senza date nulle; il primo
    istante e nell'anno atteso; le variabili hanno le dimensioni attese; si leggono primo e ultimo istante di ogni variabile (un NetCDF troncato fallisce qui).
    Non verifica i valori fisici."""
    p = Path(percorso)
    if not p.exists():
        return False, "file mancante"
    if p.stat().st_size == 0:
        return False, "file vuoto"
    try:
        with xr.open_dataset(p) as d:
            for c in ("latitude", "longitude", "time"):
                if c not in d.coords and c not in d.dims:
                    return False, f"coordinata '{c}' mancante"
            dv = [v for v in d.data_vars if "time" in d[v].dims]
            if not dv:
                return False, "nessuna variabile oraria"
            t = pd.DatetimeIndex(d["time"].values)
            if t.size == 0:
                return False, "tempo vuoto"
            if t.isna().any():
                return False, "date nulle nel tempo"
            if not t.is_monotonic_increasing or t.has_duplicates:
                return False, "tempo non crescente o con duplicati"
            if anno is not None and int(t[0].year) != int(anno):
                return False, f"primo istante {t[0]} fuori dall'anno {anno}"
            for v in dv:
                da = d[v]
                if da.sizes["time"] != t.size:
                    return False, f"variabile {v}: lunghezza del tempo diversa"
                da.isel(time=0).values
                da.isel(time=-1).values
    except Exception as e:      # file troncato, HDF5 rovinato, ecc.
        return False, f"illeggibile: {type(e).__name__}: {str(e)[:120]}"
    return True, "ok"


# ------------------------------------------------------------------ deduzione di esperimento e griglia per i file gia in cache
def _deduci(percorso, cache_dir, variabili, anno, passo_lat):
    """(esperimento, griglia, regola) per un file di una cache vecchia; (None, None, motivo) se non classificabile."""
    rel = Path(percorso).relative_to(cache_dir).parts
    vs = set(variabili)
    if "era5rad" in rel or "tp" in vs:
        return "ERA5", "era5", "cartella era5rad o variabile tp (ERA5)"
    if abs(passo_lat - 0.25) < 0.02 and "avg_tprate" not in vs and vs & {"t2m", "d2m", "u10", "v10"}:
        return "ERA5", "era5", "passo 0,25 gradi senza avg_tprate (ERA5)"
    if "std" in rel or passo_lat > 0.1:
        griglia = "standard"
    elif passo_lat <= 0.1:
        griglia = "fine"
    else:
        return None, None, "passo della griglia non riconosciuto"
    if anno is None:
        return None, None, "anno non riconosciuto"
    return ("historical" if int(anno) <= 2014 else "SSP3-7.0"), griglia, f"anno {anno} ({'storico' if int(anno) <= 2014 else 'scenario'}) e passo {passo_lat:.3f} gradi"


def _anno_da_nome(nome):
    s = Path(nome).stem.split("_")[0]
    return int(s) if s.isdigit() and len(s) == 4 else None


class IndiceCache:
    """Manifest della cache. Thread-safe (un solo lock); la scrittura del manifest e atomica (file temporaneo unico + replace)."""

    def __init__(self, cache_dir):
        self.cache_dir = Path(cache_dir)
        self.percorso = self.cache_dir / NOME_INDICE
        self._lock = threading.RLock()
        self.voci = {}
        self.info_dataset = {}        # "esperimento|griglia" -> {"statiche": [...]}
        self.eventi = []              # registro leggibile (quarantene, indicizzazioni)
        self._carica()

    # ------------------------------------------------------------ persistenza
    def _carica(self):
        if self.percorso.exists():
            try:
                d = json.loads(self.percorso.read_text(encoding="utf-8"))
                if d.get("schema") == SCHEMA:
                    self.voci, self.info_dataset = d.get("voci", {}), d.get("info_dataset", {})
                    return
            except (OSError, ValueError):
                pass
            self._metti_da_parte_manifest()

    def _metti_da_parte_manifest(self):
        q = self.cache_dir / "_quarantena"
        q.mkdir(parents=True, exist_ok=True)
        try:
            shutil.move(str(self.percorso), str(q / f"{NOME_INDICE}.{int(time.time())}.corrotto"))
        except OSError:
            pass

    def salva(self):
        with self._lock:
            _scrivi_json(self.percorso, {"schema": SCHEMA, "voci": self.voci, "info_dataset": self.info_dataset})

    # ------------------------------------------------------------ indicizzazione
    def _rel(self, p):
        return str(Path(p).resolve().relative_to(self.cache_dir.resolve()))

    def percorso_voce(self, rel):
        return self.cache_dir / rel

    def descrivi_file(self, percorso, esperimento=None, griglia=None, origine="nuovo", regola=None):
        """Voce del manifest per un file .nc (solo metadati; il file deve essere coerente). None se non classificabile."""
        p = Path(percorso)
        statico = p.name == "static.nc" or p.name.startswith("static")
        with xr.open_dataset(p) as d:
            lat = np.asarray(d["latitude"].values, dtype=float)
            lon = np.asarray(d["longitude"].values, dtype=float)
            variabili = sorted(v for v in d.data_vars)
            if statico:
                t0 = t1 = None
                anno = None
            else:
                t = pd.DatetimeIndex(d["time"].values)
                t0, t1 = str(t[0]), str(t[-1])
                anno = int(t[0].year)
        orig_vars = [v for v in variabili if v not in STATICHE]
        pl = _passo(lat, PASSO_PREDEFINITO["fine"])
        if esperimento is None and statico:        # statiche di una cartella vecchia: stessa classe dei file annuali accanto
            fratelli = [v for v in self.voci.values() if v["tipo"] == "anno" and str(Path(v["file"]).parent) == str(Path(self._rel(p)).parent)]
            if fratelli:
                esperimento, griglia, regola = fratelli[0]["esperimento"], fratelli[0]["griglia"], "stessa cartella dei file annuali"
        if esperimento is None and not statico:
            esperimento, griglia, regola = _deduci(p, self.cache_dir, variabili, anno, pl)
        voce = dict(file=self._rel(p), tipo="statico" if statico else "anno", esperimento=esperimento, griglia=griglia, anno=anno, inizio=t0, fine=t1,
                    variabili=variabili if statico else orig_vars, statiche=[v for v in variabili if v in STATICHE] if not statico else [],
                    lat_min=float(lat.min()), lat_max=float(lat.max()), lon_min=float(lon.min()), lon_max=float(lon.max()),
                    n_lat=int(lat.size), n_lon=int(lon.size), passo_lat=pl, passo_lon=_passo(lon, pl),
                    byte=int(p.stat().st_size), mtime=float(p.stat().st_mtime), origine=origine, regola=regola)
        return voce

    def registra(self, percorso, esperimento=None, griglia=None, origine="nuovo", regola=None, hash_contenuto=False):
        v = self.descrivi_file(percorso, esperimento, griglia, origine, regola)
        if hash_contenuto:
            v["sha256"] = sha256_file(percorso)
        with self._lock:
            self.voci[v["file"]] = v
        return v

    def sincronizza(self, rapido=True):
        """Allinea il manifest ai file su disco: indicizza i file nuovi (anche di cache vecchie), toglie le voci dei file spariti, mette in quarantena i file
        incoerenti. Ritorna dict con i conteggi. `rapido`: un file gia indicizzato con stessa dimensione e data non e riletto."""
        n = dict(indicizzati=0, gia_noti=0, rimossi=0, quarantena=0, non_classificati=0)
        if not self.cache_dir.exists():
            return n
        presenti = set()
        for p in sorted(self.cache_dir.rglob("*.nc"), key=lambda q: (q.name.startswith("static"), str(q))):
            rel = Path(self._rel(p))
            if rel.parts[0] in CARTELLE_ESCLUSE or p.name.startswith("."):
                continue
            r = str(rel)
            presenti.add(r)
            v = self.voci.get(r)
            if v and rapido and v.get("byte") == p.stat().st_size and abs(v.get("mtime", 0) - p.stat().st_mtime) < 1e-3:
                n["gia_noti"] += 1
                continue
            anno = None if p.name.startswith("static") else _anno_da_nome(p.name)
            ok, motivo = valida_file(p, anno) if not p.name.startswith("static") else (True, "ok")
            if not ok:
                self.metti_in_quarantena(p, motivo)
                n["quarantena"] += 1
                continue
            try:
                v = self.registra(p, origine="legacy")
            except Exception as e:
                self.metti_in_quarantena(p, f"metadati illeggibili: {type(e).__name__}")
                n["quarantena"] += 1
                continue
            n["indicizzati"] += 1
            if v["esperimento"] is None:
                n["non_classificati"] += 1
        with self._lock:
            for r in [r for r in self.voci if r not in presenti]:
                del self.voci[r]
                n["rimossi"] += 1
        if n["indicizzati"] or n["rimossi"] or n["quarantena"]:
            self.salva()
        return n

    # ------------------------------------------------------------ quarantena
    def metti_in_quarantena(self, percorso, motivo):
        """Sposta il file in _quarantena (non lo cancella) con il motivo nel nome; toglie la voce. Ritorna il nuovo percorso."""
        CONTATORI["quarantena"] += 1
        p = Path(percorso)
        q = self.cache_dir / "_quarantena"
        q.mkdir(parents=True, exist_ok=True)
        dest = q / f"{p.name}.{int(time.time())}.{uuid.uuid4().hex[:6]}.corrotto"
        try:
            shutil.move(str(p), str(dest))
        except OSError:
            dest = None
        with self._lock:
            try:
                self.voci.pop(self._rel(p), None)
            except ValueError:
                pass
            self.eventi.append(dict(file=str(p), motivo=motivo, quarantena=str(dest) if dest else None))
        self.salva()
        return dest

    # ------------------------------------------------------------ ricerca
    @staticmethod
    def intervallo_richiesto(bbox, passo_lat, passo_lon):
        minx, miny, maxx, maxy = (float(x) for x in bbox)
        return (miny - passo_lat, maxy + passo_lat, minx - passo_lon, maxx + passo_lon)

    @staticmethod
    def copre_area(v, intervallo):
        """Il file contiene tutte le celle globali dell'intervallo richiesto (vedi la nota di modulo)."""
        la0, la1, lo0, lo1 = intervallo
        return (la0 > v["lat_min"] - v["passo_lat"] + EPS and la1 < v["lat_max"] + v["passo_lat"] - EPS
                and lo0 > v["lon_min"] - v["passo_lon"] + EPS and lo1 < v["lon_max"] + v["passo_lon"] - EPS)

    def candidati(self, esperimento, griglia, ys, ye, intervallo=None, bbox=None):
        """Voci di tipo 'anno' dello stesso esperimento e griglia il cui tempo contiene [ys, ye] e la cui area copre la richiesta.
        Il passo per l'intervallo e quello del file (ogni file ha il proprio, uguale per la stessa griglia)."""
        out = []
        for v in self.voci.values():
            if v["tipo"] != "anno" or v["esperimento"] != esperimento or v["griglia"] != griglia:
                continue
            if not (v["inizio"][:10] <= ys[:10] and v["fine"][:10] >= ye[:10]):
                continue
            iv = intervallo if intervallo is not None else self.intervallo_richiesto(bbox, v["passo_lat"], v["passo_lon"])
            if self.copre_area(v, iv):
                out.append(v)
        return sorted(out, key=lambda v: ((v["lat_max"] - v["lat_min"]) * (v["lon_max"] - v["lon_min"]), v["file"]))

    def piano_anno(self, esperimento, griglia, ys, ye, variabili, bbox):
        """Per un anno: ({variabile: voce}, [variabili mancanti]). Preferisce, tra i file che contengono la variabile, quello che ne copre di piu
        (poi il piu piccolo), cosi pochi file e il meno ritaglio possibile."""
        cand = self.candidati(esperimento, griglia, ys, ye, bbox=bbox)
        rimaste, scelte = list(variabili), {}
        while rimaste:
            punt = [(sum(1 for x in rimaste if x in v["variabili"]), -i, v) for i, v in enumerate(cand)]
            punt = [p for p in punt if p[0] > 0]
            if not punt:
                break
            _, _, best = max(punt, key=lambda t: (t[0], t[1]))
            for x in list(rimaste):
                if x in best["variabili"]:
                    scelte[x] = best
                    rimaste.remove(x)
        return scelte, rimaste


    # ------------------------------------------------------------ copertura per unione di file
    @staticmethod
    def _indici_intervallo(rif, iv):
        """((k0, k1), (m0, m1)): indici interi (rispetto al reticolo del file di riferimento) delle celle globali il cui centro cade nell'intervallo richiesto;
        stessa tolleranza EPS di copre_area. None se nessuna cella."""
        la0, la1, lo0, lo1 = iv
        pl, po = rif["passo_lat"], rif["passo_lon"]
        k0, k1 = math.ceil((la0 - EPS - rif["lat_min"]) / pl - 1e-9), math.floor((la1 + EPS - rif["lat_min"]) / pl + 1e-9)
        m0, m1 = math.ceil((lo0 - EPS - rif["lon_min"]) / po - 1e-9), math.floor((lo1 + EPS - rif["lon_min"]) / po + 1e-9)
        return ((k0, k1), (m0, m1)) if k1 >= k0 and m1 >= m0 else None

    @staticmethod
    def _rett_indici(rif, v):
        """(k0, k1, m0, m1): rettangolo di un file nel reticolo del file di riferimento."""
        return (int(round((v["lat_min"] - rif["lat_min"]) / rif["passo_lat"])), int(round((v["lat_max"] - rif["lat_min"]) / rif["passo_lat"])),
                int(round((v["lon_min"] - rif["lon_min"]) / rif["passo_lon"])), int(round((v["lon_max"] - rif["lon_min"]) / rif["passo_lon"])))

    @staticmethod
    def _sottrai(r, f):
        """Rettangoli (k0, k1, m0, m1) di r non coperti da f (estremi inclusi)."""
        a0, a1, b0, b1 = r
        f0, f1, g0, g1 = f
        if f1 < a0 or f0 > a1 or g1 < b0 or g0 > b1:
            return [r]
        out = []
        if f0 > a0:
            out.append((a0, f0 - 1, b0, b1))
        if f1 < a1:
            out.append((f1 + 1, a1, b0, b1))
        r0, r1 = max(a0, f0), min(a1, f1)
        if g0 > b0:
            out.append((r0, r1, b0, g0 - 1))
        if g1 < b1:
            out.append((r0, r1, g1 + 1, b1))
        return out

    @staticmethod
    def intervallo_reale(rif, rett):
        """Intervallo (lat_a, lat_b, lon_a, lon_b) per `sel(slice)` che prende esattamente le celle del rettangolo di indici (mezzo passo di tolleranza per lato)."""
        k0, k1, m0, m1 = rett
        return (rif["lat_min"] + (k0 - 0.5) * rif["passo_lat"], rif["lat_min"] + (k1 + 0.5) * rif["passo_lat"],
                rif["lon_min"] + (m0 - 0.5) * rif["passo_lon"], rif["lon_min"] + (m1 + 0.5) * rif["passo_lon"])

    def mancanti_area(self, voci, iv, rif=None):
        """Celle dell'intervallo richiesto non contenute in nessun file di `voci` (unione dei rettangoli, stesso reticolo).
        Ritorna dict(rif, richieste, mancanti, rettangoli=[(k0, k1, m0, m1)], intervalli=[(lat_a, lat_b, lon_a, lon_b)], sovrapposte (celle richieste gia presenti)).
        Con `voci` vuoto non c'e reticolo: dict(rif=None, richieste=None, ...)."""
        voci = list(voci)
        rif = rif or (voci[0] if voci else None)
        if rif is None:
            return dict(rif=None, richieste=None, mancanti=None, rettangoli=[], intervalli=[], sovrapposte=0)
        ind = self._indici_intervallo(rif, iv)
        if ind is None:
            return dict(rif=rif, richieste=0, mancanti=0, rettangoli=[], intervalli=[], sovrapposte=0)
        (k0, k1), (m0, m1) = ind
        resto = [(k0, k1, m0, m1)]
        for v in voci:
            f = self._rett_indici(rif, v)
            resto = [q for r in resto for q in self._sottrai(r, f)]
            if not resto:
                break
        ric = (k1 - k0 + 1) * (m1 - m0 + 1)
        man = sum((r[1] - r[0] + 1) * (r[3] - r[2] + 1) for r in resto)
        return dict(rif=rif, richieste=ric, mancanti=man, rettangoli=resto, intervalli=[self.intervallo_reale(rif, r) for r in resto], sovrapposte=ric - man)

    def candidati_tempo(self, esperimento, griglia, ys, ye):
        """Voci 'anno' dello stesso esperimento e griglia il cui tempo contiene [ys, ye], qualunque sia l'area."""
        return [v for v in self.voci.values() if v["tipo"] == "anno" and v["esperimento"] == esperimento and v["griglia"] == griglia
                and v["inizio"][:10] <= ys[:10] and v["fine"][:10] >= ye[:10]]

    def copertura_anno(self, esperimento, griglia, ys, ye, variabili, bbox, max_pezzi=MAX_PEZZI, soglia_intera=SOGLIA_INTERA):
        """Piano completo di un anno con copertura per unione di file. Ritorna dict:
        scelte {variabile: voce} (primo file della copertura: stessa scelta di piano_anno dove un solo file basta), copertura {variabile: [voci]},
        mancanti [variabili da scaricare] (intere o in parte), parziali {variabile: [intervalli reali da scaricare]} (le variabili senza nessuna celle in cache
        non compaiono: si scarica l'intera area come prima), celle {variabile: (richieste, mancanti)}, unione [variabili coperte solo dall'unione di piu file].
        Se i pezzi mancanti sono piu di `max_pezzi` si scarica il rettangolo che li contiene; se questo e almeno `soglia_intera` dell'area richiesta si scarica tutto."""
        scelte, rimaste = self.piano_anno(esperimento, griglia, ys, ye, variabili, bbox)
        cop = {x: [v] for x, v in scelte.items()}
        parziali, celle, unione, mancanti = {}, {}, [], []
        cand = self.candidati_tempo(esperimento, griglia, ys, ye)
        for x in rimaste:
            cv = [v for v in cand if x in v["variabili"]]
            if not cv:
                mancanti.append(x)
                continue
            iv = self.intervallo_richiesto(bbox, cv[0]["passo_lat"], cv[0]["passo_lon"])
            m = self.mancanti_area(cv, iv)
            celle[x] = (m["richieste"], m["mancanti"])
            if not m["richieste"] or m["sovrapposte"] <= 0:
                mancanti.append(x)               # nessuna cella gia presente: scarico intero come prima
                continue
            if not m["rettangoli"]:
                # coperta dall'unione: si tengono solo i file che aggiungono celle (i piu grandi per primi)
                ordine = sorted(cv, key=lambda v: (-(v["n_lat"] * v["n_lon"]), v["file"]))
                scelti, resto = [], m["richieste"]
                for v in ordine:
                    nuovo = self.mancanti_area(scelti + [v], iv, rif=cv[0])["mancanti"]
                    if nuovo < resto:
                        scelti.append(v)
                        resto = nuovo
                    if resto == 0:
                        break
                cop[x] = scelti
                scelte[x] = scelti[0]
                unione.append(x)
                continue
            rett = m["rettangoli"]
            if len(rett) > max_pezzi:
                rett = [(min(r[0] for r in rett), max(r[1] for r in rett), min(r[2] for r in rett), max(r[3] for r in rett))]
            bb = rett[0] if len(rett) == 1 else None
            if bb is not None and m["richieste"] and (bb[1] - bb[0] + 1) * (bb[3] - bb[2] + 1) >= soglia_intera * m["richieste"]:
                mancanti.append(x)               # il rettangolo mancante e quasi tutta l'area: tanto vale l'intera area
                continue
            parziali[x] = [self.intervallo_reale(m["rif"], r) for r in rett]
            mancanti.append(x)
        return dict(scelte=scelte, copertura=cop, mancanti=mancanti, parziali=parziali, celle=celle, unione=unione)

    def diagnosi_anno(self, esperimento, griglia, ys, ye, variabili, bbox, copertura=None):
        """Elenco di frasi che spiegano perche un anno (o parte) non e in cache: esperimento o griglia senza file, periodo, variabili mancanti, area non coperta
        (richiesta e file, in gradi e in celle) con l'esito (solo le celle mancanti). Lista vuota se tutto e coperto."""
        cp = copertura or self.copertura_anno(esperimento, griglia, ys, ye, variabili, bbox)
        if not cp["mancanti"]:
            return []
        stessi = [v for v in self.voci.values() if v["tipo"] == "anno" and v["esperimento"] == esperimento and v["griglia"] == griglia]
        if not stessi:
            presenti = sorted({f"{v['esperimento']}/{v['griglia']}" for v in self.voci.values() if v["tipo"] == "anno" and v["esperimento"]})
            nc = sum(1 for v in self.voci.values() if v["tipo"] == "anno" and v["esperimento"] is None)
            return [f"nessun file per l'esperimento {esperimento} con griglia {griglia} (in cache: {', '.join(presenti) or 'nulla'}"
                    + (f"; {nc} file non classificabili, mai riusati" if nc else "") + ")"]
        cand = self.candidati_tempo(esperimento, griglia, ys, ye)
        if not cand:
            anni = sorted({v["anno"] for v in stessi if v["anno"] is not None})
            return [f"nessun file per il periodo {ys[:10]} - {ye[:10]} ({esperimento}/{griglia}: in cache gli anni {anni[0]}-{anni[-1]}, {len(anni)} anni)" if anni else
                    f"nessun file per il periodo {ys[:10]} - {ye[:10]}"]
        out = []
        senza_nulla = [x for x in cp["mancanti"] if x not in cp["parziali"] and x not in cp["celle"]]
        if senza_nulla:
            hanno = sorted({x for v in cand for x in v["variabili"]})
            out.append(f"variabili mancanti: {', '.join(senza_nulla)} (i file dell'anno hanno: {', '.join(hanno)})")
        w, s, e, n = (float(x) for x in bbox)
        for x in cp["mancanti"]:
            if x not in cp["celle"]:
                continue
            ric, man = cp["celle"][x]
            fil = sorted((v for v in cand if x in v["variabili"]), key=lambda v: -(v["n_lat"] * v["n_lon"]))
            d = "; ".join(f"file lat {v['lat_min']:.3f}-{v['lat_max']:.3f}, lon {v['lon_min']:.3f}-{v['lon_max']:.3f}" for v in fil[:3])
            if man == ric or not ric:
                out.append(f"area non coperta per {x}: richiesta lat {s:.3f}-{n:.3f}, lon {w:.3f}-{e:.3f}; {d}; nessuna cella in comune: si scarica l'intera area")
            else:
                out.append(f"area non coperta per {x}: richiesta lat {s:.3f}-{n:.3f}, lon {w:.3f}-{e:.3f}; {d}; mancano {man} celle su {ric}: si scaricano solo quelle")
        return out

    def statico(self, esperimento, griglia, bbox):
        """Voce del file delle variabili statiche (lsm, orog) che copre l'area, o None."""
        for v in sorted(self.voci.values(), key=lambda v: ((v["lat_max"] - v["lat_min"]) * (v["lon_max"] - v["lon_min"]), v["file"])):
            if v["tipo"] == "statico" and v["esperimento"] == esperimento and v["griglia"] == griglia and \
                    self.copre_area(v, self.intervallo_richiesto(bbox, v["passo_lat"], v["passo_lon"])):
                return v
        return None

    def statiche_note(self, esperimento, griglia):
        return self.info_dataset.get(f"{esperimento}|{griglia}", {}).get("statiche")

    def imposta_statiche(self, esperimento, griglia, nomi):
        with self._lock:
            self.info_dataset[f"{esperimento}|{griglia}"] = {"statiche": list(nomi)}
        self.salva()

    def riepilogo(self):
        """Conteggi per (esperimento, griglia): file, anni, variabili, byte. Per il rapporto della cache."""
        out = {}
        for v in self.voci.values():
            k = f"{v['esperimento']}|{v['griglia']}"
            o = out.setdefault(k, dict(file=0, anni=set(), variabili=set(), byte=0))
            o["file"] += 1
            o["byte"] += v["byte"]
            if v["anno"] is not None:
                o["anni"].add(v["anno"])
            o["variabili"].update(v["variabili"])
        return {k: dict(file=o["file"], anni=sorted(o["anni"]), variabili=sorted(o["variabili"]), mb=round(o["byte"] / 1e6, 2)) for k, o in out.items()}


_INDICI = {}
CONTATORI = {"quarantena": 0}


def indice(cache_dir, sincronizza=True):
    """Indice (uno per cartella, condiviso nella sessione). La sincronizzazione con il disco e rapida (dimensione e data dei file)."""
    k = str(Path(cache_dir).resolve())
    if k not in _INDICI:
        _INDICI[k] = IndiceCache(cache_dir)
    ix = _INDICI[k]
    if sincronizza:
        ix.sincronizza()
    return ix


def dimentica():
    """Svuota gli indici in memoria (per i test)."""
    _INDICI.clear()
