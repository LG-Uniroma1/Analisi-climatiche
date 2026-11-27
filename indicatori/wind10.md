# wind10: Velocita del vento a 10 m

| Campo | Valore |
|---|---|
| Nome nel codice | `wind10` |
| Categoria | orario derivato |
| Unita | m/s |
| Modulo e funzione | edh_climate.py, `derive` |
| Variabili di ingresso | u10, v10 |

## Definizione

Modulo del vento a 10 m.

## Procedura di calcolo

1. sqrt(u10^2 + v10^2).

Formula sintetica: `wind10 = hypot(u10, v10)`

## Ipotesi e limiti

- Valore medio di cella.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- (nessun riferimento esterno: definizione interna al progetto)
