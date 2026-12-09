# SAL 09/12/2026 - valutazione riassuntiva, limiti dell'approccio, emissività LST

## Fatto

- Emissività LST (Sobrino et al. 2004, RSE 90, 434-440, doi 10.1016/j.rse.2004.02.003): NDVIs = 0,2, NDVIv = 0,5, εs = 0,97, εv = 0,99, miscela ε = εv·Pv + εs·(1 - Pv) + dε con dε = (1 - εs)(1 - Pv)·F·εv e F = 0,55 (≈ 0,004·Pv + 0,986, eq. 13). Aggiornati evalscript Landsat, `emissivita`, `docs/SENTINEL.md`, `docs/FORMULE.md`, report (formule e limiti), bibliografia (Sobrino et al. 2004 e 2008). Tolta la dicitura «scelta di progetto» per NDVIv e C (C è sostituita da F). Valori a mano nei test: NDVI 0,15 / 0,4 / 0,7 danno ε = 0,970 / 0,988 / 0,990.
- Opzione avanzata `SOGLIE_NDVI_DA_ISTOGRAMMA = False` (Sobrino et al. 2008, IEEE TGRS 46(2), 316-327, doi 10.1109/TGRS.2007.904834): con `True` NDVIs e NDVIv sono i percentili 5 e 95 dell'NDVI estivo di zona della stessa esecuzione (approssimazione dichiarata dell'istogramma dei pixel). La LST diurna con soglie diverse ha una cache propria.
- Cache: la versione della chiave della sola LST diurna passa a 2, perché le serie salvate con l'emissività precedente non sono più valide; NDVI e LST notturna restano in cache. La prima esecuzione con RUN_SENTINEL richiede di nuovo la LST diurna.
- Il verde da NDVI [%] conserva le soglie 0,2 e 0,8 del progetto (scelta di progetto dichiarata), distinte da quelle dell'emissività.
- Limiti dell'approccio (`edh_report_limiti.py`): screening, risoluzione e cella del centroide, bias del modello rispetto a ERA5 (numeri dal rapporto di validazione se presente, altrimenti il riferimento su Roma di circa +0,8 °C dichiarato come comunicato dal proprietario e non rilevato), soglie fisse sensibili al bias, QDM opzionale, LST diversa dalla temperatura dell'aria, OSM incompleto, proxy ISPRA, pesi preimpostati, scala oltre la saturazione, soglie NDVI per superfici non urbane.
- Valutazione riassuntiva (`edh_report_riepilogo.py`), subito dopo il cappello normativo: testo generato dai dati (variazioni storico-futuro, indicatori oltre il range, zone più esposte, mobilità e Sentinel se presenti), tabella semaforo zona per sotto-indice (soglie assolute verde ≤ 0,4, giallo ≤ 0,6, rosso ≤ 1 e classi oltre 1; per E e V soglie relative ai terzili tra le zone, dichiarate), tre parametri più critici per zona e radar storico/futuro (PNG in `report_png`). Soglie 0,4 / 0,6 e colori = scelte di progetto.

## Provato e non provato

- Provato in sandbox: test sintetici (`test_sentinel.py`, `test_report_limiti.py`, `test_report_riepilogo.py`), suite completa.
- Non provato: esecuzione reale su CDSE (rete e credenziali), Colab, dati EDH reali, rapporto di validazione ERA5 reale (nel repo non ce n'è uno).
