# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Funzioni sensibili (scuole, ospedali, strutture per anziani) da Overture Maps Places, ripiego DOPO gli elenchi ufficiali e PRIMA di OSM.

Cosa fa: costruisce la query per il rettangolo delle zone (colonna bbox, senza scaricare il pianeta), la esegue con DuckDB su S3 (o con un lettore fornito, per i test),
assegna la categoria dai valori di taxonomy.hierarchy / taxonomy.primary / basic_category (la vecchia colonna categories e stata rimossa dallo schema v2.0.0, settembre 2026),
scarta i luoghi chiusi (operating_status = permanently_closed) e quelli con confidence sotto la soglia, ritaglia sulle zone e restituisce (GeoDataFrame, stato).
Lo stato e indipendente da quello delle altre fonti: stato (ok, vuoto, errore), conteggi per categoria, release, dati_al (data della release), scarti, fornitori (sources[].dataset) e note.
Gli scarti (chiusi, confidenza bassa, senza confidenza) sono contati solo sui luoghi che appartengono alle categorie richieste (n_righe_categoria), non su tutti i luoghi del rettangolo.
primarie_per_categoria mostra, per ogni categoria, quali valori di taxonomy.primary contiene il risultato: serve a decidere cosa escludere con exclude_primary
(insieme di valori di taxonomy.primary da togliere; i luoghi tolti sono contati in n_esclusi_per_primaria). Nessuna esclusione per categoria e applicata di default.
Scuole generiche: la categoria primaria school (non le specifiche: elementary_school, high_school, preschool ...) contiene anche accademie, corsi, comitati e uffici;
con generic_name_filter=True (predefinito) una school generica resta solo se il nome contiene una parola da scuola (SCHOOL_NAME_RE); le altre sono contate in n_generiche_scartate_per_nome.
Il filtro perde le scuole con nomi atipici (per esempio 'Columbus Academy'): disattivarlo con generic_name_filter=False. Le categorie specifiche non sono filtrate per nome.
drop_near toglie i punti entro una distanza dai punti di una fonte di riferimento della stessa categoria (per non contare due volte la stessa struttura).
Cosa NON fa: non scarica nulla senza duckdb e rete (Colab); non decide da solo cosa e un ospedale (vedi edh_salute: gli ospedali vengono dall'elenco del Ministero e Overture serve per la posizione).
Non verificato: i valori di categoria per le strutture per anziani (nursing_home non e comparso nei dati di Roma; retirement_home e assisted_living_facility si); l'elenco di parole di SCHOOL_NAME_RE e tarato
su un campione di nomi di Roma; la soglia di confidenza (0,5) e un segnaposto; la release predefinita di ripiego (2026-11-18.0) e quella letta nella documentazione il 29/11/2026.
Release: con release=\"auto\" (predefinito) l'ultima release si scopre all'esecuzione dal catalogo STAC ufficiale (https://stac.overturemaps.org/catalog.json, campo latest e un figlio per release:
metodo descritto in https://docs.overturemaps.org/getting-data/cloud-sources/), controllando che la release abbia il tema places; se il catalogo non risponde, si prova l'elenco anonimo dei prefissi
di s3://overturemaps-us-west-2/release/ (stessa regola); se anche questo fallisce si usa RELEASE_DEFAULT con un avviso. L'esito e in cache (servizio overture_release, 7 giorni).
Overture conserva le release pubbliche al massimo 60 giorni (due release mensili: https://docs.overturemaps.org/release-calendar/), quindi anche RELEASE_DEFAULT prima o poi sparisce dal bucket.
Con una release fissa (per la riproducibilita) non si sostituisce nulla: se non e nell'elenco delle release disponibili (le vecchie vengono rimosse dal bucket) l'avviso e chiaro e la query
decide (la cache puo ancora contenerne il risultato). Release, modo (auto, fissa, predefinita), metodo di scoperta e avvisi sono nello stato (release_*) e nel manifest.
Il tema buildings non e usato da questo modulo (gli edifici vengono da GlobalBuildingAtlas), quindi si controlla solo places.
Le coordinate vengono da bbox.xmin e bbox.ymin (float32, circa 0,1 m di risoluzione): per un punto coincidono con la posizione.
Rete (18/12/2026, edh_duckdb_rete): ogni lettura su S3 ha un tempo massimo (OVERTURE_TIMEOUT_S, 180 s: oltre, con.interrupt() da un altro thread e connessione chiusa), nuovi tentativi a blocchi
(OVERTURE_TENTATIVI = 3, attese OVERTURE_ATTESA_S = 10, 30, 60 s) solo per errori di rete, timeout o interruzione, con una connessione nuova e un messaggio a video; un errore di query o una release
inesistente non si ripete. Un rettangolo oltre OVERTURE_MAX_AREA_KM2 e diviso in tessere di una griglia fissa (0,25 gradi) con una cache per tessera: un nuovo tentativo riparte dalle mancanti.
Se tutti i tentativi falliscono: stato errore con il motivo (st['rete'], st['errore_rete']), nessuna eccezione, la pipeline usa i ripieghi (OpenStreetMap; ospedali: Ministero e OpenStreetMap per nome);
report e manifest lo dichiarano. Provato con lettori finti e, nella sandbox, con S3 reale; non provato un blocco reale su Colab.
Licenze: per fornitore (CDLA Permissive 2.0, Apache 2.0, CC0 1.0); il tema non contiene dati OSM, ma unire dati CDLA a OSM puo richiedere la licenza ODbL sul database derivato.
"""
import json
import re
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd

import edh_cache_servizi as CS
import edh_duckdb_rete as DR
import edh_facilities as FA
import edh_margini as MG

RELEASE_DEFAULT = "2026-11-18.0"                      # ripiego se la scoperta fallisce (letta nella documentazione il 29/11/2026)
RELEASE_AUTO = "auto"
STAC_URL = "https://stac.overturemaps.org/catalog.json"
STAC_RELEASE_URL = "https://stac.overturemaps.org/{release}/catalog.json"
S3_HTTP = "https://overturemaps-us-west-2.s3.amazonaws.com/"
SERVIZIO_RELEASE = "overture_release"
SCADENZA_RELEASE_GIORNI = 7
TIMEOUT_S = 20
CS.SCADENZE_GIORNI.setdefault(SERVIZIO_RELEASE, SCADENZA_RELEASE_GIORNI)
S3_URL = "s3://overturemaps-us-west-2/release/{release}/theme=places/type=place/*"
MIN_CONFIDENCE = 0.5
CATEGORY_TOKENS = {
    "scuola": ("school",),
    "ospedale": ("hospital",),
    "struttura_anziani": ("nursing_home", "assisted_living_facility", "retirement_home"),
}
GENERIC_SCHOOL_PRIMARY = {"school"}
SCHOOL_NAME_RE = re.compile(r"scuol|school|schule|szko|istitut|instituto|liceo|asilo|nido|comprensiv|elementar|infanzia|montessori|convitto|collegio"
                            r"|(?<![a-z])i\.\s?(?:c|i\.\s?s|p\.\s?s|t\.\s?[cip])\b|(?<![a-z])(?:ic|iis|iiss|ips|itc|iti)(?![a-z])", re.I)
_RELEASE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}\.\d+$")


def release_date(release):
    """'2026-11-18.0' -> '2026-11-18'. ValueError se il formato non e AAAA-MM-GG.N."""
    if not _RELEASE_RE.match(str(release)):
        raise ValueError(f"release non valida: {release!r} (atteso AAAA-MM-GG.N, per esempio {RELEASE_DEFAULT})")
    return str(release).split(".")[0]


def _chiave_release(release):
    """(data, progressivo) per ordinare le release: '2026-11-18.0' < '2026-11-18.1' < '2026-12-16.0'."""
    d, n = str(release).split(".")
    return d, int(n)


def http_get(url, timeout=TIMEOUT_S):
    """Testo di una pagina o di un elenco S3 anonimo (urllib, senza dipendenze). Solleva l'errore di rete."""
    rq = urllib.request.Request(url, headers={"User-Agent": "analisi-climatiche/overture-release"})
    with urllib.request.urlopen(rq, timeout=timeout) as r:
        return r.read().decode("utf-8")


def _release_da_href(href):
    m = re.search(r"/(\d{4}-\d{2}-\d{2}\.\d+)/catalog\.json$", str(href))
    return m.group(1) if m else None


def _scopri_stac(get):
    """Release dal catalogo STAC: (elenco ordinato dalla piu recente, release 'latest' dichiarata, release con il tema places)."""
    root = json.loads(get(STAC_URL))
    rel = {_release_da_href(l.get("href")) for l in root.get("links", []) if l.get("rel") == "child"}
    latest = root.get("latest")
    if isinstance(latest, str) and _RELEASE_RE.match(latest):
        rel.add(latest)
    rel.discard(None)
    elenco = sorted(rel, key=_chiave_release, reverse=True)
    if not elenco:
        raise ValueError("il catalogo STAC non elenca release")
    con_places, errori = [], []
    for r in elenco:        # dalla piu recente: ci si ferma alla prima con il tema places
        try:
            cat = json.loads(get(STAC_RELEASE_URL.format(release=r)))
        except Exception as ex:
            errori.append(f"{r}: {type(ex).__name__}")
            continue
        if any(l.get("rel") == "child" and re.search(r"/places/catalog\.json$", str(l.get("href"))) for l in cat.get("links", [])):
            con_places.append(r)
            break
    if not con_places:
        raise ValueError("nessuna release con il tema places nel catalogo STAC" + (f" ({'; '.join(errori)})" if errori else ""))
    return elenco, latest, con_places


def _prefissi_s3(get, prefisso):
    """Prefissi (sottocartelle) sotto un prefisso del bucket, con l'elenco anonimo (ListObjectsV2 con delimitatore '/'), seguendo le pagine."""
    out, token = [], None
    while True:
        url = f"{S3_HTTP}?list-type=2&prefix={prefisso}&delimiter=/" + (f"&continuation-token={urllib.parse.quote(token)}" if token else "")
        x = get(url)
        out += re.findall(r"<CommonPrefixes><Prefix>([^<]+)</Prefix></CommonPrefixes>", x)
        m = re.search(r"<NextContinuationToken>([^<]+)</NextContinuationToken>", x) if "<IsTruncated>true</IsTruncated>" in x else None
        if not m:
            return out
        token = m.group(1)


def _scopri_s3(get):
    """Release dall'elenco dei prefissi di release/ nel bucket: (elenco, None, release con il tema places)."""
    pre = _prefissi_s3(get, "release/")
    rel = {m.group(1) for p in pre for m in [re.fullmatch(r"release/(\d{4}-\d{2}-\d{2}\.\d+)/", p)] if m}
    elenco = sorted(rel, key=_chiave_release, reverse=True)
    if not elenco:
        raise ValueError("nessuna release nel bucket")
    for r in elenco:
        if f"release/{r}/theme=places/" in _prefissi_s3(get, f"release/{r}/"):
            return elenco, None, [r]
    raise ValueError("nessuna release con il tema places nel bucket")


def scopri_release(get=None):
    """Scopre le release disponibili: prima il catalogo STAC (metodo documentato), poi l'elenco anonimo del bucket S3.
    Ritorna dict: release (la piu recente con il tema places), disponibili (dalla piu recente), metodo (stac o s3), latest_dichiarata, avvisi (esiti dei metodi falliti), scoperta_il (data UTC).
    Solleva RuntimeError se nessun metodo funziona. get(url) -> testo e un gancio per i test (senza rete)."""
    get = get or http_get
    avvisi = []
    for nome, f in (("stac", _scopri_stac), ("s3", _scopri_s3)):
        try:
            elenco, latest, con = f(get)
            return {"release": con[0], "disponibili": elenco, "metodo": nome, "latest_dichiarata": latest, "avvisi": avvisi,
                    "scoperta_il": datetime.now(timezone.utc).strftime("%Y-%m-%d")}
        except Exception as ex:
            avvisi.append(f"scoperta della release con {nome} non riuscita ({type(ex).__name__}: {str(ex)[:120]})")
    raise RuntimeError("; ".join(avvisi))


def _scopri_con_cache(get, cache_dir, riscarica):
    """(info, da_cache): scoperta con cache di SCADENZA_RELEASE_GIORNI (servizio overture_release; modificabile con SCADENZE_SERVIZI_GIORNI)."""
    visto = {"rete": False}

    def scarica():
        visto["rete"] = True
        return scopri_release(get)
    info = CS.ottieni_json(SERVIZIO_RELEASE, "ultima", scarica, cache_dir=cache_dir, riscarica=riscarica, url=STAC_URL, stampa=False)
    return info, not visto["rete"]


def risolvi_release(release=RELEASE_AUTO, get=None, cache_dir=None, riscarica=None):
    """Decide quale release usare. release: 'auto' (ultima con il tema places) o una release fissa 'AAAA-MM-GG.N'.
    Ritorna dict: release (da usare), richiesta, modo (auto, fissa o predefinita = ripiego su RELEASE_DEFAULT), metodo (stac, s3 o None), da_cache, disponibili (o None), scoperta_il, avvisi (lista di testi).
    Non solleva eccezioni di rete: se la scoperta fallisce, con 'auto' si usa RELEASE_DEFAULT con un avviso; con una release fissa si usa quella (non verificata) con un avviso.
    ValueError se la release fissa non ha il formato AAAA-MM-GG.N."""
    rich = RELEASE_AUTO if release is None or str(release).strip().lower() in ("", RELEASE_AUTO) else str(release).strip()
    if rich != RELEASE_AUTO:
        release_date(rich)
    out = {"richiesta": rich, "metodo": None, "da_cache": False, "disponibili": None, "scoperta_il": None, "avvisi": []}
    try:
        info, da_cache = _scopri_con_cache(get, cache_dir, riscarica)
        if rich != RELEASE_AUTO and da_cache and rich not in info["disponibili"]:
            # la cache puo essere piu vecchia di una release appena pubblicata: una sola nuova scoperta prima di dichiarare che manca
            info, da_cache = _scopri_con_cache(get, cache_dir, True)
        out.update(metodo=info["metodo"], da_cache=da_cache, disponibili=list(info["disponibili"]), scoperta_il=info.get("scoperta_il"))
        out["avvisi"].extend(info.get("avvisi", []))
    except Exception as ex:
        if rich == RELEASE_AUTO:
            out.update(release=RELEASE_DEFAULT, modo="predefinita")
            out["avvisi"].append(f"ultima release di Overture non determinabile ({str(ex)[:200]}): uso la release predefinita {RELEASE_DEFAULT}, che potrebbe non essere la piu recente o essere stata rimossa dal bucket")
        else:
            out.update(release=rich, modo="fissa")
            out["avvisi"].append(f"elenco delle release di Overture non raggiungibile ({str(ex)[:200]}): la release fissa {rich} non e stata verificata")
        return out
    if rich == RELEASE_AUTO:
        out.update(release=info["release"], modo="auto")
    else:
        out.update(release=rich, modo="fissa")
        if rich not in out["disponibili"]:
            out["avvisi"].append(f"la release fissa {rich} non e tra quelle disponibili ({', '.join(out['disponibili'])}): Overture rimuove le release vecchie dal bucket (le conserva al massimo 60 giorni, cioe due release mensili), quindi i dati potrebbero non essere piu "
                                 f"scaricabili (resta valida solo una copia gia in cache); per usare l'ultima release imposta OVERTURE_RELEASE = \"auto\"")
    return out


def zones_bbox(zones, margin_km=None):
    """(ovest, sud, est, nord) in gradi del rettangolo delle zone con un margine in km (None: MARGINE_RICERCA_KM, edh_margini)."""
    margin_km = MG.risolvi(margin_km)
    z = zones.to_crs(zones.estimate_utm_crs())
    box = z.geometry.union_all().buffer(margin_km * 1000.0)
    w, s, e, n = gpd.GeoSeries([box], crs=z.crs).to_crs(4326).total_bounds
    return float(w), float(s), float(e), float(n)


def build_query(bbox, release=RELEASE_DEFAULT):
    """SQL DuckDB per i luoghi nel rettangolo; il filtro per confidenza e categoria e fatto in Python per poter contare gli scarti."""
    release_date(release)
    w, s, e, n = (float(v) for v in bbox)
    return (f"SELECT id, names.primary AS nome, basic_category, taxonomy.primary AS cat_primaria, taxonomy.hierarchy AS gerarchia, "
            f"confidence, operating_status, sources[1].dataset AS dataset, bbox.xmin AS lon, bbox.ymin AS lat "
            f"FROM read_parquet('{S3_URL.format(release=release)}') "
            f"WHERE bbox.xmin BETWEEN {w} AND {e} AND bbox.ymin BETWEEN {s} AND {n}")


def duckdb_reader(sql, **kw):
    """Esegue la query su S3 (regione us-west-2) con DuckDB: serve il pacchetto duckdb e la rete. Protezione comune (edh_duckdb_rete): connessione nuova a ogni tentativo,
    impostazioni httpfs (http_timeout, http_retries, http_retry_wait_ms, http_retry_backoff), watchdog con con.interrupt() oltre OVERTURE_TIMEOUT_S e nuovi tentativi
    a blocchi (OVERTURE_TENTATIVI, OVERTURE_ATTESA_S) solo per errori di rete, timeout e interruzione. kw: timeout_s, tentativi, attesa_s, sleep, registro, stampa."""
    return DR.esegui_sql(sql, regione=DR.REGIONE_OVERTURE, etichetta="Overture", **kw)


CONFIG = {"max_area_km2": 1500.0}     # oltre questa area del rettangolo la query e divisa in tessere (OVERTURE_MAX_AREA_KM2, Avanzate 5b)
PASSO_TESSERA_GRADI = 0.25           # lato della tessera (griglia fissa ancorata a 0 gradi): circa 28 x 21 km a 41 gradi di latitudine, 590 km2
KM_PER_GRADO = 111.32


def configura(max_area_km2=None):
    """Imposta l'area oltre la quale la query e divisa in tessere (km2). None = non cambia. Ritorna la configurazione."""
    if max_area_km2 is not None:
        CONFIG["max_area_km2"] = max(1.0, float(max_area_km2))
    return dict(CONFIG)


def area_bbox_km2(bbox):
    w, s, e, n = (float(v) for v in bbox)
    return abs(e - w) * KM_PER_GRADO * float(np.cos(np.radians((s + n) / 2.0))) * abs(n - s) * KM_PER_GRADO


def tessere_bbox(zones, bbox, margin_km=None, max_area_km2=None, passo=None):
    """Lista di rettangoli (w, s, e, n) di una griglia FISSA (passo in gradi, ancorata a 0) che toccano le zone allargate del margine, oppure None se il rettangolo
    `bbox` non supera max_area_km2 (una sola richiesta, stessa query e stessa chiave di cache di sempre). La griglia fissa fa riusare la cache di una tessera anche quando
    cambiano le zone; un nuovo tentativo dopo un fallimento riparte dalle tessere mancanti, non da zero."""
    lim = CONFIG["max_area_km2"] if max_area_km2 is None else float(max_area_km2)
    if area_bbox_km2(bbox) <= lim:
        return None
    p = float(passo or PASSO_TESSERA_GRADI)
    w, s, e, n = (float(v) for v in bbox)
    i0, i1, j0, j1 = int(np.floor(w / p)), int(np.floor(e / p)), int(np.floor(s / p)), int(np.floor(n / p))
    try:
        import edh_osm_tessere as OT
        zona = OT._zone_allargate(zones, MG.risolvi(margin_km))
    except Exception:
        zona = None
    from shapely.geometry import box as _box
    out = []
    for i in range(i0, i1 + 1):
        for j in range(j0, j1 + 1):
            t = (round(i * p, 6), round(j * p, 6), round((i + 1) * p, 6), round((j + 1) * p, 6))
            if zona is None or zona.intersects(_box(*t)):
                out.append(t)
    return out


def _tokens(row):
    t = set()
    h = row.get("gerarchia")
    if h is not None and not (isinstance(h, float) and np.isnan(h)):
        t.update(str(x) for x in list(h))
    for k in ("cat_primaria", "basic_category"):
        v = row.get(k)
        if isinstance(v, str) and v:
            t.add(v)
    return t


def fetch_places(zones, release=RELEASE_AUTO, margin_km=None, min_confidence=MIN_CONFIDENCE, categories=None, exclude_primary=None,
                 generic_name_filter=True, reader=None, oggi=None, cache_dir=None, riscarica=None, release_get=None, timeout_s=None, tentativi=None, attesa_s=None,
                 sleep=None, max_area_km2=None):
    """(GeoDataFrame categoria/nome/fonte_dato/confidence/cat_primaria in EPSG:4326 oppure None, stato). Un errore non solleva eccezioni: stato = errore con la nota.
    release: 'auto' (ultima release con il tema places, scoperta dal catalogo STAC con cache di 7 giorni; ripiego RELEASE_DEFAULT con avviso) oppure una release fissa 'AAAA-MM-GG.N'.
    Nello stato: release (usata), release_richiesta, release_modo (auto, fissa, predefinita), release_metodo (stac, s3), release_disponibili, release_avvisi (anche in note).
    release_get(url) -> testo: gancio per i test della scoperta (senza rete).
    Rete (edh_duckdb_rete): timeout_s (OVERTURE_TIMEOUT_S, 180 s), tentativi (OVERTURE_TENTATIVI, 3) e attesa_s (OVERTURE_ATTESA_S, 10/30/60 s), letti al momento della chiamata se None;
    anche un `reader` fornito e protetto (watchdog e nuovi tentativi). Rettangoli oltre max_area_km2 (OVERTURE_MAX_AREA_KM2) sono divisi in tessere con cache per tessera.
    Se tutti i tentativi falliscono: stato errore con il motivo, st['errore_rete'] = True, st['rete'] (tentativi) e nota sul ripiego (OpenStreetMap, Ministero): nessuna eccezione."""
    cats = dict(categories or CATEGORY_TOKENS)
    excl = set(exclude_primary or ())
    st = {"stato": "errore", "fonte": "Overture Maps Places", "release": None, "note": []}
    try:
        ris = risolvi_release(release, release_get, cache_dir, riscarica)
    except ValueError as ex:
        st["note"].append(f"{type(ex).__name__}: {ex}")
        return None, st
    release = ris["release"]
    st.update(fonte=f"Overture Maps Places {release}", release=release, release_richiesta=ris["richiesta"], release_modo=ris["modo"], release_metodo=ris["metodo"],
              release_da_cache=ris["da_cache"], release_scoperta_il=ris["scoperta_il"], release_disponibili=ris["disponibili"], release_avvisi=list(ris["avvisi"]))
    st["note"].extend(ris["avvisi"])
    try:
        st["dati_al"] = release_date(release)
        fr = FA.freshness(st["dati_al"], oggi)
        st.update({k: fr[k] for k in ("eta_giorni", "datata")})
        st["note"].extend(fr["note"])
        bbox = zones_bbox(zones, margin_km)
        tess = tessere_bbox(zones, bbox, margin_km, max_area_km2)
        cfg = DR.configurazione()
        rete = st["rete"] = {"timeout_s": float(cfg["timeout_s"] if timeout_s is None else timeout_s), "tentativi_max": int(cfg["tentativi"] if tentativi is None else tentativi),
                             "attesa_s": [float(a) for a in (cfg["attesa_s"] if attesa_s is None else attesa_s)], "richieste_rete": 0, "tentativi_totali": 0,
                             "richieste_con_riprova": 0, "ultimo_errore": None}
        opz = {k: v for k, v in (("timeout_s", timeout_s), ("tentativi", tentativi), ("attesa_s", attesa_s), ("sleep", sleep)) if v is not None}

        def leggi(sql_t):
            reg = {}
            try:
                return (duckdb_reader(sql_t, registro=reg, **opz) if reader is None
                        else DR.esegui_protetto(lambda ctx: reader(sql_t), etichetta="Overture", registro=reg, **opz))
            finally:
                rete["richieste_rete"] += 1
                rete["tentativi_totali"] += int(reg.get("tentativi_fatti", 1))
                rete["richieste_con_riprova"] += int(reg.get("tentativi_fatti", 1) > 1)
                err = [e for e in reg.get("esiti", []) if e.get("esito") not in (None, "ok")]
                if err:
                    rete["ultimo_errore"] = err[-1].get("motivo")

        if tess is None:
            sqls = [build_query(bbox, release)]
        else:
            sqls = [build_query(t, release) for t in tess]
            print(f"Overture: area di {area_bbox_km2(bbox):.0f} km2 oltre il limite di {CONFIG['max_area_km2'] if max_area_km2 is None else max_area_km2:g} km2 (OVERTURE_MAX_AREA_KM2): "
                  f"{len(sqls)} tessere, ognuna con la sua cache (un nuovo tentativo riparte dalle tessere mancanti)", flush=True)
        parti, n_cache = [], 0
        for i, sql in enumerate(sqls):
            scaricata = []

            def da_rete(sql=sql, scaricata=scaricata):
                scaricata.append(1)
                return leggi(sql)
            # cache del risultato della query (parquet) con scadenza del servizio 'overture': stessa richiesta = nessun accesso a S3
            parti.append(CS.ottieni_dataframe("overture", CS.chiave(sql), da_rete, cache_dir=cache_dir, riscarica=riscarica, url=S3_URL.format(release=release)))
            n_cache += int(not scaricata)
            if tess is not None and scaricata:
                print(f"Overture: tessera {i + 1} di {len(sqls)} scaricata", flush=True)
        if tess is None:
            df = parti[0]
        else:
            df = pd.concat([p for p in parti if len(p)], ignore_index=True) if any(len(p) for p in parti) else parti[0]
            n0 = len(df)
            df = df.drop_duplicates("id", ignore_index=True) if "id" in df.columns else df
            st["tessere"] = {"suddivisa": True, "n_tessere": len(sqls), "da_cache": n_cache, "da_rete": len(sqls) - n_cache, "lato_gradi": PASSO_TESSERA_GRADI,
                             "rettangolo_km2": round(area_bbox_km2(bbox)), "duplicati_scartati": int(n0 - len(df))}
        if rete["tentativi_totali"] > rete["richieste_rete"]:
            st["note"].append(f"Overture ha risposto dopo nuovi tentativi: {rete['tentativi_totali']} tentativi per {rete['richieste_rete']} richieste di rete (ultimo errore: {rete['ultimo_errore']})")
        st["n_righe_bbox"] = int(len(df))
        if len(df) == 0:
            st["stato"] = "vuoto"
            st["n"] = 0
            st["note"].append("nessun luogo nel rettangolo: non prova l'assenza di strutture")
            return None, st
        rows = df.to_dict("records")
        conf = pd.to_numeric(df["confidence"], errors="coerce")
        closed = df["operating_status"].astype(str).eq("permanently_closed").values
        low = (conf < min_confidence).fillna(False).values
        nan_conf = conf.isna().values
        found, esclusi = Counter(), Counter()
        keep, labels = [], []
        n_cat = n_chiusi = n_bassa = n_senza = n_gen = 0
        for i, r in enumerate(rows):
            tok = _tokens(r)
            lab = next((c for c, ts in cats.items() if tok & set(ts)), None)
            if lab is None:
                continue
            n_cat += 1
            n_senza += int(nan_conf[i])
            for ts in cats.values():
                for t in ts:
                    if t in tok:
                        found[t] += 1
            if closed[i]:
                n_chiusi += 1
                continue
            if low[i]:
                n_bassa += 1
                continue
            if r.get("cat_primaria") in excl:
                esclusi[r["cat_primaria"]] += 1
                continue
            if generic_name_filter and lab == "scuola" and r.get("cat_primaria") in GENERIC_SCHOOL_PRIMARY:
                nm = r.get("nome")
                if not (isinstance(nm, str) and SCHOOL_NAME_RE.search(nm)):
                    n_gen += 1
                    continue
            keep.append(i)
            labels.append(lab)
        st["n_righe_categoria"] = n_cat
        st["n_chiusi_scartati"] = n_chiusi
        st["n_confidenza_bassa_scartati"] = n_bassa
        st["n_senza_confidenza"] = n_senza
        st["n_esclusi_per_primaria"] = dict(esclusi)
        st["n_generiche_scartate_per_nome"] = n_gen
        if n_gen:
            st["note"].append(f"{n_gen} luoghi con categoria school generica scartati perche il nome non sembra quello di una scuola (generic_name_filter): possibili scuole con nome atipico perse")
        st["token_trovati"] = {t: int(found.get(t, 0)) for ts in cats.values() for t in ts}
        for t, k in st["token_trovati"].items():
            if k == 0:
                st["note"].append(f"nessun luogo con la categoria '{t}' nel rettangolo: se ti aspettavi risultati, controlla il nome nel CSV della tassonomia")
        sel = df.iloc[keep]
        g = gpd.GeoDataFrame({"categoria": labels, "nome": sel["nome"].astype(object).values,
                              "fonte_dato": [f"Overture Maps Places {release} ({d})" for d in sel["dataset"].astype(str)],
                              "confidence": pd.to_numeric(sel["confidence"], errors="coerce").values,
                              "cat_primaria": sel["cat_primaria"].astype(object).values,
                              "overture_id": sel["id"].astype(str).values},
                             geometry=gpd.points_from_xy(sel["lon"].astype(float).values, sel["lat"].astype(float).values), crs=4326)
        g = FA.clip_to_zones(g, zones, margin_km)
        st["fornitori"] = dict(Counter(g["fonte_dato"].str.extract(r"\((.*)\)$")[0].fillna("?"))) if len(g) else {}
        st["n"] = int(len(g))
        st["n_per_categoria"] = {c: int((g["categoria"] == c).sum()) for c in cats} if len(g) else {c: 0 for c in cats}
        st["primarie_per_categoria"] = ({c: {str(k): int(v) for k, v in g.loc[g["categoria"] == c, "cat_primaria"].value_counts().items()} for c in cats}
                                        if len(g) else {c: {} for c in cats})
        st["stato"] = "ok" if len(g) else "vuoto"
        if not len(g):
            st["note"].append("nessuna struttura nell'area dopo i filtri: non prova l'assenza")
        st["note"].append("licenza per fornitore (CDLA Permissive 2.0, Apache 2.0, CC0 1.0); unire a dati OSM puo richiedere la licenza ODbL sul database derivato")
        return (g if len(g) else None), st
    except Exception as ex:
        st["note"].append(f"{type(ex).__name__}: {ex}")
        if isinstance(ex, (DR.ErroreRete, DR.TimeoutRete)) or DR.classifica(ex)[0] == "rete":
            st["errore_rete"] = True
            st["note"].append("Overture non raggiungibile: la pipeline prosegue con le fonti di ripiego (scuole e strutture per anziani da OpenStreetMap, ospedali dall'elenco del Ministero e OpenStreetMap per nome); "
                              "le tessere gia scaricate restano in cache e un nuovo avvio riparte dalle mancanti")
        if ris["modo"] == "fissa":
            st["note"].append(f"con la release fissa {release} (OVERTURE_RELEASE): se e stata rimossa dal bucket usa \"auto\" o una release presente nell'elenco")
        return None, st


def drop_near(points, reference, radius_m=50.0):
    """Toglie i punti entro radius_m da un punto di reference della stessa categoria. Ritorna (punti rimasti, numero scartati)."""
    if points is None or len(points) == 0 or reference is None or len(reference) == 0:
        return points, 0
    from scipy.spatial import cKDTree
    crs = points.estimate_utm_crs()
    p, r = points.to_crs(crs), reference.to_crs(crs)
    drop = np.zeros(len(p), dtype=bool)
    for cat in p["categoria"].unique():
        ir = np.where(r["categoria"].values == cat)[0]
        ip = np.where(p["categoria"].values == cat)[0]
        if len(ir) == 0:
            continue
        tree = cKDTree(np.c_[r.geometry.x.values[ir], r.geometry.y.values[ir]])
        d, _ = tree.query(np.c_[p.geometry.x.values[ip], p.geometry.y.values[ip]])
        drop[ip[d <= radius_m]] = True
    return points[~drop].copy(), int(drop.sum())


def aggiungi_al_manifest(outdir, zones, name="pipeline_manifest.json"):
    """Aggiunge a pipeline_manifest.json la voce 'overture' (release usata, richiesta, modo auto, fissa o predefinita, metodo di scoperta, avvisi) letta da
    zones.attrs['funzioni_sensibili_stato']; le altre voci restano. Ritorna il percorso, oppure None se lo stato non ha una voce Overture con la release o manca la cartella."""
    stato = (getattr(zones, "attrs", None) or {}).get("funzioni_sensibili_stato")
    v = next((x for k, x in (stato or {}).items() if str(k).startswith("overture") and isinstance(x, dict) and x.get("release")), None) if isinstance(stato, dict) else None
    if v is None or not outdir:
        return None
    import edh_metadata as MD
    p = Path(outdir) / name
    data = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    info = {k: v.get(k) for k in ("fonte", "release", "release_richiesta", "release_modo", "release_metodo", "release_da_cache", "release_scoperta_il", "release_avvisi", "dati_al")}
    info["tema"] = "places"
    info["stato"] = v.get("stato")
    for k in ("rete", "tessere", "errore_rete"):          # tentativi di rete, tessere e motivo dell'errore (Overture non raggiungibile)
        if v.get(k) is not None:
            info[k] = v[k]
    if v.get("stato") == "errore":
        info["note"] = [str(x) for x in (v.get("note") or [])][-3:]
    info["fonti"] = sorted(k for k in stato if str(k).startswith("overture"))
    data["overture"] = MD.sanitize(info) if hasattr(MD, "sanitize") else info
    return MD.write_json_atomic(p, data)
