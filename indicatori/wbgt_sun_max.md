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
