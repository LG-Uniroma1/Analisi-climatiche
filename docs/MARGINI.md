# Margini e aree di ricerca

Aggiornato il 10/12/2026. Fonte del codice: `edh_margini.py`; test: `test_margini.py`.

## Margine unico di ricerca

`MARGINE_RICERCA_KM` (Avanzate, sezione 5) e il solo margine delle ricerche di dati attorno alle zone: funzioni sensibili (Overture, elenchi ufficiali, ospedali), mobilita e punti di interesse (OpenStreetMap, fermate, ricarica), raster (HRL Imperviousness CLMS, copertura arborea TCD, consumo di suolo ISPRA, raster indicato dall'utente), sezioni e griglia ISTAT. Sostituisce `MARGINE_FUNZIONI_KM` (2,5 km nel notebook, 2,0 km nelle funzioni), il margine di 330 m di `edh_osm_guard`, 0,01 gradi di `edh_open_data` e `edh_clms`, 100 m di `edh_autodata`, 600 m della mobilita, 50 m del consumo di suolo e 500 m / 0,02 gradi di ISTAT.

Valore predefinito: **1 km** (scelta di progetto, non una soglia ufficiale). Motivazione:

- almeno il doppio del raggio massimo di accessibilita (500 m): una fermata a 500 m fuori dal bordo serve ancora una zona, e il margine non deve tagliare l'area utile del calcolo;
- copre l'abbinamento degli ospedali (distanza massima 400 m), il riconoscimento dei duplicati tra fonti (50 m) e il pixel dei raster (10 m);
- e piccolo rispetto al limite dell'area di una richiesta (o tessera) Overpass (`OSM_MAX_AREA_KM2` = 1000 km2; oltre, il rettangolo si divide in tessere) e alla quota di elaborazioni Copernicus (per zone di pochi km2 un margine di 1 km moltiplica l'area richiesta, quindi i costi, per circa 4: con zone piccole si puo scendere a 0,5 km, minimo del cursore).

Le funzioni di libreria hanno `margin_km=None`, che vuol dire «usa `MARGINE_RICERCA_KM`»: nessuna ha piu un margine numerico proprio (lo verifica un test statico). Il notebook passa il valore in modo esplicito a ogni ricerca.

Sentinel-2 (NDVI, LST) non ha margine: le statistiche sono calcolate dentro i poligoni delle zone e un margine consumerebbe quota di elaborazioni senza cambiare i risultati.

## Riuso della cache (nessun riscarico)

Cambiare il margine cambia l'area richiesta, quindi le chiavi di cache. Per non riscaricare quando il nuovo margine e minore o uguale a uno gia scaricato:

- CLMS: `clms_indice.json` registra anno, dataset e riquadro; un file dello stesso anno, risoluzione e dataset che contiene l'area richiesta e riusato (le voci scritte prima del 10/12/2026 non hanno l'anno e non sono riusate);
- raster TCD (`cache_dir/cdse`): un file della stessa collezione, banda, anno, fuso UTM e risoluzione che contiene l'area e ritagliato e riusato (i valori restano quelli del file grande; la griglia dei pixel e quella del file in cache);
- mobilita (OSM per tessere fisse): la cache e per tessera, quindi si riusa ogni tessera gia scaricata e si scaricano solo quelle nuove;
- Overture, OSM delle funzioni sensibili, consumo di suolo e ISTAT: la cache e per rettangolo esatto, non per contenimento; con un margine diverso si scarica di nuovo (una sola volta per valore).

Al primo avvio dopo questa modifica i dati con margine diverso dal precedente vengono scaricati di nuovo una volta.

## Tabella dei margini

