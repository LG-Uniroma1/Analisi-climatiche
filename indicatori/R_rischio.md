# R_rischio: Rischio R (storico e futuro) e classe

| Campo | Valore |
|---|---|
| Nome nel codice | `R_rischio` |
| Categoria | rischio |
| Unita | adimensionale 0-1; classe qualitativa |
| Modulo e funzione | edh_risk_norm.py; `edh_climate.risk_index` |
| Variabili di ingresso | H, E, V |

## Definizione

Rischio per zona come media geometrica di H, E, V.

## Procedura di calcolo

1. R = (max(H, 0.02) max(E, 0.02) max(V, 0.02))^(1/3) (metodo `geometric`, predefinito; alternative `product`, `sum`).
2. Classe con `pd.cut` su [0, 0.2, 0.4, 0.6, 0.8, 1]: molto basso, basso, medio, alto, molto alto.

Formula sintetica: `R = (H E V)^(1/3)`

## Ipotesi e limiti

- Soglia minima 0.02 per evitare che un fattore nullo annulli R.
- Punteggio ordinale di screening: non e una probabilita ne un danno atteso.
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
