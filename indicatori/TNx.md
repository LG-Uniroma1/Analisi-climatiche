# TNx: Massimo annuo della temperatura minima giornaliera

| Campo | Valore |
|---|---|
| Nome nel codice | `TNx` |
| Categoria | annuale |
| Unita | degC |
| Modulo e funzione | edh_climate.py, `indicators_year` |
| Variabili di ingresso | t2m |

## Definizione

Valore piu alto, nell'anno, della temperatura minima giornaliera (notte piu calda).

## Procedura di calcolo

1. Tmin giornaliera = minimo delle 24 ore.
2. `TNx` = massimo annuo di Tmin.

Formula sintetica: `TNx = max_d(Tmin_d)`

## Ipotesi e limiti

- Giorno = giorno di calendario **UTC** (`resample(time='1D')` sull'indice del dataset), non il giorno locale: ipotesi non verificata sui dati.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- [ETCCDI, definizioni dei 27 indici](https://etccdi.pacificclimate.org/list_27_indices.shtml)
