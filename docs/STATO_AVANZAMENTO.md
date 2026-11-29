# Stato di avanzamento

Aggiornato al 29/11/2026. Branch `main`: codice fino al commit `7701a71`. Documentazione: `docs/MANUALE_TECNICO.md` (architettura, moduli, limiti), `docs/FORMULE.md` (formule), `docs/VERIFICA_SCIENTIFICA.md`.

## Riepilogo

| Area | Stato | Verifica |
|---|---|---|
| Estrazione e indicatori (`edh_climate.py`) | Presente, solo Climate DT fino al 2049 | Letto il codice di `main`; dati EDH reali non provati |
| Pipeline unica e contratto (`edh_pipeline.py`, `edh_contract.py`) | Presente | Letti; test sintetici; suite Colab del 28/11/2026 (196 passati) precede gli ultimi commit |
| Radiazione, Tmr, indici con il sole (`edh_radiation.py`, `edh_risk_sun.py`) | Presente, solo dati orari | Letti; non validati su dati reali; `offset_min=-30` non verificato |
| Esposizione/vulnerabilita e rischio (`edh_socio.py`, `edh_risk_norm.py`, `edh_risk_calibration.py`, `edh_windows_ranges.py`) | Presente | Letti (tranne `edh_calibrate_range.py`); range e pesi segnaposto |
| Dati aperti (`edh_open_data.py`, `edh_istat.py`, `edh_soil.py`, `edh_autodata.py`) | Presente | `edh_open_data.py` ed `edh_soil.py` letti; `edh_istat.py` ed `edh_autodata.py` non letti; il notebook dichiara una prova su dati reali (Roma, 28/11/2026) |
| Funzioni sensibili da elenchi ufficiali (`edh_facilities.py`) | Presente (`0e9ab3b`, stato nelle zone `399c70a`) | Test sintetici; nessun file ufficiale reale provato |
| Ombreggiamento da edifici (`edh_shadow.py`) | Presente (`c0f93ce`, correzione CRS `09c2e19`) | Test sintetici; nessun edificio reale; nessuna verifica indipendente |
| Provenienza di `ombra_pct` e funzioni sensibili nel report | Collegata (`2983221`, `0212616`, `dfbfb4f`) | Test pubblicati, non ancora eseguiti sui moduli veri |
| ERA5 e QDM (`era5_compare.py`) | Presente | Letto; non provato su dati reali |
| Anni tipo, EPW (`edh_weather_years.py`, `edh_tmy_sandia.py`) | Presente | Letti; EPW non validati con EnergyPlus; `typical_year_sandia` non collegato a `run_epw` |
| Export Excel, immagini, pulsante PNG, CMCC, mappa per cella | Presente | Letti; sfondo satellitare e browser non provati |
| Report Word (`edh_report*.py`) | Presente | Test sintetici; Word reale non aperto |
| Notebook unico (`pipeline_unica_edh.ipynb`) | Presente su `main` | Letta solo la prima parte (fino alla sezione 5d); non eseguito end-to-end; lista dei test senza `test_report_provenienza.py`, `test_status_fonti.py` e `test_report_deltamap.py`; test nella sezione 2 |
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
| `f6dcb90`, `d87afb1`, `8dbe22d` | Manuale tecnico e stato di avanzamento aggiornati |
| `7701a71` | `edh_report.delta_map_png`: scala di colore in alto a sinistra; `test_report_deltamap.py` (firma di `edh_maplegend.add_inset_colorbar` verificata sul file) |

## Errori corretti

Il commit `f10cbf0` era stato motivato con un conflitto tra `h_utci_ge32/38` di `edh_climate` e `COMBINED_KEYS`. Il conflitto non esiste nella versione di `edh_climate.py` su `main`, dove gli indicatori UTCI si chiamano `h_utci_shade_ge32/38/46`: la diagnosi si basava su una copia locale piu vecchia del modulo. Il vincolo su `with_utci` e stato rimosso in `16f0b23`.

