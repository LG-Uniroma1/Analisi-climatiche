# h_heat_index_ge39: Ore con Heat Index >= 39 degC

| Campo | Valore |
|---|---|
| Nome nel codice | `h_heat_index_ge39` |
| Categoria | annuale |
| Unita | ore/anno |
| Modulo e funzione | edh_climate.py, `indicators_year` |
| Variabili di ingresso | t2m, d2m |

## Definizione

Numero di ore dell'anno con heat_index >= 39.

## Procedura di calcolo

1. heat_index oraria (vedi file `heat_index.md`).
2. Conteggio delle ore con heat_index >= 39 (disuguaglianza **non stretta**).
3. Soglie in `THR['hours']['heat_index']`.

Formula sintetica: `ore = sum_h [ heat_index >= 39 ]`

## Ipotesi e limiti

- Soglie di convenzione del progetto (32 e 39 degC): non verificate rispetto alle categorie NWS.
- Vedi i limiti di `heat_index.md`.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- [NWS/WPC, equazione dell'Heat Index](https://www.wpc.ncep.noaa.gov/html/heatindex_equation.shtml); [Rothfusz 1990, NWS SR 90-23](https://www.weather.gov/media/ffc/ta_htindx.PDF)
