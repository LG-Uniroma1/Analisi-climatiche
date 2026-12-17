# Manuale del notebook `pipeline_unica_edh.ipynb`

Revisione del 09/12/2026 (ramo `sviluppo_notebook`, poi fuso in `sviluppo`; aggiornato il 10/12/2026, ora allineato a `main`). Il notebook si apre in Colab dal link in testa; si eseguono le celle in ordine. Il manuale completo del software (introduzione, architettura, tutte le formule, configurazione, output, limiti e riferimenti) è in `docs/MANUALE_SOFTWARE.docx`, generato dal codice con `python3 tools/genera_manuale.py`.

## Struttura

- **Configurazione** (`c00cfg001`): solo i parametri essenziali (area, periodi, radiazione/UTCI, impermeabilizzazione, testi del report, interruttori delle uscite, `RUN_ERA5` ed `ERA5_COMPLETA`, cartelle). Stampa un riepilogo con il gruppo «Sempre attivi».
- **Sempre attivi** (non sono piu opzioni; la variabile resta, fissa nel codice, perche la leggono le celle e i test; elenco in `edh_config.SEMPRE_ATTIVI`):
  - `RISPARMIA_RAM = True`: dati orari su disco, letti un anno alla volta (risultati identici, `docs/MEMORIA.md`);
  - `RISCARICA = False`: la cache per anno e l'indice della cache sono sempre usati; nessuna cella riscarica anni e variabili gia presenti (`test_nessun_riscarico.py`); per forzare un nuovo download si cancella la cartella `/content/edh_cache` (o il solo anno);
  - `RUN_MOBILITA = True`: la 5d gira sempre; i pesi si impostano nella sezione «Pesi» della configurazione (motivazioni in `docs/MOBILITA.md`);
  - `RUN_SENTINEL = True`: la 5e gira sempre; senza i Secrets `CDSE_CLIENT_ID`/`CDSE_CLIENT_SECRET` si salta con un messaggio, senza errore.
  - `RUN_CAMS = True`: la 5g gira sempre; senza il Secret `ADS_API_KEY` si salta con un messaggio, senza errore (resta la scomposizione di Erbs).
- **Nuovi predefiniti**: il modello di rischio è solo quello a sotto-indici (il `legacy` e la sua opzione `MODELLO_RISCHIO` sono stati rimossi il 10/12/2026), `MOBILITA_NEL_RISCHIO = True`, `MOBILITA_PESO_E = 0,05` e `MOBILITA_PESO_V = 0,10` (E ridotto da 0,10 il 10/12/2026). La correzione QDM resta opzionale (`ERA5_COMPLETA = False`).
- **Avanzate – sezione X**: una cella-form subito prima della cella che esegue la sezione, con descrizione breve; i valori predefiniti sono quelli di `edh_config.SEZIONI` (il test `test_config_notebook.py` verifica che cella e modulo coincidano). Ogni cella chiama `CFG.applica(globals(), "X")`, che controlla i valori (messaggio «⚙️ Avanzate – sezione X: ... valori non validi») e mostra i parametri modificati rispetto ai predefiniti. I pesi sono nella cella di configurazione (sezione «Pesi», errore «Sezione «Pesi» della cella di configurazione: valori non validi»). Se una cella Avanzate non e stata eseguita, la 1b (`CFG.completa(globals())`) imposta i predefiniti mancanti, cosi le sezioni non falliscono per una variabile assente.

## Come ottenere le chiavi (13/12/2026; manuale utente, paragrafo 2.1.1)

Ogni chiave si copia poi nei Secrets di Colab con il nome indicato, senza scriverla nelle celle. I link sono le pagine ufficiali dei servizi (controllati il 13/12/2026): le schermate possono cambiare.

**EDH_TOKEN** (Earth Data Hub, obbligatorio)

1. Registrarsi alla piattaforma Destination Earth: <https://platform.destine.eu>.
2. Aprire le impostazioni dell'account di Earth Data Hub, <https://earthdatahub.destine.eu/account-settings>, sezione «My personal access tokens»: copiare il token predefinito o crearne uno nuovo.
3. I dati climatici del progetto sono ad accesso riservato: serve l'accesso potenziato, che si chiede da <https://platform.destine.eu/access-policy-upgrade/> (senza, le richieste ricevono l'errore 403). Guida all'accesso: <https://earthdatahub.destine.eu/docs/data-access.html>.

**CDSE_CLIENT_ID e CDSE_CLIENT_SECRET** (client OAuth del Copernicus Data Space Ecosystem)

1. Creare un account su <https://dataspace.copernicus.eu>.
2. Aprire il dashboard di Sentinel Hub, <https://shapps.dataspace.copernicus.eu/dashboard/>, poi User Settings e la sezione «OAuth clients», pulsante Create.
3. Dare un nome, scegliere il tipo di concessione «Client Credentials» e una scadenza (o nessuna), poi «Create client».
4. Copiare subito l'ID del client (CDSE_CLIENT_ID) e il secret (CDSE_CLIENT_SECRET): il secret si vede una sola volta. Guida: <https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Overview/Authentication.html>.

**CLMS_SERVICE_KEY** (Copernicus Land Monitoring Service)

1. Registrarsi o accedere con EU Login da <https://land.copernicus.eu> (un account del Data Space Ecosystem non vale).
2. Aprire «My settings», sezione «API Tokens», scegliere «Create new Token» e dargli un nome.
3. Copiare tutto il contenuto JSON del token (si mostra una sola volta) e incollarlo per intero nel Secret. Guida: <https://land.copernicus.eu/en/how-to-guides/how-to-download-spatial-data/how-to-create-api-tokens>.

**ADS_API_KEY** (Atmosphere Data Store, radiazione CAMS)

