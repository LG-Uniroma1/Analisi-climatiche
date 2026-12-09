import os, json, hashlib, warnings
from pathlib import Path
import edh_cronometri as _CR
import numpy as np
import pandas as pd
import xarray as xr
import geopandas as gpd
import shapely
from shapely.geometry import Point, box
import matplotlib
import matplotlib.pyplot as plt

# ---------------- CONFIGURAZIONE ----------------
DATASET_PATTERN = "IFS-NEMO-{exp}-sfc-hourly-high-{mode}-v0"   # nomi da verificare con l'account abilitato
STD_PATTERN = "IFS-NEMO-{exp}-sfc-hourly-standard-v0"
EXPERIMENTS = {"historical": "hist", "SSP3-7.0": "SSP3-7.0", "control": "cont"}
PERIODS = {"historical": ("1990-01-01", "2014-12-31"), "SSP3-7.0": ("2015-01-01", "2049-12-31"), "control": ("1990-01-01", "1999-12-31")}
RES_DEG = {"timeseries": 0.044, "maps": 0.044, "standard": 0.35}   # standard ~0.35-0.44 gradi (0.35 cautelativo per volumi)
CORE_VARS = ["t2m", "d2m", "u10", "v10", "avg_tprate"]
STATIC_VARS = ["lsm", "orog"]

THR = dict(
    summer_day=25.0, hot_day=30.0, very_hot_day=35.0, tropical_night=20.0, frost=0.0,
    heatwave_tx=35.0, heatwave_min_len=3, wet_day=1.0, heavy_rain=20.0,
    hdd_base=18.0, cdd_base=24.0,
    hours={"t2m_c": [30, 35], "heat_index": [32, 39], "wbgt_shade": [28, 31], "utci": [32, 38, 46]},
)
# Definizioni ufficiali, fisse (non dipendono da THR, che resta la configurazione del progetto):
# Eurostat, gradi-giorno (metadati nrg_chdd: https://ec.europa.eu/eurostat/cache/metadata/en/nrg_chdd_esms.htm):
#   HDD = sum_d (18 - Tm,d) sui giorni con Tm,d <= 15 degC (0 altrimenti); CDD = sum_d (Tm,d - 21) sui giorni con Tm,d >= 24 degC (0 altrimenti).
#   Tm,d = temperatura media giornaliera: Eurostat non dice come e calcolata; qui e la media dei 24 valori orari del giorno UTC.
# ETCCDI, PRCPTOT (https://etccdi.pacificclimate.org/list_27_indices.shtml): totale annuo dei giorni umidi, RR,d >= 1 mm.
EUROSTAT_DD = dict(hdd_base=18.0, hdd_tm_max=15.0, cdd_base=21.0, cdd_tm_min=24.0)
ETCCDI_WET_DAY = 1.0
UTCI_CLASSES = [(-np.inf, -40, "freddo estremo"), (-40, -27, "freddo molto forte"), (-27, -13, "freddo forte"),
                (-13, 0, "freddo moderato"), (0, 9, "freddo leggero"), (9, 26, "nessuno stress"),
                (26, 32, "caldo moderato"), (32, 38, "caldo forte"), (38, 46, "caldo molto forte"),
                (46, np.inf, "caldo estremo")]

def standardize(ds):
    ren = {a: b for a, b in [("lat", "latitude"), ("lon", "longitude"), ("valid_time", "time")]
           if (a in ds.coords or a in ds.dims)}
    ds = ds.rename(ren)
    if float(ds.longitude.max()) > 180:
        ds = ds.assign_coords(longitude=((ds.longitude + 180) % 360) - 180)
    if ds.latitude.values[0] > ds.latitude.values[-1]:
        ds = ds.isel(latitude=slice(None, None, -1))
    if not ds.longitude.to_index().is_monotonic_increasing:
        ds = ds.sortby("longitude")
    return ds


def open_edh(experiment="SSP3-7.0", mode="timeseries", token=None):
    token = token or os.environ.get("EDH_TOKEN")
    if not token:
        raise ValueError("Token EDH mancante: imposta EDH_TOKEN nei Secrets di Colab.")
    if mode == "standard":
        name = STD_PATTERN.format(exp=EXPERIMENTS.get(experiment, experiment))
    else:
        name = DATASET_PATTERN.format(exp=EXPERIMENTS[experiment], mode=mode)
    url = f"https://edh:{token}@api.earthdatahub.destine.eu/climate-dt-2/{name}.zarr"
    ds = xr.open_dataset(url, chunks={}, engine="zarr", zarr_format=3)
    return standardize(ds)


def list_variables(experiment="SSP3-7.0", mode="timeseries", token=None):
    ds = open_edh(experiment, mode, token)
    return {v: (ds[v].attrs.get("units", "?"), ds[v].dims) for v in ds.data_vars}

def geom_from_point(lat, lon, name="punto"):
    return gpd.GeoDataFrame({"name": [name]}, geometry=[Point(lon, lat)], crs=4326)


def geom_from_points(points):
    """points: lista di (nome, lat, lon)"""
    return gpd.GeoDataFrame({"name": [p[0] for p in points]},
                            geometry=[Point(p[2], p[1]) for p in points], crs=4326)


def geom_from_bbox(west, south, east, north, name="bbox"):
    return gpd.GeoDataFrame({"name": [name]}, geometry=[box(west, south, east, north)], crs=4326)


def geom_from_file(path, layer=None):
    """GeoPackage, shapefile (.shp o .zip), GeoJSON. Riproietta in EPSG:4326."""
    p = str(path)
    src = f"zip://{p}" if p.lower().endswith(".zip") else p
    gdf = gpd.read_file(src, layer=layer) if layer else gpd.read_file(src)
    if gdf.crs is None:
        warnings.warn("CRS assente: assunto EPSG:4326")
        gdf = gdf.set_crs(4326)
    gdf = gdf.to_crs(4326)
    gdf = gdf[~gdf.geometry.is_empty & gdf.geometry.notna()].copy()
    if "name" not in gdf.columns:
        gdf["name"] = [f"geom_{i}" for i in range(len(gdf))]
    return gdf[["name", "geometry"]]


def geom_from_upload():
    """Colab: carica .gpkg / .zip (shapefile) / .geojson"""
    from google.colab import files
    up = files.upload()
    return geom_from_file(list(up.keys())[0])


def geom_from_leafmap(m):
    """Legge i disegni (punti, poligoni, rettangoli) di una mappa leafmap."""
    feats = getattr(m, "draw_features", None) or []
    if not feats:
        raise ValueError("Nessuna geometria disegnata sulla mappa.")
    gdf = gpd.GeoDataFrame.from_features(feats, crs=4326)
    gdf["name"] = [f"draw_{i}" for i in range(len(gdf))]
    return gdf[["name", "geometry"]]


def draw_map(center=(41.9, 12.5), zoom=8):
    """Mappa interattiva con strumenti di disegno e basemap satellitare."""
    import leafmap
    m = leafmap.Map(center=center, zoom=zoom, draw_control=True, measure_control=False)
    m.add_basemap("SATELLITE")
    return m


def is_points(gdf):
    return bool((gdf.geom_type == "Point").all())

