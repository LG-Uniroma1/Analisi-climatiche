# Stato di avanzamento

Aggiornato al 29/11/2026. Branch `main`: codice fino al commit `a58ac18`. Documentazione: `docs/MANUALE_TECNICO.md` (architettura, moduli, limiti), `docs/FORMULE.md` (formule), `docs/VERIFICA_SCIENTIFICA.md`.

## Riepilogo

| Area | Stato | Verifica |
|---|---|---|
| Estrazione e indicatori (`edh_climate.py`) | Presente, solo IFS-NEMO (Climate DT), scenario SSP3-7.0 fino al 2049, dati orari | Letto il codice di `main`; dati EDH reali non provati |
| Pipeline unica e contratto (`edh_pipeline.py`, `edh_contract.py`) | Presente | Letti; test sintetici; suite Colab del 28/11/2026 (196 passati) precede gli ultimi commit |
| Radiazione, Tmr, indici con il sole (`edh_radiation.py`, `edh_risk_sun.py`) | Presente, solo dati orari | Letti; non validati su dati reali; `offset_min=-30` non verificato |
| Esposizione/vulnerabilita e rischio (`edh_socio.py`, `edh_risk_norm.py`, `edh_risk_calibration.py`, `edh_windows_ranges.py`) | Presente | Letti (tranne `edh_calibrate_range.py`); range e pesi segnaposto |
| Dati aperti (`edh_open_data.py`, `edh_istat.py`, `edh_soil.py`, `edh_autodata.py`) | Presente | `edh_open_data.py` ed `edh_soil.py` letti; `edh_istat.py` ed `edh_autodata.py` non letti; il notebook dichiara una prova su dati reali (Roma, 28/11/2026) |
| Funzioni sensibili da elenchi ufficiali (`edh_facilities.py`) | Presente (`0e9ab3b`, stato nelle zone `399c70a`, data di aggiornamento della fonte `5261f1e`) | Test sintetici; nessun file ufficiale reale provato |
| Ombreggiamento da edifici (`edh_shadow.py`) | Presente (`c0f93ce`, correzione CRS `09c2e19`) | Test sintetici; nessun edificio reale; nessuna verifica indipendente |
| Provenienza di `ombra_pct` e funzioni sensibili nel report | Collegata (`2983221`, `0212616`, `dfbfb4f`; data della fonte ufficiale nel testo `6529290`) | Test eseguiti in Colab il 29/11/2026 su `e3a546a` (57 passati, vedi «Errori corretti»); nessuna prova con un report Word reale |
| ERA5 e QDM (`era5_compare.py`) | Presente | Letto; non provato su dati reali |
| Anni tipo, EPW (`edh_weather_years.py`, `edh_tmy_sandia.py`) | Presente | Letti; EPW non validati con EnergyPlus; `typical_year_sandia` non collegato a `run_epw` |
| Export Excel, immagini, pulsante PNG, CMCC, mappa per cella | Presente | Letti; sfondo satellitare e browser non provati |
| Report Word (`edh_report*.py`) | Presente | Test sintetici; Word reale non aperto |
| Notebook unico (`pipeline_unica_edh.ipynb`) | Presente su `main`; cella 5c aggiornata in `a58ac18` | Letta solo la prima parte (fino all'inizio della sezione 5d; il connettore tronca il resto); non eseguito end-to-end; lista dei test senza `test_report_provenienza.py`, `test_status_fonti.py`, `test_report_deltamap.py`, `test_report_data_fonte.py` e `test_facilities_data.py`; test nella sezione 2; esito di `test_notebook.py` su `a58ac18` non visto |
| Documentazione | Manuale, formule, stato e schede degli indicatori | Manuale e formule aggiornati il 29/11/2026; le schede non hanno ancora le sezioni di verifica e limiti |

## Commit principali

| Commit | Contenuto |
|---|---|
| `f10cbf0`, `16f0b23` | Indicatori con il sole anno per anno; UTCI con radiazione calcolato una volta sola |
| `0e9ab3b`, `9e98c92` | `edh_facilities.py`, `test_facilities.py`, notebook (esistono copie duplicate `7aec853`, `a841958`, `8691c49`) |
| `c0f93ce`, `248f3d5` | `edh_shadow.py`, `test_shadow.py`, notebook (duplicato `3d10f57`) |
| `09c2e19`, `0e8b266` | Correzione del CRS di `edh_shadow.py`; `LEGGIMI_sole_rischio.md` (duplicato `0ea5e6d`) |
| `2983221` | `edh_report_sections.py`: provenienza di `ombra_pct` e funzioni sensibili; `test_report_sections.py` |
| `522bc65` | Nuovo `docs/FORMULE.md`; manuale tecnico aggiornato |
| `0212616` | `edh_report.py`: `build_report` passa `prov=S.provenance(zones)`; `test_report_provenienza.py` (duplicato `fcfb547`) |
| `399c70a` | Stato per fonte ufficiale: `load_official` e `enrich_zones_open`; `test_status_fonti.py` |
| `dfbfb4f` | Una fonte ufficiale in errore mostra la nota e non un conteggio zero |
| `f6dcb90`, `d87afb1`, `8dbe22d`, `2351347` | Manuale tecnico e stato di avanzamento aggiornati |
| `7701a71` | `edh_report.delta_map_png`: scala di colore in alto a sinistra; `test_report_deltamap.py` (firma di `edh_maplegend.add_inset_colorbar` verificata sul file) |
| `5261f1e` | `edh_facilities.py`: `dati_al`, `eta_giorni` e `datata` nello stato di ogni fonte ufficiale, con nota se la fonte e vecchia (oltre 365 giorni); `CATALOGO["scuole_mim"]` con data verificata; `test_facilities_data.py` |
| `6529290` | `edh_report_sections.py`: la data di aggiornamento compare nello stato per fonte del report; `test_report_data_fonte.py` |
| `e3a546a` | `test_report_sections.py`: corretta un'asserzione errata |
| `a58ac18` | Notebook, cella 5c: `dati_al` nell'esempio MIM e `zones.attrs["funzioni_sensibili_stato"] = OFFICIAL_STATUS` (con controllo che `OFFICIAL_STATUS` esista); il commit riscrive il JSON del notebook, quindi il diff contiene anche righe di sola formattazione |

## Errori corretti

Il commit `f10cbf0` era stato motivato con un conflitto tra `h_utci_ge32/38` di `edh_climate` e `COMBINED_KEYS`. Il conflitto non esiste nella versione di `edh_climate.py` su `main`, dove gli indicatori UTCI si chiamano `h_utci_shade_ge32/38/46`: la diagnosi si basava su una copia locale piu vecchia del modulo. Il vincolo su `with_utci` e stato rimosso in `16f0b23`.

Il 28/11/2026 un risultato «3 passed» per `test_report_sections.py` era stato letto come conferma della provenienza nel report, ma il file pubblicato ne contiene 10: in Colab girava ancora la versione vecchia. Il 29/11/2026 la conferma e arrivata solo in parte: nel comando lanciato (`test_report_deltamap.py`, `test_report_data_fonte.py`, `test_facilities_data.py`, `test_report_sections.py`, `test_report_provenienza.py`, `test_status_fonti.py`, `test_facilities.py`, `test_open_data.py`, `test_report.py`) un test di `test_report_sections.py` falliva. L'asserzione cercava `senza_nota = errore;`, ma l'ultima voce dell'elenco e seguita dal punto finale. Il codice di `_stato_fonte` era identico prima e dopo le modifiche del 29/11/2026, quindi l'errore era nel test, non nel codice; corretto in `e3a546a`. Dopo la correzione i test lanciati sono risultati 57 su 57 passati (riportato dall'utente). La suite completa non e stata rilanciata.

## Sviluppi futuri: altri scenari, modelli e periodi fino al 2100

Requisito: il codice deve poter calcolare anche periodi futuri fino al 2100 con i modelli CMIP6, e altri scenari di emissione. Oggi non lo fa. Questa sezione riporta solo cio che e stato letto per intero sul codice di `main` e sulle schede del catalogo [Earth Data Hub](https://earthdatahub.destine.eu/) (consultate il 29/11/2026).

### Stato del codice (letto in `edh_climate.py` e `edh_windows_ranges.py`)

| Aspetto | Stato |
|---|---|
| Modello | Solo IFS-NEMO. `DATASET_PATTERN = "IFS-NEMO-{exp}-sfc-hourly-high-{mode}-v0"` e `STD_PATTERN = "IFS-NEMO-{exp}-sfc-hourly-standard-v0"`; i nomi coincidono con quelli degli URL nelle schede del catalogo. Nessun codice per IFS-FESOM o ICON |
| Esperimenti | `EXPERIMENTS`: `historical` (`hist`), `SSP3-7.0`, `control` (`cont`). `run_analysis` usa solo historical e SSP3-7.0; `control` e in `extract` e `COVERAGE` ma non nella pipeline. Altri SSP non previsti; il report scrive «solo SSP3-7.0» |
| Periodi | historical 1990-2014, SSP3-7.0 2015-2049, control 1990-1999; finestre predefinite 1995-2014 e 2030-2049 |
| Passo temporale | Orario; gli indicatori giornalieri nascono da `resample(time="1D")` su giorni UTC |
| Risoluzione | `RES_DEG`: `timeseries` e `maps` 0,044 (circa 5 km, griglia HEALPix H1024), `standard` 0,35 (nel testo della scheda: circa 0,44, griglia H128; i metadati dicono 0,35) |
| Variabili | `CORE_VARS` = `t2m`, `d2m`, `u10`, `v10`, `avg_tprate`; `STATIC_VARS` = `lsm`, `orog`. Il dataset ad alta risoluzione ne ha solo queste 7; quello standard ne ha molte di piu, tra cui `avg_sdswrf` e `avg_sdlwrf`, senza radiazione diretta |
| Accesso | Dataset ristretti: serve l'accesso potenziato (Upgraded Access) di DestinE; `open_edh` apre `https://edh:<token>@api.earthdatahub.destine.eu/climate-dt-2/<nome>.zarr` con `zarr_format=3` |
| Predisposto | `edh_windows_ranges.resolve_ranges(..., resolution="daily")` usa giorni invece di ore; `expected_steps` supporta calendari `noleap` e `360_day` e passo giornaliero. Non verificato che `compute_indicators` funzioni con calendari non standard |

### Altri modelli del Climate DT (fino al 2049)

Il Climate DT ha tre modelli accoppiati: IFS-NEMO, IFS-FESOM e ICON. Per ICON esiste un dataset orario ad alta risoluzione, SSP3-7.0, 2015-2049 ([portfolio DestinE](https://dataportfolio.ivv-islet.central.data.destination-earth.eu/collections/EO.ECMWF.DAT.D1.DT_CLIMATE.G2.SSP3-7.0_ICON_HOURLY_HIGH_MAPS)). La disponibilita di IFS-FESOM sull'Earth Data Hub non e stata verificata; i dataset del catalogo letti sono tutti con scenario SSP3-7.0 e non sono stati trovati altri SSP del Climate DT (la collezione non e stata letta per intero).

Valutazioni ufficiali ([IFS-NEMO](https://platform.destine.eu/docs/climate-dt-user-guide/doc/evaluation/ifs_nemo.html), [IFS-FESOM](https://platform.destine.eu/docs/climate-dt-user-guide/doc//evaluation/ifs_fesom.html), storico 1990-2014, confronto con ERA5):

| Parametro | IFS-NEMO | IFS-FESOM |
|---|---|---|
| Bias medio globale T2 | -0,10 K, RMSE 0,96 K | 0,14 K, RMSE 1,22 K |
| Bias freddo dello stato medio | circa 0,25 °C | circa 0,25 °C |
| Trend storico globale | leggermente piu debole delle osservazioni | segue ERA5 da vicino |
| Proiezione | accelerazione del trend storico di circa il 75% | accelerazione, senza valore |

Non e stato trovato un confronto del riscaldamento futuro tra i tre modelli. La valutazione con stazioni SYNOP (preprint EGUsphere 2026-3364) copre IFS-NEMO, IFS-FESOM e ICON per 1991-2014, ma i valori numerici per modello non sono stati letti per intero e non sono riportati qui.

### CMIP6 sull'Earth Data Hub (giornaliero, 2015-2100)

La collezione [CMIP6](https://earthdatahub.destine.eu/collections/cmip6) contiene proiezioni 2015-2100 con passo di un giorno. I dataset sono nominati «ScenarioMIP» e coprono solo il periodo futuro: nelle schede lette non c'e un periodo storico (1850-2014) nello stesso dataset. Estensione spaziale globale; la risoluzione spaziale non e indicata nelle schede.

Schede lette per intero ([NorESM2-MM](https://earthdatahub.destine.eu/collections/cmip6/datasets/NCC-NorESM2-MM-ScenarioMIP-r1i1p1f1-day-gn), [MPI-ESM1-2-HR](https://earthdatahub.destine.eu/collections/cmip6/datasets/DKRZ-MPI-ESM1-2-HR-ScenarioMIP-r1i1p1f1-day-gn), [EC-Earth3-CC](https://earthdatahub.destine.eu/collections/cmip6/datasets/EC-Earth3-CC-ScenarioMIP-r1i1p1f1-day-gr), [CMCC-CM2-SR5](https://earthdatahub.destine.eu/collections/cmip6/datasets/CMCC-CM2-SR5-ScenarioMIP-r1i1p1f1-day-gn)):

| Dataset | Scenari | `tasmax`/`tasmin` | Umidita | Vento | Radiazione | Dimensione |
|---|---|---|---|---|---|---|
| NorESM2-MM | SSP1-2.6, SSP2-4.5, SSP3-7.0 | Si | `hurs`, `huss` | `sfcWind` (no `sfcWindmax`, no `uas`/`vas`) | `rsds`, `rsus`, `rlds`, `rlus` | 333 GB |
| MPI-ESM1-2-HR | il testo dice «due» SSP ma ne descrive quattro: SSP1-2.6, SSP2-4.5, SSP3-7.0, SSP5-8.5 | Si | `hurs`, `hursmax`, `hursmin`, `huss` | `sfcWind`, `sfcWindmax`, `uas`, `vas` | `rsds`, `rsus`, `rlds`, `rlus` | 852 GB |
| EC-Earth3-CC | solo SSP2-4.5 e SSP5-8.5 (nessun SSP3-7.0) | Si | `hurs`, `huss` | `sfcWindmax`, `uas`, `vas` (no `sfcWind`) | `rsds`, `rlds`, `rlus` (no `rsus`) | 593 GB |
| CMCC-CM2-SR5 | SSP1-2.6, SSP2-4.5, SSP3-7.0, SSP5-8.5 | No (solo `tas`) | `hurs`, `huss` | `sfcWind`, `sfcWindmax`, `uas`, `vas` | `rsds`, `rsus`, `rlds`, `rlus` | 528 GB |

Non verificati: CESM2 (variabili da rileggere), IPSL-CM6A-LR (nessuna scheda trovata sull'Hub), altri modelli della collezione (elenco completo non letto). Accesso: `https://edh:<key>@data.earthdatahub.destine.eu/cmip6/<nome>-v0.zarr` con `zarr_format=3`, quindi host e percorso diversi da `open_edh`; non e indicato se serva l'accesso potenziato.

### Compatibilita con gli indicatori attuali

Con `tas`, `tasmax`, `tasmin`, `pr`, `hurs`/`huss`, `sfcWind`/`sfcWindmax`, `rsds` giornalieri (NorESM2-MM, MPI-ESM1-2-HR, EC-Earth3-CC):

| Gruppo | Indicatori | Esito |
|---|---|---|
| Temperatura estrema | `TXx`, `TNn`, `TNx`, `summer_days`, `hot_days`, `very_hot_days`, `tropical_nights`, `frost_days`, `heatwave_*` | Calcolabili da `tasmax`/`tasmin`, ma con la definizione del modello; non confrontabili senza verifica con quelli ricavati da dati orari su giorni UTC. Non calcolabili con CMCC |
| Media e gradi-giorno | `tmean`, `HDD`, `CDD` | Calcolabili (anche con CMCC e con la sola `tas`) |
| Precipitazione | `prcptot`, `rx1day`, `rx5day`, `wet_days`, `heavy_rain_days`, `cdd_dry` | Calcolabili da `pr` giornaliera (da kg m-2 s-1 a mm/giorno) |
| Vento | `wind_mean`, `wind_max` | `wind_mean` da `sfcWind` (o da `uas`/`vas`), `wind_max` da `sfcWindmax` dove presente |
| Comfort | `heat_index`, `humidex`, `wbgt_shade`, `utci`, ore sopra soglia `h_*`, classi UTCI | Non calcolabili come oggi (servono T e umidita orarie); solo stime giornaliere con un metodo dichiarato |
| Sole e ombra | Tmr, `h_utci_sun_*`, `h_wbgt_sun_*`, `ombra_pct` come quota di ore | Non calcolabili: c'e solo `rsds` giornaliera, senza quota diretta |

### Lavori da fare (in ordine, prima di costruire altre fasi)

1. Decidere per il periodo oltre il 2049 cosa fare degli indici di comfort: escluderli, stimarli da dati giornalieri con un metodo dichiarato, o sostituirli con indicatori giornalieri. Va deciso prima di scrivere codice.
2. Leggere le schede mancanti (CESM2, IPSL se esiste, collezione completa) e verificare scenari, griglia e disponibilita del periodo storico.
3. Scegliere modelli e scenari. Per restare sul SSP3-7.0 con temperature estreme i dataset confermati sono NorESM2-MM e, se il testo della scheda e sbagliato sul numero di SSP, MPI-ESM1-2-HR. EC-Earth3-CC non ha SSP3-7.0; CMCC non ha `tasmax`/`tasmin`.
4. Funzione di apertura dei CMIP6 (host `data.earthdatahub.destine.eu`), tabella dei nomi delle variabili (`tas`, `tasmax`, `pr`, ...) e conversione delle unita (K, kg m-2 s-1).
5. `EXPERIMENTS`, `PERIODS`, `COVERAGE`, finestre predefinite e testo del report resi dipendenti dalla sorgente; scenario e modello dichiarati nei risultati.
6. Indicatori giornalieri da `tasmax`/`tasmin`/`pr`; verifica della compatibilita con calendari non standard.
7. Baseline coerente: confrontare futuro e storico dello stesso modello. Mescolare IFS-NEMO storico e CMIP6 futuro introduce un bias non quantificato.
8. Risoluzione e bias: le celle CMIP6 sono molto piu grandi di 5 km (valore non indicato nelle schede); valutare correzione del bias con `era5_compare.qdm` (non provato su CMIP6) e dichiarare nel report che una zona cade in una sola cella.
9. Piu modelli e scenari: intervallo tra modelli nel report. Fino al 2049 IFS-FESOM e ICON dello stesso Climate DT sono un'alternativa a minor costo, da verificare sull'Hub.
10. Ipotesi statiche fino al 2100, dichiarate nel report: edifici e `ombra_pct`, funzioni sensibili, censimento, consumo di suolo, albedo ed emissivita. CAMS non copre il futuro. Range del rischio da ricalibrare anche sul futuro (possibile saturazione).

## Piano in cinque fasi (nuovo flusso)

Ogni fase si chiude con un criterio di uscita. Legenda: fatto, in parte, non fatto, non verificato.

### Fase 1: dati di rischio alternativi a OSM

Criterio di uscita: ogni fonte ha data di aggiornamento, stato indipendente e conteggio nel report; le colonne dei file reali sono verificate.

| Voce | Stato |
|---|---|
| Scuole dall'anagrafe MIM, con data di aggiornamento | In parte: `CATALOGO` e `load_official` presenti. Pagina MIM letta il 29/11/2026: ultimo flusso 2024/25, dati al 06/08/2025 (nessun 2025/26 pubblicato), cioe 480 giorni prima. La data si indica a mano con `dati_al` e viene registrata nello stato (`dati_al`, `eta_giorni`, `datata`; `5261f1e`), mostrata nel report (`6529290`) e nell'esempio del notebook (`a58ac18`); il codice non la legge dal file. Elenco limitato alle scuole statali e della Valle d'Aosta. File reale e nomi delle colonne non provati |
| Strutture sanitarie dal Ministero della Salute, dopo aver controllato se esistono elenchi georeferenziati | In parte: pagina letta il 29/11/2026. Pubblica un XLSX di strutture di ricovero pubbliche e private con riferimento «attive al 1-10-2026», con denominazione, codice e indirizzo; la pagina non indica coordinate e non ho trovato un elenco georeferenziato nazionale: serve la geocodifica degli indirizzi (`geocode=True`, posizione approssimata). File non scaricato, colonne non verificate. La data non e ancora nel `CATALOGO` di `ricovero_salute`. Strutture per anziani: non coperte da questo elenco, fonte da individuare |
| Overture Maps Places come secondo ripiego, OSM ultimo, con la fonte indicata | Non fatto: Overture non implementato; l'ordine ufficiale, Overture, OSM non esiste |
| Stato indipendente per fonte | In parte: presente per le fonti ufficiali (`399c70a`, `dfbfb4f`), ora con data di aggiornamento; da estendere a Overture e OSM |

### Fase 2: ombre da edifici

Criterio di uscita: vedi Fase 5 (confronto GBA e DSM); parere legale sulla licenza.

| Voce | Stato |
|---|---|
| Interfaccia provider per le altezze, GBA come base nazionale | Non fatto: esistono `load_buildings` e `heights_from_raster`, senza interfaccia provider |
| `edh_shadow.py`: ombre per ora e mese, risultato in `ombra_pct` per zona | In parte: posizioni del sole per il 15 di giugno, luglio e agosto, ore solari 10-18; non un ciclo orario per tutti i mesi |
| Parametro `roof_height_factor` (default 1,0) e intervallo di incertezza | In parte: il parametro si chiama `height_factor`; `uncertainty=0.2` produce `ombra_pct_lo/hi` |
| Fonte, risoluzione e licenza (CC BY-NC 4.0) registrate nei risultati | In parte: fonte e licenza in `zones.attrs["ombreggiamento"]` e nel report; risoluzione da verificare; parere legale non ottenuto |
| Opzione LiDAR dove disponibile | Non fatto |

### Fase 3: radiazione, albedo, emissivita

| Voce | Stato |
|---|---|
| CAMS per la radiazione diretta storica e la quota diretta/diffusa (non copre il futuro) | Non iniziato |
| Tabella per classe di superficie per albedo ed emissivita, valori dichiarati come ipotesi | Non iniziato |
| Verifica se ERA5 fornisce la radiazione diretta | Non verificato; il dataset standard IFS-NEMO ha `avg_sdswrf` (totale) e non la diretta, in accordo con la rimozione di `avg_sdirswrf` in `0385b99`; ERA5 non controllato |

### Fase 4: rischio e report

| Voce | Stato |
|---|---|
| Rischio calibrato reso esplicito nelle sezioni 7-11, dopo aver verificato `sens=None` | Non iniziato; nel report il caso `sens is None` e gestito (intervallo 5-95% omesso); il notebook non e stato riletto |
| `delta_map_png` in `edh_report.py` con la scala in alto a sinistra | Corretto nel codice (`7701a71`); `test_report_deltamap.py` passato in Colab il 29/11/2026; aspetto dell'immagine non verificato |
| Notebook aggiornato con le nuove sezioni e i nuovi test nell'elenco | Non fatto: serve il file completo del notebook; da aggiungere `test_report_provenienza.py`, `test_status_fonti.py`, `test_report_deltamap.py`, `test_report_data_fonte.py`, `test_facilities_data.py`; test da spostare in fondo; moduli da collegare |

### Fase 5: verifiche e validazione

Criterio di uscita: tutte le voci sotto completate prima di fidarsi dei numeri.

| Voce | Stato |
|---|---|
| pytest completo e `test_notebook.py` in Colab, compresi i test folium di `test_maplegend.py` e `test_export.py` | In parte: 28/11/2026 196 passati, prima dei commit recenti; 29/11/2026 57 passati sui file elencati in «Errori corretti»; suite completa e `test_notebook.py` su `a58ac18` da rilanciare |
| Mappe 7, 7b e 9 e report Word controllati a mano | Non verificato |
| Confronto GBA e DSM su una o piu zone, eventualmente con SOLWEIG | Non fatto |
| Notti tropicali storiche (59,71) contro ERA5 e osservazioni | Non fatto; il valore 59,71 non e stato verificato da me |
| Calibrazione dei range con campione multizona (`edh_calibrate_range.py` esiste, non letto) | Non fatto |
| Validazione end-to-end su piu aree | Non fatto |

## Attivita fuori fase

- Notebook: `zones.attrs["funzioni_sensibili_stato"] = OFFICIAL_STATUS` nella cella 5c: fatto in `a58ac18` (serve solo senza punti nell'area; non provato con un file ufficiale reale).
- `shade_override`: non si sa come venga registrato nei risultati; il report non dichiara lo scenario d'ombra.
- Il report e la documentazione devono nominare il modello (IFS-NEMO) e la versione del dataset.
- Aprire il Word in Microsoft Word; provare pulsante PNG e mappa con selettore in un browser.
- Rileggere `edh_autodata.py`, `edh_istat.py`, `edh_calibrate_range.py` e i notebook secondari.
- Verificare in `FORMULE.md` le soglie di `heavy_rain_days`, `cdd_dry` e `rx5day` contro `indicatori/*.md`. Nota: `edh_climate.THR` ha `heavy_rain=20.0` e `wet_day=1.0` mm, e `cdd_dry` e la sequenza massima con pr < 1 mm.
- Correggere nel `LEGGIMI_sole_rischio.md` il valore 71,56 (il codice da 71,40 al 15 giugno).
- Aggiungere alle schede le sezioni di verifica e limiti con `python tools/aggiungi_verifica_schede.py indicatori`.

## Rischi e punti aperti

- I risultati numerici derivano da dati sintetici nei test.
- Test eseguiti in Colab il 29/11/2026 su `e3a546a`: 57 passati nei file elencati in «Errori corretti». Non eseguiti: la suite completa e `test_notebook.py` dopo `a58ac18`.
- Il connettore GitHub tronca il notebook a meta della sezione 5d: finche non lo si legge per intero non e sicuro riscriverlo con uno strumento che sostituisce l'intero file.
- Fino al 2049 i risultati dipendono da un solo modello (IFS-NEMO); oltre il 2049 il codice non calcola ancora nulla.
- Ogni nuova verifica va fatta sul file di `main` (confronto degli SHA).
- Il report e uno strumento di confronto e screening, non un documento certificato.