| Nome | Valore predefinito | Tipo | Cosa e | Perche |
|---|---|---|---|---|
| `MARGINE_RICERCA_KM` | 1,0 km | unico | distanza attorno alle zone entro cui si cercano i dati: funzioni sensibili, mobilita e punti di interesse, raster HRL/TCD/ISPRA, CLMS, ISTAT | vale per tutte le ricerche; 1 km = il doppio del raggio massimo di accessibilita (500 m: una fermata a 500 m fuori dal bordo serve ancora una zona), copre l'abbinamento degli ospedali (400 m), il riconoscimento dei duplicati tra fonti (50 m) e il pixel dei raster (10 m), e resta piccolo rispetto all'area massima di una richiesta Overpass (1000 km2) e alla quota di elaborazioni Copernicus. |
| `Sentinel-2 (NDVI, LST)` | 0,0 km | nessuno | le statistiche sono calcolate dentro i poligoni delle zone: nessuna area attorno | un margine consumerebbe quota di elaborazioni senza cambiare i risultati |
| `raggi di accessibilita 300 / 500 m` | 0,3 / 0,5 km | separato | definizione degli indicatori di copertura del trasporto pubblico (area entro 300 m e 500 m da una fermata) | e una definizione dell'indicatore, non un'area di ricerca; il margine di ricerca e almeno il doppio per non perdere le fermate vicine al bordo |
| `SHADE_MARGIN_M` | 200,0 m | separato | edifici e rilievi attorno alle zone che proiettano ombra sulle zone (piu 50 m per la ricerca degli edifici GBA; il ritaglio del terreno usa il maggiore tra questo margine e MARGINE_RICERCA_KM) | significato fisico: lunghezza massima dell'ombra, dipende dall'altezza degli edifici e dall'elevazione del sole |
| `CAL_BUFFER_KM` | 10,0 km | separato | raggio del campione ampio per la calibrazione dei range degli indicatori | non e una ricerca di dati attorno alle zone: definisce il campione statistico della calibrazione |
| `PAD_CELLS` | 1 celle | separato | celle della griglia climatica ERA5 (0,25 gradi) aggiunte attorno alle zone per l'estrazione | si misura in celle della griglia climatica, non in km; l'apertura di ERA5 usa un margine di 2 celle |
| `BUFFER_KM` | scelta utente km | separato | raggio dell'area di studio attorno al punto o all'indirizzo (definisce le zone) | definisce le zone stesse, non una ricerca attorno ad esse |
| `margine delle mappe` | 0,08 frazione del lato | separato | spazio bianco attorno alle zone nelle mappe (edh_figure.estensione) | solo cartografia: non cambia i dati |
| `RASTER_MARGINE_M` | 200,0 m | separato | margine attorno alle zone per il ritaglio dei raster alla risoluzione nativa della mappa 7b e dei raster Sentinel (NDVI, LST) richiesti con `SENTINEL_RASTER` | solo visualizzazione e ritaglio della mappa: non entra nei calcoli delle zone; le statistiche delle zone restano dentro i poligoni (nota dell'11/12/2026) |
| `OSM_MAX_AREA_KM2` | 1000,0 km2 | separato | area massima del rettangolo di una richiesta Overpass (zone piu margine): oltre, il rettangolo si divide in tessere | limite di protezione del servizio, non un margine; il margine di ricerca resta lo stesso e decide quali tessere toccano le zone |
| `OSM_MAX_TESSERE` | 40 tessere | separato | numero massimo di tessere OpenStreetMap interrogate per richiesta (circa 15 km di lato) | tetto di protezione del servizio e del tempo, non un margine |

Restano separati perche hanno un significato fisico o metodologico diverso: i raggi di accessibilita 300/500 m sono la definizione degli indicatori; `SHADE_MARGIN_M` (e i 50 m in piu per la ricerca degli edifici GBA) e la lunghezza massima dell'ombra; `CAL_BUFFER_KM` e il campione statistico della calibrazione; `PAD_CELLS` e il margine della griglia climatica in celle (ERA5 apre il dataset con 2 celle di margine).

## Non provato

I valori sono provati con dati sintetici e risposte simulate; non e provato su Colab ne con i servizi reali (Overpass, Overture, CDSE, CLMS, ISTAT). Il margine di 1 km non e stato confrontato con un margine diverso sui risultati reali: per gli indicatori calcolati dentro le zone (copertura arborea, impermeabilizzazione, popolazione) il margine non cambia i valori, cambia solo quanta area si scarica; per funzioni sensibili e mobilita puo cambiare i punti trovati vicino al bordo.
