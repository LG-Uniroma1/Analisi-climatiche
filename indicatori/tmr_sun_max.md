# tmr_sun_max: Massimo orario annuo: Tmr al sole

| Campo | Valore |
|---|---|
| Nome nel codice | `tmr_sun_max` |
| Categoria | annuale (con il sole) |
| Unita | degC |
| Modulo e funzione | edh_radiation.py `sun_indicators` / edh_risk_sun.py `compute_sun_indicators` |
| Variabili di ingresso | vedi `tmr_sun.md` |

## Definizione

Massimo annuo di tmr_sun orario.

## Procedura di calcolo

1. tmr_sun orario (vedi `tmr_sun.md`).
2. Massimo sull'anno.

Formula sintetica: `max_h(tmr_sun)`

## Ipotesi e limiti

- Richiede `with_radiation=True`.
- Vedi i limiti di `tmr_sun.md`.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- Thorsson et al. 2007, Int. J. Climatol. (Tmr persona in piedi); fattore di proiezione della diretta come nel codice (`edh_radiation.mean_radiant_temperature`)
