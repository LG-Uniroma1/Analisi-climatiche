<!-- SPDX-FileCopyrightText: 2026 Luca Gugliermetti -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->

# SAL 13/12/2026: emissività per classe di superficie attiva nella LST

Ramo `sviluppo`, partenza da `9fc54b5` (uguale a `main`). Il proprietario ha approvato l'opzione proposta nel SAL del 12/12/2026 (`docs/SAL_2026-12-12_tabella_superfici.md`, «opzione proposta, non attivata»): ora è attiva di base.

## Cosa è cambiato
- Nuovo parametro `EMISSIVITA_CLASSI` (Avanzate, 5e): `"tabella"` (predefinito) o `"nessuna"` (la parte non costruita torna a Sobrino). Validato in `edh_config.py`.
- `edh_emissivita.py`: `ε = f · 0,964 + (1 − f) · ε_nc`, con `ε_nc` media delle emissività centro della tabella per classe sui sotto-pixel WorldCover di 10 m non costruiti e tabulati dentro il pixel di 30 m (`eps_non_costruito`); soglia `MIN_FRAC_NON_COSTRUITO` = 10 %; sotto soglia, o con WorldCover non disponibile, resta Sobrino. La formula del costruito (0,964, catena CLMS, ISPRA, WorldCover) non cambia.
- `edh_superfici.eps_per_codice`: emissività delle sole classi non costruite per codice WorldCover.
- Ritaglio WorldCover: prima la cache (lo stesso della tabella di albedo), altrimenti una lettura dei tasselli pubblici, senza credenziali. Con una fonte WorldCover già usata per `f_imp` non c'è una seconda richiesta.
- Tabella per zona con ΔLST solo costruito, con le classi e con `ε` bassa e alta della tabella; stato della fonte per classe (`ok`, `parziale`, `non_disponibile`) con motivo.
- Report: sezione «Emissività per classe di superficie» (`edh_report_emissivita.py`), formule e limiti in `edh_report_methods.py`; manifest `emissivita.classi` (`richiesto`, `stato`, `motivo`, `banda`, `ipotesi`, `frac_pixel`, `tabella`, `da_cache`). Dichiarato in entrambi: le corrispondenze IGBP-WorldCover sono ipotesi e la banda è la 31 di MODIS (10,78-11,28 µm), non la 10 di Landsat.
- Notebook: 5e (parametro) e cella di preparazione (`eps_classi=`, `tabella_file=`); `conftest.py` impedisce ai test di usare la rete per WorldCover.
- Documenti: `docs/FORMULE.md` 16.4, `docs/INDAGINE_ALBEDO_EMISSIVITA.md`, `docs/MANUALE_NOTEBOOK.md`, `docs/STATO_AVANZAMENTO.md` (punto 6), manuale generato.

## Scelte
- Media non pesata per area ma per numero di sotto-pixel di 10 m (10 m dentro 30 m: stessa area per sotto-pixel).
- Costruito di WorldCover escluso dalla media: la quota costruita viene dalla catena (definizioni diverse, nessun doppio conteggio).
- Soglia del 10 % e soglia del 95 % per lo stato `ok`: scelte di progetto.
- `EMISSIVITA_COSTRUITO = "nessuno"` disattiva tutta la correzione, quindi anche `EMISSIVITA_CLASSI`. Le classi si applicano solo dove la catena dà `f_imp`.
- File dell'utente non valido: `ErroreTabella` (nessun ripiego silenzioso).
- Effetto atteso: 0,008 su ε vale circa 0,6 K; gli scarti tra Sobrino e i centri sono di 0,001-0,02 (da zero a circa 1 K, soprattutto su suolo nudo e prati secchi).

## Provato e non provato
- Provato in sandbox (dati sintetici, nessuna rete): formula, soglie, stati, cache, tabella dell'utente, testi, manifest, report, notebook, configurazione.
- Non provato: ritaglio WorldCover reale su una zona con la nuova media, Landsat reale, CLMS reale, Colab, validità delle corrispondenze IGBP-WorldCover e della banda 31 al posto della 10; l'effetto reale sulla LST e sulla SUHI di zona.
- Suite completa in sandbox (Python 3.14, pandas 3.1, `--timeout 600`): 1682 passati, 2 saltati (`ipyleaflet`, `rioxarray` non installati), 0 falliti, 81 minuti.
