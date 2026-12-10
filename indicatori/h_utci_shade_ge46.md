# h_utci_shade_ge46: Ore con UTCI all'ombra (Tmr = T) >= 46 degC

| Campo | Valore |
|---|---|
| Nome nel codice | `h_utci_shade_ge46` |
| Categoria | annuale |
| Unita | ore/anno |
| Modulo e funzione | edh_climate.py, `indicators_year` |
| Variabili di ingresso | t2m, d2m, u10, v10 |

## Definizione

Numero di ore dell'anno con utci >= 46.

## Procedura di calcolo

1. utci oraria (vedi file `utci.md`).
2. Conteggio delle ore con utci >= 46 (disuguaglianza **non stretta**).
3. Soglie in `THR['hours']['utci']`.

Formula sintetica: `ore = sum_h [ utci >= 46 ]`

## Ipotesi e limiti

- Presente solo con `with_utci=True` quando `edh_climate.compute_indicators` e chiamata con UTCI. UTCI con Tmr = temperatura dell'aria: **non include il sole**. Vedi `utci.md`.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- [Bröde et al. 2012, Int. J. Biometeorol. (UTCI operativo)](https://link.springer.com/article/10.1007/s00484-011-0454-1); [limiti d'uso UTCI](https://utci.org/utci_calc.php)

## Verifica scientifica

**Esito:** Non verificabile qui (norma o fonte non consultata).

UTCI calcolato con `pythermalcomfort` (non reimplementato). Ingressi coerenti con la definizione: T, RH, vento a 10 m (limitato a 0.5-17 m/s) e Tmr. Con Tmr = T non c'e radiazione.

## Limiti dell'approccio

- Senza il sole il UTCI sottostima lo stress in pieno sole: va letto come UTCI all'ombra.
- `limit_inputs=False`: fuori dal dominio di validita (Tmr - T tra -30 e +70 K) il valore non diventa NaN e non e segnalato.
- Le classi di stress sono quelle standard UTCI; l'incertezza dell'approssimazione polinomiale rispetto al modello fisiologico non e propagata.
- Cella del modello di circa 5 km (0.044 gradi), media di cella: non rappresenta il microclima del sito (edifici, alberi, superfici); la correzione di quota per coppia zona-cella (temperatura e punto di rugiada, attiva di default solo con la quota reale della cella) non corregge il microclima urbano.
- Un solo modello (IFS-NEMO, Climate DT) e un solo scenario (SSP3-7.0): la differenza futuro-storico non include l'incertezza tra modelli e scenari.
- Finestre di 20 anni: la variabilita interna del clima e solo parzialmente campionata; non e calcolata alcuna significativita statistica.
- Dati del modello non corretti per il bias con osservazioni negli indicatori (la correzione QDM e opzionale e separata, nel confronto con ERA5): i valori assoluti, e soprattutto i conteggi sopra soglia, sono sensibili al bias; le differenze futuro-storico sono piu robuste.
