# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Controllo delle richieste a OpenStreetMap (Overpass) del flusso delle funzioni sensibili: area massima, margine ridotto e cache su disco.

Problema: senza controlli, osm_fetch scaricava il rettangolo delle zone piu un margine, senza limite sulla dimensione e senza cache: con zone sparse il rettangolo puo
coprire una citta intera e ogni riesecuzione ripete la richiesta al servizio pubblico Overpass. Dal 10/12/2026 il margine non e piu proprio di questo modulo ma e quello
unico di tutte le ricerche (edh_margini.MARGINE_RICERCA_KM, 1 km: le strutture contano solo se cadono nelle zone, il margine serve per gli elementi a cavallo del bordo e per
i duplicati tra fonti, entro 50 m).
apply() sostituisce edh_open_data.osm_fetch con una versione che (1) usa il margine unico (margin_km, modificabile), (2) se il rettangolo supera max_area_km2 lo divide in tessere
(edh_osm_tessere: griglia fissa, lato al massimo 15 km, solo le tessere che toccano le zone allargate del margine, al massimo max_tessere interrogate, pausa tra le richieste di
rete, cache per tessera e per elenco di categorie, risultati uniti senza duplicati per id OSM, tessera fallita = esito parziale dichiarato in g.attrs['tessere']), (3) avvisa se il
rettangolo singolo e molto piu grande delle zone (zone sparse), (4) salva la risposta in cache_dir/osm (JSON) e la riusa entro max_age_days senza contattare Overpass. Gli altri
argomenti (urls, retries, timeout, session, pause) passano all'originale. Fino al 14/12/2026 un rettangolo oltre il limite era rifiutato con un errore che fermava la pipeline.
OSM_MAX_AREA_KM2 e ora il limite per richiesta (per tessera); il tetto di tessere e OSM_MAX_TESSERE.
Cosa NON fa: un elemento il cui centro cade oltre il margine non e scaricato (non sarebbe comunque contato); la cache non si accorge di modifiche successive di OSM prima della scadenza;
oltre il tetto di tessere i conteggi OSM sono sottostimati (dichiarato). Provato solo con una
funzione finta al posto di Overpass, non con il servizio reale.
"""
import hashlib
import json
import math
import sys
import warnings
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import pandas as pd

import edh_cache_servizi as CS
import edh_margini as MG
import edh_osm_tessere as OT

MAX_AREA_KM2 = 1000.0      # rettangolo massimo di una richiesta (circa 32 x 32 km); sopra questo valore il rettangolo e diviso in tessere
MAX_TESSERE = OT.MAX_TESSERE   # tetto di tessere interrogate (OSM_MAX_TESSERE)
CONFIG = {"max_area_km2": MAX_AREA_KM2, "max_tessere": MAX_TESSERE, "pausa_s": OT.PAUSA_S}   # valori in vigore, impostati da apply(): li usa anche edh_osm_nome (ospedali per nome)
WARN_RATIO = 50.0          # avviso se il rettangolo e piu di 50 volte l'area delle zone
MAX_AGE_DAYS = 30
_ORIGINAL = {}


def bbox_area_km2(south, west, north, east):
    """Area approssimata (km2) di un rettangolo in gradi."""
    lat = math.radians((south + north) / 2.0)
    return abs(north - south) * 111.32 * abs(east - west) * 111.32 * math.cos(lat)


def _zones_area_km2(zones):
    try:
        z = zones.to_crs(zones.estimate_utm_crs())
        return float(z.geometry.union_all().area) / 1e6
    except Exception:
        return float("nan")


def _key(bbox, categories):
    payload = [[round(float(v), 5) for v in bbox], json.dumps(categories, sort_keys=True, default=str)]
    return hashlib.sha1(json.dumps(payload).encode()).hexdigest()[:16]


def _load_cache(path, max_age_days):
    try:
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        t = datetime.fromisoformat(d["scaricato_utc"])
        if t.tzinfo is None:
            t = t.replace(tzinfo=timezone.utc)
        if (datetime.now(timezone.utc) - t).total_seconds() > max_age_days * 86400:
            return None
        rows = d["rows"]
        if rows:
            df = pd.DataFrame(rows)
            g = gpd.GeoDataFrame(df[["categoria", "osm_id", "nome"]], geometry=gpd.points_from_xy(df["lon"], df["lat"]), crs=4326)
        else:
            g = gpd.GeoDataFrame({"categoria": [], "osm_id": [], "nome": []}, geometry=[], crs=4326)
        g.attrs.update(d.get("attrs", {}))
        g.attrs["da_cache"] = True
        return g
    except Exception:
        return None


def _save_cache(path, g):
    # pandas 3: il nome mancante e nan e json.dumps scriverebbe NaN (JSON non valido): si salva null
    rows = [] if len(g) == 0 else [dict(categoria=c, osm_id=i, nome=(None if pd.isna(n) else n), lat=float(p.y), lon=float(p.x))
                                   for c, i, n, p in zip(g["categoria"], g["osm_id"], g["nome"], g.geometry)]
    attrs = {k: v for k, v in g.attrs.items() if isinstance(v, (str, int, float, type(None)))}
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps({"scaricato_utc": attrs.get("scaricato_utc") or datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                      "attrs": attrs, "rows": rows}, ensure_ascii=False), encoding="utf-8")


def _tessera_a_zone(bbox):
    """GeoDataFrame con il solo rettangolo della tessera: l'originale lo usa con margine 0 (stesso riquadro)."""
    from shapely.geometry import box
    s_, w, n, e = bbox
    return gpd.GeoDataFrame({"zone_id": ["tessera"]}, geometry=[box(w, s_, e, n)], crs=4326)


