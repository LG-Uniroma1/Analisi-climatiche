# Manuale del notebook `pipeline_unica_edh.ipynb`

Revisione del 09/12/2026 (ramo `sviluppo_notebook`). Il notebook si apre in Colab dal link in testa; si eseguono le celle in ordine.

## Struttura

- **Configurazione** (`c00cfg001`): solo i parametri essenziali (area, periodi, radiazione/UTCI, impermeabilizzazione, testi del report, interruttori delle uscite, `RUN_ERA5` ed `ERA5_COMPLETA`, cartelle). Stampa un riepilogo con il gruppo «Sempre attivi».
- **Sempre attivi** (non sono piu opzioni; la variabile resta, fissa nel codice, perche la leggono le celle e i test; elenco in `edh_config.SEMPRE_ATTIVI`):
  - `RISPARMIA_RAM = True`: dati orari su disco, letti un anno alla volta (risultati identici, `docs/MEMORIA.md`);
  - `RISCARICA = False`: la cache per anno e l'indice della cache sono sempre usati; nessuna cella riscarica anni e variabili gia presenti (`test_nessun_riscarico.py`); per forzare un nuovo download si cancella la cartella `/content/edh_cache` (o il solo anno);
  - `RUN_MOBILITA = True`: la 5d gira sempre; i pesi sono in `docs/MOBILITA.md`;
  - `RUN_SENTINEL = True`: la 5e gira sempre; senza i Secrets `CDSE_CLIENT_ID`/`CDSE_CLIENT_SECRET` si salta con un messaggio, senza errore.
- **Nuovi predefiniti**: `MODELLO_RISCHIO = "multi"` (il legacy si sceglie in «Avanzate – sezione 6»), `MOBILITA_NEL_RISCHIO = True`, `MOBILITA_PESO_E = MOBILITA_PESO_V = 0,10`. La correzione QDM resta opzionale (`ERA5_COMPLETA = False`).
- **Avanzate – sezione X**: una cella-form subito prima della cella che esegue la sezione, con descrizione breve; i valori predefiniti sono quelli di `edh_config.SEZIONI` (il test `test_config_notebook.py` verifica che cella e modulo coincidano). Ogni cella chiama `CFG.applica(globals(), "X")`, che controlla i valori (messaggio «⚙️ Avanzate – sezione X: ... valori non validi») e mostra i parametri modificati rispetto ai predefiniti. Se una cella Avanzate non e stata eseguita, la 1b (`CFG.completa(globals())`) imposta i predefiniti mancanti, cosi le sezioni non falliscono per una variabile assente.

## Parametri avanzati per sezione

| Sezione | Titolo | Parametri |
|---|---|---|
| 2 | moduli di supporto, cache e download | `NOMI_IN_CHIARO`, `SCALA_COLORI`, `PARALLELO_DOWNLOAD`, `SCADENZE_SERVIZI_GIORNI`, `OSM_MAX_AREA_KM2` |
| 4 | area di studio | `USER_AGENT`, `ADDRESS_PICK`, `AOI_BASEMAP`, `ANTEPRIMA_AREA` |
| 5 | dati aperti | `TCD_YEAR` |
| 5b | funzioni sensibili | `USE_OSM`, `MARGINE_FUNZIONI_KM`, `OVERPASS_MIRRORS`, `OFFICIAL_SOURCES` |
| 5c | ombreggiamento da edifici | `BUILDINGS_PATH`, `HEIGHT_RASTER_PATH`, `HEIGHT_COL`, `HEIGHT_FACTOR`, `SHADE_RES_M`, `SHADE_MARGIN_M`, `GBA_CONTINENT`, `GBA_MAX_GB` |
| 5d | accessibilità e mobilità | `MOBILITA_PUN_CSV`, `MOBILITA_PUN_COMUNI`, `MOBILITA_GTFS_ZIP`, `MOBILITA_NEL_RISCHIO`, `MOBILITA_PESO_E`, `MOBILITA_PESO_V`, `PESI_MOBILITA`, `RANGE_MOBILITA` |
| 5e | osservazioni satellitari | `SENTINEL_ANNI`, `SENTINEL_INDICATORI`, `SENTINEL_PU_MAX`, `SOGLIE_NDVI_DA_ISTOGRAMMA`, `LST_MODULA_PERICOLO`, `LST_PESO_MODULATORE`, `LST_SCALA_SUHI_K`, `NDVI_PESO_SUOLO_VERDE`, `NDVI_PESO_IN_V` |
| 6 | modello e pesi del rischio | `MODELLO_RISCHIO`, `PAD_CELLS`, `PESO_H_UTCI_GE32`, `PESO_H_UTCI_GE38`, `PESO_H_WBGT_GE28`, `PESO_H_WBGT_GE31`, `PESO_TROPICAL_NIGHTS`, `PESO_HEATWAVE_DAYS`, `PESO_E_DENSITA`, `PESO_E_FUNZIONI_SENSIBILI`, `PESO_V_ANZIANI`, `PESO_V_IMPERMEABILIZZAZIONE`, `PESO_V_VERDE`, `RISK_METHOD`, `SENS_N`, `SENS_SPREAD`, `PESI_SEED`, `PERICOLO_OLTRE_SATURAZIONE`, `PERICOLO_CAP` |
| 6b | calibrazione del pericolo | `CAL_BUFFER_KM`, `CAL_MODE`, `APPLY_CALIBRATED`, `CAL_SOTTOINDICI`, `CAL_PARZIALI`, `CAL_QUOTA_MAX_M` |
| 6c | nuovi indici giornalieri | `INDICI_BASE_INIZIO`, `INDICI_BASE_FINE`, `INDICI_LANCET_MIN_GIORNI`, `INDICI_NEL_REPORT` |
| 6d | rischio a sotto-indici | `PESI_METODO`, `PESI_N_MIN_ZONE`, `PESI_MC_N`, `PESI_MC_LIMITE`, `PESO_SI_CALDO_DIURNO`, `PESO_SI_CALDO_NOTTURNO`, `PESO_CAT_OSPEDALE`, `PESO_CAT_SCUOLA`, `PESO_CAT_STRUTTURA_ANZIANI`, `PESI_INDICATORI`, `RANGE_INDICATORI` |
| 7c | mappe di esposizione | `ESPOSIZIONE_PANORAMICA` |
| 7b | mappa per cella | `SCALA_MAPPE`, `INDICI_NELLA_MAPPA` |
| 8 | Excel | `EXCEL_ORARIO` |
| 9 | immagini PNG | `IMG_MAX_INDICATORI` |
| 10 | grafici CMCC | `SERIE_CMCC` |
| 11 | report Word | `FRAME_PNG_PATH`, `VALIDAZIONE_PERCORSO` |
| 13 | validazione ERA5 | `ERA5_ANNI_MAX`, `ERA5_BLOCCO_ANNI`, `ERA5_WORKERS` |

