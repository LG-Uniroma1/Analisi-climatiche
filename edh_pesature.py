# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Pesature delle statistiche tra celle (AC-09): tre pesature distinte, area di intersezione cella-zona, regole di selezione e di aggregazione dichiarate.

Tre pesature, mai confuse tra loro (ciascuna risponde a una domanda diversa):
- 'area'        peso = area (km2, proiezione equivalente EPSG:6933) dell'intersezione tra la cella e l'unione delle zone: media d'area fisica.
                Senza geometria resta il ripiego cos(latitudine), valido solo per griglie regolari lon/lat, dichiarato nella regola.
- 'popolazione' peso = popolazione della zona ripartita sulle celle in proporzione all'area dell'intersezione (ipotesi di densita uniforme dentro la zona):
                media esperta dagli abitanti, non dal territorio. Conserva la popolazione se la zona e tutta dentro la griglia (popolazione_coperta_pct la verifica).
- 'celle'       peso = 1 per ogni cella con intersezione positiva (conteggio semplice, senza riguardo all'estensione dell'intersezione).
Una cella puo essere COLORATA nella mappa (map_selection_rule: la cella interseca l'area in almeno un punto) senza avere peso positivo nell'aggregazione
(aggregation_rule: peso uguale a 0 se l'intersezione ha area nulla, per esempio se tocca solo il bordo). Le due regole sono salvate separatamente.
Mediana e quartili pesati restano quelli di quantile_pesato (posizione p_i = (somma cumulata dei pesi - w_i/2) / somma dei pesi, interpolazione lineare):
con pesi uguali coincidono con la mediana semplice; minimo e massimo sono sui valori delle sole celle con peso positivo.
Nessun comportamento esistente cambia: edh_report_indici_nuovi continua a usare cos(lat) sulla maschera dei centri se non si passano pesi.
Non provato con dati EDH reali ne con zone ISTAT reali: solo geometrie sintetiche.
"""
import numpy as np
import xarray as xr

PESATURE = ("area", "popolazione", "celle")
CRS_AREA = 6933

REGOLA_MAPPA = {
    "intersezione_qualsiasi_punto": "la cella e colorata se il suo poligono interseca la geometria dell'area in almeno un punto (anche solo sul bordo); scopo: contesto visivo",
    "centro_in_geometria": "la cella e colorata solo se il suo centro cade dentro la geometria (maschera dell'estrazione); comportamento originale",
}
REGOLA_AGGREGAZIONE = {
    "cos_lat_centri": "media e quantili con peso cos(latitudine) sulle celle con centro dentro la geometria; ripiego valido per griglie regolari lon/lat (comportamento originale)",
    "area_intersezione": "peso = area km2 dell'intersezione cella-zona (EPSG:6933); le celle con intersezione di area nulla hanno peso 0 anche se colorate",
    "popolazione_ripartita": "peso = popolazione della zona ripartita sulle celle in proporzione all'area dell'intersezione (densita uniforme nella zona)",
    "celle_contate": "peso = 1 per ogni cella con intersezione di area positiva; nessuna ponderazione per estensione o abitanti",
}
REGOLA_QUANTILE = ("quantile pesato: valori ordinati, posizione p_i = (somma cumulata dei pesi - w_i/2) / somma dei pesi, interpolazione lineare; "
                   "con pesi uguali coincide con la mediana semplice; minimo e massimo solo sulle celle con peso positivo")


def quantile_pesato(v, w, q):
    """Quantile q (0-1) pesato (v. REGOLA_QUANTILE). Ignora valori o pesi non finiti e pesi nulli. NaN senza dati."""
    v, w = np.asarray(v, dtype=float).ravel(), np.asarray(w, dtype=float).ravel()
    ok = np.isfinite(v) & np.isfinite(w) & (w > 0)
    if not ok.any():
        return float("nan")
    v, w = v[ok], w[ok]
    o = np.argsort(v, kind="stable"); v, w = v[o], w[o]
    pos = (np.cumsum(w) - 0.5 * w) / w.sum()
    return float(np.interp(q, pos, v))


# ----------------------------------------------------------------------------------------------------------------------
# Geometria
# ----------------------------------------------------------------------------------------------------------------------
def _geometrie(area):
    """Geometrie valide in EPSG:4326 (lista shapely) da GeoDataFrame/GeoSeries; [] se mancano."""
    if area is None or len(area) == 0:
        return []
    g = area.geometry if hasattr(area, "geometry") else area
    if getattr(g, "crs", None) is not None:
        g = g.to_crs(4326)
    g = g[~(g.isna() | g.is_empty)]
    return list(g.values)


def _proietta(geoms, da=4326):
    import geopandas as gpd
    return list(gpd.GeoSeries(geoms, crs=da).to_crs(CRS_AREA).values)


def _celle(lat, lon):
    import edh_climate as E
    polys = np.empty(len(lat) * len(lon), dtype=object)
    polys[:] = list(E._cell_polys(np.asarray(lat), np.asarray(lon)))
    return polys


def area_celle_km2(lat, lon):
    """Area (km2) di ogni cella intera (matrice len(lat) x len(lon)), proiezione equivalente EPSG:6933."""
    import shapely
    polys = _proietta(list(_celle(lat, lon)))
    return (shapely.area(np.array(polys, dtype=object)) / 1e6).reshape(len(lat), len(lon))


def area_intersezione_km2(lat, lon, area):
    """Area (km2) dell'intersezione tra ogni cella e l'unione delle geometrie di area (matrice len(lat) x len(lon)); None senza geometrie valide.
    L'unione evita il doppio conteggio di zone sovrapposte."""
    import shapely
    geoms = _geometrie(area)
    if not geoms:
        return None
    union = _proietta([shapely.union_all(geoms)])[0]
    polys = np.array(_proietta(list(_celle(lat, lon))), dtype=object)
    return (shapely.area(shapely.intersection(polys, union)) / 1e6).reshape(len(lat), len(lon))


def popolazione_per_cella(lat, lon, zone, col="popolazione"):
    """Popolazione per cella (matrice) ripartendo quella di ogni zona in proporzione all'area dell'intersezione con le celle (densita uniforme nella zona).
    Ritorna (matrice, dict(popolazione_totale, popolazione_assegnata, popolazione_coperta_pct)). La parte di una zona fuori dalla griglia non e assegnata."""
    import shapely
    if zone is None or col not in zone.columns:
        raise ValueError(f"pesatura per popolazione: servono le zone con la colonna '{col}'")
    polys = np.array(_proietta(list(_celle(lat, lon))), dtype=object)
    out = np.zeros(len(lat) * len(lon))
    tot = 0.0
    g = zone.geometry
    g = g.to_crs(4326) if getattr(g, "crs", None) is not None else g
    gp = _proietta(list(g.values))
    for geom, pop in zip(gp, zone[col].astype(float).values):
        if geom is None or geom.is_empty or not np.isfinite(pop):
            continue
        tot += pop
        az = shapely.area(geom)
        if az <= 0:
            continue
        out += pop * shapely.area(shapely.intersection(polys, geom)) / az
    return out.reshape(len(lat), len(lon)), dict(popolazione_totale=float(tot), popolazione_assegnata=float(out.sum()),
                                                  popolazione_coperta_pct=float(100 * out.sum() / tot) if tot > 0 else float("nan"))


# ----------------------------------------------------------------------------------------------------------------------
# Pesi e regole
# ----------------------------------------------------------------------------------------------------------------------
def regole(pesatura, geometria, aggiunte=None):
    """dict con map_selection_rule e aggregation_rule SEPARATE (id e testo), usato in report, manifest e tabelle."""
    if pesatura == "cos_lat":
        agg = "cos_lat_centri"
    else:
        agg = {"area": "area_intersezione", "popolazione": "popolazione_ripartita", "celle": "celle_contate"}[pesatura]
    mp = "intersezione_qualsiasi_punto" if geometria else "centro_in_geometria"
    d = {"map_selection_rule": {"id": mp, "descrizione": REGOLA_MAPPA[mp]},
         "aggregation_rule": {"id": agg, "descrizione": REGOLA_AGGREGAZIONE[agg], "quantili": REGOLA_QUANTILE}}
    if aggiunte:
        d.update(aggiunte)
    return d


def regole_predefinite(res=None):
    """Regole effettive del comportamento di default (nessun peso passato): selezione per intersezione se il gancio edh_gridarea e attivo e c'e la geometria."""
    import edh_gridarea as GA
    import edh_gridmap as G
    geom = bool(res is not None and hasattr(res, "get") and res.get("gdf") is not None and G.cell_stats is GA._wrapped)
    r = regole("cos_lat", geom)
    return r


def pesi(lat, lon, pesatura="area", area=None, zone=None, mask=None):
    """Matrice dei pesi (DataArray latitude x longitude) e regole. area: GeoDataFrame/GeoSeries delle zone; zone: GeoDataFrame con 'popolazione' (default: area).
    Con geometria il peso e zero fuori dall'intersezione. Senza geometria: 'area' usa cos(lat) sulla maschera dei centri (ripiego dichiarato), 'celle' conta le celle
    della maschera, 'popolazione' non e calcolabile (ValueError)."""
    if pesatura not in PESATURE:
        raise ValueError(f"pesatura sconosciuta: {pesatura!r}; ammesse {PESATURE}")
    lat, lon = np.asarray(lat, dtype=float), np.asarray(lon, dtype=float)
    ins = area_intersezione_km2(lat, lon, area if area is not None else zone)
    extra = {}
    if ins is None:
        if pesatura == "popolazione":
            raise ValueError("pesatura per popolazione: servono le geometrie delle zone")
        m = np.ones((len(lat), len(lon)), bool) if mask is None else np.asarray(getattr(mask, "values", mask)) > 0.5
        w = np.broadcast_to(np.cos(np.deg2rad(lat))[:, None], m.shape) if pesatura == "area" else np.ones(m.shape)
        w = np.where(m, w, 0.0)
        r = regole("cos_lat" if pesatura == "area" else pesatura, False)
        if pesatura == "celle":
            r["aggregation_rule"]["descrizione"] = "peso = 1 per ogni cella con centro dentro la geometria (senza geometria non si calcola l'intersezione)"
    else:
        if pesatura == "area":
            w = ins
        elif pesatura == "celle":
            w = (ins > 0).astype(float)
        else:
            w, info = popolazione_per_cella(lat, lon, zone if zone is not None else area)
            extra = info
        n_col = int((ins > 0).sum()) if ins is not None else 0
        r = regole(pesatura, True, dict(extra, celle_con_intersezione=n_col, celle_con_peso_positivo=int((w > 0).sum())))
    da = xr.DataArray(np.asarray(w, dtype=float), coords={"latitude": lat, "longitude": lon}, dims=("latitude", "longitude"), name=f"peso_{pesatura}")
    da.attrs.update(pesatura=pesatura, **{k: v["id"] for k, v in r.items() if isinstance(v, dict) and "id" in v})
    return da, r


def statistiche_pesate(mappa, pesi_):
    """Statistiche tra celle di una mappa 2D con pesi (DataArray stesse coordinate): n_celle (peso > 0 e valore finito), peso_totale, minimo, p25, mediana, media, p75, massimo.
    Le celle con peso 0 (colorate per contesto ma non aggregate) non entrano nemmeno nel minimo e nel massimo."""
    v = mappa.transpose("latitude", "longitude").values.astype(float)
    w = pesi_.transpose("latitude", "longitude").reindex_like(mappa.transpose("latitude", "longitude")).values.astype(float)
    ok = np.isfinite(v) & np.isfinite(w) & (w > 0)
    if not ok.any():
        return dict(n_celle=0, peso_totale=0.0, minimo=np.nan, p25=np.nan, mediana=np.nan, media=np.nan, p75=np.nan, massimo=np.nan)
    return dict(n_celle=int(ok.sum()), peso_totale=float(w[ok].sum()), minimo=float(v[ok].min()), p25=quantile_pesato(v[ok], w[ok], 0.25),
                mediana=quantile_pesato(v[ok], w[ok], 0.5), media=float(np.sum(v[ok] * w[ok]) / np.sum(w[ok])),
                p75=quantile_pesato(v[ok], w[ok], 0.75), massimo=float(v[ok].max()))


def confronto_pesature(mappa, area=None, zone=None, mask=None, pesature=PESATURE):
    """DataFrame lungo: una riga per pesatura (area, popolazione, celle) con le statistiche e le regole di aggregazione. Le pesature non calcolabili
    (per esempio popolazione senza zone) hanno nota e valori NaN: non sono sostituite in silenzio da un'altra pesatura."""
    import pandas as pd
    righe = []
    lat, lon = mappa["latitude"].values, mappa["longitude"].values
    for p in pesature:
        r = dict(pesatura=p, n_celle=0, peso_totale=np.nan, minimo=np.nan, p25=np.nan, mediana=np.nan, media=np.nan, p75=np.nan, massimo=np.nan,
                 aggregation_rule="", map_selection_rule="", nota="")
        try:
            w, reg = pesi(lat, lon, p, area=area, zone=zone, mask=mask)
            r.update(statistiche_pesate(mappa, w))
            r.update(aggregation_rule=reg["aggregation_rule"]["id"], map_selection_rule=reg["map_selection_rule"]["id"])
            if "popolazione_coperta_pct" in reg:
                r["nota"] = f"popolazione assegnata alla griglia: {reg['popolazione_coperta_pct']:.1f}%"
        except ValueError as e:
            r["nota"] = f"non calcolabile: {e}"
        righe.append(r)
    return pd.DataFrame(righe)
