# humidex: Humidex

| Campo | Valore |
|---|---|
| Nome nel codice | `humidex` |
| Categoria | orario derivato |
| Unita | degC |
| Modulo e funzione | edh_climate.py, `humidex` |
| Variabili di ingresso | t2m, d2m |

## Definizione

Indice canadese di disagio da caldo-umido.

## Procedura di calcolo

1. e = 6.11 exp(5417.753 (1/273.16 - 1/(273.15 + Td))).
2. humidex = T + 0.5555 (e - 10).

Formula sintetica: `H = T + (5/9)(e - 10)`

## Ipotesi e limiti

- Non include radiazione ne vento.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- [Humidex, EnergyPlus Engineering Reference](https://bigladdersoftware.com/epx/docs/24-2/engineering-reference/resilience-metrics.html)
