# cdd_dry: Massima sequenza di giorni asciutti (CDD ETCCDI)

| Campo | Valore |
|---|---|
| Nome nel codice | `cdd_dry` |
| Categoria | annuale |
| Unita | giorni |
| Modulo e funzione | edh_climate.py, `indicators_year`; `run_stats` |
| Variabili di ingresso | avg_tprate |

## Definizione

Massimo numero di giorni consecutivi con precipitazione < 1 mm.

## Procedura di calcolo

1. Maschera giornaliera RR < 1 mm.
2. `run_stats(..., 1)` restituisce la lunghezza massima delle sequenze.

Formula sintetica: `cdd_dry = max lunghezza sequenza di [RR_d < 1]`

## Ipotesi e limiti

- `avg_tprate` e un flusso medio (kg m-2 s-1): x3600 = mm/h; precipitazione giornaliera = somma delle 24 ore (giorno UTC). Unita e convenzione temporale da verificare su Earth Data Hub.
- Calcolo anno per anno: le sequenze non attraversano il 31 dicembre.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- [ETCCDI, definizioni dei 27 indici](https://etccdi.pacificclimate.org/list_27_indices.shtml)
