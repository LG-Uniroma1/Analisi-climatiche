# Stato di avanzamento

Aggiornato al 28/11/2026. Branch `main`: codice al commit `16f0b23`, notebook aggiornato con `f2bc3d4`, documentazione fino al `1a2217d`.

## Riepilogo

| Area | Stato | Verifica |
|---|---|---|
| Estrazione e indicatori (`edh_climate.py`) | Presente | Letto il codice di `main`; dati EDH reali non provati |
| Pipeline unica e contratto (`edh_pipeline.py`, `edh_contract.py`) | Aggiornata (`f10cbf0`, `16f0b23`) | Letto il codice; 5 test sintetici con moduli sostitutivi (`test_pipeline_sun.py`); test con i moduli veri da lanciare in Colab |
| Radiazione, Tmr, indici con il sole (`edh_radiation.py`, `edh_risk_sun.py`) | Presente | Letti; non validati su dati reali; `offset_min=-30` non verificato |
| Esposizione/vulnerabilita e rischio (`edh_socio.py`, `edh_risk_norm.py`, `edh_risk_calibration.py`, `edh_windows_ranges.py`) | Presente | Letti; range e pesi segnaposto |
| ERA5 e QDM (`era5_compare.py`) | Presente | Letto; non provato su dati reali |
| Anni tipo, EPW (`edh_weather_years.py`, `edh_tmy_sandia.py`) | Presente | Letti; EPW non validati con EnergyPlus; `typical_year_sandia` non collegato a `run_epw` |
| Export Excel, immagini, pulsante PNG, CMCC | Presente | Letti; sfondo satellitare e browser non provati |
| Mappa con selettore (`edh_gridmap.py`) | Presente (`613a61a`) | 4 test sintetici; browser non provato |
| Report Word (`edh_report.py`, `edh_report_vars.py`) | Presente (`af43815`) | Test sintetici; Word reale non aperto |
| Notebook unico (`pipeline_unica_edh.ipynb`) | Presente su `main` con sezioni 7b, 9, 10 (con `extraction_bbox`), 11, 12, 13; `test_pipeline_sun.py` nella lista test della sezione 2 (`f2bc3d4`) | Letto il file su `main`; non eseguito in Colab |
| Documentazione | Manuale, stato e schede degli indicatori (`29686b1`); verifica scientifica e script (`a73eabd`) | Sezioni di verifica e limiti nelle schede da aggiungere con `tools/aggiungi_verifica_schede.py` |

## Commit sul repository

| Commit | Contenuto |
|---|---|
| `f60226e`, `1539633`, `4cd85cd`, `3eed67a`, `e58090a` | Excel, CMCC, notebook unico, correzioni Excel |
| `613a61a`, `39b38fa` | Mappa per cella e sezione 7b |
| `af43815` | Report Word, test, aggiornamento di `edh_export.py` (caricamento manuale) |
| `f10cbf0` | `edh_pipeline.py`: indicatori con il sole anno per anno con controllo dati validi; guard su `with_utci` (poi rimosso); test `test_pipeline_sun.py` |
| `16f0b23` | `edh_pipeline.py`: rimosso il vincolo su `with_utci`; con radiazione l'UTCI e calcolato solo con la Tmr da radiazione; test aggiornato |
| `29686b1` | Caricamento di manuale, stato, verifica del flusso e schede degli indicatori |
| `a73eabd` | Aggiornamento di manuale, stato e verifica del flusso; aggiunti `docs/VERIFICA_SCIENTIFICA.md` e `tools/aggiungi_verifica_schede.py` |
| `1a2217d` | Aggiornamento di stato e manuale (notebook gia presente su `main`) |
| `f2bc3d4` | Notebook: `test_pipeline_sun.py` aggiunto ai test della sezione 2 |

## Errore corretto

Il commit `f10cbf0` era stato motivato con un conflitto tra `h_utci_ge32/38` di `edh_climate` e `COMBINED_KEYS`. Il conflitto non esiste nella versione di `edh_climate.py` su `main`, dove gli indicatori UTCI si chiamano `h_utci_shade_ge32/38/46`: la diagnosi si basava su una copia locale piu vecchia del modulo. Il vincolo su `with_utci` e stato rimosso in `16f0b23`; resta corretto il calcolo annuale degli indicatori con il sole con controllo del 99% di dati validi.

Comportamento attuale di `run_climate`: senza radiazione `with_utci=True` calcola l'UTCI all'ombra di `edh_climate`; con radiazione l'UTCI e calcolato solo con la Tmr da radiazione (si perdono `h_utci_shade_ge*` e `utci_h_<classe>` di `edh_climate`).

## Da fare, in ordine di priorita

1. Lanciare `pytest test_pipeline_sun.py test_pipeline.py` in Colab con i moduli veri (la sezione 2 del notebook li include).
2. Prima esecuzione completa in Colab con dati EDH reali: nomi, unita, offset temporale, esistenza di `raw_h`/`raw_f`.
3. Aggiungere alle schede le sezioni di verifica e limiti con `python tools/aggiungi_verifica_schede.py indicatori`.
4. Verificare `offset_min` con `R.check_solar_timing` sui dati reali.
5. Aggiungere un rapporto sulle ore fuori dal dominio UTCI (non scritto).
6. Rileggere i `test_*.py` per sapere quali indicatori hanno test; oggi la copertura non e verificata.
7. Aprire il Word in Microsoft Word; provare sfondo satellitare, pulsante PNG e mappa con selettore in un browser.
8. Taratura del rischio su dati e attributi reali del sito.
9. Piu scenari/modelli per stimare la variabilita tra modelli; leggere ISO 7243, ISO 7726 e Thorsson et al. (2007) per completare la verifica scientifica.

## Rischi e punti aperti

- I risultati numerici derivano da dati sintetici nei test.
- Ho verificato parte del codice su una copia locale diversa dal repository: ogni nuova verifica va fatta sul file di `main` (confronto degli SHA).
- Le schede degli indicatori non hanno ancora le sezioni di verifica e limiti: vanno aggiunte con lo script.
- Il report e uno strumento di confronto e screening, non un documento certificato.
