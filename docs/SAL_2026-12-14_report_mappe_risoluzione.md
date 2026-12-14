<!-- SPDX-FileCopyrightText: 2026 Luca Gugliermetti -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->

# SAL 14/12/2026: mappe orientate, risoluzione nativa e dimensioni del report

Ramo `sviluppo_report_mappe`, partenza da `sviluppo` a `2af3aec`. Compito del proprietario del 14/12/2026, nato dal suo report (`report_climatico.docx`: 91 MB, 263 pagine, 139 immagini):

- A) nel report compatto le mappe dei dati climatici non erano comprensibili: mancavano orientamento e scala, a differenza delle altre mappe;
- B) nel report compatto e in quello completo molti indici mostravano un valore medio sull'area, o per zona, invece del dato alla sua risoluzione (celle climatiche, raster satellitari).

Nessun dato nuovo da scaricare. I risultati numerici non cambiano: cambiano figure, didascalie e tabelle aggiunte. La classificazione completa di ogni figura e tabella è in `docs/RISOLUZIONE_FIGURE_REPORT.md`.

## Cosa è stato fatto

### Piccoli multipli orientati

Riguarda `edh_report_compatto.multipli_mappe`. Ogni riquadro ha ora:

- nord in alto; freccia del nord e barra della scala in una fascia bianca sotto i dati di ogni riquadro, fuori da celle e zone;
- coordinate in gradi con la virgola, senza numeri sovrapposti nei riquadri stretti;
- contorno blu delle zone e proporzione metrica;
- barra dei colori per riquadro, con unità, corpo 8 pt e da 2 a 4 numeri tondi, con i decimali scelti in base al passo tra i numeri;
- titolo con il nome italiano completo, mai troncato: va a capo su tutte le righe che servono sulla larghezza della colonna; se la figura supera una pagina si riducono le mappe (minimo 1,5 cm), non il corpo (8 pt). Vale anche per il nome sopra le coppie storico | futuro dell'appendice.

