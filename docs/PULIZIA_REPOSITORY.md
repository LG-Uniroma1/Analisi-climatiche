# Pulizia della repository

Ramo `sviluppo`, 09/12/2026. Base: `800fb00`. Richiesta: rimuovere file non utilizzati e funzioni deprecate con procedura prudente. Provato in sandbox (Python 3.14, pandas 3.1): grafo dei riferimenti, vulture, pyflakes, suite. Non provato: Colab, rete, dati EDH reali.

## Metodo e prove

Per ogni candidato si e cercata la parola intera (grep) in sorgenti `edh_*.py` e `era5_compare.py`, nei 5 notebook (`pipeline_unica_edh`, `anni_climatici_epw_edh`, `era5_confronto_edh`, `mappe_climatiche_edh`, `radiazione_tmr_edh`), nei `test_*.py`, nei docs e nelle schede. Strumenti: vulture 2.16 a confidenza 60 sui soli sorgenti (184 segnalazioni, revisione manuale: molte sono falsi positivi, per esempio attributi di python-docx, protocollo file-like di `edh_gba`, `*exc` di `__exit__`) e pyflakes 4.1 su sorgenti, test e tools. Classi: usato dai notebook (82, API pubblica, tenuto), usato solo da altri sorgenti (43), solo dai test (25), solo dai docs (9), nessun riferimento (25).

Regole applicate: si rimuove solo cio che e privo di riferimenti oppure sostituito, non documentato come API e non usato dai notebook. I parametri legacy di memoria (`retain_raw` legacy) non sono deprecati e restano. Il modello di rischio `legacy` non era deprecato il 09/12/2026 ma è stato rimosso il 10/12/2026 su richiesta del proprietario (sezione «Rimosso il 10/12/2026»). I `legacy` di `edh_cache_indice` (origine delle cache) e di memoria (`RAW_LEGACY`) sono altra cosa e restano. Cronologia SAL, STATO, VERIFICA, `data/`, `indicatori/` e docs di riferimento non sono toccati. Nessuna funzione e marcata deprecata nel codice (nessuna occorrenza di DeprecationWarning, deprecat, obsolet), quindi non sono stati aggiunti avvisi. Git conserva la storia: per recuperare un elemento rimosso usare `git show <commit prima>:<file>`.

## Rimosso

| Elemento | Prova | Commit |
|---|---|---|
| `tools/rimuovi_funzioni_non_usate.py` (5717 byte) | strumento una tantum, nessun riferimento in codice, test, notebook, docs | `5da938a` (recupero: `800fb00`) |
| `MB_DISCO_CELLA_ORA` (edh_era5_memoria), `FASI` (edh_performance), `RAGGIO_TERRA_KM` (edh_pesature) | nessuna occorrenza altrove | `f0012a6` |
| `_voce` (edh_pesi_ottimizzazione), `_titolo`, `_persone` (edh_report_sottoindici), `point_zones` (edh_socio), `default_hazard_weights`, `default_ev_weights` (edh_weights) | nessuna occorrenza altrove | `f0012a6` |
| `BASE_PROGETTO` (edh_indici_nuovi) | dichiarata gia "non piu usata come predefinita"; nessun codice, test o notebook; scheda `indicatori/indici_nuovi.md` aggiornata | `f0012a6` |
| `hazard_cfg_pericolo` (edh_rischio_sottoindici); `d[[]] if False else d` in edh_cache (condizione irraggiungibile, semplificata) | nessuna occorrenza altrove | `51fb1a7` |
| Import e variabili locali inutilizzati: 28 import e 8 variabili nei sorgenti, import nei test; 2 f-string senza segnaposto | pyflakes; verificato che nessun modulo o test usi `modulo.nome` | `17ba39d`, `27dc4a4` |
| `add_method_sections`, `add_graphic_outputs`, `GRAPH` (edh_report_methods) | duplicati di `edh_report_sections.add_appendices` e `add_graphic_inventory`, elencati come sostituiti in `VERIFICHE_E_CANDIDATI.md`; usati solo da `test_report_methods`, che ora esercita `add_appendices` (stessi controlli, l'elenco grafico verifica l'inventario) | `5e970b4` |
| `FIG_SECTIONS` (edh_report) | "non piu usata dopo la ristrutturazione", nessun riferimento | `5e970b4` |
| Parametro `id_cols` di `sezioni_istat`; variabile di ciclo `s_` | nessun chiamante lo passa | `d4b3e29` |

