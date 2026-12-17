<!-- SPDX-FileCopyrightText: 2026 Luca Gugliermetti -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->

# SAL 17/12/2026 (sera): Drive, messaggi rari e archivi dei file piccoli

Ramo `sviluppo`, base `9a01319` (= `main` al momento del lavoro).

## Il difetto

Con `CACHE_DRIVE_DATI` la copia incrementale stampava una riga ogni 2-3 file (circa 120 file e 124 MB in poche decine di minuti) e ogni tessera piccola (mobilita, OSM, ISTAT, Overture) era una scrittura su Drive FUSE.

## Cosa cambia

1. Messaggi: al massimo una riga al minuto e riepilogo a fine fase.
2. File piccoli (< 16 MB, `DATI_DIR` e JSON di `quota_serie`): archivi `tar` non compressi per sezione in `_archivi/`, scritti ogni 300 s, a fine fase e a fine cella, stessa procedura atomica; compattazione oltre 10 archivi; ripristino all'avvio che li espande senza sovrascrivere e scarta nomi non sicuri.
3. Il modulo non calcola hash; dimensioni da `os.stat`, copie con `shutil.copyfile`: il GIL e rilasciato nell'I/O. A fine cella il gancio di IPython attende la coda (al massimo 120 s) con «attendo il completamento della copia su Drive (N file)»; allo scadere dice quanti file mancano e non perde nulla.
4. Ripristino con DATI_DIR gia su Drive: ogni cartella si elenca una volta, nessuna chiamata per file per i file gia presenti in locale; il totale dei MB su Drive e esatto solo con pochi file (con migliaia di file singoli e un minimo, calcolato su al piu 50 file).

## Benchmark sintetico

`python3 tools/bench_drive_piccoli.py`: 120 file da 1 MB, Drive simulato con 30 ms per operazione e 20 MB/s (assunzioni).

| modo | copia (s) | ripristino (s) | operazioni copia | operazioni ripristino | file su Drive |
|---|---|---|---|---|---|
| un file per file | 23,8 | 13,1 | 1691 | 909 | 120 |
| archivi | 3,9 | 7,2 | 38 | 30 | 2 |

Il tempo residuo degli archivi e la banda assunta; il guadagno e nelle operazioni. Con file di decine di kB (tessere, JSON) il rapporto e piu favorevole.

## Provato e non provato

- Provato in sandbox: logica con Drive simulato (cartelle locali), archivi completi e parziali, errore di copia senza file parziali e nuovo tentativo, file modificato durante la lettura, nomi non sicuri, compattazione, ripristino con una lettura per cartella (300 file: meno di 80 chiamate a Drive), attesa e timeout, gancio con un `get_ipython` finto, nessun hash nel modulo, test largo sul calcolo che non rallenta.
- Non provato: Drive FUSE e Colab reali (latenza, banda, quote, atomicita di `os.replace`), il gancio in un kernel Colab vero, dati EDH reali.
