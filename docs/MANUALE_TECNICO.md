# Manuale tecnico

Ultimo aggiornamento: 29/11/2026 (branch `main`, codice fino al commit `dfbfb4f`). Repository `LG-Uniroma1/Analisi-climatiche`. Le fasi 1 (funzioni sensibili) e 2 (ombreggiamento da edifici) e la provenienza nel report sono descritte nelle sezioni 5, 6, 7, 10 e 11. L'elenco dei commit e in `docs/STATO_AVANZAMENTO.md`; le formule sono in `docs/FORMULE.md`.

**Livello di verifica.** I moduli `edh_*.py` e `era5_compare.py` descritti nelle sezioni 1-4, 6 (tranne le parti sulla provenienza) e 8-9 sono stati riletti dal branch `main` nelle sessioni precedenti. Riletti il 28/11/2026: `edh_aoi.py`, `edh_open_data.py`, `edh_socio.py`, `edh_facilities.py`, `edh_soil.py`, `edh_risk_norm.py`, `edh_pipeline.py`, `edh_contract.py`, `edh_report.py`, `edh_report_methods.py`, `edh_report_sections.py`, `edh_report_vars.py`; del notebook `pipeline_unica_edh.ipynb` e stata letta solo la prima parte (fino alla sezione 5d: la lettura tramite connettore e troncata, il file e di circa 45 KB). Dei file di test sono stati riletti `test_notebook.py`, `test_report.py` e `test_report_sections.py`. NON riletti e quindi non descritti nel dettaglio: `edh_autodata.py`, `edh_istat.py`, `edh_calibrate_range.py`, `edh_maplegend.py` (di questi si conosce solo cio che dice il notebook), i notebook `mappe_climatiche_edh.ipynb`, `anni_climatici_epw_edh.ipynb`, `era5_confronto_edh.ipynb`, `radiazione_tmr_edh.ipynb`, i `LEGGIMI_*.md` e i `report_0*.md` nella radice. Nessuna esecuzione su dati Earth Data Hub reali: unita, nomi delle variabili e convenzione temporale dei dati restano da verificare. Le procedure di calcolo di ogni indicatore sono nella cartella `indicatori/` (un file per indicatore, indice in `indicatori/INDICE.md`). La verifica scientifica delle formule e in `docs/VERIFICA_SCIENTIFICA.md`; le sezioni "Verifica scientifica" e "Limiti dell'approccio" si aggiungono alle schede con `tools/aggiungi_verifica_schede.py`.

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
zone: demografia e raster (edh_istat, edh_soil, edh_autodata, edh_open_data, edh_socio)
      + funzioni sensibili (edh_facilities: elenchi ufficiali; OSM come ripiego)
      + ombra_pct (opz., edh_shadow.compute_shade -> attach_to_zones)
                 |
   run_risk (edh_risk_norm.compute_risk_abs) -> {"risk": GeoDataFrame, "sensitivity": DataFrame}
                 |
   run_pipeline -> out {zones, climate, risk, env_checks, outdir}
                 |
 Excel | PNG | mappa per cella | grafici CMCC | report Word (con provenienza di ombra_pct e funzioni sensibili)
