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
| SPI e SPEI (13/12/2026) | `SPI{n}_min`, `SPI{n}_mesi_secchi`, `SPEI{n}_min`, `SPEI{n}_mesi_secchi`, n = 1, 3, 6, 12 | [McKee et al. 1993](https://climate.colostate.edu/pdfs/relationshipofdroughtfrequency.pdf), [Vicente-Serrano et al. 2010](https://doi.org/10.1175/2009JCLI2909.1), [Beguería et al. 2014](https://doi.org/10.1002/joc.3887); confronto con [xclim](https://xclim.readthedocs.io/en/stable/indicators.html) nei test |
| FWI canadese (13/12/2026) | `FFMC_max`, `DMC_max`, `DC_max`, `ISI_max`, `BUI_max`, `FWI_max`, `FWI_giorni_alto`, `FWI_giorni_molto_alto` | [Van Wagner 1987](https://cfs.nrcan.gc.ca/publications?id=19927), [Wang et al. 2015, NOR-X-424](https://cfs.nrcan.gc.ca/publications?id=36461) (tabella 7 riprodotta), classi [EFFIS](https://forest-fire.emergency.copernicus.eu/about-effis/technical-background/fire-danger-forecast) |

Periodo di base degli indici su percentili dinamico e dichiarato: automatico = ultimi 30 anni dello storico (o l'intero storico se piu corto, con avviso sotto i 30 anni), override con `INDICI_BASE_INIZIO` e `INDICI_BASE_FINE` (vuoto = automatico); attributi `periodo_base`, `periodo_base_anni`, `periodo_base_origine`, `periodo_base_avviso` e file `indici_nuovi_periodo_base.json`. Durata minima Lancet configurabile (`INDICI_LANCET_MIN_GIORNI`, predefinito 2). Commit `4895f49` (modulo e test), `b520580` (notebook), `16c19c7` (scheda e FORMULE). Gli indici esistenti e i pesi del rischio non sono cambiati. Non collegata a `indicators_year` (rallenterebbe e cambierebbe `out`): funzione separata `indici_nuovi_da_clim` e sezione 6c opzionale.

### Fase B: mappe dei dati di esposizione (`edh_mappe_esposizione.py`)

Commit `1f0ff8e` (modulo, 18 test, parametro `strati`, sezione del report), `98898ee` (sezione 7c del notebook, `RUN_MAPPE_DATI = False`), `8541c65` (`docs/FORMULE.md` sezione 12).

- `strati` (dict riempito sul posto, non in `attrs`) in `edh_sensibili.enrich_zones_complete` e `edh_open_data.enrich_zones_open`: sezioni ISTAT, punti ufficiali/Overture e OSM, raster di impermeabilizzazione e copertura arborea. Risultati ed `attrs` invariati (test di regressione).
- Impermeabilizzazione vera (commit `745d39e` modulo e test, `81bb6d7` notebook 7c): con `IMPERVIOUS_TIF_PATH` (GeoTIFF Copernicus HRL Imperviousness Density, scaricabile con login da CLMS o WEkEO) le zone usano il raster e mappa e report lo mostrano, con 254 e 255 trasparenti; senza raster il ripiego sul consumo di suolo permanente e dichiarato in mappa, PNG e report; `prepara_strati(..., impermeabilizzazione_tif=...)` legge il raster anche solo per la visualizzazione (dichiarato «non usato nei calcoli»). Risultati esistenti invariati.
- Mappa interattiva folium con livelli per densita e anziani ISTAT, ospedali, scuole, strutture per anziani, impermeabilizzazione, copertura arborea, consumo di suolo e zone; PNG a sei pannelli (solo `Figure`, nessuno stato globale di matplotlib).
- Report: `build_report(..., esposizione_png=..., esposizione_strati=...)` aggiunge la sezione «Dati di esposizione e vulnerabilita» (fonti, tabella per zona, conteggi per fonte, PNG, limiti) prima del rischio; senza il parametro il report e identico.

### Indici nuovi nel report Word (`edh_report_indici_nuovi.py`)

Commit `437e2c0` (nomi brevi in `R.LABELS`, scheda senza mappa se l'indice non e definito in nessuna cella), `0183d2c` (formule, riferimenti e limiti dei sei gruppi in `edh_report_methods`; riga di copertura), `489e81e` (modulo, `build_report(..., indici_nuovi=..., indici_nuovi_kw=...)`, 20 test in `test_report_indici_nuovi.py`), `5a02594` (notebook: `INDICI_NEL_REPORT`, CSV delle statistiche tra celle e delle classi, `TEST_FILES`).

Collegamento al flusso: scelta la via che non cambia i risultati esistenti. Gli indici non vanno in `indicators_year` (lavora un anno per volta e non ha il periodo di base): `build_report` riceve il dizionario di `indici_nuovi_da_clim` (cella 6c) oppure `"auto"`/`True`, che lo calcola richiamando `indici_nuovi_da_clim(out["climate"], **indici_nuovi_kw)`. `out["climate"]` non e modificato (una copia superficiale con `ind_h` e `ind_f` sostituiti serve alle schede). Senza il parametro il report e identico (test: stessa struttura dei titoli e nessun indice nuovo in `climate`). Nel notebook la sezione 11 passa `indici_nuovi` se la 6c e stata eseguita e `INDICI_NEL_REPORT = True`.

Contenuto: sezione «Indici climatici aggiuntivi» dopo gli indici composti e prima dell'esposizione. Sottosezioni: periodo di base e parametri (periodo effettivo, anni, origine automatico o manuale, avviso sotto i 30 anni, durata minima Lancet, finestre, soglie di calendario, aggregazione); sintesi con la media d'area storico, futuro e differenza; come leggere le statistiche; schede per famiglia (temperatura ETCCDI, precipitazione ETCCDI, EHF, Lancet, evapotraspirazione e aridita, accumulo termico stagionale) con le stesse tabelle tra anni delle schede esistenti (`edh_report_vars`), serie annua, mappa futuro - storico per cella, e in piu le statistiche tra celle. Le schede della regione Winkler e delle classi UNEP hanno tabella delle frequenze e mappa a due pannelli. Metodo: gruppi di formule e riferimenti in appendice, coperti dalla riga «Indici aggiuntivi» della copertura. I tre indici Eurostat/ETCCDI (`HDD_eurostat`, `CDD_eurostat`, `prcptot_etccdi`) sono gia in `indicators_year` e quindi nelle sezioni degli indicatori con scheda, mappa, serie e formule: un test lo verifica, senza modifiche al codice.

Statistiche tra celle: per ogni cella si prende la media di finestra dell'indice (20 anni), sulle celle della maschera dei centri (come la media d'area esistente) con pesi cos(latitudine). Media d'area = media pesata. Mediana e quartili sono pesati con cos(lat): celle ordinate per valore, posizione `p_c = (somma cumulata dei pesi - peso/2) / somma dei pesi`, interpolazione lineare; con pesi uguali la mediana coincide con quella semplice, i quartili possono differire da `numpy` (metodo lineare). Minimo e massimo non sono pesati. Differenza = statistica della mappa futuro - storico per cella.

Statistica sensata per indice (tabella applicata in `STATISTICHE_PER_TIPO` e nelle tabelle del report e dei CSV; le statistiche non sensate restano vuote):

| Tipo | Statistiche tra celle | Motivo |
|---|---|---|
| conteggio e durata | min, mediana, media, max | giorni, durate ed eventi: la dispersione tra celle e interpretabile (cella con meno e con piu giorni) |
| percentuale o quantita su percentile | 1° quartile, mediana, media, 3° quartile; niente min e max | la media d'area ha senso; il massimo non e un picco assoluto ma il valore di una cella su una soglia relativa |
| estremo annuo | min, mediana, media, max, con nota | il massimo tra celle e la cella piu critica, non il picco d'area; la media e la media dei massimi di cella |
| continuo | min, mediana, media, max | grandezze fisiche (DTR, SDII, ET0, aridita, bilancio idrico, gradi-giorno) |
| classe (Winkler, UNEP) | classe sulla media (di cella e d'area) e frequenza delle classi tra celle, in % di area pesata | una classe e un'etichetta ordinale: la media dei codici non ha significato |

| Indice | Famiglia | Tipo | Statistiche tra celle mostrate |
|---|---|---|---|
| `ID` | Temperatura (ETCCDI) | conteggio | min, mediana, media, max |
| `GSL` | Temperatura (ETCCDI) | conteggio | min, mediana, media, max |
| `TXn` | Temperatura (ETCCDI) | estremo | min, mediana, media, max (max = cella più critica, non picco d'area) |
| `TX10p` | Temperatura (ETCCDI) | percentile | 1° quartile, mediana, media, 3° quartile (niente min e max) |
| `TN10p` | Temperatura (ETCCDI) | percentile | 1° quartile, mediana, media, 3° quartile (niente min e max) |
| `TX90p` | Temperatura (ETCCDI) | percentile | 1° quartile, mediana, media, 3° quartile (niente min e max) |
| `TN90p` | Temperatura (ETCCDI) | percentile | 1° quartile, mediana, media, 3° quartile (niente min e max) |
| `WSDI` | Temperatura (ETCCDI) | conteggio | min, mediana, media, max |
| `CSDI` | Temperatura (ETCCDI) | conteggio | min, mediana, media, max |
| `DTR` | Temperatura (ETCCDI) | continuo | min, mediana, media, max |
| `R10mm` | Precipitazione (ETCCDI) | conteggio | min, mediana, media, max |
| `SDII` | Precipitazione (ETCCDI) | continuo | min, mediana, media, max |
| `CWD` | Precipitazione (ETCCDI) | conteggio | min, mediana, media, max |
| `R95pTOT` | Precipitazione (ETCCDI) | percentile | 1° quartile, mediana, media, 3° quartile (niente min e max) |
| `R99pTOT` | Precipitazione (ETCCDI) | percentile | 1° quartile, mediana, media, 3° quartile (niente min e max) |
| `EHF_max` | Ondate di calore: EHF | estremo | min, mediana, media, max (max = cella più critica, non picco d'area) |
| `EHF_giorni` | Ondate di calore: EHF | conteggio | min, mediana, media, max |
| `EHF_severi` | Ondate di calore: EHF | conteggio | min, mediana, media, max |
| `EHF_estremi` | Ondate di calore: EHF | conteggio | min, mediana, media, max |
| `lancet_giorni` | Ondate di calore: Lancet Countdown | conteggio | min, mediana, media, max |
| `lancet_eventi` | Ondate di calore: Lancet Countdown | conteggio | min, mediana, media, max |
| `et0_hargreaves` | Evapotraspirazione e aridità | continuo | min, mediana, media, max |
| `aridity_index` | Evapotraspirazione e aridità | continuo | min, mediana, media, max |
| `cwb` | Evapotraspirazione e aridità | continuo | min, mediana, media, max |
| `GDD_winkler` | Accumulo termico stagionale | continuo | min, mediana, media, max |
| `winkler_class` | Accumulo termico stagionale | classe | classe della media e frequenza delle classi tra celle |
| `huglin` | Accumulo termico stagionale | continuo | min, mediana, media, max |
| `SPI{n}_min`, `SPEI{n}_min` | Siccità: SPI, SPEI | estremo | min, mediana, media, max (max = cella più critica, non picco d'area) |
| `SPI{n}_mesi_secchi`, `SPEI{n}_mesi_secchi` | Siccità: SPI, SPEI | conteggio | min, mediana, media, max |
| `FFMC_max`, `DMC_max`, `DC_max`, `ISI_max`, `BUI_max`, `FWI_max` | Pericolo di incendio: FWI canadese | estremo | min, mediana, media, max (max = cella più critica, non picco d'area) |
| `FWI_giorni_alto`, `FWI_giorni_molto_alto` | Pericolo di incendio: FWI canadese | conteggio | min, mediana, media, max |

Dettagli: la classe Winkler si calcola sul GDD medio di finestra (di cella e d'area); la classe UNEP sul rapporto delle medie di finestra `(media cwb + media ET0) / media ET0`, non sulla media dei rapporti annui; la definizione UNEP e su 30 anni mentre le finestre del report sono di 20 (classificazione indicativa, dichiarata nel testo).

Allineamento con le statistiche per cella esistenti: `edh_gridmap.cell_stats` calcola per ogni cella minimo, massimo, mediana e media tra gli anni (non pesati, variabilita temporale) e poi applica la maschera dei centri; `edh_gridarea` cambia solo quali celle sono visibili nella mappa interattiva (intersezione con l'area) e non cambia la media d'area. Le statistiche tra celle del report sono un'altra cosa (dispersione spaziale della media di finestra) con gli stessi nomi di statistica; usano la stessa maschera dei centri della media d'area. `cell_stats` funziona anche sugli indici aggiuntivi (`G.cell_stats(RN.clim_nuovi(clim, res), include_hourly=False)`, provato in un test), ma la cella 7b del notebook non li include di default.

### Modello di rischio a sotto-indici (8/12/2026, opt-in)

Implementato in `f6760e1` (conteggi per categoria e deduplicazione unica), `6883508` (modello), `6168240` (pesi ottimizzabili), `417bc98` (pipeline e report), `e218dfa` (notebook), `b5de19e` (metodi, FORMULE, documentazione). [Nota 10/12/2026: il modello `legacy` è stato rimosso dal notebook e `multi` è l'unico; il testo seguente è la cronologia.] Il predefinito resta `legacy` (`legacy_heat_v1`, test di regressione); `multi` si attiva con `MODELLO_RISCHIO = "multi"` nella cella di configurazione. Rischio complessivo = solo caldo; precipitazioni intense, siccita e vento hanno H_sub e R_sub a parte; energia, agroclima e freddo sono descrittivi. Pesi, range e motivazioni: `docs/SOTTOINDICI_PROPOSTA.md`; formule: `docs/FORMULE.md` sezione 13. Provato solo con dati sintetici.

## Non fatto

- Modello a sotto-indici: bande disgiunte (32-38 e >= 38) non implementate (alternativa documentata); nessuna prova con dati EDH reali, Colab, Word reale o browser; pesi e range non validati; le categorie dei servizi non sono ottimizzate dai dati.
- Fase C (SPI, SPEI, FWI, bioclim, De Martonne, Lang, Emberger, indici mensili e bootstrap di Zhang et al. 2005 sono implementati dal 13/12/2026, non provati con dati EDH reali): emisfero Sud (GSL, Huglin, Winkler); collegamento a `indicators_year` (scelto invece il collegamento al report con `indici_nuovi`, che non cambia i risultati esistenti); indici aggiuntivi nel selettore per cella della cella 7b del notebook; estrazioni a punti senza griglia: nel report niente mappe e statistiche tra celle.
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
9. Mediana e quartili tra celle: pesati con cos(lat) (definizione sopra, a posizioni intermedie) oppure semplici; scelti i pesati per coerenza con la media d'area, dichiarato; i quartili differiscono da `numpy` (metodo lineare).
10. Statistiche tra celle sulla maschera dei centri (come la media d'area esistente), non sull'intersezione di `edh_gridarea`: con celle di bordo piccole i valori possono cambiare di poco.
11. Tipo degli indici di durata su percentile (WSDI, CSDI) e degli estremi annui (TXn, EHF_max): trattati come conteggi e come estremi (min, mediana, media, max); solo gli indici in percentuale e in quantita su percentile (TX10p, TN10p, TX90p, TN90p, R95pTOT, R99pTOT) sono senza min e max.
12. Classi UNEP sulle finestre di 20 anni del report (la definizione e su 30 anni): indicative.

13. Modello a sotto-indici: tutti i range dei nuovi indici sono segnaposto; `heat_index_max` e `wbgt_shade_max` hanno 0,05 ciascuno (la proposta dava 0,10 in totale); `TN90p` con range 10-60; `aridity_index` continuo invece delle classi UNEP; `wind_mean` e `rh_mean` esclusi dal vento; ombra solo in H; la proposta Monte Carlo usa un limite di +-50 %; le mappe di `punti_funzioni` ora deduplicano a 50 m come i conteggi.

## Rischi

- Dati sintetici nei test: i valori degli indici su dati EDH reali possono differire (struttura delle dimensioni, `NaN`, tempi di calcolo dei percentili).
- Le mappe dipendono da servizi esterni (tile, Leaflet, plugin dello screenshot); senza rete la mappa non ha sfondo.
- Le zone arricchite prima della sessione non hanno gli strati: la sezione 7c lo segnala e le mappe mostrano solo i dati disponibili.
- Un conteggio zero di strutture non prova l'assenza di strutture (OSM incompleto, elenchi ufficiali parziali).
- `docs/climindex.py` non e stato copiato: differisce per l'Heat Index sotto 80 °F e ha un QDM semplificato.
- Costo di `indici_nuovi_da_clim` e delle schede sul report su aree grandi non misurato (6 anni di dati sintetici su 6 celle: circa 4 s per gli indici e alcune decine di secondi per le 27 schede).
- Questo piano e su `sviluppo`; l'allineamento di `main` richiede una pull request decisa dal proprietario.

## Aggiornamento del 09/12/2026 (decisioni del proprietario)

- Classi UNEP di aridità per cella nel report (scheda propria con mappa e frequenze), nella 7b (classe sulla media di cella, legenda a classi) e nelle schede, come la regione Winkler (`450e615`).
- Nomi italiani con unità e soglia in tutte le figure e tabelle, identificativi tecnici solo come nota secondaria (`9303ba1`, `docs/ETICHETTE_INDICATORI.md`).
- `RUN_INDICI_NUOVI` e `RUN_MAPPE_DATI` True di default, costo misurato in `docs/MEMORIA.md` (`b786a42`).
