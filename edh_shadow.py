# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Ombreggiamento da edifici per zona (ombra_pct) da altezze degli edifici, per il rischio caldo con sole e ombra (edh_risk_sun).

Cosa calcola: per ogni zona la quota media di SPAZIO APERTO (pixel non occupati da edifici) in ombra degli edifici, mediata su posizioni del sole rappresentative
(giorno 15 dei mesi indicati, ore SOLARI indicate; predefinito giugno-agosto, 10-18). E il valore da dare a edh_rischio_sottoindici (shade_col) (colonna 'ombra_pct', 0-100),
che miscela gli indicatori al sole e all'ombra: ombra_pct = quota di spazio/tempo in ombra nelle ore calde.
Metodo: griglia metrica (UTM) con l'altezza dell'ostacolo per pixel; un pixel e in ombra se lungo la direzione del sole c'e un ostacolo piu alto della retta di vista.
Posizione del sole da declinazione (Spencer) e angolo orario in ORA SOLARE: nessuna dipendenza da fuso orario o equazione del tempo.

IPOTESI E LIMITI (da dichiarare nel report):
- terreno piano se non si indica `terreno` (DTM, per esempio TINITALY o Copernicus DEM da edh_terreno): con `terreno` l'altezza dell'ostacolo e la quota del terreno piu l'altezza
  dell'edificio e le ombre dei rilievi sono incluse, ma solo entro max_len_m (300 m predefiniti) e margin_m dalla zona: un monte piu lontano non proietta ombra qui; il DTM e a risoluzione
  piu grossa della griglia d'ombra (10 m, 30 m o 90 m contro 5 m): viene interpolato linearmente e i dettagli sotto la sua risoluzione mancano; un DTM che include gia gli edifici
  (DSM) raddoppierebbe le altezze: serve un modello del terreno nudo;
- solo edifici: alberi e altri ostacoli non sono inclusi (le ombre della vegetazione mancano);
- edifici come blocchi con tetto piatto all'altezza fornita: con tetti a falda e altezza massima l'ombra e sovrastimata (height_factor lo tara);
- le altezze stimate da satellite hanno errori anche di piani interi: ombra_pct_lo/hi mostrano l'effetto di una variazione relativa delle altezze (uncertainty),
  non un intervallo di confidenza;
- ombre solo da edifici entro margin_m dalla zona; posizioni del sole con elevazione sotto min_elev_deg ignorate;
- ombra su spazio aperto, non sulle facciate ne sui tetti; nessun contributo della radiazione diffusa o riflessa;
- CRS degli edifici: se manca, o e dichiarato EPSG:4326 con coordinate in metri, viene dedotto dai valori (gradi = EPSG:4326, metri = EPSG:3857) con un avviso:
  e un'ipotesi da verificare sulla fonte.
Licenza dei dati: dipende dalla fonte delle altezze (vedi GBA_INFO per GlobalBuildingAtlas: CC BY-NC 4.0 dalla scheda del dataset GBA.LoD1).
Non provato con dati reali ne confrontato con il LiDAR o con SOLWEIG.
"""
import edh_cronometri as _CR
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd
import shapely

GBA_INFO = dict(
    fonte="GlobalBuildingAtlas (TUM), poligoni con altezze LoD1 (campo 'height' aggiunto da produce_lod1.py)",
    licenza="CC BY-NC 4.0 (scheda del dataset GBA.LoD1): verificare la licenza degli altri prodotti GBA e di eventuali poligoni derivati da OpenStreetMap (ODbL)",
    note="altezze ricavate da modello, non misurate edificio per edificio: errori possibili; il CRS dei file non e stato verificato (vedi _fix_crs)",
)
HEIGHT_COLUMNS = ("height", "Height", "HEIGHT", "altezza", "h")


# ---------------------------------------------------------------- posizione del sole (ora solare)
def declination_deg(doy):
    """Declinazione solare (gradi) per giorno dell'anno (Spencer 1971, errore sotto circa 0.1 gradi)."""
    g = 2 * np.pi * (np.asarray(doy, float) - 1) / 365.0
    d = (0.006918 - 0.399912 * np.cos(g) + 0.070257 * np.sin(g) - 0.006758 * np.cos(2 * g) + 0.000907 * np.sin(2 * g)
         - 0.002697 * np.cos(3 * g) + 0.00148 * np.sin(3 * g))
    return np.degrees(d)


