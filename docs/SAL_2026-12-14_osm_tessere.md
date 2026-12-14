<!-- SPDX-FileCopyrightText: 2026 Luca Gugliermetti -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->

# SAL 14/12/2026: OpenStreetMap a tessere e valori della sezione 2 letti alla chiamata

Ramo `sviluppo`, base `df88cb4` (= `main`).

## Da dove arrivava l'errore

Il testo «Rettangolo OpenStreetMap di N km2 (> N km2): troppo grande rispetto alle zone. Riduci l'area, esegui per gruppi di zone vicine oppure alza max_area_km2» è sollevato solo da `edh_osm_guard.make_guarded` (cella 2: `OG.apply(...)`), che avvolge `edh_open_data.osm_fetch`. `osm_fetch` è chiamata da `enrich_zones_open` con `USE_OSM = True`: fase 5b (strutture sensibili, ripiego OpenStreetMap per scuole e strutture per anziani; per gli ospedali solo se l'elenco del Ministero non è leggibile). Altre due strade usano OpenStreetMap: gli ospedali per nome (`edh_osm_nome.scarica`, messaggio diverso «ricerca per nome non eseguita», stesso limite) e la mobilità 5d (`edh_mobilita.scarica_osm`, già a tessere di 0,05° con cache per tessera, errore catturato negli avvisi). Il traceback non c'era: la fase 5b è la sola che produce quel testo.

Con `OSM_MAX_AREA_KM2 = 1500` l'errore restava a «> 1000 km2»: `make_guarded` prendeva il limite quando la cella 2 si eseguiva, e cambiare il campo senza rieseguirla lo lasciava a 1000.

## Che cosa cambia

- `edh_osm_tessere.py` (nuovo): griglia fissa in gradi (passo = min(15 km, √limite) / 111,32), piano delle tessere (solo quelle che toccano le zone allargate del margine, al massimo `OSM_MAX_TESSERE`), esecuzione una alla volta con pausa solo dopo richieste di rete, tessera fallita registrata e saltata, riepilogo per manifest e report, stima del tempo.
- `edh_osm_guard.py`: oltre il limite non si solleva più `RuntimeError`; si interroga a tessere con cache per tessera e per categorie, deduplica per id OSM, risultato con `attrs["tessere"]`. `configura()` e `CONFIG` tengono i valori in vigore; `sezione_manifest` e `aggiungi_al_manifest` scrivono la voce `osm_tessere`.
- `edh_osm_nome.py`: stessa suddivisione per gli ospedali per nome (cache per tessera nel servizio overpass); nessuna tessera ottenuta = errore dichiarato nello stato, non si ferma la pipeline.
- `edh_open_data.py`: `osm_tessere` negli attributi della tabella; `edh_report_sections.py`: frasi sulle tessere e sull'esito parziale (strutture sensibili e ospedali per nome).
- `edh_config.py`: nuovo `OSM_MAX_TESSERE = 40`; `OSM_MAX_AREA_KM2` diventa il limite per tessera; la cella Avanzate 2 porta nei moduli `PARALLELO_DOWNLOAD`, `SCADENZE_SERVIZI_GIORNI` (`edh_cache_servizi.imposta_scadenze` toglie anche le scadenze di una modifica precedente), `OSM_MAX_AREA_KM2` e `OSM_MAX_TESSERE`. Restano alla cella 2: `DATI_DIR`, `NOMI_IN_CHIARO`, `SCALA_COLORI`, `RUN_CMCC` (ganci, font, cartella della cache). Dichiarato nelle Avanzate 2, nel manuale e in `docs/MANUALE_NOTEBOOK.md`.
- Notebook: cella 2 con `OSM_MAX_TESSERE`, riga del manifest «OpenStreetMap a tessere», guida di `edh_osm_guard` e 5b aggiornate, `test_osm_tessere.py` in `TEST_FILES`.

## Scelte di progetto (da confermare)

- Oltre `OSM_MAX_TESSERE` non si ferma la pipeline: si interrogano le tessere con più superficie di zona e le altre sono dichiarate mancanti con la stima del tempo per interrogarle tutte.
- La cache è per tessera e per elenco di categorie (una richiesta per tessera con tutte le categorie), non una richiesta per categoria: meno richieste al servizio ([limiti indicativi di Overpass](https://dev.overpass-api.de/overpass-doc/en/preface/commons.html)).
- 15 km, 250 km² come ordine di grandezza e 40 tessere sono scelte di progetto; il limite per tessera effettivo è `OSM_MAX_AREA_KM2` (1000 km² predefinito) e il lato massimo 15 km, quindi circa 170 km² a 41° N.

## Provato e non provato

Provato con funzioni finte (nessuna rete): suddivisione, griglia fissa, deduplica, zone sparse, tessera fallita e tutte fallite, cache per tessera e per categoria, pausa, tetto di tessere, ospedali per nome, manifest e report, valori letti alla chiamata. Non provato: Overpass reale (tempi per tessera, limiti del servizio, risposte 429), Colab, dati EDH reali.