## Spostato

`bench_memoria.py`, `bench_zarr.py`, `bench_cache.py` in `tools/` (`47dac9a`). Sono script di misura. Aggiornati l'import nei test (`test_memoria`, `test_basso_consumo`), il percorso nei docstring, `docs/MEMORIA.md` e `docs/CACHE.md`. Le SAL storiche citano ancora i nomi vecchi: sono cronologia e restano com'erano. Aggiunto `.gitignore` (`__pycache__/`, `*.pyc`, `.pytest_cache/`): nessun `__pycache__` era tracciato.

## Tenuto (con motivazione)

- `edh_tmy_sandia.py`, `edh_fonts.py`, `edh_scale.py`: usati (notebook, pipeline, test).
- `docs/climindex.py` (con `indices_registry.json` e `.csv`): riferimento, non importato dal codice; citato dai docs (`PIANO_MAPPE_E_INDICI.md`, specifiche CMIP6) e da un commento di `edh_indici_nuovi`. Resta in `docs/` come riferimento.
- `test_results_anni_epw.csv`, `test_results_tmy_sandia.csv`, `test_results_sole_rischio.csv`: nessun codice li scrive o li legge, ma `LEGGIMI_anni_epw.md` e `LEGGIMI_sole_rischio.md` li citano come evidenza dei risultati. Tenuti (i quattro senza citazioni sono stati rimossi nella seconda fase).
- Funzioni usate solo dai test che coprono funzionalita reale: `reset_stats`, `azzera`, `dimentica`, `ottieni_file`, `recompute_sensitivity` (3 test, citata nella SAL del 30/11), `point_from_address`, `calibra_sottoindici` e relativi (`spec_completa`, `tabella_decisioni`, `con_range_preimpostati`), `confronto_pesature`, `area_celle_km2`, `nome_classe_aridita`, `save_map_html_button`, `mappa_html`, `mappa_interattiva`, `giorni_validi`, `ricalcola_impronta`, `residui`, `scan_docx`, `tabella_markdown`, `check_indicators`, `avvisa_se_base_cambiata`, `LANCET_MIN_GIORNI` (documentata nel docstring), `stima_picco_mb`.
- Documentate nelle LEGGIMI: `run_sun_analysis`, `shade_scenarios`, `sensitivity_sun` (edh_risk_sun, `LEGGIMI_sole_rischio.md`), `calibrate_hazard`, `heat_cfg` (`VERIFICA_FLUSSO.md`).
- Dizionari e API simmetriche senza riferimenti ma con valore documentale: `MODELLI`, `DESCRITTIVI` (edh_rischio_sottoindici), `HAZARD_REASONS` (edh_risk_norm), `CODES` (edh_soil), `ottieni_geodataframe` (edh_cache_servizi, simmetrica a `ottieni_dataframe` e `ottieni_json`). Tenuti.
- Import di `xlsxwriter` in `edh_excel` (verifica di disponibilita del motore) e variabili dei banchi in `tools/bench_memoria.py` (il calcolo va eseguito per misurare il picco).
- Falsi positivi vulture: `ft`, `exc`, `seekable`, `readable`, `readinto`, attributi python-docx.

## Seconda fase (09/12/2026, incarico del proprietario: "pulisci")

Base `28e019d`. Un commit per categoria. Recupero di un file rimosso: `git show 28e019d:<percorso> > <percorso>` (stato prima della seconda fase).

