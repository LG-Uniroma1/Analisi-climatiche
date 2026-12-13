<!-- SPDX-FileCopyrightText: 2026 Luca Gugliermetti -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->

# SAL 13/12/2026: SPEI a 12 mesi nella siccità e pericolo «Incendi»

Ramo `sviluppo`, partenza da `5b0b72f`. Compito del proprietario (13/12/2026): attivare la proposta del SAL su SPI, SPEI e FWI (`docs/SAL_2026-12-13_spi_spei_fwi.md`).

## Scelte e fonti
- Soglia dello SPEI: -1. [McKee et al. 1993](https://climate.colostate.edu/pdfs/relationshipofdroughtfrequency.pdf): evento di siccità quando l'indice raggiunge -1,0 o meno; moderata da -1,00 a -1,49 (9,2 %), severa da -1,50 a -1,99 (4,4 %), estrema da -2,00 (2,3 %), cioè 15,9 % del tempo sotto -1. Nel periodo di base ci si attendono 12 x 0,159 = 1,9 mesi all'anno. Non si usa -1,5 (0,8 mesi attesi, spesso conteggio nullo, indicatore escluso) e la definizione coincide con `mesi_secchi` di `edh_siccita.py`. Altre fonti: [Vicente-Serrano et al. 2010](https://doi.org/10.1175/2009JCLI2909.1), [Beguería et al. 2014](https://doi.org/10.1002/joc.3887).
- Soglie del FWI: classi [EFFIS/JRC](https://forest-fire.emergency.copernicus.eu/about-effis/technical-background/fire-danger-forecast), pagina letta il 13/12/2026: basso < 11,2; moderato 11,2-21,3; alto 21,3-38,0; molto alto 38,0-50,0; estremo 50,0-70,0; molto estremo > 70.
- Codici PNACC controllati nel [database delle azioni](https://www.mase.gov.it/portale/documents/d/guest/pnacc_iv_allegato_database-azioni-xlsx) (foglio LISTA_MISURE): FO016, FO014, FO032, ET010 (la voce del database scrive «bochivi»), più IU002 e TT009. Nessuna azione del database riguarda l'interfaccia urbano-foresta: dichiarato.

## Range e pesi (scelte di progetto, non validate)
| Indicatore | Sotto-indice | Range | Peso | Nota |
|---|---|---|---|---|
| `SPEI12_mesi_secchi` | siccità | 2-8 mesi/anno | 0,12 | 2 = come il periodo di base; 8 = due terzi dell'anno |
| `SPEI12_min` | siccità | da -1 a -2 (basso = peggio) | 0,08 | da siccità moderata a estrema |
| `cdd_dry`, `prcptot_etccdi`, `aridity_index`, `cwb` | siccità | invariati | 0,32; 0,16; 0,20; 0,12 | prima 0,40; 0,20; 0,25; 0,15: scalati di 0,8, senza SPEI il punteggio è identico |
| `FWI_giorni_alto` | incendi | 0-90 giorni | 0,60 | FWI >= 21,3; 90 giorni = circa giugno-agosto |
| `FWI_max` | incendi | 11,2-70 | 0,40 | limiti di classe EFFIS/JRC |

Il sotto-indice «incendi» è un pericolo a parte (H_sub e R_sub), non entra nel rischio complessivo, come precipitazioni, siccità e vento.

## Cosa è stato fatto
- `edh_rischio_sottoindici.py`: sotto-indice `incendi`, indicatori e pesi predefiniti, esclusione per assenza di valori o «sempre nullo», avvisi di contesto (SPEI con base sotto i 10 anni, FWI senza correzione di quota). Pesi dichiarati in `pesi_rischio.json`, nel manifest, nella sensibilità e nell'ottimizzazione dei pesi (generici sui sotto-indici).
- `edh_adattamento.py`: radar a 13 assi (asse «Pericolo di incendio (FWI)» dopo il vento; con assi dispari l'asse parte dall'alto per evitare sovrapposizioni delle etichette), famiglia d'intervento e codici PNACC, «Wildfire» da non coperto a parzialmente coperto. Etichette, descrizioni, tabelle del report, formule e metodi aggiornati.
- `edh_calibra_sottoindici.py`: i quattro indicatori sono nella SPEC con esito «no» (scale standardizzate o classi ufficiali; non calcolati nel campione della 6b); fonti `effis` e `mckee`.
- Test: `test_rischio_sottoindici.py`, `test_adattamento.py`, `test_quota_serie.py`. Documenti: `docs/FORMULE.md` sezione 13.1, `docs/CALIBRAZIONE_SOTTOINDICI.md`, `docs/SOTTOINDICI_PROPOSTA.md`, manuale (generatore), notebook (testi delle celle 6c, 6d e 23).

## Cosa è provato e cosa no
- Provato in sandbox con dati sintetici e valori calcolati a mano: normalizzazione, rinormalizzazione dei pesi, esclusioni e avvisi, correzione di quota, radar a 13 assi (controllo visivo), tabella UE e PNACC, notebook (celle, id, nessun output).
- Non provato: dati EDH reali, Colab, rete; calcolo orario del FWI e SPEI su serie reali; adeguatezza di range e pesi; correlazione tra FWI e incendi osservati. Il FWI è un pericolo meteorologico, non la probabilità di incendio (mancano vegetazione, combustibile, ignizioni, gestione).
- Limite dichiarato: con la correzione di quota il FWI usa il valore della cella.
