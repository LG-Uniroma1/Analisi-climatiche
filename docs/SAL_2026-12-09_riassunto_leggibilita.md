# SAL 09/12/2026 - leggibilita della valutazione riassuntiva

Ramo `sviluppo`. Provato solo con dati sintetici e con il report sintetico (`tools/report_sintetico.py`), non in Colab.

## Che cosa e stato fatto

- Radar: gli assi hanno nomi brevi in italiano («Caldo diurno», «Caldo notturno», «Precipitazioni», «Siccità», «Vento», «Esposizione», «Vulnerabilità») a capo, al posto dei numeri; la scala parte da 1,25 per avere il cerchio del limite alto del range (punteggio 1, tratteggiato) dentro l'asse e quindi visibile; nota sotto la figura aggiornata.
- Titoli («Semaforo...», «Tre parametri piu critici...», «Sotto-indici per zona...») uniti alla tabella o alla figura che segue (keep with next) e staccati da quella sopra; note sotto le tabelle con spazio sopra; margini interni delle celle e intestazioni su sfondo chiaro.
- Contrasto: il colore del testo nelle celle del semaforo e dei parametri critici e scelto tra nero e bianco con il contrasto WCAG maggiore (minimo 4,5:1 verificato dal test su tutti i colori) ed e sempre esplicito, perche il colore automatico poteva diventare bianco su sfondi medi.
- Unita dell'EHF: «degC2» e mostrata come «°C²» nel report (`edh_report.ud`) e nella scheda `indicatori/indici_nuovi.md`; il codice dell'unita nei dati resta `degC2`.
- Soglie: la legenda dichiara la corrispondenza tra colori del semaforo e classi del modello usate nel testo (verde = molto basso e basso fino a 0,4, giallo = medio fino a 0,6, rosso = alto e molto alto fino a 1); un test confronta `livello_assoluto` con `edh_scala_pericolo.classifica` su una griglia di valori, compresi i limiti.
