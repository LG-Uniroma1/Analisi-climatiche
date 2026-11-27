# heatwave_maxlen: Durata massima della sequenza calda

| Campo | Valore |
|---|---|
| Nome nel codice | `heatwave_maxlen` |
| Categoria | annuale |
| Unita | giorni |
| Modulo e funzione | edh_climate.py, `indicators_year`; `run_stats` |
| Variabili di ingresso | t2m |

## Definizione

Lunghezza della sequenza piu lunga di giorni consecutivi con Tmax > 35 degC, **anche se inferiore a 3 giorni**.

## Procedura di calcolo

1. Stessa maschera di `heatwave_events`.
2. Massimo corrente della lunghezza delle sequenze (nessun filtro sulla lunghezza minima).

Formula sintetica: `maxlen = max lunghezza sequenza di [Tmax_d > 35]`

## Ipotesi e limiti

- Giorno = giorno di calendario **UTC** (`resample(time='1D')` sull'indice del dataset), non il giorno locale: ipotesi non verificata sui dati.
- Puo valere 1 o 2 in un anno senza eventi: non coincide con la durata massima delle sole ondate di calore.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- (nessun riferimento esterno: definizione interna al progetto)