| Categoria | Elementi | Commit |
|---|---|---|
| Report di sessione e risultati senza citazioni | `report_01..04_2026-11-27.md`; `test_results_contract.csv`, `test_results_finestre_range_socio.csv`, `test_results_risk_norm.csv`, `test_results_taratura.csv` | `872f9e6` |
| Infrastruttura non collegata | `edh_contesto_batch.py`, `test_contesto_batch.py`; adeguati `test_registro_indici.py` (tolti import e test dei margini), `docs/FORMULE.md` (righe sulle citazioni) e `TEST_FILES` del notebook | `b41fd8b` |
| Manuale obsoleto | `docs/MANUALE_TECNICO.md`, `docs/MANUALE_TECNICO.docx` | `3cba4f4` |
| Notebook secondari | `mappe_climatiche_edh.ipynb`, `radiazione_tmr_edh.ipynb` | `83ec138` |
| Funzioni senza uso | edh_climate: `list_variables`, `geom_from_leafmap`, `draw_map`, `plot_monthly_comparison`, `plot_hour_month_heatmap`, `plot_duration_curve`, `plot_windrose`, `plot_delta_bars`, `compute_risk`; edh_radiation: `correct_radiation`, `sun_dataset`; edh_report_sections: `NOT_RUN` | `cf17173` |

Restano per scelta: `geom_from_point/points/bbox/file/upload` (usate da `era5_confronto_edh.ipynb` e dai test), `sensitivity` (usata da `sensitivity_sun`), `era5_radiation_raw`, `check_solar_timing`, `validate_tmr_decomposition` (strumenti di verifica citati nelle schede e nelle LEGGIMI), `compute_risk_sun` (usata da edh_risk_norm ed edh_shadow). Documentate ma senza uso nella pipeline: `shade_scenarios`, `sensitivity_sun`, `run_sun_analysis`, `shade_scenarios_abs`, `hazard_score`, `points_from_table`, `ev_cfg_for`, `check_complete_years`, `heat_cfg`.

I tre `test_results_*.csv` citati dalle LEGGIMI come evidenza sono stati tenuti: il testo dell'incarico chiedeva di togliere quelli "senza citazioni".

## Mappe e report (09/12/2026)

Il punto B e C dell'incarico non rimuove file: vedere `docs/SAL_2026-12-09_mappe_esri_report.md` (elenco delle mappe corrette e test `test_report_copertura.py`). Per tornare al comportamento precedente: `git show 28e019d:<modulo>` (i default `basemap=False` erano in `edh_export.py`).

## Notebook (09/12/2026)

Incarico del proprietario: togliere dal notebook i riquadri non usati. Base `50bbbb2`; recupero: `git show 50bbbb2:pipeline_unica_edh.ipynb`. Tenute per scelta: 13 e 13a (validazione ERA5 e diagnostica dei chunk, spostate prima del report) e 14 (test).

| Cella (id) | Contenuto | Motivo |
|---|---|---|
| `c0567e85f` (markdown) e `c06723842` (codice) | Sezione 3 «Verifica del catalogo EDH» con `VERIFICA_CATALOGO`: apriva tre dataset e stampava risoluzione e variabili | spenta di default e superata: gli errori di token e catalogo emergono gia alla 1b (token) e alla 6 (estrazione), i metadati dei dataset li mostra la 13a; apriva il catalogo in rete senza dare risultati alla pipeline |
| parte di `c6b000002` (6b-1) | prova di lettura di 2 ore su `timeseries` e `maps` prima della calibrazione | diagnostica del 29/11 sui permessi del token, superata; faceva letture di rete ripetute a ogni esecuzione |
| parte di `c28a38d08` (13) | esempio EPW commentato (`P.run_epw(raw_site, rad_site, ...)`) | codice morto: il notebook non produce `raw_site`/`rad_site`; uso spiegato in `docs/MANUALE_NOTEBOOK.md` |
| righe della configurazione `c00cfg001` | `RISPARMIA_RAM`, `RISCARICA`, `RUN_MOBILITA`, `RUN_SENTINEL` come opzioni | ora sempre attivi (valori fissi in codice, `edh_config.SEMPRE_ATTIVI`) |

Spostati (non rimossi): i parametri complessi della configurazione sono nelle 18 celle «⚙️ Avanzate – sezione X» (`cav002000` ... `cav013000`), una per sezione, subito prima della cella che esegue la sezione; elenco in `docs/MANUALE_NOTEBOOK.md`. Nessun duplicato residuo: i controlli dei valori sono in `edh_config.controlla` (prima nella configurazione).

## Esito

Da `800fb00`: 63 file toccati, 292 righe tolte e 42 aggiunte (netto 250 righe in meno), circa 12 KB in meno nei file tracciati. Vulture a confidenza 60: da 184 a 168 segnalazioni, tutte classificate sopra. Suite completa e controlli notebook: vedere il rapporto del commit finale.

