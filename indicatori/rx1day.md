# rx1day: Massima precipitazione giornaliera annua

| Campo | Valore |
|---|---|
| Nome nel codice | `rx1day` |
| Categoria | annuale |
| Unita | mm |
| Modulo e funzione | edh_climate.py, `indicators_year` |
| Variabili di ingresso | avg_tprate |

## Definizione

Valore massimo annuo della precipitazione giornaliera.

## Procedura di calcolo

1. Precipitazione giornaliera.
2. Massimo annuo.

Formula sintetica: `rx1day = max_d RR_d`

## Ipotesi e limiti

- `avg_tprate` e un flusso medio (kg m-2 s-1): x3600 = mm/h; precipitazione giornaliera = somma delle 24 ore (giorno UTC). Unita e convenzione temporale da verificare su Earth Data Hub.
- ETCCDI Rx1day e mensile; qui annuale.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- [ETCCDI, definizioni dei 27 indici](https://etccdi.pacificclimate.org/list_27_indices.shtml)
