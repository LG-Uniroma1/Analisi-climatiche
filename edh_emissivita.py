# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Emissivita del costruito per pixel nella LST diurna Landsat, con una catena di fonti per la quota costruita (EMISSIVITA_COSTRUITO = auto | clms | ispra | worldcover | nessuno).

Catena «auto» (12/12/2026, in ordine; la prima fonte che copre tutte le zone vince, senza mescolare fonti):
    1. clms: Copernicus HRL Imperviousness Density 2024, 10 m, frazione continua 0-100 % (f = IMD / 100), con l'accesso CLMS di edh_clms.py (stessa chiave CLMS_SERVICE_KEY, stessa cache): il raster e quello gia scaricato
       nella sezione 5 (nessuna seconda richiesta). Senza chiave, servizio fuori linea o raster assente: ripiego silenzioso, dichiarato nel manifest.
    2. ispra: consumo di suolo ISPRA/SNPA 2024, 10 m, SOLO Italia: raster di classi gia letto e messo in cache da edh_soil (nessun download). Costruito = consumo di suolo PERMANENTE (codici 1 e 2: edifici, strade pavimentate,
       ferrovia, aeroporti, porti, altre aree impermeabili o pavimentate, serre pavimentate, discariche); NON costruito: suolo non consumato, reversibile (terra battuta, cantieri, cave, fotovoltaico a terra, strade non pavimentate)
       e altre coperture non consumate (corpi idrici artificiali, rotonde e svincoli, serre non pavimentate). Pixel senza dato o fuori dall'Italia: nessun dato.
    3. worldcover: ESA WorldCover 10 m 2021 v200, classe 50 Built-up, tasselli COG pubblici (ripiego finale e fuori dall'Italia).
Emissività per classe (EMISSIVITA_CLASSI = tabella | nessuna, 13/12/2026, predefinito «tabella»): la parte NON costruita del pixel non usa più l'emissività di Sobrino da NDVI ma la media pesata, sui sotto-pixel WorldCover di 10 m
dentro il pixel, delle emissività della tabella per classe di superficie (edh_superfici: alberi, arbusti, prato e coltivo, suolo nudo, acqua; valori MODIS banda 31, ipotesi di corrispondenza IGBP-WorldCover dichiarate):
    eps = f x 0,964 + (1 - f) x eps_classi,   eps_classi = Σ n_c eps_c / Σ n_c sulle classi tabulate non costruite (il costruito di WorldCover è escluso: f viene dalla catena delle fonti).
Dove i sotto-pixel non costruiti di classi tabulate sono meno di MIN_FRAC_NON_COSTRUITO (10 %) di quelli con dato, o WorldCover non è disponibile, resta Sobrino (dichiarato). La formula del costruito non cambia (0,964).
Con «nessuna» la parte non costruita torna a Sobrino (comportamento del 12/12/2026). Non cambia nulla se EMISSIVITA_COSTRUITO = nessuno (nessuna correzione).
La formula non cambia con la fonte e vale solo per la LST diurna Landsat; la fonte usata e l'anno sono nel manifest e nel report.

Problema: l'emissività di Sobrino et al. (2004) dipende solo dall'NDVI (suolo nudo 0,97, vegetazione 0,99, acqua 0,991) e non distingue il costruito (tetti, asfalto, calcestruzzo),
che in banda 10 di Landsat (10,6-11,19 um) ha un'emissivita media un poco piu bassa.

Metodo (per ogni pixel Landsat di 30 m della composita estiva):
    f_imp = quota costruita dentro il pixel: media dei sotto-pixel di 10 m (3 x 3, allineati alla griglia del raster LST; sui sotto-pixel con dato) di f = IMD / 100 (CLMS), oppure
            1 se il sotto-pixel e costruito e 0 altrimenti (ISPRA: consumo permanente; WorldCover: classe 50 «Built-up»)
    eps = f_imp x 0,964 + (1 - f_imp) x eps_Sobrino                     (eps_costruito 0,964; intervallo 0,956-0,972)
    1 / LST_nuova = 1 / LST + (lambda / rho) x ln(eps / eps_Sobrino)     (e la stessa equazione di Sobrino con la stessa temperatura di brillanza: correzione esatta, non una stima)
Dove la fonte non ha dato per almeno meta del pixel (MIN_FRAC_VALIDA) resta l'emissività di Sobrino (f_imp non definita).

Valore 0,964 (0,956-0,972): emissivita di classe «urbano» nella banda 10 di Landsat 8-9 (10,6-11,19 um), da due fonti satellitari indipendenti: ASTER classe urbano 0,960 +- 0,008 (10,25-10,95 um) e
0,969 +- 0,006 (10,95-11,65 um) (Ranjbar et al. 2025, https://doi.org/10.1029/2024JH000464), con controllo MODIS banda 31 (10,78-11,28 um) urbano 0,966-0,970 della classificazione di Snyder et al. (1998,
https://doi.org/10.1080/014311698214497). Sono valori di CLASSE (media su citta diverse), non di materiale ne della citta in esame: l'incertezza di 0,008 su eps vale circa 0,6 K (a 320 K) sulla LST per f_imp = 1.

Fonte WorldCover: ESA WorldCover 10 m 2021 v200 (Zanaga et al. 2022, https://doi.org/10.5281/zenodo.7254221, licenza CC BY 4.0), tasselli COG 3 x 3 gradi del bucket pubblico ESA su AWS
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

SCELTE = ("auto", "clms", "ispra", "worldcover", "nessuno")
ALIAS_SCELTE = {"sobrino": "nessuno"}          # nome usato fino al 12/12/2026 (emissivita di Sobrino, nessuna correzione del costruito)
CATENA = ("clms", "ispra", "worldcover")        # ordine di preferenza della scelta «auto»
EPS_COSTRUITO = 0.964
EPS_COSTRUITO_MIN, EPS_COSTRUITO_MAX = 0.956, 0.972
CLASSE_COSTRUITO = 50          # ESA WorldCover: 50 = Built-up
MIN_FRAC_VALIDA = 0.5          # frazione minima di sotto-pixel WorldCover con dato (e di pixel con f_imp dentro la zona) per usare WorldCover
LAMBDA_M = S.LAMBDA_M          # lunghezza d'onda efficace banda 10 Landsat (m)
RHO_MK = S.RHO_MK              # h c / k (m K)
VERSIONE_DATO = "ESA WorldCover 10 m 2021 v200"
ANNO_CLMS, ANNO_ISPRA = 2024, 2024
CODICI_ISPRA_COSTRUITO = (1, 2)                 # edh_soil.CODES: 1 = consumo permanente, 2 = consumo permanente della viabilita (strade pavimentate)
CODICI_ISPRA_NON_COSTRUITO = (0, 3, 4, 5, 6)    # non consumato, reversibile, idrici artificiali, rotonde e svincoli, serre non pavimentate (255 = colore sconosciuto: senza dato)
CODICI_ISPRA_CONSUMATI = (1, 2, 3)              # per riconoscere un raster senza informazione (fuori dall'Italia il servizio e trasparente)
LICENZA = "CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/)"
CITAZIONE = "Zanaga D. et al. (2022), ESA WorldCover 10 m 2021 v200, DOI 10.5281/zenodo.7254221"
BASE_URL = "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map"
PIXEL_MAX_RITAGLIO = 150_000_000   # pixel massimi del ritaglio WorldCover (150 MB uint8): oltre, ripiego su Sobrino dichiarato
FONTI_EPS = (
    "ASTER, classe urbano: 0,960 +- 0,008 (10,25-10,95 um) e 0,969 +- 0,006 (10,95-11,65 um), Ranjbar et al. 2025, https://doi.org/10.1029/2024JH000464",
    "MODIS banda 31 (10,78-11,28 um), classi urbano: 0,966-0,970, Snyder et al. 1998, https://doi.org/10.1080/014311698214497",
)
FONTI = {
    "clms": dict(nome="Copernicus HRL Imperviousness Density 2024 (10 m)", nome_breve="CLMS Imperviousness Density 2024", anno=2024, tipo="frazione continua 0-100 %",
                 licenza="Copernicus Land Monitoring Service: uso libero con citazione della fonte e indicazione delle modifiche (https://land.copernicus.eu/en/data-policy)",
                 citazione="Copernicus Land Monitoring Service, EEA (2026), Imperviousness Density 2024 (raster 10 m), Europe, 3-yearly, May 2026, DOI 10.2909/f0bcb6f0-d775-4218-bec1-13adea01ff8f",
                 url="https://land.copernicus.eu/en/products/high-resolution-layer-imperviousness/imperviousness-density-2024"),
    "ispra": dict(nome="consumo di suolo ISPRA/SNPA 2024 (10 m, solo Italia), consumo permanente", nome_breve="consumo di suolo ISPRA 2024", anno=2024, tipo="classe binaria (consumo permanente = costruito)",
                  licenza="CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/), attribuzione ISPRA, SNPA e Arpa Piemonte (distribuzione)",
                  citazione="ISPRA, SNPA (2025), Mappatura del suolo consumato in Italia - 2024, distribuzione Arpa Piemonte - Geoportale (CC BY 4.0)",
                  url="https://www.geoportale.piemonte.it/geonetwork/serv/api/records/arlpa_to:CS_Italia_2024"),
    "worldcover": dict(nome=VERSIONE_DATO + ", classe Built-up", nome_breve="ESA WorldCover 2021", anno=2021, tipo="classe binaria (Built-up)", licenza=LICENZA, citazione=CITAZIONE,
                       url="https://doi.org/10.5281/zenodo.7254221"),
}
SLSTR_NOTTE = "invariata"      # decisione dichiarata (vedi docstring del modulo)
SCELTE_CLASSI = ("tabella", "nessuna")   # EMISSIVITA_CLASSI (13/12/2026): emissività per classe sui pixel non costruiti; «nessuna» = Sobrino
MIN_FRAC_NON_COSTRUITO = 0.1   # frazione minima di sotto-pixel WorldCover di classi tabulate non costruite dentro il pixel per usare l'emissività per classe (altrimenti resta Sobrino): scelta di progetto
BANDA_CLASSI = "MODIS banda 31 (10,78-11,28 µm)"
AVVISO_IPOTESI_CLASSI = ("Le corrispondenze tra le classi MODIS (IGBP) e quelle di WorldCover per arbusti, prato e coltivo e suolo nudo sono ipotesi di progetto; "
                         "i valori sono quelli della banda 31 di MODIS (10,78-11,28 µm), non quelli della banda 10 di Landsat (10,6-11,19 µm); il costruito resta a 0,964.")


class ErroreFonte(Exception):
    """Fonte della quota costruita non disponibile o non utilizzabile: si passa alla successiva della catena (o resta Sobrino), dichiarato."""


class ErroreWorldCover(ErroreFonte):
    """WorldCover non disponibile (rete, tassello assente, area troppo grande)."""


def controlla_scelta(valore):
    """Valore normalizzato di EMISSIVITA_COSTRUITO: auto | clms | ispra | worldcover | nessuno. «sobrino» (nome fino al 12/12/2026) vale «nessuno»."""
    v = ALIAS_SCELTE.get(valore, valore)
    if v not in SCELTE:
        raise ValueError(f"EMISSIVITA_COSTRUITO: {valore!r} non valido (scegliere {', '.join(SCELTE)})")
    return v


# ---------------------------------------------------------------- formule
def emissivita_mista(f, eps_sobrino, eps_costruito=EPS_COSTRUITO, eps_base=None):
    """ε = f × eps_costruito + (1 - f) x eps_base (array); eps_base = eps_Sobrino, oppure (EMISSIVITA_CLASSI = tabella) l'emissività per classe dove è definita e eps_Sobrino altrove.
    Dove f non e definita (NaN) resta eps_Sobrino."""
    f = np.asarray(f, dtype=float)
    e0 = np.asarray(eps_sobrino, dtype=float)
    base = e0 if eps_base is None else np.where(np.isfinite(np.asarray(eps_base, dtype=float)), np.asarray(eps_base, dtype=float), e0)
    return np.where(np.isfinite(f), np.clip(f, 0.0, 1.0) * float(eps_costruito) + (1.0 - np.clip(f, 0.0, 1.0)) * base, e0)


def correggi_lst(lst_c, eps_sobrino, f, eps_costruito=EPS_COSTRUITO, eps_base=None):
    """LST in gradi Celsius con l'emissività mista al posto di quella di Sobrino, a pari temperatura di brillanza:
    1/T_nuova = 1/T + (lambda/rho) ln(eps_nuova/eps_Sobrino). Dove f, eps_Sobrino o LST mancano il valore non cambia. `eps_base`: emissività per classe della parte non costruita (None = Sobrino)."""
    t = np.asarray(lst_c, dtype=float) + 273.15
    e0 = np.asarray(eps_sobrino, dtype=float)
    e1 = emissivita_mista(f, e0, eps_costruito, eps_base)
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


def _ricampiona_10m(codici, tr_src, crs_src, da_modello, crs_dst):
    """Ricampiona (vicino piu prossimo) un raster uint8 (0 = senza dato) su una griglia di 10 m in `crs_dst` con gli STESSI bordi dei pixel di `da_modello`: k x k sotto-pixel per pixel (k = passo / 10 m).
    Ritorna (matrice (h*k, w*k) uint8, k)."""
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
    reproject(source=np.asarray(codici, dtype="uint8"), destination=dst, src_transform=tr_src, src_crs=crs_src, dst_transform=dst_tr, dst_crs=crs_dst,
              src_nodata=0, dst_nodata=0, resampling=Resampling.nearest)
    return dst, k


def _come_raster(f, da_modello, nome="f_imp"):
    import xarray as xr
    return xr.DataArray(f, dims=("y", "x"), coords={"y": da_modello["y"].values, "x": da_modello["x"].values}, name=nome)


def frazione_costruita(classi, tr_src, crs_src, da_modello, crs_dst, min_frac_valida=MIN_FRAC_VALIDA, classe=CLASSE_COSTRUITO):
    """Quota di sotto-pixel di classe `classe` dentro ogni pixel di `da_modello` (DataArray 2D y, x nel CRS `crs_dst`; passo multiplo di 10 m). Vale per le fonti a classi (WorldCover classe 50; ISPRA con 50 = consumo permanente).
    Allineamento: le classi (griglia in gradi o in altro CRS) sono ricampionate con il vicino piu prossimo su una griglia di 10 m in `crs_dst` che ha gli STESSI bordi dei pixel del raster (k x k sotto-pixel per pixel,
    k = passo / 10 m), poi si media a blocchi k x k: ogni sotto-pixel appartiene a un solo pixel. Il denominatore sono i sotto-pixel con dato (classe diversa da 0).
    Pixel con meno di min_frac_valida dei sotto-pixel con dato: NaN. Ritorna DataArray (y, x) con valori 0-1."""
    dst, k = _ricampiona_10m(classi, tr_src, crs_src, da_modello, crs_dst)
    h, w = len(da_modello["y"]), len(da_modello["x"])
    costruito = (dst == int(classe)).reshape(h, k, w, k).sum(axis=(1, 3)).astype(float)
    valido = (dst > 0).reshape(h, k, w, k).sum(axis=(1, 3)).astype(float)
    with np.errstate(all="ignore"):
        f = np.where(valido >= max(min_frac_valida, 1e-9) * k * k, costruito / valido, np.nan)
    return _come_raster(f, da_modello)


def frazione_continua(codificato, tr_src, crs_src, da_modello, crs_dst, min_frac_valida=MIN_FRAC_VALIDA):
    """Come frazione_costruita per un raster di densita 0-100 % (HRL Imperviousness Density), CODIFICATO come uint8: 0 = senza dato, 1-101 = densita + 1 (vedi `codifica_imd`).
    f del pixel = media di (densita / 100) sui sotto-pixel di 10 m con dato; NaN se meno di min_frac_valida dei sotto-pixel ha dato. Ritorna DataArray (y, x) con valori 0-1."""
    dst, k = _ricampiona_10m(codificato, tr_src, crs_src, da_modello, crs_dst)
    h, w = len(da_modello["y"]), len(da_modello["x"])
    valido_m = dst > 0
    dens = np.where(valido_m, dst.astype(float) - 1.0, 0.0).reshape(h, k, w, k).sum(axis=(1, 3))
    valido = valido_m.reshape(h, k, w, k).sum(axis=(1, 3)).astype(float)
    with np.errstate(all="ignore"):
        f = np.where(valido >= max(min_frac_valida, 1e-9) * k * k, dens / valido / 100.0, np.nan)
    return _come_raster(f, da_modello)


def eps_non_costruito(classi, tr_src, crs_src, da_modello, crs_dst, eps_per_codice, min_frac=MIN_FRAC_NON_COSTRUITO):
    """Emissività per classe della parte NON costruita di ogni pixel di `da_modello`: media, sui sotto-pixel di 10 m (stessa griglia di frazione_costruita), dei valori `eps_per_codice` (dict codice WorldCover -> ε;
    i codici assenti, tra cui 50 = costruito e le classi non tabulate, non contano). NaN dove i sotto-pixel con un valore sono meno di `min_frac` di quelli con dato (classe > 0): li resta Sobrino.
    Ritorna (DataArray ε (y, x), DataArray della frazione di sotto-pixel con valore (y, x))."""
    dst, k = _ricampiona_10m(classi, tr_src, crs_src, da_modello, crs_dst)
    h, w = len(da_modello["y"]), len(da_modello["x"])
    tab = np.full(256, np.nan)
    for c, e in eps_per_codice.items():
        tab[int(c)] = float(e)
    val = tab[dst]
    ok = np.isfinite(val)
    somma = np.where(ok, val, 0.0).reshape(h, k, w, k).sum(axis=(1, 3))
    n = ok.reshape(h, k, w, k).sum(axis=(1, 3)).astype(float)
    valido = (dst > 0).reshape(h, k, w, k).sum(axis=(1, 3)).astype(float)
    with np.errstate(all="ignore"):
        frac = np.where(valido > 0, n / valido, 0.0)
        eps = np.where((n > 0) & (frac >= max(min_frac, 1e-9)), somma / np.where(n > 0, n, 1.0), np.nan)
    return _come_raster(eps, da_modello, "eps_classi"), _come_raster(frac, da_modello, "frac_classi")


def codifica_imd(valori):
    """Densita di impermeabilizzazione (0-100, intera o decimale) -> uint8: densita + 1 per i valori 0-100; 0 (senza dato) per 101-255 (254 = non classificabile, 255 = fuori area), NaN e valori negativi."""
    v = np.asarray(valori, dtype=float)
    ok = np.isfinite(v) & (v >= 0) & (v <= 100)
    return np.where(ok, np.rint(np.where(ok, v, 0.0)) + 1, 0).astype("uint8")


# ---------------------------------------------------------------- fonti della quota costruita: ognuna ritorna f (DataArray 0-1 sulla griglia LST) o solleva ErroreFonte
def _bounds4326(lst, crs):
    from rasterio.warp import transform_bounds
    x, y, res = _griglia(lst)
    b = transform_bounds(crs, "EPSG:4326", float(x.min()) - res, float(y.min()) - res, float(x.max()) + res, float(y.max()) + res)
    pad = 0.0005
    return (b[0] - pad, b[1] - pad, b[2] + pad, b[3] + pad)


def leggi_imd(path, bounds4326):
    """Ritaglio del raster HRL Imperviousness Density `path` (GeoTIFF; EPSG:4326 se scaricato con edh_clms, altro CRS se indicato dall'utente) sul riquadro WGS84, codificato con `codifica_imd`.
    Ritorna (uint8, trasformazione, crs). Solleva ErroreFonte se il file manca, non ha CRS o non copre l'area."""
    import rasterio
    from rasterio.warp import transform_bounds
    from rasterio.windows import Window, from_bounds
    if not path or not Path(path).exists():
        raise ErroreFonte("raster HRL Imperviousness Density assente nella cache")
    try:
        with rasterio.open(path) as src:
            if src.crs is None:
                raise ErroreFonte("raster HRL Imperviousness Density senza sistema di riferimento")
            b = transform_bounds("EPSG:4326", src.crs, *[float(v) for v in bounds4326])
            win = from_bounds(*b, transform=src.transform)
            c0, r0 = max(int(np.floor(win.col_off)) - 1, 0), max(int(np.floor(win.row_off)) - 1, 0)
            c1, r1 = min(int(np.ceil(win.col_off + win.width)) + 1, src.width), min(int(np.ceil(win.row_off + win.height)) + 1, src.height)
            if c1 <= c0 or r1 <= r0:
                raise ErroreFonte("il raster HRL Imperviousness Density non copre l'area delle zone")
            if (c1 - c0) * (r1 - r0) > PIXEL_MAX_RITAGLIO:
                raise ErroreFonte(f"area troppo grande per HRL Imperviousness Density ({c1 - c0} x {r1 - r0} pixel)")
            w = Window(c0, r0, c1 - c0, r1 - r0)
            arr = src.read(1, window=w)
            return codifica_imd(arr), src.window_transform(w), src.crs
    except ErroreFonte:
        raise
    except Exception as ex:
        raise ErroreFonte(f"raster HRL Imperviousness Density non leggibile ({type(ex).__name__})") from None


def f_clms(lst, crs, clms, min_frac_valida=MIN_FRAC_VALIDA):
    """Frazione costruita da HRL Imperviousness Density: `clms` e l'esito di edh_clms (ottieni_impermeabilizzazione o esito_file). Ritorna (f, dettaglio)."""
    if not clms:
        raise ErroreFonte("download CLMS non eseguito (CLMS_USA = False o sezione 5 non eseguita)")
    if clms.get("stato") not in ("copernicus", "file") or not clms.get("path"):
        det = " ".join(str(clms.get("dettaglio") or "servizio CLMS non disponibile").split())[:200]
        raise ErroreFonte(f"CLMS non disponibile ({det})")
    cod, tr, crs_s = leggi_imd(clms["path"], _bounds4326(lst, crs))
    f = frazione_continua(cod, tr, crs_s, lst, crs, min_frac_valida=min_frac_valida)
    dett = dict(anno=ANNO_CLMS if clms.get("stato") == "copernicus" else None, risoluzione=clms.get("risoluzione"), da_cache=clms.get("da_cache"), file_utente=clms.get("stato") == "file")
    return f, dett


def f_ispra(lst, crs, suolo, in_italia=None, min_frac_valida=MIN_FRAC_VALIDA):
    """Frazione costruita dal consumo di suolo ISPRA/SNPA 2024 (raster di classi di edh_soil.fetch_soil_codes, gia in memoria o in cache): costruito = consumo permanente (codici 1 e 2).
    Solo Italia: `in_italia` False = esclusa; con None si riconosce da un raster senza nessun pixel consumato (fuori dall'Italia il servizio e trasparente, come il suolo non consumato). Ritorna (f, dettaglio)."""
    if in_italia is False:
        raise ErroreFonte("area fuori dall'Italia: il consumo di suolo ISPRA copre solo l'Italia")
    if not suolo or suolo.get("codes") is None:
        raise ErroreFonte("consumo di suolo ISPRA non disponibile (nessun raster nella sezione 5)")
    from rasterio.transform import Affine
    codes = np.asarray(suolo["codes"])
    if not np.isin(codes, CODICI_ISPRA_CONSUMATI).any():
        raise ErroreFonte("nessun pixel di suolo consumato nell'area: fuori dall'Italia o dato assente (il servizio non distingue)")
    cls = np.zeros(codes.shape, dtype="uint8")
    cls[np.isin(codes, CODICI_ISPRA_NON_COSTRUITO)] = 30
    cls[np.isin(codes, CODICI_ISPRA_COSTRUITO)] = CLASSE_COSTRUITO
    res = float(suolo["res"])
    tr = Affine(res, 0.0, float(suolo["x0"]), 0.0, -res, float(suolo["y_top"]))
    f = frazione_costruita(cls, tr, f"EPSG:{int(suolo['crs'])}" if not isinstance(suolo["crs"], str) else suolo["crs"], lst, crs, min_frac_valida=min_frac_valida)
    return f, dict(anno=ANNO_ISPRA, risoluzione=f"{res:g} m", da_cache=True)


def f_worldcover(lst, crs, cache_dir=None, riscarica=False, base_url=BASE_URL, min_frac_valida=MIN_FRAC_VALIDA, scarica=None):
    """Frazione costruita da ESA WorldCover 2021 (classe 50). `scarica`: funzione (bounds4326, cache_dir, riscarica, base_url) -> (classi, tr, crs), solo per i test. Ritorna (f, dettaglio)."""
    classi, tr, crs_wc = (scarica or scarica_classi)(_bounds4326(lst, crs), cache_dir, riscarica, base_url)
    f = frazione_costruita(classi, tr, crs_wc, lst, crs, min_frac_valida=min_frac_valida)
    return f, dict(anno=2021, risoluzione="10 m", da_cache=None)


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


def tabella_effetto(zones, lst_sob, lst_nuova, eps_sob, eps_nuova, f, crs, lst_basso=None, lst_alto=None, min_frac_valida=MIN_FRAC_VALIDA, extra=None, eps_classi=None):
    """Una riga per zona (zone_id, f_imp, eps_sobrino, eps_nuova, lst_sobrino_c, lst_nuova_c, delta_k, delta_k_eps_bassa, delta_k_eps_alta, n_pixel, n_validi, n_con_f, frac_f, usata, metodo).
    Medie sui pixel con LST valida: f_imp, eps e LST sono medie degli STESSI pixel, cosi che delta_k = media(LST_nuova - LST_sobrino). Zona usata se almeno min_frac_valida dei pixel con LST valida ha anche f_imp.
    `extra`: dict colonna -> raster LST alternativo (delta rispetto a Sobrino sugli stessi pixel); `eps_classi`: raster dell'emissività per classe della parte non costruita (media sui pixel dove è definita; frac_eps_classi = quota di pixel con f che l'hanno)."""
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
            for chiave, arr in (("delta_k_eps_bassa", lst_basso), ("delta_k_eps_alta", lst_alto)) + tuple((extra or {}).items()):
                r[chiave] = float((np.asarray(arr, float)[iy, ix][con_f] - l0[con_f]).mean()) if arr is not None else np.nan
            ec = np.asarray(eps_classi.values if hasattr(eps_classi, "values") else eps_classi, float)[iy, ix] if eps_classi is not None else None
            r["eps_classi"] = float(np.nanmean(ec[con_f])) if ec is not None and np.isfinite(ec[con_f]).any() else np.nan
            r["frac_eps_classi"] = float(np.isfinite(ec[con_f]).mean()) if ec is not None else 0.0
        else:
            r.update(f_imp=np.nan, eps_sobrino=np.nan, eps_nuova=np.nan, lst_sobrino_c=np.nan, lst_nuova_c=np.nan, delta_k=np.nan, delta_k_eps_bassa=np.nan, delta_k_eps_alta=np.nan, eps_classi=np.nan, frac_eps_classi=0.0)
            for chiave in (extra or {}):
                r[chiave] = np.nan
        righe.append(r)
    return pd.DataFrame(righe)


# ---------------------------------------------------------------- oggetto EMISSIVITA (sezione 5e)
def _valuta_fonte(fonte, f, lst, eps, crs, zones, min_frac_valida, eps_classi=None):
    """Applica la formula con la quota costruita `f` della fonte e riassume per zona. Ritorna dict (fonte, f, lst_n, tab, offset, n_usate, f_media, copre).
    `eps_classi`: None (parte non costruita con Sobrino) o dict(centro, basso, alto) di DataArray con l'emissività per classe della parte non costruita (NaN dove resta Sobrino)."""
    import xarray as xr
    lv, ev, fv = np.asarray(lst.values, float), np.asarray(eps.values, float), np.asarray(f.values, float)
    base = None if eps_classi is None else np.asarray(eps_classi["centro"].values, float)
    nuova = correggi_lst(lv, ev, fv, EPS_COSTRUITO, base)
    basso = correggi_lst(lv, ev, fv, EPS_COSTRUITO_MIN, base)
    alto = correggi_lst(lv, ev, fv, EPS_COSTRUITO_MAX, base)
    lst_n = lst.copy(data=np.where(np.isfinite(lv), nuova, np.nan))
    eps_n = xr.DataArray(emissivita_mista(fv, ev, EPS_COSTRUITO, base), dims=lst.dims, coords=lst.coords)
    extra = None
    if eps_classi is not None:
        m = np.isfinite(lv)
        extra = {"delta_k_solo_costruito_lst": np.where(m, correggi_lst(lv, ev, fv), np.nan),
                 "delta_k_classi_eps_bassa": np.where(m, correggi_lst(lv, ev, fv, EPS_COSTRUITO, np.asarray(eps_classi["basso"].values, float)), np.nan),
                 "delta_k_classi_eps_alta": np.where(m, correggi_lst(lv, ev, fv, EPS_COSTRUITO, np.asarray(eps_classi["alto"].values, float)), np.nan)}
    tab = tabella_effetto(zones, lst, lst_n.values, eps, eps_n, f, crs, lst_basso=np.where(np.isfinite(lv), basso, np.nan), lst_alto=np.where(np.isfinite(lv), alto, np.nan), min_frac_valida=min_frac_valida,
                          extra=extra, eps_classi=None if eps_classi is None else eps_classi["centro"])
    if eps_classi is None:
        tab["delta_k_solo_costruito"] = tab["delta_k"]
        tab["delta_k_classi"] = 0.0
        tab["delta_k_classi_eps_bassa"] = np.nan
        tab["delta_k_classi_eps_alta"] = np.nan
    else:
        tab["delta_k_solo_costruito"] = tab.pop("delta_k_solo_costruito_lst")
        tab["delta_k_classi"] = tab["delta_k"] - tab["delta_k_solo_costruito"]
    usate = tab[tab["usata"]]
    ok = np.isfinite(lv) & np.isfinite(fv)
    return dict(fonte=fonte, f=f, lst_n=lst_n, tab=tab, n_usate=int(len(usate)), n_tab=int(len(tab)), f_media=float(np.nanmean(fv[ok])) if ok.any() else None,
                offset={str(r.zone_id): float(r.delta_k) for r in usate.itertuples()}, copre=bool(len(tab) and len(usate) == len(tab)), ha_dato=bool(np.isfinite(fv).any()))


def controlla_classi(valore):
    """Valore normalizzato di EMISSIVITA_CLASSI: tabella | nessuna."""
    if valore not in SCELTE_CLASSI:
        raise ValueError(f"EMISSIVITA_CLASSI: {valore!r} non valido (scegliere {', '.join(SCELTE_CLASSI)})")
    return valore


def _con_classi(scelto, lst, crs, eps, zones, tabella_file, cache_dir, riscarica, base_url, min_frac_valida, scarica):
    """Rifà la valutazione della fonte scelta con l'emissività per classe sulla parte non costruita. Ritorna (candidato, dict classi); se WorldCover non è disponibile il candidato non cambia (Sobrino, dichiarato).
    Il file della tabella non valido solleva edh_superfici.ErroreTabella (errore di configurazione)."""
    import edh_superfici as SU
    tabella, info = SU.carica_tabella(tabella_file)
    cl = dict(richiesto="tabella", stato="non_disponibile", motivo="", frac_pixel=None, tabella=("file dell'utente" if tabella_file else "predefinita"), da_cache=None, avvisi_tabella=list(info.get("avvisi", [])))
    try:
        b = _bounds4326(lst, crs)
        letto = SU.cerca_in_cache(cache_dir, b)
        cl["da_cache"] = letto is not None
        if letto is None:
            classi, tr, crs_wc = (scarica or scarica_classi)(b, cache_dir, riscarica, base_url)
        else:
            classi, tr, crs_wc = letto[0], letto[1], letto[2]
        mappe = {q: SU.eps_per_codice(tabella, q) for q in ("centro", "basso", "alto")}
        ris = {q: eps_non_costruito(classi, tr, crs_wc, lst, crs, mappe[q]) for q in mappe}
    except ErroreFonte as ex:
        cl["motivo"] = f"WorldCover non disponibile ({str(ex)[:120]}): la parte non costruita resta con l'emissività di Sobrino"
        return scelto, cl
    except Exception as ex:
        cl["motivo"] = f"emissività per classe non calcolabile ({type(ex).__name__}: {str(ex)[:120]}): la parte non costruita resta con l'emissività di Sobrino"
        return scelto, cl
    cand = _valuta_fonte(scelto["fonte"], scelto["f"], lst, eps, crs, zones, min_frac_valida, eps_classi={q: ris[q][0] for q in ris})
    cand["dett"] = scelto["dett"]
    fv = np.asarray(scelto["f"].values, float)
    ec = np.asarray(ris["centro"][0].values, float)
    con_f = np.isfinite(fv) & np.isfinite(np.asarray(lst.values, float)) & (fv < 1.0)
    frac = float(np.isfinite(ec[con_f]).mean()) if con_f.any() else 0.0
    cl["frac_pixel"] = frac
    if frac <= 0:
        cl["motivo"] = "nessun pixel con una parte non costruita di classi tabulate: resta l'emissività di Sobrino"
        return scelto, cl
    cl["stato"] = "ok" if frac >= 0.95 else "parziale"
    if cl["stato"] == "parziale":
        cl["motivo"] = f"emissività per classe sul {100 * frac:.0f} % dei pixel con una parte non costruita; sugli altri resta quella di Sobrino"
    return cand, cl


def prepara(ris_raster, zones, scelta="auto", cache_dir=None, riscarica=False, base_url=BASE_URL, min_frac_valida=MIN_FRAC_VALIDA, motivo_assente=None, scarica=None, clms=None, suolo=None, in_italia=None, eps_classi="tabella", tabella_file=None):
    """Oggetto EMISSIVITA del notebook (sezione 5e) dal risultato di edh_sentinel_raster.prepara(con_emissivita=True) (ris_raster['emissivita'] = {'lst': (DataArray C, crs), 'eps': (DataArray, crs)}).
    Fonti della quota costruita (vedi la catena nel docstring del modulo): `scelta` = auto (catena clms, ispra, worldcover) | clms | ispra | worldcover | nessuno («sobrino» = alias di nessuno). Con una scelta forzata si prova SOLO quella fonte
    (se non disponibile resta l'emissivita di Sobrino, dichiarato). In «auto» vince la prima fonte che copre tutte le zone; se nessuna le copre tutte vince quella con piu zone coperte (stato parziale; a parita la prima della catena).
    Ingressi delle fonti: `clms` = esito di edh_clms.ottieni_impermeabilizzazione / esito_file (IMPERV_ESITO); `suolo` = SOIL["soil"] di edh_soil (dict codes, x0, y_top, res, crs); `in_italia` = False esclude ISPRA.
    Ritorna dict: scelta, scelta_usata (clms | ispra | worldcover | sobrino), fonte_usata (None se sobrino), anno_fonte, nome_fonte, stato (ok | parziale | sobrino | non_richiesto), motivo, avvisi, tentativi (lista di dict fonte/esito/motivo),
    anno (della composita Landsat), tab (DataFrame per zona), offset (zone_id -> K da sommare alla LST diurna di zona; solo zone usate), lst (DataArray LST con emissivita mista, crs), f (DataArray f_imp 0-1, crs), eps_costruito, intervallo,
    fonti (fonti di eps_costruito), dato, licenza, citazione (della fonte usata). Mai eccezioni: il ripiego e dichiarato.
    `scarica`: funzione (bounds4326, cache_dir, riscarica, base_url) -> (classi, tr, crs) per WorldCover, solo per i test.
    `eps_classi` (EMISSIVITA_CLASSI): «tabella» (predefinito) = la parte non costruita del pixel usa l'emissività per classe di edh_superfici (ritaglio WorldCover in cache o letto una volta; `tabella_file` = file dell'utente, errore
    edh_superfici.ErroreTabella se non valido), «nessuna» = Sobrino. Chiavi aggiuntive: classi = dict(richiesto, stato (ok | parziale | non_disponibile | non_richiesta), motivo, banda, ipotesi, frac_pixel, tabella)."""
    out = dict(scelta=scelta, scelta_usata="sobrino", fonte_usata=None, anno_fonte=None, nome_fonte=None, stato="sobrino", motivo="", avvisi=[], tentativi=[], anno=(ris_raster or {}).get("anno"), tab=None, offset={}, lst=None, f=None,
               eps_costruito=EPS_COSTRUITO, intervallo=(EPS_COSTRUITO_MIN, EPS_COSTRUITO_MAX), fonti=list(FONTI_EPS), dato=None, licenza=None, citazione=None, n_zone=int(len(zones)) if zones is not None else 0,
               n_zone_usate=0, slstr=SLSTR_NOTTE, f_media=None,
               classi=dict(richiesto="nessuna", stato="non_richiesta", motivo="", banda=BANDA_CLASSI, ipotesi=AVVISO_IPOTESI_CLASSI, frac_pixel=None, tabella=None, da_cache=None))
    try:
        scelta = controlla_scelta(scelta)
    except ValueError as ex:
        out["motivo"] = str(ex)
        return out
    out["scelta"] = scelta
    try:
        eps_classi = controlla_classi(eps_classi)
    except ValueError as ex:
        out["motivo"] = str(ex)
        return out
    out["classi"]["richiesto"] = eps_classi
    if scelta == "nessuno":
        out.update(stato="non_richiesto", motivo="EMISSIVITA_COSTRUITO = nessuno: emissività di Sobrino et al. (2004) da NDVI (comportamento precedente)")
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
    catena = CATENA if scelta == "auto" else (scelta,)
    scelto, migliore, tent = None, None, []
    for fonte in catena:
        try:
            if fonte == "clms":
                f, dett = f_clms(lst, crs, clms, min_frac_valida)
            elif fonte == "ispra":
                f, dett = f_ispra(lst, crs, suolo, in_italia, min_frac_valida)
            else:
                f, dett = f_worldcover(lst, crs, cache_dir, riscarica, base_url, min_frac_valida, scarica)
            cand = _valuta_fonte(fonte, f, lst, eps, crs, zones, min_frac_valida)
            cand["dett"] = dett
        except ErroreFonte as ex:
            tent.append(dict(fonte=fonte, esito="non_disponibile", motivo=str(ex)))
            continue
        except Exception as ex:
            tent.append(dict(fonte=fonte, esito="non_elaborabile", motivo=f"{type(ex).__name__}: {str(ex)[:120]}"))
            continue
        if cand["copre"]:
            tent.append(dict(fonte=fonte, esito="usata", motivo=f"copre tutte le {cand['n_tab']} zone"))
            scelto = cand
            break
        n_zone, n_u = cand["n_tab"], cand["n_usate"]
        tent.append(dict(fonte=fonte, esito="parziale" if n_u else "senza_copertura",
                         motivo=(f"copre {n_u} zone su {n_zone}" if cand["ha_dato"] else "nessun dato sull'area") if n_u else ("nessuna zona ha abbastanza pixel con f_imp" if cand["ha_dato"] else "nessun dato sull'area")))
        if n_u and (migliore is None or n_u > migliore["n_usate"]):
            migliore = cand
    if scelto is None and migliore is not None:
        scelto = migliore
        for t in tent:
            if t["fonte"] == scelto["fonte"]:
                t["esito"] = "usata_parziale"
    out["tentativi"] = tent
    nomi = {k: FONTI[k]["nome_breve"] for k in FONTI}
    if scelto is None:
        det = "; ".join(f"{nomi[t['fonte']]}: {t['motivo']}" for t in tent)
        if len(tent) == 1:
            out["motivo"] = f"{nomi[tent[0]['fonte']]} non disponibile ({tent[0]['motivo']}): resta l'emissività di Sobrino"
        else:
            out["motivo"] = f"nessuna fonte della quota costruita utilizzabile ({det}): resta l'emissività di Sobrino"
        out["avvisi"] = [out["motivo"]]
        return out
    fonte = scelto["fonte"]
    fi = FONTI[fonte]
    if eps_classi == "tabella":
        scelto, cl = _con_classi(scelto, lst, crs, eps, zones, tabella_file=tabella_file, cache_dir=cache_dir, riscarica=riscarica, base_url=base_url, min_frac_valida=min_frac_valida, scarica=scarica)
        out["classi"].update(cl)
    else:
        out["classi"].update(stato="non_richiesta", motivo="EMISSIVITA_CLASSI = nessuna: la parte non costruita usa l'emissività di Sobrino")
    anno_f = scelto["dett"].get("anno", fi["anno"])
    out.update(tab=scelto["tab"], lst=(scelto["lst_n"], crs), f=(scelto["f"], crs), f_media=scelto["f_media"], offset=scelto["offset"], n_zone_usate=scelto["n_usate"], scelta_usata=fonte, fonte_usata=fonte,
               anno_fonte=anno_f, nome_fonte=fi["nome"], dato=fi["nome"], licenza=fi["licenza"], citazione=fi["citazione"],
               stato="ok" if scelto["copre"] else "parziale")
    if scelto["dett"].get("file_utente"):
        out["nome_fonte"] = "file HRL Imperviousness Density indicato dall'utente (anno non indicato)"
        out["dato"] = out["nome_fonte"]
    avvisi = []
    if scelta == "auto":
        # fonti della catena preferite a quella usata e non utilizzate: ripiego silenzioso, dichiarato nel manifest
        pref = [t for t in tent if catena.index(t["fonte"]) < catena.index(fonte)]
        if pref:
            avvisi.append("Quota costruita da " + nomi[fonte] + " (EMISSIVITA_COSTRUITO = auto): " + "; ".join(f"{nomi[t['fonte']]} non usata ({t['motivo']})" for t in pref))
    if not scelto["copre"]:
        mot = f"{scelto['n_tab'] - scelto['n_usate']} zone con meno del {100 * min_frac_valida:.0f} % di pixel LST con f_imp: per quelle resta l'emissività di Sobrino"
        out["motivo"] = mot
        avvisi.append(mot)
    if out["classi"]["stato"] in ("non_disponibile", "parziale") and out["classi"].get("motivo"):
        avvisi.append("Emissività per classe: " + out["classi"]["motivo"])
    out["avvisi"] = avvisi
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
    if not em or em.get("lst") is None or em.get("scelta_usata") not in CATENA:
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


def etichetta_fonte(em):
    """«CLMS Imperviousness Density 2024» e simili: fonte usata con l'anno (breve, per titoli e didascalie); None se non c'e correzione."""
    if not em or em.get("scelta_usata") not in FONTI:
        return None
    fi = FONTI[em["scelta_usata"]]
    if em["scelta_usata"] == "clms" and em.get("anno_fonte") is None:
        return "HRL Imperviousness Density (file dell'utente, anno non indicato)"
    return f"{fi['nome_breve']}" if str(em.get("anno_fonte") or fi["anno"]) in fi["nome_breve"] else f"{fi['nome_breve']} ({em.get('anno_fonte') or fi['anno']})"


def testo_emissivita(em):
    """Righe di testo per il notebook e il report: scelta, fonte e anno, valori, effetto sulla LST."""
    if not em:
        return []
    if em.get("stato") == "non_richiesto":
        return ["Emissività: EMISSIVITA_COSTRUITO = nessuno (emissività di Sobrino da NDVI, senza distinguere il costruito); nessuna fonte della quota costruita richiesta."]
    if em.get("scelta_usata") not in CATENA:
        return [f"Emissività: resta quella di Sobrino da NDVI. Motivo: {em.get('motivo') or 'non indicato'}."]
    t = em.get("tab")
    fi = FONTI[em["scelta_usata"]]
    anno = em.get("anno_fonte")
    righe = [f"Emissività del costruito: quota costruita da {em.get('nome_fonte') or fi['nome']}, anno {anno if anno is not None else 'n.d.'} (EMISSIVITA_COSTRUITO = {em.get('scelta')}), per pixel Landsat di 30 m; "
             f"ε = f × {_f(em['eps_costruito'], 3)} + (1 − f) × ε di Sobrino (intervallo {_f(em['intervallo'][0], 3)}-{_f(em['intervallo'][1], 3)}). Zone con correzione: {em['n_zone_usate']} su {em['n_zone']}."]
    if em.get("motivo"):
        righe.append(em["motivo"] + ".")
    for a in em.get("avvisi") or []:
        if a != em.get("motivo"):
            righe.append(a + ".")
    if t is not None and len(t) and t["delta_k"].notna().any():
        u = t[t["usata"]]
        righe.append(f"Quota costruita media {_f(100 * u['f_imp'].mean(), 0)} % (da {_f(100 * u['f_imp'].min(), 0)} a {_f(100 * u['f_imp'].max(), 0)} % tra le zone); LST diurna di zona {_f(u['delta_k'].mean())} K in media "
                     f"(da {_f(u['delta_k'].min())} a {_f(u['delta_k'].max())} K) con {_f(EPS_COSTRUITO, 3)}, da {_f(u['delta_k_eps_alta'].mean())} a {_f(u['delta_k_eps_bassa'].mean())} K agli estremi dell'intervallo.")
    righe += testo_classi(em)
    righe.append("LST notturna Sentinel-3 SLSTR (1 km): invariata (prodotto ufficiale con emissività propria, pixel misto).")
    return righe


def classi_attive(em):
    """True se la parte non costruita della LST usa l'emissività per classe (EMISSIVITA_CLASSI = tabella e WorldCover letto)."""
    return bool(em) and (em.get("classi") or {}).get("stato") in ("ok", "parziale") and em.get("scelta_usata") in CATENA


def testo_classi(em):
    """Righe di testo sull'emissività per classe (EMISSIVITA_CLASSI): stato, ipotesi dichiarate, banda, effetto sulla LST di zona."""
    cl = (em or {}).get("classi") or {}
    if not cl or cl.get("stato") == "non_richiesta":
        return ["Emissività per classe (EMISSIVITA_CLASSI = nessuna): la parte non costruita usa l'emissività di Sobrino da NDVI."] if cl.get("richiesto") == "nessuna" else []
    if not classi_attive(em):
        return [f"Emissività per classe (EMISSIVITA_CLASSI = tabella) non applicata: {cl.get('motivo') or 'non indicato'}."]
    t = em.get("tab")
    righe = [f"Emissività per classe (EMISSIVITA_CLASSI = tabella, tabella {cl.get('tabella')}): la parte non costruita del pixel usa la media, sui sotto-pixel WorldCover di 10 m, delle emissività della tabella per classe "
             f"(alberi, arbusti, prato e coltivo, suolo nudo, acqua) al posto di quella di Sobrino; il costruito resta a {_f(em['eps_costruito'], 3)}. {cl.get('ipotesi') or AVVISO_IPOTESI_CLASSI}"]
    if cl.get("motivo"):
        righe.append(cl["motivo"].rstrip(".") + ".")
    if t is not None and len(t) and "delta_k_classi" in t.columns:
        u = t[t["usata"] & t["delta_k"].notna()]
        if len(u):
            righe.append(f"Effetto sulla LST diurna di zona: {_f(u['delta_k_classi'].mean())} K in media per le classi (da {_f(u['delta_k_classi'].min())} a {_f(u['delta_k_classi'].max())} K), "
                         f"{_f(u['delta_k_solo_costruito'].mean())} K per il costruito, {_f(u['delta_k'].mean())} K in totale rispetto a Sobrino; "
                         f"agli estremi della tabella (ε basso e alto delle classi) il totale va da {_f(u['delta_k_classi_eps_alta'].mean())} a {_f(u['delta_k_classi_eps_bassa'].mean())} K.")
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
    out = {k: em.get(k) for k in ("scelta", "scelta_usata", "fonte_usata", "anno_fonte", "nome_fonte", "stato", "motivo", "avvisi", "tentativi", "anno", "n_zone", "n_zone_usate", "eps_costruito", "dato", "licenza", "citazione", "slstr", "f_media")}
    out["classi"] = dict(em.get("classi") or {}) or None
    if out["classi"] is not None:
        out["classi"]["attiva"] = bool(classi_attive(em))
        out["classi"]["banda"] = BANDA_CLASSI
    out["catena"] = list(CATENA) if em.get("scelta") == "auto" else ([em["scelta"]] if em.get("scelta") in CATENA else [])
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
    """Testo di avviso se la fonte richiesta non e stata usata del tutto (resta Sobrino), o solo in parte (zone senza dato), o se in «auto» si e ripiegato su una fonte successiva alla prima; None altrimenti."""
    if not em or em.get("scelta") in (None, "nessuno"):
        return None
    if em.get("stato") == "sobrino":
        return f"EMISSIVITA_COSTRUITO = {em.get('scelta')} non applicata, resta l'emissività di Sobrino: {em.get('motivo')}"
    if em.get("avvisi"):
        return "; ".join(a.rstrip(".") for a in em["avvisi"])
    return None


def strati_zone(em, zones):
    """Strato per zona «Quota costruita» (con la fonte usata) per la mappa 7b (chiave f_imp_pct, %): una lista con un elemento, vuota senza dati."""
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
    return [{"key": "f_imp_pct", "label": f"Quota costruita ({etichetta_fonte(em) or 'emissività'})", "unit": "%", "values": [float(x) if np.isfinite(x) else None for x in v], "lo": 0.0, "hi": 100.0, "pal": pal, "nd": 0}]
