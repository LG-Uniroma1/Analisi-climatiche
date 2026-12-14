# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Sezioni di metodo del report Word: copertura, formule, riferimenti, limiti dell'approccio, output grafici e output in forma di dati.
Le formule e i limiti sono testi fissi (non generati da un modello linguistico) coerenti con indicatori/VERIFICA_E_LIMITI.md e docs/VERIFICA_SCIENTIFICA.md;
compaiono solo i gruppi relativi agli indicatori presenti nel report. I riferimenti sono quelli citati nelle schede; ISO 7243 e il polinomio UTCI non sono stati riletti sul testo originale
(Thorsson et al. 2007 e ISO 7726 verificati solo in parte: vedi docs/VERIFICHE_E_CANDIDATI.md). Formule del rischio e della geometria solare verificate sul codice il 28/11/2026. Nessuna validazione con dati Earth Data Hub reali.
"""
from pathlib import Path
import numpy as np
import pandas as pd
from docx.shared import Cm, Pt
import edh_labels as LB
import edh_nd as ND
import edh_bibliografia as B

REFS = {k: B.formatta(k) for k in B.chiavi("L")}     # derivato dal registro unico (edh_bibliografia.REG): una sola fonte di verita
GEN = ["Cella del modello di circa 5 km (0,044 gradi), media di cella: non rappresenta il microclima del sito (edifici, alberi, superfici).",
       "Un solo modello (IFS-NEMO, Climate DT) e un solo scenario (SSP3-7.0): la differenza futuro-storico non include l'incertezza tra modelli e scenari.",
       "Finestre di {ANNI}: la variabilità interna del clima è solo parzialmente campionata; non è calcolata alcuna significatività statistica (si segnala solo se la variazione è entro la deviazione standard interannua storica).",
       "Dati del modello non corretti con osservazioni: valori assoluti e conteggi sopra soglia sono sensibili al bias; le differenze futuro-storico sono più robuste.",
       None]   # ultimo limite generato da edh_report_stato.limite_dati (dipende dall'esito reale della validazione ERA5)
DAILY = ["Massimi e minimi giornalieri derivano da 24 valori istantanei orari: sottostimano gli estremi reali.",
         "Il giorno è il giorno UTC, non quello locale (scarto di 1-2 ore per l'Italia)."]


def _g(name, exact, prefix, formulas, refs, limits, daily=False, always=False, risk=False, multi=False, ctx_key=None):
    """refs e mantenuto per compatibilita ma e ricalcolato dai tag di TAGS (unione nell'ordine di prima citazione)."""
    return dict(name=name, exact=set(exact), prefix=tuple(prefix), formulas=formulas, refs=refs, limits=limits, daily=daily, always=always, risk=risk, multi=multi, ctx_key=ctx_key)


GROUPS = [
    _g("Temperatura: media, massimi e minimi annuali", ("tmean", "TXx", "TNx", "TNn"), (),
       ["tmean = (1/N) Σ_h T2m(h)", "Tmax,d = max_h T2m(h) nel giorno d;  Tmin,d = min_h T2m(h) nel giorno d  (24 valori orari per giorno UTC)", "TXx = max_d Tmax,d;  TNx = max_d Tmin,d;  TNn = min_d Tmin,d  (annuali)"],
       ["etccdi"], ["TXx, TNx e TNn sono definiti su base mensile da ETCCDI: qui sono annuali."], daily=True),
    _g("Conteggi di giorni e notti con soglia", ("summer_days", "hot_days", "very_hot_days", "tropical_nights", "frost_days"), (),
       ["summer_days = #{d : Tmax,d > 25 °C}  (SU)", "hot_days = #{Tmax,d > 30 °C};  very_hot_days = #{Tmax,d > 35 °C}", "tropical_nights = #{d : Tmin,d > 20 °C}  (TR);  frost_days = #{d : Tmin,d < 0 °C}  (FD)"],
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
       ["RRd = Σ_h pr_mm_h(h)  (mm/giorno UTC);  prcptot = Σ_d RRd  (tutti i giorni)", "prcptot_etccdi = Σ_d RRd sui giorni con RRd ≥ 1 mm  (PRCPTOT ETCCDI)", "rx1day = max_d RRd;  rx5day = max_d Σ_{i=0..4} RRd−i;  heavy_rain_days = #{d : RRd ≥ 20 mm}  (R20mm)", "cdd_dry = lunghezza massima di sequenze con RRd < 1 mm  (CDD ETCCDI);  wet_days = #{d : RRd ≥ 1 mm}"],
       ["etccdi"], ["La precipitazione totale annua somma tutti i giorni (definizione del progetto); quella ETCCDI somma solo quelli con RR ≥ 1 mm come ETCCDI PRCPTOT; Rx1day e Rx5day sono mensili in ETCCDI, qui annuali.", "Un modello a 5 km non risolve i temporali convettivi: intensità estreme probabilmente sottostimate.", "Unità e intervallo di media del flusso di precipitazione non verificati sui dati."], daily=True),
    _g("Variabili orarie di base", ("t2m_c", "rh", "rh_mean", "wind10", "wind_mean", "wind_max", "wdir", "pr_mm_h"), (),
       ["RH = 100 · exp(17,62 Td/(243,12 + Td)) / exp(17,62 T/(243,12 + T)),  limitata a [0, 100] %,  con Td ≤ T   (T, Td in °C; forma di Magnus con i coefficienti di Sonntag)", "wind10 = √(u² + v²);  wdir = (270° − atan2(v, u)) mod 360°;  pr_mm_h = flusso [kg m⁻² s⁻¹] · 3600"],
       [], ["La media annua di RH non è pesata per la temperatura.", "Il vento è la media oraria di cella a 10 m, non una raffica.", "La direzione del vento va mediata sui campioni, non sugli angoli."]),
    _g("Indice di calore (Heat Index NWS)", (), ("heat_index", "h_heat_index"),
       ["Con T in °F e RH in %: HI = −42,379 + 2,04901523 T + 10,14333127 RH − 0,22475541 T·RH − 6,83783·10⁻³ T² − 5,481717·10⁻² RH² + 1,22874·10⁻³ T²·RH + 8,5282·10⁻⁴ T·RH² − 1,99·10⁻⁶ T²·RH²", "Formula semplice (Steadman): HI_s = 0,5 [T + 61 + 1,2 (T − 68) + 0,094 RH];  vale HI = HI_s se (HI_s + T)/2 < 80 °F, altrimenti HI è la regressione con le correzioni seguenti", "Correzioni: se RH < 13% e 80 ≤ T ≤ 112 °F si sottrae ((13 − RH)/4) √((17 − |T − 95|)/17); se RH > 85% e 80 ≤ T ≤ 87 °F si somma ((RH − 85)/10)((87 − T)/5)", "h_heat_index_geS = #{h : HI(h) ≥ S}, S = 32 e 39 °C"],
       ["rothfusz", "steadman79"], ["Definito all'ombra con vento debole: non include radiazione.", "Le soglie di 32 e 39 °C sono scelte del progetto, non verificate rispetto alle categorie NWS.", "Le classi dei grafici CMCC (26,7/32,2/40,6 °C = 80/90/105 °F) corrispondono alla scala del grafico NOAA consultato; la scala NWS riportata oggi da fonti secondarie usa 80/90/103/125 °F (27/32/39/52 °C) e i grafici non hanno la classe oltre 130 °F."]),
    _g("Humidex", ("humidex",), (),
       ["e = 6,11 · exp[5417,753 (1/273,16 − 1/(273,15 + Td))];  Humidex = T + 0,5555 (e − 10)   (T, Td in °C; e in hPa)"],
       ["humidex"], ["Non include radiazione né vento."]),
    _g("Temperatura di bulbo umido (Stull)", ("twb",), (),
       ["Tw = T atan[0,151977 (RH + 8,313659)^½] + atan(T + RH) − atan(RH − 1,676331) + 0,00391838 RH^{3/2} atan(0,023101 RH) − 4,686035   (T in °C, RH in %, con RH limitata a 5-99 %)"],
       ["stull"], ["Pressione standard a livello del mare; errori maggiori con RH molto bassa e T alta.", "È un bulbo umido psicrometrico, non il bulbo umido naturale del WBGT."]),
    _g("Temperatura apparente (Steadman/BoM)", ("apparent_t",), (),
       ["e = (RH/100) · 6,105 · exp(17,27 T/(237,7 + T));  AT = T + 0,33 e − 0,70 ws − 4,00   (ws in m/s a 10 m)"],
       ["steadman84"], ["Versione senza radiazione; usa il vento a 10 m invece di quello a quota ridotta."]),
    _g("WBGT all'ombra", (), ("wbgt_shade", "h_wbgt_shade"),
       ["WBGT = 0,7 Tnw + 0,3 Tg, con Tg = Ta (nessun carico solare) e Tnw dal bilancio di energia del bulbo umido naturale di Liljegren senza radiazione (metodo predefinito WBGT_METODO = «liljegren»; pressione dalla quota, vento portato da 10 a 2 m con profilo neutro 0,25)", "Con WBGT_METODO = «approssimato»: Tnw ≈ Tw di Stull (bulbo umido psicrometrico), come nelle versioni precedenti", "h_wbgt_shade_geS = #{h : WBGT(h) ≥ S}, S = 28 e 31 °C"],
       ["iso7243", "liljegren", "stull"], ["Senza radiazione solare: non descrive l'ombra parziale con radiazione diffusa o riflessa, né ostacoli e vegetazione.", "Soglie di convenzione del progetto, non verificate rispetto ai limiti di esposizione lavorativa."]),
    _g("UTCI all'ombra", ("utci", "utci_h_classi"), ("h_utci_shade_ge", "utci_h_"),
       ["UTCI = f(Ta, Tmr − Ta, v10, RH): polinomio di Bröde et al., calcolato con pythermalcomfort con Tmr = Ta (nessuna radiazione)", "h_utci_shade_geS = #{h : UTCI(h) ≥ S}, S = 32, 38 e 46 °C"],
       ["utci", "pytc"], ["Senza il sole sottostima lo stress in pieno sole.", "limit_inputs=False: fuori dal dominio (Tmr − T tra −30 e +70 K) il valore non è segnalato."]),
    _g("Geometria solare e campi radiativi", ("campi_radiativi", "geometria_solare"), ("tmr_", "wbgt_sun", "utci_sun", "utci_shade_tmr", "h_tmr_", "h_wbgt_sun", "h_utci_sun", "h_utci_shade_tmr"),
       ["Γ = 2π/365 · (giorno_dell'anno − 1 + (ora − 12)/24);  δ = 0,006918 − 0,399912 cosΓ + 0,070257 sinΓ − 0,006758 cos2Γ + 0,000907 sin2Γ − 0,002697 cos3Γ + 0,00148 sin3Γ   (ora in UTC, spostata di offset_min: +30 min per i flussi del Climate DT, −30 min per ERA5)", "Equazione del tempo E = 229,18 (0,000075 + 0,001868 cosΓ − 0,032077 sinΓ − 0,014615 cos2Γ − 0,040849 sin2Γ)  [minuti]", "Tempo solare vero tst = ora·60 + E + 4 · lon  [minuti];  angolo orario ω = tst/4 − 180  [gradi];  cos z = sin φ sin δ + cos φ cos δ cos ω;  elevazione el = arcsin(cos z)", "I0h = S0 [1 + 0,033 cos(2π J/365)] max(cos z, 0),  S0 = 1361 W m⁻²;  kt = GHI/I0h  (ore con cos z > 0,05; limitato a 0-1,2)", "Frazione diffusa (Erbs), kd = 1 − 0,09 kt (kt ≤ 0,22); 0,9511 − 0,1604 kt + 4,388 kt² − 16,638 kt³ + 12,336 kt⁴ (0,22 < kt ≤ 0,80); 0,165 (kt > 0,80)  (kt limitato a 0-1 nella funzione);  diffusa D = kd · GHI;  diretta orizzontale = GHI − D;  I = diretta orizzontale / cos z  (massimo 1,2 S0)"],
       ["spencer", "erbs"], ["Precisione della posizione solare di circa 0,5°.", "Radiazione dal dataset standard (circa 0,35-0,44°) interpolata; unità e intervallo di media dei flussi non verificati; offset temporale +30 min per il Climate DT (flusso medio dell'ora che inizia al timestamp; edh_radiation.OFFSET_CLIMATE_DT), ricavato da una sola verifica di correlazione su Roma, 1-5 luglio 2010, non su un anno intero."]),
    _g("Temperatura media radiante (Tmr)", (), ("tmr_", "h_tmr_"),
       ["S = a_k [0,5 (D + R) + f_p I] + ε_p · 0,5 (Ld + Lu);  Tmr = (S/(ε_p σ))^{1/4} − 273,15   (D diffusa, R riflessa, I diretta normale, Ld/Lu radiazione lunga discendente/ascendente)", "a_k = 0,7;  ε_p = 0,97;  σ = 5,67·10⁻⁸ W m⁻² K⁻⁴;  f_p = 0,308 cos[el (0,998 − el²/50000)]  (persona in piedi, el = elevazione solare)", "All'ombra (svf = 0,5): Ld' = svf · Ld + (1 − svf) · 0,95 σ T⁴;  D' = svf · D;  diretta = 0;  R e Lu non ridotti  (T = temperatura dell'aria in K)", "h_tmr_sun_geS = #{h : Tmr(h) ≥ S}, S = 55 e 60 °C (soglie di progetto)"],
       ["thorsson"], ["Nessun ostacolo (edifici, alberi); persona in piedi con parametri fissi.", "All'ombra: fattore di vista del cielo uniforme (svf = 0,5) con refl e lu non ridotti, probabile sovrastima di Tmr (non quantificata)."]),
    _g("WBGT al sole", (), ("wbgt_sun", "h_wbgt_sun"),
       ["Metodo predefinito (WBGT_METODO = «liljegren»): Tg e Tnw dal bilancio di energia di globo nero (D = 0,0508 m, ε = 0,95, albedo 0,05) e stoppino (D = 0,007 m, L = 0,0254 m, ε = 0,95, albedo 0,4) con GHI, quota diretta f_dir = diretta/GHI (limitata a 0-0,9, nulla con il sole sotto 0,5° d'altezza), vento a 2 m, pressione dalla quota, albedo del suolo nella radiazione riflessa (globo e stoppino) = albedo di zona (Sentinel-2, poi tabella per classe) se WBGT_ALBEDO_SUOLO = True (predefinito dal 14/12/2026) e la zona ha un'albedo, altrimenti il valore fisso 0,45 di Liljegren et al. (2008) (iterazione fino a 0,02 K)", "WBGT = 0,7 Tnw + 0,2 Tg + 0,1 Ta;  h_wbgt_sun_geS = #{h : WBGT(h) ≥ S}, S = 28 e 31 °C", "Con WBGT_METODO = «approssimato» (versioni precedenti): Tg da Tmr (convezione forzata, ISO 7726, D = 0,15 m, ε = 0,95, vento minimo 0,3 m/s):  Tg⁴ + c (Tg − Ta) = Tmr⁴,  c = 1,1·10⁸ v^{0,6}/(ε D^{0,4});  Tnw ≈ Tw di Stull"],
       ["iso7243", "iso7726", "liljegren"], ["Il vento a 10 m è portato a 2 m con il profilo di potenza di Liljegren (classi di stabilità di Pasquill, terreno urbano).", "L'albedo del suolo è quella della zona (media d'area, non della superficie che irradia la persona) e non cambia l'albedo del globo (0,05) né quella dello stoppino (0,4): con WBGT_ALBEDO_SUOLO = False o senza albedo di zona vale 0,45, e i risultati sono quelli delle versioni precedenti al 14/12/2026.", "Nessun ostacolo né vegetazione; la quota diretta è quella del dataset di radiazione (ERA5: misurata dal modello; altrimenti stimata con Erbs). Il porting è verificato contro thermofeel (ECMWF) nei test, non contro misure di campo.", "Il metodo approssimato sottostimava la WBGT al sole di circa 3-4 °C rispetto a Liljegren (esempi di Roma, estate): le soglie 28 e 31 °C erano raggiunte molto meno."]),
    _g("UTCI al sole", (), ("utci_sun", "utci_shade_tmr", "h_utci_sun", "h_utci_shade_tmr"),
       ["UTCI = f(Ta, Tmr − Ta, v10, RH) con Tmr da radiazione (sole) o con fattore di vista ridotto (ombra)", "h_utci_sun_geS, h_utci_shade_tmr_geS = #{h : UTCI(h) ≥ S}, S = 32 e 38 °C"],
       ["utci", "pytc"], ["Eredita tutti i limiti di Tmr.", "Ore fuori dominio UTCI non segnalate; conteggi molto sensibili al bias di radiazione e temperatura del modello."]),
    _g("Indicatori combinati sole/ombra", (), ("h_utci_ge", "h_wbgt_ge"),
       ["x = (1 − s) · x_sole + s · x_ombra,  s = quota di ombra della zona (ombra_pct/100)"],
       [], ["Miscela lineare di conteggi di ore: approssimazione, non una media fisica; s è un parametro unico per zona."]),
    _g("Rischio da caldo (H × E × V)", (), (),
       ["H = Σ_i (w_i/Σw) · n_i,  n_i = min(c, max(0, (x_i − lo_i)/(hi_i − lo_i))) con tetto tecnico c = 3,0 (PERICOLO_CAP; con PERICOLO_OLTRE_SATURAZIONE = False: c = 1), quindi n_i > 1 oltre il limite alto del range con la stessa pendenza;  x_i = indicatore di pericolo medio sulla zona (media pesata per area delle celle), lo/hi = intervalli fissi, w_i = pesi; indicatori mancanti esclusi con avviso e pesi rinormalizzati", "E e V = media pesata dei punteggi delle componenti disponibili (normalizzazione assoluta [lo, hi] oppure min-max tra le zone, con direzione ±1)", "R = [max(0,02; H) · max(0,02; E) · max(0,02; V)]^{1/3}  (media geometrica con esponenti uguali e pavimento 0,02);  dR = R_futuro − R_storico;  E e V restano in [0, 1], H può superare 1 (massimo c = 3,0): R ≤ c^{1/3} ≈ 1,44 (geometrico), R ≤ c (prodotto), R ≤ (c + 2)/3 (somma)", "Classi di R: (0; 0,2], (0,2; 0,4], (0,4; 0,6], (0,6; 0,8], (0,8; 1] = molto basso, basso, medio, alto, molto alto; oltre 1: (1; 1,25] = alto (oltre il range), (1,25; 1,5] = severo, (1,5; 2] = estremo, > 2 = critico", "Predefiniti (segnaposto): H = 0,25 h_utci_ge32 [0-900 h] + 0,15 h_utci_ge38 [0-300] + 0,20 h_wbgt_ge28 [0-400] + 0,10 h_wbgt_ge31 [0-100] + 0,15 tropical_nights [0-60] + 0,15 heatwave_days [0-40]; E = densità 0,5 [0-10000 ab/km²] + funzioni sensibili 0,5 (relativa); V = anziani 0,35 [0-40%] + impermeabilizzazione 0,35 [0-100%] + verde 0,30 [0-100%, direzione inversa]", "Sensibilità: pesi di H e delle componenti E/V moltiplicati per fattori lognormali (σ = 0,4), 500 estrazioni; per zona media, 5° e 95° percentile di R futuro e rango mediano", "Valori effettivi in edh_risk_sun.HAZARD_SUN_CFG, edh_risk_norm.EV_SPEC ed eventuali configurazioni passate a run_risk"],
       ["ipcc"], ["Pesi, intervalli e normalizzazioni sono segnaposto non calibrati: l'ordinamento delle zone dipende da queste scelte.", "E e V sono costanti nel tempo: dR riflette solo la variazione del pericolo.", "Le funzioni sensibili usano la normalizzazione min-max tra zone: non calcolabile con una sola zona.", "Indice di screening relativo, non una probabilità né un danno atteso."], risk=True),
    _g("Rischio a sotto-indici (modello multi)", (), (),
       ["Punteggio di un indicatore di pericolo: n_i = min(c, max(0, (x_i − lo_i)/(hi_i − lo_i))) con range assoluti e tetto c = 3,0 (senza massimo a 1: prolungamento lineare oltre il limite alto); E, V, mobilità e informativi restano in [0, 1]; lo > hi = «valore basso è peggio» (precipitazione totale, indice di aridità, bilancio idrico)",
        "Sotto-indice di pericolo: S_k = Σ_i (w_ki/Σ_presenti w_k) · n_i; indicatori assenti o senza valori esclusi, pesi rinormalizzati sugli altri (con avviso)",
        "H del rischio complessivo = (0,60 S_caldo diurno + 0,40 S_caldo notturno) / somma dei pesi presenti: SOLO il caldo; R = H · E · V con il metodo scelto (geometrico, prodotto o somma), come nel modello standard",
        "Pericoli a parte: H_k = S_k e R_k = H_k · E · V per precipitazioni intense, siccità e aridità, vento, incendi (FWI); NON entrano in R complessivo e non sono mediati tra pericoli",
        "Siccità e aridità: oltre a periodo secco, precipitazione, aridità e bilancio idrico entrano SPEI12_mesi_secchi (mesi per anno con SPEI a 12 mesi ≤ −1, range 2-8, peso 0,12) e SPEI12_min (minimo annuo, range −1 → −2, peso 0,08); escluse con avviso se il periodo di base ha meno di 10 anni (valori non stimati)",
        "Incendi: S = 0,60 · n(FWI_giorni_alto; 0-90 giorni) + 0,40 · n(FWI_max; 11,2-70), con 11,2, 21,3 e 70 limiti delle classi di pericolo EFFIS; range e pesi sono scelte di progetto. Con la correzione di quota il FWI è quello della cella, non per coppia zona-cella",
        "Funzioni sensibili = Σ_c n_c · p_c (n_c = punti della categoria c nella zona, p_c = peso per punto: ospedali 1,5, strutture per anziani 1,5, scuole 1,0), poi normalizzazione min-max tra le zone; un conteggio mancante non vale zero",
        "Popolazione, servizi sensibili, suolo e verde, energia (CDD/HDD): punteggi 0-1 descrittivi, fuori dal rischio",
        "Pesi ottimizzati (opzionali, sempre accanto ai preimpostati): uguali = 1/n nel gruppo", "Pesi di entropia: e_j = −(1/ln m) Σ_i p_ij ln p_ij,  p_ij = x_ij/Σ_i x_ij,  w_j = (1 − e_j)/Σ_j(1 − e_j)", "Pesi CRITIC: C_j = σ_j Σ_k (1 − r_jk),  w_j = C_j/Σ C  (r = correlazione di Pearson tra indicatori)", "Monte Carlo: pesi moltiplicati per fattori lognormali (limite ±50%);  proposta = estrazione con il rango delle zone più stabile (correlazione di Spearman media tra graduatorie)"],
       ["critic", "entropia", "ipcc", "etccdi27", "nairn", "lancet", "unccd", "fao56", "eurostat_dd"],
       ["Pesi e range sono scelte non validate (impostazione proposta dal proprietario, 8/12/2026); i range dei nuovi indici sono segnaposto.",
        "Doppio conteggio: le ore ≥ 38 sono comprese nelle ore ≥ 32, UTCI e WBGT sono correlati, heat index e WBGT massimi si sovrappongono alle soglie; l'ombra è in H e non in V. Alternativa non implementata: bande disgiunte (32-38 e ≥ 38).",
        "Entropia e CRITIC dipendono dalla dispersione tra le zone: con poche zone distinte (meno di 5) restano i pesi preimpostati; i punteggi con molti zeri deformano l'entropia.",
        "Il Monte Carlo propone pesi che stabilizzano la graduatoria, non pesi corretti: nessuna validazione; i pesi ottimizzati non sono mai applicati senza essere dichiarati.",
        "Capacità e occupazione delle strutture non sono note e non sono stimate; i conteggi dipendono dalla completezza di elenchi ufficiali e OpenStreetMap."], risk=True, multi=True),
    _g("Indici ETCCDI aggiuntivi: temperatura", ("ID", "GSL", "TXn", "TX10p", "TN10p", "TX90p", "TN90p", "WSDI", "CSDI", "DTR"), (),
       ["ID = #{d : Tmax,d < 0 °C};  TXn = min_d Tmax,d;  DTR = media_d (Tmax,d − Tmin,d)",
        "GSL (emisfero Nord) = fine − inizio + 1;  inizio = primo giorno del primo periodo di almeno 6 giorni consecutivi con Tmedia > 5 °C prima del 1 luglio;  fine = giorno che precede il primo periodo di almeno 6 giorni con Tmedia < 5 °C dal 1 luglio (ultimo giorno dell'anno se non c'è);  Tmedia = media di 24 valori orari",
        "Soglia di calendario: P_d = quantile di tipo 8 dei valori della finestra centrata di 5 giorni su tutti gli anni del periodo di base (366 soglie)",
        "TX90p = 100 · #{d : Tmax,d > P90_d} / giorni validi;  TN10p = 100 · #{d : Tmin,d < P10_d} / giorni validi (analoghi TX10p, TN90p)",
        "WSDI = giorni in sequenze di almeno 6 con Tmax,d > P90_d;  CSDI = giorni in sequenze di almeno 6 con Tmin,d < P10_d",
        "Bootstrap (opzionale) per un anno j della base di n anni: per ogni altro anno k ≠ j si ricalcolano le soglie sostituendo l'anno j con l'anno k (n − 1 serie di soglie); l'indice dell'anno j è la media degli n − 1 valori"],
       ["etccdi27", "climdex"], ["I percentili sono calcolati sul periodo di base dichiarato nella sezione dedicata: con meno di 30 anni sono meno stabili.", "Bootstrap di Zhang et al. (2005) per gli anni interni alla base solo con INDICI_BOOTSTRAP_ZHANG = True e solo per TX10p, TX90p, TN10p e TN90p (WSDI e CSDI restano senza): spento per default, i valori dentro la base sono lievemente distorti.", "GSL solo per l'emisfero Nord; TX90p e simili sono percentuali di giorni, non conteggi."], daily=True),
    _g("Indici ETCCDI aggiuntivi: precipitazione", ("R10mm", "SDII", "CWD", "R95pTOT", "R99pTOT"), (),
       ["R10mm = #{d : RR,d ≥ 10 mm};  SDII = Σ RR,d / #{d : RR,d ≥ 1 mm} sui giorni con RR,d ≥ 1 mm;  CWD = massimo numero di giorni consecutivi con RR,d ≥ 1 mm",
        "R95pTOT = Σ RR,d dei giorni con RR,d > P95 dei giorni umidi del periodo di base;  R99pTOT analogo con P99"],
       ["etccdi27", "climdex"], ["La precipitazione giornaliera deriva dal tasso medio orario del modello (avg_tprate) e non da pluviometri: i giorni con almeno 1 mm sono sensibili al bias del modello.", "Il percentile è calcolato sui giorni umidi del periodo di base."], daily=True),
    _g("Ondate di calore: EHF", ("EHF_max", "EHF_giorni", "EHF_severi", "EHF_estremi"), (),
       ["T̄3,i = media(T_i, T_i+1, T_i+2) con T = temperatura media giornaliera DMT_d = (Tmax,d + Tmin,d+1)/2 (default dmt_modo = max_poi_min; in alternativa (Tmax + Tmin)/2 dello stesso giorno o la media di 24 valori orari);  T95 = 95° percentile di T nel periodo di base",
        "EHI_sig = T̄3,i − T95;  EHI_accl = T̄3,i − media(T_i−30 … T_i−1);  EHF = EHI_sig · max(1, EHI_accl)  (°C²)",
        "EHF_giorni = giorni coperti da periodi di 3 giorni con EHF > 0;  severo se EHF ≥ EHF85 (85° percentile degli EHF positivi della base);  estremo se EHF ≥ 3 · EHF85"],
       ["nairn"], ["Definizione di Nairn e Fawcett con temperatura media giornaliera da massimi e minimi orari UTC.", "EHF_max è il massimo annuo: tra celle il massimo indica la cella più critica, non un picco d'area."], daily=True),
    _g("Ondate di calore: Lancet Countdown", ("lancet_giorni", "lancet_eventi"), (),
       ["Giorno caldo: Tmin,d e Tmax,d entrambe sopra il rispettivo 95° percentile del periodo di base",
        "Ondata = sequenza di almeno N giorni caldi (N = durata minima dichiarata nel report; 2 o 3 secondo l'edizione);  lancet_giorni = giorni in ondata;  lancet_eventi = numero di ondate"],
       ["lancet"], ["La fonte indica solo un percentile locale: il percentile è calcolato su tutti i giorni della base (opzione di calendario non usata per default).", "Non è calcolata l'esposizione della popolazione (indicatore Lancet completo): solo la parte meteorologica."], daily=True),
    _g("Evapotraspirazione e aridità", ("et0_hargreaves", "aridity_index", "cwb"), (),
       ["ET0 = 0,0023 · 0,408 Ra · (Tm + 17,8) · (Tx − Tn)^0,5  [mm/giorno];  Tm = (Tx + Tn)/2;  sommata sull'anno  (Ra in MJ m⁻² giorno⁻¹)", "Ra = (24·60/π) Gsc dr (ωs sin φ sin δ + cos φ cos δ sin ωs);  Gsc = 0,0820 MJ m⁻² min⁻¹;  dr = 1 + 0,033 cos(2π J/365);  δ = 0,409 sin(2π J/365 − 1,39);  ωs = arccos(−tan φ tan δ)",
        "cwb = P − ET0;  aridity_index = P / ET0",
        "Classi UNEP: iperarido < 0,05; arido < 0,20; semiarido < 0,50; subumido secco < 0,65; umido ≥ 0,65"],
       ["fao56", "unccd", "xclim"], ["La classificazione UNEP è definita su medie di 30 anni: il report la applica alle finestre di {ANNI} (media di finestra del cwb e di ET0), quindi è indicativa.", "ET0 di Hargreaves-Samani è stimata dalle sole temperature e in clima umido o ventoso differisce da Penman-Monteith."], daily=True),
    _g("Accumulo termico stagionale: gradi-giorno di Winkler e indice di Huglin", ("GDD_winkler", "winkler_class", "huglin"), (),
       ["GDD_winkler = Σ_apr-ott max(Tmedia − 10 °C, 0)  con Tmedia = (Tmax + Tmin)/2;  regioni I-V: limiti 1389, 1667, 1944, 2222 °C giorno (2500, 3000, 3500, 4000 °F giorno)",
        "huglin = k · Σ_apr-set max([(Tmedia − 10) + (Tmax − 10)]/2, 0);  k = 1,00 fino a 40° di latitudine, 1,02 (42°), 1,03 (44°), 1,04 (46°), 1,05 (48°), 1,06 (50°), non calcolato oltre 50°"],
       ["winkler", "oiv", "xclim"], ["Solo emisfero Nord.", "La regione Winkler è una classe: nel report è calcolata sulla media di finestra, mai come media di classi."], daily=True),
    # indici bioclimatici e mensili (sviluppo_indici)
    _g("Variabili bioclimatiche (BIO1-BIO19)", tuple(f"BIO{i}" for i in range(1, 20)), (),
       ["Dalle medie mensili di finestra: Tx_m, Tn_m = medie mensili di Tmax,d e Tmin,d;  Tm_m = (Tx_m + Tn_m)/2;  P_m = precipitazione totale mensile, mediate sugli anni della finestra",
        "BIO1 = media_m Tm_m;  BIO2 = media_m (Tx_m − Tn_m);  BIO3 = 100 · BIO2/BIO7;  BIO4 = deviazione standard (popolazione) dei 12 Tm_m (senza il fattore 100 di WorldClim);  BIO5 = max_m Tx_m;  BIO6 = min_m Tn_m;  BIO7 = BIO5 − BIO6",
        "Trimestri = 3 mesi consecutivi con passaggio dicembre-gennaio:  BIO8/BIO9 = Tm media del trimestre più piovoso/secco;  BIO10/BIO11 = Tm media del trimestre più caldo/freddo",
        "BIO12 = Σ_m P_m;  BIO13/BIO14 = P del mese più piovoso/secco;  BIO15 = 100 · σ(P_m)/(1 + BIO12/12)  (coefficiente di variazione, ANUSPLIN);  BIO16/BIO17 = P del trimestre più piovoso/secco;  BIO18/BIO19 = P del trimestre più caldo/freddo"],
       [], ["Le definizioni sono climatologiche (medie pluriennali): il report le applica alla climatologia mensile di finestra di {ANNI}, più breve dei 30 anni di WorldClim.", "BIO4 è in °C (senza il fattore 100 di WorldClim) e BIO15 usa 1 + media mensile al denominatore come ANUSPLIN, per non dividere per zero in clima arido."], daily=True),
    _g("Aridità classica: De Martonne, Lang, Emberger", ("demartonne", "demartonne_class", "lang", "lang_class", "emberger_q2", "emberger_class"), (),
       ["demartonne = P/(T + 10)  (P = precipitazione annua in mm, T = temperatura media annua in °C);  classi: arido < 10, semiarido < 20, mediterraneo < 24, semiumido < 28, umido < 35, molto umido ≤ 55, estremamente umido > 55 (Baltas)",
        "lang = P/T  (solo per T > 0 °C);  classi: desertico < 20, semidesertico < 40, steppa e savana < 60, semiumido < 100, umido < 160, perumido ≥ 160",
        "emberger_q2 = 2000 P/(M² − m²)  con M, m = temperature assolute (K) della media delle massime del mese più caldo e della media delle minime del mese più freddo;  piani: arido < 30, semiarido < 50, subumido < 90, umido ≥ 90;  variante invernale da m: inverno molto freddo < −3, freddo < 0, fresco < 3, temperato < 7, caldo < 10, molto caldo ≥ 10 °C"],
       [], ["Gli indici classici sono definiti su medie di lunghi periodi: qui sono calcolati sulla climatologia di finestra di {ANNI} e le classi sulla media di finestra, mai come media di classi.", "I limiti del quoziente di Emberger sono indicativi: nel climagramma originale i confini dei piani bioclimatici sono curve in funzione di m, non soglie fisse."], daily=True),
    _g("Precipitazione stagionale e regime pluviometrico", ("P_inverno", "P_primavera", "P_estate", "P_autunno", "regime_pluviometrico"), (),
       ["Stagioni meteorologiche: inverno = dicembre dell'anno precedente, gennaio, febbraio;  primavera = MAM;  estate = GGL;  autunno = SON;  P_stagione = Σ P_m della stagione",
        "Regime pluviometrico = sigla delle iniziali delle quattro stagioni (I, P, E, A) ordinate per precipitazione decrescente della climatologia di finestra (es. AIPE = massimo autunnale, minimo estivo); a parità si segue l'ordine I, P, E, A",
        "Raggruppamento della sigla in 8 classi: IAPE mediterraneo, AIPE submediterraneo, APIE sublitoraneo, PAIE e PAEI prealpino, APEI subalpino, AEPI subcontinentale, EAPI continentale, ogni altra sigla «altro»"],
       [], ["Il primo inverno della serie non ha il dicembre precedente e resta vuoto.", "Il regime è una classe nominale: la differenza futuro − storico non è definita e la mappa mostra solo i due periodi."], daily=True),
    _g("Indici mensili", ("BIO1", "BIO12"), ("tm_mese_", "pr_mese_"),   # la sottosezione «Clima mensile» accompagna le variabili bioclimatiche (stessa climatologia mensile)
       ["Per ogni mese m dell'anno: tm = media_d (Tmax,d + Tmin,d)/2;  pr = Σ_d RR,d;  TXx, TNx, TXn, TNn = massimo o minimo mensile;  DTR = media mensile di Tmax,d − Tmin,d;  Rx1day = max_d RR,d;  Rx5day = massimo della somma su 5 giorni consecutivi che termina nel mese",
        "TX10p, TX90p, TN10p, TN90p mensili = percentuale dei giorni del mese oltre la soglia di calendario della base (come gli annuali)",
        "Climatologia mensile di finestra = media degli anni della finestra per ciascun mese"],
       [], ["I conteggi ETCCDI senza definizione mensile (SU, FD, TR, ID, R10mm, CWD, CDD, WSDI, CSDI, GSL) restano annuali.", "Con finestre brevi la climatologia di un singolo mese è poco stabile."], daily=True),
    # SPI, SPEI e FWI (sviluppo_fasi_bc)
    _g("Siccità: SPI e SPEI", tuple(f"{p}{n}_{x}" for p in ("SPI", "SPEI") for n in (1, 3, 6, 12) for x in ("min", "mesi_secchi")), (),
       ["Accumulo su n mesi (n = 1, 3, 6, 12):  X_n(m) = Σ degli ultimi n mesi fino al mese m;  SPI: X = precipitazione mensile P;  SPEI: X = D = P − ET0 (ET0 di Hargreaves-Samani, come nel gruppo precedente)",
        "SPI: H(x) = q + (1 − q) · F_gamma(x; α, β),  q = frazione di accumuli nulli;  per ogni mese del calendario sul periodo di riferimento:  A = ln(x̄) − media(ln x),  α = (1 + √(1 + 4A/3)) / (4A),  β = x̄/α",
        "SPEI: F(x) = [1 + (α/(x − γ))^β]^(−1)  (log-logistica a 3 parametri), parametri per ogni mese del calendario dai momenti pesati in probabilità non distorti (w0, w1, w2): β = (2 w1 − w0)/(6 w1 − w0 − 6 w2),  α = (w0 − 2 w1) β / (Γ(1 + 1/β) Γ(1 − 1/β)),  γ = w0 − α Γ(1 + 1/β) Γ(1 − 1/β)",
        "Se l'asimmetria L del campione non è positiva (β non definito) si usa la logistica generalizzata con k = −τ3 (Hosking e Wallis 1997): ripiego del progetto, indicato negli attributi",
        "Indice standardizzato = Φ⁻¹(H(x)) (SPI) o Φ⁻¹(F(x)) (SPEI), con Φ⁻¹ quantile della normale standard;  X_min = minimo dei 12 mesi dell'anno;  X_mesi_secchi = #{mesi : indice ≤ −1}"],
       ["mckee1993", "vicente2010", "begueria2014", "thom1958"],
       ["I parametri sono stimati sul periodo di base e applicati anche al futuro: se il futuro è molto più secco o più caldo l'indice scende sotto −1 più spesso, come atteso, ma dipende dalla scelta del periodo di riferimento.",
        "Con meno di 30 anni di riferimento i parametri sono instabili e le code (valori sotto −2) poco affidabili; con meno di 10 anni l'indice non è stimato. L'anno ha il valore solo se tutti i 12 mesi sono calcolabili (per n > 1 si perde il primo anno di ogni serie).",
        "ET0 di Hargreaves-Samani (solo temperature e latitudine): non è la Penman-Monteith FAO-56, che richiederebbe radiazione, umidità e vento; la scelta dell'equazione di ET0 può cambiare lo SPEI.",
        "Il ripiego sulla logistica generalizzata non è nell'articolo del SPEI; la frazione di combinazioni cella-mese che lo usano e quella di adattamenti non riusciti sono negli attributi siccita_ripiego_glo e siccita_fit_falliti.",
        "Le soglie di siccità (indice ≤ −1) sono quelle di McKee et al. 1993 e non indicano un danno: non sono confrontabili con i monitoraggi basati su dati osservati a lungo termine."], daily=True),
    _g("Pericolo di incendio: FWI canadese", ("FFMC_max", "DMC_max", "DC_max", "ISI_max", "BUI_max", "FWI_max", "FWI_giorni_alto", "FWI_giorni_molto_alto"), (),
       ["Ingressi a mezzogiorno locale: T (°C), UR (%), vento a 10 m W (km/h), pioggia P (mm) = somma delle 24 ore che terminano a mezzogiorno;  stagione dal 1 marzo al 31 ottobre, ogni anno si riparte da FFMC = 85, DMC = 6, DC = 15",
        "FFMC: m0 = 147,2 (101 − F0)/(59,5 + F0);  con P > 0,5 mm: rf = P − 0,5,  m_r = m0 + 42,5 rf e^(−100/(251 − m0)) (1 − e^(−6,93/rf))  (+ 0,0015 (m0 − 150)² √rf se m0 > 150);  m verso l'equilibrio E_d (asciugamento) o E_w (umidificazione) con costante di tempo k;  F = 59,5 (250 − m)/(147,2 + m), limitato a 101",
        "DMC: D = max(D_prec,r + 1,894 (T + 1,1)(100 − UR) L_e · 10⁻⁴, 1);  se P > 1,5 mm il termine di pioggia usa r_e = 0,92 P − 1,27;  DC: C = C_prec,r + V,  V = 0,5 (0,36 (T + 2,8) + L_f);  se P > 2,8 mm r_d = 0,83 P − 1,27;  L_e, L_f = fattori di durata del giorno del mese (valori standard di NOR-X-424)",
        "ISI = 19,115 e^(−0,1386 m) (1 + m^5,31/4,93·10⁷) e^(0,05039 W) con m = 147,2 (101 − F)/(59,5 + F);  BUI = 0,8 D C/(D + 0,4 C) se D ≤ 0,4 C, altrimenti D − (1 − 0,8 C/(D + 0,4 C)) (0,92 + (0,0114 D)^1,7)",
        "FWI: B = 0,1 ISI (0,626 BUI^0,809 + 2) se BUI ≤ 80, altrimenti 0,1 ISI · 1000/(25 + 108,64 e^(−0,023 BUI));  FWI = B se B ≤ 1, altrimenti e^(2,72 (0,434 ln B)^0,647)",
        "Indici annuali: X_max = massimo del codice X nella stagione;  FWI_giorni_alto = #{giorni : FWI ≥ 21,3};  FWI_giorni_molto_alto = #{giorni : FWI ≥ 38,0}  (classi EFFIS)"],
       ["vanwagner1987", "wang2015", "wang2015", "vanwagner1985", "vanwagner1985", "effis"],
       ["I fattori di durata del giorno sono quelli standard (circa 46° N): per l'Italia (36-47° N) sono un'approssimazione, soprattutto per DMC e DC al sud.",
        "Mezzogiorno locale approssimato al mezzogiorno solare medio arrotondato all'ora UTC; vento a 10 m del modello (non a campo aperto standard) e pioggia da tasso medio orario del modello: il FWI da dati di rianalisi non coincide con quello da stazioni.",
        "Ogni anno riparte dai valori iniziali standard (FFMC 85, DMC 6, DC 15) il 1 marzo: nessuna ricarica invernale del DC e nessun rilevamento della neve. Un giorno senza dato nella stagione rende l'anno NaN.",
        "Le classi di pericolo sono quelle EFFIS: dichiarano un pericolo meteorologico, non la probabilità di incendio, che dipende anche da combustibile reale, ignizioni e gestione. Non provato su dati EDH reali."]),
    _g("Osservazioni satellitari: NDVI, temperatura superficiale (LST) e anomalia", (), (), 
       ["NDVI = (B08 − B04)/(B08 + B04)  (Sentinel-2 L2A; solo pixel con SCL 2, 4, 5, 7)",
        "Landsat 8-9: NDVI_L = (B05 − B04)/(B05 + B04);  NDWI = (B03 − B05)/(B03 + B05);  acqua se NDWI > 0",
        "Soglie NDVI dell'emissività: NDVIs = 0,2 e NDVIv = 0,5 (valori globali di Sobrino et al. 2004); con l'opzione SOGLIE_NDVI_DA_ISTOGRAMMA = True (Sobrino et al. 2008): percentili 5 e 95 dell'NDVI estivo di zona",
        "Frazione di vegetazione dell'emissività Pv = clip[((NDVI_L − NDVIs)/(NDVIv − NDVIs))², 0, 1]",
        "Emissività ε = 0,991 (acqua, valore dello script CDSE);  εs = 0,97 se NDVI_L < NDVIs;  εv = 0,99 se NDVI_L > NDVIv;  altrimenti ε = εv Pv + εs (1 − Pv) + dε",
        "dε = (1 − εs)(1 − Pv) F εv,  F = 0,55  (con i valori predefiniti ε ≈ 0,004 Pv + 0,986, eq. 13 di Sobrino et al. 2004)",
        "Verde da NDVI [%] = 100 · clip[(NDVI − 0,2)/(0,8 − 0,2), 0, 1]²  (forma quadratica di Carlson e Ripley; estremi 0,2 del suolo [Montandon e Small: NDVI medio del suolo 0,2] e 0,8 della vegetazione piena, scelta del progetto per Sentinel-2 a 10 m; distinti da quelli dell'emissività)",
        "LST = BT/[1 + (λ BT/ρ) ln ε],  BT = temperatura di brillanza della banda 10 in kelvin,  λ = 10,895 µm,  ρ = h c/σ_B = 14 380 µm K;  LST poi in °C; nessuna correzione atmosferica",
        "LST di notte = prodotto ufficiale Sentinel-3 SLSTR L2 LST (nessuna formula del progetto)",
        "Valore di zona = mediana tra gli anni della mediana dei giorni validi (≥ 50 % di pixel validi) delle medie zonali giornaliere;  anomalia SUHI = valore di zona − media d'area pesata per superficie;  la LST e la SUHI non entrano nel rischio"],
       [], ["Una sola serie di osservazioni (anni e stagione scelti dall'utente), non omogenea con il modello climatico a 5 km: l'anomalia SUHI è relativa alle zone dell'area, non assoluta.",
            "La LST è la temperatura della superficie al passaggio del satellite (circa 10:30 locali per Landsat), non della temperatura dell'aria; senza correzione atmosferica; emissività stimata da NDVI.",
            "La LST con BT in kelvin sostituisce la forma (BT in °C) dello script CDSE: cambia i valori di circa la correzione di emissività (funzione opt-in, mai eseguita su dati reali).",
            "Le soglie NDVI 0,2 e 0,5 e le emissività 0,97 e 0,99 sono valori globali per superfici non urbane (suolo nudo, coltivi, vegetazione): su tessuto urbano, tetti e asfalto l'emissività è stimata in modo grossolano. L'emissività dell'acqua (0,991) viene dallo script CDSE. Il verde da NDVI (soglie 0,2 e 0,8) e il modulatore del pericolo (p = 0,10, s = 3 K) sono scelte di progetto non calibrate."], ctx_key="sentinel"),
    _g("Copertura erbacea e corpi idrici (Copernicus HER e High Resolution Water Layer)", (), (),
       ["Erba [%] = 100 · #{pixel di zona con HER = 1}/#{pixel validi di zona};  acqua [%] = 100 · #{pixel di zona con WL = 1 (o 253 se il mare conta)}/#{pixel validi};  valore n.d. se i pixel validi sono meno dell'80 % della zona",
        "Distanza di un pixel dal corpo idrico più vicino d(p) = min_q∈acqua ‖p − q‖ (distanza euclidea tra centri di pixel di 10 m, trasformata di distanza esatta); troncata al raggio r: d_r(p) = min(d(p), r)",
        "Distanza media di zona = media di d_r(p) sui pixel validi della zona;  distanza minima = min d(p) se ≤ r, altrimenti n.d.;  superficie entro il raggio [%] = 100 · #{d(p) ≤ r}/#{pixel validi}",
        "Suolo e verde (descrittivo) = media pesata dei punteggi di impermeabilizzazione (0,35), copertura arborea (0,30), verde da NDVI (0,30) ed erba (0,15), con direzione invertita e scala 0-100 %; i corpi idrici non entrano nel sotto-indice né nel rischio"],
       [], ["L'erba ha peso minore degli alberi perché raffredda soprattutto la superficie e poco l'aria e il comfort (Bowler et al. 2010; Armson et al. 2012): il rapporto 1:2 è una scelta di progetto non calibrata.",
            "Erba e NDVI misurano in parte la stessa vegetazione: pesi separati, sotto-indice solo descrittivo.",
            "Il raggio di 500 m è una scelta di progetto; l'effetto raffrescante dei corpi idrici (in media 2,5 K secondo la meta-analisi di Völker et al. 2013) dipende da vento, dimensione e sviluppo urbano e non è stimato qui.",
            "Provato solo su raster sintetici: servizio CDSE e dati reali non provati."], ctx_key="erba_acqua"),
    _g("Terreno: quota, pendenza ed esposizione (TINITALY, Copernicus DEM)", (), (),
       ["Quota media di zona = (1/N) Σ z(p) sui pixel validi della zona del modello digitale del terreno (10 m con TINITALY, 30 o 90 m con Copernicus DEM);  valore n.d. se i pixel validi sono meno dell'80 % della zona",
        "Pendenza  s = arctan √[(∂z/∂x)² + (∂z/∂y)²],  con ∂z/∂x e ∂z/∂y dalle differenze finite 3×3 pesate di Horn (1981): ∂z/∂x = [(c + 2f + i) − (a + 2d + g)]/(8 Δ),  ∂z/∂y = [(a + 2b + c) − (g + 2h + i)]/(8 Δ),  Δ = passo della griglia",
        "Azimut della discesa  α = atan2(−∂z/∂x, −∂z/∂y) mod 360° (da nord, in senso orario);  pixel esposto a sud o sud-ovest se 157,5° ≤ α < 247,5° e s ≥ 5°;  quota esposta [%] = 100 · #esposti/#validi",
        "Ostacolo per le ombre  H(p) = z(p) + h_edificio(p)  (modello del terreno più altezza degli edifici); la superficie H sostituisce l'altezza dei soli edifici nel calcolo geometrico dell'ombra",
        "Correzione di quota (attiva di default, solo con la quota reale della cella del clima), metodo esatto per coppia (zona, cella):  ΔT = −γ (z_zona − z_cella),  γ = 6,5 K/km;  T'(h) = T(h) + ΔT,  Td'(h) = Td(h) + ΔT  sulle serie orarie, prima di ogni indicatore (UR circa costante)",
        "Per ogni coppia c si calcolano tutti gli indicatori X_c (gradi, soglie, UTCI, WBGT, heat index, indici nuovi con soglie percentili ricalcolate sulla serie corretta);  X_zona = Σ A_c X_c / Σ A_c  sulle coppie con valore valido, A_c = area dell'intersezione zona-cella",
        "Ordine con la QDM (se attiva): la correzione di quota segue la QDM additiva, invariante a uno spostamento uniforme  QDM(x + Δ) = QDM(x),  e la quota di riferimento è l'orografia ERA5; correggere prima sarebbe annullato. Senza QDM la correzione si applica alle serie del modello e la quota di riferimento è l'orografia del modello"],
       [], ["Il terreno è quello nudo (modello del terreno): TINITALY lo è; Copernicus DEM è un modello della superficie (edifici e alberi inclusi), quindi con il ripiego le ombre dei rilievi non lo usano salvo scelta esplicita (altrimenti gli edifici sarebbero contati due volte).",
            "L'esposizione conta solo i pendii di almeno 5 gradi e gli azimut 157,5-247,5 gradi: scelte di progetto, non soglie di una norma. Le derivate dipendono dalla risoluzione (10 m TINITALY, 30 o 90 m Copernicus DEM).",
            "Le ombre dei rilievi sono calcolate solo entro la distanza massima dell'ombra e il margine di ricerca: i rilievi più lontani non proiettano ombra nel calcolo.",
            "La correzione di quota usa il gradiente standard costante (6,5 K/km): quello reale cambia con stagione, ora e area, in genere sotto il valore standard sui rilievi studiati, e con le inversioni termiche cambia segno; il punto di rugiada è spostato dello stesso ΔT (umidità relativa circa costante) e le stime di umidità lungo i versanti hanno errori di alcuni gradi; effetto città, isola di calore urbana, pressione e vento non sono corretti; la Tmr dai flussi radiativi non dipende dalla quota.",
            "Lo Sky View Factor TINITALY non è usato (immagini con contrasto modificato, solo terreno senza edifici). Provato solo con servizi simulati e piccoli ritagli reali dell'INGV; Copernicus DEM su CDSE e dati EDH reali non provati."], ctx_key="terreno"),
    _g("Accessibilità e mobilità (offerta)", (), (),
       ["Densità = N/A_km²  (fermate per modo, taxi, colonnine, stalli);  strade = km/A_km² per gruppo OSM highway",
        "Copertura a r = 300 e 500 m = area(zona ∩ ∪ buffer_r(fermate))/area(zona)",
        "Fermate duplicate (palina, piattaforma, posizione) unite se a meno di 30 m (bus, tram) o 100 m (metro, ferrovia)",
        "Tag OSM: highway=*, public_transport/railway/highway=bus_stop, amenity=taxi, amenity=charging_station, parking=*",
        "Sotto-indice «accessibilità e mobilità» = media a pesi uguali dei punteggi dei gruppi esposizione (rete stradale, sosta; l'impermeabilizzazione, già in V, ha peso 0) e capacità (copertura e densità delle fermate, ricarica, taxi, partenze GTFS; direzione invertita); punteggio = clip[(x − lo)/(hi − lo), 0, 1]"],
       [], ["Descrive l'offerta, non la domanda né l'occupazione: nessuna stima di flussi.", "I conteggi OSM dipendono dalla completezza della mappatura volontaria; i dati PUN sono dichiarati a parte e non sommati.",
            "Pesi e range del sotto-indice di mobilità sono scelte motivate ma non validate; nel notebook (predefinito) il gruppo esposizione entra in E con peso 0,05 (circa il 5 %: scelta di progetto, perché strade e sosta sono in parte ridondanti con l'impermeabilizzazione già in V, i dati OSM sono di completezza variabile e il gruppo è un correttivo, non un pilastro) e quello di capacità in V con peso 0,10 (circa il 9 %)."], ctx_key="mobilita"),
    _g("Radiazione solare CAMS: frazione diffusa locale kd(kt)", (), (),
       ["Serie oraria CAMS (Meteosat, cielo reale): GHI, BHI, DHI, BNI e TOA in Wh m⁻² su 1 h, tempo universale, periodo indicizzato sull'inizio dell'ora;  potenza media oraria [W m⁻²] = Wh m⁻² / 1 h",
        "kt = GHI/TOA;  kd = DHI/GHI;  campioni con TOA ≥ 100 W m⁻² e GHI > 0, kt limitato a [0, 1,2]",
        "Curva locale: kd*(kt_j) = mediana di kd nella classe j di kt (larghezza 0,05, almeno 30 ore per classe, almeno 6 classi e un intervallo di kt di almeno 0,5);  kd(kt) = interpolazione lineare tra le classi, costante fuori dalle classi valide",
        "Scomposizione del modello: D = kd(kt) · GHI;  I_h = GHI − D;  BNI = I_h/cos z  con kt = GHI_modello/TOA_modello; la stessa curva vale per storico e futuro",
        "Confronto climatologico con il modello nella stessa cella: bias = media(GHI_mod − GHI_CAMS) sulle 12 × 24 celle mese × ora;  RMSE = √media[(GHI_mod − GHI_CAMS)²];  stesso confronto sulle medie mensili della radiazione giornaliera [kWh m⁻² g⁻¹] e sui quantili 10, 25, 50, 75 e 90 % della radiazione giornaliera",
        "Modello di sola kt: kd = f(kt), senza predittore di variabilità né cielo sereno concomitante"],
       [], ["La curva è calibrata su pochi punti e sul periodo osservato; per il futuro si assume la stessa relazione kd–kt (nessuna osservazione CAMS dopo ieri): l'assunzione non è verificabile.",
            "CAMS è radiazione al punto interpolata da pixel Meteosat di circa 4-5 km: non coglie effetti sub-pixel (nubi, aerosol locali, rilievo) e dà un solo punto per gruppo di zone vicine.",
            "Il confronto con il Climate DT è climatologico, non ora per ora: la simulazione storica non ha corrispondenza sinottica con le osservazioni; la correlazione sulla climatologia mese × ora è dominata dal ciclo solare.",
            "kd = f(kt) è un modello di sola kt: la letteratura mostra che un predittore di variabilità e la radiazione di cielo sereno concomitante migliorano la stima (Gueymard & Ruiz-Arias 2016); con medie orarie del modello questi predittori non sono disponibili.",
            "Non provata con scaricamenti reali dall'Atmosphere Data Store nell'ambiente di sviluppo (serve la chiave ADS_API_KEY): formato del CSV letto secondo la documentazione ufficiale."], ctx_key="cams"),
    _g("Albedo a onde corte da Sentinel-2 (Bonafoni e Sekertekin 2020)", (), (),
       ["α = 0,2266 ρ(B02) + 0,1236 ρ(B03) + 0,1573 ρ(B04) + 0,3417 ρ(B08) + 0,1170 ρ(B11) + 0,0338 ρ(B12)  (riflettanze di superficie Sentinel-2 L2A; la somma dei pesi è 1; nessun termine noto)",
        "α_pixel = mediana per pixel di α sulle osservazioni estive (giugno-agosto) con SCL valida (stesse scene e stessa maschera dell'NDVI);  α_zona = media di α_pixel sui pixel validi con il centro nella zona (zona usata se almeno il 50 % dei pixel è valido)",
        "Radiazione riflessa dal suolo: R_rifl = α_zona · GHI al posto di GHI − SW netta (albedo implicita della cella del Climate DT); la Tmr usa R_rifl come prima",
        "Confronto: stesse ore estive con GHI ≥ 600 W m⁻² del primo anno storico, Tmr, UTCI e WBGT al sole con albedo del modello e con α_zona; ΔX = X(α_zona) − X(modello)"],
       [], ["I coefficienti valgono con superficie lambertiana e cielo sereno (RMSE circa 0,02 su SURFRAD e Perugia): l'albedo è di cielo sereno all'ora delle riprese, non una media di giornata, e non considera ombre di edifici e alberi.",
            "Il sensore vede dall'alto: i tetti pesano più delle strade e delle facciate; la media di zona è una media d'area.",
            "Usata negli indicatori per coppia zona-cella (con QUOTA_CORREGGI_T applicata le coppie hanno anche la temperatura corretta; altrimenti DT = 0) e con la radiazione del modello (WITH_RADIATION); la WBGT di Liljegren non usa l'albedo del suolo e non cambia.",
            "Non provata con dati Sentinel-2 reali nell'ambiente di sviluppo (richiesta Process API verificata con risposte simulate e l'evalscript eseguito con node)."], ctx_key="albedo"),
    _g("Albedo ed emissività per classe di superficie (tabella WorldCover)", (), (),
       ["α_zona = Σ_c f_c α_c / Σ_c f_c  (somma sulle classi tabulate: alberi, arbusti, prato e coltivo, costruito, suolo nudo, acqua), con f_c = pixel WorldCover della classe / pixel con dato dentro la zona (centri dei pixel nel poligono); zona usata se almeno il 50 % dei pixel è di classi tabulate",
        "Banda: α_basso = Σ f_c α_c,basso / Σ f_c  e  α_alto = Σ f_c α_c,alto / Σ f_c (tutte le classi al minimo o al massimo nello stesso tempo: inviluppo prudente, non un intervallo statistico); centro = valore centrale della tabella",
        "Emissività di classe da MODIS banda 31 (ε31 ± rms_m_em): centro = media delle classi associate, basso = min(ε31 − rms), alto = max(ε31 + rms), arrotondati verso l'esterno a 3 decimali; costruito: 0,964 (0,956-0,972), valore di progetto invariato;  ε_zona = Σ f_c ε_c / Σ f_c (informativa)",
        "Uso nella Tmr: R_rifl = α_zona · GHI al posto di GHI − SW netta (ALBEDO_FONTE = tabella, o come ripiego delle zone senza Sentinel-2); sensibilità: Tmr con α basso, centro e alto, ampiezza ΔTmr = Tmr(α_alto) − Tmr(α_basso) e ΔTmr per 0,1 di albedo = 0,1 ΔTmr/(α_alto − α_basso)"],
       [], ["Gli estremi di albedo vengono dalle zone climatiche locali (Stewart e Oke 2012) e dal rapporto LBL; il centro è una scelta di progetto (punto medio, 0,15 per il costruito) e l'associazione di WorldCover alle LCZ è un'ipotesi.",
            "Emissività: valori di classe MODIS di banda 31 (10,78-11,28 µm), non di banda 10 di Landsat; l'associazione IGBP-WorldCover è un'ipotesi; per prato, coltivo e arbusti la tabella media il caso verde e il caso secco senza conoscere la stagione. L'emissività per classe entra nella LST (parte non costruita, EMISSIVITA_CLASSI = tabella, gruppo successivo); la Tmr non la usa.",
            "WorldCover ha una sola classe di costruito (accuratezza globale dell'utente 65,9 %, del produttore 73,2 %: rapporto di validazione v2.0): non distingue tetti, strade e piazzali; il costruito non è scomposto con la frazione impermeabile della catena CLMS/ISPRA, riportata solo come controllo.",
            "Non provata con dati reali di una zona nell'ambiente di sviluppo (lettura di tasselli WorldCover reali provata su Roma; il resto con tasselli sintetici)."], ctx_key="superfici"),
    _g("Emissività del costruito nella LST diurna (catena CLMS, ISPRA, WorldCover)", (), (),
       ["Fonte della quota costruita f_imp (EMISSIVITA_COSTRUITO = auto): la prima della catena che copre tutte le zone, senza mescolare fonti nello stesso pixel: 1. Copernicus HRL Imperviousness Density 2024 (10 m); 2. consumo di suolo ISPRA/SNPA 2024 (10 m, solo Italia); 3. ESA WorldCover 2021 (10 m, ripiego finale e fuori dall'Italia)",
        "CLMS: f_sub = IMD/100 con IMD = densità di impermeabilizzazione 0-100 % del sotto-pixel di 10 m (codici 255 «fuori area», 254 e valori oltre 100 non validi); ISPRA: f_sub = 1 se la classe è consumo di suolo permanente (edifici, strade pavimentate, ferrovia, aeroporti, porti, altre aree impermeabili o pavimentate, serre pavimentate, discariche), 0 altrimenti (reversibile, rotonde e svincoli, idrici artificiali, serre non pavimentate, non consumato); WorldCover: f_sub = 1 se la classe è 50 «Built-up», 0 altrimenti",
        "f_imp = (somma di f_sub sui sotto-pixel con dato nel pixel Landsat) / (numero di sotto-pixel con dato), con 3 × 3 sotto-pixel per pixel Landsat di 30 m allineati alla sua griglia; f_imp non definita se meno del 50 % dei sotto-pixel ha dato",
        "ε = f_imp · ε_c + (1 − f_imp) · ε_nc  con  ε_c = 0,964 (intervallo 0,956-0,972, banda 10 di Landsat 8-9); ε_nc = ε_Sobrino da NDVI (EMISSIVITA_CLASSI = nessuna) oppure l'emissività per classe della tabella (predefinito, vedi sotto); la formula non dipende dalla fonte della quota costruita",
        "Emissività per classe (EMISSIVITA_CLASSI = tabella): ε_nc = Σ n_c ε_c / Σ n_c sui sotto-pixel di 10 m di WorldCover del pixel Landsat nelle classi tabulate non costruite (alberi, arbusti, prato e coltivo, suolo nudo, acqua; costruito escluso); dove sono meno del 10 % dei sotto-pixel con dato, o WorldCover manca, ε_nc = ε_Sobrino. Valori MODIS banda 31 (10,78-11,28 µm), non banda 10 di Landsat; la corrispondenza IGBP-WorldCover è un'ipotesi",
        "1/LST_nuova = 1/LST + (λ/ρ) · ln(ε/ε_Sobrino)  con  λ = 10,895 µm e ρ = h c/k = 14 388 µm K: stessa temperatura di brillanza, stessa equazione di Sobrino con l'emissività sostituita (correzione esatta pixel per pixel)",
        "Correzione di zona (mediana pluriennale della Statistics API): ΔLST_zona = media sui pixel validi della zona di (LST_nuova − LST) della composita dell'ultima estate, sommata al valore di zona; SUHI ricalcolata come anomalia dei valori corretti"],
       [],
       ["ε_c è un valore di classe «urbano» (ASTER, MODIS) e non di materiale né della città in esame: ±0,008 su ε_c vale circa 0,6 K (a 320 K) sulla LST per f_imp = 1.",
        "CLMS Imperviousness Density 2024 è una stima della densità di sigillatura da Sentinel-2 (non una classificazione degli edifici); la validazione indipendente del prodotto 2024 risulta in sospeso sulla pagina del prodotto, quindi l'accuratezza locale non è nota.",
        "ISPRA: la classe è letta dal colore del servizio cartografico (non dal dato originale), il valore è binario a 10 m, massicciata ferroviaria e discariche contano come costruito, rotonde e svincoli no; il servizio non distingue il suolo non consumato dall'esterno dell'Italia (raster senza pixel consumati = assente).",
        "WorldCover è del 2021 e la classe Built-up ha un'accuratezza globale pari a quella della mappa (76,7 %): errori di classificazione e cambi d'uso successivi al 2021 non sono corretti; il valore di classe non distingue tetti, asfalto e calcestruzzo.",
        "Emissività per classe: valori MODIS di banda 31 e non di banda 10 di Landsat; corrispondenze IGBP-WorldCover di arbusti, prato e coltivo e suolo nudo sono ipotesi; verde e secco mediati senza stagione; la parte non costruita ha la composizione di classi di WorldCover (2021), non della fonte della quota costruita; effetto circa 0,01 su ε, cioè circa 0,6-0,7 K a 320 K.",
        "La correzione di zona usa la differenza dell'ultima estate sulla mediana pluriennale: approssimazione dichiarata (f_imp è fissa, la differenza dipende poco dalla temperatura).",
        "LST notturna Sentinel-3 SLSTR (1 km) invariata: prodotto L2 con emissività propria, pixel misto. La LST non entra nel rischio.",
        "Non provata con Landsat reali, con il servizio CLMS e con il raster ISPRA reale nell'ambiente di sviluppo (lettura dei tasselli WorldCover reali provata su Roma; richiesta Process API a due bande verificata con risposte simulate; CLMS e ISPRA con dati sintetici)."], ctx_key="emissivita"),
    _g("Correzione del bias: Quantile Delta Mapping (QDM)", (), (),
       ["τ_i = (rango_i − 0,5)/n  (rango medio nel campione futuro del gruppo mese × blocco orario;  n = numero di valori del gruppo)",
        "Additiva (temperatura):  x̂_i = F_o⁻¹(τ_i) + x_i − F_mh⁻¹(τ_i)",
        "Moltiplicativa (precipitazione, vento):  x̂_i = F_o⁻¹(τ_i) · x_i/F_mh⁻¹(τ_i),  rapporto limitato a [0, 10]",
        "F⁻¹ = quantile empirico con interpolazione lineare;  F_o = ERA5 (periodo storico),  F_mh = modello storico (Historical)",
        "Precipitazione: frequenza futura delle ore piovose = p_o · p_f/p_h  (p = quota di ore ≥ soglia in ERA5, modello storico, modello futuro);  QDM moltiplicativa solo sulle ore piovose",
        "Gruppi con meno di 200 valori (ERA5 o storico) non corretti"],
       [], ["La correzione assume stazionarietà della relazione modello-osservazioni; ERA5 non è un'osservazione diretta.", "Non corregge la dipendenza tra variabili: gli indici composti calcolati dopo la correzione ereditano questa limitazione.",
            "Non provata su dati EDH reali nell'ambiente di sviluppo."], ctx_key="qdm"),
    _g("Statistiche spaziali degli indici aggiuntivi", ("ID", "GSL", "TXn", "TX10p", "TN10p", "TX90p", "TN90p", "WSDI", "CSDI", "DTR", "R10mm", "SDII", "CWD", "R95pTOT", "R99pTOT", "EHF_max", "EHF_giorni", "EHF_severi", "EHF_estremi", "lancet_giorni", "lancet_eventi", "et0_hargreaves", "aridity_index", "cwb", "GDD_winkler", "winkler_class", "huglin")
       + tuple(f"BIO{i}" for i in range(1, 20)) + ("demartonne", "demartonne_class", "lang", "lang_class", "emberger_q2", "emberger_class", "P_inverno", "P_primavera", "P_estate", "P_autunno", "regime_pluviometrico") + tuple(f"{p}{n}_{x}" for p in ("SPI", "SPEI") for n in (1, 3, 6, 12) for x in ("min", "mesi_secchi")) + ("FFMC_max", "DMC_max", "DC_max", "ISI_max", "BUI_max", "FWI_max", "FWI_giorni_alto", "FWI_giorni_molto_alto"), (),
       ["Per ogni cella c: x_c = media di finestra dell'indice ({ANNI});  peso w_c = cos(lat_c);  celle = quelle della maschera dei centri",
        "Media d'area = Σ w_c x_c / Σ w_c;  quantile pesato q: celle ordinate per valore, posizione p_c = (Σ_{k≤c} w_k − w_c/2)/Σ w, interpolazione lineare di p_c su x_c (a pesi uguali la mediana coincide con quella semplice)",
        "Statistiche mostrate per tipo: conteggi/durate, estremi annui e continui = minimo, mediana, media, massimo;  percentuali e quantità su percentile = 1° quartile, mediana, media, 3° quartile (nessun minimo/massimo come picco assoluto);  classi = classe della media e frequenza (% area) delle classi tra le celle, mai la media delle classi"],
       [], ["Le statistiche spaziali descrivono la dispersione tra celle della media di finestra; le statistiche per cella della mappa interattiva (minimo, massimo, mediana, media tra gli anni) sono temporali e non pesate: sono due cose diverse.", "La maschera dei centri (come la media d'area esistente) può includere celle che toccano poco l'area o escluderne alcune che la intersecano."]),
    _g("Aggregazioni e differenze", (), (),
       ["Media d'area: (Σ_c cos(lat_c) x_c)/(Σ_c cos(lat_c)) sulle celle della maschera", "Statistiche per periodo: minimo, massimo, mediana, media e deviazione standard tra gli anni della finestra (storico {NH} anni, futuro {NF} anni)", "Δ = media_futuro − media_storico;  Δ% = 100 Δ/media_storico (solo per unità in rapporto);  'entro la variabilità' se |Δ| < σ_storico"],
       [], ["La variazione percentuale con base prossima a zero è instabile.", "Nessuna significatività statistica oltre il confronto con la deviazione standard interannua."], always=True),
]


# Tag di ogni formula (stesso ordine di GROUPS[...]["formulas"]): chiavi del registro (edh_bibliografia.REG, sezione L), «progetto» = scelta di progetto senza fonte,
# «def» = definizione elementare (media, somma, massimo, conteggio, differenza). Il test test_bibliografia.py verifica che ogni formula abbia un tag valido.
TAGS = {
    "Radiazione solare CAMS: frazione diffusa locale kd(kt)": ["schroedter2022, qu2017, gschwind2019, lefevre2013", "duffie", "progetto", "erbs", "def", "gueymard2016"],
    "Temperatura: media, massimi e minimi annuali": ["def", "def", "etccdi"],
    "Conteggi di giorni e notti con soglia": ["etccdi", "progetto", "etccdi"],
    "Gradi-giorno": ["def", "progetto", "eurostat_dd"],
    "Ondate di calore": ["progetto", "def"],
    "Precipitazione": ["def", "etccdi", "etccdi", "etccdi"],
    "Variabili orarie di base": ["wmo8,sonntag", "def"],
    "Indice di calore (Heat Index NWS)": ["rothfusz", "rothfusz,steadman79", "rothfusz", "progetto"],
    "Humidex": ["humidex"],
    "Temperatura di bulbo umido (Stull)": ["stull"],
    "Temperatura apparente (Steadman/BoM)": ["bom_at,steadman84"],
    "WBGT all'ombra": ["iso7243,liljegren", "stull", "progetto"],
    "UTCI all'ombra": ["utci,pytc", "progetto"],
    "Geometria solare e campi radiativi": ["spencer,noaa_solar", "spencer,noaa_solar", "noaa_solar,duffie", "duffie,kopp", "erbs"],
    "Temperatura media radiante (Tmr)": ["thorsson,lindberg", "thorsson,lindberg", "progetto", "progetto"],
    "WBGT al sole": ["liljegren", "iso7243,bom_at,progetto", "iso7726"],
    "UTCI al sole": ["utci,pytc", "progetto"],
    "Indicatori combinati sole/ombra": ["progetto"],
    "Rischio da caldo (H × E × V)": ["progetto,oecd_jrc", "progetto,oecd_jrc", "oecd_jrc,ipcc", "progetto", "progetto", "progetto", "progetto"],
    "Rischio a sotto-indici (modello multi)": ["progetto,oecd_jrc", "progetto", "progetto", "ipcc,oecd_jrc", "mckee1993,vicente2010", "effis,progetto", "progetto", "progetto", "progetto", "shannon,hwang", "critic", "spearman,progetto"],
    "Indici ETCCDI aggiuntivi: temperatura": ["etccdi27", "etccdi27", "climdex,hyndman", "etccdi27", "etccdi27", "zhang2005,xclim"],
    "Indici ETCCDI aggiuntivi: precipitazione": ["etccdi27", "etccdi27,climdex"],
    "Ondate di calore: EHF": ["nairn", "nairn", "nairn"],
    "Ondate di calore: Lancet Countdown": ["lancet", "lancet"],
    "Evapotraspirazione e aridità": ["hargreaves,fao56", "fao56", "unccd", "unccd"],
    "Accumulo termico stagionale: gradi-giorno di Winkler e indice di Huglin": ["winkler,nmsu", "huglin,oiv,xclim"],
    # indici bioclimatici e mensili (sviluppo_indici)
    "Variabili bioclimatiche (BIO1-BIO19)": ["odonnell2012,worldclim", "odonnell2012,worldclim", "odonnell2012", "odonnell2012,worldclim"],
    "Aridità classica: De Martonne, Lang, Emberger": ["demartonne1926,baltas2007", "lang1920,cesljar2021", "emberger1930,emberger_ee,pik_indici"],
    "Precipitazione stagionale e regime pluviometrico": ["def", "rapetti1989,progetto", "rapetti1989,progetto"],
    "Indici mensili": ["etccdi27", "etccdi27", "def"],
    "Siccità: SPI e SPEI": ["mckee1993,thom1958", "mckee1993,thom1958", "vicente2010,begueria2014", "progetto,vicente2010", "mckee1993,vicente2010"],
    "Pericolo di incendio: FWI canadese": ["vanwagner1987,wang2015", "wang2015,vanwagner1985", "wang2015,vanwagner1987", "wang2015,vanwagner1985", "wang2015,vanwagner1987", "vanwagner1987,effis"],
    "Osservazioni satellitari: NDVI, temperatura superficiale (LST) e anomalia": ["rouse,cdse_doc", "mcfeeters,cdse_lst", "sobrino2000,sobrino2004,sobrino2008", "sobrino2004,carlson", "sobrino2004,cdse_lst", "sobrino2004", "carlson,montandon,progetto", "artis,avdan,cdse_lst", "cdse_doc", "peng,progetto"],
    "Copertura erbacea e corpi idrici (Copernicus HER e High Resolution Water Layer)": ["progetto", "progetto", "voelker2013,progetto", "bowler2010,armson2012,progetto"],
    "Terreno: quota, pendenza ed esposizione (TINITALY, Copernicus DEM)": ["progetto", "horn1981", "progetto", "progetto", "isa,munoz2021,dutra2020,cucchi2020,kunkel1989,feld2013,rolland2003,minder2010,progetto", "progetto", "cucchi2020,weedon2014,cannon,hersbach,progetto"],
    "Accessibilità e mobilità (offerta)": ["def", "def", "progetto", "osm_wiki", "progetto,oecd_jrc"],
    "Albedo a onde corte da Sentinel-2 (Bonafoni e Sekertekin 2020)": ["bonafoni2020", "bonafoni2020,cdse_doc,progetto", "progetto", "progetto"],
    "Albedo ed emissività per classe di superficie (tabella WorldCover)": ["progetto,stewart_oke2012,bretz1992,oke1987", "progetto", "snyder1998,umep_solweig,progetto", "progetto"],
    "Emissività del costruito nella LST diurna (catena CLMS, ISPRA, WorldCover)": ["progetto", "eea_imd2024,ispra_definizioni,progetto", "progetto", "ranjbar2025,snyder1998,sobrino2004,progetto", "snyder1998,progetto", "sobrino2004", "progetto"],
    "Correzione del bias: Quantile Delta Mapping (QDM)": ["cannon", "cannon", "cannon,progetto", "hyndman,hersbach", "progetto", "progetto"],
    "Statistiche spaziali degli indici aggiuntivi": ["def", "hyndman,progetto", "progetto"],
    "Aggregazioni e differenze": ["def", "def", "def"],
}


def leggi_tag(t):
    """'a,b' -> ([chiavi registro], progetto?, definizione?)."""
    toks = [x.strip() for x in t.split(",") if x.strip()]
    return [x for x in toks if x not in ("progetto", "def")], "progetto" in toks, "def" in toks


for _g_ in GROUPS:
    _t = TAGS[_g_["name"]]
    assert len(_t) == len(_g_["formulas"]), (_g_["name"], len(_t), len(_g_["formulas"]))
    _g_["tags"] = _t
    _g_["refs"] = list(dict.fromkeys(k for t in _t for k in leggi_tag(t)[0]))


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
            ("Analisi di rischio", f"inclusa ({len(risk)} zone)" if risk is not None and len(risk) else "NON inclusa: richiede il rischio a sotto-indici (sezione 6d) e le colonne di esposizione/vulnerabilità (E/V) nelle zone")]
    R._table(doc, pd.DataFrame(rows, columns=["Voce", "Esito"]), widths=[6, 10], size=9)


