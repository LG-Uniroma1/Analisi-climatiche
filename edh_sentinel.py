# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Osservazioni satellitari da Copernicus Data Space (Sentinel Hub): NDVI estivo Sentinel-2 e temperatura superficiale (LST) Landsat 8-9 e Sentinel-3.

Usa la Statistical API (una richiesta per zona e anno, media zonale giornaliera) per contenere le Processing Unit (PU): la Batch API non e disponibile
agli utenti generali. Fonti, metodi, quote e limiti: docs/SENTINEL.md. Le credenziali (CDSE_CLIENT_ID, CDSE_CLIENT_SECRET) non vengono mai stampate ne salvate.

Definizione dell'indicatore di zona (dichiarata, non e una mediana per pixel): per ogni anno e per ogni giorno con dati si prende la media zonale dei pixel
validi; i giorni con meno della frazione minima di pixel validi sono scartati; il valore dell'anno e la mediana delle medie giornaliere; il valore finale
e la mediana tra gli anni configurati. La serie giornaliera e in cache (indice_cache), quindi cambiare le soglie non richiede nuove richieste.

Senza credenziali, senza rete o con quota esaurita nessuna eccezione: le colonne restano NaN (mai zero) e l'avviso e nel meta del risultato.
"""
import json
import math
import os
import re
import threading
import time
from collections import deque
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

import edh_cache_servizi as CS
from edh_performance import pulisci

STATISTICAL_URL = "https://sh.dataspace.copernicus.eu/statistics/v1"
PROCESS_URL = "https://sh.dataspace.copernicus.eu/api/v1/process"
TOKEN_URL = "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
TIPO_S2 = "sentinel-2-l2a"
TIPO_LANDSAT = "landsat-ot-l1"
TIPO_SLSTR = "sentinel-3-slstr-l2"

# Quote degli utenti generali CDSE (https://documentation.dataspace.copernicus.eu/Quotas.html)
QUOTA_PU_MESE = 10000
QUOTA_RICHIESTE_MESE = 10000
QUOTA_RICHIESTE_MINUTO = 300
MARGINE_QUOTA = 0.9                 # non si supera il 90 % della quota mensile
RICHIESTE_MINUTO_USATE = 250        # tetto di sicurezza sotto il limite di 300/min
PU_MAX_PREDEFINITO = 1000.0         # tetto di PU per esecuzione (10 % del mese)

FONTI = {
    "ndvi": "Copernicus Sentinel-2 L2A (ESA), via Copernicus Data Space Ecosystem / Sentinel Hub Statistical API",
    "lst_giorno": "Landsat 8-9 Collection 2 Level-1 (USGS/NASA), via Copernicus Data Space Ecosystem / Sentinel Hub Statistical API",
    "lst_notte": "Copernicus Sentinel-3 SLSTR L2 LST (ESA/EUMETSAT), via Copernicus Data Space Ecosystem / Sentinel Hub Statistical API",
}
INDICATORI_PREDEFINITI = ("ndvi", "lst_giorno", "lst_notte")
ANNO_MIN = {"ndvi": 2018, "lst_giorno": 2021, "lst_notte": 2016}   # disponibilita: S2 L2A Europa; Landsat su CDSE da gennaio 2021; SLSTR NTC da marzo 2016
MESI_ESTATE = (6, 7, 8)
MIN_VALIDI_FRAZIONE = 0.5          # frazione minima di pixel validi di una zona in un giorno
MIN_GIORNI = {"ndvi": 2, "lst_giorno": 1, "lst_notte": 1}   # giorni validi minimi per anno
SCL_VALIDE = (2, 4, 5, 7)          # topo non vegetato scuro, vegetazione, suolo nudo, bassa probabilita di nuvola; escluse 0,1,3,6(acqua),8,9,10,11
SCENE_ATTESE = {"ndvi": 40, "lst_giorno": 14, "lst_notte": 50}   # giorni con dati attesi in giugno-agosto (stima prudente per le PU)
BANDE_INPUT = {"ndvi": 3, "lst_giorno": 5, "lst_notte": 3}     # bande lette dall'evalscript, dataMask esclusa (SCL conta come banda); Landsat: B03, B04, B05, B10 e BQA (come nel raster 7b)
RISOLUZIONE_M = {"ndvi": 10.0, "lst_giorno": 30.0, "lst_notte": 100.0}   # risoluzione richiesta (m); SLSTR e nativa 1 km (upsampling NEAREST)
PASSI_NDVI_M = (10.0, 20.0, 30.0)   # passi ammessi per l'NDVI: 10 m, e solo se la stima supera il tetto di PU 20 o 30 m (edh_sentinel_piano)
TETTO_VERTICI = 4000


class ErroreCDSE(RuntimeError):
    """Errore di una richiesta a Copernicus Data Space (il messaggio non contiene mai credenziali)."""


class QuotaEsaurita(ErroreCDSE):
    """La richiesta supererebbe il tetto di PU dell'esecuzione o il 90 % delle quote mensili."""


# ---------------------------------------------------------------- evalscript
def evalscript_ndvi(scl_valide=SCL_VALIDE):
    """NDVI = (B08 - B04) / (B08 + B04) sui pixel con SCL tra le classi valide (Statistical API: serve l'output dataMask)."""
    valide = ",".join(str(int(c)) for c in scl_valide)
    return ("//VERSION=3\n"
            "function setup() {\n"
            "  return {input: [{bands: [\"B04\", \"B08\", \"SCL\", \"dataMask\"]}],\n"
            "          output: [{id: \"ndvi\", bands: 1, sampleType: \"FLOAT32\"}, {id: \"dataMask\", bands: 1}]};\n"
            "}\n"
            f"var VALIDE = [{valide}];\n"
            "function evaluatePixel(s) {\n"
            "  var den = s.B08 + s.B04;\n"
            "  var ok = s.dataMask === 1 && den > 0 && VALIDE.indexOf(s.SCL) >= 0;\n"
            "  return {ndvi: [ok ? (s.B08 - s.B04) / den : 0], dataMask: [ok ? 1 : 0]};\n"
            "}\n")


