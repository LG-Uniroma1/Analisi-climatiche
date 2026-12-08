"""Esposizione e vulnerabilita per zona e per punto da dati ISTAT, Copernicus e ISPRA gia scaricati.

Nessuna funzione scarica dati e nessuna assume nomi di colonna o codici 'nodata' non verificati: i mapping sono espliciti.
Pesatura per area (conteggi ripartiti in proporzione all'area intersecata, percentuali ricalcolate dai conteggi sommati).
"""
import warnings
import numpy as np
import pandas as pd
import geopandas as gpd
import shapely

EV_CFG_FULL = {  # stesso schema di edh_climate.EV_CFG: (gruppo, peso, direzione); densita_ab_km2 come in edh_risk_norm.EV_SPEC
    "densita_ab_km2": ("E", 0.5, +1), "funzioni_sensibili": ("E", 0.5, +1),
    "anziani_pct": ("V", 0.35, +1), "impermeabilizzazione_pct": ("V", 0.35, +1), "verde_pct": ("V", 0.30, -1),
}


# ---------------------------------------------------------------- zone da punto
def point_zone(lat, lon, radius_km=1.0, name="punto"):
    """Zona circolare (buffer in UTM) attorno a un punto; raggio predefinito 1 km."""
    if radius_km <= 0:
        raise ValueError("Il raggio deve essere positivo")
    p = gpd.GeoDataFrame({"zone_id": [name]}, geometry=[shapely.Point(lon, lat)], crs=4326)
    utm = p.estimate_utm_crs()
    return gpd.GeoDataFrame({"zone_id": [name]}, geometry=p.to_crs(utm).buffer(radius_km * 1000).to_crs(4326), crs=4326)


def municipality_zone(lat, lon, comuni, name_col=None, name="comune"):
    """Poligono del comune che contiene il punto (comuni: GeoDataFrame dei confini ISTAT)."""
    pt = gpd.GeoDataFrame(geometry=[shapely.Point(lon, lat)], crs=4326).to_crs(comuni.crs)
    hit = comuni[comuni.geometry.contains(pt.geometry.iloc[0])]
    if hit.empty:
        raise ValueError("Il punto non ricade in nessun comune del file fornito")
    if len(hit) > 1:
        warnings.warn("Il punto ricade in piu poligoni: usato il primo")
    row = hit.iloc[0]
    zid = str(row[name_col]) if name_col else name
    return gpd.GeoDataFrame({"zone_id": [zid]}, geometry=[row.geometry], crs=comuni.crs).to_crs(4326)


def point_zones(lat, lon, mode="radius", radius_km=1.0, comuni=None, name_col=None, name="punto"):
    """mode 'radius' (predefinito) | 'municipality'."""
    if mode == "radius":
        return point_zone(lat, lon, radius_km, name)
    if mode == "municipality":
        if comuni is None:
            raise ValueError("mode='municipality' richiede il GeoDataFrame dei comuni")
        return municipality_zone(lat, lon, comuni, name_col, name)
    raise ValueError("mode: radius | municipality")


# ---------------------------------------------------------------- conteggi per area
def aggregate_counts(zones, source, count_cols, id_col="zone_id", min_coverage=0.9):
    """Ripartisce i conteggi delle geometrie sorgente (sezioni, celle) sulle zone in proporzione all'area intersecata.
    Presuppone sorgenti non sovrapposte. Ritorna (conteggi per zona, copertura = area zona coperta dalle sorgenti)."""
    if not zones[id_col].is_unique:
        raise ValueError(f"{id_col} non univoco")
    crs = zones.estimate_utm_crs()
    z = zones[[id_col, "geometry"]].to_crs(crs)
    s = source[list(count_cols) + ["geometry"]].to_crs(crs).copy()
    s["_area_src"] = s.geometry.area
    if (s["_area_src"] <= 0).any():
        raise ValueError("Geometrie sorgente con area nulla")
    inter = gpd.overlay(z, s, how="intersection", keep_geom_type=True)
    frac = inter.geometry.area / inter["_area_src"]
    n_nan = int(inter[list(count_cols)].isna().any(axis=1).sum())
    if n_nan:
        warnings.warn(f"{n_nan} intersezioni con conteggi mancanti: i totali sono sottostimati")
    for c in count_cols:
        inter[c] = inter[c] * frac
    out = inter.groupby(id_col)[list(count_cols)].sum().reindex(zones[id_col].values)
    zone_area = z.set_index(id_col).geometry.area
    cov = (inter.geometry.area.groupby(inter[id_col]).sum() / zone_area).reindex(zones[id_col].values).fillna(0.0)
    low = cov[cov < min_coverage]
    if len(low):
        warnings.warn(f"Copertura delle sorgenti sotto {min_coverage:.0%} per le zone {list(low.index)[:5]}: i conteggi non coprono tutta la zona")
    return out, cov


