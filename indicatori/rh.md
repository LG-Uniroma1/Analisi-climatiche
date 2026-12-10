# rh: Umidita relativa

| Campo | Valore |
|---|---|
| Nome nel codice | `rh` |
| Categoria | orario derivato |
| Unita | % |
| Modulo e funzione | edh_climate.py, `rh_from_dewpoint` |
| Variabili di ingresso | t2m, d2m |

## Definizione

Umidita relativa da temperatura e punto di rugiada a 2 m.

## Procedura di calcolo

1. T = t2m - 273.15; Td = d2m - 273.15, limitata a Td <= T.
2. es(x) = 6.112 exp(17.62 x / (243.12 + x)).
3. RH = 100 es(Td) / es(T), limitata a [0, 100].

Formula sintetica: `RH = 100 * es(Td) / es(T)`

## Ipotesi e limiti

- Formula di Magnus con coefficienti 17.62 / 243.12.
- Pressione non usata.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- (nessun riferimento esterno: definizione interna al progetto)

## Verifica scientifica

**Esito:** Verificata con controllo numerico / coerenza interna.

Formule standard controllate sul codice: Magnus 17.62/243.12 (RH); vettore del vento; direzione meteorologica (270 - atan2(v, u)); conversione kg m-2 s-1 -> mm/h.

## Limiti dell'approccio

- Magnus sull'acqua anche sotto 0 degC.
- Le statistiche d'area della direzione vanno fatte sui campioni, non sulla media degli angoli.
- Unita e convenzione dei flussi di precipitazione non verificate sui dati.
- Cella del modello di circa 5 km (0.044 gradi), media di cella: non rappresenta il microclima del sito (edifici, alberi, superfici); la correzione di quota per coppia zona-cella (temperatura e punto di rugiada, attiva di default solo con la quota reale della cella) non corregge il microclima urbano.
- Un solo modello (IFS-NEMO, Climate DT) e un solo scenario (SSP3-7.0): la differenza futuro-storico non include l'incertezza tra modelli e scenari.
- Finestre di 20 anni: la variabilita interna del clima e solo parzialmente campionata; non e calcolata alcuna significativita statistica.
- Dati del modello non corretti per il bias con osservazioni negli indicatori (la correzione QDM e opzionale e separata, nel confronto con ERA5): i valori assoluti, e soprattutto i conteggi sopra soglia, sono sensibili al bias; le differenze futuro-storico sono piu robuste.