def select_region(ds, gdf, land_only=False):
    """Restituisce (sub-dataset, maschera 2D | None). Punti -> dim 'site' (cella piu vicina)."""
    if is_points(gdf):
        sites = [ds.sel(latitude=p.y, longitude=p.x, method="nearest") for p in gdf.geometry]
        sub = xr.concat(sites, dim="site").assign_coords(site=list(gdf["name"]))
        return sub, None
    if (gdf.geom_type == "Point").any():
        raise ValueError("Mescolare punti e poligoni non e supportato: separa le richieste.")
    minx, miny, maxx, maxy = gdf.total_bounds
    res = float(np.abs(np.diff(ds.latitude.values)).mean())
    sub = ds.sel(latitude=slice(miny - res, maxy + res), longitude=slice(minx - res, maxx + res))
    union = shapely.union_all(gdf.geometry.values)
    LON, LAT = np.meshgrid(sub.longitude.values, sub.latitude.values)
    inside = shapely.contains_xy(union, LON, LAT)
    if not inside.any():
        c = union.centroid
        i = int(np.abs(sub.latitude.values - c.y).argmin()); j = int(np.abs(sub.longitude.values - c.x).argmin())
        inside[i, j] = True
        warnings.warn("Area piu piccola di una cella: usata la cella del centroide.")
    mask = xr.DataArray(inside, coords={"latitude": sub.latitude, "longitude": sub.longitude},
                        dims=("latitude", "longitude"))
    if land_only and "lsm" in sub:
        lsm = sub["lsm"].isel(time=0, drop=True) if "time" in sub["lsm"].dims else sub["lsm"]
        mask = mask & (lsm > 0.5)
    return sub, mask


def area_mean(x, mask=None):
    """Media d'area pesata con cos(lat); per punti restituisce x invariato."""
    if "latitude" not in x.dims:
        return x
    w = np.cos(np.deg2rad(x.latitude))
    if mask is not None:
        x = x.where(mask)
    return x.weighted(w).mean(("latitude", "longitude"))


def plan_request(gdf, variables, start, end, mode="auto", max_gb=3.0, maps_min_cells=100):
    """mode: 'auto' | 'timeseries' | 'maps' (entrambe ~0.044 gradi, chunking diverso) | 'standard' (~0.35-0.44 gradi)."""
    variables = variables or CORE_VARS
    hours = int((pd.Timestamp(end) - pd.Timestamp(start)).total_seconds() / 3600) + 24

    def cells(res):
        if is_points(gdf):
            return len(gdf)
        w, s, e, n = gdf.total_bounds
        return max(1, int(np.ceil((e - w) / res + 2)) * int(np.ceil((n - s) / res + 2)))

    gb = lambda m: cells(RES_DEG[m]) * hours * len(variables) * 4 / 1e9
    chosen = mode
    if mode == "auto":
        chosen = "timeseries" if cells(RES_DEG["timeseries"]) < maps_min_cells else "maps"
    plan = dict(mode=chosen, hours=hours, cells=cells(RES_DEG[chosen]), est_gb=round(gb(chosen), 3),
                gb_fine=round(gb("timeseries"), 3), gb_standard=round(gb("standard"), 3))
    if plan["est_gb"] > max_gb:
        warnings.warn(f"Volume stimato {plan['est_gb']} GB > {max_gb} GB (alta risoluzione). "
                      f"Con mode='standard' ~{plan['gb_standard']} GB, ma a risoluzione ~0.4 gradi: riduci anche periodo o variabili.")
    if chosen == "standard":
        warnings.warn("Dataset 'standard': risoluzione ~0.35-0.44 gradi (valore da verificare aprendo il dataset).")
    return plan

LETTURA_WORKERS = 2        # chunk letti in parallelo da ogni variabile (1 = sincrono); poca parallelia = meno RAM con chunk lunghi nel tempo (AC-11)


def carica_anno(sub, variables, ys, ye, ds=None, workers=None):
    """Legge un periodo (di norma un anno) in memoria. Dati dask (zarr remoto): UNA variabile alla volta con al piu `workers` thread, controllando prima la RAM
    stimata dai chunk (edh_memoria.controlla_lettura: avviso o MemoryError chiaro) e rilasciando i chunk dopo ogni variabile; stessi valori di Dataset.load().
    Dati gia in memoria (numpy): comportamento invariato (sub[variables].sel(time).load())."""
    sel = sub[variables].sel(time=slice(ys, ye))
    if not any(hasattr(sel[v].data, "dask") for v in variables):
        return sel.load()
    import gc
    import edh_memoria as MEM
    w = LETTURA_WORKERS if workers is None else workers
    if ds is not None:
        MEM.controlla_lettura(ds, sub, variables, ys, ye, workers=w)
    parti = {}
    for v in variables:
        da = sel[v]
        if not hasattr(da.data, "dask"):
            parti[v] = da.load()
        elif int(w) <= 1:
            parti[v] = da.compute(scheduler="synchronous")      # un solo chunk alla volta, nessun thread: picco minimo (Blocco 1)
        else:
            parti[v] = da.compute(scheduler="threads", num_workers=int(w))
        gc.collect()
    return xr.Dataset(parti, attrs=sel.attrs)


def controllo_volume(sub, variables, start, end, lazy=False, max_gb=3.0, anni_blocco=1):
    """Limite EFFETTIVO sul volume (AC-11): usa le celle REALI della regione scelta (anche ERA5 a 0,25 gradi, non la risoluzione fine ipotizzata da plan_request)
    per stimare i byte orari e il picco di RAM (legacy ~2,5x i dati: liste di anni + concatenazione; basso consumo ~3x un anno). Avviso oltre 70% della RAM
    disponibile, MemoryError chiaro se la stima supera la RAM disponibile; avviso anche oltre max_gb nel caso legacy. Ritorna il dict di controlla_ram."""
    import edh_memoria as MEM
    sizes = sub.sizes
    celle = 1
    for d in ("latitude", "longitude", "site"):
        if d in sizes:
            celle *= int(sizes[d])
    ore = int((pd.Timestamp(end) - pd.Timestamp(start)).total_seconds() / 3600) + 24
    anni = max(1, int(end[:4]) - int(start[:4]) + 1)
    tot_mb = celle * ore * len(variables) * 4 / 1e6
    picco = tot_mb * 3 * min(max(1, int(anni_blocco)), anni) / anni if lazy else tot_mb * 2.5
    ris = MEM.controlla_ram(picco, f"estrazione {start[:4]}-{end[:4]} ({celle} celle, {len(variables)} variabili, {tot_mb:,.0f} MB di dati orari)")
    ris["celle_reali"], ris["dati_mb"] = celle, tot_mb
    if not lazy and tot_mb / 1e3 > max_gb:
        warnings.warn(f"Volume reale {tot_mb / 1e3:.2f} GB > max_gb={max_gb} GB: usa retain_raw=False (RISPARMIA_RAM) o riduci periodo/area.")
    if ris.get("disponibile_mb") and picco > ris["disponibile_mb"]:
        raise MemoryError(f"Estrazione {start[:4]}-{end[:4]}: stimati circa {picco:,.0f} MB di picco, ne restano {ris['disponibile_mb']:,.0f}. "
                          "Riduci BUFFER_KM, le finestre di anni o PAD_CELLS, attiva RISPARMIA_RAM, oppure riavvia con RAM elevata.")
    return ris


