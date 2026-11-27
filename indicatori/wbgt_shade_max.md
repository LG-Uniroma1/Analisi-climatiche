# wbgt_shade_max: Massimo orario annuo del WBGT all'ombra

| Campo | Valore |
|---|---|
| Nome nel codice | `wbgt_shade_max` |
| Categoria | annuale |
| Unita | degC |
| Modulo e funzione | edh_climate.py, `indicators_year` |
| Variabili di ingresso | t2m, d2m |

## Definizione

Massimo annuo del WBGT orario all'ombra approssimato.

## Procedura di calcolo

1. WBGT all'ombra orario (vedi `wbgt_shade.md`).
2. Massimo sull'anno.

Formula sintetica: `max_h(WBGT_ombra)`

## Ipotesi e limiti

- Vedi i limiti di `wbgt_shade.md`.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- [Stull 2011, J. Appl. Meteor. Climatol. 50, 2267-2269](https://journals.ametsoc.org/view/journals/apme/50/11/jamc-d-11-0143.1.xml)
