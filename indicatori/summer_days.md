# summer_days: Giorni estivi (SU)

| Campo | Valore |
|---|---|
| Nome nel codice | `summer_days` |
| Categoria | annuale |
| Unita | giorni/anno |
| Modulo e funzione | edh_climate.py, `indicators_year` |
| Variabili di ingresso | t2m |

## Definizione

Numero di giorni dell'anno con Tmax > 25.0 degC.

## Procedura di calcolo

1. Tmax giornaliera dalle 24 ore (giorno UTC).
2. Conteggio dei giorni con Tmax > 25.0 degC (disuguaglianza **stretta**).
3. Soglia: `THR['summer_day']` = 25.0.

Formula sintetica: `N = sum_d [ Tmax_d > 25.0 ]`

## Ipotesi e limiti

- Giorno = giorno di calendario **UTC** (`resample(time='1D')` sull'indice del dataset), non il giorno locale: ipotesi non verificata sui dati.
- Soglia configurabile in `edh_climate.THR` (parametro `thr` di `run_pipeline`/`run_climate`).
- Coincide con la definizione ETCCDI SU (TX > 25 degC).
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- [ETCCDI, definizioni dei 27 indici](https://etccdi.pacificclimate.org/list_27_indices.shtml)