def _key(*parts):
    return hashlib.md5(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()[:12]


def extract(experiment, gdf, variables=None, start=None, end=None, mode="auto", token=None,
            cache_dir="/content/edh_cache", ds=None, max_gb=3.0, land_only=False, lazy=False, blocco_anni=1, workers=None):
    """Estrae (con cache annuale) le variabili orarie per punti/area. Ritorna (raw, mask, plan).
    lazy=True (basso consumo, AC-11): scrive la cache per anno e ritorna un edh_raw.RawAnnuale (riferimento ai file, senza valori in RAM) al posto del Dataset.
    blocco_anni (Blocco 1): anni consecutivi MANCANTI letti con una sola richiesta e poi scritti un file per anno e liberati (1 = un anno alla volta).
    Con chunk lunghi nel tempo un blocco allineato ai chunk evita di rileggere lo stesso chunk a ogni anno; il picco di RAM e proporzionale agli anni del blocco, non alla finestra.
    workers: thread della lettura dask (1 = scheduler sincrono); None = LETTURA_WORKERS."""
    variables = list(variables or CORE_VARS)
    p0, p1 = PERIODS[experiment]
    start, end = start or p0, end or p1
    plan = plan_request(gdf, variables, start, end, mode, max_gb)
    if callable(ds) and not hasattr(ds, "data_vars"):
        ds = ds()
    if ds is None:
        ds = open_edh(experiment, plan["mode"], token)
    static = [v for v in STATIC_VARS if v in ds.data_vars]
    sub, mask = select_region(ds[variables + static], gdf, land_only)
    controllo_volume(sub, variables, start, end, lazy=lazy, max_gb=max_gb, anni_blocco=blocco_anni)
    key = _key(experiment, plan["mode"], variables, [round(float(x), 4) for x in gdf.total_bounds],
               list(gdf.geom_type), start, end)
    folder = Path(cache_dir) / key
    folder.mkdir(parents=True, exist_ok=True)
    parts, files, da_leggere = [], {}, []
    for y in range(int(start[:4]), int(end[:4]) + 1):
        f = folder / f"{y}.nc"
        files[y] = f
        if f.exists():
            if not lazy:
                with xr.open_dataset(f) as d:
                    parts.append((y, d.load()))
            continue
        da_leggere.append(y)
    B = max(1, int(blocco_anni or 1))
    gruppi, corrente = [], []
    for y in da_leggere:                      # blocchi di anni consecutivi mancanti, lunghi al piu B
        if corrente and (y != corrente[-1] + 1 or len(corrente) >= B):
            gruppi.append(corrente)
            corrente = []
        corrente.append(y)
    if corrente:
        gruppi.append(corrente)
    for g in gruppi:
        ys, ye = max(start, f"{g[0]}-01-01"), min(end, f"{g[-1]}-12-31")
        blocco = carica_anno(sub, variables, ys, ye, ds=ds, workers=workers)
        for y in g:
            anno = blocco.sel(time=slice(max(start, f"{y}-01-01"), min(end, f"{y}-12-31")))
            tmp = files[y].with_suffix(".tmp")
            anno.to_netcdf(tmp)
            os.replace(tmp, files[y])
            if not lazy:
                parts.append((y, anno.load()))
            del anno
        del blocco
    parts = [p for _, p in sorted(parts, key=lambda t: t[0])]
    if lazy:
        return _raw_lazy(files, sub, static, folder / "static.nc", variables, dict(experiment=experiment, mode=plan["mode"], start=start, end=end)), mask, plan
    raw = xr.concat(parts, dim="time")
    del parts
    if static:
        st = sub[static]
        st = st.isel(time=0, drop=True) if "time" in st.dims else st
        raw = raw.assign({v: st[v].load() for v in static})
    raw.attrs.update(experiment=experiment, mode=plan["mode"], start=start, end=end)
    return raw, mask, plan

def _raw_lazy(files, sub, static, static_file, variables, attrs):
    """RawAnnuale per i file annuali gia scritti (basso consumo): scrive su disco le variabili statiche e non tiene in RAM i valori orari."""
    import edh_raw as RAW
    sf = None
    if static:
        if not Path(static_file).exists():
            st = sub[static]
            st = (st.isel(time=0, drop=True) if "time" in st.dims else st).load()
            tmp = Path(static_file).with_suffix(".tmp")
            st.to_netcdf(tmp)
            os.replace(tmp, static_file)
        sf = static_file
    return RAW.RawAnnuale(files, static=sf, attrs=attrs, variabili=list(variables) + list(static))

def _es(t_c):
    return 6.112 * np.exp(17.62 * t_c / (243.12 + t_c))


def rh_from_dewpoint(t_c, td_c):
    return (100 * _es(td_c) / _es(t_c)).clip(0, 100)


def derive(raw):
    """Variabili derivate di base (unita SI/pratiche)."""
    d = xr.Dataset(coords=raw.coords)
    d["t2m_c"] = raw["t2m"] - 273.15
    d["d2m_c"] = xr.where(raw["d2m"] - 273.15 > d["t2m_c"], d["t2m_c"], raw["d2m"] - 273.15)
    d["rh"] = rh_from_dewpoint(d["t2m_c"], d["d2m_c"])
    d["wind10"] = np.hypot(raw["u10"], raw["v10"])
    d["wdir"] = (270 - np.degrees(np.arctan2(raw["v10"], raw["u10"]))) % 360   # direzione di provenienza
    if "avg_tprate" in raw:
        d["pr_mm_h"] = raw["avg_tprate"] * 3600.0   # kg m-2 s-1 -> mm/h (media oraria)
    for v in STATIC_VARS:
        if v in raw:
            d[v] = raw[v]
    return d


def heat_index_nws(t_c, rh):
    """Heat Index NWS (Steadman + regressione di Rothfusz con correzioni), in degC."""
    tf = t_c * 9 / 5 + 32
    simple = 0.5 * (tf + 61.0 + (tf - 68.0) * 1.2 + rh * 0.094)
    full = (-42.379 + 2.04901523 * tf + 10.14333127 * rh - 0.22475541 * tf * rh - 6.83783e-3 * tf**2
            - 5.481717e-2 * rh**2 + 1.22874e-3 * tf**2 * rh + 8.5282e-4 * tf * rh**2 - 1.99e-6 * tf**2 * rh**2)
    adj1 = -((13 - rh) / 4) * np.sqrt(np.abs((17 - np.abs(tf - 95)) / 17))
    adj2 = ((rh - 85) / 10) * ((87 - tf) / 5)
    full = xr.where((rh < 13) & (tf >= 80) & (tf <= 112), full + adj1, full)
    full = xr.where((rh > 85) & (tf >= 80) & (tf <= 87), full + adj2, full)
    hi = xr.where((simple + tf) / 2 >= 80, full, simple)
    return ((hi - 32) * 5 / 9).rename("heat_index")


def humidex(t_c, td_c):
    e = 6.11 * np.exp(5417.7530 * (1 / 273.16 - 1 / (273.15 + td_c)))
    return (t_c + 0.5555 * (e - 10.0)).rename("humidex")


def wet_bulb_stull(t_c, rh):
    """Bulbo umido (Stull 2011): valido circa per RH 5-99 % e T -20..50 degC."""
    rh = rh.clip(5, 99)
    tw = (t_c * np.arctan(0.151977 * np.sqrt(rh + 8.313659)) + np.arctan(t_c + rh) - np.arctan(rh - 1.676331)
          + 0.00391838 * rh**1.5 * np.arctan(0.023101 * rh) - 4.686035)
    return tw.rename("twb")


def apparent_temperature(t_c, rh, wind10):
    """Temperatura apparente (Steadman/BoM, all'ombra)."""
    e = rh / 100 * 6.105 * np.exp(17.27 * t_c / (237.7 + t_c))
    return (t_c + 0.33 * e - 0.70 * wind10 - 4.00).rename("apparent_t")


def wbgt_shade(t_c, rh):
    """WBGT in condizioni di ombra/indoor: 0.7*Twb + 0.3*Tg con Tg ~ T (APPROSSIMAZIONE, no radiazione)."""
    return (0.7 * wet_bulb_stull(t_c, rh) + 0.3 * t_c).rename("wbgt_shade")


UTCI_BLOCCO = 200_000      # elementi per chiamata a pythermalcomfort.utci


@_CR.cronometrata("utci")
def utci_shade(t_c, rh, wind10, tr=None):
    """UTCI via pythermalcomfort. tr=None -> Tmr = T (ombra). Vento a 10 m limitato a 0.5-17 m/s."""
    from pythermalcomfort.models import utci as _utci
    tr = t_c if tr is None else tr
    v = wind10.clip(0.5, 17.0)

    def blocco(t, r, w, h):
        kw = dict(tdb=t, tr=r, v=w, rh=h)
        try:
            res = _utci(limit_inputs=False, **kw)
        except TypeError:
            res = _utci(**kw)
        if isinstance(res, dict):
            res = res["utci"]
        res = getattr(res, "utci", res)
        return np.asarray(res, dtype="float32")

    def f(t, r, w, h):
        # a blocchi di UTCI_BLOCCO elementi: la formula e elementwise, quindi i valori sono identici; i temporanei interni di pythermalcomfort
        # (decine di array float64 grandi quanto l'input) restano piccoli invece di crescere con la finestra (AC-11)
        tt, rr, ww, hh = t.ravel(), r.ravel(), w.ravel(), h.ravel()
        out = np.empty(tt.shape, dtype="float32")
        for i in range(0, tt.size, UTCI_BLOCCO):
            sl = slice(i, i + UTCI_BLOCCO)
            out[sl] = blocco(tt[sl], rr[sl], ww[sl], hh[sl])
        return out.reshape(t.shape)

    out = xr.apply_ufunc(f, t_c, tr, v, rh, dask="parallelized", output_dtypes=[np.float32])
    return out.rename("utci")


def utci_class_hours(utci):
    """Ore per classe di stress termico UTCI (per cella/sito)."""
    return xr.Dataset({lab: ((utci >= lo) & (utci < hi)).sum("time") for lo, hi, lab in UTCI_CLASSES})


def compute_bio(d, with_utci=False, tr=None):
    d = d.copy()
    d["heat_index"] = heat_index_nws(d["t2m_c"], d["rh"])
    d["humidex"] = humidex(d["t2m_c"], d["d2m_c"])
    d["twb"] = wet_bulb_stull(d["t2m_c"], d["rh"])
    d["apparent_t"] = apparent_temperature(d["t2m_c"], d["rh"], d["wind10"])
    d["wbgt_shade"] = wbgt_shade(d["t2m_c"], d["rh"])
    if with_utci:
        d["utci"] = utci_shade(d["t2m_c"], d["rh"], d["wind10"], tr)
    return d

def run_stats(mask, min_len=3):
    """Eventi (>= min_len giorni consecutivi veri), giorni in evento e durata massima, per cella."""
    m = mask.transpose("time", ...)
    arr = m.values.astype(bool)
    shp = arr.shape[1:]
    run = np.zeros(shp, int); mx = np.zeros(shp, int); nev = np.zeros(shp, int); evd = np.zeros(shp, int)
    for i in range(arr.shape[0]):
        run = np.where(arr[i], run + 1, 0)
        mx = np.maximum(mx, run)
        nev += (run == min_len)
        evd += np.where(run == min_len, min_len, 0) + (run > min_len)
    tmpl = m.isel(time=0, drop=True).astype(float) * 0
    return tmpl + nev, tmpl + evd, tmpl + mx


def hdd_eurostat(tmean_d, dim="time"):
    """Gradi-giorno di riscaldamento Eurostat: somma di (18 - Tm,d) sui soli giorni con Tm,d <= 15 degC (EUROSTAT_DD).
    tmean_d: temperatura media giornaliera in degC. Diverso da HDD del progetto (max(0, 18 - Tm,d) su tutti i giorni)."""
    ed = EUROSTAT_DD
    return (ed["hdd_base"] - tmean_d).where(tmean_d <= ed["hdd_tm_max"], 0.0).where(tmean_d.notnull()).sum(dim)


def cdd_eurostat(tmean_d, dim="time"):
    """Gradi-giorno di raffrescamento Eurostat: somma di (Tm,d - 21) sui soli giorni con Tm,d >= 24 degC (EUROSTAT_DD).
    Diverso da CDD del progetto (max(0, Tm,d - 24) su tutti i giorni)."""
    ed = EUROSTAT_DD
    return (tmean_d - ed["cdd_base"]).where(tmean_d >= ed["cdd_tm_min"], 0.0).where(tmean_d.notnull()).sum(dim)


def prcptot_etccdi(rr_d, dim="time"):
    """PRCPTOT ETCCDI: somma delle precipitazioni giornaliere dei soli giorni umidi (RR,d >= 1 mm, ETCCDI_WET_DAY).
    rr_d in mm/giorno. Diverso da prcptot del progetto (somma di tutti i giorni)."""
    return rr_d.where(rr_d >= ETCCDI_WET_DAY, 0.0).where(rr_d.notnull()).sum(dim)


def indicators_year(raw_year, thr=THR, with_utci=False, tr=None):
    d = compute_bio(derive(raw_year), with_utci, tr)
    rs = lambda x, f: getattr(x.resample(time="1D"), f)()
    tmax, tmin, tmean = rs(d["t2m_c"], "max"), rs(d["t2m_c"], "min"), rs(d["t2m_c"], "mean")
    pr = rs(d["pr_mm_h"], "sum") if "pr_mm_h" in d else None
    o = xr.Dataset()
    o["tmean"] = tmean.mean("time"); o["TXx"] = tmax.max("time"); o["TNx"] = tmin.max("time"); o["TNn"] = tmin.min("time")
    o["summer_days"] = (tmax > thr["summer_day"]).sum("time")
    o["hot_days"] = (tmax > thr["hot_day"]).sum("time")
    o["very_hot_days"] = (tmax > thr["very_hot_day"]).sum("time")
    o["tropical_nights"] = (tmin > thr["tropical_night"]).sum("time")
    o["frost_days"] = (tmin < thr["frost"]).sum("time")
    o["HDD"] = (thr["hdd_base"] - tmean).clip(min=0).sum("time")
    o["CDD"] = (tmean - thr["cdd_base"]).clip(min=0).sum("time")
    o["HDD_eurostat"] = hdd_eurostat(tmean); o["CDD_eurostat"] = cdd_eurostat(tmean)
    n, dd, mx = run_stats(tmax > thr["heatwave_tx"], thr["heatwave_min_len"])
    o["heatwave_events"], o["heatwave_days"], o["heatwave_maxlen"] = n, dd, mx
    o["rh_mean"] = d["rh"].mean("time"); o["wind_mean"] = d["wind10"].mean("time"); o["wind_max"] = d["wind10"].max("time")
    if pr is not None:
        o["prcptot"] = pr.sum("time"); o["rx1day"] = pr.max("time")
        o["prcptot_etccdi"] = prcptot_etccdi(pr)
        o["rx5day"] = pr.rolling(time=5).sum().max("time")
        o["wet_days"] = (pr >= thr["wet_day"]).sum("time"); o["heavy_rain_days"] = (pr >= thr["heavy_rain"]).sum("time")
        o["cdd_dry"] = run_stats(pr < thr["wet_day"], 1)[2]
    for var, levels in thr["hours"].items():
        if var in d:
            prefix = "utci_shade" if var == "utci" else var
            for lv in levels:
                o[f"h_{prefix}_ge{lv}"] = (d[var] >= lv).sum("time")
    o["heat_index_max"] = d["heat_index"].max("time"); o["wbgt_shade_max"] = d["wbgt_shade"].max("time")
    if "utci" in d:
        cls = utci_class_hours(d["utci"])
        o = xr.merge([o, cls.rename({c[2]: f"utci_h_{c[2].replace(' ', '_')}" for c in UTCI_CLASSES})])
    return o.drop_vars([c for c in o.coords if c == "time"], errors="ignore")


def compute_indicators(raw, thr=THR, with_utci=False, tr=None, maschera_anni_vuoti=True):
    """Indicatori annui. maschera_anni_vuoti=True (predefinito): un anno (o una cella) senza alcun dato della variabile sorgente diventa NaN invece di 0
    (edh_qualita_dati.maschera_anni_vuoti); con dati completi o con dati parziali il risultato e identico a prima."""
    import edh_raw as RAW
    if RAW.e_lazy(raw):      # basso consumo: un anno alla volta dal disco, stessi valori (ogni anno e indipendente dagli altri)
        out = []
        for y, g in RAW.per_anno(raw):
            iy = indicators_year(g, thr, with_utci, tr).expand_dims(year=[int(y)])
            if maschera_anni_vuoti:
                import edh_qualita_dati as Q
                iy = Q.maschera_anni_vuoti(iy, g)
            out.append(iy)
            del g, iy
        return xr.concat(out, dim="year")
    out = [indicators_year(g, thr, with_utci, tr).expand_dims(year=[int(y)]) for y, g in raw.groupby("time.year")]
    ind = xr.concat(out, dim="year")
    if maschera_anni_vuoti:
        import edh_qualita_dati as Q
        ind = Q.maschera_anni_vuoti(ind, raw)
    return ind


def window_mean(ind, y0, y1):
    return ind.sel(year=slice(y0, y1)).mean("year")


def summary_table(ind_h, ind_f, mask=None, hw=(1995, 2014), fw=(2030, 2049)):
    h = area_mean(window_mean(ind_h, *hw), mask); f = area_mean(window_mean(ind_f, *fw), mask)
    rows = []
    for v in h.data_vars:
        if "site" in h[v].dims:
            for s in h["site"].values:
                a, b = float(h[v].sel(site=s)), float(f[v].sel(site=s))
                rows.append(dict(site=s, indicatore=v, storico=a, futuro=b, delta=b - a,
                                 delta_pct=(100 * (b - a) / a) if a else np.nan))
        else:
            a, b = float(h[v]), float(f[v])
            rows.append(dict(site="area", indicatore=v, storico=a, futuro=b, delta=b - a,
                             delta_pct=(100 * (b - a) / a) if a else np.nan))
    return pd.DataFrame(rows).round(3)

def _site(x, site=None):
    if "site" in x.dims:
        x = x.sel(site=site) if site is not None else x.isel(site=0)
    return x


def plot_monthly_comparison(h, f, label, unit="", site=None, labels=("Storico", "Futuro (SSP3-7.0)"), ax=None):
    """Climatologia mensile +/- dev. std. tra anni (serie 1D o con 'site')."""
    ax = ax or plt.subplots(figsize=(8, 4))[1]
    for x, lab, c in [(_site(h, site), labels[0], "tab:blue"), (_site(f, site), labels[1], "tab:red")]:
        m = x.resample(time="MS").mean()
        g = m.groupby("time.month")
        mu, sd = g.mean(), g.std()
        ax.plot(mu.month, mu, color=c, label=lab, marker="o")
        ax.fill_between(mu.month, mu - sd, mu + sd, color=c, alpha=0.15)
    ax.set_xticks(range(1, 13)); ax.set_xlabel("Mese"); ax.set_ylabel(f"{label} [{unit}]")
    ax.grid(alpha=0.3); ax.legend(); ax.set_title(f"{label}: ciclo stagionale")
    return ax


def plot_annual(ind_h, ind_f, var, unit="", site=None, mask=None, ax=None):
    ax = ax or plt.subplots(figsize=(8, 4))[1]
    for ind, c, lab in [(ind_h, "tab:blue", "Storico"), (ind_f, "tab:red", "Futuro")]:
        s = _site(area_mean(ind[var], mask), site)
        ax.plot(s.year, s, color=c, marker=".", label=lab)
        if len(s) > 1:
            k = np.polyfit(s.year, s.values, 1)
            ax.plot(s.year, np.polyval(k, s.year), color=c, ls="--", alpha=0.6)
    import edh_labels as _LB      # nome italiano al posto dell'identificativo tecnico (import locale: edh_labels importa edh_indici_nuovi)
    nome = _LB.indicator_label(var)
    ax.set_ylabel(f"{nome} [{unit}]" if unit else nome); ax.set_xlabel("Anno"); ax.grid(alpha=0.3); ax.legend()
    ax.set_title(f"{nome}: serie annuale e tendenza lineare")
    return ax


def plot_hour_month_heatmap(x, label, unit="", site=None, cmap="YlOrRd", ax=None):
    ax = ax or plt.subplots(figsize=(8, 4))[1]
    s = _site(x, site).to_series()
    p = s.groupby([s.index.hour, s.index.month]).mean().unstack()
    im = ax.imshow(p.values, aspect="auto", origin="lower", cmap=cmap, extent=[0.5, 12.5, -0.5, 23.5])
    plt.colorbar(im, ax=ax, label=f"{label} [{unit}]")
    ax.set_xlabel("Mese"); ax.set_ylabel("Ora (UTC)"); ax.set_title(f"{label}: ora x mese")
    return ax


def plot_duration_curve(h, f, label, unit="", site=None, ax=None):
    ax = ax or plt.subplots(figsize=(8, 4))[1]
    for x, c, lab in [(_site(h, site), "tab:blue", "Storico"), (_site(f, site), "tab:red", "Futuro")]:
        v = np.sort(x.values.ravel())[::-1]
        ax.plot(100 * np.arange(1, len(v) + 1) / len(v), v, color=c, label=lab)
    ax.set_xlabel("% del tempo superato"); ax.set_ylabel(f"{label} [{unit}]")
    ax.grid(alpha=0.3); ax.legend(); ax.set_title(f"{label}: curva di durata")
    return ax


def plot_windrose(ws, wd, site=None, bins=(0, 2, 4, 6, 8, 12, 100), title="Rosa dei venti"):
    """Per aree passare ws/wd mascherati (.where(mask)), non mediati: la media di angoli e errata."""
    ws, wd = _site(ws, site).values.ravel(), _site(wd, site).values.ravel()
    ok = np.isfinite(ws) & np.isfinite(wd)
    ws, wd = ws[ok], wd[ok]
    sect = ((wd + 11.25) // 22.5 % 16).astype(int)
    fig = plt.figure(figsize=(5, 5)); ax = fig.add_subplot(111, projection="polar")
    ax.set_theta_zero_location("N"); ax.set_theta_direction(-1)
    bottom = np.zeros(16); th = np.deg2rad(np.arange(16) * 22.5)
    cmap = plt.get_cmap("viridis")
    for i in range(len(bins) - 1):
        sel = (ws >= bins[i]) & (ws < bins[i + 1])
        cnt = np.bincount(sect[sel], minlength=16) / max(len(ws), 1) * 100
        ax.bar(th, cnt, width=np.deg2rad(20), bottom=bottom, color=cmap(i / (len(bins) - 1)),
               label=f"{bins[i]}-{bins[i+1]} m/s")
        bottom += cnt
    ax.set_title(title); ax.legend(loc="lower left", bbox_to_anchor=(1.0, 0), fontsize=7)
    return ax


def plot_delta_bars(table, indicators, site="area", ax=None):
    ax = ax or plt.subplots(figsize=(8, 4))[1]
    t = table[(table.site == site) & table.indicatore.isin(indicators)]
    ax.barh(t.indicatore, t.delta_pct, color=np.where(t.delta_pct >= 0, "tab:red", "tab:blue"))
    ax.set_xlabel("Variazione % futuro vs storico"); ax.grid(alpha=0.3, axis="x")
    ax.set_title("Variazione degli indicatori")
    return ax

def _cell_polys(lat, lon):
    dlat = float(np.abs(np.diff(lat)).mean()) if len(lat) > 1 else RES_DEG["timeseries"]
    dlon = float(np.abs(np.diff(lon)).mean()) if len(lon) > 1 else RES_DEG["timeseries"]
    LON, LAT = np.meshgrid(lon, lat)
    return [box(lo - dlon / 2, la - dlat / 2, lo + dlon / 2, la + dlat / 2) for la, lo in zip(LAT.ravel(), LON.ravel())]


def grid_gdf(da):
    """Poligoni delle celle del modello (da centri cella) con il valore di una DataArray 2D."""
    g = gpd.GeoDataFrame({"value": da.transpose("latitude", "longitude").values.ravel().astype(float)},
                         geometry=_cell_polys(da.latitude.values, da.longitude.values), crs=4326)
    return g.dropna(subset=["value"]).reset_index(drop=True)


def make_map(da, gdf_user=None, title="", cmap="YlOrRd", vmin=None, vmax=None, show_grid=True,
             max_cells=20000, fmt="{:.2f}"):
    """Mappa folium: basemap stradale/satellitare, celle colorate, griglia del modello, geometria utente."""
    import folium
    from branca.colormap import LinearColormap
    g = grid_gdf(da)
    if len(g) > max_cells:
        raise ValueError(f"{len(g)} celle: troppe per la mappa interattiva, riduci l'area.")
    vmin = float(g.value.min()) if vmin is None else vmin
    vmax = float(g.value.max()) if vmax is None else vmax
    if vmin == vmax:
        vmax = vmin + 1e-9
    cols = [matplotlib.colors.to_hex(plt.get_cmap(cmap)(x)) for x in np.linspace(0, 1, 9)]
    cm = LinearColormap(cols, vmin=vmin, vmax=vmax, caption=title)
    b = g.total_bounds
    m = folium.Map(location=[(b[1] + b[3]) / 2, (b[0] + b[2]) / 2], zoom_start=9, tiles=None, control_scale=True)
    folium.TileLayer("OpenStreetMap", name="Stradale (OSM)").add_to(m)
    folium.TileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
                     attr="Esri World Imagery", name="Satellite / ortofoto (Esri)").add_to(m)
    folium.TileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
                     attr="Tiles &copy; Esri", name="Chiaro (Esri Light Gray)", max_native_zoom=16, max_zoom=19).add_to(m)
    g["label"] = g.value.map(fmt.format)
    folium.GeoJson(g.to_json(), name=title or "Valori", show=True,
                   style_function=lambda f: dict(fillColor=cm(f["properties"]["value"]), color="none", fillOpacity=0.6),
                   tooltip=folium.GeoJsonTooltip(["label"], aliases=[title or "valore"])).add_to(m)
    if show_grid:
        folium.GeoJson(g[["geometry"]].to_json(), name="Griglia del modello", show=True,
                       style_function=lambda f: dict(fillOpacity=0, color="black", weight=0.6)).add_to(m)
    if gdf_user is not None:
        folium.GeoJson(gdf_user[["geometry"]].to_json(), name="Area/punti utente",
                       style_function=lambda f: dict(fillOpacity=0, color="blue", weight=3),
                       marker=folium.CircleMarker(radius=6, color="blue", fill=True)).add_to(m)
    cm.add_to(m)
    folium.LayerControl(collapsed=False).add_to(m)
    m.fit_bounds([[b[1], b[0]], [b[3], b[2]]])
    return m

