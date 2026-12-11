# SAL 11/12/2026 - caricamento dei file d'ingresso

Richiesta: «il caricamento dei file per la definizione dell'AOI e delle altre aree, se attivo, deve essere effettuato aprendo una finestra di caricamento o una richiesta da terminale, inoltre deve essere possibile caricare zip con dentro gpkg, geojson o shape files».

Provato in sandbox con file sintetici (`test_caricamento.py`, 20 test), con Colab simulato (monkeypatch di `google.colab.files`) e con il terminale simulato (monkeypatch di `input`). Non provato nel Colab reale.

## Che cosa e stato fatto

- Nuovo modulo `edh_caricamento.py`.
- `chiedi_file(descrizione, estensioni, obbligatorio)` è la funzione unica per chiedere un file:
  - percorso della configurazione esistente: si usa, e lo si dice;
  - in Colab: finestra di caricamento, file salvati in `/content/ingressi` (solo il nome del file, senza cartelle);
  - fuori da Colab: domanda del percorso con controllo di esistenza ed estensione;
  - esecuzione non interattiva: nessuna domanda.
- `leggi_vettoriale` e `leggi_zone`:
  - leggono GeoPackage (scelta del layer, oppure l'unico poligonale se non si può chiedere), GeoJSON, Shapefile sciolto e ZIP (gpkg, geojson/json o shp, anche in sottocartelle; scelta se ci sono più candidati);
  - nello ZIP le voci con `..`, percorsi assoluti o collegamenti non si estraggono, con un controllo anche sul percorso di destinazione;
  - senza `.prj` si ipotizza EPSG:4326 e lo si dichiara; con coordinate non in gradi la lettura si ferma con un errore;
  - senza `.dbf` errore chiaro; senza `.shx` l'indice viene ricostruito da GDAL, con un avviso;
  - riproiezione in EPSG:4326, `make_valid`, solo poligoni, area maggiore di zero;
  - colonne d'identificativo riconosciute con la regola di `edh_climate._colonna_id_zone` (`ID_COL_CANDIDATE`, introdotta in `20d10bc`, riusata e non duplicata), altrimenti Z01, Z02, ...
- `edh_pipeline.prepare_zones(percorso)` usa lo stesso lettore. Prima la lettura passava per `edh_climate.zones_from_file`, che dava lo ZIP direttamente a GDAL (`zip://`): non c'era la scelta del file o del layer, né i controlli su `.prj`, poligoni e area, né la riparazione delle geometrie. Quella funzione resta com'è.
- Notebook:
  - cella 4a: con `AOI_MODE = "file"` sempre `CAR.chiedi_zone(FILE_PATH)`;
  - cella 5: `IMPERVIOUS_TIF` passa da `percorso_se_attivo`;
  - commento di `FILE_PATH` e testo della sezione 4 aggiornati;
  - `test_caricamento.py` aggiunto a `TEST_FILES`.
- `edh_config.applica`: per le Avanzate 5b, 5c, 5d e 11 chiama `edh_caricamento.risolvi_sezione`, che chiede `OFFICIAL_SOURCES`, edifici o raster delle altezze, PUN, GTFS, PNG dell'inquadramento e `validazione.json` se sono attivi e il file manca.
  - Con `SHADE_SOURCE = "file"` e nessun percorso, prima l'errore scattava subito: ora si chiede il file, e l'errore (stesso testo) arriva solo se il file non si ottiene.

## Scelte

- Un parametro facoltativo vuoto o `None` vuol dire opzione non attiva: non si chiede nulla. Si chiede solo se il percorso è indicato ma non esiste.
- `IMPERVIOUS_TIF_PATH` vuoto lascia il download CLMS e il ripiego ISPRA.
- `VALIDAZIONE_PERCORSO` può essere una cartella: si chiede solo se indica un file `.json` inesistente.
- Il campione ampio della 6b (`CAL_BUFFER_KM`) e le maschere non hanno ingressi a file nel notebook: non c'era nulla da coprire.
