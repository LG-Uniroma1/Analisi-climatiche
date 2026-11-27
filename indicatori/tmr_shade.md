# tmr_shade: Temperatura media radiante all'ombra

| Campo | Valore |
|---|---|
| Nome nel codice | `tmr_shade` |
| Categoria | orario derivato (con il sole) |
| Unita | degC |
| Modulo e funzione | edh_radiation.py, `mean_radiant_temperature(shade=True)` |
| Variabili di ingresso | come tmr_sun + t2m |

## Definizione

Tmr con riduzione per fattore di vista del cielo `svf` (default 0.5).

## Procedura di calcolo

1. Ld' = svf Ld + (1 - svf) 0.95 sigma T^4.
2. D' = svf D; diretta = 0.
3. Stessa formula di `tmr_sun` con questi termini.

Formula sintetica: `come tmr_sun con Ld', D', BNI = 0`

## Ipotesi e limiti

- L'ombra e uniforme (`svf_shade`), non una geometria reale.
- `refl` e `lu` non sono ridotti: probabile sovrastima di Tmr all'ombra (non quantificata).
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- Thorsson et al. 2007, Int. J. Climatol. (Tmr persona in piedi); fattore di proiezione della diretta come nel codice (`edh_radiation.mean_radiant_temperature`)
