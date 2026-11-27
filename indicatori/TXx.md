# TXx: Massimo annuo della temperatura massima giornaliera

| Campo | Valore |
|---|---|
| Nome nel codice | `TXx` |
| Categoria | annuale |
| Unita | degC |
| Modulo e funzione | edh_climate.py, `indicators_year` |
| Variabili di ingresso | t2m |

## Definizione

Valore piu alto, nell'anno, della temperatura massima giornaliera (ETCCDI TXx, qui su base annua).

## Procedura di calcolo

1. Tmax giornaliera = massimo delle 24 ore.
2. `TXx` = massimo annuo di Tmax.

Formula sintetica: `TXx = max_d(Tmax_d)`

## Ipotesi e limiti

- Giorno = giorno di calendario **UTC** (`resample(time='1D')` sull'indice del dataset), non il giorno locale: ipotesi non verificata sui dati.
- ETCCDI calcola TXx anche su base mensile; qui solo annuale.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- [ETCCDI, definizioni dei 27 indici](https://etccdi.pacificclimate.org/list_27_indices.shtml)
