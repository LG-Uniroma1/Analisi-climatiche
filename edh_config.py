# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Parametri del notebook pipeline_unica_edh.ipynb: opzioni sempre attive e parametri «Avanzate» per sezione.

La cella di configurazione in testa al notebook contiene solo i parametri essenziali (area, periodi, sezioni da eseguire, report, cartelle).
I settaggi complessi stanno in una cella «⚙️ Avanzate – sezione X» subito sotto la descrizione di ciascuna sezione, prima della cella che la esegue.
Questo modulo e la fonte unica di quei parametri:
- SEMPRE_ATTIVI: opzioni non piu modificabili dal modulo del notebook (fissate in codice nella cella di configurazione);
- SEZIONI: per ogni sezione titolo, descrizione breve e parametri (nome, valore predefinito, annotazione #@param, descrizione);
- cella(sezione) genera il testo della cella del notebook (test_config_notebook.py controlla che il notebook coincida);
- completa(ns) imposta i predefiniti dei parametri non ancora definiti (cella 1b: le sezioni funzionano anche se si salta una cella Avanzate);
- applica(ns, sezione) controlla i valori della sezione, calcola i derivati e mostra il riepilogo (chiamata in fondo a ogni cella Avanzate).
Provato con test sintetici (test_config_notebook.py); non eseguito in Colab.
"""
import os
import json
import math
import re

TITOLO_CELLA = "⚙️ Avanzate – sezione {sez}: {titolo}"

SEMPRE_ATTIVI = {
    "RISPARMIA_RAM": (True, "dati orari su disco, letti un anno alla volta: stessi risultati (test di equivalenza), picco di RAM piu basso"),
    "RISCARICA": (False, "cache sempre usata: gli anni, le variabili e le tessere gia scaricati non si scaricano di nuovo in nessuna sezione"),
    "RUN_MOBILITA": (True, "sezione 5d sempre eseguita; il sotto-indice «accessibilita e mobilita» entra nel rischio con peso 0,05 in E e 0,10 in V (docs/MOBILITA.md)"),
    "RUN_SENTINEL": (True, "sezione 5e sempre eseguita; senza i Secrets CDSE_CLIENT_ID e CDSE_CLIENT_SECRET si salta con un messaggio, senza errore"),
    "RUN_CAMS": (True, "sezione 5g sempre eseguita; senza il Secret ADS_API_KEY si salta con un messaggio, senza errore (resta la scomposizione di Erbs)"),
}

_M = "#@markdown "

# (nome, predefinito, annotazione #@param, descrizione) oppure una riga "#@markdown ..." da riportare cosi com'e
SEZIONI = {
    "2": dict(titolo="moduli di supporto, cache e download", descrizione=(
        "Nomi in chiaro e scala dei colori nelle mappe, richieste in parallelo e cache dei chunk di Earth Data Hub, scadenza delle cache dei servizi esterni, cache su Google Drive (facoltativa) e limite di area "
        "per OpenStreetMap, che sopra il limite divide l'area in tessere. La cache dei dati e sempre attiva: nessun secondo download. "
        "Dopo una modifica: per richieste in parallelo, cache dei chunk, thread di I/O, scadenze e limiti OpenStreetMap basta rieseguire questa cella (la cache dei chunk vale dalla prima lettura successiva); per nomi in chiaro, scala dei colori, font e CACHE_SU_DRIVE (montaggio di Drive) va rieseguita anche la cella 2."), parametri=[
        ("NOMI_IN_CHIARO", True, '{type:"boolean"}', "sigle e codici sostituiti da nomi in italiano in grafici e report (grafici CMCC esclusi)"),
        ("SCALA_COLORI", True, '{type:"boolean"}', "scala dei colori sempre visibile nelle mappe statiche"),
        ("PARALLELO_DOWNLOAD", 4, '[1, 2, 3, 4]', "richieste Earth Data Hub in parallelo (1-4, predefinito 4 dal 14/12/2026); scende da sola dopo un errore o se la RAM non basta. 1 = sequenziale"),
        ("CACHE_CHUNK_EDH", True, '{type:"boolean"}', "cache locale dei chunk di Earth Data Hub (fsspec simplecache, come raccomanda la documentazione EDH) in /content/edh_chunk_cache, fuori dalla cache dei dati e dallo specchio su Drive: ogni chunk dello zarr si scarica una sola volta anche se serve a piu anni o variabili. Non cambia nessun valore; se non si apre la cache il notebook lo dichiara e legge senza cache. Con il runtime riavviato la cartella locale si perde (solo velocita)"),
        ("CACHE_CHUNK_MAX_GB", 20, '{type:"integer"}', "tetto in GB della cartella dei chunk: oltre il tetto si tolgono i chunk piu vecchi, fino al 70%, mai quelli usati negli ultimi 30 minuti (si riscaricano solo se servono ancora)"),
        ("LETTURA_THREAD_IO", 8, '[1, 2, 4, 8, 12, 16]', "thread di I/O per leggere TUTTE le variabili di un blocco insieme (richieste HTTP dei chunk in parallelo); limitati da soli dalla RAM disponibile (chunk piu grande x 2 per thread, al piu meta della RAM). 1 = un chunk alla volta"),
        ("CACHE_SU_DRIVE", False, '{type:"boolean"}', "specchio della cache su Google Drive (solo Colab; spento = solo disco locale): all'avvio i file mancanti si ripristinano da Drive (prima del piano della cache), durante il lavoro ogni file finito (un anno scaricato, un risultato dei servizi) si copia su Drive in sfondo senza rallentare il download, cosi un runtime fermato a meta non perde il lavoro; la cache viva resta locale (Drive e lento con tanti file piccoli). Occupa spazio nel tuo Drive: i MB sono dichiarati. Un errore di Drive non ferma la pipeline"),
        ("CACHE_DRIVE_CARTELLA", "edh_cache_clima", '{type:"string"}', "nome della cartella dedicata in MyDrive (usata solo con CACHE_SU_DRIVE acceso)"),
        ("CACHE_DRIVE_DATI", True, '{type:"boolean"}', "con CACHE_SU_DRIVE acceso copia su Drive anche DATI_DIR (cache dei servizi esterni: Sentinel con i contatori di PU, CAMS, ISTAT, OSM, ...) nella sottocartella dati, con un limite di 500 MB per file e 3000 MB in totale (i file oltre il limite sono dichiarati e non copiati); False = solo la cache dei dati climatici"),
        ("SCADENZE_SERVIZI_GIORNI", None, '{type:"raw"}', 'None = predefiniti; oppure ad es. {"istat": 365, "overture": 90, "overpass": 7, "pun": 14}; None come valore = non scade'),
        ("OSM_MAX_AREA_KM2", 1000, '{type:"integer"}', "area massima di una richiesta OpenStreetMap (Overpass), in km²: un rettangolo piu grande NON ferma la pipeline, si divide in tessere (lato al massimo 15 km, solo quelle che toccano le zone, una alla volta con pausa, cache per tessera, duplicati uniti per id OSM; tessera fallita = esito parziale dichiarato)"),
        ("OSM_MAX_TESSERE", 40, '{type:"integer"}', "tetto di tessere OpenStreetMap interrogate per richiesta (circa 20 s a tessera piu 2 s di pausa); oltre il tetto si interrogano le tessere con piu superficie di zona e le altre sono dichiarate mancanti"),
    ]),
    "4": dict(titolo="area di studio", descrizione=(
        "Contatto per Nominatim e OpenStreetMap, scelta del candidato dell'indirizzo, sfondo della mappa di disegno, anteprima dell'area e, solo per esecuzioni "
        "riproducibili fuori da Colab, il file delle zone che salta la richiesta di caricamento (con AOI_MODE = file il notebook chiede sempre di caricare il file)."), parametri=[
        ("USER_AGENT", "analisi-climatiche/1.0 (+https://github.com/LG-Uniroma1/Analisi-climatiche)", '{type:"string"}',
         "contatto identificabile richiesto da Nominatim e Overpass (indirizzo web del progetto o e-mail)"),
        ("ADDRESS_PICK", 0, '[0, 1, 2, 3, 4]', "modalita indirizzo: numero del candidato da usare (0 = il primo)"),
        ("AOI_BASEMAP", "satellite", '["stradale", "satellite"]', "modalita mappa: sfondo della mappa di disegno"),
        ("ANTEPRIMA_AREA", True, '{type:"boolean"}', "mostra l'anteprima dell'area con sfondo satellitare (4b)"),
        ("AOI_FILE_SENZA_CARICAMENTO", "", '{type:"string"}', "vuoto = con AOI_MODE = file si chiede sempre di caricare il file (Colab: finestra di caricamento; altrove: percorso da terminale). Un percorso SALTA la richiesta e usa quel file: solo per esecuzioni riproducibili o non interattive"),
    ]),
    "5": dict(titolo="dati aperti", descrizione=(
        "Margine unico delle ricerche di dati attorno alle zone, trattamento delle sezioni ISTAT fittizie (senza dimora, zone in contestazione), anno della copertura arborea Copernicus HRL Tree Cover Density e download automatico dell'impermeabilizzazione "
        "Copernicus HRL Imperviousness Density 2024 con l'API CLMS (Secret CLMS_SERVICE_KEY; senza Secret o con un errore si usa il consumo di suolo ISPRA, dichiarato nel report)."), parametri=[
        ("MARGINE_RICERCA_KM", 1.0, '{type:"slider", min:0.5, max:5, step:0.5}', "margine unico attorno alle zone per cercare i dati (km): funzioni sensibili, mobilita e punti di interesse, raster HRL, TCD e ISPRA, CLMS, ISTAT; 1 km = il doppio del raggio massimo di accessibilita (500 m); vedi docs/MARGINI.md"),
        ("SEZIONI_FITTIZIE", "escludi", '["escludi", "mantieni"]', "sezioni di censimento ISTAT fittizie (88888xx senza dimora, 999999x zone in contestazione, COD_TIPO_S 100): escludi = fuori da popolazione, densita e quota di anziani (predefinito; contate e dichiarate per zona), mantieni = comportamento precedente; vedi docs/FORMULE.md"),
        ("TCD_YEAR", "auto", '["auto", "2025", "2024", "2023", "2022", "2021", "2020", "2019", "2018"] {allow-input: true}', "anno HRL Tree Cover Density: auto = ultimo anno con dati nel catalogo Copernicus Data Space sulle zone (se il catalogo non risponde: anno precedente a quello corrente, dichiarato); oppure un anno dal 2018; se l'anno non ha pixel validi si ripiega sull'anno precedente (dichiarato)"),
        ("CLMS_USA", True, '{type:"boolean"}', "scarica l'impermeabilizzazione HRL Imperviousness Density 2024 dall'API CLMS se manca IMPERVIOUS_TIF_PATH (serve il Secret CLMS_SERVICE_KEY)"),
        ("CLMS_RISOLUZIONE", "10m", '["10m", "100m"]', "risoluzione del raster HRL Imperviousness Density scaricato: 10 m (dettaglio, file piu grande) o 100 m"),
        ("ORDINE_BBOX", "WNES", '["WNES", "NESW"]', "ordine delle coordinate del rettangolo nella richiesta CLMS: WNES = ovest, nord, est, sud (esempio numerico della documentazione); NESW = nord, est, sud, ovest (testo della documentazione). Cambiare solo se il raster scaricato non copre l'area"),
        ("CLMS_TIMEOUT_MIN", 30, '{type:"integer"}', "attesa massima della preparazione del download lato CLMS, in minuti; scaduta, si usa ISPRA e la richiesta si riprende al prossimo avvio"),
        ("CLMS_DATASET_UID", "", '{type:"string"}', "UID del dataset CLMS da usare; vuoto = ricerca automatica per titolo «Imperviousness Density 2024»"),
    ]),
    "5b": dict(titolo="funzioni sensibili", descrizione=(
        "OpenStreetMap come ultimo ripiego, server Overpass, elenchi ufficiali aggiuntivi e localizzazione degli ospedali del Ministero: coordinate manuali, poi indirizzo, "
        "poi Overture per nome, poi ricerca per nome su OpenStreetMap (marcata «da verificare» nel report e nella mappa)."), parametri=[
        ("USE_OSM", True, '{type:"boolean"}', "OpenStreetMap come ultimo ripiego dopo elenchi ufficiali e Overture"),
        ("OVERPASS_MIRRORS", ("https://overpass.private.coffee/api/interpreter", "https://overpass-api.de/api/interpreter"), '{type:"raw"}', "server Overpass, in ordine"),
        ("OFFICIAL_SOURCES", [], '{type:"raw"}', "elenchi ufficiali aggiuntivi (vedi la descrizione della sezione 5b)"),
        ("OSPEDALI_OSM_NOME", True, '{type:"boolean"}', "ospedali del Ministero non localizzati: ripiego «ricerca per nome su OpenStreetMap» (una piccola richiesta Overpass, cache 30 giorni; anche con USE_OSM = False); le strutture trovate cosi sono «da verificare»"),
        ("OVERTURE_RELEASE", "auto", '{type:"string"}', "release di Overture Maps Places: auto = l'ultima disponibile, scoperta all'esecuzione dal catalogo STAC ufficiale (esito in cache 7 giorni; se la scoperta fallisce si usa la release predefinita di ripiego, con un avviso); oppure una release fissa AAAA-MM-GG.N (per esempio 2026-11-18.0) per ripetere un'analisi con gli stessi dati: Overture rimuove le release vecchie dal bucket, quindi una release fissa puo smettere di esistere (avviso)"),
        ("OVERTURE_TIMEOUT_S", 180, '{type:"integer"}', "tempo massimo (secondi) di una lettura Overture su S3 (anche di una tessera, e delle letture DuckDB di GlobalBuildingAtlas LoD1 in 5c); scaduto, la query e interrotta, la connessione chiusa e si riprova (OVERTURE_TENTATIVI)"),
        ("OVERTURE_TENTATIVI", 3, '{type:"integer"}', "numero di tentativi per ogni lettura di rete di Overture (1 = nessun nuovo tentativo); si riprova solo per errori di rete, timeout o interruzione, con una connessione nuova; se falliscono tutti, Overture e in errore (dichiarato nel report e nel manifest) e le scuole e le strutture per anziani vengono da OpenStreetMap, gli ospedali dal Ministero e da OpenStreetMap per nome"),
        ("OVERTURE_ATTESA_S", (10, 30, 60), '{type:"raw"}', "attese (secondi) prima del secondo, terzo, ... tentativo; se i tentativi sono piu delle attese vale l'ultima"),
        ("OVERTURE_MAX_AREA_KM2", 1500, '{type:"integer"}', "oltre questa area (km2) del rettangolo zone + margine la query Overture e divisa in tessere di 0,25 gradi (circa 590 km2) con una cache per tessera: un nuovo tentativo riparte dalle tessere mancanti"),
        ("OSM_NOME_SOGLIA", 85, '{type:"slider", min:70, max:100, step:1}', "somiglianza minima dei nomi normalizzati (0-100) per il ripiego OSM per nome"),
        ("OSM_NOME_DISTANZA_M", 500, '{type:"number"}', "se l'indirizzo e geocodificato solo in parte (via), distanza massima (m) tra quella posizione e la struttura OSM; il CAP, se presente in OSM (addr:postcode), deve coincidere"),
        ("OSM_NOME_DISTACCO", 5, '{type:"number"}', "con piu candidati OSM si abbina il migliore solo se supera il secondo di almeno questi punti di somiglianza; altrimenti «ambiguo», non abbinato"),
        ("COORDINATE_MANUALI_OSPEDALI", {}, '{type:"raw"}', "coordinate scelte dall'utente, con la precedenza su tutto: {codice o nome della struttura: (lat, lon)}, per esempio {\"120118\": (41.95, 12.48)}"),
    ]),
    "5b2": dict(titolo="terreno: quota, pendenza ed esposizione", descrizione=(
        "Terreno da TINITALY 1.1 (INGV, 10 m, solo Italia; ritaglio dell'area con il margine di ricerca, senza riscaricare) o, fuori dall'Italia o se l'INGV non risponde, da Copernicus DEM su CDSE (dichiarato). "
        "Serve per le ombre dei rilievi (sezione 5c), per gli indicatori descrittivi quota, pendenza ed esposizione a sud e per correggere temperatura e punto di rugiada per la differenza di quota zona-cella (metodo esatto per coppia, in 6), solo se il dataset ha la quota reale della cella (mai una quota assunta). Fonti e limiti: docs/TERRENO.md."), parametri=[
        ("TERRENO_USA", True, '{type:"boolean"}', "ottiene il terreno e calcola quota, pendenza ed esposizione per zona (False = niente terreno: ombre su terreno piano, indicatori n.d.)"),
        ("OMBRA_CON_TERRENO", True, '{type:"boolean"}', "le ombre (5c) usano il terreno: altezza dell'ostacolo = quota del terreno + altezza dell'edificio, quindi anche le ombre dei rilievi"),
        ("OMBRA_TERRENO_COPERNICUS", False, '{type:"boolean"}', "usa per le ombre anche Copernicus DEM (modello della superficie, con edifici e alberi: gli edifici sarebbero contati due volte); predefinito: solo il terreno nudo TINITALY"),
        ("SOGLIA_PENDENZA_DEG", 5.0, '{type:"number"}', "pendenza minima (gradi) perché un pixel conti come esposto a sud o sud-ovest (scelta di progetto)"),
        ("QUOTA_CORREGGI_T", True, '{type:"boolean"}', "corregge le serie orarie di t2m e d2m per ogni coppia zona-cella (metodo esatto, prima di tutti gli indicatori), SOLO se il dataset ha la quota reale della cella (orografia o geopotenziale); altrimenti salta con un messaggio e il report lo dichiara. Costo: tempo e cache per coppia (docs/TERRENO.md)"),
        ("SHADE_MARGIN_M", 200.0, '{type:"number"}', "margine attorno alle zone per gli edifici e il terreno che fanno ombra (m); il ritaglio del terreno usa il maggiore tra questo e MARGINE_RICERCA_KM"),
        ("QUOTA_GRADIENTE_K_KM", 6.5, '{type:"number"}', "gradiente verticale della correzione di quota (K per km; atmosfera standard ICAO/ISA 6,5)"),
    ]),
    "5c": dict(titolo="ombreggiamento da edifici", descrizione=(
        "File degli edifici o raster delle altezze (con SHADE_SOURCE = file), risoluzione del calcolo, area GBA da scaricare. Il margine delle ombre (SHADE_MARGIN_M) è nella sezione 5b2, insieme al terreno."), parametri=[
        ("BUILDINGS_PATH", "", '{type:"string"}', "edifici propri (GeoPackage, GeoJSON) con SHADE_SOURCE = file"),
        ("HEIGHT_RASTER_PATH", "", '{type:"string"}', "raster delle altezze (GeoTIFF) con SHADE_SOURCE = file"),
        ("HEIGHT_COL", "", '{type:"string"}', "colonna dell'altezza negli edifici propri; vuoto = automatica"),
        ("HEIGHT_FACTOR", 1.0, '{type:"number"}', "fattore moltiplicativo delle altezze"),
        ("SHADE_RES_M", 5.0, '{type:"number"}', "passo della griglia d'ombra (m)"),
        ("GBA_CONTINENT", "", '{type:"string"}', "continente GBA; vuoto = automatico"),
        ("GBA_MAX_GB", 3.0, '{type:"number"}', "dimensione massima dei file GBA da scaricare (GB)"),
    ]),
    "5d": dict(titolo="accessibilità e mobilità", descrizione=(
        "Fonti facoltative (PUN, GTFS), ingresso del sotto-indice «accessibilità e mobilità» nel rischio e suoi range. I pesi (MOBILITA_PESO_E, MOBILITA_PESO_V, PESI_MOBILITA) sono nella sezione «Pesi» "
        "della configurazione; motivazioni in docs/MOBILITA.md: l'impermeabilizzazione resta solo in V (niente doppio conteggio)."), parametri=[
        ("MOBILITA_PUN_CSV", None, '{type:"raw"}', "percorso di un CSV dei punti di ricarica PUN (colonne lat, lon, potenza, ...); ha la precedenza sul Cruscotto Italia"),
        ("MOBILITA_PUN_COMUNI", True, '{type:"boolean"}', "punti PUN dal Cruscotto Italia (AgID) per i comuni delle zone (codice ISTAT dalla colonna pro_com o, se manca, dal layer Comuni ISTAT); cache 30 giorni; se il servizio non risponde in tempo si usano i comuni gia ottenuti e OSM, dichiarandolo"),
        ("PUN_TIMEOUT_S", 120, '{type:"number"}', "tempo complessivo massimo della raccolta PUN in secondi; allo scadere la raccolta si ferma senza errore («PUN parziale: N comuni su M» o «PUN non disponibile»)"),
        ("PUN_TIMEOUT_RICHIESTA_S", 20, '{type:"number"}', "attesa massima per una singola richiesta PUN in secondi (su 429, 5xx e timeout: 3 tentativi, rispettando Retry-After; limiti del servizio 2 richieste al secondo e 3.000 in 10 minuti)"),
        ("MOBILITA_GTFS_ZIP", None, '{type:"raw"}', "percorso di un GTFS (zip) per la frequenza del trasporto pubblico (facoltativo)"),
        ("MOBILITA_NEL_RISCHIO", True, '{type:"boolean"}', "il sotto-indice (sezione 6d) entra in E e in V con i pesi della sezione «Pesi» della configurazione"),
        ("RANGE_MOBILITA", {}, '{type:"raw"}', "range [min, max] per indicatore (min > max = indicatore di capacita); vuoto = preimpostati"),
    ]),
    "5e": dict(titolo="osservazioni satellitari", descrizione=(
        "Estati e osservazioni da richiedere, raster per la mappa 7b e tetto di Processing Unit (la LST è solo descrittiva e non entra nel rischio; i pesi del verde da NDVI sono nella sezione «Pesi» della configurazione). Fonti e limiti: docs/SENTINEL.md."), parametri=[
        ("SENTINEL_ANNI", [], '{type:"raw"}', "estati (giugno-agosto) su cui prendere la mediana, es. [2023, 2024, 2025]; vuoto = le ultime tre estati concluse"),
        ("SENTINEL_INDICATORI", ["ndvi", "lst_giorno", "lst_notte"], '{type:"raw"}', "osservazioni da richiedere: ndvi, lst_giorno, lst_notte"),
        ("SENTINEL_PU_MAX", 1000, '{type:"number"}', "tetto di Processing Unit per esecuzione (quota mensile 10.000; non si supera comunque il 90 %)"),
        ("SOGLIE_NDVI_DA_ISTOGRAMMA", False, '{type:"boolean"}', "soglie NDVIs/NDVIv dell'emissivita LST dai percentili 5 e 95 dell'NDVI estivo di zona (Sobrino et al. 2008) invece di 0,2 e 0,5 (Sobrino et al. 2004)"),
        ("SENTINEL_RASTER", True, '{type:"boolean"}', "scarica NDVI e LST come raster (una sola immagine estiva dell'ultimo anno, Process API, in cache) per la mappa 7b; costa Processing Unit dentro il tetto SENTINEL_PU_MAX, stimate prima della richiesta"),
        ("ALBEDO_FONTE", "sentinel2", '["sentinel2", "tabella", "modello"]', "albedo del suolo nella radiazione riflessa (Tmr, UTCI, WBGT con metodo approssimato): sentinel2 = albedo a onde corte misurata da Sentinel-2 L2A (Bonafoni e Sekertekin 2020; media di zona della stessa composita estiva dell'NDVI, bande B2, B3, B4, B8, B11, B12 nella stessa richiesta, stesso tetto di PU), con credenziali Copernicus e WITH_RADIATION (anche senza correzione di quota: indicatori per coppia zona-cella con DT = 0, più lenti); senza queste resta il modello; tabella = albedo di zona dalla tabella per classe di superficie (alberi, arbusti, prato e coltivo, costruito, suolo nudo, acqua; valori basso-centro-alto con fonte e nota, frazioni di classe di ESA WorldCover dal ritaglio in cache, senza Sentinel-2); con sentinel2 la tabella è il ripiego dichiarato delle zone senza Sentinel-2, prima del modello; con sentinel2 e tabella il report mostra sempre il confronto Sentinel-2 / tabella / modello e la sensibilità della Tmr alla banda basso-alto della tabella; modello = albedo implicita del Climate DT (comportamento precedente, tabella non usata)"),
        ("ALBEDO_TABELLA_FILE", "", '{type:"string"}', "file CSV o JSON dell'utente che sostituisce le classi della tabella predefinita (le classi non presenti restano): colonne classe (alberi, arbusti, prato_coltivo, costruito, suolo_nudo, acqua), albedo_basso, albedo_centro, albedo_alto, eps_basso, eps_centro, eps_alto, fonte (obbligatoria), nota; vuoto = tabella predefinita; un file non valido ferma la sezione con un messaggio. L'emissività per classe entra nella LST con EMISSIVITA_CLASSI (sotto) e nel report"),
        ("EMISSIVITA_COSTRUITO", "auto", '["auto", "clms", "ispra", "worldcover", "nessuno"]', "emissività del costruito nella LST diurna Landsat (30 m): per ogni pixel la quota costruita f dà emissività = f × 0,964 + (1 − f) × quella di Sobrino (0,956-0,972 da ASTER e MODIS, valore di classe e non di materiale); la fonte di f: auto = catena in ordine, la prima che copre tutte le zone (1. clms = Copernicus HRL Imperviousness Density 2024, 10 m, f = densità / 100, con la stessa chiave e la stessa cache della sezione 5; 2. ispra = consumo di suolo ISPRA 2024, 10 m, solo Italia, costruito = consumo permanente, dal raster già letto nella sezione 5; 3. worldcover = ESA WorldCover 2021, 10 m, classe Built-up, tasselli COG pubblici in cache, ripiego finale e fuori dall'Italia); clms, ispra, worldcover = solo quella fonte; nessuno = emissività di Sobrino et al. (2004) da NDVI, senza distinguere il costruito (comportamento precedente; «sobrino» è accettato come sinonimo); la richiesta Landsat ha una seconda banda (nuova richiesta, stesso costo stimato in PU), la LST di zona e i livelli 7b sono corretti, la LST notturna SLSTR resta invariata; se una fonte non è disponibile il ripiego è silenzioso e dichiarato nel manifest e nel report (fonte usata e anno)"),
        ("EMISSIVITA_CLASSI", "tabella", '["tabella", "nessuna"]', "emissività della parte NON costruita dei pixel Landsat nella LST diurna: tabella = emissività per classe di superficie (alberi, arbusti, prato e coltivo, suolo nudo, acqua; MODIS banda 31, tabella di ALBEDO_TABELLA_FILE o predefinita) mediata sui sotto-pixel WorldCover di 10 m del pixel, al posto di quella di Sobrino da NDVI; le corrispondenze IGBP-WorldCover sono ipotesi e la banda è la 31 di MODIS (10,78-11,28 µm), dichiarate nel report e nel manifest; il costruito resta a 0,964; legge il ritaglio WorldCover in cache o lo scarica una volta (tasselli pubblici, senza credenziali); nessuna = emissività di Sobrino (comportamento precedente); non ha effetto con EMISSIVITA_COSTRUITO = nessuno"),
    ]),
    "5f": dict(titolo="copertura erbacea e corpi idrici", descrizione=(
        "Anno dei dati Copernicus (HER e High Resolution Water Layer, 10 m) e parametri dei corpi idrici. L'anno «auto» prende l'ultimo disponibile nel catalogo CDSE (senza credenziali: l'ultimo in cache). "
        "Il peso della copertura erbacea nel sotto-indice «suolo e verde» è nella sezione «Pesi» della configurazione. I corpi idrici sono solo descrittivi. Fonti e limiti: docs/ERBA_ACQUA.md."), parametri=[
        ("ERBA_ANNO", "auto", '{type:"raw"}', "anno della copertura erbacea (da 2017): «auto» = ultimo anno disponibile, oppure un anno intero"),
        ("ACQUA_ANNO", "auto", '{type:"raw"}', "anno dei corpi idrici (HRWL, da 2021): «auto» = ultimo anno disponibile, oppure un anno intero"),
        ("RAGGIO_ACQUA_M", 500, '{type:"number"}', "raggio entro cui si cerca il corpo idrico più vicino (m; scelta di progetto: circa cinque minuti a piedi); ridotto al margine di ricerca se maggiore"),
        ("ACQUA_TEMPORANEA", False, '{type:"boolean"}', "conta come acqua anche le superfici d'acqua temporanee (False = solo acqua permanente)"),
        ("ACQUA_MARE", True, '{type:"boolean"}', "conta come acqua anche il mare"),
    ]),
    "5g": dict(titolo="radiazione CAMS", descrizione=(
        "Radiazione solare osservata da satellite (CAMS solar radiation time-series, Atmosphere Data Store): serve a calibrare la frazione diffusa locale kd(kt) al posto di Erbs (storico e futuro con la stessa curva) "
        "e a confrontare la radiazione del modello nella stessa cella (confronto climatologico, non ora per ora). Il futuro non è coperto da CAMS. Richiede il Secret ADS_API_KEY. Fonti e limiti: docs/CAMS.md."), parametri=[
        ("CAMS_PERIODO", None, '{type:"raw"}', "None = automatico (finestra storica ristretta a CAMS, dal 2004-02, se ha almeno 5 anni; altrimenti gli ultimi 10 anni conclusi); oppure [anno_inizio, anno_fine], es. [2010, 2024]"),
        ("CAMS_MAX_PUNTI", 4, '{type:"integer"}', "punti rappresentativi richiesti (1-10; una richiesta per punto e periodo; limite ADS 100 richieste al giorno); punti a meno di 5 km condividono la serie"),
        ("CAMS_SCOMPOSIZIONE", True, '{type:"boolean"}', "usa la curva kd(kt) CAMS al posto di Erbs nella scomposizione diretta/diffusa (UTCI, Tmr e WBGT al sole); False = solo confronto, risultati del modello invariati"),
        ("CAMS_TIMEOUT_MIN", 15, '{type:"number"}', "attesa massima di una richiesta ADS in minuti (la richiesta è elaborata sul server e può restare in coda); scaduta, la sezione si salta con un messaggio"),
    ]),
    "6": dict(titolo="pesi e metodo del rischio", descrizione=(
        "Celle di margine, metodo di combinazione di H, E e V e analisi di sensibilita. I pesi di E e V sono nella sezione «Pesi» della configurazione "
        "(se la somma di un gruppo non e 1 vengono normalizzati; peso 0 = componente esclusa)."),
        parametri=[
        ("PAD_CELLS", 1, '{type:"slider", min:0, max:3, step:1}', "celle di margine per lato attorno alle zone (usato anche dalla 13)"),
        _M + "**Combinazione e sensibilità**",
        ("RISK_METHOD", "geometric", '["geometric", "product", "sum"]', ""),
        ("SENS_N", 500, '{type:"integer"}', "estrazioni dell'analisi di sensibilita"),
        ("SENS_SPREAD", 0.4, '{type:"number"}', "scarto relativo dei pesi nell'analisi di sensibilita (0-2)"),
        ("PESI_SEED", 0, '{type:"integer"}', "seme delle estrazioni casuali (sensibilita e pesi Monte Carlo)"),
        _M + "**Scala del pericolo**: con `True` il punteggio di un indicatore di pericolo prosegue linearmente oltre il limite alto del range (tetto tecnico `PERICOLO_CAP`, scelta di progetto) e il report avvisa quanti indicatori lo superano; con `False` e troncato a 1. Esposizione, vulnerabilita e mobilita restano in 0-1.",
        ("PERICOLO_OLTRE_SATURAZIONE", True, '{type:"boolean"}', ""),
        ("PERICOLO_CAP", 3.0, '{type:"number"}', ""),
        _M + "**WBGT**: `liljegren` (predefinito) = temperatura di globo e di bulbo umido naturale dal bilancio di energia (Liljegren et al. 2008, edh_wbgt_liljegren.py: con il sole usa GHI, diretta, vento e pressione); `approssimato` = formula delle versioni precedenti all'11/12/2026 (bulbo umido psicrometrico di Stull, sottostima circa 3-4 °C al sole), per confronti.",
        ("WBGT_METODO", "liljegren", '["liljegren", "approssimato"]', ""),
        _M + "**Albedo del suolo nella WBGT**: con `True` (predefinito dal 14/12/2026) la WBGT al sole di Liljegren usa, dove esiste, l'albedo di zona (Sentinel-2, poi tabella per classe, come per Tmr e UTCI) nella radiazione riflessa dal suolo di globo e stoppino; senza albedo di zona resta il valore fisso 0,45 di Liljegren et al. (2008). Con `False` la WBGT usa sempre 0,45 (risultati identici a quelli precedenti al 14/12/2026). Non cambia l'albedo del globo (0,05) né quella dello stoppino (0,4).",
        ("WBGT_ALBEDO_SUOLO", True, '{type:"boolean"}', ""),
        _M + "**Scala dei servizi sensibili (esposizione E)**: assoluta, in funzioni sensibili pesate per km2 della zona (ospedali e strutture per anziani 1,5, scuole 1,0, divise per l'area della zona). `(lo, hi)`: `hi` e il valore di saturazione, predefinito 16,5 = 95 percentile delle celle di 1 km2 dei centri di Roma, Milano e Napoli (Overture Maps Places 2026-11-18 e elenco del Ministero della Salute 01/10/2026; docs/FORMULE.md): scelta empirica di progetto, non un limite di legge. Il punteggio non dipende dalle altre zone e funziona con una sola zona.",
        ("RANGE_FUNZIONI_SENSIBILI", (0.0, 16.5), '{type:"raw"}', ""),
    ]),
    "6b": dict(titolo="campione ampio e calibrazione dei range", descrizione=(
        "Raggio e modalita del campione ampio, applicazione dei range calibrati dei sotto-indici (opt-in) e calibrazione dei range dei sotto-indici (6c2)."), parametri=[
        ("CAL_BUFFER_KM", 10, '{type:"slider", min:5, max:40, step:1}', "raggio del campione ampio (km): e la parte piu pesante del flusso"),
        ("CAL_MODE", "timeseries", '["timeseries", "maps", "auto"]', "variante del dataset per il campione"),
        ("APPLY_CALIBRATED", False, '{type:"boolean"}', "applica al rischio i range calibrati dei sotto-indici (altrimenti restano solo dichiarati)"),
        ("CAL_SOTTOINDICI", False, '{type:"boolean"}', "calibra anche i range degli indicatori dei sotto-indici (cella 6c2)"),
        ("CAL_PARZIALI", True, '{type:"boolean"}', "6c2: accetta calibrazioni parziali (indicatori senza campione esclusi, con avviso)"),
        ("CAL_QUOTA_MAX_M", 500, '{type:"integer"}', "6c2: quota massima delle celle del campione (m)"),
    ]),
    "6c": dict(titolo="nuovi indici giornalieri", descrizione="Periodo di base dei percentili, durata minima dell'ondata Lancet, bootstrap di Zhang, indici mensili e sezione del report.", parametri=[
        ("INDICI_BASE_INIZIO", "", '{type:"string"}', "anno di inizio del periodo di base dei percentili; vuoto = automatico"),
        ("INDICI_BASE_FINE", "", '{type:"string"}', "anno di fine; vuoto = automatico (ultimi 30 anni dello storico, o l'intero storico se piu corto)"),
        ("INDICI_LANCET_MIN_GIORNI", 2, '[2, 3]', "durata minima dell'ondata Lancet: 2 (rapporti 2022-2025) o 3 (rapporto 2026)"),
        ("INDICI_NEL_REPORT", True, '{type:"boolean"}', "il report Word include la sezione «Indici climatici aggiuntivi»"),
        # indici bioclimatici e mensili (sviluppo_indici)
        ("INDICI_BOOTSTRAP_ZHANG", False, '{type:"boolean"}', "bootstrap di Zhang et al. 2005 per TX10p, TX90p, TN10p e TN90p negli anni della base (lento: n(n-1) serie di soglie)"),
        ("INDICI_MENSILI", True, '{type:"boolean"}', "calcola anche gli indici mensili (medie e totali mensili, estremi e percentili ETCCDI mensili)"),
    ]),
    "6d": dict(titolo="rischio a sotto-indici", descrizione=(
        "Parametri dei metodi dei pesi calcolati dai dati e range dei singoli indicatori. I pesi e il metodo (PESI_METODO) sono nella sezione «Pesi» della configurazione. "
        "Motivazioni in docs/SOTTOINDICI_PROPOSTA.md; scelte non validate."), parametri=[
        ("PESI_N_MIN_ZONE", 5, '{type:"integer"}', "zone distinte minime per calcolare i pesi dai dati"),
        ("PESI_MC_N", 200, '{type:"integer"}', "estrazioni del metodo monte_carlo"),
        ("PESI_MC_LIMITE", 0.5, '{type:"number"}', "scarto massimo relativo dei pesi nel metodo monte_carlo (0-1)"),
        _M + "**Range dei singoli indicatori**: `{\"rx1day\": (20, 120)}`; vuoto = preimpostati, un nome sconosciuto è un errore (i pesi sono nella sezione «Pesi» della configurazione)",
        ("RANGE_INDICATORI", {}, '{type:"raw"}', ""),
    ]),
    "7b": dict(titolo="mappa per cella", descrizione="Scala dei colori delle mappe per cella e indici aggiuntivi nel selettore.", parametri=[
        ("SCALA_MAPPE", "storico e futuro (stessa statistica)", '["storico e futuro (stessa statistica)", "storico, futuro e quattro statistiche", "una scala per ogni mappa (come prima)"]',
         "scala comune tra periodi (e statistiche) o una scala per mappa"),
        ("INDICI_NELLA_MAPPA", True, '{type:"boolean"}', "la mappa per cella mostra anche gli indici aggiuntivi (se mancano li calcola; saltati se la stima supera 15 minuti)"),
        _M + "**Raster alla risoluzione nativa** (NDVI e LST satellitari, quota, pendenza, erba e acqua): sovrapposti in trasparenza sull'area, attivabili nel selettore; i valori per zona restano nel popup",
        ("RASTER_MAPPA", True, '{type:"boolean"}', "sovrappone i raster alla risoluzione nativa sull'area d'indagine (con False restano i soli valori per zona)"),
        ("RASTER_MARGINE_M", 200, '{type:"number"}', "margine in metri attorno alle zone per il ritaglio dei raster (0-2000)"),
        ("RASTER_BILANCIO_MB", 10, '{type:"number"}', "peso massimo dei raster nella pagina HTML in MB (0,5-20); oltre, i raster sono sottocampionati e l'avviso lo dichiara; la pagina resta sotto 24 MB"),
    ]),
    "8": dict(titolo="Excel", descrizione="Fogli con le serie orarie.", parametri=[
        ("EXCEL_ORARIO", "automatico", '["automatico", "sì", "no"]', "automatico = omessi (con avviso) se superano 100000 righe"),
    ]),
    "9": dict(titolo="immagini PNG", descrizione="Numero massimo di indicatori da disegnare (con poca RAM).", parametri=[
        ("IMG_MAX_INDICATORI", 0, '{type:"integer"}', "0 = tutti gli indicatori; con poca RAM prova 12"),
    ]),
    "10": dict(titolo="grafici CMCC", descrizione="Dati dei grafici: quelli gia scaricati (nessun download) o la serie continua (solo gli anni mancanti).", parametri=[
        ("SERIE_CMCC", "dati gia scaricati (finestre storico e futuro)", '["dati gia scaricati (finestre storico e futuro)", "serie continua 1990-2049 (scarica anni mancanti)"]',
         "la serie continua scarica solo gli anni che non sono in cache"),
    ]),
    "11": dict(titolo="report Word", descrizione="Schermata GIS propria dell'area da usare come inquadramento e rapporto di validazione ERA5 da integrare.", parametri=[
        ("FRAME_PNG_PATH", "", '{type:"string"}', "PNG dell'inquadramento; vuoto = mappa generata"),
        ("VALIDAZIONE_PERCORSO", "", '{type:"string"}', "rapporto di validazione ERA5 (validazione.json o cartella); vuoto = cerca nella cartella di output (sezione 13, eseguita prima del report). Senza rapporto il report non esprime giudizi sul bias"),
    ]),
    "13": dict(titolo="validazione ERA5", descrizione=(
        "Anni validati, lettura a blocchi e thread per la validazione storica (la correzione QDM si attiva con ERA5_COMPLETA nella configurazione)."), parametri=[
        ("ERA5_ANNI_MAX", 10, '{type:"raw"}', "anni validati = ULTIMI N della finestra storica (10 bastano per le distribuzioni); None = tutti. Dichiarato nel rapporto"),
        ("ERA5_BLOCCO_ANNI", None, '{type:"raw"}', "anni letti insieme; None = automatico (allineato ai chunk di ERA5, al piu 5); 1 = un anno alla volta"),
        ("ERA5_WORKERS", 1, '[1, 2]', "thread di lettura dask (1 = sincrono, picco di RAM minimo)"),
    ]),
    "pesi": dict(titolo="pesi del modello", descrizione=(
        "Tutti i pesi del modello di rischio in un solo posto, nella cella di configurazione. Ogni peso e relativo al suo gruppo: la quota normalizzata (peso / somma dei pesi del gruppo, "
        "per esempio in E: 0,5 / 1,05 = 47,6 %) e mostrata in tabella dopo la cella 1b e riportata nel report. Sono scelte del valutatore, non validate; peso 0 = componente esclusa."), parametri=[
        _M + "**H – pericolo del caldo** (rischio complessivo): quota dei due sotto-indici",
        ("PESO_SI_CALDO_DIURNO", 0.60, '{type:"number"}', "caldo diurno e comfort termico"),
        ("PESO_SI_CALDO_NOTTURNO", 0.40, '{type:"number"}', "caldo notturno e ondate di calore"),
        _M + "**E – esposizione**",
        ("PESO_E_DENSITA", 0.5, '{type:"number"}', "densita di popolazione"),
        ("PESO_E_FUNZIONI_SENSIBILI", 0.5, '{type:"number"}', "funzioni sensibili (ospedali, scuole, strutture per anziani)"),
        ("MOBILITA_PESO_E", 0.05, '{type:"number"}', "accessibilita e mobilita, gruppo esposizione (strade, sosta): circa il 5 % di E (scelta di progetto, docs/MOBILITA.md)"),
        _M + "**V – vulnerabilità**",
        ("PESO_V_ANZIANI", 0.35, '{type:"number"}', "anziani (65 anni e oltre)"),
        ("PESO_V_IMPERMEABILIZZAZIONE", 0.35, '{type:"number"}', "impermeabilizzazione (conta una volta sola: solo in V)"),
        ("PESO_V_VERDE", 0.30, '{type:"number"}', "copertura arborea"),
        ("MOBILITA_PESO_V", 0.10, '{type:"number"}', "accessibilita e mobilita, gruppo capacita (trasporto pubblico, ricarica, taxi): circa il 9 % di V"),
        ("NDVI_PESO_IN_V", 0.0, '{type:"number"}', "verde da NDVI (Sentinel-2) in V; 0 = solo descrittivo"),
        _M + "**Funzioni sensibili**: peso per punto di ogni categoria",
        ("PESO_CAT_OSPEDALE", 1.5, '{type:"number"}', "ospedali"),
        ("PESO_CAT_SCUOLA", 1.0, '{type:"number"}', "scuole"),
        ("PESO_CAT_STRUTTURA_ANZIANI", 1.5, '{type:"number"}', "strutture per anziani"),
        _M + "**Pesi interni**: `{\"rx1day\": 0.4}` per gli indicatori dei sotto-indici (vuoto = preimpostati, un nome sconosciuto e un errore); `{\"mob_strade_km_km2\": 0.5}` per gli indicatori di mobilita",
        ("PESI_INDICATORI", {}, '{type:"raw"}', "pesi per indicatore dei sotto-indici (H)"),
        ("PESI_MOBILITA", {}, '{type:"raw"}', "pesi per indicatore dell'accessibilita e mobilita (docs/MOBILITA.md)"),
        ("NDVI_PESO_SUOLO_VERDE", 0.30, '{type:"number"}', "verde da NDVI nel sotto-indice descrittivo «suolo e verde»"),
        ("ERBA_PESO_SUOLO_VERDE", 0.15, '{type:"number"}', "copertura erbacea (Copernicus HER) nel sotto-indice descrittivo «suolo e verde»: metà della copertura arborea (docs/ERBA_ACQUA.md)"),
        _M + "**Metodo dei pesi**",
        ("PESI_METODO", "preimpostati", '["preimpostati", "uguali", "entropia", "critic", "monte_carlo"]',
         "preimpostati = pesi qui sopra; gli altri sono calcolati dai dati, mostrati accanto ai preimpostati e mai applicati in silenzio"),
    ]),
}

ORDINE = tuple(s for s in SEZIONI if s != "pesi")   # sezioni con una cella «Avanzate» propria
TUTTE = tuple(SEZIONI)                              # ORDINE piu «pesi» (nella cella di configurazione)


def _voci(sezione):
    return [p for p in SEZIONI[sezione]["parametri"] if not isinstance(p, str)]


def nomi(sezione=None):
    """Nomi dei parametri avanzati (di una sezione o di tutte)."""
    return [p[0] for s in ([sezione] if sezione else TUTTE) for p in _voci(s)]


def predefiniti(sezione=None):
    """Dict nome -> valore predefinito (copia) dei parametri avanzati."""
    import copy
    return {p[0]: copy.deepcopy(p[1]) for s in ([sezione] if sezione else TUTTE) for p in _voci(s)}


def sezione_di(nome):
    for s in TUTTE:
        if nome in nomi(s):
            return s
    return None


def _lit(v):
    """Letterale Python con virgolette doppie (come i moduli di Colab)."""
    if isinstance(v, str):
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, bool) or v is None:
        return repr(v)
    if isinstance(v, float):
        return repr(v)
    if isinstance(v, tuple):
        return "(" + ", ".join(_lit(x) for x in v) + ("," if len(v) == 1 else "") + ")"
    if isinstance(v, list):
        return "[" + ", ".join(_lit(x) for x in v) + "]"
    if isinstance(v, dict):
        return "{" + ", ".join(f"{_lit(k)}: {_lit(x)}" for k, x in v.items()) + "}"
    return repr(v)


def cella_pesi():
    """Blocco «Pesi» della cella di configurazione (cella 3 del notebook, eseguita prima del clone del repository): titolo, descrizione e parametri nel formato dei moduli di Colab.
    test_config_notebook controlla che il notebook lo contenga identico; la validazione e la tabella con le quote sono in applica(globals(), "pesi") dopo la cella 1b."""
    d = SEZIONI["pesi"]
    righe = [_M + "---", _M + "## ⚖️ Pesi del modello", _M + d["descrizione"]]
    for p in d["parametri"]:
        if isinstance(p, str):
            righe.append(p)
            continue
        n, v, ann, desc = p
        righe.append(f"{n} = {_lit(v)}  #@param {ann}" + (f"   # {desc}" if desc else ""))
    return "\n".join(righe)


REPO_COLAB = "/content/Analisi-climatiche"   # dove la cella 1b clona il repository


def cella(sezione):
    """Testo della cella «⚙️ Avanzate – sezione X» del notebook (form di Colab)."""
    d = SEZIONI[sezione]
    righe = [f"#@title {TITOLO_CELLA.format(sez=sezione, titolo=d['titolo'])} {{ display-mode: \"form\" }}",
             _M + d["descrizione"]]
    for p in d["parametri"]:
        if isinstance(p, str):
            righe.append(p)
            continue
        n, v, ann, desc = p
        righe.append(f"{n} = {_lit(v)}  #@param {ann}" + (f"   # {desc}" if desc else ""))
    righe += [   # il repository va nel percorso anche dopo un riavvio del runtime (la cella 1b lo aggiunge una sola volta)
        "import os, sys",
        f"if os.path.isdir({json.dumps(REPO_COLAB)}) and {json.dumps(REPO_COLAB)} not in sys.path:   # runtime riavviato (per esempio dopo un esaurimento di RAM) senza rieseguire la cella 1b: il repository va rimesso nel percorso",
        f"    sys.path.insert(0, {json.dumps(REPO_COLAB)})",
        "import edh_config as CFG", f"CFG.applica(globals(), {json.dumps(sezione)})   # controlla i valori, calcola i derivati e mostra il riepilogo"]
    return "\n".join(righe)


# ---------------------------------------------------------------- derivati e controlli
def _testo_o_none(x):
    return (x.strip() or None) if isinstance(x, str) else x


def _imposta_sezione_2(ns):
    """Porta nei moduli i valori della sezione 2 (parallelo, scadenze dei servizi, limiti OpenStreetMap): rieseguire la sola cella Avanzate 2 basta, non serve la cella 2.
    Prima questi valori erano congelati quando la cella 2 li applicava (un OSM_MAX_AREA_KM2 cambiato dopo restava a 1000). DATI_DIR e i ganci (nomi in chiaro, scala dei colori,
    font) restano della cella 2."""
    if "PARALLELO_DOWNLOAD" in ns:
        import edh_cache as K
        K.PARALLELO_DOWNLOAD = int(ns["PARALLELO_DOWNLOAD"])
    if any(k in ns for k in ("CACHE_CHUNK_EDH", "CACHE_CHUNK_MAX_GB", "LETTURA_THREAD_IO")):
        import edh_lettura as LET
        LET.configura(cache_chunk=ns.get("CACHE_CHUNK_EDH"), max_gb=ns.get("CACHE_CHUNK_MAX_GB"), io_threads=ns.get("LETTURA_THREAD_IO"))
    if "SCADENZE_SERVIZI_GIORNI" in ns:
        import edh_cache_servizi as CS
        CS.imposta_scadenze(ns["SCADENZE_SERVIZI_GIORNI"])
    if "CACHE_SU_DRIVE" in ns:
        import edh_cache_drive as DRV
        DRV.configura(bool(ns["CACHE_SU_DRIVE"]), (ns.get("CACHE_DRIVE_CARTELLA") or "").strip() or None, ns.get("CACHE_DRIVE_DATI"), ns.get("DATI_DIR"))
    if "OSM_MAX_AREA_KM2" in ns and "OSM_MAX_TESSERE" in ns:
        import edh_osm_guard as OG
        OG.configura(max_area_km2=ns["OSM_MAX_AREA_KM2"], max_tessere=ns["OSM_MAX_TESSERE"])


def _imposta_sezione_5b(ns):
    """Porta nei moduli i valori di rete di Overture (timeout, tentativi, attese, area massima per tessera): letti al momento della chiamata, rieseguire la cella Avanzate 5b basta."""
    if any(k in ns for k in ("OVERTURE_TIMEOUT_S", "OVERTURE_TENTATIVI", "OVERTURE_ATTESA_S")):
        import edh_duckdb_rete as DR
        DR.configura(timeout_s=ns.get("OVERTURE_TIMEOUT_S"), tentativi=ns.get("OVERTURE_TENTATIVI"), attesa_s=ns.get("OVERTURE_ATTESA_S"))
    if "OVERTURE_MAX_AREA_KM2" in ns:
        import edh_overture as OV
        OV.configura(max_area_km2=ns["OVERTURE_MAX_AREA_KM2"])


def deriva(ns, sezione=None):
    """Valori derivati dai parametri avanzati (percorsi vuoti -> None, scelte dei menu -> codici). Modifica ns sul posto."""
    s = sezione
    if s in (None, "2"):
        _imposta_sezione_2(ns)
    if s in (None, "5b"):
        _imposta_sezione_5b(ns)
    if s in (None, "5c"):
        ns["BUILDINGS_PATH"] = _testo_o_none(ns.get("BUILDINGS_PATH"))
        ns["HEIGHT_RASTER"] = _testo_o_none(ns.get("HEIGHT_RASTER_PATH"))
        ns["HEIGHT_COL"] = _testo_o_none(ns.get("HEIGHT_COL"))
        ns["GBA_CONTINENT"] = _testo_o_none(ns.get("GBA_CONTINENT"))
    if s in (None, "5"):
        ns["CLMS_UID"] = _testo_o_none(ns.get("CLMS_DATASET_UID"))
        if "MARGINE_RICERCA_KM" in ns and not _errore_margine(ns["MARGINE_RICERCA_KM"]):
            import edh_margini as MG
            MG.imposta(ns["MARGINE_RICERCA_KM"])   # valore in vigore per ogni funzione chiamata senza margin_km
        ty = ns.get("TCD_YEAR")
        ns["TCD_YEAR"] = "auto" if (isinstance(ty, str) and ty.strip().lower() == "auto") else int(str(ty).strip())   # menu con testo libero: "auto" oppure l'anno come intero
    if s in (None, "6") and ns.get("WBGT_METODO") in ("liljegren", "approssimato"):
        import edh_wbgt_liljegren as WL
        WL.imposta_metodo(ns["WBGT_METODO"])   # metodo in vigore per tutti i calcoli WBGT (indicatori, mappe, report)
    if s in (None, "6") and isinstance(ns.get("WBGT_ALBEDO_SUOLO"), bool):
        import edh_wbgt_liljegren as WL
        WL.imposta_albedo_suolo(ns["WBGT_ALBEDO_SUOLO"])   # albedo di zona nella WBGT al sole (True) oppure 0,45 fisso (False)
    if s in (None, "7b"):
        ns["SCALA_MAPPE_MODE"] = {"storico e futuro (stessa statistica)": "periodi", "storico, futuro e quattro statistiche": "periodi_e_statistiche",
                                  "una scala per ogni mappa (come prima)": "singola"}[ns["SCALA_MAPPE"]]
    if s in (None, "8"):
        ns["EXCEL_ORARIO_MODE"] = {"automatico": "auto", "sì": True, "no": False}[ns["EXCEL_ORARIO"]]
    if s in (None, "9"):
        ns["IMG_MAX_IND"] = int(ns["IMG_MAX_INDICATORI"]) if int(ns["IMG_MAX_INDICATORI"]) > 0 else None
    if s in (None, "10"):
        ns["SERIE_CONTINUA"] = str(ns["SERIE_CMCC"]).startswith("serie continua")
    if s in (None, "11"):
        ns["FRAME_PNG"] = _testo_o_none(ns.get("FRAME_PNG_PATH"))
    return ns


def _errore_margine(v):
    if not _numero(v) or not 0 < v <= 10:
        return "MARGINE_RICERCA_KM: numero maggiore di zero e al massimo 10 km"
    return None


def _numero(x):
    return not isinstance(x, bool) and isinstance(x, (int, float)) and math.isfinite(float(x))


def _intero(x):
    return not isinstance(x, bool) and isinstance(x, int)


def _pesi(ns, gruppi, err):
    for g, nn in gruppi.items():
        v = [ns[n] for n in nn]
        if any(not _numero(x) for x in v):
            err.append(f"pesi {g}: servono numeri")
        elif any(x < 0 for x in v):
            err.append(f"pesi {g}: i valori negativi non sono ammessi")
        elif sum(v) <= 0:
            err.append(f"pesi {g}: almeno un peso deve essere maggiore di zero")


def controlla(ns, sezione):
    """Elenco dei problemi (stringhe in italiano) nei parametri avanzati di una sezione; vuoto se tutto va bene."""
    e = []
    g = ns.get
    if sezione == "2":
        if not _intero(g("PARALLELO_DOWNLOAD")) or g("PARALLELO_DOWNLOAD") not in (1, 2, 3, 4):
            e.append("PARALLELO_DOWNLOAD: da 1 a 4")
        if not isinstance(g("CACHE_CHUNK_EDH", True), bool):
            e.append("CACHE_CHUNK_EDH: True oppure False")
        if not _numero(g("CACHE_CHUNK_MAX_GB", 20)) or g("CACHE_CHUNK_MAX_GB", 20) < 1:
            e.append("CACHE_CHUNK_MAX_GB: numero maggiore o uguale a 1 (GB)")
        if not _intero(g("LETTURA_THREAD_IO", 8)) or not 1 <= g("LETTURA_THREAD_IO", 8) <= 16:
            e.append("LETTURA_THREAD_IO: intero da 1 a 16")
        if g("SCADENZE_SERVIZI_GIORNI") is not None and not isinstance(g("SCADENZE_SERVIZI_GIORNI"), dict):
            e.append("SCADENZE_SERVIZI_GIORNI: None oppure un dizionario {servizio: giorni}")
        if not _numero(g("OSM_MAX_AREA_KM2")) or g("OSM_MAX_AREA_KM2") <= 0:
            e.append("OSM_MAX_AREA_KM2: numero maggiore di zero")
        if not _numero(g("OSM_MAX_TESSERE")) or g("OSM_MAX_TESSERE") < 1 or g("OSM_MAX_TESSERE") != int(g("OSM_MAX_TESSERE")):
            e.append("OSM_MAX_TESSERE: numero intero maggiore o uguale a 1")
        if not isinstance(g("CACHE_SU_DRIVE"), bool):
            e.append("CACHE_SU_DRIVE: True oppure False")
        if not isinstance(g("CACHE_DRIVE_DATI", True), bool):
            e.append("CACHE_DRIVE_DATI: True oppure False")
        c = g("CACHE_DRIVE_CARTELLA")
        if not isinstance(c, str) or not c.strip() or any(x in c for x in ("/", "\\", "..")) or c.strip() in (".", ".."):
            e.append("CACHE_DRIVE_CARTELLA: un nome di cartella semplice (senza / ne ..), per esempio edh_cache_clima")
    elif sezione == "4":
        ua = str(g("USER_AGENT") or "")
        if "INSERISCI-CONTATTO" in ua and (g("AOI_MODE") == "indirizzo" or g("USE_OSM", True)):
            e.append("USER_AGENT: sostituisci INSERISCI-CONTATTO con un contatto reale (richiesto da Nominatim e Overpass)")
        if not _intero(g("ADDRESS_PICK")) or g("ADDRESS_PICK") not in (0, 1, 2, 3, 4):
            e.append("ADDRESS_PICK: da 0 a 4 (i candidati proposti sono al piu 5)")
        if g("AOI_BASEMAP") not in ("stradale", "satellite"):
            e.append("AOI_BASEMAP: stradale oppure satellite")
        if not isinstance(g("AOI_FILE_SENZA_CARICAMENTO"), str):
            e.append("AOI_FILE_SENZA_CARICAMENTO: testo (vuoto = si chiede il caricamento)")
    elif sezione == "5":
        em = _errore_margine(g("MARGINE_RICERCA_KM"))
        if em:
            e.append(em)
        if g("SEZIONI_FITTIZIE") not in ("escludi", "mantieni"):
            e.append("SEZIONI_FITTIZIE: escludi oppure mantieni")
        ty = g("TCD_YEAR")
        if not (ty == "auto" or (_intero(ty) and 2018 <= ty <= 2100) or (isinstance(ty, str) and ty.strip().isdigit() and 2018 <= int(ty) <= 2100)):
            e.append('TCD_YEAR: "auto" oppure un anno intero dal 2018')
        if g("ORDINE_BBOX") not in ("WNES", "NESW"):
            e.append("ORDINE_BBOX: WNES oppure NESW")
        if g("CLMS_RISOLUZIONE") not in ("10m", "100m"):
            e.append("CLMS_RISOLUZIONE: 10m oppure 100m")
        if not _intero(g("CLMS_TIMEOUT_MIN")) or not 1 <= g("CLMS_TIMEOUT_MIN") <= 720:
            e.append("CLMS_TIMEOUT_MIN: intero tra 1 e 720 minuti")
        if not isinstance(g("CLMS_DATASET_UID"), str):
            e.append("CLMS_DATASET_UID: testo (anche vuoto)")
    elif sezione == "5b":
        if g("USE_OSM") and "INSERISCI-CONTATTO" in str(g("USER_AGENT") or ""):
            e.append("USE_OSM attivo: sostituisci INSERISCI-CONTATTO in USER_AGENT (Avanzate – sezione 4) con un contatto reale")
        if not isinstance(g("OVERPASS_MIRRORS"), (list, tuple)) or not g("OVERPASS_MIRRORS"):
            e.append("OVERPASS_MIRRORS: elenco di indirizzi")
        if not isinstance(g("OFFICIAL_SOURCES"), (list, tuple)):
            e.append("OFFICIAL_SOURCES: elenco (anche vuoto)")
        if not isinstance(g("OSPEDALI_OSM_NOME"), bool):
            e.append("OSPEDALI_OSM_NOME: True o False")
        elif g("OSPEDALI_OSM_NOME") and not g("USE_OSM") and "INSERISCI-CONTATTO" in str(g("USER_AGENT") or ""):
            e.append("OSPEDALI_OSM_NOME attivo: sostituisci INSERISCI-CONTATTO in USER_AGENT (Avanzate – sezione 4) con un contatto reale")
        orl = g("OVERTURE_RELEASE")
        if not isinstance(orl, str) or not (orl.strip().lower() == "auto" or re.fullmatch(r"\d{4}-\d{2}-\d{2}\.\d+", orl.strip())):
            e.append("OVERTURE_RELEASE: \"auto\" oppure una release nel formato AAAA-MM-GG.N (per esempio 2026-11-18.0)")
        if not _intero(g("OVERTURE_TIMEOUT_S")) or not 5 <= g("OVERTURE_TIMEOUT_S") <= 3600:
            e.append("OVERTURE_TIMEOUT_S: intero tra 5 e 3600 secondi")
        if not _intero(g("OVERTURE_TENTATIVI")) or not 1 <= g("OVERTURE_TENTATIVI") <= 6:
            e.append("OVERTURE_TENTATIVI: intero tra 1 e 6")
        att = g("OVERTURE_ATTESA_S")
        if not isinstance(att, (list, tuple)) or not att or not all(_numero(x) and 0 <= x <= 600 for x in att):
            e.append("OVERTURE_ATTESA_S: elenco di secondi (tra 0 e 600), per esempio (10, 30, 60)")
        if not _numero(g("OVERTURE_MAX_AREA_KM2")) or g("OVERTURE_MAX_AREA_KM2") < 100:
            e.append("OVERTURE_MAX_AREA_KM2: km2, almeno 100")
        if not _numero(g("OSM_NOME_SOGLIA")) or not 0 < g("OSM_NOME_SOGLIA") <= 100:
            e.append("OSM_NOME_SOGLIA: numero tra 0 (escluso) e 100")
        if not _numero(g("OSM_NOME_DISTANZA_M")) or g("OSM_NOME_DISTANZA_M") <= 0:
            e.append("OSM_NOME_DISTANZA_M: metri, maggiore di zero")
        if not _numero(g("OSM_NOME_DISTACCO")) or g("OSM_NOME_DISTACCO") < 0:
            e.append("OSM_NOME_DISTACCO: numero maggiore o uguale a zero")
        cm = g("COORDINATE_MANUALI_OSPEDALI")
        if not isinstance(cm, dict) or not all(isinstance(v, (list, tuple)) and len(v) == 2 and all(_numero(x) for x in v) and -90 <= v[0] <= 90 and -180 <= v[1] <= 180 for v in cm.values()):
            e.append("COORDINATE_MANUALI_OSPEDALI: dizionario {codice o nome: (lat, lon)} (anche vuoto)")
    elif sezione == "5c":
        # SHADE_SOURCE = file senza percorsi: il file si chiede in applica (edh_caricamento.risolvi_sezione); errore solo se non si ottiene
        for n in ("HEIGHT_FACTOR", "SHADE_RES_M", "GBA_MAX_GB"):
            if not _numero(g(n)) or g(n) <= 0:
                e.append(f"{n}: maggiore di zero")
    elif sezione == "5d":
        if not isinstance(g("RANGE_MOBILITA"), dict):
            e.append("RANGE_MOBILITA: dizionario (anche vuoto)")
        if not isinstance(g("MOBILITA_NEL_RISCHIO"), bool):
            e.append("MOBILITA_NEL_RISCHIO: True o False")
        if not isinstance(g("MOBILITA_PUN_COMUNI"), bool):
            e.append("MOBILITA_PUN_COMUNI: True o False")
        for n in ("PUN_TIMEOUT_S", "PUN_TIMEOUT_RICHIESTA_S"):
            if not _numero(g(n)) or g(n) <= 0:
                e.append(f"{n}: numero di secondi maggiore di zero")
        if not e:
            try:
                import edh_rischio_sottoindici as RM
                RM.applica_override(RM.config_predefinita(), mobilita_attiva=g("MOBILITA_NEL_RISCHIO"), range_mobilita=g("RANGE_MOBILITA") or None)
            except ValueError as ex:
                e.append(f"mobilita: {ex}")
    elif sezione == "5e":
        anni = g("SENTINEL_ANNI")
        if not isinstance(anni, (list, tuple)) or any(not _intero(a) or a < 2016 for a in anni):
            e.append("SENTINEL_ANNI: elenco di anni interi dal 2016 (es. [2023, 2024, 2025]) oppure vuoto")
        ind = g("SENTINEL_INDICATORI")
        if not isinstance(ind, (list, tuple)) or not ind or not set(ind) <= {"ndvi", "lst_giorno", "lst_notte"}:
            e.append("SENTINEL_INDICATORI: elenco con ndvi, lst_giorno e/o lst_notte")
        if not isinstance(g("SOGLIE_NDVI_DA_ISTOGRAMMA"), (bool,)):
            e.append("SOGLIE_NDVI_DA_ISTOGRAMMA: True o False")
        if not _numero(g("SENTINEL_PU_MAX")) or g("SENTINEL_PU_MAX") <= 0:
            e.append("SENTINEL_PU_MAX: maggiore di zero")
        if not isinstance(g("SENTINEL_RASTER"), bool):
            e.append("SENTINEL_RASTER: True o False")
        if g("ALBEDO_FONTE") not in ("sentinel2", "tabella", "modello"):
            e.append("ALBEDO_FONTE: sentinel2, tabella oppure modello")
        tf = g("ALBEDO_TABELLA_FILE")
        if not isinstance(tf, str):
            e.append("ALBEDO_TABELLA_FILE: testo (percorso di un file .csv o .json) oppure vuoto")
        elif tf.strip() and (not tf.strip().lower().endswith((".csv", ".json")) or not os.path.isfile(tf.strip())):
            e.append("ALBEDO_TABELLA_FILE: file .csv o .json esistente, oppure vuoto")
        if g("EMISSIVITA_COSTRUITO") not in ("auto", "clms", "ispra", "worldcover", "nessuno", "sobrino"):
            e.append("EMISSIVITA_COSTRUITO: auto, clms, ispra, worldcover oppure nessuno")
        if g("EMISSIVITA_CLASSI") not in ("tabella", "nessuna"):
            e.append("EMISSIVITA_CLASSI: tabella oppure nessuna")
    elif sezione == "5g":
        p = g("CAMS_PERIODO")
        if p is not None and (not isinstance(p, (list, tuple)) or len(p) != 2 or any(not _intero(a) for a in p) or p[0] > p[1] or p[0] < 2004):
            e.append("CAMS_PERIODO: None oppure [anno_inizio, anno_fine] interi dal 2004 (CAMS copre dal 2004-02)")
        if not _intero(g("CAMS_MAX_PUNTI")) or not 1 <= g("CAMS_MAX_PUNTI") <= 10:
            e.append("CAMS_MAX_PUNTI: intero da 1 a 10")
        if not isinstance(g("CAMS_SCOMPOSIZIONE"), bool):
            e.append("CAMS_SCOMPOSIZIONE: True o False")
        if not _numero(g("CAMS_TIMEOUT_MIN")) or not 1 <= g("CAMS_TIMEOUT_MIN") <= 240:
            e.append("CAMS_TIMEOUT_MIN: minuti da 1 a 240")
    elif sezione == "5b2":
        if not _numero(g("SHADE_MARGIN_M")) or g("SHADE_MARGIN_M") < 0:
            e.append("SHADE_MARGIN_M: zero o piu")
        for n in ("TERRENO_USA", "OMBRA_CON_TERRENO", "OMBRA_TERRENO_COPERNICUS", "QUOTA_CORREGGI_T"):
            if not isinstance(g(n), bool):
                e.append(f"{n}: True o False")
        if not _numero(g("SOGLIA_PENDENZA_DEG")) or not 0 <= g("SOGLIA_PENDENZA_DEG") < 90:
            e.append("SOGLIA_PENDENZA_DEG: gradi da 0 a meno di 90")
        if not _numero(g("QUOTA_GRADIENTE_K_KM")) or not 0 < g("QUOTA_GRADIENTE_K_KM") <= 15:
            e.append("QUOTA_GRADIENTE_K_KM: K/km maggiore di zero e al massimo 15")
    elif sezione == "5f":
        for n in ("ERBA_ANNO", "ACQUA_ANNO"):
            v = g(n)
            if not (v == "auto" or (_intero(v) and 2015 <= v <= 2100)):
                e.append(f"{n}: «auto» oppure un anno intero")
        if not _numero(g("RAGGIO_ACQUA_M")) or g("RAGGIO_ACQUA_M") <= 0:
            e.append("RAGGIO_ACQUA_M: metri maggiori di zero")
        for n in ("ACQUA_TEMPORANEA", "ACQUA_MARE"):
            if not isinstance(g(n), bool):
                e.append(f"{n}: True o False")
    elif sezione == "6":
        if not _intero(g("PAD_CELLS")) or not 0 <= g("PAD_CELLS") <= 3:
            e.append("PAD_CELLS: intero da 0 a 3")
        if g("RISK_METHOD") not in ("geometric", "product", "sum"):
            e.append("RISK_METHOD: geometric, product oppure sum")
        if not _intero(g("SENS_N")) or g("SENS_N") < 10:
            e.append("SENS_N: servono almeno 10 estrazioni per l'analisi di sensibilità")
        if not _numero(g("SENS_SPREAD")) or not 0 < g("SENS_SPREAD") <= 2:
            e.append("SENS_SPREAD deve essere maggiore di 0 e al massimo 2")
        if not _intero(g("PESI_SEED")):
            e.append("PESI_SEED: numero intero")
        if g("WBGT_METODO") not in ("liljegren", "approssimato"):
            e.append("WBGT_METODO: liljegren oppure approssimato")
        if not isinstance(g("WBGT_ALBEDO_SUOLO"), bool):
            e.append("WBGT_ALBEDO_SUOLO: True oppure False")
        r = g("RANGE_FUNZIONI_SENSIBILI")
        if not (isinstance(r, (tuple, list)) and len(r) == 2 and all(_numero(x) for x in r) and 0 <= r[0] < r[1]):
            e.append("RANGE_FUNZIONI_SENSIBILI: (lo, hi) con 0 <= lo < hi, in funzioni sensibili pesate per km2")
        try:
            import edh_scala_pericolo as SP
            SP.valida(g("PERICOLO_OLTRE_SATURAZIONE"), g("PERICOLO_CAP"))
        except ValueError as ex:
            e.append(str(ex))
    elif sezione == "6b":
        if not _numero(g("CAL_BUFFER_KM")) or g("CAL_BUFFER_KM") <= 0:
            e.append("CAL_BUFFER_KM: maggiore di zero")
        if g("CAL_MODE") not in ("timeseries", "maps", "auto"):
            e.append("CAL_MODE: timeseries, maps oppure auto")
        if not _numero(g("CAL_QUOTA_MAX_M")) or g("CAL_QUOTA_MAX_M") <= 0:
            e.append("CAL_QUOTA_MAX_M: deve essere maggiore di zero (metri)")
    elif sezione == "6c":
        for n in ("INDICI_BASE_INIZIO", "INDICI_BASE_FINE"):
            v = str(g(n) or "").strip()
            if v and not v.isdigit():
                e.append(f"{n}: anno (es. 1991) oppure vuoto")
        if not _intero(g("INDICI_LANCET_MIN_GIORNI")) or g("INDICI_LANCET_MIN_GIORNI") not in (2, 3):
            e.append("INDICI_LANCET_MIN_GIORNI: 2 oppure 3")
        for n in ("INDICI_BOOTSTRAP_ZHANG", "INDICI_MENSILI"):   # indici bioclimatici e mensili (sviluppo_indici)
            if not isinstance(g(n), bool):
                e.append(f"{n}: True oppure False")
    elif sezione == "6d":
        if not isinstance(g("RANGE_INDICATORI"), dict):
            e.append("RANGE_INDICATORI deve essere un dizionario (anche vuoto)")
        if not _intero(g("PESI_N_MIN_ZONE")) or g("PESI_N_MIN_ZONE") < 3 or not _intero(g("PESI_MC_N")) or g("PESI_MC_N") < 10 or \
                not _numero(g("PESI_MC_LIMITE")) or not 0 < g("PESI_MC_LIMITE") < 1:
            e.append("PESI_N_MIN_ZONE almeno 3, PESI_MC_N almeno 10, PESI_MC_LIMITE tra 0 e 1 (esclusi)")
    elif sezione == "7b":
        if g("SCALA_MAPPE") not in ("storico e futuro (stessa statistica)", "storico, futuro e quattro statistiche", "una scala per ogni mappa (come prima)"):
            e.append("SCALA_MAPPE: una delle tre scelte del menu")
        if not isinstance(g("RASTER_MAPPA"), bool):
            e.append("RASTER_MAPPA: vero o falso")
        if not _numero(g("RASTER_MARGINE_M")) or not 0 <= g("RASTER_MARGINE_M") <= 2000:
            e.append("RASTER_MARGINE_M: numero da 0 a 2000 (metri)")
        if not _numero(g("RASTER_BILANCIO_MB")) or not 0.5 <= g("RASTER_BILANCIO_MB") <= 20:
            e.append("RASTER_BILANCIO_MB: numero da 0,5 a 20 (MB)")
    elif sezione == "8":
        if g("EXCEL_ORARIO") not in ("automatico", "sì", "no"):
            e.append("EXCEL_ORARIO: automatico, sì oppure no")
    elif sezione == "9":
        if not _intero(g("IMG_MAX_INDICATORI")) or g("IMG_MAX_INDICATORI") < 0:
            e.append("IMG_MAX_INDICATORI: intero da 0 in su (0 = tutti)")
    elif sezione == "10":
        if not str(g("SERIE_CMCC")).startswith(("dati gia scaricati", "serie continua")):
            e.append("SERIE_CMCC: una delle due scelte del menu")
    elif sezione == "11":
        if not isinstance(g("FRAME_PNG_PATH"), str):
            e.append("FRAME_PNG_PATH: percorso (anche vuoto)")
        if not isinstance(g("VALIDAZIONE_PERCORSO"), str):
            e.append("VALIDAZIONE_PERCORSO: percorso (anche vuoto)")
    elif sezione == "13":
        a = g("ERA5_ANNI_MAX")
        if a is not None and (not _intero(a) or a < 1):
            e.append("ERA5_ANNI_MAX: numero intero >= 1 oppure None (tutti gli anni della finestra storica)")
        b = g("ERA5_BLOCCO_ANNI")
        if b is not None and (not _intero(b) or b < 1):
            e.append("ERA5_BLOCCO_ANNI: numero intero >= 1 oppure None (automatico)")
        if g("ERA5_WORKERS") not in (1, 2) or isinstance(g("ERA5_WORKERS"), bool):
            e.append("ERA5_WORKERS: 1 (sincrono) o 2")
    elif sezione == "pesi":
        _pesi(ns, {"caldo diurno e notturno (H)": ("PESO_SI_CALDO_DIURNO", "PESO_SI_CALDO_NOTTURNO"),
                   "esposizione (E)": ("PESO_E_DENSITA", "PESO_E_FUNZIONI_SENSIBILI"),
                   "vulnerabilità (V)": ("PESO_V_ANZIANI", "PESO_V_IMPERMEABILIZZAZIONE", "PESO_V_VERDE"),
                   "categorie di funzioni sensibili": ("PESO_CAT_OSPEDALE", "PESO_CAT_SCUOLA", "PESO_CAT_STRUTTURA_ANZIANI")}, e)
        for n in ("MOBILITA_PESO_E", "MOBILITA_PESO_V", "NDVI_PESO_IN_V", "NDVI_PESO_SUOLO_VERDE", "ERBA_PESO_SUOLO_VERDE"):
            if not _numero(g(n)) or g(n) < 0:
                e.append(f"{n}: numero non negativo")
        for n in ("PESI_INDICATORI", "PESI_MOBILITA"):
            if not isinstance(g(n), dict):
                e.append(f"{n}: dizionario (anche vuoto)")
        if g("PESI_METODO") not in ("preimpostati", "uguali", "entropia", "critic", "monte_carlo"):
            e.append("PESI_METODO: preimpostati, uguali, entropia, critic oppure monte_carlo")
        if not e:
            try:
                import edh_rischio_sottoindici as RM
                RM.da_namespace(ns)   # nomi sconosciuti in PESI_INDICATORI o PESI_MOBILITA, pesi non finiti, gruppi a somma zero
            except ValueError as ex:
                e.append(f"pesi: {ex}")
    else:
        raise KeyError(f"Sezione senza parametri avanzati: {sezione!r} (valide: {', '.join(TUTTE)})")
    return e


def tabella(ns, sezione=None):
    """DataFrame Sezione, Parametro, Valore, Predefinito (si/no) dei parametri avanzati."""
    import pandas as pd
    righe = []
    for s in ([sezione] if sezione else TUTTE):
        for n, v0, _a, _d in _voci(s):
            v = ns.get(n, v0)
            uguale = v == v0 or (v in (None, "") and v0 in (None, ""))   # i percorsi vuoti diventano None (deriva)
            righe.append({"Sezione": s, "Parametro": n, "Valore": _lit(v), "Predefinito": "sì" if uguale else "no (modificato)"})
    return pd.DataFrame(righe)


def _mostra(df, titolo):
    try:
        from IPython.display import display
        print(titolo)
        display(df.drop(columns=["Sezione"]))
    except Exception:
        print(titolo)
        print(df.drop(columns=["Sezione"]).to_string(index=False))


def _titolo_sezione(sezione):
    if sezione == "pesi":
        return "Sezione «Pesi» della cella di configurazione"
    return TITOLO_CELLA.format(sez=sezione, titolo=SEZIONI[sezione]["titolo"])


def applica(ns, sezione, mostra=True):
    """Controlla i parametri avanzati della sezione (ValueError con l'elenco dei problemi), calcola i derivati e, se mostra, stampa il riepilogo."""
    mancanti = [n for n in nomi(sezione) if n not in ns]
    if mancanti:
        raise ValueError(f"{_titolo_sezione(sezione)}: parametri mancanti {mancanti}")
    err = controlla(ns, sezione)
    if err:
        raise ValueError(f"{_titolo_sezione(sezione)}: valori non validi:\n - " + "\n - ".join(err))
    deriva(ns, sezione)
    if sezione in ("5b", "5c", "5d", "11"):
        import edh_caricamento as CAR
        try:
            CAR.risolvi_sezione(ns, sezione)   # opzione attiva e file mancante: finestra di caricamento (Colab) o domanda da terminale
        except FileNotFoundError as ex:
            raise ValueError(f"{_titolo_sezione(sezione)}: valori non validi:\n - {ex}") from None
    if mostra and sezione == "pesi":
        import edh_pesi_modello as PW
        t = tabella(ns, sezione)
        _mostra(PW.tabella_testo(PW.tabella_da_namespace(ns)).assign(Sezione=""),
                f"Pesi del modello: {len(t)} parametri, {int((t['Predefinito'] != 'sì').sum())} modificati rispetto ai predefiniti. Quota normalizzata = peso / somma dei pesi del gruppo.")
    elif mostra:
        t = tabella(ns, sezione)
        n_mod = int((t["Predefinito"] != "sì").sum())
        _mostra(t, f"Avanzate – sezione {sezione}: {len(t)} parametri, {n_mod} modificati rispetto ai predefiniti.")
    return ns


def completa(ns):
    """Imposta i predefiniti dei parametri avanzati non ancora definiti in ns e calcola i derivati. Ritorna l'elenco dei nomi impostati.
    Chiamata dalla cella 1b: se si salta una cella Avanzate, la sezione usa i predefiniti invece di fermarsi con NameError."""
    nuovi = []
    for n, v in predefiniti().items():
        if n not in ns:
            ns[n] = v
            nuovi.append(n)
    for n, (v, _d) in SEMPRE_ATTIVI.items():
        ns.setdefault(n, v)
    deriva(ns)
    return nuovi


def sempre_attivi_testo():
    """Righe descrittive delle opzioni sempre attive (per il riepilogo della configurazione e i documenti)."""
    return [f"{n} = {v!r}: {d}" for n, (v, d) in SEMPRE_ATTIVI.items()]
