# SAL 09/12/2026: legende, proporzioni e testi delle figure del report

Ramo `sviluppo_figure` (da `sviluppo`). Incarico: coerenza di legende e contenuti di tutte le mappe del report Word, proporzioni per A4 verticale, eliminazione dei testi sovrapposti, controlli automatici.

## Nuovo modulo `edh_figure`

- `imposta_a4(doc)`: pagina A4 verticale; `area_utile_cm(doc)` legge margini e dimensioni dal docx.
- `inserisci(doc, png)`: immagine a larghezza utile, rapporto d'aspetto conservato (altezza limitata all'area utile).
- `Impaginazione`: figura di mappa con larghezza pari alla larghezza utile, estensione sul bbox dell'area con margine (`estensione`), legenda in una fascia dedicata sotto la mappa (colorbar orizzontale per variabili numeriche, legenda a classi per variabili categoriali), piede con attribuzione Esri e note a capo.
- `scala_differenza`: scala divergente solo se i valori attraversano lo zero, altrimenti sequenziale sul range reale.
- `stile_grafico`, `dirada_tick`, `a_capo`: font minimo 8 pt alla stampa, titoli e etichette lunghe a capo, legenda fuori dall'asse, diradamento dei tick finche le etichette si sovrappongono.
- `salva`: PNG con metadati (`edh_figura`: titolo, unita, range della colorbar, classi, valori); `controlla_testi`: bounding box di tutti i testi con il renderer, errore se testi distinti si sovrappongono o escono dalla figura.

## Incoerenze trovate e corrette

1. Pagina US Letter invece di A4: ora A4 verticale.
2. Immagini inserite a 11-16 cm da figure di 6,5-15 pollici: font stampati di 4-6 pt. Ora larghezza utile (16,6 cm), aspetto conservato, font >= 8 pt.
3. Mappe delle differenze con scala simmetrica RdBu_r anche con differenze tutte positive; estensione limitata alla griglia (zone tagliate); PNG dell'export riusato senza maschera mentre la tabella usa la maschera. Ora scala sul range reale, estensione con margine, riuso solo se numero di celle e titolo coincidono con la scheda.
4. `edh_report.delta_map_png` usava YlOrRd per le differenze.
5. Colorbar inserita sopra i dati (nascondeva la zona Z4 nella mappa del rischio); titoli tecnici («Rischio (R_storico)»); estensione senza margine.
6. Legende UNEP e Winkler con classi assenti dai dati; etichette d'asse minuscole; attribuzioni sovrapposte; font piccoli. Ora legenda solo con le classi presenti.
7. PNG di esposizione: pannelli non uniformi, titolo tagliato, attribuzioni sovrapposte, parole spezzate («Impermeabilizzazi one»), tick di longitudine sovrapposti.
8. Inquadramento: attribuzione sovrapposta alla barra di scala, testo Esri duplicato, legenda dentro la mappa.
9. Sotto-indici: tabella «Valori d'area» tutta «n.d.» (statistiche calcolate su stringhe formattate); mappe descrittive senza tabella (aggiunta in 12.4).
10. Mappe Sentinel: attribuzione fuori dalla figura, colorbar dentro la mappa.
11. Serie annuali, ciclo mensile, classifica: font piccoli, legenda dentro l'asse o fuori dalla figura, etichette y lunghe fuori dalla figura.
12. Etichette automatiche di geopandas in inglese («Geodetic latitude [degree]»).
13. `edh_plain` non idempotente: a ogni salvataggio le etichette si annidavano («... (SDII)» ripetuto) fino a uscire dalla figura; traduceva anche «GIS User Community» nell'attribuzione Esri. Ora idempotente e l'attribuzione resta intatta.
14. Titolo della mappa riusata dall'export diverso dal titolo della scheda (es. TXx): ora riuso solo se il titolo coincide.
15. Didascalie delle mappe con i valori mostrati (min, mediana, media, max) uguali a quelli della tabella della stessa scheda.

## Test

- `test_figure.py` (17 test unitari): area utile, inserimento, scala, a capo, diradamento, controllo dei testi, idempotenza di `edh_plain`.
- `test_figure_report.py` (11 test): genera il report su dati sintetici (sfondo Esri simulato, ganci del notebook attivi) e per ogni figura controlla assenza di sovrapposizioni, metadati, A4, larghezza <= larghezza utile, aspetto, font >= 8 pt stampati, altezza uniforme dei grafici, colorbar che contiene i valori della tabella, didascalia coerente con la tabella, titolo e unita coerenti con l'indicatore, legende a classi solo con classi presenti, attribuzione Esri non tradotta.
- `tools/report_sintetico.py`: genera il report di prova (`python tools/report_sintetico.py DIR [--no-rete] [--ganci] [--dpi=N]`).

## Provato e non provato

- Provato in sandbox: suite completa, report sintetico renderizzato in PDF con LibreOffice e ispezionato pagina per pagina (inquadramento, differenze, serie, ciclo mensile, UNEP, esposizione, NDVI, rischio, sotto-indici), sfondo Esri reale scaricato.
- Non provato: Microsoft Word (solo LibreOffice), dati EDH reali, Colab, grafici CMCC (`edh_cmcc`, non presenti nel report sintetico).
- Osservato e non cambiato: intestazione TX10p dopo `edh_plain` ripete «giorni freddi»; nella tabella temporale la riga «Differenza» e la differenza delle statistiche (puo avere Min > Max); il titolo della serie riusata dall'export usa il nome del catalogo, non quello della scheda.
