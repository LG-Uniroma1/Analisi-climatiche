# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Correzione di quota con il metodo ESATTO per coppia (zona, cella), applicata alle serie orarie prima degli indicatori.

Per ogni coppia (zona z, cella c del modello che interseca la zona) si calcola DT = -gamma x (quota_zona - quota_cella), con gamma = 6,5 K/km (QUOTA_GRADIENTE_K_KM,
ICAO/ISA) e si somma DT alle serie orarie t2m e d2m (K) della cella: il punto di rugiada si sposta dello stesso DT (umidita relativa circa costante: con |DT| <= 3 K la
variazione di UR e sotto 1 punto percentuale, vedi test). Poi, per ogni coppia, si calcolano gli indicatori annui (edh_climate.indicators_year, UTCI/WBGT/heat index
inclusi), le soglie percentili degli indici nuovi sono ricalcolate sulla serie corretta e la zona aggrega le coppie con gli STESSI pesi d'area di
edh_climate.hazard_to_zones (media pesata sulle sole coppie con valore valido). Un indicatore a soglia (giorni >= soglia) cambia perche cambia la serie, non il suo
valore aggregato: per questo il metodo e esatto per coppia e non lineare sulla media.

Vincoli: la correzione si applica solo con la quota REALE della cella (orografia o geopotenziale dello stesso dataset e griglia; edh_terreno.quota_cella_clima) e con la
quota della zona (terreno, colonna quota_media_m): mai una quota assunta. Una coppia senza una delle due quote ha DT = 0 (valore della cella) e lo stato lo dichiara.

Ordine con la QDM (era5_compare.qdm): la correzione di quota va DOPO la QDM. La QDM del progetto e additiva su t2m e d2m ed e invariante a uno spostamento uniforme
(QDM(x + D) = QDM(x) per la stessa serie di riferimento): correggere prima sarebbe annullato. Dopo la QDM la serie appartiene al riferimento ERA5, quindi la quota di
riferimento della cella e l'orografia ERA5; senza QDM e quella del modello. Ordine QDM -> quota: `ordine_con_qdm()`.

Cache dei risultati per coppia: cache_dir/quota_serie/<impronta della configurazione>/<anno>.json, chiave = impronta dei dati della cella nell'anno + DT + versione
(scrittura atomica). Lettura anno per anno (RAM contenuta) con lotti di coppie dimensionati sul budget di memoria.

