# h_utci_shade_ge32: Ore con UTCI all'ombra (Tmr = T) >= 32 degC

| Campo | Valore |
|---|---|
| Nome nel codice | `h_utci_shade_ge32` |
| Categoria | annuale |
| Unita | ore/anno |
| Modulo e funzione | edh_climate.py, `indicators_year` |
| Variabili di ingresso | t2m, d2m, u10, v10 |

## Definizione

Numero di ore dell'anno con utci >= 32.

## Procedura di calcolo

1. utci oraria (vedi file `utci.md`).
2. Conteggio delle ore con utci >= 32 (disuguaglianza **non stretta**).
3. Soglie in `THR['hours']['utci']`.

Formula sintetica: `ore = sum_h [ utci >= 32 ]`

## Ipotesi e limiti

- Presente solo con `with_utci=True` quando `edh_climate.compute_indicators` e chiamata con UTCI. UTCI con Tmr = temperatura dell'aria: **non include il sole**. Vedi `utci.md`.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- [Bröde et al. 2012, Int. J. Biometeorol. (UTCI operativo)](https://link.springer.com/article/10.1007/s00484-011-0454-1); [limiti d'uso UTCI](https://utci.org/utci_calc.php)
