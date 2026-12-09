# Nuovi indici giornalieri (`edh_indici_nuovi.py`, Fase C)

Indici opzionali, calcolati da serie GIORNALIERE xarray (non da `indicators_year`, che lavora un anno alla volta): servono serie multi-anno e un periodo di riferimento. Non cambiano gli indicatori esistenti ne i pesi del rischio. Nel notebook la sezione 6c e disattivata di default (`RUN_INDICI_NUOVI = False`).

| Nome nel codice | Descrizione | Unita | Usa il periodo di riferimento |
|---|---|---|---|
| `ID` | Giorni di ghiaccio (Tmax < 0 °C) | giorni/anno | no |
| `GSL` | Lunghezza della stagione di crescita (ETCCDI, Tmedia > 5 °C) | giorni/anno | no |
| `TXn` | Temperatura massima più bassa (minimo annuo di Tmax) | degC | no |
| `TX10p` | Giorni freddi (% giorni con Tmax sotto il 10° percentile di calendario) | % | si |
| `TN10p` | Notti fredde (% giorni con Tmin sotto il 10° percentile di calendario) | % | si |
| `TX90p` | Giorni caldi (% giorni con Tmax sopra il 90° percentile di calendario) | % | si |
| `TN90p` | Notti calde (% giorni con Tmin sopra il 90° percentile di calendario) | % | si |
| `WSDI` | Durata dei periodi caldi (giorni in sequenze di almeno 6 con Tmax sopra il 90° percentile) | giorni/anno | si |
| `CSDI` | Durata dei periodi freddi (giorni in sequenze di almeno 6 con Tmin sotto il 10° percentile) | giorni/anno | si |
| `DTR` | Escursione termica giornaliera media (Tmax − Tmin) | degC | no |
| `R10mm` | Giorni con precipitazione di almeno 10 mm | giorni/anno | no |
| `SDII` | Intensità media della precipitazione nei giorni piovosi (SDII) | mm/giorno | no |
| `CWD` | Periodo piovoso massimo (giorni consecutivi con almeno 1 mm) | giorni/anno | no |
| `R95pTOT` | Precipitazione nei giorni molto piovosi (sopra il 95° percentile dei giorni piovosi) | mm | si |
| `R99pTOT` | Precipitazione nei giorni estremamente piovosi (sopra il 99° percentile dei giorni piovosi) | mm | si |
| `EHF_max` | Indice di ondata di calore EHF: valore massimo annuo | degC2 | si |
| `EHF_giorni` | Giorni in ondata di calore secondo l'EHF (EHF > 0) | giorni/anno | si |
| `EHF_severi` | Periodi di 3 giorni con ondata di calore severa (EHF ≥ EHF85) | giorni/anno | si |
| `EHF_estremi` | Periodi di 3 giorni con ondata di calore estrema (EHF ≥ 3 × EHF85) | giorni/anno | si |
| `lancet_giorni` | Giorni di ondata di calore (definizione Lancet Countdown: Tmin e Tmax sopra il 95° percentile) | giorni/anno | si |
| `lancet_eventi` | Ondate di calore (definizione Lancet Countdown): numero di eventi | eventi/anno | si |
| `et0_hargreaves` | Evapotraspirazione di riferimento annua (Hargreaves-Samani) | mm | no |
| `aridity_index` | Indice di aridità annuale (precipitazione / evapotraspirazione potenziale) | adimensionale | no |
| `cwb` | Bilancio idrico climatico annuo (precipitazione − evapotraspirazione potenziale) | mm | no |
| `GDD_winkler` | Gradi-giorno di crescita Winkler (base 10 °C, aprile-ottobre) | degC giorno | no |
| `winkler_class` | Regione Winkler (1 = I, molto fresca; 5 = V, molto calda) | adimensionale | no |
| `huglin` | Indice eliotermico di Huglin (aprile-settembre) | degC giorno | no |

## Formule

