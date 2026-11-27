# E_esposizione: Esposizione E

| Campo | Valore |
|---|---|
| Nome nel codice | `E_esposizione` |
| Categoria | rischio |
| Unita | adimensionale 0-1 |
| Modulo e funzione | edh_risk_norm.py, `ev_scores` |
| Variabili di ingresso | densita_ab_km2, funzioni_sensibili |

## Definizione

Esposizione per zona da densita di popolazione e funzioni sensibili.

## Procedura di calcolo

1. Per componente: normalizzazione assoluta (lo, hi fissi) o relativa (min-max tra le zone, solo con almeno 2 zone distinte).
2. E = media pesata dei punteggi disponibili (pesi 0.5 / 0.5).
3. `E_n` = numero di componenti usate.

Formula sintetica: `E = sum w_k z_k / sum w_k`

## Ipotesi e limiti

- Massimo segnaposto della densita (10000 ab/km2) non verificato.
- Con una sola zona le componenti relative non sono calcolabili.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- (nessun riferimento esterno: definizione interna al progetto)
