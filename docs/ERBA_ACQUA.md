# Copertura erbacea e corpi idrici (Copernicus Data Space)

Moduli: `edh_erba_acqua.py` (dati, indicatori per zona, strati), `edh_report_indicatori.py` (sezione del report: tabella, grafico a barre, mappa), integrazioni in `edh_rischio_sottoindici.py`, `edh_pesi_modello.py`, `edh_mappe_esposizione.py`, `edh_config.py` (sezione 5f). Test: `test_erba_acqua.py`, `test_report_copertura.py`, `test_figure_report.py`.

## Che cosa si calcola

| Colonna di zona | Etichetta | Unità | Nel rischio |
|---|---|---|---|
| `erba_pct` | Copertura erbacea | % dell'area | solo nel sotto-indice descrittivo «suolo e verde» (peso `ERBA_PESO_SUOLO_VERDE`) |
| `acqua_pct` | Acqua (quota di superficie) | % dell'area | no, descrittivo |
| `acqua_dist_media_m` | Distanza media dal corpo idrico più vicino | m (troncata al raggio) | no, descrittivo |
| `acqua_dist_min_m` | Distanza minima dal corpo idrico più vicino | m (n.d. se oltre il raggio) | no, descrittivo |
| `acqua_entro_raggio_pct` | Superficie entro il raggio da un corpo idrico | % dell'area | no, descrittivo |

Per ogni indicatore: etichetta italiana e descrizione (`edh_labels`, `edh_descrizioni`), valori d'area (zone con dato, minimo, mediana, media, massimo) in tabella, grafico a barre per zona, mappa per zona su sfondo Esri World Imagery con scala sotto la mappa, attribuzione e didascalia con gli stessi valori della tabella (PNG separati: `erba_copertura.png`, `acqua_quota.png`, `acqua_distanza_media.png`, `acqua_distanza_minima.png`, `acqua_entro_raggio.png` e i corrispondenti `*_barre.png`), strati per zona nella mappa 7b e strati raster (erba, acqua) nella mappa 7c.

## Dati