def etichetta_formula(tag, num):
    """Etichetta a fine formula: «[3, 7]», «[scelta di progetto]», «[definizione elementare]» o «[3; scelta di progetto]»."""
    chiavi, prog, defi = leggi_tag(tag)
    parti = [", ".join(num[k] for k in chiavi)] if chiavi else []
    if prog:
        parti.append("scelta di progetto")
    if defi:
        parti.append("definizione elementare")
    return "[" + "; ".join(parti) + "]"


_ANNI = {"h": None, "f": None}      # anni reali delle finestre (storico, futuro), impostati dal report; senza impostazione i testi dicono 20 come prima


def imposta_anni(h0, h1, f0, f1):
    """Memorizza il numero di anni delle due finestre: i testi fissi con «{ANNI}», «{NH}», «{NF}» lo riportano (non piu 20 anni fissi)."""
    try:
        _ANNI["h"], _ANNI["f"] = int(h1) - int(h0) + 1, int(f1) - int(f0) + 1
    except (TypeError, ValueError):
        _ANNI["h"] = _ANNI["f"] = None


def anni_finestre():
    """(anni storico, anni futuro) delle finestre in uso."""
    return _ANNI["h"] or 20, _ANNI["f"] or 20


def testo_anni():
    """«6 anni» se le due finestre hanno la stessa durata, altrimenti «6 e 8 anni»."""
    nh, nf = anni_finestre()
    return f"{nh} anni" if nh == nf else f"{nh} e {nf} anni"


