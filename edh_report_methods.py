"""Sezioni di metodo del report Word: copertura, formule, riferimenti, limiti dell'approccio, output grafici e output in forma di dati.
Le formule e i limiti sono testi fissi (non generati da un modello linguistico) coerenti con indicatori/VERIFICA_E_LIMITI.md e docs/VERIFICA_SCIENTIFICA.md;
compaiono solo i gruppi relativi agli indicatori presenti nel report. I riferimenti sono quelli citati nelle schede; ISO 7243 e il polinomio UTCI non sono stati riletti sul testo originale
(Thorsson et al. 2007 e ISO 7726 verificati solo in parte: vedi docs/VERIFICHE_E_CANDIDATI.md). Formule del rischio e della geometria solare verificate sul codice il 28/11/2026. Nessuna validazione con dati Earth Data Hub reali.
"""
from pathlib import Path
import numpy as np
import pandas as pd
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt
import edh_labels as LB

REFS = {
    "etccdi": "Zhang X. et al. (2011), Indices for monitoring changes in extremes based on daily temperature and precipitation data, WIREs Climate Change 2(6), 851-870; definizioni ETCCDI (etccdi.pacificclimate.org).",
    "rothfusz": "Rothfusz L.P. (1990), The Heat Index Equation, NWS Southern Region Technical Attachment SR/SSD 90-23; pagina Heat Index di NWS/WPC.",
    "steadman79": "Steadman R.G. (1979), The assessment of sultriness. Part I, J. Appl. Meteorol. 18, 861-873.",
    "steadman84": "Steadman R.G. (1984), A universal scale of apparent temperature, J. Climate Appl. Meteorol. 23, 1674-1687; versione dell'Australian Bureau of Meteorology.",
    "humidex": "Masterton J.M., Richardson F.A. (1979), Humidex: a method of quantifying human discomfort due to excessive heat and humidity, Environment Canada, CLI 1-79.",
    "stull": "Stull R. (2011), Wet-bulb temperature from relative humidity and air temperature, J. Appl. Meteorol. Climatol. 50, 2267-2269.",
    "thorsson": "Thorsson S. et al. (2007), Different methods for estimating the mean radiant temperature in an outdoor urban setting, Int. J. Climatol. 27, 1983-1993.",
    "utci": "Bröde P. et al. (2012), Deriving the operational procedure for the Universal Thermal Climate Index (UTCI), Int. J. Biometeorol. 56, 481-494.",
    "pytc": "Tartarini F., Schiavon S. (2020), pythermalcomfort: a Python package for thermal comfort research, SoftwareX 12, 100578.",
    "iso7243": "ISO 7243:2017, Ergonomics of the thermal environment - Assessment of heat stress using the WBGT (wet bulb globe temperature) index.",
    "iso7726": "ISO 7726:1998, Ergonomics of the thermal environment - Instruments for measuring physical quantities.",
    "liljegren": "Liljegren J.C. et al. (2008), Modeling the wet bulb globe temperature using standard meteorological measurements, J. Occup. Environ. Hyg. 5, 645-655.",
    "spencer": "Spencer J.W. (1971), Fourier series representation of the position of the sun, Search 2(5), 172.",
    "erbs": "Erbs D.G., Klein S.A., Duffie J.A. (1982), Estimation of the diffuse radiation fraction for hourly, daily and monthly-average global radiation, Solar Energy 28(4), 293-302.",
    "eurostat_dd": "Eurostat, Energy statistics - cooling and heating degree days (nrg_chdd), metadati: HDD = Σ (18 °C − Tm) se Tm ≤ 15 °C, CDD = Σ (Tm − 21 °C) se Tm ≥ 24 °C (https://ec.europa.eu/eurostat/cache/metadata/en/nrg_chdd_esms.htm).",
    "climdex": "Climdex/climdex.pcic: implementazione di riferimento degli indici ETCCDI, in particolare i percentili di calendario con quantile di tipo 8 (https://rdrr.io/cran/climdex.pcic/src/R/climdex.r).",
    "etccdi27": "ETCCDI, elenco dei 27 indici di base (https://etccdi.pacificclimate.org/list_27_indices.shtml).",
    "nairn": "Nairn J., Fawcett R. (2015), The Excess Heat Factor: a metric for heatwave intensity and its use in classifying heatwave severity, Int. J. Environ. Res. Public Health 12, 227-253 (https://pmc.ncbi.nlm.nih.gov/articles/PMC4306859/).",
    "lancet": "Lancet Countdown, indicatore 1.1.1 (esposizione alle ondate di calore): catalogo dati e definizione (https://data.lancetcountdown.org/data-explorer/1.1.1-heatwave-exposure). La durata minima (2 o 3 giorni) cambia tra le edizioni: nel report è un parametro dichiarato.",
    "fao56": "Allen R.G. et al. (1998), Crop evapotranspiration, FAO Irrigation and Drainage Paper 56, cap. 3 (https://www.fao.org/4/x0490e/x0490e07.htm); Hargreaves G.H., Samani Z.A. (1985), Reference crop evapotranspiration from temperature, Appl. Eng. Agric. 1(2), 96-99.",
    "unccd": "UNCCD (2024), Global aridity report: classi dell'indice di aridità P/PET definite su medie di 30 anni (https://www.unccd.int/sites/default/files/2024-12/aridity_report.pdf).",
    "oiv": "OIV (2012), Resolution OIV-VITI 423-2012, Huglin heliothermal index (https://www.oiv.int/public/medias/400/viti-2012-1-en.pdf); Huglin P. (1978), Nouveau mode d'évaluation des possibilités héliothermiques d'un milieu viticole, C. R. Acad. Agric. France 64, 1117-1126.",
    "winkler": "Amerine M.A., Winkler A.J. (1944), Composition and quality of musts and wines of California grapes, Hilgardia 15, 493-675; regioni in gradi-giorno F riportate in https://pubs.nmsu.edu/_h/H338/.",
    "xclim": "xclim, indicatori atmosferici (agro e temperatura), usati come confronto di definizione (https://xclim.readthedocs.io/en/stable/apidoc/xclim.indicators.atmos.html).",
    "critic": "Diakoulaki D., Mavrotas G., Papayannakis L. (1995), Determining objective weights in multiple criteria problems: the CRITIC method, Computers & Operations Research 22(7), 763-770 (https://doi.org/10.1016/0305-0548(94)00059-H).",
    "entropia": "Shannon C.E. (1948), A mathematical theory of communication, Bell System Technical Journal 27, 379-423 (https://doi.org/10.1002/j.1538-7305.1948.tb01338.x); pesi di entropia nell'analisi multicriterio: Hwang C.L., Yoon K. (1981), Multiple attribute decision making, Springer.",
    "ipcc": "IPCC (2014), Climate Change 2014: Impacts, Adaptation, and Vulnerability (AR5, WGII): quadro concettuale del rischio come interazione di pericolo, esposizione e vulnerabilità.",
}
GEN = ["Cella del modello di circa 5 km (0,044 gradi), media di cella: non rappresenta il microclima del sito (edifici, alberi, superfici).",
       "Un solo modello (IFS-NEMO, Climate DT) e un solo scenario (SSP3-7.0): la differenza futuro-storico non include l'incertezza tra modelli e scenari.",
       "Finestre di 20 anni: la variabilità interna del clima è solo parzialmente campionata; non è calcolata alcuna significatività statistica (si segnala solo se la variazione è entro la deviazione standard interannua storica).",
       "Dati del modello non corretti con osservazioni: valori assoluti e conteggi sopra soglia sono sensibili al bias; le differenze futuro-storico sono più robuste.",
       "Risultati non validati con dati Earth Data Hub reali: unità, nomi delle variabili e convenzione temporale (UTC, fine intervallo) da verificare."]