# Costanti del metodo single-channel (script CDSE/Sentinel Hub "land_surface_temperature_mapping" e notebook CDSE clms_lst_landsat_sharpening) con emissivita
# da NDVI secondo Sobrino et al. 2004 (RSE 90, 434-440, doi 10.1016/j.rse.2004.02.003): soglie globali NDVIs = 0,2 e NDVIv = 0,5 (proposte anche in Sobrino et al. 2008).
NDVI_SUOLO = 0.2          # NDVIs: suolo nudo sotto questa soglia (Sobrino et al. 2004)
NDVI_VEG = 0.5            # NDVIv: vegetazione piena sopra questa soglia (Sobrino et al. 2004)
EMISS_ACQUA = 0.991       # acqua (NDWI > 0): valore dello script CDSE, non in Sobrino et al. 2004; invariato
EMISS_SUOLO = 0.97        # εs
EMISS_VEG = 0.99          # εv
FATTORE_F = 0.55          # F: fattore di forma medio (Sobrino et al. 1990, citato in Sobrino et al. 2004) del termine di cavita dε = (1 - εs)(1 - Pv) F εv
PERCENTILI_SOGLIE_NDVI = (5.0, 95.0)   # opzione SOGLIE_NDVI_DA_ISTOGRAMMA (Sobrino et al. 2008): NDVIs e NDVIv come percentili 5 e 95 dell'NDVI dell'area (scelta dichiarata)
# Verde da NDVI [%] (Carlson e Ripley 1997): soglie proprie, distinte dall'emissivita. Confrontate con la letteratura (10/12/2026) e confermate: 0,2 = NDVI medio del suolo
# (Montandon e Small 2008, RSE 112:1835, doi 10.1016/j.rse.2007.09.007: 0,2 +- 0,1 su 2906 campioni; i valori ~0,04 di Gutman e Ignatov 1998 valgono per AVHRR a scala di km);
# 0,8 = vegetazione piena a 10 m con riflettanza L2A, scelta di progetto (Carlson e Ripley non danno un valore globale: NDVI(inf) dipende dalla scena, ~0,05 sotto il massimo dell'immagine)
NDVI_SUOLO_VERDE = 0.2
NDVI_VEG_VERDE = 0.8
LAMBDA_M = 0.000010895    # lunghezza d'onda effettiva della banda 10 di Landsat 8 (m)
RHO_MK = 0.01438          # h*c/sigma (m K), Artis & Carnahan 1982
LST_MIN_C, LST_MAX_C = -20.0, 60.0   # intervallo fisicamente plausibile in estate; fuori: pixel scartato


def evalscript_lst_landsat(ndvis=None, ndviv=None):
    """LST diurna da Landsat 8-9 L1: temperatura di brillanza B10 corretta per emissivita da NDVI (NDVI-threshold, Sobrino); output in kelvin.
    Soglie NDVI: predefinite 0,2 e 0,5 (Sobrino et al. 2004) o quelle passate (opzione da istogramma). Maschera: BQA (fill, nuvola, nuvola dilatata, cirri, ombra), B10 e bande ottiche valide (esclude le scene notturne solo-TIRS)."""
    ndvis = NDVI_SUOLO if ndvis is None else float(ndvis)
    ndviv = NDVI_VEG if ndviv is None else float(ndviv)
    if not (ndvis < ndviv):
        raise ValueError("soglie NDVI incoerenti: NDVIs deve essere minore di NDVIv")
    return ("//VERSION=3\n"
            "function setup() {\n"
            "  return {input: [{bands: [\"B03\", \"B04\", \"B05\", \"B10\", \"BQA\", \"dataMask\"]}],\n"
            "          output: [{id: \"lst\", bands: 1, sampleType: \"FLOAT32\"}, {id: \"dataMask\", bands: 1}]};\n"
            "}\n"
            f"var NDVIs = {ndvis}, NDVIv = {ndviv}, EW = {EMISS_ACQUA}, ES = {EMISS_SUOLO}, EV = {EMISS_VEG}, F = {FATTORE_F};\n"
            f"var LAMBDA = {LAMBDA_M}, RHO = {RHO_MK}, LMIN = {LST_MIN_C}, LMAX = {LST_MAX_C};\n"
            "function evaluatePixel(s) {\n"
            "  var q = decodeL8C2Qa(s.BQA);\n"
            "  var ok = s.dataMask === 1 && !q.fill && !q.cloud && !q.dilatedCloud && !q.cirrus && !q.cloudShadow\n"
            "           && s.B10 > 173 && s.B10 < 65000 && s.B03 > 0 && s.B04 > 0 && s.B05 > 0 && (s.B05 + s.B04) > 0;\n"
            "  if (!ok) { return {lst: [0], dataMask: [0]}; }\n"
            "  var ndvi = (s.B05 - s.B04) / (s.B05 + s.B04);\n"
            "  var ndwi = (s.B03 - s.B05) / (s.B03 + s.B05);\n"
            "  var e;\n"
            "  if (ndwi > 0) { e = EW; }\n"
            "  else if (ndvi < NDVIs) { e = ES; }\n"
            "  else if (ndvi > NDVIv) { e = EV; }\n"
            "  else { var pv = Math.pow((ndvi - NDVIs) / (NDVIv - NDVIs), 2); e = EV * pv + ES * (1 - pv) + (1 - ES) * (1 - pv) * F * EV; }\n"
            "  var bt = s.B10;\n"
            "  var lst = bt / (1 + (LAMBDA * bt / RHO) * Math.log(e));\n"
            "  ok = isFinite(lst) && lst - 273.15 > LMIN && lst - 273.15 < LMAX;\n"
            "  return {lst: [ok ? lst : 0], dataMask: [ok ? 1 : 0]};\n"
            "}\n")


def evalscript_lst_slstr():
    """LST notturna da Sentinel-3 SLSTR L2 (kelvin, 1 km): pixel con dato, LST in 223-323 K, senza nuvola (BAYES single_moderate, bit 1; CONFIDENCE summary_cloud, bit 14),
    senza neve (bit 13) e con il flag giorno (bit 10 di CONFIDENCE) spento."""
    return ("//VERSION=3\n"
            "function setup() {\n"
            "  return {input: [{bands: [\"LST\", \"BAYES\", \"CONFIDENCE\", \"dataMask\"]}],\n"
            "          output: [{id: \"lst\", bands: 1, sampleType: \"FLOAT32\"}, {id: \"dataMask\", bands: 1}]};\n"
            "}\n"
            "function evaluatePixel(s) {\n"
            "  var nuvola = (s.BAYES & 2) !== 0 || (s.CONFIDENCE & 16384) !== 0;\n"
            "  var neve = (s.CONFIDENCE & 8192) !== 0;\n"
            "  var giorno = (s.CONFIDENCE & 1024) !== 0;\n"
            "  var ok = s.dataMask === 1 && !nuvola && !neve && !giorno && s.LST > 223 && s.LST < 323;\n"
            "  return {lst: [ok ? s.LST : 0], dataMask: [ok ? 1 : 0]};\n"
            "}\n")


def emissivita(ndvi, acqua=False, ndvis=None, ndviv=None):
    """Stessa regola dell'evalscript Landsat (per i test e la documentazione), Sobrino et al. 2004: acqua (invariata), suolo nudo (NDVI < NDVIs: εs), vegetazione piena
    (NDVI > NDVIv: εv) o miscela ε = εv Pv + εs (1 - Pv) + dε, con Pv = ((NDVI - NDVIs)/(NDVIv - NDVIs))^2 e dε = (1 - εs)(1 - Pv) F εv.
    Con i valori predefiniti la miscela coincide, a meno di 0,0004, con l'eq. 13 dell'articolo ε = 0,004 Pv + 0,986."""
    ndvis = NDVI_SUOLO if ndvis is None else ndvis
    ndviv = NDVI_VEG if ndviv is None else ndviv
    if acqua:
        return EMISS_ACQUA
    if ndvi < ndvis:
        return EMISS_SUOLO
    if ndvi > ndviv:
        return EMISS_VEG
    pv = min(max(((ndvi - ndvis) / (ndviv - ndvis)) ** 2, 0.0), 1.0)
    return EMISS_VEG * pv + EMISS_SUOLO * (1 - pv) + (1 - EMISS_SUOLO) * (1 - pv) * FATTORE_F * EMISS_VEG


