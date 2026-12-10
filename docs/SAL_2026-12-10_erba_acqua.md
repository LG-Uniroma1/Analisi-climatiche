# SAL 10/12/2026: copertura erbacea e corpi idrici

Ramo `sviluppo`. Descrizione completa in `docs/ERBA_ACQUA.md`.

## Fatto
- `edh_erba_acqua.py`: scarico unico dell'area (margine `MARGINE_RICERCA_KM`) da CDSE con cache e indice, anno «auto» = ultimo disponibile; quote e distanze per zona; strati per le mappe; ripiego n.d. dichiarato senza credenziali o dati.
- Copertura erbacea (HER) nel sotto-indice descrittivo «suolo e verde» con peso 0,15 (metà della copertura arborea), sovrapposizione con NDVI dichiarata; E, V e rischio invariati. Peso nella sezione unica «Pesi».
- Corpi idrici (HRWL): quota di acqua, distanza media e minima dal corpo idrico più vicino entro 500 m, quota entro il raggio; solo descrittivi.
- Etichette e descrizioni, sezione 5f del notebook, sezione «Copertura erbacea e corpi idrici» del report (tabella, barre, mappa e PNG per indicatore), strati 7b e 7c, bibliografia (Bowler 2010, Armson 2012, Völker 2013, politica dati CLMS), licenze.
- Test: `test_erba_acqua.py` (26), `test_report_copertura.py`, `test_figure_report.py`, `test_descrizioni.py`, `test_bibliografia.py`, `test_config_notebook.py`.

## Non provato
- Servizio CDSE, credenziali e dati reali; Colab.
- ID BYOC della variante UTM di HRWL non trovato: usato quello LAEA, configurabile (`HRWL_COLLECTION`).
- Water Cover Duration non implementato.

## Da confermare
- Peso erba 0,15 e raggio 500 m (scelte di progetto, non calibrate).
- DOI Völker et al. 2013: 10.3112/erdkunde.2013.04.05 (quello indicato nell'incarico non corrisponde).