Sotto la figura c'è l'etichetta del dominio: celle con dato, passo in gradi e in km, riquadro. Una differenza nulla ovunque usa la scala da −1 a 1 (prima i numeri erano dell'ordine di 1e-9).

### Distribuzione tra le celle

- Nuova tabella «Distribuzione tra le celle» accanto alla tabella per famiglia (`righe_distribuzione`, `tabella_distribuzione`): minimo, P5, mediana, P95 e massimo tra le celle per storico, futuro e differenza.
- Le serie annue dei piccoli multipli hanno la fascia tra P5 e P95 delle celle (`edh_report_vars.percentili_annui`).
- La tabella «Valori tra le celle» delle schede ha P5 e P95.

### Appendice compatta

All'inizio di ogni gruppo ci sono le mappe per cella, storico e futuro, con la stessa scala per coppia (`mappe_gruppo`, `inserisci_mappe_gruppo`). Sono due coppie per riga (quattro riquadri) e sei indicatori per figura (tre righe in una pagina). La mappa della differenza resta nei piccoli multipli del corpo, e non ci sono più strisce di mappe per scheda.

### Raster alla risoluzione nativa

Il nuovo modulo `edh_report_raster.py` mostra i raster già in memoria nel notebook:

- dati: NDVI, LST diurna e notturna, anomalie, albedo, quota costruita, erba, acqua, quota, pendenza;
- variabili del notebook: `STRATI_MAPPA`, `RASTER_SENTINEL`, esiti `_rr`;
- resa: ritaglio con un margine di 200 m, contorno delle zone, scala assoluta, didascalia con risoluzione nativa, risoluzione mostrata, data o composita e fonte.

Il valore di zona resta nella tabella. Se il raster manca, resta la mappa per zona. In quel caso la didascalia dice «al posto del raster alla risoluzione nativa» e riporta il motivo: per esempio il tetto `SENTINEL_PU_MAX`, `SENTINEL_RASTER = False` o la sezione non eseguita.

Moduli coinvolti: `edh_report_sentinel`, `edh_report_albedo`, `edh_report_emissivita`, `edh_report_indicatori` (erba, acqua, terreno) e `edh_report_layout` (nuovi parametri `raster_strati`, `raster_sentinel`, `esito_raster`, passati dalla cella c241e1b60).

### Impermeabilizzazione

Senza il raster HRL, il proxy ISPRA mostra i pixel di consumo permanente (classi 1 e 2) e non più una media per zona.

### Sotto-indici del rischio nel compatto

Le mappe sono in piccoli multipli per zona, nove per pagina, con scala fissa 0-1 (`multipli_zone`, `edh_report_sottoindici.add_section(compatto_png=…)`). Prima c'era una mappa per pagina. Valori e scala non cambiano.

### Dimensioni

- Prima del salvataggio, le immagini del docx sono ridotte alla larghezza di stampa a 170 dpi e quantizzate a 256 colori (`edh_figure.comprimi_docx`, `comprimi_png`).
- L'immagine originale resta se non è un PNG, se è già a palette o se non diventa più piccola.
- Si disattiva con `comprimi_immagini=False`.

### Documentazione

- Manuale, sezione 8.1 (`tools/manuale_testo_b.py`, `docs/MANUALE_SOFTWARE.docx` rigenerato).
- `docs/RISOLUZIONE_FIGURE_REPORT.md`.
- Questo SAL e `STATO_AVANZAMENTO.md`.

## Prima e dopo (report sintetico, LibreOffice)

Il report è prodotto da `tools/report_sintetico.py`, con raster sintetici: NDVI 10 m, LST diurna 30 m, erba 10 m, quota e pendenza 10 m. La LST notturna è saltata per il tetto delle Processing Unit, così da provare il ripiego.

| | Prima (`2af3aec`) | Dopo |
|---|---|---|
| Dimensione del docx | 6,45 MB | 2,93 MB |
| Pagine del PDF | 219 | 225 |
| Sotto-indici (sezione 15) | 33 pagine | 9 pagine |
| Appendice delle schede | 60 pagine | 82 pagine (con le mappe per cella storico e futuro, prima assenti, sei indicatori per pagina) |

Le pagine in più vengono dalle mappe per cella dell'appendice e dalla fascia di nord e scala sotto i dati di ogni riquadro (richiesta del 14/12/2026: nord e barra della scala non devono coprire le celle), che porta le mappe dell'appendice da otto a sei indicatori per pagina; con la versione precedente, con nord e scala dentro i dati, il report sintetico aveva 216 pagine.

Sul report del proprietario la sola compressione porta le immagini da 92,4 MB a 20,7 MB in 18 secondi (170 dpi, 256 colori). La prova è fatta in sandbox sul file docx esistente, senza rigenerarlo.

Controllo a vista delle pagine: piccoli multipli, NDVI e LST diurna a raster nativo, LST notturna con ripiego dichiarato, tabella della distribuzione, sotto-indici in piccoli multipli e mappe di gruppo dell'appendice.

## Cosa resta media d'area e perché

- Serie annue e cicli mensili, tabella per famiglia e tabella tra gli anni: sono aggregazioni richieste. La distribuzione tra le celle è ora accanto.
- Clima mensile e radar delle criticità: aggregazioni richieste.
- Rischio, sotto-indici, verde da NDVI, versanti a sud, distanze dai corpi idrici e mobilità: sono definiti per zona.
- Albedo da tabella per classe: è una media per classe pesata sulla zona.
- SPI e SPEI: nel report sintetico hanno solo serie d'area. Con i dati reali va verificato se esiste la mappa per cella.

## Prove

- **Provato in sandbox:**
  - test sintetici nuovi: `test_report_raster.py`, aggiunto a TEST_FILES; test aggiornati in `test_mappe_esposizione.py`, `test_report_compatto.py` e `test_report_sottoindici.py`;
  - `py_compile`, controlli del notebook e reuse lint (459/459 file conformi);
  - suite completa su df1393f + questi commit: 1853 passati, 2 saltati, 2 falliti in 1 h 14 min. I due fallimenti non dipendono da questo lavoro: `test_cache_indice.py::test_parallelo_e_piu_veloce_con_latenza` è una prova di tempi (3,95 s contro 4,34 s con la macchina carica) e passa da sola; `test_config_notebook.py::test_ogni_sezione_ha_la_sua_cella_avanzate_subito_prima_della_cella_che_la_esegue` è corretto da f163009 (`edh_config.py`);
  - dopo il ribase su f163009, che cambia solo `edh_config.py` senza conflitti: `test_config*.py`, `test_cache_indice.py` e i file di prova del report e delle mappe, 151 passati e 1 saltato;
  - report sintetico reso con LibreOffice e controllato a vista;
  - compressione delle immagini del report del proprietario.
- **Non provato:**
  - Colab;
  - raster reali di Sentinel-2, Landsat, SLSTR, HER/HRWL e TINITALY in memoria nel notebook;
  - rigenerazione del report del proprietario con i suoi dati: le 263 pagine non sono state rifatte.
