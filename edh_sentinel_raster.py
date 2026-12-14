# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Raster NDVI e LST dell'ultima estate da Copernicus Data Space (Process API) per la mappa 7b (opzione SENTINEL_RASTER).

Una sola immagine composita per indicatore: mediana per pixel delle osservazioni valide di giugno-agosto dell'ultimo anno (mosaicking ORBIT, UINT16 per
non raddoppiare le Processing Unit). Fonti e maschere come in edh_sentinel (NDVI Sentinel-2 L2A 10 m con SCL; LST Landsat 8-9 30 m di giorno; LST Sentinel-3 SLSTR 1 km di notte).
L'immagine e salvata in cache come GeoTIFF (`servizi/cdse/`) e riusata: nessun secondo download, e senza credenziali la cache basta.

Costo: la stima in PU (area in pixel / 512^2 x bande / 3 x scene attese, https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Overview/ProcessingUnit.html)
e fatta PRIMA della richiesta e confrontata con il tetto dell'esecuzione (lo stesso della sezione 5e, Quota condivisa) e con le quote mensili: se lo supera la richiesta
non parte e il salto e dichiarato negli avvisi. Senza credenziali e senza cache: salto con messaggio. Nessuna eccezione verso il notebook, nessun segreto nei messaggi.

I valori sono quantizzati in UINT16: NDVI = q * 0,0001 - 1; LST (K) = q * 0,01; q = 0 significa senza dato. I raster sono una sola estate e non sostituiscono
i valori per zona (mediana di piu estati, Statistical API); servono solo per vedere la struttura spaziale nella mappa.

Albedo a onde corte (opzione con_albedo, ALBEDO_FONTE = sentinel2): la STESSA richiesta dell'NDVI (stesse scene, stessa maschera SCL, stessa composita) restituisce una seconda banda,
l'albedo a banda larga di ogni osservazione valida (combinazione lineare di B02, B03, B04, B08, B11, B12 con i coefficienti di Bonafoni e Sekertekin 2020, edh_albedo.COEFF) e ne prende
la mediana per pixel. La stima delle PU usa le 7 bande lette (B02, B03, B04, B08, B11, B12, SCL) invece di 3. La richiesta con albedo ha un nome di cache proprio: la cache dell'NDVI senza albedo non e toccata.