def run_analysis(gdf, hist_window=(1995, 2014), fut_window=(2030, 2049), variables=None, mode="auto",
                 token=None, cache_dir="/content/edh_cache", with_utci=False, thr=THR, land_only=False,
                 max_gb=3.0, ds_hist=None, ds_fut=None, recorder=None, retain_raw=True):
    """Pipeline completa: estrazione storico+futuro, indicatori, delta, tabella di sintesi.
    recorder: ExecutionRecorder facoltativo (edh_performance); registra le fasi 'estrazione' e 'indicatori' senza cambiare il risultato.
    retain_raw=True (predefinito, contratto legacy): raw_h e raw_f sono Dataset in RAM. retain_raw=False (basso consumo, AC-11): raw_h e raw_f sono edh_raw.RawAnnuale
    (riferimenti ai file della cache, un anno alla volta in memoria); gli indicatori hanno gli stessi valori, i consumatori leggono i dati dal disco."""
    from contextlib import nullcontext
    fase = (lambda n, **i: recorder.fase(n, **i)) if recorder is not None else (lambda n, **i: nullcontext())
    kw = dict(variables=variables, mode=mode, token=token, cache_dir=cache_dir, max_gb=max_gb, land_only=land_only)
    if not retain_raw:
        kw["lazy"] = True
    with fase("estrazione", anni_storico=int(hist_window[1]) - int(hist_window[0]) + 1, anni_futuro=int(fut_window[1]) - int(fut_window[0]) + 1):
        raw_h, mask, plan_h = extract("historical", gdf, start=f"{hist_window[0]}-01-01", end=f"{hist_window[1]}-12-31",
                                      ds=ds_hist, **kw)
        raw_f, _, plan_f = extract("SSP3-7.0", gdf, start=f"{fut_window[0]}-01-01", end=f"{fut_window[1]}-12-31",
                                   ds=ds_fut, **kw)
    with fase("indicatori"):
        ind_h = compute_indicators(raw_h, thr, with_utci)
        ind_f = compute_indicators(raw_f, thr, with_utci)
        delta = window_mean(ind_f, *fut_window) - window_mean(ind_h, *hist_window)
        table = summary_table(ind_h, ind_f, mask, hist_window, fut_window)
    out = dict(raw_h=raw_h, raw_f=raw_f, mask=mask, ind_h=ind_h, ind_f=ind_f, delta=delta, table=table,
               plan_h=plan_h, plan_f=plan_f, gdf=gdf, windows=(hist_window, fut_window))
    if not retain_raw:
        out["retain_raw"] = False
    return out


