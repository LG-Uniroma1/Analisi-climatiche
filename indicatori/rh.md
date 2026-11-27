# rh: Umidita relativa

| Campo | Valore |
|---|---|
| Nome nel codice | `rh` |
| Categoria | orario derivato |
| Unita | % |
| Modulo e funzione | edh_climate.py, `rh_from_dewpoint` |
| Variabili di ingresso | t2m, d2m |

## Definizione

Umidita relativa da temperatura e punto di rugiada a 2 m.

## Procedura di calcolo

1. T = t2m - 273.15; Td = d2m - 273.15, limitata a Td <= T.
2. es(x) = 6.112 exp(17.62 x / (243.12 + x)).
3. RH = 100 es(Td) / es(T), limitata a [0, 100].

Formula sintetica: `RH = 100 * es(Td) / es(T)`

## Ipotesi e limiti

- Formula di Magnus con coefficienti 17.62 / 243.12.
- Pressione non usata.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- (nessun riferimento esterno: definizione interna al progetto)
