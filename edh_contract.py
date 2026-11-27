"""Contratto dei dati del flusso EDH: nomi, unita, dimensioni, convenzioni temporali e controlli tra i moduli.

Fonte unica per le interfacce tra edh_climate, edh_radiation, edh_risk_sun, edh_risk_norm, edh_socio, edh_windows_ranges,
edh_weather_years. Non importa i moduli del progetto (solo numpy, pandas, xarray, geopandas): i valori sono quelli letti nei
moduli e vengono confrontati con verify_against_modules(). Unita e semantica temporale dei dati EDH sono ATTESE, non verificate.
"""
import re
import warnings
import numpy as np
import pandas as pd
import xarray as xr
import geopandas as gpd
from shapely.geometry import box

CONTRACT_VERSION = "1.0"
CRS = 4326
STAMP = "end"   # ASSUNTO: ogni valore riferito all'ora che termina al timestamp (T istantanea, flussi medi sull'ora precedente)

RAW_VARS = {"t2m": "K", "d2m": "K", "u10": "m s-1", "v10": "m s-1", "avg_tprate": "kg m-2 s-1", "lsm": "1", "orog": "m"}
DERIVED_VARS = {"t2m_c": "degC", "d2m_c": "degC", "rh": "%", "wind10": "m s-1", "wdir": "deg", "pr_mm_h": "mm h-1"}
RADIATION_FIELDS = {"ghi": "W m-2", "refl": "W m-2", "ld": "W m-2", "lu": "W m-2", "toa": "W m-2", "dirh": "W m-2",
                    "skt_c": "degC", "tcc": "1"}

WEATHER_COLUMNS = ["temp_air", "temp_dew", "relative_humidity", "pressure", "wind_speed", "wind_direction",
                   "ghi", "dni", "dhi", "infrared"]
WEATHER_UNITS = {"temp_air": "degC", "temp_dew": "degC", "relative_humidity": "%", "pressure": "Pa", "wind_speed": "m/s",
                 "wind_direction": "deg", "ghi": "W/m2", "dni": "W/m2", "dhi": "W/m2", "infrared": "W/m2"}

COMBINED_KEYS = {"h_utci_ge32", "h_utci_ge38", "h_wbgt_ge28", "h_wbgt_ge31"}   # chiavi derivate (sole/ombra): vietate come indicatori grezzi
DAY_COUNT_IND = {"summer_days", "hot_days", "very_hot_days", "tropical_nights", "frost_days", "heatwave_days", "heatwave_events",
                 "heatwave_maxlen", "wet_days", "heavy_rain_days", "cdd_dry"}
HOUR_IND_RE = re.compile(r"^h_[A-Za-z0-9_]+_ge\d+$")
NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")

EV_COLUMNS = {"popolazione": (0, None), "densita_ab_km2": (0, None), "anziani_pct": (0, 100), "impermeabilizzazione_pct": (0, 100),
              "verde_pct": (0, 100), "funzioni_sensibili": (0, None), "ombra_pct": (0, 100)}


# ------------------------------------------------------------------ zone
def ensure_zone_id(gdf, id_col="name"):
    """Copia con colonna 'zone_id' (str, univoca) da id_col, dall'indice se id_col manca. E.geom_from_* usa 'name'."""
    g = gdf.copy()
    if "zone_id" not in g.columns:
        g["zone_id"] = g[id_col] if id_col in g.columns else g.index
    g["zone_id"] = g["zone_id"].astype(str)
    if g["zone_id"].duplicated().any():
        raise ValueError(f"zone_id duplicati: {sorted(g.loc[g['zone_id'].duplicated(), 'zone_id'])[:5]}")
    return g


