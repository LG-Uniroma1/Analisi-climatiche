# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Nuovi indici climatici giornalieri su xarray (Fase C): ETCCDI mancanti, EHF, ondata di calore Lancet Countdown,
evapotraspirazione di Hargreaves-Samani e aridita UNEP, GDD/Huglin/Winkler.

NON modifica gli indicatori esistenti (edh_climate.indicators_year) ne i pesi del rischio. E una funzione separata: gli indici a percentili
richiedono una serie multi-anno e un periodo di riferimento, che indicators_year (un anno alla volta) non ha.
Dati in ingresso: DataArray GIORNALIERI contigui con dimensione "time" (calendario standard), temperature in degC, precipitazione in
mm/giorno; eventuali altre dimensioni (latitude, longitude, site...) sono conservate. Uscita annuale con dimensione "year".

Fonti (formule lette e verificate il 2026-12-07):
- ETCCDI, 27 indici: https://etccdi.pacificclimate.org/list_27_indices.shtml (FD, SU, ID, TR, GSL, TXn, TX10p, TN10p, TX90p, TN90p, WSDI, CSDI,
  DTR, R10mm, SDII, CWD, R95pTOT, R99pTOT). Dettagli implementativi (quantile tipo 8, GSL): pacchetto climdex.pcic
  https://rdrr.io/cran/climdex.pcic/src/R/climdex.r (climdex.quantile = tipo 8 di R, cioe numpy method="median_unbiased";
  GSL: inizio = primo periodo di almeno 6 giorni con Tmedia > 5 degC prima del 1 luglio, fine = giorno prima del primo periodo di almeno 6
  giorni con Tmedia < 5 degC dal 1 luglio; senza inizio GSL = 0, senza fine la stagione termina a fine anno).
- EHF: Nairn e Fawcett 2015, Int. J. Environ. Res. Public Health 12:227, https://pmc.ncbi.nlm.nih.gov/articles/PMC4306859/
  EHI_sig = media(T_i, T_i+1, T_i+2) - T95; EHI_accl = media(T_i, T_i+1, T_i+2) - media(T_i-30 ... T_i-1); EHF = EHI_sig * max(1, EHI_accl)
  (K^2); T = temperatura media giornaliera (DMT), T95 = 95 percentile di DMT su tutti i giorni del periodo di riferimento;
  EHF > 0 = ondata; severa se EHF >= EHF85 (85 percentile degli EHF positivi del periodo di riferimento), estrema se >= 3 x EHF85.
- Ondata Lancet Countdown: giorni consecutivi con Tmin e Tmax entrambe sopra il 95 percentile locale del periodo 1986-2005.
  La durata minima CAMBIA tra i rapporti: almeno 2 giorni (rapporti 2022-2025, https://lancetcountdown.org/wp-content/uploads/2025/10/Indicator-1.1.1_Vulnerable_Data-Download_2025-Lancet-Countdown-Report-1.xlsx)
  e almeno 3 giorni (rapporto 2026, https://data.lancetcountdown.org/data-explorer/1.1.1-heatwave-exposure). Il parametro min_giorni e quindi esplicito
  (predefinito 2, come il catalogo docs/indices_registry.json); LANCET_MIN_GIORNI riporta i due valori.
- Hargreaves-Samani 1985: ET0 = 0.0023 * Ra * (Tmedia + 17.8) * (Tmax - Tmin)^0.5, con Ra in mm/giorno di evaporazione equivalente
  (Ra[MJ m-2 giorno-1] * 0.408); Ra da FAO-56 eq. 21-25 (https://www.fao.org/4/x0490e/x0490e07.htm; Gsc = 0.0820 MJ m-2 min-1,
  dr = 1 + 0.033 cos(2 pi J/365), delta = 0.409 sin(2 pi J/365 - 1.39), ws = arccos(-tan(phi) tan(delta))).
- Indice di aridita UNEP AI = P/PET, classi iperarido < 0.05, arido 0.05-0.20, semiarido 0.20-0.50, subumido secco 0.50-0.65, umido >= 0.65:
  https://www.unccd.int/sites/default/files/2024-12/aridity_report.pdf (AI su periodi di 30 anni).
- Huglin 1978: HI = k * somma_1apr-30set max(((Tmin+Tmax)/2 - 10) + (Tmax - 10))/2, 0), k da 1.02 (40-42 gradi) a 1.06 (48-50 gradi): OIV, risoluzione
  OIV-VITI 423-2012 https://www.oiv.int/public/medias/400/viti-2012-1-en.pdf; k = 1.0 sotto 40 gradi e NaN sopra 50 gradi (convenzione di xclim,
  https://xclim.readthedocs.io/en/stable/apidoc/xclim.indicators.atmos.html; non proposto da Huglin fuori da 40-50 gradi).
- Winkler: gradi-giorno base 10 degC (50 F) dal 1 aprile al 31 ottobre con Tmedia = (Tmax+Tmin)/2 e giorni negativi a zero; regioni I-V con limiti
  2500, 3000, 3500, 4000 gradi-giorno F (Winkler et al. 1974; https://pubs.nmsu.edu/_h/H338/), convertiti qui in degC giorno (1389, 1667, 1944, 2222;
  le tabelle pubblicate arrotondano a 1390, 1670, 1940, 2220).

Scelte e limiti dichiarati (da non presentare come provati):
- Periodo di riferimento `base` per gli indici a percentili (TX10p, TN10p, TX90p, TN90p, WSDI, CSDI, R95pTOT, R99pTOT, EHF, Lancet): ETCCDI usa
  1961-1990 e Lancet 1986-2005, ma i dati EDH partono dal 1990. Regola predefinita (risolvi_base): gli anni dello storico disponibile nei dati di
  input; se sono piu di 30, gli ULTIMI 30 anni dello storico (soglia WMO). Con 30 anni o meno si usa l'intero storico e si avvisa (UserWarning e
  attributi periodo_base_avviso): meno di 30 anni rendono i percentili meno stabili. Override manuale: base=(inizio, fine), oppure inizio e/o
  fine con risolvi_base (se ne manca uno e automatico: fine = ultimo anno dello storico, inizio = max(primo anno, fine - 29)). Il periodo effettivo
  e negli attributi di ogni indice e del Dataset (periodo_base, periodo_base_anni, periodo_base_origine). I risultati non sono confrontabili con
  quelli calcolati su altre basi.
- Percentili di calendario (TX10p, TN10p, TX90p, TN90p, WSDI, CSDI): per ogni giorno del calendario (366 chiavi, 29 febbraio compreso) i campioni sono
  i giorni dell'anno nella finestra centrata di 5 giorni su tutti gli anni di `base`, quantile di tipo 8. Bootstrap di Zhang et al. 2005 per gli anni
  interni alla base: opzione bootstrap=True (predefinito False, edh_indici_clima.frequenza_superamento), solo per TX10p, TN10p, TX90p, TN90p e solo
  per la serie che definisce le soglie (lo storico); senza bootstrap per quegli anni la frequenza e leggermente distorta. WSDI, CSDI, R95pTOT,
  R99pTOT, EHF e Lancet restano senza bootstrap.
- Indici mensili (medie e totali mensili, TXx, TNx, TXn, TNn, DTR, Rx1day, Rx5day e percentuali ETCCDI per mese): edh_indici_clima.indici_mensili,
  in ind_h_mensili / ind_f_mensili di indici_nuovi_da_clim; le sequenze (WSDI, CSDI, CWD, ondate) sono tagliate ai confini d'anno.
- BIO1-BIO19, De Martonne, Lang, Emberger e precipitazione stagionale (famiglie bioclima, aridita_classica, stagioni): edh_indici_clima,
  con fonti e limiti nel suo docstring; classi e regime pluviometrico sulla climatologia mensile della finestra (edh_indici_clima.indici_climatologia).
