# utci_sun: UTCI al sole (Tmr da radiazione)

| Campo | Valore |
|---|---|
| Nome nel codice | `utci_sun` |
| Categoria | orario derivato (con il sole) |
| Unita | degC |
| Modulo e funzione | edh_radiation.py, `add_sun_indices` |
| Variabili di ingresso | t2m, d2m, u10, v10, Tmr |

## Definizione

UTCI con Tmr al sole.

## Procedura di calcolo

1. tmr_sun (`tmr_sun.md`).
2. `utci_shade(T, RH, v10, tr=tmr_sun)` (stessa funzione di `utci.md`).

Formula sintetica: `UTCI = utci(T, Tmr_sun, v10, RH)`

## Ipotesi e limiti

- Eredita le ipotesi di `tmr_sun` e di `utci`.
- Dominio UTCI non controllato per Tmr - T.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- [Bröde et al. 2012, Int. J. Biometeorol. (UTCI operativo)](https://link.springer.com/article/10.1007/s00484-011-0454-1); [limiti d'uso UTCI](https://utci.org/utci_calc.php)
- Thorsson et al. 2007, Int. J. Climatol. (Tmr persona in piedi); fattore di proiezione della diretta come nel codice (`edh_radiation.mean_radiant_temperature`)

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
