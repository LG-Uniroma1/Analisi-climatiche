# h_wbgt_shade_ge28: Ore con WBGT all'ombra >= 28 degC

| Campo | Valore |
|---|---|
| Nome nel codice | `h_wbgt_shade_ge28` |
| Categoria | annuale |
| Unita | ore/anno |
| Modulo e funzione | edh_climate.py, `indicators_year` |
| Variabili di ingresso | t2m, d2m |

## Definizione

Numero di ore dell'anno con wbgt_shade >= 28.

## Procedura di calcolo

1. wbgt_shade oraria (vedi file `wbgt_shade.md`).
2. Conteggio delle ore con wbgt_shade >= 28 (disuguaglianza **non stretta**).
3. Soglie in `THR['hours']['wbgt_shade']`.

Formula sintetica: `ore = sum_h [ wbgt_shade >= 28 ]`

## Ipotesi e limiti

- WBGT approssimato (Tg = T): sottostima l'effetto del sole. Vedi `wbgt_shade.md`.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- [Stull 2011, J. Appl. Meteor. Climatol. 50, 2267-2269](https://journals.ametsoc.org/view/journals/apme/50/11/jamc-d-11-0143.1.xml)
