# Manuale tecnico

Ultimo aggiornamento: 28/11/2026 (branch `main`; codice al commit `16f0b23`). Repository `LG-Uniroma1/Analisi-climatiche`.

**Livello di verifica.** Tutti i moduli `edh_*.py` e `era5_compare.py` sono stati riletti dal branch `main`. Non sono stati riletti i file `test_*.py`, i notebook diversi da `pipeline_unica_edh.ipynb` e i `LEGGIMI_*.md`. Nessuna esecuzione su dati Earth Data Hub reali: unita, nomi delle variabili e convenzione temporale dei dati restano da verificare. Le procedure di calcolo di ogni indicatore sono nella cartella `indicatori/` (un file per indicatore, indice in `indicatori/INDICE.md`). La verifica scientifica delle formule e in `docs/VERIFICA_SCIENTIFICA.md`; le sezioni "Verifica scientifica" e "Limiti dell'approccio" si aggiungono alle schede con `tools/aggiungi_verifica_schede.py`.

**Avvertenza sulle versioni.** La versione di `edh_climate.py` del branch `main` (SHA `5e239f8`) include le correzioni di `edh_radiation.apply_fixes` (griglia `maps` a 0.044, `plan_request` con `maps_min_cells`, `open_edh` con dataset `standard`). Le verifiche eseguite in precedenza su una copia locale piu vecchia (SHA diverso) vanno ritenute superate: in particolare, nella versione di `main` gli indicatori UTCI di `edh_climate` si chiamano `h_utci_shade_ge*`, non `h_utci_ge*`.

## 1. Architettura

```
EDH (zarr) -> edh_climate.extract -> raw orario
                 |                        |
   compute_indicators (annuale)           |
                 |                        |
   run_analysis -> res {raw_h, raw_f, mask, ind_h, ind_f, delta, table, plan_h, plan_f, gdf, windows}
                 |
   (opz.) edh_risk_sun.compute_sun_indicators (anno per anno) + merge_sun -> ind_h/ind_f, delta, table aggiornati
                 |
   run_risk (edh_risk_norm.compute_risk_abs) -> {"risk": GeoDataFrame, "sensitivity": DataFrame}
                 |
   run_pipeline -> out {zones, climate, risk, env_checks, outdir}
                 |
 Excel | PNG | mappa per cella | grafici CMCC | report Word
```

`out["climate"]` e il dizionario di `E.run_analysis`, con in piu `windows_info` e `extraction_bbox` (da `run_climate`). Dal commit `f10cbf0` non contiene piu `rad_h` e `rad_f`. `out["risk"]` e `None` se `compute_risk_flag=False`. `out["outdir"]` e il percorso restituito da `save_all` (o `None`).

## 2. Convenzioni

- EPSG:4326; dimensioni `latitude`, `longitude` (area) oppure `site` (punti). Rischio e report richiedono estrazione per AREA.
- Finestre predefinite: storico 1995-2014, futuro 2030-2049, scenario SSP3-7.0. Copertura: historical 1990-2014, SSP3-7.0 2015-2049 (`edh_windows_ranges.COVERAGE`).
- Tempo UTC; `edh_contract.STAMP = "end"`: **assunto, non verificato**. I giorni degli indicatori giornalieri sono giorni UTC.
- Media d'area pesata cos(lat) (`E.area_mean`).
- Statistiche degli indicatori annuali: minimo, massimo, mediana, media tra gli anni; per le variabili orarie sui valori orari. Differenza = futuro - storico.

## 3. `edh_climate.py` (nucleo)

- **Dati:** `open_edh`, `list_variables`, `plan_request`, `extract(experiment, gdf, variables, start, end, mode, token, cache_dir, ds, max_gb, land_only)` -> `(raw, mask, plan)`, `select_region`, `standardize`; costanti `RES_DEG`, `EXPERIMENTS`, `PERIODS`, `THR`.
- **Geometrie:** `geom_from_point/points/bbox/file/upload/leafmap`, `draw_map`, `zones_from_file`, `is_points`.
- **Derivate e comfort:** `derive`, `rh_from_dewpoint`, `heat_index_nws`, `humidex`, `wet_bulb_stull`, `apparent_temperature`, `wbgt_shade`, `utci_shade`, `utci_class_hours`, `compute_bio`.
- **Indicatori:** `compute_indicators(raw, thr, with_utci, tr)`, `indicators_year`, `run_stats`, `window_mean`, `summary_table`.
- **Analisi:** `run_analysis(...)`, `delta_grid_gdf`, `save_outputs`.
- **Grafici/mappe:** `plot_monthly_comparison`, `plot_annual`, `plot_hour_month_heatmap`, `plot_duration_curve`, `plot_windrose`, `plot_delta_bars`, `grid_gdf`, `make_map`.
- **Rischio (versione relativa):** `compute_risk(hazard="caldo")`, `sensitivity`, `risk_index`, `prepare_hazard_tables`, `hazard_to_zones`, `plot_risk_ranking`, `make_risk_map`, `save_risk`; `HAZARD_CFG`, `EV_CFG`, `RISK_CLASSES`.

