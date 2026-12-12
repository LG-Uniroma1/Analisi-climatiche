# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Emissivita del costruito per pixel da ESA WorldCover nella LST diurna Landsat (EMISSIVITA_COSTRUITO = worldcover | sobrino).

Problema: l'emissività di Sobrino et al. (2004) dipende solo dall'NDVI (suolo nudo 0,97, vegetazione 0,99, acqua 0,991) e non distingue il costruito (tetti, asfalto, calcestruzzo),
che in banda 10 di Landsat (10,6-11,19 um) ha un'emissivita media un poco piu bassa.

Metodo (per ogni pixel Landsat di 30 m della composita estiva):
    f_imp = quota di pixel ESA WorldCover (10 m) di classe 50 «Built-up» dentro il pixel (3 x 3 sotto-pixel allineati alla griglia del raster LST; sui pixel con dato)
    eps = f_imp x 0,964 + (1 - f_imp) x eps_Sobrino                     (eps_costruito 0,964; intervallo 0,956-0,972)
    1 / LST_nuova = 1 / LST + (lambda / rho) x ln(eps / eps_Sobrino)     (e la stessa equazione di Sobrino con la stessa temperatura di brillanza: correzione esatta, non una stima)
Dove WorldCover non ha dato per almeno meta del pixel (MIN_FRAC_VALIDA) resta l'emissività di Sobrino (f_imp non definita).

