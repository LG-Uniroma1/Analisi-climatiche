# apparent_t: Temperatura apparente (Steadman/BoM, all'ombra)

| Campo | Valore |
|---|---|
| Nome nel codice | `apparent_t` |
| Categoria | orario derivato |
| Unita | degC |
| Modulo e funzione | edh_climate.py, `apparent_temperature` |
| Variabili di ingresso | t2m, d2m, u10, v10 |

## Definizione

Temperatura apparente con effetto di umidita e vento.

## Procedura di calcolo

1. e = RH/100 x 6.105 exp(17.27 T / (237.7 + T)).
2. AT = T + 0.33 e - 0.70 ws - 4.00.

Formula sintetica: `AT = T + 0.33 e - 0.70 ws - 4.00`

## Ipotesi e limiti

- Versione all'ombra: nessun termine di radiazione.
- Usa il vento a 10 m come variabile ws.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- (nessun riferimento esterno: definizione interna al progetto)
