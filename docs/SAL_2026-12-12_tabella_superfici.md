<!-- SPDX-FileCopyrightText: 2026 Luca Gugliermetti -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->

# SAL 12/12/2026: tabella di albedo ed emissività per classe di superficie

Ramo `sviluppo`, partenza da `4a3a3cd` (uguale a `main`). Fase 1 di `docs/INDAGINE_ALBEDO_EMISSIVITA.md`, approvata dal proprietario. Il quadro di partenza era `ALBEDO_FONTE = "sentinel2"` predefinito e la catena di emissività CLMS, ISPRA, WorldCover.

## Cosa è cambiato
- Nuovo `edh_superfici.py`: tabella per sei classi (alberi, arbusti, prato e coltivo, costruito, suolo nudo, acqua) con albedo ed emissività basso, centro e alto, fonte e nota per ogni valore; carica un file CSV o JSON dell'utente (`ALBEDO_TABELLA_FILE`) che sostituisce le classi presenti; frazioni di classe per zona dal ritaglio WorldCover; albedo di zona `α = Σ f_c α_c / Σ f_c` e banda basso-alto; composizione con l'albedo di Sentinel-2 e del modello; testi, manifest (chiave `superfici`), strato per la mappa 7b (`albedo_tabella`).
- `ALBEDO_FONTE` accetta `"tabella"`. Con `"sentinel2"` la tabella è il ripiego dichiarato delle zone senza Sentinel-2, prima del modello (ordine Sentinel-2, tabella, modello); con `"modello"` la tabella non è usata (comportamento precedente, nessun ritaglio letto).
- `edh_albedo.aggiungi_banda`, `edh_risk_sun.effetto_albedo(..., albedo_banda=...)`, `edh_pipeline.run_climate/run_pipeline(..., albedo_banda=...)`: la tabella del confronto prima/dopo ha anche la Tmr con albedo basso, centro e alto (tre calcoli in più su un anno, senza UTCI). Gli indicatori non cambiano per questo.
- Report: nuova sezione «Albedo e emissività per classe di superficie» (`edh_report_superfici.py`): valori per classe, fonti e note con stato di verifica, ipotesi, frazioni per zona, confronto delle tre albedo, sensibilità della Tmr alla banda, emissività per classe (informativa), avvisi, limiti. La sezione «Albedo» ha titolo e metodo adatti alla modalità `"tabella"`. Nuova voce nel catalogo delle formule con le citazioni (`stewart_oke2012`, `bretz1992`, `oke1987`, `umep_solweig`, `snyder1998` esteso).
- Notebook: Avanzate 5e con `ALBEDO_FONTE` esteso e `ALBEDO_TABELLA_FILE`; cella 5e, cella 6 (`albedo_banda`), manifest, mappa 7b, report, elenco dei test (`test_superfici.py`). Nessun download nuovo salvo il caso descritto sotto.
- Documenti: `docs/INDAGINE_ALBEDO_EMISSIVITA.md` (nota, Fase 1 fatta), `docs/FORMULE.md` 16.3, `docs/MANUALE_NOTEBOOK.md`, `docs/STATO_AVANZAMENTO.md`, manuale generato.

## Scelte e motivazioni
- **Centri.** Scelte di progetto dichiarate: punto medio dell'intervallo della fonte; per il costruito 0,15, la media pubblicata dal rapporto LBL.
- **Classi.** Prato, coltivo e zone umide erbacee (WorldCover 30, 40, 90) in una sola classe: per l'albedo la fonte (LCZ D, erba di Oke) non le distingue. Neve e ghiaccio, mangrovie, muschi e licheni non sono tabulati: fuori dalla media e avvisati se superano il 5 % della zona.
- **Zona usata** se almeno il 50 % dei pixel è di classi tabulate; altrimenti resta Sentinel-2 o il modello.
- **Frazioni di classe, nessun secondo download.** Prima si cerca nella cache un ritaglio WorldCover che copra le zone (`<cache>/servizi/worldcover/`); poi si usa la stessa chiave dell'emissività (limiti della LST); solo se non c'è si legge il ritaglio una volta (tasselli COG pubblici ESA, senza credenziali) e si salva in cache. Nella catena `auto` con CLMS funzionante il ritaglio WorldCover dell'emissività non è mai stato letto, quindi la prima esecuzione può fare questa lettura; quelle dopo no. Un errore di rete non ferma niente: la tabella è «non disponibile» con il motivo e restano Sentinel-2 e il modello.
- **Costruito non scomposto con la frazione impermeabile della catena CLMS/ISPRA.** (1) Le definizioni sono diverse: WorldCover «Built-up» è edifici, strade e altre strutture, la IMD conta anche strade e piazzali fuori dal costruito; (2) la tabella ha un solo valore di albedo per il costruito, quindi non ci sarebbero due valori distinti da assegnare; (3) usare due prodotti per la stessa superficie la conterebbe due volte e mescolerebbe risoluzioni e anni diversi. La `f_imp` della catena e l'emissività media dei pixel della LST sono colonne di controllo nel report.
- **Emissività per classe informativa.** Nessun cambiamento alla formula della LST (0,964 per il costruito) né alla Tmr (`lu` del modello, `eps_p` 0,97).
- **File dell'utente non valido** (classe sconosciuta, `fonte` mancante, valori fuori intervallo, basso > centro): errore chiaro che ferma la sezione, non un ripiego silenzioso. SHA-256 del file nel manifest. Per il costruito, un'emissività diversa da 0,964 è solo informativa (avviso).

