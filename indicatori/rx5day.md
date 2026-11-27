# rx5day: Massima precipitazione su 5 giorni consecutivi

| Campo | Valore |
|---|---|
| Nome nel codice | `rx5day` |
| Categoria | annuale |
| Unita | mm |
| Modulo e funzione | edh_climate.py, `indicators_year` |
| Variabili di ingresso | avg_tprate |

## Definizione

Massimo annuo della somma mobile su 5 giorni della precipitazione giornaliera.

## Procedura di calcolo

1. Precipitazione giornaliera.
2. Somma mobile su 5 giorni (`rolling(time=5).sum()`, finestra che termina nel giorno k).
3. Massimo annuo.

Formula sintetica: `rx5day = max_k sum_{i=k-4..k} RR_i`

## Ipotesi e limiti

- `avg_tprate` e un flusso medio (kg m-2 s-1): x3600 = mm/h; precipitazione giornaliera = somma delle 24 ore (giorno UTC). Unita e convenzione temporale da verificare su Earth Data Hub.
- I primi 4 giorni dell'anno non hanno finestra completa (NaN ignorati dal massimo).
- ETCCDI Rx5day e mensile; qui annuale.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- [ETCCDI, definizioni dei 27 indici](https://etccdi.pacificclimate.org/list_27_indices.shtml)