## Uscite principali

- Mappe di esposizione e vulnerabilita (7c): una mappa per tema a larghezza utile di pagina (`esposizione_<tema>.png`, sfondo Esri, legenda sotto, attribuzione, valori d'area in didascalia), nel report e come PNG separati; la panoramica a 6 pannelli solo con `ESPOSIZIONE_PANORAMICA = True`. Senza raster HRL l'impermeabilizzazione usa il consumo di suolo ISPRA 2024 come proxy, con titolo «Impermeabilizzazione: consumo di suolo ISPRA 2024 (proxy)» e nota sulla fonte; con `IMPERVIOUS_TIF_PATH` si usa il raster HRL Imperviousness indicato.
- Ordine delle ultime sezioni: 10 (grafici CMCC), **13a e 13 (diagnostica e validazione ERA5)**, 11 (report Word), 12 (ZIP), 14 (test). La validazione sta prima del report perche il report integra `validazione_era5/validazione.json` (o il rapporto indicato con `VALIDAZIONE_PERCORSO`, «Avanzate – sezione 11»); con `ERA5_COMPLETA = True` la 13 imposta `out["qdm"]` (`edh_pipeline.stato_qdm`), letto dal report nei «Limiti dell'approccio».
- Report Word (11), Excel (8), PNG (9), grafici CMCC (10), ZIP (12).
- Scala grafica: ogni mappa statica (PNG e report) ha in un angolo libero la barra di scala in m o km (circa 1/5 della larghezza, numero tondo 1-2-5) e il nord, su un riquadro chiaro; le mappe interattive (7b, 7c, mobilita, rischio, AoiPicker) hanno la scala metrica di Leaflet in basso a sinistra (`edh_scala_grafica`).
- Mappe per categoria di punti: per scuole, ospedali, strutture per anziani e ogni categoria di mobilita c'e una mappa singola (`poi_<categoria>.png`, nella cartella dei PNG del report e, per le funzioni sensibili, in `OUTDIR/esposizione`). La legenda riporta il conteggio per zona e il totale, il piede la fonte e la nota «un conteggio zero non prova l'assenza». Una categoria senza punti ha nel report una riga di testo invece della mappa. Le mappe combinate restano come panoramica.

## EPW

La generazione del file EPW per un singolo sito usa `edh_pipeline.run_epw(raw_site, rad_site, ...)` su un'estrazione puntuale (serie di un punto con radiazione) che il notebook non fa: si usa da Python (vedere la docstring di `run_epw` e `test_pipeline.py::test_run_epw_da_serie_sito`). L'esempio commentato nella cella 13 e stato tolto il 09/12/2026.

## Celle rimosse

Inventario e motivi: `docs/PULIZIA_REPOSITORY.md`, sezione «Notebook (09/12/2026)».