def soglie_ndvi_da_istogramma(ndvi, percentili=PERCENTILI_SOGLIE_NDVI):
    """Opzione SOGLIE_NDVI_DA_ISTOGRAMMA (Sobrino et al. 2008, IEEE TGRS 46(2): NDVIs e NDVIv dall'istogramma NDVI dell'area): percentili 5 e 95 (dichiarati) dei valori NDVI finiti.
    Ritorna (NDVIs, NDVIv) oppure None se i valori sono meno di 5 o le soglie risultano incoerenti (NDVIs >= NDVIv)."""
    a = np.asarray(ndvi, dtype=float).ravel()
    a = a[np.isfinite(a)]
    if a.size < 5:
        return None
    lo, hi = (float(x) for x in np.percentile(a, list(percentili)))
    return (lo, hi) if lo < hi else None


def lst_da_bt(bt_kelvin, eps):
    """LST (kelvin) dalla temperatura di brillanza (K) e dall'emissivita: LST = BT / (1 + (lambda BT / rho) ln eps), con BT in KELVIN (Artis e Carnahan 1982).
    Lo script CDSE e Avdan e Jovanovska (2016) applicano la stessa espressione con BT in gradi Celsius: la correzione di emissivita diventa quasi nulla
    (a 27 gradi e eps 0,97 circa +0,02 K invece di circa +2 K) e il risultato dipende dalla scala scelta; qui si usa la forma in kelvin (verificato 9/12/2026)."""
    bt = float(bt_kelvin)
    return bt / (1.0 + (LAMBDA_M * bt / RHO_MK) * math.log(eps))


def verde_da_ndvi(ndvi):
    """Frazione di vegetazione Pv = ((NDVI-0,2)/(0,8-0,2))^2 limitata a 0-1 (forma di Carlson & Ripley 1997; soglie 0,2 e 0,8 scelta di progetto), in percentuale. NaN resta NaN.
    Distinta dalla Pv dell'emissivita (soglie 0,2 e 0,5, Sobrino et al. 2004)."""
    a = np.asarray(ndvi, dtype=float)
    pv = np.clip((a - NDVI_SUOLO_VERDE) / (NDVI_VEG_VERDE - NDVI_SUOLO_VERDE), 0.0, 1.0) ** 2
    return np.where(np.isnan(a), np.nan, 100.0 * pv)


# ---------------------------------------------------------------- quota
def stima_pu(larghezza_px, altezza_px, n_bande, n_campioni=1, statistica=False, float32=True):
    """Stima delle PU come da documentazione: (W*H/512^2, minimo 0,01 per area) x (bande/3) x campioni; minimo 0,005 (Process) o 0,01 (Statistical).
    Stima prudente: l'esatta spesa e quella restituita dal servizio e non e verificata qui."""
    area = max(0.01, float(larghezza_px) * float(altezza_px) / 512.0 ** 2)
    pu = area * (max(n_bande, 1) / 3.0) * max(int(n_campioni), 1) * (2.0 if (float32 and not statistica) else 1.0)
    return max(pu, 0.01 if statistica else 0.005)


class Quota:
    """Contatore delle richieste e delle PU: del mese (file in cache_dir, persistente) e dell'esecuzione; limitatore a 300 richieste/minuto."""

    def __init__(self, cache_dir=None, pu_max=PU_MAX_PREDEFINITO, oggi=None, clock=time.monotonic, sleep=time.sleep):
        self.cache_dir = cache_dir
        self.pu_max = float(pu_max)
        self.oggi = oggi or date.today()
        self.mese = f"{self.oggi.year:04d}-{self.oggi.month:02d}"
        self.clock, self.sleep = clock, sleep
        self.run = {"richieste": 0, "pu_stimate": 0.0, "pu_lette": 0.0, "pu_lette_n": 0, "pu_effettive": 0.0, "pu_stimate_con_lettura": 0.0}
        self._finestra = deque()
        self._lock = threading.Lock()
        self.mensile = self._carica()

    def _percorso(self):
        if self.cache_dir is None:
            return None
        return Path(self.cache_dir) / "servizi" / "cdse" / f"quota_{self.mese}.json"

    def _carica(self):
        p = self._percorso()
        base = {"richieste": 0, "pu_stimate": 0.0, "pu_lette": 0.0}
        if p is not None and p.exists():
            try:
                base.update({k: float(v) for k, v in json.loads(p.read_text(encoding="utf-8")).items() if k in base})
            except Exception:
                pass
        return base

    def _salva(self):
        p = self._percorso()
        if p is None:
            return
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.mensile), encoding="utf-8")
            os.replace(tmp, p)
        except OSError:
            pass

    def attendi(self):
        """Blocca finche la richiesta rispetta il tetto di richieste al minuto."""
        with self._lock:
            while True:
                t = self.clock()
                while self._finestra and t - self._finestra[0] >= 60.0:
                    self._finestra.popleft()
                if len(self._finestra) < RICHIESTE_MINUTO_USATE:
                    self._finestra.append(t)
                    return
                self.sleep(max(60.0 - (t - self._finestra[0]), 0.1))

    def registra(self, pu_stimate, pu_lette=None, richieste=1):
        """Registra richieste e PU (la spesa letta dall'intestazione, se c'e, ha la precedenza nel conteggio mensile)."""
        with self._lock:
            self.run["richieste"] += richieste
            self.run["pu_stimate"] += pu_stimate
            self.mensile["richieste"] += richieste
            self.mensile["pu_stimate"] += pu_stimate
            self.run["pu_effettive"] += max(pu_stimate, pu_lette) if pu_lette is not None else pu_stimate   # tetto: il piu alto tra stima e lettura di ogni richiesta eseguita
            if pu_lette is not None:
                self.run["pu_lette"] += pu_lette
                self.run["pu_lette_n"] += 1
                self.run["pu_stimate_con_lettura"] += pu_stimate
                self.mensile["pu_lette"] += pu_lette
            self._salva()

    def pu_spese_mese(self):
        return max(self.mensile["pu_stimate"], self.mensile["pu_lette"])

    def fattore(self):
        """Fattore adattivo delle stime: PU lette / PU stimate sulle richieste che hanno restituito la lettura, mai sotto 1 (la stima non si abbassa).
        1 finche nessuna richiesta ha restituito la spesa."""
        st = self.run["pu_stimate_con_lettura"]
        return max(1.0, self.run["pu_lette"] / st) if st > 0 else 1.0

    def pu_effettive(self):
        """PU contate contro il tetto dell'esecuzione: somma, sulle richieste eseguite, del piu alto tra stima e lettura."""
        return self.run["pu_effettive"]

    def pu_residue(self, riserva=0.0):
        """PU ancora disponibili sotto il tetto dell'esecuzione (al netto di `riserva`, le PU riservate a richieste di priorita maggiore non ancora eseguite)."""
        return max(self.pu_max - self.run["pu_effettive"] - float(riserva), 0.0)

    def puo_spendere(self, pu, riserva=0.0):
        """True se la richiesta resta dentro il tetto dell'esecuzione e il 90 % delle quote mensili. Ritorna (ok, motivo).
        La stima `pu` e moltiplicata per il fattore adattivo (fattore()); il tetto conta max(stima, lettura) delle richieste gia eseguite; `riserva` = PU da lasciare
        a richieste di priorita maggiore (piano di edh_sentinel_piano)."""
        f = self.fattore()
        pu = pu * f
        if self.run["pu_effettive"] + pu + float(riserva) > self.pu_max:
            extra = f" (stima {pu:.1f} PU con fattore {f:.2f}, gia contate {self.run['pu_effettive']:.1f}" + (f", riservate {float(riserva):.1f} a richieste di priorita maggiore" if riserva else "") + ")"
            return False, f"tetto di {self.pu_max:g} PU per esecuzione raggiunto" + extra
        if self.pu_spese_mese() + pu > QUOTA_PU_MESE * MARGINE_QUOTA:
            return False, f"quota mensile di PU quasi esaurita ({self.pu_spese_mese():.0f} su {QUOTA_PU_MESE})"
        if self.mensile["richieste"] + 1 > QUOTA_RICHIESTE_MESE * MARGINE_QUOTA:
            return False, f"quota mensile di richieste quasi esaurita ({self.mensile['richieste']:.0f} su {QUOTA_RICHIESTE_MESE})"
        return True, ""

    def riepilogo(self):
        return {"mese": self.mese, "richieste_esecuzione": int(self.run["richieste"]), "pu_stimate_esecuzione": round(self.run["pu_stimate"], 2),
                "pu_lette_esecuzione": (round(self.run["pu_lette"], 2) if self.run["pu_lette_n"] else None),
                "pu_conteggiate_tetto": round(self.run["pu_effettive"], 2), "fattore_pu": round(self.fattore(), 3),
                "richieste_mese_registrate": int(self.mensile["richieste"]), "pu_mese_registrate": round(self.pu_spese_mese(), 2),
                "limiti": {"pu_mese": QUOTA_PU_MESE, "richieste_mese": QUOTA_RICHIESTE_MESE, "richieste_minuto": QUOTA_RICHIESTE_MINUTO,
                           "pu_max_esecuzione": self.pu_max},
                "nota": "Il contatore mensile conta solo le richieste fatte da questa cache; altri usi dell'account non sono visibili."}


