# SAL del 08/12/2026, Blocco 4: indici aggiuntivi nella mappa per cella 7b (ramo `sviluppo`)

Punto di partenza: `9023e90`. Nessun push su `main`, nessun force push. R legacy e risultati scientifici invariati (cambia solo la presentazione).

## Commit

| Commit | Contenuto |
|---|---|
| `53fcdb1` | `edh_labels.py` (nomi brevi italiani degli indici), `edh_gridmap.py` (famiglie del selettore, `indici_per_mappa`, `stima_indici_s`, statistiche per cella degli indici nuovi), `test_gridmap_indici.py` (12 test a valori a mano) |
| `b434767` | Notebook 7b: parametro `INDICI_NELLA_MAPPA` (predefinito True), stima del tempo, salto con avviso oltre 900 s, riuso degli indici della 6c |
| (questo) | `docs/MAPPA_INDICI_7B.md`, SAL e stato |

## Risultato
65 variabili in 8 famiglie nel selettore (ETCCDI, EHF, Lancet, aridita, Winkler e Huglin, Eurostat, annuali, orari), con etichette italiane. Nessun download aggiuntivo: la 7b riusa gli indici della 6c o li calcola dai dati in memoria o in cache (`RISPARMIA_RAM`: un anno alla volta). Dettagli in `docs/MAPPA_INDICI_7B.md`.

## Suite
Suite completa in sandbox su `b434767` (copia pulita): 838 passati, 3 saltati, 0 falliti (Python 3.14, pandas 3.1.2, dati sintetici). Verificato in Chromium headless con dati sintetici.

## Non provato
Colab reale, dati EDH reali, 7b con `RISPARMIA_RAM` e dati reali, pagina con 2000 celle reali.

## Cosa serve al proprietario
Rilanciare la 7b in Colab, controllare i tempi stampati e, se troppo lunghi, impostare `INDICI_NELLA_MAPPA = False`.