## 4. Pipeline e contratto

**`edh_pipeline.py`:**

| Funzione | Note |
|---|---|
| `check_environment()` | confronta le costanti dei moduli con `edh_contract` |
| `prepare_zones(zones_or_point, id_col="name", buffer_km=1.0, need_ev=False, ev_cols=None)` | GeoDataFrame, file o `(lat, lon)` |
| `enrich_zones_socio(...)` | demografia, raster, funzioni sensibili |
| `calibrate_hazard(table, ahp_matrix, names, weights, lo_q, hi_q, overrides, min_n, sat_flag, red_thr)` | `edh_risk_calibration` |
| `_attach_radiation(res, bbox, windows, ..., with_utci, offset_min, svf_shade)` | dal `f10cbf0`: `R.extract_standard` + `S.compute_sun_indicators` (anno per anno, errore se i dati validi sono < 99%) + `S.merge_sun` (join esatto). Ricalcola `delta` e `table` |
| `run_climate(zones, hist_window, fut_window, variables, mode, token, cache_dir, with_utci, with_radiation, offset_min, svf_shade, thr, land_only, max_gb, pad_cells=1, ds_hist, ds_fut, ds_std_hist, ds_std_fut, today)` | dal `16f0b23`: con `with_utci=True` senza radiazione `edh_climate` calcola l'UTCI all'ombra (Tmr = T: `h_utci_shade_ge*`, `utci_h_<classe>`); con `with_radiation=True` passa `with_utci=False` a `edh_climate` e l'UTCI e calcolato solo con la Tmr da radiazione (`h_utci_sun_*`, `h_utci_shade_tmr_*`), per non calcolarlo due volte |
| `run_risk(zones, res, hazard="caldo_sole", ...)` | `edh_risk_norm.compute_risk_abs` + `sensitivity_abs` |
| `run_era5_validation(...)` | `era5_compare.run_era5_comparison` |
| `run_epw(raw_site, rad_site, site, outdir, selection="typical"\|"extreme", ...)` | EPW + JSON QA + `.sources.csv` |
| `save_all`, `run_pipeline(...)` | `compute_risk_flag=True` per default: richiede colonne E/V, nel notebook e `False` |

**`edh_contract.py`:** `CONTRACT_VERSION="1.0"`, `COMBINED_KEYS = {h_utci_ge32, h_utci_ge38, h_wbgt_ge28, h_wbgt_ge31}` (vietate come indicatori grezzi), `check_zones`, `extraction_bbox`, `check_extraction`, `check_indicators`, `check_res`, `weather_frame`, `verify_against_modules`, `manifest`.

## 5. Moduli di dominio

- **`edh_socio.py`:** `point_zone(s)`, `municipality_zone`, `aggregate_counts`, `zone_demography`, `raster_zonal_mean`, `points_from_table`, `merge_sensitive`, `sensitive_counts`, `build_zone_table`, `ev_cfg_for`.
- **`edh_radiation.py`:** `extract_standard`, `era5_radiation_raw`, `to_fine_grid`, `radiation_fields`, `solar_geometry`, `cos_zenith`, `check_solar_timing`, `split_direct_diffuse`, `mean_radiant_temperature`, `globe_temperature`, `wbgt_outdoor_approx`, `add_sun_indices`, `sun_indicators`, `validate_tmr_decomposition`, `correct_radiation`, `sun_dataset`. All'import chiama `apply_fixes()` (gia incorporato in `edh_climate` di `main`, quindi idempotente).
- **`edh_risk_sun.py`:** `SUN_HOURS_THR` (utci_sun 32/38, utci_shade_tmr 32/38, wbgt_sun 28/31, tmr_sun 60/70), `BLEND_PAIRS`, `HAZARD_SUN_CFG`, `needed_indicators`, `compute_sun_indicators`, `merge_sun`, `run_sun_analysis`, `blend_tables`, `compute_risk_sun`, `shade_scenarios`, `sensitivity_sun`.
- **`edh_risk_norm.py` (rischio della pipeline):** `EV_SPEC`, `make_windows`, `attach_density`, `norm_component`, `ev_scores`, `compute_risk_abs`, `shade_scenarios_abs`, `sensitivity_abs`.
- **`edh_windows_ranges.py`:** `COVERAGE`, `STRUCTURAL_MAX`, `RANGE_SPEC`, `PROVISIONAL_HEAT_WEIGHTS`, `validate_window`, `check_complete_years`, `daylight_hours`, `structural_max`, `resolve_ranges`, `heat_cfg`.
- **`edh_risk_calibration.py`:** `quantile_ranges`, `ahp_weights`, `hazard_score`, `calibrate_cfg`, `saturation_report`, `redundancy`.
- **`era5_compare.py`:** `open_era5`, `era5_raw`, `reduce_fields`, `diagnostics`, `indicator_bias`, `qdm`, `correct_raw`, `split_sample_validation`, `run_era5_comparison`.
- **`edh_weather_years.py`:** `Site`, `normalize_time`, `from_mapping`, `validate`, `complete_years`, `typical_year`, `extreme_year`, `export_epw`. **`edh_tmy_sandia.py`:** `typical_year_sandia`, `smooth_junctions`, `check_epw` (non collegato a `run_epw`).

