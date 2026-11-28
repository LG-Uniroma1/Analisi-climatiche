# Stato di avanzamento

Aggiornato al 29/11/2026. Branch `main`: codice fino al commit `dfbfb4f`. Documentazione: `docs/MANUALE_TECNICO.md` (architettura, moduli, limiti), `docs/FORMULE.md` (formule), `docs/VERIFICA_SCIENTIFICA.md`.

## Riepilogo

| Area | Stato | Verifica |
|---|---|---|
| Estrazione e indicatori (`edh_climate.py`) | Presente | Letto il codice di `main`; dati EDH reali non provati |
| Pipeline unica e contratto (`edh_pipeline.py`, `edh_contract.py`) | Presente | Letti; test sintetici; suite Colab del 28/11/2026 (196 passati) precede gli ultimi commit |
| Radiazione, Tmr, indici con il sole (`edh_radiation.py`, `edh_risk_sun.py`) | Presente | Letti; non validati su dati reali; `offset_min=-30` non verificato |
| Esposizione/vulnerabilita e rischio (`edh_socio.py`, `edh_risk_norm.py`, `edh_risk_calibration.py`, `edh_windows_ranges.py`) | Presente | Letti (tranne `edh_calibrate_range.py`); range e pesi segnaposto |
| Dati aperti (`edh_open_data.py`, `edh_istat.py`, `edh_soil.py`, `edh_autodata.py`) | Presente | `edh_open_data.py` ed `edh_soil.py` letti; `edh_istat.py` ed `edh_autodata.py` non letti; il notebook dichiara una prova su dati reali (Roma, 28/11/2026) |
| Fase 1: funzioni sensibili da elenchi ufficiali (`edh_facilities.py`) | Presente (`0e9ab3b`, stato nelle zone `399c70a`) | Test sintetici; nessun file ufficiale reale provato |
| Fase 2: ombreggiamento da edifici (`edh_shadow.py`) | Presente (`c0f93ce`, correzione CRS `09c2e19`) | Test sintetici; nessun edificio reale; nessuna verifica indipendente (LiDAR escluso) |
| Provenienza di `ombra_pct` e funzioni sensibili nel report | Collegata (`2983221`, `0212616`, `dfbfb4f`) | Test pubblicati, non ancora eseguiti sui moduli veri |
| ERA5 e QDM (`era5_compare.py`) | Presente | Letto; non provato su dati reali |
| Anni tipo, EPW (`edh_weather_years.py`, `edh_tmy_sandia.py`) | Presente | Letti; EPW non validati con EnergyPlus; `typical_year_sandia` non collegato a `run_epw` |
| Export Excel, immagini, pulsante PNG, CMCC, mappa per cella | Presente | Letti; sfondo satellitare e browser non provati |
| Report Word (`edh_report*.py`) | Presente | Test sintetici; Word reale non aperto |
| Notebook unico (`pipeline_unica_edh.ipynb`) | Presente su `main` | Letta solo la prima parte (fino alla sezione 5d); non eseguito end-to-end; lista dei test senza `test_report_provenienza.py` e `test_status_fonti.py`; test nella sezione 2 |
| Documentazione | Manuale, formule, stato e schede degli indicatori | Manuale e formule aggiornati il 29/11/2026; le schede non hanno ancora le sezioni di verifica e limiti |

## Commit principali

| Commit | Contenuto |
|---|---|
| `f10cbf0`, `16f0b23` | Indicatori con il sole anno per anno; UTCI con radiazione calcolato una volta sola |
| `0e9ab3b`, `9e98c92` | Fase 1: `edh_facilities.py`, `test_facilities.py`, notebook (hash dichiarati dall'utente) |
| `c0f93ce`, `248f3d5` | Fase 2: `edh_shadow.py`, `test_shadow.py`, notebook (hash dichiarati dall'utente) |
| `09c2e19`, `0e8b266` | Correzione del CRS di `edh_shadow.py`; `LEGGIMI_sole_rischio.md` (hash dichiarati dall'utente) |
| `2983221` | `edh_report_sections.py`: provenienza di `ombra_pct` e funzioni sensibili; `test_report_sections.py` |
| `522bc65` | Nuovo `docs/FORMULE.md`; manuale tecnico aggiornato |
| `0212616` | `edh_report.py`: `build_report` passa `prov=S.provenance(zones)`; `test_report_provenienza.py` |
| `399c70a` | Stato per fonte ufficiale: `load_official` e `enrich_zones_open`; `test_status_fonti.py` |
| `dfbfb4f` | Una fonte ufficiale in errore mostra la nota e non un conteggio zero |

## Errore corretto

Il commit `f10cbf0` era stato motivato con un conflitto tra `h_utci_ge32/38` di `edh_climate` e `COMBINED_KEYS`. Il conflitto non esiste nella versione di `edh_climate.py` su `main`, dove gli indicatori UTCI si chiamano `h_utci_shade_ge32/38/46`: la diagnosi si basava su una copia locale piu vecchia del modulo. Il vincolo su `with_utci` e stato rimosso in `16f0b23`.

Il 28/11/2026 un risultato «3 passed» per `test_report_sections.py` e stato letto come conferma della provenienza nel report, ma il file pubblicato ne contiene 10: in Colab girava ancora la versione vecchia. La conferma non c'e ancora.

## Da fare, in ordine di priorita

1. Dopo `git pull`, eseguire in Colab `pytest -q test_report_sections.py test_report_provenienza.py test_status_fonti.py test_facilities.py test_open_data.py test_report.py` e poi la suite completa.
2. Notebook: aggiungere i due test mancanti alla lista, spostare tutti i test in fondo, collegare i moduli non ancora richiamati, aggiungere la riga dello stato delle fonti nella cella 5c. Serve il file completo del notebook (la lettura tramite connettore e troncata).
3. Prima esecuzione completa in Colab con dati EDH reali: nomi, unita, offset temporale, esistenza di `raw_h`/`raw_f`; verificare che `zones.attrs` arrivi a `build_report`.
4. Provare `load_official` con file reali del Ministero dell'Istruzione e del Merito e del Ministero della Salute, e `edh_shadow` con edifici reali.
5. Aprire il Word in Microsoft Word; provare sfondo satellitare, pulsante PNG e mappa con selettore in un browser.
6. Rileggere `edh_autodata.py`, `edh_istat.py`, `edh_calibrate_range.py`, `edh_maplegend.py` e i notebook secondari.
7. Aggiungere alle schede le sezioni di verifica e limiti con `python tools/aggiungi_verifica_schede.py indicatori`.
8. Taratura del rischio su dati e attributi reali del sito; piu scenari o modelli.
9. Aggiungere un rapporto sulle ore fuori dal dominio UTCI (non scritto); verificare `offset_min` con `R.check_solar_timing` sui dati reali.

## Rischi e punti aperti

- I risultati numerici derivano da dati sintetici nei test.
- Il risultato dei test di Colab riguarda i commit precedenti a `0212616`: dopo questi commit nessun test e stato eseguito.
- Ogni nuova verifica va fatta sul file di `main` (confronto degli SHA).
- Il report e uno strumento di confronto e screening, non un documento certificato.
