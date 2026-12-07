# prcptot_etccdi: Precipitazione annua nei giorni piovosi (ETCCDI PRCPTOT)

| Campo | Valore |
|---|---|
| Nome nel codice | `prcptot_etccdi` |
| Categoria | annuale |
| Unita | mm/anno |
| Modulo e funzione | edh_climate.py, `prcptot_etccdi` (chiamata da `indicators_year`) |
| Variabili di ingresso | avg_tprate |

## Definizione

Somma annua della precipitazione giornaliera dei soli giorni umidi (RR >= 1 mm), come PRCPTOT ETCCDI.

## Procedura di calcolo

1. pr_mm_h = avg_tprate x 3600; RR giornaliera = somma delle 24 ore (giorno UTC).
2. Per ogni giorno: RR se RR >= 1 mm, altrimenti 0.
3. Somma sull'anno.

Formula sintetica: `prcptot_etccdi = sum_{d: RR_d >= 1 mm} RR_d`

## Ipotesi e limiti

- Soglia fissa `edh_climate.ETCCDI_WET_DAY` = 1 mm (non dipende da `THR['wet_day']`).
- Diverso da `prcptot` del progetto (somma di tutti i giorni): `prcptot_etccdi <= prcptot`.
- Unita e convenzione temporale del flusso da verificare su Earth Data Hub.
- Test con valori calcolati a mano in `test_formule_eurostat.py`; non validato su dati Earth Data Hub reali.

## Riferimenti

- [ETCCDI, definizioni dei 27 indici](https://etccdi.pacificclimate.org/list_27_indices.shtml)