def check_zones(zones, need_ev=False, ev_cols=None):
    """Zone valide: zone_id univoco, EPSG:4326, poligoni validi e, se need_ev, colonne E/V entro gli intervalli del contratto."""
    p = []
    if "zone_id" not in zones.columns:
        raise ValueError("Manca la colonna 'zone_id' (vedi ensure_zone_id)")
    if zones["zone_id"].isna().any() or zones["zone_id"].duplicated().any():
        p.append("zone_id mancanti o duplicati")
    if zones.crs is None or zones.crs.to_epsg() != CRS:
        p.append(f"CRS deve essere EPSG:{CRS}")
    if zones.geometry.isna().any() or zones.geometry.is_empty.any() or not zones.geometry.is_valid.all():
        p.append("geometrie mancanti, vuote o non valide")
    elif not zones.geom_type.isin(["Polygon", "MultiPolygon"]).all():
        p.append("le zone devono essere poligoni (per un punto usare edh_socio.point_zone)")
    for c in (ev_cols or (list(EV_COLUMNS) if need_ev else [])):
        if c not in zones.columns:
            p.append(f"colonna '{c}' assente")
            continue
        lo, hi = EV_COLUMNS[c]
        x = pd.to_numeric(zones[c], errors="coerce")
        if x.isna().sum() > zones[c].isna().sum():
            p.append(f"'{c}': valori non numerici")
        v = x.dropna()
        if len(v) and ((lo is not None and v.min() < lo) or (hi is not None and v.max() > hi)):
            p.append(f"'{c}' fuori intervallo [{lo}, {hi}]: min {v.min():g}, max {v.max():g}")
    if p:
        raise ValueError("; ".join(p))
    return True


def extraction_bbox(zones, pad_cells=1, res_deg=0.044):
    """Rettangolo che copre le zone piu pad_cells celle: da passare a edh_climate.extract (estrazione per AREA, anche per un punto)."""
    w, s, e, n = zones.to_crs(CRS).total_bounds
    pad = pad_cells * res_deg
    return gpd.GeoDataFrame({"name": ["bbox"]}, geometry=[box(w - pad, s - pad, e + pad, n + pad)], crs=CRS)


def check_extraction(zones, field):
    """Il campo (Dataset/DataArray con latitude, longitude) deve essere una griglia che copre le zone (celle intere, non punti)."""
    if not {"latitude", "longitude"} <= set(field.dims):
        raise ValueError("Estrazione per AREA richiesta (dimensioni latitude e longitude), non per punti ('site')")
    lat, lon = field["latitude"].values, field["longitude"].values
    if len(lat) < 2 or len(lon) < 2:
        raise ValueError("Griglia con meno di 2 celle per asse: allarga l'area (extraction_bbox)")
    rl, ro = float(np.abs(np.diff(lat)).mean()), float(np.abs(np.diff(lon)).mean())
    w, s, e, n = zones.to_crs(CRS).total_bounds
    if lat.min() - rl / 2 > s or lat.max() + rl / 2 < n or lon.min() - ro / 2 > w or lon.max() + ro / 2 < e:
        raise ValueError("La griglia estratta non copre tutte le zone: usare extraction_bbox(zones)")
    return True


# ------------------------------------------------------------------ indicatori e risultati
def _problems_indicators(ind, years, label):
    p = []
    if "year" not in ind.dims:
        return [f"{label}: manca la dimensione 'year'"]
    y = ind["year"].values
    if not np.issubdtype(y.dtype, np.integer):
        p.append(f"{label}: 'year' non e intero")
    elif len(set(y.tolist())) != len(y) or (np.diff(y) <= 0).any():
        p.append(f"{label}: anni duplicati o non ordinati")
    elif years:
        miss = sorted(set(range(years[0], years[1] + 1)) - set(y.tolist()))
        extra = sorted(set(y.tolist()) - set(range(years[0], years[1] + 1)))
        if miss:
            p.append(f"{label}: anni mancanti {miss[:5]}")
        if extra:
            p.append(f"{label}: anni fuori finestra {extra[:5]}")
    if not ("site" in ind.dims or {"latitude", "longitude"} <= set(ind.dims)):
        p.append(f"{label}: servono 'site' oppure 'latitude' e 'longitude'")
    for ax in ("latitude", "longitude"):
        if ax in ind.dims and not ind[ax].to_index().is_monotonic_increasing:
            p.append(f"{label}: '{ax}' non crescente")
    for v in ind.data_vars:
        a = ind[v]
        if v in COMBINED_KEYS:
            p.append(f"{label}: '{v}' e una chiave derivata (sole/ombra), non un indicatore grezzo")
        if not NAME_RE.match(v):
            p.append(f"{label}: nome non valido '{v}'")
        if "year" not in a.dims:
            p.append(f"{label}: '{v}' senza 'year'")
            continue
        lim = 8784 if HOUR_IND_RE.match(v) else (366 if v in DAY_COUNT_IND else None)
        if lim is not None:
            mn, mx = float(a.min()), float(a.max())
            if mn < 0 or mx > lim:
                p.append(f"{label}: '{v}' fuori [0, {lim}] (min {mn:g}, max {mx:g})")
    return p


