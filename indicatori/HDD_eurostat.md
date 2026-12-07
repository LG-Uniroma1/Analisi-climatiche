# HDD_eurostat: Gradi-giorno di riscaldamento, definizione Eurostat

| Campo | Valore |
|---|---|
| Nome nel codice | `HDD_eurostat` |
| Categoria | annuale |
| Unita | degC giorno/anno |
| Modulo e funzione | edh_climate.py, `hdd_eurostat` (chiamata da `indicators_year`) |
| Variabili di ingresso | t2m |

## Definizione

Somma annua di (18 degC - Tm) sui soli giorni con temperatura media Tm <= 15 degC; 0 negli altri giorni (Eurostat).

## Procedura di calcolo

1. Tm giornaliera = media dei 24 valori orari del giorno UTC.
2. Per ogni giorno: 18 - Tm se Tm <= 15 degC, altrimenti 0.
3. Somma sull'anno.

Formula sintetica: `HDD_eurostat = sum_{d: Tm_d <= 15} (18 - Tm_d)`

## Ipotesi e limiti

- Costanti fisse in `edh_climate.EUROSTAT_DD` (non dipendono da `THR`).
- Salto alla soglia: un giorno a 15 degC vale 3, uno a 15,01 degC vale 0.
- Eurostat non specifica come si calcola Tm; qui e la media oraria del giorno UTC, non (Tmax+Tmin)/2.
- Diverso da `HDD` del progetto (max(0, 18 - Tm) su tutti i giorni): per costruzione `HDD_eurostat <= HDD`.
- Test con valori calcolati a mano in `test_formule_eurostat.py`; non validato su dati Earth Data Hub reali.

## Riferimenti

- [Eurostat, metadati nrg_chdd](https://ec.europa.eu/eurostat/cache/metadata/en/nrg_chdd_esms.htm)
- [Eurostat, Statistics Explained: Heating and cooling degree days](https://ec.europa.eu/eurostat/statistics-explained/index.php?title=Heating_and_cooling_degree_days_-_statistics)