def delta_grid_gdf(ds2d):
    """GeoDataFrame delle celle con tutte le variabili di un Dataset 2D (lat, lon)."""
    df = ds2d.transpose("latitude", "longitude", ...).to_dataframe().reset_index()
    return gpd.GeoDataFrame(df, geometry=_cell_polys(ds2d.latitude.values, ds2d.longitude.values), crs=4326)


def save_outputs(res, outdir="/content/edh_output"):
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    import edh_labels as _LB      # CSV di sintesi con i nomi italiani (import locale: edh_labels importa edh_indici_nuovi)
    tab = res["table"].copy()
    if "indicatore" in tab.columns:
        tab["indicatore"] = tab["indicatore"].map(_LB.var_label)
    tab.to_csv(out / "sintesi_indicatori.csv", index=False)
    res["ind_h"].to_netcdf(out / "indicatori_annuali_historical.nc")
    res["ind_f"].to_netcdf(out / "indicatori_annuali_ssp370.nc")
    if "latitude" in res["delta"].dims:
        delta_grid_gdf(res["delta"]).to_file(out / "griglia_delta.gpkg", driver="GPKG")
    return out

# ======================= MODULO DI RISCHIO =======================
# Rischio = f(Pericolo H, Esposizione E, Vulnerabilita V), tutti in [0, 1], per zona del masterplan.
# H: indicatori del modello (griglia ~5 km) portati alle zone con media pesata per area e normalizzati su RANGE FISSI
#    (cosi zone nella stessa cella non collassano su valori identici; i range vanno tarati sul sito).
# E, V: attributi delle zone forniti dall'utente, normalizzati tra le zone (minmax o rank).

