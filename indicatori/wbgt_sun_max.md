# wbgt_sun_max: Massimo orario annuo: WBGT al sole

| Campo | Valore |
|---|---|
| Nome nel codice | `wbgt_sun_max` |
| Categoria | annuale (con il sole) |
| Unita | degC |
| Modulo e funzione | edh_radiation.py `sun_indicators` / edh_risk_sun.py `compute_sun_indicators` |
| Variabili di ingresso | vedi `wbgt_sun.md` |

## Definizione

Massimo annuo di wbgt_sun orario.

## Procedura di calcolo

1. wbgt_sun orario (vedi `wbgt_sun.md`).
2. Massimo sull'anno.

Formula sintetica: `max_h(wbgt_sun)`

## Ipotesi e limiti

- Richiede `with_radiation=True`.
- Vedi i limiti di `wbgt_sun.md`.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- [Bröde et al. 2012, Int. J. Biometeorol. (UTCI operativo)](https://link.springer.com/article/10.1007/s00484-011-0454-1); [limiti d'uso UTCI](https://utci.org/utci_calc.php)