- GSL solo emisfero Nord. Huglin e Winkler solo emisfero Nord (la stagione dell'emisfero Sud non e implementata).
- Percentile Lancet: per impostazione sopra tutti i giorni della base (per_giorno_cal=False); la fonte dice solo "95 percentile del clima locale":
  la scelta tra percentile annuale e di calendario NON e verificata. EHF: DMT = (Tmax del giorno + Tmin del giorno dopo)/2 (modo "max_poi_min",
  coerente col giorno di osservazione delle 9:00 del lavoro originale) oppure media delle 24 ore (modo "oraria"): la scelta cambia i risultati.
- Aridita annuale = P/PET dello stesso anno; la classe UNEP va assegnata sulla media di una finestra (classe_aridita(media)).
- SPI, SPEI (famiglia "siccita", edh_siccita): scale 1, 3, 6 e 12 mesi; parametri stimati per mese del calendario sul periodo di base (rif_anni = base) e applicati
  anche al futuro; ET0 di Hargreaves-Samani (come et0_hargreaves); sotto i 30 anni di riferimento avviso, sotto i 10 NaN. Metodo, ripiego e limiti nel docstring di edh_siccita.
- FWI canadese (famiglia "fwi", edh_fwi): richiede i dati ORARI (T, UR, vento a 10 m, pioggia sulle 24 ore a mezzogiorno locale), quindi e calcolato solo da
  indici_nuovi_da_clim (non da calcola_indici_nuovi, che riceve serie giornaliere) e non per le coppie con correzione di quota. Stagione, valori iniziali e limiti in edh_fwi.
Non implementati in questo modulo: la Penman-Monteith FAO-56 come ET0 dello SPEI.
"""
import datetime
import warnings

import numpy as np
import pandas as pd
import xarray as xr
import edh_registro_indici as _REG
import edh_indici_clima as _CL   # indici bioclimatici e mensili (sviluppo_indici)
import edh_siccita as _SIC   # SPI e SPEI (sviluppo_fasi_bc)
import edh_fwi as _FWI   # FWI canadese (sviluppo_fasi_bc)

LANCET_MIN_GIORNI = {"2022-2025": 2, "2026": 3}
QUANTILE_METODO = "median_unbiased"   # tipo 8 di Hyndman e Fan = climdex.quantile
FINESTRA_GIORNI = 5                   # ETCCDI: finestra centrata di 5 giorni
SPELL_MIN = 6                         # ETCCDI WSDI/CSDI/GSL
GSL_SOGLIA = 5.0
GDD_BASE = 10.0
WINKLER_F = (2500.0, 3000.0, 3500.0, 4000.0)
WINKLER_LIMITI = tuple(v / 1.8 for v in WINKLER_F)   # degC giorno: 1388.9, 1666.7, 1944.4, 2222.2
UNEP_LIMITI = (0.05, 0.20, 0.50, 0.65)
CLASSI_ARIDITA = ("iperarido", "arido", "semiarido", "subumido secco", "umido")
GSC = 0.0820   # MJ m-2 min-1

ETICHETTE = {
    "ID": "Giorni di ghiaccio (Tmax < 0 °C)",
    "GSL": "Lunghezza della stagione di crescita (ETCCDI, Tmedia > 5 °C)",
    "TXn": "Temperatura massima più bassa (minimo annuo di Tmax)",
    "TX10p": "Giorni freddi (% giorni con Tmax sotto il 10° percentile di calendario)",
    "TN10p": "Notti fredde (% giorni con Tmin sotto il 10° percentile di calendario)",
    "TX90p": "Giorni caldi (% giorni con Tmax sopra il 90° percentile di calendario)",
    "TN90p": "Notti calde (% giorni con Tmin sopra il 90° percentile di calendario)",
    "WSDI": "Durata dei periodi caldi (giorni in sequenze di almeno 6 con Tmax sopra il 90° percentile)",
    "CSDI": "Durata dei periodi freddi (giorni in sequenze di almeno 6 con Tmin sotto il 10° percentile)",
    "DTR": "Escursione termica giornaliera media (Tmax − Tmin)",
    "R10mm": "Giorni con precipitazione di almeno 10 mm",
    "SDII": "Intensità media della precipitazione nei giorni piovosi (SDII)",
    "CWD": "Periodo piovoso massimo (giorni consecutivi con almeno 1 mm)",
    "R95pTOT": "Precipitazione nei giorni molto piovosi (sopra il 95° percentile dei giorni piovosi)",
    "R99pTOT": "Precipitazione nei giorni estremamente piovosi (sopra il 99° percentile dei giorni piovosi)",
    "EHF_max": "Indice di ondata di calore EHF: valore massimo annuo",
    "EHF_giorni": "Giorni in ondata di calore secondo l'EHF (EHF > 0)",
    "EHF_severi": "Periodi di 3 giorni con ondata di calore severa (EHF ≥ EHF85)",
    "EHF_estremi": "Periodi di 3 giorni con ondata di calore estrema (EHF ≥ 3 × EHF85)",
    "lancet_giorni": "Giorni di ondata di calore (definizione Lancet Countdown: Tmin e Tmax sopra il 95° percentile)",
    "lancet_eventi": "Ondate di calore (definizione Lancet Countdown): numero di eventi",
    "et0_hargreaves": "Evapotraspirazione di riferimento annua (Hargreaves-Samani)",
    "aridity_index": "Indice di aridità annuale (precipitazione / evapotraspirazione potenziale)",
    "cwb": "Bilancio idrico climatico annuo (precipitazione − evapotraspirazione potenziale)",
    "GDD_winkler": "Gradi-giorno di crescita Winkler (base 10 °C, aprile-ottobre)",
    "winkler_class": "Regione Winkler (1 = I, molto fresca; 5 = V, molto calda)",
    "huglin": "Indice eliotermico di Huglin (aprile-settembre)",
}
NOMI_BREVI = {
    "ID": "ID: giorni di ghiaccio", "GSL": "GSL: stagione di crescita", "TXn": "TXn: Tmax più bassa", "TX10p": "TX10p: giorni freddi", "TN10p": "TN10p: notti fredde",
    "TX90p": "TX90p: giorni caldi", "TN90p": "TN90p: notti calde", "WSDI": "WSDI: durata dei periodi caldi", "CSDI": "CSDI: durata dei periodi freddi",
    "DTR": "DTR: escursione termica giornaliera", "R10mm": "R10mm: giorni con almeno 10 mm", "SDII": "SDII: intensità nei giorni piovosi", "CWD": "CWD: periodo piovoso massimo",
    "R95pTOT": "R95pTOT: pioggia nei giorni molto piovosi", "R99pTOT": "R99pTOT: pioggia nei giorni estremamente piovosi", "EHF_max": "EHF: valore massimo annuo",
    "EHF_giorni": "EHF: giorni in ondata di calore", "EHF_severi": "EHF: periodi con ondata severa", "EHF_estremi": "EHF: periodi con ondata estrema",
    "lancet_giorni": "Lancet: giorni di ondata di calore", "lancet_eventi": "Lancet: ondate di calore (eventi)", "et0_hargreaves": "ET0 di Hargreaves-Samani",
    "aridity_index": "Indice di aridità (P/ET0)", "cwb": "Bilancio idrico climatico (P − ET0)", "GDD_winkler": "Gradi-giorno di Winkler", "winkler_class": "Regione Winkler",
    "huglin": "Indice di Huglin",
}
UNITA = {
    "ID": "giorni/anno", "GSL": "giorni/anno", "TXn": "degC", "TX10p": "%", "TN10p": "%", "TX90p": "%", "TN90p": "%",
    "WSDI": "giorni/anno", "CSDI": "giorni/anno", "DTR": "degC", "R10mm": "giorni/anno", "SDII": "mm/giorno", "CWD": "giorni",
    "R95pTOT": "mm", "R99pTOT": "mm", "EHF_max": "degC2", "EHF_giorni": "giorni/anno", "EHF_severi": "giorni/anno",
    "EHF_estremi": "giorni/anno", "lancet_giorni": "giorni/anno", "lancet_eventi": "eventi/anno", "et0_hargreaves": "mm",
    "aridity_index": "", "cwb": "mm", "GDD_winkler": "degC giorno", "winkler_class": "", "huglin": "degC giorno",
}
DESCRIZIONI = {
    "ID": "Numero di giorni con temperatura massima inferiore a 0 °C (ETCCDI).",
    "GSL": "Giorni tra il primo periodo di almeno 6 giorni con temperatura media sopra 5 °C e il primo periodo di almeno 6 giorni sotto 5 °C dopo il 1 luglio (ETCCDI, emisfero Nord).",
    "TXn": "Valore minimo annuo della temperatura massima giornaliera.",
    "TX10p": "Percentuale di giorni con Tmax sotto il 10° percentile del giorno di calendario nel periodo di riferimento (finestra di 5 giorni).",
    "TN10p": "Percentuale di giorni con Tmin sotto il 10° percentile del giorno di calendario nel periodo di riferimento (finestra di 5 giorni).",
    "TX90p": "Percentuale di giorni con Tmax sopra il 90° percentile del giorno di calendario nel periodo di riferimento (finestra di 5 giorni).",
    "TN90p": "Percentuale di giorni con Tmin sopra il 90° percentile del giorno di calendario nel periodo di riferimento (finestra di 5 giorni).",
    "WSDI": "Numero annuo di giorni in sequenze di almeno 6 giorni consecutivi con Tmax sopra il 90° percentile di calendario.",
    "CSDI": "Numero annuo di giorni in sequenze di almeno 6 giorni consecutivi con Tmin sotto il 10° percentile di calendario.",
    "DTR": "Media annua della differenza tra temperatura massima e minima giornaliere.",
    "R10mm": "Numero di giorni con precipitazione di almeno 10 mm.",
    "SDII": "Somma delle precipitazioni dei giorni piovosi (almeno 1 mm) divisa per il numero di giorni piovosi.",
    "CWD": "Massimo numero di giorni consecutivi con precipitazione di almeno 1 mm.",
    "R95pTOT": "Somma annua delle precipitazioni giornaliere sopra il 95° percentile dei giorni piovosi del periodo di riferimento.",
    "R99pTOT": "Somma annua delle precipitazioni giornaliere sopra il 99° percentile dei giorni piovosi del periodo di riferimento.",
    "EHF_max": "Massimo annuo dell'Excess Heat Factor (Nairn e Fawcett 2015), in °C al quadrato.",
    "EHF_giorni": "Giorni compresi in almeno un periodo di 3 giorni con EHF positivo.",
    "EHF_severi": "Numero di periodi di 3 giorni con EHF pari o superiore all'85° percentile degli EHF positivi del periodo di riferimento.",
    "EHF_estremi": "Numero di periodi di 3 giorni con EHF pari o superiore a 3 volte l'85° percentile degli EHF positivi.",
    "lancet_giorni": "Giorni in sequenze di almeno 2 o 3 giorni consecutivi (durata minima impostabile) con Tmin e Tmax entrambe sopra il 95° percentile del periodo di riferimento.",
    "lancet_eventi": "Numero di sequenze di almeno 2 o 3 giorni consecutivi (durata minima impostabile) con Tmin e Tmax sopra il 95° percentile.",
    "et0_hargreaves": "Somma annua dell'evapotraspirazione di riferimento di Hargreaves-Samani (solo temperature e latitudine).",
    "aridity_index": "Precipitazione annua divisa per l'evapotraspirazione potenziale annua (classi UNEP su medie di 30 anni).",
    "cwb": "Precipitazione annua meno evapotraspirazione potenziale annua.",
    "GDD_winkler": "Somma dei gradi-giorno sopra 10 °C da aprile a ottobre con Tmedia = (Tmax + Tmin)/2.",
    "winkler_class": "Regione Winkler da 1 (I) a 5 (V) sui gradi-giorno dell'anno.",
    "huglin": "Somma da aprile a settembre di [(Tmedia − 10) + (Tmax − 10)]/2 (valori negativi a zero) per il coefficiente di latitudine k.",
}
# indici bioclimatici e mensili (sviluppo_indici)
ETICHETTE.update(_CL.ETICHETTE)
NOMI_BREVI.update(_CL.NOMI_BREVI)
UNITA.update(_CL.UNITA)
DESCRIZIONI.update(_CL.DESCRIZIONI)
# SPI, SPEI e FWI (sviluppo_fasi_bc)
for _m in (_SIC, _FWI):
    ETICHETTE.update(_m.ETICHETTE)
    NOMI_BREVI.update(_m.NOMI_BREVI)
    UNITA.update(_m.UNITA)
    DESCRIZIONI.update(_m.DESCRIZIONI)
FAMIGLIE_PREDEFINITE = ("etccdi", "ehf", "lancet", "et0", "vite") + _CL.FAMIGLIE + ("siccita",)   # famiglie calcolabili da serie giornaliere
FAMIGLIE_ORARIE = ("fwi",)   # famiglie che richiedono i dati orari (solo indici_nuovi_da_clim)
PERCENTILE_BASE = ("TX10p", "TN10p", "TX90p", "TN90p", "WSDI", "CSDI", "R95pTOT", "R99pTOT", "EHF_severi", "EHF_estremi",
                   "EHF_giorni", "EHF_max", "lancet_giorni", "lancet_eventi")


# --------------------------------------------------------------------------------------------------------------------
# Utilita
# --------------------------------------------------------------------------------------------------------------------
CALENDARI_STANDARD = ("standard", "gregorian", "proleptic_gregorian")
CALENDARI_365 = ("noleap", "365_day")
CALENDARI_SUPPORTATI = CALENDARI_STANDARD + CALENDARI_365 + ("360_day",)


def _e_cftime(time):
    v = np.asarray(getattr(time, "values", time))
    return v.dtype == object and v.size > 0


def calendario_di(time):
    """Nome CF del calendario dell'asse temporale: 'proleptic_gregorian' per i datetime64 di numpy/pandas, altrimenti quello degli oggetti cftime.
    Errore se il calendario non e tra CALENDARI_SUPPORTATI (standard, gregorian, proleptic_gregorian, noleap, 365_day, 360_day): nessuna conversione implicita."""
    if not _e_cftime(time):
        return "proleptic_gregorian"
    cal = xr.CFTimeIndex(np.asarray(getattr(time, "values", time))).calendar
    if cal not in CALENDARI_SUPPORTATI:
        raise ValueError(f"calendario '{cal}' non supportato (ammessi: {', '.join(CALENDARI_SUPPORTATI)}); nessuna conversione e applicata")
    return cal


def _componenti(time):
    """(anno, mese, giorno, giorno dell'anno, calendario) come array interi, per datetime64 e per cftime."""
    cal = calendario_di(time)
    v = np.asarray(getattr(time, "values", time))
    t = xr.CFTimeIndex(v) if _e_cftime(time) else pd.DatetimeIndex(v)
    return (np.asarray(t.year), np.asarray(t.month), np.asarray(t.day), np.asarray(t.dayofyear if _e_cftime(time) else t.day_of_year), cal)


def giorni_nell_anno(calendario, anno):
    """Numero di giorni dell'anno nel calendario CF (360_day: 360; noleap: 365; gregoriani: 365 o 366)."""
    if calendario == "360_day":
        return 360
    if calendario in CALENDARI_365:
        return 365
    if calendario in CALENDARI_STANDARD:
        return 366 if (anno % 4 == 0 and (anno % 100 != 0 or anno % 400 == 0)) else 365
    raise ValueError(f"calendario '{calendario}' non supportato")


def controlla_giornaliero(x, nome="serie"):
    """Errore se x non ha dimensione 'time' giornaliera, ordinata e contigua (nessun buco), in un calendario supportato."""
    if "time" not in x.dims:
        raise ValueError(f"{nome}: manca la dimensione 'time'")
    if x.sizes["time"] < 2:
        raise ValueError(f"{nome}: serie troppo corta")
    if _e_cftime(x["time"]):
        calendario_di(x["time"])
        v = np.asarray(x["time"].values)
        if not all((b - a) == datetime.timedelta(days=1) for a, b in zip(v[:-1], v[1:])):
            raise ValueError(f"{nome}: la serie deve essere giornaliera, ordinata e contigua (senza buchi ne duplicati)")
        if any((d.hour, d.minute, d.second) != (0, 0, 0) for d in v):
            raise ValueError(f"{nome}: gli istanti devono essere a mezzanotte (valori giornalieri)")
        return x
    t = pd.DatetimeIndex(x["time"].values)
    if not (np.diff(t.values) == np.timedelta64(1, "D")).all():
        raise ValueError(f"{nome}: la serie deve essere giornaliera, ordinata e contigua (senza buchi ne duplicati)")
    if (t != t.normalize()).any():
        raise ValueError(f"{nome}: gli istanti devono essere a mezzanotte (valori giornalieri)")
    return x


def giorno_calendario(time):
    """Chiave 1..366 del giorno di calendario. Calendari gregoriani: il 29 febbraio e 60, il 1 marzo e sempre 61 (anche negli anni non bisestili).
    noleap/365_day: giorno dell'anno con il 1 marzo = 61 (la chiave 60 non esiste). 360_day: (mese - 1) * 30 + giorno (1..360).
    Le chiavi hanno senso solo dentro lo stesso calendario: soglie e serie con calendari diversi non si combinano (nessuna interpolazione)."""
    anno, mese, giorno, doy, cal = _componenti(time)
    if cal == "360_day":
        return ((mese - 1) * 30 + giorno).astype(int)
    if cal in CALENDARI_365:
        return (doy + (mese > 2)).astype(int)
    bis = np.array([giorni_nell_anno(cal, int(a)) == 366 for a in anno])
    return (doy + ((~bis) & (mese > 2))).astype(int)


def _anni(x):
    return np.unique(_componenti(x["time"])[0])


def _per_anno(f, *serie):
    """Applica f ai dati di ciascun anno solare (stessi anni in tutte le serie) e unisce con dimensione 'year'."""
    anno = _componenti(serie[0]["time"])[0]
    out = []
    for y in np.unique(anno):
        idx = np.where(anno == y)[0]
        out.append(f(*[s.isel(time=idx) for s in serie]))
    return xr.concat(out, dim=pd.Index(np.unique(anno), name="year"))


def _anni_con_dati(*serie):
    """DataArray 'year' (e altre dimensioni): True dove OGNI serie ha almeno un valore non mancante nell'anno. Un anno senza dati non vale zero:
    i conteggi e le somme dei giorni sono mascherati con questo (NaN), come richiesto dalla revisione (AC-08)."""
    def f(*a):
        ok = a[0].notnull().any("time")
        for x in a[1:]:
            ok = ok & x.notnull().any("time")
        return ok
    return _per_anno(f, *serie)


def _array(x):
    """(valori con time in prima posizione, nomi delle dimensioni, coordinate senza time)."""
    x = x.transpose("time", ...)
    return x.values, x.dims[1:], {k: v for k, v in x.coords.items() if k != "time" and "time" not in v.dims}


def _da(valori, dims, coords):
    return xr.DataArray(valori, dims=dims, coords={k: v for k, v in coords.items() if set(v.dims) <= set(dims)})


def _scarta_quantile(x):
    return x.drop_vars("quantile") if "quantile" in x.coords else x


def conta_sequenze(mask, n):
    """mask: DataArray booleano giornaliero di UN anno. Ritorna (giorni in sequenze >= n, numero di sequenze >= n, lunghezza massima)."""
    a, dims, coords = _array(mask)
    a = a.astype(bool)
    cur = np.zeros(a.shape[1:], dtype=int)
    tot = np.zeros_like(cur)
    ev = np.zeros_like(cur)
    mx = np.zeros_like(cur)
    for m in a:
        fine = (~m) & (cur >= n)
        tot += np.where(fine, cur, 0)
        ev += fine
        mx = np.maximum(mx, cur)
        cur = np.where(m, cur + 1, 0)
    fine = cur >= n
    tot += np.where(fine, cur, 0)
    ev += fine
    mx = np.maximum(mx, cur)
    return _da(tot, dims, coords), _da(ev, dims, coords), _da(mx, dims, coords)


ATTRIBUZIONI_SEQUENZE = ("inizio", "giorni")


def conta_sequenze_continue(mask, n, attribuzione="inizio"):
    """Sequenze di almeno n giorni veri su una serie CONTINUA (piu anni) che possono attraversare il 31 dicembre: (giorni, eventi, lunghezza massima)
    con dimensione 'year'. mask: DataArray booleano giornaliero e contiguo (nessuna interpolazione). Regola di attribuzione esplicita:
    - 'inizio': ogni sequenza (con la sua lunghezza intera) appartiene all'anno del suo primo giorno: giorni, evento e lunghezza vanno a quell'anno;
    - 'giorni': ogni giorno della sequenza conta nell'anno in cui cade; evento e lunghezza intera vanno all'anno d'inizio.
    Il taglio a fine anno di conta_sequenze (usato di default da wsdi, csdi e ondata_lancet) NON e applicato. Le sequenze che toccano il primo o l'ultimo
    giorno della serie sono troncate dalla serie stessa: l'anno iniziale e quello finale vanno letti con questa cautela."""
    if attribuzione not in ATTRIBUZIONI_SEQUENZE:
        raise ValueError(f"attribuzione sconosciuta: {attribuzione!r} (ammesse: {ATTRIBUZIONI_SEQUENZE})")
    controlla_giornaliero(mask, "mask")
    a, dims, coords = _array(mask)
    a = a.astype(bool)
    nt = a.shape[0]
    anno = _componenti(mask["time"])[0]
    avanti = np.zeros(a.shape, dtype=int)
    cur = np.zeros(a.shape[1:], dtype=int)
    for i in range(nt):
        cur = np.where(a[i], cur + 1, 0)
        avanti[i] = cur
    indietro = np.zeros(a.shape, dtype=int)
    cur = np.zeros(a.shape[1:], dtype=int)
    for i in range(nt - 1, -1, -1):
        cur = np.where(a[i], cur + 1, 0)
        indietro[i] = cur
    totale = np.where(a, avanti + indietro - 1, 0)
    valida = totale >= n
    inizio = valida & (avanti == 1)
    anni = np.unique(anno)
    giorni = np.zeros((len(anni),) + a.shape[1:])
    eventi = np.zeros_like(giorni)
    massimo = np.zeros_like(giorni)
    for k, y in enumerate(anni):
        m = anno == y
        eventi[k] = inizio[m].sum(axis=0)
        massimo[k] = np.where(inizio[m], totale[m], 0).max(axis=0)
        giorni[k] = np.where(inizio[m], totale[m], 0).sum(axis=0) if attribuzione == "inizio" else valida[m].sum(axis=0)
    cd = {k: v for k, v in coords.items() if set(v.dims) <= set(dims)}
    out = []
    for v in (giorni, eventi, massimo):
        out.append(xr.DataArray(v, dims=("year",) + tuple(dims), coords={"year": anni, **cd}))
    return tuple(out)


# --------------------------------------------------------------------------------------------------------------------
# Periodo di base dinamico
# --------------------------------------------------------------------------------------------------------------------
BASE_ANNI_RACCOMANDATI = 30           # WMO: 30 anni per un periodo di riferimento climatico


def risolvi_base(anni, inizio=None, fine=None, avvisa=True):
    """Periodo di base per gli indici a percentili, in funzione degli anni dello storico disponibile (`anni`: iterabile di anni).
    Regola automatica: ultimi 30 anni dello storico se questo ha piu di 30 anni, altrimenti l'intero storico. Override: `inizio` e/o `fine`
    (None = automatico per quel limite: fine = ultimo anno, inizio = max(primo anno, fine - 29)). I limiti devono cadere nello storico.
    Ritorna dict(base=(inizio, fine), n_anni (anni presenti nei dati), origine ('automatico' o 'manuale'), storico=(primo, ultimo), avviso (str o '')).
    Con meno di 30 anni emette un UserWarning (se avvisa)."""
    a = sorted({int(x) for x in anni})
    if not a:
        raise ValueError("serie storica senza anni: impossibile scegliere il periodo di base")
    a0, a1 = a[0], a[-1]
    manuale = inizio is not None or fine is not None
    f = a1 if fine is None else int(fine)
    i = max(a0, f - BASE_ANNI_RACCOMANDATI + 1) if inizio is None else int(inizio)
    if i > f:
        raise ValueError(f"periodo di base non valido: inizio {i} dopo fine {f}")
    if i < a0 or f > a1:
        raise ValueError(f"il periodo di base {i}-{f} non e contenuto nello storico disponibile ({a0}-{a1})")
    n = sum(1 for x in a if i <= x <= f)
    return _info_base((i, f), n, "manuale" if manuale else "automatico", (a0, a1), avvisa)


def _info_base(base, n, origine, storico, avvisa=True):
    avviso = ""
    if n < BASE_ANNI_RACCOMANDATI:
        avviso = (f"periodo di base {base[0]}-{base[1]} di {n} anni: meno dei {BASE_ANNI_RACCOMANDATI} raccomandati dal WMO; "
                  "i percentili sono meno stabili e i risultati non sono confrontabili con basi diverse")
        if avvisa:
            warnings.warn(avviso, UserWarning, stacklevel=3)
    return {"base": (int(base[0]), int(base[1])), "n_anni": int(n), "origine": origine, "storico": (int(storico[0]), int(storico[1])), "avviso": avviso}


def impronta_base(x, base):
    """Identita della base dei percentili: SHA-256 (prime 16 cifre) di periodo, calendario e valori della serie `x` negli anni `base`. Se si estende o si
    cambia il dataset e i dati della base differiscono, l'impronta cambia: la base non cambia in silenzio (vedi avvisa_se_base_cambiata)."""
    import hashlib
    r = _sel_base(x, base)
    h = hashlib.sha256()
    h.update(f"{base[0]}-{base[1]}|{calendario_di(x['time'])}|".encode())
    h.update(np.ascontiguousarray(np.nan_to_num(r.transpose("time", ...).values.astype("float64"), nan=-9999.0)).tobytes())
    return h.hexdigest()[:16]


def avvisa_se_base_cambiata(attrs_prima, attrs_dopo):
    """Confronta gli attributi di due Dataset di indici (periodo_base e periodo_base_impronta): se differiscono emette un UserWarning e ritorna True.
    Serve a non confrontare senza accorgersene risultati con basi diverse."""
    cambiato = [k for k in ("periodo_base", "periodo_base_impronta") if attrs_prima.get(k) != attrs_dopo.get(k)]
    if cambiato:
        warnings.warn(f"la base dei percentili e cambiata ({', '.join(cambiato)}): {attrs_prima.get('periodo_base')} -> {attrs_dopo.get('periodo_base')}", UserWarning, stacklevel=2)
    return bool(cambiato)


# --------------------------------------------------------------------------------------------------------------------
# Percentili di calendario e soglie
# --------------------------------------------------------------------------------------------------------------------
def _sel_base(x, base):
    y0, y1 = base
    anno = _componenti(x["time"])[0]
    r = x.isel(time=np.where((anno >= y0) & (anno <= y1))[0])
    if r.sizes["time"] == 0:
        raise ValueError(f"il periodo di riferimento {base} non e contenuto nella serie")
    anni = _anni(r)
    if anni[0] > y0 or anni[-1] < y1:
        raise ValueError(f"il periodo di riferimento {base} non e completamente contenuto nella serie ({anni[0]}-{anni[-1]})")
    return r


def soglie_percentile(x, base, q, finestra=FINESTRA_GIORNI, rif=None):
    """Percentile q (0-1) per ciascun giorno di calendario (dimensione 'giorno_cal', 1..366), calcolato sugli anni `base` (inizio, fine)
    con finestra centrata di `finestra` giorni (ETCCDI: 5) sulla serie `rif` (predefinita x). Quantile di tipo 8. Se la base non
    contiene anni bisestili il 29 febbraio usa la media delle soglie del 28 febbraio e del 1 marzo."""
    r = x if rif is None else rif
    controlla_giornaliero(r, "serie di riferimento")
    if calendario_di(r["time"]) != calendario_di(x["time"]):
        raise ValueError(f"calendari diversi tra serie ({calendario_di(x['time'])}) e riferimento ({calendario_di(r['time'])}): nessuna conversione implicita")
    _sel_base(r, base)
    a, dims, coords = _array(r)
    h = finestra // 2
    n = a.shape[0]
    chiavi_tutte = giorno_calendario(r["time"].values)
    anno = _componenti(r["time"])[0]
    in_base = (anno >= base[0]) & (anno <= base[1])
    out = np.full((366,) + a.shape[1:], np.nan)
    shifts = []
    a_base = np.where(in_base.reshape((-1,) + (1,) * (a.ndim - 1)), a.astype(float), np.nan)   # solo i giorni della base: la finestra non pesca fuori (ne dal futuro ne dal passato)
    for o in range(-h, h + 1):
        s = np.full_like(a, np.nan, dtype=float)
        if o < 0:
            s[-o:] = a_base[:n + o]
        elif o > 0:
            s[:n - o] = a_base[o:]
        else:
            s = a_base.copy()
        shifts.append(s)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)
        for k in range(1, 367):
            idx = np.where(in_base & (chiavi_tutte == k))[0]
            if idx.size == 0:
                continue
            campioni = np.concatenate([s[idx] for s in shifts], axis=0)
            out[k - 1] = np.nanquantile(campioni, q, axis=0, method=QUANTILE_METODO)
    if calendario_di(r["time"]) in CALENDARI_STANDARD and np.isnan(out[59]).all() and not np.isnan(out[58]).all():
        out[59] = (out[58] + out[60]) / 2
    res = xr.DataArray(out, dims=("giorno_cal",) + tuple(dims), coords={"giorno_cal": np.arange(1, 367), **{k: v for k, v in coords.items()
                                                                                                           if set(v.dims) <= set(dims)}})
    res.attrs.update(percentile=q, periodo_base=f"{base[0]}-{base[1]}", finestra_giorni=finestra, metodo_quantile=QUANTILE_METODO)
    return res


def soglia_su_tempo(soglie, time):
    """Porta le soglie per giorno di calendario sull'asse temporale `time`."""
    key = giorno_calendario(time)
    r = soglie.isel(giorno_cal=xr.DataArray(key - 1, dims="time"))
    r = r.drop_vars("giorno_cal")
    return r.assign_coords(time=time)


def _percento(x, soglie, op):
    thr = soglia_su_tempo(soglie, x["time"])
    ok = x.notnull() & thr.notnull()
    cond = (x > thr) if op == ">" else (x < thr)

    def f(c, o):
        return (100.0 * c.where(o).sum("time") / o.sum("time")).where(o.sum("time") > 0)
    return _per_anno(f, cond.astype(float), ok.astype(float))


def _percentile_temp(x, base, q, rif):
    return soglie_percentile(x, base, q, rif=rif)


def _attr_base(da, base, nome, unita):
    da.attrs.update(long_name=nome, units=unita, periodo_base=f"{base[0]}-{base[1]}")
    return da


def tx90p(tx, base, rif=None):
    """Percentuale annua di giorni con Tmax > 90 percentile di calendario della base (ETCCDI TX90p, senza bootstrap)."""
    controlla_giornaliero(tx, "tx")
    return _attr_base(_percento(tx, _percentile_temp(tx, base, 0.9, rif), ">"), base, "TX90p", "%")


def tn90p(tn, base, rif=None):
    controlla_giornaliero(tn, "tn")
    return _attr_base(_percento(tn, _percentile_temp(tn, base, 0.9, rif), ">"), base, "TN90p", "%")


def tx10p(tx, base, rif=None):
    controlla_giornaliero(tx, "tx")
    return _attr_base(_percento(tx, _percentile_temp(tx, base, 0.1, rif), "<"), base, "TX10p", "%")


def tn10p(tn, base, rif=None):
    controlla_giornaliero(tn, "tn")
    return _attr_base(_percento(tn, _percentile_temp(tn, base, 0.1, rif), "<"), base, "TN10p", "%")


def wsdi(tx, base, rif=None, min_giorni=SPELL_MIN, attribuzione=None):
    """WSDI: giorni annui in sequenze di almeno `min_giorni` (6) giorni con Tmax > 90 percentile di calendario.
    attribuzione=None (predefinito): sequenze tagliate al 31 dicembre; 'inizio' o 'giorni': serie continua con regola esplicita (conta_sequenze_continue)."""
    controlla_giornaliero(tx, "tx")
    thr = soglia_su_tempo(_percentile_temp(tx, base, 0.9, rif), tx["time"])
    if attribuzione is None:
        r = _per_anno(lambda m: conta_sequenze(m, min_giorni)[0], (tx > thr)).where(_anni_con_dati(tx))
    else:
        r = conta_sequenze_continue(tx > thr, min_giorni, attribuzione)[0].where(_anni_con_dati(tx))
    return _attr_base(r, base, "WSDI", "giorni/anno")


def csdi(tn, base, rif=None, min_giorni=SPELL_MIN, attribuzione=None):
    """CSDI: giorni annui in sequenze di almeno `min_giorni` (6) giorni con Tmin < 10 percentile di calendario. attribuzione come in wsdi."""
    controlla_giornaliero(tn, "tn")
    thr = soglia_su_tempo(_percentile_temp(tn, base, 0.1, rif), tn["time"])
    if attribuzione is None:
        r = _per_anno(lambda m: conta_sequenze(m, min_giorni)[0], (tn < thr)).where(_anni_con_dati(tn))
    else:
        r = conta_sequenze_continue(tn < thr, min_giorni, attribuzione)[0].where(_anni_con_dati(tn))
    return _attr_base(r, base, "CSDI", "giorni/anno")


# --------------------------------------------------------------------------------------------------------------------
# ETCCDI senza percentili
# --------------------------------------------------------------------------------------------------------------------
def _conta(mask):
    return _per_anno(lambda m: m.sum("time"), mask.astype(float))


def id_giorni(tx):
    """ID: giorni con Tmax < 0 degC."""
    return _conta(tx < 0.0).where(_anni_con_dati(tx)).rename("ID")


def txn(tx):
    """TXn annuo: minimo della Tmax giornaliera."""
    return _per_anno(lambda a: a.min("time"), tx).rename("TXn")


def dtr(tx, tn):
    """DTR annuo: media di (Tmax - Tmin) giornalieri."""
    return _per_anno(lambda d: d.mean("time"), tx - tn).rename("DTR")


def r10mm(rr):
    """R10mm: giorni con RR >= 10 mm."""
    return _conta(rr >= 10.0).where(_per_anno(lambda a: a.notnull().sum("time") > 0, rr)).rename("R10mm")


def sdii(rr, giorno_umido=1.0):
    """SDII: somma di RR nei giorni umidi (RR >= 1 mm) divisa per il numero di giorni umidi; NaN se non ce ne sono."""
    def f(a):
        w = a >= giorno_umido
        n = w.sum("time")
        return (a.where(w).sum("time") / n).where(n > 0)
    return _per_anno(f, rr).rename("SDII")


def cwd(rr, giorno_umido=1.0):
    """CWD: massimo numero di giorni consecutivi con RR >= 1 mm (sequenze tagliate a fine anno)."""
    return _per_anno(lambda a: conta_sequenze(a >= giorno_umido, 1)[2], rr).where(_anni_con_dati(rr)).rename("CWD")


def _r_percentile_tot(rr, base, q, rif, giorno_umido=1.0):
    controlla_giornaliero(rr, "rr")
    r = rr if rif is None else rif
    controlla_giornaliero(r, "serie di riferimento")
    rb = _sel_base(r, base)
    umidi = rb.where(rb >= giorno_umido)
    soglia = _scarta_quantile(umidi.quantile(q, dim="time", method=QUANTILE_METODO, skipna=True))
    res = _per_anno(lambda a: a.where(a > soglia).sum("time").where(a.notnull().sum("time") > 0), rr)
    return res.assign_attrs(soglia_percentile=q, periodo_base=f"{base[0]}-{base[1]}", units="mm")


def r95ptot(rr, base, rif=None):
    """R95pTOT: somma annua di RR sopra il 95 percentile dei giorni umidi (RR >= 1 mm) della base."""
    return _r_percentile_tot(rr, base, 0.95, rif).rename("R95pTOT")


def r99ptot(rr, base, rif=None):
    """R99pTOT: come R95pTOT con il 99 percentile."""
    return _r_percentile_tot(rr, base, 0.99, rif).rename("R99pTOT")


def gsl(tg, soglia=GSL_SOGLIA, min_giorni=SPELL_MIN):
    """GSL ETCCDI (emisfero Nord) su Tmedia giornaliera `tg`. Vedi la docstring del modulo per le regole di inizio e fine."""
    def f(g):
        a, dims, coords = _array(g)
        mesi = _componenti(g["time"])[1]
        n = a.shape[0]
        sel = np.where(mesi == 7)[0]
        if sel.size == 0:
            return _da(np.full(a.shape[1:], np.nan), dims, coords)
        mid = int(sel[0])
        inizio = np.full(a.shape[1:], -1)
        cur = np.zeros(a.shape[1:], dtype=int)
        for t in range(mid):
            cur = np.where(a[t] > soglia, cur + 1, 0)
            inizio = np.where((inizio < 0) & (cur >= min_giorni), t - min_giorni + 1, inizio)
        fine = np.full(a.shape[1:], n - 1)
        trovata = np.zeros(a.shape[1:], dtype=bool)
        cur = np.zeros(a.shape[1:], dtype=int)
        for t in range(mid, n):
            cur = np.where(a[t] < soglia, cur + 1, 0)
            nuova = (~trovata) & (cur >= min_giorni)
            fine = np.where(nuova, t - min_giorni, fine)   # giorno prima dell'inizio della sequenza fredda
            trovata |= nuova
        durata = np.where(inizio < 0, 0, fine - inizio + 1).astype(float)
        durata[np.isnan(a).all(axis=0)] = np.nan
        return _da(durata, dims, coords)
    return _per_anno(f, tg).rename("GSL")


# --------------------------------------------------------------------------------------------------------------------
# EHF
# --------------------------------------------------------------------------------------------------------------------
def dmt(tx, tn, modo="max_poi_min", tmedia_oraria=None):
    """Temperatura media giornaliera per l'EHF. modo='max_poi_min': (Tmax del giorno d + Tmin del giorno d+1)/2 (ultimo giorno NaN);
    'stesso_giorno': (Tmax + Tmin)/2; 'oraria': tmedia_oraria (media delle 24 ore, da fornire)."""
    controlla_giornaliero(tx, "tx")
    if modo == "max_poi_min":
        return ((tx + tn.shift(time=-1)) / 2).rename("DMT")
    if modo == "stesso_giorno":
        return ((tx + tn) / 2).rename("DMT")
    if modo == "oraria":
        if tmedia_oraria is None:
            raise ValueError("modo='oraria' richiede tmedia_oraria")
        return tmedia_oraria.rename("DMT")
    raise ValueError(f"modo DMT sconosciuto: {modo}")


def ehf(dmt_d, base, rif=None, percentile=0.95):
    """Excess Heat Factor giornaliero (K^2) sul giorno i (primo dei 3 giorni i, i+1, i+2). T95 = percentile della DMT su tutti i giorni
    della base (serie `rif`, predefinita dmt_d). Ritorna Dataset con ehi_sig, ehi_accl, ehf, t95."""
    controlla_giornaliero(dmt_d, "dmt")
    r = dmt_d if rif is None else rif
    t95 = _scarta_quantile(_sel_base(r, base).quantile(percentile, dim="time", method=QUANTILE_METODO, skipna=True))
    m3 = dmt_d.rolling(time=3).mean().shift(time=-2)
    m30 = dmt_d.rolling(time=30).mean().shift(time=1)
    sig = m3 - t95
    accl = m3 - m30
    f = sig * xr.where(accl > 1.0, accl, 1.0).where(accl.notnull())
    out = xr.Dataset({"ehi_sig": sig, "ehi_accl": accl, "ehf": f, "t95": t95})
    out.attrs.update(periodo_base=f"{base[0]}-{base[1]}", fonte="Nairn e Fawcett 2015, https://pmc.ncbi.nlm.nih.gov/articles/PMC4306859/")
    return out


def ehf85(ehf_d, base):
    """85 percentile degli EHF positivi nella base (soglia di severita; la base dovrebbe essere la stessa dell'EHF)."""
    p = _sel_base(ehf_d, base)
    p = p.where(p > 0)
    return _scarta_quantile(p.quantile(0.85, dim="time", method=QUANTILE_METODO, skipna=True))


def ehf_annuale(ehf_d, soglia_ehf85=None):
    """Indici annui: EHF_max, EHF_giorni (giorni coperti da un periodo di 3 giorni con EHF > 0), e, con soglia_ehf85, EHF_severi ed
    EHF_estremi (numero di periodi di 3 giorni con EHF >= EHF85 e >= 3 x EHF85)."""
    pos = ehf_d > 0
    copre = pos | pos.shift(time=1, fill_value=False) | pos.shift(time=2, fill_value=False)
    out = xr.Dataset()
    out["EHF_max"] = _per_anno(lambda a: a.max("time", skipna=True), ehf_d)
    ok = _anni_con_dati(ehf_d)
    out["EHF_giorni"] = _per_anno(lambda a: a.sum("time"), copre.astype(float)).where(ok)
    if soglia_ehf85 is not None:
        out["EHF_severi"] = _per_anno(lambda a: a.sum("time"), (ehf_d >= soglia_ehf85).astype(float)).where(ok)
        out["EHF_estremi"] = _per_anno(lambda a: a.sum("time"), (ehf_d >= 3 * soglia_ehf85).astype(float)).where(ok)
    return out


# --------------------------------------------------------------------------------------------------------------------
# Ondata Lancet Countdown
# --------------------------------------------------------------------------------------------------------------------
def ondata_lancet(tx, tn, base, rif_tx=None, rif_tn=None, min_giorni=2, percentile=0.95, per_giorno_cal=False, attribuzione=None):
    """Giorni e numero di ondate: sequenze di almeno `min_giorni` giorni con Tmin e Tmax entrambe > percentile della base.
    per_giorno_cal=False: un solo percentile sui giorni della base; True: percentile di calendario con finestra di 5 giorni.
    Ritorna Dataset con lancet_giorni e lancet_eventi (sequenze tagliate a fine anno; con attribuzione='inizio' o 'giorni' serie continua, vedi conta_sequenze_continue)."""
    controlla_giornaliero(tx, "tx")
    controlla_giornaliero(tn, "tn")
    if per_giorno_cal:
        sx = soglia_su_tempo(soglie_percentile(tx, base, percentile, rif=rif_tx), tx["time"])
        sn = soglia_su_tempo(soglie_percentile(tn, base, percentile, rif=rif_tn), tn["time"])
    else:
        sx = _scarta_quantile(_sel_base(tx if rif_tx is None else rif_tx, base).quantile(percentile, dim="time", method=QUANTILE_METODO, skipna=True))
        sn = _scarta_quantile(_sel_base(tn if rif_tn is None else rif_tn, base).quantile(percentile, dim="time", method=QUANTILE_METODO, skipna=True))
    caldo = (tx > sx) & (tn > sn)
    out = xr.Dataset()
    ok = _anni_con_dati(tx, tn)
    if attribuzione is None:
        out["lancet_giorni"] = _per_anno(lambda m: conta_sequenze(m, min_giorni)[0], caldo).where(ok)
        out["lancet_eventi"] = _per_anno(lambda m: conta_sequenze(m, min_giorni)[1], caldo).where(ok)
    else:
        cont = conta_sequenze_continue(caldo, min_giorni, attribuzione)
        out["lancet_giorni"], out["lancet_eventi"] = cont[0].where(ok), cont[1].where(ok)
    out.attrs.update(periodo_base=f"{base[0]}-{base[1]}", min_giorni=min_giorni, percentile=percentile, per_giorno_cal=int(per_giorno_cal))
    return out


# --------------------------------------------------------------------------------------------------------------------
# Hargreaves-Samani e aridita
# --------------------------------------------------------------------------------------------------------------------
def radiazione_extraterrestre(lat, time):
    """Ra (MJ m-2 giorno-1) da FAO-56 eq. 21-25. lat in gradi (numero o DataArray), time = istanti giornalieri."""
    _, _, _, doy, cal = _componenti(time)
    j = xr.DataArray(doy * (365.0 / 360.0) if cal == "360_day" else doy, dims="time", coords={"time": time})   # 360_day: giorno dell'anno riportato a 365 giorni (approssimazione dichiarata)
    phi = np.deg2rad(lat if isinstance(lat, xr.DataArray) else xr.DataArray(float(lat)))
    dr = 1 + 0.033 * np.cos(2 * np.pi * j / 365)
    delta = 0.409 * np.sin(2 * np.pi * j / 365 - 1.39)
    ws = np.arccos((-np.tan(phi) * np.tan(delta)).clip(-1.0, 1.0))
    ra = (24 * 60 / np.pi) * GSC * dr * (ws * np.sin(phi) * np.sin(delta) + np.cos(phi) * np.cos(delta) * np.sin(ws))
    return ra.rename("Ra")


def et0_hargreaves(tx, tn, lat, tmedia=None):
    """ET0 giornaliera Hargreaves-Samani (mm/giorno). Tmedia = (Tmax+Tmin)/2 se non fornita (definizione dell'articolo originale)."""
    tm = (tx + tn) / 2 if tmedia is None else tmedia
    ra_mm = 0.408 * radiazione_extraterrestre(lat, tx["time"])
    return (0.0023 * ra_mm * (tm + 17.8) * np.sqrt((tx - tn).clip(min=0.0))).clip(min=0.0).rename("et0")


def classe_aridita(ai):
    """Classe UNEP da AI = P/PET: 0 iperarido (<0.05), 1 arido, 2 semiarido, 3 subumido secco (0.50-0.65), 4 umido (>= 0.65). NaN resta NaN."""
    a = ai if isinstance(ai, xr.DataArray) else xr.DataArray(np.asarray(ai, dtype=float))
    c = sum((a >= lim).astype(float) for lim in UNEP_LIMITI)
    return c.where(a.notnull())


def nome_classe_aridita(codice):
    return CLASSI_ARIDITA[int(codice)]


# --------------------------------------------------------------------------------------------------------------------
# GDD, Huglin, Winkler (emisfero Nord)
# --------------------------------------------------------------------------------------------------------------------
def _stagione(x, mese_da, mese_a):
    m = x["time"].dt.month
    return x.where((m >= mese_da) & (m <= mese_a))


def gdd(tmedia, base=GDD_BASE, mesi=(4, 10)):
    """Gradi-giorno di crescita annui: somma di max(Tmedia - base, 0) nei mesi `mesi` (inclusi). Winkler: base 10, aprile-ottobre."""
    d = (tmedia - base).clip(min=0.0)
    return _per_anno(lambda a: a.sum("time", skipna=True).where(a.notnull().any("time")), _stagione(d, *mesi))


def k_huglin(lat):
    """Coefficiente di lunghezza del giorno: 1.0 fino a 40 gradi, 1.02 (<=42), 1.03 (<=44), 1.04 (<=46), 1.05 (<=48), 1.06 (<=50), NaN oltre 50."""
    a = abs(lat) if isinstance(lat, xr.DataArray) else xr.DataArray(abs(float(lat)))
    k = xr.full_like(a.astype(float), 1.0)
    for lim, v in ((40, 1.02), (42, 1.03), (44, 1.04), (46, 1.05), (48, 1.06)):
        k = xr.where(a > lim, v, k)
    return xr.where(a > 50, np.nan, k)


def huglin(tx, tn, lat, base=GDD_BASE):
    """Indice di Huglin annuo (1 aprile-30 settembre, emisfero Nord)."""
    tm = (tx + tn) / 2
    hdd = (((tm - base) + (tx - base)) / 2).clip(min=0.0)
    s = _per_anno(lambda a: a.sum("time", skipna=True).where(a.notnull().any("time")), _stagione(hdd, 4, 9))
    return (s * k_huglin(lat)).rename("huglin")


def classe_winkler(gdd_annuo):
    """Regione Winkler 1..5 (I-V): I <= 1389, II <= 1667, III <= 1944, IV <= 2222, V oltre (limiti in degC giorno da 2500-4000 F giorno)."""
    a = gdd_annuo if isinstance(gdd_annuo, xr.DataArray) else xr.DataArray(np.asarray(gdd_annuo, dtype=float))
    c = 1 + sum((a > lim).astype(float) for lim in WINKLER_LIMITI)
    return c.where(a.notnull())


# --------------------------------------------------------------------------------------------------------------------
# Assemblaggio
# --------------------------------------------------------------------------------------------------------------------
def calcola_indici_nuovi(tx, tn, rr=None, base=None, rif=None, lat=None, tmedia=None, famiglie=FAMIGLIE_PREDEFINITE,
                         dmt_modo="max_poi_min", lancet_min_giorni=2, lancet_per_giorno_cal=False, info_base=None, avvisa=True, controlla_unita=True,
                         bootstrap=False):
    """Dataset annuale (dimensione 'year') dei nuovi indici.
    tx, tn (degC) e rr (mm/giorno, opzionale) giornalieri; base = periodo di riferimento (inizio, fine), None = automatico (risolvi_base sugli anni
    di rif['tx'] se presente, altrimenti di tx); info_base: dict di risolvi_base gia calcolato (evita un secondo avviso); rif = dict opzionale con le serie
    giornaliere che definiscono le soglie (chiavi 'tx', 'tn', 'rr'; predefinito le stesse serie): serve per valutare il futuro con le soglie
    del passato. lat: gradi (numero o DataArray); predefinita la coordinata 'latitude' di tx. tmedia: Tmedia giornaliera (24 h) per GSL e
    modo DMT 'oraria'; predefinita (Tmax+Tmin)/2. controlla_unita=True: errore se i valori sono fuori dall'intervallo plausibile (per esempio K al posto di degC).
    famiglie: anche 'bioclima' (BIO1-BIO19), 'aridita_classica' (De Martonne, Lang, Emberger) e 'stagioni' (precipitazione stagionale), da edh_indici_clima.
    bootstrap=True: TX10p, TN10p, TX90p, TN90p con il bootstrap di Zhang et al. 2005 negli anni della base quando la serie e quella delle soglie."""
    rif = rif or {}
    if controlla_unita:
        import edh_qualita_dati as Q
        Q.controlla_unita({"tx": tx, "tn": tn, "rr": rr, "tmedia": tmedia})
        Q.controlla_unita({k: v for k, v in rif.items() if v is not None})
    if lancet_min_giorni is None or int(lancet_min_giorni) != lancet_min_giorni or lancet_min_giorni < 1:
        raise ValueError(f"lancet_min_giorni deve essere un intero >= 1 (ricevuto {lancet_min_giorni!r})")
    lancet_min_giorni = int(lancet_min_giorni)
    if info_base is None:
        if base is None:
            info_base = risolvi_base(_anni(rif["tx"] if rif.get("tx") is not None else tx), avvisa=avvisa)
        else:
            ar = _anni(rif["tx"] if rif.get("tx") is not None else tx)
            info_base = _info_base(base, sum(1 for x in ar if base[0] <= x <= base[1]), "manuale", (ar[0], ar[-1]), avvisa)
    base = info_base["base"]
    tm = (tx + tn) / 2 if tmedia is None else tmedia
    if lat is None and ("et0" in famiglie or "vite" in famiglie):
        if "latitude" not in tx.coords:
            raise ValueError("serve lat (gradi) o la coordinata 'latitude' per et0 e vite")
        lat = tx["latitude"]
    out = xr.Dataset()
    if "etccdi" in famiglie:
        rtx, rtn = rif.get("tx"), rif.get("tn")
        if bootstrap:   # indici bioclimatici e mensili (sviluppo_indici): bootstrap di Zhang et al. 2005
            pc = {n: _CL.indice_percentile(n, tx if n.startswith("TX") else tn, base, rtx if n.startswith("TX") else rtn, True) for n in _CL.PERCENTILI}
        else:
            pc = {"TX10p": tx10p(tx, base, rtx), "TN10p": tn10p(tn, base, rtn), "TX90p": tx90p(tx, base, rtx), "TN90p": tn90p(tn, base, rtn)}
        for nome, da in (("ID", id_giorni(tx)), ("GSL", gsl(tm)), ("TXn", txn(tx)), ("TX10p", pc["TX10p"]), ("TN10p", pc["TN10p"]),
                         ("TX90p", pc["TX90p"]), ("TN90p", pc["TN90p"]), ("WSDI", wsdi(tx, base, rtx)),
                         ("CSDI", csdi(tn, base, rtn)), ("DTR", dtr(tx, tn))):
            out[nome] = da
        if rr is not None:
            rrr = rif.get("rr")
            for nome, da in (("R10mm", r10mm(rr)), ("SDII", sdii(rr)), ("CWD", cwd(rr)), ("R95pTOT", r95ptot(rr, base, rrr)),
                             ("R99pTOT", r99ptot(rr, base, rrr))):
                out[nome] = da
    if "ehf" in famiglie:
        d = dmt(tx, tn, dmt_modo, tm)
        rd = None
        if rif.get("tx") is not None and rif.get("tn") is not None:
            rd = dmt(rif["tx"], rif["tn"], dmt_modo, rif.get("tmedia"))
        e = ehf(d, base, rd)
        e_rif = e["ehf"] if rd is None else ehf(rd, base)["ehf"]
        s85 = ehf85(e_rif, base)
        ea = ehf_annuale(e["ehf"], s85)
        for v in ea.data_vars:
            out[v] = ea[v]
    if "lancet" in famiglie:
        la = ondata_lancet(tx, tn, base, rif.get("tx"), rif.get("tn"), lancet_min_giorni, per_giorno_cal=lancet_per_giorno_cal)
        for v in la.data_vars:
            out[v] = la[v]
    if "et0" in famiglie:
        et = _per_anno(lambda a: a.sum("time", skipna=True, min_count=1), et0_hargreaves(tx, tn, lat))
        out["et0_hargreaves"] = et
        if rr is not None:
            p = _per_anno(lambda a: a.sum("time", skipna=True, min_count=1), rr)
            out["aridity_index"] = p / et
            out["cwb"] = p - et
    if "vite" in famiglie:
        out["GDD_winkler"] = gdd((tx + tn) / 2, GDD_BASE, (4, 10))
        out["winkler_class"] = classe_winkler(out["GDD_winkler"])
        out["huglin"] = huglin(tx, tn, lat)
    fam_cl = tuple(f for f in _CL.FAMIGLIE if f in famiglie)   # indici bioclimatici e mensili (sviluppo_indici)
    if fam_cl:
        cl = _CL.indici_annuali(tx, tn, rr, fam_cl)
        for v in cl.data_vars:
            out[v] = cl[v]
    if "siccita" in famiglie and rr is not None:   # SPI e SPEI (sviluppo_fasi_bc): parametri sul periodo di base della serie di riferimento, applicati anche alla serie
        lat_s = lat if lat is not None else (tx["latitude"] if "latitude" in tx.coords else None)
        r_rr, r_tx, r_tn = rif.get("rr"), rif.get("tx"), rif.get("tn")
        et_s = r_et = None
        if lat_s is not None:
            et_s = et0_hargreaves(tx, tn, lat_s)
            if r_rr is not None:
                r_et = et0_hargreaves(r_tx, r_tn, lat_s) if (r_tx is not None and r_tn is not None) else None
                if r_et is None:
                    et_s = None   # bilancio del riferimento non calcolabile senza tx e tn di riferimento: solo SPI
        sic = _SIC.indici_siccita(rr, et_s, r_rr, r_et, rif_anni=base, avvisa=avvisa)
        for v in sic.data_vars:
            out[v] = sic[v]
        sic_attrs = dict(sic.attrs)
    else:
        sic_attrs = {}
    for v in out.data_vars:
        out[v].attrs.update(long_name=ETICHETTE.get(v, v), units=UNITA.get(v, ""), description=DESCRIZIONI.get(v, ""))
        if v in PERCENTILE_BASE:
            out[v].attrs["periodo_base"] = f"{base[0]}-{base[1]}"
        if v in _REG.REGISTRO:
            out[v].attrs.update(versione_definizione=_REG.REGISTRO[v]["versione"], tipo_indice=_REG.REGISTRO[v]["tipo"])
    try:
        impronta = impronta_base(rif["tx"] if rif.get("tx") is not None else tx, base)
    except ValueError:
        impronta = "non_calcolabile"   # base non contenuta nella serie di riferimento (nessun indice a percentili in uscita)
    out.attrs.update(periodo_base_impronta=impronta, calendario=calendario_di(tx["time"]), registro_indici_versione=_REG.VERSIONE_REGISTRO)
    out.attrs.update(periodo_base=f"{base[0]}-{base[1]}", periodo_base_anni=info_base["n_anni"], periodo_base_origine=info_base["origine"],
                     periodo_base_avviso=info_base["avviso"], lancet_min_giorni=lancet_min_giorni, modulo="edh_indici_nuovi",
                     bootstrap_zhang_2005=_stato_bootstrap(bootstrap, tx, rif.get("tx")) if "etccdi" in famiglie else "non pertinente")
    out.attrs.update(sic_attrs)
    return out


def _stato_bootstrap(bootstrap, x, r):
    """Testo dell'attributo bootstrap_zhang_2005 del Dataset (indici bioclimatici e mensili, sviluppo_indici)."""
    if not bootstrap:
        return "non attivo (opzione bootstrap=False)"
    if r is None or r is x:
        return "attivo per TX10p, TN10p, TX90p, TN90p negli anni della base (Zhang et al. 2005)"
    return "non applicato: serie diversa da quella delle soglie (gli anni fuori base non lo richiedono)"


def giornalieri_da_raw(raw):
    """Serie giornaliere (giorni UTC come edh_climate.indicators_year) da un Dataset orario standard: dict tx, tn, tmedia, rr (rr None se manca)."""
    import edh_climate as E
    import edh_raw as RAW
    if RAW.e_lazy(raw):      # basso consumo: derive e resample un anno alla volta (i giorni UTC non attraversano il cambio d'anno), poi concatenazione
        parti = [giornalieri_da_raw(g) for _, g in RAW.per_anno(raw)]
        out = {}
        for k in ("tx", "tn", "tmedia", "rr"):
            v = [p[k] for p in parti if p[k] is not None]
            out[k] = (xr.concat(v, dim="time") if len(v) > 1 else v[0]) if v else None
        return out
    d = E.derive(raw)
    rs = lambda x, f: getattr(x.resample(time="1D"), f)()
    return {"tx": rs(d["t2m_c"], "max").rename("tx"), "tn": rs(d["t2m_c"], "min").rename("tn"), "tmedia": rs(d["t2m_c"], "mean").rename("tmedia"),
            "rr": rs(d["pr_mm_h"], "sum").rename("rr") if "pr_mm_h" in d else None}


def indici_nuovi_da_clim(clim, base=None, base_inizio=None, base_fine=None, coppie="auto", mensili=True, **kw):
    """Calcola i nuovi indici per clim['raw_h'] e clim['raw_f'] (output di run_climate/run_pipeline) con soglie dal periodo di base della serie storica.
    Periodo di base: base=(inizio, fine) esplicito; oppure base_inizio e/o base_fine (None = automatico); senza nulla, regola automatica di risolvi_base
    sugli anni di raw_h (ultimi 30 anni dello storico, o l'intero storico se piu corto, con avviso sotto i 30). kw: lancet_min_giorni (predefinito 2),
    dmt_modo, famiglie... Ritorna {'ind_h': Dataset, 'ind_f': Dataset, 'base': dict di risolvi_base}. Non modifica clim. Non provato su dati EDH reali.
    coppie: "auto" (predefinito: le coppie di clim['correzione_quota'] se la correzione di quota e applicata, altrimenti nessuna), None (nessuna) o DataFrame delle coppie zona-cella con delta_k_usata (edh_quota_serie): in piu si calcolano gli indici per coppia sulle serie corrette di
    DT (tx, tn e tmedia + DT; rr invariata) con le soglie percentili RICALCOLATE sulla serie corretta della coppia (base e riferimento = serie corretta dello storico),
    in ind_h_coppie e ind_f_coppie (dimensioni year, coppia). Le mappe per cella (ind_h, ind_f) restano i valori della cella del modello.
    mensili=True: anche ind_h_mensili e ind_f_mensili (dimensioni year, month) di edh_indici_clima.indici_mensili, con le soglie dello storico
    e il bootstrap se kw['bootstrap'] e vero."""
    dh, df = giornalieri_da_raw(clim["raw_h"]), giornalieri_da_raw(clim["raw_f"])
    anni = _anni(dh["tx"])
    if base is not None:
        if base_inizio is not None or base_fine is not None:
            raise ValueError("indicare base oppure base_inizio/base_fine, non entrambi")
        info = risolvi_base(anni, base[0], base[1])
    else:
        info = risolvi_base(anni, base_inizio, base_fine)
    rif = {"tx": dh["tx"], "tn": dh["tn"], "rr": dh["rr"], "tmedia": dh["tmedia"]}
    res = {"base": info}
    fam = tuple(kw.pop("famiglie", FAMIGLIE_PREDEFINITE + FAMIGLIE_ORARIE))   # SPI, SPEI e FWI (sviluppo_fasi_bc): le famiglie orarie non vanno a calcola_indici_nuovi
    kw["famiglie"] = tuple(f for f in fam if f not in FAMIGLIE_ORARIE)
    for chiave, d in (("ind_h", dh), ("ind_f", df)):
        res[chiave] = calcola_indici_nuovi(d["tx"], d["tn"], d["rr"], info["base"], rif=rif, tmedia=d["tmedia"], info_base=info, **kw)
    if mensili:   # indici bioclimatici e mensili (sviluppo_indici)
        for chiave, d in (("ind_h_mensili", dh), ("ind_f_mensili", df)):
            rm = {"tx": None, "tn": None} if d is dh else {"tx": dh["tx"], "tn": dh["tn"]}
            res[chiave] = _CL.indici_mensili(d["tx"], d["tn"], d["rr"], info["base"], rif=rm, bootstrap=bool(kw.get("bootstrap", False)))
    if "fwi" in fam:
        for chiave, raw in (("ind_h", clim["raw_h"]), ("ind_f", clim["raw_f"])):
            _aggiungi_fwi(res[chiave], _FWI.indici_fwi_da_raw(raw))
    if isinstance(coppie, str) and coppie == "auto":
        cq = clim.get("correzione_quota")
        coppie = cq.get("coppie") if isinstance(cq, dict) and cq.get("applicata") and not cq.get("solo_albedo") else None   # solo albedo: DT = 0, i valori per coppia sarebbero quelli della cella
    if coppie is not None and len(coppie):
        dhc, dfc = _giornalieri_coppie(dh, coppie), _giornalieri_coppie(df, coppie)
        rifc = {"tx": dhc["tx"], "tn": dhc["tn"], "rr": dhc["rr"], "tmedia": dhc["tmedia"]}
        for chiave, d in (("ind_h_coppie", dhc), ("ind_f_coppie", dfc)):
            res[chiave] = calcola_indici_nuovi(d["tx"], d["tn"], d["rr"], info["base"], rif=rifc, tmedia=d["tmedia"], info_base=info, avvisa=False, **kw)
    return res


def _aggiungi_fwi(ind, fwi):
    """Aggiunge a ind (Dataset annuale) gli indici FWI di edh_fwi con attributi e versione dal registro; gli anni sono quelli di ind (join sinistro)."""
    for v in fwi.data_vars:
        ind[v] = fwi[v].reindex(year=ind["year"]) if "year" in ind.coords else fwi[v]
        ind[v].attrs.update(fwi[v].attrs)
        if v in _REG.REGISTRO:
            ind[v].attrs.update(versione_definizione=_REG.REGISTRO[v]["versione"], tipo_indice=_REG.REGISTRO[v]["tipo"])
    ind.attrs.update(fwi.attrs)


def _giornalieri_coppie(d, coppie):
    """Serie giornaliere per coppia (dimensioni time, coppia) da quelle per cella: tx, tn, tmedia + delta_k_usata; rr invariata (la correzione e di sola temperatura)."""
    import edh_quota_serie as QS
    dk = coppie["delta_k_usata"].values
    out = {}
    for k in ("tx", "tn", "tmedia", "rr"):
        if d.get(k) is None:
            out[k] = None
            continue
        x = QS.seleziona_coppie(d[k], coppie)
        out[k] = QS.sposta_serie(x.to_dataset(name=k), dk, (k,))[k] if k != "rr" else x
    return out
