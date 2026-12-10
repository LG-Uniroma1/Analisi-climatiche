# SAL 10/12/2026 - TCD automatico, pesi, margini, menu, ISO 7726:2025, PUN

Base 88d91d6 (sviluppo = main). Un commit per cambiamento logico su `sviluppo`.

1. TCD_YEAR "auto": ultimo anno della collezione BYOC 3751d55a dal catalogo Sentinel Hub/CDSE (STAC), ripiego all'anno precedente a quello corrente dichiarato, anno e origine in provenienza e report. Anno numerico ancora impostabile. Provato solo con risposte simulate.
2. Pesi: una sola sezione «Pesi» nella cella di configurazione con tutti i pesi e la quota normalizzata; la tabella del report è la stessa (`edh_pesi_modello.py`, `test_pesi_modello.py`).
3. Margini: `MARGINE_RICERCA_KM` = 1 km unico per tutte le ricerche di dati (`edh_margini.py`, `docs/MARGINI.md`); restano separati raggi 300/500 m, SHADE_MARGIN_M, CAL_BUFFER_KM, PAD_CELLS. Riga «Margine di ricerca dei dati» nella provenienza del report.
4. Menu e caselle: tutti i booleani sono caselle; convertiti in menu `PARALLELO_DOWNLOAD`, `ADDRESS_PICK`, `INDICI_LANCET_MIN_GIORNI`, `ERA5_WORKERS`, `TCD_YEAR`; esposto come menu `ORDINE_BBOX`. Test di scansione in `test_config_notebook.py`.
5. Bibliografia: ISO 7726:2025 (https://www.iso.org/standard/78238.html). Testo integrale non consultato. Il codice (`edh_radiation.globe_temperature`) usa solo la convezione forzata, non il massimo tra h_free e h_forced: segnalato, codice non modificato.
6. Eliminati ESPOSIZIONE_PANORAMICA e la tavola a 6 pannelli; mappe combinate «funzioni_sensibili» e «mobilita_poi» tenute.
7. MOBILITA_PUN_COMUNI True, timeout complessivo PUN_TIMEOUT_S 120 e per richiesta, limite 2 richieste/s e 3000 in 10 minuti, stato «PUN parziale: N comuni su M» o «PUN non disponibile» in report e provenienza. Provato solo con risposte simulate.

Non provato in sandbox: Colab, rete, dati reali (EDH, CDSE, CLMS, PUN, Overpass, Overture, ISTAT); margine di 1 km non confrontato sui risultati reali.
