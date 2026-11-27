# rh_mean: Umidita relativa media annua

| Campo | Valore |
|---|---|
| Nome nel codice | `rh_mean` |
| Categoria | annuale |
| Unita | % |
| Modulo e funzione | edh_climate.py, `indicators_year` |
| Variabili di ingresso | t2m, d2m |

## Definizione

Media annua dei valori orari di umidita relativa.

## Procedura di calcolo

1. RH oraria da `rh_from_dewpoint` (vedi file `rh.md`).
2. Media sulle ore dell'anno.

Formula sintetica: `rh_mean = mean_h(RH)`

## Ipotesi e limiti

- Media non pesata per temperatura.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- (nessun riferimento esterno: definizione interna al progetto)
