# Formule usate

Aggiornato il 28/11/2026. Elenco delle formule di calcolo del repository `LG-Uniroma1/Analisi-climatiche`, con il modulo in cui sono implementate. Questo file non sostituisce le schede in `indicatori/` (una per indicatore) ne `docs/VERIFICA_SCIENTIFICA.md`.

**Come leggerlo.** Le sezioni 1, 7, 8 e 9 sono state riscontrate sul codice letto in questa sessione (`edh_shadow.py`, `edh_risk_norm.py`, `edh_socio.py`, `edh_pipeline.py`, `edh_contract.py`, `edh_facilities.py`) e sui testi fissi di `edh_report_methods.py`. Le sezioni 2-6 riportano le formule dei testi fissi di `edh_report_methods.py` (che dichiara di averle verificate sul codice il 28/11/2026): in questa sessione non sono state rilette direttamente in `edh_climate.py` ed `edh_radiation.py`. Nessuna formula e stata validata con dati Earth Data Hub reali. I valori di soglie, pesi e intervalli sono scelte del progetto o segnaposto, non norme.

**Non incluse** (moduli non riletti in questa sessione): calibrazione con quantili e AHP (`edh_risk_calibration.py`), confronto con ERA5 e correzione QDM (`era5_compare.py`), anni tipo ed EPW (`edh_weather_years.py`, `edh_tmy_sandia.py`), calcolo dei range in `edh_windows_ranges.py` (`edh_calibrate_range.py` rimosso il 10/12/2026).

Notazione: T = temperatura a 2 m, Td = temperatura di rugiada, RH = umidita relativa, v10 = vento a 10 m, h = ora, d = giorno (UTC), N = numero di valori.

## 1. Aggregazioni e differenze

Modulo: `edh_climate.py`, `edh_report.py`.

```
Media d'area      x_area = (Sum_c cos(lat_c) * x_c) / (Sum_c cos(lat_c))     sulle celle c della maschera
Statistiche       minimo, massimo, mediana, media, deviazione standard tra gli anni della finestra (20 anni)
Differenza        delta = media_futuro - media_storico
Variazione %      delta_pct = 100 * delta / media_storico     solo per unita in rapporto (non per degC e %)
Entro variabilita |delta| < sigma_storico (deviazione standard interannua): segnalazione, non un test statistico
```

## 2. Variabili di base

Modulo: `edh_climate.py`.

```
T [degC]       = t2m [K] - 273,15
RH [%]         = 100 * es(Td) / es(T),   es(T) = 6,112 exp(17,62 T / (243,12 + T)) [hPa]      (T, Td in degC; limitata a 0-100;
                 edh_climate._es: il fattore 6,112 si semplifica nel rapporto)
wind10 [m/s]   = sqrt(u10^2 + v10^2)
wdir [gradi]   = (270 - atan2(v10, u10)) mod 360        direzione di provenienza
pr_mm_h        = flusso [kg m^-2 s^-1] * 3600
```

## 3. Indicatori annuali di temperatura e precipitazione

Modulo: `edh_climate.py`. Giorni UTC; Tmax,d e Tmin,d da 24 valori orari istantanei.

```
Tmax,d = max_h T(h) nel giorno d;   Tmin,d = min_h T(h) nel giorno d
tmean  = (1/N) Sum_h T(h)
TXx = max_d Tmax,d;   TNx = max_d Tmin,d;   TNn = min_d Tmin,d      (annuali)

summer_days     = #{d : Tmax,d > 25 degC}
hot_days        = #{d : Tmax,d > 30 degC}
very_hot_days   = #{d : Tmax,d > 35 degC}
tropical_nights = #{d : Tmin,d > 20 degC}
frost_days      = #{d : Tmin,d <  0 degC}

Tmean,d = (1/24) Sum_h T(h)
HDD = Sum_d max(0, 18 - Tmean,d)         CDD = Sum_d max(0, Tmean,d - 24)          (progetto, tutti i giorni)
HDD_eurostat = Sum_{d: Tmean,d <= 15} (18 - Tmean,d)    CDD_eurostat = Sum_{d: Tmean,d >= 24} (Tmean,d - 21)   (Eurostat)

Ondata di calore = sequenza di almeno 3 giorni consecutivi con Tmax,d > 35 degC
  heatwave_events = numero di sequenze;  heatwave_days = giorni nelle sequenze;  heatwave_maxlen = lunghezza massima
  (le sequenze non attraversano il 31 dicembre; heatwave_maxlen include anche sequenze piu corte di 3 giorni)

RR,d = Sum_h pr_mm_h(h)       prcptot = Sum_d RR,d        rx1day = max_d RR,d
prcptot_etccdi = Sum_{d: RR,d >= 1 mm} RR,d          (PRCPTOT ETCCDI)
rx5day = max_d Sum_{i=0..4} RR,d-i        heavy_rain_days = #{d : RR,d >= 20 mm}
wet_days = #{d : RR,d >= 1 mm}      (rx5day: finestra di 5 giorni dentro l'anno, i primi 4 giorni non hanno valore)
cdd_dry = lunghezza massima di sequenze con RR,d < 1 mm
```

