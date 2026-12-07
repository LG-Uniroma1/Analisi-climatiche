# Piano: mappe dei dati di rischio e nuovi indici

Aggiornato al 07/12/2026, ramo `sviluppo` (ultimo commit di codice `8541c65`). Questo file e citato da `docs/STATO_AVANZAMENTO.md`; non e presente su `main`. Tutto quanto e «fatto» qui e provato solo in sandbox (Python 3.14, pandas 3.1.2) con dati sintetici: suite completa 424 passati, 4 saltati (mancano `duckdb`, `ipyleaflet`, `rasterio`), 0 falliti. Non provato: dati EDH reali, Colab, ISTAT, Overture, Overpass, ISPRA, Copernicus, browser reale, Word reale.

## Fatto

### Chiusure (blocco 1)

| Commit | Contenuto |
|---|---|
| `474f5d6` | `edh_osm_guard`: il nome mancante e salvato come `null` (con pandas 3 diventava `NaN` e il JSON non era valido). Altri confronti con `None` su colonne di testo cercati in moduli e test: nessun altro caso da correggere. |
| `eaffcb8` | `CATALOGO["ricovero_salute"]` in `edh_facilities.py` con `dati_al` 2026-10-01, coerente con `edh_salute.DATI_AL`, con test. |
| `d7c2c93` | `run_pipeline(..., sens_spread=0.4)`, passato a `run_risk`; il notebook (sezione 6) lo usa al posto del ricalcolo. Default invariati. |

### Fase C: nuovi indici giornalieri (`edh_indici_nuovi.py`)

Commit `ab69a10` (modulo, test, registrazione di etichette, unita e descrizioni), `b8f0eb4` (sezione 6c del notebook, `RUN_INDICI_NUOVI = False`), `eb4310e` (scheda `indicatori/indici_nuovi.md`, indice, `docs/FORMULE.md` sezione 11). 27 test a valori calcolati a mano in `test_indici_nuovi.py`.

