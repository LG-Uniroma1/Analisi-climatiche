# Stato di avanzamento

Aggiornato al 29/11/2026. Branch `main`: codice fino al commit `7701a71`. Documentazione: `docs/MANUALE_TECNICO.md` (architettura, moduli, limiti), `docs/FORMULE.md` (formule), `docs/VERIFICA_SCIENTIFICA.md`.

## Riepilogo

| Area | Stato | Verifica |
|---|---|---|
| Estrazione e indicatori (`edh_climate.py`) | Presente | Letto il codice di `main`; dati EDH reali non provati |
| Pipeline unica e contratto (`edh_pipeline.py`, `edh_contract.py`) | Presente | Letti; test sintetici; suite Colab del 28/11/2026 (196 passati) precede gli ultimi commit |
| Radiazione, Tmr, indici con il sole (`edh_radiation.py`, `edh_risk_sun.py`) | Presente | Letti; non validati su dati reali; `offset_min=-30` non verificato |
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
| `f6dcb90` | Manuale tecnico e stato di avanzamento aggiornati |
| `d87afb1` | Stato di avanzamento: piano in cinque fasi |
| `7701a71` | `edh_report.delta_map_png`: scala di colore in alto a sinistra; `test_report_deltamap.py` |

## Errori corretti

Il commit `f10cbf0` era stato motivato con un conflitto tra `h_utci_ge32/38` di `edh_climate` e `COMBINED_KEYS`. Il conflitto non esiste nella versione di `edh_climate.py` su `main`, dove gli indicatori UTCI si chiamano `h_utci_shade_ge32/38/46`: la diagnosi si basava su una copia locale piu vecchia del modulo. Il vincolo su `with_utci` e stato rimosso in `16f0b23`.

Il 28/11/2026 un risultato «3 passed» per `test_report_sections.py` e stato letto come conferma della provenienza nel report, ma il file pubblicato ne contiene 10: in Colab girava ancora la versione vecchia. La conferma non c'e ancora.

## Piano in cinque fasi

Ogni fase si chiude con un criterio di uscita: non si costruisce sulla fase successiva finche il criterio non e soddisfatto. Legenda: fatto, in parte, non fatto, non verificato.

### Fase 0: verifiche

Criterio di uscita: test delle mappe e `test_notebook.py` passano, sezioni 7, 7b e 9 eseguite in Colab senza errori, mappa di riserva corretta.

| Voce | Stato |
|---|---|
| Eseguire pytest sui test delle mappe e `test_notebook.py` | In parte: il 28/11/2026 `test_notebook.py` 6 passati e suite completa 196 passati, ma prima dei commit recenti; da rilanciare |
| Sezioni 7, 7b e 9 in Colab | Non verificato: i commit mappa del 28/11 (stato iniziale, legenda, livello Esri) correggono una mappa 7b vuota, esito in Colab non riconfermato |
| Correggere i test folium di `test_maplegend.py` e quelli di `test_export.py` | Non verificato: nessun fallimento nella suite del 28/11/2026, da riconfermare |
| `delta_map_png` in `edh_report.py`: barra dei colori a destra | Corretto nel codice (`7701a71`): scala inset via `edh_maplegend`; `test_report_deltamap.py` scritto, non eseguito; aspetto dell'immagine non verificato; firma di `add_inset_colorbar` dedotta da `edh_export.py`, `edh_maplegend.py` non letto |

### Fase 1: dati di rischio alternativi a OSM

Criterio di uscita: ogni fonte ha data di aggiornamento, stato indipendente e conteggio dichiarati nel report; le colonne dei file reali sono verificate.

| Voce | Stato |
|---|---|
| Scuole dall'anagrafe MIM, con data di aggiornamento | In parte: `CATALOGO` e `load_official` presenti, data di aggiornamento e file reale non verificati |
| Strutture sanitarie dal Ministero della Salute | In parte: voce nel catalogo; esistenza di elenchi georeferenziati non verificata |
| Overture Maps Places come secondo ripiego, OSM ultimo | Non fatto: Overture non implementato; OSM e gia usato come integrazione |
| Stato indipendente per fonte | In parte: presente per le fonti ufficiali (`399c70a`), nel report (`dfbfb4f`); ISTAT, suolo e verde hanno gia lo stato nel notebook |

### Fase 2: ombre da edifici

