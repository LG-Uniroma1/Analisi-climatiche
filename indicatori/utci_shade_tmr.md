# utci_shade_tmr: UTCI all'ombra con Tmr da radiazione

| Campo | Valore |
|---|---|
| Nome nel codice | `utci_shade_tmr` |
| Categoria | orario derivato (con il sole) |
| Unita | degC |
| Modulo e funzione | edh_radiation.py, `add_sun_indices` |
| Variabili di ingresso | t2m, d2m, u10, v10, Tmr |

## Definizione

UTCI con Tmr all'ombra (`tmr_shade`).

## Procedura di calcolo

1. tmr_shade (`tmr_shade.md`).
2. `utci_shade(T, RH, v10, tr=tmr_shade)`.

Formula sintetica: `UTCI = utci(T, Tmr_shade, v10, RH)`

## Ipotesi e limiti

- Eredita le ipotesi di `tmr_shade` e di `utci`.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- [Bröde et al. 2012, Int. J. Biometeorol. (UTCI operativo)](https://link.springer.com/article/10.1007/s00484-011-0454-1); [limiti d'uso UTCI](https://utci.org/utci_calc.php)
- Thorsson et al. 2007, Int. J. Climatol. (Tmr persona in piedi); fattore di proiezione della diretta come nel codice (`edh_radiation.mean_radiant_temperature`)