## Valori finali con fonti
| Classe (codici WorldCover) | Albedo basso / centro / alto | Fonte albedo | Emissività basso / centro / alto | Fonte emissività | Stato emissività |
| --- | --- | --- | --- | --- | --- |
| Alberi (10) | 0,100 / 0,175 / 0,250 | Stewart e Oke 2012, tabella 4 | 0,983 / 0,988 / 0,992 | Snyder et al. 1998 | letta su fonte |
| Arbusti (20) | 0,150 / 0,225 / 0,300 | Stewart e Oke 2012, tabella 4 | 0,956 / 0,971 / 0,986 | Snyder et al. 1998 | ipotesi (associazione di classe) |
| Prato e coltivo (30, 40, 90) | 0,150 / 0,205 / 0,260 | Stewart e Oke 2012, tabella 4; Oke 1987 | 0,961 / 0,980 / 0,991 | Snyder et al. 1998 | ipotesi (associazione di classe) |
| Costruito (50) | 0,100 / 0,150 / 0,270 | Bretz et al. 1992 (dati di Martien et al. 1989) | 0,956 / 0,964 / 0,972 | valore di progetto di edh_emissivita | valore di progetto invariato |
| Suolo nudo (60) | 0,150 / 0,250 / 0,350 | Stewart e Oke 2012, tabella 4 | 0,950 / 0,971 / 0,985 | Snyder et al. 1998 | ipotesi (associazione di classe) |
| Acqua (80) | 0,020 / 0,060 / 0,100 | Stewart e Oke 2012, tabella 4 | 0,987 / 0,992 / 0,997 | Snyder et al. 1998 | letta su fonte |