1. Registrarsi all'account ECMWF su <https://ads.atmosphere.copernicus.eu>.
2. Copiare la chiave dalla pagina del profilo, <https://ads.atmosphere.copernicus.eu/profile>, oppure da <https://ads.atmosphere.copernicus.eu/how-to-api>.
3. Accettare una sola volta la licenza in fondo alla scheda Download di <https://ads.atmosphere.copernicus.eu/datasets/cams-solar-radiation-timeseries?tab=download>: senza questa accettazione le richieste falliscono.
4. Creare il Secret di Colab ADS_API_KEY con la sola chiave, senza la riga url.

**GH_TOKEN** (token GitHub a sola lettura, perché il repository è privato)

1. Su GitHub aprire Settings, Developer settings, Personal access tokens, «Fine-grained tokens», «Generate new token»: <https://github.com/settings/personal-access-tokens/new>.
2. Dare un nome e una scadenza; come Resource owner scegliere LG-Uniroma1; in «Repository access» scegliere «Only select repositories» e indicare Analisi-climatiche.
3. In «Permissions», sezione Repository, impostare Contents su «Read-only» (Metadata in sola lettura è automatico), poi «Generate token» e copiare il valore. Guida: <https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens>.

## Area di studio da file e altri file d'ingresso

Con `AOI_MODE = "file"` la cella 4a legge le zone con `edh_caricamento.chiedi_zone(AOI_FILE_SENZA_CARICAMENTO)` e **chiede sempre di caricare il file** (dal 13/12/2026 `FILE_PATH` non esiste più nella cella di configurazione). Non cerca e non riusa file nelle cartelle locali, nemmeno se un file con lo stesso nome è già in `/content` o in `/content/ingressi`.

