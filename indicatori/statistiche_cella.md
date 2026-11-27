# statistiche_cella: Statistiche per cella (minimo, massimo, mediana, media)

| Campo | Valore |
|---|---|
| Nome nel codice | `statistiche_cella` |
| Categoria | sintesi |
| Unita | unita dell'indicatore |
| Modulo e funzione | edh_gridmap.py, `cell_stats` |
| Variabili di ingresso | ind_h, ind_f, raw_h, raw_f |

## Definizione

Statistiche per cella tra gli anni di ciascun periodo (indicatori annuali) o sui valori orari (t2m_c, rh, wind10, pr_mm_h).

## Procedura di calcolo

1. Per ogni cella e periodo: min, max, mediana, media sugli anni (annuali) o sulle ore (orarie).
2. Differenza = futuro - storico per ciascuna statistica.

Formula sintetica: `stat in {min, max, median, mean}`

## Ipotesi e limiti

- Mappa con selettore: massimo 3000 celle, solo per input ad area.
- Non provata in un browser reale.
- Non validato su dati Earth Data Hub reali; verificato solo con dati sintetici. Copertura dei test per questo indicatore non verificata (file `test_*.py` non riletti).

## Riferimenti

- (nessun riferimento esterno: definizione interna al progetto)
