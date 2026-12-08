# Memoria della pipeline (AC-11): misure, correzioni, limiti

Ramo `sviluppo`. Tutte le misure sono fatte in sandbox (4 CPU, circa 8 GB di RAM, Python 3.14, pandas 3.1, xarray 2026.12, dask 2026.11) con dati sintetici e griglia 8x8 (circa 30 celle estratte per area 5x5 km, PAD_CELLS 1, 0,044 gradi), ogni fase in un processo separato (`bench_memoria.py`). Le cifre sono picchi di RSS del processo in MB (non incrementi), baseline del processo vuoto circa 300 MB. Non sono misure di Colab.

## Cosa e provato e cosa no

Provato in sandbox: equivalenza dei risultati fra modalita legacy e a basso consumo (test in `test_basso_consumo.py`, `test_excel_ram.py`, `test_immagini_ram.py`, `test_memoria.py`), riduzione del picco di memoria misurata (tracemalloc e RSS), comportamento di dask/zarr su dataset sintetico a chunk lunghi in tempo (`bench_zarr.py`), basemap contextily reale (rete disponibile qui).

Non provato: kernel Colab reale, dati EDH reali (layout dei chunk zarr di Climate DT e di ERA5), GBA/DuckDB reale (duckdb non e installato in sandbox: i limiti `memory_limit`/`threads` sono testati solo con un oggetto finto), sottoprocesso pytest della cella 14, memoria di un ZIP finale grande. Con dati sintetici piccoli nessuna fase singola spiega da sola un picco di oltre 1 GB: la causa piu probabile e la struttura reale dei dati (chunk lunghi in tempo) o l'accumulo fra celle, da confermare in Colab con la cella 13a.

## Picchi per fase (MB di RSS, modalita legacy)

| Fase | 2 anni per finestra | 10 anni per finestra | 25 anni per finestra |
|---|---|---|---|
| Estrazione (cache calda) | 341 | 475 | 730 |
| Indicatori annuali | 450 | 553 | 788 |
| Radiazione + UTCI per anno | 723 | 835 | non misurato |
| UTCI orario su tutta la finestra | 475 | 760 | 1392 |
| Pipeline completa (clima + radiazione + UTCI) | 728 | 899 | non misurato |
| Validazione ERA5 completa (cella 13 legacy) | 514 | 681 | non misurato |
| CMCC | 724 | 944 | non misurato |
| Mappe per cella | 658 | 949 | non misurato |
| Report orario | 515 | 775 | non misurato |
| Excel con fogli orari | 516 | 1031 | non misurato |
| Indici aggiuntivi | 452 | 709 | non misurato |
| Rischio | 424 | 523 | non misurato |
| Ombreggiamento GBA, 40.000 edifici, 5 m, margine 200 m | 408 | | |
| Immagini PNG senza sfondo, 200 dpi | 603 | | |
| Immagini PNG con sfondo satellitare reale, 200 dpi (68 file) | 814 | | |

Scalatura: il dato grezzo orario costa circa 4 byte x ore x celle x variabili (nel caso misurato circa 5,3 MB per anno e finestra). In legacy le fasi che tengono il grezzo (estrazione, CMCC, mappe, report, Excel, ERA5) crescono con anni x celle, circa 4-5 volte il grezzo; radiazione e UTCI per anno costano circa 14 MB per cella e non crescono con gli anni; l'UTCI orario su tutta la finestra e il caso peggiore (circa 1,4 GB a 25 anni).

## Legacy contro basso consumo (`retain_raw=False`, `RISPARMIA_RAM=True`)

Picchi di RSS in MB, stessi dati, stesso processo di misura.

| Fase | 2 anni legacy | 2 anni basso | 10 anni legacy | 10 anni basso |
|---|---|---|---|---|
| Pipeline completa | 728 | 697 | 899 | 757 |
| Validazione ERA5 (basso: solo storico, `completo=False`) | 514 | 480 | 681 | 504 |
| CMCC | 724 | 703 | 944 | 828 |
| Mappe per cella | 658 | 610 | 949 | 715 |
| Report orario | 515 | 496 | 775 | 631 |
| Excel (basso: fogli orari omessi oltre 100.000 righe, `"automatico"`) | 516 | 494 | 1031 | 557 |
| Indici aggiuntivi | 452 | 427 | 709 | 558 |
| Immagini PNG senza sfondo (incremento: 313 legacy, 154 basso) | 603 | 444 | | |

A 2 anni il guadagno e piccolo perche il grezzo e piccolo; cresce con gli anni perche in basso consumo il grezzo resta su disco (cache) e si legge un anno alla volta: a 10 anni la RAM trattenuta fra una cella e l'altra scende di circa 115 MB (baseline delle fasi a valle 521 MB legacy, 407 MB basso), e cresce in proporzione con gli anni (a 25 anni circa 270 MB, stima dal grezzo misurato, non misurata sul benchmark completo). Le fasi legacy a 25 anni oltre l'UTCI orario sono troppo lente per essere misurate in sandbox.

