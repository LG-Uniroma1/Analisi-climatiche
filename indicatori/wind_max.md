# wind_max: Velocita del vento a 10 m, massimo orario annuo

| Campo | Valore |
|---|---|
| Nome nel codice | `wind_max` |
| Categoria | annuale |
| Unita | m/s |
| Modulo e funzione | edh_climate.py, `indicators_year` |
| Variabili di ingresso | u10, v10 |

## Definizione

Massimo orario annuo dell'intensita del vento.

## Procedura di calcolo

1. wind10 orario.
2. Massimo sulle ore dell'anno.

Formula sintetica: `wind_max = max_h(wind10)`

## Ipotesi e limiti

- Valore orario medio, non raffica.
- Range di normalizzazione (8-30 m/s) ereditato da `edh_climate`, non verificato.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- (nessun riferimento esterno: definizione interna al progetto)
