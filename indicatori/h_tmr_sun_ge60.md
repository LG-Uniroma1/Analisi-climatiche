# h_tmr_sun_ge60: Ore con Tmr al sole >= 60 degC

| Campo | Valore |
|---|---|
| Nome nel codice | `h_tmr_sun_ge60` |
| Categoria | annuale (con il sole) |
| Unita | ore/anno |
| Modulo e funzione | edh_radiation.py `sun_indicators` / edh_risk_sun.py `compute_sun_indicators` |
| Variabili di ingresso | t2m, d2m, u10, v10 + radiazione standard (avg_sdswrf, avg_sdlwrf, ...) |

## Definizione

Ore dell'anno con tmr_sun >= 60.

## Procedura di calcolo

1. tmr_sun orario (vedi file `tmr_sun.md`).
2. Conteggio delle ore con tmr_sun >= 60.
3. Calcolo anno per anno; errore se meno del 99% dei dati di radiazione e valido (`edh_risk_sun._check_valid`).

Formula sintetica: `ore = sum_h [ tmr_sun >= 60 ]`

## Ipotesi e limiti

- Richiede `with_radiation=True`.
- Radiazione dal dataset `standard` (circa 0.35-0.44 gradi) interpolata sulla griglia fine.
- Offset temporale dei flussi: `offset_min` = +30 min per il Climate DT (`edh_radiation.OFFSET_CLIMATE_DT`, flusso medio dell'ora che inizia al timestamp), da una sola verifica su Roma, 1-5 luglio 2010; da ripetere su un anno intero.
- Tmr persona in piedi, campo aperto, senza ostacoli.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- [Bröde et al. 2012, Int. J. Biometeorol. (UTCI operativo)](https://link.springer.com/article/10.1007/s00484-011-0454-1); [limiti d'uso UTCI](https://utci.org/utci_calc.php)
- Thorsson et al. 2007, Int. J. Climatol. (Tmr persona in piedi); fattore di proiezione della diretta come nel codice (`edh_radiation.mean_radiant_temperature`)