Limiti: gradiente standard costante (reali: variabili con stagione, ora e umidita; inversioni termiche notturne e invernali lo invertono); effetto citta e isola di calore
urbana non inclusi; quota della zona = media della zona (non per punto); pressione e vento non corretti; la rugiada e spostata di DT (UR circa costante), ma in letteratura
il gradiente della rugiada e spesso minore di quello della temperatura (ERA5-Land e WFDE5 usano UR o umidita specifica con la temperatura corretta).
Provato con dati sintetici; dati EDH reali e Colab non provati qui.
"""
import hashlib
import json
import os
import tempfile
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

import edh_climate as E
import edh_terreno as TR
import edh_performance as PF

VERSIONE = "1"
GRADIENTE_K_KM = TR.QUOTA_GRADIENTE_K_KM
MEMORIA_MB_DEFAULT = 400.0
VARIABILI_ORARIE = ("t2m", "d2m", "u10", "v10", "avg_tprate", "tp", "sp")
LIMITI = (
    "Il gradiente verticale è lo standard costante (6,5 K/km): quello reale cambia con la stagione, l'ora e l'umidità e con le inversioni termiche (notti serene, inverno, "
    "valli) la temperatura sale con la quota, quindi la correzione può avere il segno sbagliato in quelle ore.",
    "Il punto di rugiada è spostato dello stesso valore della temperatura (umidità relativa circa costante, come in ERA5-Land e WFDE5): con una differenza fino a 3 K l'umidità "
    "relativa cambia di meno di 1 punto percentuale rispetto all'umidità costante; in alcuni studi su versanti il gradiente della rugiada è diverso da quello della temperatura.",
    "La quota della zona è la media del terreno della zona (non per punto) e la quota della cella è quella dell'orografia del modello: l'errore sulla quota di cella entra "
    "direttamente nella correzione (1 m = 0,0065 K).",
    "L'effetto città e l'isola di calore urbana non sono inclusi: le serie del modello descrivono una cella e la correzione sposta solo per quota. Pressione e vento non sono corretti.",
    "Le sezioni con valori per cella (schede degli indicatori, mappe, serie e Excel per cella) mostrano i valori della cella del modello, NON corretti per la quota; la correzione vale per i valori per zona e quindi per le tabelle e il punteggio del rischio: un indicatore a soglia può differire tra tabella per cella e rischio.",
)


# ------------------------------------------------------------------------------------------------------------------ coppie
def ordine_con_qdm(qdm=True, origine_quota=None):
    """Testo dell'ordine con la correzione QDM (dichiarato e motivato). qdm=True (default, testo storico): prima la QDM, poi la correzione di quota, con la quota di cella
    dell'orografia ERA5. qdm=False: la QDM non e attiva, la correzione di quota si applica alle serie del modello e la quota di cella e quella del dataset del modello
    (origine_quota, se nota); l'ordine con la QDM resta quello dichiarato per un'elaborazione futura con la QDM attiva."""
    if qdm:
        return ("La correzione di quota si applica dopo la correzione QDM dei bias: la QDM additiva su t2m e d2m è invariante a uno spostamento uniforme della serie, "
                "quindi una correzione di quota fatta prima verrebbe annullata; dopo la QDM la serie appartiene al riferimento ERA5 e la quota di cella è l'orografia ERA5.")
    q = f" ({origine_quota})" if origine_quota else ""
    return ("In questa elaborazione la correzione QDM dei bias non è attiva: la correzione di quota si applica alle serie del modello e la quota di riferimento della cella è quella "
            f"del dataset del modello{q}, non l'orografia ERA5. Con la QDM attiva la correzione di quota si applicherebbe dopo la QDM (la QDM additiva annullerebbe una correzione "
            "fatta prima) e la quota di cella sarebbe l'orografia ERA5.")


def coppie_zona_cella(zones, lat, lon):
    """DataFrame delle coppie (zona, cella) con intersezione non vuota: zone_id, i_lat, i_lon, latitude, longitude, area_m2 (area dell'intersezione in UTM,
    gli stessi pesi di edh_climate.hazard_to_zones) e peso (area / somma delle aree della zona). lat, lon: coordinate della griglia (1D)."""
    import geopandas as gpd
    lat = np.asarray(lat, dtype=float)
    lon = np.asarray(lon, dtype=float)
    if lat.ndim != 1 or lon.ndim != 1:
        raise ValueError("lat e lon devono essere coordinate 1D della griglia")
    grid = xr.Dataset({"i_lat": (("latitude", "longitude"), np.repeat(np.arange(lat.size)[:, None], lon.size, axis=1)),
                       "i_lon": (("latitude", "longitude"), np.repeat(np.arange(lon.size)[None, :], lat.size, axis=0))},
                      coords={"latitude": lat, "longitude": lon})
    g = E.delta_grid_gdf(grid).drop(columns=["latitude", "longitude"], errors="ignore")
    crs = zones.estimate_utm_crs()
    inter = gpd.overlay(zones[["zone_id", "geometry"]].to_crs(crs), g.to_crs(crs), how="intersection", keep_geom_type=True)
    inter["area_m2"] = inter.geometry.area
    inter = inter[inter["area_m2"] > 0]
    c = inter.groupby(["zone_id", "i_lat", "i_lon"], sort=False, as_index=False)["area_m2"].sum()
    c["i_lat"] = c["i_lat"].astype(int)
    c["i_lon"] = c["i_lon"].astype(int)
    c["latitude"] = lat[c["i_lat"].values]
    c["longitude"] = lon[c["i_lon"].values]
    ordine = {z: i for i, z in enumerate(zones["zone_id"].tolist())}
    c = c.assign(_o=c["zone_id"].map(ordine)).sort_values(["_o", "i_lat", "i_lon"], kind="stable").drop(columns="_o").reset_index(drop=True)
    c["peso"] = c["area_m2"] / c.groupby("zone_id")["area_m2"].transform("sum")
    return c


def quote_coppie(coppie, quota_zona, orog, gradiente_k_km=GRADIENTE_K_KM):
    """Aggiunge alle coppie: quota_zona_m, quota_cella_m, differenza_m (zona - cella), delta_k (-gradiente x differenza / 1000; NaN se manca una quota),
    delta_k_usata (0 dove manca una quota: la coppia resta non corretta) e stato. quota_zona: Series zone_id -> m; orog: DataArray 2D (latitude, longitude) in m
    sulla STESSA griglia usata da coppie_zona_cella."""
    c = coppie.copy()
    qz = pd.Series(pd.to_numeric(pd.Series(quota_zona), errors="coerce").values, index=pd.Series(quota_zona).index.astype(str))
    o = np.asarray(orog.transpose("latitude", "longitude").values, dtype=float)
    c["quota_zona_m"] = c["zone_id"].astype(str).map(qz).astype(float)
    c["quota_cella_m"] = o[c["i_lat"].values, c["i_lon"].values]
    c["differenza_m"] = c["quota_zona_m"] - c["quota_cella_m"]
    c["delta_k"] = -float(gradiente_k_km) * c["differenza_m"] / 1000.0
    ok = np.isfinite(c["delta_k"].values)
    c["delta_k_usata"] = np.where(ok, c["delta_k"].values, 0.0)
    c["stato"] = np.where(ok, "applicata", np.where(~np.isfinite(c["quota_zona_m"].values), "non applicata: manca la quota della zona", "non applicata: manca la quota della cella"))
    return c


def tabella_zone_correzione(coppie, zone_ids):
    """DataFrame per zona (ordine di zone_ids): zone_id, quota_zona_m, quota_cella_m (media pesata per area delle celle corrette), differenza_m (zona - cella),
    correzione_k (media pesata dei DT), n_celle, stato («applicata», «parziale: ...» o il motivo per cui la zona non e corretta)."""
    righe = []
    for z in [str(x) for x in zone_ids]:
        s = coppie[coppie["zone_id"].astype(str) == z]
        if s.empty:
            righe.append(dict(zone_id=z, quota_zona_m=np.nan, quota_cella_m=np.nan, differenza_m=np.nan, correzione_k=np.nan, n_celle=0, stato="non applicata: la zona non interseca la griglia"))
            continue
        ok = np.isfinite(s["delta_k"].values)
        qz = float(s["quota_zona_m"].iloc[0]) if np.isfinite(s["quota_zona_m"].iloc[0]) else np.nan
        if ok.any():
            w = s["area_m2"].values[ok]
            qc = float(np.average(s["quota_cella_m"].values[ok], weights=w))
            dk = float(np.average(s["delta_k"].values[ok], weights=w))
            stato = "applicata" if ok.all() else f"parziale: {int((~ok).sum())} celle su {len(s)} senza quota"
            righe.append(dict(zone_id=z, quota_zona_m=qz, quota_cella_m=qc, differenza_m=qz - qc, correzione_k=dk, n_celle=len(s), stato=stato))
        else:
            qc = float(np.nanmean(s["quota_cella_m"].values)) if np.isfinite(s["quota_cella_m"].values).any() else np.nan
            righe.append(dict(zone_id=z, quota_zona_m=qz, quota_cella_m=qc, differenza_m=np.nan, correzione_k=np.nan, n_celle=len(s), stato=str(s["stato"].iloc[0])))
    return pd.DataFrame(righe)


def tabella_correzione_report(tab):
    """Tabella per il report (testo, virgola decimale): Zona, Quota zona (m), Quota cella (m), Differenza (m), Correzione (K), Celle, Stato."""
    import edh_figure as F

    def f(x, nd):
        return "n.d." if pd.isna(x) else F.fmt(float(x), nd)
    return pd.DataFrame({"Zona": [F.nome_zona(z) for z in tab["zone_id"]], "Quota zona (m)": [f(x, 1) for x in tab["quota_zona_m"]],
                         "Quota cella (m)": [f(x, 1) for x in tab["quota_cella_m"]], "Differenza (m)": [f(x, 1) for x in tab["differenza_m"]],
                         "Correzione (K)": [f(x, 2) for x in tab["correzione_k"]], "Celle": [str(int(x)) for x in tab["n_celle"]], "Stato": tab["stato"].values})


def prepara(zones, climate, attiva=True, gradiente_k_km=GRADIENTE_K_KM):
    """Decide e prepara la correzione per coppia. Si applica SOLO se la quota reale della cella del clima e disponibile (edh_terreno.quota_cella_clima) e c'e la
    quota delle zone (colonna quota_media_m): altrimenti NON si applica, con un messaggio chiaro (mai una quota assunta). climate: dizionario del clima (con ind_h o
    raw_h e le variabili statiche). Ritorna un dizionario: attiva, applicata, coppie (DataFrame, solo se applicata), tabella (per zona), origine_quota_cella, messaggio,
    gradiente_k_km, ordine_qdm, limiti."""
    out = dict(attiva=bool(attiva), applicata=False, coppie=None, tabella=None, origine_quota_cella=None, gradiente_k_km=float(gradiente_k_km), messaggio="",
               ordine_qdm=ordine_con_qdm(), limiti=list(LIMITI), metodo="esatto per coppia (zona, cella) sulle serie orarie")
    if not attiva:
        out["messaggio"] = "La correzione della temperatura per differenza di quota è disattivata (QUOTA_CORREGGI_T = False): i valori sono quelli delle celle del clima."
        return out
    if zones is None or "quota_media_m" not in getattr(zones, "columns", ()) or not pd.to_numeric(zones["quota_media_m"], errors="coerce").notna().any():
        out["messaggio"] = ("Correzione di quota NON applicata: manca la quota delle zone (terreno non disponibile, sezione 5b2). I valori sono quelli delle celle del clima.")
        return out
    orog, orig = TR.quota_cella_clima(climate)
    if orog is None:
        out["messaggio"] = (f"Correzione di quota NON applicata: {orig}. La correzione richiede la quota reale della cella del modello climatico "
                            "e non usa mai una quota assunta; i valori sono quelli delle celle del clima.")
        return out
    griglia = None
    for k in ("ind_h", "ind_f"):
        x = (climate or {}).get(k)
        if x is not None and "latitude" in x.dims and "longitude" in x.dims:
            griglia = x
            break
    if griglia is None:
        griglia = orog
    if "latitude" not in orog.dims or "longitude" not in orog.dims:
        out["messaggio"] = "Correzione di quota NON applicata: il clima non è estratto per area (griglia) e le zone non si possono sovrapporre alle celle."
        return out
    if orog.sizes["latitude"] != griglia.sizes["latitude"] or orog.sizes["longitude"] != griglia.sizes["longitude"] or \
            not (np.allclose(orog["latitude"].values, griglia["latitude"].values) and np.allclose(orog["longitude"].values, griglia["longitude"].values)):
        out["messaggio"] = "Correzione di quota NON applicata: la quota delle celle non è sulla stessa griglia dei dati di temperatura."
        return out
    c = coppie_zona_cella(zones, griglia["latitude"].values, griglia["longitude"].values)
    if c.empty:
        out["messaggio"] = "Correzione di quota NON applicata: nessuna zona interseca la griglia estratta. I valori sono quelli delle celle del clima."
        return out
    c = quote_coppie(c, pd.Series(pd.to_numeric(zones["quota_media_m"], errors="coerce").values, index=zones["zone_id"].astype(str).values), orog, gradiente_k_km)
    tab = tabella_zone_correzione(c, zones["zone_id"].tolist())
    out["tabella"] = tab
    if not np.isfinite(c["delta_k"].values).any():
        out["messaggio"] = ("Correzione di quota NON applicata: nessuna zona ha insieme la quota della zona e quella della cella del clima. "
                            "I valori sono quelli delle celle del clima.")
        return out
    out.update(applicata=True, coppie=c, origine_quota_cella=orig)
    n_no = int((tab["stato"] != "applicata").sum())
    g_it = f"{gradiente_k_km:g}".replace(".", ",")
    out["messaggio"] = (f"Correzione di quota APPLICATA ({g_it} K/km, quota della cella da: {orig}), metodo esatto per coppia zona-cella: a ogni coppia si somma "
                        f"−{g_it} K/km × (quota zona − quota cella) alle serie orarie di temperatura e di punto di rugiada prima di tutti gli indicatori "
                        f"(gradi e soglie, UTCI, WBGT, heat index, indici nuovi con soglie percentili ricalcolate); le zone aggregano le coppie con i pesi d'area."
                        + (f" {n_no} zone senza una delle due quote (o in parte) restano non corrette o corrette in parte." if n_no else ""))
    return out


def prepara_solo_albedo(zones, climate, motivo_quota=""):
    """Coppie zona-cella con DT = 0 (nessuna correzione di quota) per usare l'albedo di zona di Sentinel-2 anche senza orografia (ALBEDO_FONTE = "sentinel2").
    Stessa struttura di prepara(): applicata = True vuol dire solo che si usa il percorso per coppia (indicatori per coppia, aggregati con i pesi d'area);
    quota_applicata = False e solo_albedo = True dichiarano che la temperatura NON e corretta. Ritorna applicata = False se le zone non intersecano la griglia.
    motivo_quota: perche la correzione di quota non e applicata (testo di prepara() o di QUOTA_CORREGGI_T = False)."""
    out = dict(attiva=False, applicata=False, quota_applicata=False, solo_albedo=True, coppie=None, tabella=None, origine_quota_cella=None, gradiente_k_km=GRADIENTE_K_KM,
               messaggio="", ordine_qdm=ordine_con_qdm(), limiti=list(LIMITI), metodo="per coppia (zona, cella) con DT = 0, solo per l'albedo di zona di Sentinel-2")
    griglia = None
    for k in ("ind_h", "ind_f"):
        x = (climate or {}).get(k)
        if x is not None and "latitude" in x.dims and "longitude" in x.dims:
            griglia = x
            break
    if griglia is None or zones is None or len(zones) == 0:
        out["messaggio"] = "Albedo di Sentinel-2 non applicata: il clima non e estratto per area (griglia) e le zone non si possono sovrapporre alle celle."
        return out
    c = coppie_zona_cella(zones, griglia["latitude"].values, griglia["longitude"].values)
    if c.empty:
        out["messaggio"] = "Albedo di Sentinel-2 non applicata: nessuna zona interseca la griglia estratta."
        return out
    for k in ("quota_zona_m", "quota_cella_m", "differenza_m", "delta_k"):
        c[k] = np.nan
    c["delta_k_usata"] = 0.0
    c["stato"] = "non applicata: solo albedo (DT = 0)"
    out.update(applicata=True, coppie=c, tabella=tabella_zone_correzione(c, zones["zone_id"].tolist()))
    base = (motivo_quota or "").strip()
    out["messaggio"] = ((base + " " if base else "Correzione di quota non applicata. ")
                        + "Le temperature restano quelle delle celle del clima; con ALBEDO_FONTE = sentinel2 gli indicatori si calcolano comunque per coppia zona-cella "
                          "con DT = 0 (pesi d'area), solo per usare l'albedo di zona di Sentinel-2 nella radiazione riflessa.")
    return out


# ------------------------------------------------------------------------------------------------------------------ selezione e spostamento
def ids_zona(coppie):
    """Identificatori di zona delle coppie come array numpy di testo (con pandas 3 .values e un array Arrow che xarray non indicizza)."""
    return np.asarray(coppie["zone_id"].astype(str).to_numpy(dtype=object), dtype="U")


def _idx(coppie):
    return (xr.DataArray(np.asarray(coppie["i_lat"].values, dtype=int), dims="coppia"), xr.DataArray(np.asarray(coppie["i_lon"].values, dtype=int), dims="coppia"))


def seleziona_coppie(ds, coppie):
    """Dataset (o DataArray) con la dimensione `coppia` al posto di (latitude, longitude): per ogni coppia la serie della sua cella."""
    il, io = _idx(coppie)
    out = ds.isel(latitude=il, longitude=io)
    return out.assign_coords(coppia=np.arange(len(coppie)))


def sposta_serie(ds_coppie, delta_k, variabili=("t2m", "d2m")):
    """Somma delta_k (array per coppia, K) alle variabili in K (t2m e d2m) di un Dataset con dimensione `coppia`; il tipo numerico non cambia."""
    out = ds_coppie.copy()
    dk = xr.DataArray(np.asarray(delta_k, dtype=float), dims="coppia", coords={"coppia": ds_coppie["coppia"].values})
    for v in variabili:
        if v in out:
            out[v] = out[v] + dk.astype(out[v].dtype)
    return out


def serie_coppie(ds, coppie):
    """Seleziona le coppie e sposta t2m e d2m di delta_k_usata: la serie oraria corretta per ogni coppia (dimensioni time, coppia)."""
    return sposta_serie(seleziona_coppie(ds, coppie), coppie["delta_k_usata"].values)


# ------------------------------------------------------------------------------------------------------------------ cache
def _h(*parti):
    m = hashlib.md5()
    for p in parti:
        m.update(str(p).encode("utf-8") if not isinstance(p, bytes) else p)
        m.update(b"|")
    return m.hexdigest()


def impronta_config(thr, with_utci, tr, extra=""):
    """Impronta della configurazione che cambia i risultati (soglie, UTCI, parametri, versione del metodo)."""
    return _h(VERSIONE, json.dumps(thr, sort_keys=True, default=str), bool(with_utci), json.dumps(tr, sort_keys=True, default=str), extra)[:16]


def _percorso_shard(cache_dir, cfg, anno):
    return Path(cache_dir) / "quota_serie" / cfg / f"{int(anno)}.json"


def _leggi_shard(p, variabili=None):
    try:
        d = json.loads(Path(p).read_text(encoding="utf-8"))
        if variabili is not None and d.get("vars") != list(variabili):
            return {"vars": variabili, "righe": {}}
        return d if isinstance(d.get("righe"), dict) and isinstance(d.get("vars"), list) else {"vars": variabili, "righe": {}}
    except (OSError, ValueError):
        return {"vars": variabili, "righe": {}}


def _scrivi_shard(p, d):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(p.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(d, f, allow_nan=False)
        os.replace(tmp, p)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _riga_json(v):
    return [None if not np.isfinite(x) else float(x) for x in v]


def _riga_np(v):
    return np.array([np.nan if x is None else x for x in v], dtype=float)


def _impronta_cella_anno(raw, y, g, i, j, memo):
    """Impronta dei dati orari di una cella nell'anno: per i file annuali (RawAnnuale) percorso, dimensione e data di modifica (senza leggere il file);
    per un Dataset in RAM il contenuto delle variabili orarie della cella."""
    import edh_raw as RAW
    if isinstance(raw, RAW.RawAnnuale):
        if "file" not in memo:
            f = raw.files[int(y)]
            st = f.stat()
            memo["file"] = _h(str(f.resolve()), st.st_size, st.st_mtime_ns)
        return _h(memo["file"], i, j)
    k = (i, j)
    if k not in memo:
        memo[k] = _h(*[np.ascontiguousarray(g[v].isel(latitude=i, longitude=j).values).tobytes() for v in VARIABILI_ORARIE if v in g])
    return memo[k]


def _lotto_coppie(n_ore, memoria_mb):
    """Numero di coppie per lotto: circa 40 copie float64 dell'anno per coppia in memoria (derive, UTCI, indici)."""
    per_coppia = max(1.0, n_ore * 8.0 * 40.0 / 1e6)
    return int(max(1, min(512, memoria_mb / per_coppia)))


# ------------------------------------------------------------------------------------------------------------------ indicatori per coppia
def _anni_di(raw):
    import edh_raw as RAW
    if isinstance(raw, RAW.RawAnnuale):
        return [(y, None) for y in raw.anni]
    return [(int(y), g) for y, g in raw.groupby("time.year")]


def indicatori_coppie(raw, coppie, thr=E.THR, with_utci=False, tr=None, cache_dir=None, memoria_mb=MEMORIA_MB_DEFAULT, maschera_anni_vuoti=True, info=None):
    """Indicatori annui per coppia (zona, cella) sulle serie orarie corrette: Dataset con dimensioni (year, coppia). Anno per anno (un solo anno in memoria, con i
    file annuali RawAnnuale un anno alla volta dal disco), a lotti di coppie dimensionati su memoria_mb. Con cache_dir i risultati per coppia e anno sono salvati in
    cache_dir/quota_serie/<configurazione>/<anno>.json e riletti senza ricalcolo (e senza rileggere il file annuale se tutte le coppie dell'anno sono in cache).
    info: dizionario facoltativo riempito con n_coppie, n_anni, calcolate, da_cache."""
    import edh_qualita_dati as Q
    import edh_raw as RAW
    n = len(coppie)
    dk = np.asarray(coppie["delta_k_usata"].values, dtype=float)
    il, io = coppie["i_lat"].values.astype(int), coppie["i_lon"].values.astype(int)
    cfg = impronta_config(thr, with_utci, tr)
    stat = dict(n_coppie=n, n_anni=0, calcolate=0, da_cache=0)
    per_anno = []
    for y, g in PF.conta(_anni_di(raw), "correzione_quota"):
        stat["n_anni"] += 1
        memo = {}
        chiavi = None
        shard, shard_p = None, None
        if cache_dir is not None:
            chiavi = [_h(cfg, y, _impronta_cella_anno(raw, y, g, int(il[k]), int(io[k]), memo), f"{dk[k]:.6f}") for k in range(n)]
            shard_p = _percorso_shard(cache_dir, cfg, y)
            shard = _leggi_shard(shard_p)
            mancanti = [k for k in range(n) if chiavi[k] not in shard["righe"]]
        else:
            mancanti = list(range(n))
        righe = {}
        if chiavi is not None:
            for k in range(n):
                if chiavi[k] in shard["righe"]:
                    righe[k] = _riga_np(shard["righe"][chiavi[k]])
            stat["da_cache"] += n - len(mancanti)
        variabili = shard["vars"] if shard is not None and shard.get("vars") else None
        if mancanti:
            if g is None:
                g = raw.anno(y)
            lotto = _lotto_coppie(int(g.sizes["time"]), memoria_mb)
            for a in range(0, len(mancanti), lotto):
                b = mancanti[a:a + lotto]
                gp = serie_coppie(g, coppie.iloc[b])
                iy = E.indicators_year(gp, thr, with_utci, tr).expand_dims(year=[int(y)])
                if maschera_anni_vuoti:
                    iy = Q.maschera_anni_vuoti(iy, gp)
                nomi = list(iy.data_vars)
                if variabili is None:
                    variabili = nomi
                elif nomi != variabili:
                    raise RuntimeError(f"insieme di indicatori diverso fra i lotti: {nomi} / {variabili}")
                m = np.column_stack([np.asarray(iy[v].transpose("year", "coppia").values, dtype=float)[0] for v in nomi])
                for t, k in enumerate(b):
                    righe[k] = m[t]
                del gp, iy
            stat["calcolate"] += len(mancanti)
            if chiavi is not None:
                shard = {"vars": variabili, "righe": {**shard["righe"], **{chiavi[k]: _riga_json(righe[k]) for k in mancanti}}}
                try:
                    _scrivi_shard(shard_p, shard)
                except OSError as e:
                    warnings.warn(f"Cache della correzione di quota non scrivibile ({shard_p}): {e}; si prosegue senza cache")
                    cache_dir = None
                    chiavi = None
        del g
        mat = np.vstack([righe[k] for k in range(n)])
        per_anno.append(xr.Dataset({v: (("year", "coppia"), mat[:, t][None, :]) for t, v in enumerate(variabili)},
                                   coords={"year": [int(y)], "coppia": np.arange(n)}))
    if info is not None:
        info.update(stat)
    out = xr.concat(per_anno, dim="year")
    return out.assign_coords(zone_id=("coppia", ids_zona(coppie)), latitude=("coppia", coppie["latitude"].values), longitude=("coppia", coppie["longitude"].values))


# ------------------------------------------------------------------------------------------------------------------ aggregazione per zona
def tabella_zone(ind_coppie, coppie, zone_ids, finestra, indicatori=None):
    """Valori per zona (DataFrame zone x indicatore): media di finestra (anni y0..y1) per coppia e poi media pesata per area delle coppie con valore valido
    (stessi pesi e stessa regola di edh_climate.hazard_to_zones). zone_ids: ordine delle righe. indicatori: sottoinsieme (default tutti)."""
    y0, y1 = finestra
    nomi = [v for v in (indicatori if indicatori is not None else list(ind_coppie.data_vars)) if v in ind_coppie.data_vars]
    m = ind_coppie[nomi].sel(year=slice(y0, y1)).mean("year")
    w = pd.Series(np.asarray(coppie["area_m2"].values, dtype=float))
    z = pd.Series(coppie["zone_id"].astype(str).values)
    out = {}
    for v in nomi:
        x = pd.Series(np.asarray(m[v].transpose("coppia").values, dtype=float))
        ok = x.notna()
        out[v] = (x[ok] * w[ok]).groupby(z[ok]).sum() / w[ok].groupby(z[ok]).sum()
    return pd.DataFrame(out, columns=nomi).reindex([str(i) for i in zone_ids]).set_axis(list(zone_ids))


def unisci_coppie(a, b):
    """Unisce due Dataset (year, coppia) con le stesse coppie: variabili di b non gia in a. Per esempio gli indicatori del sole."""
    nuove = [v for v in b.data_vars if v not in a.data_vars]
    return xr.merge([a, b[nuove]], join="exact") if nuove else a


# ------------------------------------------------------------------------------------------------------------------ calcolo del clima con la correzione
def calcola_clima_coppie(clima, corr, thr=E.THR, with_utci=False, tr=None, cache_dir=None, memoria_mb=MEMORIA_MB_DEFAULT):
    """Indicatori per coppia di ind_h e ind_f (raw_h e raw_f del clima). Ritorna un dizionario da mettere in clima['correzione_quota']: i campi di prepara()
    piu ind_h, ind_f (Dataset year x coppia) e info (coppie calcolate o lette dalla cache). Se la correzione non e applicata, ritorna corr invariato."""
    if not corr.get("applicata"):
        return corr
    out = dict(corr)
    out["info"] = {}
    for k_raw, k_ind in (("raw_h", "ind_h"), ("raw_f", "ind_f")):
        if clima.get(k_raw) is None:
            warnings.warn(f"Correzione di quota: {k_raw} assente, indicatori per coppia non calcolati")
            return dict(corr, applicata=False, messaggio=corr["messaggio"] + f" ({k_raw} assente: non applicata)")
        inf = {}
        out[k_ind] = indicatori_coppie(clima[k_raw], corr["coppie"], thr, with_utci, tr, cache_dir=cache_dir, memoria_mb=memoria_mb, info=inf)
        out["info"][k_ind] = inf
    return out
