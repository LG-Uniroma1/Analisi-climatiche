# utci: UTCI all'ombra (Tmr = T)

| Campo | Valore |
|---|---|
| Nome nel codice | `utci` |
| Categoria | orario derivato |
| Unita | degC |
| Modulo e funzione | edh_climate.py, `utci_shade` |
| Variabili di ingresso | t2m, d2m, u10, v10 |

## Definizione

UTCI calcolato con temperatura media radiante uguale alla temperatura dell'aria.

## Procedura di calcolo

1. T, RH, vento a 10 m (limitato a 0.5-17 m/s) e Tmr = T.
2. `pythermalcomfort.models.utci` con `limit_inputs=False`: nessun NaN fuori dominio.

Formula sintetica: `UTCI = utci(T, Tmr = T, v10, RH)`

## Ipotesi e limiti

- Senza sole il UTCI e un limite inferiore dello stress in pieno sole.
- Il dominio di validita (Tmr - T tra -30 e +70 K, vento 0.5-17 m/s) non viene verificato: solo il vento e limitato.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- [Bröde et al. 2012, Int. J. Biometeorol. (UTCI operativo)](https://link.springer.com/article/10.1007/s00484-011-0454-1); [limiti d'uso UTCI](https://utci.org/utci_calc.php)