def unisci(parti):
    """Unisce i GeoDataFrame delle tessere eliminando i duplicati per id OSM (un elemento puo stare in piu tessere)."""
    parti = [g for g in parti if g is not None]
    if not parti:
        return gpd.GeoDataFrame({"categoria": [], "osm_id": [], "nome": []}, geometry=[], crs=4326)
    piene = [g for g in parti if len(g)]
    if piene:
        g = gpd.GeoDataFrame(pd.concat(piene, ignore_index=True), crs=4326).drop_duplicates(subset="osm_id", keep="first").reset_index(drop=True)
    else:
        g = parti[0].iloc[0:0].copy()
    basi = [x.attrs.get("osm_base") for x in parti if x.attrs.get("osm_base")]
    date = [x.attrs.get("scaricato_utc") for x in parti if x.attrs.get("scaricato_utc")]
    g.attrs["osm_base"] = max(basi) if basi else None
    g.attrs["scaricato_utc"] = max(date) if date else None
    g.attrs["fonte"] = "OpenStreetMap contributors (ODbL), via Overpass API"
    return g


def configura(max_area_km2=None, max_tessere=None, pausa_s=None):
    """Imposta i valori in vigore (CONFIG) senza rifare apply(): sono letti a ogni chiamata. La cella Avanzate 2 li passa qui con edh_config.applica."""
    if max_area_km2 is not None:
        CONFIG["max_area_km2"] = float(max_area_km2)
    if max_tessere is not None:
        CONFIG["max_tessere"] = int(max_tessere)
    if pausa_s is not None:
        CONFIG["pausa_s"] = float(pausa_s)
    return dict(CONFIG)


def _in_vigore(max_area_km2, max_tessere, pausa_s):
    return (float(CONFIG["max_area_km2"] if max_area_km2 is None else max_area_km2), int(CONFIG["max_tessere"] if max_tessere is None else max_tessere),
            float(CONFIG["pausa_s"] if pausa_s is None else pausa_s))


def make_guarded(orig, cache_dir=None, max_area_km2=None, margin_km=None, max_age_days=None, default_categories=None, max_tessere=None, pausa_s=None, sleep=None):
    """Versione controllata di una funzione osm_fetch(zones, categories=None, margin_km=..., **kw). default_categories: funzione senza argomenti con le categorie usate se None.
    Rettangolo entro max_area_km2: una richiesta (cache come prima). Oltre: tessere (vedi il docstring del modulo). sleep: per i test (default time.sleep).
    max_area_km2, max_tessere, pausa_s: None (predefinito) = valore in vigore in CONFIG AL MOMENTO DELLA CHIAMATA (lo aggiorna configura(), chiamata dalla cella Avanzate 2:
    cambiare il campo e rieseguire solo quella cella basta); un valore passato qui e fisso per questa funzione."""

    def _da_cache_o_rete(zone_o_tessera, bbox, cats, categories, kw, margin, area):
        """(GeoDataFrame, da_rete) per un rettangolo: cache su disco oppure l'originale. cats: categorie della chiave di cache; categories: quelle passate all'originale."""
        cache_file = Path(cache_dir) / "osm" / f"overpass_{_key(bbox, cats)}.json" if cache_dir is not None else None
        if cache_file is not None and cache_file.exists() and not CS.RISCARICA:
            g = _load_cache(cache_file, max_age_days if max_age_days is not None else (CS.scadenza("overpass") or MAX_AGE_DAYS))
            if g is not None:
                return g, False
        g = orig(zone_o_tessera, categories=categories, margin_km=margin, **kw)
        g.attrs["rettangolo_km2"] = round(area, 1)
        if cache_file is not None:
            try:
                _save_cache(cache_file, g)
            except Exception as ex:
                warnings.warn(f"Cache OpenStreetMap non salvata: {ex}")
        return g, True

    def guarded(zones, categories=None, margin_km=margin_km, **kw):
        lim, tetto, pausa = _in_vigore(max_area_km2, max_tessere, pausa_s)
        bbox = MG.bbox_swne(zones, margin_km)   # margin_km None: MARGINE_RICERCA_KM
        area = bbox_area_km2(*bbox)
        cats = categories if categories is not None else (default_categories() if default_categories else None)
        if area > lim:
            return _a_tessere(zones, bbox, area, cats, categories, margin_km, kw, lim, tetto, pausa)
        za = _zones_area_km2(zones)
        if za == za and za > 0 and area / za > WARN_RATIO:
            warnings.warn(f"Il rettangolo OpenStreetMap ({area:.0f} km2) e {area / za:.0f} volte l'area delle zone ({za:.1f} km2): zone sparse? "
                          "Si scaricano anche le strutture tra le zone, che non vengono contate.")
        g, da_rete = _da_cache_o_rete(zones, bbox, cats, categories, dict(kw), margin_km, area)
        if not da_rete:
            print("[cache] overpass: da cache, nessuna richiesta al servizio", flush=True)
        return g

    def _a_tessere(zones, bbox, area, cats, categories, margin_km, kw, lim, tetto, pausa):
        p = OT.piano(zones, bbox, MG.risolvi(margin_km), lim, tetto)
        in_cache = 0
        if cache_dir is not None and not CS.RISCARICA:
            in_cache = sum(1 for t in p["tessere"] if (Path(cache_dir) / "osm" / f"overpass_{_key(t['bbox_swne'], cats)}.json").exists())
        print(f"Rettangolo OpenStreetMap di {area:.0f} km2 (> {lim:.0f} km2): " + OT.avviso_iniziale(p, in_cache, pausa), flush=True)
        for a in p["avvisi"]:
            warnings.warn(a)
        parti = []

        def una(b):
            g, da_rete = _da_cache_o_rete(_tessera_a_zone(b), b, cats, categories, dict(kw), 0.0, OT.area_km2(b))
            parti.append(g)
            return len(g), da_rete

        _, riep = OT.esegui(p, una, pausa=pausa, sleep=sleep or __import__("time").sleep)
        g = unisci(parti)
        riep["rettangolo_km2"] = round(area, 1)
        riep["elementi"] = int(len(g))
        riep["elementi_duplicati_scartati"] = int(sum(len(x) for x in parti) - len(g))
        g.attrs["rettangolo_km2"] = round(area, 1)
        g.attrs["tessere"] = riep
        g.attrs["da_cache"] = riep["tessere_da_rete"] == 0 and riep["tessere_ottenute"] > 0
        for a in riep["avvisi"]:
            if a not in p["avvisi"]:
                warnings.warn(a)
        if riep["tessere_ottenute"] == 0:
            warnings.warn("OpenStreetMap non ottenuto: nessuna tessera risposta. Il risultato e vuoto ma NON prova l'assenza di strutture.")
        return g

    return guarded