def sun_position(lat, doy, solar_hour):
    """(elevazione, azimut da nord in senso orario) in gradi, per ORA SOLARE (12 = mezzogiorno solare)."""
    phi = np.deg2rad(lat)
    dec = np.deg2rad(declination_deg(doy))
    h = np.deg2rad((np.asarray(solar_hour, float) - 12.0) * 15.0)
    sin_el = np.sin(phi) * np.sin(dec) + np.cos(phi) * np.cos(dec) * np.cos(h)
    el = np.degrees(np.arcsin(np.clip(sin_el, -1, 1)))
    a_south = np.arctan2(np.sin(h), np.cos(h) * np.sin(phi) - np.tan(dec) * np.cos(phi))
    az = (np.degrees(a_south) + 180.0) % 360.0
    return el, az


def sun_positions(lat, months=(6, 7, 8), solar_hours=tuple(range(10, 19)), day=15, min_elev_deg=10.0):
    """Tabella di posizioni del sole (giorno 'day' dei mesi, ore solari) con elevazione >= min_elev_deg."""
    rows = []
    for m in months:
        doy = int(pd.Timestamp(2025, int(m), int(day)).dayofyear)
        for hr in solar_hours:
            el, az = sun_position(lat, doy, hr)
            if el >= min_elev_deg:
                rows.append({"mese": int(m), "ora_solare": float(hr), "elevazione": float(el), "azimut": float(az)})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- ombre su una griglia di altezze
def shadow_mask(h, res, elev_deg, az_deg, max_len_m=300.0, eps=0.01, terreno=None):
    """Maschera booleana (True = in ombra). h: altezze degli ostacoli (m) su griglia nord in alto (le righe crescono verso sud), res: lato del pixel (m).
    Un pixel e in ombra se un ostacolo a distanza d verso il sole supera h_pixel + d * tan(elevazione). Senza `terreno` il terreno e piano.
    Con `terreno` (quota del suolo in m, stessa forma di h): la superficie e terreno + h; un pixel e in ombra se la superficie a distanza d verso il sole supera
    la superficie del pixel + d * tan(elevazione), quindi le ombre dei rilievi sono incluse; fuori dalla griglia non ci sono ostacoli."""
    h = np.nan_to_num(np.asarray(h, dtype="float32"), nan=0.0)
    if terreno is not None:
        t = np.asarray(terreno, dtype="float64")
        if t.shape != h.shape:
            raise ValueError(f"terreno e altezze hanno forme diverse: {t.shape} e {h.shape}")
        t = np.where(np.isfinite(t), t, np.nanmean(t) if np.isfinite(t).any() else 0.0)
        h = (h.astype("float64") + t - float(t.min())).astype("float32")      # superficie relativa al punto piu basso: stessa fisica, numeri piccoli
    if elev_deg <= 0:
        return np.ones(h.shape, bool)
    tan_el = float(np.tan(np.deg2rad(elev_deg)))
    hmax = float(h.max() - h.min()) if terreno is not None else float(h.max())
    if hmax <= 0:
        return np.zeros(h.shape, bool)
    L = min(hmax / tan_el, max_len_m)
    nmax = int(np.ceil(L / res))
    az = np.deg2rad(az_deg)
    di, dj = -np.cos(az), np.sin(az)
    offsets = []
    for k in range(1, nmax + 1):
        o = (int(round(k * di)), int(round(k * dj)))
        if o != (0, 0) and o not in offsets:
            offsets.append(o)
    H, W = h.shape
    pad = max(max(abs(a), abs(b)) for a, b in offsets) if offsets else 0
    hp = np.pad(h, pad, constant_values=(float(h.min()) - 1.0e4) if terreno is not None else 0.0)   # con il terreno fuori griglia non ci sono ostacoli
    out = np.zeros(h.shape, bool)
    for oi, oj in offsets:
        d = res * np.hypot(oi, oj)
        nb = hp[pad + oi: pad + oi + H, pad + oj: pad + oj + W]
        out |= (nb - d * tan_el) > (h + eps)
    return out