## Rimosso il 10/12/2026 (modello di rischio legacy)

Richiesta del proprietario: rimuovere il modello legacy se non più usato. Usi verificati con grep su sorgenti, test, notebook e docs.

| Elemento | Uso verificato | Azione |
|---|---|---|
| Opzione `MODELLO_RISCHIO` (`multi` / `legacy`) in `edh_config.py`, notebook (Avanzate 6), controlli | solo il notebook e `test_config_notebook.py` | rimossa; il modello a sotto-indici è l'unico |
| Pesi del pericolo standard `PESO_H_UTCI_GE32`, `PESO_H_UTCI_GE38`, `PESO_H_WBGT_GE28`, `PESO_H_WBGT_GE31`, `PESO_TROPICAL_NIGHTS`, `PESO_HEATWAVE_DAYS` | letti solo da `WT.build_all` nella cella 6 per il rischio legacy; il modello multi ha i pesi dei sotto-indici (6d) | rimossi dal notebook; `edh_weights.build_ev` per E, V e scala del pericolo |
| Cella 6 (rischio e sensibilità standard, `pesi_rischio.json` standard, blocco modulatore LST legacy) | calcolava `out["risk"]` poi sostituito dalla 6d | la cella calcola solo clima e indicatori (`compute_risk_flag=False`) |
| `edh_calibrate_range.py` (`calibrate_from_climate`, `climate_samples`, `save_calibration`) e `test_calibrate_range.py` | solo la cella 6b-2 | rimossi con la cella 6b-2 (`c6b000003`) e la voce in TEST_FILES |
| `edh_sentinel_analisi.modula_rischio_legacy` e il suo test | solo la cella 6 | rimossi |
| `out["risk_legacy"]`, `pesi_rischio_legacy.json`, `edh_rischio_sottoindici.MODELLI` e `MODELLO_PREDEFINITO` | solo la 6d e un test | rimossi |
| Testi legacy nelle celle 2, 3, 6, 6b, 6c2, 6d, 5d e nei docs attivi | | aggiornati; cronologia SAL, STATO e VERIFICA non toccata |

Il seguito (funzioni legacy residue) è stato eseguito lo stesso giorno: vedi la sezione seguente.

## Rimosso il 10/12/2026 (modulatore LST e funzioni legacy residue)

Decisioni del proprietario: (1) niente modulatore LST nel rischio; LST e SUHI restano descrittivi (mappe, valori, correlazioni diagnostiche); (2) rimuovere le funzioni legacy residue, spostando ciò che serve al modello a sotto-indici. Usi verificati con grep su sorgenti, test, notebook e docs.

### Modulatore LST

| Elemento | Azione |
|---|---|
| `edh_sentinel_analisi.modula_H`, `PESO_MODULATORE`, `SCALA_SUHI_K`, `TESTO_MODULATORE`; `parametri_modello` ridotta ai due pesi NDVI | rimossi |
| `LST_MODULA_PERICOLO`, `LST_PESO_MODULATORE`, `LST_SCALA_SUHI_K` (edh_config, Avanzate 5e), attrs `modulatore_lst`, validazione e blocco in `edh_rischio_sottoindici.valuta` | rimossi |
| Metodo dei pesi `lst_riferimento` (`edh_pesi_ottimizzazione`, `COLONNE_LST_RIF`) | rimosso: circolare, perché verde e impermeabilizzazione guidano sia V sia la LST, e la LST non è temperatura dell'aria né rischio |

### Funzioni legacy