def sost_anni(s):
    nh, nf = anni_finestre()
    return s.replace("{ANNI}", testo_anni()).replace("{NH}", str(nh)).replace("{NF}", str(nf))


def add_formulas(doc, groups, names, num, n):
    for i, g in enumerate(groups, 1):
        doc.add_heading(f"{n}.{i} {g['name']}", 2)
        ind = _present(g, names)
        if ind:
            _small(doc, "Indicatori nel report (identificativo tecnico tra parentesi): " + ", ".join(f"{LB.indicator_label(k)} ({k})" for k in ind[:14]) + (f" e altri {len(ind) - 14}" if len(ind) > 14 else "") + ".")
        for f, t in zip(g["formulas"], g["tags"]):
            _mono(doc, sost_anni(f) + "   " + etichetta_formula(t, num))
        if g["refs"]:
            _small(doc, "Riferimenti: " + ", ".join(f"[{num[r]}]" for r in g["refs"]) + ".", italic=True)


def add_references(doc, order, num=None):
    """Sezione Riferimenti in tre parti: letteratura e documenti tecnici ([n], nell'ordine di citazione), «Normativa europea e nazionale» ([N1...]), fonti dei dati e licenze ([D1...])."""
    num = num or B.numerazione(order)
    doc.add_heading("Letteratura e documenti tecnici", 2)
    for k in order:
        p = doc.add_paragraph(f"[{num[k]}] {B.formatta(k)}"); p.runs[0].font.size = Pt(9)
    for sez, titolo in (("N", "Normativa europea e nazionale"), ("D", "Fonti dei dati e licenze")):
        doc.add_heading(titolo, 2)
        for k in B.chiavi(sez):
            p = doc.add_paragraph(f"[{num[k]}] {B.formatta(k)}"); p.runs[0].font.size = Pt(9)
    _small(doc, f"Verifica dei riferimenti: {B.VERIFICATO} (DOI risolti con Crossref, pagine ufficiali raggiunte; metodo per voce in docs/BIBLIOGRAFIA.md). Le norme sono citate con estremi e link ufficiale: la sintesi nella Premessa non è un parere giuridico. Le voci senza link (Spencer 1971, Sonntag 1990, Huglin 1978, De Martonne 1926, Lang 1920, Emberger 1930) sono citazioni bibliografiche non disponibili online. Le formule senza fonte sono indicate come «scelta di progetto» (scelta del progetto, non coperta da letteratura) o «definizione elementare». I testi integrali delle norme ISO 7243 e ISO 7726 (a pagamento) non sono stati consultati: ISO 7726:1998 è stata ritirata e sostituita da ISO 7726:2025 (terza edizione, ottobre 2025; secondo il preambolo le modifiche principali sono la distinzione tra grandezze fondamentali e derivate e l'introduzione dell'incertezza di misura). La formula del globo riportata (convezione forzata) è quella dell'edizione 1998: non è stata riverificata sul testo della 2025.", italic=True)


