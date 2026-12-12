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
| NDVI | 10 m | Sentinel-2 L2A, con `SENTINEL_RASTER` (Process API, vedi sotto) |
| Quota costruita (emissività) | 30 m (da 10 m, media 3 x 3) | prima fonte della catena `EMISSIVITA_COSTRUITO` che copre le zone: Copernicus HRL Imperviousness Density 2024, consumo di suolo ISPRA 2024 (consumo permanente) o ESA WorldCover 2021 v200 classe 50 (livello «Quota costruita (emissività)»; fonte e anno nel manifest, valore per zona `f_imp_pct` con la fonte nell'etichetta) |
| Albedo (Sentinel-2) | 10 m | Sentinel-2 L2A, con `ALBEDO_FONTE = "sentinel2"` (stessa richiesta dell'NDVI, seconda banda; livello «Albedo (Sentinel-2)», valore per zona = media d'area `albedo_s2`) |
| LST giorno, anomalia | 30 m | Landsat 8-9, con `SENTINEL_RASTER` |
| LST notte, anomalia | 1 km | Sentinel-3 SLSTR, con `SENTINEL_RASTER` |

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

## SENTINEL_RASTER: NDVI e LST come raster (11/12/2026, deciso dal proprietario, predefinito `True`)
Modulo `edh_sentinel_raster.py`, prove in `test_sentinel_raster.py` (risposte simulate; nessuna chiamata reale).

- **Cosa si scarica.** Una sola immagine per indicatore, composita: mediana per pixel delle osservazioni valide di giugno-agosto dell'ultimo anno (il più recente di `SENTINEL_ANNI`, altrimenti l'ultima estate conclusa), Process API con mosaicking ORBIT. Maschere come nella 5e: SCL 2, 4, 5, 7 per l'NDVI Sentinel-2 (10 m, almeno 2 osservazioni valide), BQA e emissività da NDVI per Landsat 8-9 (30 m, [Sobrino et al. 2004](https://doi.org/10.1016/j.rse.2004.02.003)), nuvola, neve e giorno per Sentinel-3 SLSTR (1 km, passaggio ascendente). Le soglie NDVI dell'emissività sono quelle della 5e (anche con `SOGLIE_NDVI_DA_ISTOGRAMMA`).
- **Formato e costo.** Uscita UINT16 (nessun raddoppio delle PU rispetto al float32, [definizione di PU](https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Overview/ProcessingUnit.html)): NDVI = q x 0,0001 - 1; LST in kelvin = q x 0,01; q = 0 senza dato. La stima è `pixel / 512^2 x bande / 3 x scene attese` (40 per l'NDVI, 14 per Landsat, 50 per SLSTR; valori prudenti della 5e). Esempio: 5 x 5 km più margine a 10 m, circa 1,9 PU per l'NDVI in 126 x 99 pixel di prova e circa 38 PU per 500 x 500 pixel; LST 30 m e SLSTR molto meno.
- **Tetto.** La stima è fatta prima di ogni richiesta, con la stessa `Quota` della 5e (`SENTINEL_PU_MAX`, 1000 PU, e comunque il 90 % delle quote mensili). Se la richiesta supererebbe il tetto non parte, e la cella stampa «AVVISO raster satellitare: ... raster saltato, stima X PU, tetto di N PU per esecuzione raggiunto». Le richieste riuscite si sommano alle PU della 5e, in `performance.json`.
- **Cache.** Ogni immagine è un GeoTIFF in `servizi/cdse/raster_<indicatore>_<anno>_<chiave>.tif` (chiave = riquadro, passo, anno, maschere e soglie). Un secondo avvio non scarica nulla, e la cache funziona anche senza credenziali. Un file illeggibile va in quarantena e viene scaricato una volta sola.
- **Senza credenziali.** Senza `CDSE_CLIENT_ID` e `CDSE_CLIENT_SECRET` e senza cache: nessuna richiesta, avviso «credenziali CDSE non disponibili» e la mappa mostra i valori per zona.
- **Area grande.** Un solo riquadro per richiesta, al massimo 2500 pixel per lato (limite della Process API): oltre, il passo diventa un multiplo del nativo e la cella lo dichiara.
- **Differenza con i valori per zona.** I valori per zona della 5e sono la mediana tra più estati delle medie zonali giornaliere; il raster è una sola estate (la più recente). Le due cose possono differire e non si sostituiscono. Le anomalie LST del raster sono pixel meno media dei pixel nelle zone.
- **Margine.** Il raster usa `RASTER_MARGINE_M` se definito al momento della 5e (altrimenti 200 m): se lo si cambia dopo, il raster resta quello già scaricato.
- **Non provato.** Process API reale (formato esatto della risposta, spesa reale in PU, disponibilità di Landsat e SLSTR su CDSE per l'area), Colab, aree grandi reali. Le formule delle PU sono stime prudenti; la spesa letta dal servizio, se presente, è registrata in `pu_lette`.

## Emissività del costruito (WorldCover) nella LST e livello «Quota costruita» (12/12/2026)
Con `EMISSIVITA_COSTRUITO = "auto"` (predefinito) e `lst_giorno` tra `SENTINEL_INDICATORI`, la 5e sceglie la quota costruita `f_imp` per pixel Landsat dalla prima fonte che copre tutte le zone (Copernicus HRL Imperviousness Density 2024 dall'esito CLMS della sezione 5; consumo di suolo ISPRA 2024 già letto, solo Italia; ESA WorldCover 2021 v200 dai tasselli COG pubblici, CC BY 4.0; `docs/FORMULE.md` 16.2) e corregge la LST diurna. La mappa 7b mostra: la LST diurna corretta (solo con `SENTINEL_RASTER = True`; con la correzione scompare la differenza con la LST di Sobrino), il livello raster «Quota costruita (emissività)» in % (tavolozza grigia, scala 0-100) e lo strato per zona `f_imp_pct`. Con `"nessuno"` (o `"sobrino"`), o se nessuna fonte è disponibile, la LST resta quella di prima e il motivo è dichiarato nel notebook, nel manifest e nel report. Non provato con dati Landsat reali.

## Albedo (Sentinel-2) come livello (12/12/2026)
Con `ALBEDO_FONTE = "sentinel2"` la 5e chiede la composita dell'NDVI con la banda dell'albedo (`edh_sentinel_raster.prepara(..., con_albedo=True)`, anche se `SENTINEL_RASTER = False`: in quel caso la mappa mostra solo il livello albedo e non l'NDVI). La mappa 7b ha il livello raster «Albedo (Sentinel-2)» (tavolozza gialla-marrone, scala sui percentili 2 e 98, intervallo valido 0-1) e lo strato per zona `albedo_s2`. Non provato con dati reali.