- Copertura erbacea: CLMS Herbaceous Cover (HER) 10 m annuale, collezione CDSE `clms_vlcc_herbaceous-cover_europe_10m_yearly_v1` (ID BYOC `e2d6c154-b874-454e-9bb1-43d04b45a92d`, banda `HER`, dal 2017; valori 0 e 1) [documentazione CDSE](https://documentation.v1.dataspace.copernicus.eu/APIs/SentinelHub/Data/clms/land-cover-and-land-use-mapping/grasslands/grassland-and-herbaceous/herbaceous-cover/clms_vlcc_herbaceous-cover_europe_10m_yearly_v1.html).
- Corpi idrici: CLMS High Resolution Water Layer (HRWL) 10 m ogni tre anni, banda `WL` (0 asciutto, 1 acqua permanente, 2 acqua temporanea, 205 nuvola o ombra, 253 mare) [documentazione CDSE](https://documentation.v1.dataspace.copernicus.eu/APIs/SentinelHub/Data/clms/bio-geophysical-parameters/water-bodies/water-extent/clms_wsi_high-resolution-water-layer_europe_laea_10m_3yearly_v1.html). Si usa l'ID BYOC `3495bd52-5971-4da9-99a9-5c5f17c82fba`, che è quello della variante LAEA dichiarato nella documentazione CDSE: l'ID della variante UTM (`clms_wsi_high-resolution-water-layer_europe_utm_10m_3yearly_v1`) non è stato trovato; `HRWL_COLLECTION` si può sostituire. Il prodotto Water Cover Duration annuale (collezione `6cbd4f0b-834d-4e91-aa56-8c347b9cf971`) non è implementato: serve una decisione se si vuole la durata dell'acqua.
- Catena: stessa di `edh_autodata.fetch_cdse_raster` (Process API di Sentinel Hub con le credenziali CDSE esistenti, un solo scarico dell'area con margine `MARGINE_RICERCA_KM`, cache in `<cache>/cdse`, ricerca di un raster già in cache che contenga l'area, nessun secondo download). Anno «auto» = ultimo anno con dati nel catalogo CDSE (come la copertura arborea); senza credenziali si usa l'ultimo anno presente in cache.
- Anni disponibili (verificati l'11/12/2026 sul [catalogo STAC pubblico CDSE](https://stac.dataspace.copernicus.eu/v1/collections/clms_vlcc_herbaceous-cover_europe_10m_yearly_v1), senza credenziali, per il riquadro di Roma 12,52-12,57 E, 41,82-41,96 N, tessera E45N20, EPSG:3035): HER ha le sole annate 2021, 2022, 2023 e 2024; non c'è il 2025. HRWL ha due edizioni di riferimento, 2021 (periodo 01/09/2016-31/12/2021) e 2024 (01/09/2018-31/12/2024) secondo la [documentazione CDSE](https://documentation.v1.dataspace.copernicus.eu/APIs/SentinelHub/Data/clms/bio-geophysical-parameters/water-bodies/water-extent/clms_wsi_high-resolution-water-layer_europe_laea_10m_3yearly_v1.html); le collezioni STAC pubbliche di HRWL (`..._laea_10m_3yearly_v1`, `..._utm_10m_3yearly_v1`) risultano senza elementi, quindi la data dei tasselli BYOC non è verificabile senza credenziali.
- Ripiego (corretto l'11/12/2026 dopo la prima prova in Colab, dove HER e HRWL davano «Nessun pixel valido»): il catalogo Sentinel Hub rispondeva HTTP 406 alla richiesta con `Accept: application/json` (ora omesso), l'anno «auto» ricadeva sull'anno solare precedente (2025, non pubblicato per HER) e la ricerca non provava gli anni prima. Ora HER prova l'anno richiesto e fino a 3 anni precedenti (`ANNI_RIPIEGO_HER`) e dichiara quale ha usato; HRWL prova le edizioni 2024 e 2021 (`HRWL_ANNI`), per ciascuna prima la finestra annuale e poi una finestra ampia che parte dal 01/09/2016 (`FINESTRA_AMPIA_DA`, perché la data dei tasselli non è verificata). Se nessun tentativo ha pixel validi l'errore elenca gli anni provati e l'indicatore resta n.d. L'anno scelto è nella colonna «dettaglio» dell'esito e nel report.
- Licenza: [politica dei dati CLMS](https://land.copernicus.eu/en/data-policy): uso libero, anche commerciale, con citazione della fonte e indicazione delle modifiche. Citazione: «This publication has been prepared using European Union's Copernicus Land Monitoring Service information; <DOI>» ([FAQ CLMS](https://land.copernicus.eu/en/faq)). I dati sono elaborati (quote per zona, distanze) e il report lo dichiara.

## Come si combinano erba, alberi e NDVI

Il sotto-indice descrittivo «suolo e verde» è una media pesata di punteggi 0-1 (direzione invertita per il verde): impermeabilizzazione 0,35 (`PESO_V_IMPERMEABILIZZAZIONE`), copertura arborea 0,30 (`PESO_V_VERDE`), verde da NDVI 0,30 (`NDVI_PESO_SUOLO_VERDE`), erba 0,15 (`ERBA_PESO_SUOLO_VERDE`); i pesi si normalizzano sulle voci presenti. L'erba non cambia E, V e il rischio complessivo.

Perché l'erba pesa metà degli alberi (scelta di progetto, non calibrata):
- [Bowler et al. 2010](https://doi.org/10.1016/j.landurbplan.2010.05.006) (revisione sistematica, 26 effetti da 16 studi): in media un parco è circa 0,94 °C più fresco di giorno dell'area edificata; i parchi più grandi e con alberi sono più freschi. Le prove sono prevalentemente osservazionali.
- [Armson et al. 2012](https://doi.org/10.1016/j.ufug.2012.05.002) (misure a Manchester): l'erba riduce la temperatura superficiale massima fino a 24 °C rispetto ad asfalto e calcestruzzo, l'ombra degli alberi fino a 19 °C, ma l'erba ha poco effetto sulla temperatura dell'aria e del globo, mentre l'ombra degli alberi riduce il globo di 5-7 °C: per il comfort delle persone contano di più gli alberi.

Sovrapposizione con l'NDVI: l'NDVI estivo misura il verde di ogni tipo (anche alberi e prati) e la copertura arborea Copernicus gli alberi; l'erba e l'NDVI misurano in parte la stessa vegetazione sui prati. Non c'è doppio conteggio nel rischio (l'NDVI entra in V solo con `NDVI_PESO_IN_V` > 0, predefinito 0; l'erba mai) ma nel sotto-indice descrittivo i pesi sono separati e la sovrapposizione è dichiarata nella tabella «Pesi» (colonna Nota) e nei limiti del report. Per ridurre la sovrapposizione si può azzerare uno dei due pesi.

## Corpi idrici

Quota di acqua per zona, distanza media e minima dal corpo idrico più vicino entro `RAGGIO_ACQUA_M` (500 m per scelta di progetto, circa cinque minuti a piedi; ridotto al margine di ricerca se maggiore, con avviso), quota di superficie entro il raggio. Distanza = distanza euclidea esatta tra centri di pixel di 10 m (trasformata di distanza), media troncata al raggio. Acqua permanente e mare contano (`ACQUA_MARE = True`), le acque temporanee no (`ACQUA_TEMPORANEA = False`); i pixel con nuvola o ombra sono esclusi dalla quota. Una zona con meno dell'80 % di pixel validi ha valore n.d.

Riferimento: [Völker et al. 2013](https://doi.org/10.3112/erdkunde.2013.04.05) (Erdkunde 67(4), 355-371; meta-analisi) trovano un raffrescamento di 2,5 K (IC 95 % 1,9-3,2) in estate attribuibile ai siti blu urbani con dati da telerilevamento, con effetto limitato da vento, microclima e sviluppo urbano. Il DOI «10.1007/s00376…» indicato nella richiesta non corrisponde a questo lavoro: quello verificato con Crossref è il DOI di Erdkunde.

## Ripiego e limiti

- Senza credenziali CDSE e senza raster in cache l'indicatore è n.d. (mai zero), il notebook prosegue e la sezione del report lo dichiara.
- Il ripiego e la correzione del catalogo sono provati con risposte simulate; non è provato che il servizio reale risponda con pixel validi per HRWL (finestra ampia o ID BYOC LAEA): da verificare in Colab (se HRWL resta senza pixel, la collezione BYOC UTM o l'ID LAEA vanno controllati sulla dashboard CDSE).
- Provato solo con raster sintetici e risposte simulate; servizio CDSE, credenziali e dati reali non provati in sandbox; Colab non provato.
- HER è una mappa di classe: non distingue lo stato idrico (un prato secco conta come erba). HRWL è aggiornato ogni tre anni; corpi idrici più piccoli di un pixel possono mancare.
- Le distanze sono in linea d'aria e non tengono conto di percorsi pedonali; l'effetto raffrescante dell'acqua non è stimato.
