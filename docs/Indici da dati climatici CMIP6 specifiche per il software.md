# Indici calcolabili da dati climatici e scenari CMIP6: specifiche per un software

## Sintesi

Il report raccoglie gli indici di comfort, salute, edifici, estremi climatici, siccità, agro-bioclima, incendi, erosione e uso del suolo che si possono calcolare da variabili CMIP6. Per ciascuno indica gli input CMIP6, la formula, i limiti di validità e la fonte. Insieme al report vengono consegnati tre file pronti per lo sviluppo:

- `climindex.py`: implementazioni NumPy vettorializzate di oltre 80 funzioni (psicrometria, comfort, salute, edifici, ETCCDI, ET0, SPI/SPEI, bioclima, morphing, QDM).
- `test_climindex.py`: test contro valori noti (per esempio gli esempi 8 e 18 della FAO-56, l'esempio di Stull 2011, la tabella NWS). Tutti i test passano.
- `indices_registry.json` e `.csv`: catalogo di 41 indici con id, input CMIP6, frequenza, formula, unità, funzione e fonte, utilizzabile come registro dati del software.

Tre vincoli guidano il progetto del software:

1. Molti indici di comfort (UTCI, WBGT, Tmrt) richiedono dati orari o sub-orari. I dati giornalieri CMIP6 non bastano senza ricostruire il ciclo diurno.
2. I dati dei modelli vanno corretti (bias adjustment) prima di calcolare soglie assolute come SU > 25 °C o TR > 20 °C.
3. Gli indici basati su percentili richiedono un periodo di riferimento coerente tra osservazioni e modelli.

## Dati CMIP6 e scenari

### Scenari e periodi

ScenarioMIP è [l'attività principale della fase 6 di CMIP6 per le proiezioni multi-modello basate su scenari alternativi](https://gmd.copernicus.org/articles/9/3461/2016/). Su Copernicus CDS gli esperimenti storici coprono [tipicamente 1850–2014](https://cds.climate.copernicus.eu/datasets/projections-cmip6) e le proiezioni SSP-RCP [tipicamente 2015–2100, con poche estensioni al 2300 per SSP1-2.6, SSP5-3.4-overshoot e SSP5-8.5](https://cds.climate.copernicus.eu/datasets/projections-cmip6). La risoluzione temporale del dataset CDS è mensile o giornaliera.

### Variabili minime necessarie

Il foglio delle variabili prioritarie dell'AR6 elenca per ciascuna variabile la tabella MIP e la frequenza richiesta ([foglio AR6 WG1](https://wcrp-cmip.github.io/WGCM_Infrastructure_Panel//Papers/AR6_WG1_priority_variables_Public_v1.0.xlsx)):

| Variabile CMIP6 | Descrizione | Tabelle e frequenze elencate | Unità |
|---|---|---|---|
| tas | temperatura dell'aria a 2 m | Amon, day, 3hr | K |
| tasmax, tasmin | massima e minima giornaliera | day | K |
| pr | flusso di precipitazione | Amon, day, 3hr | kg m-2 s-1 |
| hurs, huss | umidità relativa e specifica | Amon, day (huss anche 3hr) | % e kg/kg |
| sfcWind, sfcWindmax | vento a 10 m (sfcWindmax giornaliero) | day (sfcWindmax) | m/s |
| rsds, rlds | radiazione onde corte e lunghe incidenti | Amon (mensili nel foglio AR6) | W m-2 |
| ps, psl | pressione di superficie e al livello del mare | Amon, day | Pa |
| evspsbl | evapotraspirazione | Amon | kg m-2 s-1 |
| mrso, mrsos | umidità del suolo totale e superficiale | Lmon | kg m-2 |
| snw, snc | quantità e copertura nevosa | LImon, day | kg m-2, % |

Le unità sono quelle del [catalogo CDS](https://cds.climate.copernicus.eu/datasets/projections-cmip6) (temperatura in K, precipitazione in kg m-2 s-1, radiazione in W m-2) e coincidono con le bande di [NEX-GDDP-CMIP6 su Earth Engine](https://developers.google.com/earth-engine/datasets/catalog/NASA_GDDP-CMIP6?hl=it).

### Dataset già corretti e ridotti di scala

| Dataset | Caratteristiche | Fonte |
|---|---|---|
| NEX-GDDP-CMIP6 | Risoluzione 1/4°, giornaliero, 1950–2100. Il data descriptor riporta 35 GCM e cinque esperimenti (storico, SSP126, SSP245, SSP370, SSP585) con metodo BCSD giornaliero. Il catalogo Earth Engine elenca 34 modelli e solo storico, ssp245 e ssp585, con le bande hurs, huss, pr, rlds, rsds, sfcWind, tas, tasmax, tasmin. | [Nature Scientific Data](https://www.nature.com/articles/s41597-022-01393-4), [Earth Engine](https://developers.google.com/earth-engine/datasets/catalog/NASA_GDDP-CMIP6?hl=it) |
| ISIMIP3b | Cinque modelli primari (GFDL-ESM4, IPSL-CM6A-LR, MPI-ESM1-2-HR, MRI-ESM2-0, UKESM1-0-LL) e cinque secondari; variabili hurs, huss, pr, prsn, ps, rlds, rsds, sfcWind, tas, tasmax, tasmin; per ps e sfcWind sono previsti proxy da psl/uas/vas. | [Fact sheet ISIMIP3b](https://www.isimip.org/documents/413/ISIMIP3b_bias_adjustment_fact_sheet_Gnsz7CO.pdf) |

La discrepanza tra data descriptor e catalogo Earth Engine (numero di modelli e SSP disponibili) va verificata sull'archivio effettivamente usato prima di fissare l'elenco di scenari nel software.

### Uso del suolo CMIP6

LUH2 fornisce [12 stati di uso del suolo sub-griglia a 0,25°, annuali dal 850 al 2100](https://gmd.copernicus.org/articles/13/5425/): c3ann, c4ann, c3per, c4per, c3nfx (colture), pastr (pascolo gestito), range (praterie), primf, primn, secdf, secdn (foreste e non-foreste primarie e secondarie), urban. Gli scenari futuri sono prodotti da cinque modelli integrati: [SSP1-2.6 con IMAGE, SSP2-4.5 con MESSAGE, SSP3-7.0 con AIM, SSP5-8.5 con REMIND-MAgPIE](https://gmd.copernicus.org/articles/13/5425/). I file sono [states.nc, transitions.nc e management.nc per ciascuno dei quattro scenari principali](https://luh.umd.edu/data.shtml).

## Preparazione dei dati

### Conversioni e grandezze derivate

Queste funzioni sono già in `climindex.py`:

```python
T_c   = tas - 273.15                              # K -> C
pr_mm = pr * 86400                                # kg m-2 s-1 -> mm/giorno
Rs_MJ = rsds * 0.0864                             # W m-2 (media giornaliera) -> MJ m-2 giorno-1
e_hPa = huss * (ps/100) / (0.622 + 0.378*huss)    # pressione di vapore da umidità specifica
RH    = 100 * e_hPa / es(T)                       # es: Bolton 6.112 exp(17.67 T/(T+243.5)) hPa
u2    = sfcWind * 4.87/ln(67.8*10 - 5.42)         # = 0.748 * u10 (FAO-56 eq. 47)
```

La formula di saturazione di Bolton e l'inversione per la temperatura di rugiada, `Td = 243.5 ln(e/6.112) / (17.67 − ln(e/6.112))`, sono riportate in [una review sul calcolo del WBGT da dati meteorologici](https://www.jniosh.johas.go.jp/en/indu_hel/doc/IH_50_4_267.pdf). Per `u2` la [FAO usa 0,748 come coefficiente nell'esempio di conversione da 10 m a 2 m](https://www.fao.org/4/x0490e/x0490e08.htm). Se ps manca, ISIMIP3b la [approssima con ps = psl exp(−g orog/(R tas))](https://www.isimip.org/documents/413/ISIMIP3b_bias_adjustment_fact_sheet_Gnsz7CO.pdf), e il vento con [sqrt(uas² + vas²)](https://www.isimip.org/documents/413/ISIMIP3b_bias_adjustment_fact_sheet_Gnsz7CO.pdf).

### Bias adjustment

| Metodo | Idea | Fonte |
|---|---|---|
| ISIMIP3BASD | Mappatura dei quantili parametrica per variabile, cella e mese, con trasferimento del segnale di cambiamento quantile per quantile. Additiva per temperatura e pressione, moltiplicativa o mista per pr, sfcWind e tasrange, con variabili limitate per hurs e rsds. | [Lange 2019, GMD](https://gmd.copernicus.org/articles/12/3055/2019/) |
| Quantile Delta Mapping | Preserva i cambiamenti relativi dei quantili del modello, riducendo la distorsione degli estremi di precipitazione. | [Cannon et al. 2015](https://journals.ametsoc.org/view/journals/clim/28/17/jcli-d-14-00754.1.xml) |
| Delta change e morphing | Si applicano ai dati osservati o al file climatico i cambiamenti mensili del modello. | [Belcher et al. 2005](https://weathershift.com/resources/public/Constructing%20Design%20Weather.pdf) |

`climindex.py` implementa QDM (`quantile_delta_mapping`, additivo e moltiplicativo) e il morphing; per un uso operativo conviene appoggiarsi a xclim.sdba o al codice ISIMIP3BASD ufficiale.

### Indicazioni sul trattamento statistico (raccomandazioni di progetto)

- Calcolare gli indici su finestre di 20 o 30 anni (per esempio 2041–2070, 2071–2100) e riportare i delta rispetto al periodo storico 1995–2014 o 1981–2010.
- Su ensemble di modelli: mediana e percentili 10–90, più la frazione di modelli che concordano sul segno del cambiamento.
- Non mescolare modelli con calendari diversi (alcuni usano 360 o 365 giorni): normalizzare il calendario prima di aggregare. Questa avvertenza è di pratica generale e non è stata verificata in una fonte specifica di questa ricerca.

## Comfort termico all'aperto e stress da calore

| Indice | Formula | Input CMIP6 | Validità e note | Fonte |
|---|---|---|---|---|
| Heat Index (NWS) | Stima semplice HIs = ((0.5 (T + 61 + 1.2 (T − 68) + 0.094 RH)) + T)/2 in °F. Se HIs < 80 si usa HIs; altrimenti regressione di Rothfusz (9 coefficienti: −42.379, 2.04901523 T, 10.14333127 RH, −0.22475541 T·RH, −0.00683783 T², −0.05481717 RH², 0.00122874 T²·RH, 0.00085282 T·RH², −0.00000199 T²·RH²). Correzioni: RH < 13 con 80 ≤ T ≤ 112 °F sottrae ((13 − RH)/4)·sqrt((17 − \|T − 95\|)/17); RH > 85 con 80 ≤ T ≤ 87 °F aggiunge ((RH − 85)/10)·((87 − T)/5). | tas o tasmax, hurs | La regressione non è valida in condizioni estreme oltre i dati di Steadman. Lu e Romps (2022) estendono il campo di validità. | [NWS/WPC](https://www.wpc.ncep.noaa.gov/html/heatindex_equationbody.html), [pythermalcomfort](https://pythermalcomfort.readthedocs.io/en/latest/documentation/models.html) |
| Temperatura apparente (Steadman, BoM) | AT = Ta + 0,33·e − 0,70·ws − 4,00; con radiazione: AT = Ta + 0,348·e − 0,70·ws + 0,70·Q/(ws + 10) − 4,25. e in hPa, ws a 10 m, Q radiazione netta assorbita. | tas, huss o hurs, sfcWind (rsds per Q) | e = rh/100·6,105·exp(17,27 Ta/(237,7 + Ta)) | [BoM](https://www.bom.gov.au/info/thermal_stress/) |
| Humidex | H = T + 0,5555 (e − 10), e = 6,11 exp[5417,7530 (1/273,15 − 1/Td)], Td in K | tas, Td da hurs o huss | Indicatore canadese di temperatura percepita | [Environment Canada](https://www.canada.ca/en/environment-climate-change/services/climate-change/canadian-centre-climate-services/display-download/technical-documentation-climate-normals.html) |
| Wind chill | W = 13,12 + 0,6215 T − 11,37 V^0,16 + 0,3965 T V^0,16 (T ≤ 0 °C, V ≥ 5 km/h, V a 10 m); per 0 < V < 5 km/h: W = T + [(−1,59 + 0,1345 T)/5] V | tas, sfcWind | Relevante solo per climi freddi | [Environment Canada](https://www.canada.ca/en/environment-climate-change/services/climate-change/canadian-centre-climate-services/display-download/technical-documentation-climate-normals.html) |
| Bulbo umido (Stull) | Tw = T atan[0,151977 (RH + 8,313659)^½] + atan(T + RH) − atan(RH − 1,676331) + 0,00391838 RH^(3/2) atan(0,023101 RH) − 4,686035 | tas, hurs | Valida a 101,325 kPa, UR 5–99 %, T da −20 a 50 °C; errore medio assoluto 0,28 °C | [Stull 2011](https://journals.ametsoc.org/view/journals/apme/50/11/jamc-d-11-0143.1.pdf) |
| WBGT semplificato (BoM) | WBGT = 0,567 Ta + 0,393 e + 3,94 (e in hPa) | tas, hurs | Assume radiazione medio-alta e vento debole; può sovrastimare con nuvole, vento, di notte | [BoM](https://www.bom.gov.au/info/thermal_stress/) |
| WBGT ISO 7243 | Esterno al sole: 0,7 tnw + 0,2 tg + 0,1 ta; interno o ombra: 0,7 tnw + 0,3 tg | tnw e tg da modello (Liljegren) con rsds, sfcWind, tas, hurs, ps | Per dati meteorologici la review raccomanda Liljegren et al. (2008) per l'esterno: [differenze < 1 °C per il 95 % del tempo](https://www.jniosh.johas.go.jp/en/indu_hel/doc/IH_50_4_267.pdf). Il limite ISO per riposo, acclimatati, è [32,4 °C](https://www.inail.it/content/dam/prevenzione-e-sicurezza/documenti/conoscere-il-rischio/2024/08/Ambienti%20severi%20caldi_norme%20tecniche%20pdf%202024.pdf). | [ISO 7243 via INAIL](https://www.inail.it/content/dam/prevenzione-e-sicurezza/documenti/conoscere-il-rischio/2024/08/Ambienti%20severi%20caldi_norme%20tecniche%20pdf%202024.pdf) |
| UTCI | UTCI = Ta + f(Ta, RH, v10, Tmrt): polinomio di sesto grado. Limiti: −50 ≤ Ta ≤ 50 °C; −30 ≤ Tmrt − Ta ≤ 70 °C; RH ≤ 100 %; vento limitato a 17 m/s. | tas, hurs, sfcWind (10 m), Tmrt | Ambiente di riferimento: vento 0,5 m/s a 10 m, UR 50 % (vapore max 20 hPa sopra 29 °C), 135 W/m² di metabolismo. [pythermalcomfort limita v a 0,5–17 m/s e il vapore a 0–5 kPa](https://pythermalcomfort.readthedocs.io/en/latest/documentation/models.html). | [ECMWF](https://confluence.ecmwf.int/spaces/FCST/pages/462912535/New+parameters+heat+and+cold+indices+mean+radiant+temperature+and+globe+temperature) |
| Tmrt da flussi | Tmrt = [S_str/(ε_p σ)]^¼ con coefficienti ERA5-HEAT: α_ir = 0,7, ε_p = 0,97, fattore angolare 0,5, σ = 5,67·10⁻⁸ | rsds, rlds, rsus, rlus, angolo zenitale | ERA5-HEAT calcola [cinque componenti radiative](https://onlinelibrary.wiley.com/doi/full/10.1002/gdj3.102): onda lunga dall'atmosfera, dal suolo, solare diretta, diffusa isotropa, riflessa. Nel codice la formula è in `mrt_from_fluxes`. | [ERA5-HEAT](https://onlinelibrary.wiley.com/doi/full/10.1002/gdj3.102) |

Categorie di stress UTCI (soglie in °C): [> 46 estremo caldo; 38–46 molto forte; 32–38 forte; 26–32 moderato; 9–26 nessuno stress; 0–9 freddo lieve; da −13 a 0 freddo moderato](https://confluence.ecmwf.int/spaces/FCST/pages/462912535/New+parameters+heat+and+cold+indices+mean+radiant+temperature+and+globe+temperature). Le classi di freddo forte, molto forte ed estremo (−27, −40) sono quelle standard UTCI e non sono state riverificate in questa ricerca. Un articolo GMD del 2026 riporta per l'estremo caldo una soglia di 43 °C: la discrepanza va chiarita prima di fissare le soglie nel software, e in ogni caso conviene usare 46 °C come da ECMWF.

Librerie già pronte per UTCI, WBGT e Tmrt: [thermofeel (ECMWF) calcola apparent temperature, heat index, humidex, NET, UTCI, WBGT, wind chill, Tmrt, temperatura di globo e bulbo umido](https://thermofeel.readthedocs.io/en/latest/guide/overview.html); [pythermalcomfort include PMV/PPD ISO 7730, SET, PET, UTCI, heat index (Rothfusz, Lu e Romps) e i modelli adattivi](https://pythermalcomfort.readthedocs.io/en/latest/documentation/models.html). Si consiglia di usarle per UTCI e Liljegren e di validare le implementazioni interne confrontandole con esse.

### Il problema dei dati giornalieri

CMIP6 e NEX-GDDP forniscono per umidità e radiazione solo medie giornaliere. L'UR media giornaliera non coincide con quella nell'ora di Tmax, quindi un Heat Index calcolato con tasmax e hurs medio sottostima il picco. Per UTCI, WBGT e Tmrt servono almeno dati orari. Approcci possibili (raccomandazione di progetto):

- usare dataset sub-giornalieri (CORDEX, CMIP6 3hr) quando disponibili;
- ricostruire il ciclo diurno di temperatura da tasmax e tasmin e quello della radiazione dall'angolo solare;
- tenere separati nel software gli indici "daily-safe" (Heat Index con tasmax e UR costante, WBGT BoM, apparent temperature) da quelli "hourly-required" (UTCI, Liljegren, Tmrt).

## Comfort e prestazioni degli edifici

| Indice | Formula | Fonte e note |
|---|---|---|
| Gradi giorno di riscaldamento (Eurostat) | HDD = Σ(18 − Tm) se Tm ≤ 15 °C, altrimenti 0 | [Eurostat](https://ec.europa.eu/eurostat/statistics-explained/index.php?title=Heating_and_cooling_degree_days_-_statistics). Esempio: Tm = 12 → 6; Tm = 16 → 0. |
| Gradi giorno di raffrescamento (Eurostat) | CDD = Σ(Tm − 21) se Tm ≥ 24 °C, altrimenti 0 | [Eurostat](https://ec.europa.eu/eurostat/statistics-explained/index.php?title=Heating_and_cooling_degree_days_-_statistics). Esempio: Tm = 26 → 5; Tm = 22 → 0. |
| Gradi giorno con basi libere | HDD = Σ max(Tbase − Tm, 0); CDD = Σ max(Tm − Tbase, 0) | Definizione generale, funzione `degree_days` per basi diverse (es. norme nazionali). |
| Comfort adattivo EN 16798-1 | Tcomf = 0,33 Trm + 18,8; Cat. I: +2/−3 K; Cat. II: +3/−4 K; Cat. III: +4/−5 K; Trm tra 10 e 30 °C | [Climate4Buildings](https://climate4buildings.com/guides/adaptive-thermal-comfort). Approssimazione a 7 giorni: Trm = (T−1 + 0,8 T−2 + 0,6 T−3 + 0,5 T−4 + 0,4 T−5 + 0,3 T−6 + 0,2 T−7)/3,8. |
| Comfort adattivo ASHRAE 55 | Tcomf = 0,31 Tpma + 17,8; 80 %: ±3,5 K; 90 %: ±2,5 K; 10 < Tpma < 33,5 °C | [Climate4Buildings](https://climate4buildings.com/guides/adaptive-thermal-comfort); [pythermalcomfort](https://pythermalcomfort.readthedocs.io/en/latest/documentation/models.html) |
| PMV/PPD ISO 7730 | Modello di Fanger; validità 10 < tdb < 30 °C, 10 < tr < 40 °C, 0 < vr < 1 m/s, 0,8 < met < 4, 0 < clo < 2, PMV tra −2 e +2 | [pythermalcomfort](https://pythermalcomfort.readthedocs.io/en/latest/documentation/models.html) |
| CIBSE TM52 | Criterio 1: ore con Top − Tmax ≥ 1 K ≤ 3 % delle ore occupate (1 maggio–30 settembre); criterio 2: esuberanza pesata giornaliera ≤ 6; criterio 3: Top − Tmax ≤ 4 K | [Overheating risk assessment](https://planning.hillingdon.gov.uk/OcellaWeb/viewDocument?file=dv_pl_files%5C17709_APP_2024_1092%5CTVC0024-ESS-XX-XX-RP-ME-0006_Overheating+Risk+Assessment_(P02).pdf&module=pl), [CIBSE](https://www.cibse.org/media/arngd102/04-susie-diamond-assessing-overheating-risk-in-homes.pdf). La formula Tmax = 0,33 Trm + 21,8 deriva da EN 15251 e non compariva nelle pagine lette: va verificata sulla norma. |

Un limite per gli edifici sanitari: l'approccio adattivo EN 16798-1 si applica a [edifici senza raffrescamento meccanico, con occupanti che possono aprire le finestre e adattare il vestiario](https://climate4buildings.com/guides/adaptive-thermal-comfort). Negli ospedali con impianto HVAC si usano di norma PMV/PPD o i set point di progetto, mentre i dati climatici entrano nel dimensionamento tramite gradi giorno, temperature di progetto e file climatici futuri.

### File climatici futuri (morphing)

La procedura di Belcher et al. (2005) trasforma un anno tipo orario con i cambiamenti mensili del modello. Le formule sono:

```
shift:               x  = x0 + dx_m
stretch:             x  = A_m * x0
shift + stretch:     x  = <x0>_m + dx_m + A_m * (x0 - <x0>_m)
temperatura:         A_dbt = 1 + (dTmax_m - dTmin_m) / (<dbt0,max>_m - <dbt0,min>_m)
                     dbt  = dbt0 + dTEMP_m + A_dbt * (dbt0 - <dbt0>_m)
radiazione globale:  A_gsr = 1 + dDSWF_m / <gsr0>_m ;  gsr = A_gsr * gsr0 ; diffusa con lo stesso A
umidità specifica:   A_s = 1 + SPHU_m/100 ; s = A_s * s0 ; poi Tbulbo umido da s e dbt morphed
```

Le formule sono riportate in [Belcher et al. 2005](https://weathershift.com/resources/public/Constructing%20Design%20Weather.pdf). Il metodo mantiene lo stretch per la radiazione per conservare lo zero notturno, e non cambia il numero di giorni soleggiati.

## Salute

| Indicatore | Definizione | Input | Fonte |
|---|---|---|---|
| Ondata di calore (Lancet Countdown) | Periodo di almeno 2 giorni con Tmin e Tmax sopra il 95° percentile della climatologia locale, riferimento 1986–2005 | tasmax, tasmin | [Lancet Countdown 2024](https://eprints.whiterose.ac.uk/id/eprint/240635/1/The%202024%20report%20of%20the%20Lancet%20Countdown%20on%20health%20and%20climate%20change%20facing%20record-breaking%20threats%20from%20delayed%20action.pdf) |
| Esposizione di popolazioni vulnerabili | Giorni di ondata di calore per persona, pesati su neonati (< 1 anno) e anziani (> 65 anni): persone-giorno = Σ giorni di ondata × popolazione. Il rapporto confronta con uno scenario controfattuale a incidenza costante. | Indicatore sopra + griglie demografiche (SSP) | [Lancet Countdown 2024](https://eprints.whiterose.ac.uk/id/eprint/240635/1/The%202024%20report%20of%20the%20Lancet%20Countdown%20on%20health%20and%20climate%20change%20facing%20record-breaking%20threats%20from%20delayed%20action.pdf) |
| Ore a rischio di stress da calore durante attività fisica leggera | Stima di temperatura, umidità e radiazione solare, con rischio almeno moderato | tas, hurs, rsds (orari) | [Lancet Countdown 2024](https://eprints.whiterose.ac.uk/id/eprint/240635/1/The%202024%20report%20of%20the%20Lancet%20Countdown%20on%20health%20and%20climate%20change%20facing%20record-breaking%20threats%20from%20delayed%20action.pdf) |
| Temperatura minima di mortalità (MMT) | Nell'indicatore Lancet: 84,5° percentile della temperatura media giornaliera 1986–2005. In epidemiologia: temperatura al minimo della curva esposizione-risposta, entro il 1°–99° percentile | tas | [Lancet Countdown 2024](https://eprints.whiterose.ac.uk/id/eprint/240635/1/The%202024%20report%20of%20the%20Lancet%20Countdown%20on%20health%20and%20climate%20change%20facing%20record-breaking%20threats%20from%20delayed%20action.pdf), [Gasparrini et al. 2015](https://www.sciencedirect.com/science/article/pii/S0140673614621140) |
| Mortalità attribuibile a caldo e freddo | Modello DLNM per località con spline quadratica (nodi ai percentili 10, 75, 90 della temperatura) e lag di 21 giorni; AF = (RR − 1)/RR; caldo estremo oltre il 97,5° percentile, freddo estremo sotto il 2,5° | tas + serie di mortalità + RR | [Gasparrini et al. 2015](https://www.sciencedirect.com/science/article/pii/S0140673614621140) |
| Excess Heat Factor | EHIsig = media(Ti..Ti+2) − T95; EHIaccl = media(Ti..Ti+2) − media(Ti−1..Ti−30); EHF = EHIsig · max(1, EHIaccl); T95 sul 1971–2000 | tasmax, tasmin | [Nairn e Fawcett](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC4306859/) |
| Classi EHF | Nessuna: EHF ≤ 0; bassa: 0 < EHF < EHF85; severa: EHF85 ≤ EHF < 3·EHF85; estrema: EHF ≥ 3·EHF85 | | [Nairn e Fawcett](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC4306859/) |
| Notti tropicali (TR) e giorni estivi (SU) | TR: Tmin > 20 °C; SU: Tmax > 25 °C | tasmin, tasmax | [ETCCDI](https://etccdi.pacificclimate.org/list_27_indices.shtml) |
| Perdita di sonno da temperature notturne | Funzione sonno-temperatura notturna con controllo del condizionamento dell'aria | tasmin | [Lancet Countdown 2024](https://eprints.whiterose.ac.uk/id/eprint/240635/1/The%202024%20report%20of%20the%20Lancet%20Countdown%20on%20health%20and%20climate%20change%20facing%20record-breaking%20threats%20from%20delayed%20action.pdf) |
| Capacità vettoriale (malattie trasmesse da vettori) | Formula classica VC = m a² b pⁿ / (−ln p), con a, b, p, n funzioni della temperatura | tas, pr, hurs | Formula classica (Macdonald/Garrett-Jones); le funzioni di temperatura vanno prese dalla letteratura specifica, non verificate in questa ricerca. |

Nota di progetto: le curve dose-risposta (RR in funzione della temperatura) non derivano dal clima ma da studi epidemiologici locali. Il software deve prevedere un modulo che accetti coefficienti DLNM esterni invece di inventarli.

## Estremi climatici ETCCDI

Il set di riferimento comprende [27 indici](https://etccdi.pacificclimate.org/list_27_indices.shtml), di cui `climindex.py` implementa i principali. Definizioni verificate sulla pagina ETCCDI:

| Codice | Definizione |
|---|---|
| FD | giorni con TN < 0 °C |
| SU | giorni con TX > 25 °C |
| ID | giorni con TX < 0 °C |
| TR | giorni con TN > 20 °C |
| GSL | giorni tra la prima sequenza di almeno 6 giorni con TG > 5 °C e la prima sequenza dopo il 1° luglio (1° gennaio nell'emisfero sud) con TG < 5 °C |
| TXx, TNx, TXn, TNn | massimo e minimo mensile di TX e TN |
| TN10p, TX10p, TN90p, TX90p | percentuale di giorni sotto il 10° o sopra il 90° percentile (finestra di 5 giorni, base 1961–1990, con bootstrap in-base) |
| WSDI, CSDI | durata di ondate di caldo e di freddo (almeno 6 giorni) |
| DTR | escursione termica giornaliera |
| Rx1day, Rx5day | massimo di precipitazione in 1 e 5 giorni |
| SDII, R10mm, R20mm | intensità media dei giorni umidi; giorni con pr ≥ 10 e ≥ 20 mm |
| CDD, CWD | massima sequenza di giorni secchi (< 1 mm) e umidi (≥ 1 mm) |
| R95p, R99p, PRCPTOT | precipitazione nei giorni sopra il 95° e 99° percentile dei giorni umidi; precipitazione totale dei giorni umidi |

Per CMIP6 la libreria Python [xclim](https://xclim.readthedocs.io/en/stable/indicators.html) organizza gli indicatori in reami (atmos, land, seaIce) e offre anche [moduli di bias adjustment (xclim.sdba)](https://xclim.readthedocs.io/en/v0.40.0/sdba.html); la pagina letta non elenca i singoli indicatori, quindi l'elenco va consultato nella documentazione API.

## Siccità, aridità e bilancio idrico

### Evapotraspirazione di riferimento

| Metodo | Formula | Input CMIP6 |
|---|---|---|
| Penman-Monteith FAO-56 | ET0 = [0,408 Δ (Rn − G) + γ (900/(T + 273)) u2 (es − ea)] / [Δ + γ (1 + 0,34 u2)], mm/giorno. Coltura di riferimento: altezza 0,12 m, resistenza superficiale 70 s/m, albedo 0,23. | tasmax, tasmin, rsds, sfcWind, huss o hurs, ps |
| Hargreaves-Samani | ET0 = 0,0023 Ra (Tmean + 17,8) sqrt(Tmax − Tmin), con Ra in mm/giorno equivalenti | tas, tasmax, tasmin e latitudine |

Fonti: [FAO-56](https://www.fao.org/4/x0490e/x0490e08.htm) per Penman-Monteith e [fattore EDO/GDO](https://drought.emergency.copernicus.eu/data/factsheets/factsheet_spei.pdf) per l'uso di Hargreaves-Samani. Le equazioni ausiliarie (Ra, Rn, pendenza Δ, γ) sono riportate nel codice secondo FAO-56 e il test riproduce l'esempio FAO 18 (Uccle) con ET0 ≈ 3,9 mm/giorno.

### Indici di aridità

| Indice | Formula | Fonte |
|---|---|---|
| Aridity Index UNEP | AI = P/PET su periodi di 30 anni; iperarido < 0,05; arido 0,05–0,2; semiarido 0,2–0,5; subumido secco 0,5–0,65 | [UNCCD 2024](https://www.unccd.int/sites/default/files/2024-12/aridity_report.pdf) |
| Thornthwaite, Budyko | AI_T = 100 d/n; AI_B = 100 R/(L P) | [Wikipedia, sintesi degli indici storici](https://en.wikipedia.org/wiki/Aridity_index) |
| De Martonne, Lang, Emberger, Coutagne, Gorczynski, Conrad | De Martonne = P/(T + 10); Lang = P/T; Emberger Q = 2000 P/(M² − m²) con M e m in K | [Documento 4C del PIK](https://www.pik-potsdam.de/~lasch/Dokumente/climatic_indices.docx) elenca gli indici e le classificazioni; le formule riportate sono quelle classiche della letteratura e non erano visibili in quella pagina. |
| Bilancio idrico climatico | CWB = P − PET | [PIK](https://www.pik-potsdam.de/~lasch/Dokumente/climatic_indices.docx) |
| Köppen-Geiger | Classificazione climatica | [Beck et al. 2018](https://www.nature.com/articles/sdata2018214), mappe a 1 km presenti e future |

### SPI e SPEI

L'[handbook WMO](https://library.wmo.int/viewer/55169/download?file=wmo_1173_en.pdf&type=pdf&navigator=1) raccomanda l'SPI come indice principale di siccità meteorologica. Per SPEI il [fact sheet Copernicus](https://drought.emergency.copernicus.eu/data/factsheets/factsheet_spei.pdf) descrive i passaggi:

1. D = P − PET.
2. Accumulo su k mesi (1, 3, 6, 9, 12, 24, 48).
3. Adattamento di una log-logistica a tre parametri con L-momenti sul periodo di riferimento (1991–2020 per GDO).
4. Cumulativa e inversa normale standard; classi: > 2 estremamente umido; 1,5–2 molto umido; 1–1,5 moderatamente umido; da −1 a 1 normale; da −1,5 a −1 moderatamente secco; da −2 a −1,5 molto secco; ≤ −2 estremamente secco.

L'SPI usa gli stessi passi con una distribuzione gamma sulla sola precipitazione e gestione degli zeri. In `climindex.py` sono `spi_gamma` e `spei_loglogistic`. Il periodo di calibrazione va tenuto fisso (storico) anche per le proiezioni, altrimenti il segnale di cambiamento viene normalizzato via.

## Agro-bioclima e uso del suolo

| Indice | Formula | Fonte e note |
|---|---|---|
| Growing Degree Days | GDD = Σ max(Tm − Tbase, 0); per la vite base 10 °C | [Hall e Jones](https://onlinelibrary.wiley.com/doi/full/10.1111/j.1755-0238.2010.00100.x) (periodo di calcolo: 1 ottobre–30 aprile nell'emisfero sud) |
| Indice di Huglin | HI = K Σ max([(Tm − 10) + (Tx − 10)]/2, 0), semestre aprile–settembre nell'emisfero nord; K da 1,02 a 40° a 1,06 a 50° di latitudine | [Hall e Jones](https://onlinelibrary.wiley.com/doi/full/10.1111/j.1755-0238.2010.00100.x). La formula esplicita non era visibile nella pagina; qui è quella classica. |
| BEDD | GDD biologicamente efficaci con tetto di 9 °C-giorno e correzioni per escursione termica e latitudine | [Hall e Jones](https://onlinelibrary.wiley.com/doi/full/10.1111/j.1755-0238.2010.00100.x) |
| Classi di Winkler | < 850 troppo freddo; 850–1389 I; 1389–1667 II; 1667–1944 III; 1944–2222 IV; 2222–2700 V; > 2700 troppo caldo | [Hall e Jones](https://onlinelibrary.wiley.com/doi/full/10.1111/j.1755-0238.2010.00100.x) |
| Chill portions | Modello dinamico: accumulo reversibile intermedio e porzioni di freddo irreversibili; curva a campana tra −2 e 13 °C con ottimo intorno a 6 °C | [Dynamic Model](https://www.biorxiv.org/content/10.1101/2020.08.26.268979v2.full) con temperature orarie; implementato in chillR |
| Variabili bioclimatiche | BIO1 temperatura media annua; BIO2 escursione diurna media; BIO3 isotermalità (BIO2/BIO7 ×100); BIO4 stagionalità della temperatura; BIO5 e BIO6 massima del mese più caldo e minima del più freddo; BIO7 escursione annua; BIO8–BIO11 temperatura media del trimestre più umido, secco, caldo, freddo; BIO12–BIO19 precipitazioni analoghe | [WorldClim](https://www.worldclim.org/data/bioclim.html) |
| Lunghezza stagione di crescita (GSL) | Come definito da ETCCDI | [ETCCDI](https://etccdi.pacificclimate.org/list_27_indices.shtml) |
| Fire Weather Index | Componenti FFMC, DMC, DC, ISI, BUI, FWI. Classi EFFIS: basso < 11,2; moderato 11,2–21,3; alto 21,3–38; molto alto 38–50; estremo 50–70; molto estremo > 70 | [EFFIS](https://forest-fire.emergency.copernicus.eu/about-effis/technical-background/fire-danger-forecast). Servono temperatura, umidità e vento alle 12 LST e precipitazione di 24 ore: dati orari o giornalieri con approssimazioni. |
| Erosività della pioggia | MFI = Σ pi²/P (pi mensile, P annua); fattore R di RUSLE | [Studio su MFI, R e PCI](https://mausamjournal.imd.gov.in/index.php/MAUSAM/article/download/3893/5710/28688), [valutazione dei proxy](https://www.nature.com/articles/s41598-022-15271-x) |
| RUSLE | A = R·K·LS·C·P; ritenzione del suolo SC = R·K·LS·(1 − C) | [Esempio RUSLE/InVEST](https://pmc.ncbi.nlm.nih.gov/articles/instance/6888792/bin/13280_2019_1155_MOESM1_ESM.pdf) |

### Accoppiamento clima e uso del suolo

LUH2 dà la frazione di ogni stato per cella; il software può combinarla con gli indici climatici in tre modi (raccomandazioni di progetto):

1. Esposizione: sovrapporre indice di aridità, SPEI, GDD o numero di giorni di stress alla frazione di terreno coltivato (somma di c3ann, c4ann, c3per, c4per, c3nfx) o urbano (urban), per quantificare superficie e popolazione esposte.
2. Idoneità: confrontare classi di GDD o Winkler, chill portions e giorni di gelo tardivo con il tipo di coltura per mappare idoneità future.
3. Rischio di degrado: usare MFI o R di RUSLE con la copertura vegetale futura (C) derivata da LUH2 per valutare la perdita di suolo, e combinare con il framework SDG 15.3.1, che usa [copertura del suolo, produttività e stock di carbonio](https://www.unccd.int/resources/unccd-library/good-practice-guidance-sdg-indicator-1531-proportion-land-degraded-over).

## Architettura software consigliata

```
climindex/
  io/          lettura CMIP6 (CDS API, ESGF, Earth Engine, Zarr/NetCDF con xarray), caching, calendari
  units/       conversioni e controlli di unità (K, kg m-2 s-1, W m-2) con pint o xclim.units
  derived/     psicrometria: e, RH, Td, ps, u2, Tmean, Tmrt, ET0
  bias/        QDM, ISIMIP3BASD o xclim.sdba; scelta di riferimento osservativo (es. ERA5-Land, E-OBS)
  indices/     un modulo per famiglia: comfort, buildings, health, etccdi, drought, agro, fire, land
  registry/    indices_registry.json (id, input, frequenza, formula, funzione, fonte)
  stats/       finestre trentennali, delta, ensemble (mediana, percentili, accordo di segno)
  validate/    test con valori noti e confronto con xclim, thermofeel, pythermalcomfort
```

Regole di progetto:

- Un registro dichiarativo: ogni indice ha un identificativo, gli input richiesti, la risoluzione temporale minima, le unità, il campo di validità e la fonte. Il software controlla automaticamente se i dati disponibili bastano (per esempio rifiuta UTCI su dati giornalieri senza ciclo diurno).
- Le funzioni sono pure e vettorializzate, compatibili con xarray e Dask per griglie grandi.
- Le soglie (15 e 24 °C per HDD e CDD, 25 °C per SU, 46 °C per UTCI, 95° percentile per EHF) sono parametri con valori predefiniti ma configurabili per Paese, normativa e tipo di edificio.
- Ogni risultato riporta metadati: scenario, modello, periodo di riferimento, metodo di bias adjustment, versione dell'indice.
- Test automatici contro valori noti: nel pacchetto consegnato ci sono gli esempi FAO 8 e 18 (Ra, ET0), Stull (20 °C, 50 % → 13,7 °C), Humidex (30/20 → circa 37,4), Heat Index NWS (90 °F e 70 % → circa 106 °F) e gli esempi Eurostat.

### Priorità di implementazione

1. Nucleo giornaliero: conversioni, ETCCDI, HDD/CDD, SPI/SPEI, ET0 Hargreaves, bioclim, EHF, ondate di calore, Heat Index, apparent temperature, WBGT BoM, comfort adattivo.
2. Nucleo orario: UTCI, WBGT di Liljegren, Tmrt, PMV/PPD, TM52 con simulazione edificio, morphing.
3. Moduli avanzati: DLNM con coefficienti esterni, FWI completo, RUSLE, accoppiamento con LUH2, vettori di malattia.

## Limiti e verifiche aperte

- Le formule di De Martonne, Lang, Emberger e Huglin sono quelle classiche della letteratura: le pagine consultate le elencavano senza riportare l'equazione, quindi vanno verificate sugli articoli originali prima della pubblicazione.
- Il limite superiore TM52 Tmax = 0,33 Trm + 21,8 non compariva nelle pagine lette; va verificato in EN 15251 / EN 16798-1.
- La soglia UTCI per l'estremo caldo è 46 °C secondo ECMWF; un articolo GMD del 2026 riporta 43 °C. Le classi di freddo forte (−27) ed estremo (−40) sono quelle standard e non sono state riverificate.
- Il coefficiente fp per Tmrt e le soglie delle classi di freddo UTCI provengono da forme standard di letteratura non visibili nelle pagine consultate (l'equazione di fp nella pagina ERA5-HEAT era omessa).
- Le equazioni complete del polinomio UTCI, di Liljegren e di PET non sono riportate: si raccomanda di usare thermofeel o pythermalcomfort e non di reimplementarle.
- La funzione `quantile_delta_mapping` è una versione semplificata per scopi di sviluppo e test; per l'uso scientifico confrontarla con xclim.sdba o con il codice ISIMIP3BASD.
- La discrepanza tra numero di modelli e SSP di NEX-GDDP-CMIP6 (35 modelli e 4 SSP nel data descriptor; 34 modelli e solo ssp245 e ssp585 nel catalogo Earth Engine) va chiarita sull'archivio effettivamente usato.
- Le curve dose-risposta per la salute e le funzioni di temperatura per i vettori non derivano dal clima e devono essere fornite da studi epidemiologici specifici.
