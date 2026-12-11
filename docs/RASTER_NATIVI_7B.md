# Raster alla risoluzione nativa nella mappa 7b (e valutazione per la 7c)

Data: 11/12/2026. Modulo `edh_raster_nativo.py`, integrazione in `edh_gridmap.py`, prove in `test_raster_nativo.py`.

## Problema
Nella mappa 7b i livelli satellitari e di terreno (NDVI, LST, anomalia LST, quota, pendenza, erba, acqua) mostravano un solo valore per zona: un riquadro uniforme che nasconde la struttura reale dei dati.

## Soluzione
Ogni raster già in memoria è ritagliato sul riquadro delle zone più un margine (`RASTER_MARGINE_M`, 200 m), ricampionato su una griglia lon/lat al passo nativo e colorato in un PNG a 8 bit con tavolozza (indice 0 trasparente: i pixel senza dato non coprono lo sfondo). In Leaflet il PNG è un `imageOverlay` nel livello «Raster <risoluzione>: <strato>», spento di default, con `image-rendering: pixelated` (i pixel restano quadrati, nessuna sfocatura).

| Strato | Risoluzione nativa | Origine |
|---|---|---|
| Quota, pendenza | 10 m | TINITALY 1.1 (sezione 5b2, `STRATI_MAPPA`) |
| Erba, acqua | 10 m | sezione 5f (`STRATI_MAPPA`) |
| NDVI | 10 m | Sentinel-2: non disponibile come raster, vedi sotto |
| LST giorno, anomalia | 30 m | Landsat 8-9: non disponibile come raster |
| LST notte, anomalia | 1 km | Sentinel-3 SLSTR: non disponibile come raster |

Elementi della pagina:
- legenda con barra colori, unità e fonte, propria di ogni raster (la stessa scala del PNG e della tabella valori per zona);
- cursore dell'opacità (predefinito 0,65);
- clic sulla mappa: valore del pixel nel punto, con l'unità, e valore della zona in cui cade (stesso strato), così il dato per zona resta leggibile;
- i valori per zona già presenti nel selettore non cambiano.

## Peso della pagina
Il limite è 25 MB (`MW.mostra_html` non incorpora oltre). La pagina resta sotto 24 MB: il bilancio dei raster è il minore tra `RASTER_BILANCIO_MB` (10 MB) e 24 MB meno la mappa senza raster. Ogni raster pesa il PNG più una griglia di valori per il clic (interi a 16 bit in base64, 65535 = senza dato; sopra 250.000 pixel la griglia usa medie a blocchi). Se la somma supera il bilancio, il pixel dello strato più grande è aumentato (passo moltiplicato iterativamente, fino al passo più largo possibile) e la cella stampa un avviso con la risoluzione mostrata; il valore per zona non cambia. Se non basta nemmeno così l'avviso chiede di ridurre area o margine. Gli strati con meno di 40.000 pixel non vengono ridotti ulteriormente.

## Parametri (sezione Avanzate 7b)
`RASTER_MAPPA` (True), `RASTER_MARGINE_M` (200, 0-2000), `RASTER_BILANCIO_MB` (10, 0,5-20).

## NDVI e LST: stato e proposta
Oggi la sezione 5e usa la Statistical API di Sentinel Hub: restituisce solo medie zonali, nessun raster entra in cache. Per mostrare NDVI e LST a risoluzione nativa serve la Process API con immagine (`edh_sentinel.py` ha già `PROCESS_URL`, non usato). Il modulo raster accetta già `raster_extra={"ndvi": (DataArray, crs), "lst_giorno": ..., "lst_notte": ...}` e ne deriva le anomalie: manca solo il download.

Costo stimato (unità di elaborazione, PU; regola pubblica di Sentinel Hub: area in pixel / 512² x bande / 3 x campioni, raddoppiato per float32; usare UINT16 evita il raddoppio, vedi [Processing Units](https://docs.sentinel-hub.com/api/latest/api/overview/processing-unit/)):
- area 5 x 5 km a 10 m (500 x 500 px), una banda NDVI, una scena: circa 3,8 PU;
- composito estivo con tutte le scene sereni (circa 40): da 150 a 300 PU per anno;
- alternativa a costo basso: una sola immagine con mosaicking `leastCC` (meno nuvolosa) o mediana su un solo anno, circa 4-10 PU;
- LST Landsat 30 m e SLSTR 1 km costano molto meno (pochi pixel).

Proposta, da decidere con il proprietario: opzione facoltativa `SENTINEL_RASTER` (predefinito `False`), una sola immagine mediana estiva dell'ultimo anno, salvata in cache come GeoTIFF e riusata, nel tetto di PU già esistente (`PU_MAX_PREDEFINITO` = 1000). Non implementata: cambierebbe i consumi del servizio e non i risultati scientifici (solo visualizzazione), ma il costo è del proprietario.

## Mappa 7c (esposizione)
La 7c mostra già raster come immagini sovrapposte (`edh_mappe_esposizione.overlay_da`, massimo 700 pixel per lato, HRL Imperviousness 100 m, copertura arborea 10 m, consumo di suolo ISPRA). Dal 11/12/2026 la legenda ha un cursore per l'opacità dei raster (prima fissa a 0,8). Il valore al clic e il ricampionamento al passo nativo sulla 7c non sono stati fatti: le immagini coprono tutta l'area dei dati e hanno già una risoluzione vicina alla nativa per aree fino a 7 km; per aree grandi servirebbe lo stesso schema a bilancio della 7b. Valutato, rinviato.

Ordine delle celle: la 7c (esposizione) era prima della 7b nel notebook; ora l'ordine è 7, 7b, 7c.

## Provato e non provato
Provato con dati sintetici (griglie 10 m a 8 x 6 km; strati con valori noti): PNG a tavolozza, riquadro, valori del clic, bilancio con sottocampionamento, pagina sotto 24 MB, livello attivabile, cursore, popup con pixel e zona in Chromium headless, nessun errore JavaScript. Non provato: dati EDH reali, Colab, aree grandi reali, Process API di Sentinel Hub.
