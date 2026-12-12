<!-- SPDX-FileCopyrightText: 2026 Luca Gugliermetti -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# SAL 12/12/2026: albedo a onde corte misurata da Sentinel-2

Ramo `sviluppo`, partenza da `381f257`. Decisione del proprietario: Fase 2 di `docs/INDAGINE_ALBEDO_EMISSIVITA.md`, albedo misurata al posto della tabella per classe WorldCover, perché l'errore è minore.

## Cosa è cambiato
- `edh_albedo.py` (nuovo): coefficienti di Bonafoni e Sekertekin 2020 (`α = 0,2266 B02 + 0,1236 B03 + 0,1573 B04 + 0,3417 B08 + 0,1170 B11 + 0,0338 B12`), media di zona dei pixel validi (zona usata se almeno il 50 % dei pixel è valido, altrimenti albedo del modello), ripiego dichiarato, confronto prima/dopo, manifest, strato per zona.
- `edh_sentinel_raster.py`: la richiesta della composita estiva dell'NDVI porta una seconda banda (albedo, UINT16, q x 0,0001) con la stessa maschera SCL; stima PU con 7 bande lette (7/3 della sola NDVI) dentro `SENTINEL_PU_MAX`; cache a parte, quella dell'NDVI senza albedo non cambia.
- `edh_risk_sun.py`, `edh_pipeline.py`: `albedo_zona` negli indicatori per coppia; la radiazione riflessa diventa `α_zona · GHI`. Tabella prima/dopo (Tmr, UTCI, WBGT) sul primo anno storico, giugno-agosto, ore con GHI ≥ 600 W/m².
- `edh_config.py`, notebook (5e, run, 6d, 7b, report, sezione 14): parametro `ALBEDO_FONTE` (`sentinel2` predefinito, `modello` = comportamento precedente). Livello raster «Albedo (Sentinel-2)» nella 7b.
- `edh_report_albedo.py`, `edh_report_layout.py`, `edh_report_methods.py`, `edh_bibliografia.py`: sezione del report con mappa, tabella per zona, confronto albedo S2 di zona contro albedo implicita della cella, effetto su Tmr/UTCI/WBGT; formule e voce `bonafoni2020`.
- Documenti: `docs/FORMULE.md` 16.1, `docs/SENTINEL.md`, `docs/RASTER_NATIVI_7B.md`, `docs/MANUALE_NOTEBOOK.md`, `docs/BIBLIOGRAFIA.md`, nota datata nell'indagine, manuale Word rigenerato.

## Fonti dei coefficienti
Il testo IEEE non è consultabile da qui. I sei pesi coincidono in due fonti secondarie indipendenti che li riportano per intero: Cheng et al. 2025, ESSD 17, eq. 2, e una tesi della Lund University (link in `docs/FORMULE.md` 16.1). Titolo, volume e pagine verificati con Crossref. La serie con B8A e termine noto -0,0049 è di Liu et al. e non è usata.

## Limiti dichiarati
- Albedo di cielo sereno (lambertiana, RMSE circa 0,02), non media di giornata; non considera le ombre.
- Applicata negli indicatori per coppia zona-cella e con `WITH_RADIATION`. Dopo c0bfdd1 non dipende più dall'orografia: senza correzione di quota si usano le stesse coppie con DT = 0 (`edh_quota_serie.prepara_solo_albedo`; `correzione_quota` con `solo_albedo = True`, `quota_applicata = False`). Costo: nei dati sintetici (1 zona, griglia 6x6, 2+2 anni) +2 % sul tempo di `run_climate`; cresce con il numero di coppie zona-cella (stesso costo per coppia della correzione di quota, con cache per coppia). La WBGT di Liljegren non dipende dall'albedo (cambia solo con `WBGT_METODO = "approssimato"`).
- Emissività: nessuna modifica; proposta di valori con fonte nella nota del 12/12/2026 dell'indagine, in attesa del proprietario.

## Provato e non provato
Provato: test mirati con risposte simulate e dati sintetici (`test_albedo.py` 19 test, `test_sentinel_raster.py`, `test_config_notebook.py`, `test_bibliografia.py`, report, notebook). Non provato: Process API reale (unità REFLECTANCE, `harmonizeValues`, formato della risposta, PU reali), dati Sentinel-2 reali, Colab. Suite completa non eseguita da chi scrive.
