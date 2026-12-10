# H_pericolo: Pericolo H (storico e futuro)

| Campo | Valore |
|---|---|
| Nome nel codice | `H_pericolo` |
| Categoria | rischio |
| Unita | adimensionale 0-1 |
| Modulo e funzione | edh_risk_norm.py, `compute_risk_abs` (usa `edh_climate._hazard_score`) |
| Variabili di ingresso | ind_h, ind_f, zone |

## Definizione

Punteggio di pericolo per zona, media pesata di indicatori normalizzati su range fissi.

## Procedura di calcolo

1. Indicatori annuali mediati sulla finestra (storica o futura) e portati alle zone con media pesata per area (`hazard_to_zones`).
2. Chiavi combinate sole/ombra con `blend_tables`.
3. Per indicatore: (x - lo) / (hi - lo) con minimo 0 e senza massimo a 1 (prolungamento lineare oltre il limite alto, tetto tecnico `PERICOLO_CAP` = 3,0; con `PERICOLO_OLTRE_SATURAZIONE = False` troncato a 1); pesi rinormalizzati sugli indicatori disponibili.
4. H = somma dei punteggi pesati.

Formula sintetica: `H = sum_k w_k min(c, max(0, (x_k - lo_k) / (hi_k - lo_k)))`, c = 3,0 (o 1 con scala spenta)

## Ipotesi e limiti

- Range e pesi di `HAZARD_SUN_CFG` sono **segnaposto non calibrati**.
- Indicatori mancanti esclusi con avviso: `risk.attrs['hazard_used']`, `['hazard_missing']`.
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