DAILY = ["Massimi e minimi giornalieri derivano da 24 valori istantanei orari: sottostimano gli estremi reali.",
         "Il giorno è il giorno UTC, non quello locale (scarto di 1-2 ore per l'Italia)."]


def _g(name, exact, prefix, formulas, refs, limits, daily=False, always=False, risk=False, multi=False):
    return dict(name=name, exact=set(exact), prefix=tuple(prefix), formulas=formulas, refs=refs, limits=limits, daily=daily, always=always, risk=risk, multi=multi)


GROUPS = [
    _g("Temperatura: media, massimi e minimi annuali", ("tmean", "TXx", "TNx", "TNn"), (),
       ["tmean = (1/N) Σ_h T2m(h)", "Tmax,d = max_h T2m(h) nel giorno d;  Tmin,d = min_h T2m(h) nel giorno d  (24 valori orari per giorno UTC)", "TXx = max_d Tmax,d;  TNx = max_d Tmin,d;  TNn = min_d Tmin,d  (annuali)"],
       ["etccdi"], ["TXx, TNx e TNn sono definiti su base mensile da ETCCDI: qui sono annuali."], daily=True),
    _g("Conteggi di giorni e notti con soglia", ("summer_days", "hot_days", "very_hot_days", "tropical_nights", "frost_days"), (),
       ["summer_days = #{d : Tmax,d > 25 °C};  hot_days = #{Tmax,d > 30 °C};  very_hot_days = #{Tmax,d > 35 °C}", "tropical_nights = #{d : Tmin,d > 20 °C};  frost_days = #{d : Tmin,d < 0 °C}"],
       ["etccdi"], ["I giorni caldi e molto caldi (30 e 35 °C) sono soglie di convenzione, non indici ETCCDI.", "Le soglie fisse non tengono conto dell'adattamento locale."], daily=True),
    _g("Gradi-giorno", ("HDD", "CDD", "HDD_eurostat", "CDD_eurostat"), (),
       ["Tmean,d = (1/24) Σ_h T2m(h)", "Progetto: HDD = Σ_d max(0, 18 °C − Tmean,d);  CDD = Σ_d max(0, Tmean,d − 24 °C)  (tutti i giorni)",
        "Eurostat: HDD_eurostat = Σ_d (18 °C − Tmean,d) sui giorni con Tmean,d ≤ 15 °C;  CDD_eurostat = Σ_d (Tmean,d − 21 °C) sui giorni con Tmean,d ≥ 24 °C  (0 negli altri giorni)"],
       ["eurostat_dd"], ["Basi di 18 e 24 °C di HDD e CDD scelte dal progetto, non coincidenti con le norme nazionali né con Eurostat.",
        "HDD e CDD di Eurostat hanno un salto alla soglia: un giorno a 15 °C vale 3, uno a 15,1 °C vale 0 (idem a 24 °C per il CDD di Eurostat).",
        "Eurostat non specifica come si calcola la temperatura media giornaliera: qui è la media di 24 valori orari del giorno UTC.", "CDD indica i gradi-giorno di raffrescamento; la sequenza massima di giorni asciutti ETCCDI è il periodo secco massimo.", "Tmean,d è la media di 24 valori orari, non (Tmax+Tmin)/2."], daily=True),
    _g("Ondate di calore", (), ("heatwave_",),
       ["Ondata = sequenza di almeno 3 giorni consecutivi con Tmax,d > 35 °C", "heatwave_events = numero di sequenze;  heatwave_days = giorni appartenenti a sequenze;  heatwave_maxlen = lunghezza massima di una sequenza"],
       ["etccdi"], ["Soglia assoluta del progetto: non coincide con la definizione ETCCDI WSDI (almeno 6 giorni consecutivi sopra il 90° percentile), né con quelle del Lancet Countdown o dell'Excess Heat Factor (EHF), né è un indicatore di impatto sulla salute.", "Le sequenze non attraversano il 31 dicembre; la durata massima delle ondate include anche sequenze più corte di 3 giorni."], daily=True),
    _g("Precipitazione", ("prcptot", "prcptot_etccdi", "rx1day", "rx5day", "wet_days", "heavy_rain_days", "cdd_dry"), (),
       ["RRd = Σ_h pr_mm_h(h)  (mm/giorno UTC);  prcptot = Σ_d RRd  (tutti i giorni);  prcptot_etccdi = Σ_d RRd sui giorni con RRd ≥ 1 mm  (PRCPTOT ETCCDI)", "rx1day = max_d RRd;  rx5day = max_d Σ_{i=0..4} RRd−i;  heavy_rain_days = #{d : RRd ≥ 20 mm}", "cdd_dry = lunghezza massima di sequenze con RRd < 1 mm;  wet_days = giorni umidi (soglia come da scheda dell'indicatore)"],
       ["etccdi"], ["La precipitazione totale annua somma tutti i giorni (definizione del progetto); quella ETCCDI somma solo quelli con RR ≥ 1 mm come ETCCDI PRCPTOT; Rx1day e Rx5day sono mensili in ETCCDI, qui annuali.", "Un modello a 5 km non risolve i temporali convettivi: intensità estreme probabilmente sottostimate.", "Unità e intervallo di media del flusso di precipitazione non verificati sui dati."], daily=True),
    _g("Variabili orarie di base", ("t2m_c", "rh", "rh_mean", "wind10", "wind_mean", "wind_max", "wdir", "pr_mm_h"), (),
       ["RH = 100 · exp(17,62 Td/(243,12 + Td)) / exp(17,62 T/(243,12 + T))   (T, Td in °C)", "wind10 = √(u² + v²);  wdir = (270° − atan2(v, u)) mod 360°;  pr_mm_h = flusso [kg m⁻² s⁻¹] · 3600"],
       [], ["La media annua di RH non è pesata per la temperatura.", "Il vento è la media oraria di cella a 10 m, non una raffica.", "La direzione del vento va mediata sui campioni, non sugli angoli."]),
    _g("Indice di calore (Heat Index NWS)", (), ("heat_index", "h_heat_index"),
       ["Con T in °F e RH in %: HI = −42,379 + 2,04901523 T + 10,14333127 RH − 0,22475541 T·RH − 6,83783·10⁻³ T² − 5,481717·10⁻² RH² + 1,22874·10⁻³ T²·RH + 8,5282·10⁻⁴ T·RH² − 1,99·10⁻⁶ T²·RH²", "Formula semplice (Steadman) usata sotto circa 80 °F:  HI = 0,5 [T + 61 + 1,2 (T − 68) + 0,094 RH]", "Correzioni: se RH < 13% e 80 ≤ T ≤ 112 °F si sottrae ((13 − RH)/4) √((17 − |T − 95|)/17); se RH > 85% e 80 ≤ T ≤ 87 °F si somma ((RH − 85)/10)((87 − T)/5)", "h_heat_index_geS = #{h : HI(h) ≥ S}, S = 32 e 39 °C"],
       ["rothfusz", "steadman79"], ["Definito all'ombra con vento debole: non include radiazione.", "Le soglie di 32 e 39 °C sono scelte del progetto, non verificate rispetto alle categorie NWS.", "Le classi dei grafici CMCC (26,7/32,2/40,6 °C = 80/90/105 °F) corrispondono alla scala del grafico NOAA consultato; la scala NWS riportata oggi da fonti secondarie usa 80/90/103/125 °F (27/32/39/52 °C) e i grafici non hanno la classe oltre 130 °F."]),
    _g("Humidex", ("humidex",), (),
       ["e = 6,11 · exp[5417,753 (1/273,16 − 1/(273,15 + Td))];  Humidex = T + 0,5555 (e − 10)   (T, Td in °C; e in hPa)"],
       ["humidex"], ["Non include radiazione né vento."]),
    _g("Temperatura di bulbo umido (Stull)", ("twb",), (),
       ["Tw = T atan[0,151977 (RH + 8,313659)^½] + atan(T + RH) − atan(RH − 1,676331) + 0,00391838 RH^{3/2} atan(0,023101 RH) − 4,686035   (T in °C, RH in %)"],
       ["stull"], ["Pressione standard a livello del mare; errori maggiori con RH molto bassa e T alta.", "È un bulbo umido psicrometrico, non il bulbo umido naturale del WBGT."]),
    _g("Temperatura apparente (Steadman/BoM)", ("apparent_t",), (),
       ["e = (RH/100) · 6,105 · exp(17,27 T/(237,7 + T));  AT = T + 0,33 e − 0,70 ws − 4,00   (ws in m/s a 10 m)"],
       ["steadman84"], ["Versione senza radiazione; usa il vento a 10 m invece di quello a quota ridotta."]),
    _g("WBGT all'ombra", (), ("wbgt_shade", "h_wbgt_shade"),
       ["WBGT = 0,7 Tnwb + 0,3 Tg, con Tnwb ≈ Tw (Stull) e Tg ≈ T", "h_wbgt_shade_geS = #{h : WBGT(h) ≥ S}, S = 28 e 31 °C"],
       ["iso7243", "stull"], ["Approssimazione: non è una misura WBGT conforme a ISO 7243.", "Soglie di convenzione del progetto, non verificate rispetto ai limiti di esposizione lavorativa."]),
    _g("UTCI all'ombra", ("utci", "utci_h_classi"), ("h_utci_shade_ge", "utci_h_"),
       ["UTCI = f(Ta, Tmr − Ta, v10, RH): polinomio di Bröde et al., calcolato con pythermalcomfort con Tmr = Ta (nessuna radiazione)", "h_utci_shade_geS = #{h : UTCI(h) ≥ S}, S = 32, 38 e 46 °C"],
       ["utci", "pytc"], ["Senza il sole sottostima lo stress in pieno sole.", "limit_inputs=False: fuori dal dominio (Tmr − T tra −30 e +70 K) il valore non è segnalato."]),
    _g("Geometria solare e campi radiativi", ("campi_radiativi", "geometria_solare"), ("tmr_", "wbgt_sun", "utci_sun", "utci_shade_tmr", "h_tmr_", "h_wbgt_sun", "h_utci_sun", "h_utci_shade_tmr"),
       ["Γ = 2π/365 · (giorno_dell'anno − 1 + (ora − 12)/24);  δ = 0,006918 − 0,399912 cosΓ + 0,070257 sinΓ − 0,006758 cos2Γ + 0,000907 sin2Γ − 0,002697 cos3Γ + 0,00148 sin3Γ   (ora in UTC, spostata di offset_min: +30 min per i flussi del Climate DT, −30 min per ERA5)", "Equazione del tempo E = 229,18 (0,000075 + 0,001868 cosΓ − 0,032077 sinΓ − 0,014615 cos2Γ − 0,040849 sin2Γ)  [minuti]", "Frazione diffusa (Erbs), kt = indice di serenità: kd = 1 − 0,09 kt (kt ≤ 0,22); 0,9511 − 0,1604 kt + 4,388 kt² − 16,638 kt³ + 12,336 kt⁴ (0,22 < kt ≤ 0,80); 0,165 (kt > 0,80)"],
       ["spencer", "erbs"], ["Precisione della posizione solare di circa 0,5°.", "Radiazione dal dataset standard (circa 0,35-0,44°) interpolata; unità e intervallo di media dei flussi non verificati; offset temporale +30 min per il Climate DT (flusso medio dell'ora che inizia al timestamp; edh_radiation.OFFSET_CLIMATE_DT), ricavato da una sola verifica di correlazione su Roma, 1-5 luglio 2010, non su un anno intero."]),
    _g("Temperatura media radiante (Tmr)", (), ("tmr_", "h_tmr_"),
       ["S = a_k [0,5 (D + R) + f_p I] + ε_p · 0,5 (Ld + Lu);  Tmr = (S/(ε_p σ))^{1/4} − 273,15   (D diffusa, R riflessa, I diretta normale, Ld/Lu radiazione lunga discendente/ascendente)", "a_k = 0,7;  ε_p = 0,97;  σ = 5,67·10⁻⁸ W m⁻² K⁻⁴;  f_p = 0,308 cos[el (0,998 − el²/50000)]  (persona in piedi, el = elevazione solare)", "h_tmr_sun_geS = #{h : Tmr(h) ≥ S}, S = 60 e 70 °C"],
       ["thorsson"], ["Nessun ostacolo (edifici, alberi); persona in piedi con parametri fissi.", "All'ombra: fattore di vista del cielo uniforme (svf = 0,5) con refl e lu non ridotti, probabile sovrastima di Tmr (non quantificata)."]),
    _g("WBGT al sole", (), ("wbgt_sun", "h_wbgt_sun"),
       ["Temperatura del globo (convezione forzata, ISO 7726, D = 0,15 m, ε = 0,95, vento minimo 0,3 m/s):  Tg⁴ + c (Tg − Ta) = Tmr⁴,  c = 1,1·10⁸ v^{0,6}/(ε D^{0,4})   (temperature in K)", "WBGT = 0,7 Tnwb + 0,2 Tg + 0,1 Ta;  h_wbgt_sun_geS = #{h : WBGT(h) ≥ S}, S = 28 e 31 °C"],
       ["iso7243", "iso7726", "liljegren"], ["Il vento è quello a 10 m, ISO 7726 usa quello all'altezza del globo: effetto fino a circa 1,3 K su WBGT negli esempi calcolati.", "Tnwb sostituito dal bulbo umido psicrometrico; usare per confronti relativi, non per limiti di esposizione lavorativa."]),
    _g("UTCI al sole", (), ("utci_sun", "utci_shade_tmr", "h_utci_sun", "h_utci_shade_tmr"),
       ["UTCI = f(Ta, Tmr − Ta, v10, RH) con Tmr da radiazione (sole) o con fattore di vista ridotto (ombra)", "h_utci_sun_geS, h_utci_shade_tmr_geS = #{h : UTCI(h) ≥ S}, S = 32 e 38 °C"],
       ["utci", "pytc"], ["Eredita tutti i limiti di Tmr.", "Ore fuori dominio UTCI non segnalate; conteggi molto sensibili al bias di radiazione e temperatura del modello."]),
    _g("Indicatori combinati sole/ombra", (), ("h_utci_ge", "h_wbgt_ge"),
       ["x = (1 − s) · x_sole + s · x_ombra,  s = quota di ombra della zona (ombra_pct/100)"],
       [], ["Miscela lineare di conteggi di ore: approssimazione, non una media fisica; s è un parametro unico per zona."]),
    _g("Rischio da caldo (H × E × V)", (), (),
       ["H = Σ_i (w_i/Σw) · n_i,  n_i = min(1, max(0, (x_i − lo_i)/(hi_i − lo_i)));  x_i = indicatore di pericolo medio sulla zona (media pesata per area delle celle), lo/hi = intervalli fissi, w_i = pesi; indicatori mancanti esclusi con avviso e pesi rinormalizzati", "E e V = media pesata dei punteggi delle componenti disponibili (normalizzazione assoluta [lo, hi] oppure min-max tra le zone, con direzione ±1)", "R = [max(0,02; H) · max(0,02; E) · max(0,02; V)]^{1/3}  (media geometrica con esponenti uguali e pavimento 0,02);  dR = R_futuro − R_storico", "Classi di R: (0; 0,2], (0,2; 0,4], (0,4; 0,6], (0,6; 0,8], (0,8; 1] = molto basso, basso, medio, alto, molto alto", "Predefiniti (segnaposto): H = 0,25 h_utci_ge32 [0-900 h] + 0,15 h_utci_ge38 [0-300] + 0,20 h_wbgt_ge28 [0-400] + 0,10 h_wbgt_ge31 [0-100] + 0,15 tropical_nights [0-60] + 0,15 heatwave_days [0-40]; E = densità 0,5 [0-10000 ab/km²] + funzioni sensibili 0,5 (relativa); V = anziani 0,35 [0-40%] + impermeabilizzazione 0,35 [0-100%] + verde 0,30 [0-100%, direzione inversa]", "Sensibilità: pesi di H e delle componenti E/V moltiplicati per fattori lognormali (σ = 0,4), 500 estrazioni; per zona media, 5° e 95° percentile di R futuro e rango mediano", "Valori effettivi in edh_risk_sun.HAZARD_SUN_CFG, edh_risk_norm.EV_SPEC ed eventuali configurazioni passate a run_risk"],
       ["ipcc"], ["Pesi, intervalli e normalizzazioni sono segnaposto non calibrati: l'ordinamento delle zone dipende da queste scelte.", "E e V sono costanti nel tempo: dR riflette solo la variazione del pericolo.", "Le funzioni sensibili usano la normalizzazione min-max tra zone: non calcolabile con una sola zona.", "Indice di screening relativo, non una probabilità né un danno atteso."], risk=True),
    _g("Rischio a sotto-indici (modello multi)", (), (),
       ["Punteggio di un indicatore: n_i = min(1, max(0, (x_i − lo_i)/(hi_i − lo_i))) con range assoluti; lo > hi = «valore basso è peggio» (precipitazione totale, indice di aridità, bilancio idrico)",
        "Sotto-indice di pericolo: S_k = Σ_i (w_ki/Σ_presenti w_k) · n_i; indicatori assenti o senza valori esclusi, pesi rinormalizzati sugli altri (con avviso)",
        "H del rischio complessivo = (0,60 S_caldo diurno + 0,40 S_caldo notturno) / somma dei pesi presenti: SOLO il caldo; R = H · E · V con il metodo scelto (geometrico, prodotto o somma), come nel modello standard",
        "Pericoli a parte: H_k = S_k e R_k = H_k · E · V per precipitazioni intense, siccità e aridità, vento; NON entrano in R complessivo e non sono mediati tra pericoli",
        "Funzioni sensibili = Σ_c n_c · p_c (n_c = punti della categoria c nella zona, p_c = peso per punto: ospedali 1,5, strutture per anziani 1,5, scuole 1,0), poi normalizzazione min-max tra le zone; un conteggio mancante non vale zero",
        "Popolazione, servizi sensibili, suolo e verde, energia (CDD/HDD): punteggi 0-1 descrittivi, fuori dal rischio",
        "Pesi ottimizzati (opzionali, sempre accanto ai preimpostati): uguali = 1/n nel gruppo; entropia: e_j = −(1/ln m) Σ_i p_ij ln p_ij, p_ij = x_ij/Σ_i x_ij, w_j = (1 − e_j)/Σ_j(1 − e_j); CRITIC: C_j = σ_j Σ_k (1 − r_jk), w_j = C_j/Σ C; Monte Carlo: pesi moltiplicati per fattori lognormali (limite ±50%), proposta = estrazione con il rango delle zone più stabile (correlazione di Spearman media)"],
       ["critic", "entropia", "ipcc", "etccdi27", "nairn", "lancet", "unccd", "fao56", "eurostat_dd"],
       ["Pesi e range sono scelte non validate (impostazione proposta dal proprietario, 8/12/2026); i range dei nuovi indici sono segnaposto.",
        "Doppio conteggio: le ore ≥ 38 sono comprese nelle ore ≥ 32, UTCI e WBGT sono correlati, heat index e WBGT massimi si sovrappongono alle soglie; l'ombra è in H e non in V. Alternativa non implementata: bande disgiunte (32-38 e ≥ 38).",
        "Entropia e CRITIC dipendono dalla dispersione tra le zone: con poche zone distinte (meno di 5) restano i pesi preimpostati; i punteggi con molti zeri deformano l'entropia.",
        "Il Monte Carlo propone pesi che stabilizzano la graduatoria, non pesi corretti: nessuna validazione; i pesi ottimizzati non sono mai applicati senza essere dichiarati.",
        "Capacità e occupazione delle strutture non sono note e non sono stimate; i conteggi dipendono dalla completezza di elenchi ufficiali e OpenStreetMap."], risk=True, multi=True),
    _g("Indici ETCCDI aggiuntivi: temperatura", ("ID", "GSL", "TXn", "TX10p", "TN10p", "TX90p", "TN90p", "WSDI", "CSDI", "DTR"), (),
       ["ID = #{d : Tmax,d < 0 °C};  TXn = min_d Tmax,d;  DTR = media_d (Tmax,d − Tmin,d)",
        "GSL (emisfero Nord) = giorni tra l'inizio del primo periodo di almeno 6 giorni con Tmedia > 5 °C e il primo periodo di almeno 6 giorni con Tmedia < 5 °C dal 1 luglio",
        "Soglia di calendario: P_d = quantile di tipo 8 dei valori della finestra centrata di 5 giorni su tutti gli anni del periodo di base (366 soglie)",
        "TX90p = 100 · #{d : Tmax,d > P90_d} / giorni validi;  TN10p = 100 · #{d : Tmin,d < P10_d} / giorni validi (analoghi TX10p, TN90p)",
        "WSDI = giorni in sequenze di almeno 6 con Tmax,d > P90_d;  CSDI = giorni in sequenze di almeno 6 con Tmin,d < P10_d"],
       ["etccdi27", "climdex"], ["I percentili sono calcolati sul periodo di base dichiarato nella sezione dedicata: con meno di 30 anni sono meno stabili.", "Nessun bootstrap per gli anni interni alla base: i valori dentro la base sono lievemente distorti.", "GSL solo per l'emisfero Nord; TX90p e simili sono percentuali di giorni, non conteggi."], daily=True),
    _g("Indici ETCCDI aggiuntivi: precipitazione", ("R10mm", "SDII", "CWD", "R95pTOT", "R99pTOT"), (),
       ["R10mm = #{d : RR,d ≥ 10 mm};  SDII = Σ RR,d / #{d : RR,d ≥ 1 mm} sui giorni con RR,d ≥ 1 mm;  CWD = massimo numero di giorni consecutivi con RR,d ≥ 1 mm",
        "R95pTOT = Σ RR,d dei giorni con RR,d > P95 dei giorni umidi del periodo di base;  R99pTOT analogo con P99"],
       ["etccdi27", "climdex"], ["La precipitazione giornaliera deriva dal tasso medio orario del modello (avg_tprate) e non da pluviometri: i giorni con almeno 1 mm sono sensibili al bias del modello.", "Il percentile è calcolato sui giorni umidi del periodo di base."], daily=True),
    _g("Ondate di calore: EHF", ("EHF_max", "EHF_giorni", "EHF_severi", "EHF_estremi"), (),
       ["T̄3,i = media(T_i, T_i+1, T_i+2) con T = temperatura media giornaliera;  T95 = 95° percentile di T nel periodo di base",
        "EHI_sig = T̄3,i − T95;  EHI_accl = T̄3,i − media(T_i−30 … T_i−1);  EHF = EHI_sig · max(1, EHI_accl)  (°C²)",
        "EHF_giorni = giorni coperti da periodi di 3 giorni con EHF > 0;  severo se EHF ≥ EHF85 (85° percentile degli EHF positivi della base);  estremo se EHF ≥ 3 · EHF85"],
       ["nairn"], ["Definizione di Nairn e Fawcett con temperatura media giornaliera da massimi e minimi orari UTC.", "EHF_max è il massimo annuo: tra celle il massimo indica la cella più critica, non un picco d'area."], daily=True),
    _g("Ondate di calore: Lancet Countdown", ("lancet_giorni", "lancet_eventi"), (),
       ["Giorno caldo: Tmin,d e Tmax,d entrambe sopra il rispettivo 95° percentile del periodo di base",
        "Ondata = sequenza di almeno N giorni caldi (N = durata minima dichiarata nel report; 2 o 3 secondo l'edizione);  lancet_giorni = giorni in ondata;  lancet_eventi = numero di ondate"],
       ["lancet"], ["La fonte indica solo un percentile locale: il percentile è calcolato su tutti i giorni della base (opzione di calendario non usata per default).", "Non è calcolata l'esposizione della popolazione (indicatore Lancet completo): solo la parte meteorologica."], daily=True),
    _g("Evapotraspirazione e aridità", ("et0_hargreaves", "aridity_index", "cwb"), (),
       ["ET0 = 0,0023 · Ra · (Tmedia + 17,8) · (Tmax − Tmin)^0,5  (Hargreaves-Samani; Ra = radiazione extraterrestre in mm/giorno, 0,408 · Ra[MJ m⁻² giorno⁻¹], FAO-56 eq. 21-25), sommata sull'anno",
        "cwb = P − ET0;  aridity_index = P / ET0",
        "Classi UNEP: iperarido < 0,05; arido < 0,20; semiarido < 0,50; subumido secco < 0,65; umido ≥ 0,65"],
       ["fao56", "unccd", "xclim"], ["La classificazione UNEP è definita su medie di 30 anni: il report la applica alle finestre di 20 anni (media di finestra del cwb e di ET0), quindi è indicativa.", "ET0 di Hargreaves-Samani è stimata dalle sole temperature e in clima umido o ventoso differisce da Penman-Monteith."], daily=True),
    _g("Viticoltura: GDD, Winkler, Huglin", ("GDD_winkler", "winkler_class", "huglin"), (),
       ["GDD_winkler = Σ_apr-ott max(Tmedia − 10 °C, 0)  con Tmedia = (Tmax + Tmin)/2;  regioni I-V: limiti 1389, 1667, 1944, 2222 °C giorno (2500, 3000, 3500, 4000 °F giorno)",
        "huglin = k · Σ_apr-set max([(Tmedia − 10) + (Tmax − 10)]/2, 0);  k = 1,00 fino a 40° di latitudine, 1,02 (42°), 1,03 (44°), 1,04 (46°), 1,05 (48°), 1,06 (50°), non calcolato oltre 50°"],
       ["winkler", "oiv", "xclim"], ["Solo emisfero Nord.", "La regione Winkler è una classe: nel report è calcolata sulla media di finestra, mai come media di classi."], daily=True),
    _g("Statistiche spaziali degli indici aggiuntivi", ("ID", "GSL", "TXn", "TX10p", "TN10p", "TX90p", "TN90p", "WSDI", "CSDI", "DTR", "R10mm", "SDII", "CWD", "R95pTOT", "R99pTOT", "EHF_max", "EHF_giorni", "EHF_severi", "EHF_estremi", "lancet_giorni", "lancet_eventi", "et0_hargreaves", "aridity_index", "cwb", "GDD_winkler", "winkler_class", "huglin"), (),
       ["Per ogni cella c: x_c = media di finestra dell'indice (20 anni);  peso w_c = cos(lat_c);  celle = quelle della maschera dei centri",
        "Media d'area = Σ w_c x_c / Σ w_c;  quantile pesato q: celle ordinate per valore, posizione p_c = (Σ_{k≤c} w_k − w_c/2)/Σ w, interpolazione lineare di p_c su x_c (a pesi uguali la mediana coincide con quella semplice)",
        "Statistiche mostrate per tipo: conteggi/durate, estremi annui e continui = minimo, mediana, media, massimo;  percentuali e quantità su percentile = 1° quartile, mediana, media, 3° quartile (nessun minimo/massimo come picco assoluto);  classi = classe della media e frequenza (% area) delle classi tra le celle, mai la media delle classi"],
       [], ["Le statistiche spaziali descrivono la dispersione tra celle della media di finestra; le statistiche per cella della mappa interattiva (minimo, massimo, mediana, media tra gli anni) sono temporali e non pesate: sono due cose diverse.", "La maschera dei centri (come la media d'area esistente) può includere celle che toccano poco l'area o escluderne alcune che la intersecano."]),
    _g("Aggregazioni e differenze", (), (),
       ["Media d'area: (Σ_c cos(lat_c) x_c)/(Σ_c cos(lat_c)) sulle celle della maschera", "Statistiche per periodo: minimo, massimo, mediana, media e deviazione standard tra gli anni della finestra (storico 20 anni, futuro 20 anni)", "Δ = media_futuro − media_storico;  Δ% = 100 Δ/media_storico (solo per unità in rapporto);  'entro la variabilità' se |Δ| < σ_storico"],
       [], ["La variazione percentuale con base prossima a zero è instabile.", "Nessuna significatività statistica oltre il confronto con la deviazione standard interannua."], always=True),
]


