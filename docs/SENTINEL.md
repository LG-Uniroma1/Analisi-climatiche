# Osservazioni satellitari: NDVI e temperatura superficiale (Copernicus Data Space)

Moduli: `edh_sentinel.py` (richieste, quote, cache), `edh_sentinel_analisi.py` (indicatori per zona, uso nel modello), `edh_report_sentinel.py` (report e mappe). Cella 5e del notebook: dal 09/12/2026 `RUN_SENTINEL = True` fisso (non piu opzione visibile); se mancano i Secrets `CDSE_CLIENT_ID`/`CDSE_CLIENT_SECRET` la sezione si salta con il messaggio «Osservazioni satellitari saltate: mancano i Secrets ... Non è un errore» e la pipeline prosegue senza dati satellitari. I parametri di quota e uso nel modello sono in «Avanzate – sezione 5e». Test: `test_sentinel.py`, `test_sentinel_analisi.py`, `test_report_sentinel.py`, `test_report_copertura.py`, `test_autodata.py`, `test_pesi_ottimizzazione.py`, `test_gridmap.py`.

## Che cosa si calcola

Per ogni zona, dalle estati (giugno-agosto) degli anni in `SENTINEL_ANNI` (vuoto = le ultime tre estati concluse):

| Colonna di zona | Etichetta | Fonte |
|---|---|---|
| `sat_ndvi_estivo` | NDVI estivo (Sentinel-2) | Sentinel-2 L2A, maschera SCL |
| `sat_verde_ndvi_pct` | Verde da NDVI [%] | derivato dall'NDVI (frazione di vegetazione) |
| `sat_lst_giorno_c` | Temperatura superficiale diurna estiva (Landsat 8-9) [°C] | Landsat 8-9 Collection 2 Level-1, B10 |
| `sat_lst_notte_c` | Temperatura superficiale notturna estiva (Sentinel-3) [°C] | Sentinel-3 SLSTR L2 LST, 1 km |
| `sat_suhi_giorno_k`, `sat_suhi_notte_k` | Anomalia rispetto alla media d'area [K] | LST di zona meno la media d'area pesata per superficie |

Definizione del valore di zona (dichiarata, non è una mediana per pixel): per ogni giorno con dati si prende la media zonale dei pixel validi (restituita dalla Statistical API); si scartano i giorni con meno del 50 % di pixel validi (`MIN_VALIDI_FRAZIONE`); il valore dell'anno è la mediana delle medie giornaliere (minimo 2 giorni per l'NDVI, 1 per la LST); il valore finale è la mediana tra gli anni. La serie giornaliera resta in cache, quindi cambiare le soglie non richiede nuove richieste.

## Fonti e metodi (URL consultati)

