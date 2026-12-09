# SAL del 09/12/2026: modulo Sentinel (ramo `sviluppo`)

Punto di partenza: `c3ecd13` (= `main`). Nessun push su `main`, nessun force push. Rischio di default invariato: ogni uso nel modello è opt-in.

## Commit
Sei commit, uno per cambiamento logico (vedi `git log c3ecd13..sviluppo`).

## Che cosa c'è
- Copertura arborea (`edh_autodata`): anni 2018 in poi con errore chiaro fuori intervallo, ripetizioni su 429/5xx con `Retry-After`, cache illeggibile con un solo riscarico, scrittura atomica, ripiego dichiarato sull'anno precedente se l'anno richiesto non ha pixel validi, conteggio di richieste e PU.
- NDVI estivo Sentinel-2 L2A (maschera SCL, mediana su `SENTINEL_ANNI`), media per zona; affianca la copertura arborea nel sotto-indice descrittivo «suolo e verde».
- LST diurna Landsat 8-9 (B10, emissività da NDVI, metodo Sobrino/NDVI-threshold) e notturna Sentinel-3 SLSTR; anomalia (SUHI) rispetto alla media d'area pesata per superficie.
- Uso nel modello, tutto spento di default: modulatore del pericolo (`LST_MODULA_PERICOLO`, peso 0,10, scala 3 K), verde da NDVI in V (`NDVI_PESO_IN_V`), metodo di pesi `lst_riferimento`, correlazioni LST con verde, impermeabilizzazione e sotto-indici.
- Report: sezione «Osservazioni satellitari» con mappe su Esri e valori d'area; mappa 7b con strati per zona; cella 5e e parametri nel notebook; etichette italiane (anche nell'Excel).
- Quote: Statistical API, cache indipendente con `RISCARICA = False`, tetto `SENTINEL_PU_MAX`, 90 % delle quote mensili, 250 richieste al minuto, registro mensile persistente; richieste e PU stimate in `performance.json` (voce `sentinel`).

## Suite
Suite completa su copia pulita del commit: 952 passati, 3 saltati (come prima). py_compile, notebook (57 celle, id unici, nessun output, nbformat valido) e controllo segreti ed e-mail: esito positivo.

## Non provato
Chiamate reali a Copernicus Data Space (nessuna credenziale in sandbox); spesa reale di PU e intestazione `x-processingunits-spent`; `orbitDirection = ASCENDING` come passaggio notturno di SLSTR (protetto dal flag giorno per pixel); bit BAYES e CONFIDENCE su dati reali; disponibilità reale di scene; Colab; dati EDH reali. Pesi e scala del modulatore sono ipotesi non calibrate.

## Scelte aperte per il proprietario
1. Peso 0,10 e scala 3 K del modulatore LST (spento).
2. Peso 0,30 del verde da NDVI nel sotto-indice descrittivo «suolo e verde» (cambia solo quel sotto-indice, non il rischio) e `NDVI_PESO_IN_V` (0 = spento).
3. Classi SCL valide (2, 4, 5, 7) e soglia del 50 % di pixel validi.
4. `lst_riferimento`: rischio di circolarità con verde e impermeabilizzazione.
5. Nelle tabelle d'area degli indicatori per zona la colonna «Celle» diventa «Zone».
6. Albedo: non inclusa (punto futuro).
