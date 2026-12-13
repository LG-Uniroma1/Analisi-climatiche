<!-- SPDX-FileCopyrightText: 2026 Luca Gugliermetti -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Radiazione solare CAMS (sezione 5g del notebook)

Stato al 10/12/2026, ramo `sviluppo`. Moduli: `edh_cams.py` (scarico, cache, curva, confronto), `edh_radiation.py` (ganci `KD_FN` e `kd_personalizzata`), `edh_pipeline.py` (`cams=`), `edh_report_cams.py` (sezione del report). Test: `test_cams.py`, `test_report_cams.py`. Banco di prova: `tools/bench_cams.py`.

## A che cosa serve

Il modello (Climate DT) dà la radiazione globale ma non la diretta. Per Tmr, UTCI e WBGT al sole la diretta si stima oggi con la frazione diffusa di Erbs et al. (1982) (`edh_radiation.split_direct_diffuse`, geometria con offset +30 min per il Climate DT; vedere `docs/FORMULE.md`). CAMS fornisce, per un punto e per ogni ora, globale, diretta e diffusa stimate da satellite: i dati servono a due cose.

1. Curva locale kd(kt): la frazione diffusa osservata in funzione dell'indice di serenità, al posto della curva di Erbs, applicata al kt del modello (storico e futuro).
2. Validazione: confronto della radiazione globale CAMS con quella del modello nella stessa cella.

Interruttore `CAMS_SCOMPOSIZIONE` (predefinito True): se False si fa solo il confronto e si stima che cosa cambierebbe, il calcolo resta Erbs.

## Fonti verificate (10/12/2026)

