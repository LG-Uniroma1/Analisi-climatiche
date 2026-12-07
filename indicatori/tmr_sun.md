# tmr_sun: Temperatura media radiante al sole

| Campo | Valore |
|---|---|
| Nome nel codice | `tmr_sun` |
| Categoria | orario derivato (con il sole) |
| Unita | degC |
| Modulo e funzione | edh_radiation.py, `mean_radiant_temperature` |
| Variabili di ingresso | radiazione standard (ghi, refl, ld, lu, dirh/toa) + geometria solare |

## Definizione

Tmr di una persona in piedi, all'aperto, al sole.

## Procedura di calcolo

1. Radiazioni (W m-2): D = diffusa, R = riflessa, BNI = diretta normale, Ld = onda lunga discendente, Lu = onda lunga ascendente.
2. fp = 0.308 cos(el (0.998 - el^2/50000)), el = elevazione solare (gradi, 0-90).
3. S = 0.7 [0.5 (D + R) + fp BNI] + 0.97 x 0.5 (Ld + Lu).
4. Tmr = (S / (0.97 sigma))^0.25 - 273.15.

Formula sintetica: `Tmr = (S / (eps_p sigma))^(1/4) - 273.15`

## Ipotesi e limiti

- Assorbimento onde corte 0.7 e emissivita 0.97 (valori standard, non calibrati).
- Nessun ostacolo (edifici, alberi): per canyon urbani servono modelli come SOLWEIG.
- `lu` e `refl` sono della cella, non del sito.
- `offset_min` = +30 min per il Climate DT (`edh_radiation.OFFSET_CLIMATE_DT`), da una sola verifica su Roma, 1-5 luglio 2010.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- Thorsson et al. 2007, Int. J. Climatol. (Tmr persona in piedi); fattore di proiezione della diretta come nel codice (`edh_radiation.mean_radiant_temperature`)