Valore 0,964 (0,956-0,972): emissivita di classe «urbano» nella banda 10 di Landsat 8-9 (10,6-11,19 um), da due fonti satellitari indipendenti: ASTER classe urbano 0,960 +- 0,008 (10,25-10,95 um) e
0,969 +- 0,006 (10,95-11,65 um) (Ranjbar et al. 2025, https://doi.org/10.1029/2024JH000464), con controllo MODIS banda 31 (10,78-11,28 um) urbano 0,966-0,970 della classificazione di Snyder et al. (1998,
https://doi.org/10.1080/014311698214497). Sono valori di CLASSE (media su citta diverse), non di materiale ne della citta in esame: l'incertezza di 0,008 su eps vale circa 0,6 K (a 320 K) sulla LST per f_imp = 1.

Dato di copertura: ESA WorldCover 10 m 2021 v200 (Zanaga et al. 2022, https://doi.org/10.5281/zenodo.7254221, licenza CC BY 4.0), tasselli COG 3 x 3 gradi del bucket pubblico ESA su AWS
(https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/), letti a finestra con ritaglio dell'area, senza credenziali; il ritaglio e salvato in cache (`servizi/worldcover/`) e riusato: nessun secondo download.
Perche non la collezione Sentinel Hub: la collezione BYOC di WorldCover (byoc-0b940c63-45dd-4e6b-8019-c3660b81b884) e sull'endpoint services.sentinel-hub.com (Planet), non su sh.dataspace.copernicus.eu usato qui;
su Copernicus Data Space WorldCover e solo nella federazione openEO (Terrascope). Entrambe richiederebbero nuove credenziali.

Correzione per zona della LST diurna per zona (Statistics API, mediana pluriennale): non si puo rifare la statistica con la nuova emissivita (la Statistics API non vede f_imp), quindi si somma a ogni zona
la differenza media pixel per pixel (LST_nuova - LST) della composita dell'ultima estate sui pixel validi della zona (stessi pixel per i due valori). L'approssimazione (differenza dell'ultima estate applicata alla mediana
pluriennale) e dichiarata: f_imp e fissa, la differenza dipende dalla temperatura solo in modo debole (meno di 1 % del suo valore per 10 K).
LST notturna Sentinel-3 SLSTR (1 km): INVARIATA. E un prodotto ufficiale L2 con emissivita e algoritmo propri (non ricalcolabile da qui: non abbiamo la temperatura di brillanza), il pixel di 1 km e
quasi sempre misto e la quota costruita a 1 km non rappresenta il pixel; la correzione resterebbe dichiarata ma non verificabile. La LST non entra nel rischio: e un indicatore descrittivo (SUHI).
"""
import json
import math
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

import edh_cache_servizi as CS
import edh_sentinel as S

SCELTE = ("worldcover", "sobrino")
EPS_COSTRUITO = 0.964
EPS_COSTRUITO_MIN, EPS_COSTRUITO_MAX = 0.956, 0.972
CLASSE_COSTRUITO = 50          # ESA WorldCover: 50 = Built-up
MIN_FRAC_VALIDA = 0.5          # frazione minima di sotto-pixel WorldCover con dato (e di pixel con f_imp dentro la zona) per usare WorldCover
LAMBDA_M = S.LAMBDA_M          # lunghezza d'onda efficace banda 10 Landsat (m)
RHO_MK = S.RHO_MK              # h c / k (m K)
VERSIONE_DATO = "ESA WorldCover 10 m 2021 v200"
LICENZA = "CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/)"
CITAZIONE = "Zanaga D. et al. (2022), ESA WorldCover 10 m 2021 v200, DOI 10.5281/zenodo.7254221"
BASE_URL = "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map"
PIXEL_MAX_RITAGLIO = 150_000_000   # pixel massimi del ritaglio WorldCover (150 MB uint8): oltre, ripiego su Sobrino dichiarato
FONTI_EPS = (
    "ASTER, classe urbano: 0,960 +- 0,008 (10,25-10,95 um) e 0,969 +- 0,006 (10,95-11,65 um), Ranjbar et al. 2025, https://doi.org/10.1029/2024JH000464",
    "MODIS banda 31 (10,78-11,28 um), classi urbano: 0,966-0,970, Snyder et al. 1998, https://doi.org/10.1080/014311698214497",
)
SLSTR_NOTTE = "invariata"      # decisione dichiarata (vedi docstring del modulo)


class ErroreWorldCover(Exception):
    """WorldCover non disponibile (rete, tassello assente, area troppo grande): il ripiego su Sobrino e dichiarato."""


def controlla_scelta(valore):
    if valore not in SCELTE:
        raise ValueError(f"EMISSIVITA_COSTRUITO: {valore!r} non valido (scegliere {' oppure '.join(SCELTE)})")
    return valore


# ---------------------------------------------------------------- formule
def emissivita_mista(f, eps_sobrino, eps_costruito=EPS_COSTRUITO):
    """ε = f × eps_costruito + (1 - f) x eps_Sobrino (array); dove f non e definita (NaN) resta eps_Sobrino."""
    f = np.asarray(f, dtype=float)
    e0 = np.asarray(eps_sobrino, dtype=float)
    return np.where(np.isfinite(f), np.clip(f, 0.0, 1.0) * float(eps_costruito) + (1.0 - np.clip(f, 0.0, 1.0)) * e0, e0)


def correggi_lst(lst_c, eps_sobrino, f, eps_costruito=EPS_COSTRUITO):
    """LST in gradi Celsius con l'emissività mista al posto di quella di Sobrino, a pari temperatura di brillanza:
    1/T_nuova = 1/T + (lambda/rho) ln(eps_nuova/eps_Sobrino). Dove f, eps_Sobrino o LST mancano il valore non cambia."""
    t = np.asarray(lst_c, dtype=float) + 273.15
    e0 = np.asarray(eps_sobrino, dtype=float)
    e1 = emissivita_mista(f, e0, eps_costruito)
    ok = np.isfinite(t) & np.isfinite(e0) & (e0 > 0) & np.isfinite(e1) & (e1 > 0) & (t > 0)
    with np.errstate(all="ignore"):
        nuova = 1.0 / (1.0 / t + (LAMBDA_M / RHO_MK) * np.log(e1 / e0))
    return np.where(ok, nuova, t) - 273.15


# ---------------------------------------------------------------- tasselli WorldCover
def nome_tassello(lat_sw, lon_sw):
    """Nome del tassello 3 x 3 gradi con angolo sud-ovest (lat_sw, lon_sw), come ESA_WorldCover_10m_2021_v200_N39E012_Map.tif (latitudini e longitudini multiple di 3)."""
    return f"{'N' if lat_sw >= 0 else 'S'}{abs(int(lat_sw)):02d}{'E' if lon_sw >= 0 else 'W'}{abs(int(lon_sw)):03d}"


def tasselli(minlon, minlat, maxlon, maxlat):
    """Elenco ((lat_sw, lon_sw), nome) dei tasselli 3 x 3 gradi che intersecano il riquadro WGS84."""
    out = []
    la0, la1 = int(math.floor(minlat / 3.0)) * 3, int(math.floor(maxlat / 3.0)) * 3
    lo0, lo1 = int(math.floor(minlon / 3.0)) * 3, int(math.floor(maxlon / 3.0)) * 3
    for la in range(la0, la1 + 1, 3):
        for lo in range(lo0, lo1 + 1, 3):
            out.append(((la, lo), nome_tassello(la, lo)))
    return out


def url_tassello(nome, base_url=BASE_URL):
    return f"{str(base_url).rstrip('/')}/ESA_WorldCover_10m_2021_v200_{nome}_Map.tif"


def _esiste(url):
    """True se il tassello esiste. I tasselli sul mare non esistono (404): assenza di dato, non errore. Altri errori di rete sono sollevati."""
    if not str(url).startswith(("http://", "https://")):
        return Path(url).exists()
    try:
        rq = urllib.request.Request(url, method="HEAD")
        with urllib.request.urlopen(rq, timeout=30) as r:
            return 200 <= r.status < 300
    except urllib.error.HTTPError as ex:
        if ex.code in (403, 404):   # il bucket risponde 403 per gli oggetti assenti
            return False
        raise


def _leggi_ritaglio(bounds4326, base_url):
    """Ritaglio uint8 delle classi WorldCover sul riquadro WGS84 (minlon, minlat, maxlon, maxlat): (array, trasformazione, passo gradi). Lettura a finestra dei tasselli COG, allineata alla griglia dei tasselli."""
    import rasterio
    from rasterio.transform import Affine
    from rasterio.windows import Window
    minlon, minlat, maxlon, maxlat = [float(b) for b in bounds4326]
    elenco = tasselli(minlon, minlat, maxlon, maxlat)
    presenti = []
    for (la, lo), nome in elenco:
        url = url_tassello(nome, base_url)
        try:
            if _esiste(url):
                presenti.append(((la, lo), url))
        except Exception as ex:
            raise ErroreWorldCover(f"tassello {nome} non raggiungibile ({type(ex).__name__})") from ex
    if not presenti:
        raise ErroreWorldCover("nessun tassello WorldCover per l'area (mare o fuori copertura)")
    env = dict(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif", GDAL_HTTP_MAX_RETRY="3", GDAL_HTTP_RETRY_DELAY="2")
    with rasterio.Env(**env):
        with rasterio.open(presenti[0][1]) as s0:
            res, npx = float(s0.transform.a), int(s0.width)
        i0, i1 = int(math.floor((minlon + 180.0) / res)), int(math.ceil((maxlon + 180.0) / res))
        j0, j1 = int(math.floor((90.0 - maxlat) / res)), int(math.ceil((90.0 - minlat) / res))
        w, h = max(i1 - i0, 1), max(j1 - j0, 1)
        if w * h > PIXEL_MAX_RITAGLIO:
            raise ErroreWorldCover(f"area troppo grande per WorldCover ({w} x {h} pixel, limite {PIXEL_MAX_RITAGLIO:,} pixel)".replace(",", "."))
        mos = np.zeros((h, w), dtype="uint8")
        for (la, lo), url in presenti:
            c0, r0 = int(round((lo + 180.0) / res)), int(round((90.0 - (la + 3.0)) / res))   # indici globali dell'angolo nord-ovest del tassello
            ca, cb = max(i0, c0), min(i1, c0 + npx)
            ra, rb = max(j0, r0), min(j1, r0 + npx)
            if ca >= cb or ra >= rb:
                continue
            with rasterio.open(url) as src:
                blocco = src.read(1, window=Window(ca - c0, ra - r0, cb - ca, rb - ra))
            mos[ra - j0:rb - j0, ca - i0:cb - i0] = blocco
    tr = Affine(res, 0.0, -180.0 + i0 * res, 0.0, -res, 90.0 - j0 * res)
    return mos, tr, res


def scarica_classi(bounds4326, cache_dir=None, riscarica=False, base_url=BASE_URL):
    """Ritaglio delle classi WorldCover (array uint8, trasformazione affine, CRS EPSG:4326) per il riquadro WGS84, con cache GeoTIFF in `servizi/worldcover/`: la seconda chiamata non usa la rete.
    Solleva ErroreWorldCover se il dato non e disponibile."""
    import rasterio
    b = [round(float(x), 5) for x in bounds4326]
    nome = f"worldcover_v200_2021_{CS.chiave('worldcover', 'v200', 2021, b)}.tif"
    stato = {"rete": False}

    def scarica_in(tmp):
        mos, tr, _ = _leggi_ritaglio(b, base_url)
        stato["rete"] = True
        with rasterio.open(tmp, "w", driver="GTiff", height=mos.shape[0], width=mos.shape[1], count=1, dtype="uint8", crs="EPSG:4326", transform=tr, compress="deflate", nodata=0) as dst:
            dst.write(mos, 1)

    def controlla(p):
        with rasterio.open(p) as src:
            if src.count < 1 or src.width < 1 or src.height < 1:
                raise ValueError("GeoTIFF vuoto")
            src.read(1, window=((0, 1), (0, 1)))

    try:
        p = CS.ottieni_file("worldcover", nome, scarica_in, cache_dir=cache_dir, riscarica=riscarica, scadenza_giorni=3650, url=BASE_URL, stampa=False, controlla=controlla)
    except ErroreWorldCover:
        raise
    except Exception as ex:
        raise ErroreWorldCover(f"{type(ex).__name__}: {str(ex)[:120]}") from ex
    with rasterio.open(p) as src:
        return src.read(1), src.transform, src.crs


# ---------------------------------------------------------------- frazione costruita sulla griglia LST
def _griglia(da):
    x, y = np.asarray(da["x"].values, float), np.asarray(da["y"].values, float)
    res = abs(float(x[1] - x[0])) if len(x) > 1 else (abs(float(y[1] - y[0])) if len(y) > 1 else 30.0)
    return x, y, res


def frazione_costruita(classi, tr_src, crs_src, da_modello, crs_dst, min_frac_valida=MIN_FRAC_VALIDA, classe=CLASSE_COSTRUITO):
    """Quota di sotto-pixel WorldCover di classe `classe` dentro ogni pixel di `da_modello` (DataArray 2D y, x nel CRS `crs_dst`; passo multiplo di 10 m).
    Allineamento: le classi (griglia in gradi) sono ricampionate con il vicino piu prossimo su una griglia di 10 m in `crs_dst` che ha gli STESSI bordi dei pixel del raster (k x k sotto-pixel per pixel, k = passo / 10 m),
    poi si media a blocchi k x k: ogni sotto-pixel appartiene a un solo pixel. Il denominatore sono i sotto-pixel con dato (classe diversa da 0).
    Pixel con meno di min_frac_valida dei sotto-pixel con dato: NaN. Ritorna DataArray (y, x) con valori 0-1."""
    import xarray as xr
    from rasterio.enums import Resampling
    from rasterio.transform import Affine
    from rasterio.warp import reproject
    x, y, res = _griglia(da_modello)
    k = max(int(round(res / 10.0)), 1)
    sub = res / k
    h, w = len(y), len(x)
    x_sx = float(x[0]) - res / 2.0
    y_alto = float(y[0]) + (res / 2.0 if y[0] >= y[-1] else -res / 2.0)
    passo_y = -sub if y[0] >= y[-1] else sub
    dst_tr = Affine(sub, 0.0, x_sx, 0.0, passo_y, y_alto)
    dst = np.zeros((h * k, w * k), dtype="uint8")
    reproject(source=np.asarray(classi, dtype="uint8"), destination=dst, src_transform=tr_src, src_crs=crs_src, dst_transform=dst_tr, dst_crs=crs_dst,
              src_nodata=0, dst_nodata=0, resampling=Resampling.nearest)
    costruito = (dst == int(classe)).reshape(h, k, w, k).sum(axis=(1, 3)).astype(float)
    valido = (dst > 0).reshape(h, k, w, k).sum(axis=(1, 3)).astype(float)
    with np.errstate(all="ignore"):
        f = np.where(valido >= max(min_frac_valida, 1e-9) * k * k, costruito / valido, np.nan)
    return xr.DataArray(f, dims=("y", "x"), coords={"y": da_modello["y"].values, "x": da_modello["x"].values}, name="f_imp")


# ---------------------------------------------------------------- statistiche per zona
def _pixel_zone(da, crs, zones):
    """Per ogni zona gli indici (iy, ix) dei pixel con il centro dentro il poligono; se nessuno, il pixel piu vicino al punto interno. Ritorna lista (zone_id, iy, ix, metodo)."""
    import shapely
    z = zones.to_crs(crs) if crs is not None else zones
    xs, ys = np.asarray(da["x"].values, float), np.asarray(da["y"].values, float)
    out = []
    for zid, geom in zip(z["zone_id"].astype(str), z.geometry):
        x0, y0, x1, y1 = geom.bounds
        ix = np.where((xs >= x0) & (xs <= x1))[0]
        iy = np.where((ys >= y0) & (ys <= y1))[0]
        sel_y = sel_x = np.array([], dtype=int)
        metodo = "centri dei pixel"
        if len(ix) and len(iy):
            XX, YY = np.meshgrid(xs[ix], ys[iy])
            m = shapely.contains_xy(geom, XX, YY)
            jj, ii = np.where(m)
            sel_y, sel_x = iy[jj], ix[ii]
        if len(sel_y) == 0 and len(xs) and len(ys):
            p = geom.representative_point()
            sel_y, sel_x = np.array([int(np.argmin(np.abs(ys - p.y)))]), np.array([int(np.argmin(np.abs(xs - p.x)))])
            metodo = "pixel piu vicino (zona piu piccola di un pixel)"
        out.append((zid, sel_y, sel_x, metodo))
    return out


def tabella_effetto(zones, lst_sob, lst_nuova, eps_sob, eps_nuova, f, crs, lst_basso=None, lst_alto=None, min_frac_valida=MIN_FRAC_VALIDA):
    """Una riga per zona (zone_id, f_imp, eps_sobrino, eps_nuova, lst_sobrino_c, lst_nuova_c, delta_k, delta_k_eps_bassa, delta_k_eps_alta, n_pixel, n_validi, n_con_f, frac_f, usata, metodo).
    Medie sui pixel con LST valida: f_imp, eps e LST sono medie degli STESSI pixel, cosi che delta_k = media(LST_nuova - LST_sobrino). Zona usata se almeno min_frac_valida dei pixel con LST valida ha anche f_imp."""
    righe = []
    for zid, iy, ix, metodo in _pixel_zone(lst_sob, crs, zones):
        l0 = np.asarray(lst_sob.values, float)[iy, ix]
        l1 = np.asarray(lst_nuova.values if hasattr(lst_nuova, "values") else lst_nuova, float)[iy, ix]
        ff = np.asarray(f.values, float)[iy, ix]
        e0 = np.asarray(eps_sob.values, float)[iy, ix]
        e1 = np.asarray(eps_nuova.values if hasattr(eps_nuova, "values") else eps_nuova, float)[iy, ix]
        ok = np.isfinite(l0)
        n_ok = int(ok.sum())
        con_f = ok & np.isfinite(ff)
        frac = float(con_f.sum() / n_ok) if n_ok else 0.0
        usata = bool(n_ok and frac >= min_frac_valida)
        r = dict(zone_id=zid, n_pixel=int(len(iy)), n_validi=n_ok, n_con_f=int(con_f.sum()), frac_f=frac, usata=usata, metodo=metodo)
        if con_f.any():
            r.update(f_imp=float(ff[con_f].mean()), eps_sobrino=float(np.nanmean(e0[con_f])), eps_nuova=float(np.nanmean(e1[con_f])), lst_sobrino_c=float(l0[con_f].mean()),
                     lst_nuova_c=float(l1[con_f].mean()), delta_k=float((l1[con_f] - l0[con_f]).mean()))
            for chiave, arr in (("delta_k_eps_bassa", lst_basso), ("delta_k_eps_alta", lst_alto)):
                r[chiave] = float((np.asarray(arr, float)[iy, ix][con_f] - l0[con_f]).mean()) if arr is not None else np.nan
        else:
            r.update(f_imp=np.nan, eps_sobrino=np.nan, eps_nuova=np.nan, lst_sobrino_c=np.nan, lst_nuova_c=np.nan, delta_k=np.nan, delta_k_eps_bassa=np.nan, delta_k_eps_alta=np.nan)
        righe.append(r)
    return pd.DataFrame(righe)


# ---------------------------------------------------------------- oggetto EMISSIVITA (sezione 5e)
def prepara(ris_raster, zones, scelta="worldcover", cache_dir=None, riscarica=False, base_url=BASE_URL, min_frac_valida=MIN_FRAC_VALIDA, motivo_assente=None, scarica=None):
    """Oggetto EMISSIVITA del notebook (sezione 5e) dal risultato di edh_sentinel_raster.prepara(con_emissivita=True) (ris_raster['emissivita'] = {'lst': (DataArray C, crs), 'eps': (DataArray, crs)}).
    Ritorna dict: scelta, scelta_usata (worldcover | sobrino), stato (ok | parziale | sobrino | non_richiesto), motivo, anno, tab (DataFrame per zona), offset (zone_id -> K da sommare alla LST diurna di zona; solo zone usate),
    lst (DataArray LST con emissivita mista, crs), f (DataArray f_imp 0-1, crs), eps_costruito, intervallo, fonti. Mai eccezioni: il ripiego su Sobrino e dichiarato.
    `scarica`: funzione (bounds4326, cache_dir, riscarica, base_url) -> (classi, tr, crs), solo per i test."""
    out = dict(scelta=scelta, scelta_usata="sobrino", stato="sobrino", motivo="", anno=(ris_raster or {}).get("anno"), tab=None, offset={}, lst=None, f=None, eps_costruito=EPS_COSTRUITO,
               intervallo=(EPS_COSTRUITO_MIN, EPS_COSTRUITO_MAX), fonti=list(FONTI_EPS), dato=VERSIONE_DATO, licenza=LICENZA, citazione=CITAZIONE, n_zone=int(len(zones)) if zones is not None else 0,
               n_zone_usate=0, slstr=SLSTR_NOTTE, f_media=None)
    try:
        controlla_scelta(scelta)
    except ValueError as ex:
        out["motivo"] = str(ex)
        return out
    if scelta == "sobrino":
        out.update(stato="non_richiesto", motivo="EMISSIVITA_COSTRUITO = sobrino: emissività di Sobrino et al. (2004) da NDVI (comportamento precedente)")
        return out
    em = (ris_raster or {}).get("emissivita")
    if not em:
        if motivo_assente:
            out["motivo"] = f"{motivo_assente}: resta l'emissività di Sobrino"
        else:
            mot = [a for a in (ris_raster or {}).get("avvisi", []) if "LST diurna" in a]
            out["motivo"] = (mot[0] if mot else "raster LST diurna con emissività non disponibile (credenziali Copernicus Data Space, quota di Processing Unit o nessun pixel valido)") + ": resta l'emissività di Sobrino"
        return out
    (lst, crs), (eps, _) = em["lst"], em["eps"]
    try:
        from rasterio.warp import transform_bounds
        x, y, res = _griglia(lst)
        b = transform_bounds(crs, "EPSG:4326", float(x.min()) - res, float(y.min()) - res, float(x.max()) + res, float(y.max()) + res)
        pad = 0.0005
        b4326 = (b[0] - pad, b[1] - pad, b[2] + pad, b[3] + pad)
        classi, tr, crs_wc = (scarica or scarica_classi)(b4326, cache_dir, riscarica, base_url)
        f = frazione_costruita(classi, tr, crs_wc, lst, crs, min_frac_valida=min_frac_valida)
    except ErroreWorldCover as ex:
        out["motivo"] = f"WorldCover non disponibile ({ex}): resta l'emissività di Sobrino"
        return out
    except Exception as ex:
        out["motivo"] = f"WorldCover non elaborabile ({type(ex).__name__}: {str(ex)[:120]}): resta l'emissività di Sobrino"
        return out
    lv, ev, fv = np.asarray(lst.values, float), np.asarray(eps.values, float), np.asarray(f.values, float)
    nuova = correggi_lst(lv, ev, fv)
    basso = correggi_lst(lv, ev, fv, EPS_COSTRUITO_MIN)
    alto = correggi_lst(lv, ev, fv, EPS_COSTRUITO_MAX)
    import xarray as xr
    lst_n = lst.copy(data=np.where(np.isfinite(lv), nuova, np.nan))
    eps_n = xr.DataArray(emissivita_mista(fv, ev), dims=lst.dims, coords=lst.coords)
    tab = tabella_effetto(zones, lst, lst_n.values, eps, eps_n, f, crs, lst_basso=np.where(np.isfinite(lv), basso, np.nan), lst_alto=np.where(np.isfinite(lv), alto, np.nan), min_frac_valida=min_frac_valida)
    out.update(tab=tab, lst=(lst_n, crs), f=(f, crs), f_media=float(np.nanmean(fv[np.isfinite(lv) & np.isfinite(fv)])) if (np.isfinite(lv) & np.isfinite(fv)).any() else None)
    usate = tab[tab["usata"]]
    out["offset"] = {str(r.zone_id): float(r.delta_k) for r in usate.itertuples()}
    out["n_zone_usate"] = int(len(usate))
    if not np.isfinite(fv).any():
        out.update(stato="sobrino", motivo="WorldCover senza dato sull'area: resta l'emissività di Sobrino")
    elif len(usate) == len(tab) and len(tab):
        out.update(scelta_usata="worldcover", stato="ok")
    elif len(usate):
        out.update(scelta_usata="worldcover", stato="parziale", motivo=f"{len(tab) - len(usate)} zone con meno del {100 * min_frac_valida:.0f} % di pixel LST con f_imp: per quelle resta l'emissività di Sobrino")
    else:
        out.update(stato="sobrino", motivo="nessuna zona ha abbastanza pixel con f_imp: resta l'emissività di Sobrino")
    return out


def applica_a_tab(tab, em):
    """Copia della tabella di edh_sentinel.esegui()['tab'] (indice zone_id, lst_giorno_c in gradi Celsius) con la LST diurna di zona corretta con l'emissività mista:
    lst_giorno_c += offset della zona (media pixel per pixel della composita dell'ultima estate). Aggiunge lst_giorno_c_sobrino (valore prima della correzione). Zone senza offset: invariate.
    Registra i valori pluriennali prima/dopo nella tabella dell'oggetto EMISSIVITA (colonne lst_pluriennale_sobrino_c e lst_pluriennale_nuova_c). Senza correzione ritorna la tabella invariata."""
    if tab is None or not em or not em.get("offset") or "lst_giorno_c" not in tab.columns:
        return tab
    t = tab.copy()
    ids = t.index.astype(str)
    off = pd.Series([em["offset"].get(i, np.nan) for i in ids], index=t.index, dtype=float)
    t["lst_giorno_c_sobrino"] = pd.to_numeric(t["lst_giorno_c"], errors="coerce")
    t["lst_giorno_c"] = t["lst_giorno_c_sobrino"] + off.fillna(0.0)
    if em.get("tab") is not None:
        mp0 = dict(zip(ids, t["lst_giorno_c_sobrino"]))
        mp1 = dict(zip(ids, t["lst_giorno_c"]))
        em["tab"]["lst_pluriennale_sobrino_c"] = [mp0.get(str(z), np.nan) for z in em["tab"]["zone_id"]]
        em["tab"]["lst_pluriennale_nuova_c"] = [mp1.get(str(z), np.nan) for z in em["tab"]["zone_id"]]
    return t


def applica_a_raster(extra, em, solo_lst=True):
    """Aggiorna `extra` (RASTER_SENTINEL: chiave -> (DataArray, crs)): lst_giorno con l'emissività mista (solo se la LST era tra i livelli richiesti) e f_costruito (quota costruita in %, 0-100).
    Ritorna extra (nuovo dict). Senza correzione ritorna extra invariato."""
    if not em or em.get("lst") is None or em.get("scelta_usata") != "worldcover":
        return extra
    nuovo = dict(extra or {})
    if solo_lst and "lst_giorno" in nuovo:
        nuovo["lst_giorno"] = em["lst"]
    f, crs = em["f"]
    nuovo["f_costruito"] = (f * 100.0, crs)
    return nuovo


# ---------------------------------------------------------------- testo, tabelle, manifest
def _f(x, nd=2):
    return "n.d." if x is None or not np.isfinite(float(x)) else f"{float(x):.{nd}f}".replace(".", ",")


def testo_emissivita(em):
    """Righe di testo per il notebook e il report: scelta, valori, effetto sulla LST."""
    if not em:
        return []
    if em.get("stato") == "non_richiesto":
        return ["Emissività: EMISSIVITA_COSTRUITO = sobrino (emissività di Sobrino da NDVI, senza distinguere il costruito); nessun dato WorldCover richiesto."]
    if em.get("scelta_usata") != "worldcover":
        return [f"Emissività: resta quella di Sobrino da NDVI. Motivo: {em.get('motivo') or 'non indicato'}."]
    t = em.get("tab")
    righe = [f"Emissività del costruito: ESA WorldCover 10 m 2021 (classe 50), quota costruita per pixel Landsat di 30 m; ε = f × {_f(em['eps_costruito'], 3)} + (1 − f) × ε di Sobrino "
             f"(intervallo {_f(em['intervallo'][0], 3)}-{_f(em['intervallo'][1], 3)}). Zone con correzione: {em['n_zone_usate']} su {em['n_zone']}."]
    if em.get("motivo"):
        righe.append(em["motivo"] + ".")
    if t is not None and len(t) and t["delta_k"].notna().any():
        u = t[t["usata"]]
        righe.append(f"Quota costruita media {_f(100 * u['f_imp'].mean(), 0)} % (da {_f(100 * u['f_imp'].min(), 0)} a {_f(100 * u['f_imp'].max(), 0)} % tra le zone); LST diurna di zona {_f(u['delta_k'].mean())} K in media "
                     f"(da {_f(u['delta_k'].min())} a {_f(u['delta_k'].max())} K) con {_f(EPS_COSTRUITO, 3)}, da {_f(u['delta_k_eps_alta'].mean())} a {_f(u['delta_k_eps_bassa'].mean())} K agli estremi dell'intervallo.")
    righe.append("LST notturna Sentinel-3 SLSTR (1 km): invariata (prodotto ufficiale con emissività propria, pixel misto).")
    return righe


def tabella_zone(em):
    """DataFrame per zona (report e manifest) o None."""
    if not em or em.get("tab") is None:
        return None
    return em["tab"]


def info_json(em):
    """Riepilogo serializzabile (senza raster) per il manifest."""
    if not em:
        return None
    out = {k: em.get(k) for k in ("scelta", "scelta_usata", "stato", "motivo", "anno", "n_zone", "n_zone_usate", "eps_costruito", "dato", "licenza", "citazione", "slstr", "f_media")}
    out["intervallo_eps_costruito"] = list(em.get("intervallo") or ())
    out["fonti_eps"] = list(em.get("fonti") or ())
    t = tabella_zone(em)
    if t is not None:
        out["zone"] = json.loads(t.to_json(orient="records", double_precision=5))
        u = t[t["usata"]]
        if len(u):
            out["effetto_lst_diurna_k"] = dict(media=round(float(u["delta_k"].mean()), 3), minimo=round(float(u["delta_k"].min()), 3), massimo=round(float(u["delta_k"].max()), 3))
    return out


def aggiungi_al_manifest(outdir, em, name="pipeline_manifest.json"):
    """Aggiunge a pipeline_manifest.json la voce 'emissivita' (info_json); le altre voci restano. Ritorna il percorso, oppure None se non c'e niente da scrivere."""
    info = info_json(em)
    if not info or not outdir:
        return None
    import edh_metadata as MD
    p = Path(outdir) / name
    data = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    data["emissivita"] = MD.sanitize(info)
    return MD.write_json_atomic(p, data)


def avviso_fallback(em):
    """Testo di avviso se EMISSIVITA_COSTRUITO = worldcover ma si e ripiegato (del tutto o in parte) su Sobrino; None altrimenti."""
    if not em or em.get("scelta") != "worldcover":
        return None
    if em.get("stato") == "sobrino":
        return f"EMISSIVITA_COSTRUITO = worldcover non applicata, resta l'emissività di Sobrino: {em.get('motivo')}"
    if em.get("stato") == "parziale":
        return em.get("motivo")
    return None


def strati_zone(em, zones):
    """Strato per zona «Quota costruita (WorldCover)» per la mappa 7b (chiave f_imp_pct, %): una lista con un elemento, vuota senza dati."""
    if not em or em.get("tab") is None or zones is None or len(zones) == 0:
        return []
    import matplotlib
    import matplotlib.pyplot as plt
    t = em["tab"]
    mp = dict(zip(t["zone_id"].astype(str), np.where(t["usata"], 100.0 * t["f_imp"], np.nan)))
    v = np.array([mp.get(str(z), np.nan) for z in zones["zone_id"]], dtype=float)
    if not np.isfinite(v).any():
        return []
    pal = [matplotlib.colors.to_hex(plt.get_cmap("Greys")(x)) for x in np.linspace(0.1, 0.9, 9)]
    return [{"key": "f_imp_pct", "label": "Quota costruita (WorldCover)", "unit": "%", "values": [float(x) if np.isfinite(x) else None for x in v], "lo": 0.0, "hi": 100.0, "pal": pal, "nd": 0}]