Fonti lette il 12/12/2026:
- Albedo: [Stewart e Oke 2012, tabella 4](https://is.muni.cz/el/sci/podzim2014/Z7000/um/51517398/local_climate_zones.pdf) (copia universitaria; [DOI 10.1175/BAMS-D-11-00019.1](https://doi.org/10.1175/BAMS-D-11-00019.1)): LCZ A 0,10-0,20, B 0,15-0,25, C 0,15-0,30, D 0,15-0,25, E 0,15-0,30, F 0,20-0,35, G 0,02-0,10; [rapporto LBL-32467](https://www.osti.gov/servlets/purl/10172670): aree urbane 0,10-0,27, media 0,15; [Oke 1987 in Maynooth](https://mural.maynoothuniversity.ie/id/eprint/5602/1/RF_energy.pdf): erba 0,26 e ε 0,95; [UMEP, SOLWEIG](https://umep-docs.readthedocs.io/en/latest/OtherManuals/SOLWEIG.html): suolo 0,15 e ε 0,95, pareti 0,20 e 0,90.
- Emissività: tabella 1 del [rapporto di Wan 1997](https://modis.gsfc.nasa.gov/MODIS/LAND/REPORTS/wan.1997.4.pdf) (Snyder et al. 1998, [DOI 10.1080/014311698214497](https://doi.org/10.1080/014311698214497)), MODIS banda 31, 10,78-11,28 µm: foresta verde di latifoglie 0,987 ± 0,0035 e di aghifoglie 0,989 ± 0,0029; arbusti radi verdi 0,972 ± 0,0134 e secchi 0,970 ± 0,0132; erba verde 0,987 ± 0,0034 e secca 0,973 ± 0,0115; suoli organici nudi 0,977 ± 0,0071 e suolo arido e rocce 0,965 ± 0,0148; acqua 0,992 ± 0,0049. Estremi = `ε ± rms` arrotondati verso l'esterno, centro = media. Costruito: 0,964 (0,956-0,972) di ASTER, valore di progetto di `edh_emissivita`, invariato; controllo MODIS urbano 0,970 e 0,966.
- Frazioni: ESA WorldCover 2021 v200 ([DOI 10.5281/zenodo.7254221](https://doi.org/10.5281/zenodo.7254221), CC BY 4.0).

## Valori che restano ipotesi o scelte di progetto
- Tutti i centri (punto medio; 0,15 per il costruito).
- Associazione delle classi WorldCover alle LCZ per l'albedo (alberi = A e B, arbusti = C, prato e coltivo = D, suolo nudo = E e F, acqua = G); zone umide erbacee come prato e coltivo.
- Associazione delle classi MODIS (IGBP) alle classi WorldCover per l'emissività di arbusti, prato e coltivo, suolo nudo (colonna `ipotesi_eps`); media di verde e secco senza conoscere la stagione; MODIS banda 31 al posto della banda 10 di Landsat.
- Il coltivo nudo o in stoppia e il suolo bagnato possono uscire dall'intervallo; il costruito ha una sola classe (WorldCover non distingue tetti chiari e scuri, strade e piazzali); accuratezza globale di WorldCover per il costruito 65,9 % (utente) e 73,2 % (produttore) nel [rapporto di validazione v2.0](https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/docs/WorldCover_PVR_V2.0.pdf).
- Non più «non verificati» rispetto all'indagine: l'emissività dell'acqua (0,992 ± 0,0049, letta su MODIS) e gli intervalli «assunti» di alberi, arbusti, prato e suolo nudo, sostituiti da valori MODIS letti. Gli spettri ASTER/ECOSTRESS per materiale restano non integrati sulla banda 10; il coefficiente di Sobrino 2008 non è stato riletto (non usato in questa tabella).

## Opzione proposta, non attivata
`EMISSIVITA_CLASSI = "tabella"`: usare l'emissività per classe di zona al posto di quella di Sobrino per i pixel non costruiti nella correzione della LST (stessa formula a pari temperatura di brillanza). Non attivata: le corrispondenze di classe sono ipotesi e la banda 31 di MODIS non è la banda 10 di Landsat. Per la Tmr non si propone nulla (l'emissività del suolo da sola, senza una temperatura superficiale coerente, darebbe un effetto incoerente).

## Provato e non provato
Provato in sandbox, con dati sintetici e senza rete (`test_superfici.py`, 38 test): valori e ordine basso ≤ centro ≤ alto, derivazione dell'emissività da MODIS, CSV e JSON dell'utente con tutti gli errori, frazioni su raster sintetico (zona più piccola di un pixel, senza dato, neve, altro CRS), ritaglio in cache e nessun secondo download (tassello sintetico locale), errore di rete dichiarato, composizione tabella, Sentinel-2 con ripiego e modello, Tmr con la banda (stesse ore e stessi dati, ordine basso < centro < alto), confronto delle tre albedo, testi, manifest, strato, sezione del report in Word, esecuzione della cella 5e del notebook in tre modalità, parametri di configurazione. Letta in precedenza una finestra di un tassello WorldCover reale su Roma (SAL emissività WorldCover).
Non provato: nessuna zona reale con la tabella, dati EDH reali, Sentinel-2 reale, Colab, rendering del report in Microsoft Word.

## Suite completa
`python3 -m pytest -v -p no:cacheprovider --timeout 600`: 1670 passed, 2 skipped (`ipyleaflet` e `rioxarray` non installati), 0 failed, in 45 minuti e 32 secondi. Nessun test ha superato il limite di 600 s (il più lento, 156 s). Controlli: `py_compile`, notebook (81 celle, id unici, nessun output, nbformat valido), `reuse lint` conforme, controllo segreti senza voci nuove (solo i due falsi positivi noti).

## Fonti
Quelle elencate sopra; bibliografia del progetto: `docs/BIBLIOGRAFIA.md`.

Nota del 13/12/2026: l'«opzione proposta, non attivata» (emissività per classe nella LST) è ora attiva di base, con `EMISSIVITA_CLASSI = "tabella"` (vedi `docs/SAL_2026-12-13_emissivita_classi.md`). Il testo sopra descrive lo stato del 12/12/2026.
