# Indice degli indicatori e delle procedure

Un file per ogni indicatore o variabile calcolata dalla pipeline, con definizione, procedura, formula, ipotesi e riferimenti. Aggiornato il 28/11/2026 sul codice del branch `main` (commit `f10cbf0`).

Nessun indicatore e stato validato su dati Earth Data Hub reali.

## Annuale (35)

| Nome | Descrizione | Unita |
|---|---|---|
| [`tmean`](tmean.md) | Temperatura media annua | degC |
| [`TXx`](TXx.md) | Massimo annuo della temperatura massima giornaliera | degC |
| [`TNx`](TNx.md) | Massimo annuo della temperatura minima giornaliera | degC |
| [`TNn`](TNn.md) | Minimo annuo della temperatura minima giornaliera | degC |
| [`summer_days`](summer_days.md) | Giorni estivi (SU) | giorni/anno |
| [`hot_days`](hot_days.md) | Giorni caldi | giorni/anno |
| [`very_hot_days`](very_hot_days.md) | Giorni molto caldi | giorni/anno |
| [`tropical_nights`](tropical_nights.md) | Notti tropicali (TR) | giorni/anno |
| [`frost_days`](frost_days.md) | Giorni di gelo (FD) | giorni/anno |
| [`HDD`](HDD.md) | Gradi-giorno di riscaldamento | degC giorno/anno |
| [`CDD`](CDD.md) | Gradi-giorno di raffrescamento | degC giorno/anno |
| [`HDD_eurostat`](HDD_eurostat.md) | Gradi-giorno di riscaldamento, definizione Eurostat | degC giorno/anno |
| [`CDD_eurostat`](CDD_eurostat.md) | Gradi-giorno di raffrescamento, definizione Eurostat | degC giorno/anno |
| [`heatwave_events`](heatwave_events.md) | Eventi di ondata di calore | eventi/anno |
| [`heatwave_days`](heatwave_days.md) | Giorni in ondata di calore | giorni/anno |
| [`heatwave_maxlen`](heatwave_maxlen.md) | Durata massima della sequenza calda | giorni |
| [`rh_mean`](rh_mean.md) | Umidita relativa media annua | % |
| [`wind_mean`](wind_mean.md) | Velocita del vento a 10 m, media annua | m/s |
| [`wind_max`](wind_max.md) | Velocita del vento a 10 m, massimo orario annuo | m/s |
| [`prcptot`](prcptot.md) | Precipitazione totale annua | mm/anno |
| [`prcptot_etccdi`](prcptot_etccdi.md) | Precipitazione annua nei giorni piovosi (ETCCDI PRCPTOT) | mm/anno |
| [`rx1day`](rx1day.md) | Massima precipitazione giornaliera annua | mm |
| [`rx5day`](rx5day.md) | Massima precipitazione su 5 giorni consecutivi | mm |
| [`wet_days`](wet_days.md) | Giorni umidi | giorni/anno |
| [`heavy_rain_days`](heavy_rain_days.md) | Giorni con pioggia intensa (R20mm) | giorni/anno |
| [`cdd_dry`](cdd_dry.md) | Massima sequenza di giorni asciutti (CDD ETCCDI) | giorni |
| [`h_t2m_c_ge30`](h_t2m_c_ge30.md) | Ore con T >= 30 degC | ore/anno |
| [`h_t2m_c_ge35`](h_t2m_c_ge35.md) | Ore con T >= 35 degC | ore/anno |
| [`h_heat_index_ge32`](h_heat_index_ge32.md) | Ore con Heat Index >= 32 degC | ore/anno |
| [`h_heat_index_ge39`](h_heat_index_ge39.md) | Ore con Heat Index >= 39 degC | ore/anno |
| [`h_wbgt_shade_ge28`](h_wbgt_shade_ge28.md) | Ore con WBGT all'ombra >= 28 degC | ore/anno |
| [`h_wbgt_shade_ge31`](h_wbgt_shade_ge31.md) | Ore con WBGT all'ombra >= 31 degC | ore/anno |
| [`heat_index_max`](heat_index_max.md) | Massimo orario annuo dell'Heat Index | degC |
| [`wbgt_shade_max`](wbgt_shade_max.md) | Massimo orario annuo del WBGT all'ombra | degC |
| [`h_utci_shade_ge32`](h_utci_shade_ge32.md) | Ore con UTCI all'ombra (Tmr = T) >= 32 degC | ore/anno |
| [`h_utci_shade_ge38`](h_utci_shade_ge38.md) | Ore con UTCI all'ombra (Tmr = T) >= 38 degC | ore/anno |
| [`h_utci_shade_ge46`](h_utci_shade_ge46.md) | Ore con UTCI all'ombra (Tmr = T) >= 46 degC | ore/anno |
| [`utci_h_classi`](utci_h_classi.md) | Ore per classe di stress termico UTCI (utci_h_<classe>) | ore/anno |

## Annuale (con il sole) (12)

