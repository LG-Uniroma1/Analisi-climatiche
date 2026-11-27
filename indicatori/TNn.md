# TNn: Minimo annuo della temperatura minima giornaliera

| Campo | Valore |
|---|---|
| Nome nel codice | `TNn` |
| Categoria | annuale |
| Unita | degC |
| Modulo e funzione | edh_climate.py, `indicators_year` |
| Variabili di ingresso | t2m |

## Definizione

Valore piu basso, nell'anno, della temperatura minima giornaliera.

## Procedura di calcolo

1. Tmin giornaliera = minimo delle 24 ore.
2. `TNn` = minimo annuo di Tmin.

Formula sintetica: `TNn = min_d(Tmin_d)`

## Ipotesi e limiti

- Giorno = giorno di calendario **UTC** (`resample(time='1D')` sull'indice del dataset), non il giorno locale: ipotesi non verificata sui dati.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- [ETCCDI, definizioni dei 27 indici](https://etccdi.pacificclimate.org/list_27_indices.shtml)
