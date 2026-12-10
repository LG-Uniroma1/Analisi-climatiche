# h_t2m_c_ge35: Ore con T >= 35 degC

| Campo | Valore |
|---|---|
| Nome nel codice | `h_t2m_c_ge35` |
| Categoria | annuale |
| Unita | ore/anno |
| Modulo e funzione | edh_climate.py, `indicators_year` |
| Variabili di ingresso | t2m, d2m |

## Definizione

Numero di ore dell'anno con t2m_c >= 35.

## Procedura di calcolo

1. T oraria = `t2m` - 273.15 (degC).
2. Conteggio delle ore con t2m_c >= 35 (disuguaglianza **non stretta**).
3. Soglie in `THR['hours']['t2m_c']`.

Formula sintetica: `ore = sum_h [ t2m_c >= 35 ]`

## Ipotesi e limiti

- Soglia di convenzione.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- (nessun riferimento esterno: definizione interna al progetto)

## Verifica scientifica

**Esito:** Definizione di progetto (non e un indice standard).

Conteggio delle ore con T >= soglia; procedura banale, soglie di convenzione.

## Limiti dell'approccio

- Valore orario istantaneo del modello: un'ora alla volta, senza persistenza o durata minima.
- Non include effetti di umidita, vento o radiazione.
- Cella del modello di circa 5 km (0.044 gradi), media di cella: non rappresenta il microclima del sito (edifici, alberi, superfici); la correzione di quota per coppia zona-cella (temperatura e punto di rugiada, attiva di default solo con la quota reale della cella) non corregge il microclima urbano.
- Un solo modello (IFS-NEMO, Climate DT) e un solo scenario (SSP3-7.0): la differenza futuro-storico non include l'incertezza tra modelli e scenari.
- Finestre di 20 anni: la variabilita interna del clima e solo parzialmente campionata; non e calcolata alcuna significativita statistica.
- Dati del modello non corretti per il bias con osservazioni negli indicatori (la correzione QDM e opzionale e separata, nel confronto con ERA5): i valori assoluti, e soprattutto i conteggi sopra soglia, sono sensibili al bias; le differenze futuro-storico sono piu robuste.