# ---------------------------------------------------------------- client
class Cliente:
    """Sessione autenticata verso Sentinel Hub su CDSE, con ripetizioni (429/5xx, Retry-After), rinnovo del token e conteggio di richieste e PU."""

    def __init__(self, client_id=None, client_secret=None, session=None, quota=None, token=None, max_retry=3, timeout=120, sleep=time.sleep):
        self._id, self._secret = client_id, client_secret
        self._token = token
        self._auth_errore = None
        self.session = session
        self.quota = quota or Quota()
        self.max_retry, self.timeout, self.sleep = max_retry, timeout, sleep
        if session is None:
            import requests
            self.session = requests.Session()

    def _oscura(self, testo):
        """Toglie dal testo di un errore le credenziali note e qualsiasi 'Bearer ...' (un server potrebbe riecheggiare l'intestazione)."""
        t = str(testo)
        for v in (self._secret, self._token, self._id):
            if v and len(str(v)) >= 4:
                t = t.replace(str(v), "***")
        return re.sub(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]+", r"\1***", t)

    def _ottieni_token(self):
        if not (self._id and self._secret):
            raise ErroreCDSE("credenziali CDSE non disponibili")
        try:
            r = self.session.post(TOKEN_URL, data={"grant_type": "client_credentials", "client_id": self._id, "client_secret": self._secret}, timeout=60)
        except Exception as ex:
            raise ErroreCDSE(f"autenticazione non riuscita ({type(ex).__name__})") from None
        if r.status_code != 200:
            raise ErroreCDSE(f"autenticazione rifiutata (HTTP {r.status_code})")
        try:
            self._token = r.json()["access_token"]
        except Exception:
            raise ErroreCDSE("risposta di autenticazione non valida") from None
        return self._token

    def token(self):
        if self._token:
            return self._token
        if self._auth_errore:
            raise ErroreCDSE(self._auth_errore)
        try:
            return self._ottieni_token()
        except ErroreCDSE as ex:
            self._auth_errore = str(ex)   # non si ripete la richiesta di token a ogni serie
            raise

    def post(self, url, payload, pu_stimate, accept="application/json", traccia=None):
        """POST con ripetizioni. Ritorna la risposta (200). Ogni risposta ricevuta e una richiesta contata; le PU si contano solo sulle risposte 2xx.
        traccia: dict facoltativo in cui si scrive `pu_lette` (intestazione x-processingunits-spent, None se assente) della risposta riuscita."""
        rinnovato = False
        ultimo = "nessuna risposta"
        for tentativo in range(self.max_retry + 1):
            self.quota.attendi()
            try:
                r = self.session.post(url, json=payload, headers={"Authorization": f"Bearer {self.token()}", "Accept": accept}, timeout=self.timeout)
            except ErroreCDSE:
                raise
            except Exception as ex:
                ultimo = f"errore di rete ({type(ex).__name__})"
                self.sleep(min(2.0 ** tentativo, 30.0))
                continue
            sc = r.status_code
            if sc == 401 and not rinnovato:
                self.quota.registra(0.0)
                self._token = None
                rinnovato = True
                continue
            if sc in (429, 500, 502, 503, 504):
                self.quota.registra(0.0)
                ultimo = f"HTTP {sc}"
                try:
                    att = float((getattr(r, "headers", None) or {}).get("Retry-After", ""))
                except (TypeError, ValueError):
                    att = min(2.0 ** (tentativo + 1), 60.0)
                self.sleep(min(max(att, 0.0), 120.0))
                continue
            if sc != 200:
                self.quota.registra(0.0)
                raise ErroreCDSE(f"HTTP {sc}: {self._oscura(pulisci(getattr(r, 'text', ''), 160))}")
            pu = None
            try:
                v = (getattr(r, "headers", None) or {}).get("x-processingunits-spent")
                pu = float(v) if v is not None else None
            except (TypeError, ValueError):
                pu = None
            self.quota.registra(pu_stimate, pu)
            if traccia is not None:
                traccia["pu_lette"] = pu
            return r
        raise ErroreCDSE(f"richiesta non riuscita dopo {self.max_retry + 1} tentativi ({ultimo})")


