# ombra_frac: Quota di ombra per zona

| Campo | Valore |
|---|---|
| Nome nel codice | `ombra_frac` |
| Categoria | rischio |
| Unita | frazione 0-1 |
| Modulo e funzione | edh_risk_sun.py, `_shade_fraction` |
| Variabili di ingresso | ombra_pct |

## Definizione

Frazione di ombra usata per la miscela sole/ombra.

## Procedura di calcolo

1. ombra_pct / 100, da colonna delle zone, valore predefinito `shade_default` o `shade_override`.
2. Errore se fuori da [0, 1] o con valori mancanti.

Formula sintetica: `s = ombra_pct / 100`

## Ipotesi e limiti

- Se la colonna manca: tutte le zone con `shade_default` (0 = sole pieno), con avviso.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- (nessun riferimento esterno: definizione interna al progetto)

## Verifica scientifica

**Esito:** Definizione di progetto (non e un indice standard).

Struttura H x E x V coerente con il quadro concettuale del rischio come interazione di pericolo, esposizione e vulnerabilita; la media geometrica (con pavimento 0.02) e una scelta di aggregazione del progetto.

## Limiti dell'approccio

- Indice composito: l'ordinamento dipende da pesi, range e normalizzazioni, tutti segnaposto non calibrati.
- La media geometrica limita la compensazione tra componenti ma non elimina l'arbitrarieta; il pavimento 0.02 impedisce che un fattore nullo annulli il rischio.
- E e V sono costanti nel tempo: dR riflette solo la variazione del pericolo.
- Le normalizzazioni relative (min-max tra le zone) rendono i punteggi non confrontabili tra progetti diversi.
- Non e una probabilita ne un danno atteso: indice di screening.
- Cella del modello di circa 5 km (0.044 gradi), media di cella: non rappresenta il microclima del sito (edifici, alberi, superfici); la correzione di quota per coppia zona-cella (temperatura e punto di rugiada, attiva di default solo con la quota reale della cella) non corregge il microclima urbano.
- Un solo modello (IFS-NEMO, Climate DT) e un solo scenario (SSP3-7.0): la differenza futuro-storico non include l'incertezza tra modelli e scenari.
- Finestre di 20 anni: la variabilita interna del clima e solo parzialmente campionata; non e calcolata alcuna significativita statistica.
- Dati del modello non corretti per il bias con osservazioni negli indicatori (la correzione QDM e opzionale e separata, nel confronto con ERA5): i valori assoluti, e soprattutto i conteggi sopra soglia, sono sensibili al bias; le differenze futuro-storico sono piu robuste.
