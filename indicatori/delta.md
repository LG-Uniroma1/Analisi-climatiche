# delta: Variazione futuro - storico (delta, delta_pct)

| Campo | Valore |
|---|---|
| Nome nel codice | `delta` |
| Categoria | sintesi |
| Unita | unita dell'indicatore; % |
| Modulo e funzione | edh_climate.py, `window_mean`, `summary_table` |
| Variabili di ingresso | ind_h, ind_f |

## Definizione

Differenza tra la media sulla finestra futura e quella storica di ogni indicatore.

## Procedura di calcolo

1. Media tra gli anni della finestra (storica 1995-2014, futura 2030-2049 per default).
2. Media d'area pesata cos(lat) (con maschera).
3. delta = futuro - storico; delta_pct = 100 delta / storico (NaN se storico = 0).

Formula sintetica: `delta = mean_f - mean_h`

## Ipotesi e limiti

- La variazione percentuale non e significativa per unita in degC e %: `edh_excel` la omette.
- Un solo modello e uno scenario: la variabilita interannuale (20 anni) non e una stima dell'incertezza.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- (nessun riferimento esterno: definizione interna al progetto)

## Verifica scientifica

**Esito:** Verificata con controllo numerico / coerenza interna.

Differenza futuro - storico di medie su finestre; delta_pct omessa dove l'unita non e un rapporto.

## Limiti dell'approccio

- La variazione percentuale con base prossima a zero e instabile.
- Nessuna significativita statistica (test o intervalli).
- Cella del modello di circa 5 km (0.044 gradi), media di cella: non rappresenta il microclima del sito (edifici, alberi, superfici); la correzione di quota per coppia zona-cella (temperatura e punto di rugiada, attiva di default solo con la quota reale della cella) non corregge il microclima urbano.
- Un solo modello (IFS-NEMO, Climate DT) e un solo scenario (SSP3-7.0): la differenza futuro-storico non include l'incertezza tra modelli e scenari.
- Finestre di 20 anni: la variabilita interna del clima e solo parzialmente campionata; non e calcolata alcuna significativita statistica.
- Dati del modello non corretti per il bias con osservazioni negli indicatori (la correzione QDM e opzionale e separata, nel confronto con ERA5): i valori assoluti, e soprattutto i conteggi sopra soglia, sono sensibili al bias; le differenze futuro-storico sono piu robuste.