HAZARD_CFG = {   # indicatore: (peso, (valore_basso, valore_alto)); range invertito = meno e peggio
    "caldo": {"tropical_nights": (0.25, (0, 60)), "very_hot_days": (0.20, (0, 40)), "heatwave_days": (0.20, (0, 40)),
              "h_wbgt_shade_ge28": (0.15, (0, 300)), "h_heat_index_ge32": (0.10, (0, 600)), "CDD": (0.10, (0, 700))},
    "precipitazione_intensa": {"rx1day": (0.35, (20, 150)), "rx5day": (0.25, (40, 250)),
                               "heavy_rain_days": (0.40, (0, 10))},
    "siccita": {"cdd_dry": (0.6, (10, 120)), "prcptot": (0.4, (1200, 300))},
    "vento": {"wind_max": (1.0, (8, 30))},
}

EV_CFG = {   # colonna: (gruppo E|V, peso, direzione +1 = valore alto, piu rischio; -1 = inverso)
    "densita_ab_km2": ("E", 0.5, +1), "funzioni_sensibili": ("E", 0.5, +1),
    "anziani_pct": ("V", 0.35, +1), "impermeabilizzazione_pct": ("V", 0.35, +1), "verde_pct": ("V", 0.30, -1),
}
RISK_CLASSES = ["molto basso", "basso", "medio", "alto", "molto alto"]


