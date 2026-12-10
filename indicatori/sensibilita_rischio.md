# sensibilita_rischio: Sensibilita Monte Carlo del rischio (R_media, R_p5, R_p95, rank_mediano)

| Campo | Valore |
|---|---|
| Nome nel codice | `sensibilita_rischio` |
| Categoria | rischio |
| Unita | adimensionale |
| Modulo e funzione | edh_risk_norm.py, `sensitivity_abs` |
| Variabili di ingresso | risk.attrs (tabelle, cfg, spec) |

## Definizione

Distribuzione di R futuro rispetto all'incertezza sui pesi.

## Procedura di calcolo

1. n = 500 estrazioni (seed 0): pesi di H e di E/V moltiplicati per lognormali con sigma = 0.4.
2. Normalizzazioni e range fissi.
3. Per zona: media, percentili 5 e 95 di R futuro e rango mediano.

Formula sintetica: `R_k = f(w * lognormale(0, 0.4))`

## Ipotesi e limiti

- Considera solo l'incertezza sui pesi, non sui range ne sui dati climatici.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- (nessun riferimento esterno: definizione interna al progetto)

## Verifica scientifica

**Esito:** Definizione di progetto (non e un indice standard).

Monte Carlo sui pesi (lognormale, sigma 0.4, 500 estrazioni): procedura standard per l'analisi di sensibilita, controllata sul codice.

## Limiti dell'approccio

- Considera solo l'incertezza sui pesi, non quella sui range, sulle normalizzazioni, sui dati climatici o sulle soglie.
- La scelta di sigma = 0.4 e del seed e arbitraria.
- Cella del modello di circa 5 km (0.044 gradi), media di cella: non rappresenta il microclima del sito (edifici, alberi, superfici); la correzione di quota per coppia zona-cella (temperatura e punto di rugiada, attiva di default solo con la quota reale della cella) non corregge il microclima urbano.
- Un solo modello (IFS-NEMO, Climate DT) e un solo scenario (SSP3-7.0): la differenza futuro-storico non include l'incertezza tra modelli e scenari.
- Finestre di 20 anni: la variabilita interna del clima e solo parzialmente campionata; non e calcolata alcuna significativita statistica.
- Dati del modello non corretti per il bias con osservazioni negli indicatori (la correzione QDM e opzionale e separata, nel confronto con ERA5): i valori assoluti, e soprattutto i conteggi sopra soglia, sono sensibili al bias; le differenze futuro-storico sono piu robuste.
