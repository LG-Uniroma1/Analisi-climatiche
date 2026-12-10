# Verifica di compatibilita dei moduli con il flusso (aggiornata)

> Nota del 10/12/2026: documento storico. Le funzioni del rischio a pericolo unico citate qui (`compute_risk`, `sensitivity`, `compute_risk_abs`, `sensitivity_abs`, `shade_scenarios_abs`, `compute_risk_sun`, `sensitivity_sun`, `HAZARD_SUN_CFG`, `hazard_cfg`, `run_risk`) sono state rimosse il 10/12/2026 (`docs/PULIZIA_REPOSITORY.md`); il rischio è `edh_rischio_sottoindici` (`run_risk_multi`) e i range si calibrano con `edh_calibra_sottoindici`.

Data: 28/11/2026. Letti dal branch `main`: tutti i moduli `edh_*.py` e `era5_compare.py`. Non letti: `test_*.py`, notebook diversi da `pipeline_unica_edh.ipynb`.

## Rettifica

La prima versione di questo documento segnalava un "problema 1": `with_utci=True` avrebbe prodotto `h_utci_ge32/38`, vietati da `edh_contract.COMBINED_KEYS`, facendo fallire `check_res`. **La segnalazione era errata.** Era basata su una copia locale di `edh_climate.py` (SHA `8bd6f0a`, 37030 byte) diversa dal file di `main` (SHA `5e239f8`, 37558 byte). Nel file di `main` `indicators_year` usa il prefisso `utci_shade`: gli indicatori sono `h_utci_shade_ge32/38/46`, che non confliggono con il contratto.

La correzione applicata nel commit `f10cbf0` per quel problema (guard su `with_utci`, `with_utci=False` a `edh_climate`) era quindi inutile. E stata corretta nel commit `16f0b23`: senza radiazione `with_utci=True` calcola l'UTCI all'ombra di `edh_climate`; con radiazione l'UTCI e calcolato solo con la Tmr da radiazione. Il calcolo annuale degli indicatori con il sole e stato mantenuto.

## Esito per modulo

| Modulo | Esito |
|---|---|
| `edh_climate.py` | Coerente; contiene gia le correzioni di `edh_radiation.apply_fixes` |
| `edh_contract.py` | Coerente; `COMBINED_KEYS` non confligge con gli indicatori di `main` |
| `edh_pipeline.py` | Firme coerenti con tutti i moduli chiamati |
| `edh_radiation.py`, `edh_risk_sun.py` | Coerenti; nomi `h_<v>_ge<soglia>` compatibili con `BLEND_PAIRS` |
| `edh_socio.py`, `edh_risk_norm.py`, `edh_risk_calibration.py`, `edh_windows_ranges.py` | Coerenti |
| `era5_compare.py`, `edh_weather_years.py`, `edh_tmy_sandia.py` | Coerenti; `typical_year_sandia` non raggiungibile da `run_epw` |
| `edh_excel.py`, `edh_export.py`, `edh_map_button.py`, `edh_cmcc.py`, `edh_gridmap.py`, `edh_report*.py` | Coerenti tra loro e con le chiavi di `out["climate"]` e di `out["risk"]` |

## Altre osservazioni

1. Con `with_radiation=True` il UTCI di `edh_climate` (Tmr = T) e ridondante rispetto a quello con Tmr da radiazione: la pipeline non lo calcola due volte.
2. Due implementazioni del rischio, non intercambiabili.
3. Senza `hazard_cfg` il rischio usa range segnaposto di `edh_risk_sun` con avviso; per range taratati usare `calibrate_hazard` o `edh_windows_ranges.heat_cfg`.
