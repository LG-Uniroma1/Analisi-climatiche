# heatwave_events: Eventi di ondata di calore

| Campo | Valore |
|---|---|
| Nome nel codice | `heatwave_events` |
| Categoria | annuale |
| Unita | eventi/anno |
| Modulo e funzione | edh_climate.py, `indicators_year`; `run_stats` |
| Variabili di ingresso | t2m |

## Definizione

Numero di sequenze di almeno 3 giorni consecutivi con Tmax > 35 degC.

## Procedura di calcolo

1. Maschera giornaliera Tmax > `heatwave_tx` (35 degC).
2. `run_stats` scorre i giorni: un evento e contato quando la sequenza raggiunge `heatwave_min_len` (3).

Formula sintetica: `eventi = #{ sequenze con lunghezza >= 3 di [Tmax_d > 35] }`

## Ipotesi e limiti

- Giorno = giorno di calendario **UTC** (`resample(time='1D')` sull'indice del dataset), non il giorno locale: ipotesi non verificata sui dati.
- Soglia fissa 35 degC, non percentile: non e la definizione WSDI/ETCCDI (basata su percentili del 90 sul clima di riferimento).
- Le sequenze che attraversano il 31 dicembre sono spezzate (calcolo anno per anno).
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- [ETCCDI, definizioni dei 27 indici](https://etccdi.pacificclimate.org/list_27_indices.shtml)