def zone_demography(zones, source, total_col, elderly_col, id_col="zone_id", min_coverage=0.9):
    """popolazione, anziani, anziani_pct (dai conteggi sommati), densita (ab/km2) per zona."""
    c, cov = aggregate_counts(zones, source, [total_col, elderly_col], id_col, min_coverage)
    area_km2 = zones[[id_col, "geometry"]].to_crs(zones.estimate_utm_crs()).set_index(id_col).geometry.area.reindex(c.index) / 1e6
    out = pd.DataFrame({"popolazione": c[total_col], "anziani": c[elderly_col]})
    out["anziani_pct"] = np.where(out["popolazione"] > 0, 100 * out["anziani"] / out["popolazione"], np.nan)
    out["densita_ab_km2"] = out["popolazione"] / area_km2
    out["copertura_demografia"] = cov
    return out


# ---------------------------------------------------------------- raster (DataArray con coordinate x, y)
def raster_zonal_mean(da, zones, raster_crs, valid_range=(0, 100), id_col="zone_id", x="x", y="y", min_valid=0.8):
    """Media dei valori validi dei pixel (centri) dentro ogni zona. I valori fuori da valid_range (nodata, codici speciali) diventano NaN.
    da: DataArray 2D (es. aperto con rioxarray); raster_crs: CRS delle coordinate. La media e NaN se i pixel validi sono < min_valid."""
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
            warnings.warn(f"Zona {zid} piu piccola di un pixel: usato il pixel del centroide")
        ok = np.isfinite(vals) & (vals >= valid_range[0]) & (vals <= valid_range[1])
        frac = float(ok.mean())
        mean = float(vals[ok].mean()) if frac >= min_valid and ok.any() else np.nan
        if np.isnan(mean):
            warnings.warn(f"Zona {zid}: pixel validi {frac:.0%} (< {min_valid:.0%}): valore non calcolato")
        rows.append({id_col: zid, "media": mean, "pixel": int(vals.size), "valid_frac": frac})
    return pd.DataFrame(rows).set_index(id_col)


# ---------------------------------------------------------------- funzioni sensibili
def points_from_table(df, lat_col, lon_col, crs=4326, category=None):
    """Tabella con coordinate -> GeoDataFrame di punti. NON esegue geocodifica: righe senza coordinate sono scartate e contate."""
    d = df.copy()
    ok = d[lat_col].notna() & d[lon_col].notna()
    if (~ok).any():
        warnings.warn(f"{int((~ok).sum())} righe senza coordinate scartate")
    g = gpd.GeoDataFrame(d[ok].copy(), geometry=gpd.points_from_xy(d.loc[ok, lon_col], d.loc[ok, lat_col]), crs=crs).to_crs(4326)
    if category is not None:
        g["categoria"] = category
    return g


def osm_duplicati(osm, official, dedupe_m=50, category_col="categoria"):
    """Maschera (array booleano) dei punti OSM entro dedupe_m metri da un punto ufficiale della stessa categoria. Regola unica di deduplicazione: la usano sia
    merge_sensitive (punti contati) sia edh_mappe_esposizione.punti_funzioni (punti mostrati), cosi punti mostrati e punti contati coincidono."""
    crs = official.estimate_utm_crs()
    ou, fu = osm.to_crs(crs), official.to_crs(crs)
    drop = np.zeros(len(osm), bool)
    for cat in osm[category_col].unique():
        idx = np.where(ou[category_col].values == cat)[0]
        ref = fu[fu[category_col] == cat]
        if len(ref):
            drop[idx] = ou.iloc[idx].geometry.apply(lambda g: bool((ref.distance(g) <= dedupe_m).any())).values
    return drop


