<!-- SPDX-FileCopyrightText: 2026 Luca Gugliermetti -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->

# SAL 13/12/2026: SPI, SPEI e FWI canadese

Ramo `sviluppo`, partenza da `8b84159`. Compito del proprietario (13/12/2026): nuovi indici SPI e SPEI a 1, 3, 6 e 12 mesi e FWI canadese, integrati nel registro, nelle etichette, nella 7b, nell'Excel, nelle schede del report e nelle formule. Formule e scelte: `docs/FORMULE.md`, 11.3.

## Cosa è stato fatto
- `edh_siccita.py`: SPI ([McKee et al. 1993](https://climate.colostate.edu/pdfs/relationshipofdroughtfrequency.pdf)) con gamma a massa in zero e stima di Thom 1958; SPEI ([Vicente-Serrano et al. 2010](https://doi.org/10.1175/2009JCLI2909.1)) con log-logistica a momenti pesati in probabilità non distorti ([Beguería et al. 2014](https://doi.org/10.1002/joc.3887)). Per ogni finestra n (1, 3, 6, 12) due indicatori annuali: minimo e numero di mesi con indice ≤ -1 (16 indicatori).
- `edh_fwi.py`: FWI di [Van Wagner 1987](https://cfs.nrcan.gc.ca/publications?id=19927) con le equazioni di [NOR-X-424](https://cfs.nrcan.gc.ca/publications?id=36461); otto indicatori annuali (FFMC, DMC, DC, ISI, BUI, FWI massimi; giorni con FWI ≥ 21,3 e ≥ 38,0, classi [EFFIS](https://forest-fire.emergency.copernicus.eu/about-effis/technical-background/fire-danger-forecast)).
- Integrazione: `edh_indici_nuovi` (famiglia `siccita` giornaliera e famiglia `fwi` oraria), registro degli indici (24 voci, `docs/REGISTRO_INDICI.md`), etichette, descrizioni, tre famiglie nella 7b, schede e formule del report, bibliografia, test nella sezione 14 del notebook (`test_siccita.py`, `test_fwi.py`).

## Scelte di progetto
- ET0: Hargreaves-Samani (già presente; servono solo Tmax, Tmin e latitudine). La Penman-Monteith FAO-56 non è implementata: richiede radiazione, umidità e vento, che non sono sempre disponibili alla stessa risoluzione; Beguería et al. 2014 mostrano che la scelta di ET0 può cambiare lo SPEI.
- Parametri della distribuzione stimati per ogni mese del calendario sul periodo di base (ultimi 30 anni dello storico) e applicati anche al futuro: il futuro è letto con la distribuzione del passato. Sotto i 10 anni di riferimento nessun valore, sotto i 30 avviso (`siccita_avviso`). Con le finestre brevi della pipeline le code estreme sono poco affidabili.
- Ripiego sulla logistica generalizzata quando l'asimmetria L del mese è nulla o negativa (frequente con 20-40 anni): non è nell'articolo del SPEI. Le frazioni di adattamenti con ripiego e di adattamenti falliti sono in `siccita_ripiego_glo` e `siccita_fit_falliti`. Da confermare con il proprietario o con un esperto.
- FWI: mezzogiorno locale dai dati orari (T, UR, vento a 10 m, pioggia delle 24 ore); stagione dal 1 marzo al 31 ottobre, avvio ogni anno con FFMC 85, DMC 6, DC 15, nessuna ricarica invernale del DC; fattori di durata del giorno standard (circa 46° N). Anno NaN se manca un giorno della stagione. Il vento del modello a 10 m non è quello standard di stazione (ipotesi).

## Che cosa è provato in sandbox
- FWI: tabella 7 di NOR-X-424 riprodotta a un decimale per FFMC, DMC, DC, ISI, BUI e FWI; confronto con `cffwis_indices` di xclim (differenza sotto 4e-4).
- SPI: confronto con xclim (differenza massima circa 0,11, media sotto 0,03, correlazione sopra 0,9995); SPEI: recupero di parametri noti e confronto con xclim (metodi di stima diversi, differenze maggiori nelle code).
- Test unitari e di integrazione (registro, etichette, 7b, Excel, report, notebook).

## Che cosa non è provato
- Dati EDH reali (valori e plausibilità su Roma o altre aree), esecuzione in Colab.
- Penman-Monteith (non implementata); validità dello SPEI con finestre sotto 30 anni e del ripiego sulla logistica generalizzata.
- FWI con il vento a 10 m del modello al posto del vento di stazione; zone con neve o stagione secca fuori dal 1 marzo-31 ottobre.

## Rischio: proposta, non attivata
SPI, SPEI e FWI non entrano nel rischio. Proposta da discutere con il proprietario:
1. Sotto-indice di siccità (`siccita` in `edh_rischio_sottoindici.py`, oggi con `cdd_dry`, `prcptot_etccdi`, `aridity_index`, `cwb`): aggiungere `SPEI12_mesi_secchi` o `SPEI12_min` come indicatore del deficit idrico cumulato, con peso e intervallo da decidere.
2. Nuovo pericolo a parte «Incendi» con `FWI_giorni_alto` e `FWI_max`, come per precipitazioni, siccità e vento (non nel rischio complessivo).
Servono soglie e pesi motivati e una taratura con dati reali; il codice di `edh_rischio_sottoindici.py` non è stato toccato.

Nota 13/12/2026 (successiva): la proposta è stata approvata dal proprietario e attivata, vedi `docs/SAL_2026-12-13_rischio_incendi_siccita.md`.

## Altri documenti del lotto
- Manuale utente, paragrafo 2.1.1 «Come ottenere le chiavi» (EDH_TOKEN, CDSE_CLIENT_ID e CDSE_CLIENT_SECRET, CLMS_SERVICE_KEY, ADS_API_KEY, GH_TOKEN), con lo stesso testo in `docs/MANUALE_NOTEBOOK.md` e per la chiave ADS in `docs/CAMS.md`; riga «licenza non accettata» nella tabella dei problemi. Le pagine ufficiali sono state controllate il 13/12/2026; la procedura non è stata eseguita con account reali.
- `docs/PROPOSTA_APPLICATIVO_GRADIO.md` (solo analisi) e relativi rimandi in `docs/STATO_AVANZAMENTO.md`, `docs/PIANO_MAPPE_E_INDICI.md` e nel manuale.
