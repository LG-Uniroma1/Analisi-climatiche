<!-- SPDX-FileCopyrightText: 2026 Luca Gugliermetti -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->

# SAL 16/12/2026: cache EDH, celle mancanti, motivi, diagnostica e Drive

Ramo `sviluppo`, base `591e7b3` (= `main`).

## Il difetto

Caso reale (Parco della Maiella, 110 celle fini, 5 variabili, finestre 1990-2014 e 2026-2049): il log diceva «da cache: 0 anni, da scaricare: 25 e 24» per historical e SSP3-7.0, griglia fine e standard, con i file presenti in `/content/edh_cache`. Causa provata dal codice: `IndiceCache.copre_area` richiede che UN solo file contenga tutte le celle richieste. La prima esecuzione aveva il bordo ovest a 13,86478, la seconda a 13,85863 (0,006 gradi, circa 500 m): lo spostamento passa un confine della griglia a 0,044 gradi, `select_region` prende una colonna in piu e nessun file la contiene. Tutto l'anno e tutta l'area erano «da scaricare». Un'esecuzione precedente con un'area diversa di circa 24 x 30 km aveva scaricato 98 anni (2 griglie x 49 anni).

## Cosa cambia

- Copertura per unione di file e scarico delle sole celle mancanti (`copertura_anno`, `mancanti_area`): stessi risultati, meno rete. Nessuna tolleranza sul bordo: la colonna in piu fa parte del ritaglio di `select_region` e togliendola cambierebbero dimensioni e maschera.
- Il log stampa il motivo di ogni anno non coperto (variabili mancanti, area non coperta con lat/lon richiesti e del file, nessun file per l'esperimento o il periodo, RISCARICA).
- `edh_cache.diagnostica(zones)` e cella «6-0»: riepilogo della cache e confronto con l'area richiesta, senza scaricare.
- `CACHE_SU_DRIVE` (Avanzate 2, spento): Drive come specchio della cache locale (`edh_cache_drive.py`).

## Provato e non provato

Provato con dati sintetici: area che sporge di una colonna scarica una colonna per anno e il risultato e identico alla lettura diretta (valori, tipo, coordinate, maschera); seconda esecuzione a zero download; unione di due file a zero download; variabile nuova scaricata intera mentre le altre solo nella parte mancante; nessuna cella in comune scarica tutto come prima; motivi per ogni causa; diagnostica; specchio su Drive simulato (ripristino dopo cancellazione del disco locale, idempotenza, errore di copia non ferma, ripiego su `shutil.move`, copia troncata scartata). Non provato: Colab, Drive reale (velocita, quote, FUSE), dati Earth Data Hub reali e la causa esatta dei 98 anni dell'utente (dedotta dal codice e dai bordi indicati, non dai suoi file).
