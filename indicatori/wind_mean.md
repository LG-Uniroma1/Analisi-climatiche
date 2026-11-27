# wind_mean: Velocita del vento a 10 m, media annua

| Campo | Valore |
|---|---|
| Nome nel codice | `wind_mean` |
| Categoria | annuale |
| Unita | m/s |
| Modulo e funzione | edh_climate.py, `indicators_year` |
| Variabili di ingresso | u10, v10 |

## Definizione

Media annua dei valori orari di intensita del vento.

## Procedura di calcolo

1. wind10 = sqrt(u10^2 + v10^2).
2. Media sulle ore dell'anno.

Formula sintetica: `wind_mean = mean_h(wind10)`

## Ipotesi e limiti

- Valore medio di cella (circa 5 km): non rappresenta il vento al suolo in ambiente urbano.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- (nessun riferimento esterno: definizione interna al progetto)
