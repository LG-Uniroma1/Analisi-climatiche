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

## Verifica scientifica

**Esito:** Definizione di progetto (non e un indice standard).

Algoritmo di conteggio di sequenze (`run_stats`) controllato leggendo il codice: un evento e contato al raggiungimento della lunghezza minima, i giorni in evento includono i giorni successivi. La definizione (Tmax > 35 degC per almeno 3 giorni) non e quella ETCCDI WSDI (>= 6 giorni con TX sopra il 90 percentile calendariale del 1961-1990).

## Limiti dell'approccio

- Massimi e minimi giornalieri sono ricavati da 24 valori istantanei orari: sottostimano gli estremi reali (nessuna misura sub-oraria).
- Il giorno e il giorno UTC, non quello locale: per l'Italia lo scarto e di 1-2 ore e il massimo diurno cade nello stesso giorno, ma per altre longitudini l'effetto puo essere maggiore e puo spezzare la notte tra due giorni.
- Soglia assoluta: in climi diversi 35 degC ha significato diverso; non e un indicatore di impatto sulla salute.
- Il calcolo anno per anno interrompe le sequenze al 31 dicembre (effetto trascurabile per eventi estivi).
- `heatwave_maxlen` include anche sequenze piu corte di 3 giorni.
- Cella del modello di circa 5 km (0.044 gradi), media di cella: non rappresenta il microclima del sito (edifici, alberi, superfici); la correzione di quota per coppia zona-cella (temperatura e punto di rugiada, attiva di default solo con la quota reale della cella) non corregge il microclima urbano.
- Un solo modello (IFS-NEMO, Climate DT) e un solo scenario (SSP3-7.0): la differenza futuro-storico non include l'incertezza tra modelli e scenari.
- Finestre di 20 anni: la variabilita interna del clima e solo parzialmente campionata; non e calcolata alcuna significativita statistica.
- Dati del modello non corretti per il bias con osservazioni negli indicatori (la correzione QDM e opzionale e separata, nel confronto con ERA5): i valori assoluti, e soprattutto i conteggi sopra soglia, sono sensibili al bias; le differenze futuro-storico sono piu robuste.
