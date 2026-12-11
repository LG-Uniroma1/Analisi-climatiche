# Mappe interattive in Colab: cella 7c (e base per 7b e mobilita)

## Causa del riquadro bianco
Non e stato possibile riprodurre il riquadro bianco in Colab (non disponibile qui). Con la mappa folium precedente, in Chromium headless sono stati misurati questi difetti reali:
1. Il plugin del PNG (`leaflet-simple-map-screenshoter`) era inserito nell'intestazione prima di Leaflet: errori `L is not defined` e `L.simpleMapScreenshoter is not a function`, nessun pulsante PNG.
2. Dentro un iframe `srcdoc` i tile Esri impostati con `crossOrigin` risultavano in parte bloccati (9 tile su 24 nel banco): sfondo grigio o bianco ai bordi.
3. Pagina di 3,9 MB per 3000 sezioni ISTAT e 2000 punti (geometrie non semplificate, un marcatore per punto, immagini in base64), mostrata con la rappresentazione HTML diretta di folium e non con l'iframe `srcdoc` usato dalla 7b, che funziona per il proprietario.
4. Nessun messaggio visibile se uno script esterno non si carica: il risultato e un riquadro bianco.
Quale di queste sia la causa in Colab non e provato; le correzioni le coprono tutte.

## Cosa fa ora (`edh_mappa_web.py`, usato da `edh_mappe_esposizione.salva_mappe`)
- Pagina Leaflet autonoma, mostrata con un iframe `srcdoc` (come la 7b) con `mostra_html` (sopra 25 MB non incorpora e lo dice). Dal 11/12/2026 nessun download automatico del file HTML: resta in `OUTDIR` e nello ZIP della sezione 12.
- Leaflet da unpkg con ripiego su jsdelivr; plugin PNG caricato dopo Leaflet con ripiego; banner giallo visibile con il motivo se qualcosa non si carica.
- Geometrie semplificate (2 m per le sezioni) e arrotondate a 5 decimali, punti come liste JSON su canvas: 1,5 MB invece di 3,9 MB sullo stesso banco; test: meno del 60% della pagina folium.
- Sfondo: stradale Esri (predefinito), satellitare Esri, OpenStreetMap.
- Punti per categoria (ospedali, scuole, strutture per anziani; stesso meccanismo per la mobilita): livelli del selettore, pannello con Tutti, Nessuno, filtro per tipo (fonte del dato) e filtro per distanza dalle zone (dentro, 100, 250, 500, 1000 m; la distanza e calcolata in metri in un sistema UTM locale e un punto senza distanza nota resta sempre visibile).
- Strati ISTAT (densita, anziani), impermeabilizzazione, verde, consumo di suolo, zone di analisi: livelli attivabili.
- Legenda come livello del selettore (si accende e si spegne) che mostra solo cio che e visibile, con i conteggi dei punti visibili.
- Pulsante con la fotocamera: scarica `<nome>.png` con titolo, legenda e scala; i controlli sono esclusi dall'immagine.

## Verifica
`test_mappa_web.py`: struttura della pagina senza browser e, se Chromium (playwright) e la rete verso unpkg.com sono disponibili, prova in un browser reale sia come file sia in un iframe `srcdoc`: rendering, conteggi, filtri per tipo e per distanza, Tutti e Nessuno, legenda come livello, cambio di sfondo, download del PNG (file valido), ripiego su jsdelivr e banner con tutto bloccato. Prova anche in un iframe con `sandbox="allow-scripts allow-same-origin allow-downloads"`. I tile sono sostituiti da un'immagine fissa nei test.

## Non provato
Colab reale (CSP e sandbox del suo output), dati ISTAT, Overture, Overpass o EDH reali, mappe con decine di migliaia di punti (il disegno e su canvas, ma non misurato oltre 2000). Se in Colab il riquadro resta bianco, aprire il file HTML (`esposizione/esposizione.html`, nello ZIP della sezione 12) in una scheda del browser e inviare la console del browser.

## Aggiornamento 11/12/2026
- Mappa 7c: la legenda ha un cursore per l'opacità dei raster (prima fissa a 0,8).
- Mappa 7b: raster alla risoluzione nativa con livelli, legenda, cursore e valore al clic: vedi `docs/RASTER_NATIVI_7B.md`.

