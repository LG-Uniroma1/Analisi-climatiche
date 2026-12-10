# very_hot_days: Giorni molto caldi

| Campo | Valore |
|---|---|
| Nome nel codice | `very_hot_days` |
| Categoria | annuale |
| Unita | giorni/anno |
| Modulo e funzione | edh_climate.py, `indicators_year` |
| Variabili di ingresso | t2m |

## Definizione

Numero di giorni dell'anno con Tmax > 35.0 degC.

## Procedura di calcolo

1. Tmax giornaliera dalle 24 ore (giorno UTC).
2. Conteggio dei giorni con Tmax > 35.0 degC (disuguaglianza **stretta**).
3. Soglia: `THR['very_hot_day']` = 35.0.

Formula sintetica: `N = sum_d [ Tmax_d > 35.0 ]`

## Ipotesi e limiti

- Giorno = giorno di calendario **UTC** (`resample(time='1D')` sull'indice del dataset), non il giorno locale: ipotesi non verificata sui dati.
- Soglia configurabile in `edh_climate.THR` (parametro `thr` di `run_pipeline`/`run_climate`).
- Soglia 35 degC non e un indice ETCCDI standard.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- [ETCCDI, definizioni dei 27 indici](https://etccdi.pacificclimate.org/list_27_indices.shtml)

## Verifica scientifica

**Esito:** Definizione di progetto (non e un indice standard).

Conteggio con soglia di convenzione (30 e 35 degC): non e un indice ETCCDI. La procedura di conteggio e la stessa degli indici ETCCDI.

## Limiti dell'approccio

- Massimi e minimi giornalieri sono ricavati da 24 valori istantanei orari: sottostimano gli estremi reali (nessuna misura sub-oraria).
- Il giorno e il giorno UTC, non quello locale: per l'Italia lo scarto e di 1-2 ore e il massimo diurno cade nello stesso giorno, ma per altre longitudini l'effetto puo essere maggiore e puo spezzare la notte tra due giorni.
- La soglia fissa non tiene conto dell'adattamento locale (percentili del clima di riferimento).
- Cella del modello di circa 5 km (0.044 gradi), media di cella: non rappresenta il microclima del sito (edifici, alberi, superfici); la correzione di quota per coppia zona-cella (temperatura e punto di rugiada, attiva di default solo con la quota reale della cella) non corregge il microclima urbano.
- Un solo modello (IFS-NEMO, Climate DT) e un solo scenario (SSP3-7.0): la differenza futuro-storico non include l'incertezza tra modelli e scenari.
- Finestre di 20 anni: la variabilita interna del clima e solo parzialmente campionata; non e calcolata alcuna significativita statistica.
- Dati del modello non corretti per il bias con osservazioni negli indicatori (la correzione QDM e opzionale e separata, nel confronto con ERA5): i valori assoluti, e soprattutto i conteggi sopra soglia, sono sensibili al bias; le differenze futuro-storico sono piu robuste.
