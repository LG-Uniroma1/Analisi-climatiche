# heatwave_days: Giorni in ondata di calore

| Campo | Valore |
|---|---|
| Nome nel codice | `heatwave_days` |
| Categoria | annuale |
| Unita | giorni/anno |
| Modulo e funzione | edh_climate.py, `indicators_year`; `run_stats` |
| Variabili di ingresso | t2m |

## Definizione

Giorni che appartengono a sequenze di almeno 3 giorni consecutivi con Tmax > 35 degC.

## Procedura di calcolo

1. Stessa maschera di `heatwave_events`.
2. Quando la sequenza raggiunge 3 giorni si aggiungono 3; ogni giorno ulteriore della stessa sequenza ne aggiunge 1.

Formula sintetica: `giorni = sum_eventi lunghezza(evento)`

## Ipotesi e limiti

- Giorno = giorno di calendario **UTC** (`resample(time='1D')` sull'indice del dataset), non il giorno locale: ipotesi non verificata sui dati.
- Stesse ipotesi di `heatwave_events`.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- (nessun riferimento esterno: definizione interna al progetto)