- In Colab apre la finestra di caricamento (`google.colab.files.upload`).
- In Jupyter o da terminale chiede il percorso con `input()` e lo controlla: deve esistere e avere un'estensione ammessa. Ci sono 3 tentativi; con invio si annulla. Il file indicato (per uno Shapefile anche `.dbf`, `.shx`, `.prj` con lo stesso nome) viene copiato nella cartella del caricamento.
- Ogni caricamento va in una sottocartella univoca della cartella di sessione: `/content/ingressi/sessione_<data-ora>_<codice>/aoi_<ora>_<codice>/` (fuori da Colab `./ingressi/...`). Un secondo caricamento non sovrascrive il primo e non si confonde con file vecchi; uno ZIP si estrae nella stessa sottocartella.
- In un'esecuzione non interattiva, o con la variabile d'ambiente `EDH_CARICAMENTO=no`, non chiede nulla e si ferma con un messaggio che indica `AOI_FILE_SENZA_CARICAMENTO`.
- `AOI_FILE_SENZA_CARICAMENTO` (Avanzate – sezione 4, vuoto per default): solo per esecuzioni riproducibili o non interattive fuori da Colab. Con un percorso la cella **salta la richiesta** e usa quel file (che deve esistere ed avere un'estensione ammessa, altrimenti errore); lo scrive nel messaggio. È tenuto perché senza di esso un'esecuzione automatica (terminale senza utente, test, rilancio identico di un'analisi) non potrebbe usare il modo «file».
- La provenienza è in `zones.attrs["caricamento"]` (`origine`: finestra di Colab, percorso da terminale o file dell'opzione; `file`: percorso salvato).
- Formati ammessi:
  - GeoPackage: con più layer si sceglie da un elenco;
  - GeoJSON;
  - Shapefile sciolto: in Colab si selezionano insieme `.shp`, `.dbf`, `.shx` e `.prj`;
  - ZIP che contiene uno di questi, anche in una sottocartella. Con più file nello ZIP si sceglie da un elenco; le voci con percorsi pericolosi (`../`, percorsi assoluti, collegamenti) non si estraggono mai.
- Senza `.prj` si ipotizza EPSG:4326 e lo si dichiara. Se le coordinate non sono in gradi, la lettura si ferma con un errore invece di fare un'ipotesi sbagliata.
- Le zone vengono riproiettate in EPSG:4326, le geometrie non valide sono riparate con `make_valid`, punti e linee vengono esclusi (con avviso) e l'area totale deve essere maggiore di zero.
- L'identificativo della zona viene dalla prima colonna con valori univoci tra `zone_id`, `name`, `nome`, `zona`, `id`, `codice`, `cod`, `label` (la stessa regola di `edh_climate.zones_from_file`, `ID_COL_CANDIDATE`). Se non c'è, le zone si numerano Z01, Z02, ...
- Lo stesso lettore vale per `P.prepare_zones(percorso)`.

Altri ingressi a file (invariati, a differenza delle zone): se il percorso indicato esiste si usa senza chiedere; si chiede il file solo quando l'opzione è attiva e il file manca. Un parametro vuoto vuol dire opzione non attiva e non si chiede nulla.

| Parametro | Quando si chiede | Estensioni | Dove |
|---|---|---|---|
| `IMPERVIOUS_TIF_PATH` | indicato ma inesistente (vuoto = API CLMS o ripiego ISPRA) | .tif, .tiff | cella 5 |
| `OFFICIAL_SOURCES` | una voce con `path` inesistente | .csv, .txt, .xls, .xlsx, .ods | Avanzate 5b |
| `BUILDINGS_PATH` / `HEIGHT_RASTER_PATH` | `SHADE_SOURCE = "file"` e nessuno dei due esiste; uno ZIP di edifici viene estratto | edifici: gpkg, geojson, shp, zip; altezze: .tif | Avanzate 5c |
| `MOBILITA_PUN_CSV` | indicato ma inesistente | .csv, .txt | Avanzate 5d |
| `MOBILITA_GTFS_ZIP` | indicato ma inesistente | .zip | Avanzate 5d |
| `FRAME_PNG_PATH` | indicato ma inesistente | .png, .jpg | Avanzate 11 |
| `VALIDAZIONE_PERCORSO` | indicato come file `.json` inesistente (una cartella non si chiede) | .json | Avanzate 11 |

Provato in sandbox con file sintetici, con Colab simulato e con il terminale simulato; non provato nel Colab reale.

## Sezione «Pesi» (cella di configurazione)

Dal 10/12/2026 tutti i pesi del modello stanno in un solo blocco «Pesi del modello» della cella di configurazione (non più sparsi nelle Avanzate 5d, 5e, 6 e 6d): `PESO_SI_CALDO_DIURNO`/`PESO_SI_CALDO_NOTTURNO` (H, 0,60/0,40), `PESI_INDICATORI` (interni dei sotto-indici di H), `PESO_E_DENSITA`, `PESO_E_FUNZIONI_SENSIBILI`, `MOBILITA_PESO_E` (E), `PESO_V_ANZIANI`, `PESO_V_IMPERMEABILIZZAZIONE`, `PESO_V_VERDE`, `MOBILITA_PESO_V`, `NDVI_PESO_IN_V` (V), `PESO_CAT_OSPEDALE`/`PESO_CAT_SCUOLA`/`PESO_CAT_STRUTTURA_ANZIANI` (servizi), `PESI_MOBILITA` (interni della mobilità), `NDVI_PESO_SUOLO_VERDE`, `ERBA_PESO_SUOLO_VERDE` (suolo e verde), `PESI_METODO`. La cella 1b controlla i valori (`CFG.applica(globals(), "pesi")`) e mostra la tabella con la quota normalizzata di ogni voce (esempio: E, densità 0,5 / 1,05 = 47,6 %). La stessa tabella è nel report, sezione «Rischio per sotto-indice», n.1 «Pesi, metodo e indicatori» (`edh_pesi_modello`, `test_pesi_modello.py`). I pesi sono scelte di progetto non validate. Con `MOBILITA_NEL_RISCHIO = False` le voci di mobilità sono escluse dalle quote.

`MARGINE_RICERCA_KM` (Avanzate, sezione 5; predefinito 1 km) è il margine unico di tutte le ricerche di dati attorno alle zone; i margini con significato diverso (raggi 300/500 m, `SHADE_MARGIN_M`, `CAL_BUFFER_KM`, `PAD_CELLS`) restano separati. Tabella e motivazione in `docs/MARGINI.md`.

## Parametri avanzati per sezione

| Sezione | Titolo | Parametri |
|---|---|---|
| 2 | moduli di supporto, cache e download | `NOMI_IN_CHIARO`, `SCALA_COLORI`, `PARALLELO_DOWNLOAD`, `CACHE_SU_DRIVE`, `CACHE_DRIVE_CARTELLA`, `CACHE_DRIVE_DATI`, `SCADENZE_SERVIZI_GIORNI`, `OSM_MAX_AREA_KM2`, `OSM_MAX_TESSERE` |
| 4 | area di studio | `USER_AGENT`, `ADDRESS_PICK`, `AOI_BASEMAP`, `ANTEPRIMA_AREA` |
| 5 | dati aperti | `MARGINE_RICERCA_KM`, `SEZIONI_FITTIZIE`, `TCD_YEAR`, `CLMS_USA`, `CLMS_RISOLUZIONE`, `ORDINE_BBOX`, `CLMS_TIMEOUT_MIN`, `CLMS_DATASET_UID` |
| 5b | funzioni sensibili | `USE_OSM`, `OVERPASS_MIRRORS`, `OFFICIAL_SOURCES`, `OVERTURE_RELEASE` (`"auto"` predefinito = ultima release di Overture Maps Places con il tema places, scoperta all'esecuzione dal catalogo STAC ufficiale con cache di 7 giorni; se la scoperta fallisce si usa la release predefinita di ripiego con un avviso; oppure una release fissa AAAA-MM-GG.N per la riproducibilità, con avviso se Overture l'ha rimossa dal bucket; release usata e modo sono nel manifest e nel report), `OSPEDALI_OSM_NOME` (ospedali del Ministero non localizzati: ricerca per nome su OpenStreetMap, una piccola richiesta Overpass con cache; le strutture trovate così sono «da verificare» nel report e nella mappa), `OSM_NOME_SOGLIA` (somiglianza minima, 85), `OSM_NOME_DISTANZA_M` (distanza massima dalla via geocodificata, 500 m), `OSM_NOME_DISTACCO` (distacco minimo sul secondo candidato, 5), `COORDINATE_MANUALI_OSPEDALI` ({codice o nome: (lat, lon)}, precedenza su tutto). Ordine: coordinate manuali → indirizzo → Overture per nome → OSM per nome |
| 5b2 | terreno: quota, pendenza ed esposizione | `TERRENO_USA`, `OMBRA_CON_TERRENO`, `OMBRA_TERRENO_COPERNICUS`, `SOGLIA_PENDENZA_DEG`, `QUOTA_CORREGGI_T` (attiva di default, solo con la quota reale della cella del clima: corregge le serie orarie di temperatura e punto di rugiada per ogni coppia zona-cella prima degli indicatori, nella sezione 6; costa tempo e usa una cache per coppia), `QUOTA_GRADIENTE_K_KM`, `SHADE_MARGIN_M` (vedere `docs/TERRENO.md`) |
| 5c | ombreggiamento da edifici | `BUILDINGS_PATH`, `HEIGHT_RASTER_PATH`, `HEIGHT_COL`, `HEIGHT_FACTOR`, `SHADE_RES_M`, `GBA_CONTINENT`, `GBA_MAX_GB` |
| 5d | accessibilità e mobilità | `MOBILITA_PUN_CSV`, `MOBILITA_PUN_COMUNI`, `PUN_TIMEOUT_S`, `PUN_TIMEOUT_RICHIESTA_S`, `MOBILITA_GTFS_ZIP`, `MOBILITA_NEL_RISCHIO`, `RANGE_MOBILITA` |
| 5e | osservazioni satellitari | `SENTINEL_ANNI`, `SENTINEL_INDICATORI`, `SENTINEL_PU_MAX`, `SOGLIE_NDVI_DA_ISTOGRAMMA`, `SENTINEL_RASTER` (raster NDVI e LST per la 7b, predefinito `True`, costa PU dentro `SENTINEL_PU_MAX`), `ALBEDO_FONTE` (`sentinel2` predefinito: albedo a onde corte misurata da Sentinel-2 nella radiazione riflessa della Tmr, con credenziali Copernicus e `WITH_RADIATION`, anche senza correzione di quota (coppie zona-cella con DT = 0), altrimenti ripiego dichiarato prima sulla tabella per classe di superficie, poi sul modello; `tabella` (dal 12/12/2026) = albedo di zona dalla tabella per classe (alberi, arbusti, prato e coltivo, costruito, suolo nudo, acqua: basso, centro, alto con fonte e nota; frazioni di classe di ESA WorldCover dal ritaglio in cache dell'emissività, senza Sentinel-2; con un solo ritaglio da leggere se manca); `modello` = albedo implicita del Climate DT, tabella non usata), `ALBEDO_TABELLA_FILE` (vuoto = tabella predefinita; percorso di un file CSV o JSON con colonne `classe`, `albedo_basso`, `albedo_centro`, `albedo_alto`, `eps_basso`, `eps_centro`, `eps_alto`, `fonte` obbligatoria, `nota`, che sostituisce le classi presenti; file non valido = errore chiaro; dal 13/12/2026 l'emissività per classe entra nella LST per la parte non costruita, vedi `EMISSIVITA_CLASSI`), `EMISSIVITA_COSTRUITO` (`auto` predefinito: emissività della LST diurna Landsat per pixel = quota costruita x 0,964 + resto x Sobrino, con la quota costruita dalla prima fonte che copre le zone tra Copernicus HRL Imperviousness Density 2024 (stessa chiave CLMS della sezione 5), consumo di suolo ISPRA 2024 (solo Italia, consumo permanente) ed ESA WorldCover 2021; `clms`, `ispra`, `worldcover` = una sola fonte; `nessuno` = Sobrino senza correzione, `sobrino` è un sinonimo; fonte e anno usati nel manifest e nel report, ripiego silenzioso dichiarato; la LST notturna SLSTR non cambia), `EMISSIVITA_CLASSI` (`tabella` predefinito dal 13/12/2026: la parte non costruita del pixel usa le emissività per classe di superficie (alberi, arbusti, prato e coltivo, suolo nudo, acqua; banda 31 di MODIS; corrispondenze IGBP-WorldCover ipotesi dichiarate) mediate sui sotto-pixel WorldCover, con ritaglio dalla cache o una lettura dei tasselli pubblici; la formula del costruito (0,964) non cambia; `nessuna` = Sobrino sui pixel non costruiti; senza effetto con `EMISSIVITA_COSTRUITO = nessuno`) |
| 5g | radiazione solare CAMS (frazione diretta e confronto con il modello) | `CAMS_PERIODO`, `CAMS_MAX_PUNTI`, `CAMS_SCOMPOSIZIONE`, `CAMS_TIMEOUT_MIN`; Secret di Colab `ADS_API_KEY` (senza chiave la sezione salta con un messaggio e resta Erbs); vedere `docs/CAMS.md` |
| 5f | copertura erbacea e corpi idrici | `ERBA_ANNO`, `ACQUA_ANNO`, `RAGGIO_ACQUA_M`, `ACQUA_TEMPORANEA`, `ACQUA_MARE` (peso erba `ERBA_PESO_SUOLO_VERDE` nel blocco «Pesi del modello»; vedere `docs/ERBA_ACQUA.md`) |
| 6 | pesi e metodo del rischio | `PAD_CELLS`, `RISK_METHOD`, `RANGE_FUNZIONI_SENSIBILI` (scala assoluta dei servizi sensibili, predefinito `(0.0, 16.5)` funzioni pesate per km²; `docs/RANGE_FUNZIONI_SENSIBILI.md`), `SENS_N`, `SENS_SPREAD`, `PESI_SEED`, `PERICOLO_OLTRE_SATURAZIONE`, `PERICOLO_CAP` |
| 6b | campione ampio e calibrazione dei range | `CAL_BUFFER_KM`, `CAL_MODE`, `APPLY_CALIBRATED`, `CAL_SOTTOINDICI`, `CAL_PARZIALI`, `CAL_QUOTA_MAX_M` |
| 6c | nuovi indici giornalieri | `INDICI_BASE_INIZIO`, `INDICI_BASE_FINE`, `INDICI_LANCET_MIN_GIORNI`, `INDICI_NEL_REPORT` |
| 6d | rischio a sotto-indici | `PESI_N_MIN_ZONE`, `PESI_MC_N`, `PESI_MC_LIMITE`, `RANGE_INDICATORI` |
| 7b | mappa per cella | `SCALA_MAPPE`, `INDICI_NELLA_MAPPA`, `RASTER_MAPPA`, `RASTER_MARGINE_M`, `RASTER_BILANCIO_MB` |
| 8 | Excel | `EXCEL_ORARIO` |
| 9 | immagini PNG | `IMG_MAX_INDICATORI` |
| 10 | grafici CMCC | `SERIE_CMCC` |
| 11 | report Word | `FRAME_PNG_PATH`, `VALIDAZIONE_PERCORSO` |
| 13 | validazione ERA5 | `ERA5_ANNI_MAX`, `ERA5_BLOCCO_ANNI`, `ERA5_WORKERS` |

## Uscite principali

- Mappe di esposizione e vulnerabilita (7c): una mappa per tema a larghezza utile di pagina (`esposizione_<tema>.png`, sfondo Esri, legenda sotto, attribuzione, valori d'area in didascalia), nel report e come PNG separati; la tavola a 6 pannelli (`esposizione.png`, parametro `ESPOSIZIONE_PANORAMICA`) e stata eliminata il 10/12/2026 e la sezione 7c non ha piu parametri avanzati. Senza raster HRL l'impermeabilizzazione usa il consumo di suolo ISPRA 2024 come proxy, con titolo «Impermeabilizzazione: consumo di suolo ISPRA 2024 (proxy)» e nota sulla fonte; con `IMPERVIOUS_TIF_PATH` si usa il raster HRL Imperviousness indicato.
- Ordine delle ultime sezioni: 10 (grafici CMCC), **13a e 13 (diagnostica e validazione ERA5)**, 11 (report Word), 12 (ZIP), 14 (test). La validazione sta prima del report perche il report integra `validazione_era5/validazione.json` (o il rapporto indicato con `VALIDAZIONE_PERCORSO`, «Avanzate – sezione 11»); con `ERA5_COMPLETA = True` la 13 imposta `out["qdm"]` (`edh_pipeline.stato_qdm`), letto dal report nei «Limiti dell'approccio».
- Aggiornamenti del 14/12/2026 (celle 2, 5e, 6, 13): `PARALLELO_DOWNLOAD` vale 4 per impostazione predefinita (scende da solo dopo un errore); in `performance.json` `lettura_cache` è la sola lettura dei file in cache e `download_parete` i secondi di orologio con un download attivo. La 5e stampa «Passo e PU»: l'NDVI resta a 10 m e passa a 20 o 30 m solo se la stima delle PU (con il rapporto PU lette/stimate) supera `SENTINEL_PU_MAX`; passo usato, PU e elenco per richiesta sono nel report, nel manifest (voce `sentinel`) e nel meta. `WBGT_ALBEDO_SUOLO = True` (Avanzate 6) usa l'albedo di zona nella WBGT. Nella 13 il report mostra due tabelle degli indici a soglia, la media dei conteggi per cella (usata dal rischio) e il conteggio sulla serie d'area, con il numero di celle e l'avviso se le celle del modello sono più di 4. Con `ERA5_COMPLETA = True` un riavvio del runtime per RAM esaurita non fa più fallire le celle Avanzate con «No module named edh_config»: rimettono da sole il repository nel percorso; la cella 1b va comunque rieseguita per ricostruire le variabili.
- Aggiornamento del 14/12/2026 (cella 2, OpenStreetMap a tessere): un rettangolo OpenStreetMap oltre `OSM_MAX_AREA_KM2` (limite per tessera, predefinito 1000 km²) non ferma più la pipeline. La fase 5b (strutture sensibili, ripiego OpenStreetMap con `USE_OSM`) e la ricerca degli ospedali per nome lo dividono in tessere di lato al massimo 15 km, interrogano solo quelle che toccano le zone più il margine (al massimo `OSM_MAX_TESSERE`, predefinito 40), una alla volta con pausa, con cache per tessera, unendo i duplicati per id OSM. Una tessera non ottenuta rende l'esito parziale: tessere mancanti nel manifest (voce `osm_tessere`) e nel report. Quali celle rieseguire dopo una modifica nella sezione 2: per `PARALLELO_DOWNLOAD`, `SCADENZE_SERVIZI_GIORNI`, `OSM_MAX_AREA_KM2` e `OSM_MAX_TESSERE` basta la sola cella «Avanzate – sezione 2» (i valori sono letti a ogni chiamata); per `DATI_DIR`, `NOMI_IN_CHIARO`, `SCALA_COLORI` e `RUN_CMCC` va rieseguita anche la cella 2. Provato con risposte simulate, non su Overpass reale.
- Aggiornamento del 16/12/2026 (celle 2 e 6-0, cache): la cache copre un'area anche con l'unione di piu file e, se l'area sporge, scarica solo le celle mancanti (prima riscaricava l'intero anno e l'intera area: caso reale con il bordo ovest spostato di 0,006 gradi); il log stampa il motivo per ogni anno non in cache; la cella 6-0 (`edh_cache.diagnostica(zones)`) mostra la cache e il confronto con l'area, senza scaricare. Nuovo parametro `CACHE_SU_DRIVE` (Avanzate 2, spento di default, solo Colab): Drive e uno specchio della cache locale (all'avvio ripristina i file mancanti, dopo ogni download copia i nuovi, dichiara i MB; un errore di Drive non ferma la pipeline). Provato solo con dati sintetici e Drive simulato. Dettagli in `docs/CACHE.md`.
- Aggiornamento del 17/12/2026 (celle 2, 6-1, 6, 6d, 12, 13-1, 13; copia incrementale su Drive e avanzamento): con `CACHE_SU_DRIVE = True` la cache e copiata su Drive **durante** il download (dopo ogni anno scaricato, in sfondo, senza rallentare) e non piu solo a fine estrazione: un runtime ricreato a meta delle 6 ore non perde piu il lavoro. All'avvio (cella 2, dopo il montaggio di Drive) i file mancanti sono ripristinati **prima** del piano della cache e la cella stampa «ripristinati N file da Drive»; un errore di montaggio e un avviso e non ferma la pipeline. Elenco di cio che si copia: tutti i `.nc` della cache EDH (modello a griglia fine, radiazione a griglia standard `std/`, ERA5, cartelle per punto, statiche), i risultati per coppia della correzione di quota (`quota_serie`) e, con il nuovo `CACHE_DRIVE_DATI = True` (Avanzate 2), `DATI_DIR` (cache Sentinel con PU e contatore di quota, CAMS, OSM, ISTAT) fino a 500 MB per file e 3000 MB in tutto. **Non** si copiano: `indice_cache.json` (si ricostruisce dai file), `_viste`, `_quarantena`, temporanei e file nascosti, `OUTDIR` (si scarica con lo ZIP). Nuove celle **6-1** e **13-1** (solo download, opzionali, nessun parametro nuovo): scaricano solo cio che manca con lo stesso piano della 6 e della 13, con avanzamento (anni su totali, MB, velocita, tempo residuo, percentuale), riavviabili e interrompibili con sicurezza; la 6 e la 13 poi leggono dalla cache. La cella 6 stampa le fasi con percentuale e tempo (lettura per anno N/M, indicatori, correzione di quota, albedo, radiazione, esportazione; la 6d il rischio): in Colab una riga che si aggiorna, altrove una riga a intervalli. Il notebook passa da 82 a 84 celle. Provato con dati sintetici, Drive e `google.colab` simulati; non provato: Colab, Drive reale, dati EDH reali. Dettagli in `docs/CACHE.md` e `docs/SAL_2026-12-17_cache_drive_incrementale_e_avanzamento.md`.
- Report Word (11), Excel (8), PNG (9), grafici CMCC (10), ZIP (12).
- Scala grafica: ogni mappa statica (PNG e report) ha in un angolo libero la barra di scala in m o km (circa 1/5 della larghezza, numero tondo 1-2-5) e il nord, su un riquadro chiaro; le mappe interattive (7b, 7c, mobilita, rischio, AoiPicker) hanno la scala metrica di Leaflet in basso a sinistra (`edh_scala_grafica`).
- Mappe per categoria di punti: per scuole, ospedali, strutture per anziani e ogni categoria di mobilita c'e una mappa singola (`poi_<categoria>.png`, nella cartella dei PNG del report e, per le funzioni sensibili, in `OUTDIR/esposizione`). La legenda riporta il conteggio per zona e il totale, il piede la fonte e la nota «un conteggio zero non prova l'assenza». Una categoria senza punti ha nel report una riga di testo invece della mappa. Le mappe combinate restano come panoramica.

## Report orientato all'adattamento (11/12/2026)

- **Titolo predefinito** (`REPORT_TITLE`, cella di configurazione): «Report sull'adattamento climatico: analisi delle criticità e indirizzi per il progetto»; il titolo è scritto anche nel manifest (`pipeline_manifest.json`, chiave `report`, con cornice e metodo; le altre chiavi non cambiano). Nomi di variabili, parametri e file (`RUN_RISCHIO`, `out["risk"]`, `pesi_rischio.json`) restano gli stessi.
- **Cornice.** Il metodo resta lo schema IPCC del rischio (pericolo × esposizione × vulnerabilità), usato come strumento. Il capitolo «Rischio per zona: analisi finale» si chiama ora **«Criticità per l'adattamento»**, con un sottotitolo sul metodo; le celle 6d e 7 del notebook hanno lo stesso titolo. Premessa normativa e sintesi esecutiva citano il PNACC (decreto n. 434 del 21/12/2023) e la sua banca dati delle azioni (Allegato IV), e l'Appendice A del regolamento delegato (UE) 2021/2139 con i tre passi: esame dei pericoli, valutazione del rischio e della vulnerabilità, valutazione delle soluzioni di adattamento.
- **Quadro iniziale per l'adattamento** (`edh_adattamento.py`, dopo la valutazione riassuntiva):
  - radar delle criticità con 13 assi da 0 a 1, storico e futuro sovrapposti. Gli assi sono caldo diurno e notturno, piogge intense, siccità e aridità, vento, pericolo di incendio (FWI, dal 13/12/2026), fabbisogno di raffrescamento, isola di calore da satellite, impermeabilizzazione, carenza di verde, popolazione anziana, funzioni sensibili, accessibilità e mobilità. I valori sono i sotto-indici `SI_*` e le componenti `Z_*` già calcolati.
  - L'isola di calore usa l'anomalia LST `sat_suhi_*` su una scala fissa: 0 K vale 0, 3 K o più vale 1; si usa il maggiore tra diurno e notturno.
  - Gli assi senza dato sono «n.d.» (nessun punto, mai zero).
  - Ci sono un radar d'area (media pesata per area) e un radar per zona fino a 6 zone, ordinate per R futuro. Il vecchio radar dei sotto-indici non è più nel report.
  - Tabella **«Criticità e famiglie d'intervento»**: valori d'area, variazione ed evidenza (i 3 assi con valore futuro più alto e i 3 con aumento maggiore), famiglie d'intervento e codici delle azioni del PNACC (Allegato IV, letti dal file ufficiale; dove manca un'azione specifica la tabella lo dichiara). Sono indicazioni orientative di screening, non progettuali.
  - Tabella **«Pericoli dell'elenco UE: coperti / parzialmente / non coperti»**: i 28 pericoli della sezione II dell'Appendice A con gli indicatori del progetto; non coperti, fra gli altri, alluvioni fluviali e costiere, frane, innalzamento del mare, erosione, valanghe e subsidenza; gli incendi (wildfire) sono coperti in parte, solo come pericolo meteorologico (FWI).

## Impaginazione del report e WBGT (11/12/2026)

- **`REPORT_LAYOUT`** (cella di configurazione, menu a tendina, predefinito `compatto`). `compatto`: nel corpo per ogni famiglia di indicatori una tabella riassuntiva (storico, futuro, differenza, variazione percentuale) e figure a piccoli multipli (nove riquadri per figura: mappe della differenza futuro meno storico e andamenti annui, scala propria per riquadro); le schede complete (descrizione, tabelle tra anni e tra celle, mappa e grafico) stanno nell'appendice «Schede degli indicatori». `completo`: ogni scheda con le sue figure nel corpo, come nelle versioni precedenti. I numeri delle tabelle sono gli stessi nelle due modalità. La funzione `build_report` senza il parametro usa `completo` (compatibilità); il notebook passa `compatto`.
- **`WBGT_METODO`** (Avanzate, sezione 6; `liljegren` o `approssimato`). `liljegren`: bilancio di energia di globo nero e bulbo umido naturale (modulo `edh_wbgt_liljegren.py`), per sole e per ombra; `approssimato`: Tg da Tmr e Tnw da Stull, come prima. Con il metodo di Liljegren al sole le ore con WBGT ≥ 28 e ≥ 31 °C crescono molto (vedi `docs/SAL_2026-12-11_report_wbgt.md`); all'ombra calano di poco.
- **`WBGT_ALBEDO_SUOLO`** (Avanzate, sezione 6; `True` predefinito dal 14/12/2026). Con `True` la WBGT al sole di Liljegren usa, dove esiste, l'albedo di zona (Sentinel-2, poi tabella per classe, come Tmr e UTCI) nella radiazione riflessa dal suolo di globo e stoppino; senza albedo di zona resta il valore fisso 0,45 di Liljegren et al. (2008). Con `False` i risultati sono identici a quelli precedenti. L'albedo del globo (0,05) e dello stoppino (0,4) non cambiano. Il confronto prima/dopo del report e `d_wbgt` del manifest diventano diversi da zero con l'interruttore acceso.
- Soglie Tmr: 55 e 60 °C (non più 60 e 70); il peso interno prima su `h_tmr_sun_ge60` (0,10) è diviso tra `ge55` (0,06) e `ge60` (0,04).

## Una sola zona, valori non definiti (11/12/2026)

Dopo la prima prova in Colab (una zona P01 a Roma) il notebook e il report non mostrano più NaN muti:

- **Servizi sensibili: scala assoluta (11/12/2026).** Il punteggio non è più un minimo-massimo tra zone: è (1,5 ospedali + 1,0 scuole + 1,5 strutture per anziani) diviso per l'area della zona in km², su una scala `(0, 16,5)` (parametro `RANGE_FUNZIONI_SENSIBILI`, Avanzate, sezione 6). Il limite alto è il 95° percentile delle celle di 1 km² dei centri di Roma, Milano e Napoli, scelta empirica non validata (`docs/RANGE_FUNZIONI_SENSIBILI.md`). Con una sola zona (o valori tutti uguali) E usa entrambe le componenti e `SI_servizi` è definito; `NORM_RELATIVA_DEGENERE` è stato tolto dal notebook (nessuna componente predefinita è più relativa). Se l'area della zona manca la componente è esclusa con un avviso; sotto 0,1 km² un avviso segnala che un solo punto basta a saturare. Nella tabella dei pesi e nel report la voce ha il range `[0, 16,5]`.
- **Indicatori sempre nulli esclusi da H (11/12/2026).** Un indicatore di pericolo con valore 0 in tutte le zone, sia nello storico sia nel futuro, non entra nel sotto-indice: i pesi degli altri sono rinormalizzati e lo stato è «escluso: sempre nullo nell'area» (cella 6d, tabella dei pesi, report, `pesi_rischio.json`: `stato` e `sempre_nullo`). Un valore costante ma diverso da 0 non è escluso (le scale sono assolute e con una zona ogni indicatore è costante tra le zone). Se tutti gli indicatori di un sotto-indice sono nulli il sotto-indice è n.d. (non 0), dichiarato con un avviso; se lo sono tutti quelli del caldo, H non è calcolabile e l'errore lo dice.
- **Correlazioni LST (5e).** Con meno di 5 zone (o valori tutti uguali) la tabella e il report scrivono «non calcolabile: servono almeno 5 zone» (colonna Stato) al posto di rho e p NaN; se nessuna è calcolabile compare una frase sola.
- **Variazione percentuale con storico 0.** `delta_pct` resta NaN in memoria; nelle tabelle mostrate (cella 6), nel CSV `sintesi_indicatori.csv` e nel foglio Excel `Delta_indicatori` si legge «n.d. (storico = 0)», oppure «—» se l'unità non ammette percentuali (°C, %); nelle tabelle strette del report «n.d.» con la nota sotto la tabella.
- **Statistiche tra celle degli indici nuovi (6c).** Nel CSV e nella tabella del notebook le statistiche non sensate per il tipo di indice sono «non applicabile» e le colonne vuote in tutte le righe (p25 e p75 nella prova) non sono scritte.
- **Secret.** Le celle 1b, 5, 5b2, 5e e 5f non lasciano più i valori dei Secret (`v`, `GH_TOKEN`, `EDH`, `_cred`, `_token`) in variabili globali: un dump delle variabili non li mostra più. Chi ha già incollato un dump con i valori deve ruotare i Secret.

## EPW

La generazione del file EPW per un singolo sito usa `edh_pipeline.run_epw(raw_site, rad_site, ...)` su un'estrazione puntuale (serie di un punto con radiazione) che il notebook non fa: si usa da Python (vedere la docstring di `run_epw` e `test_pipeline.py::test_run_epw_da_serie_sito`). L'esempio commentato nella cella 13 e stato tolto il 09/12/2026.

## Celle rimosse

Inventario e motivi: `docs/PULIZIA_REPOSITORY.md`, sezione «Notebook (09/12/2026)».

## Sezioni ISTAT fittizie (sezione 5)

`SEZIONI_FITTIZIE` vale `escludi` di base: le sezioni di censimento ISTAT con codice `SEZ21` che inizia per `88888` (persone senza dimora iscritte in anagrafe, `COD_TIPO_S` 100, per esempio 8888801 a Roma) o per `999999` (zone in contestazione tra comuni), o con `COD_TIPO_S` 100, non sono territorio abitato: hanno residenti ma superficie convenzionale (a Roma 6 825 residenti su 900 m², 7,6 milioni di ab/km²). Con `escludi` sono tolte da popolazione, densità e quota di anziani; con `mantieni` restano come prima. La sezione 5 stampa, per zona e in totale, sezioni e residenti esclusi, e il report e il manifest (voce `sezioni_istat`) li dichiarano. Un controllo generale avvisa, senza escludere, delle sezioni con più di 100 000 ab/km² o con residenti ma zero edifici (`EDI21`) o zero abitazioni (`ABI21`); se le due colonne mancano nel file ISTAT il controllo è saltato e lo dice. Fonti e formule: `docs/FORMULE.md`, sezione 8.1.

## Punti di ricarica PUN (sezione 5d)

`MOBILITA_PUN_COMUNI` è `True` di base: la sezione scarica dal Cruscotto Italia (AgID) i file PUN dei comuni delle zone. Il codice ISTAT del comune viene dalla colonna `pro_com` (o simili); se manca, dal layer Comuni ISTAT interrogato sul riquadro di ogni zona; se anche questo non risponde, la PUN è saltata con un messaggio e la ricarica viene da OpenStreetMap.

Limiti e arresto: 2 richieste al secondo e 3.000 in 10 minuti (con pausa a 429 e Retry-After), 3 tentativi per richiesta su 429, 5xx e timeout, timeout per richiesta `PUN_TIMEOUT_RICHIESTA_S` (20 s) e tempo complessivo `PUN_TIMEOUT_S` (120 s, Avanzate 5d). Allo scadere, o dopo 3 comuni consecutivi irraggiungibili, la raccolta si ferma senza errore: restano i comuni già scaricati e quelli in cache (30 giorni; la cache scaduta non è usata come ripiego), le zone con comuni mancanti usano la ricarica OSM (colonne PUN a n.d., mai zero) e report e provenienza dichiarano «PUN completo: M comuni», «PUN parziale: N comuni su M» o «PUN non disponibile». Provato solo con risposte simulate (lente, 429, 502, 404): il servizio reale non è stato interrogato.

## Anno della copertura arborea (sezione 5)

`TCD_YEAR` vale `auto` di base: l'anno è l'ultimo con dati nella collezione BYOC `3751d55a-7370-4071-9543-493ec3341d16` (Copernicus HRL Tree Cover Density 10 m) sulle zone. Il codice interroga il catalogo Sentinel Hub su Copernicus Data Space ([Catalog API](https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Catalog.html), `collections = byoc-<id>`, riquadro delle zone con 100 m di margine, un anno alla volta dall'anno corrente a ritroso fino al 2018). Se il catalogo non è raggiungibile, risponde con un errore o non ha elementi, si usa l'anno precedente a quello corrente e lo si dichiara. Un anno numerico (dal 2018) si sceglie dal menu o si scrive nelle Avanzate della sezione 5; se l'anno scelto non ha pixel validi si ripiega, con dichiarazione, sull'anno precedente (al massimo due anni indietro).

L'anno usato, l'anno richiesto e la sua origine («catalogo», «ripiego», «utente») sono nello stato `AUTO["status"]["verde"]`, nella provenienza (`zones.attrs["copertura_arborea_stato"]`) e nella tabella di provenienza del report. Non provato sul catalogo reale: solo risposte simulate; il formato esatto della risposta del catalogo per le collezioni BYOC va confermato alla prima esecuzione su Colab.

## Checkbox e menu a tendina (10/12/2026)

Nel notebook ogni booleano è una casella (`#@param {type:"boolean"}`) e ogni scelta tra valori discreti è un menu (`#@param [...]`), Avanzate comprese. Menu: `AOI_MODE`, `SHADE_SOURCE`, `BASEMAP_SOURCE`, `PESI_METODO`, `AOI_BASEMAP`, `TCD_YEAR` (con anno digitabile), `CLMS_RISOLUZIONE` (10m, 100m), `ORDINE_BBOX` (WNES, NESW; nuovo nelle Avanzate 5), `RISK_METHOD`, `CAL_MODE`, `SCALA_MAPPE`, `EXCEL_ORARIO`, `SERIE_CMCC`, `PARALLELO_DOWNLOAD` (1-4), `ADDRESS_PICK` (0-4), `INDICI_LANCET_MIN_GIORNI` (2, 3), `ERA5_WORKERS` (1, 2). Le cinque opzioni fisse in codice (`RISPARMIA_RAM`, `RISCARICA`, `RUN_MOBILITA`, `RUN_SENTINEL`, `RUN_CAMS`, elenco in `edh_config.SEMPRE_ATTIVI`) non sono opzioni del modulo e restano senza casella per scelta precedente. Restano campi liberi i numeri continui (slider o numero), i testi e gli elenchi (`SENTINEL_INDICATORI`, `SENTINEL_ANNI`, `OVERPASS_MIRRORS`): Colab non ha la selezione multipla. Il test `test_config_notebook.py` scansiona il notebook.

## Raster nativi nella mappa 7b (11/12/2026)
La mappa per cella sovrappone in trasparenza, sull'area d'indagine più un margine, quota, pendenza, erba e acqua alla risoluzione originale (10 m), con legenda, cursore dell'opacità e valore del pixel al clic accanto al valore per zona. Parametri: `RASTER_MAPPA`, `RASTER_MARGINE_M`, `RASTER_BILANCIO_MB`. Per aree grandi i raster sono sottocampionati per tenere la pagina sotto 24 MB e la cella lo dichiara. NDVI e temperatura superficiale restano valori per zona finché non si decide di scaricare le immagini (proposta e costo in `docs/RASTER_NATIVI_7B.md`). Nel notebook l'ordine delle celle è ora 7, 7b, 7c.
