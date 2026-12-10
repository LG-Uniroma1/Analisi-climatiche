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

## Verifica scientifica

**Esito:** Non verificabile qui (norma o fonte non consultata).

Forma WBGT esterno = 0.7 Tnwb + 0.2 Tg + 0.1 Ta (come ISO 7243, norma non consultata) con Tnwb ~ Tw psicrometrico. Equazione del globo Tg^4 + c (Tg - Ta) = Tmr^4, con c = 1.1e8 v^0.6 / (eps D^0.4), nella forma della convezione forzata di ISO 7726 (norma non consultata): la risoluzione numerica reintroduce Tmr entro 0.1 degC per v = 0.5, 2, 5 m/s (Tmr = 55.6 degC).

## Limiti dell'approccio

- Il vento e quello a 10 m, mentre ISO 7726 usa quello all'altezza del globo (circa 1.1 m): piu vento = Tg piu bassa. Con Ta 32 degC e Tmr 55.6 degC, Tg vale 42.6, 38.1 e 35.9 degC per 0.5, 2 e 5 m/s (contributo a WBGT: 0.2 Tg, differenza fino a circa 1.3 K).
- Tnwb sostituito dal bulbo umido psicrometrico: sottostima l'effetto del sole sul bulbo umido naturale.
- Da usare per confronti relativi, non per limiti di esposizione lavorativa (verificare con un modello come Liljegren).
- Cella del modello di circa 5 km (0.044 gradi), media di cella: non rappresenta il microclima del sito (edifici, alberi, superfici); la correzione di quota per coppia zona-cella (temperatura e punto di rugiada, attiva di default solo con la quota reale della cella) non corregge il microclima urbano.
- Un solo modello (IFS-NEMO, Climate DT) e un solo scenario (SSP3-7.0): la differenza futuro-storico non include l'incertezza tra modelli e scenari.
- Finestre di 20 anni: la variabilita interna del clima e solo parzialmente campionata; non e calcolata alcuna significativita statistica.
- Dati del modello non corretti per il bias con osservazioni negli indicatori (la correzione QDM e opzionale e separata, nel confronto con ERA5): i valori assoluti, e soprattutto i conteggi sopra soglia, sono sensibili al bias; le differenze futuro-storico sono piu robuste.
