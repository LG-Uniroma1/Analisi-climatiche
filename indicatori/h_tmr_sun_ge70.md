# h_tmr_sun_ge70: Ore con Tmr al sole >= 70 degC

| Campo | Valore |
|---|---|
| Nome nel codice | `h_tmr_sun_ge70` |
| Categoria | annuale (con il sole) |
| Unita | ore/anno |
| Modulo e funzione | edh_radiation.py `sun_indicators` / edh_risk_sun.py `compute_sun_indicators` |
| Variabili di ingresso | t2m, d2m, u10, v10 + radiazione standard (avg_sdswrf, avg_sdlwrf, ...) |

## Definizione

Ore dell'anno con tmr_sun >= 70.

## Procedura di calcolo

1. tmr_sun orario (vedi file `tmr_sun.md`).
2. Conteggio delle ore con tmr_sun >= 70.
3. Calcolo anno per anno; errore se meno del 99% dei dati di radiazione e valido (`edh_risk_sun._check_valid`).

Formula sintetica: `ore = sum_h [ tmr_sun >= 70 ]`

## Ipotesi e limiti

- Richiede `with_radiation=True`.
- Radiazione dal dataset `standard` (circa 0.35-0.44 gradi) interpolata sulla griglia fine.
- Offset temporale dei flussi: `offset_min` = +30 min per il Climate DT (`edh_radiation.OFFSET_CLIMATE_DT`, flusso medio dell'ora che inizia al timestamp), da una sola verifica su Roma, 1-5 luglio 2010; da ripetere su un anno intero.
- Tmr persona in piedi, campo aperto, senza ostacoli.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- [Bröde et al. 2012, Int. J. Biometeorol. (UTCI operativo)](https://link.springer.com/article/10.1007/s00484-011-0454-1); [limiti d'uso UTCI](https://utci.org/utci_calc.php)
- Thorsson et al. 2007, Int. J. Climatol. (Tmr persona in piedi); fattore di proiezione della diretta come nel codice (`edh_radiation.mean_radiant_temperature`)

## Verifica scientifica

**Esito:** Verificata con controllo numerico / coerenza interna.

Formula a sei direzioni con fattori angolari 0.06 (alto, basso) e 0.22 (quattro laterali), da cui 0.5 (D + R) e 0.5 (Ld + Lu) nell'ipotesi di isotropia; fattore di proiezione per persona in piedi fp = 0.308 cos(el (0.998 - el^2/50000)); assorbimento 0.7, emissivita 0.97. I pesi e il fattore di proiezione sono quelli noti dalla letteratura (Thorsson et al. 2007) ma non sono stati riletti sulla fonte. Controllo numerico: mezzogiorno estivo (ghi 800, diffusa 150, diretta normale 700, elevazione 60 gradi, Ta 32 degC) -> Tmr 55.5 degC (Tmr - Ta circa 23 K); notte serena (Ta 20 degC) -> 10.7 degC (Tmr - Ta circa -9 K): entrambi plausibili e dentro il dominio UTCI.

## Limiti dell'approccio

- Nessun ostacolo (edifici, alberi): per canyon urbani servono modelli come SOLWEIG.
- Persona in piedi, assorbimento e emissivita fissi.
- La radiazione diffusa e quella riflessa dipendono dall'albedo e dalla temperatura della cella (`lu`, `refl`), non del sito.
- All'ombra l'ombra e un fattore di vista del cielo uniforme (`svf_shade` = 0.5): `refl` e `lu` non sono ridotti, probabile sovrastima di Tmr all'ombra (non quantificata).
- Radiazione dal dataset standard (circa 0.35-0.44 gradi) interpolata: nessuna informazione sub-cella.
- Convenzione temporale dei flussi (`offset_min` = -30 min) non verificata sui dati.
- Cella del modello di circa 5 km (0.044 gradi), media di cella: non rappresenta il microclima del sito (edifici, alberi, superfici); la correzione di quota per coppia zona-cella (temperatura e punto di rugiada, attiva di default solo con la quota reale della cella) non corregge il microclima urbano.
- Un solo modello (IFS-NEMO, Climate DT) e un solo scenario (SSP3-7.0): la differenza futuro-storico non include l'incertezza tra modelli e scenari.
- Finestre di 20 anni: la variabilita interna del clima e solo parzialmente campionata; non e calcolata alcuna significativita statistica.
- Dati del modello non corretti per il bias con osservazioni negli indicatori (la correzione QDM e opzionale e separata, nel confronto con ERA5): i valori assoluti, e soprattutto i conteggi sopra soglia, sono sensibili al bias; le differenze futuro-storico sono piu robuste.
