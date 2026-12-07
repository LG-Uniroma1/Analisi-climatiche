# CDD_eurostat: Gradi-giorno di raffrescamento, definizione Eurostat

| Campo | Valore |
|---|---|
| Nome nel codice | `CDD_eurostat` |
| Categoria | annuale |
| Unita | degC giorno/anno |
| Modulo e funzione | edh_climate.py, `cdd_eurostat` (chiamata da `indicators_year`) |
| Variabili di ingresso | t2m |

## Definizione

Somma annua di (Tm - 21 degC) sui soli giorni con temperatura media Tm >= 24 degC; 0 negli altri giorni (Eurostat).

## Procedura di calcolo

1. Tm giornaliera = media dei 24 valori orari del giorno UTC.
2. Per ogni giorno: Tm - 21 se Tm >= 24 degC, altrimenti 0.
3. Somma sull'anno.

Formula sintetica: `CDD_eurostat = sum_{d: Tm_d >= 24} (Tm_d - 21)`

## Ipotesi e limiti

- Costanti fisse in `edh_climate.EUROSTAT_DD` (non dipendono da `THR`).
- Salto alla soglia: un giorno a 24 degC vale 3, uno a 23,99 degC vale 0.
- Eurostat non specifica come si calcola Tm; qui e la media oraria del giorno UTC, non (Tmax+Tmin)/2.
- Diverso da `CDD` del progetto (max(0, Tm - 24) su tutti i giorni): per costruzione `CDD_eurostat >= CDD`. Non confondere con `cdd_dry` (giorni secchi consecutivi ETCCDI).
- Test con valori calcolati a mano in `test_formule_eurostat.py`; non validato su dati Earth Data Hub reali.

## Riferimenti

- [Eurostat, metadati nrg_chdd](https://ec.europa.eu/eurostat/cache/metadata/en/nrg_chdd_esms.htm)
- [Eurostat, Statistics Explained: Heating and cooling degree days](https://ec.europa.eu/eurostat/statistics-explained/index.php?title=Heating_and_cooling_degree_days_-_statistics)
