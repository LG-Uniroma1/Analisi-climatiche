# sensibilita_rischio: Sensibilita Monte Carlo del rischio (R_media, R_p5, R_p95, rank_mediano)

| Campo | Valore |
|---|---|
| Nome nel codice | `sensibilita_rischio` |
| Categoria | rischio |
| Unita | adimensionale |
| Modulo e funzione | edh_risk_norm.py, `sensitivity_abs` |
| Variabili di ingresso | risk.attrs (tabelle, cfg, spec) |

## Definizione

Distribuzione di R futuro rispetto all'incertezza sui pesi.

## Procedura di calcolo

1. n = 500 estrazioni (seed 0): pesi di H e di E/V moltiplicati per lognormali con sigma = 0.4.
2. Normalizzazioni e range fissi.
3. Per zona: media, percentili 5 e 95 di R futuro e rango mediano.

Formula sintetica: `R_k = f(w * lognormale(0, 0.4))`

## Ipotesi e limiti

- Considera solo l'incertezza sui pesi, non sui range ne sui dati climatici.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- (nessun riferimento esterno: definizione interna al progetto)
