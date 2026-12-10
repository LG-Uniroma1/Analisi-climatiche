# statistiche_cella: Statistiche per cella (minimo, massimo, mediana, media)

| Campo | Valore |
|---|---|
| Nome nel codice | `statistiche_cella` |
| Categoria | sintesi |
| Unita | unita dell'indicatore |
| Modulo e funzione | edh_gridmap.py, `cell_stats` |
| Variabili di ingresso | ind_h, ind_f, raw_h, raw_f |

## Definizione

Statistiche per cella tra gli anni di ciascun periodo (indicatori annuali) o sui valori orari (t2m_c, rh, wind10, pr_mm_h).

## Procedura di calcolo

1. Per ogni cella e periodo: min, max, mediana, media sugli anni (annuali) o sulle ore (orarie).
2. Differenza = futuro - storico per ciascuna statistica.

Formula sintetica: `stat in {min, max, median, mean}`

## Ipotesi e limiti

- Mappa con selettore: massimo 3000 celle, solo per input ad area.
- Non provata in un browser reale.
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