def zones_from_file(path, id_col=None, layer=None):
    """Zone del masterplan CON attributi (gpkg / shp zip / geojson), EPSG:4326, colonna 'zone_id'."""
    p = str(path)
    src = f"zip://{p}" if p.lower().endswith(".zip") else p
    z = gpd.read_file(src, layer=layer) if layer else gpd.read_file(src)
    z = z.set_crs(4326) if z.crs is None else z.to_crs(4326)
    z["zone_id"] = z[id_col].astype(str) if id_col else [f"Z{i+1:02d}" for i in range(len(z))]
    if not z.zone_id.is_unique:
        raise ValueError("zone_id non univoco")
    return z


def _norm_fixed(x, lo, hi):
    return ((x - lo) / (hi - lo)).clip(0, 1)


def _norm_zone(s, how="minmax"):
    s = s.astype(float)
    if how == "rank":
        return s.rank(pct=True) if s.notna().sum() > 1 else s * 0 + 0.5
    rng = s.max() - s.min()
    return (s - s.min()) / rng if rng > 0 else s * 0 + 0.5


def hazard_to_zones(zones, field):
    """Media pesata per area degli indicatori (Dataset 2D lat/lon) sulle zone -> DataFrame indicizzato per zone_id."""
    if "latitude" not in field.dims:
        raise ValueError("Il modulo di rischio richiede un'estrazione per AREA (griglia), non per punti.")
    fields = list(field.data_vars)
    grid = delta_grid_gdf(field).drop(columns=["latitude", "longitude"], errors="ignore")
    crs = zones.estimate_utm_crs()
    inter = gpd.overlay(zones[["zone_id", "geometry"]].to_crs(crs), grid.to_crs(crs),
                        how="intersection", keep_geom_type=True)
    inter["_a"] = inter.geometry.area
    out = {}
    for v in fields:
        s = inter[inter[v].notna()]
        out[v] = (s[v] * s["_a"]).groupby(s["zone_id"]).sum() / s["_a"].groupby(s["zone_id"]).sum()
    df = pd.DataFrame(out).reindex(zones["zone_id"])
    if df.isna().all(axis=1).any():
        warnings.warn("Alcune zone non intersecano la griglia estratta: allarga l'area di estrazione.")
    return df


def prepare_hazard_tables(zones, ind_h, ind_f, windows, indicators):
    hw, fw = windows
    need = [i for i in indicators if i in ind_h.data_vars]
    if set(indicators) - set(need):
        warnings.warn(f"Indicatori mancanti, ignorati: {sorted(set(indicators) - set(need))}")
    return {"storico": hazard_to_zones(zones, window_mean(ind_h, *hw)[need]),
            "futuro": hazard_to_zones(zones, window_mean(ind_f, *fw)[need])}


def _hazard_score(table, hz_cfg):
    cfg = {k: v for k, v in hz_cfg.items() if k in table.columns}
    tw = sum(v[0] for v in cfg.values())
    return sum((v[0] / tw) * _norm_fixed(table[k], *v[1]) for k, v in cfg.items())


def _group_score(attrs, ev_cfg, group, how):
    cfg = {k: v for k, v in ev_cfg.items() if v[0] == group}
    miss = [k for k in cfg if k not in attrs.columns]
    if miss:
        raise ValueError(f"Colonne mancanti nelle zone: {miss}")
    tw = sum(v[1] for v in cfg.values())
    return sum((w / tw) * (_norm_zone(attrs[k], how) if d > 0 else 1 - _norm_zone(attrs[k], how))
               for k, (_, w, d) in cfg.items())


def risk_index(H, E, V, method="geometric", eps=0.02):
    if method == "geometric":
        return (np.maximum(H, eps) * np.maximum(E, eps) * np.maximum(V, eps)) ** (1 / 3)
    if method == "product":
        return H * E * V
    if method == "sum":
        return (H + E + V) / 3
    raise ValueError("method: geometric | product | sum")