# ---------------------------------------------------------------- richieste statistiche
def finestra_estate(anno, mesi=MESI_ESTATE):
    """(da, a) ISO per giugno-agosto; 'a' e esclusivo (1 settembre)."""
    m0, m1 = min(mesi), max(mesi)
    fine = date(anno + (1 if m1 == 12 else 0), 1 if m1 == 12 else m1 + 1, 1)
    return f"{anno:04d}-{m0:02d}-01T00:00:00Z", f"{fine.isoformat()}T00:00:00Z"


def richiesta_statistica(geometria, epsg, tipo, evalscript, anno, risoluzione, filtro=None, mesi=MESI_ESTATE):
    """Corpo della richiesta alla Statistical API (https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Statistical.html)."""
    da, a = finestra_estate(anno, mesi)
    return {"input": {"bounds": {"geometry": geometria, "properties": {"crs": f"http://www.opengis.net/def/crs/EPSG/0/{int(epsg)}"}},
                      "data": [{"type": tipo, "dataFilter": dict(filtro or {})}]},
            "aggregation": {"timeRange": {"from": da, "to": a}, "aggregationInterval": {"of": "P1D"}, "evalscript": evalscript,
                            "resx": float(risoluzione), "resy": float(risoluzione)}}


def _num(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return float("nan")
    return v


def leggi_statistiche(risposta, uscita):
    """Giorni con dati dalla risposta della Statistical API: [{'data', 'media', 'validi'}], validi = frazione di pixel validi (1 - noDataCount/sampleCount).
    Gli intervalli senza media o con tutti i pixel mancanti sono omessi."""
    out = []
    for it in (risposta or {}).get("data", []) or []:
        try:
            st = it["outputs"][uscita]["bands"]["B0"]["stats"]
        except (KeyError, TypeError):
            continue
        n = _num(st.get("sampleCount"))
        nd = _num(st.get("noDataCount"))
        m = _num(st.get("mean"))
        if not (n > 0) or not math.isfinite(m):
            continue
        validi = 1.0 - (nd if math.isfinite(nd) else 0.0) / n
        if validi <= 0:
            continue
        out.append({"data": str(it.get("interval", {}).get("from", ""))[:10], "media": m, "validi": round(validi, 4)})
    return out


def valore_anno(giorni, min_validi=MIN_VALIDI_FRAZIONE, min_giorni=1):
    """(mediana delle medie zonali dei giorni validi, numero di giorni usati). NaN se i giorni validi sono meno di min_giorni."""
    v = [g["media"] for g in giorni if g["validi"] >= min_validi and math.isfinite(g["media"])]
    if len(v) < max(int(min_giorni), 1):
        return float("nan"), len(v)
    return float(np.median(v)), len(v)


def anni_predefiniti(oggi=None, n=3):
    """Gli n ultimi anni con l'estate (giugno-agosto) conclusa."""
    o = oggi or date.today()
    ultimo = o.year if o >= date(o.year, 9, 1) else o.year - 1
    return list(range(ultimo - n + 1, ultimo + 1))


def _geometrie_utm(zones, tolleranza_m=1.0):
    """(epsg, [(zone_id, geometria GeoJSON in UTM, area m2)]) con una leggera semplificazione."""
    from shapely.geometry import mapping
    z4 = zones.to_crs(4326)
    utm = z4.estimate_utm_crs()
    zu = z4.to_crs(utm)
    ids = zones["zone_id"].astype(str).tolist() if "zone_id" in zones.columns else [str(i) for i in zones.index]
    out = []
    for zid, g in zip(ids, zu.geometry):
        gs = g.simplify(tolleranza_m) if tolleranza_m else g
        if gs.is_empty:
            gs = g
        out.append((zid, mapping(gs), float(g.area)))
    return utm.to_epsg(), out


def _pu_richiesta(ind, geom_geojson, risoluzione):
    from shapely.geometry import shape
    minx, miny, maxx, maxy = shape(geom_geojson).bounds
    w = max(int(math.ceil((maxx - minx) / risoluzione)), 1)
    h = max(int(math.ceil((maxy - miny) / risoluzione)), 1)
    return stima_pu(w, h, BANDE_INPUT[ind], n_campioni=SCENE_ATTESE[ind], statistica=True)


def _filtro(ind):
    if ind == "ndvi":
        return {"mosaickingOrder": "leastCC"}
    if ind == "lst_giorno":
        return {"mosaickingOrder": "mostRecent"}
    return {"orbitDirection": "ASCENDING"}   # SLSTR: passaggio ascendente = notte (~22:00 locali), controllato anche dal flag giorno per pixel


def _evalscript(ind, scl_valide, soglie_ndvi=None):
    sg = soglie_ndvi or (None, None)
    return {"ndvi": lambda: evalscript_ndvi(scl_valide), "lst_giorno": lambda: evalscript_lst_landsat(*sg), "lst_notte": evalscript_lst_slstr}[ind]()


_TIPO = {"ndvi": TIPO_S2, "lst_giorno": TIPO_LANDSAT, "lst_notte": TIPO_SLSTR}
VERSIONE_CACHE = "1"
VERSIONE_CACHE_LST = "2"   # emissivita Sobrino et al. 2004 (9/12/2026): le serie LST Landsat calcolate con la regola precedente non sono piu valide


def _soglie_chiave(ind, soglie_ndvi):
    return tuple(round(float(x), 4) for x in soglie_ndvi) if (soglie_ndvi and ind == "lst_giorno") else None


def chiave_serie(ind, epsg, geom, anno, scl_valide=SCL_VALIDE, soglie_ndvi=None, risoluzione=None):
    """Chiave di cache della serie di una zona e un anno (include il passo: un passo diverso e un'altra richiesta, quindi un'altra voce di cache)."""
    soglie_ndvi = _soglie_chiave(ind, soglie_ndvi)
    res = RISOLUZIONE_M[ind] if risoluzione is None else float(risoluzione)
    return CS.chiave("sentinel", VERSIONE_CACHE_LST if ind == "lst_giorno" else VERSIONE_CACHE, ind, epsg, geom, anno, list(scl_valide) if ind == "ndvi" else None, res, _filtro(ind),
                     *([list(soglie_ndvi)] if soglie_ndvi else []))


def serie_in_cache(ind, epsg, geom, anno, cache_dir=None, riscarica=None, scl_valide=SCL_VALIDE, oggi=None, soglie_ndvi=None, risoluzione=None):
    """True se la serie e in cache e fresca (nessuna richiesta di rete)."""
    oggi = oggi or date.today()
    nome = f"sentinel_{chiave_serie(ind, epsg, geom, anno, scl_valide, soglie_ndvi, risoluzione)}.json"
    return CS.presente("sentinel", nome, cache_dir=cache_dir, riscarica=riscarica, scadenza_giorni=(1 if oggi < date(anno, 9, 1) else 365))


def serie_zona(cliente, ind, zid, geom, epsg, anno, cache_dir=None, riscarica=None, scl_valide=SCL_VALIDE, oggi=None, soglie_ndvi=None, risoluzione=None, voce=None, riserva=0.0):
    """Serie giornaliera (lista di dict) di una zona e un anno: cache JSON per (indicatore, geometria, anno, parametri, passo); la rete serve solo se manca.
    risoluzione: passo in metri (predefinito RISOLUZIONE_M[ind]; per l'NDVI 10, 20 o 30 m dal piano). voce: dict facoltativo riempito con pu_stimate (stima nominale della richiesta,
    se calcolata) e pu_lette (spesa letta dal servizio, se restituita). riserva: PU da lasciare a richieste di priorita maggiore (vedi Quota.puo_spendere)."""
    oggi = oggi or date.today()
    soglie_ndvi = _soglie_chiave(ind, soglie_ndvi)
    res = RISOLUZIONE_M[ind] if risoluzione is None else float(risoluzione)
    chiave = chiave_serie(ind, epsg, geom, anno, scl_valide, soglie_ndvi, res)
    incompleto = oggi < date(anno, 9, 1)
    stato = {"rete": False}
    voce = voce if voce is not None else {}

    def scarica():
        pu = _pu_richiesta(ind, geom, res)
        voce["pu_stimate"] = round(pu, 3)
        cliente.token()   # senza credenziali o con autenticazione rifiutata: errore subito, nessuna richiesta
        ok, motivo = cliente.quota.puo_spendere(pu, riserva)
        if not ok:
            raise QuotaEsaurita(motivo)
        stato["rete"] = True
        payload = richiesta_statistica(geom, epsg, _TIPO[ind], _evalscript(ind, scl_valide, soglie_ndvi), anno, res, filtro=_filtro(ind))
        r = cliente.post(STATISTICAL_URL, payload, pu, traccia=voce)
        try:
            return {"giorni": leggi_statistiche(r.json(), "lst" if ind != "ndvi" else "ndvi"), "anno": anno, "indicatore": ind}
        except ValueError:
            raise ErroreCDSE("risposta della Statistical API non leggibile") from None

    d = CS.ottieni_json("sentinel", chiave, scarica, cache_dir=cache_dir, riscarica=riscarica, scadenza_giorni=(1 if incompleto else 365), stampa=False)
    return d["giorni"], not stato["rete"]


def nuovo_cliente(cache_dir=None, pu_max=PU_MAX_PREDEFINITO, oggi=None, client_id=None, client_secret=None, session=None):
    """Cliente con la propria Quota (contatori del mese in cache_dir): lo si passa a esegui(cliente=...) e a edh_sentinel_raster.prepara, cosi PU e richieste
    di sezione 5e e raster 7b sono contate insieme e dentro lo stesso tetto. Credenziali: argomenti oppure CDSE_CLIENT_ID e CDSE_CLIENT_SECRET (mai stampate)."""
    quota = Quota(cache_dir=cache_dir, pu_max=pu_max, oggi=oggi)
    cid, sec = (client_id, client_secret) if (client_id or client_secret) else credenziali()
    return Cliente(cid, sec, session=session, quota=quota)


def scegli_passo(costi, residuo, fattore=1.0):
    """Passo piu fine che sta nel budget. costi: lista di (passo_m, PU stimate non coperte dalla cache) dal passo piu fine al piu grossolano; residuo: PU ancora disponibili
    sotto il tetto; fattore: fattore adattivo della Quota. Ritorna (passo, nel_budget): il primo passo con costo * fattore <= residuo; se nessuno ci sta, il piu grossolano e False
    (le richieste che non entrano saranno saltate dal tetto e dichiarate). Un'area che sta nel budget resta al passo piu fine (10 m per l'NDVI)."""
    for passo, pu in costi:
        if pu * fattore <= residuo + 1e-9:
            return passo, True
    return costi[-1][0], False


def _non_eseguito(zones, motivo, anni, indicatori, quota=None, voci=None, piano=None, passi=None):
    ids = zones["zone_id"].astype(str).tolist() if "zone_id" in zones.columns else [str(i) for i in zones.index]
    tab = pd.DataFrame(index=pd.Index(ids, name="zone_id"), columns=colonne_tab(), dtype=float)
    return {"tab": tab, "serie": {}, "meta": {"stato": "non_eseguito", "motivo": motivo, "avvisi": [f"Osservazioni satellitari non ottenute: {motivo}. Indicatori mancanti (n.d.), non zero."],
                                              "fonti": [], "anni": list(anni), "indicatori": list(indicatori), "quota": (quota.riepilogo() if quota else None),
                                              "parametri": parametri_meta(anni), "richieste": list(voci or []), "piano": piano, "passi_m": dict(passi or {})}}


def colonne_tab():
    return ["ndvi_estivo", "ndvi_giorni", "ndvi_anni", "lst_giorno_c", "lst_giorno_giorni", "lst_giorno_anni", "lst_notte_c", "lst_notte_giorni", "lst_notte_anni"]


def parametri_meta(anni, passi=None):
    """Parametri della richiesta. risoluzione_m = passi richiesti per ciascun indicatore (quelli usati se `passi` e dato: l'NDVI puo essere a 20 o 30 m se la stima supera il tetto di PU)."""
    ris = dict(RISOLUZIONE_M)
    ris.update({k: float(v) for k, v in (passi or {}).items() if k in ris})
    return {"anni": list(anni), "mesi": list(MESI_ESTATE), "min_validi_frazione": MIN_VALIDI_FRAZIONE, "scl_valide": list(SCL_VALIDE),
            "risoluzione_m": ris, "risoluzione_base_m": dict(RISOLUZIONE_M), "min_giorni": dict(MIN_GIORNI)}


def credenziali(env=None):
    e = os.environ if env is None else env
    return e.get("CDSE_CLIENT_ID") or None, e.get("CDSE_CLIENT_SECRET") or None


def esegui(zones, anni=None, indicatori=INDICATORI_PREDEFINITI, cache_dir=None, riscarica=None, client_id=None, client_secret=None, session=None, cliente=None,
           pu_max=PU_MAX_PREDEFINITO, recorder=None, oggi=None, min_validi=MIN_VALIDI_FRAZIONE, scl_valide=SCL_VALIDE, stampa=True, soglie_ndvi_istogramma=False, piano=None):
    """Calcola per ogni zona NDVI estivo e LST estiva diurna/notturna. Ritorna dict: tab (indice zone_id; colonne di colonne_tab()), serie (giorni per indicatore/zona/anno),
    meta (stato: ok, parziale o non_eseguito; avvisi, fonti, quota, parametri). Non solleva per credenziali, rete o quota mancanti.
    cache_dir: cartella della cache indipendente (indice_cache); riscarica=False (predefinito) non richiede nulla che sia gia in cache.
    soglie_ndvi_istogramma=True (SOGLIE_NDVI_DA_ISTOGRAMMA, Sobrino et al. 2008): NDVIs e NDVIv dell'emissivita LST = percentili 5 e 95 dei valori NDVI estivi di zona della stessa esecuzione
    (approssimazione dell'istogramma dei pixel); senza NDVI valido restano 0,2 e 0,5, con avviso.
    Una richiesta per (indicatore, zona, anno); il piano si ferma al tetto di PU (pu_max) o al 90 % delle quote mensili.
    piano: risultato di edh_sentinel_piano.pianifica (passi e riserve di PU, anche per i raster della 7b); None = piano delle sole serie di questa chiamata.
    Passo: l'NDVI resta a 10 m; il passo cresce (20, poi 30 m) solo se la stima supera le PU residue del tetto, dopo le serie economiche (LST, albedo). Il meta riporta passi_m,
    il piano e l'elenco delle richieste (indicatore, zona, anno, stima, PU lette, stato, motivo)."""
    oggi = oggi or date.today()
    anni = list(anni) if anni else anni_predefiniti(oggi)
    indicatori = [i for i in indicatori if i in INDICATORI_PREDEFINITI]
    riscarica = False if riscarica is None else riscarica
    quota = Quota(cache_dir=cache_dir, pu_max=pu_max, oggi=oggi) if cliente is None else cliente.quota
    if cliente is None:
        cid, sec = (client_id, client_secret) if (client_id or client_secret) else credenziali()
        cliente = Cliente(cid, sec, session=session, quota=quota)
    epsg, geoms = _geometrie_utm(zones)
    ids = [g[0] for g in geoms]
    tab = pd.DataFrame(index=pd.Index(ids, name="zone_id"), columns=colonne_tab(), dtype=float)
    if piano is None:
        import edh_sentinel_piano as SP
        piano = SP.pianifica(zones, anni=anni, indicatori=indicatori, cache_dir=cache_dir, riscarica=riscarica, cliente=cliente, oggi=oggi, scl_valide=scl_valide,
                             soglie_ndvi_istogramma=soglie_ndvi_istogramma, geometrie=(epsg, geoms))
    passi = dict(RISOLUZIONE_M)
    passi.update({k: float(v) for k, v in (piano.get("passi_serie") or {}).items() if k in passi})
    voci = []
    serie, avvisi, errori, saltati = {}, [], [], []
    n_cache = n_rete = 0
    soglie_usate = None   # soglie NDVI dell'emissivita LST usate (None = predefinite 0,2 e 0,5): il raster LST 7b usa le stesse
    for ind in indicatori:
        anni_ok = [a for a in anni if a >= ANNO_MIN[ind] and a <= oggi.year]
        for a in sorted(set(anni) - set(anni_ok)):
            avvisi.append(f"{ind}: anno {a} fuori dalla disponibilita (dal {ANNO_MIN[ind]}) o futuro: ignorato.")
        per_zona = {zid: [] for zid in ids}
        soglie = None
        if ind == "lst_giorno" and soglie_ndvi_istogramma:
            soglie = soglie_ndvi_da_istogramma(tab["ndvi_estivo"].values)
            if soglie is None:
                avvisi.append("SOGLIE_NDVI_DA_ISTOGRAMMA: NDVI di zona insufficiente (servono almeno 5 zone con NDVI e NDVIs < NDVIv): soglie predefinite 0,2 e 0,5.")
            else:
                avvisi.append(f"SOGLIE_NDVI_DA_ISTOGRAMMA: NDVIs = {soglie[0]:.3f} e NDVIv = {soglie[1]:.3f} (percentili 5 e 95 dell'NDVI estivo di zona).")
        if ind == "lst_giorno":
            soglie_usate = soglie
        riserva = 0.0
        if ind == "ndvi":   # l'NDVI e a priorita piu bassa: lascia le PU previste per i raster di LST e albedo e per le serie LST non ancora eseguite
            riserva = float(piano.get("riserva_raster_pu") or 0.0) + sum(float((piano.get("pu_serie") or {}).get(i, 0.0)) for i in indicatori[indicatori.index("ndvi") + 1:])
        for zid, geom, _area in geoms:
            for a in sorted(anni_ok, reverse=True):
                voce = {"tipo": "serie", "indicatore": ind, "zona": zid, "anno": int(a), "passo_m": float(passi[ind]), "pu_stimate": None, "pu_lette": None, "stato": "", "motivo": ""}
                try:
                    giorni, da_cache = serie_zona(cliente, ind, zid, geom, epsg, a, cache_dir=cache_dir, riscarica=riscarica, scl_valide=scl_valide, oggi=oggi, soglie_ndvi=soglie,
                                                  risoluzione=passi[ind], voce=voce, riserva=riserva)
                except QuotaEsaurita as ex:
                    saltati.append(str(ex))
                    voce.update(stato="saltata", motivo=str(ex))
                    voci.append(voce)
                    continue
                except ErroreCDSE as ex:
                    errori.append(f"{ind} {zid} {a}: {ex}")
                    voce.update(stato="errore", motivo=str(ex))
                    voci.append(voce)
                    continue
                except Exception as ex:
                    errori.append(f"{ind} {zid} {a}: {type(ex).__name__}: {pulisci(ex, 120)}")
                    voce.update(stato="errore", motivo=f"{type(ex).__name__}: {pulisci(ex, 120)}")
                    voci.append(voce)
                    continue
                voce.update(stato="cache" if da_cache else "rete")
                voci.append(voce)
                n_cache += int(da_cache)
                n_rete += int(not da_cache)
                serie[(ind, zid, a)] = giorni
                v, ng = valore_anno(giorni, min_validi, MIN_GIORNI[ind])
                per_zona[zid].append((a, v, ng))
        for zid in ids:
            vals = [(a, v, ng) for a, v, ng in per_zona[zid] if math.isfinite(v)]
            if vals:
                m = float(np.median([v for _, v, _ in vals]))
                col = {"ndvi": "ndvi_estivo", "lst_giorno": "lst_giorno_c", "lst_notte": "lst_notte_c"}[ind]
                tab.loc[zid, col] = m if ind == "ndvi" else m - 273.15
                tab.loc[zid, f"{ind}_giorni"] = float(sum(ng for _, _, ng in vals))
                tab.loc[zid, f"{ind}_anni"] = float(len(vals))
    if n_cache == 0 and n_rete == 0:
        motivo = errori[0].split(": ", 1)[-1] if errori else (saltati[0] if saltati else "nessun dato")
        if any("credenziali" in e for e in errori):
            motivo = "credenziali CDSE non disponibili (CDSE_CLIENT_ID e CDSE_CLIENT_SECRET) e nessun dato in cache"
        return _non_eseguito(zones, motivo, anni, indicatori, quota, voci, piano, passi)
    if errori:
        avvisi.append(f"{len(errori)} richieste non riuscite (prime: " + "; ".join(errori[:3]) + ").")
    if saltati:
        avvisi.append(f"{len(saltati)} richieste saltate per rispettare le quote: {saltati[0]}.")
    stato = "ok" if not (errori or saltati) else "parziale"
    if tab[["ndvi_estivo", "lst_giorno_c", "lst_notte_c"]].isna().all().all():
        stato = "non_eseguito"
        avvisi.append("Nessun valore ottenuto: indicatori mancanti (n.d.), non zero.")
    colonna = {"ndvi": "ndvi_estivo", "lst_giorno": "lst_giorno_c", "lst_notte": "lst_notte_c"}
    meta = {"stato": stato, "avvisi": avvisi, "fonti": [FONTI[i] for i in indicatori if tab[colonna[i]].notna().any()],
            "anni": anni, "indicatori": indicatori, "richieste_da_cache": n_cache, "richieste_rete": n_rete, "quota": quota.riepilogo(), "parametri": parametri_meta(anni, passi),
            "errori": errori[:10], "soglie_ndvi": (list(soglie_usate) if soglie_usate else None),
            "passi_m": {i: float(passi[i]) for i in indicatori}, "piano": piano, "richieste": voci, "conteggi": conteggi_richieste(voci)}
    avvisi += avvisi_passo(piano, indicatori)
    if recorder is not None:
        try:
            recorder.nota("sentinel", dict(meta["quota"], stato=stato, da_cache=n_cache, da_rete=n_rete, anni=list(anni), indicatori=list(indicatori)))
        except Exception:
            pass
    if stampa:
        print(f"Sentinel: stato {stato}; {n_cache} serie da cache, {n_rete} dalla rete; richieste {meta['quota']['richieste_esecuzione']}, "
              f"PU stimate {meta['quota']['pu_stimate_esecuzione']}.")
    return {"tab": tab, "serie": serie, "meta": meta}


def conteggi_richieste(voci):
    """Richiesti e ottenuti per indicatore e tipo: richieste previste (una per zona e anno, raster uno per indicatore), ottenute (rete + cache), da rete, da cache, saltate (quota o dato non disponibile), non riuscite."""
    out = {}
    for v in voci or []:
        c = out.setdefault(f"{v['tipo']}:{v['indicatore']}", {"richieste": 0, "ottenute": 0, "da_rete": 0, "da_cache": 0, "saltate": 0, "non_riuscite": 0, "vuote": 0})
        c["richieste"] += 1
        st = v.get("stato")
        c["ottenute"] += int(st in ("rete", "cache"))
        c["da_rete"] += int(st == "rete")
        c["da_cache"] += int(st == "cache")
        c["saltate"] += int(st == "saltata")
        c["non_riuscite"] += int(st == "errore")
        c["vuote"] += int(st == "vuoto")
    return out


def avvisi_passo(piano, indicatori=None):
    """Avvisi sui passi del piano diversi dal passo base (20 o 30 m al posto di 10 m per l'NDVI) o su richieste che non entrano nel budget."""
    out = []
    for v in (piano or {}).get("voci") or []:
        if indicatori is not None and v.get("tipo") == "serie" and v.get("indicatore") not in indicatori:
            continue
        if v.get("passo_m") and v.get("passo_base_m") and v["passo_m"] > v["passo_base_m"] * 1.001 and v.get("motivo"):
            out.append(v["motivo"])
        elif v.get("esito") == "oltre_budget" and v.get("motivo"):
            out.append(v["motivo"])
    return out


def riepilogo_passi(piano):
    """Righe di testo con il passo effettivo per ciascun indicatore (serie e raster) e il motivo se diverso dal base."""
    righe = []
    for v in (piano or {}).get("voci") or []:
        t = "serie per zona" if v["tipo"] == "serie" else "raster"
        righe.append(f"{v.get('etichetta', v['indicatore'])} ({t}): passo {v['passo_m']:g} m" + (f" (base {v['passo_base_m']:g} m)" if v.get("passo_base_m") and v["passo_m"] != v["passo_base_m"] else "")
                     + (f"; stima {v['pu_stimate']:.1f} PU" if v.get("pu_stimate") else "; nessuna richiesta di rete prevista") + (f"; {v['motivo']}" if v.get("motivo") else ""))
    return righe


def aggiorna_meta(meta, cliente=None, raster=None):
    """Completa il meta di esegui dopo i raster (7b): quota con le PU dei raster, elenco delle richieste e passi dei raster, conteggi. `raster` = risultato di edh_sentinel_raster.prepara."""
    if meta is None:
        return meta
    if cliente is not None:
        meta["quota"] = cliente.quota.riepilogo()
    if raster:
        meta["richieste"] = [v for v in meta.get("richieste", []) if v.get("tipo") != "raster"] + list(raster.get("voci") or [])
        meta["passi_raster_m"] = {e["indicatore"]: e.get("risoluzione_m") for e in raster.get("esiti", []) if e.get("risoluzione_m")}
    meta["conteggi"] = conteggi_richieste(meta.get("richieste"))
    return meta


def sezione_manifest(meta):
    """Voce 'sentinel' del manifest: richiesti e ottenuti per indicatore, passi usati, piano, PU stimate, lette e conteggiate contro il tetto, elenco delle richieste. Nessuna credenziale."""
    meta = meta or {}
    q = meta.get("quota") or {}
    return {"stato": meta.get("stato"), "anni": list(meta.get("anni") or []), "indicatori": list(meta.get("indicatori") or []),
            "passi_serie_m": dict(meta.get("passi_m") or {}), "passi_raster_m": dict(meta.get("passi_raster_m") or {}),
            "richiesti_e_ottenuti": dict(meta.get("conteggi") or conteggi_richieste(meta.get("richieste"))),
            "pu": {"stimate": q.get("pu_stimate_esecuzione"), "lette": q.get("pu_lette_esecuzione"), "conteggiate_nel_tetto": q.get("pu_conteggiate_tetto"),
                   "fattore": q.get("fattore_pu"), "tetto": (q.get("limiti") or {}).get("pu_max_esecuzione"), "richieste": q.get("richieste_esecuzione")},
            "piano": meta.get("piano"), "richieste": list(meta.get("richieste") or []), "avvisi": list(meta.get("avvisi") or [])}


def aggiungi_al_manifest(outdir, meta, name="pipeline_manifest.json"):
    """Aggiunge a pipeline_manifest.json la voce 'sentinel' (sezione_manifest); le altre voci restano. None se non c'e niente da scrivere."""
    if not meta or not outdir:
        return None
    import edh_metadata as MD
    p = Path(outdir) / name
    data = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    data["sentinel"] = MD.sanitize(sezione_manifest(meta))
    return MD.write_json_atomic(p, data)


def nota_performance(meta):
    """Dizionario per performance.json (ExecutionRecorder.nota): stato, richieste e PU (stimate e, se lette, reali), cache, anni. Nessuna credenziale."""
    q = (meta or {}).get("quota") or {}
    return dict(q, stato=(meta or {}).get("stato"), da_cache=(meta or {}).get("richieste_da_cache"), da_rete=(meta or {}).get("richieste_rete"),
                anni=list((meta or {}).get("anni") or []), indicatori=list((meta or {}).get("indicatori") or []),
                passi_m=dict((meta or {}).get("passi_m") or {}), passi_raster_m=dict((meta or {}).get("passi_raster_m") or {}), richieste_per_indicatore=dict((meta or {}).get("conteggi") or {}))
