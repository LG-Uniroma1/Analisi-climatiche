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
