# twb: Temperatura di bulbo umido (Stull)

| Campo | Valore |
|---|---|
| Nome nel codice | `twb` |
| Categoria | orario derivato |
| Unita | degC |
| Modulo e funzione | edh_climate.py, `wet_bulb_stull` |
| Variabili di ingresso | t2m, d2m |

## Definizione

Bulbo umido da T e RH alla pressione standard al livello del mare.

## Procedura di calcolo

1. RH limitata a [5, 99] %.
2. Formula empirica di Stull con arcotangenti.

Formula sintetica: `Tw = T atan(0.151977 sqrt(RH + 8.313659)) + atan(T + RH) - atan(RH - 1.676331) + 0.00391838 RH^1.5 atan(0.023101 RH) - 4.686035`

## Ipotesi e limiti

- Valida circa per RH 5-99% e T -20..50 degC a 1013.25 hPa: la quota non e considerata.
- E un bulbo umido psicrometrico, non il bulbo umido naturale del WBGT.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- [Stull 2011, J. Appl. Meteor. Climatol. 50, 2267-2269](https://journals.ametsoc.org/view/journals/apme/50/11/jamc-d-11-0143.1.xml)