| Voce | Esito | Fonte |
| --- | --- | --- |
| Dataset | CAMS solar radiation time-series, DOI 10.24381/5cab0912: GHI, BHI, DHI, BNI (Wh/m²), cielo reale e cielo sereno; passi 1 min, 15 min, 1 h, giorno, mese; CSV o netCDF | [scheda ADS](https://ads.atmosphere.copernicus.eu/datasets/cams-solar-radiation-timeseries?tab=overview) |
| Copertura temporale | da febbraio 2004 (Meteosat) e da gennaio 2016 (Himawari) fino a ieri; il futuro non c'è | scheda ADS; [documentazione dati](https://confluence.ecmwf.int/spaces/CKB/pages/266592908/CAMS+solar+radiation+time-series+data+documentation) |
| Copertura spaziale | cielo reale solo nel campo di vista di Meteosat e Himawari (Europa, Africa, Medio Oriente, Asia orientale): l'Italia è inclusa; cielo sereno globale | scheda ADS |
| Risoluzione | serie puntuale interpolata da pixel di circa 3 km al nadir, circa 4 x 5 km in Europa centrale; effetti sub-pixel discussi nella guida | [User Guide 2024](https://confluence.ecmwf.int/download/attachments/266592908/CAMS2_73_2021SC2_D3.2.1_2024_UserGuide_v1.pdf?version=1&modificationDate=1740595656584&api=v2) (§5.1) |
| Formato CSV | intestazione con `#`, colonne `Observation period;TOA;Clear sky GHI;BHI;DHI;BNI;GHI;BHI;DHI;BNI;Reliability`, periodo = intervallo di integrazione | [User Guide 2019](https://atmosphere.copernicus.eu/sites/default/files/2020-03/CAMS72_2018SC1_D72.4.3.1_2019_UserGuide_v1.1.pdf) |
| Accesso | API dell'Atmosphere Data Store con `cdsapi` 0.7.7 o successivo, chiave personale; la licenza si accetta a mano sul sito | [come usare l'API](https://ads.atmosphere.copernicus.eu/how-to-api) |
| Limiti | 100 richieste al giorno; elaborazione su richiesta; la richiesta di prova al servizio di costo ha dato costo 1 su 10000 | documentazione dati; endpoint di costo del catalogo |
| Licenza | il catalogo indica CC-BY-4.0; la licenza d'uso Copernicus chiede «Contains modified Copernicus Atmosphere Monitoring Service information [anno]» e l'avvertenza che né la Commissione né ECMWF rispondono dell'uso. Si applica l'attribuzione più completa | [Licence to use Copernicus Products](https://ecds.ecmwf.int/licences/licence-to-use-copernicus-products); [come citare CAMS](https://confluence.ecmwf.int/spaces/CKB/pages/58131166/How+to+reference+or+acknowledge+data+from+CAMS+Copernicus+Atmosphere+Monitoring+Service+in+a+publication) |

Metodi del prodotto (Heliosat-4, McClear, APOLLO_NG), tutti con DOI verificato su Crossref il 10/12/2026: [Schroedter-Homscheidt et al. 2022](https://doi.org/10.1127/metz/2022/1132), [Qu et al. 2017](https://doi.org/10.1127/metz/2016/0781), [Gschwind et al. 2019](https://doi.org/10.1127/metz/2019/0946), [Lefèvre et al. 2013](https://doi.org/10.5194/amt-6-2403-2013). Predittori della frazione diretta: [Gueymard e Ruiz-Arias 2016](https://doi.org/10.1016/j.solener.2015.10.010).

## Come ottenere la chiave ADS (13/12/2026)

Lo stesso testo è nel manuale utente, paragrafo 2.1.1, e in `docs/MANUALE_NOTEBOOK.md`, dove ci sono anche le altre chiavi. Le pagine sono quelle ufficiali, controllate il 13/12/2026.

**ADS_API_KEY** (Atmosphere Data Store, radiazione CAMS)

1. Registrarsi all'account ECMWF su <https://ads.atmosphere.copernicus.eu>.
2. Copiare la chiave dalla pagina del profilo, <https://ads.atmosphere.copernicus.eu/profile>, oppure da <https://ads.atmosphere.copernicus.eu/how-to-api>.
3. Accettare una sola volta la licenza in fondo alla scheda Download di <https://ads.atmosphere.copernicus.eu/datasets/cams-solar-radiation-timeseries?tab=download>: senza questa accettazione le richieste falliscono.
4. Creare il Secret di Colab ADS_API_KEY con la sola chiave, senza la riga url.

Se la licenza non è stata accettata la richiesta è rifiutata: il messaggio di errore del servizio cita la licenza o i termini d'uso e il notebook rimanda alla pagina del dataset.

## Come funziona

- Chiave: Secret di Colab `ADS_API_KEY` (mai stampata né nei messaggi di errore). Senza chiave la sezione 5g salta con un messaggio e la scomposizione resta Erbs (stessa logica di Sentinel).
- Punti: al massimo `CAMS_MAX_PUNTI` (4) punti rappresentativi delle zone, scelti per distanza reciproca (almeno 5 km, circa un pixel). Una richiesta per punto sull'intero periodo.
- Periodo: `CAMS_PERIODO` o, se `None`, la finestra storica del clima tagliata alla copertura CAMS (se restano almeno 5 anni), altrimenti gli ultimi 10 anni conclusi.
- Cache: `cache_dir/servizi/cams/cams_<lat>_<lon>_<inizio>_<fine>_1hour_observed_cloud.csv`, senza scadenza; `RISCARICA=False` significa nessun secondo download. Errori di rete o di servizio non bloccano la pipeline: stato `errore`, Erbs.
- Curva: kt = GHI/TOA e kd = DHI/GHI sulle ore con TOA ≥ 100 W/m²; mediana di kd per classi di kt di 0,05 con almeno 30 ore; interpolazione lineare. Una sola curva, con tutti i punti insieme.
- Applicazione: il kt del modello passa per la curva; stessa curva per storico, futuro e correzione di quota, così la differenza futuro − storico non contiene un artefatto del metodo.
- Confronto: globale CAMS contro globale del modello nella cella più vicina, in forma climatologica (media per mese e ora UTC, radiazione giornaliera media per mese, quantili), con bias, RMSE e correlazione. Non è appaiato ora per ora perché la simulazione storica del Climate DT è libera, senza corrispondenza con il tempo reale ([preprint](https://egusphere.copernicus.org/preprints/2026/egusphere-2026-3364/egusphere-2026-3364.pdf)). La correlazione sulla climatologia mese × ora è dominata dal ciclo solare e il report lo dichiara. Un confronto sincrono sarebbe possibile solo con ERA5 (non cablato).

## Il futuro: decisione

CAMS non copre il futuro. Scelta: stessa curva kd(kt) per storico e futuro, non la frazione diretta climatologica per mese e ora. Motivo: la frazione climatologica ignora la nuvolosità che il modello simula in ogni ora e farebbe sparire dal futuro proprio il segnale che si vuole misurare; la relazione kd–kt, invece, lega la frazione diffusa alla serenità della singola ora, e per questo è trasferibile. Resta l'assunzione di stabilità della relazione (aerosol e nubi cambiano): non è verificabile e il report la dichiara. Letteratura sui predittori: Gueymard e Ruiz-Arias 2016 (modelli di separazione validati su dati di 1 minuto in tutto il mondo; la variabilità e la radiazione di cielo sereno migliorano la stima rispetto alla sola kt).

## Effetto osservato nei test sintetici

Con una curva più diffusa a cielo sereno e meno diffusa a cielo velato rispetto a Erbs, il segno di ΔBNI e di ΔTmr non è univoco (nella Tmr la diffusa pesa 0,5, la diretta fp · BNI). Il report mostra l'effetto per punto, storico e futuro: è un risultato che dipende dai dati reali.

## Prestazioni (caso sintetico, sandbox, 10/12/2026)

`python3 tools/bench_cams.py`: 4 punti × 10 anni orari (87 648 ore per punto), griglia del modello 8 × 8 celle.

```
Caso sintetico: 4 punti x 10 anni orari (87648 ore per punto), griglia del modello 8 x 8 celle
fase                                   secondi    picco RAM (MB)
avvio                                     0.00               179
scrittura CSV (banco)                     0.00               226
lettura CSV                               1.02               343
curva kd(kt)                              0.04               343
confronto climatologico                   0.10               458
scomposizione con Erbs                    0.72               817
scomposizione con la curva CAMS           0.44               817
```

La RAM della scomposizione cresce con celle × ore (nessun dask nel banco di prova); la pipeline reale lavora per anno. Nel caso reale si aggiunge l'attesa del servizio ADS (elaborazione su richiesta, non misurabile qui).

## Provato e non provato

Provato in sandbox (dati sintetici, risposte simulate, nessuna rete nei test): formato della richiesta, validata con l'endpoint di costo non autenticato del catalogo (risposta 200); lettura del CSV nel formato della documentazione; cache e assenza di un secondo download; archivio zip; messaggi senza chiave e con errori; curva; confronto; integrazione in pipeline, notebook e report; test `test_cams.py` e `test_report_cams.py`.

Non provato: nessuna richiesta reale di dati. L'endpoint di esecuzione senza chiave risponde 401 e non esiste un accesso anonimo, quindi il CSV reale, i tempi di elaborazione del servizio, i limiti di quota in uso e i valori reali di curva e confronto non sono verificati; il formato del CSV è letto dalle guide ufficiali. Prima prova da fare in Colab: una zona, un solo punto, periodo di un anno.

## Limiti

Pixel di circa 4-5 km (non coglie effetti sub-pixel); pochi punti per molte zone; aerosol del Climate DT (climatologia) diverso da quello di CAMS; curva di sola kt, senza predittore di variabilità; futuro non coperto; confronto solo climatologico; orografia non considerata.