def check_indicators(ind, years=None, label="ind"):
    p = _problems_indicators(ind, years, label)
    if p:
        raise ValueError("; ".join(p))
    return True


def check_res(res):
    """Il dizionario 'res' del flusso: ind_h, ind_f, windows = ((h0, h1), (f0, f1)), stessa griglia, anni completi."""
    miss = [k for k in ("ind_h", "ind_f", "windows") if k not in res]
    if miss:
        raise ValueError(f"res senza chiavi: {miss}")
    w = res["windows"]
    ok = (len(w) == 2 and all(len(x) == 2 and all(isinstance(v, (int, np.integer)) and not isinstance(v, bool) for v in x) for x in w))
    if not ok:
        raise ValueError("windows deve essere ((anno_inizio, anno_fine), (anno_inizio, anno_fine)) con interi")
    p = []
    if not (w[0][0] <= w[0][1] and w[1][0] <= w[1][1] and w[0][1] < w[1][0]):
        p.append("finestre non ordinate o sovrapposte")
    p += _problems_indicators(res["ind_h"], w[0], "ind_h") + _problems_indicators(res["ind_f"], w[1], "ind_f")
    for d in ("latitude", "longitude", "site"):
        a, b = d in res["ind_h"].dims, d in res["ind_f"].dims
        if a != b:
            p.append(f"'{d}' presente in uno solo tra ind_h e ind_f")
        elif a:
            x, y = res["ind_h"][d].values, res["ind_f"][d].values
            same = np.array_equal(x, y) if d == "site" else (x.shape == y.shape and np.allclose(x, y))
            if not same:
                p.append(f"griglia '{d}' diversa tra ind_h e ind_f")
    if p:
        raise ValueError("; ".join(p))
    return True


# ------------------------------------------------------------------ adattatore verso edh_weather_years
def pressure_from_elevation(elev_m):
    """Pressione (Pa) dell'atmosfera standard alla quota data. edh_climate non estrae la pressione: l'origine va dichiarata."""
    return 101325.0 * (1.0 - 2.25577e-5 * float(elev_m)) ** 5.25588


def weather_frame(d, f, geo, site_elev_m=None, pressure_pa=None):
    """DataFrame orario di UN sito nelle colonne e unita di edh_weather_years (WEATHER_COLUMNS, WEATHER_UNITS).
    d: derive/compute_bio (t2m_c, d2m_c, rh, wind10, wdir); f: radiation_fields (ghi, ld); geo: split_direct_diffuse (bni, dif).
    Indice UTC con df.attrs['stamp']='end': passare a edh_weather_years.normalize_time(df, fuso, stamp=df.attrs['stamp']).
    La pressione deve essere data (pressure_pa) o ricavata dalla quota (site_elev_m): mai assunta in silenzio."""
    src = {"temp_air": (d, "t2m_c"), "temp_dew": (d, "d2m_c"), "relative_humidity": (d, "rh"), "wind_speed": (d, "wind10"),
           "wind_direction": (d, "wdir"), "ghi": (f, "ghi"), "dni": (geo, "bni"), "dhi": (geo, "dif"), "infrared": (f, "ld")}
    parts = {}
    for col, (ds, name) in src.items():
        if name not in ds:
            raise ValueError(f"Variabile '{name}' mancante (serve per '{col}')")
        a = ds[name]
        if "site" in a.dims and a.sizes["site"] == 1:
            a = a.isel(site=0, drop=True)
        if tuple(a.dims) != ("time",):
            raise ValueError(f"'{name}': servono dati di UN solo sito con dimensione 'time' (trovate {tuple(a.dims)})")
        parts[col] = a.to_series()
    idx = parts["temp_air"].index
    if any(not s.index.equals(idx) for s in parts.values()):
        raise ValueError("Indici temporali diversi tra le variabili")
    if len(idx) < 2 or not (np.diff(idx.values) == np.timedelta64(1, "h")).all():
        raise ValueError("La serie deve essere oraria, continua e senza duplicati")
    df = pd.DataFrame(parts)
    df.index = idx.tz_localize("UTC") if idx.tz is None else idx.tz_convert("UTC")
    if pressure_pa is not None:
        df["pressure"], psrc = float(pressure_pa), "valore dato"
    elif site_elev_m is not None:
        df["pressure"], psrc = pressure_from_elevation(site_elev_m), f"atmosfera standard a {float(site_elev_m):g} m"
    else:
        raise ValueError("Pressione assente: passare pressure_pa o site_elev_m")
    df = df[WEATHER_COLUMNS].astype(float)
    df.attrs.update(stamp=STAMP, units=dict(WEATHER_UNITS), pressure_source=psrc, contract=CONTRACT_VERSION)
    return df


