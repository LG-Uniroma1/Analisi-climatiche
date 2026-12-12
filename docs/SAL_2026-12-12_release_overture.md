<!-- SPDX-FileCopyrightText: 2026 Luca Gugliermetti -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->

# SAL 12/12/2026: release Overture automatica

## Cosa è cambiato

- `OVERTURE_RELEASE` (Avanzate, sezione 5b), predefinito `"auto"`: all'esecuzione si sceglie l'ultima release di Overture Maps Places che ha il tema places. In alternativa una release fissa (formato `AAAA-MM-GG.N`) per la riproducibilità.
- `edh_overture.scopri_release` e `risolvi_release`: scoperta, cache, ripiego. `fetch_places` accetta `release="auto"` e restituisce release, modo (auto, fissa, predefinita), metodo (stac, s3), origine dalla cache, data della scoperta, release disponibili e avvisi.
- `edh_sensibili.funzioni_sensibili` ed `enrich_zones_complete` passano `overture_release`; il notebook passa `OVERTURE_RELEASE` (sezione 5b) e scrive la chiave `overture` in `pipeline_manifest.json` (`edh_overture.aggiungi_al_manifest`).
- Il report indica release, modo e metodo (`overture_release_lines` in `edh_report_sections.py`) e cita la fonte nelle attribuzioni.
- `conftest.py`: la rete della scoperta è disattivata in tutti i test (ripiego su `RELEASE_DEFAULT` con avviso).

## Scelte

- Metodo principale: catalogo STAC ufficiale, https://stac.overturemaps.org/catalog.json (campo `latest`, un figlio per release, ognuno con il figlio `places`). È il metodo descritto in [Accessing the Overture Catalog](https://docs.overturemaps.org/getting-data/cloud-sources/). Secondo metodo: elenco anonimo dei prefissi di `s3://overturemaps-us-west-2/release/` via HTTPS.
- Validità della cache: 7 giorni (servizio `overture_release`, `docs/CACHE.md`).
- Una release fissa non è mai sostituita. Se non è nell'elenco: avviso chiaro e la query decide; se l'elenco non è raggiungibile: avviso «non verificata». Se l'elenco in cache non la contiene, si fa una sola riscoperta forzata.
- Si controlla solo il tema places: gli edifici vengono da GlobalBuildingAtlas, non da Overture buildings.
- Se la scoperta fallisce si usa `RELEASE_DEFAULT` (2026-11-18.0) con un avviso.

## Limiti

- Overture conserva le release al massimo 60 giorni, due release mensili ([Releases](https://docs.overturemaps.org/release-calendar/)). `RELEASE_DEFAULT` (2026-11-18.0) sparirà dal bucket verso metà gennaio 2027; la release 2026-12-16.0 è in calendario. Il ripiego va aggiornato a mano ogni tanto.
- Con `"auto"` due esecuzioni a mesi di distanza possono usare dati diversi; per questo release e modo sono nel manifest e nel report.
- L'intervallo delle funzioni sensibili (`docs/RANGE_FUNZIONI_SENSIBILI.md`) è stato calibrato sulla release 2026-11-18.0; `tools/range_funzioni_sensibili.py` la fissa.

## Provato e non provato

Provato in sandbox:
- 29 test sintetici in `test_overture_release.py` (elenchi simulati, nessuna rete): scelta della più recente, cache e scadenza, ripiego, release fissa presente e assente, formato non valido, manifest, report, parametro di configurazione.
- Rete reale: scoperta STAC in 0,19 s (release 2026-11-18.0; disponibili 2026-11-18.0 e 2026-10-21.0), stesso esito con l'elenco S3, seconda chiamata dalla cache, release fissa 2026-05-20.0 con avviso chiaro, 2026-10-21.0 senza avviso. Una `fetch_places` reale su 1 km quadrato nel centro di Roma: stato ok, 8 luoghi, release 2026-11-18.0, modo auto, metodo stac.

Non provato:
- Colab e la pipeline completa con `"auto"` e dati EDH reali.
- Una release fissa realmente rimossa dal bucket (si è provata una release mai esistita nell'elenco, 2026-05-20.0).
- Il comportamento alla pubblicazione di una nuova release (2026-12-16.0).

## Suite

Suite completa in sandbox (Python 3.14, pandas 3.1, `--timeout 600`, 45 minuti): 1632 passati, 2 saltati (`ipyleaflet` e `rioxarray` non installati), 0 falliti. Controlli: `py_compile`, notebook a 81 celle con id unici e senza output, `reuse lint` verde, controllo segreti con i soli due falsi positivi noti (`leaflet@1.9.4`, `nome.cognome@ente.it`).

## Fonti

- [Accessing the Overture Catalog](https://docs.overturemaps.org/getting-data/cloud-sources/), letto il 12/12/2026.
- [Overture Maps Releases](https://docs.overturemaps.org/release-calendar/), letto il 12/12/2026.
- [Catalogo STAC](https://stac.overturemaps.org/catalog.json), letto il 12/12/2026.
