# wbgt_shade: WBGT all'ombra (approssimato)

| Campo | Valore |
|---|---|
| Nome nel codice | `wbgt_shade` |
| Categoria | orario derivato |
| Unita | degC |
| Modulo e funzione | edh_climate.py, `wbgt_shade` |
| Variabili di ingresso | t2m, d2m |

## Definizione

WBGT per condizioni di ombra o interno.

## Procedura di calcolo

1. Twb da Stull (`twb.md`).
2. WBGT = 0.7 Twb + 0.3 T (Tg approssimata con T).

Formula sintetica: `WBGT = 0.7 Twb + 0.3 T`

## Ipotesi e limiti

- Tg = T: nessuna radiazione.
- Twb psicrometrico al posto del bulbo umido naturale: approssimazione.
- Non e una misura conforme a ISO 7243.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- [Stull 2011, J. Appl. Meteor. Climatol. 50, 2267-2269](https://journals.ametsoc.org/view/journals/apme/50/11/jamc-d-11-0143.1.xml)

## Verifica scientifica

**Esito:** Non verificabile qui (norma o fonte non consultata).

WBGT interno/all'ombra = 0.7 Tnwb + 0.3 Tg: nel codice Tnwb e sostituito dal bulbo umido psicrometrico di Stull e Tg da T. La norma ISO 7243 non e stata consultata.

## Limiti dell'approccio

- Approssimazione senza radiazione e con Tnwb ~ Tw psicrometrico: non e una misura WBGT conforme a ISO 7243.
- Le soglie 28 e 31 degC sono di convenzione del progetto: non verificate rispetto ai limiti di esposizione lavorativa.
- Cella del modello di circa 5 km (0.044 gradi), media di cella: non rappresenta il microclima del sito (edifici, alberi, superfici); la correzione di quota per coppia zona-cella (temperatura e punto di rugiada, attiva di default solo con la quota reale della cella) non corregge il microclima urbano.
- Un solo modello (IFS-NEMO, Climate DT) e un solo scenario (SSP3-7.0): la differenza futuro-storico non include l'incertezza tra modelli e scenari.
- Finestre di 20 anni: la variabilita interna del clima e solo parzialmente campionata; non e calcolata alcuna significativita statistica.
- Dati del modello non corretti per il bias con osservazioni negli indicatori (la correzione QDM e opzionale e separata, nel confronto con ERA5): i valori assoluti, e soprattutto i conteggi sopra soglia, sono sensibili al bias; le differenze futuro-storico sono piu robuste.
