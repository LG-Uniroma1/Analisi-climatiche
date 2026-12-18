<!-- SPDX-FileCopyrightText: 2026 Luca Gugliermetti -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->

# SAL 18/12/2026: layout reale del dataset «timeseries» e unita di lettura allineate ai chunk

Ramo `sviluppo`, base `0942789`; `main` non toccato.

## Dato reale (metadati dell'utente)

`t2m`, `d2m`, `u10`, `v10`, `avg_tprate`: time 219144, latitude 4096, longitude 8193, chunk (6480, 32, 32), nessuno shard. Chunk = 26,5 MB non compressi; 6480 ore = 0,74 anni (non allineato agli anni). Area dell'utente (lat 42,07-42,33, lon 13,86-14,13, un margine di una cella): 4 chunk in spazio per variabile.

## Conferma su layout simulato uguale

Dataset finto (6480, 32, 32), 4096 x 8193, stesso grafo dask dopo `standardize`; solo metadati e lettura contata da un array finto (nessun dato).
- Chunk letti: 4 in spazio (latitudine 93-94, longitudine 9-10) x 2 in tempo per il 1990. Il riordino della longitudine di `standardize` cambia i chunk dask in (6480, 32, 31) ma non aggiunge letture di chunk zarr.
- 34 chunk in tempo x 4 x 5 variabili = 680 richieste, 18,0 GB non compressi per i 25 anni (valori della diagnostica: 136 chunk e 3,61 GB per variabile).
- Un anno per richiesta, senza cache: 232 chunk per variabile in 25 anni = 1160 richieste e 30,8 GB; per 49 anni circa 2270 richieste e circa 60 GB.
- Coordinate: latitudine e longitudine crescenti, passo uniforme 0,04395 gradi; la longitudine 0-360 con 8193 punti ripete il punto 360 (coincide con lo 0): dopo la mappatura a -180..180 compariva una longitudine duplicata.

## Cosa cambia

1. `edh_cache.extract`, modo automatico: unita di lettura = tratti di chunk consecutivi in tempo (al massimo 5 anni di ore e entro la RAM), lette una volta per intero; poi si scrivono i file annuali (un anno a cavallo di due unita si assembla dai due pezzi). Unita senza chunk in comune: ogni chunk letto una volta anche senza cache, e unita in parallelo. File annuali identici a quelli con un anno per volta (test).
2. `edh_lettura`: `unita_lettura`, `chunk_per_unita`, `info_coordinate`, `testo_coordinate`; la diagnostica conta i chunk spaziali realmente letti dal grafo dask (non i chunk dask) e usa la dimensione del chunk zarr; stampa griglia, indici dei chunk e verdetto sul tetto della cache.
3. Cache dei chunk: la potatura scende al 70% del tetto e non toglie i file usati negli ultimi 30 minuti; un chunk riusato aggiorna l'orario del file.
4. `edh_climate.standardize`: toglie l'ultimo punto di una griglia 0-360 che ripete il primo (nessun effetto a 14 E; evita una longitudine duplicata e un chunk in piu intorno a 0).

## Tetto `CACHE_CHUNK_MAX_GB = 20`

I file su disco sono compressi: 18,0 GB non compressi sono un limite superiore, quindi l'intera estrazione storica entra. Un'unita di 6 chunk in tempo x 4 x 5 variabili = 120 chunk = 3,2 GB non compressi: i chunk di un'unita stanno in cache insieme. Con le unita ogni chunk serve a una sola unita: la potatura non causa riletture nella stessa estrazione (test con tetto minuscolo: ogni chunk richiesto una volta).

## Non provato

Earth Data Hub reale (nessun token), compressione reale dei chunk, dataset «maps» (layout non fornito), Colab.
