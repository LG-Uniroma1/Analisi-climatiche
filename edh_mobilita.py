# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Accessibilita e mobilita per zona: rete stradale, trasporto pubblico, taxi, sosta, ricarica elettrica (OpenStreetMap, PUN, GTFS facoltativo).

Che cosa fa: estrae da OpenStreetMap (Overpass) per tessere di 0,05 gradi, cache indipendente per tessera e quindi riusabile quando cambiano area o finestra
(area ridotta = nessuna richiesta, area allargata = solo le tessere nuove, `edh_cache_servizi`, RISCARICA=False); calcola per ogni zona indicatori di OFFERTA
(km di strada, fermate, stalli, colonnine); produce le categorie di punti per la mappa 7c e la sezione del report. Il sotto-indice di rischio (attivo per default nel notebook, pesi 0,10 in E e in V) e in edh_rischio_sottoindici.

Regole di progetto (docs/MOBILITA_FONTI.md):
- Dato mancante != zero. Se una fonte non e stata interrogata o la richiesta e fallita, gli indicatori sono NaN; 0 solo dopo una richiesta riuscita, e anche allora
  OSM e incompleta (un conteggio e un minimo noto). Per i posti, un parcheggio senza `capacity` non vale zero stalli: lo si conta a parte e i posti sono un minimo.
- Offerta separata dalla domanda: nessuna occupazione, nessun posto libero, nessun flusso e nessuna stima di utilizzo; lo stato istantaneo del PUN (attivo o no) non e
  una domanda ed e usato solo per contare i punti fuori servizio.
- Nessun dato personale: solo attrezzature e infrastrutture. Il PUN contiene l'operatore (CPO), non utenti; non e copiato nei risultati.
- Servizi esterni: cache e scadenza di `edh_cache_servizi`, User-Agent dichiarato, pause tra richieste, rispetto dei limiti (Overpass: poche richieste alla volta;
  Cruscotto Italia: al massimo 2 richieste al secondo per file).
Limiti: la rete e stata provata solo con funzioni di scarico simulate (nessuna chiamata reale a Overpass, Cruscotto Italia o NAP in sandbox).
"""
import math
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

import edh_margini as MG

VERSIONE_QUERY = "1"
TESSERA_GRADI = 0.05
MAX_TESSERE = 60                       # ~1.200 km2 al massimo: oltre, errore chiaro (uso equo di Overpass)
USER_AGENT_PREDEFINITO = "AnalisiClimaticheEDH/1.0 (ricerca; contatto nel notebook)"
OVERPASS_URLS = ("https://overpass-api.de/api/interpreter",)
CRUSCOTTO_URL = "https://cruscotto-italia.dati.gov.it/data/pun/{istat}.json"
FONTE_OSM = "OpenStreetMap contributors (ODbL), via Overpass API"
FONTE_PUN = "PUN - Piattaforma Unica Nazionale (GSE/RSE, MASE), CC BY 4.0, via Cruscotto Italia (AgID)"
TETTO_PUNTI_MAPPA = 5000               # per categoria nella mappa 7c (dichiarato nel report)

MODI = {"bus": "autobus", "tram": "tram e metro leggera", "metro": "metropolitana", "ferrovia": "ferrovia"}
GRUPPI_STRADE = {
    "principali": ("motorway", "motorway_link", "trunk", "trunk_link", "primary", "primary_link", "secondary", "secondary_link", "tertiary", "tertiary_link"),
    "locali": ("unclassified", "residential", "living_street", "service"),
    "ciclopedonali": ("cycleway", "pedestrian"),
}
CLASSI_STRADE = tuple(c for g in GRUPPI_STRADE.values() for c in g)
DEDUPE_M = {"bus": 30.0, "tram": 30.0, "metro": 100.0, "ferrovia": 100.0}
CATEGORIE = {   # id: (nome, colore)
    "tpl_bus": ("Fermate autobus", "#1f77b4"), "tpl_tram": ("Fermate tram e metro leggera", "#2ca02c"),
    "tpl_metro": ("Metropolitana", "#d62728"), "tpl_ferrovia": ("Stazioni e fermate ferroviarie", "#8c564b"),
    "taxi": ("Posteggi taxi", "#e6b800"), "parcheggio": ("Parcheggi (OSM)", "#7f7f7f"), "stallo": ("Stalli singoli (OSM)", "#bcbd22"),
    "ricarica_osm": ("Colonnine di ricarica (OSM)", "#17becf"), "stallo_ricarica": ("Stalli dedicati alla ricarica (OSM)", "#9edae5"),
    "ricarica_pun": ("Punti di ricarica (PUN)", "#00a86b"),
}
AVVISO_OSM = "OpenStreetMap e incompleta: i conteggi sono minimi noti, non totali; un conteggio 0 dopo una richiesta riuscita non prova l'assenza."


# ---------------------------------------------------------------- numeri e tag
def _num(x):
    """Numero da un tag OSM: '12' -> 12.0; '12;8', 'yes', '' o None -> NaN (mai 0 per dato mancante)."""
    if x is None:
        return float("nan")
    s = str(x).strip().replace(",", ".")
    if not re.fullmatch(r"\d+(\.\d+)?", s):
        return float("nan")
    return float(s)


def _somma_socket(t):
    """Somma dei socket:* numerici (tag OSM socket:type2=2); NaN se nessuno e numerico."""
    v = [_num(val) for k, val in t.items() if str(k).startswith("socket:") and k.count(":") == 1]
    v = [x for x in v if not math.isnan(x)]
    return float(sum(v)) if v else float("nan")


def modo_fermata(t):
    """Modo di una fermata dai tag OSM: bus, tram, metro, ferrovia oppure None (non e una fermata del trasporto pubblico)."""
    hw, rw, pt = t.get("highway"), t.get("railway"), t.get("public_transport")
    if hw == "bus_stop":
        return "bus"
    if rw == "tram_stop":
        return "tram"
    if rw == "subway_entrance":
        return "metro"
    if rw in ("station", "halt"):
        st = t.get("station")
        if st == "subway" or t.get("subway") == "yes":
            return "metro"
        if st == "light_rail" or t.get("light_rail") == "yes":
            return "tram"
        return "ferrovia"
    if pt in ("platform", "station", "stop_position"):
        for tag, modo in (("tram", "tram"), ("light_rail", "tram"), ("subway", "metro"), ("train", "ferrovia"), ("bus", "bus"), ("trolleybus", "bus")):
            if t.get(tag) == "yes":
                return modo
    return None


def classifica_elemento(t):
    """Categoria di punto (chiave di CATEGORIE) dai tag OSM, oppure None. Un elemento ha una sola categoria."""
    am = t.get("amenity")
    if am == "charging_station":
        if t.get("motorcar") == "no" or t.get("car") == "no":
            return None
        return "ricarica_osm"
    if t.get("parking_space") == "charging" or (am == "parking_space" and t.get("parking_space") == "charging"):
        return "stallo_ricarica"
    if am == "taxi":
        return "taxi"
    if am == "parking":
        return "parcheggio"
    if am == "parking_space":
        return "stallo"
    m = modo_fermata(t)
    return None if m is None else "tpl_" + m


# ---------------------------------------------------------------- query e analisi di Overpass
def tessere(bbox, passo=TESSERA_GRADI):
    """Tessere della griglia fissa di `passo` gradi che coprono bbox (sud, ovest, nord, est): [(i, j)] con i, j interi. La griglia e fissa:
    la stessa tessera ha la stessa cache qualunque sia l'area richiesta."""
    s, w, n, e = bbox
    i0, i1 = int(math.floor(s / passo + 1e-9)), int(math.floor(n / passo - 1e-9))
    j0, j1 = int(math.floor(w / passo + 1e-9)), int(math.floor(e / passo - 1e-9))
    return [(i, j) for i in range(i0, max(i0, i1) + 1) for j in range(j0, max(j0, j1) + 1)]


def bbox_tessera(ij, passo=TESSERA_GRADI):
    i, j = ij
    return (round(i * passo, 6), round(j * passo, 6), round((i + 1) * passo, 6), round((j + 1) * passo, 6))


def query_punti(bbox, timeout=90):
    s, w, n, e = bbox
    b = f"({s},{w},{n},{e})"
    return (f"[out:json][timeout:{int(timeout)}];(" +
            f'nwr["highway"="bus_stop"]{b};nwr["railway"~"^(tram_stop|station|halt|subway_entrance)$"]{b};'
            f'nwr["public_transport"~"^(platform|station|stop_position)$"]["disused"!="yes"]{b};'
            f'nwr["amenity"="taxi"]{b};nwr["amenity"="parking"]{b};nwr["amenity"="parking_space"]{b};'
            f'nwr["amenity"="charging_station"]{b};nwr["parking_space"="charging"]{b};);out center tags;')


def query_strade(bbox, timeout=90):
    s, w, n, e = bbox
    cl = "|".join(CLASSI_STRADE)
    return f'[out:json][timeout:{int(timeout)}];way["highway"~"^({cl})$"]({s},{w},{n},{e});out tags geom;'


