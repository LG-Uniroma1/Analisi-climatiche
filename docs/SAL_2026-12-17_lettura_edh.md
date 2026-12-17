<!-- SPDX-FileCopyrightText: 2026 Luca Gugliermetti -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->

# SAL 17/12/2026 (sera): lettura da Earth Data Hub, amplificazione di lettura

Ramo `sviluppo`, base `82fc6d1` (= `main`).

## Il difetto

Cella 6-1 reale (storico, griglia fine, 110 celle, 5 variabili, `PARALLELO_DOWNLOAD = 4`): gli anni arrivano a gruppi di 4 ogni 17-18 minuti (circa 17 KB/s per worker, circa 17,6 MB utili per anno), stima di circa 7 ore per 98 anni.

Causa piu probabile (confermata dal codice, non misurata sul dataset reale): ogni anno e una richiesta (`blocco_anni = 1` in `edh_cache.extract`, a differenza della validazione ERA5 che usa `blocco_automatico`); lo zarr si legge a chunk interi, una richiesta HTTP per chunk ([documentazione EDH](https://earthdatahub.destine.eu/docs/data-access.html)), quindi un chunk che copre piu anni e un'area piu grande della regione si scarica per intero a ogni anno; 4 anni dello stesso chunk in parallelo lo scaricano ciascuno per se; nessuna cache dei chunk; `carica_anno` legge una variabile alla volta con 2 thread. Il ritaglio nello spazio e nel tempo avviene gia prima della lettura (confermato: `select_region` e `sel(time=slice)` su dask pigro).

## Cosa cambia

1. `edh_lettura.py` (nuovo): diagnostica dei chunk da soli metadati, `apri_zarr` con cache locale dei chunk, blocchi allineati, soglia dei thread di I/O.
2. Cache dei chunk: `CACHE_CHUNK_EDH` (predefinito acceso), `CACHE_CHUNK_MAX_GB` (20), cartella `/content/edh_chunk_cache`. Catena `asyncwrapper::edhcache::URL`; `edhcache` e la `simplecache` di fsspec che sul chunk nuovo non chiama `exists` (un GET completo) prima del GET dello scarico: una richiesta invece di due contro la quota, scarico in file temporaneo rinominato a fine scarico. Ripiego con avviso sull'apertura semplice.
3. `edh_cache.extract`: `blocco_anni=None` (predefinito) = blocchi di anni allineati ai chunk in tempo, al massimo 5 anni e entro il 30% della RAM libera; un numero lo impone come prima. Ogni blocco dichiara i chunk che tocca e due blocchi con un chunk in comune non partono insieme (neanche dopo un errore).
4. `edh_climate.carica_anno` con `workers=None`: tutte le variabili in un solo calcolo a thread (`LETTURA_THREAD_IO`, predefinito 8, massimo 16, ridotti dalla RAM); `workers=1` (ERA5) e `workers=N` invariati.
5. Ganci `open_edh`, radiazione ed ERA5 passano da `apri_zarr` (con cache spenta la chiamata e identica a prima).
6. Cella 6-0: `DIAGNOSTICA_CHUNK_EDH` (casella, spenta). Sezione 2: tre nuovi parametri. Notebook sempre a 84 celle.
7. `dask.distributed` non adottato: per I/O di rete bastano i thread (GIL rilasciato nei socket e nella decompressione, livello asincrono di zarr), Client aggiunge processi, serializzazione e memoria dove la RAM e il limite; non e nemmeno installato nell'ambiente di sviluppo.

## Banco sintetico

`python3 tools/bench_edh_lettura.py`: zarr v3 locale, 6 anni orari, griglia 20x20, 5 variabili, chunk 2 anni x 10x10 celle, regione 8x8 celle, server HTTP locale con 30 ms per richiesta e 5 MB/s per connessione (assunzioni), 4 anni in parallelo.

| modo | richieste per chunk | MB serviti | secondi |
|---|---|---|---|
| prima | 154 | 837 | 55,0 |
| dopo | 72 | 359 | 13,1 |
| dopo con `simplecache` standard | 144 | 717 | 21,5 |

File annuali identici nei tre modi. I MB della terza riga sono sovrastimati dal server del banco (trasferisce anche il corpo della richiesta `exists`).

## Cosa deve incollare chi usa il notebook

Nella cella 6-0 mettere `DIAGNOSTICA_CHUNK_EDH` a True (serve `EDH_TOKEN`; legge solo metadati, nessun valore, nessun token nella stampa) e incollare il blocco tra `=== DA INCOLLARE ===` e `=== FINE ===`: per ogni dataset (il modo scelto da `auto` e l'altro) chunk reali per variabile, anni per chunk, celle per chunk, MB da trasferire contro MB utili (fattore di amplificazione), richieste stimate per anno e totali contro la quota di 500.000 al mese.

## Provato e non provato

Provato (sintetico): numeri della diagnostica su layout noti (anche zarr v3 con sharding), nessun calcolo durante la diagnostica, cache con una richiesta per chunk e zero richieste alla seconda lettura, autenticazione di base senza password nei nomi file e nei messaggi, ripiego, potatura, scheduler con risorse e nuovi tentativi, valori identici tra `workers` None, 1 e 2 e tra blocco automatico e blocco 1, validazione dei parametri.

Non provato: velocita e layout reali di Earth Data Hub (nessun token in sandbox), comportamento della catena `asyncwrapper::edhcache` con il vero server, Colab. Scelta aperta: con 110 celle `auto` seleziona probabilmente il dataset `maps` (da 100 celle), con chunk pensati per le mappe; il modo non e stato cambiato (i due dataset hanno la stessa grandezza fisica ma chunk diversi: da decidere dopo la diagnostica, che li confronta).
