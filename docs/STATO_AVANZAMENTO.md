# Stato di avanzamento

Aggiornato al 08/12/2026 (sera, Lotto 2), sul ramo `sviluppo`: Lotto 2 del backlog di revisione AC-08, AC-09, AC-10 (`ba19723` completezza, calendari CF, sequenze continue, contesto ai batch, registro degli indici; `fe282ea` tre pesature, area di intersezione, regole di mappa e di aggregazione, risoluzione della radiazione; `c439c77` harness di validazione e test differenziali xclim; `303f0ff` correzione di tolleranza di un test; R e risultati invariati con dati completi, tre cambi dichiarati in `docs/FORMULE.md` 15.5; SAL: `docs/SAL_2026-12-08_lotto2.md`; formule: `docs/FORMULE.md` sezione 15; registro: `docs/REGISTRO_INDICI.md`; nessuna validazione con dati reali: serve Colab). Precedente: aggiornato al 08/12/2026 (sera), sul ramo `sviluppo`: Lotto 1 del backlog di revisione AC-01..AC-06 (`4eba1a6`, `688c3be`, `f1f55e0`, `36c0e8c`, `317cf86`, `093a6bc`; manifest completo, pesi effettivi per zona, pericolo richiesto/eseguito/escluso, isolamento dei ganci del report, `sens_seed`, `performance.json`; R e risultati invariati; SAL: `docs/SAL_2026-12-08_lotto1.md`; formule: `docs/FORMULE.md` sezione 14; il passaggio su `main` e di /root). Precedente: aggiornato al 08/12/2026, sul ramo `sviluppo` (modello di rischio a sotto-indici: `f6760e1`, `6883508`, `6168240`, `417bc98`, `e218dfa`, `b5de19e`; SAL: `docs/SAL_2026-12-08.md`; suite 517 passati, 5 saltati, 0 falliti in sandbox con dati sintetici, non provato in Colab ne con dati EDH reali). Stato precedente: 07/12/2026 (notte), sul ramo `sviluppo` (ultimo commit di codice `745d39e`, poi notebook `81bb6d7`, pubblicato su `origin/sviluppo`; `main` non e stato toccato). Sul ramo `sviluppo`, dopo `fb7d159`: `474f5d6`, `eaffcb8`, `d7c2c93` (chiusure), `ab69a10`, `b8f0eb4`, `eb4310e` (Fase C), `1f0ff8e`, `98898ee`, `8541c65` (Fase B), `4895f49`, `b520580`, `16c19c7` (base dinamica dei percentili e durata Lancet), `745d39e`, `81bb6d7` (impermeabilizzazione vera). Quanto segue, fino a «Branch `main`», e la versione precedente dell'intestazione (stato di `main`): Branch `main`: ultimo commit di codice `d13207c` (07/12/2026, Fase A, in attesa di pubblicazione al momento della stesura); prima `f75341a` (correzione di `test_report_weights.py`), `4a81893` (05/12/2026, correzione di `test_salute.py`), `655c24f` (notebook, 06/12/2026) e `75263463` (`edh_gridarea`), `04641e8` (notebook salvato da Colab, 30/11/2026), `b25d1fc` (`edh_report_weights`), `f55d135` (correzione di `edh_fonts`), `c72cfd0` (`edh_gridscale`), `f7ad3a3` (notebook) e `3fe4625` (`edh_cmcc_windows`) (i commit tra `1dffdf6` e `bfd3f78` non sono elencati qui: `git log`); SAL del 30/11/2026 in `792441e`, rivisto in `00da215`, `afbe576`, `4280187` e nella revisione del pomeriggio. Piano delle mappe dei dati di rischio e dei nuovi indici: `docs/PIANO_MAPPE_E_INDICI.md` (presente su `sviluppo`; non su `main`). SAL del 07/12/2026: `docs/SAL_2026-12-07.md`. Documentazione: `docs/MANUALE_TECNICO.md` (architettura, moduli, limiti), `docs/FORMULE.md` (formule), `docs/VERIFICA_SCIENTIFICA.md`, `docs/SAL_2026-11-29.md` e `docs/SAL_2026-11-30.md` (SAL dei due giorni).

## Punto di sviluppo attuale

**Aggiornamento del 08/12/2026 (calibrazione dei sotto-indici).** Calibrazione opt-in dei range del modello multi (`edh_calibra_sottoindici.py`, `8f694be`; cella 6c2 del notebook, `7f0cf59`; decisioni indicatore per indicatore in `docs/CALIBRAZIONE_SOTTOINDICI.md`, `c8915b3`; SAL: `docs/SAL_2026-12-08_calibrazione.md`). Calibrabili i conteggi a soglia fissa e rx1day, rx5day, giorni asciutti; parziali EHF, Lancet, Tmr 60 e vento; non calibrabili gli indici a percentile con base propria, aridità UNEP, bilancio idrico, precipitazione totale, massimi annui di indice di calore e WBGT ed energia. Range mai applicati in silenzio (`APPLY_CALIBRATED`), dichiarati in `pesi_rischio.json`, manifest e report; sensibilità disponibile anche con i calibrati. Suite: 748 passati, 3 saltati, 0 falliti. Provato solo con dati sintetici: non provato su Colab né su dati EDH reali.

**Aggiornamento del 08/12/2026 (AC-11, memoria).** Modalita a basso consumo (`retain_raw=False`, `RISPARMIA_RAM`), validazione ERA5 solo storica, Excel a flusso, immagini con sfondo riusato e stampa della RAM per fase: commit `b864faf`, `daf1968`, `1053c82`, `2ff2080`, `c69b976`, `02136e5`. Suite completa in sandbox: 720 passati, 3 saltati, 0 falliti. Misure e limiti in `docs/MEMORIA.md` e `docs/SAL_2026-12-08_ram.md`; non provato in Colab con dati reali.

