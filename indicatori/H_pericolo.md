# H_pericolo: Pericolo H (storico e futuro)

| Campo | Valore |
|---|---|
| Nome nel codice | `H_pericolo` |
| Categoria | rischio |
| Unita | adimensionale 0-1 |
| Modulo e funzione | edh_risk_norm.py, `compute_risk_abs` (usa `edh_climate._hazard_score`) |
| Variabili di ingresso | ind_h, ind_f, zone |

## Definizione

Punteggio di pericolo per zona, media pesata di indicatori normalizzati su range fissi.

## Procedura di calcolo

1. Indicatori annuali mediati sulla finestra (storica o futura) e portati alle zone con media pesata per area (`hazard_to_zones`).
2. Chiavi combinate sole/ombra con `blend_tables`.
3. Per indicatore: (x - lo) / (hi - lo) con minimo 0 e senza massimo a 1 (prolungamento lineare oltre il limite alto, tetto tecnico `PERICOLO_CAP` = 3,0; con `PERICOLO_OLTRE_SATURAZIONE = False` troncato a 1); pesi rinormalizzati sugli indicatori disponibili.
4. H = somma dei punteggi pesati.

Formula sintetica: `H = sum_k w_k min(c, max(0, (x_k - lo_k) / (hi_k - lo_k)))`, c = 3,0 (o 1 con scala spenta)

## Ipotesi e limiti

- Range e pesi di `HAZARD_SUN_CFG` sono **segnaposto non calibrati**.
- Indicatori mancanti esclusi con avviso: `risk.attrs['hazard_used']`, `['hazard_missing']`.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- (nessun riferimento esterno: definizione interna al progetto)
