<!-- SPDX-FileCopyrightText: 2026 Luca Gugliermetti -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->

# SAL 14/12/2026: ERA5 per cella, Sentinel (PU e passi), WBGT con albedo di zona, tempi e ERA5_COMPLETA

Ramo `sviluppo`, partenza da `2af3aec`. Compiti del proprietario (14/12/2026) dopo l'analisi della prova in Colab.

## Cosa è stato fatto
1. ERA5 (`era5_compare.py`, `edh_validazione.py`, `edh_report_limiti.py`): registrati `n_celle_modello` e `n_celle_era5`; `indicator_bias` ora dichiara la media dei conteggi per cella (colonne `_celle`); nuova tabella `indicator_bias_serie_area` con la stessa soglia sulla serie d'area (colonne `_serie`); avvisi (numero di celle, soglie sulla serie mediata, differenza rispetto al conteggio per cella usato dal rischio, nessuna correzione di quota, avviso se `n_celle_modello` > 4); report e cella 13 mostrano entrambe le versioni. Risultati del rischio invariati. Test: `test_era5_celle.py`.
2. WBGT (`edh_wbgt_liljegren.py`, `edh_radiation.py`, `edh_albedo.py`, `edh_config.py`): `WBGT_ALBEDO_SUOLO = True` (Avanzate 6) usa l'albedo di zona (Sentinel-2, poi tabella, poi modello nelle zone che ce l'hanno) nel globo nero e nel bulbo umido naturale; senza albedo di zona resta 0,45 ([Liljegren et al. 2008, ripresa in Climate Research 58:183](https://www.int-res.com/articles/cr2014/58/c058p183.pdf) e [codice C originale](https://github.com/mdljts/wbgt/blob/master/src/wbgt.c.original)). La radiazione riflessa è albedo · GHI, come per Tmr e UTCI. Parametro opzionale `alb_suolo` (predefinito invariato). Con l'interruttore a `False` i risultati sono identici a prima (test). Cambio dichiarato nel report, nel manifest (`d_wbgt` diverso da zero) e in `docs/FORMULE.md`. Test: `test_wbgt_albedo_suolo.py`, `test_albedo.py`.
3. Tempi (`edh_cache.py`, `edh_performance.py`): `lettura_cache` è la lettura reale (senza i secondi di rete), `download_parete` nuovo; `PARALLELO_DOWNLOAD = 4`; `blocco_anni` invariato.
4. Sentinel (`edh_sentinel.py`, `edh_sentinel_piano.py` nuovo, `edh_sentinel_raster.py`, `edh_report_sentinel.py`): LST diurna con 5 bande; tetto su max(stima, lette) con fattore adattivo sulle richieste successive; risoluzione 10 m, ridotta a 20 o 30 m solo se la stima supera il tetto, con priorità LST, albedo, NDVI; passi, PU e elenco per richiesta nel manifest (richieste e ottenute distinte), nel report e nel meta. Test: `test_sentinel_piano.py`, `test_sentinel_raster.py`, `test_report_sentinel.py`.
5. ERA5_COMPLETA e «No module named edh_config»: vedi sotto.

## Analisi di ERA5_COMPLETA = True
- Nessun modulo del repository importa `edh_config` (solo le celle del notebook: la 1b e le 20 celle Avanzate). Il percorso di codice con `completo=True` non cambia cartella, non usa processi né `spawn`, non fa import dinamici, i worker dask sono thread.
- Riprodotto in sandbox con dati simulati (griglia 6 × 6, finestre 2013-2014 e 2048-2049), cartella di lavoro fuori dal repository (`tools/repro_era5_completa.py`): con il repository nel percorso la cella 13 con `ERA5_COMPLETA = True` e `False` termina senza errori (picco di RAM circa 410 MB con dati simulati). Senza il repository nel percorso la prima cella che importa `edh_config` (Avanzate 13) dà esattamente «ModuleNotFoundError: No module named 'edh_config'».
- Ipotesi (non provata in Colab): con `completo=True` la finestra storica resta intera e il futuro è estratto, la RAM di Colab si esaurisce, il runtime si riavvia, `sys.path` perde il repository (aggiunto solo dalla cella 1b) e la prima cella Avanzate eseguita fallisce. Correzione: ogni cella Avanzate rimette `/content/Analisi-climatiche` nel percorso se la cartella esiste; la cella 13 stampa un avviso sul riavvio. Test: `test_config_notebook.py::test_celle_avanzate_rimettono_il_repository_nel_percorso_dopo_un_riavvio_del_runtime`. Se l'errore si ripresenta serve il traceback completo.

## Provato e non provato
Provato in sandbox: tutti i punti sopra con dati e risposte simulati, suite completa. Non provato: Colab, dati EDH reali, chiamate reali a CDSE (PU lette a 20 e 30 m), esaurimento reale della RAM.