# ------------------------------------------------------------------ confronto con i moduli
def verify_against_modules(mods):
    """Confronta le costanti dei moduli reali con il contratto. mods: dict con chiavi tra E, R, W, S, WR, N, SO (moduli importati).
    Ritorna una lista di dict {livello: 'errore'|'avviso', messaggio}. Non solleva eccezioni per le discrepanze."""
    out = []
    add = lambda lv, m: out.append({"livello": lv, "messaggio": m})
    E, W, S, WR, N = (mods.get(k) for k in ("E", "W", "S", "WR", "N"))
    if W is not None and set(W.REQUIRED) != set(WEATHER_COLUMNS):
        add("errore", f"edh_weather_years.REQUIRED diverso dal contratto: {sorted(set(W.REQUIRED) ^ set(WEATHER_COLUMNS))}")
    if S is not None:
        if set(S.BLEND_PAIRS) != COMBINED_KEYS:
            add("errore", f"BLEND_PAIRS diverso da COMBINED_KEYS: {sorted(set(S.BLEND_PAIRS) ^ COMBINED_KEYS)}")
        if WR is not None:
            need = set(S.HAZARD_SUN_CFG["caldo_sole"]) | COMBINED_KEYS
            miss = sorted(k for k in need if k not in WR.RANGE_SPEC)
            if miss:
                add("avviso", f"RANGE_SPEC senza range per: {miss}")
    if E is not None and WR is not None:
        for k in ("historical", "SSP3-7.0"):
            a, b = tuple(E.PERIODS[k]), WR.COVERAGE[k]
            if (int(a[0][:4]), int(a[1][:4])) != tuple(b):
                add("errore", f"Periodo '{k}' diverso tra edh_climate {a} e edh_windows_ranges {b}")
        extra = sorted(k for k in WR.COVERAGE if k not in E.EXPERIMENTS and k != "ERA5")
        if extra:
            add("avviso", f"Esperimenti in edh_windows_ranges ma non in edh_climate.EXPERIMENTS: {extra}")
    if E is not None and N is not None and set(E.EV_CFG) != set(N.EV_SPEC):
        add("avviso", f"Colonne E/V diverse: edh_climate.EV_CFG {sorted(set(E.EV_CFG) - set(N.EV_SPEC))} "
                      f"contro edh_risk_norm.EV_SPEC {sorted(set(N.EV_SPEC) - set(E.EV_CFG))}")
    if N is not None:
        bad = sorted(set(N.EV_SPEC) - set(EV_COLUMNS))
        if bad:
            add("errore", f"EV_SPEC usa colonne non previste dal contratto: {bad}")
    if E is not None and E.RES_DEG.get("maps", 0.044) != 0.044:
        add("avviso", f"edh_climate.RES_DEG['maps']={E.RES_DEG['maps']}: la correzione di edh_radiation (0.044) vale solo dopo l'import di R")
    return out


def manifest():
    """Descrizione del contratto da salvare con i risultati di ogni esecuzione."""
    return {"versione": CONTRACT_VERSION, "crs": CRS, "stamp": STAMP, "raw": RAW_VARS, "derivate": DERIVED_VARS,
            "radiazione": RADIATION_FIELDS, "meteo": WEATHER_UNITS, "ev": EV_COLUMNS, "chiavi_derivate": sorted(COMBINED_KEYS)}
