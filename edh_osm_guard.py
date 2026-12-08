"""Controllo delle richieste a OpenStreetMap (Overpass) del flusso delle funzioni sensibili: area massima, margine ridotto e cache su disco.

Problema: edh_open_data.osm_fetch scarica il rettangolo delle zone piu 0,01 gradi per lato (circa 1,1 km in latitudine e 0,8 km in longitudine), senza alcun limite sulla
dimensione e senza cache: con zone sparse il rettangolo puo coprire una citta intera e ogni riesecuzione ripete la richiesta al servizio pubblico Overpass. Le strutture
contano solo se cadono nelle zone (i duplicati tra fonti si riconoscono entro 50 m): un margine di circa 330 m basta per gli elementi a cavallo del bordo (di cui Overpass
restituisce il centro).
apply() sostituisce edh_open_data.osm_fetch con una versione che (1) usa il margine ridotto (MARGIN_DEG, modificabile), (2) rifiuta, prima di ogni richiesta, un rettangolo
piu grande di max_area_km2 con un errore che indica area e come ridurla, (3) avvisa se il rettangolo e molto piu grande delle zone (zone sparse), (4) salva la risposta in
cache_dir/osm (JSON) e la riusa entro max_age_days senza contattare Overpass. Gli altri argomenti (urls, retries, timeout, session, pause) passano all'originale.
Cosa NON fa: non divide una richiesta troppo grande in piu rettangoli (va ridotta l'area o lanciata per gruppi di zone); il margine ridotto puo perdere un elemento il cui centro
cade a piu di circa 330 m dalle zone, che comunque non sarebbe contato; la cache non si accorge di modifiche successive di OSM prima della scadenza. Provato solo con una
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

MARGIN_DEG = 0.003         # circa 330 m in latitudine, 250 m in longitudine a 42 gradi di latitudine
MAX_AREA_KM2 = 1000.0      # rettangolo massimo (circa 32 x 32 km); sopra questo valore la richiesta e rifiutata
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


def make_guarded(orig, cache_dir=None, max_area_km2=MAX_AREA_KM2, margin_deg=MARGIN_DEG, max_age_days=None, default_categories=None):
    """Versione controllata di una funzione osm_fetch(zones, categories=None, margin_deg=..., **kw). default_categories: funzione senza argomenti con le categorie usate se None."""

    def guarded(zones, categories=None, margin_deg=margin_deg, **kw):
        w, s, e, n = (float(v) for v in zones.to_crs(4326).total_bounds)
        bbox = (s - margin_deg, w - margin_deg, n + margin_deg, e + margin_deg)
        area = bbox_area_km2(*bbox)
        if area > max_area_km2:
            raise RuntimeError(f"Rettangolo OpenStreetMap di {area:.0f} km2 (> {max_area_km2:.0f} km2): troppo grande rispetto alle zone. "
                               "Riduci l'area, esegui per gruppi di zone vicine oppure alza max_area_km2 sapendo che Overpass pubblico puo rifiutare o rallentare.")
        za = _zones_area_km2(zones)
        if za == za and za > 0 and area / za > WARN_RATIO:
            warnings.warn(f"Il rettangolo OpenStreetMap ({area:.0f} km2) e {area / za:.0f} volte l'area delle zone ({za:.1f} km2): zone sparse? "
                          "Si scaricano anche le strutture tra le zone, che non vengono contate.")
        cats = categories if categories is not None else (default_categories() if default_categories else None)
        cache_file = Path(cache_dir) / "osm" / f"overpass_{_key(bbox, cats)}.json" if cache_dir is not None else None
        if cache_file is not None and cache_file.exists() and not CS.RISCARICA:
            g = _load_cache(cache_file, max_age_days if max_age_days is not None else (CS.scadenza("overpass") or MAX_AGE_DAYS))
            if g is not None:
                print("[cache] overpass: da cache, nessuna richiesta al servizio", flush=True)
                return g
        g = orig(zones, categories=categories, margin_deg=margin_deg, **kw)
        g.attrs["rettangolo_km2"] = round(area, 1)
        if cache_file is not None:
            try:
                _save_cache(cache_file, g)
            except Exception as ex:
                warnings.warn(f"Cache OpenStreetMap non salvata: {ex}")
        return g

    return guarded


def apply(cache_dir=None, **kw):
    """Sostituisce edh_open_data.osm_fetch con la versione controllata (richiamabile piu volte: parte sempre dall'originale)."""
    import edh_open_data as O
    _ORIGINAL.setdefault("osm_fetch", O.osm_fetch)
    O.osm_fetch = make_guarded(_ORIGINAL["osm_fetch"], cache_dir=cache_dir, default_categories=lambda: getattr(O, "SENSITIVE_TAGS", None), **kw)
    return True


def restore():
    """Ripristina edh_open_data.osm_fetch originale."""
    if "osm_fetch" in _ORIGINAL and "edh_open_data" in sys.modules:
        sys.modules["edh_open_data"].osm_fetch = _ORIGINAL.pop("osm_fetch")
    return True