def merge_sensitive(official=None, osm=None, dedupe_m=50, category_col="categoria"):
    """Unisce punti ufficiali e OSM (ripiego dichiarato): un punto OSM entro dedupe_m da uno ufficiale della stessa categoria e scartato.
    Ritorna (GeoDataFrame con colonna 'fonte', report) oppure (None, {}) se non ci sono dati."""
    if official is None and osm is None:
        return None, {}
    parts, rep = [], {"ufficiale": 0, "OSM": 0, "OSM_duplicati_scartati": 0}
    off = None
    if official is not None:
        off = official[[category_col, "geometry"]].copy()
        off["fonte"] = "ufficiale"
        parts.append(off)
        rep["ufficiale"] = len(off)
    if osm is not None:
        o = osm[[category_col, "geometry"]].copy()
        o["fonte"] = "OSM"
        if off is not None and len(off) and len(o):
            drop = osm_duplicati(o, off, dedupe_m, category_col)
            rep["OSM_duplicati_scartati"] = int(drop.sum())
            o = o[~drop]
        rep["OSM"] = len(o)
        parts.append(o)
    merged = gpd.GeoDataFrame(pd.concat(parts, ignore_index=True), geometry="geometry", crs=4326)
    return merged, rep


def sensitive_counts(zones, sens, id_col="zone_id", category_weights=None, category_col="categoria"):
    """Funzioni sensibili per zona (punti nel poligono, pesati per categoria) con conteggi per fonte. sens=None -> None."""
    if sens is None:
        return None
    s = sens.to_crs(zones.crs)
    j = gpd.sjoin(s, zones[[id_col, "geometry"]], predicate="within", how="inner")
    w = j[category_col].map(category_weights).fillna(1.0) if category_weights else 1.0
    j = j.assign(_w=w)
    out = pd.DataFrame(index=zones[id_col].values)
    out["funzioni_sensibili"] = j.groupby(id_col)["_w"].sum()
    for f in ("ufficiale", "OSM"):
        out[f"n_{f}"] = j[j["fonte"] == f].groupby(id_col).size() if "fonte" in j else 0
    for c in sorted(pd.unique(s[category_col].dropna())) if category_col in s else []:   # conteggi non pesati per categoria (n_ospedale, n_scuola, n_struttura_anziani): servono al modello multi-sotto-indice
        out[f"n_{c}"] = j[j[category_col] == c].groupby(id_col).size()
    return out.fillna(0.0)


# ---------------------------------------------------------------- assemblaggio
def build_zone_table(zones, demography, impervious=None, tree_cover=None, sensitive=None, id_col="zone_id"):
    """GeoDataFrame zone + attributi E/V. Colonne: popolazione, anziani_pct, impermeabilizzazione_pct, verde_pct (solo chioma arborea),
    funzioni_sensibili (opzionale). Le fonti sono registrate in attrs['fonti']."""
    if not zones[id_col].is_unique:
        raise ValueError(f"{id_col} non univoco")
    t = zones.set_index(id_col)
    t = t.join(demography[["popolazione", "anziani_pct"]])
    fonti = {"popolazione": "conteggi ISTAT ripartiti per area", "anziani_pct": "anziani / popolazione dai conteggi"}
    if impervious is not None:
        t["impermeabilizzazione_pct"] = impervious["media"]; fonti["impermeabilizzazione_pct"] = "media dei pixel validi"
    if tree_cover is not None:
        t["verde_pct"] = tree_cover["media"]; fonti["verde_pct"] = "copertura arborea (chioma), non include prati"
        t["tree_canopy_pct"] = t["verde_pct"]   # nome semantico corretto (AC-09); verde_pct resta come alias retrocompatibile perche chiave di pesi, contratto e norme
        fonti["tree_canopy_pct"] = "uguale a verde_pct: copertura arborea (chioma), distinta dal verde urbano in senso lato (urban_green_space_pct, non calcolato)"
    if sensitive is not None:
        t["funzioni_sensibili"] = sensitive["funzioni_sensibili"]; fonti["funzioni_sensibili"] = "conteggio punti (ufficiali + OSM dichiarati)"
        for c in sensitive.columns:   # conteggi per categoria (non pesati), se presenti
            if c.startswith("n_") and c not in ("n_ufficiale", "n_OSM"):
                t[c] = sensitive[c]
    out = gpd.GeoDataFrame(t.reset_index(), geometry="geometry", crs=zones.crs)
    out.attrs["fonti"] = fonti
    return out


def ev_cfg_for(columns, base=None):
    """Configurazione E/V limitata alle colonne disponibili. Se manca un'intera componente (E o V) errore. Ritorna (cfg, escluse)."""
    base = base or EV_CFG_FULL
    cfg = {k: v for k, v in base.items() if k in columns}
    dropped = sorted(set(base) - set(cfg))
    for g in ("E", "V"):
        if not any(v[0] == g for v in cfg.values()):
            raise ValueError(f"Nessuna colonna disponibile per la componente {g}")
    if dropped:
        warnings.warn(f"Colonne assenti, escluse dalla configurazione E/V (pesi rinormalizzati nel gruppo): {dropped}")
    return cfg, dropped
