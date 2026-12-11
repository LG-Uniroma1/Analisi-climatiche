# Verifiche completate e funzioni candidate alla rimozione

> Nota del 10/12/2026: documento storico. Le funzioni del rischio a pericolo unico citate qui (`compute_risk`, `sensitivity`, `compute_risk_abs`, `sensitivity_abs`, `shade_scenarios_abs`, `compute_risk_sun`, `sensitivity_sun`, `HAZARD_SUN_CFG`, `hazard_cfg`, `run_risk`) sono state rimosse il 10/12/2026 (`docs/PULIZIA_REPOSITORY.md`); il rischio è `edh_rischio_sottoindici` (`run_risk_multi`) e i range si calibrano con `edh_calibra_sottoindici`.

Data: 28/11/2026. Codice di riferimento: branch `main`, commit `6022693`. Esito della lettura del codice e di ricerche sul web; nessuna esecuzione su dati Earth Data Hub reali e nessun `pytest` lanciato con i moduli veri (da fare in Colab).

## 1. Verifiche completate

| Punto | Esito | Fonte |
|---|---|---|
| Indice di rischio | Media geometrica con esponenti uguali: R = [max(0,02; H) · max(0,02; E) · max(0,02; V)]^(1/3). **Il report indicava per errore esponenti ponderati: corretto.** | `edh_climate.risk_index` |
| Pericolo H | Media pesata con pesi normalizzati (w/somma w) di indicatori normalizzati con intervalli fissi [lo, hi] | `edh_climate._hazard_score`, `edh_risk_norm.compute_risk_abs` |
| Esposizione e vulnerabilita | Media pesata delle componenti disponibili: densita (0-10000 ab/km2), funzioni sensibili (assoluta 0-16,5 pesate per km², dall'11/12/2026), anziani (0-40%), impermeabilizzazione (0-100%), verde (0-100%, inversa) | `edh_risk_norm.EV_SPEC` |
| Classi di rischio | Cinque classi di ampiezza 0,2: molto basso, basso, medio, alto, molto alto | `edh_climate.RISK_CLASSES`, `pd.cut` in `compute_risk_abs` |
| Sensibilita | Monte Carlo (500 estrazioni, sigma 0,4 lognormale) sui pesi di pericolo **e** di E/V; riporta media, 5° e 95° percentile di R futuro e rango mediano | `edh_risk_norm.sensitivity_abs` |
| Geometria solare | Il codice include il termine orario in Gamma: Gamma = 2 pi/365 (giorno - 1 + (ora - 12)/24). **Testo del report corretto.** Equazione del tempo e declinazione coincidono | `edh_radiation.solar_geometry` |
| Tmr | Il codice coincide con la formula riportata (a_k 0,7; eps_p 0,97; fp = 0,308 cos(el (0,998 - el^2/50000)); ombra con svf, riflessa e lunga non ridotte). I fattori angolari 0,06 e 0,22 sono confermati da una tesi che riassume Thorsson et al. 2007 (fonte secondaria); fp non verificato sul testo originale | `edh_radiation.mean_radiant_temperature`; Politecnico di Milano (tesi) |
| Temperatura del globo | c = 1,1e8 v^0,6/(eps D^0,4) coincide con h = 6,3 v^0,6/D^0,4 diviso eps sigma (ISO 7726:1998, convezione forzata) come riportato dalla documentazione di pythermalcomfort | pythermalcomfort `mean_radiant_tmp` |
| Classi Heat Index dei grafici | 26,7/32,2/40,6 gradi C corrispondono a 80/90/105 gradi F, soglie della scala NOAA/NWS nella versione del grafico NOAA consultato (classi "Very hot" da 105 F ed "Extremely hot" da 130 F). La scala NWS pubblicata oggi da fonti secondarie usa 80/90/103/125 gradi F (27/32/39/52 gradi C). Il grafico CMCC non ha la classe oltre 130 F (54 gradi C) | NOAA Heat Index Chart; fonti secondarie |
| Classi Humidex dei grafici | 30/40/45/54 gradi coerenti con la scala Environment Canada ricordata (non riletta) | memoria |

## 2. Verifiche non completabili

- ISO 7243:2017: testo non accessibile; formula 0,7 Tnwb + 0,2 Tg + 0,1 Ta non riletta.
- Polinomio UTCI: pythermalcomfort non installabile nell'ambiente di prova, quindi nessun confronto numerico.
- Funzione fp di Thorsson et al. (2007): non trovata nel testo consultabile.
- `pytest` con i moduli veri e dati Earth Data Hub reali: da fare in Colab.
- Test non letti (`test_*.py`): le funzioni usate solo dai test non sono identificate.

## 3. Funzioni candidate alla rimozione

Aggiornamento 09/12/2026 (seconda fase della pulizia): le funzioni e i file elencati nel gruppo A (grafici, `geom_from_leafmap`, `draw_map`, `compute_risk`), nel gruppo B (`list_variables`, `sun_dataset`, `correct_radiation`) e nel gruppo C (i due notebook, i report di sessione e quattro `test_results_*.csv`) sono stati rimossi: vedere `docs/PULIZIA_REPOSITORY.md`. Le tabelle sotto restano come storia dell'analisi.

Metodo: lettura di `edh_pipeline.py`, `edh_risk_norm.py`, `edh_risk_sun.py`, `edh_radiation.py`, `edh_export.py`, `edh_cmcc.py`, `edh_report*.py`, dei notebook `mappe_climatiche_edh`, `radiazione_tmr_edh` e `anni_climatici_epw_edh`; analisi AST di una copia locale di `edh_climate.py` (SHA `8bd6f0a`, diversa dal file di `main` SHA `5e239f8`). La ricerca codice di GitHub non e disponibile (indice vuoto). Non letti: `edh_contract`, `edh_excel`, `edh_gridmap`, `edh_socio`, `edh_weather_years`, `era5_compare`, `edh_windows_ranges`, `edh_risk_calibration`, `edh_map_button`, `era5_confronto_edh.ipynb`, i `test_*.py`.

### A. Non raggiunte dalla pipeline ne dai notebook letti (candidate forti)

| Funzione | Modulo | Nota |
|---|---|---|
| `plot_monthly_comparison`, `plot_hour_month_heatmap`, `plot_duration_curve`, `plot_windrose`, `plot_delta_bars` | `edh_climate` | Mai chiamate; il flusso usa i grafici di `edh_cmcc` e `edh_export`. Nel notebook legacy `mappe_climatiche_edh` esistono copie |
| `geom_from_points`, `geom_from_leafmap`, `draw_map` | `edh_climate` | Solo uso interattivo, non usate dalla pipeline |
| `compute_risk`, `sensitivity` | `edh_climate` | Rischio relativo (minmax tra zone); la pipeline usa `compute_risk_abs` e `sensitivity_abs`. Restano usate solo da `compute_risk_sun` e `sensitivity_sun` |
| `run_sun_analysis` | `edh_risk_sun` | La stessa logica e in `edh_pipeline._attach_radiation` |
| `compute_risk_sun`, `shade_scenarios`, `sensitivity_sun` | `edh_risk_sun` | Rischio relativo con il sole, sostituito da `edh_risk_norm` |
| `shade_scenarios_abs` | `edh_risk_norm` | Non chiamata dalla pipeline (verificare i test) |
| `FIG_SECTIONS` | `edh_report` | Non piu usata dopo la ristrutturazione; mantenuta solo per compatibilita |
| `add_method_sections`, `add_graphic_outputs` | `edh_report_methods` | Sostituite da `edh_report_sections.add_appendices` e `add_graphic_inventory`; `test_report_methods.py` testa `add_method_sections` e va aggiornato insieme |

Se si eliminano `compute_risk` e `sensitivity`, diventano inutilizzate anche le funzioni di supporto che servono solo a loro (per esempio `_score`, `EV_CFG`, `HAZARD_CFG`): da verificare dopo.

### B. Usate solo da notebook secondari (da tenere se i notebook restano)

| Funzione | Usata da |
|---|---|
| `list_variables`, `geom_from_point` (`geom_from_bbox` e `geom_from_upload` solo in un commento) | `radiazione_tmr_edh.ipynb` |
| `check_solar_timing`, `era5_radiation_raw`, `validate_tmr_decomposition`, `sun_dataset`, `correct_radiation` | `radiazione_tmr_edh.ipynb` |
| `check_solar_timing` | serve anche alla verifica pendente di `offset_min`: da tenere |
| `typical_year_sandia`, `check_epw` (modulo `edh_tmy_sandia`) | `anni_climatici_epw_edh.ipynb`; non collegata a `run_epw` |

### C. File

- `mappe_climatiche_edh.ipynb` (55 KB): ridefinisce nelle celle il codice di `edh_climate.py` senza importarlo, con differenze (per esempio `RES_DEG["maps"] = 0.44` e nessuna correzione di `edh_radiation.apply_fixes`). Rischio di divergenza: candidato a sostituzione con il notebook unico.
- `test_results_*.csv` (otto file) e `report_01..04_2026-11-27.md`: artefatti di esecuzioni, non codice.
