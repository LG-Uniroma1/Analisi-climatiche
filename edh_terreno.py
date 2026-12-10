# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Terreno (quota, pendenza, esposizione dei versanti) da TINITALY 1.1 INGV, con ripiego su Copernicus DEM GLO-30 (CDSE).

Fonte principale: TINITALY 1.1, modello digitale del terreno a 10 m dell'Italia (INGV), UTM 32N (EPSG:32632), licenza CC BY 4.0,
doi:10.13127/tinitaly/1.1, servizio WCS 2.0.1 (https://tinitaly.pi.ingv.it/TINItaly_1_1/wcs, coverage TINItaly_1_1__tinitaly_dem).
Si scarica SOLO il ritaglio dell'area (zone piu un margine = il maggiore fra MARGINE_RICERCA_KM e SHADE_MARGIN_M), a riquadri, con cache su disco e ricerca di un
file gia in cache che contenga l'area: nessun secondo download e mai il mosaico intero (13 GB). Fuori dall'Italia (area non contenuta nell'estensione del
servizio o con meno del 50 % di pixel validi) o se INGV non risponde: Copernicus DEM GLO-30 da Copernicus Data Space (Process API, tipo «dem»), con le credenziali CDSE
esistenti; se l'istanza COPERNICUS_30 non e accessibile (richiede la registrazione CCM) si usa COPERNICUS_90 (90 m) e lo si dichiara. Senza dati: indicatori n.d., nessuno zero.

Indicatori per zona (COLONNE): quota media (m s.l.m.), pendenza media (gradi, metodo di Horn), quota di superficie esposta a sud e sud-ovest (azimut 157,5-247,5
gradi con pendenza almeno SOGLIA_PENDENZA_DEG: sotto la soglia l'esposizione non e definita). Sono descrittivi: non entrano nel rischio.
Usi: (1) edh_shadow.compute_shade(terreno=...) con altezza dell'ostacolo = quota del terreno + altezza dell'edificio; (2) correzione (attiva di default, solo con la quota reale della cella del clima) della
temperatura di cella per la differenza di quota zona-cella con gradiente QUOTA_GRADIENTE_K_KM (ICAO/ISA, 6,5 K/km): vedere correzione_temperatura_k.

Sky View Factor TINITALY: NON usato. Le versioni pubblicate dal servizio (TINItaly_SVF_2d5, TINItaly_SVF_EA) sono immagini con contrasto modificato (taglio a 2,5 sigma
o equalizzazione), non valori fisici di SVF, e descrivono solo il terreno, senza gli edifici.
Limiti: provato con risposte e raster sintetici (e, a mano, con un piccolo ritaglio reale di INGV); servizi CDSE reali, Colab e dati EDH reali non provati qui.
La quota e del terreno (non degli edifici). Pendenza ed esposizione dipendono dalla risoluzione (10 m con TINITALY, 30 o 90 m con Copernicus DEM).
"""
import math
import os
import re
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

import edh_autodata as AD
import edh_cache_servizi as CS
import edh_erba_acqua as EA
import edh_margini as MG

WCS_URL = "https://tinitaly.pi.ingv.it/TINItaly_1_1/wcs"
WCS_COVERAGE = "TINItaly_1_1__tinitaly_dem"
WCS_EPSG = 32632
WCS_ESTENSIONE = (312500.0, 3930000.0, 1320000.0, 5222500.0)   # minx, miny, maxx, maxy in EPSG:32632 (DescribeCoverage)
WCS_RES = 10.0
WCS_NODATA = -9999.0
WCS_TILE_PX = 2000
MAX_TOTAL_PX = 80_000_000
MIN_COPERTURA = 0.5          # quota minima di pixel validi nel ritaglio TINITALY per considerare l'area in Italia
MIN_VALIDI = EA.MIN_VALIDI
CDSE_ISTANZA = "COPERNICUS_30"
CDSE_ISTANZA_RIPIEGO = "COPERNICUS_90"
CDSE_RES = {"COPERNICUS_30": 30.0, "COPERNICUS_90": 90.0}
SOGLIA_PENDENZA_DEG = 5.0    # sotto questa pendenza l'esposizione non e definita (scelta di progetto)
AZIMUT_SUD_SUDOVEST = (157.5, 247.5)   # S (157,5-202,5) e SO (202,5-247,5), in gradi da nord in senso orario
QUOTA_GRADIENTE_K_KM = 6.5   # gradiente verticale standard (ICAO/ISA), come edh_calibra_sottoindici
TEMPERATURE_INDICATORI = ("heat_index_max", "wbgt_shade_max")   # indicatori di zona in gradi: gli unici che si possono spostare con una differenza di quota
SERVIZIO_INGV = "ingv"
CS.SCADENZE_GIORNI.setdefault(SERVIZIO_INGV, 365)

COLONNE = ("quota_media_m", "pendenza_media_deg", "esposizione_sud_pct")
ETICHETTE = {"quota_media_m": "Quota media del terreno", "pendenza_media_deg": "Pendenza media del terreno", "esposizione_sud_pct": "Versanti a sud e sud-ovest"}
UNITA = {"quota_media_m": "m", "pendenza_media_deg": "°", "esposizione_sud_pct": "%"}
CMAP = {"quota_media_m": "terrain", "pendenza_media_deg": "YlOrBr", "esposizione_sud_pct": "OrRd"}
NOME_FILE = {"quota_media_m": "terreno_quota.png", "pendenza_media_deg": "terreno_pendenza.png", "esposizione_sud_pct": "terreno_esposizione_sud.png"}
DESCRIZIONI = {
    "quota_media_m": "Quota media del terreno della zona sul livello del mare (modello del terreno, senza edifici ne alberi).",
    "pendenza_media_deg": "Pendenza media del terreno della zona, in gradi (0 = piano, 45 = 100 %), calcolata sul modello del terreno.",
    "esposizione_sud_pct": "Quota della superficie della zona che guarda a sud o a sud-ovest (azimut da 157,5 a 247,5 gradi) su un pendio di almeno 5 gradi.",
}
FONTI = {
    "ingv": "INGV, TINITALY 1.1 (modello digitale del terreno a 10 m, UTM 32N), CC BY 4.0, doi:10.13127/tinitaly/1.1, https://tinitaly.pi.ingv.it/",
    "cdse30": "Copernicus DEM GLO-30 (infilled con GLO-90 dove il 30 m non e rilasciato) via Copernicus Data Space (Sentinel Hub, demInstance COPERNICUS_30)",
    "cdse90": "Copernicus DEM GLO-90 via Copernicus Data Space (Sentinel Hub, demInstance COPERNICUS_90): ripiego perche COPERNICUS_30 non e accessibile con queste credenziali",
}
INTRO_REPORT = ("Quota, pendenza ed esposizione dei versanti per zona, dal modello digitale del terreno TINITALY 1.1 dell'INGV (10 m, solo Italia) o, fuori dall'Italia o se il servizio non risponde, "
                "da Copernicus DEM GLO-30 (30 m; 90 m se l'istanza a 30 m non è accessibile). Sono indicatori descrittivi e non entrano nel rischio. Lo stesso terreno è usato per le ombre "
                "(altezza dell'ostacolo = quota del terreno + altezza dell'edificio, quindi anche le ombre dei rilievi) quando c'è il dato. La correzione della temperatura per differenza di quota è attiva di default e si applica solo se il dataset del clima ha la quota reale della cella (mai una quota assunta); il suo esito è nella sottosezione dedicata.")
LIMITI = (
    "La quota è quella del terreno nudo (modello del terreno): edifici e alberi non sono inclusi; la pendenza e l'esposizione cambiano con la risoluzione del modello (10 m con TINITALY, 30 o 90 m con Copernicus DEM).",
    "L'esposizione è calcolata solo sui pendii di almeno 5 gradi (scelta di progetto): sotto questa soglia l'esposizione non è definita e la superficie non è contata come esposta. Sud e sud-ovest sono gli azimut 157,5-247,5 gradi.",
    "Lo Sky View Factor di TINITALY non è usato: le versioni pubblicate sono immagini con contrasto modificato e descrivono solo il terreno, senza edifici.",
    "TINITALY usa la sola zona UTM 32N per tutta l'Italia: nelle zone a est la griglia è leggermente deformata (distorsione di scala di pochi per mille, trascurabile per quota e pendenza).",
)
FONTE_QUOTA_GRADIENTE = "ICAO, atmosfera standard internazionale (ISA): gradiente verticale 6,5 K/km nella troposfera"


def nome_colonna(col):
    return ETICHETTE.get(col)


def unita_colonna(col):
    return UNITA.get(col, "")


# ---------------------------------------------------------------- derivate del terreno
def pendenza_esposizione(quota, res_m):
    """(pendenza in gradi, azimut della discesa in gradi da nord in senso orario) con il metodo di Horn (3x3). quota: array 2D (righe dal nord al sud); NaN propaga.
    Un pendio che scende verso sud ha azimut 180. Azimut 0 e senza significato dove la pendenza e 0."""
    z = np.pad(np.asarray(quota, dtype="float64"), 1, mode="edge")
    a, b, c = z[:-2, :-2], z[:-2, 1:-1], z[:-2, 2:]
    d, f = z[1:-1, :-2], z[1:-1, 2:]
    g, h, i = z[2:, :-2], z[2:, 1:-1], z[2:, 2:]
    dzdx = ((c + 2 * f + i) - (a + 2 * d + g)) / (8.0 * res_m)      # verso est
    dzdy = ((a + 2 * b + c) - (g + 2 * h + i)) / (8.0 * res_m)      # verso nord
    pend = np.degrees(np.arctan(np.hypot(dzdx, dzdy)))
    az = np.degrees(np.arctan2(-dzdx, -dzdy)) % 360.0
    return pend, az


def _res_da(da):
    xs = np.asarray(da["x"].values, float)
    return abs(float(xs[1] - xs[0])) if len(xs) > 1 else 10.0


def derivate(dem):
    """DataArray di pendenza (gradi) e di azimut della discesa (gradi) sullo stesso reticolo del DEM."""
    pend, az = pendenza_esposizione(dem.values, _res_da(dem))
    return dem.copy(data=pend.astype("float32")), dem.copy(data=az.astype("float32"))


def esposto_sud(pend, az, soglia_deg=SOGLIA_PENDENZA_DEG, intervallo=AZIMUT_SUD_SUDOVEST):
    """Maschera booleana dei pixel che guardano a sud o sud-ovest su un pendio di almeno soglia_deg."""
    with np.errstate(invalid="ignore"):
        return np.isfinite(pend) & (pend >= soglia_deg) & (az >= intervallo[0]) & (az < intervallo[1])


def terreno_per_zona(dem, zones, crs=None, soglia_deg=SOGLIA_PENDENZA_DEG):
    """Tabella (indice = zones.index) con COLONNE per zona dal DEM (DataArray y,x in coordinate metriche)."""
    crs = crs or dem.attrs.get("crs")
    lab = EA.etichette_zone(dem, zones, crs)
    n = len(zones)
    z = np.asarray(dem.values, float)
    ok = np.isfinite(z)
    pend, az = pendenza_esposizione(z, _res_da(dem))
    tot = np.bincount(lab.ravel(), minlength=n + 1)[1:]
    val = np.bincount(lab[ok].ravel(), minlength=n + 1)[1:]
    sm = lambda v: np.bincount(lab[ok].ravel(), weights=v[ok].ravel(), minlength=n + 1)[1:]
    with np.errstate(divide="ignore", invalid="ignore"):
        pieno = (tot > 0) & (val >= MIN_VALIDI * tot) & (val > 0)
        quota = np.where(pieno, sm(z) / val, np.nan)
        pe = np.where(pieno, sm(pend) / val, np.nan)
    sud = EA._quota(lab, n, ok, esposto_sud(pend, az, soglia_deg))
    return pd.DataFrame({"quota_media_m": quota, "pendenza_media_deg": pe, "esposizione_sud_pct": sud}, index=zones.index)


# ---------------------------------------------------------------- correzione di quota (attiva di default, solo con la quota reale della cella)
def correzione_temperatura_k(quota_zona_m, quota_cella_m, gradiente_k_km=QUOTA_GRADIENTE_K_KM):
    """Variazione di temperatura (K) da sommare al valore della cella per portarlo alla quota della zona: -gradiente x (quota zona - quota cella) / 1000.
    Una zona piu alta della cella e piu fredda (valore negativo). Accetta numeri, array o Series; NaN se manca una delle due quote."""
    zona = pd.to_numeric(pd.Series(quota_zona_m), errors="coerce")
    cella = float(quota_cella_m) if np.isscalar(quota_cella_m) else pd.to_numeric(pd.Series(quota_cella_m), errors="coerce")   # un numero vale per tutte le zone (nessun allineamento di indici)
    return -float(gradiente_k_km) * (zona - cella) / 1000.0


def quota_cella_zone(zones, orog):
    """Quota media (m) della cella del clima per ogni zona (media pesata per area delle celle che intersecano la zona). orog: DataArray 2D latitude/longitude in m
    (variabile statica `orog` di ERA5/CMIP6). Ritorna Series indicizzata per zone_id."""
    import edh_climate as E
    ds = orog.to_dataset(name="orog") if isinstance(orog, xr.DataArray) else orog
    return E.hazard_to_zones(zones, ds[["orog"]])["orog"]


def correzione_zone_k(zones, quota_zona_m, orog, gradiente_k_km=QUOTA_GRADIENTE_K_KM):
    """Series (zone_id -> K) della correzione di temperatura per differenza di quota zona-cella. Non modifica nulla: va passata a applica_correzione."""
    qc = quota_cella_zone(zones, orog)
    qz = pd.Series(pd.to_numeric(quota_zona_m, errors="coerce").values, index=zones["zone_id"].values)
    return correzione_temperatura_k(qz, qc.reindex(qz.index), gradiente_k_km).rename("correzione_quota_k")


G_STD = 9.80665                                   # m s-2, accelerazione standard di gravita (geopotenziale -> quota)
QUOTA_CELLA_MIN_M, QUOTA_CELLA_MAX_M = -500.0, 9000.0   # intervallo fisicamente plausibile della quota di una cella (m)


def quota_cella_clima(climate):
    """Quota REALE (m) delle celle del clima, letta dal dataset usato (stessa griglia dei dati di temperatura): la variabile statica `orog` (Climate DT, in m)
    o, se manca, il geopotenziale `z`/`geopotential` (m2 s-2) diviso per g = 9,80665. Mai una quota assunta. Ritorna (DataArray 2D in m oppure None, origine o motivo):
    se manca, il secondo elemento spiega perche (messaggio chiaro per l'utente e per il report)."""
    import edh_calibra_sottoindici as CAL
    da, orig = None, None
    for nome, f, o in (("orog", 1.0, "orografia del dataset (orog, m)"), ("z", 1.0 / G_STD, "geopotenziale del dataset (z) diviso per g"),
                       ("geopotential", 1.0 / G_STD, "geopotenziale del dataset diviso per g")):
        x = CAL._statica(climate, nome) if climate is not None else None
        if x is not None:
            da, orig = x * f, o
            break
    if da is None:
        return None, "il dataset del clima non contiene la quota delle celle (né orografia né geopotenziale)"
    v = np.asarray(da.values, dtype=float)
    if not np.isfinite(v).any():
        return None, "la quota delle celle del dataset è tutta mancante"
    if np.nanmin(v) < QUOTA_CELLA_MIN_M or np.nanmax(v) > QUOTA_CELLA_MAX_M:
        return None, f"la quota delle celle del dataset non è plausibile (da {np.nanmin(v):.0f} a {np.nanmax(v):.0f} m): unità non riconosciute"
    return da, orig


def tabella_correzione(zones, quota_zona_m, orog, gradiente_k_km=QUOTA_GRADIENTE_K_KM):
    """DataFrame per zona: zone_id, quota_zona_m, quota_cella_m (media pesata per area delle celle che intersecano la zona, come gli indicatori del clima),
    differenza_m (zona - cella), correzione_k (-gradiente x differenza / 1000) e stato («applicata» oppure il motivo per cui la zona non e corretta)."""
    zid = zones["zone_id"].astype(str).values
    qz = pd.Series(pd.to_numeric(pd.Series(np.asarray(quota_zona_m, dtype=float)), errors="coerce").values, index=zid)
    qc = quota_cella_zone(zones, orog)
    qc = pd.Series(pd.to_numeric(qc, errors="coerce").values, index=qc.index.astype(str)).reindex(zid)
    dif = qz - qc
    k = correzione_temperatura_k(qz, qc, gradiente_k_km)
    k.index = zid
    stato = ["applicata" if np.isfinite(x) else ("non applicata: manca la quota della zona" if not np.isfinite(a) else "non applicata: manca la quota della cella")
             for x, a in zip(k.values, qz.values)]
    return pd.DataFrame({"zone_id": zid, "quota_zona_m": qz.values, "quota_cella_m": qc.values, "differenza_m": dif.values, "correzione_k": k.values, "stato": stato})


def prepara_correzione(zones, climate, attiva=True, gradiente_k_km=QUOTA_GRADIENTE_K_KM):
    """Decide e prepara la correzione della temperatura per quota. Si applica SOLO se la quota reale della cella del clima e disponibile (quota_cella_clima) e
    c'e la quota delle zone (colonna quota_media_m): altrimenti NON si applica, con un messaggio chiaro (mai una quota assunta). Ritorna un dizionario:
    attiva (richiesta dall'utente), applicata (bool), delta_k (Series zone_id -> K, solo se applicata), tabella (tabella_correzione, solo se applicata),
    origine_quota_cella, messaggio (testo per l'utente e per il report), gradiente_k_km, indicatori_corretti, indicatori_non_corretti."""
    out = dict(attiva=bool(attiva), applicata=False, delta_k=None, tabella=None, origine_quota_cella=None, gradiente_k_km=float(gradiente_k_km),
               indicatori_corretti=list(TEMPERATURE_INDICATORI), indicatori_non_corretti="gli indicatori a soglia (giorni e notti sopra una soglia)", messaggio="")
    if not attiva:
        out["messaggio"] = "La correzione della temperatura per differenza di quota è disattivata (QUOTA_CORREGGI_T = False): i valori sono quelli delle celle del clima."
        return out
    if zones is None or "quota_media_m" not in getattr(zones, "columns", ()) or not pd.to_numeric(zones["quota_media_m"], errors="coerce").notna().any():
        out["messaggio"] = ("Correzione di quota NON applicata: manca la quota delle zone (terreno non disponibile, sezione 5b2). "
                            "I valori sono quelli delle celle del clima.")
        return out
    orog, orig = quota_cella_clima(climate)
    if orog is None:
        out["messaggio"] = (f"Correzione di quota NON applicata: {orig}. La correzione richiede la quota reale della cella del modello climatico "
                            "e non usa mai una quota assunta; i valori sono quelli delle celle del clima.")
        return out
    tab = tabella_correzione(zones, zones["quota_media_m"].values, orog, gradiente_k_km)
    if not np.isfinite(tab["correzione_k"].values).any():
        out["messaggio"] = ("Correzione di quota NON applicata: nessuna zona ha insieme la quota della zona e quella della cella del clima. "
                            "I valori sono quelli delle celle del clima.")
        out["tabella"] = tab
        return out
    out.update(applicata=True, delta_k=pd.Series(tab["correzione_k"].values, index=tab["zone_id"].values, name="correzione_quota_k"), tabella=tab, origine_quota_cella=orig)
    n_no = int((~np.isfinite(tab["correzione_k"].values)).sum())
    g_it = f"{gradiente_k_km:g}".replace(".", ",")
    out["messaggio"] = (f"Correzione di quota APPLICATA ({g_it} K/km, quota della cella da: {orig}): somma alla temperatura di cella "
                        f"−{g_it} K/km × (quota zona − quota cella) agli indicatori in gradi ({', '.join(TEMPERATURE_INDICATORI)}); "
                        f"gli indicatori a soglia non sono corretti." + (f" {n_no} zone senza una delle due quote restano non corrette." if n_no else ""))
    return out


def tabella_correzione_report(tab):
    """Tabella per il report (DataFrame di testo, virgola decimale): Zona, Quota zona (m), Quota cella (m), Differenza (m), Correzione (K), Stato."""
    import edh_figure as F

    def f(x, nd):
        return "n.d." if pd.isna(x) else F.fmt(float(x), nd)
    return pd.DataFrame({"Zona": [F.nome_zona(z) for z in tab["zone_id"]], "Quota zona (m)": [f(x, 1) for x in tab["quota_zona_m"]],
                         "Quota cella (m)": [f(x, 1) for x in tab["quota_cella_m"]], "Differenza (m)": [f(x, 1) for x in tab["differenza_m"]],
                         "Correzione (K)": [f(x, 2) for x in tab["correzione_k"]], "Stato": tab["stato"].values})


def applica_correzione(tabella, delta_k, colonne=TEMPERATURE_INDICATORI):
    """Copia della tabella zone x indicatore con delta_k sommato alle colonne in gradi presenti in `colonne`. Gli indicatori a soglia (giorni sopra una soglia)
    NON sono corretti: per quelli la correzione va applicata alle serie giornaliere della cella, prima del calcolo."""
    t = tabella.copy()
    d = pd.Series(delta_k).reindex(t.index)
    for c in colonne:
        if c in t.columns:
            t[c] = t[c] + d.fillna(0.0)
    return t


# ---------------------------------------------------------------- dati: lettura e scrittura della cache (GeoTIFF)
def _nome_cache(sorgente, epsg, bounds, res):
    chiave = f"{sorgente}_{epsg}_" + "_".join(f"{v:.0f}" for v in bounds) + f"_{res:g}"
    return re.sub(r"[^A-Za-z0-9_.-]", "_", chiave) + ".tif"


def _scrivi_geotiff(dem, crs, percorso):
    import rasterio
    from rasterio.transform import from_origin
    res = _res_da(dem)
    xs, ys = np.asarray(dem["x"].values, float), np.asarray(dem["y"].values, float)
    tr = from_origin(float(xs[0]) - res / 2.0, float(ys[0]) + res / 2.0, res, res)
    percorso = Path(percorso)
    percorso.parent.mkdir(parents=True, exist_ok=True)
    tmp = percorso.with_name("." + percorso.name + f".{os.getpid()}.tmp")
    try:
        with rasterio.open(tmp, "w", driver="GTiff", height=dem.sizes["y"], width=dem.sizes["x"], count=1, dtype="float32", crs=crs, transform=tr, nodata=WCS_NODATA,
                           compress="deflate") as dst:
            dst.write(np.where(np.isfinite(dem.values), dem.values, WCS_NODATA).astype("float32"), 1)
        os.replace(tmp, percorso)
    finally:
        tmp.unlink(missing_ok=True)


def _leggi_geotiff(percorso):
    import rasterio
    from pyproj import CRS
    with rasterio.open(percorso) as src:
        a = src.read(1).astype("float32")
        a[(a == src.nodata) | ~np.isfinite(a)] = np.nan
        tr, crs = src.transform, CRS.from_user_input(src.crs.to_string())
        xs = tr.c + (np.arange(src.width) + 0.5) * tr.a
        ys = tr.f + (np.arange(src.height) + 0.5) * tr.e
    da = xr.DataArray(a, dims=("y", "x"), coords={"y": ys, "x": xs}, name="quota")
    da.attrs["crs"] = crs
    return da, crs


def _ritaglia(da, bounds):
    y_dec = float(da["y"][0]) > float(da["y"][-1])
    return da.sel(x=slice(bounds[0], bounds[2]), y=slice(bounds[3], bounds[1]) if y_dec else slice(bounds[1], bounds[3]))


def cerca_in_cache(cache_dir, sorgente, epsg, bounds, res):
    """File TIFF in cache_dir/terreno della stessa sorgente, UTM e risoluzione il cui riquadro contiene bounds: il piu piccolo che basta, oppure None (indice per nome)."""
    if cache_dir is None:
        return None
    pref = re.sub(r"[^A-Za-z0-9_.-]", "_", f"{sorgente}_{epsg}_")
    suff = re.sub(r"[^A-Za-z0-9_.-]", "_", f"_{res:g}") + ".tif"
    migliore = None
    for p in (Path(cache_dir) / "terreno").glob(pref + "*" + suff):
        try:
            b = [float(x) for x in p.name[len(pref):-len(suff)].split("_")]
        except ValueError:
            continue
        if len(b) != 4 or not (b[0] <= bounds[0] + 1e-6 and b[1] <= bounds[1] + 1e-6 and b[2] >= bounds[2] - 1e-6 and b[3] >= bounds[3] - 1e-6):
            continue
        area = (b[2] - b[0]) * (b[3] - b[1])
        if CS.fresco(p, SERVIZIO_INGV if sorgente == "ingv" else "cdse") and (migliore is None or area < migliore[0]):
            migliore = (area, p)
    return migliore[1] if migliore else None


def _da_cache(cache_dir, sorgente, epsg, bounds, res):
    p = cerca_in_cache(cache_dir, sorgente, epsg, bounds, res)
    if p is None:
        return None
    try:
        da, crs = _leggi_geotiff(p)
        da = _ritaglia(da, bounds)
        if da.sizes["x"] > 0 and da.sizes["y"] > 0:
            return da, crs
    except Exception:
        return None          # illeggibile: il file non si tocca, si fa una sola nuova richiesta
    return None


# ---------------------------------------------------------------- TINITALY (WCS)
def bounds_wcs(zones, margin_m):
    """Riquadro (minx, miny, maxx, maxy) in EPSG:32632 delle zone con margine, allineato alla griglia di 10 m (verso l'esterno)."""
    minx, miny, maxx, maxy = zones.to_crs(WCS_EPSG).total_bounds
    q = lambda v, f: f(v / WCS_RES) * WCS_RES
    return (q(minx - margin_m, math.floor), q(miny - margin_m, math.floor), q(maxx + margin_m, math.ceil), q(maxy + margin_m, math.ceil))


def in_estensione_wcs(bounds):
    e = WCS_ESTENSIONE
    return bounds[0] >= e[0] and bounds[1] >= e[1] and bounds[2] <= e[2] and bounds[3] <= e[3]


def _get_wcs(session, params, sleep, max_retry=3, timeout=120):
    ultimo = "nessuna risposta"
    for t in range(max_retry + 1):
        try:
            r = session.get(WCS_URL, params=params, timeout=timeout)
        except Exception as ex:
            ultimo = f"errore di rete ({type(ex).__name__})"
            sleep(min(2.0 ** t, 30.0))
            continue
        if r.status_code == 200:
            tipo = str((getattr(r, "headers", None) or {}).get("content-type", "")).lower()
            if "tiff" in tipo or r.content[:4] in (b"II*\x00", b"MM\x00*"):
                return r
            raise RuntimeError(f"INGV ha risposto senza un GeoTIFF: {r.content[:200]!r}")
        ultimo = f"HTTP {r.status_code}"
        if r.status_code in (429, 500, 502, 503, 504):
            sleep(min(2.0 ** (t + 1), 60.0))
            continue
        raise RuntimeError(f"INGV ha risposto {r.status_code}: {getattr(r, 'text', '')[:200]}")
    raise RuntimeError(f"INGV non ha risposto correttamente dopo {max_retry + 1} tentativi ({ultimo})")


def _incolla(full, minx, maxy, res, content):
    """Inserisce un GeoTIFF restituito dal servizio nel mosaico usando la sua trasformazione (robusto a differenze di un pixel nel ritaglio)."""
    from rasterio.io import MemoryFile
    with MemoryFile(content) as mf:
        with mf.open() as src:
            a = src.read(1).astype("float32")
            tr, nod = src.transform, src.nodata
    a[(a == (WCS_NODATA if nod is None else nod)) | ~np.isfinite(a)] = np.nan
    i0, j0 = int(round((tr.c - minx) / res)), int(round((maxy - tr.f) / res))
    H, W = full.shape
    a0, b0 = max(0, -j0), max(0, -i0)
    a1, b1 = min(a.shape[0], H - j0), min(a.shape[1], W - i0)
    if a1 > a0 and b1 > b0:
        full[j0 + a0:j0 + a1, i0 + b0:i0 + b1] = a[a0:a1, b0:b1]


def scarica_tinitaly(zones, margin_m, cache_dir=None, session=None, sleep=time.sleep, max_total_px=MAX_TOTAL_PX):
    """Ritaglio TINITALY (DataArray y,x in EPSG:32632, crs) delle zone con margine. Cache e ricerca di un file che contenga l'area (nessun secondo download).
    Solleva ValueError fuori dall'estensione del servizio o con troppi pochi pixel validi, RuntimeError se INGV non risponde."""
    from pyproj import CRS
    bounds = bounds_wcs(zones, margin_m)
    if not in_estensione_wcs(bounds):
        raise ValueError("area fuori dall'estensione di TINITALY (Italia)")
    crs = CRS.from_epsg(WCS_EPSG)
    hit = _da_cache(cache_dir, "ingv", WCS_EPSG, bounds, WCS_RES)
    if hit is not None:
        print("[cache] terreno: da un file in cache che contiene l'area, nessun download da INGV", flush=True)
        return hit[0], crs, "cache"
    W, H, minx, maxy, tiles = AD.plan_tiles(bounds, WCS_RES, max_px=WCS_TILE_PX)
    if W * H > max_total_px:
        raise ValueError(f"{W * H / 1e6:.0f} milioni di pixel richiesti (max {max_total_px / 1e6:.0f}): ridurre l'area o il margine")
    s = session
    if s is None:
        import requests
        s = requests
    full = np.full((H, W), np.nan, dtype="float32")
    for i0, j0, w, h in tiles:
        x0, y1 = minx + i0 * WCS_RES, maxy - j0 * WCS_RES
        params = {"service": "WCS", "version": "2.0.1", "request": "GetCoverage", "coverageId": WCS_COVERAGE, "format": "image/tiff",
                  "subset": [f"E({x0:.0f},{x0 + w * WCS_RES:.0f})", f"N({y1 - h * WCS_RES:.0f},{y1:.0f})"]}
        r = _get_wcs(s, params, sleep)
        _incolla(full, minx, maxy, WCS_RES, r.content)
    if np.isfinite(full).mean() < MIN_COPERTURA:
        raise ValueError("TINITALY non copre l'area (meno della meta dei pixel ha un valore): area fuori dall'Italia o sul mare aperto")
    xs = minx + (np.arange(W) + 0.5) * WCS_RES
    ys = maxy - (np.arange(H) + 0.5) * WCS_RES
    da = xr.DataArray(full, dims=("y", "x"), coords={"y": ys, "x": xs}, name="quota", attrs={"fonte": FONTI["ingv"], "risoluzione_m": WCS_RES, "crs": crs})
    if cache_dir is not None:
        _scrivi_geotiff(da, crs, Path(cache_dir) / "terreno" / _nome_cache("ingv", WCS_EPSG, bounds, WCS_RES))
    return da, crs, "rete"


# ---------------------------------------------------------------- Copernicus DEM su CDSE (ripiego)
def _evalscript_dem():
    return ("//VERSION=3\nfunction setup() { return { input: [{bands: [\"DEM\"]}], output: { bands: 1, sampleType: \"FLOAT32\" } }; }\n"
            "function evaluatePixel(s) { return [s.DEM]; }")


def scarica_cdse_dem(zones, margin_m, token, cache_dir=None, session=None, quota=None, sleep=time.sleep, istanza=CDSE_ISTANZA, max_total_px=MAX_TOTAL_PX):
    """Copernicus DEM da CDSE (Process API, tipo «dem») sulle zone con margine, in UTM locale. Ritorna (DataArray, crs, istanza usata). Se l'istanza a 30 m non e accessibile
    (HTTP 401, 403: serve la registrazione CCM) ripiega su COPERNICUS_90 senza ripetere il calcolo del riquadro."""
    from pyproj import CRS
    z4 = zones.to_crs(4326)
    utm = z4.estimate_utm_crs()
    epsg = utm.to_epsg()
    minx, miny, maxx, maxy = z4.to_crs(utm).total_bounds
    b = (minx - margin_m, miny - margin_m, maxx + margin_m, maxy + margin_m)
    crs = CRS.from_epsg(epsg)
    for ist in (istanza, CDSE_ISTANZA_RIPIEGO) if istanza != CDSE_ISTANZA_RIPIEGO else (istanza,):     # prima la cache di entrambe le istanze
        res = CDSE_RES[ist]
        hit = _da_cache(cache_dir, f"cdse_{ist}", epsg, b, res)
        if hit is not None:
            print("[cache] terreno: da un file in cache che contiene l'area, nessuna elaborazione richiesta a CDSE", flush=True)
            return hit[0], crs, ist
    if not token:
        raise RuntimeError("mancano le credenziali CDSE e il DEM non e in cache")
    s = session
    if s is None:
        import requests
        s = requests
    ultimo = None
    for ist in (istanza, CDSE_ISTANZA_RIPIEGO) if istanza != CDSE_ISTANZA_RIPIEGO else (istanza,):
        res = CDSE_RES[ist]
        W, H, mx, my, tiles = AD.plan_tiles(b, res)
        if W * H > max_total_px:
            raise ValueError(f"{W * H / 1e6:.0f} milioni di pixel richiesti (max {max_total_px / 1e6:.0f}): ridurre l'area o il margine")
        full = np.full((H, W), np.nan, dtype="float32")
        try:
            for i0, j0, w, h in tiles:
                x0, y1 = mx + i0 * res, my - j0 * res
                payload = {"input": {"bounds": {"bbox": [x0, y1 - h * res, x0 + w * res, y1], "properties": {"crs": f"http://www.opengis.net/def/crs/EPSG/0/{epsg}"}},
                                     "data": [{"type": "dem", "dataFilter": {"demInstance": ist}, "processing": {"upsampling": "BILINEAR", "downsampling": "BILINEAR"}}]},
                           "output": {"width": w, "height": h, "responses": [{"identifier": "default", "format": {"type": "image/tiff"}}]},
                           "evalscript": _evalscript_dem()}
                pu = 2.0 * max(0.005, w * h / 512.0 ** 2) / 3.0      # stima: 1 banda FLOAT32 (fattore 2 rispetto a UINT8)
                r = AD._post_con_ripetizioni(s, AD.CDSE_PROCESS_URL, {"Authorization": f"Bearer {token}", "Accept": "image/tiff"}, payload, quota=quota, pu=pu, sleep=sleep)
                arr = AD._read_tiff(r.content).astype("float32")
                if arr.shape != (h, w):
                    raise RuntimeError(f"Riquadro di forma {arr.shape} invece di {(h, w)}")
                full[j0:j0 + h, i0:i0 + w] = arr
        except RuntimeError as ex:
            ultimo = ex
            if ist != CDSE_ISTANZA_RIPIEGO and re.search(r"risposto (401|402|403)\b", str(ex)):
                warnings.warn(f"Copernicus DEM {ist} non accessibile ({str(ex)[:120]}): ripiego su {CDSE_ISTANZA_RIPIEGO} (90 m)")
                continue
            raise
        xs = mx + (np.arange(W) + 0.5) * res
        ys = my - (np.arange(H) + 0.5) * res
        da = xr.DataArray(full, dims=("y", "x"), coords={"y": ys, "x": xs}, name="quota", attrs={"fonte": FONTI["cdse30" if ist == CDSE_ISTANZA else "cdse90"], "risoluzione_m": res, "crs": crs})
        if cache_dir is not None:
            _scrivi_geotiff(da, crs, Path(cache_dir) / "terreno" / _nome_cache(f"cdse_{ist}", epsg, (mx, my - H * res + 0.0, mx + W * res, my), res))
        return da, crs, ist
    raise ultimo or RuntimeError("Copernicus DEM non ottenuto")


def ottieni_dem(zones, cache_dir=None, token=None, margin_km=None, shade_margin_m=0.0, session=None, session_cdse=None, quota=None, sleep=time.sleep, usa_ingv=True):
    """DEM delle zone: cache (INGV, poi CDSE) -> INGV -> CDSE. Ritorna (DataArray, crs, info) con info = dict(sorgente 'ingv'|'cdse30'|'cdse90', risoluzione_m, origine 'cache'|'rete',
    fonte, fonte_dati, motivo_ripiego, margine_m). Solleva RuntimeError (con tutti i motivi) se nessuna sorgente risponde."""
    margin_m = max(float(MG.metri(margin_km)), float(shade_margin_m or 0.0))
    motivi = []
    if usa_ingv:
        try:
            da, crs, orig = scarica_tinitaly(zones, margin_m, cache_dir, session, sleep)
            return da, crs, dict(sorgente="ingv", risoluzione_m=WCS_RES, origine=orig, fonte=FONTI["ingv"], fonte_dati="TINITALY 1.1 INGV (10 m)", motivo_ripiego=None, margine_m=margin_m)
        except (ValueError, RuntimeError) as ex:
            motivi.append(f"TINITALY non usato: {str(ex)[:160]}")
    try:
        da, crs, ist = scarica_cdse_dem(zones, margin_m, token, cache_dir, session_cdse or session, quota, sleep)
        k = "cdse30" if ist == CDSE_ISTANZA else "cdse90"
        da.attrs["crs"] = crs
        return da, crs, dict(sorgente=k, risoluzione_m=CDSE_RES[ist], origine="rete" if token else "cache", fonte=FONTI[k], fonte_dati=f"Copernicus DEM ({CDSE_RES[ist]:.0f} m)",
                             motivo_ripiego="; ".join(motivi) or None, margine_m=margin_m)
    except Exception as ex:
        motivi.append(f"Copernicus DEM non ottenuto ({type(ex).__name__}: {str(ex)[:160]})")
    raise RuntimeError("; ".join(motivi))


# ---------------------------------------------------------------- strati, zone, sintesi
def terreno_per_ombra(risultato, usa=True, copernicus=False):
    """(dem, fonte_terreno, nota) da passare a edh_shadow.compute_shade(terreno=..., fonte_terreno=...) a partire dal risultato di esegui.
    Il terreno entra nelle ombre solo se `usa` e se il modello e il terreno nudo (TINITALY): Copernicus DEM e un modello della superficie (edifici e alberi inclusi) e sommarne
    l'altezza a quella degli edifici li conterebbe due volte, quindi si usa solo con copernicus=True (scelta esplicita). Senza dati o con terreno non usato: (None, None, nota)."""
    if not usa:
        return None, None, "ombre su terreno piano (OMBRA_CON_TERRENO = False)"
    dem = (risultato or {}).get("dem")
    info = ((risultato or {}).get("meta") or {}).get("terreno") or {}
    if dem is None:
        return None, None, "ombre su terreno piano: terreno non ottenuto"
    if info.get("sorgente") != "ingv" and not copernicus:
        return None, None, ("ombre su terreno piano: il terreno ottenuto e Copernicus DEM, un modello della superficie (edifici e alberi inclusi) che sommato all'altezza degli edifici li conterebbe due volte; "
                            "per usarlo comunque imposta OMBRA_TERRENO_COPERNICUS = True")
    return dem, info.get("fonte"), "ombre con terreno (" + str(info.get("fonte_dati") or info.get("fonte")) + ")"


def aggiungi_a_zone(zones, tab, meta=None):
    z = zones.copy()
    z.attrs = dict(getattr(zones, "attrs", {}) or {})
    chiave = z["zone_id"].astype(str) if "zone_id" in z.columns else pd.Series(z.index.astype(str), index=z.index)
    t = tab.copy()
    t.index = zones["zone_id"].astype(str).values if "zone_id" in zones.columns else tab.index
    for c in COLONNE:
        if c in t.columns and pd.to_numeric(t[c], errors="coerce").notna().any():
            z[c] = chiave.map(pd.to_numeric(t[c], errors="coerce")).values
    if meta:
        z.attrs["terreno_stato"] = dict(meta)
    return z


def disponibili(zones, colonne=COLONNE):
    return [c for c in colonne if c in zones.columns and pd.to_numeric(zones[c], errors="coerce").notna().any()]


def sintesi_valori(zones, colonne=COLONNE):
    """Tabella dei valori d'area: Indicatore, Zone con dato, Min, Mediana, Media, Max."""
    righe = []
    for c in disponibili(zones, colonne):
        v = pd.to_numeric(zones[c], errors="coerce").dropna()
        righe.append({"Indicatore": ETICHETTE[c] + (f" [{UNITA[c]}]" if UNITA[c] else ""), "Zone con dato": int(len(v)), "Min": float(v.min()), "Mediana": float(v.median()),
                      "Media": float(v.mean()), "Max": float(v.max())})
    return pd.DataFrame(righe, columns=["Indicatore", "Zone con dato", "Min", "Mediana", "Media", "Max"])


def strati_zone(zones, colonne=COLONNE):
    """Strati per zona della mappa 7b (edh_gridmap.save_stat_map(..., zone_layers=...)), stesso formato di edh_erba_acqua.strati_zone."""
    import matplotlib
    import matplotlib.pyplot as plt
    out = []
    for c in disponibili(zones, colonne):
        v = pd.to_numeric(zones[c], errors="coerce")
        lo, hi = (0.0, 100.0) if c == "esposizione_sud_pct" else (float(v.min()), max(float(v.max()), float(v.min()) + 1e-9))
        pal = [matplotlib.colors.to_hex(plt.get_cmap(CMAP[c])(x)) for x in np.linspace(0, 1, 9)]
        out.append({"key": c, "label": ETICHETTE[c], "unit": UNITA[c], "values": [float(x) if np.isfinite(x) else None for x in v.values], "lo": lo, "hi": hi, "pal": pal, "nd": 1})
    return out


def strato_quota(dem, crs):
    return dem, crs


def strato_pendenza(dem, crs):
    p, _ = derivate(dem)
    return p, crs


def parametri_modello():
    return {"soglia_pendenza_deg": SOGLIA_PENDENZA_DEG, "gradiente_k_km": QUOTA_GRADIENTE_K_KM}


def esegui(zones, cache_dir=None, token=None, margin_km=None, shade_margin_m=0.0, soglia_pendenza_deg=SOGLIA_PENDENZA_DEG, session=None, session_cdse=None, quota=None,
           sleep=None, usa_ingv=True):
    """Scarica (o legge dalla cache) il DEM e calcola COLONNE per zona. Non solleva eccezioni di rete: senza dato gli indicatori sono n.d. e il motivo e in meta['avvisi'].
    Ritorna dict(tab, meta, strati, zones, dem): dem = (DataArray quota, crs) per edh_shadow.compute_shade(terreno=...) o None; strati = {'quota': ..., 'pendenza': ...}
    per le mappe; meta = dict(stato 'completo' | 'non_eseguito', terreno = dict(sorgente, risoluzione_m, origine, fonte, fonte_dati, ...), margine_km, avvisi, fonti, parametri)."""
    sleep = sleep or time.sleep
    margin_km = MG.risolvi(margin_km)
    avvisi, meta, strati, dem = [], {"terreno": None, "margine_km": margin_km, "margine_m": max(MG.metri(margin_km), float(shade_margin_m or 0.0))}, {}, None
    try:
        da, crs, info = ottieni_dem(zones, cache_dir, token, margin_km, shade_margin_m, session, session_cdse, quota, sleep, usa_ingv)
        meta["terreno"] = info
        if info.get("motivo_ripiego"):
            avvisi.append("Terreno: " + info["motivo_ripiego"] + f". Usato {info['fonte_dati']}.")
        if info["sorgente"] == "cdse90":
            avvisi.append("Copernicus DEM a 90 m: pendenza ed esposizione sono molto meno dettagliate che a 10 m.")
        tab = terreno_per_zona(da, zones, crs, soglia_pendenza_deg)
        dem = (da, crs)
        strati["quota"], strati["pendenza"] = strato_quota(da, crs), strato_pendenza(da, crs)
        meta["stato"] = "completo"
        meta["fonti"] = [info["fonte"]]
    except Exception as ex:
        motivo = str(ex)[:300]
        avvisi.append(f"Terreno non ottenuto ({type(ex).__name__}: {motivo}): indicatori n.d., nessuno zero sostitutivo; le ombre restano a terreno piano")
        tab = pd.DataFrame(np.nan, index=zones.index, columns=list(COLONNE))
        meta["stato"], meta["fonti"] = "non_eseguito", []
    meta["avvisi"] = avvisi
    meta["parametri"] = dict(parametri_modello(), soglia_pendenza_deg=float(soglia_pendenza_deg))
    meta["quota"] = quota.riepilogo() if quota is not None and hasattr(quota, "riepilogo") else None
    return {"tab": tab, "meta": meta, "strati": strati, "dem": dem, "zones": aggiungi_a_zone(zones, tab, meta)}
