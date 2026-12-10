# rx5day: Massima precipitazione su 5 giorni consecutivi

| Campo | Valore |
|---|---|
| Nome nel codice | `rx5day` |
| Categoria | annuale |
| Unita | mm |
| Modulo e funzione | edh_climate.py, `indicators_year` |
| Variabili di ingresso | avg_tprate |

## Definizione

Massimo annuo della somma mobile su 5 giorni della precipitazione giornaliera.

## Procedura di calcolo

1. Precipitazione giornaliera.
2. Somma mobile su 5 giorni (`rolling(time=5).sum()`, finestra che termina nel giorno k).
3. Massimo annuo.

Formula sintetica: `rx5day = max_k sum_{i=k-4..k} RR_i`

## Ipotesi e limiti

- `avg_tprate` e un flusso medio (kg m-2 s-1): x3600 = mm/h; precipitazione giornaliera = somma delle 24 ore (giorno UTC). Unita e convenzione temporale da verificare su Earth Data Hub.
- I primi 4 giorni dell'anno non hanno finestra completa (NaN ignorati dal massimo).
- ETCCDI Rx5day e mensile; qui annuale.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- [ETCCDI, definizioni dei 27 indici](https://etccdi.pacificclimate.org/list_27_indices.shtml)

## Verifica scientifica

**Esito:** Verificata su fonte.

Definizioni confrontate con ETCCDI: Rx5day (somma su 5 giorni che termina nel giorno k) e R20mm (RR >= 20 mm) coincidono; CDD (RR < 1 mm) coincide con `cdd_dry`. Differenze: `prcptot` somma tutti i giorni, ETCCDI PRCPTOT solo i giorni con RR >= 1 mm; Rx1day e Rx5day sono mensili in ETCCDI, qui annuali.

## Limiti dell'approccio

- La precipitazione e un flusso medio orario del modello (`avg_tprate`): unita e intervallo di media non verificati sui dati.
- La precipitazione di un modello a 5 km non risolve i temporali convettivi: le intensita estreme (Rx1day, giorni R20mm) sono tipicamente sottostimate.
- Il giorno UTC puo spezzare un evento di pioggia tra due giorni.
- Il calcolo anno per anno interrompe le sequenze asciutte al 31 dicembre.
- Cella del modello di circa 5 km (0.044 gradi), media di cella: non rappresenta il microclima del sito (edifici, alberi, superfici); la correzione di quota per coppia zona-cella (temperatura e punto di rugiada, attiva di default solo con la quota reale della cella) non corregge il microclima urbano.
- Un solo modello (IFS-NEMO, Climate DT) e un solo scenario (SSP3-7.0): la differenza futuro-storico non include l'incertezza tra modelli e scenari.
- Finestre di 20 anni: la variabilita interna del clima e solo parzialmente campionata; non e calcolata alcuna significativita statistica.
- Dati del modello non corretti per il bias con osservazioni negli indicatori (la correzione QDM e opzionale e separata, nel confronto con ERA5): i valori assoluti, e soprattutto i conteggi sopra soglia, sono sensibili al bias; le differenze futuro-storico sono piu robuste.