Il 28/11/2026 un risultato «3 passed» per `test_report_sections.py` e stato letto come conferma della provenienza nel report, ma il file pubblicato ne contiene 10: in Colab girava ancora la versione vecchia. La conferma non c'e ancora.

## Futuro fino al 2100 (vincolo trasversale)

Il codice deve calcolare anche periodi futuri fino al 2100 con i modelli CMIP6. Oggi non lo fa: la pipeline usa solo il Climate DT di Destination Earth, che copre dal 1990 al 2049 (`edh_windows_ranges.COVERAGE`: historical 1990-2014, SSP3-7.0 2015-2049; finestre predefinite 1995-2014 e 2030-2049).

Fonti da valutare (verificate solo a livello di catalogo):

- [CMIP6 sull'Earth Data Hub](https://earthdatahub.destine.eu/collections/cmip6): collezione multi-modello con proiezioni 2015-2100. Un dataset ([CESM2](https://earthdatahub.destine.eu/collections/cmip6/datasets/NCAR-CESM2-ScenarioMIP-r10i1p1f1-day-gn)) e giornaliero. NON verificati: elenco dei modelli disponibili, scenari, variabili incluse, periodo storico, griglia.
- [CMIP6 del Copernicus Climate Data Store](https://cds.climate.copernicus.eu/datasets/projections-cmip6?tab=overview) e [NEX-GDDP-CMIP6](https://developers.google.com/earth-engine/datasets/catalog/NASA_GDDP-CMIP6) (downscaling statistico NASA): alternative, non valutate.

Conseguenze da gestire prima di costruire altre fasi:

| Punto | Problema |
|---|---|
| Indicatori orari (UTCI, WBGT, Tmr, ore sopra soglia, indicatori sole/ombra) | Non calcolabili da dati giornalieri come oggi; per il periodo oltre il 2049 vanno esclusi, stimati con un metodo dichiarato o sostituiti da indicatori giornalieri. Decisione da prendere |
| Indicatori giornalieri (notti tropicali, giorni caldi, ondate di calore, precipitazione) | Calcolabili, ma con la definizione del modello (`tasmin` e `tasmax` giornalieri); oggi derivano da orari e giorni UTC, quindi i valori non sono confrontabili tra le due sorgenti senza una verifica |
| Costanti e finestre | `COVERAGE`, finestre predefinite, `STRUCTURAL_MAX`, nomi delle variabili e degli esperimenti da rendere dipendenti dalla fonte |
| Modelli e scenari | Un solo modello e scenario oggi; con CMIP6 serve un intervallo tra modelli e una scelta degli scenari; il report dice ancora «solo SSP3-7.0» |
| Calibrazione dei range | Calibrata sul periodo storico: a fine secolo puo saturare; la calibrazione multizona va controllata anche sul futuro |
| Ipotesi statiche | Edifici e `ombra_pct`, funzioni sensibili, censimento, consumo di suolo, albedo ed emissivita restano fissi al 2100 e vanno dichiarati nel report |
| Radiazione | CAMS non copre il futuro: puo validare solo il periodo storico |
| Baseline | Il confronto tra una finestra futura CMIP6 e una storica richiede lo stesso modello e la stessa fonte; mescolare Climate DT (storico) e CMIP6 (futuro) introduce un bias non quantificato |

## Piano in cinque fasi (nuovo flusso)

Ogni fase si chiude con un criterio di uscita. Legenda: fatto, in parte, non fatto, non verificato.

### Fase 1: dati di rischio alternativi a OSM

Criterio di uscita: ogni fonte ha data di aggiornamento, stato indipendente e conteggio nel report; le colonne dei file reali sono verificate.

| Voce | Stato |
|---|---|
| Scuole dall'anagrafe MIM, con data di aggiornamento | In parte: `CATALOGO` e `load_official` presenti; la data di aggiornamento non e registrata nello stato; file reale non provato |
| Strutture sanitarie dal Ministero della Salute, dopo aver controllato se esistono elenchi georeferenziati | In parte: voce nel catalogo; esistenza di elenchi georeferenziati non verificata |
| Overture Maps Places come secondo ripiego, OSM ultimo, con la fonte indicata | Non fatto: Overture non implementato; l'ordine ufficiale, Overture, OSM non esiste |
| Stato indipendente per fonte | In parte: presente per le fonti ufficiali (`399c70a`, `dfbfb4f`); da estendere a Overture e OSM |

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
| Verifica se ERA5 fornisce la radiazione diretta | Non verificato; `0385b99` ha rimosso `avg_sdirswrf` (assente nel dataset Climate DT), ERA5 non controllato |

### Fase 4: rischio e report

| Voce | Stato |
|---|---|
| Rischio calibrato reso esplicito nelle sezioni 7-11, dopo aver verificato `sens=None` | Non iniziato; nel report il caso `sens is None` e gestito (intervallo 5-95% omesso); il notebook non e stato riletto |
| `delta_map_png` in `edh_report.py` con la scala in alto a sinistra | Corretto nel codice (`7701a71`); test non eseguiti; aspetto dell'immagine non verificato |
| Notebook aggiornato con le nuove sezioni e i nuovi test nell'elenco | Non fatto: serve il file completo del notebook; da aggiungere `test_report_provenienza.py`, `test_status_fonti.py`, `test_report_deltamap.py`; test da spostare in fondo; moduli da collegare |

### Fase 5: verifiche e validazione

Criterio di uscita: tutte le voci sotto completate prima di fidarsi dei numeri.

| Voce | Stato |
|---|---|
| pytest completo e `test_notebook.py` in Colab, compresi i test folium di `test_maplegend.py` e `test_export.py` | In parte: 28/11/2026 196 passati, prima dei commit recenti; da rilanciare |
| Mappe 7, 7b e 9 e report Word controllati a mano | Non verificato |
| Confronto GBA e DSM su una o piu zone, eventualmente con SOLWEIG | Non fatto |
| Notti tropicali storiche (59,71) contro ERA5 e osservazioni | Non fatto; il valore 59,71 non e stato verificato da me |
| Calibrazione dei range con campione multizona (`edh_calibrate_range.py` esiste, non letto) | Non fatto |
| Validazione end-to-end su piu aree | Non fatto |

## Attivita fuori fase

- Notebook: `if OFFICIAL_SOURCES: zones.attrs["funzioni_sensibili_stato"] = OFFICIAL_STATUS` nella cella 5c (serve solo senza punti nell'area).
- `shade_override`: non si sa come venga registrato nei risultati; il report non dichiara lo scenario d'ombra.
- Aprire il Word in Microsoft Word; provare pulsante PNG e mappa con selettore in un browser.
- Rileggere `edh_autodata.py`, `edh_istat.py`, `edh_calibrate_range.py` e i notebook secondari.
- Verificare in `FORMULE.md` le soglie di `heavy_rain_days`, `cdd_dry` e `rx5day` contro `indicatori/*.md`.
- Correggere nel `LEGGIMI_sole_rischio.md` il valore 71,56 (il codice da 71,40 al 15 giugno).
- Aggiungere alle schede le sezioni di verifica e limiti con `python tools/aggiungi_verifica_schede.py indicatori`.

## Rischi e punti aperti

- I risultati numerici derivano da dati sintetici nei test.
- Nessun test e stato eseguito dopo `0212616`, compresi quelli di `7701a71`.
- Fino al 2049 i risultati dipendono da un solo modello (Climate DT); oltre il 2049 il codice non calcola ancora nulla.
- Ogni nuova verifica va fatta sul file di `main` (confronto degli SHA).
- Il report e uno strumento di confronto e screening, non un documento certificato.
