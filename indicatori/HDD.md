# HDD: Gradi-giorno di riscaldamento

| Campo | Valore |
|---|---|
| Nome nel codice | `HDD` |
| Categoria | annuale |
| Unita | degC giorno/anno |
| Modulo e funzione | edh_climate.py, `indicators_year` |
| Variabili di ingresso | t2m |

## Definizione

Somma annua dei deficit della temperatura media giornaliera rispetto a 18 degC.

## Procedura di calcolo

1. Tmedia giornaliera (giorno UTC).
2. Per ogni giorno: max(18 - Tmedia, 0).
3. Somma sull'anno.

Formula sintetica: `HDD = sum_d max(18 - Tmean_d, 0)`

## Ipotesi e limiti

- Giorno = giorno di calendario **UTC** (`resample(time='1D')` sull'indice del dataset), non il giorno locale: ipotesi non verificata sui dati.
- Base 18 degC (`THR['hdd_base']`): non e la base di nessuna norma nazionale in particolare.
- Definizione del progetto, diversa da Eurostat: la versione Eurostat e [`HDD_eurostat`](HDD_eurostat.md).
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- (nessun riferimento esterno: definizione interna al progetto)