**Dove siamo.** La Fase 1 (dati di rischio alternativi a OSM) e completa nel codice: ospedali dall'elenco del Ministero della Salute (posizione corretta con Overture), scuole e strutture per anziani da Overture Maps, OSM come ultimo ripiego solo per scuole e anziani, stato indipendente per fonte, tutto collegato in `edh_sensibili.enrich_zones_complete` e separato dagli elenchi ufficiali nel testo del report (`1dffdf6`). Resta aperta la verifica: i due commit di collegamento (`3a1001d`, `1dffdf6`) non sono stati eseguiti in Colab. Il notebook usa il nuovo flusso (sezione 5b, `enrich_zones_complete`): vedi l'aggiornamento del 30/11/2026.

**Aggiornamento del 30/11/2026.** Dopo il 29/11 sono stati aggiunti moduli di supporto, tutti con test sintetici e nessuno provato su dati EDH reali: cache EDH per anno (`edh_cache`, `e9ff890`), limiti e cache delle richieste Overpass (`edh_osm_guard`, `2910ccf`), nomi in italiano in grafici e report (`edh_plain`, `a5d617c`), report con inquadramento iniziale e grafici CMCC sotto la variabile inerente (`edh_report_layout`, `a0faafa`), verifica del font dei grafici CMCC (`edh_fonts`, `ca8f02b`), scala dei colori sempre visibile nelle mappe statiche (`edh_scale`, `c54c204`), ombreggiamento da edifici GBA LoD1 (`edh_gba_lod1`, `bfd3f78`) e mappa 7b con nomi italiani e download (`eb57470`). Il notebook e stato riorganizzato e pubblicato su `main` (81.300 byte, 42 celle): prima cella con tutta la configurazione a modulo, sezione 2 con i moduli di supporto, sezioni opzionali attivabili, test opzionali in fondo, report con inquadramento. E stato validato nella struttura e con una prova a secco con moduli simulati, non eseguito in Colab. Poi i grafici CMCC (sezione 10) sono stati cambiati: per impostazione predefinita si costruiscono dai dati gia scaricati dalla pipeline, senza nuovi download (`edh_cmcc_windows`, `3fe4625`; la serie continua 1990-2049 resta come opzione `SERIE_CMCC`), e gli anni mancanti tra le due finestre non sono piu dipinti dalle warming stripes ne uniti da un segmento nelle linee dei massimi annui. La lentezza osservata nella sezione 10 e attribuita, per deduzione dal codice e non da tempi misurati, al download degli anni in piu. **Suite di test in Colab (30/11/2026): 355 passati, 0 falliti, 13 avvisi, 295 s** (Python 3.13), dopo il caricamento di `edh_weights`, `edh_gridscale` e del notebook con pesi del rischio e `SCALA_MAPPE`. Sono 17 in piu dei 338 delle 10:37 (coerente con gli 8 di `test_weights.py` e i 9 di `test_gridscale.py`; l'elenco dei file lanciati non e stato visto). Dopo e stata pubblicata la correzione di `edh_fonts` con 4 test nuovi (`f55d135`): la suite non e stata ancora rilanciata (attesi 359). Tutti i test usano dati finti; il notebook non e stato eseguito end to end. Dettagli e limiti in `docs/SAL_2026-11-30.md`.

**Aggiornamento del 30/11 sera e del 05-06/12/2026.** Dopo la suite da 355 test sono stati aggiunti, tutti con test sintetici e nessuno provato su dati EDH reali: pesi e intervalli del rischio nel report e nel manifest (`edh_report_weights.py`, `test_report_weights.py`, `b25d1fc`: appendice «Pesi e intervalli del rischio», assunzioni del rischio coerenti con i pesi scelti, voce `pesi_rischio` in `pipeline_manifest.json` e in `calibrazione_range.json`) e celle della mappa 7b colorate per intersezione con l'area o il buffer (`edh_gridarea.py`, `test_gridarea.py`, `75263463`). `edh_gridarea` nasce da una segnalazione: con un'area piu piccola di una cella la mappa 7b mostrava una sola cella colorata, perche `edh_gridmap.cell_stats` azzerava le celle fuori dalla maschera dell'estrazione, che tiene solo le celle con il **centro** dentro l'area (presente dal primo commit di `edh_gridmap`, `613a61a`, non causata dalla scala comune); ora le celle che intersecano l'area sono colorate (opacita 0,65) e le altre restano trasparenti; la media d'area della tabella di sintesi usa ancora la maschera dei centri. Per attivare i due moduli il notebook deve chiamare `edh_report_weights.apply(out, SENS_N, SENS_SPREAD)` prima del report (sezione 11) e `edh_gridarea.apply()` prima di `G.cell_stats(...)` (sezione 7b), piu `add_to_manifest` nella sezione 6 e i pesi nei metadati della 6b: le righe non sono ancora verificate nel notebook di `main`, che dopo `04641e8` (salvato da Colab, 1,37 MB contro i 90 KB di prima) puo contenere anche gli output delle celle.

**Esito dei test del 05/12/2026.** Nella cella del notebook (i file elencati nella sezione 2) 353 passati e 2 falliti in 291 s, 15 avvisi (Python 3.13, pandas 3.1.2). I 2 falliti erano in `test_salute.py` (`test_confronto_esiti`, `test_da_verificare_richiede_nome_in_parte_simile`): cercavano `None` in una colonna di testo, che con pandas 3 contiene `nan`; non era un difetto di `edh_salute.py`. Il test e stato corretto con `pd.isna` (`4a81893`) e non e stato ancora rilanciato. `test_fonts_wrapped.py`, `test_gridarea.py` e `test_report_weights.py` non sono nell'elenco della sezione 2 (lo segnala `test_notebook.py`): vanno aggiunti e la cella rilanciata (attesi 355 + 4 + 6 + 6 = 371).

**Aggiornamento del 07/12/2026 (Fase A, formule).** Provato in sandbox (Python 3.14, pandas 3): suite completa 376 passati, 4 saltati (mancano `duckdb`, `ipyleaflet`, `rasterio`), 0 falliti, 136 s; non provato in Colab. Sono stati aggiunti `HDD_eurostat` (18 °C con Tm ≤ 15 °C), `CDD_eurostat` ((Tm − 21) con Tm ≥ 24 °C) e `prcptot_etccdi` (solo giorni ≥ 1 mm) accanto a HDD, CDD e `prcptot` del progetto, che restano invariati (`418c6df`); etichette, unita e report con le due definizioni e con la definizione dell'ondata di calore del progetto (Tmax > 35 °C per almeno 3 giorni, diversa da Lancet, EHF e WSDI) (`b692062`, `eccc6c0`); schede e `FORMULE.md` (`bae50e4`). Test con valori calcolati a mano: `test_formule_eurostat.py` (12 test, in `TEST_FILES` della sezione 14 del notebook). Definizioni verificate sui metadati Eurostat `nrg_chdd` e sull'elenco ETCCDI dei 27 indici; i parametri di Lancet Countdown ed EHF non sono stati verificati. Scelta di progetto: Tm giornaliera come media di 24 valori orari del giorno UTC (Eurostat non la specifica; con (Tmax+Tmin)/2 il risultato cambia). I tre indicatori compaiono nelle schede, nell'Excel e nella mappa 7b, non nella tabella di sintesi del report ne nei pesi del rischio. Offset della radiazione: il codice usa +30 min per il Climate DT (`edh_radiation.OFFSET_CLIMATE_DT`) e −30 per ERA5; i testi di report, `LEGGIMI_sole_rischio.md`, schede e `FORMULE.md` dicevano −30 e sono stati corretti (`6c0b818`, `d13207c`), il valore nel codice non e cambiato; il +30 deriva da una sola verifica (correlazione ghi/cos(zenit), Roma, 1-5 luglio 2010) e non e validato altrove. Il test `test_report_weights.py::test_ganci_assunzioni_e_appendice` falliva (confrontava il testo senza rischio con quello con rischio): corretto in `f75341a`. Il notebook di `main` ha 95.754 byte, 43 celle, nessun output e contiene gia le righe di `edh_report_weights` (sezioni 6, 6b, 11) e `edh_gridarea` (7b); resta nello `USER_AGENT` un indirizzo e-mail dell'ente.

**Aggiornamento del 07/12/2026 (notte, ramo `sviluppo`: chiusure, Fase C, Fase B).** Provato in sandbox (Python 3.14, pandas 3.1.2) con dati sintetici: suite completa 424 passati, 4 saltati (mancano `duckdb`, `ipyleaflet`, `rasterio`), 0 falliti, 156 s; non provato in Colab, con dati EDH reali, con ISTAT, Overture, Overpass, ISPRA o Copernicus. Chiusure: `474f5d6` (`edh_osm_guard` salva il nome mancante come `null`; unico caso trovato di confronto con `None` su colonne di testo da correggere), `eaffcb8` (`dati_al` 2026-10-01 in `CATALOGO["ricovero_salute"]`), `d7c2c93` (`sens_spread` in `run_pipeline`, predefinito 0,4). Fase C: `edh_indici_nuovi.py` (ETCCDI mancanti con periodo base dichiarato, EHF, ondata Lancet, Hargreaves-Samani con aridita, GDD/Huglin/Winkler; 27 test a valori calcolati a mano) e sezione 6c del notebook, disattivata di default (`ab69a10`, `b8f0eb4`, `eb4310e`); non collegata a `indicators_year`; scelte da confermare nel piano. Fase B: `edh_mappe_esposizione.py` (mappa folium e PNG a sei pannelli), parametro facoltativo `strati` in `edh_sensibili.enrich_zones_complete` e `edh_open_data.enrich_zones_open`, sezione «Dati di esposizione e vulnerabilita» in `edh_report_layout.build_report` (solo con `esposizione_png`), sezione 7c del notebook disattivata di default (`1f0ff8e`, `98898ee`, `8541c65`; 18 test). I risultati esistenti non cambiano (test di regressione con e senza `strati`). Dettagli, scelte aperte e cose non fatte: `docs/PIANO_MAPPE_E_INDICI.md` e `docs/SAL_2026-12-07.md`.

**Aggiornamento del 07/12/2026 (sera, ramo `sviluppo`: base dinamica, Lancet configurabile, impermeabilizzazione vera).** Provato in sandbox (Python 3.14, pandas 3.1.2) con dati sintetici: suite completa 446 passati, 5 saltati (mancano `duckdb`, `ipyleaflet`, `rasterio`; il nuovo saltato e la lettura di un GeoTIFF vero), 0 falliti, 180 s; non provato in Colab, con dati EDH reali, con HRL Imperviousness reale, ISTAT, Overture, Overpass, ISPRA o Copernicus. Indici nuovi: il periodo di base dei percentili (TX10p, TX90p, TN10p, TN90p, WSDI, CSDI, R95pTOT, R99pTOT, EHF, Lancet) non e piu 1995-2014 ma dinamico: automatico = ultimi 30 anni dello storico, o l'intero storico se piu corto, con avviso sotto i 30 anni; override con `INDICI_BASE_INIZIO` e `INDICI_BASE_FINE` (vuoto = automatico); il periodo effettivo e negli attributi dei Dataset, nella stampa della cella 6c e in `indici_nuovi_periodo_base.json` (`4895f49` modulo e test, `b520580` notebook, `16c19c7` scheda e formule). `INDICI_LANCET_MIN_GIORNI` (predefinito 2) e un parametro `#@param` della prima cella di configurazione e arriva a `edh_indici_nuovi` (cella 6c eseguita in sandbox nel test). Impermeabilizzazione: `edh_mappe_esposizione` usa il raster indicato in `IMPERVIOUS_TIF_PATH` (Copernicus HRL Imperviousness, 254 e 255 trasparenti) e dichiara in mappa, PNG e report se l'impermeabilizzazione viene dal raster o dal ripiego sul consumo di suolo permanente; risultati esistenti invariati (`745d39e`, notebook 7c `81bb6d7`). Scelta di progetto da confermare: la regola «ultimi 30 anni».

**Aggiornamento del 07/12/2026 (tarda sera, ramo `sviluppo`: USER_AGENT senza e-mail, indici nuovi nel report).** Provato in sandbox (Python 3.14, pandas 3.1.2) con dati sintetici: suite completa 467 passati, 5 saltati (mancano `duckdb`, `ipyleaflet`, `rasterio`), 0 falliti, 236 s; non provato in Colab, con dati EDH reali o in Word. `main` e a `4f5573a` (fast-forward da `sviluppo`, autorizzato dal proprietario). Il `USER_AGENT` del notebook non contiene piu l'e-mail dell'ente (`cbfe08e`; l'e-mail resta nella storia git e non e stata riscritta). Il report Word puo includere tutti gli indici di `edh_indici_nuovi` con `build_report(..., indici_nuovi=...)` (dizionario di `indici_nuovi_da_clim` o `"auto"`): sezione con periodo di base e durata Lancet dichiarati, schede per famiglia con mappe, tabelle tra anni e tra celle (media d'area pesata cos(lat), mediana e quartili pesati, solo le statistiche sensate per tipo di indice, classi Winkler e UNEP come classe della media e frequenza tra celle), formule e riferimenti in appendice (`437e2c0`, `0183d2c`, `489e81e`); senza il parametro il report e identico. Notebook: `INDICI_NEL_REPORT`, CSV delle statistiche tra celle e delle classi, `TEST_FILES` (`5a02594`). Tabella «statistica sensata per indice» e scelte aperte (pesi di mediana e quartili, maschera dei centri, classi UNEP su 20 anni): `docs/PIANO_MAPPE_E_INDICI.md`.

**Verifica delle formule e piano del 06/12/2026** (il file `docs/PIANO_MAPPE_E_INDICI.md` non e presente su `main`; confronto per lettura del codice con il catalogo degli indici e le specifiche allegate, senza test numerici). Corretti: Heat Index, Humidex, Stull, temperatura apparente, SU, TR, FD, TXx, TNx, TNn, Rx1day, Rx5day, R20mm, CDD, giorni umidi. Da allineare o dichiarare: HDD e CDD non seguono Eurostat (progetto: 18 e 24 °C senza soglia; Eurostat: 18 con Tm <= 15 °C e 21 con Tm >= 24 °C), `prcptot` somma tutti i giorni (ETCCDI: solo >= 1 mm), l'ondata di calore (Tmax > 35 °C per 3 giorni) non coincide con Lancet, EHF o WSDI, il WBGT all'ombra usa il bulbo umido psicrometrico e tende a sottostimare. Incoerenza da risolvere: `edh_risk_sun` dichiara +30 min per l'offset della radiazione del Climate DT, mentre report e stato scrivono «−30 min assunto». Non verificati `edh_radiation.py`, `edh_shadow.py`, `edh_risk_norm.py`, `edh_socio.py`.

**Requisiti del 30/11/2026** (stato del codice letto e passi in `docs/SAL_2026-11-30.md`): (1) nelle mappe esportate storico e futuro devono usare la stessa scala di colore: **implementato nella mappa 7b** (`edh_gridscale`, menu `SCALA_MAPPE`: stessa statistica tra storico e futuro per impostazione predefinita, oppure anche tra le quattro statistiche, oppure una scala per mappa; la differenza resta simmetrica); i PNG di storico e futuro non esistono ancora e il report non dichiara la scala; non provato in un browser; (2) i pesi dell'analisi del rischio devono essere variabili della cella di configurazione del notebook: **implementato** con `edh_weights.py` e la sezione «Pesi del rischio» (11 pesi, metodo di combinazione, `SENS_N`, `SENS_SPREAD`, file `pesi_rischio.json`), piu appendice del report e manifest (`edh_report_weights`, `b25d1fc`); i test di `edh_weights` passano in Colab, quelli di `edh_report_weights` non ancora eseguiti in Colab, il notebook non e stato eseguito con dati reali; resta `sens_spread` in `run_pipeline` (la sensibilita con scarto diverso da 0,4 si rifa nel notebook senza riscrivere i file) e il collegamento delle righe nel notebook. 

**Decisioni prese il 29/11/2026.**

- Ospedali: solo dall'elenco del Ministero; i luoghi Overture senza corrispondenza sono scartati (a Roma 364 luoghi Overture su 366 con categoria ospedaliera erano in maggioranza medici e ambulatori).
- Scuole: le categorie specifiche di Overture restano; la categoria generica `school` resta solo se il nome contiene una parola da scuola (`generic_name_filter`, attivo di default). Si perdono scuole con nome atipico, per esempio «Columbus Academy».
- Strutture per anziani: solo Overture (e OSM se attivo); nessun elenco ufficiale individuato.
- OSM: ultimo ripiego per scuole e anziani; per gli ospedali torna solo se l'elenco del Ministero e in errore o i codici ISTAT dei comuni non sono disponibili.

**Prossimi passi, in ordine.**

1. Colab: `git pull`, riavviare e rilanciare la cella dei test (sezione 14 del notebook: `test_fonts_wrapped.py`, `test_gridarea.py`, `test_report_weights.py` e `test_formule_eurostat.py` sono gia nell'elenco). Attesi 376 passati piu quelli che in sandbox sono saltati per moduli mancanti (4); `test_salute.py` ricontrollato dopo `4a81893`. Confermare che i test del SAL del 29/11 (`test_sensibili_flusso.py`, `test_report_overture.py`, `test_report_sections.py`, `test_report_provenienza.py`, `test_status_fonti.py`, `test_report_data_fonte.py`) siano tra i file lanciati.
2. Notebook: le righe di `edh_report_weights` (sezioni 6, 6b e 11) e di `edh_gridarea` (sezione 7b) sono presenti in `main` (letto il 07/12/2026); il file ha 95.754 byte e nessun output. Da fare: decidere se togliere l'e-mail dell'ente dallo `USER_AGENT` (repository privato) ed eseguire il notebook in Colab.
3. Eseguire il notebook in Colab su Roma con i valori predefiniti: leggere gli avvisi, controllare la tabella dei pesi, `pesi_rischio.json` e `pipeline_manifest.json` (sezione 6), la mappa 7b (celle colorate per intersezione, scala comune, legenda, in un browser), l'appendice dei pesi nel Word, inquadramento, scala dei colori nei PNG, ordine dei grafici CMCC e i tempi della sezione 10.
4. **Fase A, formule** (fatta il 07/12/2026 in sandbox, vedi sopra; restano: decidere se aggiungere i tre indicatori alla tabella di sintesi e ai pesi, verificare in Colab e la validazione dell'offset +30; testo originale: dichiarare nel report le definizioni di HDD/CDD, `prcptot` e ondata di calore; aggiungere `HDD_eurostat`, `CDD_eurostat`, `prcptot` conforme a ETCCDI; chiarire l'offset della radiazione (+30/−30); test con valori di riferimento).
5. **Fase B, mappe dei dati di rischio** (fatta il 07/12/2026 in sandbox con dati sintetici, `1f0ff8e`, `98898ee`, `8541c65`; da provare in Colab con i servizi reali: ISTAT, Overture, Overpass, ISPRA, raster; testo originale): conservare i punti delle funzioni sensibili e le geometrie ISTAT/suolo; mappa interattiva nel notebook (ISTAT, ospedali, scuole, strutture per anziani, impermeabilizzazione, verde); PNG e sezione «Dati di esposizione e vulnerabilita» nel report.
6. **Fase C, nuovi indici** (fatta in parte il 07/12/2026 in sandbox con dati sintetici, `ab69a10`, `b8f0eb4`, `eb4310e`; non fatti: SPI/SPEI, bioclim, FWI, De Martonne, Lang, Emberger, indici mensili, bootstrap di Zhang et al. 2005, emisfero Sud; vedi `docs/PIANO_MAPPE_E_INDICI.md`; testo originale) dal catalogo (EHF, ondata Lancet, ETCCDI mancanti, Eurostat, Hargreaves, aridita, SPI/SPEI, GDD/Huglin/Winkler/bioclim, FWI), con periodo base dichiarato per gli indici su percentili e per SPI/SPEI.
7. Chiudere i requisiti rimasti (`sens_spread` in `run_pipeline`: fatto in `d7c2c93`); PNG di storico e futuro con gli stessi `vmin` e `vmax` (`edh_gridscale.scale_ranges`) e dichiarazione della scala nel report.
8. Provare `enrich_zones_complete` su Roma con i servizi reali (ISTAT per i comuni, Nominatim per gli indirizzi, Overture, Ministero) e leggere lo stato per fonte nelle zone; confermare in Colab `edh_fonts` con il vero `edh_plain`.
9. Verificare i test su pandas 3 (fatto in sandbox il 07/12/2026: ricerca dei confronti con `None` su colonne di testo in moduli e test, un solo caso corretto, `474f5d6`; la suite passa con pandas 3.1.2; non provato con altre versioni; testo originale: altri confronti con `None` su colonne di testo possono comportarsi come i due corretti in `test_salute.py`).
10. Leggere il file MIM delle scuole statali e verificarne le colonne.
11. Pulizia: rimuovere `data/salute` dal repository sbagliato `Indici-Climatici-EDH` (commit `059a566`); aggiungere `dati_al` a `CATALOGO["ricovero_salute"]` (fatto in `eaffcb8`; la rimozione di `data/salute` dall'altro repository resta da fare).

## Riepilogo

| Area | Stato | Verifica |
|---|---|---|
| Estrazione e indicatori (`edh_climate.py`) | Presente, solo IFS-NEMO (Climate DT), scenario SSP3-7.0 fino al 2049, dati orari | Letto il codice di `main`; dati EDH reali non provati |
| Pipeline unica e contratto (`edh_pipeline.py`, `edh_contract.py`) | Presente | Letti; test sintetici; suite Colab del 28/11/2026 (196 passati); suite del 30/11/2026: 355 passati su tutti i test (inclusi i commit fino a `c72cfd0`) |
| Radiazione, Tmr, indici con il sole (`edh_radiation.py`, `edh_risk_sun.py`) | Presente, solo dati orari | Letti; non validati su dati reali; offset +30 min per il Climate DT (−30 per ERA5), verificato solo su Roma 1-5/07/2010 |
| Esposizione/vulnerabilita e rischio (`edh_socio.py`, `edh_risk_norm.py`, `edh_risk_calibration.py`, `edh_windows_ranges.py`) | Presente; pesi configurabili (`edh_weights.py`) e riportati nel report e nel manifest (`edh_report_weights.py`, `b25d1fc`) | Letti (tranne `edh_calibrate_range.py`); range e pesi segnaposto, scelte non validate; `edh_report_weights` provato con documenti Word veri ma con le appendici del report simulate; formule verificate per lettura il 06/12/2026 (vedi `docs/PIANO_MAPPE_E_INDICI.md`) |
| Dati aperti (`edh_open_data.py`, `edh_istat.py`, `edh_soil.py`, `edh_autodata.py`) | Presente | Letti tutti e quattro (29/11/2026); ISTAT: localizzazione e griglia da servizi REST, sezioni dallo zip regionale; il notebook dichiara una prova su dati reali (Roma, 28/11/2026) |
| Funzioni sensibili da elenchi ufficiali (`edh_facilities.py`) | Presente (`0e9ab3b`, stato nelle zone `399c70a`, data di aggiornamento della fonte `5261f1e`) | Test sintetici; nessun file MIM reale provato |
| Overture Maps Places (`edh_overture.py`) | Presente (`389d0f9`, correzione degli scarti `d8a8957`, filtro per nome delle scuole generiche `36a398f`) | 11 test sintetici passati in Colab su `36a398f`; prova su Roma il 29/11/2026 (release 2026-11-18.0, stato ok); elenco di parole e soglia di confidenza tarati su un campione di Roma |
| Ospedali dall'elenco del Ministero della Salute (`edh_salute.py`, `data/salute/`) | Presente (`741bb7b`, `275f5d7`, `a46c9ad`) | 17 test sintetici passati in Colab; prova su Roma via `edh_sensibili`: 40 strutture, 2 righe duplicate, 1 posizione sospetta esclusa; file dati al 01/10/2026; soglie ipotesi tarate su una sola area |
| Collegamento delle fonti (`edh_sensibili.py`) | Presente: `funzioni_sensibili` (`36a398f`), `comuni_istat` ed `enrich_zones_complete` (`3a1001d`) | `funzioni_sensibili` su Roma in Colab: 496 scuole, 59 strutture per anziani, 40 ospedali; 5 test passati su `36a398f`; i 6 test di `3a1001d` provati solo in sandbox con copie minime dei moduli; `comuni_istat` ed `enrich_zones_complete` mai eseguiti con servizi reali |
| Ombreggiamento da edifici (`edh_shadow.py`) | Presente (`c0f93ce`, correzione CRS `09c2e19`) | Test sintetici; nessun edificio reale; nessuna verifica indipendente |
| Provenienza di `ombra_pct` e funzioni sensibili nel report | Collegata (`2983221`, `0212616`, `dfbfb4f`; data della fonte `6529290`; Overture separata dagli elenchi ufficiali `1dffdf6`) | 57 test passati in Colab il 29/11/2026 su `e3a546a` (vedi «Errori corretti»); `1dffdf6` provato solo in sandbox (6 test, copie minime); nessuna prova con un report Word reale |
| ERA5 e QDM (`era5_compare.py`) | Presente | Letto; non provato su dati reali |
| Anni tipo, EPW (`edh_weather_years.py`, `edh_tmy_sandia.py`) | Presente | Letti; EPW non validati con EnergyPlus; `typical_year_sandia` non collegato a `run_epw` |
| Export Excel, immagini, pulsante PNG, CMCC, mappa per cella | Presente; mappa 7b con nomi italiani e download PNG, GeoJSON, CSV (`eb57470`); scala dei colori garantita nei PNG (`c54c204`) | Letti; sfondo satellitare e browser non provati; scala di colore storico e futuro comune (`edh_gridscale`, `c72cfd0`), test in Colab con node, browser reale non provato; celle colorate per intersezione con l'area (`edh_gridarea`, `75263463`), da attivare nel notebook; nessuna mappa dei dati di ingresso (ISTAT, strutture, suolo, verde): vedi Fase B |
| Report Word (`edh_report*.py`, `edh_report_layout.py`) | Presente; struttura nuova con inquadramento iniziale, schede in ordine logico e grafici CMCC sotto la variabile inerente (`a0faafa`) | Test sintetici (6 per `edh_report_layout`, con moduli del report sostituiti da versioni minime); Word reale non aperto; `edh_report_layout` non provato con i moduli veri e dati reali |
| Nuovi indici giornalieri (`edh_indici_nuovi.py`) | Presente su `sviluppo` (`ab69a10`; notebook 6c `b8f0eb4`; schede e formule `eb4310e`; base dinamica `4895f49`, `b520580`, `16c19c7`; sezione del report Word `437e2c0`, `0183d2c`, `489e81e`, `5a02594`), disattivato di default, non collegato a `indicators_year` (collegato al report con `indici_nuovi`) | 27 test sintetici a valori calcolati a mano (sandbox); formule verificate su fonti ufficiali (ETCCDI, Lancet Countdown, FAO-56, OIV, NMSU, xclim); non provato su dati EDH reali ne in Colab; scelte aperte nel piano |
| Mappe dei dati di esposizione (`edh_mappe_esposizione.py`) | Presente su `sviluppo` (`1f0ff8e`, notebook 7c `98898ee`, formule `8541c65`; impermeabilizzazione vera `745d39e`, `81bb6d7`), disattivato di default | 18 test sintetici (sandbox); non provato con ISTAT, Overture, Overpass, ISPRA, raster reali, ne in un browser o in Colab; Word reale non aperto |
| Notebook unico (`pipeline_unica_edh.ipynb`) | `main`: versione riorganizzata del 30/11/2026 (81.300 byte, 42 celle: configurazione unica a modulo, sezione 2 con i moduli di supporto, sezioni opzionali, test opzionali in fondo, report con inquadramento, sezione 10 con `SERIE_CMCC`) | Struttura validata (`nbformat`, celle compilate, moduli e test citati esistenti, nessun segreto, nessun nome indefinito), prova a secco con moduli simulati in quattro scenari sulla prima versione; la modifica della sezione 10 e controllata solo in struttura e configurazione; non eseguito in Colab, `test_notebook.py` non lanciato sul file nuovo (letto: le chiamate nuove dovrebbero passare); il connettore GitHub mostra i file lunghi troncati: per riscriverli serve il file allegato |
| Moduli di supporto (`edh_cache.py`, `edh_osm_guard.py`, `edh_plain.py`, `edh_scale.py`, `edh_fonts.py`, `edh_cmcc_windows.py`, `edh_weights.py`, `edh_gridscale.py`, `edh_report_weights.py`, `edh_gridarea.py`) | Presenti (`e9ff890`, `2910ccf`, `a5d617c`, `c54c204`, `ca8f02b`, `3fe4625`, `c72cfd0`, `b25d1fc`, `75263463`; `edh_weights.py` caricato via web il 30/11; `f55d135` per `edh_fonts`) | Test sintetici in sandbox (8 per `edh_plain`, 5 per `edh_scale`, 8 per `edh_fonts`, 5 per `edh_cmcc_windows`, 8 per `edh_weights`, 9 per `edh_gridscale`, 4 per `_apply_family` con funzioni avvolte, 6 per `edh_report_weights`, 6 per `edh_gridarea` con una copia minima di `edh_gridmap` in sandbox; in Colab passano fino a `c72cfd0` con il vero `edh_cmcc` e `edh_gridmap`, gli ultimi tre file di test non ancora eseguiti in Colab); nessuna prova con dati reali, Overpass reale, contextily o download dei font; `edh_fonts` ha un limite noto (vedi «Rischi e punti aperti») |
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
| `65bcbf6` | upload web del 30/11 (14:49): contenuto non verificato |
| `b25d1fc` | `edh_report_weights.py`, `test_report_weights.py`: pesi e intervalli del rischio nel report e nel manifest |
| `04641e8` | «Creato con Colab» (30/11, 17:05): notebook salvato da Colab, 1,37 MB; contenuto non verificato |
| `75263463` | `edh_gridarea.py`, `test_gridarea.py`: celle della mappa 7b colorate per intersezione con l'area |
| `4a81893` | `test_salute.py`: asserzioni compatibili con pandas 3 |
| `474f5d6`, `eaffcb8`, `d7c2c93` | Chiusure del 07/12/2026: `edh_osm_guard` (nome mancante `null`), `dati_al` di `ricovero_salute`, `sens_spread` in `run_pipeline` (ramo `sviluppo`) |
| `ab69a10`, `b8f0eb4`, `eb4310e` | Fase C: `edh_indici_nuovi.py`, `test_indici_nuovi.py`, sezione 6c del notebook, schede e formule (ramo `sviluppo`) |
| `1f0ff8e`, `98898ee`, `8541c65` | Fase B: `edh_mappe_esposizione.py`, `test_mappe_esposizione.py`, parametro `strati`, sezione del report, sezione 7c del notebook, formule (ramo `sviluppo`) |
| `4895f49`, `b520580`, `16c19c7` | Indici nuovi: periodo di base dinamico dichiarato, durata minima Lancet validata e configurabile, parametri del notebook, scheda e formule (ramo `sviluppo`) |
| `745d39e`, `81bb6d7` | Impermeabilizzazione vera nelle mappe e nel report, ripiego dichiarato; notebook 7c (ramo `sviluppo`) |
| `cbfe08e` | `USER_AGENT` del notebook senza e-mail dell'ente (contatto identificabile con l'indirizzo del repository); l'e-mail resta nella storia da `dddaa61` (ramo `sviluppo`) |
| `437e2c0`, `0183d2c`, `489e81e`, `5a02594` | Indici nuovi nel report Word: `edh_report_indici_nuovi.py`, formule e riferimenti, `build_report(..., indici_nuovi=...)`, notebook (ramo `sviluppo`) |

## Errori corretti

Il commit `f10cbf0` era stato motivato con un conflitto tra `h_utci_ge32/38` di `edh_climate` e `COMBINED_KEYS`. Il conflitto non esiste nella versione di `edh_climate.py` su `main`, dove gli indicatori UTCI si chiamano `h_utci_shade_ge32/38/46`: la diagnosi si basava su una copia locale piu vecchia del modulo. Il vincolo su `with_utci` e stato rimosso in `16f0b23`.

Il 28/11/2026 un risultato «3 passed» per `test_report_sections.py` era stato letto come conferma della provenienza nel report, ma il file pubblicato ne contiene 10: in Colab girava ancora la versione vecchia. Il 29/11/2026 la conferma e arrivata solo in parte: nel comando lanciato (`test_report_deltamap.py`, `test_report_data_fonte.py`, `test_facilities_data.py`, `test_report_sections.py`, `test_report_provenienza.py`, `test_status_fonti.py`, `test_facilities.py`, `test_open_data.py`, `test_report.py`) un test di `test_report_sections.py` falliva. L'asserzione cercava `senza_nota = errore;`, ma l'ultima voce dell'elenco e seguita dal punto finale. Il codice di `_stato_fonte` era identico prima e dopo le modifiche del 29/11/2026, quindi l'errore era nel test, non nel codice; corretto in `e3a546a`. Dopo la correzione i test lanciati sono risultati 57 su 57 passati (riportato dall'utente). La suite completa non e stata rilanciata.

Il 29/11/2026, sul lavoro su Overture e sul Ministero della Salute:

- Overture non e una fonte per gli ospedali: 364 luoghi su 366 con categoria primaria `hospital` nell'area di prova; in un campione di nomi senza parola ospedaliera quasi tutti erano medici, poliambulatori, fisioterapie e studi. Per questo gli ospedali vengono dall'elenco del Ministero.
- In `edh_overture.py` gli scarti (chiusi, confidenza bassa) erano contati su tutti i luoghi del rettangolo e non sulle sole categorie richieste: corretto in `d8a8957`. Resta un limite analogo: `n_generiche_scartate_per_nome` (117 a Roma) e contato sul rettangolo, non sull'area; nell'area le scuole passano da 599 a 496 (circa 103 in meno).
- Un messaggio indicava «42 test»: i test passati in Colab su `36a398f` sono 33 (17 `test_salute.py`, 11 `test_overture.py`, 5 `test_sensibili.py`).
- `test_report_overture.py` e stato pubblicato in `3a1001d`, prima della modifica del report in `1dffdf6`: tra i due commit il test non puo passare.
- Lo stesso XLSX e la cartella `data/salute` sono finiti anche in `Indici-Climatici-EDH` (commit `059a566`), repository sbagliato: da rimuovere.
- Il 05/12/2026: due test di `test_salute.py` fallivano con pandas 3.1.2 perche cercavano `None` dove la colonna di testo contiene `nan`; corretti in `4a81893`, non ancora rilanciati.
- Il 30/11/2026 sera: la mappa 7b mostrava una sola cella colorata con un'area piu piccola di una cella; la causa era la maschera dei centri cella di `edh_gridmap.cell_stats`, non la scala comune; corretta con `edh_gridarea` (`75263463`), da attivare nel notebook.
- Il 30/11/2026 sera: una versione dello stato costruita da una copia allegata piu vecchia di quella su `main` era sbagliata (hash e suite mancanti): scartata; questo documento parte dalla versione di `main` (42.640 byte).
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
| Pesi del rischio configurabili nella cella di configurazione del notebook | Fatto in parte (30/11/2026): `edh_weights.py` (pesi del pericolo, di esposizione e vulnerabilita; metodo; controlli; tabella; JSON; sensibilita con scarto diverso) e sezione «Pesi del rischio» nel notebook, passati a `run_pipeline` e alla sezione 6b; 8 test passati in Colab (suite da 355). Non eseguito con dati reali. Fatti nel codice il 30/11 sera (`edh_report_weights`, `b25d1fc`): appendice del report con pesi e range, pesi nel manifest e in `calibrazione_range.json`; da collegare nel notebook e provare. I pesi sono scelte del valutatore, non validate; `run_pipeline` non espone `sens_spread` (con scarto diverso da 0,4 la sensibilita si rifa nel notebook senza riscrivere i file) |
| Stessa scala di colore per storico e futuro nelle mappe esportate | Fatto per la mappa 7b (30/11/2026, `c72cfd0`): `edh_gridscale` calcola i limiti sull'unione di storico e futuro (stessa statistica, predefinito) o anche delle quattro statistiche; la differenza resta simmetrica; legenda dichiarata; 9 test passati in Colab (JavaScript con node). Non provato in un browser reale. Da fare solo se si aggiungono PNG di storico e futuro: stessi `vmin` e `vmax`, e dichiarazione nel report. Celle colorate per intersezione con l'area: `edh_gridarea` (`75263463`), da attivare nel notebook |
| Mappe dei dati di rischio (ISTAT, ospedali, scuole, strutture per anziani, impermeabilizzazione, verde) nel notebook e nel report | Non fatto (richiesta del 06/12/2026): oggi esistono solo le tabelle per zona; `enrich_zones_complete` non conserva i punti delle funzioni sensibili; piano in `docs/PIANO_MAPPE_E_INDICI.md` (Fase B) |
| Nuovi indici dal catalogo allegato (EHF, ondata Lancet, ETCCDI mancanti, Eurostat, Hargreaves, aridita, SPI/SPEI, GDD/Huglin/Winkler/bioclim, FWI) | Non fatto (richiesta del 06/12/2026): registro di 41 indici, `climindex.py` di riferimento da adattare a `xarray` (Fase C) |
| Allineamento delle formule (HDD/CDD Eurostat, `prcptot`, ondata di calore, offset della radiazione +30/−30) | Fatto in sandbox il 07/12/2026 (Fase A, `418c6df`..`d13207c`): definizioni Eurostat ed ETCCDI affiancate a quelle del progetto, testi del report e offset corretti; non provato in Colab |

### Fase 5: verifiche e validazione

Criterio di uscita: tutte le voci sotto completate prima di fidarsi dei numeri.

| Voce | Stato |
|---|---|
| pytest completo e `test_notebook.py` in Colab, compresi i test folium di `test_maplegend.py` e `test_export.py` | Fatto in parte: 30/11/2026 suite completa in Colab, 355 passati e 0 falliti (Python 3.13, fino a `c72cfd0`), compresi `test_notebook.py` (controllo statico), `test_cmcc_windows.py`, `test_weights.py` e `test_gridscale.py`; 05/12/2026 353 passati e 2 falliti (291 s, pandas 3.1.2; i 2 test di `test_salute.py` corretti in `4a81893`, non rilanciati); l'elenco dei file lanciati non e stato letto per intero, quindi la presenza dei test di `3a1001d` e `1dffdf6` va confermata; `test_fonts_wrapped.py`, `test_gridarea.py` e `test_report_weights.py` non sono nell'elenco della sezione 2 e non sono stati eseguiti in Colab |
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
- Aggiornare il manuale (`docs/MANUALE_TECNICO.docx`, quello di riferimento; il `.md` e obsoleto) con `edh_overture.py`, `edh_salute.py`, `edh_sensibili.py`, `edh_cache.py`, `edh_osm_guard.py`, `edh_plain.py`, `edh_report_layout.py`, `edh_fonts.py`, `edh_scale.py`, `edh_cmcc_windows.py`, `edh_weights.py`, `edh_gridscale.py`, `edh_report_weights.py` ed `edh_gridarea.py`: il contenuto del `.docx` non e stato letto.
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
- Ambiente Colab del 05/12/2026: Python 3.13, pandas 3.1.2. Codice e test scritti per pandas 2 possono dare esiti diversi sui valori mancanti delle colonne di testo; oltre ai due casi di `test_salute.py` non se ne sono visti altri, ma non e un controllo sistematico.
- `edh_gridarea` sostituisce `edh_gridmap.cell_stats` solo se il notebook chiama `apply()`; la tabella di sintesi usa ancora la maschera dei centri, quindi puo includere meno celle di quelle colorate in mappa; un'area che tocca solo il bordo di una cella la colora.
- `edh_report_weights` si basa sulle frasi fisse del rischio di `edh_report_sections` (il test lo segnala se cambiano) e su `risk.attrs`; non e stato provato con il report completo. Con `APPLY_CALIBRATED` il rischio sostituito non ha analisi di sensibilita e il report non dichiara estrazioni e scarto.
- Il notebook di `main` e di 1,37 MB dopo `04641e8` («Creato con Colab»): probabilmente contiene gli output delle celle; non e stato letto e non e stato verificato se contenga dati personali.
- Formule: il confronto del 06/12/2026 e per lettura del codice e delle specifiche allegate; non sono stati eseguiti test numerici con valori di riferimento. Le formule di De Martonne, Lang, Emberger, Huglin e il limite TM52 sono, per le stesse specifiche, da verificare sugli articoli originali. `climindex.py` allegato differisce dal progetto per l'Heat Index sotto 80 °F e ha un QDM semplificato: non va copiato senza test.
- `edh_weights`: `test_weights.py` legge i pesi dal notebook e verifica i valori predefiniti con `edh_risk_sun` ed `edh_risk_norm`: i test passano in Colab (suite da 355). `E._hazard_score` e il calcolo completo di `compute_risk_abs` con pesi diversi non sono provati con dati reali.
- `edh_gridscale` modifica il JavaScript di `edh_gridmap` con sostituzioni di testo: se `edh_gridmap` cambia, il modulo solleva un errore chiaro invece di produrre una mappa diversa.
- Il notebook su `main` contiene i valori di prova dell'utente (periodi 2013-2014 e 2048-2049, `BUFFER_KM` 2,0, `USE_OSM` attivo) e un indirizzo email in `USER_AGENT`.
- Ramo `sviluppo` (07/12/2026): Fase C e Fase B provate solo con dati sintetici. Scelte scientifiche aperte (durata minima dell'ondata Lancet, percentile annuale o di calendario, regola della base dinamica «ultimi 30 anni dello storico» senza bootstrap (non piu 1995-2014), DMT e quantile dell'EHF, limiti Winkler convertiti da °F, Huglin con k per latitudine, aridita annuale e non su 30 anni) elencate in `docs/PIANO_MAPPE_E_INDICI.md`.
- Le mappe di esposizione ricampionano i raster con il vicino piu prossimo solo per mostrarli; il consumo di suolo e un proxy dell'impermeabilizzazione; un conteggio zero di strutture non prova l'assenza. Le zone arricchite prima di una sessione non hanno gli strati: serve rieseguire le sezioni 4, 5 e 5b.
- `STATO_AVANZAMENTO` dice sopra che il piano `docs/PIANO_MAPPE_E_INDICI.md` non e su `main`: e stato creato su `sviluppo`; `main` va aggiornato con una pull request decisa dal proprietario (nessun push su `main`).
