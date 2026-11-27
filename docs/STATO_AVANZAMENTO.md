# Stato di avanzamento

Aggiornato al 28/11/2026. Branch `main`, ultimo commit `f10cbf0`.

## Riepilogo

| Area | Stato | Verifica |
|---|---|---|
| Estrazione e indicatori (`edh_climate.py`) | Presente | Letto il codice di `main`; dati EDH reali non provati |
| Pipeline unica e contratto (`edh_pipeline.py`, `edh_contract.py`) | Aggiornata (`f10cbf0`) | Letto il codice; 2 test sintetici con moduli sostitutivi; test con i moduli veri da lanciare in Colab |
| Radiazione, Tmr, indici con il sole (`edh_radiation.py`, `edh_risk_sun.py`) | Presente | Letti; non validati su dati reali; `offset_min=-30` non verificato |
| Esposizione/vulnerabilita e rischio (`edh_socio.py`, `edh_risk_norm.py`, `edh_risk_calibration.py`, `edh_windows_ranges.py`) | Presente | Letti; range e pesi segnaposto |
| ERA5 e QDM (`era5_compare.py`) | Presente | Letto; non provato su dati reali |
| Anni tipo, EPW (`edh_weather_years.py`, `edh_tmy_sandia.py`) | Presente | Letti; EPW non validati con EnergyPlus; `typical_year_sandia` non collegato a `run_epw` |
| Export Excel, immagini, pulsante PNG, CMCC | Presente | Letti; sfondo satellitare e browser non provati |
| Mappa con selettore (`edh_gridmap.py`) | Presente (`613a61a`) | 4 test sintetici; browser non provato |
| Report Word (`edh_report.py`, `edh_report_vars.py`) | Presente (`af43815`) | Test sintetici; Word reale non aperto |
| Notebook unico | Versione su `main` con sezione 7b; versione con sezioni 9, 11, 13 e sezione 10 corretta da caricare | Non eseguito in Colab |
| Documentazione | Manuale, stato, 77 schede indicatore | Da caricare nel repository |

## Commit sul repository

| Commit | Contenuto |
|---|---|
| `f60226e`, `1539633`, `4cd85cd`, `3eed67a`, `e58090a` | Excel, CMCC, notebook unico, correzioni Excel |
| `613a61a`, `39b38fa` | Mappa per cella e sezione 7b |
| `af43815` | Report Word, test, aggiornamento di `edh_export.py` (caricamento manuale) |
| `f10cbf0` | `edh_pipeline.py`: indicatori con il sole anno per anno con controllo dati validi; guard su `with_utci`; test `test_pipeline_sun.py` |

## Errore da correggere (diagnosi del commit f10cbf0 sbagliata in parte)

Il commit `f10cbf0` e stato motivato con un conflitto tra `h_utci_ge32/38` di `edh_climate` e `COMBINED_KEYS`. **Il conflitto non esiste nella versione di `edh_climate.py` su `main`**: li' gli indicatori UTCI si chiamano `h_utci_shade_ge32/38/46`. La diagnosi si basava su una copia locale piu vecchia del modulo, non sul file del repository.

Effetti del commit: `run_climate` rifiuta `with_utci=True` senza radiazione (inutile) e non produce piu `h_utci_shade_ge*` e `utci_h_<classe>` (perche passa sempre `with_utci=False` a `edh_climate`). Il resto del commit (calcolo annuale degli indicatori con il sole e controllo del 99% di dati validi) e corretto e va mantenuto.

Correzione proposta (da approvare):

1. Rimuovere il vincolo `with_utci and not with_radiation`.
2. Passare `with_utci=(with_utci and not with_radiation)` a `E.run_analysis`: con la radiazione l'UTCI e calcolato con la Tmr da radiazione (evita di calcolarlo due volte, e costoso); senza radiazione resta quello all'ombra di `edh_climate`.
3. Sostituire in `test_pipeline_sun.py` il test del vincolo con un test su questo comportamento.

## Da fare, in ordine di priorita

1. Applicare la correzione di cui sopra e rilanciare `pytest` con i moduli veri.
2. Prima esecuzione completa in Colab con dati EDH reali: nomi, unita, offset temporale, esistenza di `raw_h`/`raw_f`.
3. Caricare notebook, manuale, stato e schede degli indicatori.
4. Verificare `offset_min` con `R.check_solar_timing` sui dati reali.
5. Aggiungere un rapporto sulle ore fuori dal dominio UTCI (non scritto).
6. Rileggere i `test_*.py` per sapere quali indicatori hanno test; oggi la copertura non e verificata.
7. Aprire il Word in Microsoft Word; provare sfondo satellitare, pulsante PNG e mappa con selettore in un browser.
8. Taratura del rischio su dati e attributi reali del sito.
9. Piu scenari/modelli per stimare la variabilita tra modelli.

## Rischi e punti aperti

- I risultati numerici derivano da dati sintetici nei test.
- Il caricamento di file grandi tramite il connettore e riuscito con `push_files` (`f10cbf0`), mentre i payload del notebook erano falliti in precedenza.
- Ho verificato parte del codice su una copia locale diversa dal repository: ogni nuova verifica va fatta sul file di `main` (confronto degli SHA).
- Il report e uno strumento di confronto e screening, non un documento certificato.