def _score(attrs, tables, hz_cfg, ev_cfg, method, ev_norm):
    E = _group_score(attrs, ev_cfg, "E", ev_norm)
    V = _group_score(attrs, ev_cfg, "V", ev_norm)
    out = pd.DataFrame({"E": E, "V": V})
    for sc in ("storico", "futuro"):
        out[f"H_{sc}"] = _hazard_score(tables[sc], hz_cfg).reindex(out.index)
        out[f"R_{sc}"] = risk_index(out[f"H_{sc}"], E, V, method)
    out["dR"] = out["R_futuro"] - out["R_storico"]
    for sc in ("storico", "futuro"):
        out[f"classe_{sc}"] = pd.cut(out[f"R_{sc}"], [-1e-9, .2, .4, .6, .8, 1 + 1e-9], labels=RISK_CLASSES)
    return out


def compute_risk(zones, res, hazard="caldo", hazard_cfg=HAZARD_CFG, ev_cfg=EV_CFG, method="geometric",
                 ev_norm="minmax"):
    """zones: GeoDataFrame con zone_id + attributi E/V; res: output di run_analysis (estrazione per AREA)."""
    hz = hazard_cfg[hazard]
    tables = prepare_hazard_tables(zones, res["ind_h"], res["ind_f"], res["windows"], list(hz))
    sc = _score(zones.set_index("zone_id"), tables, hz, ev_cfg, method, ev_norm)
    det = tables["storico"].add_prefix("storico_").join(tables["futuro"].add_prefix("futuro_"))
    out = zones.set_index("zone_id")[["geometry"]].join(sc).join(det)
    out["hazard"] = hazard
    out = gpd.GeoDataFrame(out.reset_index(), geometry="geometry", crs=zones.crs)
    out.attrs["tables"] = tables
    return out


def sensitivity(zones, risk_gdf, hazard="caldo", hazard_cfg=HAZARD_CFG, ev_cfg=EV_CFG, method="geometric",
                ev_norm="minmax", n=500, spread=0.4, seed=0):
    """Monte Carlo sui pesi (lognormale, sigma=spread): stabilita di punteggio e graduatoria (scenario futuro)."""
    rng = np.random.default_rng(seed)
    tables, attrs, hz = risk_gdf.attrs["tables"], zones.set_index("zone_id"), hazard_cfg[hazard]
    R, RK = [], []
    for _ in range(n):
        hz_p = {k: (v[0] * rng.lognormal(0, spread), v[1]) for k, v in hz.items()}
        ev_p = {k: (v[0], v[1] * rng.lognormal(0, spread), v[2]) for k, v in ev_cfg.items()}
        s = _score(attrs, tables, hz_p, ev_p, method, ev_norm)["R_futuro"]
        R.append(s); RK.append(s.rank(ascending=False))
    R, RK = pd.concat(R, axis=1), pd.concat(RK, axis=1)
    return pd.DataFrame({
        "R_media": R.mean(axis=1), "R_p5": R.quantile(0.05, axis=1), "R_p95": R.quantile(0.95, axis=1),
        "rank_mediano": RK.median(axis=1), "rank_p5": RK.quantile(0.05, axis=1), "rank_p95": RK.quantile(0.95, axis=1),
        "freq_top_quartile": R.ge(R.quantile(0.75, axis=0), axis=1).mean(axis=1)}).round(3)


def plot_risk_ranking(risk_gdf, sens=None, ax=None):
    ax = ax or plt.subplots(figsize=(8, 0.5 * len(risk_gdf) + 2))[1]
    d = risk_gdf.sort_values("R_futuro").reset_index(drop=True)
    y = np.arange(len(d))
    ax.barh(y - 0.2, d["R_storico"], height=0.4, color="tab:blue", label="Storico")
    ax.barh(y + 0.2, d["R_futuro"], height=0.4, color="tab:red", label="Futuro")
    if sens is not None:
        s = sens.reindex(d["zone_id"])
        ax.errorbar(d["R_futuro"], y + 0.2, xerr=[(d["R_futuro"].values - s["R_p5"].values).clip(0),
                                                 (s["R_p95"].values - d["R_futuro"].values).clip(0)],
                    fmt="none", ecolor="k", capsize=3, lw=1)
    ax.set_yticks(y); ax.set_yticklabels(d["zone_id"]); ax.set_xlim(0, 1)
    ax.set_xlabel("Indice di rischio [0-1]"); ax.legend(); ax.grid(alpha=0.3, axis="x")
    ax.set_title("Graduatoria di rischio" + (" (barre: 5-95 pct. sui pesi)" if sens is not None else ""))
    return ax


def make_risk_map(risk_gdf, column="R_futuro", title="Rischio", cmap="YlOrRd", show_grid_from=None):
    """Mappa folium delle zone colorate per rischio (basemap stradale/satellitare, griglia del modello opzionale)."""
    import folium
    from branca.colormap import LinearColormap
    g = risk_gdf.to_crs(4326).copy()
    cols = [matplotlib.colors.to_hex(plt.get_cmap(cmap)(x)) for x in np.linspace(0, 1, 9)]
    cm = LinearColormap(cols, vmin=0, vmax=1, caption=title)
    b = g.total_bounds
    m = folium.Map(location=[(b[1] + b[3]) / 2, (b[0] + b[2]) / 2], zoom_start=12, tiles=None, control_scale=True)
    folium.TileLayer("OpenStreetMap", name="Stradale (OSM)").add_to(m)
    folium.TileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
                     attr="Esri World Imagery", name="Satellite / ortofoto (Esri)").add_to(m)
    keep = ["zone_id", column, "H_futuro", "E", "V", "classe_storico", "classe_futuro", "geometry"]
    gj = g[[c for c in dict.fromkeys(keep) if c in g.columns]].copy()
    for c in gj.columns:
        if c == "geometry": continue
        gj[c] = gj[c].astype(str) if (gj[c].dtype == object or str(gj[c].dtype) == "category") else gj[c].round(3)
    folium.GeoJson(gj.to_json(), name=title,
                   style_function=lambda f: dict(fillColor=cm(float(f["properties"][column])), color="black",
                                                 weight=1, fillOpacity=0.65),
                   tooltip=folium.GeoJsonTooltip([c for c in gj.columns if c != "geometry"])).add_to(m)
    if show_grid_from is not None:
        folium.GeoJson(delta_grid_gdf(show_grid_from)[["geometry"]].to_json(), name="Griglia del modello",
                       style_function=lambda f: dict(fillOpacity=0, color="blue", weight=1, dashArray="4")).add_to(m)
    cm.add_to(m); folium.LayerControl(collapsed=False).add_to(m)
    m.fit_bounds([[b[1], b[0]], [b[3], b[2]]])
    return m


def save_risk(risk_gdf, sens=None, outdir="/content/edh_output"):
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    g = risk_gdf.copy()
    for c in ("classe_storico", "classe_futuro"):
        g[c] = g[c].astype(str)
    g.to_file(out / f"rischio_{g['hazard'].iloc[0]}.gpkg", driver="GPKG")
    g.drop(columns="geometry").to_csv(out / f"rischio_{g['hazard'].iloc[0]}.csv", index=False)
    if sens is not None:
        sens.to_csv(out / f"rischio_{g['hazard'].iloc[0]}_sensibilita.csv")
    return out