def apply(cache_dir=None, **kw):
    """Sostituisce edh_open_data.osm_fetch con la versione controllata (richiamabile piu volte: parte sempre dall'originale)."""
    import edh_open_data as O
    _ORIGINAL.setdefault("osm_fetch", O.osm_fetch)
    cfg = {k: kw.pop(k) for k in ("max_area_km2", "max_tessere", "pausa_s") if k in kw}
    configura(**cfg)    # limiti letti a ogni chiamata: non restano congelati al momento di apply()
    O.osm_fetch = make_guarded(_ORIGINAL["osm_fetch"], cache_dir=cache_dir, default_categories=lambda: getattr(O, "SENSITIVE_TAGS", None), **kw)
    return True


def sezione_manifest(zones):
    """Voce 'osm_tessere' del manifest: per la ricerca OSM delle funzioni sensibili e per quella degli ospedali per nome, se il riquadro e stato diviso in tessere:
    tessere interrogate, da cache e da rete, mancanti (con il motivo) e se l'esito e parziale. None se nessun riquadro e stato diviso."""
    at = getattr(zones, "attrs", None) or {}
    st = at.get("funzioni_sensibili_stato") if isinstance(at.get("funzioni_sensibili_stato"), dict) else {}
    nome = ((((st.get("ospedali_ministero") or {}).get("osm_per_nome") or {}).get("overpass")) or {}).get("tessere")
    voci = {"funzioni_sensibili": at.get("osm_tessere") if isinstance(at.get("osm_tessere"), dict) else None, "ospedali_per_nome": nome if isinstance(nome, dict) else None}
    voci = {k: v for k, v in voci.items() if v}
    if not voci:
        return None
    voci["parziale"] = any(bool(v.get("parziale")) for v in voci.values() if isinstance(v, dict))
    voci["limite_area_km2_per_richiesta"] = CONFIG["max_area_km2"]
    voci["tetto_tessere"] = CONFIG["max_tessere"]
    return voci


def aggiungi_al_manifest(outdir, zones, name="pipeline_manifest.json"):
    """Aggiunge a pipeline_manifest.json la voce 'osm_tessere' (sezione_manifest); le altre voci restano. None se non c'e niente da scrivere."""
    sez = sezione_manifest(zones)
    if not sez or not outdir:
        return None
    import edh_metadata as MD
    p = Path(outdir) / name
    data = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    data["osm_tessere"] = MD.sanitize(sez)
    return MD.write_json_atomic(p, data)


def restore():
    """Ripristina edh_open_data.osm_fetch originale."""
    if "osm_fetch" in _ORIGINAL and "edh_open_data" in sys.modules:
        sys.modules["edh_open_data"].osm_fetch = _ORIGINAL.pop("osm_fetch")
    return True