- Percentili di calendario (TX10p, TN10p, TX90p, TN90p, WSDI, CSDI): soglia per ciascuno dei 366 giorni di calendario = quantile di tipo 8 (`numpy method="median_unbiased"`, come `climdex.quantile`) dei valori nella finestra centrata di 5 giorni su tutti gli anni di `base`. TX90p = `100 * n(Tmax > P90) / n giorni validi`; WSDI = giorni in sequenze di almeno 6 giorni con Tmax > P90; CSDI analogo con Tmin < P10.
- GSL (emisfero Nord): giorni tra l'inizio del primo periodo di almeno 6 giorni con Tmedia > 5 degC prima del 1 luglio e il giorno prima del primo periodo di almeno 6 giorni con Tmedia < 5 degC dal 1 luglio; senza inizio 0, senza fine fino al 31 dicembre.
- DTR = media annua di (Tmax - Tmin); SDII = somma RR dei giorni con RR >= 1 mm / numero di quei giorni; R10mm = giorni con RR >= 10 mm; CWD = massimo di giorni consecutivi con RR >= 1 mm; R95pTOT = somma di RR > P95 dei giorni umidi della base.
- EHF: `EHI_sig = media(T_i, T_i+1, T_i+2) - T95`; `EHI_accl = media(T_i, T_i+1, T_i+2) - media(T_i-30 ... T_i-1)`; `EHF = EHI_sig * max(1, EHI_accl)` (degC al quadrato). T95 = 95 percentile della temperatura media giornaliera sulla base; EHF_giorni = giorni coperti da un periodo di 3 giorni con EHF > 0; severo se EHF >= EHF85 (85 percentile degli EHF positivi della base), estremo se >= 3 x EHF85.
- Lancet Countdown: giorni in sequenze di almeno `min_giorni` giorni con Tmin e Tmax entrambe sopra il 95 percentile della base.
- Hargreaves-Samani: `ET0 = 0.0023 * Ra * (Tmedia + 17.8) * (Tmax - Tmin)^0.5`, Ra in mm/giorno (`0.408 * Ra[MJ m-2 giorno-1]`, FAO-56 eq. 21-25). Aridita `AI = P / PET`; classi UNEP: iperarido < 0.05, arido < 0.20, semiarido < 0.50, subumido secco < 0.65, umido >= 0.65. CWB = P - PET.
- GDD/Winkler: somma di max(Tmedia - 10, 0) da aprile a ottobre con Tmedia = (Tmax + Tmin)/2; regioni I-V con limiti 2500/3000/3500/4000 gradi-giorno F convertiti in degC giorno (1389, 1667, 1944, 2222).
- Huglin: `k * somma_apr-set max([(Tmedia - 10) + (Tmax - 10)]/2, 0)`, k = 1.0 fino a 40 gradi, 1.02 (42), 1.03 (44), 1.04 (46), 1.05 (48), 1.06 (50), NaN oltre 50.

## Ipotesi, limiti e scelte non provate

