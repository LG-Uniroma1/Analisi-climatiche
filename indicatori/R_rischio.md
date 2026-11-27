# R_rischio: Rischio R (storico e futuro) e classe

| Campo | Valore |
|---|---|
| Nome nel codice | `R_rischio` |
| Categoria | rischio |
| Unita | adimensionale 0-1; classe qualitativa |
| Modulo e funzione | edh_risk_norm.py; `edh_climate.risk_index` |
| Variabili di ingresso | H, E, V |

## Definizione

Rischio per zona come media geometrica di H, E, V.

## Procedura di calcolo

1. R = (max(H, 0.02) max(E, 0.02) max(V, 0.02))^(1/3) (metodo `geometric`, predefinito; alternative `product`, `sum`).
2. Classe con `pd.cut` su [0, 0.2, 0.4, 0.6, 0.8, 1]: molto basso, basso, medio, alto, molto alto.

Formula sintetica: `R = (H E V)^(1/3)`

## Ipotesi e limiti

- Soglia minima 0.02 per evitare che un fattore nullo annulli R.
- Punteggio ordinale di screening: non e una probabilita ne un danno atteso.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- (nessun riferimento esterno: definizione interna al progetto)