Criterio di uscita: confronto con una fonte indipendente (DSM o SOLWEIG) su almeno una zona e parere legale sulla licenza.

| Voce | Stato |
|---|---|
| Interfaccia provider per le altezze, GBA come base | Non fatto: `load_buildings` e `heights_from_raster` esistono, senza interfaccia provider |
| Ombre per posizioni del sole raggruppate per ora e mese, risultato in `ombra_pct` | Fatto con ipotesi: giorno 15 di giugno, luglio e agosto, ore solari 10-18 |
| Parametro `roof_height_factor` (default 1,0) con intervallo di incertezza | In parte: il parametro si chiama `height_factor`; `uncertainty=0.2` produce `ombra_pct_lo/hi` |
| Fonte, risoluzione e licenza nei risultati; parere dell'ufficio legale | In parte: `zones.attrs["ombreggiamento"]` e il report riportano fonte e licenza CC BY-NC 4.0; parere legale non ottenuto; risoluzione da verificare |
| Opzione LiDAR da DSM, anche per tarare il fattore sui tetti | Non fatto: LiDAR escluso per copertura parziale |
| Confronto GBA con DSM o SOLWEIG | Non fatto |

### Fase 3: radiazione, albedo, emissivita

Criterio di uscita: la quota diretta/diffusa e confrontata con una fonte indipendente; le ipotesi sulle superfici sono dichiarate nel report.

| Voce | Stato |
|---|---|
| CAMS per validare la radiazione diretta storica e la quota diretta/diffusa (nessuna copertura degli scenari futuri) | Non iniziato |
| Tabella per classe di superficie con albedo ed emissivita da letteratura, dichiarati come ipotesi | Non iniziato |
| Verificare se ERA5 fornisce la radiazione diretta | Non verificato; il commit `0385b99` ha rimosso `avg_sdirswrf` (assente nel dataset Climate DT), ERA5 non e stato controllato |

### Fase 4: rischio e validazione

Criterio di uscita: rischio calibrato esplicito nel report, notti tropicali confrontate con ERA5 e osservazioni, pipeline validata su piu aree.

| Voce | Stato |
|---|---|
| Rendere esplicito il rischio calibrato nelle sezioni 7-11 del notebook, dopo aver verificato `sens=None` | Non iniziato; nel report `edh_report.py` il caso `sens is None` e gestito (l'intervallo 5-95% viene omesso); il notebook non e stato riletto |
| Confrontare le notti tropicali storiche (59,71) con ERA5 e osservazioni | Non iniziato; il valore 59,71 non e stato verificato da me |
| Rifare la calibrazione dei range con un campione multizona | Non iniziato; `edh_calibrate_range.py` esiste (`47dffcb`), non letto |
| Validare la pipeline su piu aree, non solo Roma | Non iniziato |

## Attivita fuori fase

- Notebook: aggiungere `test_report_provenienza.py`, `test_status_fonti.py` e `test_report_deltamap.py` alla lista dei test, spostare i test in fondo, collegare i moduli non richiamati, aggiungere nella cella 5c `if OFFICIAL_SOURCES: zones.attrs["funzioni_sensibili_stato"] = OFFICIAL_STATUS`. Richiede il file completo del notebook.
- `shade_override`: non si sa come venga registrato nei risultati; il report non dichiara lo scenario d'ombra.
- Aprire il Word in Microsoft Word; provare pulsante PNG e mappa con selettore in un browser.
- Rileggere `edh_autodata.py`, `edh_istat.py`, `edh_calibrate_range.py`, `edh_maplegend.py` e i notebook secondari.
- Verificare in `FORMULE.md` le soglie di `heavy_rain_days`, `cdd_dry` e `rx5day` contro `indicatori/*.md`.
- Correggere nel `LEGGIMI_sole_rischio.md` il valore 71,56 (il codice da 71,40 al 15 giugno).
- Aggiungere alle schede le sezioni di verifica e limiti con `python tools/aggiungi_verifica_schede.py indicatori`.

## Rischi e punti aperti

- I risultati numerici derivano da dati sintetici nei test.
- Il risultato dei test di Colab riguarda i commit precedenti a `0212616`: dopo questi commit nessun test e stato eseguito, compresi quelli di `7701a71`.
- Ogni nuova verifica va fatta sul file di `main` (confronto degli SHA).
- Il report e uno strumento di confronto e screening, non un documento certificato.
