# wbgt_sun: WBGT al sole (approssimato)

| Campo | Valore |
|---|---|
| Nome nel codice | `wbgt_sun` |
| Categoria | orario derivato (con il sole) |
| Unita | degC |
| Modulo e funzione | edh_radiation.py, `wbgt_outdoor_approx` |
| Variabili di ingresso | t2m, d2m, u10, v10, Tmr |

## Definizione

WBGT esterno con globo calcolato da Tmr.

## Procedura di calcolo

1. Globo Tg: risolve Tg^4 + c (Tg - T) = Tmr^4 con Newton (12 iterazioni), c = 1.1e8 v^0.6 / (0.95 x 0.15^0.4), vento >= 0.3 m/s.
2. WBGT = 0.7 Twb + 0.2 Tg + 0.1 T, con Twb di Stull.

Formula sintetica: `WBGT = 0.7 Twb + 0.2 Tg + 0.1 T`

## Ipotesi e limiti

- Sostituisce il bulbo umido naturale con Twb psicrometrico: sottostima l'effetto del sole.
- Da usare per confronti relativi; verificare con un modello completo (es. Liljegren).
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- [Stull 2011, J. Appl. Meteor. Climatol. 50, 2267-2269](https://journals.ametsoc.org/view/journals/apme/50/11/jamc-d-11-0143.1.xml)
- Thorsson et al. 2007, Int. J. Climatol. (Tmr persona in piedi); fattore di proiezione della diretta come nel codice (`edh_radiation.mean_radiant_temperature`)
