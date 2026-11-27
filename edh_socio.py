import warnings
import numpy as np
import pandas as pd
import geopandas as gpd
import shapely

def point_zone(lat, lon, radius_km=1.0, name="punto"):
    if radius_km <= 0:
        raise ValueError("Il raggio deve essere positivo")
    p = gpd.GeoDataFrame({"zone_id": [name]}, geometry=[shapely.Point(lon, lat)], crs=4326)
    utm = p.estimate_utm_crs()
    return gpd.GeoDataFrame({"zone_id": [name]}, geometry=p.to_crs(utm).buffer(radius_km * 1000).to_crs(4326), crs=4326)

def aggregate_counts(zones, source, count_cols, id_col="zone_id", min_coverage=0.9):
    if not zones[id_col].is_unique:
        raise ValueError(f"{id_col} non univoco")
    crs = zones.estimate_utm_crs()
    z = zones[[id_col, "geometry"]].to_crs(crs)
    s = source[list(count_cols) + ["geometry"]].to_crs(crs).copy()
    s["_area_src"] = s.geometry.area
    inter = gpd.overlay(z, s, how="intersection", keep_geom_type=True)
    frac = inter.geometry.area / inter["_area_src"]
    for c in count_cols:
        inter[c] = inter[c] * frac
    out = inter.groupby(id_col)[list(count_cols)].sum().reindex(zones[id_col].values)
    zone_area = z.set_index(id_col).geometry.area
    cov = (inter.geometry.area.groupby(inter[id_col]).sum() / zone_area).reindex(zones[id_col].values).fillna(0.0)
    low = cov[cov < min_coverage]
    if len(low):
        warnings.warn(f"Copertura delle sorgenti sotto {min_coverage:.0%} per le zone {list(low.index)[:5]}")
    return out, cov

def zone_demography(zones, source, total_col, elderly_col, id_col="zone_id", min_coverage=0.9):
    c, cov = aggregate_counts(zones, source, [total_col, elderly_col], id_col, min_coverage)
    area_km2 = zones[[id_col, "geometry"]].to_crs(zones.estimate_utm_crs()).set_index(id_col).geometry.area.reindex(c.index) / 1e6
    out = pd.DataFrame({"popolazione": c[total_col], "anziani": c[elderly_col]})
    out["anziani_pct"] = np.where(out["popolazione"] > 0, 100 * out["anziani"] / out["popolazione"], np.nan)
    out["densita_ab_km2"] = out["popolazione"] / area_km2
    out["copertura_demografia"] = cov
    return out

def raster_zonal_mean(da, zones, raster_crs, valid_range=(0, 100), id_col="zone_id", x="x", y="y", min_valid=0.8):
    z = zones.to_crs(raster_crs)
    xs, ys = da[x].values, da[y].values
    rows = []
    for zid, geom in zip(z[id_col], z.geometry):
        minx, miny, maxx, maxy = geom.bounds
        ix = np.where((xs >= minx) & (xs <= maxx))[0]
        iy = np.where((ys >= miny) & (ys <= maxy))[0]
        mask_ok = len(ix) and len(iy)
        if mask_ok:
            X, Y = np.meshgrid(xs[ix], ys[iy])
            inside = shapely.contains_xy(geom, X, Y)
            vals = da.isel({y: iy, x: ix}).values.astype(float)[inside]
        if not mask_ok or vals.size == 0:
            c = geom.centroid
            j, i = int(np.abs(ys - c.y).argmin()), int(np.abs(xs - c.x).argmin())
            vals = np.array([float(da.isel({y: j, x: i}).values)])
        ok = np.isfinite(vals) & (vals >= valid_range[0]) & (vals <= valid_range[1])
        frac = float(ok.mean())
        mean = float(vals[ok].mean()) if frac >= min_valid and ok.any() else np.nan
        rows.append({id_col: zid, "media": mean, "pixel": int(vals.size), "valid_frac": frac})
    return pd.DataFrame(rows).set_index(id_col)

def build_zone_table(zones, demography, impervious=None, tree_cover=None, sensitive=None, id_col="zone_id"):
    if not zones[id_col].is_unique:
        raise ValueError(f"{id_col} non univoco")
    t = zones.set_index(id_col)
    t = t.join(demography[["popolazione", "anziani_pct"]])
    fonti = {"popolazione": "conteggi ISTAT ripartiti per area", "anziani_pct": "anziani / popolazione dai conteggi"}
    if impervious is not None:
        t["impermeabilizzazione_pct"] = impervious["media"]; fonti["impermeabilizzazione_pct"] = "media dei pixel validi"
    if tree_cover is not None:
        t["verde_pct"] = tree_cover["media"]; fonti["verde_pct"] = "copertura arborea (chioma), non include prati"
    if sensitive is not None:
        t["funzioni_sensibili"] = sensitive["funzioni_sensibili"]; fonti["funzioni_sensibili"] = "conteggio punti"
    out = gpd.GeoDataFrame(t.reset_index(), geometry="geometry", crs=zones.crs)
    out.attrs["fonti"] = fonti
    return out
