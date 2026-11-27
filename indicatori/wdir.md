# wdir: Direzione di provenienza del vento

| Campo | Valore |
|---|---|
| Nome nel codice | `wdir` |
| Categoria | orario derivato |
| Unita | gradi |
| Modulo e funzione | edh_climate.py, `derive` |
| Variabili di ingresso | u10, v10 |

## Definizione

Direzione da cui soffia il vento (0 = Nord, senso orario).

## Procedura di calcolo

1. wdir = (270 - atan2(v10, u10) in gradi) mod 360.

Formula sintetica: `wdir = (270 - degrees(atan2(v, u))) mod 360`

## Ipotesi e limiti

- Mediare angoli non e corretto: le statistiche d'area devono usare i campioni (rosa dei venti), non la media.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- (nessun riferimento esterno: definizione interna al progetto)