Gradi-giorno Eurostat dai metadati nrg_chdd (https://ec.europa.eu/eurostat/cache/metadata/en/nrg_chdd_esms.htm); Eurostat non specifica il calcolo di Tm, qui media di 24 valori orari. PRCPTOT da https://etccdi.pacificclimate.org/list_27_indices.shtml.

Differenze dagli indici ETCCDI: `prcptot` somma tutti i giorni (ETCCDI solo quelli con RR >= 1 mm: vedi `prcptot_etccdi`); TXx, TNx, TNn, rx1day e rx5day sono annuali (ETCCDI: mensili); la soglia delle ondate di calore e assoluta (non il WSDI).

## 4. Indici di comfort senza radiazione

Modulo: `edh_climate.py` (formule come da `edh_report_methods.py`).

```
Heat Index (NWS, Rothfusz), T in degF, RH in %:
  HI = -42,379 + 2,04901523 T + 10,14333127 RH - 0,22475541 T RH - 6,83783e-3 T^2 - 5,481717e-2 RH^2
       + 1,22874e-3 T^2 RH + 8,5282e-4 T RH^2 - 1,99e-6 T^2 RH^2
  sotto circa 80 degF:   HI = 0,5 [T + 61 + 1,2 (T - 68) + 0,094 RH]
  se RH < 13% e 80 <= T <= 112:   si sottrae ((13 - RH)/4) sqrt((17 - |T - 95|)/17)
  se RH > 85% e 80 <= T <= 87:    si somma ((RH - 85)/10) ((87 - T)/5)
  h_heat_index_geS = #{h : HI(h) >= S},  S = 32 e 39 degC

Humidex:   e = 6,11 exp[5417,753 (1/273,16 - 1/(273,15 + Td))]   [hPa];   Humidex = T + 0,5555 (e - 10)

Bulbo umido (Stull 2011), T in degC, RH in %:
  Tw = T atan[0,151977 (RH + 8,313659)^0,5] + atan(T + RH) - atan(RH - 1,676331)
       + 0,00391838 RH^1,5 atan(0,023101 RH) - 4,686035

Temperatura apparente (Steadman/BoM):   e = (RH/100) 6,105 exp(17,27 T / (237,7 + T));   AT = T + 0,33 e - 0,70 v10 - 4,00

WBGT all'ombra:   WBGT = 0,7 Tnw + 0,3 Tg   con Tg = Ta (nessun carico solare) e Tnw dal bilancio di energia del bulbo umido naturale
  (Liljegren et al. 2008, https://doi.org/10.1080/15459620802310770; edh_wbgt_liljegren.py, metodo predefinito WBGT_METODO = "liljegren").
  Con WBGT_METODO = "approssimato": Tnw ~ Tw (Stull), formula delle versioni precedenti al 11/12/2026.
  h_wbgt_shade_geS = #{h : WBGT(h) >= S},  S = 28 e 31 degC

UTCI all'ombra:   UTCI = f(Ta, Tmr - Ta, v10, RH)  (pythermalcomfort, limit_inputs=False) con Tmr = Ta
  h_utci_shade_geS = #{h : UTCI(h) >= S},  S = 32, 38, 46 degC
```

## 5. Geometria solare e radiazione

Modulo: `edh_radiation.py` (formule come da `edh_report_methods.py`).

```
Gamma = 2 pi/365 * (giorno_dell'anno - 1 + (ora - 12)/24)           ora UTC spostata dell'offset (offset_min: +30 min Climate DT, -30 min ERA5)
delta (declinazione) = 0,006918 - 0,399912 cos G + 0,070257 sin G - 0,006758 cos 2G + 0,000907 sin 2G
                       - 0,002697 cos 3G + 0,00148 sin 3G          (Spencer 1971)
Equazione del tempo E = 229,18 (0,000075 + 0,001868 cos G - 0,032077 sin G - 0,014615 cos 2G - 0,040849 sin 2G)   [minuti]

Frazione diffusa (Erbs), kt = indice di serenita:
  kd = 1 - 0,09 kt                                           per kt <= 0,22
  kd = 0,9511 - 0,1604 kt + 4,388 kt^2 - 16,638 kt^3 + 12,336 kt^4     per 0,22 < kt <= 0,80
  kd = 0,165                                                 per kt > 0,80

Frazione diffusa locale da CAMS (edh_cams, sezione 5g; sostituisce Erbs se la chiave ADS c'e e CAMS_SCOMPOSIZIONE e True):
  kt = GHI/TOA, kd = DHI/GHI sulle ore con TOA >= 100 W/m2 (CAMS, Wh/m2 su 1 h = W/m2)
  kd*(classe j di kt, larghezza 0,05) = mediana dei kd della classe (almeno 30 ore); kd(kt) = interpolazione lineare tra le classi
  nel modello: D = kd(kt_modello) GHI, I_h = GHI - D, BNI = I_h / cos z; stessa curva per storico e futuro

Temperatura media radiante (persona in piedi):
  S = a_k [0,5 (D + R) + f_p I] + eps_p 0,5 (Ld + Lu)
  Tmr = (S / (eps_p sigma))^(1/4) - 273,15
  a_k = 0,7;  eps_p = 0,97;  sigma = 5,67e-8 W m^-2 K^-4;  f_p = 0,308 cos[el (0,998 - el^2/50000)]
  (D diffusa, R riflessa, I diretta normale, Ld e Lu radiazione lunga discendente e ascendente, el elevazione solare)
  h_tmr_sun_geS = #{h : Tmr(h) >= S},  S = 55 e 60 degC (soglie di progetto; decisione del proprietario dell'11/12/2026, sostituiscono 60 e 70)

Temperatura del globo (convezione forzata, ISO 7726; D = 0,15 m, eps = 0,95, vento minimo 0,3 m/s):
  Tg^4 + c (Tg - Ta) = Tmr^4,   c = 1,1e8 v^0,6 / (eps D^0,4)       (temperature in K)
  Solo convezione forzata: il codice NON applica la scelta ISO tra convezione naturale e forzata, h = max(h_libera, h_forzata) con
  h_libera = 1,4 (|Ta - Tg| / D)^0,25 e h_forzata = 6,3 v^0,6 / D^0,4 (formule indicate nella richiesta del 10/12/2026, non lette sul testo ISO).
  Con vento minimo 0,3 m/s e D = 0,15 m h_forzata = 6,53 W/(m2 K); h_libera la supera solo per |Ta - Tg| > circa 71 K,
  differenza non raggiunta nei casi attesi (esempio: 10 K -> 4,0; 30 K -> 5,3; 50 K -> 6,0): per questo il vento minimo rende la scelta ininfluente nei calcoli del progetto.
WBGT al sole (metodo predefinito "liljegren", edh_wbgt_liljegren.py):   WBGT = 0,7 Tnw + 0,2 Tg + 0,1 Ta   (ISO 7243)
  Tg: Tg^4 = 0,5 (eps_a Ta^4 + eps_s Ta^4) - h_g/(sigma eps_g) (Tg - Ta) + S/(2 sigma eps_g) (1 - alb_g) [f_dir (1/(2 cos z) - 1) + 1 + alb_s]
  Tnw: Tw = Ta - (L/c_p') (e_w(Tw) - e_a)/(p - e_w) (Pr/Sc)^0,56 + F_rad/h_w   (bilancio di energia dello stoppino, iterazione di punto fisso, tolleranza 0,02 K)
  S = GHI, f_dir = diretta orizzontale/GHI limitata a [0, 0,9], cos z = coseno dello zenit (f_dir = 0 con cos z < 0,00873), vento a 2 m dal vento a 10 m con
  profilo di potenza (classi di stabilita di Pasquill, esponenti urbani 0,15-0,30), pressione dalla quota (ISA) o 1013,25 hPa, alb_s = albedo del suolo (0,45 di Liljegren et al. 2008, distinto da alb_g = 0,05 del globo e da 0,4 dello stoppino; con WBGT_ALBEDO_SUOLO = True, predefinito dal 14/12/2026, alb_s = albedo di zona dove esiste: Sentinel-2, poi tabella per classe, la stessa di refl = α_zona · GHI usata in Tmr e UTCI; senza albedo di zona o con WBGT_ALBEDO_SUOLO = False alb_s = 0,45 e i risultati sono quelli precedenti), eps_g = 0,95, D_g = 0,0508 m,
  D_stoppino = 0,007 m, L_stoppino = 0,0254 m. Fonti: Liljegren et al. 2008; Kong e Huber 2022, https://doi.org/10.1029/2021EF002334.
  Riferimento dei test: thermofeel (ECMWF, Apache-2.0, https://github.com/ecmwf/thermofeel), usato solo nei test; il codice del progetto e scritto dalle equazioni.
  Con WBGT_METODO = "approssimato": Tg da Tmr (sotto) e Tnw ~ bulbo umido psicrometrico di Stull (sottostima circa 3-4 degC al sole).
  h_wbgt_sun_geS: S = 28 e 31 degC
UTCI al sole / UTCI all'ombra con Tmr ridotta:   UTCI = f(Ta, Tmr - Ta, v10, RH)
  h_utci_sun_geS: S = 32, 38 e 46 degC;   h_utci_shade_tmr_geS: S = 32 e 38 degC   (edh_radiation.sun_indicators)
```

All'ombra, nei calcoli radiativi (`edh_radiation.mean_radiant_temperature` con `shade=True`), il fattore di vista del cielo e uniforme (svf = 0,5): la diretta e nulla, la diffusa e svf D, la lunga discendente e mescolata con l'emissione dell'intorno, Ld_ombra = svf Ld + (1 - svf) 0,95 sigma Ta^4 (Ta in K); la riflessa R e la lunga ascendente Lu non sono ridotte. `ombra_pct` (sezione 7) non cambia questo modello.

## 6. Indicatori combinati sole/ombra

Modulo: `edh_risk_sun.py` (`blend_tables`).

```
x = (1 - s) * x_sole + s * x_ombra,      s = ombra_pct / 100          s unica per zona
```

Agisce sulle chiavi `h_utci_ge32`, `h_utci_ge38`, `h_wbgt_ge28`, `h_wbgt_ge31` (`edh_contract.COMBINED_KEYS`). E una miscela lineare di conteggi di ore, non una media fisica. Con `ombra_pct` assente `run_risk_multi` usa `shade_default` (0 salvo diversa impostazione): tutto al sole.

## 7. Ombreggiamento da edifici (`edh_shadow.py`)

Calcola `ombra_pct` per zona (0-100). Terreno piano, tetti piatti, nessuna vegetazione, ombra su spazio aperto.

```
Posizioni del sole: giorno 15 dei mesi indicati (predefinito 6, 7, 8), ore SOLARI indicate (predefinito 10-18),
                    tenute se elevazione >= min_elev_deg (predefinito 10 gradi)
Declinazione:       Spencer (come in sezione 5) con G = 2 pi (doy - 1)/365
Angolo orario:      H = (ora_solare - 12) * 15 gradi
Elevazione:         sin(el) = sin(phi) sin(delta) + cos(phi) cos(delta) cos(H)
Azimut (da nord):   a_sud = atan2(sin H, cos H sin(phi) - tan(delta) cos(phi));   az = (a_sud + 180 gradi) mod 360

Ombra (griglia metrica UTM, passo res = 5 m, righe verso sud):
  un pixel e in ombra se, per qualche offset (di, dj) lungo la direzione del sole,
      h(pixel + offset) - d * tan(el) > h(pixel) + 0,01
  con d = res * hypot(di, dj),  offset_k = (round(-k cos az), round(k sin az)),  k = 1..ceil(L/res)
  L = min(h_max / tan(el), max_len_m)     max_len_m = 300

ombra_pct (zona) = 100 * Sum_posizioni #{pixel aperti in ombra} / (N_posizioni * #{pixel aperti})
  pixel aperto = pixel della zona senza edificio (altezza < min_height_m = 2,5 m e considerata zero)
ombra_pct_lo, ombra_pct_hi = stesso calcolo con altezze * (1 - u) e * (1 + u),  u = uncertainty (0,2)
edificato_pct = 100 * #{pixel con edificio} / #{pixel della zona};   area_aperta_pct = 100 * #{pixel aperti} / #{pixel della zona}
Altezze: height_factor * altezza (1,0 salvo taratura; non tarato in questo progetto)
```

Esempio calcolato con questo codice (latitudine 41,89, 15 giugno, giorno dell'anno 166, declinazione 23,29 gradi):

| Ora solare | Elevazione | Azimut | Ombra di un edificio di 20 m |
|---|---|---|---|
| 10 | 58,89 | 117,3 | 12,1 m |
| 12 | 71,40 | 180,0 | 6,7 m |
| 15 | 48,37 | 257,9 | 17,8 m |
| 18 | 15,30 | 287,8 | 73,1 m |

L'ombra al suolo e `altezza / tan(elevazione)`. Il valore `71,56` nel `LEGGIMI_sole_rischio.md` e la stessa funzione `sun_position` al solstizio (giorno 172, declinazione 23,45 gradi, latitudine 41,89; il test usa 23,44 con tolleranza), non il risultato al 15 giugno (71,40), giorno usato da `compute_shade`. Verificato il 10/12/2026 con `edh_shadow.sun_position`.

## 8. Esposizione, vulnerabilita e funzioni sensibili

Moduli: `edh_socio.py`, `edh_open_data.py`, `edh_facilities.py`, `edh_risk_norm.py`.

```
Conteggi per zona (aggregate_counts): ogni sezione sorgente contribuisce
    conteggio * (area dell'intersezione con la zona / area della sezione)        sorgenti non sovrapposte
  copertura = area della zona coperta dalle sorgenti / area della zona;  avviso se < 0,9
popolazione, anziani = somme dei conteggi;  anziani_pct = 100 * anziani / popolazione
densita_ab_km2 = popolazione / area_zona_km2
impermeabilizzazione_pct, verde_pct = media dei pixel validi i cui centri cadono nella zona;
  pixel validi = valori nell'intervallo indicato; la media e NaN se la frazione valida < 0,8

Funzioni sensibili (merge_sensitive, sensitive_counts):
  un punto OSM entro dedupe_m (50 m) da un punto ufficiale della stessa categoria e scartato
  funzioni_sensibili(zona) = Sum_punti_nella_zona peso(categoria)          peso predefinito 1

Normalizzazione di una componente (norm_component), punteggio z in [0, 1]:
  assoluta:   z = clip((x - lo) / (hi - lo), 0, 1)
  relativa:   z = (x - min) / (max - min)      richiede almeno 2 zone con valori distinti, altrimenti la componente e esclusa (nessuna componente predefinita la usa dall'11/12/2026)
  direzione -1:  z -> 1 - z

E e V (ev_scores):   G = Sum_k w_k z_k / Sum_k w_k      sulle componenti k del gruppo con z valido
  E: densita_ab_km2 (peso 0,5; assoluta 0-10000), funzioni_sensibili (peso 0,5; assoluta 0-16,5 funzioni pesate per km2, vedi sezione 9 e docs/RANGE_FUNZIONI_SENSIBILI.md)
  V: anziani_pct (0,35; 0-40), impermeabilizzazione_pct (0,35; 0-100), verde_pct (0,30; 0-100; direzione -1)
  I massimi 10000 e 40 sono segnaposto configurabili (EV_SPEC); le componenti sono costanti nel tempo.
```

### 8.1 Sezioni ISTAT fittizie (12/12/2026, `edh_istat.py`)

```
fittizia(sezione) = SEZ21 inizia per 88888 (senza dimora)  oppure  SEZ21 inizia per 999999 (zona in contestazione)  oppure  COD_TIPO_S == 100
SEZIONI_FITTIZIE = "escludi" (predefinito):  le sezioni fittizie non contribuiscono a pop_tot e pop_65p  (tolte prima di aggregate_counts)
SEZIONI_FITTIZIE = "mantieni":               comportamento precedente (tutte le sezioni)
conteggio per zona z:   n_z = sezioni fittizie con area di intersezione > 0 ;  residenti_z = Sum POP21 * (area intersezione / area sezione)
totale = somma sulle zone;  quota = residenti fittizi / residenti dell'area (tutte le sezioni, ripartiti per area)
controllo generale (non esclude):  densita_sezione = POP21 / area_km2 > 100000 ab/km2   oppure   POP21 > 0 con EDI21 == 0 o ABI21 == 0
```

Perche: ISTAT colloca i senza tetto e senza fissa dimora iscritti in anagrafe in poligoni convenzionali (almeno uno per comune, in area disabitata, preferibilmente un parco vicino al Comune; Roma e Genova ne hanno piu di una, una per municipio) e i residenti delle zone in contestazione tra comuni in sezioni 999999x: la popolazione e reale, ma la densita della sezione (nel caso P01 Roma: sezione 8888801, COD_TIPO_S 100, 6825 residenti, 5807 famiglie, 0 abitazioni, 0 edifici, 900 m2, 7,6e6 ab/km2) non descrive un'area abitata. Escluderle toglie quei residenti dalla densita e dalla quota di anziani della zona; il numero di persone escluse e dichiarato (notebook, report, manifest). Fonti: [ISTAT, Nota informativa sezioni di censimento 2021](https://www.istat.it/wp-content/uploads/2023/06/Nota-Informativa-sezioni-censimento-2021.pdf) (88888xx e 999999x), [Nota informativa Basi territoriali 2021](https://www.istat.it/wp-content/uploads/2024/07/Nota-informativa-Basi-territoriali-2021.pdf) (8888881-8888889, 999999), [metadati COD_TIPO_S, tipo 100, macro-area M99](https://www.istat.it/storage/sezioni-censimento/Pdf/M99-META21.pdf), [Nota metodologica 2023](https://www.istat.it/wp-content/uploads/2025/12/Nota-Metodologica-sezioni-censimento-2023_6marzo2026.pdf) (Roma e Genova con piu sezioni fittizie).

Prefisso: la nota ISTAT cita 8888881-8888889, ma la sezione osservata a Roma e 8888801 (non inizia per 888888), quindi il codice usa il prefisso a 5 cifre 88888 (7 cifre in totale; i progressivi reali dei comuni restano molto sotto) oltre a COD_TIPO_S == 100.

Limiti: la soglia di 100 000 ab/km2 e una scelta del progetto (l'avviso non esclude nulla); i codici sono quelli dichiarati da ISTAT nelle note citate, verificati sul formato reale solo dal run P01 (SEZ21 = 8888801, SEZ21_ID = 580918888801), non con i dati ISTAT nel sandbox; la popolazione dell'area risulta sottostimata del numero di senza dimora esclusi (nella zona P01 il 4 %). Se un comune colloca i senza dimora in una sezione reale (nessuna sezione fittizia), il codice non puo riconoscerli.

## 9. Pericolo e rischio

Moduli: `edh_rischio_sottoindici.py` (calcolo di H, E, V, R), `edh_risk_norm.py` (`ev_scores`, `EV_SPEC`), `edh_climate.py` (`risk_index`) ed `edh_risk_sun.py` (`blend_tables`). Il vecchio rischio a pericolo unico (`compute_risk_abs`, `sensitivity_abs`, `HAZARD_SUN_CFG`) è stato rimosso il 10/12/2026.

```
Indicatore di zona x_i = media degli indicatori delle celle pesata per l'area dell'intersezione con la zona
Punteggio n_i = min(c, max(0, (x_i - lo_i) / (hi_i - lo_i)))    intervalli fissi [lo_i, hi_i]; c = PERICOLO_CAP = 3,0 se PERICOLO_OLTRE_SATURAZIONE (predefinito), altrimenti c = 1
  (E, V e mobilita restano clip(., 0, 1))
H = Sum_i w_i n_i / Sum_i w_i          indicatori mancanti esclusi con avviso, pesi rinormalizzati
  Predefiniti del caldo diurno e notturno (segnaposto, `edh_rischio_sottoindici.INDICATORI_PREDEFINITI`): caldo diurno h_utci_ge32 0,25 [0-900 h]; h_utci_ge38 0,15 [0-300];
  h_wbgt_ge28 0,20 [0-400]; h_wbgt_ge31 0,10 [0-100]; h_heat_index_ge32 0,10 [0-600]; h_tmr_sun_ge55 0,06 [0-900]; h_tmr_sun_ge60 0,04 [0-600]; heat_index_max 0,05 [30-55]; wbgt_shade_max 0,05 [22-34];
  caldo notturno tropical_nights 0,30 [0-60]; heatwave_days 0,25 [0-40]; EHF_giorni 0,15 [0-60]; lancet_giorni 0,15 [0-60]; TN90p 0,15 [10-60]
  H = (0,60 S_diurno + 0,40 S_notturno) / (0,60 + 0,40)   (PESO_SI_CALDO_DIURNO, PESO_SI_CALDO_NOTTURNO)

R = [ max(0,02; H) * max(0,02; E) * max(0,02; V) ]^(1/3)           media geometrica con pavimento 0,02
dR = R_futuro - R_storico
Classi di R (e dei sotto-indici di pericolo; `edh_scala_pericolo.CLASSI_BINS`, lo 0 e nella prima classe): [0; 0,2] molto basso, (0,2; 0,4] basso, (0,4; 0,6] medio, (0,6; 0,8] alto, (0,8; 1] molto alto;
  oltre 1: (1; 1,25] alto (oltre il range), (1,25; 1,5] severo, (1,5; 2] estremo, > 2 critico
Coerenza di R = f(H, E, V) con H > 1 (E, V in [0, 1]): geometrico R <= c^(1/3) = 1,44; prodotto R <= c = 3; somma R <= (c + 2)/3 = 1,67 (max H = c)

Sensibilita (`edh_pesi_ottimizzazione.monte_carlo`, stesso schema del vecchio `sensitivity_abs`): n = 500 estrazioni, i pesi di H e delle componenti E/V sono moltiplicati per
  fattori lognormali (media 0, sigma = 0,4); per zona si riportano media, 5 e 95 percentile di R_futuro e rango mediano.
  Non copre intervalli, soglie e dati climatici.
```

Il rischio e un indice di screening relativo, non una probabilita ne un danno atteso. Il metodo `product` o `sum` al posto della media geometrica e disponibile (`method`) ma non e quello della pipeline.

## 10. Controlli numerici del contratto dati

Modulo: `edh_contract.py`.

```
EV_COLUMNS (intervalli ammessi):  popolazione >= 0; densita_ab_km2 >= 0; anziani_pct, impermeabilizzazione_pct, verde_pct in [0, 100];
                                  funzioni_sensibili >= 0; ombra_pct in [0, 100]
Ore annue di un indicatore orario in [0, 8784]; giorni annui in [0, 366]
Pressione: p = 101325 (1 - 2,25577e-5 z)^5,25588 Pa, z = quota in metri (atmosfera standard)
```

## 11. Nuovi indici giornalieri (opzionali)

Modulo: `edh_indici_nuovi.py` (scheda completa con fonti: `indicatori/indici_nuovi.md`). Serie giornaliere xarray; non cambia gli indicatori della sezione 3 ne il rischio.

```
Percentile di calendario: P_q(k) = quantile tipo 8 dei valori in [giorno k - 2, k + 2] su tutti gli anni di base (k = 1..366)
TX90p = 100 n(Tmax > P90) / n valide;   TX10p, TN10p, TN90p analoghi;   WSDI / CSDI = giorni in sequenze >= 6 sopra P90 (Tmax) / sotto P10 (Tmin)
GSL: da inizio (>= 6 giorni con Tmedia > 5 degC, prima del 1 luglio) al giorno prima di >= 6 giorni con Tmedia < 5 degC (dal 1 luglio)
DTR = media(Tmax - Tmin);  SDII = somma(RR | RR >= 1) / n(RR >= 1);  R95pTOT = somma(RR | RR > P95 dei giorni con RR >= 1 della base)
EHI_sig = media(T_i..T_i+2) - T95;  EHI_accl = media(T_i..T_i+2) - media(T_i-30..T_i-1);  EHF = EHI_sig * max(1, EHI_accl)   [degC^2]
Lancet: giorni in sequenze >= min_giorni (2 o 3) con Tmin > P95(Tmin) e Tmax > P95(Tmax)
ET0 = 0,0023 * Ra_mm * (Tmedia + 17,8) * sqrt(Tmax - Tmin);   Ra_mm = 0,408 * Ra;   Ra = (1440/pi) Gsc dr [ws sin(phi) sin(delta) + cos(phi) cos(delta) sin(ws)]
dr = 1 + 0,033 cos(2 pi J/365);  delta = 0,409 sin(2 pi J/365 - 1,39);  ws = arccos(-tan(phi) tan(delta));  Gsc = 0,0820 MJ m-2 min-1
AI = P / PET (classi UNEP: 0,05 / 0,20 / 0,50 / 0,65);   GDD = somma(max(Tmedia - 10, 0)), aprile-ottobre, Tmedia = (Tmax + Tmin)/2
Huglin = k * somma_apr-set max([(Tmedia - 10) + (Tmax - 10)]/2, 0)
```
Periodo di base dei percentili dinamico (automatico: ultimi 30 anni dello storico, o l'intero storico se piu corto, con avviso sotto i 30 anni; override manuale; sempre dichiarato negli attributi), durata minima Lancet configurabile (predefinito 2 giorni), bootstrap di Zhang et al. 2005 opzionale (sezione 11.2), DMT dell'EHF scelte esplicite: vedi la scheda.

### 11.1 Indici bioclimatici, aridità classica, stagioni e indici mensili (13/12/2026, `edh_indici_clima.py`)

Calcolati dalle serie giornaliere di Tmax, Tmin e precipitazione dentro `indici_nuovi_da_clim`; le classi sono assegnate sul valore della climatologia di finestra (di cella o d'area), mai come media di classi.

```
Medie mensili di un anno: Tx_m, Tn_m = media dei giorni del mese;  Tm_m = (Tx_m + Tn_m)/2;  P_m = somma dei giorni del mese
Climatologia di finestra: media sugli anni della finestra di ciascun mese (storico e futuro separati)
BIO1 = media(Tm_m);  BIO2 = media(Tx_m - Tn_m);  BIO3 = 100 BIO2 / BIO7;  BIO4 = dev. std. di popolazione dei 12 Tm_m  [degC, senza il fattore 100 di WorldClim]
BIO5 = max(Tx_m);  BIO6 = min(Tn_m);  BIO7 = BIO5 - BIO6
Trimestri = 12 terne di mesi consecutivi (dic-gen-feb e nov-dic-gen compresi);  BIO8/BIO9 = Tm del trimestre piu piovoso/secco;  BIO10/BIO11 = Tm del trimestre piu caldo/freddo
BIO12 = somma(P_m);  BIO13/BIO14 = max/min(P_m);  BIO15 = 100 sd(P_m) / (1 + BIO12/12);  BIO16/BIO17 = P del trimestre piu piovoso/secco;  BIO18/BIO19 = P del trimestre piu caldo/freddo
De Martonne = P / (T + 10);  classi < 10 arido, < 20 semiarido, < 24 mediterraneo, < 28 semiumido, < 35 umido, <= 55 molto umido, > 55 estremamente umido
Lang = P / T (T > 0 degC);  classi < 20, < 40, < 60, < 100, < 160, >= 160 (desertico, semidesertico, steppa e savana, semiumido, umido, perumido)
Emberger Q2 = 2000 P / (M^2 - m^2), M e m in K (media delle massime del mese piu caldo, media delle minime del mese piu freddo);  piani < 30 arido, < 50 semiarido, < 90 subumido, >= 90 umido
Variante invernale (m in degC): < -3 molto freddo, < 0 freddo, < 3 fresco, < 7 temperato, < 10 caldo, >= 10 molto caldo
Stagioni: inverno = dic (anno precedente) + gen + feb;  primavera MAM;  estate GGL;  autunno SON;  primo inverno della serie = NaN
Regime pluviometrico: iniziali I, P, E, A in ordine decrescente di P stagionale della climatologia (parita: ordine I, P, E, A); 8 classi dalla sigla (IAPE mediterraneo, AIPE submediterraneo, APIE sublitoraneo, PAIE e PAEI prealpino, APEI subalpino, AEPI subcontinentale, EAPI continentale, altre sigle «altro»)
Indici mensili per anno e mese: tm, tx, tn = medie;  pr = somma;  TXx, TNx, TXn, TNn;  DTR;  Rx1day;  Rx5day (somma di 5 giorni che termina nel mese);  TX10p, TX90p, TN10p, TN90p (% dei giorni del mese)
```

Fonti: O'Donnell e Ignizio 2012 (USGS Data Series 691, doi:10.3133/ds691) e WorldClim per BIO1-BIO19; De Martonne 1926 con le classi di Baltas 2007 (doi:10.1002/met.7); Lang 1920 con le classi di Češljar et al. 2021; Emberger 1930 con i limiti del documento tecnico PIK; Rapetti e Vittorini 1989 per la sigla del regime; ETCCDI per gli indici mensili.

### 11.2 Bootstrap di Zhang et al. 2005 (opzionale, `INDICI_BOOTSTRAP_ZHANG`)

```
Anno j della base (n anni): per ogni k != j, soglie P_q ricalcolate con l'anno j sostituito dall'anno k (n - 1 serie);  indice_j = media dei n - 1 indici
Anni fuori dalla base: soglie della base completa (come senza bootstrap)
```

Solo per TX10p, TX90p, TN10p e TN90p (annuali e mensili); WSDI, CSDI, R95pTOT, R99pTOT, EHF e Lancet restano senza. Confronto: per TX90p su base di 5 anni coincide con `xclim.compute.tx90p(..., bootstrap=True)` (xclim 1.0.1) (`test_xclim_differenziale.py`).

### 11.3 SPI, SPEI e FWI canadese (13/12/2026; `edh_siccita.py`, `edh_fwi.py`)

SPI e SPEI a 1, 3, 6 e 12 mesi ([McKee et al. 1993](https://climate.colostate.edu/pdfs/relationshipofdroughtfrequency.pdf), [Vicente-Serrano et al. 2010](https://doi.org/10.1175/2009JCLI2909.1), [Beguería et al. 2014](https://doi.org/10.1002/joc.3887)); FWI di [Van Wagner 1987](https://cfs.nrcan.gc.ca/publications?id=19927) con le equazioni e le costanti di [NOR-X-424](https://cfs.nrcan.gc.ca/publications?id=36461).

```
Accumulo:  X_n(m) = somma degli ultimi n mesi;  SPI: X = P mensile;  SPEI: X = P - ET0 (ET0 di Hargreaves-Samani, come sopra)
SPI:  H(x) = q + (1 - q) F_gamma(x; a, b),  q = frazione di accumuli nulli;  A = ln(media x) - media(ln x);  a = (1 + sqrt(1 + 4A/3)) / (4A);  b = media x / a   (Thom 1958)
SPEI: F(x) = [1 + (a/(x - g))^b]^-1;  PWM non distorti w0, w1, w2;  b = (2 w1 - w0)/(6 w1 - w0 - 6 w2);  a = (w0 - 2 w1) b / (G(1 + 1/b) G(1 - 1/b));  g = w0 - a G(1 + 1/b) G(1 - 1/b)
Se l'asimmetria L (t3 = 1/b) non e positiva: logistica generalizzata, k = -t3, a = l2 sin(k pi)/(k pi), xi = l1 - a (1/k - pi/sin(k pi))   [ripiego di progetto]
Indice = Phi^-1(H o F);  parametri per ogni mese del calendario sul periodo di riferimento;  X_min = minimo dei 12 mesi;  X_mesi_secchi = #{mesi con indice <= -1}
FWI (mezzogiorno locale; T, UR, vento W a 10 m in km/h, P = pioggia delle 24 h che terminano a mezzogiorno; 1 marzo - 31 ottobre; FFMC 85, DMC 6, DC 15 ogni anno):
FFMC, DMC, DC: eq. 1-23 di NOR-X-424;  ISI = 19,115 e^(-0,1386 m) (1 + m^5,31/4,93e7) e^(0,05039 W);  BUI: eq. 27a-b;  FWI: eq. 28-30
Annuali: FFMC_max, DMC_max, DC_max, ISI_max, BUI_max, FWI_max;  FWI_giorni_alto = #{FWI >= 21,3};  FWI_giorni_molto_alto = #{FWI >= 38,0}  (classi EFFIS)
```

Scelte e limiti dichiarati:
- ET0: Hargreaves-Samani, già presente e basata solo su Tmax, Tmin e latitudine; la Penman-Monteith FAO-56 richiederebbe radiazione, umidità e vento (disponibili solo a ore) e non è implementata: Beguería et al. 2014 mostrano che l'equazione di ET0 può cambiare lo SPEI.
- Parametri sul periodo di base (ultimi 30 anni dello storico, `risolvi_base`) e applicati anche al futuro: il futuro è letto con la distribuzione del passato. Sotto i 30 anni di riferimento avviso (parametri instabili, code poco affidabili), sotto i 10 nessun valore. Il primo anno di ogni serie è perso per n > 1 (mesi di accumulo mancanti) e l'anno è NaN se manca un mese.
- Ripiego sulla logistica generalizzata quando l'asimmetria L del campione di un mese è nulla o negativa: non è nell'articolo del SPEI; senza ripiego, con 20-40 anni, una parte rilevante delle combinazioni cella-mese darebbe NaN. Frazioni in `siccita_ripiego_glo` e `siccita_fit_falliti`.
- FWI: stagione 1 marzo - 31 ottobre, riavvio ogni anno con i valori standard, nessuna ricarica invernale del DC né rilevamento della neve; fattori di durata del giorno standard (circa 46° N); mezzogiorno locale = mezzogiorno solare medio arrotondato all'ora UTC; un giorno senza dato nella stagione rende l'anno NaN. Solo dati orari: non è calcolato per le coppie con correzione di quota né da `calcola_indici_nuovi` (serie giornaliere).
- Prove: SPI contro xclim (gamma, metodo APP: differenza massima 0,1 circa, media sotto 0,03); SPEI contro xclim (log-logistica a massima verosimiglianza): differenze nelle code fino a circa 0,2-0,3, i metodi di stima sono diversi; ricostruzione di parametri noti; FWI: tabella 7 di NOR-X-424 (49 giorni, 6 codici, 1 decimale) e xclim `cffwis_indices` (differenza sotto 4e-4). Non provati: dati EDH reali, Colab.
- Rischio: dal 13/12/2026 lo SPEI a 12 mesi (`SPEI12_mesi_secchi`, `SPEI12_min`) entra nel sotto-indice «siccità» e il FWI (`FWI_giorni_alto`, `FWI_max`) in un nuovo sotto-indice di pericolo «incendi», entrambi a parte e fuori dal rischio complessivo (sezione 13.1). SPI (tutte le scale), SPEI a 1, 3 e 6 mesi e gli altri codici del FWI restano fuori dal rischio.

## 12. Mappe dei dati di esposizione (solo visualizzazione)

Il modulo `edh_mappe_esposizione.py` disegna gli strati usati dall'esposizione e dalla vulnerabilita; non modifica nessun valore del rischio (le formule della sezione 8 restano quelle).

```
densita_sezione [ab/km2] = pop_tot / area(sezione in EPSG:3035) [km2]      (equivalente: area corretta)
anziani_pct              = 100 * pop_65p / pop_tot                          (sezioni con pop_tot = 0: senza valore)
```
I raster (impermeabilizzazione, copertura arborea, consumo di suolo ISPRA) sono ricampionati con il vicino piu prossimo su una griglia lon/lat di al piu 700 pixel per lato, solo per mostrarli. Impermeabilizzazione: con il raster indicato (`IMPERVIOUS_TIF_PATH`, Copernicus HRL Imperviousness Density: 0 = non impermeabile, 1-100 = %, 254 = non classificabile, 255 = fuori area, secondo il [manuale d'uso HRL Imperviousness](https://land.copernicus.eu/en/technical-library/hrl-imperviousness-2018-user-manual/@@download/file)) la colonna `impermeabilizzazione_pct` e la media dei pixel validi 0-100 per zona (calcolo gia esistente, `raster_zonal_mean`; una zona con meno dell'80 % di pixel validi resta senza valore) e le mappe mostrano il raster con 254 e 255 trasparenti. Senza raster, `impermeabilizzazione_pct` e il consumo di suolo permanente 2024 (SNPA/ISPRA), un ripiego che non e l'indicatore HRL Imperviousness; mappa, PNG e report lo dichiarano. Con il raster il consumo di suolo e mostrato a parte (colonna `consumo_permanente_pct` nel report). Un conteggio zero di strutture non prova l'assenza di strutture. Provato solo con dati sintetici.

## 13. Rischio a sotto-indici (modello `multi`, opt-in)

Moduli `edh_rischio_sottoindici.py`, `edh_pesi_ottimizzazione.py`, `edh_report_sottoindici.py`; modello unico del notebook dal 10/12/2026 (il modello standard a pericolo unico è stato rimosso del tutto il 10/12/2026: `compute_risk_abs`, `run_risk` e funzioni collegate non esistono più). Pesi, range e metodo sono scelte non validate; i range dei nuovi indici sono segnaposto dichiarati.

```
n_i = min(c, max(0, (x_i - lo_i) / (hi_i - lo_i)))          c come sopra (solo indicatori di pericolo; mobilita e informativi in [0, 1]); lo > hi: "valore basso e peggio" (prcptot_etccdi, aridity_index, cwb)
S_k = somma_i( w_ki * n_i ) / somma_i( w_ki )                somma sugli indicatori presenti e con valore; gli altri sono esclusi e i pesi rinormalizzati (avviso)
                                                              esclusi anche gli indicatori «sempre nulli nell'area»: valore 0 in tutte le zone, nello storico e nel futuro (11/12/2026); sotto-indice tutto nullo = n.d., non 0
H_caldo = (0,60 * S_diurno + 0,40 * S_notturno) / somma dei pesi presenti
R = combina(H_caldo, E, V)    metodo geometric | product | sum, come nella sezione 9
R_k = combina(S_k, E, V)      per precipitazioni intense, siccita e aridita, vento, incendi: a parte, NON nel rischio complessivo, nessuna media tra pericoli
E = 0,50 * densita + 0,50 * funzioni sensibili;   V = 0,35 * anziani + 0,35 * impermeabilizzazione + 0,30 * (1 - verde)
funzioni_km2 = somma_c( n_c * p_c ) / area_zona_km2          p: ospedali 1,5, strutture per anziani 1,5, scuole 1,0 (n_c conteggi separati per categoria)
z_funzioni = clip( funzioni_km2 / 16,5 , 0 , 1 )              scala assoluta [0; 16,5]: 16,5 = 95 percentile delle celle di 1 km2 dei centri di Roma, Milano e Napoli (docs/RANGE_FUNZIONI_SENSIBILI.md); RANGE_FUNZIONI_SENSIBILI
```
Pesi preimpostati (proposta del proprietario, 8/12/2026): caldo diurno `h_utci_ge32` 0,25, `h_utci_ge38` 0,15, `h_wbgt_ge28` 0,20, `h_wbgt_ge31` 0,10, `heat_index_ge32` 0,10, `h_tmr_sun_ge55` 0,06 e `h_tmr_sun_ge60` 0,04 (somma 0,10 come il solo `h_tmr_sun_ge60` precedente; soglie 55 e 60 degC, segnaposto), `heat_index_max` e `wbgt_shade_max` 0,05 ciascuno se disponibili; caldo notturno `tropical_nights` 0,30, `heatwave_days` 0,25, `EHF_giorni` 0,15, `lancet_giorni` 0,15, `TN90p` 0,15; precipitazioni `rx1day` 0,30, `rx5day` 0,20, `heavy_rain_days` 0,25, `R95pTOT` 0,25; siccita `cdd_dry` 0,32, `prcptot_etccdi` 0,16, `aridity_index` 0,20, `cwb` 0,12, `SPEI12_mesi_secchi` 0,12 e `SPEI12_min` 0,08 (dal 13/12/2026, sezione 13.1; senza SPEI i quattro pesi storici rinormalizzati valgono 0,40, 0,20, 0,25, 0,15 come prima); vento `wind_max` 1,0; incendi `FWI_giorni_alto` 0,60 e `FWI_max` 0,40 (dal 13/12/2026, sezione 13.1). Range legacy dove esistono (sezione 9); segnaposto: `h_tmr_sun_ge55` 0-900, `h_tmr_sun_ge60` 0-600, `heat_index_max` 30-55, `wbgt_shade_max` 22-34, `EHF_giorni` e `lancet_giorni` 0-60, `TN90p` 10-60, `R95pTOT` 0-400, `aridity_index` 0,65 -> 0,05, `cwb` 0 -> -800, `prcptot_etccdi` 1200 -> 300, CDD 0-700, HDD 0-3000. Energia (HDD/CDD), agroclimatici e freddo sono descrittivi e fuori dal rischio.

Dato mancante non e zero: una categoria di servizi senza dato non vale 0 strutture; se mancano tutte le categorie la zona non ha valore.

Metodi di ottimizzazione (`PESI_METODO`), applicati ai punteggi n_i delle zone e sempre mostrati accanto ai preimpostati:
```
uguali:    w = 1/m nel gruppo
entropia:  p_ij = n_ij / somma_i n_ij;  e_j = -(1/ln N) somma_i p_ij ln p_ij;  w_j = (1 - e_j) / somma_j (1 - e_j)     (Shannon 1948; uso come pesi multicriterio: Hwang e Yoon 1981)
critic:    C_j = sigma_j * somma_k (1 - r_jk);  w_j = C_j / somma C                                                         (Diakoulaki, Mavrotas, Papayannakis 1995, https://doi.org/10.1016/0305-0548(94)00059-H)
monte_carlo: pesi * fattori lognormali (limite +-50 % per la proposta); si propone l'estrazione con la correlazione di Spearman media piu alta tra i ranghi di zone
```
Con meno di 5 zone distinte entropia, CRITIC e Monte Carlo ricadono sui preimpostati con avviso. Il Monte Carlo propone pesi che stabilizzano la graduatoria: non e una validazione. I pesi effettivi usati sono quelli registrati in `pesi_rischio.json`, nel manifest e nell'appendice del report.

Doppio conteggio dichiarato: le ore >= 38 sono comprese nelle ore >= 32; UTCI e WBGT sono correlati; heat index e WBGT massimi si sovrappongono alle soglie orarie; l'ombra modifica H e non e in V. Alternativa non implementata: bande disgiunte (32-38 e >= 38).


### 13.1 SPEI a 12 mesi nella siccità e sotto-indice «incendi» (13/12/2026)

Scelte di progetto, approvate dal proprietario il 13/12/2026; range e pesi **non validati**, non provati su dati EDH reali. Nessun nuovo calcolo climatico: si usano gli indicatori di `edh_siccita.py` e `edh_fwi.py` (sezione 11.3).

```
Siccità, nuovi indicatori:   n(SPEI12_mesi_secchi) = clip((x - 2) / (8 - 2)),   peso 0,12      x = mesi per anno con SPEI12 <= -1 (0-12), media sulla finestra
                             n(SPEI12_min)         = clip((x - (-1)) / (-2 - (-1))),  peso 0,08   x = minimo annuo di SPEI12; basso = peggio (lo > hi)
Incendi:                     n(FWI_giorni_alto)    = clip(x / 90),  peso 0,60       x = giorni della stagione (1 mar - 31 ott) con FWI >= 21,3
                             n(FWI_max)            = clip((x - 11,2) / (70 - 11,2)),  peso 0,40   x = massimo stagionale del FWI
S_incendi = (0,60 n(FWI_giorni_alto) + 0,40 n(FWI_max)) / somma dei pesi presenti;   R_incendi = combina(S_incendi, E, V);   NON nel rischio complessivo
```
Soglia dello SPEI: -1, non -1,5. [McKee et al. 1993](https://climate.colostate.edu/pdfs/relationshipofdroughtfrequency.pdf) definiscono un evento di siccità quando l'indice raggiunge -1,0 o meno e danno le categorie moderata (da -1,00 a -1,49; 9,2 % del tempo), severa (da -1,50 a -1,99; 4,4 %) ed estrema (-2,00 o meno; 2,3 %): sotto -1 sta il 15,9 % del tempo, la probabilità di non superamento di -1 è 0,16. Nel periodo di base, per costruzione, i mesi con SPEI12 <= -1 sono circa 12 x 0,159 = 1,9 all'anno: per questo `lo = 2` vale «come il periodo di base»; `hi = 8` (due terzi dell'anno) è una scelta di progetto. Con -1,5 se ne attenderebbero 0,8 all'anno e il conteggio sarebbe spesso nullo (indicatore escluso come «sempre nullo»): meno informativo. Si usano entrambi gli indicatori: i mesi secchi misurano la durata, il minimo l'intensità; per il minimo `lo = -1` (inizio della siccità moderata, punteggio 0) e `hi = -2` (siccità estrema, punteggio 1). Pesi complessivi 0,20 nella siccità; i quattro pesi storici sono scalati di 0,8 e restano nelle stesse proporzioni (senza SPEI il punteggio è identico a prima).

Soglie del FWI: [EFFIS/JRC](https://forest-fire.emergency.copernicus.eu/about-effis/technical-background/fire-danger-forecast), classi di pericolo (letto il 13/12/2026): basso < 11,2; moderato 11,2-21,3; alto 21,3-38,0; molto alto 38,0-50,0; estremo 50,0-70,0; molto estremo > 70,0. `FWI_giorni_alto` conta i giorni con FWI >= 21,3 (inizio della classe «alto»); `hi = 90` giorni è circa la durata di giugno-agosto (92) ed è una scelta di progetto. Per `FWI_max`, `lo = 11,2` (fine della classe «basso») e `hi = 70` (inizio di «molto estremo»): gli estremi sono limiti di classe, la scala tra i due è lineare. Pesi 0,60 (persistenza del pericolo) e 0,40 (estremo di un solo giorno, più rumoroso).

Esclusioni e avvisi: un indicatore senza valori (SPEI con periodo di base sotto 10 anni, NaN) è escluso con avviso (che riporta anni di base e avviso di `edh_siccita`) e i pesi sono rinormalizzati; un indicatore con valore 0 in tutte le zone nei due periodi è escluso come «sempre nullo»; se mancano tutti gli indicatori il sotto-indice è n.d. (mai 0). Il primo anno di ogni serie SPEI è NaN (accumulo di 12 mesi) e la media di finestra lo ignora.

Correzione di quota: lo SPEI segue il percorso degli altri indici nuovi; il FWI, calcolato sulle serie orarie della cella, **non è disponibile per coppia zona-cella**: con la correzione di quota si usa il valore della cella senza correzione, dichiarato in `ctx["correzione_quota"]["indicatori_senza_correzione"]`, nell'avviso e quindi nel report. In zone molto più alte o più basse della cella il pericolo di incendio è sovra- o sottostimato.

Limiti: il FWI è un pericolo meteorologico, non la probabilità di incendio (mancano vegetazione e combustibile, ignizioni, gestione). La calibrazione dei range (6b) li esclude: classi ufficiali o scale standardizzate, non calcolati nel campione ampio (FWI orario costoso, nessuna base di calibrazione), `docs/CALIBRAZIONE_SOTTOINDICI.md`. Radar delle criticità a 13 assi (asse «Pericolo di incendio (FWI)» dopo il vento), tabella dei pericoli UE («Wildfire»: da non coperto a parzialmente coperto) e codici PNACC in `edh_adattamento.py`.

## 14. Tracciabilita dell'esecuzione (Lotto 1, solo metadati: R e i risultati non cambiano)

Moduli `edh_metadata.py`, `edh_performance.py`; punti di scrittura in `edh_pipeline.save_all` e `run_pipeline`. Nessuna formula del rischio e modificata: i test di regressione confrontano E, V e R = risk_index(H, E, V) con e senza diagnostica, con e senza recorder.

Manifest (`pipeline_manifest.json`, `schema_version` 1): scritto una sola volta dalla pipeline, con scrittura atomica (file temporaneo e `os.replace`), senza NaN o Infinity (`allow_nan=False`) e senza dati ereditati da esecuzioni precedenti. Contiene `run_id` (UTC + parte casuale), `creato_il`, versioni del software e `git_sha` se disponibile, parametri semplici (chiavi tipo token, secret, password, api_key, credential scartate; oggetti non semplici sostituiti dal nome del tipo), `risk_status` (`computed` o `not_requested`), `pesi`, `sensibilita` {calcolata, n, spread, seed}, `artifacts`.

Pesi effettivi per zona (E e V), da `edh_risk_norm.ev_diagnostics`:
```
peso_configurato_normalizzato_k = w_k / somma_gruppo(w)                       riparto teorico, uguale per tutte le zone
valid_mask_zk = componente k presente, finito e normalizzabile nella zona z
peso_effettivo_zk = w_k * valid_mask_zk / somma_k(w_k * valid_mask_zk)          somma 1 per zona; gruppo senza componenti valide: errore come prima
```
Stati di qualita per (zona, componente): `ok`, `colonna_assente`, `valore_mancante`, `normalizzazione_non_calcolabile`, `peso_zero`, `fuori_range` (saturato a 0 o 1, come prima). I punteggi n_k e la formula di S sono quelli della sezione 9: la diagnostica li riporta senza ricalcolarli. Esito in `pesi_effettivi_zone.csv`, nel manifest (riepilogo), nel report (colonna «Peso configurato normalizzato (riparto teorico)», elenco delle righe escluse).

Pericolo richiesto, eseguito, escluso: `hazard_requested` (configurato), `hazard_effective` (indicatori con peso effettivo > 0, dopo la rinormalizzazione), `hazard_missing_detail` con motivo `non_richiesto`, `input_assente` (colonna o indicatore non presente nei risultati; riportati peso e intervallo originali), `dominio_non_valido` (solo segnalato: l'indicatore resta nel calcolo per non cambiare R), `errore` (riservato). Un indicatore mancante non vale zero.

Seed: `run_risk_multi(sens_seed=0)` e inoltrato al Monte Carlo del modello multi, mai al clima (`run_pipeline` non ha più argomenti di rischio); con la stessa configurazione e lo stesso seed la sensibilita e identica. `sens_n` intero >= 1, `sens_spread` finito > 0, `sens_seed` intero >= 0, controllati prima di ogni calcolo (`edh_pipeline._check_sens`).

Prestazioni (`performance.json`, stesso `run_id` del manifest): per ogni fase (`zone`, `estrazione`, `indicatori`, `radiazione`, `export` in `run_pipeline`; `rischio` e `sensibilita` in `run_risk_multi`) durata in secondi (`time.perf_counter`), esito, errore con tipo e messaggio ripulito (query degli URL e coppie token=valore oscurate), differenza dei contatori di cache (anni letti da disco = hit, scaricati = miss; variabili statiche; apertura del dataset). Sono misure di una singola esecuzione, non un benchmark; picco di memoria e byte stimati non sono registrati. Il file e scritto anche se una fase fallisce.

## 15. Qualita, calendari, pesature e validazione (Lotto 2: AC-08, AC-09, AC-10)

Commit `ba19723` (AC-08), `fe282ea` (AC-09), `c439c77` (AC-10). Moduli nuovi: `edh_qualita_dati.py`, `edh_registro_indici.py`, `edh_pesature.py`, `edh_validazione.py`. R e i risultati esistenti non cambiano con dati completi; i tre cambi di risultato sono elencati in 15.5.

### 15.1 Completezza e giorni validi (AC-08)
```
ore_attese(anno, cella)  = 24 x giorni del calendario dell'anno          (365, 366, 360 secondo il calendario)
ore_disponibili          = ore con valore finito, dopo aver scartato gli istanti duplicati (si tiene il primo)
frazione_ore             = ore_disponibili / ore_attese
giorno_valido            = giorno UTC con tutte le 24 ore valide
anno_vuoto               = nessuna ora valida nell'anno per quella cella -> indicatore NaN, non 0
```
Nessuna scalatura proporzionale unica: ogni tipo di indice ha una regola e un flag proprio. Flag per tipo (`edh_qualita_dati.FLAG`): estremo `possibile_sottostima_estremo` (TXx e TNn solo se il giorno dell'estremo ha tutte le 24 ore: `estremo_giorno_completo`); conteggio e somma `limite_inferiore`; sequenza `sequenza_incerta`; media `copertura_bassa`; `ok` se la frazione di ore e almeno la soglia del tipo; `non_calcolabile` per anni vuoti. Soglie di completezza (valori di PROGETTO da confermare, non normativi): estremo 0,99, conteggio 0,99, somma 0,99, sequenza 1,0, media 0,90. Il controllo delle unita (`controlla_unita`) rifiuta, con errore, valori fuori da intervalli fisicamente plausibili (per esempio K al posto di degC); non converte nulla.

### 15.2 Calendari CF, sequenze, percentili, base (AC-08)
Calendari supportati: `standard`/`gregorian`/`proleptic_gregorian`, `noleap`/`365_day`, `360_day`; `julian` e `all_leap` sono rifiutati con errore esplicito. Il calendario del modello e preservato (nessuna conversione, nessuna interpolazione); il numero di giorni dell'anno e dichiarato negli attributi (`calendario`). Giorno di calendario: standard 1..366 con il 29 febbraio separato; noleap 1 marzo = 61; 360_day (mese - 1) x 30 + giorno. Nei calendari senza 29 febbraio la soglia del 29 febbraio non esiste; nei gregoriani senza dati per quel giorno si usa il ripiego dichiarato. `radiazione_extraterrestre` in 360_day porta il giorno dell'anno a 365 giorni (approssimazione dichiarata).

Soglie percentili: `soglie_percentile(x, base, q)`: per ogni giorno di calendario il quantile di tipo 8 (`median_unbiased`) dei valori della base nella finestra centrata di 5 giorni; la base e un intervallo di anni scelto e registrato (`periodo_base`, `periodo_base_anni`, `periodo_base_origine`, `periodo_base_impronta`). L'impronta e lo SHA-256 (16 cifre) di periodo, calendario e valori della base; `avvisa_se_base_cambiata` avvisa se due risultati hanno basi diverse: la base non cambia in silenzio. Le soglie vengono SOLO dalla base storica e sono applicate anche al futuro (nessun dato futuro entra nelle soglie; test dedicato). Calendari diversi tra serie e riferimento: errore. Il bootstrap di Zhang et al. (2005) per gli anni in base NON e implementato.

Sequenze: WSDI, CSDI e Lancet possono contare su serie continua con attribuzione esplicita (`conta_sequenze_continue`): `inizio` (la sequenza e dell'anno in cui comincia) o `giorni` (ogni giorno nell'anno in cui cade); senza parametro resta il taglio al 31 dicembre di prima. Il registro (`edh_registro_indici`) riporta per indice il margine minimo di contesto per un calcolo a blocchi di anni (`margine_batch`: Rx5day 4 giorni prima, EHF 30 prima e 2 dopo, percentili 0, sequenze serie continua). Il modulo `edh_contesto_batch`, che eseguiva il calcolo a blocchi, e stato rimosso il 09/12/2026 perche non collegato alla pipeline (recupero: `git show 28e019d:edh_contesto_batch.py`).

### 15.3 Pesature delle statistiche tra celle (AC-09)
```
area         w_c = area(cella c  ∩  unione delle zone)     [km2, EPSG:6933, equivalente]
popolazione  w_c = somma_z  pop_z x area(c ∩ z) / area(z)   densita uniforme dentro la zona
celle        w_c = 1 se area(c ∩ zone) > 0, altrimenti 0
media = somma(w v) / somma(w);   quantile q: posizione p_i = (somma cumulata dei pesi - w_i/2) / somma dei pesi, interpolazione lineare
```
Le tre pesature rispondono a domande diverse e non si sostituiscono: una pesatura non calcolabile (per esempio popolazione senza zone) e segnalata, mai rimpiazzata. Senza geometria resta il ripiego cos(latitudine) (valido solo su griglie regolari lon/lat) sulla maschera dei centri, ed e dichiarato. Mediana e quartili pesati restano quelli di prima; con pesi uguali coincidono con la mediana semplice; minimo e massimo sono sulle celle con peso positivo. `popolazione_coperta_pct` dichiara la quota di popolazione assegnata alla griglia (la parte di zona fuori dalla griglia non e assegnata).

Due regole, salvate separatamente (manifest `regole_spaziali`, tabelle, report): `map_selection_rule` (quali celle si colorano: `intersezione_qualsiasi_punto` con `edh_gridarea` attivo e geometria, altrimenti `centro_in_geometria`) e `aggregation_rule` (`cos_lat_centri` per il comportamento di default, oppure `area_intersezione`, `popolazione_ripartita`, `celle_contate`). Una cella che tocca soltanto il bordo di una zona molto piu piccola e colorata ma pesa 0.

Verde: la colonna `tree_canopy_pct` (copertura arborea, chioma) e uguale a `verde_pct`, che resta la chiave di pesi, contratto e norme (cambiarla rompe `PESO_V_VERDE`, `EV_SPEC`, il contratto e il notebook); `urban_green_space_pct` NON e calcolato. Radiazione: `edh_radiation.dichiarazione_risoluzione` registra nel manifest la risoluzione nativa (Climate DT standard, circa 0,35 gradi, misurata sulla griglia se presente), il ricampionamento lineare sulla griglia fine (circa 0,044 gradi), il tempo piu vicino entro 31 minuti e che le variabili sono modellate; il ricampionamento non aumenta la risoluzione informativa.

### 15.4 Validazione (AC-10)
`edh_validazione.valida` confronta due campioni, senza alcuna differenza giorno per giorno ne RMSE sincronizzato: distribuzione (media, deviazione standard, statistica KS senza valore p, distanza di Wasserstein), quantili 1, 5, 10, 25, 50, 75, 90, 95, 99 (tipo 8; precipitazione sui giorni con rr >= 1 mm), climatologia mensile (correlazione e rapporto delle ampiezze), giorni per anno sopra o sotto soglie ETCCDI, frequenza con cui il modello supera il 90 e il 10 percentile del riferimento (attesa 10%), numero e durata di ondate di caldo (Tmax sopra il 90 percentile del riferimento), di freddo (Tmin sotto il 10), periodi secchi e umidi, variabilita interannuale (almeno 8 anni). I giorni con meno di 24 ore valide sono NaN e spezzano le sequenze. Nessuna soglia di accettazione nel codice: senza `tolleranze` il giudizio e vuoto. Il rapporto (`validazione.json` e `.md`) contiene impronte SHA-256 degli ingressi e del contenuto, parametri, versioni; `ricalcola_impronta` rileva modifiche a mano.
Indici a soglia nel confronto con ERA5 (14/12/2026, `era5_compare.py`): `indicator_bias` riporta la media dei conteggi per cella (colonne `modello_celle`, `era5_celle`, `bias_celle`: ogni cella della griglia fa il suo conteggio sopra soglia, poi si media tra le celle; è la grandezza usata dal rischio), `indicator_bias_serie_area` il conteggio sulla serie oraria ridotta a una sola media d'area con pesi cos(lat) (colonne con suffisso `_serie`), con la stessa soglia per entrambe. Le due tabelle non sono confrontabili tra loro quando le celle sono più di una: la media spaziale smorza gli estremi e i conteggi sopra soglie alte (per esempio Tmax 30 °C) e le notti tropicali risultano più bassi sulla serie d'area. Sono registrati `n_celle_modello` e `n_celle_era5` (ERA5 a 0,25°, modello a circa 0,044°) e c'è un avviso se `n_celle_modello` > 4. Nessuna correzione di quota né di orografia è applicata al confronto; la correzione di 6,5 K/km vale solo per le coppie zona-cella del rischio. I risultati del rischio non cambiano.

Test differenziali con xclim 1.0.1 (versione fissata; `pip install xclim==1.0.1`; saltati se assente o diverso): in calendario noleap soglie percentili (p10 e p90, tx e tn), TX90p, TX10p, TN90p, TN10p, WSDI, CSDI, TXn, ID, DTR, R10mm, SDII, CWD, GSL, R95pTOT e Huglin coincidono a precisione di macchina; ET0 di Hargreaves differisce di circa 0,6% (costanti diverse, entro 1%). In calendario standard le soglie divergono per la politica del 29 febbraio (xclim usa il giorno dell'anno, che dopo il 28 febbraio si sposta negli anni bisestili; edh_indici_nuovi usa mese e giorno): le due politiche sono diverse, non una sbagliata. Non confrontati con xclim: EHF, Lancet, classe di aridita, Winkler (xclim non li ha con la stessa definizione).

### 15.5 Cambi di risultato dichiarati (Lotto 2)
1. Un anno o una cella senza alcun dato della sorgente danno NaN invece di 0 (`compute_indicators(maschera_anni_vuoti=True)` e `edh_indici_nuovi`); con dati completi o parziali i valori sono identici.
2. La finestra centrata di 5 giorni dei percentili di calendario usa solo giorni dentro la base (prima pescava 2 giorni fuori base ai bordi: perdita di informazione dal futuro o dal passato). Cambia le soglie solo ai bordi della base; coincide con `percentile_doy` di xclim.
3. `calcola_indici_nuovi(controlla_unita=True)` di default: errore su unita implausibili.
Fonti: ETCCDI https://etccdi.pacificclimate.org/list_27_indices.shtml ; climdex.pcic https://rdrr.io/cran/climdex.pcic/src/R/climdex.r ; EHF https://pmc.ncbi.nlm.nih.gov/articles/PMC4306859/ ; Lancet Countdown https://data.lancetcountdown.org/data-explorer/1.1.1-heatwave-exposure ; FAO-56 https://www.fao.org/4/x0490e/x0490e07.htm ; xclim https://xclim.readthedocs.io .

## 16. Osservazioni satellitari (opt-in; `docs/SENTINEL.md`)
- NDVI = (B08 - B04) / (B08 + B04) (Sentinel-2 L2A, pixel con SCL 2, 4, 5, 7). Verde da NDVI [%] = 100 · clip((NDVI - 0,2) / 0,6, 0, 1)² (frazione di vegetazione, forma di Carlson e Ripley 1997; estremo 0,2 = NDVI medio del suolo secondo Montandon e Small 2008; estremo 0,8 scelta di progetto per Sentinel-2 a 10 m; distinte da quelle dell'emissività).
- Emissività (Sobrino et al. 2004, doi 10.1016/j.rse.2004.02.003): NDVIs = 0,2, NDVIv = 0,5, εs = 0,97, εv = 0,99; 0,991 acqua (NDWI > 0, script CDSE); ε = εs se NDVI < NDVIs; ε = εv se NDVI > NDVIv; altrimenti ε = εv·Pv + εs·(1 - Pv) + dε, Pv = clip(((NDVI - NDVIs)/(NDVIv - NDVIs))², 0, 1), dε = (1 - εs)(1 - Pv)·F·εv, F = 0,55 (≈ 0,004·Pv + 0,986, eq. 13). Valori a mano: NDVI 0,15 / 0,4 / 0,7 danno 0,970 / 0,988 / 0,990. Opzione `SOGLIE_NDVI_DA_ISTOGRAMMA` (Sobrino et al. 2008, doi 10.1109/TGRS.2007.904834): NDVIs e NDVIv come percentili 5 e 95 dell'NDVI di zona. LST = BT / (1 + (λ·BT/ρ)·ln ε), BT in kelvin (LST poi in °C; con BT in °C la correzione sarebbe quasi nulla), λ = 10,895 µm, ρ = 14 380 µm·K (Artis e Carnahan 1982); senza correzione atmosferica.
- Valore di zona = mediana, tra gli anni, della mediana dei giorni validi (≥ 50 % di pixel validi) delle medie zonali giornaliere. Anomalia (SUHI) = valore di zona - media d'area pesata per superficie.
- LST e SUHI non entrano nel rischio: il modulatore H' = clip(H · (1 + 0,10 · clip(SUHI / 3 K, −1, 1)), 0, c) è stato rimosso il 10/12/2026 (vedi `docs/SENTINEL.md`).

## 16.1 Albedo a onde corte da Sentinel-2 (12/12/2026; `edh_albedo.py`, `ALBEDO_FONTE`)
- Albedo a banda larga di un pixel, con le riflettanze di superficie Sentinel-2 L2A (0-1): `α = 0,2266 ρB02 + 0,1236 ρB03 + 0,1573 ρB04 + 0,3417 ρB08 + 0,1170 ρB11 + 0,0338 ρB12`. La somma dei pesi è 1,0000 e non c'è termine noto. Fonte: Bonafoni e Sekertekin (2020), IEEE Geoscience and Remote Sensing Letters 17(9), 1618-1622, [DOI 10.1109/LGRS.2020.2967085](https://doi.org/10.1109/LGRS.2020.2967085) (titolo, volume, pagine e abstract verificati con [Crossref](https://api.crossref.org/works/10.1109/LGRS.2020.2967085) e con la [scheda dell'Università di Perugia](https://research.unipg.it/handle/11391/1476851)).
- **Come sono stati verificati i coefficienti.** Il testo dell'articolo non è liberamente consultabile da qui. I sei pesi sono stati riletti da due fonti secondarie indipendenti che li riportano per intero e coincidono: l'equazione 2 di Cheng et al. (2025), Earth System Science Data 17, 2147-2174, [https://essd.copernicus.org/articles/17/2147/2025/](https://essd.copernicus.org/articles/17/2147/2025/), e la tabella dei pesi di una [tesi della Lund University](https://lup.lub.lu.se/luur/download?func=downloadFile&recordOId=9140905&fileOId=9140907). Attenzione: la serie con B8A e termine noto -0,0049 (0,2688 B2 + 0,0362 B3 + 0,1501 B4 + 0,3045 B8A + 0,1644 B11 + 0,0356 B12) è di Liu et al., non di Bonafoni e Sekertekin, e non è usata.
- Validità dichiarata dagli autori: RMSE circa 0,02 (0,023 su sei stazioni SURFRAD, 0,021 in area urbana a Perugia), con superficie lambertiana e cielo sereno. È un'albedo di cielo sereno all'ora delle riprese, non una media di giornata; non considera le ombre di edifici e alberi.
- Unità: Sentinel Hub restituisce la riflettanza (DN/10000, valori negativi portati a 0 con `harmonizeValues`, [documentazione](https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/S2L2A.html)). La richiesta è la stessa dell'NDVI: l'evalscript fa la mediana per pixel dell'NDVI e dell'albedo sulle stesse osservazioni valide (SCL 2, 4, 5, 7; `dataMask` = 1; almeno 2 osservazioni) e scrive due bande UINT16 (albedo = q x 0,0001, q = 0 senza dato).
- Albedo di zona = media dei pixel validi (0-1) con il centro nella zona; per zone più piccole di un pixel si usa il pixel più vicino al punto interno della zona. La zona usa l'albedo di Sentinel-2 se almeno il 50 % dei suoi pixel è valido; altrimenti resta l'albedo del modello.
- Uso nel modello: nella Tmr (`edh_radiation.mean_radiant_temperature`) la radiazione riflessa dal suolo è `refl = GHI − SW netta` (albedo implicita della cella, circa 5 km) oppure `0,2·GHI` se il modello non la fornisce. Con `ALBEDO_FONTE = "sentinel2"` diventa `refl = α_zona · GHI` negli indicatori per coppia zona-cella; le zone senza albedo mantengono quella del modello. Con la correzione di quota applicata le coppie hanno anche la temperatura corretta; senza (orografia mancante o `QUOTA_CORREGGI_T = False`) si usano le stesse coppie con DT = 0, cioè temperature della cella e solo la radiazione riflessa diversa (`edh_quota_serie.prepara_solo_albedo`; in `correzione_quota` `solo_albedo = True` e `quota_applicata = False`; il report non mostra la tabella di correzione e dichiara il motivo). Serve `WITH_RADIATION`. Sensibilità attesa: circa 4 K di Tmr ogni 0,1 di albedo del suolo con cielo sereno a mezzogiorno (`docs/INDAGINE_ALBEDO_EMISSIVITA.md`).
- Confronto prima/dopo (report, sezione «Albedo da Sentinel-2»): nel primo anno storico, giugno-agosto, ore con GHI ≥ 600 W/m² (almeno una coppia della zona), media per zona di Tmr, UTCI e WBGT al sole con `refl` del modello e con `refl = α_zona · GHI`. L'albedo implicita della cella è la mediana di `refl/GHI` nelle stesse ore. Dal 14/12/2026 la WBGT di Liljegren (predefinita) usa l'albedo di zona come albedo del suolo (`WBGT_ALBEDO_SUOLO = True`, `alb_s`, termine riflesso `alb_s · GHI` come `refl` della Tmr), al posto del valore fisso 0,45 di Liljegren et al. (2008, costante `ALB_SUOLO`; confermato in [Climate Research 58:183](https://www.int-res.com/articles/cr2014/58/c058p183.pdf) e nel codice C originale riportato in [mdljts/wbgt](https://github.com/mdljts/wbgt/blob/master/src/wbgt.c.original)): nel confronto `wbgt_modello` usa 0,45 e `wbgt_s2` l'albedo di zona, quindi `d_wbgt` non è più nullo (scende con albedo minori di 0,45). Senza albedo di zona (o `ALBEDO_FONTE = "modello"`) resta 0,45; con `WBGT_ALBEDO_SUOLO = False` i risultati sono identici a quelli precedenti e `d_wbgt = 0`. Con `WBGT_METODO = "approssimato"` la WBGT segue la Tmr. Limite: la WBGT non usa l'albedo implicita della cella del modello (resta 0,45 dove manca l'albedo di zona), per non cambiare i risultati senza dato di zona.
- Emissività: Sentinel-2 non la fornisce; la LST Landsat e la Tmr restano con le emissività attuali (Sobrino 0,97 per il suolo nella LST, `eps_p` 0,97 per la persona nella Tmr). Proposta di valori per il costruito: `docs/INDAGINE_ALBEDO_EMISSIVITA.md`, nota del 12/12/2026.

## 16.2 Emissività del costruito nella LST diurna: catena CLMS, ISPRA, WorldCover (12/12/2026; `edh_emissivita.py`, `EMISSIVITA_COSTRUITO`)
- Fonte della quota costruita `f_imp` (parametro `EMISSIVITA_COSTRUITO`, predefinito `auto`; `clms`, `ispra`, `worldcover` forzano una sola fonte; `nessuno` = emissività di Sobrino senza correzione, «sobrino» è accettato come sinonimo). In `auto` si provano nell'ordine: (1) Copernicus HRL Imperviousness Density 2024 (10 m, densità di impermeabilizzazione 0-100 %, `f = IMD / 100`; [pagina del prodotto](https://land.copernicus.eu/en/products/high-resolution-layer-imperviousness/imperviousness-density-2024), [catalogo EEA](https://sdi.eea.europa.eu/catalogue/srv/api/records/f0bcb6f0-d775-4218-bec1-13adea01ff8f?language=all), pubblicato a maggio 2026, Sentinel-2 gennaio-dicembre 2024), con l'accesso CLMS della sezione 5 (stessa chiave `CLMS_SERVICE_KEY`, stessa cache: nessuna seconda richiesta); (2) consumo di suolo ISPRA/SNPA 2024 (10 m, solo Italia), dal raster già letto e messo in cache per il proxy d'impermeabilizzazione (nessun download); (3) ESA WorldCover 2021 v200, ripiego finale e unica fonte fuori dall'Italia. Vince la prima fonte che copre tutte le zone (almeno metà dei pixel LST con `f_imp`); se nessuna le copre tutte vince quella con più zone coperte (a parità la prima della catena, stato `parziale`). Le fonti non si mescolano nello stesso pixel. Una fonte non disponibile (CLMS senza chiave o servizio fuori linea, ISPRA fuori dall'Italia o senza raster, WorldCover senza rete) è saltata in silenzio: il motivo è nel manifest (`emissivita.tentativi`, `emissivita.avvisi`) e nel report; con una fonte forzata non disponibile resta Sobrino, dichiarato. Fonte usata e anno sono nel manifest (`fonte_usata`, `anno_fonte`), nel testo del notebook, nel titolo e nella didascalia del report.
- Definizione di «costruito» per fonte. CLMS: densità continua, `f_sub = IMD / 100` per sotto-pixel di 10 m; 0 è «non impermeabile» valido, 255 «fuori area», 254 e valori oltre 100 non validi (senza dato). ISPRA: `f_sub` = 1 per il consumo di suolo PERMANENTE (codici 1 e 2 del servizio: edifici, strade pavimentate, ferrovia, aeroporti, porti, altre aree impermeabili o pavimentate, serre permanenti pavimentate, discariche; [definizioni ISPRA](https://www.isprambiente.gov.it/it/attivita/suolo-e-territorio/suolo/il-consumo-di-suolo/definizioni)) e 0 per il resto: suolo non consumato, consumo reversibile (terra battuta, cantieri, cave, fotovoltaico a terra, strade non pavimentate), rotonde e svincoli, corpi idrici artificiali e serre non pavimentate (classi 4-6 non consumate). Il colore sconosciuto (255) è senza dato; un raster senza nessun pixel consumato (fuori dall'Italia il servizio è trasparente come il non consumato) è trattato come assente. WorldCover: `f_sub` = 1 se la classe è 50 «Built-up».
- Quota costruita per pixel Landsat: `f_imp` = media di `f_sub` sui sotto-pixel con dato dentro il pixel Landsat di 30 m (per WorldCover e ISPRA il rapporto tra sotto-pixel costruiti e sotto-pixel con dato). I raster (in gradi per CLMS e WorldCover, UTM 32N per ISPRA) si ricampionano con il vicino più prossimo su una griglia UTM di 10 m con gli stessi bordi del raster Landsat e si fa la media a blocchi 3 x 3. Dove meno della metà dei sotto-pixel ha dato `f_imp` non è definita e resta l'emissività di Sobrino.
- Emissività: `ε = f_imp · 0,964 + (1 − f_imp) · ε_Sobrino`, con `ε_Sobrino` quella di 16 (0,97 suolo, 0,99 vegetazione, 0,991 acqua, mista in mezzo). Il valore 0,964 (intervallo 0,956-0,972) è la media della classe «urbano» nella banda 10 di Landsat 8-9: ASTER 0,960 ± 0,008 a 10,25-10,95 µm e 0,969 ± 0,006 a 10,95-11,65 µm (Ranjbar et al. 2025, tabella 1, [DOI 10.1029/2024JH000464](https://doi.org/10.1029/2024JH000464)), media 0,964; controllo indipendente MODIS banda 31, urbano 0,966-0,970 (Snyder et al. 1998, [DOI 10.1080/014311698214497](https://doi.org/10.1080/014311698214497)); ASTER GEDv3 urbano banda larga 0,969 ([pubblicazione RSE 2021 sull'ASTER GEDv3](https://tc25.github.io/Papers/RSE_2021.pdf), controllo di ordine di grandezza, non la banda 10). È un valore di classe, non di materiale.
- LST con la nuova emissività alla stessa temperatura di brillanza `T_B`: `1/LST_nuova = 1/LST + (λ/ρ) · ln(ε_nuova / ε_Sobrino)`, con λ = 10,895 µm e ρ = 1,438 · 10⁻² m·K (le costanti della 16). Equivale a ricalcolare `LST = T_B / (1 + (λ T_B/ρ) ln ε)` con la nuova ε. Valore a mano (320 K, pixel interamente costruito, `ε_Sobrino` = 0,97): ε 0,964 dà +0,49 K, ε 0,956 dà +1,15 K, ε 0,972 dà −0,16 K, cioè 0,008 su ε vale circa 0,6 K; sulla vegetazione (`ε_Sobrino` = 0,99) il passaggio a 0,964 darebbe +2,1 K, ma un pixel interamente costruito ha raramente NDVI alto.
- Valore di zona: la mediana pluriennale della Statistics API non vede `f_imp`. La correzione di zona è additiva: media pixel per pixel di `LST_nuova − LST_Sobrino` sulla composita dell'ultima estate (stessi pixel prima e dopo), sommata a `sat_lst_giorno_c`; la SUHI è ricalcolata sui valori corretti. Approssimazione dichiarata: differenza dell'ultima estate applicata alla mediana pluriennale, `f_imp` fissa all'anno della fonte, mediana della LST trasformata ≈ trasformata della mediana (circa 0,02 K).
- LST notturna Sentinel-3 SLSTR (1 km): invariata. È un prodotto L2 ufficiale con emissività propria, la temperatura di brillanza non è disponibile qui (non si può ricalcolare) e il pixel di 1 km è quasi sempre misto, quindi una `f_imp` aggregata non rappresenta il pixel.
- Né LST né SUHI entrano nel rischio; la Tmr non cambia (`eps_p` 0,97 della persona).
- Dati e licenze. CLMS Imperviousness Density 2024: [DOI 10.2909/f0bcb6f0-d775-4218-bec1-13adea01ff8f](https://doi.org/10.2909/f0bcb6f0-d775-4218-bec1-13adea01ff8f), accesso libero con le condizioni Copernicus (citare la fonte, indicare le modifiche, non suggerire l'avallo dell'UE; [data policy](https://land.copernicus.eu/en/data-policy)); la validazione del prodotto 2024 è indicata come in sospeso sulla pagina del prodotto. Consumo di suolo ISPRA/SNPA 2024: [Mappatura del suolo consumato in Italia - 2024](https://www.geoportale.piemonte.it/geonetwork/serv/api/records/arlpa_to:CS_Italia_2024) (progetto di Monitoraggio del Consumo di suolo 2025 coordinato da ISPRA; distribuzione Arpa Piemonte, CC BY 4.0, attribuzione Arpa Piemonte - Geoportale); la classe è letta dal colore del servizio cartografico, il valore è binario a 10 m, massicciata ferroviaria e discariche contano come costruito e rotonde e svincoli no. ESA WorldCover 2021: Zanaga et al. 2022, [DOI 10.5281/zenodo.7254221](https://doi.org/10.5281/zenodo.7254221), CC BY 4.0; accuratezza globale 76,7 % ([catalogo CGIAR](https://cgiar-climate-data-hub.github.io/catalog/esa-worldcover-2021/)); manuale utente [PUM v2.0](https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/docs/WorldCover_PUM_V2.0.pdf).

## 16.3 Albedo ed emissività per classe di superficie (12/12/2026; `edh_superfici.py`, `ALBEDO_FONTE = "tabella"`, `ALBEDO_TABELLA_FILE`)
- Classi e codici ESA WorldCover 2021 v200: alberi (10), arbusti (20), prato e coltivo (30, 40, 90 zone umide erbacee: assegnazione di progetto), costruito (50), suolo nudo (60), acqua (80). Neve e ghiaccio (70), mangrovie (95), muschi e licheni (100) non sono tabulati.
- Frazioni di zona: `f_c = n_c / n_dato`, con `n_c` = pixel WorldCover (10 m) della classe con il centro dentro la zona e `n_dato` = pixel con dato (0 = senza dato). Zona più piccola di un pixel: pixel più vicino al punto interno. La zona usa la tabella se `Σ_tabulate n_c / n_pixel ≥ 0,5`; altrimenti resta Sentinel-2 o il modello. Avviso se i pixel di classi non tabulate superano il 5 % o se il dato copre meno del 90 % della zona.
- Albedo di zona: `α_zona = Σ_c f_c α_c / Σ_c f_c` (somma sulle classi tabulate; la neve non abbassa la media). Banda: `α_basso = Σ f_c α_c,basso / Σ f_c`, `α_alto = Σ f_c α_c,alto / Σ f_c` (tutte le classi al minimo o al massimo insieme: inviluppo prudente, non un intervallo statistico). Centro = valore centrale della tabella.
- Valori predefiniti (albedo a onde corte, basso / centro / alto): alberi 0,10 / 0,175 / 0,25 (LCZ A 0,10-0,20 e B 0,15-0,25); arbusti 0,15 / 0,225 / 0,30 (LCZ C); prato e coltivo 0,15 / 0,205 / 0,26 (LCZ D 0,15-0,25 e erba 0,26 di Oke 1987); costruito 0,10 / 0,15 / 0,27 (aree urbane del rapporto LBL-32467, dati Martien 1989, media 0,15; UMEP usa 0,15 per il suolo); suolo nudo 0,15 / 0,25 / 0,35 (LCZ E 0,15-0,30 e F 0,20-0,35); acqua 0,02 / 0,06 / 0,10 (LCZ G). Fonti: Stewart e Oke 2012, tabella 4; Bretz et al. 1992; Oke 1987; manuale SOLWEIG di UMEP. I centri sono scelte di progetto (punto medio, 0,15 per il costruito).
- Emissività per classe (banda 31 di MODIS, 10,78-11,28 µm, `ε31 ± rms_m_em`, tabella 1 di Wan 1997 e Snyder et al. 1998): centro = media delle classi MODIS associate, basso = minimo di `ε31 − rms` e alto = massimo di `ε31 + rms`, arrotondati verso l'esterno a 3 decimali. Alberi 0,983 / 0,988 / 0,992; arbusti 0,956 / 0,971 / 0,986; prato e coltivo 0,961 / 0,980 / 0,991; costruito 0,956 / 0,964 / 0,972 (valore di progetto della LST, invariato); suolo nudo 0,950 / 0,971 / 0,985; acqua 0,987 / 0,992 / 0,997. Emissività di zona `ε_zona = Σ f_c ε_c / Σ f_c`: nel report è un confronto; dal 13/12/2026 le emissività per classe entrano nella LST diurna per la parte non costruita del pixel (16.4).
- Uso nella Tmr: come in 16.1, `refl = α_zona · GHI` negli indicatori per coppia zona-cella. Con `"tabella"` l'albedo di zona è quella della tabella (centro); con `"sentinel2"` la tabella è il ripiego dichiarato per le zone senza Sentinel-2, prima del modello (ordine: Sentinel-2, tabella, modello). Con `"modello"` la tabella non è usata.
- Confronto del report: per zona, albedo della tabella (centro e banda), di Sentinel-2 e implicita del modello (mediana di `refl/GHI` nelle ore di riferimento), con le differenze. Sensibilità della Tmr: nelle stesse ore di 16.1 si ricalcolano Tmr e WBGT con `α_basso`, `α_centro` e `α_alto` (senza UTCI); `ΔTmr = Tmr(α_alto) − Tmr(α_basso)` e `ΔTmr per 0,1 di albedo = 0,1 · ΔTmr / (α_alto − α_basso)`. Tre calcoli in più, su un anno.
- Costruito non scomposto con la frazione impermeabile di 16.2: le definizioni dei prodotti sono diverse (CLMS IMD conta anche strade e piazzali), un solo valore di albedo per il costruito, doppio conteggio. La `f_imp` della catena e l'emissività media dei pixel della LST sono riportate come controllo.
- Non cambia: il valore 0,964 del costruito e la Tmr (`eps_p` 0,97 della persona, `lu` del modello). L'emissività per classe nella correzione della LST per i pixel non costruiti, proposta il 12/12/2026, è attiva dal 13/12/2026: sezione 16.4.
- Ipotesi non verificate: centri; associazione WorldCover-LCZ (albedo) e IGBP-WorldCover (emissività di arbusti, prato e coltivo, suolo nudo); zone umide come prato; media tra verde e secco senza stagione; banda 31 di MODIS al posto della banda 10 di Landsat; coltivo nudo o in stoppia e suolo bagnato possono uscire dall'intervallo. WorldCover ha una sola classe di costruito (accuratezza globale dell'utente 65,9 % e del produttore 73,2 % nella tabella globale della [validazione v2.0](https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/docs/WorldCover_PVR_V2.0.pdf)).
- File dell'utente (CSV o JSON): colonne `classe`, `albedo_basso`, `albedo_centro`, `albedo_alto`, `eps_basso`, `eps_centro`, `eps_alto`, `fonte` (obbligatoria), `nota`; le classi presenti sostituiscono quelle predefinite (albedo, emissività o entrambe), le altre restano; vincoli: albedo in 0-1, emissività in 0,80-1,00, basso ≤ centro ≤ alto; SHA-256 del file nel manifest; un file non valido ferma la sezione con un messaggio.

## 16.5 Sentinel: passo, PU e tetto (14/12/2026; `edh_sentinel.py`, `edh_sentinel_piano.py`, `edh_sentinel_raster.py`)
- PU di una richiesta = area in pixel / 512² · (bande lette / 3), minimo 0,005 ([ProcessingUnit](https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Overview/ProcessingUnit.html)); l'area in pixel scala con (10 m / passo)²: passo 20 m = un quarto, 30 m = un nono delle PU a 10 m. Bande lette: NDVI 3 (7 con albedo), LST notturna SLSTR 3, LST diurna Landsat 5 (B03, B04, B05, B10, BQA; prima 4).
- Fattore adattivo f = max(1, Σ PU lette / Σ PU stimate) sulle richieste già eseguite con lettura; PU contate nel tetto = Σ max(stima, lette) per le richieste eseguite + f · stima per le successive. Passo scelto dal minimo in {10, 20, 30} m per cui il costo con fattore sta nel residuo del tetto, dopo le richieste di priorità maggiore. Non cambia nessun risultato scientifico alla risoluzione di 10 m; a 20 o 30 m i valori di zona (mediane di medie zonali) si calcolano su pixel più grandi: dichiarato nel report.

## 16.6 OpenStreetMap a tessere (14/12/2026; `edh_osm_tessere.py`, `edh_osm_guard.py`, `edh_osm_nome.py`, `OSM_MAX_AREA_KM2`, `OSM_MAX_TESSERE`)
- Problema: il rettangolo delle zone più il margine superava `OSM_MAX_AREA_KM2` (1000 km²) e la ricerca delle strutture sensibili (fase 5b, ripiego OpenStreetMap con `USE_OSM`) si fermava con «Rettangolo OpenStreetMap di 1223 km2 (> 1000 km2)…». Ora non si ferma: oltre il limite il rettangolo si divide in tessere.
- Griglia fissa in gradi, ancorata a 0° di latitudine e longitudine: passo = min(15 km, √`OSM_MAX_AREA_KM2`) / 111,32 km per grado, uguale nei due assi. Una tessera ha quindi lato ≤ 15 km e area ≤ `OSM_MAX_AREA_KM2` (circa 170 km² a 41° N con 15 km). La griglia fissa fa riusare la cache di una tessera anche se l'area cambia.
- Si interrogano solo le tessere che toccano le zone allargate del margine (`MARGINE_RICERCA_KM`), non l'intero rettangolo: con zone sparse si risparmia la maggior parte delle richieste. Al massimo `OSM_MAX_TESSERE` (40) tessere; oltre, le tessere con più superficie di zona si interrogano e le altre sono dichiarate mancanti, con la stima del tempo (circa 20 s a tessera più 2 s di pausa; stima prudente, non misurata su Overpass reale).
- Una tessera alla volta, specchi in ordine, pausa di 2 s dopo ogni richiesta di rete (non dopo una risposta da cache). Cache per tessera e per elenco di categorie (cartella `osm` di `DATI_DIR`, 30 giorni): nessun secondo download. Risultati uniti eliminando i duplicati per id OSM (un elemento può stare in più tessere).
- Tessera non ottenuta: le altre proseguono; il risultato è dichiarato PARZIALE con le tessere mancanti e il motivo nel manifest (voce `osm_tessere`) e nel report; i conteggi nelle aree mancanti sono sottostimati e un conteggio nullo non prova l'assenza di strutture. Se nessuna tessera risponde il risultato è vuoto con avviso, senza fermare la pipeline.
- Ospedali per nome (`OSPEDALI_OSM_NOME`): stessa suddivisione, stessa cache per tessera nella cache dei servizi (servizio overpass) e stesso riepilogo in `funzioni_sensibili_stato`. Mobilità (5d): già a tessere di 0,05° con cache per tessera, invariata.
- Valori letti a ogni chiamata: `OSM_MAX_AREA_KM2` e `OSM_MAX_TESSERE` sono passati ai moduli dalla cella Avanzate 2 (`edh_config.applica`); prima restavano al valore che la cella 2 aveva applicato.
- Fonte: le istanze pubbliche di Overpass indicano come misura prudente al massimo circa 10000 richieste e circa 1 GB al giorno per utente e sconsigliano di unire riquadri per scaricare tutto il mondo ([Overpass API, Commons](https://dev.overpass-api.de/overpass-doc/en/preface/commons.html)); 15 km, 250 km² e 40 tessere sono scelte di progetto, non soglie del servizio. Provato con risposte simulate; non provato su Overpass reale.

## Riferimenti e verifica formula-codice (09/12/2026)

Le formule del report Word sono in `edh_report_methods.py` (30 gruppi, 105 formule). Ogni formula ha un tag in `TAGS` con le chiavi del registro bibliografico (`edh_bibliografia.py`, 53 voci di letteratura, 13 norme, 9 fonti dati), oppure `progetto` (scelta di progetto senza fonte) o `def` (definizione elementare). Nel documento il tag diventa l'etichetta a fine formula: `[n, m]`, `[scelta di progetto]`, `[definizione elementare]` o mista. `test_bibliografia.py` fallisce se una formula non ha tag valido, se una chiave non e nel registro, se ci sono duplicati, se una citazione manca dalla bibliografia o viceversa. L'elenco con metodo di verifica per voce e in `docs/BIBLIOGRAFIA.md` (generato con `python3 tools/verifica_riferimenti.py --scrivi`; senza `--scrivi` ripete la verifica in rete).

Discrepanze formula-codice trovate e corrette nel testo del report (il codice non e cambiato, salvo l'ultima voce):

- Umidita relativa limitata a [0, 100] e Td <= T.
- Heat Index: selezione tra formula semplice e regressione con (HI_s + T)/2 >= 80 F.
- Stull: RH limitata a 5-99 %.
- EHF: DMT = (Tmax_d + Tmin_{d+1})/2, non la media di 24 ore.
- GSL: usa la Tmedia di 24 ore; ET0, Winkler e Huglin usano (Tmax + Tmin)/2. Fine stagione = ultimo giorno se manca un periodo freddo.
- Tmr all'ombra: svf 0,5, diretta 0, diffusa ridotta a svf D, lunga discendente svf Ld + (1 - svf) 0,95 sigma Ta^4; riflessa e lunga ascendente non ridotte.
- Mancavano nel testo: cos z, angolo orario, I0h, kt (S0 = 1361), Ra di FAO-56, conteggi SU / giorni caldi / TR-FD separati, wet days >= 1 mm.
- LST Landsat: la formula usa BT in kelvin (`lst_da_bt`), come la forma originale di Artis e Carnahan; prima BT era in gradi Celsius. Cambia i risultati; funzione opt-in, non eseguita su dati reali.

Scelte di progetto dichiarate nel report: ondata Tmax > 35 C per 3 giorni, soglie fisse dei conteggi e dei comfort, pesi preimpostati H/E/V e dei sotto-indici, classi di rischio a passo 0,2, pavimento 0,02 di `risk_index`, offset di +-30 min della geometria solare, pesi 0,5 degli emisferi isotropi della Tmr (adattamento semplificato di Thorsson 2007), verde da NDVI con soglie 0,2 e 0,8, range dei punteggi di mobilita.

### QDM (correzione del bias)

tau = (rango - 0,5)/n nel campione futuro del gruppo (mese, blocco orario); additiva x' = F_o^-1(tau) + x - F_mh^-1(tau); moltiplicativa x' = F_o^-1(tau) * x / F_mh^-1(tau) con rapporto limitato a [0, 10]; quantili lineari (tipo 7); precipitazione: frequenza futura delle ore piovose p_o * p_f / p_h e QDM moltiplicativa solo sulle ore piovose; minimo 200 valori. Riferimento: Cannon, Sobie e Murdock (2015), https://doi.org/10.1175/JCLI-D-14-00754.1 (nel registro).

### Limiti della verifica

I testi integrali di ISO 7243 e ISO 7726 (a pagamento) non sono stati consultati; ISO 7726:1998 e ritirata e sostituita da ISO 7726:2025 (3a edizione, ottobre 2025, https://www.iso.org/standard/78238.html: modifiche principali secondo il preambolo = grandezze fondamentali/derivate e incertezza di misura), la formula del globo e quella del 1998, non riverificata sulla 2025. Spencer (1971), Sonntag (1990) e Huglin (1978) sono citazioni bibliografiche senza link. La formula Magnus usa 17,62 e 243,12 (WMO-No. 8, Sonntag), non i coefficienti di Alduchov-Eskridge.


## Scala del pericolo oltre la saturazione (09/12/2026)

Modulo `edh_scala_pericolo.py`. Decisione dell'utente: i punteggi degli indicatori di pericolo non sono piu troncati a 1 sopra il limite alto del range ma proseguono con la stessa pendenza,
`n = (x - lo) / (hi - lo)` con minimo 0, fino al tetto tecnico `PERICOLO_CAP = 3,0` (scelta di progetto, parametro avanzato) che evita che un solo indicatore domini H.
`PERICOLO_OLTRE_SATURAZIONE = False` riproduce il troncamento a 1. Solo il pericolo si estende: E, V, mobilita e informativi, e le normalizzazioni usate dai metodi di pesatura
(entropia, CRITIC, Monte Carlo: matrici limitate a 1) restano in [0, 1]. Il report avvisa, per indicatore, la quota di zone o celle oltre il range e suggerisce la calibrazione (opzionale).
Con H > 1 il rischio e coerente con R = f(H, E, V): il pavimento 0,02 vale come prima; il massimo e c^(1/3) (geometrico), c (prodotto), (c + 2)/3 (somma).
La mappa per cella 7b mostra i valori degli indicatori (non i punteggi): non cambia. Non provato in Colab ne con dati EDH reali.

## 16.4 Emissività per classe nella LST diurna: parte non costruita del pixel (13/12/2026; `edh_emissivita.py`, `EMISSIVITA_CLASSI = "tabella"`)
- Parametro `EMISSIVITA_CLASSI`: `"tabella"` (predefinito, approvato dal proprietario il 13/12/2026) o `"nessuna"` (la parte non costruita torna all'emissività di Sobrino della 16, comportamento del 12/12/2026). Con `EMISSIVITA_COSTRUITO = "nessuno"` non c'è alcuna correzione e `EMISSIVITA_CLASSI` non ha effetto. Le classi si applicano solo dove la catena di 16.2 fornisce `f_imp`.
- Formula: `ε = f_imp · 0,964 + (1 − f_imp) · ε_nc`, con `ε_nc = Σ n_c ε_c / Σ n_c` media, sui sotto-pixel WorldCover di 10 m dentro il pixel Landsat di 30 m, delle emissività centro della tabella 16.3 per le classi non costruite tabulate (alberi, arbusti, prato e coltivo, suolo nudo, acqua; WorldCover 10, 20, 30, 40, 90, 60, 80). Il costruito di WorldCover (classe 50) è escluso: la quota costruita viene dalla catena delle fonti e la formula del costruito (0,964, catena delle fonti di 16.2) non cambia. Neve, mangrovie e muschi non sono tabulati e non pesano.
- Soglia: se i sotto-pixel non costruiti di classi tabulate sono meno del 10 % di quelli con dato (`MIN_FRAC_NON_COSTRUITO`, scelta di progetto) o il ritaglio WorldCover manca, in quel pixel resta Sobrino. Stato della fonte per classe: `ok` se almeno il 95 % dei pixel con parte non costruita ha `ε_nc`; `parziale` altrimenti; `non_disponibile` se WorldCover non si legge (resta Sobrino, avviso nel manifest e nel report). Il ritaglio WorldCover si cerca prima nella cache (stesso ritaglio di 16.3); se manca c'è una sola lettura dei tasselli pubblici, senza credenziali.
- LST con la nuova emissività alla stessa temperatura di brillanza, come in 16.2: `1/LST_nuova = 1/LST + (λ/ρ) · ln(ε_nuova / ε_Sobrino)`. Effetto: 0,008 su ε vale circa 0,6 K; in 16.2 e 16.3 gli scarti tra `ε_Sobrino` e i centri sono di 0,001-0,02 per classe, quindi da pochi decimi a circa 1,5 K sulla vegetazione fitta (0,988 contro 0,99: −0,1 K; arbusti 0,971 contro 0,97: nullo; prato 0,980; suolo nudo 0,971).
- Banda e ipotesi dichiarate nel report e nel manifest (`emissivita.classi`: `richiesto`, `stato`, `motivo`, `banda`, `ipotesi`, `frac_pixel`, `tabella`, `da_cache`): le emissività sono quelle della banda 31 di MODIS (10,78-11,28 µm; [Wan 1997, tabella 1](https://modis.gsfc.nasa.gov/MODIS/LAND/REPORTS/wan.1997.4.pdf); Snyder et al. 1998, [DOI 10.1080/014311698214497](https://doi.org/10.1080/014311698214497)), non la banda 10 di Landsat (10,6-11,19 µm); le corrispondenze IGBP-WorldCover per arbusti, prato e coltivo e suolo nudo sono ipotesi; i centri sono scelte di progetto; WorldCover ha accuratezza globale 76,7 % e, per il costruito, 65,9 % (utente) e 73,2 % (produttore).
- Report: sezione «Emissività per classe di superficie» con la tabella per zona (`ε_Sobrino` media, `ε_nc` media, ΔLST solo costruito e con le classi, bande con `ε` bassa e alta della tabella) e i limiti. File dell'utente: `ALBEDO_TABELLA_FILE` vale anche qui; file non valido ferma la sezione con un messaggio (`ErroreTabella`).
- Non cambia: LST notturna SLSTR, Tmr (`eps_p` 0,97), rischio (né LST né SUHI vi entrano).