| Elemento | Uso verificato | Azione |
|---|---|---|
| `edh_risk_norm.compute_risk_abs`, `shade_scenarios_abs`, `sensitivity_abs`, `align_legacy_ev_cfg` (e la chiamata all'import), `HAZARD_REASONS` | solo `run_risk`, `run_pipeline`, `edh_weights.recompute_sensitivity` e test | rimossi |
| `edh_risk_norm.EV_SPEC`, `ev_scores`, `norm_component`, `ev_diagnostics`, `make_windows`, `attach_density`, `QUALITY_OK` | usati dal modello multi, da `edh_socio`, `edh_contract`, `edh_metadata`, `edh_weights`, report | restano; il modulo è ora solo E/V (nessuno spostamento: i 10 moduli che lo importano non cambiano) |
| `edh_risk_sun.compute_risk_sun`, `shade_scenarios`, `sensitivity_sun`, `HAZARD_SUN_CFG` | solo legacy; `edh_contract` e `edh_report_weights` usavano `HAZARD_SUN_CFG` | rimossi; `edh_contract` controlla solo `COMBINED_KEYS`; `edh_report_weights._default_ranges_differ` confronta con `INDICATORI_PREDEFINITI` (stessi range) |
| `edh_risk_sun.BLEND_PAIRS`, `needed_indicators`, `_shade_fraction`, `blend_tables`, `compute_sun_indicators`, `merge_sun`, `run_sun_analysis` | usati dal multi e dalla calibrazione | restano |
| `edh_climate.HAZARD_CFG`, `EV_CFG`, `_hazard_score`, `_group_score`, `_norm_zone`, `_score`, `sensitivity` | solo legacy | rimossi |
| `edh_climate.risk_index`, `prepare_hazard_tables`, `hazard_to_zones`, `RISK_CLASSES`, `save_risk`, `plot_risk_ranking`, `make_risk_map` | usati dal multi, dal notebook e dall'export | restano |
| `edh_pipeline.run_risk` e, in `run_pipeline`, gli argomenti `hazard`, `hazard_cfg`, `ev_spec`, `method`, `shade_*`, `with_sensitivity`, `sens_*`, `compute_risk_flag` | il notebook usava già `compute_risk_flag=False` | rimossi: `run_pipeline` è solo clima e salvataggio (`out["risk"]` è `None`); `_check_params` ridotta agli argomenti del clima; la validazione di `sens_seed`/`sens_n`/`sens_spread` è passata a `run_risk_multi` (`_check_sens`) |
| `edh_weights.build_all`, `build_hazard_cfg`, `HAZARD`, `HAZARD_VARS`, `from_namespace`, `weights_used`, `save_json`, `recompute_sensitivity`; `weights_table` perde il parametro `hazard_cfg` | solo legacy e test | rimossi; restano `build_ev`, `build_ev_spec`, `check_method`, `weights_table(ev_spec)`, `EV_VARS`, `METHODS` |
| `edh_socio.EV_CFG_FULL`, `ev_cfg_for` | solo un test | rimossi |
| `edh_metadata.weights_dict`: blocco `hazard_requested`/`effective`/`missing_detail`/`quality`; riga corrispondente di `edh_report_weights` | prodotti solo da `compute_risk_abs` | rimossi |
| `edh_contract.verify_against_modules`: confronto `E.EV_CFG` / `N.EV_SPEC` | | rimosso |
| Bench di memoria (`tools/bench_memoria.py`, fase rischio) | | usa `run_risk_multi` |

### Test

Rimossi: `test_ev_align.py` (solo legacy) e `test_pericolo_richiesto.py` (stato richiesto/eseguito/escluso prodotto solo dal vecchio calcolo), sostituiti da `test_legacy_rimosso.py` (le funzioni non esistono più; restano quelle del multi; `run_pipeline` senza argomenti di rischio). Riscritti sul modello multi: `test_pipeline.py`, `test_pipeline_seed.py` (seed, scarto e validazioni di `run_risk_multi`), `test_performance.py` (fasi di `run_pipeline`), `test_metadata.py`, `test_pesi_effettivi.py`, `test_weights.py`, `test_contract.py`, `test_scala_pericolo.py` (`SP.norma_pericolo`). I test del report che prima usavano `run_risk` per un rischio senza attributi multi usano `rischio_senza_modello` (in `test_rischio_sottoindici.py`: un rischio multi privato di attrs e colonne SI_), che prova il comportamento di riserva del report.

Non toccato: i rami del report che gestiscono un rischio senza attributi multi restano (comportamento di riserva, esercitato da `rischio_senza_modello`); cronologia SAL, STATO e VERIFICA, `indicatori/`, `data/` e i documenti storici (`VERIFICHE_E_CANDIDATI.md`, `PIANO_MAPPE_E_INDICI.md`) che citano le funzioni rimosse come evidenza di allora.