def _present(g, names):
    return [v for v in names if v in g["exact"] or (g["prefix"] and v.startswith(g["prefix"]))]


def _mono(doc, text):
    p = doc.add_paragraph(); r = p.add_run(text); r.font.name = "Consolas"; r.font.size = Pt(8.5); p.paragraph_format.left_indent = Cm(0.6)
    return p


def _small(doc, text, italic=False):
    p = doc.add_paragraph(); r = p.add_run(text); r.font.size = Pt(9); r.italic = italic
    return p


def coverage(doc, tab, cards, risk, cards_extra=None):
    import edh_report as R
    done = {c["var"] for c in cards} if cards is not None else set()
    missing = [v for v in tab.index if cards is not None and v not in done]
    hours = [c["var"] for c in (cards or []) if c["kind"] == "oraria"]
    rows = [("Indicatori annuali calcolati", str(len(tab))),
            ("Schede per variabile nel report", "non incluse (per_variable=False)" if cards is None else f"{len([c for c in cards if c['kind'] == 'annuale'])} annuali e {len(hours)} orarie"),
            *([("Indici aggiuntivi (edh_indici_nuovi)", f"{len(cards_extra)} schede nella sezione dedicata")] if cards_extra else []),
            ("Indicatori senza scheda", "nessuno" if not missing else ", ".join(missing)),
            ("Analisi di rischio", f"inclusa ({len(risk)} zone)" if risk is not None and len(risk) else "NON inclusa: richiede compute_risk_flag=True e le colonne di esposizione/vulnerabilità (E/V) nelle zone")]
    R._table(doc, pd.DataFrame(rows, columns=["Voce", "Esito"]), widths=[6, 10], size=9)


