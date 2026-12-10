# twb: Temperatura di bulbo umido (Stull)

| Campo | Valore |
|---|---|
| Nome nel codice | `twb` |
| Categoria | orario derivato |
| Unita | degC |
| Modulo e funzione | edh_climate.py, `wet_bulb_stull` |
| Variabili di ingresso | t2m, d2m |

## Definizione

Bulbo umido da T e RH alla pressione standard al livello del mare.

## Procedura di calcolo

1. RH limitata a [5, 99] %.
2. Formula empirica di Stull con arcotangenti.

Formula sintetica: `Tw = T atan(0.151977 sqrt(RH + 8.313659)) + atan(T + RH) - atan(RH - 1.676331) + 0.00391838 RH^1.5 atan(0.023101 RH) - 4.686035`

## Ipotesi e limiti

- Valida circa per RH 5-99% e T -20..50 degC a 1013.25 hPa: la quota non e considerata.
- E un bulbo umido psicrometrico, non il bulbo umido naturale del WBGT.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- [Stull 2011, J. Appl. Meteor. Climatol. 50, 2267-2269](https://journals.ametsoc.org/view/journals/apme/50/11/jamc-d-11-0143.1.xml)

## Verifica scientifica

**Esito:** Verificata con controllo numerico / coerenza interna.

Formula di Stull (2011) ricalcolata: T = 20 degC, RH = 50% fornisce 13.70 degC, in accordo con l'esempio dell'articolo che ricordo (13.7 degC, non riletto). Il campo di validita dichiarato (RH 5-99%, T -20..50 degC) e imposto in parte nel codice (RH limitata a 5-99%).

## Limiti dell'approccio

- Valida alla pressione standard a livello del mare: la quota non e considerata.
- Errori maggiori con RH molto bassa e T alta (limite dichiarato da Stull).
- E un bulbo umido psicrometrico, non il bulbo umido naturale usato dal WBGT.
- Cella del modello di circa 5 km (0.044 gradi), media di cella: non rappresenta il microclima del sito (edifici, alberi, superfici); la correzione di quota per coppia zona-cella (temperatura e punto di rugiada, attiva di default solo con la quota reale della cella) non corregge il microclima urbano.
- Un solo modello (IFS-NEMO, Climate DT) e un solo scenario (SSP3-7.0): la differenza futuro-storico non include l'incertezza tra modelli e scenari.
- Finestre di 20 anni: la variabilita interna del clima e solo parzialmente campionata; non e calcolata alcuna significativita statistica.
- Dati del modello non corretti per il bias con osservazioni negli indicatori (la correzione QDM e opzionale e separata, nel confronto con ERA5): i valori assoluti, e soprattutto i conteggi sopra soglia, sono sensibili al bias; le differenze futuro-storico sono piu robuste.