# ---------------------------------------------------------------- griglia, edifici, zone
def make_grid(zones_utm, margin_m, res):
    """Griglia nord in alto che copre le zone piu il margine: (x0, y_top, n_righe, n_colonne). Il centro del pixel (i, j) e (x0 + (j+.5) res, y_top - (i+.5) res)."""
    minx, miny, maxx, maxy = zones_utm.total_bounds
    x0, y_top = minx - margin_m, maxy + margin_m
    ncol = int(np.ceil((maxx + margin_m - x0) / res))
    nrow = int(np.ceil((y_top - (miny - margin_m)) / res))
    if nrow * ncol > 4e7:
        raise ValueError(f"Griglia di {nrow}x{ncol} pixel troppo grande: ridurre il margine, aumentare res o dividere le zone")
    return x0, y_top, nrow, ncol


def _pixel_xy(x0, y_top, res, rows, cols):
    return x0 + (cols + 0.5) * res, y_top - (rows + 0.5) * res


def rasterize_polygons(geoms, values, grid, res, order_ascending=True):
    """Altezza per pixel (0 dove non ci sono poligoni); dove si sovrappongono vince il valore piu alto."""
    x0, y_top, nrow, ncol = grid
    out = np.zeros((nrow, ncol), dtype="float32")
    idx = np.argsort(values) if order_ascending else np.arange(len(values))
    for n in idx:
        g, v = geoms[n], float(values[n])
        minx, miny, maxx, maxy = g.bounds
        j0, j1 = max(int(np.floor((minx - x0) / res)), 0), min(int(np.ceil((maxx - x0) / res)), ncol)
        i0, i1 = max(int(np.floor((y_top - maxy) / res)), 0), min(int(np.ceil((y_top - miny) / res)), nrow)
        if j1 <= j0 or i1 <= i0:
            continue
        ii, jj = np.meshgrid(np.arange(i0, i1), np.arange(j0, j1), indexing="ij")
        X, Y = _pixel_xy(x0, y_top, res, ii, jj)
        m = shapely.contains_xy(g, X, Y)
        if not m.any():   # edificio piu piccolo di un pixel: il pixel del centroide
            c = g.centroid
            ci, cj = int((y_top - c.y) // res), int((c.x - x0) // res)
            if 0 <= ci < nrow and 0 <= cj < ncol:
                out[ci, cj] = max(out[ci, cj], v)
            continue
        sub = out[i0:i1, j0:j1]
        sub[m] = np.maximum(sub[m], v)
    return out


def zone_labels(zones_utm, grid, res, id_col="zone_id"):
    """Etichette intere per pixel (0 = fuori dalle zone, i+1 = zona i-esima)."""
    x0, y_top, nrow, ncol = grid
    lab = np.zeros((nrow, ncol), dtype="int32")
    for n, g in enumerate(zones_utm.geometry.values):
        minx, miny, maxx, maxy = g.bounds
        j0, j1 = max(int(np.floor((minx - x0) / res)), 0), min(int(np.ceil((maxx - x0) / res)), ncol)
        i0, i1 = max(int(np.floor((y_top - maxy) / res)), 0), min(int(np.ceil((y_top - miny) / res)), nrow)
        if j1 <= j0 or i1 <= i0:
            continue
        ii, jj = np.meshgrid(np.arange(i0, i1), np.arange(j0, j1), indexing="ij")
        X, Y = _pixel_xy(x0, y_top, res, ii, jj)
        m = shapely.contains_xy(g, X, Y)
        sub = lab[i0:i1, j0:j1]
        sub[m & (sub == 0)] = n + 1
    return lab


# ---------------------------------------------------------------- ingressi: edifici con altezza
def _fix_crs(gdf):
    """CRS degli edifici. Se manca, o e dichiarato EPSG:4326 ma le coordinate superano +-180/+-90, il CRS e dedotto dai valori:
    gradi (entro +-180/+-90) = EPSG:4326, altrimenti metri = EPSG:3857. E un'ipotesi (con avviso): verificare sulla fonte."""
    b = gdf.total_bounds
    inside_deg = len(gdf) == 0 or (np.nanmax(np.abs(b[[0, 2]])) <= 180 and np.nanmax(np.abs(b[[1, 3]])) <= 90)
    if gdf.crs is None:
        crs = 4326 if inside_deg else 3857
        warnings.warn(f"Edifici senza CRS: dedotto EPSG:{crs} dai valori delle coordinate (verificare sulla fonte)")
        return gdf.set_crs(crs)
    if gdf.crs.to_epsg() == 4326 and not inside_deg:
        warnings.warn("File etichettato EPSG:4326 con coordinate in metri: trattato come EPSG:3857 (ipotesi, verificare sulla fonte)")
        return gdf.set_crs(3857, allow_override=True)
    return gdf


def find_height_column(df, height_col=None):
    if height_col is not None:
        if height_col not in df.columns:
            raise KeyError(f"Colonna altezza '{height_col}' assente: {list(df.columns)[:25]}")
        return height_col
    for c in HEIGHT_COLUMNS:
        if c in df.columns:
            return c
    raise KeyError(f"Colonna dell'altezza non trovata (provate {HEIGHT_COLUMNS}): indicare height_col. Colonne: {list(df.columns)[:25]}")


def load_buildings(path_or_gdf, zones, margin_m=200.0, height_col=None):
    """Edifici (poligoni con altezza) attorno alle zone, in EPSG:4326, con colonna 'altezza_m'. Accetta GeoDataFrame, GeoJSON/GPKG/SHP o Parquet.
    Edifici senza altezza valida (NaN, <= 0) sono scartati e contati nelle attrs: se mancano per piu del 20% e un avviso."""
    if isinstance(path_or_gdf, gpd.GeoDataFrame):
        g = path_or_gdf.copy()
    else:
        p = Path(path_or_gdf)
        g = gpd.read_parquet(p) if p.suffix.lower() == ".parquet" else gpd.read_file(p)
    g = _fix_crs(g)
    col = find_height_column(g, height_col)
    utm = zones.estimate_utm_crs()
    area = shapely.union_all(zones.to_crs(utm).geometry.values).buffer(margin_m)
    g = g.to_crs(utm)
    g = g[g.geometry.notna() & ~g.geometry.is_empty]
    g = g[g.geometry.intersects(area)].copy()
    n_all = len(g)
    hv = pd.to_numeric(g[col], errors="coerce")
    ok = hv.notna() & (hv > 0)
    n_bad = int((~ok).sum())
    if n_all and n_bad / n_all > 0.2:
        warnings.warn(f"{n_bad} edifici su {n_all} senza altezza valida: l'ombra e sottostimata (dato assente in parte dell'area?)")
    g = g[ok.values].copy()
    g["altezza_m"] = hv[ok].astype(float).values
    out = g[["altezza_m", "geometry"]].to_crs(4326)
    out.attrs.update(n_nell_area=int(n_all), n_senza_altezza=n_bad)
    return out


def heights_from_raster(path, grid, res, crs):
    """Altezze (m) da un GeoTIFF (es. GBA.Height) ricampionate sulla griglia con il massimo; nodata e valori negativi = 0. Richiede rasterio."""
    import rasterio
    from rasterio.transform import from_origin
    from rasterio.warp import reproject, Resampling
    x0, y_top, nrow, ncol = grid
    dst = np.zeros((nrow, ncol), dtype="float32")
    with rasterio.open(path) as src:
        if src.crs is None:
            raise ValueError("Raster delle altezze senza CRS")
        reproject(source=rasterio.band(src, 1), destination=dst, dst_transform=from_origin(x0, y_top, res, res), dst_crs=crs,
                  resampling=Resampling.max, src_nodata=src.nodata, dst_nodata=0.0)
    return np.where(np.isfinite(dst) & (dst > 0), dst, 0.0).astype("float32")


# ---------------------------------------------------------------- calcolo per zona
def terreno_su_griglia(terreno, grid, res, crs):
    """Quota del terreno (m) sulla griglia d'ombra (interpolazione bilineare; nodata = NaN). terreno: percorso di un GeoTIFF, coppia (DataArray y,x, crs) di edh_terreno
    oppure array 2D gia sulla griglia."""
    x0, y_top, nrow, ncol = grid
    if isinstance(terreno, np.ndarray):
        if terreno.shape != (nrow, ncol):
            raise ValueError(f"terreno: forma {terreno.shape} diversa dalla griglia {(nrow, ncol)}")
        return terreno.astype("float32")
    import rasterio
    from rasterio.transform import from_origin
    from rasterio.warp import reproject, Resampling
    dst = np.full((nrow, ncol), np.nan, dtype="float32")
    dtr = from_origin(x0, y_top, res, res)
    if isinstance(terreno, (str, Path)):
        with rasterio.open(terreno) as src:
            if src.crs is None:
                raise ValueError("Raster del terreno senza CRS")
            reproject(source=rasterio.band(src, 1), destination=dst, dst_transform=dtr, dst_crs=crs, resampling=Resampling.bilinear, src_nodata=src.nodata, dst_nodata=np.nan)
    else:
        da, dcrs = terreno
        xs, ys = np.asarray(da["x"].values, float), np.asarray(da["y"].values, float)
        dx, dy = abs(float(xs[1] - xs[0])), abs(float(ys[0] - ys[1]))
        a = np.asarray(da.values, dtype="float32")
        if ys[0] < ys[-1]:
            a = a[::-1]
            ys = ys[::-1]
        reproject(source=a, destination=dst, src_transform=from_origin(float(xs[0]) - dx / 2, float(ys[0]) + dy / 2, dx, dy), src_crs=dcrs, src_nodata=np.nan,
                  dst_transform=dtr, dst_crs=crs, dst_nodata=np.nan, resampling=Resampling.bilinear)
    return dst


def _shade_for(h, lab, nz, sunpos, res, max_len_m, open_mask, terreno=None):
    tot = np.bincount(lab[open_mask], minlength=nz + 1)[1:].astype(float)
    acc = np.zeros(nz)
    for el, az in zip(sunpos["elevazione"], sunpos["azimut"]):
        sh = shadow_mask(h, res, el, az, max_len_m, terreno=terreno)
        acc += np.bincount(lab[open_mask & sh], minlength=nz + 1)[1:]
    n = len(sunpos)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(tot > 0, 100.0 * acc / (n * tot), np.nan), tot


@_CR.cronometrata("ombra")
def compute_shade(zones, buildings=None, height_raster=None, res=5.0, margin_m=200.0, months=(6, 7, 8), solar_hours=tuple(range(10, 19)),
                  min_elev_deg=10.0, min_height_m=2.5, height_factor=1.0, uncertainty=0.2, max_len_m=300.0, id_col="zone_id",
                  height_col=None, fonte="altezze fornite dall'utente", licenza="non dichiarata: verificare", terreno=None, fonte_terreno=None):
    """Ombreggiamento per zona. buildings: GeoDataFrame o file (campo altezza), oppure height_raster: GeoTIFF delle altezze (m).
    height_factor: moltiplicatore delle altezze (1.0 = nessuna correzione; tarato, per esempio, sul LiDAR dove disponibile).
    uncertainty: variazione relativa delle altezze per ombra_pct_lo/hi (0 = non calcolare). min_height_m: altezze minori sono rumore e sono ignorate.
    terreno: None (terreno piano, come prima) oppure il modello del terreno (percorso GeoTIFF, coppia (DataArray, crs) di edh_terreno.esegui()["dem"], array sulla griglia):
    l'altezza dell'ostacolo diventa quota del terreno + altezza dell'edificio e le ombre dei rilievi entro max_len_m sono incluse. fonte_terreno: testo per attrs (fonte e licenza del DTM).
    Ritorna DataFrame indicizzato per zona con ombra_pct (0-100), ombra_pct_lo, ombra_pct_hi, area_aperta_pct, edificato_pct e attrs con metodo, ipotesi e fonte."""
    if (buildings is None) == (height_raster is None):
        raise ValueError("Indicare esattamente una fra buildings e height_raster")
    if not zones[id_col].is_unique:
        raise ValueError(f"{id_col} non univoco")
    utm = zones.estimate_utm_crs()
    zu = zones[[id_col, "geometry"]].to_crs(utm)
    grid = make_grid(zu, margin_m, res)
    c = shapely.union_all(zones.to_crs(4326).geometry.values).centroid
    sunpos = sun_positions(c.y, months, solar_hours, min_elev_deg=min_elev_deg)
    if sunpos.empty:
        raise ValueError("Nessuna posizione del sole sopra min_elev_deg per i mesi e le ore indicati")
    info = {}
    if buildings is not None:
        b = load_buildings(buildings, zones, margin_m, height_col)
        info.update(b.attrs)
        bu = b.to_crs(utm)
        h0 = rasterize_polygons(list(bu.geometry.values), bu["altezza_m"].values, grid, res) if len(bu) else np.zeros(grid[2:], "float32")
        n_edifici = int(len(bu))
    else:
        h0 = heights_from_raster(height_raster, grid, res, utm)
        n_edifici = None
    h0 = np.where(h0 >= min_height_m, h0, 0.0).astype("float32")
    if not (h0 > 0).any():
        warnings.warn("Nessun edificio nell'area: ombra_pct = 0 ovunque (non e un risultato misurato ma l'assenza di dati edilizi)")
    quota = None
    if terreno is not None:
        quota = terreno_su_griglia(terreno, grid, res, utm)
        if not np.isfinite(quota).any():
            warnings.warn("Il modello del terreno non copre l'area d'ombra: ombre a terreno piano")
            quota = None
        elif not np.isfinite(quota).all():
            warnings.warn(f"Il modello del terreno manca su {100 * (1 - np.isfinite(quota).mean()):.1f} % della griglia d'ombra: i punti senza quota usano la quota media")
    lab = zone_labels(zu, grid, res, id_col)
    nz = len(zu)
    in_zone = lab > 0
    open_mask = in_zone & (h0 == 0)
    cols = {}
    central, tot = _shade_for(h0 * height_factor, lab, nz, sunpos, res, max_len_m, open_mask, quota)
    cols["ombra_pct"] = central
    if uncertainty and uncertainty > 0:
        cols["ombra_pct_lo"] = _shade_for(h0 * height_factor * (1 - uncertainty), lab, nz, sunpos, res, max_len_m, open_mask, quota)[0]
        cols["ombra_pct_hi"] = _shade_for(h0 * height_factor * (1 + uncertainty), lab, nz, sunpos, res, max_len_m, open_mask, quota)[0]
    zone_px = np.bincount(lab[in_zone], minlength=nz + 1)[1:].astype(float)
    built_px = np.bincount(lab[in_zone & (h0 > 0)], minlength=nz + 1)[1:].astype(float)
    with np.errstate(invalid="ignore", divide="ignore"):
        cols["area_aperta_pct"] = np.where(zone_px > 0, 100.0 * tot / zone_px, np.nan)
        cols["edificato_pct"] = np.where(zone_px > 0, 100.0 * built_px / zone_px, np.nan)
    out = pd.DataFrame(cols, index=zu[id_col].values)
    out.index.name = id_col
    bad = out.index[out["ombra_pct"].isna()].tolist()
    if bad:
        warnings.warn(f"Zone senza spazio aperto nella griglia (zona piu piccola di un pixel o tutta edificata): {bad}. Ridurre res o verificare i dati.")
    out.attrs.update(
        metodo=("ombra su spazio aperto da altezze degli edifici, " + ("terreno da modello digitale (quota del terreno + altezza dell'edificio), " if quota is not None else "terreno piano, ")
                + "tetti piatti, senza vegetazione"), terreno_usato=bool(quota is not None), fonte_terreno=fonte_terreno if quota is not None else None,
        mesi=list(months), ore_solari=list(solar_hours), giorno=15, n_posizioni_sole=int(len(sunpos)), risoluzione_m=float(res), margine_m=float(margin_m),
        min_elev_deg=float(min_elev_deg), min_height_m=float(min_height_m), height_factor=float(height_factor), uncertainty=float(uncertainty),
        fonte_altezze=fonte, licenza_altezze=licenza, n_edifici=n_edifici, **info)
    return out


def attach_to_zones(zones, table, col="ombra_pct", overwrite=False, id_col="zone_id"):
    """Aggiunge a zones ombra_pct (e _lo/_hi) dalla tabella di compute_shade, allineando per zona. Con zone NaN non riempie: il calcolo del rischio lo segnalera."""
    if col in zones.columns and not overwrite:
        raise ValueError(f"La colonna '{col}' esiste gia: usare overwrite=True per sostituirla")
    if set(table.index) != set(zones[id_col]):
        raise ValueError("Le zone della tabella non coincidono con quelle indicate")
    z = zones.copy()
    for c in ("ombra_pct", "ombra_pct_lo", "ombra_pct_hi"):
        if c in table.columns:
            z[c if c != "ombra_pct" else col] = table[c].reindex(z[id_col].values).values
    z.attrs["ombreggiamento"] = {k: v for k, v in table.attrs.items()}
    return z
