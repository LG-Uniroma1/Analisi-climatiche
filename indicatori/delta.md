# delta: Variazione futuro - storico (delta, delta_pct)

| Campo | Valore |
|---|---|
| Nome nel codice | `delta` |
| Categoria | sintesi |
| Unita | unita dell'indicatore; % |
| Modulo e funzione | edh_climate.py, `window_mean`, `summary_table` |
| Variabili di ingresso | ind_h, ind_f |

## Definizione

Differenza tra la media sulla finestra futura e quella storica di ogni indicatore.

## Procedura di calcolo

1. Media tra gli anni della finestra (storica 1995-2014, futura 2030-2049 per default).
2. Media d'area pesata cos(lat) (con maschera).
3. delta = futuro - storico; delta_pct = 100 delta / storico (NaN se storico = 0).

Formula sintetica: `delta = mean_f - mean_h`

## Ipotesi e limiti

- La variazione percentuale non e significativa per unita in degC e %: `edh_excel` la omette.
- Un solo modello e uno scenario: la variabilita interannuale (20 anni) non e una stima dell'incertezza.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- (nessun riferimento esterno: definizione interna al progetto)