def add_formulas(doc, groups, names, num, n):
    for i, g in enumerate(groups, 1):
        doc.add_heading(f"{n}.{i} {g['name']}", 2)
        ind = _present(g, names)
        if ind:
            _small(doc, "Indicatori nel report (identificativo tecnico tra parentesi): " + ", ".join(f"{LB.indicator_label(k)} ({k})" for k in ind[:14]) + (f" e altri {len(ind) - 14}" if len(ind) > 14 else "") + ".")
        for f in g["formulas"]:
            _mono(doc, f)
        if g["refs"]:
            _small(doc, "Riferimenti: " + ", ".join(f"[{num[r]}]" for r in g["refs"]) + ".", italic=True)


def add_references(doc, order):
    for i, r in enumerate(order, 1):
        p = doc.add_paragraph(f"[{i}] {REFS[r]}"); p.runs[0].font.size = Pt(9)
    _small(doc, "Le fonti sono quelle citate nelle schede degli indicatori (cartella indicatori/). ISO 7243 e il polinomio UTCI non sono stati riletti sul testo originale; Thorsson et al. (2007) e ISO 7726 solo in parte: vedi docs/VERIFICHE_E_CANDIDATI.md.", italic=True)


def add_limits(doc, groups, risk):
    doc.add_paragraph("Limiti comuni a tutti gli indicatori:")
    for s in GEN:
        doc.add_paragraph(s, style="List Bullet")
    if any(g["daily"] for g in groups):
        doc.add_paragraph("Limiti degli indicatori giornalieri di temperatura e precipitazione:")
        for s in DAILY:
            doc.add_paragraph(s, style="List Bullet")
    for g in groups:
        if not g["limits"]:
            continue
        p = doc.add_paragraph(); r = p.add_run(g["name"]); r.bold = True
        for s in g["limits"]:
            doc.add_paragraph(s, style="List Bullet")


