# dR: Variazione del rischio dR

| Campo | Valore |
|---|---|
| Nome nel codice | `dR` |
| Categoria | rischio |
| Unita | adimensionale |
| Modulo e funzione | edh_risk_norm.py |
| Variabili di ingresso | R_storico, R_futuro |

## Definizione

Differenza R futuro - R storico per zona.

## Procedura di calcolo

1. dR = R_futuro - R_storico.

Formula sintetica: `dR = R_f - R_s`

## Ipotesi e limiti

- Cambia solo H tra i due periodi: E e V sono costanti nel tempo.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- (nessun riferimento esterno: definizione interna al progetto)
