# h_utci_ge38: Ore con UTCI >= 38 degC (miscela sole/ombra)

| Campo | Valore |
|---|---|
| Nome nel codice | `h_utci_ge38` |
| Categoria | chiave di rischio (derivata) |
| Unita | ore/anno |
| Modulo e funzione | edh_risk_sun.py `blend_tables` |
| Variabili di ingresso | h_utci_sun_ge38, h_utci_shade_tmr_ge38 |

## Definizione

Combinazione lineare per zona delle ore al sole (`h_utci_sun_ge38`) e all'ombra (`h_utci_shade_tmr_ge38`) in base alla quota di ombra `ombra_pct`.

## Procedura di calcolo

1. Le due tabelle per zona sono medie pesate per area della finestra storica o futura.
2. s = ombra_pct / 100 (default `shade_default`, 0 se manca).
3. valore = (1 - s) x h_utci_sun_ge38 + s x h_utci_shade_tmr_ge38.

Formula sintetica: `h_utci_ge38 = (1 - s) * h_utci_sun_ge38 + s * h_utci_shade_tmr_ge38`

## Ipotesi e limiti

- **Non e una media fisica**: e una miscela lineare, non un modello di ombreggiamento.
- Chiave **vietata** come indicatore grezzo in `edh_contract.COMBINED_KEYS`: esiste solo nelle tabelle di rischio.
- Se manca uno dei due indicatori la chiave e esclusa e i pesi sono rinormalizzati (avviso).
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- (nessun riferimento esterno: definizione interna al progetto)
