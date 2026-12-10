# apparent_t: Temperatura apparente (Steadman/BoM, all'ombra)

| Campo | Valore |
|---|---|
| Nome nel codice | `apparent_t` |
| Categoria | orario derivato |
| Unita | degC |
| Modulo e funzione | edh_climate.py, `apparent_temperature` |
| Variabili di ingresso | t2m, d2m, u10, v10 |

## Definizione

Temperatura apparente con effetto di umidita e vento.

## Procedura di calcolo

1. e = RH/100 x 6.105 exp(17.27 T / (237.7 + T)).
2. AT = T + 0.33 e - 0.70 ws - 4.00.

Formula sintetica: `AT = T + 0.33 e - 0.70 ws - 4.00`

## Ipotesi e limiti

- Versione all'ombra: nessun termine di radiazione.
- Usa il vento a 10 m come variabile ws.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- (nessun riferimento esterno: definizione interna al progetto)

## Verifica scientifica

**Esito:** Verificata con controllo numerico / coerenza interna.

Formula Steadman/BoM all'ombra AT = Ta + 0.33 e - 0.70 ws - 4.00 con e in hPa da RH e T: per 30 degC, RH 50%, 2 m/s fornisce 31.6 degC. Nessuna fonte consultata in questa verifica.

## Limiti dell'approccio

- Versione senza radiazione.
- Usa il vento a 10 m: il modello originale impiega un vento riferito a un'altezza ridotta.
- Cella del modello di circa 5 km (0.044 gradi), media di cella: non rappresenta il microclima del sito (edifici, alberi, superfici); la correzione di quota per coppia zona-cella (temperatura e punto di rugiada, attiva di default solo con la quota reale della cella) non corregge il microclima urbano.
- Un solo modello (IFS-NEMO, Climate DT) e un solo scenario (SSP3-7.0): la differenza futuro-storico non include l'incertezza tra modelli e scenari.
- Finestre di 20 anni: la variabilita interna del clima e solo parzialmente campionata; non e calcolata alcuna significativita statistica.
- Dati del modello non corretti per il bias con osservazioni negli indicatori (la correzione QDM e opzionale e separata, nel confronto con ERA5): i valori assoluti, e soprattutto i conteggi sopra soglia, sono sensibili al bias; le differenze futuro-storico sono piu robuste.