```

`out["climate"]` e il dizionario di `E.run_analysis`, con in piu `windows_info` e `extraction_bbox` (da `run_climate`). Dal commit `f10cbf0` non contiene piu `rad_h` e `rad_f`. `out["risk"]` e `None` se `compute_risk_flag=False`. `out["outdir"]` e il percorso restituito da `save_all` (o `None`). `out["zones"]` e la copia delle zone preparata da `prepare_zones`: `build_report` legge da li la provenienza di `ombra_pct` e delle funzioni sensibili (sezione 6).

## 2. Convenzioni

- EPSG:4326; dimensioni `latitude`, `longitude` (area) oppure `site` (punti). Rischio e report richiedono estrazione per AREA.
- Finestre predefinite: storico 1995-2014, futuro 2030-2049, scenario SSP3-7.0. Copertura: historical 1990-2014, SSP3-7.0 2015-2049 (`edh_windows_ranges.COVERAGE`).
- Tempo UTC; `edh_contract.STAMP = "end"`: **assunto, non verificato**. I giorni degli indicatori giornalieri sono giorni UTC.
- Media d'area pesata cos(lat) (`E.area_mean`).
- Statistiche degli indicatori annuali: minimo, massimo, mediana, media tra gli anni; per le variabili orarie sui valori orari. Differenza = futuro - storico.
- `ombra_pct` e una percentuale 0-100 (colonna delle zone); `edh_contract.EV_COLUMNS` la accetta in [0, 100].
- Metadati sulle zone (`zones.attrs`): `ombreggiamento` (edh_shadow), `sensitive_report` (conteggi per fonte da `enrich_zones_socio`), `fonti_dati_aperti` (edh_open_data), `funzioni_sensibili_stato` (stato per fonte ufficiale). Sopravvivono a `copy`, `to_crs`, `set_index`, non a `merge` (eccezione: `edh_soil.attach_to_table` li ricopia).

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
| `prepare_zones(zones_or_point, id_col="name", buffer_km=1.0, need_ev=False, ev_cols=None)` | GeoDataFrame, file o `(lat, lon)`; per un GeoDataFrame fa `copy`, `to_crs`, `ensure_zone_id` |
| `enrich_zones_socio(...)` | demografia, raster, funzioni sensibili (`sensitive_official`, `sensitive_osm`, `dedupe_m`, `category_weights`); salva in `tbl.attrs["sensitive_report"]` i conteggi per fonte |
| `calibrate_hazard(table, ahp_matrix, names, weights, lo_q, hi_q, overrides, min_n, sat_flag, red_thr)` | `edh_risk_calibration` |
| `_attach_radiation(res, bbox, windows, ..., with_utci, offset_min, svf_shade)` | dal `f10cbf0`: `R.extract_standard` + `S.compute_sun_indicators` (anno per anno, errore se i dati validi sono < 99%) + `S.merge_sun` (join esatto). Ricalcola `delta` e `table` |
| `run_climate(zones, hist_window, fut_window, variables, mode, token, cache_dir, with_utci, with_radiation, offset_min, svf_shade, thr, land_only, max_gb, pad_cells=1, ds_hist, ds_fut, ds_std_hist, ds_std_fut, today)` | dal `16f0b23`: con `with_utci=True` senza radiazione `edh_climate` calcola l'UTCI all'ombra (Tmr = T: `h_utci_shade_ge*`, `utci_h_<classe>`); con `with_radiation=True` passa `with_utci=False` a `edh_climate` e l'UTCI e calcolato solo con la Tmr da radiazione (`h_utci_sun_*`, `h_utci_shade_tmr_*`), per non calcolarlo due volte |
| `run_risk(zones, res, hazard="caldo_sole", shade_col="ombra_pct", shade_default=0.0, shade_override=None, ...)` | `edh_risk_norm.compute_risk_abs` + `sensitivity_abs`; `shade_col` e la colonna di `ombra_pct` |
| `run_era5_validation(...)` | `era5_compare.run_era5_comparison` |
| `run_epw(raw_site, rad_site, site, outdir, selection="typical"\|"extreme", ...)` | EPW + JSON QA + `.sources.csv` |
| `save_all`, `run_pipeline(...)` | `compute_risk_flag=True` per default: richiede colonne E/V, nel notebook e `False` |

**`edh_contract.py`:** `CONTRACT_VERSION="1.0"`, `COMBINED_KEYS = {h_utci_ge32, h_utci_ge38, h_wbgt_ge28, h_wbgt_ge31}` (vietate come indicatori grezzi), `EV_COLUMNS` (inclusa `ombra_pct`), `check_zones` (controlla solo le colonne richieste con `ev_cols` o `need_ev`: le colonne in piu non danno errore), `extraction_bbox`, `check_extraction`, `check_indicators`, `check_res`, `weather_frame`, `verify_against_modules`, `manifest`.

## 5. Moduli di dominio

- **`edh_aoi.py`:** selezione dell'area: `geocode(query, user_agent, cache_dir, ...)` (Nominatim: 1 richiesta al secondo, User-Agent con contatto reale, cache), `check_user_agent`, `point_from_address`, `zones_from_geojson`, `to_zones_input`, `describe_aoi`, `AoiPicker` (mappa ipyleaflet, il punto meno collaudato).
- **`edh_open_data.py`:** dati aperti per E/V da file scaricati a mano: `download_file`, `extract_zip`, `read_sections`, `read_table`, `list_columns`, `join_census` (colonne ISTAT indicate dall'utente, nessun nome assunto), `load_raster`, `osm_query`, `parse_overpass`, `osm_fetch` (Overpass, riprova su 429/502/503/504), `enrich_zones_open(..., use_osm, sensitive_official, ...)`; `SENSITIVE_TAGS` (scuola, ospedale, struttura_anziani). Dal commit `399c70a` `enrich_zones_open` copia `sensitive_official.attrs["stato_fonti"]` in `zones.attrs["funzioni_sensibili_stato"]`. Un risultato OSM vuoto non prova l'assenza di strutture.
- **`edh_istat.py`, `edh_soil.py`, `edh_autodata.py` (recupero automatico dei dati aperti):** secondo il notebook (sezione 5b) `fetch_istat(zones, cache_dir)` restituisce `census`, `status`, `location`; `fetch_soil(zones, cache_dir)` restituisce `table`, `soil`, `status`; `fetch_all(zones, impervious, tcd_year, use_cdse)` restituisce `census`, `status`, `enrich_kwargs`. `edh_soil.py` e stato riletto: consumo di suolo 2024 (SNPA/ISPRA) dal servizio ArcGIS di Arpa Piemonte, classi lette dal colore del pixel secondo la legenda del servizio, `fetch_soil_codes`, `zonal_soil`, `fetch_soil`, `attach_to_table(tbl, soil_table, id_col, use_as_impervious)` (crea `impermeabilizzazione_pct` dal consumo permanente solo come proxy, non da HRL Imperviousness, e ricopia gli attrs). `edh_istat.py` ed `edh_autodata.py` non sono stati riletti. Il notebook dichiara una verifica su dati reali (Roma, 28/11/2026) per ISTAT, consumo di suolo e copertura arborea; il valore della copertura arborea non e stato confrontato con una fonte indipendente.
- **`edh_facilities.py` (fase 1):** funzioni sensibili da elenchi ufficiali scaricati dall'utente: `read_table` (CSV, XLSX, ODS), `find_coord_columns`, `to_points` (scarta righe senza coordinate o fuori Italia, scambia lat/lon se invertite), `select_rows`, `geocode_rows` (Nominatim, tetto `max_rows`, posizione approssimata), `clip_to_zones`, `load_official(sources, zones, margin_km)` -> `(GeoDataFrame oppure None, stato per fonte)`, `summarize`; `CATALOGO` (MIM scuole statali e Valle d'Aosta, Ministero della Salute strutture di ricovero). Stato per fonte: `ok`, `vuoto`, `errore` (con `n` per ok e vuoto e `note` per errore e vuoto): una fonte che fallisce non blocca le altre. Dal commit `399c70a` con almeno un punto lo stato e anche in `gdf.attrs["stato_fonti"]`; senza punti il GeoDataFrame e `None` e lo stato resta nella variabile `OFFICIAL_STATUS` del notebook. Nomi delle colonne dei file ufficiali non verificati; nessun file ufficiale reale provato; OSM resta integrazione e Overture non e implementato.
- **`edh_shadow.py` (fase 2):** `ombra_pct` da altezze degli edifici: `sun_position`, `sun_positions`, `shadow_mask`, `make_grid`, `rasterize_polygons`, `zone_labels`, `load_buildings` (CRS: se manca o e incoerente (EPSG:4326 con valori in metri) lo deduce dai valori e avvisa), `heights_from_raster` (richiede rasterio), `compute_shade(zones, buildings | height_raster, res=5, margin_m=200, months=(6,7,8), solar_hours=10-18, min_elev_deg=10, min_height_m=2.5, height_factor=1.0, uncertainty=0.2, ...)`, `attach_to_zones` (scrive `ombra_pct`, `ombra_pct_lo/hi` e `zones.attrs["ombreggiamento"]`); `GBA_INFO`. Altezze da GlobalBuildingAtlas: licenza CC BY-NC 4.0 (non commerciale) per il prodotto GBA.LoD1; i poligoni LoD1 vanno prima generati con `produce_lod1.py` del progetto upstream (non eseguito qui). Non provato con edifici reali ne confrontato con misure indipendenti; il LiDAR non e usato (copertura parziale), quindi `height_factor` resta 1.0.
- **`edh_socio.py`:** `point_zone(s)`, `municipality_zone`, `aggregate_counts`, `zone_demography`, `raster_zonal_mean`, `points_from_table`, `merge_sensitive`, `sensitive_counts`, `build_zone_table`, `ev_cfg_for`.
- **`edh_radiation.py`:** `extract_standard`, `era5_radiation_raw`, `to_fine_grid`, `radiation_fields`, `solar_geometry`, `cos_zenith`, `check_solar_timing`, `split_direct_diffuse`, `mean_radiant_temperature`, `globe_temperature`, `wbgt_outdoor_approx`, `add_sun_indices`, `sun_indicators`, `validate_tmr_decomposition`, `correct_radiation`, `sun_dataset`. All'import chiama `apply_fixes()` (gia incorporato in `edh_climate` di `main`, quindi idempotente).
- **`edh_risk_sun.py`:** `SUN_HOURS_THR` (utci_sun 32/38, utci_shade_tmr 32/38, wbgt_sun 28/31, tmr_sun 60/70), `BLEND_PAIRS`, `HAZARD_SUN_CFG`, `needed_indicators`, `compute_sun_indicators`, `merge_sun`, `run_sun_analysis`, `blend_tables`, `_shade_fraction` (legge `ombra_pct`/100), `compute_risk_sun`, `shade_scenarios`, `sensitivity_sun`.
- **`edh_risk_norm.py` (rischio della pipeline):** `EV_SPEC`, `make_windows`, `attach_density`, `norm_component`, `ev_scores`, `compute_risk_abs`, `shade_scenarios_abs`, `sensitivity_abs`.
- **`edh_windows_ranges.py`:** `COVERAGE`, `STRUCTURAL_MAX`, `RANGE_SPEC`, `PROVISIONAL_HEAT_WEIGHTS`, `validate_window`, `check_complete_years`, `daylight_hours`, `structural_max`, `resolve_ranges`, `heat_cfg`.
- **`edh_risk_calibration.py`:** `quantile_ranges`, `ahp_weights`, `hazard_score`, `calibrate_cfg`, `saturation_report`, `redundancy`. **`edh_calibrate_range.py`:** presente, non riletto.
- **`era5_compare.py`:** `open_era5`, `era5_raw`, `reduce_fields`, `diagnostics`, `indicator_bias`, `qdm`, `correct_raw`, `split_sample_validation`, `run_era5_comparison`.
- **`edh_weather_years.py`:** `Site`, `normalize_time`, `from_mapping`, `validate`, `complete_years`, `typical_year`, `extreme_year`, `export_epw`. **`edh_tmy_sandia.py`:** `typical_year_sandia`, `smooth_junctions`, `check_epw` (non collegato a `run_epw`).

## 6. Esportazione e report

- **`edh_excel.py`:** `export_excel(out, path, include_annual, include_hourly, include_cells, ...)`.
- **`edh_export.py`:** `export_images(out, outdir, indicators, fmt, dpi, basemap, html, max_indicators, basemap_source, n_series)`; sfondo `Esri.WorldImagery` (contextily, internet).
- **`edh_map_button.py`:** `add_screenshot_button`, `save_map_html_button` (plugin da unpkg, non provato in un browser). **`edh_maplegend.py`:** presente, non riletto.
- **`edh_gridmap.py`:** `cell_stats`, `cell_stats_tables`, `export_cell_stats`, `make_stat_map_html`, `save_stat_map` (max 3000 celle).
- **`edh_cmcc.py`:** `build_series`, `run_cmcc` (PNG 300 dpi + SVG + CSV italiano).
- **`edh_report.py`, `edh_report_vars.py`, `edh_report_methods.py`, `edh_report_sections.py`:** `build_report(out, path, location, figures, images_dir, screens, basemap, basemap_source, png_dir, ...)`. `edh_report_methods.py` contiene i testi fissi (formule, riferimenti, limiti); `edh_report_sections.py` le assunzioni per sezione e le appendici.
- **Provenienza di `ombra_pct` e funzioni sensibili nel report:** `build_report` costruisce il contesto con `prov=S.provenance(zones)` (commit `0212616`). `provenance(zones)` legge `zones.attrs["ombreggiamento"]` (da `edh_shadow.attach_to_zones`), `zones.attrs["sensitive_report"]` (da `enrich_zones_socio`) e `zones.attrs["funzioni_sensibili_stato"]` (stato per fonte di `load_official`). Il testo distingue tre casi per l'ombra: calcolata dagli edifici (fonte, licenza, ipotesi, limiti; avviso se la licenza e non commerciale), colonna presente senza metadati (origine non dichiarabile), colonna assente (rischio con `shade_default`, cioe tutto al sole). Per le funzioni sensibili riporta i conteggi ufficiale/OSM/duplicati e lo stato per fonte: `ok` e `vuoto` con il numero di strutture, `errore` con la nota e senza conteggio (commit `dfbfb4f`). Compare nelle assunzioni delle sezioni sugli indici composti e sul rischio, in una tabella di provenienza dopo la copertura e nei limiti. **Stato:** pubblicato; i test nuovi (`test_report_sections.py`, `test_report_provenienza.py`, `test_status_fonti.py`) non sono ancora stati eseguiti sui moduli veri (sezione 10).

## 7. Compatibilita col flusso (letta sul codice di `main`)

| Punto | Esito |
|---|---|
| Chiavi di `out["climate"]` usate da Excel, gridmap, export, report | Coerenti |
| Colonne di rischio e sensibilita (`zone_id`, `R_storico`, `R_futuro`, `dR`, `classe_*`, `R_p5`, `R_p95`) | Coerenti con report, export, `E.plot_risk_ranking` |
| Prefissi dei PNG di `edh_cmcc` e chiavi di `build_series` | Coerenti |
| Chiamate della pipeline verso `edh_radiation`, `era5_compare`, `edh_socio`, `edh_risk_calibration`, `edh_weather_years` | Firme coerenti |
| Indicatori UTCI di `edh_climate` (`h_utci_shade_ge*`) e COMBINED_KEYS (`h_utci_ge*`) | **Nessun conflitto** nella versione di `main`. La diagnosi precedente di un conflitto era basata su una copia locale obsoleta; il vincolo introdotto in `f10cbf0` e stato rimosso in `16f0b23` |
| `rad_h`/`rad_f` rimossi da `res` (commit `f10cbf0`) | Nessun uso trovato nei moduli letti; il notebook non li usa. Altri notebook non riletti |
| Sezione 10 del notebook | Letta in una sessione precedente su `main`: estrae con `out["climate"]["extraction_bbox"]`, la stessa area della pipeline; in questa sessione quella parte del notebook non e stata riletta |
| Due implementazioni del rischio | `compute_risk` (relativa) e `compute_risk_abs` (assoluta, usata dalla pipeline): non intercambiabili |
| `ombra_pct` verso il rischio | `compute_risk_abs` chiama `S._shade_fraction(zones, shade_col, shade_default, shade_override)`; con `edh_shadow.attach_to_zones` la colonna ha il nome atteso (`ombra_pct`, 0-100). Un valore NaN (zona senza spazio aperto) non e riempito automaticamente |
| Funzioni sensibili verso il rischio | `enrich_zones_open(sensitive_official=...)` -> `enrich_zones_socio` -> `merge_sensitive`: il GeoDataFrame ufficiale deve avere `categoria` e geometria; `load_official` lo produce |
| Stato delle fonti ufficiali verso il report | `load_official` -> `gdf.attrs["stato_fonti"]` -> `enrich_zones_open` -> `zones.attrs["funzioni_sensibili_stato"]` -> `provenance`. Con nessun punto nell'area serve la riga nella cella 5c del notebook (sezione 11) |
| Colonne in piu nelle zone (`ombra_pct_lo/hi`) | `check_zones` non le controlla; `ev_scores` usa solo le colonne di `EV_SPEC` |
| `zones.attrs` fino al report | `copy`, `to_crs`, `set_index` e `reset_index` conservano `attrs`, `merge` no, tranne `edh_soil.attach_to_table` che li ricopia (verificato con pandas 2.2.3 e geopandas 1.1.2 in un ambiente di prova, non in Colab ne dentro `run_pipeline` reale) |

## 8. Procedura degli indicatori

Ogni indicatore e descritto in `indicatori/<nome>.md` con definizione, procedura, formula, ipotesi e riferimenti; le formule sono raccolte in `docs/FORMULE.md`. Punti da non perdere:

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
- WBGT e UTCI al sole sono approssimazioni; l'ombra nei calcoli radiativi e un fattore di vista del cielo uniforme (`svf_shade=0.5`), con `refl` e `lu` non ridotti all'ombra (probabile sovrastima di Tmr all'ombra, non quantificata). `ombra_pct` decide solo quale quota di ore e contata all'ombra, non cambia questo modello.
- Non esiste un controllo delle ore fuori dal dominio UTCI (Tmr - T tra -30 e +70 K): `pythermalcomfort` e chiamato con `limit_inputs=False`.
- Massimi e minimi giornalieri da valori orari istantanei e giorni UTC: bias non quantificato sui conteggi sopra soglia.
- Sfondo satellitare, pulsante PNG, mappa con selettore e apertura del Word non provati.
- **Ombreggiamento (`edh_shadow`):** terreno piano, tetti piatti, nessuna vegetazione, ombra solo su spazio aperto; posizioni del sole rappresentative (giorno 15 di giugno, luglio e agosto, ore solari 10-18), non una serie oraria per anno; altezze stimate con errori anche di piani interi (`ombra_pct_lo/hi` con altezze -20% e +20% mostrano la sensibilita, non un intervallo di confidenza); CRS dedotto dai valori se manca; licenza CC BY-NC 4.0 per GBA.LoD1; nessun confronto con misure indipendenti (il LiDAR e escluso per copertura parziale).
- **Funzioni sensibili:** gli elenchi ufficiali coprono solo una parte delle strutture (per esempio, l'elenco MIM riguarda le scuole statali e la Valle d'Aosta; le paritarie non risultano incluse); OSM e incompleto; la geocodifica degli indirizzi e approssimata; un conteggio zero non prova l'assenza di strutture; con `USE_OSM=False` e nessuna fonte ufficiale le funzioni sensibili non entrano nel rischio.
- **Impermeabilizzazione:** il consumo di suolo permanente 2024 e solo un proxy della sigillatura; la risoluzione nativa del servizio non e verificata e il servizio e di un'agenzia regionale.

## 10. Test

| Elemento | Esito |
|---|---|
| Colab (28/11/2026), clone aggiornato alla fase 2 | `test_shadow.py` + `test_facilities.py`: 26 passati; `test_notebook.py`: 6 passati; suite completa: 196 passati, 0 falliti, 0 saltati (con le versioni di pacchetti di Colab di quel giorno). Questo risultato precede i commit `0212616`, `399c70a`, `dfbfb4f` |
| `pytest -q test_report_sections.py` (28/11/2026, Colab) | 3 passati: era la versione vecchia del file (la versione pubblicata ha 10 test): il clone non era aggiornato. Non conta come verifica della provenienza |
| Test nuovi o modificati, non ancora eseguiti | `test_report_sections.py` (10 test), `test_report_provenienza.py` (3 test, richiede la fixture `out` di `test_report.py`), `test_status_fonti.py` (4 test) |
| `test_notebook.py` | Controllo statico del notebook (celle che compilano, moduli e argomenti esistenti, nessun segreto): non esegue il notebook |
| Lista dei test nella sezione 2 del notebook | Include `test_report_sections.py`, `test_facilities.py`, `test_shadow.py`, `test_aoi.py`, `test_open_data.py`, `test_autodata.py`, `test_istat.py`, `test_soil.py`, `test_calibrate_range.py`, `test_maplegend.py` e altri; NON include `test_report_provenienza.py` e `test_status_fonti.py` |
| Dati reali (edifici, elenchi ufficiali, EDH) | Non provati |

Comando consigliato dopo `git pull`: `pytest -q test_report_sections.py test_report_provenienza.py test_status_fonti.py test_facilities.py test_open_data.py test_report.py`, poi la suite completa.

## 11. Da completare

1. Eseguire in Colab i test della sezione 10 e correggere gli eventuali fallimenti.
2. Notebook: aggiungere `test_report_provenienza.py` e `test_status_fonti.py` alla lista dei test; spostare tutti i test in fondo al notebook (oggi sono nella sezione 2, subito dopo il setup); collegare i moduli non ancora richiamati. L'ultima parte del notebook non e stata letta (lettura troncata), quindi la riscrittura richiede il file completo.
3. Notebook, cella 5c, dopo il blocco `if SOIL["table"] is not None:`: `if OFFICIAL_SOURCES: zones.attrs["funzioni_sensibili_stato"] = OFFICIAL_STATUS` (serve solo quando nessun punto cade nell'area).
4. Prima esecuzione completa del notebook in Colab, con la cella 5d su edifici reali, e controllo che `zones.attrs` arrivi a `build_report` dentro `run_pipeline`.
5. Rileggere i moduli non descritti qui (`edh_autodata.py`, `edh_istat.py`, `edh_calibrate_range.py`, `edh_maplegend.py`) e i quattro notebook secondari.
6. Correggere nel `LEGGIMI_sole_rischio.md` il valore 71,56 (calcolo a mano per il solstizio): il codice al 15 giugno, a latitudine 41,89, da 71,40 gradi.
