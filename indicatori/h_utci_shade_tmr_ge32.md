# h_utci_shade_tmr_ge32: Ore con UTCI all'ombra (Tmr da radiazione) >= 32 degC

| Campo | Valore |
|---|---|
| Nome nel codice | `h_utci_shade_tmr_ge32` |
| Categoria | annuale (con il sole) |
| Unita | ore/anno |
| Modulo e funzione | edh_radiation.py `sun_indicators` / edh_risk_sun.py `compute_sun_indicators` |
| Variabili di ingresso | t2m, d2m, u10, v10 + radiazione standard (avg_sdswrf, avg_sdlwrf, ...) |

## Definizione

Ore dell'anno con utci_shade_tmr >= 32.

## Procedura di calcolo

1. utci_shade_tmr orario (vedi file `utci_shade_tmr.md`).
2. Conteggio delle ore con utci_shade_tmr >= 32.
3. Calcolo anno per anno; errore se meno del 99% dei dati di radiazione e valido (`edh_risk_sun._check_valid`).

Formula sintetica: `ore = sum_h [ utci_shade_tmr >= 32 ]`

## Ipotesi e limiti

- Richiede anche `with_utci=True` (UTCI con Tmr da radiazione).
- Richiede `with_radiation=True`.
- Radiazione dal dataset `standard` (circa 0.35-0.44 gradi) interpolata sulla griglia fine.
- Offset temporale dei flussi: `offset_min` = +30 min per il Climate DT (`edh_radiation.OFFSET_CLIMATE_DT`, flusso medio dell'ora che inizia al timestamp), da una sola verifica su Roma, 1-5 luglio 2010; da ripetere su un anno intero.
- Tmr con fattore di vista del cielo `svf_shade` (0.5).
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
