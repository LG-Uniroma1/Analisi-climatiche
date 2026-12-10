# h_utci_ge38: Ore con UTCI >= 38 degC (miscela sole/ombra)

| Campo | Valore |
|---|---|
| Nome nel codice | `h_utci_ge38` |
| Categoria | chiave di rischio (derivata) |
| Unita | ore/anno |
| Modulo e funzione | edh_risk_sun.py `blend_tables` |
| Variabili di ingresso | h_utci_sun_ge38, h_utci_shade_tmr_ge38 |

## Definizione

Combinazione lineare per zona delle ore al sole (`h_utci_sun_ge38`) e all'ombra (`h_utci_shade_tmr_ge38`) in base alla quota di ombra `ombra_pct`.

## Procedura di calcolo

1. Le due tabelle per zona sono medie pesate per area della finestra storica o futura.
2. s = ombra_pct / 100 (default `shade_default`, 0 se manca).
3. valore = (1 - s) x h_utci_sun_ge38 + s x h_utci_shade_tmr_ge38.

Formula sintetica: `h_utci_ge38 = (1 - s) * h_utci_sun_ge38 + s * h_utci_shade_tmr_ge38`

## Ipotesi e limiti

- **Non e una media fisica**: e una miscela lineare, non un modello di ombreggiamento.
- Chiave **vietata** come indicatore grezzo in `edh_contract.COMBINED_KEYS`: esiste solo nelle tabelle di rischio.
- Se manca uno dei due indicatori la chiave e esclusa e i pesi sono rinormalizzati (avviso).
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- (nessun riferimento esterno: definizione interna al progetto)

## Verifica scientifica

**Esito:** Definizione di progetto (non e un indice standard).

Miscela lineare (1 - s) sole + s ombra delle ore sopra soglia, controllata sul codice. Non e una media fisica.

## Limiti dell'approccio

- La quota di ombra `ombra_pct` e un parametro d'ingresso unico per zona: non rappresenta la variazione nel tempo (ombra che si sposta) ne la differenza tra ombra di edifici e di alberi.
- Combinare linearmente conteggi di ore e un'approssimazione: la relazione reale tra ombra e ore di stress non e lineare.
- Quando manca uno dei due indicatori la chiave e esclusa e i pesi sono rinormalizzati, cambiando il significato dell'indice.
- Cella del modello di circa 5 km (0.044 gradi), media di cella: non rappresenta il microclima del sito (edifici, alberi, superfici); la correzione di quota per coppia zona-cella (temperatura e punto di rugiada, attiva di default solo con la quota reale della cella) non corregge il microclima urbano.
- Un solo modello (IFS-NEMO, Climate DT) e un solo scenario (SSP3-7.0): la differenza futuro-storico non include l'incertezza tra modelli e scenari.
- Finestre di 20 anni: la variabilita interna del clima e solo parzialmente campionata; non e calcolata alcuna significativita statistica.
- Dati del modello non corretti per il bias con osservazioni negli indicatori (la correzione QDM e opzionale e separata, nel confronto con ERA5): i valori assoluti, e soprattutto i conteggi sopra soglia, sono sensibili al bias; le differenze futuro-storico sono piu robuste.