Emissivita del costruito (opzione con_emissivita, EMISSIVITA_COSTRUITO diverso da nessuno): la richiesta della LST diurna Landsat restituisce una seconda banda, la mediana per pixel dell'emissivita
di Sobrino et al. (2004) usata per ogni osservazione valida (q = round(emissivita * 10000)), cosi che edh_emissivita possa sostituire l'emissivita dove la fonte della quota costruita (CLMS, ISPRA o WorldCover) indica costruito.
Le bande lette sono le stesse (le PU dipendono dalle bande in ingresso, non da quelle in uscita): stesso costo stimato; ma e una NUOVA richiesta con nome di cache proprio (la cache a una banda non basta,
manca l'emissivita). La LST della prima banda e identica a quella a una banda.
"""
import math
from datetime import date

import numpy as np

import edh_cache_servizi as CS
import edh_sentinel as S

URL = "https://sh.dataspace.copernicus.eu/api/v1/process"   # stesso indirizzo gia usato da edh_autodata ed edh_terreno
VERSIONE = "1"
INDICATORI = ("ndvi", "lst_giorno", "lst_notte")
MARGINE_RASTER_M = 200.0     # predefinito di RASTER_MARGINE_M (sezione 7b): margine di ritaglio dei raster, separato da MARGINE_RICERCA_KM (docs/MARGINI.md)
LATO_MAX_PX = 2500          # limite della Process API (2500 x 2500 pixel per richiesta)
MAX_NUVOLE_S2 = 60          # copertura nuvolosa massima della scena Sentinel-2 (filtro a livello di scena; la maschera SCL resta per pixel)
BANDE_NDVI_ALBEDO = 7   # B02, B03, B04, B08, B11, B12, SCL (dataMask esclusa)
BANDE = {"ndvi": 3, "lst_giorno": 5, "lst_notte": 3}   # bande lette dall'evalscript (dataMask esclusa); per Landsat B03, B04, B05, B10, BQA (stima prudente: piu del conteggio statistico)
# valore = q * moltiplicatore + offset (q = 0: senza dato); per la LST il valore e in kelvin, convertito in gradi Celsius in lettura
SCALA = {"ndvi": (1e-4, -1.0), "lst_giorno": (0.01, -273.15), "lst_notte": (0.01, -273.15), "albedo": (1e-4, 0.0), "emissivita": (1e-4, 0.0)}   # albedo ed emissivita = q * 0,0001 (q = 0: senza dato)
CHIAVE_STRATO = {"ndvi": "ndvi", "lst_giorno": "lst_giorno", "lst_notte": "lst_notte", "albedo": "albedo"}   # chiavi attese da edh_raster_nativo.costruisci(extra=...)
ETICHETTA = {"albedo": "Albedo Sentinel-2 10 m", "ndvi": "NDVI Sentinel-2 10 m", "lst_giorno": "LST diurna Landsat 8-9 30 m", "lst_notte": "LST notturna Sentinel-3 SLSTR 1 km"}
RISOLUZIONE_M = {"ndvi": 10.0, "lst_giorno": 30.0, "lst_notte": 1000.0}   # passo richiesto (m): nativo di ciascun sensore


# ---------------------------------------------------------------- evalscript (compositi per pixel)
_MEDIANA_JS = (
    "function mediana(v) {\n"
    "  v.sort(function (a, b) { return a - b; });\n"
    "  var n = v.length;\n"
    "  return n % 2 ? v[(n - 1) / 2] : 0.5 * (v[n / 2 - 1] + v[n / 2]);\n"
    "}\n")


def evalscript_ndvi(scl_valide=S.SCL_VALIDE, min_osservazioni=S.MIN_GIORNI["ndvi"], con_albedo=False):
    """NDVI = (B08 - B04) / (B08 + B04): mediana per pixel delle osservazioni con SCL tra le classi valide (stessa maschera di edh_sentinel). Uscita UINT16: q = round((NDVI + 1) * 10000), 0 = senza dato.
    con_albedo=True: seconda banda UINT16 con l'albedo a banda larga (edh_albedo.COEFF) mediana delle STESSE osservazioni valide, q = round(albedo * 10000) tra 1 e 10000, 0 = senza dato;
    l'osservazione e valida solo se tutte e sei le bande sono finite (riflettanza di Sentinel Hub, valori negativi gia portati a zero)."""
    if con_albedo:
        return _evalscript_ndvi_albedo(scl_valide, min_osservazioni)
    valide = ",".join(str(int(c)) for c in scl_valide)
    return ("//VERSION=3\n"
            "function setup() {\n"
            "  return {input: [{bands: [\"B04\", \"B08\", \"SCL\", \"dataMask\"]}],\n"
            "          output: {id: \"default\", bands: 1, sampleType: \"UINT16\"}, mosaicking: \"ORBIT\"};\n"
            "}\n"
            f"var VALIDE = [{valide}];\nvar MIN_OSS = {int(min_osservazioni)};\n" + _MEDIANA_JS +
            "function evaluatePixel(samples) {\n"
            "  var v = [];\n"
            "  for (var i = 0; i < samples.length; i++) {\n"
            "    var s = samples[i];\n"
            "    var den = s.B08 + s.B04;\n"
            "    if (s.dataMask === 1 && den > 0 && VALIDE.indexOf(s.SCL) >= 0) { v.push((s.B08 - s.B04) / den); }\n"
            "  }\n"
            "  if (v.length < MIN_OSS) { return [0]; }\n"
            "  var m = Math.min(mediana(v), 1);\n"
            "  return [Math.max(1, Math.round((m + 1) * 10000))];\n"
            "}\n")


def _evalscript_ndvi_albedo(scl_valide, min_osservazioni):
    import edh_albedo as AL
    valide = ",".join(str(int(c)) for c in scl_valide)
    c = AL.COEFF
    return ("//VERSION=3\n"
            "function setup() {\n"
            "  return {input: [{bands: [\"B02\", \"B03\", \"B04\", \"B08\", \"B11\", \"B12\", \"SCL\", \"dataMask\"]}],\n"
            "          output: {id: \"default\", bands: 2, sampleType: \"UINT16\"}, mosaicking: \"ORBIT\"};\n"
            "}\n"
            f"var VALIDE = [{valide}];\nvar MIN_OSS = {int(min_osservazioni)};\n"
            f"var W_B02 = {c['B02']}, W_B03 = {c['B03']}, W_B04 = {c['B04']}, W_B08 = {c['B08']}, W_B11 = {c['B11']}, W_B12 = {c['B12']};\n" + _MEDIANA_JS +
            "function evaluatePixel(samples) {\n"
            "  var v = [], a = [];\n"
            "  for (var i = 0; i < samples.length; i++) {\n"
            "    var s = samples[i];\n"
            "    var den = s.B08 + s.B04;\n"
            "    var alb = W_B02 * s.B02 + W_B03 * s.B03 + W_B04 * s.B04 + W_B08 * s.B08 + W_B11 * s.B11 + W_B12 * s.B12;\n"
            "    if (s.dataMask === 1 && den > 0 && isFinite(alb) && VALIDE.indexOf(s.SCL) >= 0) { v.push((s.B08 - s.B04) / den); a.push(alb); }\n"
            "  }\n"
            "  if (v.length < MIN_OSS) { return [0, 0]; }\n"
            "  var m = Math.min(mediana(v), 1);\n"
            "  var al = Math.min(Math.max(mediana(a), 0), 1);\n"
            "  return [Math.max(1, Math.round((m + 1) * 10000)), Math.max(1, Math.round(al * 10000))];\n"
            "}\n")


def evalscript_lst_landsat(ndvis=None, ndviv=None, min_osservazioni=S.MIN_GIORNI["lst_giorno"], con_emissivita=False):
    """LST diurna Landsat 8-9 L1 come edh_sentinel.evalscript_lst_landsat (single-channel, emissivita da NDVI, Sobrino et al. 2004), poi mediana per pixel delle osservazioni valide.
    Uscita UINT16: q = round(LST in kelvin * 100), 0 = senza dato.
    con_emissivita=True: seconda banda UINT16 con la mediana per pixel dell'emissivita di Sobrino delle STESSE osservazioni valide, q = round(emissivita * 10000), 0 = senza dato."""
    ndvis = S.NDVI_SUOLO if ndvis is None else float(ndvis)
    ndviv = S.NDVI_VEG if ndviv is None else float(ndviv)
    if not (ndvis < ndviv):
        raise ValueError("soglie NDVI incoerenti: NDVIs deve essere minore di NDVIv")
    return ("//VERSION=3\n"
            "function setup() {\n"
            "  return {input: [{bands: [\"B03\", \"B04\", \"B05\", \"B10\", \"BQA\", \"dataMask\"]}],\n"
            f"          output: {{id: \"default\", bands: {2 if con_emissivita else 1}, sampleType: \"UINT16\"}}, mosaicking: \"ORBIT\"}};\n"
            "}\n"
            f"var NDVIs = {ndvis}, NDVIv = {ndviv}, EW = {S.EMISS_ACQUA}, ES = {S.EMISS_SUOLO}, EV = {S.EMISS_VEG}, F = {S.FATTORE_F};\n"
            f"var LAMBDA = {S.LAMBDA_M}, RHO = {S.RHO_MK}, LMIN = {S.LST_MIN_C}, LMAX = {S.LST_MAX_C};\nvar MIN_OSS = {int(min_osservazioni)};\n" + _MEDIANA_JS +
            "function lstPixel(s) {\n"
            "  var q = decodeL8C2Qa(s.BQA);\n"
            "  var ok = s.dataMask === 1 && !q.fill && !q.cloud && !q.dilatedCloud && !q.cirrus && !q.cloudShadow\n"
            "           && s.B10 > 173 && s.B10 < 65000 && s.B03 > 0 && s.B04 > 0 && s.B05 > 0 && (s.B05 + s.B04) > 0;\n"
            "  if (!ok) { return null; }\n"
            "  var ndvi = (s.B05 - s.B04) / (s.B05 + s.B04);\n"
            "  var ndwi = (s.B03 - s.B05) / (s.B03 + s.B05);\n"
            "  var e;\n"
            "  if (ndwi > 0) { e = EW; }\n"
            "  else if (ndvi < NDVIs) { e = ES; }\n"
            "  else if (ndvi > NDVIv) { e = EV; }\n"
            "  else { var pv = Math.pow((ndvi - NDVIs) / (NDVIv - NDVIs), 2); e = EV * pv + ES * (1 - pv) + (1 - ES) * (1 - pv) * F * EV; }\n"
            "  var bt = s.B10;\n"
            "  var lst = bt / (1 + (LAMBDA * bt / RHO) * Math.log(e));\n"
            "  return (isFinite(lst) && lst - 273.15 > LMIN && lst - 273.15 < LMAX) ? {t: lst, e: e} : null;\n"
            "}\n"
            "function evaluatePixel(samples) {\n"
            "  var v = [], ee = [];\n"
            "  for (var i = 0; i < samples.length; i++) { var x = lstPixel(samples[i]); if (x !== null) { v.push(x.t); ee.push(x.e); } }\n"
            + ("  if (v.length < MIN_OSS) { return [0, 0]; }\n"
               "  return [Math.round(mediana(v) * 100), Math.max(1, Math.round(mediana(ee) * 10000))];\n" if con_emissivita else
               "  if (v.length < MIN_OSS) { return [0]; }\n"
               "  return [Math.round(mediana(v) * 100)];\n") +
            "}\n")


def evalscript_lst_slstr(min_osservazioni=S.MIN_GIORNI["lst_notte"]):
    """LST notturna Sentinel-3 SLSTR L2 come edh_sentinel.evalscript_lst_slstr (nuvola, neve, flag giorno), poi mediana per pixel. Uscita UINT16: q = round(LST in kelvin * 100), 0 = senza dato."""
    return ("//VERSION=3\n"
            "function setup() {\n"
            "  return {input: [{bands: [\"LST\", \"BAYES\", \"CONFIDENCE\", \"dataMask\"]}],\n"
            "          output: {id: \"default\", bands: 1, sampleType: \"UINT16\"}, mosaicking: \"ORBIT\"};\n"
            "}\n"
            f"var MIN_OSS = {int(min_osservazioni)};\n" + _MEDIANA_JS +
            "function evaluatePixel(samples) {\n"
            "  var v = [];\n"
            "  for (var i = 0; i < samples.length; i++) {\n"
            "    var s = samples[i];\n"
            "    var nuvola = (s.BAYES & 2) !== 0 || (s.CONFIDENCE & 16384) !== 0;\n"
            "    var neve = (s.CONFIDENCE & 8192) !== 0;\n"
            "    var giorno = (s.CONFIDENCE & 1024) !== 0;\n"
            "    if (s.dataMask === 1 && !nuvola && !neve && !giorno && s.LST > 223 && s.LST < 323) { v.push(s.LST); }\n"
            "  }\n"
            "  if (v.length < MIN_OSS) { return [0]; }\n"
            "  return [Math.round(mediana(v) * 100)];\n"
            "}\n")


def _evalscript(ind, soglie_ndvi=None, scl_valide=S.SCL_VALIDE, con_albedo=False, con_emissivita=False):
    if ind == "ndvi":
        return evalscript_ndvi(scl_valide, con_albedo=con_albedo)
    if ind == "lst_giorno":
        return evalscript_lst_landsat(*(soglie_ndvi or (None, None)), con_emissivita=con_emissivita)
    return evalscript_lst_slstr()


# ---------------------------------------------------------------- geometria, anno, stima, richiesta
def anno_raster(anni=None, oggi=None):
    """Anno dell'immagine: il piu recente tra gli anni configurati (SENTINEL_ANNI), altrimenti l'ultima estate conclusa (settembre incluso)."""
    if anni:
        return int(max(int(a) for a in anni))
    return S.anni_predefiniti(oggi, 1)[0]


def riquadro(zones, margine_m, risoluzione, lato_max=LATO_MAX_PX):
    """(epsg UTM, (minx, miny, maxx, maxy) allineato alla griglia di `risoluzione`, W, H, risoluzione usata). Il riquadro e quello delle zone piu il margine; se supera
    `lato_max` pixel per lato il passo e aumentato (il raster resta un'unica richiesta) e la risoluzione usata e maggiore di quella richiesta."""
    z4 = zones.to_crs(4326)
    utm = z4.estimate_utm_crs()
    x0, y0, x1, y1 = z4.to_crs(utm).total_bounds
    m = float(margine_m)
    x0, y0, x1, y1 = x0 - m, y0 - m, x1 + m, y1 + m
    res = float(risoluzione)
    larg = max(x1 - x0, res)
    alt = max(y1 - y0, res)
    res_usata = res
    if max(larg, alt) / res > lato_max:
        res_usata = math.ceil(max(larg, alt) / lato_max / res) * res   # multiplo del passo nativo: la media a blocchi resta esatta
    minx, miny = math.floor(x0 / res_usata) * res_usata, math.floor(y0 / res_usata) * res_usata
    maxx, maxy = math.ceil(x1 / res_usata) * res_usata, math.ceil(y1 / res_usata) * res_usata
    w, h = max(int(round((maxx - minx) / res_usata)), 1), max(int(round((maxy - miny) / res_usata)), 1)
    return utm.to_epsg(), (minx, miny, maxx, maxy), w, h, res_usata


def stima_pu(ind, w, h, con_albedo=False):
    """PU stimate di una richiesta Process API UINT16 con le scene attese di giugno-agosto (S.SCENE_ATTESE): prudente, non e la spesa letta dal servizio.
    con_albedo (solo ind = ndvi): 7 bande lette (B02, B03, B04, B08, B11, B12, SCL) invece di 3."""
    return S.stima_pu(w, h, BANDE_NDVI_ALBEDO if (con_albedo and ind == "ndvi") else BANDE[ind], n_campioni=S.SCENE_ATTESE[ind], statistica=False, float32=False)


def payload(ind, epsg, bounds, w, h, anno, soglie_ndvi=None, scl_valide=S.SCL_VALIDE, con_albedo=False, con_emissivita=False):
    """Corpo della richiesta alla Process API: un solo GeoTIFF UINT16 a una banda (NDVI con albedo: due bande, NDVI e albedo; LST diurna con emissivita: due bande, LST ed emissivita di Sobrino)."""
    da, a = S.finestra_estate(anno)
    filtro = {"timeRange": {"from": da, "to": a}}
    if ind == "ndvi":
        filtro["maxCloudCoverage"] = MAX_NUVOLE_S2
    elif ind == "lst_notte":
        filtro["orbitDirection"] = "ASCENDING"   # passaggio ascendente = notte, come nella sezione 5e
    return {"input": {"bounds": {"bbox": [float(b) for b in bounds], "properties": {"crs": f"http://www.opengis.net/def/crs/EPSG/0/{int(epsg)}"}},
                      "data": [{"type": S._TIPO[ind], "dataFilter": filtro}]},
            "output": {"width": int(w), "height": int(h), "responses": [{"identifier": "default", "format": {"type": "image/tiff"}}]},
            "evalscript": _evalscript(ind, soglie_ndvi, scl_valide, con_albedo, con_emissivita)}


def _nome_file(ind, anno, epsg, bounds, res, soglie_ndvi, con_albedo=False, con_emissivita=False):
    parti = ["sentinel_raster", VERSIONE, ind, int(epsg), [round(float(b), 1) for b in bounds], float(res), int(anno),
             list(S.SCL_VALIDE) if ind == "ndvi" else None, [round(float(x), 4) for x in soglie_ndvi] if (soglie_ndvi and ind == "lst_giorno") else None,
             S.MIN_GIORNI[ind], MAX_NUVOLE_S2 if ind == "ndvi" else None]
    if con_albedo and ind == "ndvi":
        parti.append("albedo_bonafoni2020")   # richiesta a due bande: nome proprio, la cache dell'NDVI senza albedo resta valida
    if con_emissivita and ind == "lst_giorno":
        parti.append("emissivita_sobrino2004")   # richiesta a due bande (LST ed emissivita): nome proprio, la cache della LST a una banda resta valida
    return f"raster_{ind}{'_albedo' if (con_albedo and ind == 'ndvi') else ''}{'_emis' if (con_emissivita and ind == 'lst_giorno') else ''}_{int(anno)}_{CS.chiave(*parti)}.tif"


# ---------------------------------------------------------------- lettura del GeoTIFF
def leggi_geotiff(percorso_o_byte, epsg_ripiego=None, bounds_ripiego=None, ind="ndvi", banda=1):
    """DataArray 2D (dims y, x; centri dei pixel nel CRS del file) con i valori fisici (NDVI; LST in gradi Celsius; ind = albedo o emissivita con banda = 2 per i file a due bande), NaN dove q = 0. Ritorna (DataArray, crs)."""
    import rasterio
    import xarray as xr
    from rasterio.io import MemoryFile
    from rasterio.transform import from_bounds
    if isinstance(percorso_o_byte, (bytes, bytearray)):
        with MemoryFile(bytes(percorso_o_byte)) as mf, mf.open() as src:
            q, tr, crs = src.read(int(banda)), src.transform, src.crs
    else:
        with rasterio.open(percorso_o_byte) as src:
            q, tr, crs = src.read(int(banda)), src.transform, src.crs
    h, w = q.shape
    if (crs is None or tr.is_identity) and bounds_ripiego is not None:   # GeoTIFF senza georeferenziazione: si usa quella della richiesta
        tr, crs = from_bounds(*bounds_ripiego, w, h), (f"EPSG:{int(epsg_ripiego)}" if epsg_ripiego else crs)
    mol, off = SCALA[ind]
    qf = q.astype("float64")
    v = np.where(q > 0, qf * mol + off, np.nan)
    xs = tr.c + (np.arange(w) + 0.5) * tr.a
    ys = tr.f + (np.arange(h) + 0.5) * tr.e
    da = xr.DataArray(v, dims=("y", "x"), coords={"y": ys, "x": xs}, name=ind)
    return da, crs


def _controlla(percorso, bande=1):
    import rasterio
    with rasterio.open(percorso) as src:
        if src.count < bande or src.width < 1 or src.height < 1:
            raise ValueError("GeoTIFF vuoto" if src.count >= 1 else f"GeoTIFF con {src.count} bande invece di {bande}")
        src.read(1)


# ---------------------------------------------------------------- costo, passo e scarico con cache
def _passo_base(ind, passo_m=None):
    """Passo richiesto: nativo del sensore; solo l'NDVI (e l'albedo nella sua richiesta) puo avere un passo piu grosso (20 o 30 m) deciso dal piano di PU."""
    return float(passo_m) if (passo_m and ind == "ndvi") else RISOLUZIONE_M[ind]


def costo_raster(ind, zones, anno, margine_m, passo_m=None, cache_dir=None, riscarica=False, soglie_ndvi=None, oggi=None, con_albedo=False, con_emissivita=False):
    """Costo di una richiesta raster senza farla: dict(pu = PU stimate da spendere (0 se il GeoTIFF e in cache), pu_nominale = stima della richiesta, res, pixel, in_cache, applicabile).
    applicabile = False se l'anno e prima della disponibilita del dato o l'estate non e conclusa (nessuna richiesta)."""
    oggi = oggi or date.today()
    con_albedo = bool(con_albedo) and ind == "ndvi"
    con_emissivita = bool(con_emissivita) and ind == "lst_giorno"
    if anno < S.ANNO_MIN[ind] or oggi < date(anno, 9, 1):
        return {"pu": 0.0, "pu_nominale": 0.0, "res": None, "pixel": None, "in_cache": False, "applicabile": False}
    epsg, bounds, w, h, res = riquadro(zones, margine_m, _passo_base(ind, passo_m))
    pu = stima_pu(ind, w, h, con_albedo)
    nome = _nome_file(ind, anno, epsg, bounds, res, soglie_ndvi, con_albedo, con_emissivita)
    cache = CS.presente("cdse", nome, cache_dir=cache_dir, riscarica=riscarica, scadenza_giorni=365)
    return {"pu": 0.0 if cache else pu, "pu_nominale": pu, "res": res, "pixel": [w, h], "in_cache": bool(cache), "applicabile": True}


def passo_raster(ind, zones, anno, margine_m, cliente=None, cache_dir=None, riscarica=False, soglie_ndvi=None, oggi=None, con_albedo=False, con_emissivita=False, residuo=None):
    """Passo del raster quando non c'e un piano: 10 m se la stima sta nelle PU residue del tetto o se il GeoTIFF e in cache; altrimenti 20 e poi 30 m (il minimo che ci sta; se nessuno ci sta, 30 m
    e la richiesta sara saltata dal tetto). Solo per l'NDVI (con l'albedo); gli altri indicatori restano al passo nativo. Ritorna (passo, nel_budget, costi)."""
    if ind != "ndvi":
        return RISOLUZIONE_M[ind], True, []
    costi = [(p, costo_raster(ind, zones, anno, margine_m, p, cache_dir, riscarica, soglie_ndvi, oggi, con_albedo, con_emissivita)["pu"]) for p in S.PASSI_NDVI_M]
    if residuo is None:
        residuo = cliente.quota.pu_residue() if cliente is not None else float("inf")
    f = cliente.quota.fattore() if cliente is not None else 1.0
    passo, ok = S.scegli_passo(costi, residuo, f)
    return passo, ok, costi


def _uno(ind, zones, anno, margine_m, cliente, cache_dir, riscarica, soglie_ndvi, oggi, con_albedo=False, con_emissivita=False, passo_m=None, riserva=0.0):
    """Raster di un indicatore. Ritorna (esito dict, (DataArray, crs) oppure None, dict di strati aggiuntivi: {"albedo": (DataArray, crs)} con con_albedo per l'NDVI,
    {"emissivita": (DataArray, crs)} con con_emissivita per la LST diurna; vuoto altrimenti). Non solleva: ogni problema e nell'esito."""
    con_albedo = bool(con_albedo) and ind == "ndvi"
    con_emissivita = bool(con_emissivita) and ind == "lst_giorno"
    esito = {"indicatore": ind, "etichetta": ETICHETTA[ind], "anno": int(anno), "stato": "saltato", "motivo": "", "pu_stimate": None, "pu_lette": None, "pixel": None, "risoluzione_m": None, "passo_richiesto_m": _passo_base(ind, passo_m), "albedo": con_albedo, "emissivita": con_emissivita, "causa": ""}
    if anno < S.ANNO_MIN[ind]:
        esito["motivo"] = f"anno {anno} prima della disponibilita del dato (dal {S.ANNO_MIN[ind]})"
        return esito, None, {}
    if oggi < date(anno, 9, 1):
        esito["motivo"] = f"estate {anno} non ancora conclusa"
        return esito, None, {}
    epsg, bounds, w, h, res = riquadro(zones, margine_m, _passo_base(ind, passo_m))
    pu = stima_pu(ind, w, h, con_albedo)   # le bande in ingresso sono le stesse con l'emissivita: stessa stima
    esito.update(pu_stimate=round(pu, 2), pixel=[w, h], risoluzione_m=res)
    nome = _nome_file(ind, anno, epsg, bounds, res, soglie_ndvi, con_albedo, con_emissivita)
    stato = {"rete": False}

    def scarica_in(tmp):
        if cliente is None:
            raise S.ErroreCDSE("credenziali CDSE non disponibili (CDSE_CLIENT_ID e CDSE_CLIENT_SECRET) e immagine non in cache")
        cliente.token()   # senza credenziali o con autenticazione rifiutata: errore subito, nessuna richiesta
        ok, motivo = cliente.quota.puo_spendere(pu, riserva)
        if not ok:
            raise S.QuotaEsaurita(f"stima {pu:.1f} PU, {motivo}")
        stato["rete"] = True
        r = cliente.post(URL, payload(ind, epsg, bounds, w, h, anno, soglie_ndvi, con_albedo=con_albedo, con_emissivita=con_emissivita), pu, accept="image/tiff", traccia=esito)
        with open(tmp, "wb") as f:
            f.write(r.content)

    try:
        p = CS.ottieni_file("cdse", nome, scarica_in, cache_dir=cache_dir, riscarica=riscarica, scadenza_giorni=365, url=URL, stampa=False,
                            controlla=(lambda q: _controlla(q, 2)) if (con_albedo or con_emissivita) else _controlla)
        da, crs = leggi_geotiff(p, epsg_ripiego=epsg, bounds_ripiego=bounds, ind=ind)
        alb = leggi_geotiff(p, epsg_ripiego=epsg, bounds_ripiego=bounds, ind="albedo", banda=2) if con_albedo else None
        emi = leggi_geotiff(p, epsg_ripiego=epsg, bounds_ripiego=bounds, ind="emissivita", banda=2) if con_emissivita else None
    except S.QuotaEsaurita as ex:
        esito.update(motivo=str(ex), causa="quota")
        return esito, None, {}
    except S.ErroreCDSE as ex:
        esito.update(motivo=str(ex), causa="errore")
        return esito, None, {}
    except Exception as ex:   # rete, GeoTIFF illeggibile, disco: il resto del notebook prosegue
        esito.update(motivo=f"{type(ex).__name__}: {S.pulisci(ex, 120)}", causa="errore")
        return esito, None, {}
    ok_alb = alb is not None and bool(np.isfinite(alb[0].values).any())
    ok_emi = emi is not None and bool(np.isfinite(emi[0].values).any())
    if not np.isfinite(da.values).any() and not ok_alb:
        esito.update(stato="vuoto", motivo="nessun pixel valido nell'estate (nuvole o area senza copertura)")
        return esito, None, {}
    esito.update(stato="rete" if stato["rete"] else "cache", motivo="")
    piu = {}
    if ok_alb:
        piu["albedo"] = alb
    if ok_emi and np.isfinite(da.values).any():
        piu["emissivita"] = emi
    return esito, ((da, crs) if np.isfinite(da.values).any() else None), piu


def voce_richiesta(esito):
    """Voce dell'elenco delle richieste (come le serie per zona di edh_sentinel.esegui): tipo raster, zona '(area)', stima, PU lette, stato (rete, cache, vuoto, saltata, errore) e motivo."""
    st = esito.get("stato")
    if st == "saltato":
        st = "errore" if esito.get("causa") == "errore" else "saltata"
    return {"tipo": "raster", "indicatore": esito["indicatore"], "zona": "(area)", "anno": esito["anno"], "passo_m": esito.get("risoluzione_m") or esito.get("passo_richiesto_m"),
            "pu_stimate": esito.get("pu_stimate"), "pu_lette": esito.get("pu_lette"), "stato": st, "motivo": esito.get("motivo") or "",
            "albedo": bool(esito.get("albedo")), "emissivita": bool(esito.get("emissivita")), "pixel": esito.get("pixel")}


def prepara(zones, anni=None, indicatori=INDICATORI, margine_m=None, cache_dir=None, cliente=None, riscarica=False, soglie_ndvi=None, oggi=None, con_albedo=False, con_emissivita=False, piano=None):
    """Raster per la mappa 7b. `cliente`: edh_sentinel.Cliente con la Quota della sezione 5e (None: solo cache). Ritorna dict:
    extra (chiave -> (DataArray, crs), da passare a save_stat_map come raster_extra), avvisi (testo per il notebook), esiti (uno per indicatore), pu_stimate (somma delle richieste fatte), anno.
    con_albedo=True: la richiesta dell'NDVI (fatta anche se "ndvi" non e tra gli indicatori) ha una seconda banda con l'albedo a banda larga; extra["albedo"] = (DataArray, crs) e ris["albedo"] lo riporta.
    Con con_albedo=True e "ndvi" non richiesto, extra non contiene "ndvi" (solo "albedo").
    con_emissivita=True: la richiesta della LST diurna (fatta anche se "lst_giorno" non e tra gli indicatori) ha una seconda banda con l'emissivita di Sobrino; ris["emissivita"] = {"lst": (DataArray, crs), "eps": (DataArray, crs)} (LST e emissivita di Sobrino sulla stessa griglia)
    e extra["lst_giorno"] resta la LST con l'emissivita di Sobrino (la correzione della quota costruita e fatta da edh_emissivita). Con "lst_giorno" non richiesto, extra non lo contiene.
    piano: risultato di edh_sentinel_piano.pianifica (passo del raster NDVI e dell'albedo deciso con le serie); None = passo scelto qui con le PU residue del tetto (passo_raster).
    Ritorna anche voci (elenco delle richieste con stima, PU lette, stato, motivo). Mai eccezioni: indicatori non ottenuti sono negli avvisi."""
    oggi = oggi or date.today()
    anno = anno_raster(anni, oggi)
    margine_m = MARGINE_RASTER_M if margine_m is None else margine_m
    extra, avvisi, esiti, pu_rete, aggiuntivi = {}, [], [], 0.0, {}
    if zones is None or len(zones) == 0:
        return {"extra": extra, "avvisi": ["raster saltato: nessuna zona"], "esiti": esiti, "pu_stimate": 0.0, "anno": anno, "emissivita": None, "voci": []}
    chiesti = set(indicatori or [])
    if con_albedo:
        chiesti.add("ndvi")   # l'albedo viaggia nella richiesta dell'NDVI
    if con_emissivita:
        chiesti.add("lst_giorno")   # l'emissivita viaggia nella richiesta della LST diurna
    voci = []
    for ind in [i for i in INDICATORI if i in chiesti]:
        passo = None
        if ind == "ndvi":
            passo = ((piano or {}).get("passi_raster") or {}).get("ndvi")
            if passo is None:
                passo, _ok, _c = passo_raster(ind, zones, anno, margine_m, cliente, cache_dir, riscarica, soglie_ndvi, oggi, con_albedo, con_emissivita)
        esito, ris, piu = _uno(ind, zones, anno, margine_m, cliente, cache_dir, riscarica, soglie_ndvi, oggi, con_albedo=con_albedo, con_emissivita=con_emissivita, passo_m=passo)
        esiti.append(esito)
        voci.append(voce_richiesta(esito))
        alb = piu.get("albedo")
        if alb is not None:
            extra["albedo"] = alb
        if piu.get("emissivita") is not None and ris is not None:
            aggiuntivi["emissivita"] = {"lst": ris, "eps": piu["emissivita"]}   # LST (Sobrino) ed emissivita di Sobrino sulla stessa griglia, per edh_emissivita
        if ris is not None and not (ind in ("ndvi", "lst_giorno") and ind not in set(indicatori or [])):
            extra[CHIAVE_STRATO[ind]] = ris
        if ris is not None or alb is not None:
            if esito["stato"] == "rete":
                pu_rete += esito["pu_stimate"] or 0.0
            if esito["risoluzione_m"] and esito["risoluzione_m"] > RISOLUZIONE_M[ind] * 1.001:
                if esito["passo_richiesto_m"] > RISOLUZIONE_M[ind] * 1.001:
                    avvisi.append(f"{ETICHETTA[ind]}: passo {esito['risoluzione_m']:g} m invece di {RISOLUZIONE_M[ind]:g} m (la stima a {RISOLUZIONE_M[ind]:g} m supera le PU residue del tetto; "
                                  f"passo scelto dal piano: {esito['passo_richiesto_m']:g} m" + (f"; {LATO_MAX_PX} pixel per lato al massimo" if esito["risoluzione_m"] > esito["passo_richiesto_m"] * 1.001 else "") + ")")
                else:
                    avvisi.append(f"{ETICHETTA[ind]}: area grande, passo richiesto {esito['risoluzione_m']:g} m invece di {RISOLUZIONE_M[ind]:g} m "
                                  f"(limite di {LATO_MAX_PX} pixel per richiesta)")
        elif esito["stato"] == "vuoto":
            avvisi.append(f"{ETICHETTA[ind]} ({anno}): {esito['motivo']}")
        else:
            avvisi.append(f"{ETICHETTA[ind]} ({anno}): raster saltato, {esito['motivo']}")
    return {"extra": extra, "avvisi": avvisi, "esiti": esiti, "pu_stimate": round(pu_rete, 2), "anno": anno, "emissivita": aggiuntivi.get("emissivita"), "voci": voci}


def sintesi(ris):
    """Righe di testo per il notebook."""
    righe = []
    for e in ris["esiti"]:
        if e["stato"] in ("rete", "cache"):
            righe.append(f"{e['etichetta']}{' con albedo (Bonafoni e Sekertekin 2020)' if e.get('albedo') else ''}{' con emissivita (seconda banda)' if e.get('emissivita') else ''} {e['anno']}: {e['pixel'][0]} x {e['pixel'][1]} pixel a {e['risoluzione_m']:g} m, "
                         + ("scaricato" if e["stato"] == "rete" else "da cache") + (f" (stima {e['pu_stimate']:g} PU)" if e["stato"] == "rete" else ""))
    return righe
