# CDD: Gradi-giorno di raffrescamento

| Campo | Valore |
|---|---|
| Nome nel codice | `CDD` |
| Categoria | annuale |
| Unita | degC giorno/anno |
| Modulo e funzione | edh_climate.py, `indicators_year` |
| Variabili di ingresso | t2m |

## Definizione

Somma annua degli eccessi della temperatura media giornaliera rispetto a 24 degC.

## Procedura di calcolo

1. Tmedia giornaliera (giorno UTC).
2. Per ogni giorno: max(Tmedia - 24, 0).
3. Somma sull'anno.

Formula sintetica: `CDD = sum_d max(Tmean_d - 24, 0)`

## Ipotesi e limiti

- Giorno = giorno di calendario **UTC** (`resample(time='1D')` sull'indice del dataset), non il giorno locale: ipotesi non verificata sui dati.
- Attenzione al nome: qui CDD = *Cooling Degree Days* (base `THR['cdd_base']` = 24 degC). Non e il CDD ETCCDI (*Consecutive Dry Days*), che in questo codice si chiama `cdd_dry`.
- Definizione del progetto, diversa da Eurostat: la versione Eurostat e [`CDD_eurostat`](CDD_eurostat.md).
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- (nessun riferimento esterno: definizione interna al progetto)
