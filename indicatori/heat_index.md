# heat_index: Heat Index (NWS)

| Campo | Valore |
|---|---|
| Nome nel codice | `heat_index` |
| Categoria | orario derivato |
| Unita | degC |
| Modulo e funzione | edh_climate.py, `heat_index_nws` |
| Variabili di ingresso | t2m, d2m |

## Definizione

Temperatura apparente NWS da temperatura e umidita relativa.

## Procedura di calcolo

1. T in F.
2. simple = 0.5 (T + 61 + 1.2 (T - 68) + 0.094 RH).
3. Se (simple + T)/2 >= 80 F si usa la regressione di Rothfusz (9 coefficienti).
4. Correzione sottrattiva se RH < 13% e 80 <= T <= 112 F; correzione additiva se RH > 85% e 80 <= T <= 87 F.
5. Risultato riconvertito in degC.

Formula sintetica: `HI = -42.379 + 2.049 T + 10.143 RH - 0.2248 T RH - 6.838e-3 T^2 - 5.482e-2 RH^2 + 1.229e-3 T^2 RH + 8.528e-4 T RH^2 - 1.99e-6 T^2 RH^2 (T in F)`

## Ipotesi e limiti

- Definito per condizioni all'ombra e vento debole; non include radiazione.
- Meno affidabile fuori dal dominio di regressione (T < circa 26.7 degC / 80 F).
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- [NWS/WPC, equazione dell'Heat Index](https://www.wpc.ncep.noaa.gov/html/heatindex_equation.shtml); [Rothfusz 1990, NWS SR 90-23](https://www.weather.gov/media/ffc/ta_htindx.PDF)
