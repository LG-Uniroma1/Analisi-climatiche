# SAL 13/12/2026: area di studio da file, sempre il caricamento

Ramo `sviluppo`. Richiesta dell'utente: «quando si seleziona nel notebook il file dell'AOI il programma deve chiedere di caricare il file, non cercarlo nelle cartelle locali». Prima, nella cella 4a (`c0872dfee`), `edh_caricamento.chiedi_zone(FILE_PATH)` usava `FILE_PATH` se esisteva (predefinito `/content/zone_masterplan.gpkg`) e chiedeva il caricamento solo se mancava.

## Cosa cambia

- `chiedi_zone(senza_caricamento=None, ...)`: con il valore vuoto (predefinito) chiama `carica_zone_file`, che chiede **sempre** il file. In Colab apre la finestra `google.colab.files.upload()`. In Jupyter o da terminale chiede il percorso con `input()`, come prima (3 tentativi, controllo di esistenza ed estensione), poi copia il file nella cartella del caricamento; per uno Shapefile copia anche i file compagni con lo stesso nome. Senza possibilità di chiedere (esecuzione non interattiva, `EDH_CARICAMENTO=no`) si ferma con `FileNotFoundError`, e il messaggio indica `AOI_FILE_SENZA_CARICAMENTO`.
- Non si cercano e non si riusano file nelle cartelle locali: un file con lo stesso nome già presente in `/content` o in `/content/ingressi` viene ignorato.
- Cartella di sessione dedicata: `cartella_sessione()` = `<cartella_input_predefinita()>/sessione_<data-ora>_<codice>`, una per processo. Ogni caricamento ha la sua sottocartella univoca `aoi_<ora>_<codice>` (`cartella_caricamento`). Un secondo caricamento non sovrascrive il primo, e uno ZIP si estrae nella stessa sottocartella.
- `FILE_PATH` è tolto dalla cella di configurazione, dal riepilogo e da `edh_caricamento.INGRESSI`. La cella 4a salva il percorso del file letto in `AOI_FILE`. La provenienza è in `zones.attrs["caricamento"]`: `origine` (finestra di Colab, percorso da terminale o file dell'opzione) e `file`.
- Opzione tenuta: `AOI_FILE_SENZA_CARICAMENTO` in Avanzate 4, stringa vuota per default. Con un percorso salta esplicitamente la richiesta (il messaggio lo dice) e usa quel file, che deve esistere e avere un'estensione ammessa, altrimenti si ha un errore e non c'è alcuna ricerca alternativa.
  - Motivo: senza un'opzione del genere il modo «file» sarebbe impossibile nelle esecuzioni non interattive (terminale senza utente, esecuzioni automatiche, test, rilancio identico di un'analisi).
  - Il nome dice che salta la richiesta, e l'opzione sta nelle Avanzate e non tra i campi essenziali, quindi non si attiva per sbaglio.
- Invariati: lettura di ZIP (anche con sottocartelle e più candidati, difesa dal path traversal), GeoPackage con scelta del layer, GeoJSON, Shapefile (anche senza `.prj`), solo poligoni, riproiezione e colonna id (`leggi_zone`, `colonna_id`).

## Altre richieste di file: stesso comportamento di ricerca locale (non cambiate, da decidere)

Tutte passano da `chiedi_file` o `percorso_se_attivo`: se il percorso indicato esiste nel disco locale si usa senza chiedere, e il file si chiede solo se l'opzione è attiva e il file manca. I file caricati in Colab finiscono direttamente in `/content/ingressi/<nome>`, senza sottocartella univoca: un file con lo stesso nome viene sovrascritto.

| Parametro | Dove | Comportamento attuale |
|---|---|---|
| `IMPERVIOUS_TIF_PATH` | cella di configurazione, usato nella cella 5 (`c1030aa02`, `percorso_se_attivo`) | percorso esistente usato senza chiedere; vuoto = API CLMS o ISPRA |
| `OFFICIAL_SOURCES[i]["path"]` | Avanzate 5b (`risolvi_sezione`) | percorso esistente usato; se manca si chiede, se non caricato errore |
| `BUILDINGS_PATH` / `HEIGHT_RASTER_PATH` | Avanzate 5c con `SHADE_SOURCE = "file"` | percorso esistente usato; uno ZIP di edifici si estrae accanto allo ZIP (`<nome>_estratto`, cartella riusata); se mancano entrambi si chiede |
| `MOBILITA_PUN_CSV`, `MOBILITA_GTFS_ZIP` | Avanzate 5d | percorso esistente usato; indicato ma inesistente = si chiede |
| `FRAME_PNG_PATH` | Avanzate 11 | come sopra; nella cella del report `os.path.exists(FRAME_PNG)` |
| `VALIDAZIONE_PERCORSO` | Avanzate 11 | file `.json` inesistente = si chiede; una cartella non si chiede |
| `era5_confronto_edh.ipynb`, `GEOMETRIA = "file"` (`edh_climate.geom_from_upload`) | altro notebook | chiede sempre il caricamento, ma legge il file dalla cartella corrente con il nome caricato, senza cartella di sessione |

## Prove

- Test: `test_caricamento.py`, con 5 test nuovi.
  - La finestra di Colab è simulata: si apre sempre, anche con un file omonimo locale; due caricamenti vanno in due sottocartelle univoche e il file vecchio non si usa.
  - Il terminale è simulato: lo Shapefile e i suoi compagni vengono copiati.
  - Senza interazione si ha un errore che indica l'opzione.
  - Con l'opzione la richiesta si salta; un file inesistente o un'estensione errata danno errore.
  - Il test del notebook verifica che non ci sia `FILE_PATH`, che la cella 4a chiami `chiedi_zone(AOI_FILE_SENZA_CARICAMENTO)` e che il controllo di Avanzate 4 funzioni.
- Aggiornato `test_config_notebook.py`: insieme dei campi essenziali senza `FILE_PATH`.
- Documenti: `docs/MANUALE_NOTEBOOK.md`, generatore del manuale (`tools/manuale_testo.py` paragrafi 2.2 punto 2 e 4.6, `tools/manuale_testo_b.py` appendice D), `STATO_AVANZAMENTO.md`. `MANUALE_SOFTWARE.docx` non rigenerato qui.

Stato: provato in sandbox (Colab e terminale simulati, suite completa). Non provato nel Colab reale: la finestra `files.upload()` vera e la cartella `/content/ingressi/sessione_…` restano da vedere in una sessione reale.