GRAPH = [("delta_", "Mappa futuro - storico per cella (uno per indicatore annuale)"), ("serie_", "Andamento annuo storico e futuro (uno per indicatore)"), ("ciclo_mensile_", "Ciclo mensile delle variabili orarie"),
         ("rischio_", "Mappe di rischio per zona"), ("classifica_rischio", "Classifica del rischio con intervallo di sensibilità"), ("radar_T_", "Radar Tmin-Tmax"), ("Anomalia_T_", "Anomalie di temperatura"),
         ("soglie_temperatura_", "Soglie mensili di temperatura"), ("heat_index_", "Giorni per classe di Heat Index"), ("humidex_", "Giorni per classe di Humidex"), ("temperatura_apparente", "Temperatura apparente"),
         ("rosa_venti_", "Rosa dei venti"), ("precipitazioni_medie_", "Precipitazioni mensili"), ("intensita_precipitazioni_", "Istogramma di intensità di precipitazione")]
DATA = {"dati_climatici.xlsx": "Statistiche degli indicatori per periodo (min, max, mediana, media), differenze futuro-storico e statistiche orarie per periodo, mese e stagione",
        "statistiche_per_cella.csv": "Statistiche (min, max, mediana, media) di ogni variabile per cella, periodo e differenza", "statistiche_per_cella.gpkg": "Come il CSV, con la geometria delle celle (GIS)",
        "mappa_statistiche_per_cella.html": "Mappa interattiva con selettore di variabile, periodo e statistica"}
