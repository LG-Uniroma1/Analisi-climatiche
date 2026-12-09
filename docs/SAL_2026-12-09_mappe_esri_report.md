# SAL 09/12/2026: audit sfondi Esri e copertura del report

Base `28e019d` (incarico del proprietario, punti B e C). Branch `sviluppo`.

## B. Audit degli sfondi delle mappe

Regola: ogni mappa geografica ha uno sfondo Esri. Le mappe interattive hanno anche un selettore; i PNG statici usano Esri World Imagery con attribuzione.

Gia conformi: selettore dell'area (`edh_aoi`, stradale e satellite Esri), mappa 7b in HTML (`edh_gridmap`: Esri stradale, Esri World Imagery, Esri Light Gray, OSM), mappa web 7b e 7c (`edh_mappa_web`, include le categorie di mobilita), mappa di inquadramento del report (`frame_map`), schede delle variabili (`edh_report_vars`), anteprima della cella 13, PNG della cella 42 (`basemap=True` esplicito).

Non conformi e corrette:

| N. | Mappa | Prima | Dopo |
|---|---|---|---|
| 1 | `export_images`, `static_map`, `static_risk_map` (`edh_export`) | `basemap=False` di default | `basemap=True`; se le tessere non sono scaricabili la mappa riporta la nota "sfondo non disponibile" |
| 2 | PNG di esposizione 7c (`png_esposizione`) | nessuno sfondo | Esri World Imagery in ogni pannello, livelli con alpha 0,7 |
| 3 | Mappe a classi UNEP e Winkler (`_mappa_classi_png`) | nessuno sfondo | Esri World Imagery |
| 4 | Mappa di sintesi del report (`delta_map_png`) | nessuno sfondo | Esri World Imagery |
| 5 | Mappe dei sotto-indici e del rischio nel report (`RS.mappe`) | `basemap=False` | Esri World Imagery |
| 6 | Mappa di rischio generata dal report se manca | nessuno sfondo | Esri World Imagery |
| 7 | Mappe folium di esposizione (`mappa_interattiva`), `make_map`, `make_risk_map` | OpenStreetMap | Esri World Street Map, con Imagery e Light Gray nel selettore |
| 8 | Mobilita nel report | nessuna mappa | `mappa_png`: punti per categoria e contorni delle zone su Esri World Imagery |

Non verificato: `edh_map_button` (schermata dell'HTML con tessere Esri: dipende da CORS nel browser).
Gli script `tools/bench_*.py` restano con `basemap=False` (misure di prestazioni, non producono mappe del report).

## C. Copertura del report

- Ogni scheda di variabile e di indice (clima, Eurostat/ETCCDI, indici nuovi, UNEP/Winkler) ha mappa su Esri e tabella "Valori tra le celle dell'area": periodo, celle, minimo, mediana, media, massimo (pesi in coseno della latitudine). Per gli indici a percentile minimo e massimo restano omessi per decisione del proprietario: la tabella riporta 1° e 3° quartile.
- Sotto-indici e rischio: mappe per sotto-indice e per rischio, piu tabella di sintesi d'area (Voce, Zone, Min, Mediana, Media, Max) accanto a quella per zona (`sintesi_zone`, `tabella_sintesi_testo`).
- Mobilita: mappa POI per categoria con legenda e conteggi, tabella di sintesi (Indicatore, Zone con dato, Min, Mediana, Media, Max), conteggi per categoria e distanze (`conteggi_categorie`, `sintesi_valori`, `mappa_png`).
- Fallback senza rete: lo sfondo non scaricato non blocca il report; la mappa riporta una nota (`NOTA_SENZA_SFONDO`). Indici non definiti ovunque (per esempio SDII) hanno il testo "non definito" e sono esentati dalla mappa.
- Test `test_report_copertura.py`: costruisce un report su dati sintetici, confronta l'elenco degli indicatori con le schede e fallisce se manca la mappa, lo sfondo Esri (spia su `_add_basemap`) o la tabella dei valori. `conftest.py` impedisce ogni accesso alla rete nei test.

## Provato e non provato

Provato in sandbox con dati sintetici: tutti i test sopra, un PNG di esposizione con sfondo satellitare (controllo visivo, rete disponibile qui). Non provato: Colab, dati EDH reali, tessere Esri dal browser dell'utente.
