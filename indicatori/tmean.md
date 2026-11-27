# tmean: Temperatura media annua

| Campo | Valore |
|---|---|
| Nome nel codice | `tmean` |
| Categoria | annuale |
| Unita | degC |
| Modulo e funzione | edh_climate.py, `indicators_year` |
| Variabili di ingresso | t2m |

## Definizione

Media sull'anno delle temperature medie giornaliere.

## Procedura di calcolo

1. T oraria = `t2m` - 273.15.
2. Media giornaliera = media delle 24 ore (giorno UTC).
3. `tmean` = media delle medie giornaliere dell'anno, per cella.

Formula sintetica: `tmean = mean_d( mean_h(T2m,c) )`

## Ipotesi e limiti

- Giorno = giorno di calendario **UTC** (`resample(time='1D')` sull'indice del dataset), non il giorno locale: ipotesi non verificata sui dati.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- [ETCCDI, definizioni dei 27 indici](https://etccdi.pacificclimate.org/list_27_indices.shtml) (famiglia degli indici di temperatura)
