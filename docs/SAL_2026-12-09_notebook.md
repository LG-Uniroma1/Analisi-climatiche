# SAL 09/12/2026: revisione del notebook, mappe di esposizione singole, proxy dell'impermeabilizzazione, pesi della mobilita

Ramo `sviluppo_notebook`, base `50bbbb2` (= `origin/sviluppo` = `main` al momento dell'incarico). Moduli del report (`edh_report_methods`, bibliografia) non toccati.

## A. Notebook `pipeline_unica_edh.ipynb`

- **Sempre attivi** (non piu opzioni visibili, valori fissi in codice; `edh_config.SEMPRE_ATTIVI`): `RISPARMIA_RAM = True`, `RISCARICA = False` (cache e indice della cache sempre usati), `RUN_MOBILITA = True`, `RUN_SENTINEL = True` (senza `CDSE_CLIENT_ID`/`CDSE_CLIENT_SECRET` la 5e si salta con un messaggio, senza errore).
- **Nuovi predefiniti**: `MODELLO_RISCHIO = "multi"` (prima `"legacy"`, che resta selezionabile in «Avanzate – sezione 6»), `MOBILITA_NEL_RISCHIO = True` (prima False), `MOBILITA_PESO_E = MOBILITA_PESO_V = 0,10` (prima 0), `ESPOSIZIONE_PANORAMICA = False` (nuovo). QDM resta opzionale (`ERA5_COMPLETA = False`).
- **Avanzate per sezione**: la configurazione tiene solo i parametri essenziali; i settaggi complessi sono in 18 celle-form «⚙️ Avanzate – sezione X» (2, 4, 5, 5b, 5c, 5d, 5e, 6, 6b, 6c, 6d, 7c, 7b, 8, 9, 10, 11, 13) subito prima della cella che esegue la sezione, con descrizione breve. Definizione unica dei parametri, dei predefiniti e dei controlli in `edh_config.py`; la 1b completa i predefiniti delle celle Avanzate non eseguite. Manuale: `docs/MANUALE_NOTEBOOK.md`.
- **Nessun secondo download**: cella 2 con `K.RISCARICA = False` e servizi con `riscarica=False`; la lettura di prova della 13a salta gli anni gia in cache ERA5; tolta la prova di lettura della 6b-1. `test_nessun_riscarico.py`: pipeline rieseguita = zero download, serie CMCC sugli stessi anni = zero, validazione ERA5 senza QDM non riscarica il modello storico e, rieseguita, non scarica nulla; controllo statico che nessuna cella riattivi il riscarico.
- **Celle rimosse**: sezione 3 «Verifica del catalogo EDH» (`c0567e85f`, `c06723842`), prova di lettura della 6b-1, esempio EPW commentato della 13. Inventario e motivi in `docs/PULIZIA_REPOSITORY.md` («Notebook (09/12/2026)»). Tenute 13, 13a e 14.
- Notebook: 73 celle, id unici, nessun output, nbformat 4 valido; `TEST_FILES` della sezione 14 con `test_config_notebook.py` e `test_nessun_riscarico.py`.

## A2. Validazione ERA5 prima del report (richiesta del 09/12/2026, sera)

- Le sezioni 13a e 13 sono spostate prima della 11: il report trova il rapporto di validazione alla prima esecuzione.
- `edh_pipeline.stato_qdm(era5_res)` e `run_era5_validation(...)["qdm"]`: True solo se la QDM e stata calcolata (`ERA5_COMPLETA = True`); la cella 13 lo copia in `out["qdm"]`, che il report usa per dichiarare lo stato della QDM.
- Integrati da `origin/sviluppo` (109f297) i nuovi parametri avanzati: `PERICOLO_OLTRE_SATURAZIONE`, `PERICOLO_CAP` (Avanzate – sezione 6), `SOGLIE_NDVI_DA_ISTOGRAMMA` (5e), `VALIDAZIONE_PERCORSO` (11).

## B. Esposizione e vulnerabilita

Una mappa per tema a larghezza utile di pagina (`edh_mappe_esposizione.png_temi`, file `esposizione_<tema>.png`: densita, anziani, funzioni sensibili, impermeabilizzazione, verde), stile `edh_figure` (sfondo Esri, legenda sotto, attribuzione, valori d'area in didascalia), nel report e come PNG separati in `OUTDIR`. La figura a 6 pannelli resta solo come panoramica opzionale (`ESPOSIZIONE_PANORAMICA`).

## C. Impermeabilizzazione

Senza raster HRL la mappa mostra il proxy per zona con titolo «Impermeabilizzazione: consumo di suolo ISPRA 2024 (proxy)» e la nota sulla fonte (non piu «raster non indicato»); con `IMPERVIOUS_TIF_PATH` si usa il raster HRL Imperviousness. Download automatico dell'HRL Imperviousness Density 2024: non implementato (fatti e fonti nel rapporto a /root): possibile con la CLMS download API (account EU Login e chiave di servizio personale, richiesta asincrona con attesa), via WEkEO HDA con credenziali WEkEO; non disponibile sul catalogo CDSE con le credenziali Sentinel attuali.

## Mobilita

Pesi rivisti in `edh_rischio_sottoindici.MOBILITA_PREDEFINITI`; tabella prima/dopo e motivazione in `docs/MOBILITA.md`. L'impermeabilizzazione nel gruppo esposizione passa da 0,35 a 0 (resta solo in V: niente doppio conteggio). Corretto un difetto di `valuta()` che modificava la specifica E/V del chiamante (copia profonda).

## Provato e non provato

Provato in sandbox con dati sintetici: suite completa (esito nel rapporto del commit finale), controlli del notebook, report sintetico convertito in PDF con LibreOffice (sfondo Esri reale scaricato). Form della configurazione riprodotti in HTML (non e Colab). Non provato: Colab, dati EDH reali, chiamate reali a CDSE, Overpass e servizi HRL.