- Statistical API (aggregazione `P1D`, evalscript con output `dataMask`): [documentazione](https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Statistical.html), [esempi](https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Statistical/Examples.html).
- Sentinel-2 L2A, classi SCL 0-11: [documentazione](https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/S2L2A.html). NDVI = (B08 - B04) / (B08 + B04). Sono valide le classi SCL 2, 4, 5, 7 (topo non vegetato scuro, vegetazione, suolo nudo, bassa probabilità di nuvola; scelta del progetto, configurabile con `scl_valide`); sono escluse 0, 1, 3, 6 (acqua), 8, 9, 10, 11 (nuvole, cirri, neve).
- Landsat 8-9 L1 (`landsat-ot-l1`, B10 in kelvin, dati su CDSE da gennaio 2021): [documentazione](https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/Landsat8-9.html); maschera con `decodeL8C2Qa` ([utilità evalscript](https://documentation.v1.dataspace.copernicus.eu/APIs/SentinelHub/Evalscript/Utilities.html)): fill, nuvola, nuvola dilatata, cirri, ombra di nuvola.
- Metodo LST diurna (single-channel con emissività da NDVI, "NDVI-threshold"): schema dello [script CDSE/Sentinel Hub land_surface_temperature_mapping](https://custom-scripts.sentinel-hub.com/custom-scripts/landsat-8/land_surface_temperature_mapping/) e del [notebook CDSE clms_lst_landsat_sharpening](https://documentation.dataspace.copernicus.eu/notebook-samples/sentinelhub/use_cases/clms_lst_landsat_sharpening.html). Emissività da NDVI secondo [Sobrino et al. 2004](https://doi.org/10.1016/j.rse.2004.02.003) (Remote Sensing of Environment 90, 434-440): soglie globali NDVIs = 0,2 e NDVIv = 0,5; suolo nudo (NDVI < NDVIs) εs = 0,97; vegetazione piena (NDVI > NDVIv) εv = 0,99; nei pixel misti ε = εv·Pv + εs·(1 - Pv) + dε con Pv = ((NDVI - NDVIs)/(NDVIv - NDVIs))² limitato a [0, 1] e dε = (1 - εs)(1 - Pv)·F·εv, F = 0,55 (fattore di forma medio dell'articolo); con questi valori ε ≈ 0,004·Pv + 0,986 (eq. 13 dell'articolo, scarto massimo 0,0004). Valori di controllo: NDVI 0,15, 0,4 e 0,7 danno ε = 0,970, 0,988 e 0,990. Semplificazione dichiarata: sotto NDVIs l'articolo ricava ε dalla riflettanza nel rosso, qui si usa il valore costante εs. Acqua (NDWI > 0): 0,991, valore dello script CDSE, invariato (non è in Sobrino et al. 2004). Opzione avanzata `SOGLIE_NDVI_DA_ISTOGRAMMA = False` ([Sobrino et al. 2008](https://doi.org/10.1109/TGRS.2007.904834), IEEE TGRS 46(2), 316-327: NDVIs e NDVIv ricavabili dall'istogramma NDVI dell'area): con `True` NDVIs e NDVIv sono i percentili 5 e 95 (scelta dichiarata) dei valori NDVI estivi di zona della stessa esecuzione, un'approssimazione dell'istogramma dei pixel; serve NDVI nella stessa esecuzione, altrimenti restano 0,2 e 0,5 con avviso; la LST diurna con soglie diverse ha una cache propria. Il verde da NDVI [%] (Carlson e Ripley 1997) resta con le soglie 0,2 e 0,8 del progetto, distinte da quelle dell'emissività. Cache: le serie LST Landsat salvate con la regola precedente (emissività 0,966/0,973 + C) non sono più valide: la versione della chiave è passata a 2 per la sola LST diurna (NDVI e LST notturna restano in cache), quindi la prima esecuzione le richiede di nuovo. LST = BT / (1 + (λ·BT/ρ)·ln ε) con BT in kelvin, λ = 10,895 µm, ρ = h·c/σ = 14 380 µm·K (Artis e Carnahan 1982); il risultato in kelvin è poi convertito in °C. Intervallo plausibile -20..60 °C, fuori scartato. Nota: lo script CDSE e Avdan e Jovanovska (2016) applicano la stessa formula con BT in °C, che rende la correzione di emissività quasi nulla (circa 0,02 K a 27 °C con ε = 0,97) invece di circa 2 K; qui si usa il kelvin, coerente con la forma fisica di Artis e Carnahan (1982). Scelte di progetto: soglia NDVI della vegetazione piena 0,8 (script CDSE; Avdan e Jovanovska usano 0,5) e termine di cavità C = 0,005 (Avdan e Jovanovska; lo script CDSE usa 0,009).
- Sentinel-3 SLSTR L2 LST (`sentinel-3-slstr-l2`, 1 km, LST 223-323 K, bande BAYES, CONFIDENCE): [documentazione](https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/S3SLSTRL2.html). Maschere dal [SLSTR Land Handbook (ESA)](https://sentinel.esa.int/documents/247904/4598082/Sentinel-3-SLSTR-Land-Handbook.pdf): nuvola se BAYES ha il bit 1 (valore 2) o CONFIDENCE ha `summary_cloud` (bit 14, 16384); neve bit 13 (8192); flag giorno bit 10 (1024), che deve essere spento (passaggio notturno). Gli stessi bit sono nel profilo [CEOS-ARD Surface Temperature](https://ceos.org/ard/files/PFS/ST/v5.0.1/CEOS-ARD-PFS-ST-v5.0.1.docx).
- Copertura arborea (già in `edh_autodata`): collezione BYOC `3751d55a-7370-4071-9543-493ec3341d16`, banda `TCD` (UINT8, %), 10 m, annuale dal 2018, tipo `byoc-<id>`: [scheda CLMS](https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/clms/land-cover-and-land-use-mapping/tree-cover-and-forests/tree-cover-density/tree-cover-density/clms_vlcc_tree-cover-density_europe_10m_yearly_v1.html), [esempio con Process e Statistical API](https://documentation.dataspace.copernicus.eu/notebook-samples/sentinelhub/data_integration/CLMS_data_with_Process_Statistical_APIs.html).

## Quote e consumo

Quote degli utenti generali ([Quotas](https://documentation.dataspace.copernicus.eu/Quotas.html)): 10 000 richieste e 10 000 Processing Unit (PU) al mese, 300 richieste e 300 PU al minuto; Batch API non disponibile. Calcolo delle PU ([ProcessingUnit](https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Overview/ProcessingUnit.html)): area in pixel / 512², per bande / 3, minimo 0,005 (Process) o 0,01 (Statistical).

Scelte per restare nella quota:
- Statistical API, una richiesta per (indicatore, zona, anno), medie zonali giornaliere: nessun raster scaricato, Batch non necessaria.
- Cache locale indipendente (`<DATI_DIR>/servizi/cdse`, `indice_cache`): con `RISCARICA = False` ciò che c'è già non si richiede di nuovo, anche senza credenziali. Anni in corso o incompleti scadono dopo 1 giorno, gli altri dopo 365.
- Stima prudente delle PU prima di ogni richiesta (scene attese: NDVI 40, Landsat 14, SLSTR 50 nei tre mesi). Per una zona di 1 km × 1 km e un anno: NDVI circa 1,5 PU, LST Landsat circa 0,19 PU, LST SLSTR circa 0,5 PU. Tre anni su 12 zone di quell'ampiezza: circa 108 richieste e 80 PU.
- Tetto per esecuzione `SENTINEL_PU_MAX` (predefinito 1000) e comunque non oltre il 90 % delle quote mensili, contate in `quota_AAAA-MM.json` (il contatore vede solo le richieste fatte da quella cache). Superato il tetto le richieste restano saltate e il risultato è `parziale` con l'avviso.
- Limitatore a 250 richieste al minuto (sotto le 300). Risposte 429 e 5xx: nuovi tentativi con `Retry-After`; 401: un solo rinnovo del token.
- Se la risposta contiene l'intestazione `x-processingunits-spent` la spesa letta è registrata accanto alla stima.
- Richieste e PU (stimate e, se lette, reali) vanno in `performance.json` alla voce `sentinel`.

- Raster per la mappa 7b (`SENTINEL_RASTER`, predefinito `True`, dal 11/12/2026): una sola immagine composita dell'ultima estate per indicatore con la Process API (UINT16, GeoTIFF in cache), con stima delle PU prima della richiesta nello stesso tetto `SENTINEL_PU_MAX` e salto dichiarato se lo supera. Dettagli, formato e costi in `docs/RASTER_NATIVI_7B.md`; modulo `edh_sentinel_raster.py`.

- Albedo a onde corte (`ALBEDO_FONTE`, predefinito `sentinel2`, dal 12/12/2026): la richiesta dell'NDVI ha una seconda banda con l'albedo (B02, B03, B04, B08, B11, B12; coefficienti di Bonafoni e Sekertekin 2020, `docs/FORMULE.md` 16.1), stessa composita e stessa maschera SCL. Stima PU con 7 bande lette invece di 3, dentro lo stesso tetto `SENTINEL_PU_MAX`; cache a parte (`raster_ndvi_albedo_<anno>_<chiave>.tif`), quella dell'NDVI senza albedo non cambia. Senza credenziali, quota o pixel validi resta l'albedo del modello, dichiarata.

Credenziali: Secrets `CDSE_CLIENT_ID` e `CDSE_CLIENT_SECRET` letti dall'ambiente, mai stampati, salvati o inseriti nei messaggi di errore (testo di errore ripulito dei valori noti e di `Bearer ...`).

Ripiego dichiarato: senza credenziali, senza rete, con quota esaurita o con dati non disponibili, la cella non si interrompe; gli indicatori restano `n.d.` (NaN, mai zero), il report lo dichiara e il rischio non cambia.

## Uso nel modello

- Verde: l'NDVI affianca la copertura arborea nel sotto-indice descrittivo «suolo e verde» (peso `NDVI_PESO_SUOLO_VERDE` = 0,30, impostato nella sezione «Pesi» della cella di configurazione). `verde_pct` (copertura arborea) non cambia. Nella vulnerabilità V il verde da NDVI entra solo con `NDVI_PESO_IN_V` > 0 (predefinito 0).
- LST e SUHI non entrano nel rischio (decisione del proprietario, 10/12/2026): sono indicatori descrittivi, con mappe, valori per zona e correlazioni diagnostiche. Il modulatore del pericolo H' = clip(H · (1 + 0,10 · clip(SUHI / 3 K, −1, 1)), 0, c) (`LST_MODULA_PERICOLO`, `LST_PESO_MODULATORE`, `LST_SCALA_SUHI_K`) è stato rimosso: peso e scala non avevano fonte, il verde e l'impermeabilizzazione sono già in V (doppio conteggio) e la LST diurna non coincide con la temperatura dell'aria (Voogt e Oke 2003, https://doi.org/10.1016/S0034-4257(03)00079-8; Zhang et al. 2026, https://doi.org/10.1038/s41467-026-73716-7). Motivazioni e fonti: `docs/SOGLIE_NDVI_LST_MOBILITA.md`.
- Diagnostica: correlazione di Spearman tra LST di zona e verde, impermeabilizzazione, NDVI, densità, anziani e sotto-indici; con meno di 5 zone il valore è n.d.; le zone non sono campioni indipendenti, quindi i p-value sono indicativi.
- Metodo dei pesi `lst_riferimento` (rimosso il 10/12/2026): sceglieva tra le estrazioni limitate del Monte Carlo quella con la correlazione di Spearman più alta tra R storico e LST di zona. Rimosso perché circolare (verde e impermeabilizzazione guidano sia V sia la LST, quindi la taratura premia i pesi di V per costruzione) e perché la LST non è la temperatura dell'aria né una misura del rischio.

## Report e mappe

Sezione «Osservazioni satellitari» del report: per ogni indicatore tabella Voce/Zone/Min/Mediana/Media/Max e mappa per zona su sfondo satellitare Esri World Imagery con attribuzione; un indicatore senza dati è dichiarato n.d., senza mappa. Nelle tabelle d'area la colonna del conteggio è «Zone» (il valore è per zona, non per cella). Nella mappa 7b gli stessi indicatori sono strati per zona attivabili nel selettore dei livelli, con legenda; lo sfondo Esri satellitare è già tra i livelli di base. Nell'Excel le colonne `sat_*` hanno il nome italiano.

## Limiti

- La LST non è la temperatura dell'aria: è il calore emesso dalla superficie al passaggio del satellite. È un dato osservato nel presente, non una proiezione.
- La LST Landsat qui è la temperatura di brillanza top-of-atmosphere corretta per emissività, senza correzione atmosferica: i valori assoluti possono essere di alcuni kelvin più freddi del reale; l'anomalia rispetto alla media d'area è più robusta. Il passaggio è intorno alle 10:30 locali, non al massimo giornaliero.
- Le soglie NDVI (0,2 e 0,5) e le emissività (0,97 e 0,99) di Sobrino et al. 2004 sono definite per superfici non urbane (suolo, coltivi, vegetazione): su tessuto urbano, tetti e asfalto l'emissività stimata da NDVI è approssimata.
- SLSTR ha risoluzione di 1 km: le zone piccole condividono pixel e le differenze tra zone vicine si attenuano.
- Poche scene serene in estate: il numero di giorni utili per zona è nei dati (`*_giorni`) ed è basso in alcuni anni.
- Albedo: non inclusa (punto futuro).

## Provato e non provato

Provato in sandbox con risposte simulate: corpo e struttura delle richieste, evalscript, formule di emissività e LST, stima e registro delle PU, quota mensile persistente e tetto, limitatore al minuto, 401/429/403 e assenza di segreti nei messaggi, lettura delle statistiche (pixel mancanti, NaN), cache e `RISCARICA`, ripiego senza credenziali, report e mappe con sfondo Esri (spia sulla sorgente richiesta), strati della mappa 7b in un browser reale con tessere simulate, ripiego e ripetizioni del download della copertura arborea.

Non provato: nessuna chiamata reale a Copernicus Data Space (credenziali assenti in sandbox); consumo reale di PU e intestazione `x-processingunits-spent`; l'ipotesi che `orbitDirection = ASCENDING` di SLSTR sia il passaggio notturno (verificata solo dal flag giorno per pixel nell'evalscript); i bit di BAYES e CONFIDENCE su dati reali; la disponibilità effettiva di scene per l'area; Colab; dati EDH reali.
