<!-- SPDX-FileCopyrightText: 2026 Luca Gugliermetti -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# SAL 12/12/2026: emissività del costruito da ESA WorldCover nella LST diurna

Ramo `sviluppo`, partenza da `b147b3d`. Decisione del proprietario: emissività del costruito per pixel con ESA WorldCover (proposta di `docs/INDAGINE_ALBEDO_EMISSIVITA.md`).

## Cosa è cambiato
- `edh_emissivita.py` (nuovo): lettura a finestra dei tasselli COG pubblici ESA WorldCover 2021 v200 (nessuna credenziale; cache in `servizi/worldcover/`, nessun secondo download), quota costruita per pixel Landsat (aggregazione 3 x 3 sui bordi del pixel), `ε = f_imp · 0,964 + (1 − f_imp) · ε_Sobrino` (0,956-0,972), LST ricalcolata alla stessa temperatura di brillanza, correzione additiva per zona, tabella prima/dopo con l'intervallo, ripiego dichiarato su Sobrino.
- `edh_sentinel_raster.py`: la richiesta Landsat della LST diurna ha una seconda banda con la mediana dell'emissività di Sobrino delle stesse osservazioni (`con_emissivita`); nuova richiesta con cache propria, stesse bande in ingresso e stessa stima PU.
- `edh_config.py`, notebook (5e, 6d, 7b, report, sezione 14): parametro `EMISSIVITA_COSTRUITO` (`worldcover` predefinito, `sobrino` = comportamento precedente). Livello raster «Quota costruita (ESA WorldCover 2021)» e LST diurna corretta nella 7b.
- `edh_report_emissivita.py`, `edh_report_layout.py`, `edh_report_methods.py`, `edh_bibliografia.py`, `edh_report_normativa.py`: sezione del report (metodo, valori, mappa, tabella per zona, limiti), formule e voci `ranjbar2025`, `snyder1998`, `d_worldcover`.
- Documenti: `docs/FORMULE.md` 16.2, `docs/SENTINEL.md`, `docs/RASTER_NATIVI_7B.md`, `docs/MANUALE_NOTEBOOK.md`, `docs/BIBLIOGRAFIA.md`, nota datata nell'indagine, manuale Word rigenerato.

## Scelte
- Accesso: tasselli COG pubblici su AWS; Sentinel Hub BYOC e Copernicus Data Space richiederebbero nuove credenziali (dettagli nell'indagine).
- LST notturna SLSTR (1 km): invariata (prodotto L2 con emissività propria, temperatura di brillanza non disponibile, pixel misto).
- Valori di zona (mediana pluriennale della Statistics API): correzione additiva pari alla differenza media pixel per pixel della composita dell'ultima estate; SUHI ricalcolata. Approssimazione dichiarata.

## Limiti dichiarati
- WorldCover 2021, accuratezza globale 76,7 %; valore di classe e non di materiale (0,008 su ε ≈ 0,6 K a 320 K); `f_imp` fissa al 2021.
- LST e SUHI non entrano nel rischio; la Tmr non cambia.

## Provato e non provato
- Provato in sandbox: formule, cache, allineamento 3 x 3, correzione per zona, evalscript eseguito con node, richiesta a due bande con risposte simulate, report e notebook; lettura a finestra di un tassello reale su Roma.
- Non provato: Process API e Landsat reali (seconda banda UINT16, unità), Colab, dati EDH reali.