| Gruppo | Indici | Fonte della formula |
|---|---|---|
| ETCCDI mancanti | ID, GSL, TXn, TX10p, TN10p, TX90p, TN90p, WSDI, CSDI, DTR, R10mm, SDII, CWD, R95pTOT, R99pTOT | [ETCCDI, 27 indici](https://etccdi.pacificclimate.org/list_27_indices.shtml); percentili come in [climdex.pcic](https://rdrr.io/cran/climdex.pcic/src/R/climdex.r) |
| EHF | `EHF_max`, `EHF_giorni`, `EHF_severi`, `EHF_estremi` | [Nairn e Fawcett, 2015](https://pmc.ncbi.nlm.nih.gov/articles/PMC4306859/) |
| Ondata Lancet | `lancet_giorni`, `lancet_eventi` | [Lancet Countdown 1.1.1](https://data.lancetcountdown.org/data-explorer/1.1.1-heatwave-exposure) |
| Hargreaves e aridita | `et0_hargreaves`, `aridity_index`, `cwb` | [FAO-56](https://www.fao.org/4/x0490e/x0490e07.htm); classi [UNCCD/UNEP](https://www.unccd.int/sites/default/files/2024-12/aridity_report.pdf) |
| GDD, Huglin, Winkler | `GDD_winkler`, `winkler_class`, `huglin` | [OIV](https://www.oiv.int/public/medias/400/viti-2012-1-en.pdf), [NMSU](https://pubs.nmsu.edu/_h/H338/), [xclim](https://xclim.readthedocs.io/en/stable/apidoc/xclim.indicators.atmos.html) |

Periodo di base degli indici su percentili dinamico e dichiarato: automatico = ultimi 30 anni dello storico (o l'intero storico se piu corto, con avviso sotto i 30 anni), override con `INDICI_BASE_INIZIO` e `INDICI_BASE_FINE` (vuoto = automatico); attributi `periodo_base`, `periodo_base_anni`, `periodo_base_origine`, `periodo_base_avviso` e file `indici_nuovi_periodo_base.json`. Durata minima Lancet configurabile (`INDICI_LANCET_MIN_GIORNI`, predefinito 2). Commit `4895f49` (modulo e test), `b520580` (notebook), `16c19c7` (scheda e FORMULE). Gli indici esistenti e i pesi del rischio non sono cambiati. Non collegata a `indicators_year` (rallenterebbe e cambierebbe `out`): funzione separata `indici_nuovi_da_clim` e sezione 6c opzionale.

### Fase B: mappe dei dati di esposizione (`edh_mappe_esposizione.py`)

Commit `1f0ff8e` (modulo, 18 test, parametro `strati`, sezione del report), `98898ee` (sezione 7c del notebook, `RUN_MAPPE_DATI = False`), `8541c65` (`docs/FORMULE.md` sezione 12).

- `strati` (dict riempito sul posto, non in `attrs`) in `edh_sensibili.enrich_zones_complete` e `edh_open_data.enrich_zones_open`: sezioni ISTAT, punti ufficiali/Overture e OSM, raster di impermeabilizzazione e copertura arborea. Risultati ed `attrs` invariati (test di regressione).
- Impermeabilizzazione vera (commit `745d39e` modulo e test, `81bb6d7` notebook 7c): con `IMPERVIOUS_TIF_PATH` (GeoTIFF Copernicus HRL Imperviousness Density, scaricabile con login da CLMS o WEkEO) le zone usano il raster e mappa e report lo mostrano, con 254 e 255 trasparenti; senza raster il ripiego sul consumo di suolo permanente e dichiarato in mappa, PNG e report; `prepara_strati(..., impermeabilizzazione_tif=...)` legge il raster anche solo per la visualizzazione (dichiarato «non usato nei calcoli»). Risultati esistenti invariati.
- Mappa interattiva folium con livelli per densita e anziani ISTAT, ospedali, scuole, strutture per anziani, impermeabilizzazione, copertura arborea, consumo di suolo e zone; PNG a sei pannelli (solo `Figure`, nessuno stato globale di matplotlib).
- Report: `build_report(..., esposizione_png=..., esposizione_strati=...)` aggiunge la sezione «Dati di esposizione e vulnerabilita» (fonti, tabella per zona, conteggi per fonte, PNG, limiti) prima del rischio; senza il parametro il report e identico.

## Non fatto

- Fase C: SPI/SPEI, bioclim, FWI, De Martonne, Lang, Emberger; indici ETCCDI mensili; bootstrap di Zhang et al. 2005 per gli anni interni alla base; emisfero Sud (GSL, Huglin, Winkler); collegamento a `indicators_year`.
- Impermeabilizzazione: nessuna prova con un GeoTIFF HRL reale (solo raster sintetici con codici 0, 1-100, 254, 255; il percorso GeoTIFF e provato solo se `rasterio` e disponibile, qui saltato); nessun download da CLMS o WEkEO.
- Fase B: nessuna prova con ISTAT, Overture, Overpass, ISPRA o raster reali; pulsante PNG e layer toggle non provati in un browser; Word reale non aperto; layer ISTAT con migliaia di sezioni non misurato per peso e tempi.
- Resto dello stato: esecuzione del notebook in Colab, validazione con dati EDH reali, verifica dell'offset +30 min, decisione su pesi e normalizzazione.

## Scelte aperte che cambiano i risultati scientifici

1. Durata minima dell'ondata Lancet: 2 giorni (rapporti 2022-2025, predefinito) o 3 giorni (rapporto 2026); ora configurabile da `INDICI_LANCET_MIN_GIORNI`.
2. Percentile dei giorni caldi Lancet: su tutta la base o per giorno di calendario; la fonte dice solo «percentile locale».
3. Base dei percentili: regola automatica «ultimi 30 anni dello storico, o l'intero storico se piu corto» (scelta del progetto, non di ETCCDI, che usa 1961-1990; i dati EDH partono dal 1990), con avviso sotto i 30 anni e override manuale; senza bootstrap. Con storici corti (per esempio 2 o 4 anni) i percentili sono poco stabili.
4. EHF: temperatura media giornaliera (DMT) e tipo di quantile per T95 non specificati dalla fonte.
5. Winkler: limiti convertiti da °F (1389, 1667, 1944, 2222 °C-giorno); i valori 850 e 2700 del catalogo non sono verificati.
6. Huglin: k = 1 sotto 40 gradi di latitudine, NaN oltre 50 (convenzione xclim).
7. Aridita: calcolata per anno; la classificazione UNEP e definita su medie di 30 anni.
8. Esposizione: senza raster HRL il consumo di suolo (SNPA/ISPRA) resta il proxy dell'impermeabilizzazione, dichiarato; scaricare HRL Imperviousness richiede login CLMS o WEkEO (il servizio EEA ImageServer HRL_ImperviousnessDensity_2018 sarebbe una fonte automatica possibile, non implementata e non verificata); la densita ISTAT usa l'area in EPSG:3035.

## Rischi

- Dati sintetici nei test: i valori degli indici su dati EDH reali possono differire (struttura delle dimensioni, `NaN`, tempi di calcolo dei percentili).
- Le mappe dipendono da servizi esterni (tile, Leaflet, plugin dello screenshot); senza rete la mappa non ha sfondo.
- Le zone arricchite prima della sessione non hanno gli strati: la sezione 7c lo segnala e le mappe mostrano solo i dati disponibili.
- Un conteggio zero di strutture non prova l'assenza di strutture (OSM incompleto, elenchi ufficiali parziali).
- `docs/climindex.py` non e stato copiato: differisce per l'Heat Index sotto 80 °F e ha un QDM semplificato.
- Questo piano e su `sviluppo`; l'allineamento di `main` richiede una pull request decisa dal proprietario.