def add_limits(doc, groups, risk, validazione=None):
    import edh_report_stato as ST
    doc.add_paragraph("Limiti comuni a tutti gli indicatori:")
    for s in GEN:
        doc.add_paragraph(sost_anni(s) if s is not None else ST.limite_dati(validazione), style="List Bullet")
    if any(g["daily"] for g in groups):
        doc.add_paragraph("Limiti degli indicatori giornalieri di temperatura e precipitazione:")
        for s in DAILY:
            doc.add_paragraph(sost_anni(s), style="List Bullet")
    for g in groups:
        if not g["limits"]:
            continue
        p = doc.add_paragraph(); r = p.add_run(g["name"]); r.bold = True
        for s in g["limits"]:
            doc.add_paragraph(sost_anni(s), style="List Bullet")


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
                       "Δ": f"{r.delta:+.2f}".replace(".", ","), "Δ %": ND.cella_report(r.delta_pct, r.h_mean, r["unita"], R.fnum), "Nota": "entro variabilità" if r.rumore else ""} for v, r in tab.iterrows()])
    R._table(doc, t, widths=[4.6, 1.5, 3, 3, 1.4, 1.2, 2.3], size=7)
    doc.add_paragraph("Media e deviazione standard (σ) tra gli anni di ciascuna finestra, calcolate sulla media d'area." + (" " + ND.NOTA_BREVE if ND.serve_nota(tab) else "")).runs[0].font.size = Pt(9)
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
        import edh_labels as LB
        for i in range(1, max(len(cols), 2), 5):
            blocco = df[[cols[0]] + cols[i:i + 5]].head(60).rename(columns={c: LB.nome_colonna_rischio(c) for c in cols[1:]})
            if cols[0] == "zone_id":
                blocco = blocco.rename(columns={"zone_id": "Zona"})
            for c in blocco.columns:
                if c == "Pericolo":
                    blocco[c] = blocco[c].map(LB.nome_colonna_rischio)
            if i > 1:
                doc.add_paragraph().paragraph_format.space_after = Pt(2)   # senza paragrafo tra due tabelle Word le unisce in una sola
            R._table(doc, blocco, widths=[1.6] + [15.0 / max(blocco.shape[1] - 1, 1)] * (blocco.shape[1] - 1), size=7)
        if len(df) > 60:
            doc.add_paragraph(f"Prime 60 zone su {len(df)}; elenco completo nel file Excel.").runs[0].font.size = Pt(9)