## 6. Esportazione

- **`edh_excel.py`:** `export_excel(out, path, include_annual, include_hourly, include_cells, ...)`.
- **`edh_export.py`:** `export_images(out, outdir, indicators, fmt, dpi, basemap, html, max_indicators, basemap_source, n_series)`; sfondo `Esri.WorldImagery` (contextily, internet).
- **`edh_map_button.py`:** `add_screenshot_button`, `save_map_html_button` (plugin da unpkg, non provato in un browser).
- **`edh_gridmap.py`:** `cell_stats`, `cell_stats_tables`, `export_cell_stats`, `make_stat_map_html`, `save_stat_map` (max 3000 celle).
- **`edh_cmcc.py`:** `build_series`, `run_cmcc` (PNG 300 dpi + SVG + CSV italiano).
- **`edh_report.py` / `edh_report_vars.py`:** `build_report(out, path, location, figures, images_dir, screens, basemap, basemap_source, png_dir, ...)`.

## 7. Compatibilita col flusso (letta sul codice di `main`)

| Punto | Esito |
|---|---|
| Chiavi di `out["climate"]` usate da Excel, gridmap, export, report | Coerenti |
| Colonne di rischio e sensibilita (`zone_id`, `R_storico`, `R_futuro`, `dR`, `classe_*`, `R_p5`, `R_p95`) | Coerenti con report, export, `E.plot_risk_ranking` |
| Prefissi dei PNG di `edh_cmcc` e chiavi di `build_series` | Coerenti |
| Chiamate della pipeline verso `edh_radiation`, `era5_compare`, `edh_socio`, `edh_risk_calibration`, `edh_weather_years` | Firme coerenti |
| Indicatori UTCI di `edh_climate` (`h_utci_shade_ge*`) e COMBINED_KEYS (`h_utci_ge*`) | **Nessun conflitto** nella versione di `main`. La diagnosi precedente di un conflitto era basata su una copia locale obsoleta; il vincolo introdotto in `f10cbf0` e stato rimosso in `16f0b23` |
| `rad_h`/`rad_f` rimossi da `res` (commit `f10cbf0`) | Nessun uso trovato nei moduli letti; il notebook non li usa. Altri notebook non riletti |
| Sezione 10 del notebook | Letta su `main`: estrae con `out["climate"]["extraction_bbox"]`, la stessa area della pipeline |
| Due implementazioni del rischio | `compute_risk` (relativa) e `compute_risk_abs` (assoluta, usata dalla pipeline): non intercambiabili |

## 8. Procedura degli indicatori

Ogni indicatore e descritto in `indicatori/<nome>.md` con definizione, procedura, formula, ipotesi e riferimenti. Punti da non perdere:

- `CDD` e *Cooling Degree Days* (base 24 degC); la sequenza massima di giorni asciutti ETCCDI e `cdd_dry`.
- `prcptot` somma tutti i giorni, non solo i giorni umidi come l'ETCCDI.
- `heatwave_*` usa la soglia fissa Tmax > 35 degC per almeno 3 giorni; `heatwave_maxlen` include anche sequenze piu corte di 3 giorni.
- I conteggi giornalieri usano giorni UTC e le sequenze non attraversano il 31 dicembre.
- Con `with_utci=True` senza radiazione `edh_climate` produce `h_utci_shade_ge32/38/46` e `utci_h_<classe>` (Tmr = T, senza sole). Con la radiazione gli indicatori UTCI sono solo quelli con la Tmr da radiazione.
- Esito della verifica scientifica di ogni formula e limiti: `docs/VERIFICA_SCIENTIFICA.md`.

## 9. Limiti noti

- Dati reali non validati: nomi, unita, passo temporale e convenzione UTC fine intervallo.
- Un solo modello e scenario; griglia di circa 5 km; la radiazione `standard` ha risoluzione di circa 0.35-0.44 gradi, interpolata.
- Pesi, soglie e range del rischio sono segnaposto da tarare.
- WBGT e UTCI al sole sono approssimazioni; l'ombra e un fattore di vista del cielo uniforme (`svf_shade=0.5`), con `refl` e `lu` non ridotti all'ombra (probabile sovrastima di Tmr all'ombra, non quantificata).
- Non esiste un controllo delle ore fuori dal dominio UTCI (Tmr - T tra -30 e +70 K): `pythermalcomfort` e chiamato con `limit_inputs=False`.
- Massimi e minimi giornalieri da valori orari istantanei e giorni UTC: bias non quantificato sui conteggi sopra soglia.
- Sfondo satellitare, pulsante PNG, mappa con selettore e apertura del Word non provati.
