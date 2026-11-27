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
