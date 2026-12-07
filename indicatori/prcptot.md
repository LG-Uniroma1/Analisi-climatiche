# prcptot: Precipitazione totale annua

| Campo | Valore |
|---|---|
| Nome nel codice | `prcptot` |
| Categoria | annuale |
| Unita | mm/anno |
| Modulo e funzione | edh_climate.py, `indicators_year` |
| Variabili di ingresso | avg_tprate |

## Definizione

Somma annua della precipitazione giornaliera.

## Procedura di calcolo

1. pr_mm_h = avg_tprate x 3600.
2. Somma giornaliera.
3. Somma su tutti i giorni dell'anno.

Formula sintetica: `prcptot = sum_d RR_d`

## Ipotesi e limiti

- `avg_tprate` e un flusso medio (kg m-2 s-1): x3600 = mm/h; precipitazione giornaliera = somma delle 24 ore (giorno UTC). Unita e convenzione temporale da verificare su Earth Data Hub.
- **Differenza dall'ETCCDI:** PRCPTOT standard somma solo i giorni umidi (RR >= 1 mm); qui sono sommati tutti i giorni. La versione conforme e [`prcptot_etccdi`](prcptot_etccdi.md).
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- [ETCCDI, definizioni dei 27 indici](https://etccdi.pacificclimate.org/list_27_indices.shtml)
