# wind_max: Velocita del vento a 10 m, massimo orario annuo

| Campo | Valore |
|---|---|
| Nome nel codice | `wind_max` |
| Categoria | annuale |
| Unita | m/s |
| Modulo e funzione | edh_climate.py, `indicators_year` |
| Variabili di ingresso | u10, v10 |

## Definizione

Massimo orario annuo dell'intensita del vento.

## Procedura di calcolo

1. wind10 orario.
2. Massimo sulle ore dell'anno.

Formula sintetica: `wind_max = max_h(wind10)`

## Ipotesi e limiti

- Valore orario medio, non raffica.
- Range di normalizzazione (8-30 m/s) ereditato da `edh_climate`, non verificato.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- (nessun riferimento esterno: definizione interna al progetto)

## Verifica scientifica

**Esito:** Verificata con controllo numerico / coerenza interna.

Medie/massimi di serie orarie; nessuna formula complessa.

## Limiti dell'approccio

- La media annua dell'umidita relativa non e pesata per temperatura e non rappresenta il disagio da caldo-umido.
- Il vento e la media oraria di cella a 10 m: non e la raffica e non rappresenta il vento al suolo in ambiente urbano.
- Cella del modello di circa 5 km (0.044 gradi), media di cella: non rappresenta il microclima del sito (edifici, alberi, superfici); la correzione di quota per coppia zona-cella (temperatura e punto di rugiada, attiva di default solo con la quota reale della cella) non corregge il microclima urbano.
- Un solo modello (IFS-NEMO, Climate DT) e un solo scenario (SSP3-7.0): la differenza futuro-storico non include l'incertezza tra modelli e scenari.
- Finestre di 20 anni: la variabilita interna del clima e solo parzialmente campionata; non e calcolata alcuna significativita statistica.
- Dati del modello non corretti per il bias con osservazioni negli indicatori (la correzione QDM e opzionale e separata, nel confronto con ERA5): i valori assoluti, e soprattutto i conteggi sopra soglia, sono sensibili al bias; le differenze futuro-storico sono piu robuste.
