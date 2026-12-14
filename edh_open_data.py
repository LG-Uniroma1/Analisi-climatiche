# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Acquisizione e preparazione di dati aperti per i campi socio-economici di edh_socio / edh_pipeline.

Fonti gestite:
- ISTAT: sezioni di censimento (shapefile) + variabili censuarie (csv/xls) -> conteggi per zona (join_census).
- Raster (Copernicus HRL Imperviousness / Tree Cover Density, ISPRA consumo di suolo) gia scaricati -> load_raster.
- OpenStreetMap via Overpass API -> funzioni sensibili (osm_fetch), con ripiego dichiarato.

Cosa NON fa, volutamente:
- non conosce i nomi delle colonne ISTAT: vanno indicati dall'utente (usare list_columns per vederli);
- non scarica i raster Copernicus (richiedono account e accettazione della licenza): vanno scaricati a mano;
- non assume nodata dei raster non verificati: li si indica in nodata_codes, in piu raster_zonal_mean scarta i valori fuori da valid_range.
Le fonti ufficiali per scuole/ospedali/RSA vanno passate a parte (sensitive_official): qui c'e solo OSM.
"""
import time
import warnings
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import geopandas as gpd
import shapely

import edh_margini as MG

OVERPASS_URLS = ("https://overpass-api.de/api/interpreter",)

# categoria -> elenco di (chiave, valore) OSM. Modificabile dall'utente: la scelta dei tag e una scelta metodologica.
SENSITIVE_TAGS = {
    "scuola": [("amenity", "school"), ("amenity", "kindergarten")],
    "ospedale": [("amenity", "hospital"), ("amenity", "clinic")],
    "struttura_anziani": [("social_facility", "nursing_home"), ("social_facility", "assisted_living"),
                          ("amenity", "nursing_home")],
}


# ---------------------------------------------------------------- file
def download_file(url, dest, overwrite=False, timeout=300, headers=None, session=None, chunk=1 << 20):
    """Scarica un file (URL copiato dalla pagina della fonte) in dest; se esiste gia non lo riscarica."""
    dest = Path(dest)
    if dest.exists() and dest.stat().st_size > 0 and not overwrite:
        return dest
    import requests
    s = session or requests
    r = s.get(url, stream=True, timeout=timeout, headers=headers or {})
    if r.status_code != 200:
        raise RuntimeError(f"Download non riuscito ({r.status_code}) per {url}")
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
        raise RuntimeError(f"File vuoto scaricato da {url}")
    tmp.replace(dest)
    return dest


def extract_zip(zip_path, outdir):
    """Estrae uno zip e ritorna i percorsi dei file estratti (rifiuta percorsi che escono da outdir)."""
    outdir = Path(outdir).resolve()
    outdir.mkdir(parents=True, exist_ok=True)
    files = []
    with zipfile.ZipFile(zip_path) as z:
        for info in z.infolist():
            target = (outdir / info.filename).resolve()
            if outdir not in target.parents and target != outdir:
                raise ValueError(f"Percorso non sicuro nello zip: {info.filename}")
        z.extractall(outdir)
        files = [outdir / i.filename for i in z.infolist() if not i.is_dir()]
    return files


def find_files(root, suffixes):
    suf = tuple(s.lower() for s in suffixes)
    return sorted(p for p in Path(root).rglob("*") if p.is_file() and p.suffix.lower() in suf)


# ---------------------------------------------------------------- ISTAT: sezioni + variabili censuarie
def read_sections(path, zones=None, buffer_m=0.0):
    """Legge le sezioni di censimento (shapefile o cartella/zip con shapefile). Con zones tiene solo quelle che intersecano le zone."""
    p = Path(path)
    if p.suffix.lower() == ".zip":
        files = extract_zip(p, p.with_suffix(""))
        shp = [f for f in files if f.suffix.lower() == ".shp"]
    elif p.is_dir():
        shp = find_files(p, [".shp"])
    else:
        shp = [p]
    if not shp:
        raise FileNotFoundError(f"Nessuno shapefile in {path}")
    if len(shp) > 1:
        warnings.warn(f"{len(shp)} shapefile trovati, uso il primo: {shp[0].name}")
    g = gpd.read_file(shp[0])
    if g.crs is None:
        raise ValueError("Sezioni senza CRS: non posso proiettarle")
    if zones is not None:
        z = zones.to_crs(g.crs)
        area = shapely.union_all(z.geometry.values)
        if buffer_m:
            area = area.buffer(buffer_m)
        g = g[g.geometry.intersects(area)].copy()
        if g.empty:
            raise ValueError("Nessuna sezione di censimento interseca le zone: regione/anno sbagliati?")
    return g


def read_table(path, sep=None, encoding="utf-8", sheet_name=0, key_cols=(), usecols=None):
    """Legge una tabella di variabili censuarie (csv/txt/xls/xlsx); le colonne chiave sono lette come testo (zeri iniziali)."""
    p = Path(path)
    dtype = {c: str for c in key_cols} or None
    if p.suffix.lower() in (".xls", ".xlsx"):
        return pd.read_excel(p, sheet_name=sheet_name, dtype=dtype, usecols=usecols)
    return pd.read_csv(p, sep=sep, engine="python", encoding=encoding, dtype=dtype, usecols=usecols)


def list_columns(df):
    """Elenco colonne con tipo e primi valori: serve a scegliere a mano chiave e colonne di conteggio."""
    return pd.DataFrame({"tipo": df.dtypes.astype(str), "esempio": [df[c].dropna().iloc[0] if df[c].notna().any() else None for c in df.columns]})


def _norm_key(s, width):
    k = s.astype(str).str.strip()
    k = k.str.replace(r"\.0$", "", regex=True)
    return k.str.zfill(width) if width else k


def join_census(sections, table, key_geo, key_tab, total_col, elderly_cols, key_width=None, min_match=0.9,
                out_total="pop_tot", out_elderly="pop_65p"):
    """Unisce sezioni (geometrie) e variabili censuarie. Crea out_total (= total_col) e out_elderly (= somma di elderly_cols).
    Le colonne vanno indicate esplicitamente (nessun nome ISTAT e dato per scontato). Sezioni senza dati restano NaN (non zero).
    Ritorna un GeoDataFrame pronto per edh_socio.zone_demography(zones, gdf, 'pop_tot', 'pop_65p')."""
    if isinstance(elderly_cols, str):
        elderly_cols = [elderly_cols]
    for c in [key_geo]:
        if c not in sections.columns:
            raise KeyError(f"{c} non e nelle sezioni: {list(sections.columns)[:15]}")
    for c in [key_tab, total_col, *elderly_cols]:
        if c not in table.columns:
            raise KeyError(f"{c} non e nella tabella: {list(table.columns)[:15]}")
    t = table[[key_tab, total_col, *elderly_cols]].copy()
    t["_k"] = _norm_key(t[key_tab], key_width)
    if t["_k"].duplicated().any():
        raise ValueError(f"{int(t['_k'].duplicated().sum())} chiavi duplicate nella tabella: il join moltiplicherebbe i conteggi")
    for c in [total_col, *elderly_cols]:
        t[c] = pd.to_numeric(t[c], errors="coerce")
    t[out_total] = t[total_col]
    t[out_elderly] = t[list(elderly_cols)].sum(axis=1, min_count=len(elderly_cols))
    g = sections.copy()
    g["_k"] = _norm_key(g[key_geo], key_width)
    if g["_k"].duplicated().any():
        raise ValueError("Chiavi duplicate nelle sezioni")
    g = g.merge(t[["_k", out_total, out_elderly]], on="_k", how="left")
    ok = g[out_total].notna().mean()
    if ok < min_match:
        raise ValueError(f"Solo {ok:.0%} delle sezioni ha dati (< {min_match:.0%}): chiave o larghezza ({key_width}) sbagliate?")
    if ok < 1:
        warnings.warn(f"{int(g[out_total].isna().sum())} sezioni senza dati: i conteggi saranno sottostimati")
    bad = (g[out_elderly] > g[out_total]).sum()
    if bad:
        warnings.warn(f"{int(bad)} sezioni con anziani > popolazione: controllare le colonne scelte")
    zero = ~(shapely.area(g.geometry.values) > 0)
    if zero.any():
        warnings.warn(f"{int(zero.sum())} sezioni con geometria vuota o area nulla scartate")
        g = g[~zero]
    g = g.drop(columns="_k")
    g.attrs["fonte"] = "ISTAT sezioni di censimento + variabili censuarie (colonne scelte dall'utente)"
    return gpd.GeoDataFrame(g, geometry="geometry", crs=sections.crs)


# ---------------------------------------------------------------- raster
def load_raster(src, zones, crs=None, margin_km=None, nodata_codes=(), band=1):
    """Apre un raster (GeoTIFF con rioxarray, oppure DataArray 2D con coordinate x,y e crs esplicito), lo ritaglia attorno
    alle zone (piu margin_km; None: MARGINE_RICERCA_KM) e sostituisce con NaN il nodata dichiarato e i codici in nodata_codes. Ritorna (DataArray float32, crs)."""
    import xarray as xr
    if isinstance(src, xr.DataArray):
        da = src
        if crs is None:
            raise ValueError("Con un DataArray indicare crs")
    else:
        import rioxarray
        da = rioxarray.open_rasterio(src, masked=False)
        crs = da.rio.crs
        if crs is None:
            raise ValueError("Raster senza CRS")
        nd = da.rio.nodata
        if "band" in da.dims:
            da = da.sel(band=da["band"].values[band - 1]) if band - 1 < da.sizes["band"] else da.isel(band=0)
        if nd is not None:
            da = da.where(da != nd)
    box = gpd.GeoDataFrame(geometry=[shapely.box(*MG.bbox_wsen(zones, margin_km))], crs=4326).to_crs(crs)
    minx, miny, maxx, maxy = box.total_bounds
    xs, ys = da["x"].values, da["y"].values
    ysl = slice(maxy, miny) if ys[0] > ys[-1] else slice(miny, maxy)
    xsl = slice(minx, maxx) if xs[0] <= xs[-1] else slice(maxx, minx)
    out = da.sel(x=xsl, y=ysl)
    if out.sizes["x"] == 0 or out.sizes["y"] == 0:
        raise ValueError("Il raster non copre le zone (area fuori dal file?)")
    out = out.astype("float32").load()
    for code in nodata_codes:
        out = out.where(out != code)
    return out, crs


# ---------------------------------------------------------------- OpenStreetMap (Overpass)
def osm_query(bbox, categories=None, timeout=90):
    """Query Overpass per i tag delle categorie nel bbox (south, west, north, east)."""
    cats = categories or SENSITIVE_TAGS
    s, w, n, e = bbox
    parts = [f'nwr["{k}"="{v}"]({s:.6f},{w:.6f},{n:.6f},{e:.6f});' for tags in cats.values() for k, v in tags]
    return f"[out:json][timeout:{int(timeout)}];(" + "".join(parts) + ");out center tags;"


def parse_overpass(data, categories=None):
    """Elementi Overpass -> GeoDataFrame di punti (EPSG:4326) con categoria, osm_id, nome. Ogni elemento ha una sola categoria."""
    cats = categories or SENSITIVE_TAGS
    rows, seen = [], set()
    for el in data.get("elements", []):
        key = (el.get("type"), el.get("id"))
        if key in seen:
            continue
        lat = el.get("lat", (el.get("center") or {}).get("lat"))
        lon = el.get("lon", (el.get("center") or {}).get("lon"))
        if lat is None or lon is None:
            continue
        tags = el.get("tags", {})
        cat = next((c for c, tl in cats.items() if any(tags.get(k) == v for k, v in tl)), None)
        if cat is None:
            continue
        seen.add(key)
        rows.append({"categoria": cat, "osm_id": f"{key[0]}/{key[1]}", "nome": tags.get("name"), "lat": lat, "lon": lon})
    if not rows:
        return gpd.GeoDataFrame({"categoria": [], "osm_id": [], "nome": []}, geometry=[], crs=4326)
    d = pd.DataFrame(rows)
    return gpd.GeoDataFrame(d[["categoria", "osm_id", "nome"]], geometry=gpd.points_from_xy(d["lon"], d["lat"]), crs=4326)


def osm_fetch(zones, categories=None, margin_km=None, urls=OVERPASS_URLS, timeout=90, retries=3, session=None, pause=5.0):
    """Scarica da Overpass le funzioni sensibili attorno alle zone. Riprova su 429/502/503/504.
    Un risultato vuoto NON prova che non esistano strutture (OSM e incompleto): resta un ripiego da dichiarare nel report."""
    import requests
    s = session or requests
    q = osm_query(MG.bbox_swne(zones, margin_km), categories, timeout)   # margin_km None: MARGINE_RICERCA_KM
    last = None
    for attempt in range(retries):
        for url in urls:
            try:
                r = s.post(url, data={"data": q}, timeout=timeout + 30)
            except Exception as ex:
                last = str(ex)
                continue
            if r.status_code == 200:
                try:
                    data = r.json()
                except ValueError as ex:
                    last = f"risposta non JSON: {ex}"
                    continue
                g = parse_overpass(data, categories)
                g.attrs["osm_base"] = (data.get("osm3s") or {}).get("timestamp_osm_base")
                g.attrs["scaricato_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
                g.attrs["fonte"] = "OpenStreetMap contributors (ODbL), via Overpass API"
                return g
            last = f"HTTP {r.status_code}"
            if r.status_code not in (429, 502, 503, 504):
                raise RuntimeError(f"Overpass ha risposto {r.status_code}")
        time.sleep(pause * (attempt + 1))
    raise RuntimeError(f"Overpass non raggiungibile dopo {retries} tentativi: {last}")


# ---------------------------------------------------------------- integrazione con edh_pipeline
def enrich_zones_open(zones, census, total_col="pop_tot", elderly_col="pop_65p", impervious=None, tree_cover=None,
                      impervious_range=(0, 100), tree_range=(0, 100), nodata_codes_imperv=(), nodata_codes_tree=(),
                      use_osm=True, osm_categories=None, sensitive_official=None, category_weights=None,
                      min_coverage=0.9, raster_crs=None, osm_session=None, strati=None):
    """Prepara i tre ingressi aperti e chiama edh_pipeline.enrich_zones_socio.
    census: GeoDataFrame da join_census. impervious / tree_cover: percorso GeoTIFF o DataArray (con raster_crs).
    use_osm=True scarica OSM come ripiego accanto a sensitive_official (se presente).
    strati: dict facoltativo, riempito sul posto (non entra in zones.attrs) con gli strati usati, per le mappe (edh_mappe_esposizione):
    'istat' (sezioni di censimento), 'osm' (punti OSM), 'impermeabilizzazione' e 'verde' (tuple (DataArray ritagliato, crs)), 'impermeabilizzazione_origine' (percorso del raster o 'DataArray'). Non cambia il risultato.
    Se sensitive_official ha attrs['stato_fonti'] (edh_facilities.load_official), lo stato per fonte e copiato in zones.attrs['funzioni_sensibili_stato'] per il report."""
    import edh_socio as SO
    import edh_pipeline as P
    imp = tre = None
    if impervious is not None:
        da, crs = load_raster(impervious, zones, crs=raster_crs, nodata_codes=nodata_codes_imperv)
        imp = SO.raster_zonal_mean(da, zones, crs, valid_range=impervious_range)
        if strati is not None:
            strati["impermeabilizzazione"] = (da, crs)
            strati["impermeabilizzazione_origine"] = "DataArray" if isinstance(impervious, __import__("xarray").DataArray) else str(impervious)
    if tree_cover is not None:
        da, crs = load_raster(tree_cover, zones, crs=raster_crs, nodata_codes=nodata_codes_tree)
        tre = SO.raster_zonal_mean(da, zones, crs, valid_range=tree_range)
        if strati is not None:
            strati["verde"] = (da, crs)
    osm = None
    if use_osm:
        osm = osm_fetch(zones, categories=osm_categories, session=osm_session)
        if osm.empty:
            warnings.warn("OpenStreetMap non ha restituito strutture nell'area: conteggio non affidabile come 'zero strutture'")
    if strati is not None:
        strati["istat"] = census
        if osm is not None:
            strati["osm"] = osm
    tbl = P.enrich_zones_socio(zones, census, total_col, elderly_col, impervious=imp, tree_cover=tre,
                               sensitive_official=sensitive_official, sensitive_osm=osm,
                               category_weights=category_weights, min_coverage=min_coverage)
    tbl.attrs["fonti_dati_aperti"] = {
        "demografia": census.attrs.get("fonte", "sezioni di censimento ISTAT"),
        "impermeabilizzazione": "raster indicato dall'utente" if imp is not None else None,
        "verde": "raster indicato dall'utente" if tre is not None else None,
        "funzioni_sensibili_osm": (osm.attrs if osm is not None else None),
    }
    if osm is not None and isinstance(osm.attrs.get("tessere"), dict):
        tbl.attrs["osm_tessere"] = dict(osm.attrs["tessere"])   # riquadro OSM diviso in tessere (edh_osm_tessere): lo legge il report e il manifest
    if isinstance(getattr(census, "attrs", None), dict) and census.attrs.get("sezioni_istat"):
        tbl.attrs["sezioni_istat"] = census.attrs["sezioni_istat"]   # sezioni fittizie escluse o mantenute e anomalie: le legge il report (edh_istat.testo_sezioni)
    stato_fonti = getattr(sensitive_official, "attrs", {}).get("stato_fonti") if sensitive_official is not None else None
    if stato_fonti:
        tbl.attrs["funzioni_sensibili_stato"] = stato_fonti
    return tbl
