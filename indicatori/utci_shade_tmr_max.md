# utci_shade_tmr_max: Massimo orario annuo: UTCI all'ombra (Tmr da radiazione)

| Campo | Valore |
|---|---|
| Nome nel codice | `utci_shade_tmr_max` |
| Categoria | annuale (con il sole) |
| Unita | degC |
| Modulo e funzione | edh_radiation.py `sun_indicators` / edh_risk_sun.py `compute_sun_indicators` |
| Variabili di ingresso | vedi `utci_shade_tmr.md` |

## Definizione

Massimo annuo di utci_shade_tmr orario.

## Procedura di calcolo

1. utci_shade_tmr orario (vedi `utci_shade_tmr.md`).
2. Massimo sull'anno.

Formula sintetica: `max_h(utci_shade_tmr)`

## Ipotesi e limiti

- Richiede `with_radiation=True`.
- Vedi i limiti di `utci_shade_tmr.md`.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- [Bröde et al. 2012, Int. J. Biometeorol. (UTCI operativo)](https://link.springer.com/article/10.1007/s00484-011-0454-1); [limiti d'uso UTCI](https://utci.org/utci_calc.php)

## Verifica scientifica

**Esito:** Non verificabile qui (norma o fonte non consultata).

UTCI via `pythermalcomfort` con Tmr da radiazione: eredita la verifica di `tmr_sun` / `tmr_shade`.

## Limiti dell'approccio

- Eredita tutti i limiti di Tmr (nessun ostacolo, ombra uniforme, radiazione di cella interpolata).
- `limit_inputs=False`: i valori fuori dominio non sono segnalati e non e presente un rapporto sulle ore fuori dominio.
- I conteggi di ore sopra 32 e 38 degC sono molto sensibili al bias della radiazione e della temperatura del modello.
- Cella del modello di circa 5 km (0.044 gradi), media di cella: non rappresenta il microclima del sito (edifici, alberi, superfici); la correzione di quota per coppia zona-cella (temperatura e punto di rugiada, attiva di default solo con la quota reale della cella) non corregge il microclima urbano.
- Un solo modello (IFS-NEMO, Climate DT) e un solo scenario (SSP3-7.0): la differenza futuro-storico non include l'incertezza tra modelli e scenari.
- Finestre di 20 anni: la variabilita interna del clima e solo parzialmente campionata; non e calcolata alcuna significativita statistica.
- Dati del modello non corretti per il bias con osservazioni negli indicatori (la correzione QDM e opzionale e separata, nel confronto con ERA5): i valori assoluti, e soprattutto i conteggi sopra soglia, sono sensibili al bias; le differenze futuro-storico sono piu robuste.
