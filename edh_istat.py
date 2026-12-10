# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Dati censuari ISTAT 2021 automatici da un punto o da zone: servizi REST del Geoportale ISTAT + zip regionale delle basi territoriali.

Fonti e verifiche (eseguite dall'utente su servizi reali, 28/11/2026; questo modulo e i test sono invece verificati solo con sessioni finte):
- REST ArcGIS Server https://geoportale.istat.it/server/rest/services (query per punto/rettangolo sugli attributi);
  i layer sezioni e griglia NON restituiscono la geometria via REST (verificato con piu parametri).
- layer 12 (Regioni), 24 (Comuni) di btviewer/webcensus2021: attributi COD_REG/DEN_REG/PRO_COM/COMUNE/POP21 -> localizzazione.
- griglia 1 km, layer 3 di Griglia/GrigliaCensPop2021_1kmq_Ind: GRD_ID, TOT_P_2021, Y_GE65 (la geometria si ricostruisce da GRD_ID, EPSG:3035).
- sezioni: zip regionale R{NN}_21.zip (link letto dalla pagina ISTAT) con shapefile SHP/R{NN}_21_WGS84.shp e campo POP21.
Limiti da dichiarare: la quota 65+ e a scala di 1 km (cella), non di sezione; anno 2021; POP21 nullo in sezioni non residenziali.
"""
import json
import re
import time
import warnings
import zipfile
from pathlib import Path
from urllib.parse import urljoin

import numpy as np
import pandas as pd
import geopandas as gpd
import edh_cache_servizi as CS
import edh_margini as MG
import shapely
from shapely.geometry import box

ISTAT_PAGE = "https://www.istat.it/notizia/basi-territoriali-e-variabili-censuarie/"
REST = "https://geoportale.istat.it/server/rest/services"
LAYER_REGIONI = "btviewer/webcensus2021/MapServer/12"
LAYER_COMUNI = "btviewer/webcensus2021/MapServer/24"
LAYER_GRIGLIA = "Griglia/GrigliaCensPop2021_1kmq_Ind/MapServer/3"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; analisi-climatiche/1.0)"}
_GRD = re.compile(r"RES(\d+)mN(\d+)E(\d+)$")


def _get(url, params=None, session=None, retries=3, pause=2.0, timeout=90, stream=False):
    import requests
    s = session or requests
    last = None
    for attempt in range(retries):
        try:
            r = s.get(url, params=params, headers=HEADERS, timeout=timeout, stream=stream)
        except Exception as ex:
            last = str(ex)
        else:
            if r.status_code == 200:
                return r
            last = f"HTTP {r.status_code}"
            if r.status_code not in (429, 500, 502, 503, 504):
                break
        time.sleep(pause * (attempt + 1))
    raise RuntimeError(f"Richiesta non riuscita ({last}): {url}")


def rest_query(layer, params, session=None, max_pages=50, **kw):
    """Query a un layer ArcGIS; segue la paginazione se exceededTransferLimit. Ritorna la lista di attributi (dict)."""
    out, offset = [], 0
    for _ in range(max_pages):
        p = {"f": "json", "returnGeometry": "false", **params}
        if offset:
            p["resultOffset"] = offset
        d = _get(f"{REST}/{layer}/query", p, session, **kw).json()
        if "error" in d:
            raise RuntimeError(f"Servizio ISTAT ha risposto con errore: {d['error']}")
        feats = d.get("features", [])
        out += [f["attributes"] for f in feats]
        if not d.get("exceededTransferLimit") or not feats:
            return out
        offset += len(feats)
    raise RuntimeError("Troppe pagine di risultati: restringere l'area")


def _point_params(lat, lon, fields):
    return {"geometry": json.dumps({"x": float(lon), "y": float(lat), "spatialReference": {"wkid": 4326}}),
            "geometryType": "esriGeometryPoint", "inSR": 4326, "spatialRel": "esriSpatialRelIntersects", "outFields": fields}


def _env_params(west, south, east, north, fields):
    return {"geometry": json.dumps({"xmin": west, "ymin": south, "xmax": east, "ymax": north, "spatialReference": {"wkid": 4326}}),
            "geometryType": "esriGeometryEnvelope", "inSR": 4326, "spatialRel": "esriSpatialRelIntersects", "outFields": fields}


# ---------------------------------------------------------------- localizzazione
def locate_point(lat, lon, session=None, **kw):
    """Regione e comune (confini ISTAT 2021) del punto. Ritorna dict(cod_reg, regione, pro_com, comune, pop_comune_2021)."""
    reg = rest_query(LAYER_REGIONI, _point_params(lat, lon, "COD_REG,DEN_REG"), session, **kw)
    com = rest_query(LAYER_COMUNI, _point_params(lat, lon, "PRO_COM,COMUNE,POP21"), session, **kw)
    if not reg:
        raise RuntimeError("Il punto non cade in nessuna regione ISTAT (fuori dall'Italia?)")
    r, c = reg[0], (com[0] if com else {})
    return {"cod_reg": int(r["COD_REG"]), "regione": r.get("DEN_REG"), "pro_com": c.get("PRO_COM"),
            "comune": c.get("COMUNE"), "pop_comune_2021": c.get("POP21")}


# ---------------------------------------------------------------- griglia 1 km
def grid_polygons(grd_ids):
    """Poligoni EPSG:3035 dai codici GRD_ID (es. CRS3035RES1000mN2089000E4527000: angolo in basso a sinistra, lato in metri)."""
    geoms = []
    for g in grd_ids:
        m = _GRD.search(str(g))
        if not m:
            raise ValueError(f"GRD_ID non riconosciuto: {g}")
        res, n, e = (int(x) for x in m.groups())
        geoms.append(box(e, n, e + res, n + res))
    return geoms


def fetch_grid(zones, margin_km=None, session=None, **kw):
    """Celle della griglia 2021 (1 km) attorno alle zone, in EPSG:3035, con tot, ge65, quota65 (NaN se tot = 0)."""
    w, s, e, n = MG.bbox_wsen(zones, margin_km)   # None: MARGINE_RICERCA_KM
    rows = rest_query(LAYER_GRIGLIA, _env_params(w, s, e, n, "GRD_ID,CNTR_ID,TOT_P_2021,Y_GE65"), session, **kw)
    if not rows:
        raise RuntimeError("Nessuna cella della griglia ISTAT nell'area")
    df = pd.DataFrame(rows).drop_duplicates("GRD_ID")
    df["tot"] = pd.to_numeric(df["TOT_P_2021"], errors="coerce")
    df["ge65"] = pd.to_numeric(df["Y_GE65"], errors="coerce")
    df["quota65"] = (df["ge65"] / df["tot"]).where(df["tot"] > 0)
    g = gpd.GeoDataFrame(df[["GRD_ID", "CNTR_ID", "tot", "ge65", "quota65"]], geometry=grid_polygons(df["GRD_ID"]), crs=3035)
    g.attrs["fonte"] = "ISTAT griglia di popolazione 2021, 1 km"
    return g


# ---------------------------------------------------------------- sezioni (zip regionale)
def discover_region_zip(cod_reg, session=None, page=ISTAT_PAGE):
    """URL dello zip 2021 della regione, letto dalla pagina ISTAT (nome R{NN}_21.zip)."""
    nn = f"{int(cod_reg):02d}"
    html = _get(page, session=session).text
    for href in re.findall(r'href="([^"]+?\.zip)"', html, flags=re.I):
        if re.search(rf"/R{nn}_21\.zip$", href, flags=re.I):
            return urljoin(page, href)
    raise RuntimeError(f"Link R{nn}_21.zip non trovato nella pagina ISTAT (struttura cambiata?): scaricarlo a mano")


def _download(url, dest, session=None, chunk=1 << 20):
    dest = Path(dest)
    if CS.fresco(dest, "istat"):
        print(f"[cache] istat: da cache ({dest.name}), nessuna richiesta al servizio", flush=True)
        return dest
    try:
        r = _get(url, session=session, stream=True, timeout=600)
    except Exception as e:
        if dest.exists() and dest.stat().st_size > 0:      # scaduto o forzato, ma il servizio non risponde: meglio il file vecchio che niente
            warnings.warn(f"ISTAT non raggiungibile ({type(e).__name__}): uso il file in cache {dest.name}, piu vecchio della scadenza o con RISCARICA")
            return dest
        raise
    print(f"[cache] istat: da scaricare ({dest.name})", flush=True)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    n = 0
    with open(tmp, "wb") as f:
        for part in r.iter_content(chunk_size=chunk):
            if part:
                f.write(part)
                n += len(part)
    if n == 0:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"File vuoto da {url}")
    tmp.replace(dest)
    return dest


def load_sections(cod_reg, zones, cache_dir="/content/dati_aperti", session=None, url=None, margin_km=None):
    """Sezioni 2021 della regione che intersecano le zone (lettura con filtro per rettangolo), con POP21 e FAM21."""
    nn = f"{int(cod_reg):02d}"
    cache = Path(cache_dir) / "istat"
    zpath = _download(url or discover_region_zip(cod_reg, session), cache / f"R{nn}_21.zip", session)
    stem = f"SHP/R{nn}_21_WGS84"
    out = cache / f"R{nn}_21"
    with zipfile.ZipFile(zpath) as z:
        names = [n for n in z.namelist() if n.startswith(stem + ".")]
        if not any(n.endswith(".shp") for n in names):
            raise FileNotFoundError(f"{stem}.shp non presente nello zip: {z.namelist()[:10]}")
        for n in names:
            target = (out / n).resolve()
            if out.resolve() not in target.parents:
                raise ValueError(f"Percorso non sicuro nello zip: {n}")
        if not (out / (stem + ".shp")).exists():
            z.extractall(out, members=names)
    shp = out / (stem + ".shp")
    import pyogrio
    crs = pyogrio.read_info(shp)["crs"]
    minx, miny, maxx, maxy = zones.to_crs(crs).total_bounds
    margin_m = MG.metri(margin_km)   # None: MARGINE_RICERCA_KM
    g = gpd.read_file(shp, bbox=(minx - margin_m, miny - margin_m, maxx + margin_m, maxy + margin_m))
    if g.empty:
        raise ValueError("Nessuna sezione nell'area: regione sbagliata?")
    area = shapely.union_all(zones.to_crs(g.crs).geometry.values)
    g = g[g.geometry.intersects(area)].copy()
    if g.empty:
        raise ValueError("Nessuna sezione interseca le zone")
    g.attrs["fonte"] = f"ISTAT basi territoriali 2021, sezioni di censimento (R{nn}_21.zip)"
    return g


# ---------------------------------------------------------------- unione sezioni + griglia
def build_census(sections, grid, pop_col="POP21", fill_missing_pop=0.0, out_total="pop_tot", out_elderly="pop_65p"):
    """GeoDataFrame compatibile con enrich_zones_open: pop_tot = POP21 della sezione; pop_65p = pop_tot x quota 65+ della griglia 1 km,
    media delle celle che toccano la sezione pesata per area di sovrapposizione. Stima a scala di 1 km, non dato per sezione."""
    if pop_col not in sections.columns:
        raise KeyError(f"{pop_col} non e nelle sezioni: {list(sections.columns)[:15]}")
    g = sections.copy().reset_index(drop=True)
    g["_i"] = np.arange(len(g))
    pop = pd.to_numeric(g[pop_col], errors="coerce")
    n_null = int(pop.isna().sum())
    if fill_missing_pop is not None and n_null:
        warnings.warn(f"{n_null} sezioni con POP21 nullo (di norma non residenziali): poste a {fill_missing_pop}")
        pop = pop.fillna(fill_missing_pop)
    g[out_total] = pop
    gr = grid.to_crs(g.crs)[["quota65", "tot", "geometry"]].dropna(subset=["quota65"])
    ov = gpd.overlay(g[["_i", "geometry"]], gr, how="intersection", keep_geom_type=True)
    ov["a"] = ov.geometry.area
    ov = ov[ov["a"] > 0]
    w = ov.assign(wq=ov["a"] * ov["quota65"]).groupby("_i").agg(wq=("wq", "sum"), a=("a", "sum"))
    g["quota65"] = g["_i"].map(w["wq"] / w["a"])
    g["quota65_fonte"] = np.where(g["quota65"].notna(), "griglia 1 km", "media area")
    miss = g["quota65"].isna()
    if miss.any():
        tot = gr["tot"].sum()
        mean_q = float((gr["quota65"] * gr["tot"]).sum() / tot) if tot > 0 else np.nan
        warnings.warn(f"{int(miss.sum())} sezioni senza cella della griglia: uso la quota media dell'area ({mean_q:.3f})")
        g.loc[miss, "quota65"] = mean_q
    g[out_elderly] = g[out_total] * g["quota65"]
    zero = ~(shapely.area(g.geometry.values) > 0)
    if zero.any():
        g = g[~zero]
    g = g.drop(columns="_i")
    g.attrs["fonte"] = ("ISTAT censimento 2021: popolazione per sezione (basi territoriali) + quota 65+ dalla griglia 1 km; "
                        "pop_65p e una stima a scala di cella")
    return gpd.GeoDataFrame(g, geometry="geometry", crs=sections.crs)


# ---------------------------------------------------------------- orchestrazione
def fetch_istat(zones, point=None, cod_reg=None, cache_dir="/content/dati_aperti", session=None, zip_url=None, margin_km=None, **kw):
    """Recupera localizzazione, griglia, sezioni e le unisce. Ogni passo riporta il proprio stato; non solleva eccezioni.
    Ritorna dict(census, location, grid, sections, status)."""
    status, loc, grid, sections, census = {}, None, None, None, None
    if point is None:
        c = zones.to_crs(4326).geometry.union_all().centroid
        point = (c.y, c.x)
    if cod_reg is None:
        try:
            loc = locate_point(point[0], point[1], session, **kw)
            cod_reg = loc["cod_reg"]
            status["localizzazione"] = {"stato": "ok", "dettaglio": f"{loc['comune']} ({loc['regione']})", "fonte": "ISTAT REST 2021"}
        except Exception as ex:
            status["localizzazione"] = {"stato": "errore", "dettaglio": f"{type(ex).__name__}: {ex}"}
    else:
        status["localizzazione"] = {"stato": "ok", "dettaglio": f"cod_reg indicato: {cod_reg}"}
    try:
        grid = fetch_grid(zones, margin_km=margin_km, session=session, **kw)
        status["griglia"] = {"stato": "ok", "dettaglio": f"{len(grid)} celle", "fonte": grid.attrs["fonte"]}
    except Exception as ex:
        status["griglia"] = {"stato": "errore", "dettaglio": f"{type(ex).__name__}: {ex}"}
    if cod_reg is None:
        status["sezioni"] = {"stato": "non disponibile", "dettaglio": "regione sconosciuta: passare cod_reg=..."}
    else:
        try:
            sections = load_sections(cod_reg, zones, cache_dir, session, zip_url, margin_km=margin_km)
            status["sezioni"] = {"stato": "ok", "dettaglio": f"{len(sections)} sezioni", "fonte": sections.attrs["fonte"]}
        except Exception as ex:
            status["sezioni"] = {"stato": "errore", "dettaglio": f"{type(ex).__name__}: {ex}"}
    if sections is not None and grid is not None:
        try:
            census = build_census(sections, grid)
            status["censimento"] = {"stato": "ok", "fonte": census.attrs["fonte"],
                                    "dettaglio": {"pop_tot": float(census["pop_tot"].sum()), "pop_65p": round(float(census["pop_65p"].sum()), 1),
                                                  "sezioni_quota_da_media_area": int((census["quota65_fonte"] == "media area").sum())}}
        except Exception as ex:
            status["censimento"] = {"stato": "errore", "dettaglio": f"{type(ex).__name__}: {ex}"}
    else:
        status["censimento"] = {"stato": "non disponibile", "dettaglio": "servono sezioni e griglia"}
    return {"census": census, "location": loc, "grid": grid, "sections": sections, "status": status}
