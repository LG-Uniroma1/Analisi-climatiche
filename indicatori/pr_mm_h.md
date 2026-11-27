# pr_mm_h: Precipitazione oraria

| Campo | Valore |
|---|---|
| Nome nel codice | `pr_mm_h` |
| Categoria | orario derivato |
| Unita | mm/h |
| Modulo e funzione | edh_climate.py, `derive` |
| Variabili di ingresso | avg_tprate |

## Definizione

Precipitazione media oraria.

## Procedura di calcolo

1. pr_mm_h = avg_tprate x 3600.

Formula sintetica: `pr = avg_tprate * 3600`

## Ipotesi e limiti

- `avg_tprate` e un flusso medio (kg m-2 s-1): x3600 = mm/h; precipitazione giornaliera = somma delle 24 ore (giorno UTC). Unita e convenzione temporale da verificare su Earth Data Hub.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- (nessun riferimento esterno: definizione interna al progetto)