- Periodo di base dei percentili dinamico, sempre dichiarato (attributi `periodo_base`, `periodo_base_anni`, `periodo_base_origine`, `periodo_base_avviso`; nel notebook anche `indici_nuovi_periodo_base.json`). Regola automatica (scelta di progetto, non di ETCCDI): fine = ultimo anno dello storico, inizio = fine - 29 ma non prima del primo anno; cioe gli ultimi 30 anni se lo storico e piu lungo, altrimenti l'intero storico. Con meno di 30 anni (soglia raccomandata dal WMO) si emette un UserWarning e l'avviso e scritto negli attributi. Override manuale con `INDICI_BASE_INIZIO` / `INDICI_BASE_FINE` (vuoto = automatico; un solo estremo e completato con la regola); il periodo deve stare dentro lo storico. ETCCDI usa 1961-1990 e Lancet 1986-2005: i dati EDH partono dal 1990, quindi i risultati non sono confrontabili con quelli su altre basi. Il periodo 1995-2014 non e piu il predefinito (la costante `BASE_PROGETTO` e stata rimossa il 09/12/2026, vedi `docs/PULIZIA_REPOSITORY.md`).
- Il bootstrap di Zhang et al. 2005 per gli anni interni alla base non e implementato: gli anni della base hanno una frequenza leggermente distorta; il futuro non e toccato.
- Indici mensili ETCCDI calcolati solo annuali; sequenze tagliate ai confini d'anno.
- EHF: la temperatura media giornaliera (DMT) e un parametro (`max_poi_min` = (Tmax del giorno + Tmin del giorno dopo)/2, `stesso_giorno`, `oraria`); i risultati cambiano. Il tipo di quantile per T95 non e specificato dalla fonte.
- Lancet: la durata minima e 2 giorni (rapporti 2022-2025, catalogo) oppure 3 giorni (rapporto 2026): parametro esplicito, predefinito 2. Il percentile e calcolato su tutti i giorni della base (o di calendario con `per_giorno_cal=True`): la fonte dice solo "percentile locale".
- Aridita annuale = P/PET dello stesso anno; la classificazione UNEP e definita su medie di 30 anni.
- Solo emisfero Nord per GSL, Huglin e Winkler. Non implementati: SPI/SPEI, bioclim, FWI, De Martonne/Lang/Emberger, bootstrap.
- Test con valori calcolati a mano in `test_indici_nuovi.py` (dati sintetici); non provato su dati EDH reali ne in Colab.

## Nel report Word

`edh_report_layout.build_report(out, path, indici_nuovi=<dizionario di indici_nuovi_da_clim | "auto">, indici_nuovi_kw=...)` aggiunge la sezione «Indici climatici aggiuntivi» (modulo `edh_report_indici_nuovi.py`): periodo di base e durata Lancet dichiarati, sintesi, schede per famiglia con serie, tabella tra anni, mappa futuro - storico per cella e statistiche tra celle, formule e riferimenti in appendice. Senza il parametro il report non cambia; `out["climate"]` non e modificato. Statistiche tra celle sulla media di finestra, pesate con cos(lat) (mediana e quartili pesati): conteggi, durate, estremi e grandezze continue = min, mediana, media, max; percentuali e quantita su percentile = quartili, mediana, media (niente min e max); classi Winkler e UNEP = classe della media e frequenza tra celle. Tabella completa e scelte in `docs/PIANO_MAPPE_E_INDICI.md`. Nel notebook: `INDICI_NEL_REPORT` e CSV `indici_nuovi_statistiche_spaziali.csv` e `indici_nuovi_classi.csv`.

## Riferimenti

- [ETCCDI, 27 indici](https://etccdi.pacificclimate.org/list_27_indices.shtml) e [climdex.pcic](https://rdrr.io/cran/climdex.pcic/src/R/climdex.r)
- [Nairn e Fawcett 2015, EHF](https://pmc.ncbi.nlm.nih.gov/articles/PMC4306859/)
- [Lancet Countdown 2025, indicatore 1.1.1](https://lancetcountdown.org/wp-content/uploads/2025/10/Indicator-1.1.1_Vulnerable_Data-Download_2025-Lancet-Countdown-Report-1.xlsx) e [Lancet Countdown 2026](https://data.lancetcountdown.org/data-explorer/1.1.1-heatwave-exposure)
- [FAO-56, capitolo 3](https://www.fao.org/4/x0490e/x0490e07.htm)
- [UNCCD, aridity report 2024](https://www.unccd.int/sites/default/files/2024-12/aridity_report.pdf)
- [OIV-VITI 423-2012, Huglin](https://www.oiv.int/public/medias/400/viti-2012-1-en.pdf) e [xclim, indici agro](https://xclim.readthedocs.io/en/stable/apidoc/xclim.indicators.atmos.html)
- [Winkler, regioni in gradi-giorno (NMSU)](https://pubs.nmsu.edu/_h/H338/)
