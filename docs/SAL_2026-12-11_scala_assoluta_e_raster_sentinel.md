<!-- SPDX-FileCopyrightText: 2026 Luca Gugliermetti -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# SAL 11/12/2026 (sera): raster Sentinel, scala assoluta dei servizi, indicatori nulli

Ramo `sviluppo`, partenza da `467bc87`. Tre decisioni del proprietario.

## 1. Raster satellitari nella 7b (`SENTINEL_RASTER = True`)
- Nuovo `edh_sentinel_raster.py`: Process API di Copernicus Data Space, una sola immagine estiva composita (mediana per pixel) dell'ultimo anno concluso: NDVI Sentinel-2 a 10 m (UINT16 scalato), LST Landsat a 30 m di giorno e SLSTR a 1 km di notte; cache GeoTIFF (nessun secondo download); stima delle PU prima di ogni richiesta e salto dichiarato se supera il tetto `SENTINEL_PU_MAX` (stessa Quota della 5e, `edh_sentinel.nuovo_cliente`); senza credenziali salto con messaggio (usa la cache se c'è).
- I livelli entrano nella 7b come quota e pendenza (`raster_extra`), con le anomalie derivate. Dettagli, fonti (documentazione PU, Sobrino 2004) in `docs/RASTER_NATIVI_7B.md`.
- Test: `test_sentinel_raster.py` (risposte simulate, evalscript eseguiti con node).

## 2. Funzioni sensibili con scala assoluta
- Grandezza: funzioni pesate per km² della zona; range `[0, 16,5]` (`RANGE_FUNZIONI_SENSIBILI`), limite alto = 95° percentile delle celle di 1 km² dei centri di Roma, Milano, Napoli (Overture Maps 2026-11-18 e elenco Ministero della Salute 01/10/2026). Fonti, tabella e limiti: `docs/RANGE_FUNZIONI_SENSIBILI.md`; script `tools/range_funzioni_sensibili.py`.
- `NORM_RELATIVA_DEGENERE` tolto da notebook e `edh_config` (la normalizzazione relativa resta nel modulo solo per specifiche esplicite; `da_namespace` accetta ancora la variabile).
- Caso P01: area ≈ 19,60 km² (168 570 ab / 8 599 ab/km²), 243 funzioni pesate ⇒ 12,40 per km² ⇒ punteggio 0,751; E = 0,806 (prima 0,860, solo densità).
- Test: `test_rischio_sottoindici.py`, `test_risk_norm.py`, `test_pesi_effettivi.py`, `test_config_notebook.py` aggiornati.

## 3. Indicatori sempre nulli esclusi da H
- Un indicatore con valore 0 in tutte le zone, storico e futuro, è escluso dal sotto-indice con pesi rinormalizzati; stato «escluso: sempre nullo nell'area» nella tabella dei pesi, nel report, nel notebook (avvisi) e in `pesi_rischio.json` (`stato`, `sempre_nullo`). Sotto-indice tutto nullo = n.d. con avviso; tutto il caldo nullo = errore esplicito.
- Costante diversa da zero: non escluso (scale assolute; con una zona ogni indicatore è costante tra le zone).
- Test: quattro test sintetici in `test_rischio_sottoindici.py`.

## Non provato
Process API reale (formato della risposta, PU realmente spese, disponibilità Landsat e SLSTR), Colab, dati EDH reali, suite completa (lanciata dal proprietario). Il limite alto 16,5 dipende da Overture (non ufficiale) e dalla scala di 1 km².