| Nome | Descrizione | Unita |
|---|---|---|
| [`h_utci_sun_ge32`](h_utci_sun_ge32.md) | Ore con UTCI al sole >= 32 degC | ore/anno |
| [`h_utci_sun_ge38`](h_utci_sun_ge38.md) | Ore con UTCI al sole >= 38 degC | ore/anno |
| [`h_utci_shade_tmr_ge32`](h_utci_shade_tmr_ge32.md) | Ore con UTCI all'ombra (Tmr da radiazione) >= 32 degC | ore/anno |
| [`h_utci_shade_tmr_ge38`](h_utci_shade_tmr_ge38.md) | Ore con UTCI all'ombra (Tmr da radiazione) >= 38 degC | ore/anno |
| [`h_wbgt_sun_ge28`](h_wbgt_sun_ge28.md) | Ore con WBGT al sole >= 28 degC | ore/anno |
| [`h_wbgt_sun_ge31`](h_wbgt_sun_ge31.md) | Ore con WBGT al sole >= 31 degC | ore/anno |
| [`h_tmr_sun_ge60`](h_tmr_sun_ge60.md) | Ore con Tmr al sole >= 60 degC | ore/anno |
| [`h_tmr_sun_ge70`](h_tmr_sun_ge70.md) | Ore con Tmr al sole >= 70 degC | ore/anno |
| [`utci_sun_max`](utci_sun_max.md) | Massimo orario annuo: UTCI al sole | degC |
| [`utci_shade_tmr_max`](utci_shade_tmr_max.md) | Massimo orario annuo: UTCI all'ombra (Tmr da radiazione) | degC |
| [`wbgt_sun_max`](wbgt_sun_max.md) | Massimo orario annuo: WBGT al sole | degC |
| [`tmr_sun_max`](tmr_sun_max.md) | Massimo orario annuo: Tmr al sole | degC |

## Chiave di rischio (derivata) (4)

| Nome | Descrizione | Unita |
|---|---|---|
| [`h_utci_ge32`](h_utci_ge32.md) | Ore con UTCI >= 32 degC (miscela sole/ombra) | ore/anno |
| [`h_utci_ge38`](h_utci_ge38.md) | Ore con UTCI >= 38 degC (miscela sole/ombra) | ore/anno |
| [`h_wbgt_ge28`](h_wbgt_ge28.md) | Ore con WBGT >= 28 degC (miscela sole/ombra) | ore/anno |
| [`h_wbgt_ge31`](h_wbgt_ge31.md) | Ore con WBGT >= 31 degC (miscela sole/ombra) | ore/anno |

## Orario derivato (10)

| Nome | Descrizione | Unita |
|---|---|---|
| [`rh`](rh.md) | Umidita relativa | % |
| [`wind10`](wind10.md) | Velocita del vento a 10 m | m/s |
| [`wdir`](wdir.md) | Direzione di provenienza del vento | gradi |
| [`pr_mm_h`](pr_mm_h.md) | Precipitazione oraria | mm/h |
| [`heat_index`](heat_index.md) | Heat Index (NWS) | degC |
| [`humidex`](humidex.md) | Humidex | degC |
| [`twb`](twb.md) | Temperatura di bulbo umido (Stull) | degC |
| [`apparent_t`](apparent_t.md) | Temperatura apparente (Steadman/BoM, all'ombra) | degC |
| [`wbgt_shade`](wbgt_shade.md) | WBGT all'ombra (approssimato) | degC |
| [`utci`](utci.md) | UTCI all'ombra (Tmr = T) | degC |

## Orario derivato (con il sole) (7)

| Nome | Descrizione | Unita |
|---|---|---|
| [`tmr_sun`](tmr_sun.md) | Temperatura media radiante al sole | degC |
| [`tmr_shade`](tmr_shade.md) | Temperatura media radiante all'ombra | degC |
| [`wbgt_sun`](wbgt_sun.md) | WBGT al sole (approssimato) | degC |
| [`utci_sun`](utci_sun.md) | UTCI al sole (Tmr da radiazione) | degC |
| [`utci_shade_tmr`](utci_shade_tmr.md) | UTCI all'ombra con Tmr da radiazione | degC |
| [`campi_radiativi`](campi_radiativi.md) | Campi radiativi (ghi, refl, ld, lu, toa, dirh, skt_c, tcc) | W m-2 (skt_c in degC, tcc adimensionale) |
| [`geometria_solare`](geometria_solare.md) | Geometria solare e separazione diretta/diffusa (cosz, elev, kt, dirh, dif, bni) | adimensionale / gradi / W m-2 |

## Rischio (7)

| Nome | Descrizione | Unita |
|---|---|---|
| [`H_pericolo`](H_pericolo.md) | Pericolo H (storico e futuro) | adimensionale 0-1 |
| [`E_esposizione`](E_esposizione.md) | Esposizione E | adimensionale 0-1 |
| [`V_vulnerabilita`](V_vulnerabilita.md) | Vulnerabilita V | adimensionale 0-1 |
| [`R_rischio`](R_rischio.md) | Rischio R (storico e futuro) e classe | adimensionale 0-1; classe qualitativa |
| [`dR`](dR.md) | Variazione del rischio dR | adimensionale |
| [`sensibilita_rischio`](sensibilita_rischio.md) | Sensibilita Monte Carlo del rischio (R_media, R_p5, R_p95, rank_mediano) | adimensionale |
| [`ombra_frac`](ombra_frac.md) | Quota di ombra per zona | frazione 0-1 |

## Sintesi (2)

| Nome | Descrizione | Unita |
|---|---|---|
| [`delta`](delta.md) | Variazione futuro - storico (delta, delta_pct) | unita dell'indicatore; % |
| [`statistiche_cella`](statistiche_cella.md) | Statistiche per cella (minimo, massimo, mediana, media) | unita dell'indicatore |

## Indici giornalieri aggiuntivi (opzionali, `edh_indici_nuovi.py`)

Non fanno parte del conteggio sopra e non entrano nel rischio. Scheda unica con formule, unita, periodo di riferimento e limiti: [`indici_nuovi`](indici_nuovi.md) (ID, GSL, TXn, TX10p, TN10p, TX90p, TN90p, WSDI, CSDI, DTR, R10mm, SDII, CWD, R95pTOT, R99pTOT, EHF, ondata Lancet, ET0 di Hargreaves-Samani, aridita, GDD/Winkler, Huglin). Provati solo con dati sintetici.
