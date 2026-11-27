# heat_index_max: Massimo orario annuo dell'Heat Index

| Campo | Valore |
|---|---|
| Nome nel codice | `heat_index_max` |
| Categoria | annuale |
| Unita | degC |
| Modulo e funzione | edh_climate.py, `indicators_year` |
| Variabili di ingresso | t2m, d2m |

## Definizione

Massimo annuo dell'Heat Index orario.

## Procedura di calcolo

1. Heat Index orario (vedi `heat_index.md`).
2. Massimo sull'anno.

Formula sintetica: `max_h(HI)`

## Ipotesi e limiti

- Vedi i limiti di `heat_index.md`.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- [NWS/WPC, equazione dell'Heat Index](https://www.wpc.ncep.noaa.gov/html/heatindex_equation.shtml); [Rothfusz 1990, NWS SR 90-23](https://www.weather.gov/media/ffc/ta_htindx.PDF)
