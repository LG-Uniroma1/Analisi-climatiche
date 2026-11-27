# ombra_frac: Quota di ombra per zona

| Campo | Valore |
|---|---|
| Nome nel codice | `ombra_frac` |
| Categoria | rischio |
| Unita | frazione 0-1 |
| Modulo e funzione | edh_risk_sun.py, `_shade_fraction` |
| Variabili di ingresso | ombra_pct |

## Definizione

Frazione di ombra usata per la miscela sole/ombra.

## Procedura di calcolo

1. ombra_pct / 100, da colonna delle zone, valore predefinito `shade_default` o `shade_override`.
2. Errore se fuori da [0, 1] o con valori mancanti.

Formula sintetica: `s = ombra_pct / 100`

## Ipotesi e limiti

- Se la colonna manca: tutte le zone con `shade_default` (0 = sole pieno), con avviso.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- (nessun riferimento esterno: definizione interna al progetto)
