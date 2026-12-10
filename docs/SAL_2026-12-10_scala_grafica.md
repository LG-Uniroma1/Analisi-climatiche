# SAL 10/12/2026 - barra di scala grafica nelle mappe

Ramo `sviluppo_scala`. Provato in sandbox con dati sintetici, sfondo Esri reale (report sintetico) e Chromium (playwright) per una pagina Leaflet; non provato in Colab, con dati EDH reali ne con ipyleaflet installato.

## Che cosa e stato fatto

- Nuovo modulo `edh_scala_grafica.py`. Nelle mappe statiche disegna una barra di scala a due tratti (nero e bianco) con la lunghezza in italiano («500 m», «2 km») e la freccia del nord, su un riquadro bianco semitrasparente dentro la mappa.
- Lunghezza: numero tondo 1-2-5 x 10^n piu vicino (in scala logaritmica) a 1/5 della larghezza della mappa. Calcolo esplicito in metri lungo il parallelo della barra sull'ellissoide WGS84: in EPSG:4326 un grado di longitudine vale a cos(lat) / sqrt(1 - e² sin² lat) x pi/180 m; in EPSG:3857 la x e R x longitudine, quindi il tratto si moltiplica per R / (N cos lat) (correzione per cos(lat)); negli altri sistemi proiettati (UTM) gli estremi passano per pyproj.
- Posizione: il primo angolo (in basso a sinistra, in basso a destra, in alto a sinistra, in alto a destra) in cui il riquadro non tocca testi (etichette delle zone, titoli), legende o altri assi e copre meno zone disegnate. Legenda e attribuzione delle figure del report stanno gia fuori dalla mappa (`edh_figure`).
- Aggancio unico: `edh_figure.Impaginazione.chiudi` aggiunge la barra a ogni pannello di mappa (parametro `scala=True`, `crs=4326`). Ne beneficiano tutte le mappe statiche del report e dei PNG: `static_map`, `static_risk_map`, `mappa_differenza` (differenze), `export_images`, sotto-indici, rischio, UNEP e Winkler, esposizione singole e panoramica, mobilita, Sentinel e inquadramento. Dall'inquadramento (`edh_report_layout.frame_map`) sono state tolte la scala e il nord disegnati a mano, che ora sarebbero un doppione.
- Metadati del PNG (`edh_figure.salva`): `pannelli_mappa`, `scala_grafica` (lunghezza, etichetta, estremi in longitudine e latitudine, larghezza della mappa, riquadri a schermo) e `problemi_scala` (da `edh_scala_grafica.controlla`).
- Mappe interattive: `edh_scala_grafica.JS_SCALA` = `L.control.scale({metric: true, imperial: false, position: 'bottomleft', maxWidth: 160})`, inserito in:
  - la pagina a griglia 7b/7c (`edh_gridmap`, prima non c'era);
  - la pagina autonoma di esposizione e mobilita (`edh_mappa_web`, prima `{imperial:false}` senza posizione);
  - le mappe folium (`edh_climate.make_map` e `make_risk_map`, `edh_mappe_esposizione.mappa_interattiva`, e ogni mappa che passa da `edh_maplegend.style_map`, quindi `save_map_html` e il pulsante PNG), al posto del `control_scale=True` di folium, che mostrava anche le miglia;
  - l'AoiPicker (ipyleaflet `ScaleControl`, stessa posizione).
- Test: `test_scala_grafica.py` (nuovo, aggiunto a `TEST_FILES` della sezione 14). Verifica la lunghezza tonda, le etichette e la distanza geodetica entro il 2 % in 4326, 3857 e UTM tra 0 e 70° di latitudine, la scelta dell'angolo libero, una barra per pannello, l'inquadramento con una sola barra e il controllo metrico in tutte le pagine HTML.
- `test_figure_report.py` esteso: ogni mappa del report ha una barra per pannello, lunghezza uguale alla distanza geodetica (pyproj.Geod) entro il 2 %, rapporto con la larghezza tra 0,12 e 0,32, riquadro dentro la mappa, nessun testo o legenda coperti.
- Negli stub di Leaflet dei test della griglia (`test_gridmap.py`, `test_gridscale.py`, `test_gridmap_nomi.py`) e stato aggiunto `L.control.scale`.

## Limiti

- La barra misura le distanze lungo il parallelo a meta della barra; in una mappa in gradi la scala varia con la latitudine (in un'area urbana la differenza tra il bordo nord e quello sud e sotto l'1 %).
- Se in tutti gli angoli ci sono zone, il riquadro ne copre una parte (semitrasparente).
- ipyleaflet non e installato in sandbox: l'AoiPicker e provato con un modulo simulato.

## Aggiunta: una mappa per categoria di punti

Provato in sandbox con dati sintetici e sfondo Esri reale; non provato in Colab ne con dati OSM ed elenchi ufficiali reali.

- Nuovo modulo `edh_mappe_punti.py`: per ogni categoria di punti una mappa singola a larghezza utile nello stile di `edh_figure`. Ha lo sfondo satellitare Esri con l'attribuzione, la barra di scala e il nord, le zone con il bordo blu e i punti della categoria. La legenda sotto la mappa riporta il totale dei punti nella mappa e quelli dentro le zone, poi il conteggio per zona (prime 24 zone; le zone puntiformi sono indicate come n.d.). Nel piede ci sono la fonte, ricavata dalle colonne `fonte_dato` o `fonte` («OpenStreetMap, licenza ODbL» e/o «elenchi ufficiali: ...»), e la nota «Un conteggio zero non prova l'assenza».
- Categorie, una mappa per ogni voce:
  - funzioni sensibili (`edh_mappe_esposizione.CATEGORIE`): scuole, ospedali, strutture per anziani;
  - mobilita (`edh_mobilita.CATEGORIE`): fermate autobus, fermate tram e metro leggera, metropolitana, stazioni e fermate ferroviarie, posteggi taxi, parcheggi, stalli singoli, colonnine di ricarica OSM, stalli dedicati alla ricarica, punti di ricarica PUN.
  - Il trasporto pubblico resta diviso per modo, come in `CATEGORIE`.
- Categoria senza punti: nessuna mappa vuota; nel report c'e una riga «<categoria>: nessun punto disponibile nell'area di studio, mappa non prodotta. Un conteggio zero non prova l'assenza ...».
- Report: nella sezione esposizione le mappe per categoria seguono le mappe per tema; nella sezione mobilita seguono la mappa combinata. Le mappe combinate (`esposizione_funzioni_sensibili.png`, `mobilita_poi.png`) restano come panoramica.
- PNG separati `poi_<categoria>.png`:
  - nella cartella dei PNG del report;
  - per le funzioni sensibili anche in `OUTDIR/esposizione` (`ME.salva_mappe`, chiavi `png_poi` e `poi`); la sezione 7c li elenca.
- Funzioni nuove: `ME.png_categorie`, `MOB.png_categorie`, `MP.mappe_categorie`, `MP.aggiungi_al_report`.
- Test:
  - `test_mappe_punti.py` (nuovo, in `TEST_FILES`): conteggi per zona, fonte, piede, barra di scala, riga di testo per le categorie vuote, inserimento nel report;
  - copertura in `test_report_copertura.py` e `test_figure_report.py`: ogni categoria ha la mappa o la riga di testo.