Le equivalenze sono verificate dai test: stessi interi e stessi indicatori, serie CMCC, fogli orari Excel, schede orarie del report e statistiche per cella identici (la risoluzione dell'indice temporale puo essere us oppure ns: stessi istanti).

## Le tre celle indicate dal proprietario

Cella 13, Validazione ERA5. Prima: `run_era5_comparison` estraeva storico, ERA5 e futuro e calcolava quattro volte gli indicatori. Ora il notebook usa `completo=ERA5_COMPLETA` (default False): solo storico modello contro ERA5 sull'area d'analisi, nessun futuro, nessuna correzione QDM. Con `retain_raw=False` il grezzo non resta in RAM e i campi ridotti `fields_m`, `fields_o` arrivano a `valida_da_confronto` (che usa solo quelli). A 10 anni: 681 contro 504 MB, tracemalloc 275 contro 71 MB. Numeri della validazione sulla finestra storica identici al confronto completo (test). La lettura dei chunk avviene per variabile con al piu 2 thread (`E.carica_anno`), con controllo preventivo (`controllo_volume`) che usa le celle reali (ERA5 a 0,25 gradi: `plan_request` sovrastimava con 0,044) e rifiuta con `MemoryError` se il picco stimato supera la RAM disponibile.

Esperimento zarr sintetico (chunk uguale a tutto il tempo e tutta l'area 16x16, 4 variabili, lettura di un anno, incremento RSS in MB): 5 anni 99 legacy contro 58 basso; 12 anni 418 contro 135; 25 anni 675 contro 274. La lettura per variabile riduce il picco di 2,5-3 volte ma resta proporzionale alla dimensione del chunk: se i chunk reali sono lunghi in tempo il costo non si elimina del tutto. Con 1 o 2 worker il risultato e uguale.

Cella 8, Excel. I fogli sono scritti uno alla volta nello stesso ordine; oltre 2 milioni di celle (o con celle) si usa xlsxwriter con `constant_memory` riga per riga; i DataFrame orari sono rilasciati dopo ogni foglio. Con `EXCEL_ORARIO="automatico"` i fogli orari oltre 100.000 righe sono omessi con avviso (a 10 anni: 1031 contro 557 MB); `"sì"` li mantiene tutti. I fogli esistenti sono identici a prima, anche in scrittura a flusso (test).

Cella 9, Immagini PNG. Lo sfondo e scaricato una volta per estensione (cache in memoria di 3 sfondi e cache su disco di contextily) e riusato; ogni figura e salvata su disco e chiusa (`plt.close`, gc); a fine funzione `plt.close("all")`, cache svuotata, `malloc_trim`. Restituisce solo i percorsi. `IMG_MAX_INDICATORI` (0 = tutti) e `IMG_DPI` sono configurabili; avviso se dpi oltre 150 con piu di 12 indicatori. Misure a 2 anni: con sfondo reale 814 MB di picco, di cui circa 112 MB transitori per mappa con sfondo (imshow e salvataggio, non cumulativi, indipendenti da dpi); dopo la cache sfondo e la chiusura 800 MB, cioe la memoria non era dovuta a figure rimaste aperte (zero figure aperte a fine fase, sfondo richiesto una volta). Senza sfondo: 313 MB di incremento in legacy, 154 in basso consumo. Il fattore principale resta quindi il numero di mappe per 200 dpi; con `IMG_MAX_INDICATORI=12` il costo scende in proporzione.

Altri punti: DuckDB (GBA LOD1) ora imposta `memory_limit` pari al 35% della RAM disponibile (tra 512 MB e 3 GB) e 2 thread, e chiude la connessione aperta da `fetch_buildings`; non verificabile qui con DuckDB reale. L'ombreggiamento a 5 m con 40.000 edifici sintetici costa circa 120 MB.

## Notebook

Parametri nella configurazione (sezione Memoria): `RISPARMIA_RAM` (default True: risultati invariati, verificati dai test), `EXCEL_ORARIO` ("automatico", "sì", "no"), `IMG_MAX_INDICATORI` (0 = tutti), `ERA5_COMPLETA` (False). La pipeline stampa righe `[RAM] fase ...` con RSS iniziale, picco e finale; prima della pipeline, della cella 13 e delle celle pesanti stima il picco da anni x celle x variabili (`edh_memoria.stima_pipeline_mb`, regola empirica prudente) e avvisa se supera il 70% della RAM disponibile, suggerendo di ridurre `BUFFER_KM`, le finestre o `PAD_CELLS`, oppure di attivare RAM elevata. Le righe sono anche in `/content/ram_log.txt`; i tempi e i picchi per fase in `performance.json`.

## Cella diagnostica 13a (da far eseguire al proprietario in Colab)

Impostare `DIAGNOSTICA_ERA5=True` ed eseguire la cella 13a: stampa dimensioni del dataset ERA5, `ds.chunks`, area selezionata, byte stimati e decompressi per anno, e la RAM prima e dopo ogni anno. Incollare le righe `[RAM]` e il contenuto di `/content/ram_log.txt`. Serve a confermare il layout reale dei chunk (lunghi in tempo o no) e quindi se il picco dipende dalla lettura.
