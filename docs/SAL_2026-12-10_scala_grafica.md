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