DATA_SUFFIX = {".xlsx": "Tabelle Excel", ".csv": "Tabella CSV", ".gpkg": "Dati geografici GeoPackage", ".nc": "Serie e campi NetCDF", ".epw": "File meteorologico EnergyPlus", ".json": "Controlli di qualità"}


def _scan(dirs, suffixes):
    seen, out = set(), []
    for d in dirs:
        if d is None or not Path(d).exists():
            continue
        for p in sorted(Path(d).rglob("*")):
            if p.is_file() and p.suffix.lower() in suffixes and p not in seen and p.stat().st_size > 0:
                seen.add(p); out.append(p)
    return out


def add_graphic_outputs(doc, dirs, figures):
    files = _scan(dirs, (".png", ".svg", ".html")) + [Path(f) for f in (figures or []) if Path(f).exists()]
    rows = []
    for stem, desc in GRAPH:
        sel = sorted({f for f in files if f.name.startswith(stem)}, key=lambda p: p.name)
        if sel:
            rows.append((desc, str(len(sel)), sel[0].parent.name, sel[0].name))
    html = [f for f in files if f.suffix == ".html"]
    if html:
        rows.append(("Mappe interattive HTML", str(len(html)), html[0].parent.name, html[0].name))
    if not rows:
        doc.add_paragraph("Nessun file grafico trovato nelle cartelle di output al momento della generazione del report.")
        return
    from edh_report import _table
    _table(doc, pd.DataFrame(rows, columns=["Output grafico", "File", "Cartella", "Esempio"]), widths=[7, 1.4, 3, 5], size=8)
    doc.add_paragraph("I grafici sono PNG (300 dpi per quelli in stile CMCC, che hanno anche SVG); i grafici delle sezioni precedenti sono quelli di questa tabella.").runs[0].font.size = Pt(9)


