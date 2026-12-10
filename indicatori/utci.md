# utci: UTCI all'ombra (Tmr = T)

| Campo | Valore |
|---|---|
| Nome nel codice | `utci` |
| Categoria | orario derivato |
| Unita | degC |
| Modulo e funzione | edh_climate.py, `utci_shade` |
| Variabili di ingresso | t2m, d2m, u10, v10 |

## Definizione

UTCI calcolato con temperatura media radiante uguale alla temperatura dell'aria.

## Procedura di calcolo

1. T, RH, vento a 10 m (limitato a 0.5-17 m/s) e Tmr = T.
2. `pythermalcomfort.models.utci` con `limit_inputs=False`: nessun NaN fuori dominio.

Formula sintetica: `UTCI = utci(T, Tmr = T, v10, RH)`

## Ipotesi e limiti

- Senza sole il UTCI e un limite inferiore dello stress in pieno sole.
- Il dominio di validita (Tmr - T tra -30 e +70 K, vento 0.5-17 m/s) non viene verificato: solo il vento e limitato.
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
