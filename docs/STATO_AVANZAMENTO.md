# Stato di avanzamento

Aggiornato al 30/11/2026 (revisione del pomeriggio, ore 15:40; prima stesura dopo la mezzanotte). Branch `main`: ultimo commit di codice noto `f55d135` (correzione di `edh_fonts`; prima `c72cfd0` con `edh_gridscale`, `f7ad3a3` con il notebook, `3fe4625` con `edh_cmcc_windows`) (i commit tra `1dffdf6` e `bfd3f78` non sono elencati qui: `git log`); SAL del 30/11/2026 in `792441e`, rivisto in `00da215`, `afbe576` e nella revisione del pomeriggio. Documentazione: `docs/MANUALE_TECNICO.md` (architettura, moduli, limiti), `docs/FORMULE.md` (formule), `docs/VERIFICA_SCIENTIFICA.md`, `docs/SAL_2026-11-29.md` e `docs/SAL_2026-11-30.md` (SAL dei due giorni).

## Punto di sviluppo attuale

**Dove siamo.** La Fase 1 (dati di rischio alternativi a OSM) e completa nel codice: ospedali dall'elenco del Ministero della Salute (posizione corretta con Overture), scuole e strutture per anziani da Overture Maps, OSM come ultimo ripiego solo per scuole e anziani, stato indipendente per fonte, tutto collegato in `edh_sensibili.enrich_zones_complete` e separato dagli elenchi ufficiali nel testo del report (`1dffdf6`). Resta aperta la verifica: i due commit di collegamento (`3a1001d`, `1dffdf6`) non sono stati eseguiti in Colab. Il notebook usa il nuovo flusso (sezione 5b, `enrich_zones_complete`): vedi l'aggiornamento del 30/11/2026.

