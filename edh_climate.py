
# TRASCRIZIONE PARZIALE (solo test) delle funzioni del modulo di rischio di edh_climate.py (Drive id 1TfQUeapZfXP6FjHbWM3Q_VmH1gdSQdyV)
import warnings
import numpy as np, pandas as pd, xarray as xr, geopandas as gpd
from shapely.geometry import box
RES_DEG = {"timeseries": 0.044, "maps": 0.044, "standard": 0.35}
EV_CFG = {"popolazione": ("E", 0.5, +1), "funzioni_sensibili": ("E", 0.5, +1),
 "anziani_pct": ("V", 0.35, +1), "impermeabilizzazione_pct": ("V", 0.35, +1), "verde_pct": ("V", 0.30, -1)}
RISK_CLASSES = ["molto basso", "basso", "medio", "alto", "molto alto"]
def window_mean(ind, y0, y1): return ind.sel(year=slice(y0, y1)).mean("year")
def _cell_polys(lat, lon):
    dlat = float(np.abs(np.diff(lat)).mean()) if len(lat) > 1 else RES_DEG["timeseries"]
    dlon = float(np.abs(np.diff(lon)).mean()) if len(lon) > 1 else RES_DEG["timeseries"]
    LON, LAT = np.meshgrid(lon, lat)
    return [box(lo - dlon / 2, la - dlat / 2, lo + dlon / 2, la + dlat / 2) for la, lo in zip(LAT.ravel(), LON.ravel())]
def delta_grid_gdf(ds2d):
    df = ds2d.transpose("latitude", "longitude", ...).to_dataframe().reset_index()
    return gpd.GeoDataFrame(df, geometry=_cell_polys(ds2d.latitude.values, ds2d.longitude.values), crs=4326)
def _norm_fixed(x, lo, hi): return ((x - lo) / (hi - lo)).clip(0, 1)
def hazard_to_zones(zones, field):
    if "latitude" not in field.dims: raise ValueError("Il modulo di rischio richiede un'estrazione per AREA (griglia), non per punti.")
    fields = list(field.data_vars)
    grid = delta_grid_gdf(field).drop(columns=["latitude", "longitude"], errors="ignore")
    crs = zones.estimate_utm_crs()
    inter = gpd.overlay(zones[["zone_id", "geometry"]].to_crs(crs), grid.to_crs(crs), how="intersection", keep_geom_type=True)
    inter["_a"] = inter.geometry.area
    out = {}
    for v in fields:
        s = inter[inter[v].notna()]
        out[v] = (s[v] * s["_a"]).groupby(s["zone_id"]).sum() / s["_a"].groupby(s["zone_id"]).sum()
    df = pd.DataFrame(out).reindex(zones["zone_id"])
    if df.isna().all(axis=1).any(): warnings.warn("Alcune zone non intersecano la griglia estratta: allarga l'area di estrazione.")
    return df
def prepare_hazard_tables(zones, ind_h, ind_f, windows, indicators):
    hw, fw = windows
    need = [i for i in indicators if i in ind_h.data_vars]
    if set(indicators) - set(need): warnings.warn(f"Indicatori mancanti, ignorati: {sorted(set(indicators) - set(need))}")
    return {"storico": hazard_to_zones(zones, window_mean(ind_h, *hw)[need]),
            "futuro": hazard_to_zones(zones, window_mean(ind_f, *fw)[need])}
def _hazard_score(table, hz_cfg):
    cfg = {k: v for k, v in hz_cfg.items() if k in table.columns}
    tw = sum(v[0] for v in cfg.values())
    return sum((v[0] / tw) * _norm_fixed(table[k], *v[1]) for k, v in cfg.items())
def risk_index(H, E, V, method="geometric", eps=0.02):
    if method == "geometric": return (np.maximum(H, eps) * np.maximum(E, eps) * np.maximum(V, eps)) ** (1 / 3)
    if method == "product": return H * E * V
    if method == "sum": return (H + E + V) / 3
    raise ValueError("method: geometric | product | sum")
