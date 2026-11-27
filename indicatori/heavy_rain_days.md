# heavy_rain_days: Giorni con pioggia intensa (R20mm)

| Campo | Valore |
|---|---|
| Nome nel codice | `heavy_rain_days` |
| Categoria | annuale |
| Unita | giorni/anno |
| Modulo e funzione | edh_climate.py, `indicators_year` |
| Variabili di ingresso | avg_tprate |

## Definizione

Numero di giorni con precipitazione >= 20 mm.

## Procedura di calcolo

1. Precipitazione giornaliera.
2. Conteggio dei giorni con RR >= `THR['heavy_rain']` (20 mm).

Formula sintetica: `N = sum_d [RR_d >= 20]`

## Ipotesi e limiti

- `avg_tprate` e un flusso medio (kg m-2 s-1): x3600 = mm/h; precipitazione giornaliera = somma delle 24 ore (giorno UTC). Unita e convenzione temporale da verificare su Earth Data Hub.
- Corrisponde a ETCCDI R20mm.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- [ETCCDI, definizioni dei 27 indici](https://etccdi.pacificclimate.org/list_27_indices.shtml)
