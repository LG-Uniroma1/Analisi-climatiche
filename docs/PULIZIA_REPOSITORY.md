# Pulizia della repository

Ramo `sviluppo`, 09/12/2026. Base: `800fb00`. Richiesta: rimuovere file non utilizzati e funzioni deprecate con procedura prudente. Provato in sandbox (Python 3.14, pandas 3.1): grafo dei riferimenti, vulture, pyflakes, suite. Non provato: Colab, rete, dati EDH reali.

## Metodo e prove

Per ogni candidato si e cercata la parola intera (grep) in sorgenti `edh_*.py` e `era5_compare.py`, nei 5 notebook (`pipeline_unica_edh`, `anni_climatici_epw_edh`, `era5_confronto_edh`, `mappe_climatiche_edh`, `radiazione_tmr_edh`), nei `test_*.py`, nei docs e nelle schede. Strumenti: vulture 2.16 a confidenza 60 sui soli sorgenti (184 segnalazioni, revisione manuale: molte sono falsi positivi, per esempio attributi di python-docx, protocollo file-like di `edh_gba`, `*exc` di `__exit__`) e pyflakes 4.1 su sorgenti, test e tools. Classi: usato dai notebook (82, API pubblica, tenuto), usato solo da altri sorgenti (43), solo dai test (25), solo dai docs (9), nessun riferimento (25).

Regole applicate: si rimuove solo cio che e privo di riferimenti oppure sostituito, non documentato come API e non usato dai notebook. Il modello di rischio `legacy` e i parametri legacy (`retain_raw` legacy) non sono deprecati e restano. Cronologia SAL, STATO, VERIFICA, `data/`, `indicatori/` e docs di riferimento non sono toccati. Nessuna funzione e marcata deprecata nel codice (nessuna occorrenza di DeprecationWarning, deprecat, obsolet), quindi non sono stati aggiunti avvisi. Git conserva la storia: per recuperare un elemento rimosso usare `git show <commit prima>:<file>`.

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
- `edh_contesto_batch.py`: nessun uso nella pipeline ne nei notebook; usato solo da `test_contesto_batch`, `test_registro_indici` (coerenza dei margini) e citato in `docs/FORMULE.md` (AC-08/AC-10). E infrastruttura non ancora collegata. Non rimosso: decisione del proprietario.
- `docs/climindex.py` (con `indices_registry.json` e `.csv`): riferimento, non importato dal codice; citato dai docs (`PIANO_MAPPE_E_INDICI.md`, specifiche CMIP6) e da un commento di `edh_indici_nuovi`. Resta in `docs/` come riferimento.
- `test_results_*.csv` (7 file, 16.395 byte): nessun codice li scrive o li legge, quindi non sono generati dai test; `LEGGIMI_anni_epw.md` e `LEGGIMI_sole_rischio.md` li citano come evidenza (anni_epw, tmy_sandia, sole_rischio). Non rimossi. Gli altri quattro (contract, finestre_range_socio, risk_norm, taratura) non hanno citazioni: resta la proposta di spostarli in `docs/archivio/`.
- `report_01..04_2026-11-27.md` (4 file): report di attivita di sessione, citati solo tra loro e come "artefatti di esecuzioni" in `VERIFICHE_E_CANDIDATI.md`. Sono documenti storici: non toccati in attesa di conferma.
- Funzioni usate solo dai test che coprono funzionalita reale: `reset_stats`, `azzera`, `dimentica`, `ottieni_file`, `recompute_sensitivity` (3 test, citata nella SAL del 30/11), `point_from_address`, `calibra_sottoindici` e relativi (`spec_completa`, `tabella_decisioni`, `con_range_preimpostati`), `confronto_pesature`, `area_celle_km2`, `nome_classe_aridita`, `save_map_html_button`, `mappa_html`, `mappa_interattiva`, `giorni_validi`, `ricalcola_impronta`, `residui`, `scan_docx`, `tabella_markdown`, `check_indicators`, `avvisa_se_base_cambiata`, `LANCET_MIN_GIORNI` (documentata nel docstring), `stima_picco_mb`.
- Documentate nelle LEGGIMI: `run_sun_analysis`, `shade_scenarios`, `sensitivity_sun` (edh_risk_sun, `LEGGIMI_sole_rischio.md`), `calibrate_hazard`, `heat_cfg` (`VERIFICA_FLUSSO.md`).
- Usate dai notebook secondari: `plot_*`, `geom_from_*`, `draw_map`, `compute_risk` (edh_climate, `mappe_climatiche_edh.ipynb`), `era5_radiation_raw`, `check_solar_timing` e altre (`radiazione_tmr_edh.ipynb`), `typical_year_sandia`, `check_epw` (`anni_climatici_epw_edh.ipynb`). Restano finche restano i notebook.
- Dizionari e API simmetriche senza riferimenti ma con valore documentale: `MODELLI`, `DESCRITTIVI` (edh_rischio_sottoindici), `HAZARD_REASONS` (edh_risk_norm), `CODES` (edh_soil), `ottieni_geodataframe` (edh_cache_servizi, simmetrica a `ottieni_dataframe` e `ottieni_json`). Tenuti.
- Import di `xlsxwriter` in `edh_excel` (verifica di disponibilita del motore) e variabili dei banchi in `tools/bench_memoria.py` (il calcolo va eseguito per misurare il picco).
- Falsi positivi vulture: `ft`, `exc`, `seekable`, `readable`, `readinto`, attributi python-docx.

## Decisioni per il proprietario

1. Documenti storici: spostare `report_01..04_2026-11-27.md` e i quattro `test_results_*.csv` senza citazioni in `docs/archivio/` con una nota? Non fatto.
2. `edh_contesto_batch.py`: collegarlo alla pipeline o accettare che resti infrastruttura di test?
3. `docs/MANUALE_TECNICO.md` e `.docx`: obsoleti (ultimo aggiornamento 29/11/2026, commit `dfbfb4f`), elencano come API alcune funzioni mai usate: `shade_scenarios_abs`, `hazard_score`, `points_from_table`, `ev_cfg_for`, `check_complete_years`. Tenute perche documentate; da rimuovere insieme all'aggiornamento del manuale se si decide.
4. `mappe_climatiche_edh.ipynb` ridefinisce parte di `edh_climate` e `radiazione_tmr_edh.ipynb` usa funzioni non collegate alla pipeline: mantenerli o sostituirli.

## Esito

Da `800fb00`: 63 file toccati, 292 righe tolte e 42 aggiunte (netto 250 righe in meno), circa 12 KB in meno nei file tracciati. Vulture a confidenza 60: da 184 a 168 segnalazioni, tutte classificate sopra. Suite completa e controlli notebook: vedere il rapporto del commit finale.
