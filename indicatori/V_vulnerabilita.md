# V_vulnerabilita: Vulnerabilita V

| Campo | Valore |
|---|---|
| Nome nel codice | `V_vulnerabilita` |
| Categoria | rischio |
| Unita | adimensionale 0-1 |
| Modulo e funzione | edh_risk_norm.py, `ev_scores` |
| Variabili di ingresso | anziani_pct, impermeabilizzazione_pct, verde_pct |

## Definizione

Vulnerabilita per zona da anziani, impermeabilizzazione e verde.

## Procedura di calcolo

1. anziani_pct (0-40, massimo segnaposto), impermeabilizzazione_pct (0-100), verde_pct (0-100, direzione inversa: 1 - z).
2. Pesi 0.35 / 0.35 / 0.30.
3. `V_n` = numero di componenti usate.

Formula sintetica: `V = sum w_k z_k / sum w_k`

## Ipotesi e limiti

- Verde = solo copertura arborea (non i prati).
- Massimo degli anziani (40%) segnaposto.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- (nessun riferimento esterno: definizione interna al progetto)