def add_data_outputs(doc, dirs, tab, risk, sens):
    import edh_report as R
    files = _scan(dirs, tuple(DATA_SUFFIX))
    rows = [(p.name, DATA.get(p.name, DATA_SUFFIX[p.suffix.lower()]), f"{p.stat().st_size / 1e6:.2f}") for p in files[:40]]
    if rows:
        R._table(doc, pd.DataFrame(rows, columns=["File", "Contenuto", "MB"]), widths=[5.5, 9, 1.5], size=8)
        if len(files) > 40:
            doc.add_paragraph(f"Primi 40 file su {len(files)}.").runs[0].font.size = Pt(9)
    else:
        doc.add_paragraph("Nessun file di dati trovato nelle cartelle di output al momento della generazione del report.")
    doc.add_heading("Tabella completa degli indicatori", 2)
    t = pd.DataFrame([{"Indicatore": R.label(v), "Unità": R.ud(r["unita"]), "Storico media ± σ": f"{R.fnum(r.h_mean, 2)} ± {R.fnum(r.h_std, 2)}", "Futuro media ± σ": f"{R.fnum(r.f_mean, 2)} ± {R.fnum(r.f_std, 2)}",
                       "Δ": f"{r.delta:+.2f}".replace(".", ","), "Δ %": R.fnum(r.delta_pct, 0) if np.isfinite(r.delta_pct) else "-", "Nota": "entro variabilità" if r.rumore else ""} for v, r in tab.iterrows()])
    R._table(doc, t, widths=[4.6, 1.5, 3, 3, 1.4, 1.2, 2.3], size=7)
    doc.add_paragraph("Media e deviazione standard (σ) tra gli anni di ciascuna finestra, calcolate sulla media d'area.").runs[0].font.size = Pt(9)
    if risk is not None and len(risk):
        doc.add_heading("Tabella completa del rischio per zona", 2)
        df = pd.DataFrame(risk.drop(columns=[c for c in risk.columns if c == "geometry"])).copy()
        if sens is not None and "R_p5" in getattr(sens, "columns", []) and "zone_id" in df.columns:
            s2 = sens.reindex(df["zone_id"].values)
            df["R_p5"], df["R_p95"] = s2["R_p5"].values, s2["R_p95"].values
        for c in df.columns:
            if pd.api.types.is_float_dtype(df[c]):
                df[c] = df[c].map(lambda x: R.fnum(x, 2))
        cols = list(df.columns)
        for i in range(1, max(len(cols), 2), 7):
            R._table(doc, df[[cols[0]] + cols[i:i + 7]].head(60), size=7)
        if len(df) > 60:
            doc.add_paragraph(f"Prime 60 zone su {len(df)}; elenco completo nel file Excel.").runs[0].font.size = Pt(9)


