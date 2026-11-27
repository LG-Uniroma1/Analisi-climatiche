# utci_h_classi: Ore per classe di stress termico UTCI (utci_h_<classe>)

| Campo | Valore |
|---|---|
| Nome nel codice | `utci_h_classi` |
| Categoria | annuale |
| Unita | ore/anno |
| Modulo e funzione | edh_climate.py, `indicators_year`; `utci_class_hours` |
| Variabili di ingresso | t2m, d2m, u10, v10 |

## Definizione

Dieci indicatori `utci_h_<classe>` con le ore dell'anno in ciascuna classe UTCI (all'ombra, Tmr = T): freddo_estremo (< -40), freddo_molto_forte (-40..-27), freddo_forte (-27..-13), freddo_moderato (-13..0), freddo_leggero (0..9), nessuno_stress (9..26), caldo_moderato (26..32), caldo_forte (32..38), caldo_molto_forte (38..46), caldo_estremo (>= 46).

## Procedura di calcolo

1. UTCI orario (all'ombra).
2. Per classe: conteggio delle ore con lo <= UTCI < hi (lo incluso, hi escluso).

Formula sintetica: `ore_classe = sum_h [lo <= UTCI < hi]`

## Ipotesi e limiti

- Solo con `with_utci=True` chiamando `edh_climate` direttamente.
- Classi UTCI standard (Bröde et al. 2012).
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- [Bröde et al. 2012, Int. J. Biometeorol. (UTCI operativo)](https://link.springer.com/article/10.1007/s00484-011-0454-1); [limiti d'uso UTCI](https://utci.org/utci_calc.php)