**Aggiornamento del 30/11/2026.** Dopo il 29/11 sono stati aggiunti moduli di supporto, tutti con test sintetici e nessuno provato su dati EDH reali: cache EDH per anno (`edh_cache`, `e9ff890`), limiti e cache delle richieste Overpass (`edh_osm_guard`, `2910ccf`), nomi in italiano in grafici e report (`edh_plain`, `a5d617c`), report con inquadramento iniziale e grafici CMCC sotto la variabile inerente (`edh_report_layout`, `a0faafa`), verifica del font dei grafici CMCC (`edh_fonts`, `ca8f02b`), scala dei colori sempre visibile nelle mappe statiche (`edh_scale`, `c54c204`), ombreggiamento da edifici GBA LoD1 (`edh_gba_lod1`, `bfd3f78`) e mappa 7b con nomi italiani e download (`eb57470`). Il notebook e stato riorganizzato e pubblicato su `main` (81.300 byte, 42 celle): prima cella con tutta la configurazione a modulo, sezione 2 con i moduli di supporto, sezioni opzionali attivabili, test opzionali in fondo, report con inquadramento. E stato validato nella struttura e con una prova a secco con moduli simulati, non eseguito in Colab. Poi i grafici CMCC (sezione 10) sono stati cambiati: per impostazione predefinita si costruiscono dai dati gia scaricati dalla pipeline, senza nuovi download (`edh_cmcc_windows`, `3fe4625`; la serie continua 1990-2049 resta come opzione `SERIE_CMCC`), e gli anni mancanti tra le due finestre non sono piu dipinti dalle warming stripes ne uniti da un segmento nelle linee dei massimi annui. La lentezza osservata nella sezione 10 e attribuita, per deduzione dal codice e non da tempi misurati, al download degli anni in piu. **Suite di test in Colab (30/11/2026): 355 passati, 0 falliti, 13 avvisi, 295 s** (Python 3.13), dopo il caricamento di `edh_weights`, `edh_gridscale` e del notebook con pesi del rischio e `SCALA_MAPPE`. Sono 17 in piu dei 338 delle 10:37 (coerente con gli 8 di `test_weights.py` e i 9 di `test_gridscale.py`; l'elenco dei file lanciati non e stato visto). Dopo e stata pubblicata la correzione di `edh_fonts` con 4 test nuovi (`f55d135`): la suite non e stata ancora rilanciata (attesi 359). Tutti i test usano dati finti; il notebook non e stato eseguito end to end. Dettagli e limiti in `docs/SAL_2026-11-30.md`.

**Nuovi requisiti del 30/11/2026** (stato del codice letto e passi in `docs/SAL_2026-11-30.md`): (1) nelle mappe esportate storico e futuro devono usare la stessa scala di colore: **implementato nella mappa 7b** (`edh_gridscale`, menu `SCALA_MAPPE`: stessa statistica tra storico e futuro per impostazione predefinita, oppure anche tra le quattro statistiche, oppure una scala per mappa; la differenza resta simmetrica); i PNG di storico e futuro non esistono ancora e il report non dichiara la scala; non provato in un browser; (2) i pesi dell'analisi del rischio devono essere variabili della cella di configurazione del notebook: **implementato in parte** con `edh_weights.py` e la sezione «Pesi del rischio» (11 pesi, metodo di combinazione, `SENS_N`, `SENS_SPREAD`, file `pesi_rischio.json`); i test passano in Colab, il notebook non e stato eseguito con dati reali; restano l'appendice del report con pesi e range e il salvataggio dei pesi nel manifest. 

**Decisioni prese il 29/11/2026.**

- Ospedali: solo dall'elenco del Ministero; i luoghi Overture senza corrispondenza sono scartati (a Roma 364 luoghi Overture su 366 con categoria ospedaliera erano in maggioranza medici e ambulatori).
- Scuole: le categorie specifiche di Overture restano; la categoria generica `school` resta solo se il nome contiene una parola da scuola (`generic_name_filter`, attivo di default). Si perdono scuole con nome atipico, per esempio «Columbus Academy».
- Strutture per anziani: solo Overture (e OSM se attivo); nessun elenco ufficiale individuato.
- OSM: ultimo ripiego per scuole e anziani; per gli ospedali torna solo se l'elenco del Ministero e in errore o i codici ISTAT dei comuni non sono disponibili.

**Prossimi passi, in ordine.**

1. Eseguire il notebook (gia su `main`, con pesi del rischio e scala comune; suite verde) in Colab su Roma con i valori predefiniti: `git pull`, riavviare la sessione, leggere gli avvisi, controllare la tabella dei pesi e `pesi_rischio.json` (sezione 6), la legenda della mappa 7b (scala comune) e nella sezione 10 le due serie e il tempo impiegato.
2. Confermare che i test del SAL del 29/11 (`test_sensibili_flusso.py`, `test_report_overture.py`, `test_report_sections.py`, `test_report_provenienza.py`, `test_status_fonti.py`, `test_report_data_fonte.py`) fossero tra i file della suite (355 passati): l'elenco completo dei file lanciati non e stato letto. Rilanciare la suite dopo `f55d135` (359 attesi).
3. Provare `enrich_zones_complete` su Roma con i servizi reali (ISTAT per i comuni, Nominatim per gli indirizzi, Overture, Ministero) e leggere lo stato per fonte nelle zone.
4. Fatto: `edh_fonts._apply_family` risale a `__wrapped__` (`f55d135`, `test_fonts_wrapped.py`, 4 test: in sandbox 2 fallivano con il codice vecchio); da confermare in Colab con il vero `edh_plain`.
5. Eseguire il notebook su Roma con dati reali: controllare inquadramento, scala dei colori nei PNG, ordine dei grafici CMCC e aprire il report in Word; se la struttura nuova del report da errore, leggerne il messaggio (il notebook ricade sul report standard).
6. Scala comune: fatta nella mappa 7b (`edh_gridscale`, `SCALA_MAPPE`); se si aggiungono PNG di storico e futuro (sezione 9 o report) vanno passati gli stessi `vmin` e `vmax` (`edh_gridscale.scale_ranges`) e il report deve dichiarare la scala comune. Pesi del rischio: aggiungere l'appendice del report con pesi e range (leggere `edh_report_sections.py`), salvare i pesi nel manifest e in `calibrazione_range.json`, esporre `sens_spread` in `run_pipeline`.
7. Leggere il file MIM delle scuole statali e verificarne le colonne.
8. Pulizia: rimuovere `data/salute` dal repository sbagliato `Indici-Climatici-EDH` (commit `059a566`); aggiungere `dati_al` a `CATALOGO["ricovero_salute"]`.

## Riepilogo

| Area | Stato | Verifica |
|---|---|---|
| Estrazione e indicatori (`edh_climate.py`) | Presente, solo IFS-NEMO (Climate DT), scenario SSP3-7.0 fino al 2049, dati orari | Letto il codice di `main`; dati EDH reali non provati |
| Pipeline unica e contratto (`edh_pipeline.py`, `edh_contract.py`) | Presente | Letti; test sintetici; suite Colab del 28/11/2026 (196 passati); suite del 30/11/2026: 355 passati su tutti i test (inclusi i commit fino a `c72cfd0`) |
| Radiazione, Tmr, indici con il sole (`edh_radiation.py`, `edh_risk_sun.py`) | Presente, solo dati orari | Letti; non validati su dati reali; `offset_min=-30` non verificato |
| Esposizione/vulnerabilita e rischio (`edh_socio.py`, `edh_risk_norm.py`, `edh_risk_calibration.py`, `edh_windows_ranges.py`) | Presente | Letti (tranne `edh_calibrate_range.py`); range e pesi segnaposto |
| Dati aperti (`edh_open_data.py`, `edh_istat.py`, `edh_soil.py`, `edh_autodata.py`) | Presente | Letti tutti e quattro (29/11/2026); ISTAT: localizzazione e griglia da servizi REST, sezioni dallo zip regionale; il notebook dichiara una prova su dati reali (Roma, 28/11/2026) |
| Funzioni sensibili da elenchi ufficiali (`edh_facilities.py`) | Presente (`0e9ab3b`, stato nelle zone `399c70a`, data di aggiornamento della fonte `5261f1e`) | Test sintetici; nessun file MIM reale provato |
| Overture Maps Places (`edh_overture.py`) | Presente (`389d0f9`, correzione degli scarti `d8a8957`, filtro per nome delle scuole generiche `36a398f`) | 11 test sintetici passati in Colab su `36a398f`; prova su Roma il 29/11/2026 (release 2026-11-18.0, stato ok); elenco di parole e soglia di confidenza tarati su un campione di Roma |
| Ospedali dall'elenco del Ministero della Salute (`edh_salute.py`, `data/salute/`) | Presente (`741bb7b`, `275f5d7`, `a46c9ad`) | 17 test sintetici passati in Colab; prova su Roma via `edh_sensibili`: 40 strutture, 2 righe duplicate, 1 posizione sospetta esclusa; file dati al 01/10/2026; soglie ipotesi tarate su una sola area |
| Collegamento delle fonti (`edh_sensibili.py`) | Presente: `funzioni_sensibili` (`36a398f`), `comuni_istat` ed `enrich_zones_complete` (`3a1001d`) | `funzioni_sensibili` su Roma in Colab: 496 scuole, 59 strutture per anziani, 40 ospedali; 5 test passati su `36a398f`; i 6 test di `3a1001d` provati solo in sandbox con copie minime dei moduli; `comuni_istat` ed `enrich_zones_complete` mai eseguiti con servizi reali |
| Ombreggiamento da edifici (`edh_shadow.py`) | Presente (`c0f93ce`, correzione CRS `09c2e19`) | Test sintetici; nessun edificio reale; nessuna verifica indipendente |
| Provenienza di `ombra_pct` e funzioni sensibili nel report | Collegata (`2983221`, `0212616`, `dfbfb4f`; data della fonte `6529290`; Overture separata dagli elenchi ufficiali `1dffdf6`) | 57 test passati in Colab il 29/11/2026 su `e3a546a` (vedi «Errori corretti»); `1dffdf6` provato solo in sandbox (6 test, copie minime); nessuna prova con un report Word reale |
| ERA5 e QDM (`era5_compare.py`) | Presente | Letto; non provato su dati reali |
| Anni tipo, EPW (`edh_weather_years.py`, `edh_tmy_sandia.py`) | Presente | Letti; EPW non validati con EnergyPlus; `typical_year_sandia` non collegato a `run_epw` |
| Export Excel, immagini, pulsante PNG, CMCC, mappa per cella | Presente; mappa 7b con nomi italiani e download PNG, GeoJSON, CSV (`eb57470`); scala dei colori garantita nei PNG (`c54c204`) | Letti; sfondo satellitare e browser non provati; scala di colore storico e futuro comune (`edh_gridscale`, `c72cfd0`), test in Colab con node, browser reale non provato |
| Report Word (`edh_report*.py`, `edh_report_layout.py`) | Presente; struttura nuova con inquadramento iniziale, schede in ordine logico e grafici CMCC sotto la variabile inerente (`a0faafa`) | Test sintetici (6 per `edh_report_layout`, con moduli del report sostituiti da versioni minime); Word reale non aperto; `edh_report_layout` non provato con i moduli veri e dati reali |
| Notebook unico (`pipeline_unica_edh.ipynb`) | `main`: versione riorganizzata del 30/11/2026 (81.300 byte, 42 celle: configurazione unica a modulo, sezione 2 con i moduli di supporto, sezioni opzionali, test opzionali in fondo, report con inquadramento, sezione 10 con `SERIE_CMCC`) | Struttura validata (`nbformat`, celle compilate, moduli e test citati esistenti, nessun segreto, nessun nome indefinito), prova a secco con moduli simulati in quattro scenari sulla prima versione; la modifica della sezione 10 e controllata solo in struttura e configurazione; non eseguito in Colab, `test_notebook.py` non lanciato sul file nuovo (letto: le chiamate nuove dovrebbero passare); il connettore GitHub mostra i file lunghi troncati: per riscriverli serve il file allegato |
| Moduli di supporto (`edh_cache.py`, `edh_osm_guard.py`, `edh_plain.py`, `edh_scale.py`, `edh_fonts.py`, `edh_cmcc_windows.py`, `edh_weights.py`, `edh_gridscale.py`) | Presenti (`e9ff890`, `2910ccf`, `a5d617c`, `c54c204`, `ca8f02b`, `3fe4625`, `c72cfd0`; `edh_weights.py` caricato via web il 30/11; `f55d135` per `edh_fonts`) | Test sintetici in sandbox (8 per `edh_plain`, 5 per `edh_scale`, 8 per `edh_fonts`, 5 per `edh_cmcc_windows`, 8 per `edh_weights`, 9 per `edh_gridscale`, 4 per `_apply_family` con funzioni avvolte; in Colab passano fino a `c72cfd0` con il vero `edh_cmcc` e `edh_gridmap`); nessuna prova con dati reali, Overpass reale, contextily o download dei font; `edh_fonts` ha un limite noto (vedi «Rischi e punti aperti») |
| Ombreggiamento da edifici GBA LoD1 (`edh_gba_lod1.py`) | Presente (`bfd3f78`) | Test sintetici; non provato sul server reale; la prova precedente della sezione 5c ha dato timeout |
| Documentazione | Manuale, formule, stato e schede degli indicatori | Manuale e formule aggiornati il 29/11/2026 (non ancora con Overture e `edh_sensibili`); le schede non hanno ancora le sezioni di verifica e limiti |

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
| `389d0f9` | `edh_overture.py`, `test_overture.py`: Overture Maps Places come ripiego (query per rettangolo, categorie dalla tassonomia v2, stato per fonte con release) |
| `741bb7b` | `data/salute/`: elenco ufficiale delle strutture di ricovero attive al 01-10-2026 (XLSX scaricato a mano) e README |
| `275f5d7`, `a46c9ad` | `edh_salute.py`, `test_salute.py`: geocodifica con ripiego, confronto con Overture, esiti per struttura, strutture non localizzate nello stato |
| `d8a8957` | `edh_overture.py`: scarti contati solo sulle categorie richieste, `primarie_per_categoria`, `exclude_primary`; test aggiornati |
| `36a398f` | `edh_overture.py`: filtro per nome delle scuole generiche; nuovo `edh_sensibili.py` (`funzioni_sensibili`); `test_sensibili.py` |
| `3a1001d` | `edh_sensibili.py`: `comuni_istat` ed `enrich_zones_complete`; `test_sensibili_flusso.py`; `test_report_overture.py` (pubblicato prima della modifica del report: tra `3a1001d` e `1dffdf6` il test fallisce) |
| `1dffdf6` | `edh_report_sections.py`: le strutture Overture sono separate dagli elenchi ufficiali nel testo, nella tabella di provenienza e nei limiti; testo invariato senza Overture |
| `bfd3f78` | `edh_gba_lod1.py`, `test_gba_lod1.py`: ombreggiamento GBA LoD1 (sezione 5c) |
| `eb57470` | `edh_labels.py`, `edh_gridmap.py`, `test_labels.py`, `test_gridmap_nomi.py`: mappa 7b con nomi italiani e download PNG, GeoJSON, CSV |
| `e9ff890` | `edh_cache.py`, `test_edh_cache.py`: cache EDH per anno |
| `2910ccf` | `edh_osm_guard.py`, `test_osm_guard.py`: limiti e cache Overpass |
| `a5d617c` | `edh_plain.py`, `test_plain.py`: nomi in italiano al posto di sigle e codici (grafici CMCC esclusi) |
| `a0faafa` | `edh_report_layout.py`, `test_report_layout.py`: report con inquadramento e grafici CMCC sotto la variabile inerente |
| `ca8f02b` | `edh_fonts.py`, `test_fonts.py`: verifica del font dei grafici CMCC con installazione e ripiego |
| `c54c204` | `edh_scale.py`, `test_scale.py`: scala dei colori sempre visibile nelle mappe statiche |
| `792441e` | `docs/SAL_2026-11-30.md` |
| `3fe4625` | `edh_cmcc_windows.py`, `test_cmcc_windows.py`: grafici CMCC dai dati gia scaricati, anni mancanti tra le finestre gestiti |
| `00da215` | `docs/SAL_2026-11-30.md` rivisto, commento di `edh_cache.py` |
| `c996dd1` | `test_cmcc_windows.py` (outdir come `Path`) e `test_plain.py` (`restore()` prima del ripristino di `sys.modules`): correzioni ai test |
| `a4abd81` | `test_scale.py`: impostazioni matplotlib predefinite per ogni test |
| `afbe576` | `docs/SAL_2026-11-30.md` con l'esito della suite in Colab |
| upload web del 30/11 (`1a7eb02`, `b00fe3c`, `d5a88c1`) | `edh_weights.py`, `test_weights.py` e documenti: non so quale file sia in quale commit |
| `8474ac0` | upload web: solo `pipeline_unica_edh.ipynb` (versione con i pesi del rischio) |
| `f607de4` | upload web: `docs/MANUALE_TECNICO.docx`, `docs/SAL_2026-11-30.md`, `docs/STATO_AVANZAMENTO.md` |
| `f7ad3a3` | upload web: `pipeline_unica_edh.ipynb` (11 righe aggiunte, 4 tolte: `SCALA_MAPPE` e richiamo in 7b) |
| `c72cfd0` | `edh_gridscale.py`, `test_gridscale.py`: scala comune a storico e futuro nella mappa 7b |
| `f55d135` | `edh_fonts.py` (`_apply_family` risale a `__wrapped__`), `test_fonts_wrapped.py` |

## Errori corretti

Il commit `f10cbf0` era stato motivato con un conflitto tra `h_utci_ge32/38` di `edh_climate` e `COMBINED_KEYS`. Il conflitto non esiste nella versione di `edh_climate.py` su `main`, dove gli indicatori UTCI si chiamano `h_utci_shade_ge32/38/46`: la diagnosi si basava su una copia locale piu vecchia del modulo. Il vincolo su `with_utci` e stato rimosso in `16f0b23`.

Il 28/11/2026 un risultato «3 passed» per `test_report_sections.py` era stato letto come conferma della provenienza nel report, ma il file pubblicato ne contiene 10: in Colab girava ancora la versione vecchia. Il 29/11/2026 la conferma e arrivata solo in parte: nel comando lanciato (`test_report_deltamap.py`, `test_report_data_fonte.py`, `test_facilities_data.py`, `test_report_sections.py`, `test_report_provenienza.py`, `test_status_fonti.py`, `test_facilities.py`, `test_open_data.py`, `test_report.py`) un test di `test_report_sections.py` falliva. L'asserzione cercava `senza_nota = errore;`, ma l'ultima voce dell'elenco e seguita dal punto finale. Il codice di `_stato_fonte` era identico prima e dopo le modifiche del 29/11/2026, quindi l'errore era nel test, non nel codice; corretto in `e3a546a`. Dopo la correzione i test lanciati sono risultati 57 su 57 passati (riportato dall'utente). La suite completa non e stata rilanciata.

Il 29/11/2026, sul lavoro su Overture e sul Ministero della Salute:

- Overture non e una fonte per gli ospedali: 364 luoghi su 366 con categoria primaria `hospital` nell'area di prova; in un campione di nomi senza parola ospedaliera quasi tutti erano medici, poliambulatori, fisioterapie e studi. Per questo gli ospedali vengono dall'elenco del Ministero.
- In `edh_overture.py` gli scarti (chiusi, confidenza bassa) erano contati su tutti i luoghi del rettangolo e non sulle sole categorie richieste: corretto in `d8a8957`. Resta un limite analogo: `n_generiche_scartate_per_nome` (117 a Roma) e contato sul rettangolo, non sull'area; nell'area le scuole passano da 599 a 496 (circa 103 in meno).
- Un messaggio indicava «42 test»: i test passati in Colab su `36a398f` sono 33 (17 `test_salute.py`, 11 `test_overture.py`, 5 `test_sensibili.py`).
- `test_report_overture.py` e stato pubblicato in `3a1001d`, prima della modifica del report in `1dffdf6`: tra i due commit il test non puo passare.
- Lo stesso XLSX e la cartella `data/salute` sono finiti anche in `Indici-Climatici-EDH` (commit `059a566`), repository sbagliato: da rimuovere.
- Il 30/11/2026: nel SAL e in questo documento il notebook di `main` risultava «troncato dal connettore» e con la cella 5c da sostituire; letto per intero dal file allegato, la sezione 5b usava gia `enrich_zones_complete` e `duckdb` era gia in `PKGS`. La voce era superata.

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
| Scuole dall'anagrafe MIM, con data di aggiornamento | In parte: `CATALOGO` e `load_official` presenti; `edh_sensibili` accetta l'elenco come `extra_official` (le scuole Overture entro 50 m da una scuola MIM sono scartate). Pagina MIM letta il 29/11/2026: ultimo flusso 2024/25, dati al 06/08/2025 (nessun 2025/26 pubblicato), cioe 480 giorni prima. La data si indica a mano con `dati_al` e viene registrata nello stato (`dati_al`, `eta_giorni`, `datata`; `5261f1e`), mostrata nel report (`6529290`) e nell'esempio del notebook (`a58ac18`); il codice non la legge dal file. Elenco limitato alle scuole statali e della Valle d'Aosta. File reale e nomi delle colonne non letti |
| Strutture sanitarie dal Ministero della Salute | Fatto nel codice, provato su Roma: XLSX in `data/salute/` (1.374 righe, 32 colonne, 97 righe a Roma, nessuna coordinata) geocodificato con ripiego e confrontato con Overture (`edh_salute.py`); nell'area di prova 40 strutture, 2 righe duplicate, 1 posizione sospetta esclusa, strutture non localizzate elencate nello stato. Da fare: `dati_al` in `CATALOGO["ricovero_salute"]` (la data 2026-10-01 e oggi solo in `edh_salute.DATI_AL`); rimuovere `data/salute` da `Indici-Climatici-EDH` (`059a566`); licenza dell'elenco (IODL 2.0 secondo il portale) da controllare; ambulatori e studi medici non sono inclusi |
| Strutture per anziani | Solo Overture (`retirement_home`, `assisted_living_facility`: 59 nell'area di prova; `nursing_home` senza risultati) e OSM se attivo; nessun elenco ufficiale individuato; non verificate rispetto a una fonte indipendente |
| Overture Maps Places come ripiego, OSM ultimo, con la fonte indicata | Fatto nel codice: `edh_overture.py` (release 2026-11-18.0, da aggiornare a mano) e ordine ufficiale, Overture, OSM in `edh_sensibili` (OSM solo per scuole e anziani; ospedali solo dal Ministero, a meno di errore). Scuole generiche filtrate per nome. Collegato al notebook (sezione 5b) |
| Stato indipendente per fonte | In parte: presente per elenchi ufficiali, Ministero e Overture (`overture_scuole`, `overture_anziani`), con data di aggiornamento; il report separa Overture dagli elenchi ufficiali (`1dffdf6`); OSM non ha uno stato proprio (resta nel `sensitive_report`) |
| Collegamento al flusso | In parte: `enrich_zones_complete` e `comuni_istat` pubblicati, non eseguiti con servizi reali; la sezione 5b del notebook di `main` (letta il 30/11/2026) li usa gia, mai eseguita con i servizi reali. Limiti: `comuni_istat` usa il rettangolo delle zone (puo includere comuni confinanti); oltre `max_rows` = 200 righe da geocodificare l'elenco del Ministero va in errore e gli ospedali tornano a OSM; la prima geocodifica su Roma dura minuti (Nominatim: 1 richiesta al secondo, poi cache) |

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
| Notebook aggiornato con le nuove sezioni e i nuovi test nell'elenco | Fatto e pubblicato su `main` (sezione 5b con `enrich_zones_complete`, 46 file di test elencati con `test_cmcc_windows.py`, test opzionali e in fondo, sezione 10 con `SERIE_CMCC`); non eseguito in Colab |
| Pesi del rischio configurabili nella cella di configurazione del notebook | Fatto in parte (30/11/2026): `edh_weights.py` (pesi del pericolo, di esposizione e vulnerabilita; metodo; controlli; tabella; JSON; sensibilita con scarto diverso) e sezione «Pesi del rischio» nel notebook, passati a `run_pipeline` e alla sezione 6b; 8 test passati in Colab (suite da 355). Non eseguito con dati reali. Da fare: appendice del report con pesi e range, pesi nel manifest e in `calibrazione_range.json`. I pesi sono scelte del valutatore, non validate; `run_pipeline` non espone `sens_spread` (con scarto diverso da 0,4 la sensibilita si rifa nel notebook senza riscrivere i file) |
| Stessa scala di colore per storico e futuro nelle mappe esportate | Fatto per la mappa 7b (30/11/2026, `c72cfd0`): `edh_gridscale` calcola i limiti sull'unione di storico e futuro (stessa statistica, predefinito) o anche delle quattro statistiche; la differenza resta simmetrica; legenda dichiarata; 9 test passati in Colab (JavaScript con node). Non provato in un browser reale. Da fare solo se si aggiungono PNG di storico e futuro: stessi `vmin` e `vmax`, e dichiarazione nel report |

### Fase 5: verifiche e validazione

Criterio di uscita: tutte le voci sotto completate prima di fidarsi dei numeri.

| Voce | Stato |
|---|---|
| pytest completo e `test_notebook.py` in Colab, compresi i test folium di `test_maplegend.py` e `test_export.py` | Fatto in parte: 30/11/2026 suite completa in Colab, 355 passati e 0 falliti (Python 3.13, fino a `c72cfd0`), compresi `test_notebook.py` (controllo statico), `test_cmcc_windows.py`, `test_weights.py` e `test_gridscale.py`; l'elenco dei file lanciati non e stato letto per intero, quindi la presenza dei test di `3a1001d` e `1dffdf6` va confermata; `test_fonts_wrapped.py` (`f55d135`) non ancora eseguito in Colab |
| Mappe 7, 7b e 9 e report Word controllati a mano | Non verificato |
| Confronto GBA e DSM su una o piu zone, eventualmente con SOLWEIG | Non fatto |
| Notti tropicali storiche (59,71) contro ERA5 e osservazioni | Non fatto; il valore 59,71 non e stato verificato da me |
| Calibrazione dei range con campione multizona (`edh_calibrate_range.py` esiste, non letto) | Non fatto |
| Validazione end-to-end su piu aree | Non fatto |
| Funzioni sensibili: confronto con una fonte indipendente (scuole non statali, strutture per anziani); calibrazione delle soglie del Ministero su piu comuni | Non fatto |

## Attivita fuori fase

- Notebook: `zones.attrs["funzioni_sensibili_stato"] = OFFICIAL_STATUS` nella cella 5c: fatto in `a58ac18` (serve solo senza punti nell'area; non provato con un file ufficiale reale). Con `enrich_zones_complete` lo stato e registrato dalla funzione.
- `shade_override`: non si sa come venga registrato nei risultati; il report non dichiara lo scenario d'ombra.
- Il report e la documentazione devono nominare il modello (IFS-NEMO) e la versione del dataset.
- Aprire il Word in Microsoft Word; provare pulsante PNG e mappa con selettore in un browser.
- Rileggere `edh_calibrate_range.py` e i notebook secondari (`edh_istat.py` ed `edh_autodata.py` sono stati letti il 29/11/2026).
- Overture: la release (2026-11-18.0) si aggiorna a mano; scoperta dell'ultima release dal catalogo non implementata.
- Aggiornare il manuale (`docs/MANUALE_TECNICO.docx`, quello di riferimento; il `.md` e obsoleto) con `edh_overture.py`, `edh_salute.py`, `edh_sensibili.py`, `edh_cache.py`, `edh_osm_guard.py`, `edh_plain.py`, `edh_report_layout.py`, `edh_fonts.py`, `edh_scale.py`, `edh_cmcc_windows.py`, `edh_weights.py` ed `edh_gridscale.py`: il contenuto del `.docx` non e stato letto.
- Verificare in `FORMULE.md` le soglie di `heavy_rain_days`, `cdd_dry` e `rx5day` contro `indicatori/*.md`. Nota: `edh_climate.THR` ha `heavy_rain=20.0` e `wet_day=1.0` mm, e `cdd_dry` e la sequenza massima con pr < 1 mm.
- Correggere nel `LEGGIMI_sole_rischio.md` il valore 71,56 (il codice da 71,40 al 15 giugno).
- Aggiungere alle schede le sezioni di verifica e limiti con `python tools/aggiungi_verifica_schede.py indicatori`.

## Rischi e punti aperti

- I risultati numerici derivano da dati sintetici nei test.
- Test eseguiti in Colab: 30/11/2026 suite completa, 355 passati, 0 falliti (fino a `c72cfd0`); 29/11/2026 57 passati nei file elencati in «Errori corretti» (su `e3a546a`) e 33 su `test_salute.py`, `test_overture.py`, `test_sensibili.py` (su `36a398f`). Da confermare: che `test_sensibili_flusso.py`, `test_report_overture.py` e i 10 test di `test_report_sections.py` fossero nella suite del 30/11. Tutti i test usano dati finti.
- Il connettore GitHub mostra i file lunghi troncati (30/11/2026: questo documento e il notebook): per riscriverli serve il file allegato, non la lettura via connettore. Il notebook di `main` e stato letto per intero dal file allegato (stessa dimensione, 55.150 byte).
- Il notebook riorganizzato (su `main`) non e stato eseguito in Colab, ne con dati EDH reali; `test_notebook.py` e passato in Colab il 30/11/2026 ma e un controllo statico.
- `edh_cmcc_windows`: i 5 test passano in Colab con il vero `edh_cmcc` e dati sintetici; non e provato con dati reali ne nel notebook; con due finestre separate i grafici CMCC lunghi hanno un vuoto negli anni intermedi e la didascalia del report non lo segnala. La causa della lentezza della sezione 10 (download degli anni mancanti) e dedotta dal codice, non misurata.
- `edh_fonts._apply_family`: corretto in `f55d135` (risale a `__wrapped__`); la correzione e provata solo con funzioni finte avvolte e non ancora con il vero `edh_plain`.
- I PNG gia salvati in `immagini/` e `report_png/` non si aggiornano da soli: vanno rigenerati dopo aver attivato `edh_plain` e `edh_scale`.
- Causa della scala assente nei PNG con sfondo satellitare non riprodotta (ipotesi: modulo vecchio in memoria dopo `git pull`, oppure un livello con zorder alto): `edh_scale` copre entrambe, non verificata con contextily reale.
- Il collegamento delle fonti non e mai stato eseguito con i servizi reali (ISTAT per i comuni, Nominatim, Overture, Ministero) in un'unica chiamata.
- Le scuole non statali e le strutture per anziani dipendono da Overture e non sono state confrontate con una fonte indipendente.
- Fino al 2049 i risultati dipendono da un solo modello (IFS-NEMO); oltre il 2049 il codice non calcola ancora nulla.
- Ogni nuova verifica va fatta sul file di `main` (confronto degli SHA).
- Il report e uno strumento di confronto e screening, non un documento certificato.
- `edh_weights`: `test_weights.py` legge i pesi dal notebook e verifica i valori predefiniti con `edh_risk_sun` ed `edh_risk_norm`: i test passano in Colab (suite da 355). `E._hazard_score` e il calcolo completo di `compute_risk_abs` con pesi diversi non sono provati con dati reali.
- `edh_gridscale` modifica il JavaScript di `edh_gridmap` con sostituzioni di testo: se `edh_gridmap` cambia, il modulo solleva un errore chiaro invece di produrre una mappa diversa.
- Il notebook su `main` contiene i valori di prova dell'utente (periodi 2013-2014 e 2048-2049, `BUFFER_KM` 2,0, `USE_OSM` attivo) e un indirizzo email in `USER_AGENT`.