def add_method_sections(doc, n, tab, cards, risk, sens, outdir, report_path, images_dir, png_dir, figures, cards_extra=None):
    """Aggiunge copertura, formule, riferimenti, limiti, output grafici e output dati; restituisce l'ultimo numero di sezione usato."""
    names = list(tab.index) + [c["var"] for c in (cards or []) if c["kind"] == "oraria"] + [c["var"] for c in (cards_extra or [])]
    has_risk = risk is not None and len(risk)
    multi = has_risk and (getattr(risk, "attrs", None) or {}).get("modello") == "multi"
    groups = [g for g in GROUPS if (not g.get("multi") or multi) and (g["always"] or (g["risk"] and has_risk) or (not g["risk"] and _present(g, names)))]
    order = []
    for g in groups:
        for r in g["refs"]:
            if r not in order:
                order.append(r)
    num = {r: i + 1 for i, r in enumerate(order)}
    dirs = [images_dir, png_dir, Path(outdir) if outdir else None, Path(report_path).parent]
    n += 1; doc.add_heading(f"{n}. Copertura del report", 1)
    doc.add_paragraph("Verifica automatica di cosa contiene questo report rispetto ai risultati dell'elaborazione."); coverage(doc, tab, cards, risk, cards_extra)
    n += 1; doc.add_heading(f"{n}. Formule e metodi di calcolo", 1)
    doc.add_paragraph("Formule dei calcoli usati per gli indicatori presenti in questo report. T = temperatura a 2 m, Td = temperatura di rugiada, RH = umidità relativa, v10 = velocità del vento a 10 m, h = ora, d = giorno UTC.")
    add_formulas(doc, groups, names, num, n)
    n += 1; doc.add_heading(f"{n}. Riferimenti", 1); add_references(doc, order)
    n += 1; doc.add_heading(f"{n}. Limiti dell'approccio", 1); add_limits(doc, groups, risk)
    n += 1; doc.add_heading(f"{n}. Output grafici", 1); add_graphic_outputs(doc, dirs, figures)
    n += 1; doc.add_heading(f"{n}. Output in forma di dati", 1); add_data_outputs(doc, dirs, tab, risk, sens)
    return n
