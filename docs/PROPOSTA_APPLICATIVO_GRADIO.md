<!-- SPDX-FileCopyrightText: 2026 Luca Gugliermetti -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Sviluppo futuro: applicativo guidato con Gradio

Data: 13/12/2026. Stato: analisi, nessun codice. Inserito tra gli sviluppi futuri su richiesta del proprietario.

## Obiettivo

Una guida a passi (interfaccia Gradio) per usare il programma senza agire sulle celle del notebook: scelta dell'area, dei periodi, dei moduli e dei pesi, esecuzione con avanzamento e scaricamento dei risultati. Il notebook resta lo strumento completo; la guida è un modo alternativo di usarlo.

## Situazione di partenza

- Il programma coincide oggi con il notebook `pipeline_unica_edh.ipynb`: 81 celle (50 di codice) e 158 parametri `#@param` (conteggio del 13/12/2026 su `sviluppo` 8b84159; erano 157 su 9fc54b5, prima dell'emissività per classe).
- `edh_pipeline.run_pipeline` copre il nucleo climatico; Sentinel, CAMS, mappe 7b e 7c, report ed esportazioni dipendono dall'ordine delle celle.

## Che cosa serve

1. Modulo unico di esecuzione (per esempio `edh_esecuzione.run_completo(config)`): ripete in Python l'ordine delle celle, con fasi nominate, cache e ripieghi invariati. È il prerequisito ed è utile anche senza Gradio (notebook più corto, pipeline completa provabile in sandbox).
2. Schema unico dei parametri: nome, tipo, valore predefinito, intervallo, spiegazione in italiano, Base o Avanzate. Dallo stesso schema derivano il modulo di Colab e la guida, senza due elenchi da allineare.
3. Interfaccia a passi:
   - Area: coordinate, indirizzo, caricamento di uno ZIP con gpkg, geojson o shp (come `edh_caricamento`), anteprima su mappa. Disegno libero sulla mappa da verificare: [gradio_folium](https://pypi.org/project/gradio-folium/) mostra mappe folium, non è verificato che restituisca a Python i poligoni disegnati.
   - Periodi e scenario.
   - Moduli facoltativi con lo stato delle chiavi (presente o assente, mai il valore).
   - Pesi e layout del report (compatto o completo).
   - Esecuzione con avanzamento per fase.
   - Risultati: report, manifest, performance, PNG delle mappe, mappe 7b e 7c in una cornice.
4. Dove gira: dentro Colab, con lo stesso ambiente, gli stessi Secret e la stessa cache. In Colab Gradio crea un link pubblico che scade dopo 72 ore ([corso Hugging Face](https://huggingface.co/docs/course/chapter9/4)): va protetto con utente e password. Hosting permanente (per esempio Hugging Face Spaces) sconsigliato per ora: credenziali su un server di terzi, RAM e durata delle esecuzioni con i dati EDH.
5. Un'esecuzione alla volta (coda con concorrenza 1), per la RAM.
6. Test sullo schema e sul modulo di esecuzione, prova dell'interfaccia in un browser in sandbox, capitolo del manuale e SAL.

## Limiti

- L'esecuzione resta lunga e legata alla sessione Colab: se Colab si disconnette la guida si ferma; la cache permette di riprendere senza secondi download.
- Le mappe interattive restano HTML in una cornice; l'interfaccia non sostituisce la lettura del report.

## Proposta di lavoro

- Lotto 1: modulo di esecuzione e schema dei parametri, senza cambiare i risultati, verificato con la suite esistente.
- Lotto 2: interfaccia Gradio in Colab.
- Da avviare dopo il lotto degli indici (SPI/SPEI, FWI, BIO1-19, De Martonne, Lang, Emberger, indici mensili), che modifica anche il notebook.

## Decisioni aperte

- Guida solo dentro Colab, o anche altrove.
- Disegno dell'area sulla mappa necessario, o bastano coordinate, indirizzo e file.
