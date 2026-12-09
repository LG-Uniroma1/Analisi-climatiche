# SAL del 09/12/2026, Blocco 5: accessibilità e mobilità (ramo `sviluppo`)

Punto di partenza: `5b28734`. Nessun push su `main`, nessun force push. R legacy e rischio complessivo di default invariati: il sotto-indice di mobilità è opt-in.

## Commit

| Commit | Contenuto |
|---|---|
| `f079193` | `edh_mobilita.py` (strade OSM e rete pedonale/ciclabile, fermate del trasporto pubblico OSM e GTFS, taxi, sosta, ricarica elettrica PUN; indicatori per zona, offerta separata dalla domanda, dato mancante diverso da zero, nessun dato personale, cache locale e limiti dei servizi), `test_mobilita.py` (32 test a valori a mano), mappe per categoria nella 7c con filtri (`edh_mappe_esposizione.py`), sezione di report (`edh_report_layout.py`) |
| `f64f626` | Sotto-indice di rischio «accessibilità e mobilità» (`edh_rischio_sottoindici.py`, `edh_pesi_ottimizzazione.py`, `edh_report_sottoindici.py`), opt-in, solo con `MODELLO_RISCHIO = "multi"`, pesi preimpostati modificabili e ottimizzabili; `test_mobilita_rischio.py` (7 test) |
| `075e5db` | Notebook (55 celle): cella 5d, parametri `RUN_MOBILITA`, `MOBILITA_*`, `PESI_MOBILITA`, `RANGE_MOBILITA`; sezione nel report |
| `b004ae5` | `docs/MOBILITA.md`, `docs/MOBILITA_FONTI.md` (URL realmente aperti) |

## Esito della ricerca sui posti di sosta
Non esiste un dato nazionale georeferenziato sui posti di sosta: si usano i soli parcheggi mappati in OpenStreetMap (con capacità solo se indicata) e lo si dichiara nel report e in `docs/MOBILITA_FONTI.md`.

## Suite
Suite completa in sandbox su `b004ae5` (copia pulita): 876 passati, 3 saltati, 1 fallito: `test_era5_memoria.py::test_picco_ram_dipende_dal_blocco_non_dalla_finestra` (confronto di picchi tracemalloc, 31,3 contro 32,1 MB), non toccato dal blocco; con la suite lanciata in parallelo ad altre prove il confronto è instabile, da solo il file passa (25 su 25). Python 3.14, pandas 3.1.2, dati sintetici.

## Non provato
Rete reale verso Overpass, Cruscotto Italia (AgID), NAP (MIT) e PUN; Colab reale; dati EDH reali; range e pesi del sotto-indice sono segnaposto non calibrati.

## Cosa serve al proprietario
Provare `RUN_MOBILITA` in Colab; fornire il CSV PUN o i codici ISTAT (colonna `pro_com`) se si vogliono i punti di ricarica ufficiali; validare range e pesi del sotto-indice prima di usarlo nel rischio.