def _post(query, urls, session, timeout, retries, pausa, user_agent):
    import requests
    s = session or requests
    ultimo = None
    for tentativo in range(retries):
        for url in urls:
            try:
                r = s.post(url, data={"data": query}, headers={"User-Agent": user_agent}, timeout=timeout + 30)
            except Exception as ex:
                ultimo = f"{type(ex).__name__}"
                continue
            if r.status_code == 200:
                try:
                    return r.json()
                except ValueError:
                    ultimo = "risposta non JSON"
                    continue
            ultimo = f"HTTP {r.status_code}"
            if r.status_code not in (429, 502, 503, 504):
                raise RuntimeError(f"Overpass ha risposto {r.status_code}")
        time.sleep(pausa * (tentativo + 1))
    raise RuntimeError(f"Overpass non raggiungibile dopo {retries} tentativi: {ultimo}")


def scarica_osm(zones, margin_km=None, cache_dir=None, riscarica=None, session=None, urls=OVERPASS_URLS, user_agent=USER_AGENT_PREDEFINITO,
                timeout=90, retries=3, pausa=2.0, post=None, max_tessere=MAX_TESSERE, con_strade=True, stampa=True):
    """Dati OSM di mobilita per le zone, per tessere con cache. Ritorna (elementi_punti, elementi_strade, info).
    elementi_*: elenchi di elementi Overpass senza duplicati (id e tipo). info: tessere, da_cache, scaricate, errori, osm_base, scaricato_utc.
    Una tessera fallita NON e zero: finisce in info['errori'] e info['complete'] e False (gli indicatori restano NaN se manca tutto).
    post(query) -> dict e un ingresso per i test (nessuna rete)."""
    import edh_cache_servizi as CS
    w, s, e, n = MG.bbox_wsen(zones, margin_km)   # margin_km None: MARGINE_RICERCA_KM
    ts = tessere((s, w, n, e))
    if len(ts) > max_tessere:
        raise ValueError(f"Area troppo estesa per Overpass: {len(ts)} tessere da {TESSERA_GRADI} gradi (massimo {max_tessere}). Riduci l'area o usa un file proprio.")
    info = {"tessere": len(ts), "da_cache": 0, "scaricate": 0, "errori": [], "osm_base": None, "scaricato_utc": None, "complete": True}
    punti, strade = {}, {}
    chiamate = {"n": 0}

    def una(tipo, ij, quer):
        b = bbox_tessera(ij)
        stato = {"scaricata": False}

        def scarica():
            stato["scaricata"] = True
            if chiamate["n"]:
                time.sleep(pausa)
            chiamate["n"] += 1
            q = quer(b, timeout)
            d = post(q) if post is not None else _post(q, urls, session, timeout, retries, pausa, user_agent)
            return {"elements": d.get("elements", []), "osm_base": (d.get("osm3s") or {}).get("timestamp_osm_base"),
                    "scaricato_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        d = CS.ottieni_json("overpass", f"mob_{tipo}_{ij[0]}_{ij[1]}_v{VERSIONE_QUERY}", scarica, cache_dir=cache_dir, riscarica=riscarica, stampa=False)
        info["scaricate" if stato["scaricata"] else "da_cache"] += 1
        info["osm_base"] = max([x for x in (info["osm_base"], d.get("osm_base")) if x], default=None)
        info["scaricato_utc"] = max([x for x in (info["scaricato_utc"], d.get("scaricato_utc")) if x], default=None)
        return d["elements"]

    for ij in ts:
        for tipo, quer, dest in (("punti", query_punti, punti),) + ((("strade", query_strade, strade),) if con_strade else ()):
            try:
                for el in una(tipo, ij, quer):
                    dest[(el.get("type"), el.get("id"))] = el
            except Exception as ex:
                info["complete"] = False
                info["errori"].append(f"{tipo} tessera {ij}: {type(ex).__name__}: {ex}")
    if stampa:
        print(f"Mobilita OSM: {info['tessere']} tessere, da cache: {info['da_cache']}, da scaricare/scaricate: {info['scaricate']}, errori: {len(info['errori'])}")
    return list(punti.values()), (list(strade.values()) if con_strade else None), info


def _centro(el):
    if el.get("type") == "node":
        return el.get("lat"), el.get("lon")
    c = el.get("center") or {}
    return c.get("lat"), c.get("lon")


def avviso_errori(fonte, errori, totale, unita):
    """Frase leggibile per il report al posto dell'elenco grezzo delle eccezioni («RuntimeError: Overpass non raggiungibile ... HTTP 502»); il dettaglio resta in info['errori']
    (log e manifest)."""
    import re
    codici = sorted({m for e in errori for m in re.findall(r"HTTP (\d{3})", str(e))})
    motivo = (f" (servizio non raggiungibile, risposta HTTP {', '.join(codici)})" if codici else " (servizio non raggiungibile o richiesta non riuscita)")
    return f"{fonte}: {len(errori)} {unita} su {totale} non scaricati{motivo}; i conteggi nulli restano mancanti e non valgono zero."


def parse_punti(elementi):
    """GeoDataFrame (4326) dei punti di mobilita OSM: categoria, osm_id, nome, capacity (NaN se non nota), cap_ricarica (NaN se non nota),
    tipo (parking=*), accesso, fonte. Gli elementi senza coordinate o senza categoria sono scartati."""
    import geopandas as gpd
    from shapely.geometry import Point
    righe = []
    for el in elementi or []:
        t = el.get("tags") or {}
        cat = classifica_elemento(t)
        lat, lon = _centro(el)
        if cat is None or lat is None or lon is None:
            continue
        cap = _num(t.get("capacity"))
        if cat == "ricarica_osm" and math.isnan(cap):
            cap = _somma_socket(t)
        if cat == "stallo_ricarica" and math.isnan(cap):
            cap = 1.0
        if cat == "stallo":
            cap = 1.0 if math.isnan(cap) else cap
        righe.append(dict(categoria=cat, osm_id=f"{el.get('type', 'x')[0]}{el.get('id')}", nome=t.get("name") or t.get("operator") or t.get("brand"),
                          capacity=cap, cap_ricarica=_num(t.get("capacity:charging")), tipo=t.get("parking") or t.get("amenity") or "", accesso=t.get("access"),
                          modo=(cat[4:] if cat.startswith("tpl_") else None), fonte="OpenStreetMap", geometry=Point(lon, lat)))
    cols = ["categoria", "osm_id", "nome", "capacity", "cap_ricarica", "tipo", "accesso", "modo", "fonte"]
    if not righe:
        return gpd.GeoDataFrame({c: [] for c in cols}, geometry=gpd.GeoSeries([], crs=4326), crs=4326)
    return gpd.GeoDataFrame(righe, geometry="geometry", crs=4326)


def parse_strade(elementi):
    """GeoDataFrame (4326) di LineString: classe (highway), gruppo (principali, locali, ciclopedonali), osm_id."""
    import geopandas as gpd
    from shapely.geometry import LineString
    inv = {c: g for g, cs in GRUPPI_STRADE.items() for c in cs}
    righe = []
    for el in elementi or []:
        t = el.get("tags") or {}
        h = t.get("highway")
        geom = el.get("geometry") or []
        if h not in inv or len(geom) < 2:
            continue
        righe.append(dict(classe=h, gruppo=inv[h], osm_id=f"w{el.get('id')}", geometry=LineString([(p["lon"], p["lat"]) for p in geom])))
    if not righe:
        return gpd.GeoDataFrame({"classe": [], "gruppo": [], "osm_id": []}, geometry=gpd.GeoSeries([], crs=4326), crs=4326)
    return gpd.GeoDataFrame(righe, geometry="geometry", crs=4326)


# ---------------------------------------------------------------- PUN (colonnine)
def normalizza_pun(records):
    """GeoDataFrame (4326) dei punti di ricarica del PUN, uno per EVSE: potenza_kw (NaN se manca), corrente, n_connettori, fuori_servizio (bool o None se stato ignoto),
    stazione (chiave lat/lon a 5 decimali), fonte. Accetta l'elenco `punti` del file Cruscotto Italia, il file intero (dict con `punti`) o un GeoJSON. Nessun dato sull'operatore e copiato."""
    import geopandas as gpd
    from shapely.geometry import Point
    if isinstance(records, dict):
        if isinstance(records.get("features"), list):
            records = [dict(f.get("properties") or {}, lon=(f.get("geometry") or {}).get("coordinates", [None, None])[0],
                            lat=(f.get("geometry") or {}).get("coordinates", [None, None])[1]) for f in records["features"]]
        else:
            records = records.get("punti") or []
    righe = []
    for r in records or []:
        try:
            lat, lon = float(r["lat"]), float(r["lon"])
        except (KeyError, TypeError, ValueError):
            continue
        if not (math.isfinite(lat) and math.isfinite(lon)) or not (35 <= lat <= 48 and 6 <= lon <= 19):
            continue
        pw = r.get("potenza_w")
        pk = r.get("potenza_kw")
        kw = float(pw) / 1000.0 if pw is not None and not pd.isna(pw) else (float(pk) if pk is not None and not pd.isna(pk) else float("nan"))
        st = r.get("stato")
        nc = r.get("n_connettori")
        righe.append(dict(categoria="ricarica_pun", potenza_kw=kw if kw > 0 else float("nan"), corrente=r.get("corrente"),
                          n_connettori=float(nc) if nc is not None and not pd.isna(nc) else float("nan"),
                          fuori_servizio=None if st is None or pd.isna(st) else (str(st).strip().lower() != "attivo"),
                          stazione=f"{lat:.5f},{lon:.5f}", fonte="PUN", geometry=Point(lon, lat)))
    if not righe:
        return gpd.GeoDataFrame({"categoria": [], "potenza_kw": [], "stazione": [], "fuori_servizio": []}, geometry=gpd.GeoSeries([], crs=4326), crs=4326)
    return gpd.GeoDataFrame(righe, geometry="geometry", crs=4326)


def carica_pun_csv(path, sep=None):
    """Punti di ricarica da un CSV fornito dall'utente (ripiego sicuro). Colonne: lat, lon (obbligatorie, anche 'latitudine'/'longitudine'),
    facoltative potenza_kw (o potenza_w), n_connettori, corrente, stato. Errore chiaro se mancano lat e lon."""
    d = pd.read_csv(path, sep=sep, engine="python")
    d.columns = [str(c).strip().lower() for c in d.columns]
    d = d.rename(columns={"latitudine": "lat", "longitudine": "lon", "latitude": "lat", "longitude": "lon"})
    if "lat" not in d.columns or "lon" not in d.columns:
        raise ValueError(f"Il CSV dei punti di ricarica deve avere le colonne lat e lon (trovate: {list(d.columns)})")
    for c in ("lat", "lon", "potenza_kw", "potenza_w", "n_connettori"):
        if c in d.columns:
            d[c] = pd.to_numeric(d[c].astype(str).str.replace(",", ".", regex=False), errors="coerce")
    recs = [{k: (None if pd.isna(v) else v) for k, v in r.items()} for r in d.to_dict("records")]
    g = normalizza_pun(recs)
    g.attrs["scartati"] = int(len(d) - len(g))
    g["fonte"] = "CSV utente"
    return g


def codici_istat_zone(zones):
    """Codici ISTAT dei comuni (6 cifre) dalle colonne comuni delle zone (pro_com, pro_com_t, istat, cod_istat, comune_istat). [] se non ci sono."""
    for c in ("pro_com_t", "pro_com", "istat", "cod_istat", "comune_istat", "codice_istat"):
        if c in zones.columns:
            v = [re.sub(r"\D", "", str(x)) for x in zones[c].dropna().unique()]
            return sorted({x.zfill(6)[-6:] for x in v if x})
    return []


PUN_TIMEOUT_S = 120.0                  # tempo complessivo massimo della raccolta PUN (secondi); allo scadere si usano i comuni gia ottenuti (e la cache) piu OSM
PUN_TIMEOUT_RICHIESTA_S = 20.0         # attesa massima per una singola richiesta
PUN_TENTATIVI = 3                      # tentativi per comune su 429, 5xx, timeout ed errori di connessione
PUN_MAX_AL_SECONDO = 2                 # limite dichiarato dal servizio: 2 richieste al secondo
PUN_MAX_IN_10_MIN = 3000               # limite dichiarato dal servizio: 3.000 richieste in 10 minuti per IP
PUN_ERRORI_CONSECUTIVI_MAX = 3         # comuni consecutivi con errore transitorio dopo i quali la raccolta si interrompe (servizio non raggiungibile)


class _PunEsaurito(Exception):
    """Tempo complessivo o limite di frequenza esauriti: la raccolta PUN si interrompe senza errore."""


class _PunTransitorio(RuntimeError):
    """429, 5xx, timeout o errore di connessione ripetuti per un comune."""


class LimitatoreRichieste:
    """Rispetta i limiti di frequenza: intervallo minimo tra richieste (max_al_s) e al massimo `max_finestra` richieste in `finestra_s` secondi.
    attesa() ritorna i secondi da attendere prima della prossima richiesta, registra() annota una richiesta fatta. clock e un ingresso per i test."""

    def __init__(self, max_al_s=PUN_MAX_AL_SECONDO, max_finestra=PUN_MAX_IN_10_MIN, finestra_s=600.0, pausa=0.6, clock=time.monotonic):
        self.intervallo = max(float(pausa), 1.0 / float(max_al_s))
        self.max_finestra, self.finestra_s, self.clock = int(max_finestra), float(finestra_s), clock
        self.tempi = []
        self.richieste = 0

    def attesa(self):
        ora = self.clock()
        self.tempi = [t for t in self.tempi if ora - t < self.finestra_s]
        a = max(0.0, self.tempi[-1] + self.intervallo - ora) if self.tempi else 0.0
        if len(self.tempi) >= self.max_finestra:
            a = max(a, self.tempi[-(self.max_finestra)] + self.finestra_s - ora)
        return a

    def registra(self):
        self.tempi.append(self.clock())
        self.richieste += 1


def _attesa_http(r, tentativo):
    """Secondi prima di riprovare: intestazione Retry-After (numero di secondi) se presente, altrimenti 1, 2, 4 ... (limite 30)."""
    try:
        v = float((getattr(r, "headers", None) or {}).get("Retry-After"))
        if v >= 0:
            return min(v, 3600.0)
    except (TypeError, ValueError):
        pass
    return float(min(2 ** tentativo, 30))


def _json_pun(url, session, user_agent, limitatore, scadenza, clock, sleep, timeout_richiesta=PUN_TIMEOUT_RICHIESTA_S, tentativi=PUN_TENTATIVI):
    """GET del file JSON di un comune con timeout per richiesta, tentativi su 429/5xx/timeout (rispetta Retry-After) e limiti di frequenza.
    Solleva _PunEsaurito se il tempo complessivo (`scadenza`, istante di clock) o il limite di frequenza non permettono la richiesta, _PunTransitorio se i tentativi finiscono,
    RuntimeError per un errore definitivo (es. 404)."""
    import requests
    ultimo = None
    for t in range(int(tentativi)):
        resto = scadenza - clock()
        if resto <= 0:
            raise _PunEsaurito("tempo complessivo esaurito")
        att = limitatore.attesa()
        if att >= resto:
            raise _PunEsaurito("limite di frequenza del servizio: attesa oltre il tempo complessivo")
        if att > 0:
            sleep(att)
        limitatore.registra()
        try:
            r = (session or requests).get(url, headers={"User-Agent": user_agent, "Accept": "application/json"}, timeout=max(1.0, min(float(timeout_richiesta), scadenza - clock())))
        except Exception as ex:                                           # timeout, connessione
            ultimo = f"{type(ex).__name__}"
            r = None
        else:
            if r.status_code == 200:
                return r.json()
            ultimo = f"HTTP {r.status_code}"
            if r.status_code != 429 and r.status_code < 500:
                raise RuntimeError(ultimo)
        if t + 1 < int(tentativi):
            w = _attesa_http(r, t) if r is not None else float(min(2 ** t, 30))
            if w >= scadenza - clock():
                raise _PunEsaurito(f"tempo complessivo esaurito (ultimo errore: {ultimo})")
            sleep(w)
    raise _PunTransitorio(f"{ultimo} dopo {int(tentativi)} tentativi")


def testo_stato_pun(n, m):
    """Frase di stato della raccolta PUN: «PUN completo: M comuni», «PUN parziale: N comuni su M» o «PUN non disponibile»."""
    if m and n >= m:
        return f"PUN completo: {m} comuni"
    return f"PUN parziale: {n} comuni su {m}" if n else "PUN non disponibile"


def scarica_pun(codici, cache_dir=None, riscarica=None, fetch=None, pausa=0.6, user_agent=USER_AGENT_PREDEFINITO, session=None, stampa=True,
                timeout_s=PUN_TIMEOUT_S, timeout_richiesta_s=PUN_TIMEOUT_RICHIESTA_S, tentativi=PUN_TENTATIVI, clock=time.monotonic, sleep=time.sleep):
    """Punti PUN per i comuni (file JSON di Cruscotto Italia, uno per codice ISTAT) con cache a 30 giorni. Ritorna (GeoDataFrame, info).
    Limiti del servizio rispettati: 2 richieste al secondo e 3.000 in 10 minuti per IP (LimitatoreRichieste). Per richiesta: timeout `timeout_richiesta_s`, `tentativi`
    tentativi su 429, 5xx, timeout e connessione (con Retry-After). Tempo complessivo `timeout_s`: allo scadere (o dopo PUN_ERRORI_CONSECUTIVI_MAX comuni consecutivi non scaricabili)
    la raccolta si ferma SENZA errore: i comuni gia ottenuti e quelli in cache restano, gli altri vanno in info['mancanti'] (la cache si legge anche dopo lo stop, senza rete).
    fetch(url) -> dict e un ingresso per i test (senza tentativi). Un comune che fallisce NON vale zero punti: finisce in info['errori'] / info['mancanti'] e la fonte risulta parziale.
    info: comuni (M), ottenuti (N), da_cache, scaricati, errori, mancanti, interrotto (motivo o None), richieste, complete, parziale, stato, testo, snapshot."""
    import edh_cache_servizi as CS
    import geopandas as gpd
    codici = list(codici)
    info = {"comuni": len(codici), "ottenuti": 0, "da_cache": 0, "scaricati": 0, "errori": [], "mancanti": [], "interrotto": None, "richieste": 0, "snapshot": None, "complete": True}
    parti = []
    lim = LimitatoreRichieste(pausa=pausa, clock=clock)
    scadenza = clock() + float(timeout_s)
    stop = {"motivo": None}
    consecutivi = 0
    for cod in codici:
        stato = {"s": False}

        def scarica(cod=cod):
            if stop["motivo"]:
                raise _PunEsaurito(stop["motivo"])
            url = CRUSCOTTO_URL.format(istat=cod)
            if fetch is not None:
                if clock() >= scadenza:
                    raise _PunEsaurito("tempo complessivo esaurito")
                stato["s"] = True
                return fetch(url)
            stato["s"] = True
            return _json_pun(url, session, user_agent, lim, scadenza, clock, sleep, timeout_richiesta=timeout_richiesta_s, tentativi=tentativi)
        try:
            d = CS.ottieni_json("pun", f"cruscotto_{cod}", scarica, cache_dir=cache_dir, riscarica=riscarica, stampa=False)
        except _PunEsaurito as ex:
            stop["motivo"] = stop["motivo"] or str(ex)
            info["mancanti"].append(cod)
            continue
        except Exception as ex:
            info["errori"].append(f"{cod}: {type(ex).__name__}: {ex}")
            info["mancanti"].append(cod)
            consecutivi = consecutivi + 1 if isinstance(ex, _PunTransitorio) else 0
            if consecutivi >= PUN_ERRORI_CONSECUTIVI_MAX:
                stop["motivo"] = f"servizio non raggiungibile ({consecutivi} comuni consecutivi non scaricabili)"
            continue
        consecutivi = 0
        info["scaricati" if stato["s"] else "da_cache"] += 1
        if isinstance(d, dict):
            info["snapshot"] = max([x for x in (info["snapshot"], d.get("_snapshot_date")) if x], default=None)
        parti.append(normalizza_pun(d))
    info["interrotto"] = stop["motivo"]
    info["richieste"] = lim.richieste
    info["ottenuti"] = info["da_cache"] + info["scaricati"]
    info["complete"] = info["ottenuti"] == info["comuni"]
    info["parziale"] = 0 < info["ottenuti"] < info["comuni"]
    info["testo"] = testo_stato_pun(info["ottenuti"], info["comuni"])
    info["stato"] = "completo" if info["complete"] else ("parziale" if info["parziale"] else "non disponibile")
    if stampa:
        print(f"{info['testo']} (da cache: {info['da_cache']}, scaricati: {info['scaricati']}, errori: {len(info['errori'])}, richieste: {info['richieste']})"
              + (f"; raccolta interrotta: {info['interrotto']}" if info["interrotto"] else ""))
    if not parti:
        return normalizza_pun([]), info
    g = gpd.GeoDataFrame(pd.concat(parti, ignore_index=True), geometry="geometry", crs=4326)
    return g, info


def _cod6(x):
    c = re.sub(r"\D", "", str(x))
    return c.zfill(6)[-6:] if c else None


def comuni_zone(zones, session=None, query=None, max_zone_query=60):
    """Codici ISTAT (6 cifre) dei comuni di ogni zona. Ritorna dict(per_zona=[set di codici], codici=[ordinati], origine).
    Se le zone hanno una colonna comune (pro_com, pro_com_t, istat, ...) la usa; altrimenti interroga il layer Comuni ISTAT (confini 2021) con il riquadro di ogni zona
    (un solo riquadro complessivo se le zone sono piu di `max_zone_query`): un comune che tocca solo il riquadro, non la zona, e incluso (scelta prudente: la zona risulta
    coperta dal PUN solo se ha tutti questi comuni). query(west, south, east, north) -> elenco di PRO_COM e un ingresso per i test. Solleva se la rete fallisce."""
    for c in ("pro_com_t", "pro_com", "istat", "cod_istat", "comune_istat", "codice_istat"):
        if c in zones.columns:
            per = [({_cod6(v)} - {None}) if pd.notna(v) else set() for v in zones[c]]
            return {"per_zona": per, "codici": sorted(set().union(*per)) if per else [], "origine": f"colonna {c}"}
    if query is None:
        import edh_istat as IS

        def query(w, s, e, n):
            return [r.get("PRO_COM") for r in IS.rest_query(IS.LAYER_COMUNI, IS._env_params(w, s, e, n, "PRO_COM"), session)]
    g = zones.to_crs(4326)
    if len(g) > max_zone_query:
        w, s, e, n = g.total_bounds
        cod = {_cod6(x) for x in query(w, s, e, n)} - {None}
        return {"per_zona": [set(cod) for _ in range(len(g))], "codici": sorted(cod), "origine": "ISTAT, riquadro complessivo delle zone"}
    cache, per = {}, []
    for geom in g.geometry:
        k = tuple(round(v, 6) for v in geom.bounds)
        if k not in cache:
            cache[k] = {_cod6(x) for x in query(*k)} - {None}
        per.append(set(cache[k]))
    return {"per_zona": per, "codici": sorted(set().union(*per)) if per else [], "origine": "ISTAT, comuni toccati dal riquadro di ogni zona"}


# ---------------------------------------------------------------- GTFS facoltativo
def gtfs_partenze(zip_path, ore=(7, 19), giorno=None):
    """Fermate da un GTFS (ZIP fornito dall'utente) con le partenze orarie medie nella fascia `ore` [inizio, fine) in un giorno feriale tipo.
    Ritorna un GeoDataFrame (4326): stop_id, nome, partenze_ora (media per ora nella fascia). Usa stops.txt, stop_times.txt, trips.txt e, se ci sono, calendar.txt.
    `giorno`: 'monday'...'friday' (predefinito: il giorno feriale con piu servizi). Frequenza = servizio programmato, non osservato (nessun ritardo)."""
    import zipfile
    import geopandas as gpd
    with zipfile.ZipFile(zip_path) as z:
        nomi = set(z.namelist())
        for f in ("stops.txt", "stop_times.txt", "trips.txt"):
            if f not in nomi:
                raise ValueError(f"GTFS incompleto: manca {f}")
        stops = pd.read_csv(z.open("stops.txt"), dtype=str)
        st = pd.read_csv(z.open("stop_times.txt"), dtype=str, usecols=["trip_id", "stop_id", "departure_time"])
        trips = pd.read_csv(z.open("trips.txt"), dtype=str)
        cal = pd.read_csv(z.open("calendar.txt"), dtype=str) if "calendar.txt" in nomi else None
    giorni = ["monday", "tuesday", "wednesday", "thursday", "friday"]
    if cal is not None and len(cal):
        if giorno is None:
            giorno = max(giorni, key=lambda g: int((cal[g] == "1").sum()))
        servizi = set(cal.loc[cal[giorno] == "1", "service_id"])
        trips = trips[trips["service_id"].isin(servizi)]
    st = st.merge(trips[["trip_id"]], on="trip_id")
    h = pd.to_numeric(st["departure_time"].str.split(":").str[0], errors="coerce")
    st = st[(h >= ore[0]) & (h < ore[1])]
    n = st.groupby("stop_id").size() / float(ore[1] - ore[0])
    stops = stops.assign(lat=pd.to_numeric(stops["stop_lat"], errors="coerce"), lon=pd.to_numeric(stops["stop_lon"], errors="coerce"))
    stops = stops.dropna(subset=["lat", "lon"])
    stops["partenze_ora"] = stops["stop_id"].map(n).fillna(0.0)
    g = gpd.GeoDataFrame({"stop_id": stops["stop_id"].values, "nome": stops.get("stop_name", pd.Series([None] * len(stops))).values,
                          "partenze_ora": stops["partenze_ora"].values}, geometry=gpd.points_from_xy(stops["lon"], stops["lat"]), crs=4326)
    g.attrs["giorno"] = giorno
    g.attrs["fascia"] = tuple(ore)
    return g


# ---------------------------------------------------------------- indicatori per zona
def _dedupe(g, raggio_m):
    """Greedy: tiene una fermata e toglie le altre entro `raggio_m` (g in CRS metrico)."""
    if len(g) < 2:
        return g
    from scipy.spatial import cKDTree
    xy = np.column_stack([g.geometry.x.values, g.geometry.y.values])
    tree = cKDTree(xy)
    tolto = np.zeros(len(g), dtype=bool)
    tieni = []
    for i in range(len(g)):
        if tolto[i]:
            continue
        tieni.append(i)
        for j in tree.query_ball_point(xy[i], raggio_m):
            if j != i:
                tolto[j] = True
    return g.iloc[tieni]


def fermate_uniche(punti_utm):
    """Fermate TPL senza duplicati (palina + piattaforma + posizione di fermata) per modo, soglie in DEDUPE_M."""
    import geopandas as gpd
    parti = []
    for m, r in DEDUPE_M.items():
        s = punti_utm[punti_utm["categoria"] == "tpl_" + m]
        parti.append(_dedupe(s, r))
    return gpd.GeoDataFrame(pd.concat(parti, ignore_index=True), geometry="geometry", crs=punti_utm.crs) if parti and any(len(p) for p in parti) else punti_utm.iloc[0:0]


COLONNE = ["area_km2", "strade_km", "strade_km_km2", "strade_principali_km", "strade_locali_km", "strade_ciclopedonali_km",
           "tpl_fermate_n", "tpl_fermate_km2", "tpl_bus_n", "tpl_tram_n", "tpl_metro_n", "tpl_ferrovia_n",
           "tpl_cop300_pct", "tpl_cop500_pct", "tpl_cop500_rapido_pct", "tpl_dist_centroide_m", "tpl_partenze_ora",
           "taxi_n", "taxi_posti_noti", "taxi_n_km2",
           "sosta_parcheggi_n", "sosta_parcheggi_con_capacity_n", "sosta_stalli_noti", "sosta_stalli_noti_km2", "sosta_stalli_singoli_n",
           "ricarica_osm_n", "ricarica_osm_capacity_nota", "ricarica_stalli_dedicati", "ricarica_pun_punti", "ricarica_pun_stazioni",
           "ricarica_pun_potenza_kw", "ricarica_pun_fuori_servizio", "ricarica_n", "ricarica_n_km2", "ricarica_fonte", "verde_pct", "impermeabilizzazione_pct"]


ETICHETTE = {   # nome italiano di ogni colonna (senza il prefisso mob_ delle zone); usato da edh_labels, Excel, report e mappe
    "area_km2": "Area della zona [km²]", "strade_km": "Rete stradale [km]", "strade_km_km2": "Densità di strade [km/km²]",
    "strade_principali_km": "Strade principali [km]", "strade_locali_km": "Strade locali [km]", "strade_ciclopedonali_km": "Percorsi ciclopedonali [km]",
    "tpl_fermate_n": "Fermate del trasporto pubblico [n]", "tpl_fermate_km2": "Densità di fermate del trasporto pubblico [n/km²]",
    "tpl_bus_n": "Fermate di autobus [n]", "tpl_tram_n": "Fermate del tram [n]", "tpl_metro_n": "Fermate della metropolitana [n]", "tpl_ferrovia_n": "Stazioni e fermate ferroviarie [n]",
    "tpl_cop300_pct": "Area entro 300 m da una fermata [%]", "tpl_cop500_pct": "Area entro 500 m da una fermata [%]",
    "tpl_cop500_rapido_pct": "Area entro 500 m da una fermata di tram, metropolitana o treno [%]", "tpl_dist_centroide_m": "Distanza del centro della zona dalla fermata più vicina [m]",
    "tpl_partenze_ora": "Partenze del trasporto pubblico per ora (GTFS) [n/h]", "taxi_n": "Posteggi taxi [n]", "taxi_posti_noti": "Posti taxi dichiarati [n]",
    "taxi_n_km2": "Densità di posteggi taxi [n/km²]", "sosta_parcheggi_n": "Parcheggi [n]", "sosta_parcheggi_con_capacity_n": "Parcheggi con capacità dichiarata [n]",
    "sosta_stalli_noti": "Stalli di sosta noti (minimo) [n]", "sosta_stalli_noti_km2": "Densità di stalli di sosta noti (minimo) [n/km²]", "sosta_stalli_singoli_n": "Stalli di sosta mappati singolarmente [n]",
    "ricarica_osm_n": "Colonnine di ricarica da OpenStreetMap [n]", "ricarica_osm_capacity_nota": "Punti di ricarica dichiarati da OpenStreetMap [n]",
    "ricarica_stalli_dedicati": "Stalli dedicati alla ricarica [n]", "ricarica_pun_punti": "Punti di ricarica PUN [n]", "ricarica_pun_stazioni": "Stazioni di ricarica PUN [n]",
    "ricarica_pun_potenza_kw": "Potenza dei punti di ricarica PUN [kW]", "ricarica_pun_fuori_servizio": "Punti di ricarica PUN fuori servizio [n]",
    "ricarica_n": "Colonnine di ricarica [n]", "ricarica_n_km2": "Densità di colonnine di ricarica [n/km²]", "ricarica_fonte": "Fonte dei dati di ricarica",
    "verde_pct": "Copertura arborea [%]", "impermeabilizzazione_pct": "Impermeabilizzazione [%]",
}
assert set(ETICHETTE) == set(COLONNE)


def nome_colonna(col):
    """Nome italiano senza l'unita (None se la colonna non e di mobilita)."""
    t = ETICHETTE.get(col[4:] if col.startswith("mob_") else col)
    return None if t is None else t.split(" [")[0]


def unita_colonna(col):
    """Unita della colonna ('' se assente)."""
    t = ETICHETTE.get(col[4:] if col.startswith("mob_") else col, "")
    return t.split(" [")[1].rstrip("]") if " [" in t else ""


def _kmq(z):
    return z.geometry.area / 1e6


def indicatori_zone(zones, punti=None, strade=None, pun=None, gtfs=None, buffer_m=(300, 500), osm_ok=True, pun_ok=None):
    """Indicatori di OFFERTA per zona (DataFrame indicizzato per zone_id, colonne in COLONNE).
    punti: GeoDataFrame di parse_punti (None = non interrogato: tutto NaN); strade: parse_strade (None = non interrogato); pun: punti PUN (None = non disponibile);
    pun_ok: None (PUN valido per tutte le zone) o elenco di bool per zona: False = i comuni della zona non sono (tutti) nel PUN ottenuto (raccolta parziale): colonne PUN NaN e ricarica da OSM;
    gtfs: gtfs_partenze (None = frequenza NaN); osm_ok=False se qualche tessera e mancata (gli zeri non sono affidabili: NaN al loro posto per i conteggi 0).
    Dato mancante != zero: con punti=None le colonne di punti sono NaN; con punti vuoto (richiesta riuscita) i conteggi sono 0 e i posti sono 0 solo se non ci sono parcheggi.
    Posti: `sosta_stalli_noti` = somma delle capacity note dei parcheggi non privati; i parcheggi senza capacity sono contati a parte e se ci sono parcheggi ma nessuna capacity nota il valore e NaN.
    Gli stalli singoli (amenity=parking_space) sono contati a parte e NON sommati (possibile doppio conteggio con i parcheggi). Nessuna occupazione."""
    import geopandas as gpd
    crs = zones.estimate_utm_crs()
    Z = zones.to_crs(crs).copy()
    Z["geometry"] = Z.geometry.make_valid()
    ids = list(Z["zone_id"]) if "zone_id" in Z.columns else list(range(len(Z)))
    T = pd.DataFrame(index=pd.Index(ids, name="zone_id"), columns=COLONNE, dtype="float64")
    T["ricarica_fonte"] = None
    area = _kmq(Z).values
    T["area_km2"] = area

    # --- strade
    if strade is not None:
        S = strade.to_crs(crs) if len(strade) else strade
        for g in ("principali", "locali", "ciclopedonali"):
            T[f"strade_{g}_km"] = 0.0
        if len(S):
            sidx = S.sindex
            for k, geom in enumerate(Z.geometry):
                cand = list(sidx.query(geom, predicate="intersects"))
                if not cand:
                    continue
                sub = S.iloc[cand]
                ln = sub.geometry.intersection(geom).length / 1000.0
                for g in ("principali", "locali", "ciclopedonali"):
                    T.iloc[k, T.columns.get_loc(f"strade_{g}_km")] = float(ln[sub["gruppo"].values == g].sum())
        T["strade_km"] = T[["strade_principali_km", "strade_locali_km", "strade_ciclopedonali_km"]].sum(axis=1)
        T["strade_km_km2"] = (T["strade_principali_km"] + T["strade_locali_km"]) / T["area_km2"]   # rete carrabile: senza piste ciclabili e vie pedonali
        if not osm_ok:
            T.loc[T["strade_km"] == 0, ["strade_km", "strade_km_km2", "strade_principali_km", "strade_locali_km", "strade_ciclopedonali_km"]] = np.nan

    def conta(g, cat):
        s = g[g["categoria"] == cat]
        return s

    def dentro(s):
        """Indici (posizioni di zona) per ogni punto: lista di array."""
        if not len(s):
            return {}
        j = gpd.sjoin(s[["geometry"]].reset_index(drop=True), Z[["geometry"]].reset_index(drop=True), predicate="within", how="inner")
        return {k: grp.index.values for k, grp in j.groupby("index_right")}

    # --- punti OSM
    if punti is not None:
        P = punti.to_crs(crs) if len(punti) else punti
        if len(P):
            F = fermate_uniche(P)
        else:
            F = P
        for m in MODI:
            T[f"tpl_{m}_n"] = 0.0
        T["tpl_fermate_n"] = 0.0
        if len(F):
            for k, ix in dentro(F).items():
                sub = F.iloc[ix]
                T.iloc[k, T.columns.get_loc("tpl_fermate_n")] = len(sub)
                for m in MODI:
                    T.iloc[k, T.columns.get_loc(f"tpl_{m}_n")] = float((sub["categoria"] == "tpl_" + m).sum())
        T["tpl_fermate_km2"] = T["tpl_fermate_n"] / T["area_km2"]
        for r in buffer_m:
            col = f"tpl_cop{int(r)}_pct"
            T[col] = 0.0
            if len(F):
                u = F.geometry.buffer(r).union_all()
                T[col] = [100.0 * geom.intersection(u).area / geom.area if geom.area > 0 else np.nan for geom in Z.geometry]
        T["tpl_cop500_rapido_pct"] = 0.0
        rap = F[F["categoria"].isin(["tpl_tram", "tpl_metro", "tpl_ferrovia"])] if len(F) else F
        if len(rap):
            u = rap.geometry.buffer(500).union_all()
            T["tpl_cop500_rapido_pct"] = [100.0 * geom.intersection(u).area / geom.area if geom.area > 0 else np.nan for geom in Z.geometry]
        T["tpl_dist_centroide_m"] = [float(F.distance(c).min()) if len(F) else np.nan for c in Z.geometry.centroid]
        # taxi
        T["taxi_n"] = 0.0
        T["taxi_posti_noti"] = 0.0
        tx = conta(P, "taxi") if len(P) else P
        for k, ix in dentro(tx).items():
            sub = tx.iloc[ix]
            T.iloc[k, T.columns.get_loc("taxi_n")] = len(sub)
            c = sub["capacity"].dropna()
            T.iloc[k, T.columns.get_loc("taxi_posti_noti")] = float(c.sum()) if len(c) else np.nan
        T.loc[T["taxi_n"] == 0, "taxi_posti_noti"] = np.nan   # nessun posteggio: i posti non sono definiti (non 0 posti noti)
        T["taxi_n_km2"] = T["taxi_n"] / T["area_km2"]
        # sosta
        T["sosta_parcheggi_n"] = 0.0
        T["sosta_parcheggi_con_capacity_n"] = 0.0
        T["sosta_stalli_noti"] = 0.0
        T["sosta_stalli_singoli_n"] = 0.0
        pk = conta(P, "parcheggio") if len(P) else P
        if len(pk):
            pk = pk[~pk["accesso"].isin(["private", "no"])]
        for k, ix in dentro(pk).items():
            sub = pk.iloc[ix]
            c = sub["capacity"].dropna()
            T.iloc[k, T.columns.get_loc("sosta_parcheggi_n")] = len(sub)
            T.iloc[k, T.columns.get_loc("sosta_parcheggi_con_capacity_n")] = len(c)
            T.iloc[k, T.columns.get_loc("sosta_stalli_noti")] = float(c.sum()) if len(c) else np.nan
        sg = conta(P, "stallo") if len(P) else P
        for k, ix in dentro(sg).items():
            T.iloc[k, T.columns.get_loc("sosta_stalli_singoli_n")] = len(ix)
        T["sosta_stalli_noti_km2"] = T["sosta_stalli_noti"] / T["area_km2"]
        # ricarica OSM
        T["ricarica_osm_n"] = 0.0
        T["ricarica_osm_capacity_nota"] = 0.0
        T["ricarica_stalli_dedicati"] = 0.0
        ro = conta(P, "ricarica_osm") if len(P) else P
        for k, ix in dentro(ro).items():
            sub = ro.iloc[ix]
            c = sub["capacity"].dropna()
            T.iloc[k, T.columns.get_loc("ricarica_osm_n")] = len(sub)
            T.iloc[k, T.columns.get_loc("ricarica_osm_capacity_nota")] = float(c.sum()) if len(c) else np.nan
        T.loc[T["ricarica_osm_n"] == 0, "ricarica_osm_capacity_nota"] = np.nan
        sr = conta(P, "stallo_ricarica") if len(P) else P
        dedic = pd.Series(0.0, index=range(len(Z)))
        for k, ix in dentro(sr).items():
            dedic[k] += float(sr.iloc[ix]["capacity"].fillna(1.0).sum())
        if len(pk):
            cr = pk.dropna(subset=["cap_ricarica"])
            for k, ix in dentro(cr).items():
                dedic[k] += float(cr.iloc[ix]["cap_ricarica"].sum())
        T["ricarica_stalli_dedicati"] = dedic.values
        if not osm_ok:   # tessere mancanti: gli zeri non sono affidabili
            for c in [c for c in T.columns if c.endswith("_n") and c.split("_")[0] in ("tpl", "taxi", "sosta", "ricarica") and c != "ricarica_pun_punti"] + ["tpl_cop300_pct", "tpl_cop500_pct", "tpl_cop500_rapido_pct", "ricarica_stalli_dedicati"]:
                T.loc[T[c] == 0, c] = np.nan
    # --- PUN
    if pun is not None:
        U = pun.to_crs(crs) if len(pun) else pun
        for c in ("ricarica_pun_punti", "ricarica_pun_stazioni", "ricarica_pun_fuori_servizio"):
            T[c] = 0.0
        T["ricarica_pun_potenza_kw"] = np.nan
        for k, ix in dentro(U).items():
            sub = U.iloc[ix]
            T.iloc[k, T.columns.get_loc("ricarica_pun_punti")] = len(sub)
            T.iloc[k, T.columns.get_loc("ricarica_pun_stazioni")] = sub["stazione"].nunique()
            kw = sub["potenza_kw"].dropna()
            T.iloc[k, T.columns.get_loc("ricarica_pun_potenza_kw")] = float(kw.sum()) if len(kw) else np.nan
            T.iloc[k, T.columns.get_loc("ricarica_pun_fuori_servizio")] = float((sub["fuori_servizio"] == True).sum())   # noqa: E712
        T["ricarica_n"] = T["ricarica_pun_stazioni"]
        T["ricarica_fonte"] = "PUN"
        if pun_ok is not None:                       # PUN parziale: le zone con comuni mancanti non hanno zeri falsi, la ricarica viene da OSM
            nok = ~np.asarray(list(pun_ok), dtype=bool)
            if nok.any():
                for c in ("ricarica_pun_punti", "ricarica_pun_stazioni", "ricarica_pun_potenza_kw", "ricarica_pun_fuori_servizio"):
                    T.loc[nok, c] = np.nan
                T.loc[nok, "ricarica_n"] = T.loc[nok, "ricarica_osm_n"] if punti is not None else np.nan
                T.loc[nok, "ricarica_fonte"] = "OpenStreetMap" if punti is not None else None
    elif punti is not None:
        T["ricarica_n"] = T["ricarica_osm_n"]
        T["ricarica_fonte"] = "OpenStreetMap"
    T["ricarica_n_km2"] = T["ricarica_n"] / T["area_km2"]
    # --- GTFS
    if gtfs is not None and len(gtfs):
        G = gtfs.to_crs(crs)
        for k, ix in dentro(G).items():
            T.iloc[k, T.columns.get_loc("tpl_partenze_ora")] = float(G.iloc[ix]["partenze_ora"].mean())
    # --- collegamenti con i dati gia presenti nelle zone (copie, non punteggi)
    for c in ("verde_pct", "impermeabilizzazione_pct"):
        if c in zones.columns:
            T[c] = pd.to_numeric(zones[c], errors="coerce").values
    return T[COLONNE]


def strati_mappa(punti=None, pun=None, zones=None, tetto=TETTO_PUNTI_MAPPA):
    """GeoDataFrame (4326) dei punti per la mappa 7c: categoria, nome, tipo, fonte. Al massimo `tetto` punti per categoria (i primi per id, dichiarato)."""
    import geopandas as gpd
    parti = []
    if punti is not None and len(punti):
        p = punti[["categoria", "nome", "tipo", "fonte", "geometry"]]
        parti.append(p)
    if pun is not None and len(pun):
        q = pun.drop_duplicates("stazione")
        parti.append(gpd.GeoDataFrame({"categoria": "ricarica_pun", "nome": None, "tipo": q["corrente"].fillna("n.d.").astype(str).values,
                                       "fonte": q["fonte"].values}, geometry=q.geometry.values, crs=4326))
    if not parti:
        return None
    g = gpd.GeoDataFrame(pd.concat(parti, ignore_index=True), geometry="geometry", crs=4326)
    g = g.groupby("categoria", group_keys=False).head(int(tetto))
    g.attrs["tetto"] = int(tetto)
    return g.reset_index(drop=True)


def registra_stato(zones, mob):
    """Registra nelle zone (zones.attrs['mobilita_pun']) lo stato della raccolta PUN, per la provenienza del report: testo («PUN parziale: N comuni su M», «PUN non disponibile»,
    «PUN completo: M comuni»), stato, comuni, ottenuti, mancanti, interrotto. Ritorna zones. Senza PUN richiesto non registra nulla."""
    p = ((mob or {}).get("meta") or {}).get("pun")
    if isinstance(p, dict) and p.get("testo"):
        zones.attrs["mobilita_pun"] = {k: p.get(k) for k in ("testo", "stato", "origine", "comuni", "ottenuti", "mancanti", "interrotto", "richieste", "snapshot", "motivo") if k in p}
    return zones


def aggiungi_a_zone(zones, tab, prefisso="mob_"):
    """Copia degli indicatori nelle zone con il prefisso (mob_*), per il sotto-indice di rischio «accessibilita e mobilita». Non tocca le colonne esistenti ne il rischio."""
    z = zones.copy()
    for c in tab.columns:
        if c in ("ricarica_fonte",):
            continue
        z[prefisso + c] = pd.to_numeric(tab[c], errors="coerce").values
    return z


def esegui(zones, usa_osm=True, pun_csv=None, pun_comuni=False, gtfs_zip=None, cache_dir=None, riscarica=None, user_agent=USER_AGENT_PREDEFINITO,
           session=None, post=None, fetch_pun=None, margin_km=None, con_strade=True, stampa=True,
           pun_timeout_s=PUN_TIMEOUT_S, pun_timeout_richiesta_s=PUN_TIMEOUT_RICHIESTA_S, comuni_query=None, clock=time.monotonic, sleep=time.sleep, osm_urls=None):
    """Orchestrazione: estrae (con cache), calcola gli indicatori e prepara gli strati della mappa. Ritorna dict:
    tab (indicatori per zona), strati (punti per la mappa), meta (fonti, avvisi, stato di cache), strade/punti/pun (dati grezzi).
    pun_csv: CSV utente; pun_comuni=True (predefinito del notebook, MOBILITA_PUN_COMUNI): Cruscotto Italia per i comuni delle zone (da colonna pro_com o dal layer Comuni ISTAT); i due sono alternativi (il CSV ha precedenza).
    PUN con tempo massimo `pun_timeout_s`: allo scadere (o se il servizio non risponde) la raccolta si ferma senza errore; le zone i cui comuni non sono tutti nel PUN ottenuto
    usano OSM per la ricarica; meta['pun']['testo'] dichiara «PUN parziale: N comuni su M» o «PUN non disponibile».
    osm_urls: indirizzi Overpass provati in ordine a ogni tentativo (il notebook passa OVERPASS_MIRRORS); None = OVERPASS_URLS (un solo indirizzo: con HTTP 502 la tessera fallisce).
    Un errore di rete NON interrompe: l'avviso e nel meta e gli indicatori di quella fonte restano NaN."""
    meta = {"avvisi": [], "fonti": [], "osm": None, "pun": None, "gtfs": None, "offerta_non_domanda": True}
    punti = strade = pun = gtfs = None
    pun_ok = None
    osm_ok = True
    if usa_osm:
        try:
            ep, es, info = scarica_osm(zones, margin_km=margin_km, cache_dir=cache_dir, riscarica=riscarica, session=session, user_agent=user_agent,
                                       post=post, con_strade=con_strade, stampa=stampa, urls=tuple(osm_urls) if osm_urls else OVERPASS_URLS)
            meta["osm"] = info
            if info["errori"]:
                meta["avvisi"].append(avviso_errori("OSM", info["errori"], info["tessere"], "riquadri"))
            if info["scaricate"] + info["da_cache"] > 0 and len(info["errori"]) < 2 * info["tessere"]:
                punti = parse_punti(ep)
                strade = parse_strade(es) if con_strade and es is not None else None
                osm_ok = info["complete"]
                if not osm_ok and not info["errori"]:
                    meta["avvisi"].append("Alcune tessere OSM mancano: i conteggi nulli sono lasciati mancanti.")
                meta["fonti"].append(FONTE_OSM)
        except Exception as ex:
            meta["avvisi"].append(f"OSM non ottenuto ({type(ex).__name__}: {ex}): indicatori mancanti, non zero.")
    if pun_csv:
        try:
            pun = carica_pun_csv(pun_csv)
            meta["pun"] = {"origine": "CSV utente", "righe": int(len(pun)), "scartati": pun.attrs.get("scartati", 0), "stato": "completo", "testo": "PUN da CSV dell'utente"}
            meta["fonti"].append("CSV utente dei punti di ricarica (verificare licenza e data)")
        except Exception as ex:
            meta["avvisi"].append(f"CSV dei punti di ricarica non letto ({type(ex).__name__}: {ex}).")
    elif pun_comuni:
        nd = {"origine": "Cruscotto Italia", "stato": "non disponibile", "testo": "PUN non disponibile", "comuni": 0, "ottenuti": 0, "mancanti": [], "errori": [], "interrotto": None}
        try:
            cz = comuni_zone(zones, session=session, query=comuni_query)
        except Exception as ex:
            cz = None
            meta["pun"] = dict(nd, motivo=f"codici dei comuni non determinati ({type(ex).__name__}: {ex})")
            meta["avvisi"].append(f"PUN non disponibile: codici ISTAT dei comuni non determinati ({type(ex).__name__}: {ex}); ricarica solo da OSM. In alternativa usa MOBILITA_PUN_CSV.")
        if cz is not None and not cz["codici"]:
            meta["pun"] = dict(nd, motivo="nessun comune trovato per le zone")
            meta["avvisi"].append("PUN non disponibile: nessun comune ISTAT trovato per le zone; ricarica solo da OSM. In alternativa usa MOBILITA_PUN_CSV.")
        elif cz is not None:
            try:
                pun, ip = scarica_pun(cz["codici"], cache_dir=cache_dir, riscarica=riscarica, fetch=fetch_pun, user_agent=user_agent, session=session, stampa=stampa,
                                      timeout_s=pun_timeout_s, timeout_richiesta_s=pun_timeout_richiesta_s, clock=clock, sleep=sleep)
                meta["pun"] = dict(ip, origine="Cruscotto Italia", origine_comuni=cz["origine"])
                if ip["errori"]:
                    meta["avvisi"].append(avviso_errori("PUN", ip["errori"], ip["comuni"], "comuni"))
                if ip["interrotto"]:
                    meta["avvisi"].append(f"PUN: raccolta interrotta ({ip['interrotto']}); usati i comuni gia ottenuti e la cache, ricarica da OSM per il resto.")
                if not ip["complete"]:
                    meta["avvisi"].append(ip["testo"] + f" (mancanti: {', '.join(ip['mancanti'][:8])}{' ...' if len(ip['mancanti']) > 8 else ''}): le zone con comuni mancanti usano OSM per la ricarica.")
                if ip["ottenuti"] == 0:
                    pun = None
                else:
                    ottenuti = set(cz["codici"]) - set(ip["mancanti"])
                    pun_ok = [bool(c) and c <= ottenuti for c in cz["per_zona"]]
                    meta["fonti"].append(FONTE_PUN)
            except Exception as ex:
                meta["pun"] = dict(nd, motivo=f"{type(ex).__name__}: {ex}")
                meta["avvisi"].append(f"PUN non disponibile ({type(ex).__name__}: {ex}).")
    if gtfs_zip:
        try:
            gtfs = gtfs_partenze(gtfs_zip)
            meta["gtfs"] = {"fermate": int(len(gtfs)), "giorno": gtfs.attrs.get("giorno"), "fascia": gtfs.attrs.get("fascia")}
            meta["fonti"].append("GTFS fornito dall'utente (verificare ente e licenza)")
        except Exception as ex:
            meta["avvisi"].append(f"GTFS non letto ({type(ex).__name__}: {ex}): frequenza non disponibile.")
    if punti is None and strade is None and pun is None:
        meta["avvisi"].append("Nessuna fonte di mobilita disponibile: indicatori tutti mancanti (non zero).")
    tab = indicatori_zone(zones, punti=punti, strade=strade, pun=pun, gtfs=gtfs, osm_ok=osm_ok, pun_ok=pun_ok)
    meta["avvisi"].append(AVVISO_OSM)
    return {"tab": tab, "strati": strati_mappa(punti, pun, zones), "meta": meta, "punti": punti, "strade": strade, "pun": pun}


# ---------------------------------------------------------------- report
def _f(x, nd=1):
    if x is None or (isinstance(x, float) and math.isnan(x)) or pd.isna(x):
        return "n.d."
    return f"{x:,.{nd}f}".replace(",", " ").replace(".", ",") if nd else f"{x:,.0f}".replace(",", " ")


def tabella_report(tab):
    """Tabella per il report (Zona e indicatori principali; n.d. = non disponibile, non zero)."""
    t = tab.reset_index()
    return pd.DataFrame({"Zona": t["zone_id"], "Strade (km/km2)": t["strade_km_km2"].map(lambda x: _f(x, 1)), "Fermate TPL (n)": t["tpl_fermate_n"].map(lambda x: _f(x, 0)),
                         "Copertura TPL 300 m (%)": t["tpl_cop300_pct"].map(lambda x: _f(x, 0)), "Copertura TPL 500 m (%)": t["tpl_cop500_pct"].map(lambda x: _f(x, 0)),
                         "Taxi (n)": t["taxi_n"].map(lambda x: _f(x, 0)), "Stalli noti (min.)": t["sosta_stalli_noti"].map(lambda x: _f(x, 0)),
                         "Ricarica (n)": t["ricarica_n"].map(lambda x: _f(x, 0)), "Fonte ricarica": t["ricarica_fonte"].fillna("n.d.")})


def testo_limiti(meta):
    """Frasi sui limiti per il report, in italiano."""
    f = [AVVISO_OSM,
         "I dati descrivono l'offerta (strade, fermate, stalli, colonnine), non la domanda: nessuna occupazione, nessun posto libero e nessun flusso sono stati stimati.",
         "Per i posti di sosta non esiste un dato nazionale georeferenziato pubblico: i posti sono un minimo noto da OSM (solo parcheggi non privati con tag capacity); gli stalli singoli sono contati a parte.",
         "Un valore n.d. indica un dato non disponibile (fonte non interrogata o richiesta fallita) e non vale zero.",
         "La frequenza del trasporto pubblico e disponibile solo con un GTFS fornito dall'utente." if not meta.get("gtfs") else
         f"Frequenza da GTFS dell'utente: partenze programmate per ora nella fascia {meta['gtfs'].get('fascia')}, giorno {meta['gtfs'].get('giorno')}, non osservate."]
    f += list(meta.get("avvisi", []))
    return list(dict.fromkeys(f))


INDICATORI_SINTESI = ("strade_km_km2", "tpl_fermate_n", "tpl_fermate_km2", "tpl_cop300_pct", "tpl_cop500_pct", "tpl_cop500_rapido_pct", "tpl_dist_centroide_m",
                      "taxi_n", "sosta_stalli_noti", "ricarica_n", "ricarica_n_km2")


def conteggi_categorie(mob):
    """DataFrame (Categoria, Punti): punti per categoria presenti nello strato della mappa (al massimo `tetto` per categoria)."""
    st = mob.get("strati")
    if st is None or not len(st):
        return pd.DataFrame(columns=["Categoria", "Punti"])
    c = st.groupby("categoria").size()
    return pd.DataFrame({"Categoria": [CATEGORIE.get(k, (k,))[0] for k in c.index], "Punti": c.values.astype(int)})


def sintesi_valori(tab):
    """Valori di sintesi tra le zone per gli indicatori di accessibilita (conteggi, distanze, coperture): Indicatore, Zone con dato, Min, Mediana, Media, Max.
    I valori mancanti (n.d.) non entrano nelle statistiche e non valgono zero."""
    rows = []
    for col in INDICATORI_SINTESI:
        if col not in tab.columns:
            continue
        v = pd.to_numeric(tab[col], errors="coerce").dropna()
        st = (v.min(), v.median(), v.mean(), v.max()) if len(v) else (np.nan,) * 4
        rows.append([ETICHETTE[col], int(len(v)), *(float(x) for x in st)])
    return pd.DataFrame(rows, columns=["Indicatore", "Zone con dato", "Min", "Mediana", "Media", "Max"])


def mappa_png(mob, zones, path, dpi=150, basemap=True, basemap_source="Esri.WorldImagery"):
    """PNG della mobilita: punti per categoria (colori e conteggi in legenda) e contorni delle zone su sfondo satellitare Esri con attribuzione.
    Senza rete il PNG si salva con la nota «Sfondo cartografico non disponibile». Usa Figure (nessun pyplot). Ritorna il percorso, o None se non ci sono ne punti ne zone."""
    from matplotlib.lines import Line2D
    st = mob.get("strati")
    pts = st if st is not None and len(st) else None
    if pts is None and (zones is None or not len(zones)):
        return None
    z = zones.to_crs(4326) if zones is not None and len(zones) else None
    import edh_figure as F
    if z is not None:   # inquadratura sulle zone con margine ampio: i punti lontani (tutto il comune) non la allargano e non si disegnano
        est = F.estensione(z.total_bounds, margine=0.30)
        if pts is not None:
            pts = pts.to_crs(4326) if pts.crs is not None and pts.crs.to_epsg() != 4326 else pts
            pts = pts[(pts.geometry.x >= est["x0"]) & (pts.geometry.x <= est["x1"]) & (pts.geometry.y >= est["y0"]) & (pts.geometry.y <= est["y1"])]
            pts = pts if len(pts) else None
    else:
        est = F.estensione(pts.total_bounds, margine=0.08)
    h, nomi = [], []
    if pts is not None:
        for cat, (nome, col) in CATEGORIE.items():
            sub = pts[pts["categoria"] == cat]
            if len(sub):
                h.append((Line2D([0], [0], marker="o", linestyle="", markerfacecolor=col, markeredgecolor="#222222", label=f"{nome} ({len(sub)})"), sub, col))
    L = F.Impaginazione(est, 1, titolo="Accessibilita e mobilita: punti per categoria", legende=[{"tipo": "voci", "nomi": [x[0].get_label() for x in h]}] if h else None,
                        nota="Bordo blu: zone di analisi. OpenStreetMap e incompleta: i punti sono un minimo noto.", dpi=dpi)
    ax = L.ax
    if z is not None:
        z.boundary.plot(ax=ax, color="#0057b8", linewidth=1.4, zorder=4)
    for hd, sub, col in h:
        ax.scatter(sub.geometry.x, sub.geometry.y, s=16, c=col, edgecolors="white" if basemap else "#222222", linewidths=0.4, zorder=5)
    F.limiti(ax, est)
    ok = F.sfondo(ax, est, basemap, basemap_source)
    if pts is None:
        ax.text(0.5, 0.5, "nessun punto di mobilita disponibile", transform=ax.transAxes, ha="center", va="center", fontsize=F.FS["legenda"],
                bbox=dict(facecolor="white", alpha=0.85, edgecolor="none", pad=3), zorder=30)
    if h:
        F.voci(L.legende[0], [x[0] for x in h])
    L.chiudi(ok, basemap_source)
    F.salva(L.fig, path, dpi, dict(tipo="mappa_punti", titolo="Accessibilita e mobilita: punti per categoria", legenda="punti", voci=[x[0].get_label() for x in h],
                                   pannelli=1, sfondo=basemap_source if basemap else None, sfondo_ok=ok))
    return Path(path)


def png_categorie(mob, zones, outdir, prefisso="poi", dpi=150, basemap=True, basemap_source="Esri.WorldImagery"):
    """Una mappa singola per categoria di CATEGORIE (fermate per modo, taxi, parcheggi, stalli, ricarica OSM e PUN): outdir/<prefisso>_<categoria>.png
    (edh_mappe_punti). Ritorna [dict(categoria, nome, n, png, testo)]: senza punti png e None e testo e la riga che sostituisce la mappa vuota.
    I punti sono quelli della mappa (mob['strati'], al massimo `tetto` per categoria, dichiarato nel piede)."""
    import edh_mappe_punti as MP
    st = mob.get("strati")
    tetto = st.attrs.get("tetto", TETTO_PUNTI_MAPPA) if st is not None else TETTO_PUNTI_MAPPA
    return MP.mappe_categorie(st, zones, CATEGORIE, outdir, prefisso=prefisso, gruppo="mobilita", nota=f"Al massimo {tetto} punti per categoria.",
                              dpi=dpi, basemap=basemap, basemap_source=basemap_source)


def add_section(doc, state, n, mob, zones=None, png_dir=None, basemap=True, basemap_source="Esri.WorldImagery", dpi=150):
    """Sezione «Accessibilita e mobilita» del report Word (richiamata da edh_report_layout.build_report con mobilita=...). mob: risultato di esegui()."""
    import edh_report as R
    from docx.shared import Pt
    tab, meta = mob["tab"], mob.get("meta", {})
    doc.add_heading(f"{n}. Accessibilita e mobilita", 1)
    doc.add_paragraph("Offerta di rete stradale, trasporto pubblico, taxi, sosta e ricarica elettrica per zona. Sono indicatori descrittivi dell'offerta: non misurano l'uso dei servizi "
                      "e non sono un dato sanitario. Con il modello di rischio a sotto-indici (predefinito del notebook) e il sotto-indice «accessibilita e mobilita» attivo, rete stradale e sosta "
                      "entrano nell'esposizione E e l'accesso a trasporto pubblico, ricarica e taxi nella vulnerabilita V come capacita inversa (pesi predefiniti 0,10 e 0,10, modificabili); "
                      "l'impermeabilizzazione resta solo in V. I pesi effettivi sono nella tabella dei pesi del rischio.")
    R._table(doc, tabella_report(tab), widths=[1.4, 2.2, 1.6, 1.9, 1.9, 1.4, 1.7, 1.6, 2.9], size=7)
    import edh_descrizioni as DD
    DD.aggiungi_elenco(doc, ["mob_" + k for k in ETICHETTE if k != "ricarica_fonte" or "ricarica_fonte" in tab.columns], "Che cosa misura ogni colonna e come leggerla:", dimensione=8)
    sv = sintesi_valori(tab)
    if len(sv):
        doc.add_paragraph("Valori di sintesi tra le zone (conteggi, distanze, accessibilita; n.d. escluso dalle statistiche):").runs[0].font.size = Pt(9)
        sv = sv.copy()
        sv["Zone con dato"] = sv["Zone con dato"].astype(int).astype(str)
        for col in ("Min", "Mediana", "Media", "Max"):
            sv[col] = sv[col].map(lambda x: _f(x, 1))
        R._table(doc, sv, widths=[7, 1.8, 2, 2, 2, 2], size=8)
    cc = conteggi_categorie(mob)
    if len(cc):
        doc.add_paragraph("Punti per categoria nella mappa (al massimo " + str(mob["strati"].attrs.get("tetto", TETTO_PUNTI_MAPPA)) + " per categoria):").runs[0].font.size = Pt(9)
        cc = cc.copy(); cc["Punti"] = cc["Punti"].astype(str)
        R._table(doc, cc, widths=[8, 2.5], size=8)
    if png_dir is not None or zones is not None:
        try:
            pm = mappa_png(mob, zones, Path(png_dir or ".") / "mobilita_poi.png", dpi=dpi, basemap=basemap, basemap_source=basemap_source)
        except Exception as ex:
            pm = None
            doc.add_paragraph(f"Mappa dei punti di mobilita non prodotta ({type(ex).__name__}: {ex}).").runs[0].font.size = Pt(9)
        if pm is not None:
            import edh_figure as F
            F.inserisci(doc, pm)
            R._caption(doc, state, "Punti di mobilita per categoria su sfondo satellitare Esri World Imagery; contorni blu: zone.")
        try:
            esiti = png_categorie(mob, zones, png_dir or ".", dpi=dpi, basemap=basemap, basemap_source=basemap_source)
            import edh_mappe_punti as MP
            MP.aggiungi_al_report(doc, state, esiti, introduzione="Mappe per categoria (la mappa sopra resta la panoramica; conteggi per zona nella legenda):")
        except Exception as ex:
            doc.add_paragraph(f"Mappe per categoria non prodotte ({type(ex).__name__}: {ex}).").runs[0].font.size = Pt(9)
    fonti = list(dict.fromkeys(meta.get("fonti", [])))
    if fonti:
        doc.add_paragraph("Fonti: " + "; ".join(fonti) + ".").runs[0].font.size = Pt(9)
    pn = meta.get("pun") or {}
    if pn.get("testo"):
        doc.add_paragraph("Punti di ricarica: " + str(pn["testo"]) + (f" (raccolta interrotta: {pn['interrotto']})" if pn.get("interrotto") else "") + ".").runs[0].font.size = Pt(9)
    for frase in testo_limiti(meta):
        doc.add_paragraph(frase).runs[0].font.size = Pt(9)
    if mob.get("strati") is not None and len(mob["strati"]):
        c = mob["strati"].groupby("categoria").size()
        doc.add_paragraph("Punti nella mappa interattiva (sezione 7c, gruppo Mobilita): " + ", ".join(f"{CATEGORIE.get(k, (k,))[0]} {v}" for k, v in c.items())
                          + f" (al massimo {mob['strati'].attrs.get('tetto', TETTO_PUNTI_MAPPA)} per categoria).").runs[0].font.size = Pt(9)
    return n
