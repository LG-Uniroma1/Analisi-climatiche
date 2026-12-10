# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Selezione dell'area di studio: indirizzo (Nominatim/OpenStreetMap), punto o area disegnati su mappa, GeoJSON incollato.

Si affianca ai due ingressi gia gestiti da edh_pipeline.prepare_zones (file .gpkg/.shp/.geojson e coordinate).
Tutti i percorsi producono un input accettato da prepare_zones: una tupla (lat, lon) per un punto singolo, altrimenti un GeoDataFrame EPSG:4326.

Regole del servizio pubblico Nominatim (https://operations.osmfoundation.org/policies/nominatim/): massimo 1 richiesta al secondo,
User-Agent che identifichi l'applicazione (quelli predefiniti delle librerie non sono ammessi), niente autocompletamento, cache dei risultati.
La mappa interattiva usa ipyleaflet con sfondi Esri (stradale o satellitare, a scelta con il pulsante sopra la mappa): i tile di OpenStreetMap non sono usati perche
il server pubblico li blocca ('Access blocked') quando manca il Referer. Il geocoding degli indirizzi resta su Nominatim (servizio diverso dai tile).
In Colab la mappa richiede output.enable_custom_widget_manager() ed e il punto meno collaudato (non provato in un browser reale);
il ripiego sempre valido e incollare un GeoJSON (zones_from_geojson).
"""
import hashlib
import json
import re
import time
import warnings
from pathlib import Path

import geopandas as gpd
from shapely.geometry import shape
from shapely.validation import make_valid

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
ESRI_STREET = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}"
ESRI_IMAGERY = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
ESRI_ATTRIBUTION = "Tiles (c) Esri"
BASEMAPS = {"stradale": ("Esri World Street Map", ESRI_STREET), "satellite": ("Esri World Imagery (satellitare)", ESRI_IMAGERY)}
_BAD_UA = re.compile(r"^(python-requests|python-urllib|urllib|curl|mozilla/5\.0\s*$)", re.I)
_last_call = [0.0]


def basemap_specs(basemap="stradale"):
    """Sfondi Esri disponibili: lista di dict(chiave, nome, url, attivo). basemap: 'stradale' | 'satellite'. ValueError se la chiave non esiste."""
    if basemap not in BASEMAPS:
        raise ValueError(f"basemap deve essere uno tra {list(BASEMAPS)}: ricevuto {basemap!r}")
    return [{"chiave": k, "nome": nm, "url": url, "attivo": k == basemap} for k, (nm, url) in BASEMAPS.items()]


def check_user_agent(ua):
    """Il servizio pubblico richiede un User-Agent che identifichi l'applicazione (e un contatto identificabile: e-mail o indirizzo web)."""
    ua = (ua or "").strip()
    if len(ua) < 8 or _BAD_UA.match(ua) or any(x in ua.lower() for x in ("tua@", "example", "inserisci")):
        raise ValueError("Indicare in USER_AGENT il nome dell'applicazione e un contatto identificabile, "
                         "per esempio 'analisi-climatiche/1.0 (nome.cognome@ente.it)' oppure 'analisi-climatiche/1.0 (+https://github.com/ente/progetto)': il servizio pubblico lo richiede")
    return ua


def geocode(query, user_agent, session=None, limit=5, countrycodes="it", cache_dir=None, min_interval=1.0, timeout=30,
            _sleep=time.sleep, _now=time.monotonic):
    """Candidati per un indirizzo o toponimo. Ritorna lista di dict(display_name, lat, lon, tipo, importance), ordinata come Nominatim.
    Rispetta 1 richiesta/s e salva le risposte in cache_dir (JSON) per non ripetere le stesse richieste."""
    q = (query or "").strip()
    if not q:
        raise ValueError("Indirizzo vuoto")
    ua = check_user_agent(user_agent)
    params = {"q": q, "format": "jsonv2", "limit": int(limit), "addressdetails": 1}
    if countrycodes:
        params["countrycodes"] = countrycodes
    cache_file = None
    if cache_dir is not None:
        key = hashlib.sha1(json.dumps(params, sort_keys=True).encode()).hexdigest()[:16]
        cache_file = Path(cache_dir) / "geocode" / f"{key}.json"
        if cache_file.exists():
            return json.loads(cache_file.read_text(encoding="utf-8"))
    import requests
    s = session or requests
    wait = min_interval - (_now() - _last_call[0])
    if wait > 0:
        _sleep(wait)
    r = s.get(NOMINATIM_URL, params=params, headers={"User-Agent": ua, "Accept-Language": "it"}, timeout=timeout)
    _last_call[0] = _now()
    if r.status_code != 200:
        raise RuntimeError(f"Nominatim ha risposto {r.status_code}")
    out = [{"display_name": it.get("display_name"), "lat": float(it["lat"]), "lon": float(it["lon"]),
            "tipo": it.get("type"), "importance": it.get("importance")} for it in r.json()]
    if not out:
        raise LookupError(f"Nessun risultato per '{q}': precisare indirizzo, civico e comune")
    if cache_file is not None:
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return out


def point_from_address(query, user_agent, pick=0, **kw):
    """(lat, lon, descrizione) del candidato numero 'pick' (0 = primo). Dato OpenStreetMap contributors (ODbL)."""
    cands = geocode(query, user_agent, **kw)
    if not 0 <= pick < len(cands):
        raise IndexError(f"pick={pick} fuori intervallo: {len(cands)} candidati")
    c = cands[pick]
    return c["lat"], c["lon"], c["display_name"]


def _iter_geoms(obj):
    t = obj.get("type")
    if t == "FeatureCollection":
        for f in obj.get("features", []):
            yield from _iter_geoms(f)
    elif t == "Feature":
        g = obj.get("geometry")
        if g:
            yield g, (obj.get("properties") or {}).get("name")
    elif t == "GeometryCollection":
        for g in obj.get("geometries", []):
            yield g, None
    elif t:
        yield obj, None


def zones_from_geojson(obj, name_prefix="Z"):
    """GeoJSON (dict o testo; Feature, FeatureCollection o geometria) -> GeoDataFrame EPSG:4326 con colonna 'name'.
    Ammessi punti e poligoni (anche multipoligoni); linee e altri tipi sono rifiutati. Geometrie non valide vengono riparate."""
    if isinstance(obj, (str, bytes)):
        try:
            obj = json.loads(obj)
        except ValueError as ex:
            raise ValueError(f"GeoJSON non valido: {ex}")
    if not isinstance(obj, dict):
        raise TypeError("Serve un dict GeoJSON o il suo testo")
    geoms, names = [], []
    for g, nm in _iter_geoms(obj):
        if g.get("type") not in ("Point", "Polygon", "MultiPolygon"):
            raise ValueError(f"Tipo di geometria non ammesso: {g.get('type')} (ammessi punti e poligoni)")
        geom = shape(g)
        if not geom.is_valid:
            geom = make_valid(geom)
            warnings.warn("Geometria non valida riparata")
        if geom.is_empty:
            continue
        geoms.append(geom)
        names.append(nm)
    if not geoms:
        raise ValueError("Nessuna geometria nel GeoJSON")
    for i, nm in enumerate(names):
        if not nm:
            names[i] = f"{name_prefix}{i + 1:02d}"
    if len(set(names)) != len(names):
        raise ValueError("Nomi di zona duplicati")
    gdf = gpd.GeoDataFrame({"name": names}, geometry=geoms, crs=4326)
    bounds = gdf.total_bounds
    if not (-180 <= bounds[0] <= 180 and -90 <= bounds[1] <= 90 and -180 <= bounds[2] <= 180 and -90 <= bounds[3] <= 90):
        raise ValueError("Coordinate fuori intervallo: il GeoJSON deve essere in longitudine/latitudine (EPSG:4326)")
    return gdf


def to_zones_input(gdf):
    """Un solo punto -> tupla (lat, lon), come le coordinate digitate; altrimenti il GeoDataFrame (per prepare_zones)."""
    if len(gdf) == 1 and gdf.geometry.iloc[0].geom_type == "Point":
        p = gdf.geometry.iloc[0]
        return (float(p.y), float(p.x))
    return gdf


def describe_aoi(zones):
    """Riepilogo da stampare prima di lanciare la pipeline: numero di zone, area totale, rettangolo di estensione."""
    z = zones.to_crs(zones.estimate_utm_crs())
    w, s, e, n = zones.to_crs(4326).total_bounds
    return {"zone": int(len(zones)), "area_km2": round(float(z.geometry.area.sum()) / 1e6, 3),
            "bbox_wgs84": (round(w, 5), round(s, 5), round(e, 5), round(n, 5))}


class AoiPicker:
    """Mappa interattiva (ipyleaflet, sfondi Esri) per marcare un punto o disegnare un poligono/rettangolo.
    basemap: sfondo iniziale, 'stradale' (Esri World Street Map) o 'satellite' (Esri World Imagery); il pulsante sopra la mappa permette di cambiarlo.
    Uso: p = AoiPicker(center=(41.89, 12.49), basemap='satellite'); display(p.show()); poi, dopo il disegno, p.zones() o p.zones_input().
    Se il disegno non arriva a Python (limite dei widget di Colab), usare zones_from_geojson con un GeoJSON incollato."""

    def __init__(self, center=(41.9, 12.5), zoom=12, height="520px", basemap="stradale"):
        basemap_specs(basemap)
        self.center, self.zoom, self.height, self.basemap = center, zoom, height, basemap
        self._control = None
        self._collected = []

    def show(self):
        try:
            from ipyleaflet import Map, DrawControl, TileLayer
            import ipywidgets as W
        except ImportError as ex:
            raise ImportError("ipyleaflet e ipywidgets non installati: pip install ipyleaflet ipywidgets, oppure usare zones_from_geojson") from ex
        try:
            from google.colab import output
            output.enable_custom_widget_manager()
        except Exception:
            pass
        layers = {s["chiave"]: TileLayer(url=s["url"], name=s["nome"], attribution=ESRI_ATTRIBUTION, max_zoom=19) for s in basemap_specs(self.basemap)}
        m = Map(center=tuple(self.center), zoom=self.zoom, layout={"height": self.height}, layers=(layers[self.basemap],))
        dc = DrawControl(marker={}, rectangle={"shapeOptions": {"color": "#d9480f"}},
                         polygon={"shapeOptions": {"color": "#d9480f"}}, polyline={}, circle={}, circlemarker={})
        dc.on_draw(self._on_draw)
        m.add(dc)
        try:
            import edh_scala_grafica as SG
            SG.scala_ipyleaflet(m)               # scala metrica in basso a sinistra (come le mappe folium e le pagine HTML)
        except Exception:
            pass
        self._control, self._map, self._layers, self._active = dc, m, layers, self.basemap
        scelta = W.ToggleButtons(options=[(nome, k) for k, (nome, _) in BASEMAPS.items()], value=self.basemap, description="Sfondo:")

        def _cambia(change):
            nuovo = change["new"]
            if nuovo == self._active:
                return
            vecchio_layer, nuovo_layer = self._layers[self._active], self._layers[nuovo]
            try:
                m.substitute(vecchio_layer, nuovo_layer)
            except AttributeError:
                m.remove(vecchio_layer)
                m.add(nuovo_layer)
            self._active = nuovo

        scelta.observe(_cambia, names="value")
        self._selector = scelta
        return W.VBox([scelta, m])

    def _on_draw(self, target, action, geo_json):
        if action == "created":
            self._collected.append(geo_json)

    def features(self):
        """Elementi disegnati: usa control.data se disponibile (riflette modifiche e cancellazioni), altrimenti quelli raccolti."""
        data = getattr(self._control, "data", None) if self._control is not None else None
        feats = list(data) if data else list(self._collected)
        return [f for f in feats if f and f.get("geometry")]

    def zones(self):
        feats = self.features()
        if not feats:
            raise ValueError("Nessuna forma disegnata: marcare un punto o disegnare un'area sulla mappa (e rieseguire questa cella)")
        return zones_from_geojson({"type": "FeatureCollection", "features": feats})

    def zones_input(self):
        return to_zones_input(self.zones())
