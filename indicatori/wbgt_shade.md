# wbgt_shade: WBGT all'ombra (approssimato)

| Campo | Valore |
|---|---|
| Nome nel codice | `wbgt_shade` |
| Categoria | orario derivato |
| Unita | degC |
| Modulo e funzione | edh_climate.py, `wbgt_shade` |
| Variabili di ingresso | t2m, d2m |

## Definizione

WBGT per condizioni di ombra o interno.

## Procedura di calcolo

1. Twb da Stull (`twb.md`).
2. WBGT = 0.7 Twb + 0.3 T (Tg approssimata con T).

Formula sintetica: `WBGT = 0.7 Twb + 0.3 T`

## Ipotesi e limiti

- Tg = T: nessuna radiazione.
- Twb psicrometrico al posto del bulbo umido naturale: approssimazione.
- Non e una misura conforme a ISO 7243.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- [Stull 2011, J. Appl. Meteor. Climatol. 50, 2267-2269](https://journals.ametsoc.org/view/journals/apme/50/11/jamc-d-11-0143.1.xml)
