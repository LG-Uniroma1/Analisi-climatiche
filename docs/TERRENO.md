# Terreno: quota, pendenza ed esposizione (TINITALY 1.1, Copernicus DEM)

Moduli: `edh_terreno.py` (dati, derivate, indicatori per zona, correzione di quota, strati), `edh_shadow.py` (ombre con terreno non piano), `edh_report_indicatori.py` (sezione del report), integrazioni in `edh_rischio_sottoindici.py`, `edh_pipeline.py`, `edh_mappe_esposizione.py`, `edh_config.py` (sezione 5b2), `edh_bibliografia.py`. Test: `test_terreno.py`.

## Dato e licenza

- Fonte principale: TINITALY 1.1 dell'INGV, modello digitale del terreno a 10 m dell'Italia, UTM 32N (EPSG:32632), licenza CC BY 4.0, [doi:10.13127/tinitaly/1.1](https://doi.org/10.13127/tinitaly/1.1), pagina [tinitaly.pi.ingv.it](https://tinitaly.pi.ingv.it/). Secondo la pagina del servizio il dato descrive «l'elevazione del terreno nudo» (DTM). Citazione richiesta: Tarquini S., Isola I., Favalli M., Battistini A., Dotta G. (2023), TINITALY, a digital elevation model of Italy with a 10 meters cell size (Version 1.1), INGV, doi:10.13127/tinitaly/1.1; Tarquini et al. (2007), doi:10.4401/ag-4424. Entrambe sono in bibliografia e nella premessa del report.
- Accesso: servizio WCS 2.0.1 `https://tinitaly.pi.ingv.it/TINItaly_1_1/wcs`, coverage `TINItaly_1_1__tinitaly_dem` (nel testo dell'incarico l'indirizzo è `http://`, che risponde con un reindirizzamento 301: si usa `https://`). Si scarica solo il ritaglio dell'area: zone più un margine pari al maggiore tra `MARGINE_RICERCA_KM` e `SHADE_MARGIN_M`, a riquadri di al massimo 2000 pixel per lato. Il mosaico intero (13 GB) non viene mai scaricato.
- Cache: GeoTIFF in `<cache>/terreno/` e, prima di ogni richiesta, ricerca di un file già in cache che contenga l'area (nessun secondo download); scadenza 365 giorni; `RISCARICA = False` di default.
- Fuori dall'Italia (area non contenuta nell'estensione del servizio, o meno del 50 % di pixel validi) o se l'INGV non risponde: Copernicus DEM su CDSE (Process API di Sentinel Hub, tipo «dem», stesse chiavi CDSE). L'istanza a 30 m (`COPERNICUS_30`) richiede la registrazione ai Copernicus Contributing Missions ([documentazione CDSE](https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/DEM.html)); se l'accesso è rifiutato (401, 402 o 403) si usa `COPERNICUS_90` (90 m) e il report lo dichiara. Il Copernicus DEM è un modello della superficie (DSM: edifici, infrastrutture e alberi inclusi), non del terreno ([pagina CDSE](https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM)); licenza gratuita per GLO-30 e GLO-90 con l'avviso «© DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved» e, per i dati modificati, «produced using Copernicus WorldDEM-30 ...»; DOI [10.5270/ESA-c5d3d65](https://doi.org/10.5270/ESA-c5d3d65).
- Senza dati (nessuna rete, niente cache, niente credenziali): indicatori n.d. (mai zero), ombre su terreno piano, il notebook prosegue.

## Indicatori per zona (descrittivi, non entrano nel rischio)

| Colonna di zona | Etichetta | Unità | Definizione |
|---|---|---|---|
| `quota_media_m` | Quota media del terreno | m | media della quota dei pixel validi della zona (n.d. sotto l'80 % di pixel validi) |
| `pendenza_media_deg` | Pendenza media del terreno | gradi | media della pendenza (metodo di Horn 1981, differenze finite 3×3) |
| `esposizione_sud_pct` | Versanti a sud e sud-ovest | % dell'area | quota di pixel con azimut della discesa tra 157,5° e 247,5° e pendenza di almeno `SOGLIA_PENDENZA_DEG` (5°) |

Per ogni indicatore: etichetta e descrizione (`edh_labels`, `edh_descrizioni`), tabella dei valori d'area (zone, minimo, mediana, media, massimo), grafico a barre per zona, mappa per zona su sfondo Esri con scala sotto la mappa (PNG separati `terreno_*.png`), strato per zona nelle mappe 7b e strati raster di quota e pendenza nelle mappe 7c.

Scelte di progetto (non da norma): soglia di 5° sotto la quale l'esposizione non è definita e la superficie non è contata come esposta; sud e sud-ovest = azimut 157,5°-247,5°. Il metodo di Horn è quello standard delle derivate da DEM ([Horn 1981](https://doi.org/10.1109/PROC.1981.11918)).

## Ombre con terreno non piano

`edh_shadow.compute_shade(..., terreno=..., fonte_terreno=...)`: l'altezza dell'ostacolo è la quota del terreno più l'altezza dell'edificio (DTM più edifici); un rilievo proietta ombra anche senza edifici. Il terreno è ricampionato sulla griglia delle ombre (interpolazione bilineare), fuori dalla griglia del terreno non ci sono ostacoli. Limiti: le ombre dei rilievi sono calcolate solo entro la lunghezza massima dell'ombra (`max_len_m`, 300 m) e il margine `SHADE_MARGIN_M`; rilievi più lontani non proiettano ombra nel calcolo. Con terreno piano (o senza `terreno`) il risultato è identico a prima (test).

Con Copernicus DEM (DSM) il terreno NON entra nelle ombre di default (`OMBRA_TERRENO_COPERNICUS = False`): sommare l'altezza degli edifici a un modello che li contiene già li conterebbe due volte. Si può forzare con `True`, a proprio rischio.

## Correzione di quota (temperatura e punto di rugiada, metodo esatto per coppia zona-cella)

Aggiornato il 10/12/2026 (decisione dell'utente): la correzione non è più un termine aggiunto a due indicatori in gradi, ma una correzione delle serie orarie di ogni coppia (zona, cella) prima di tutti gli indicatori. Il codice è in `edh_quota_serie.py` (test in `test_quota_serie.py`); la correzione separata di `heat_index_max` e `wbgt_shade_max` (`edh_terreno.prepara_correzione`, `applica_correzione`, `correzione_quota_k`) è stata rimossa perché ora è inclusa.

`QUOTA_CORREGGI_T = True` (sezione 5b2, applicata nella 6 con `correzione_quota=True`; gradiente `QUOTA_GRADIENTE_K_KM`). Si applica solo se il dataset del clima usato ha la quota reale della cella, sulla stessa griglia dei dati di temperatura: variabile statica `orog` (Climate DT, in m) oppure, se manca, geopotenziale `z` diviso per g = 9,80665 m/s² (`edh_terreno.quota_cella_clima`). Mai una quota assunta: se manca (o è tutta mancante o fuori dall'intervallo fisico da −500 a 9000 m, per esempio un geopotenziale scambiato per metri), la correzione salta con un avviso e il report lo dichiara. Salta anche se manca la quota delle zone (terreno non disponibile). Una coppia senza una delle due quote resta con il valore della cella e lo stato lo dice.

### Metodo

1. Per ogni coppia c = (zona, cella) che si intersecano: ΔT_c = −γ (z_zona − z_cella), con γ = 6,5 K/km (gradiente verticale dell'atmosfera standard ICAO/ISA, [descrizione](https://aty.sdsu.edu/explain/thermal/std_atm.html)), z_zona = quota media di zona del modello digitale del terreno, z_cella = quota reale della cella.
2. Serie orarie: t2m'(h) = t2m(h) + ΔT_c e d2m'(h) = d2m(h) + ΔT_c. Il punto di rugiada si sposta dello stesso ΔT, quindi l'umidità relativa resta circa costante (verificato su dati sintetici: la variazione è inferiore a 1 punto percentuale per |ΔT| ≤ 3 K). Vento, pressione e precipitazione non cambiano.
3. Sulle serie corrette si calcolano, anno per anno, tutti gli indicatori di `indicators_year` (soglie, gradi, heat index, WBGT, UTCI) e gli indici nuovi (ETCCDI, EHF, Lancet, aridità, Winkler, Huglin): le soglie percentili (P90 di calendario, EHF, ondate) sono ricalcolate sulla serie corretta della coppia. Gli indicatori al sole che dipendono dalla temperatura (WBGT al sole) usano la stessa correzione; la temperatura media radiante da flussi radiativi non dipende dalla quota (limite).
4. Aggregazione alle zone con i pesi d'area attuali: X_zona = Σ A_c X_c / Σ A_c sulle coppie con valore valido (stessa regola di `hazard_to_zones`). Lettura anno per anno: un solo anno in memoria, a lotti di coppie dimensionati su `memoria_quota_mb` (400 MB predefinito); con i file annuali del basso consumo si legge un anno alla volta dal disco.
5. Cache dei risultati per coppia e anno in `<cache>/quota_serie/<configurazione>/<anno>.json` (chiave: impronta dei dati della cella nell'anno e ΔT, quindi cambia se cambiano i dati, la quota, il gradiente, le soglie o UTCI). Scrittura atomica; se la cache non è scrivibile si prosegue con un avviso.

I valori per zona delle tabelle di rischio e del report (`_tabelle_clima`) usano le coppie. Le mappe per cella, il foglio Excel per anno, la tabella `res["table"]` e la validazione ERA5 restano valori della cella del modello (dichiarato nel report).

### Ordine con la correzione di bias QDM

La correzione di quota viene dopo la QDM. Motivo: la QDM (`era5_compare.qdm`) lavora per cella e riferisce i quantili alla serie ERA5 della stessa cella, la cui quota di riferimento è l'orografia ERA5. Per la QDM additiva vale QDM(x + Δ) = QDM(x) per uno spostamento uniforme Δ (verificato numericamente in `test_quota_serie`): la correzione eseguita prima verrebbe cancellata dalla mappatura dei quantili. Dopo la QDM la serie ha la distribuzione di ERA5 in quella cella e lo spostamento ΔT porta la stima alla quota della zona. La letteratura sui prodotti a griglia usa lo stesso ordine «quota poi bias» solo per armonizzare la quota fra dataset (WFDEI e WFDE5: [Weedon et al. 2014](https://doi.org/10.1002/2014WR015638), [Cucchi et al. 2020](https://doi.org/10.5194/essd-12-2097-2020)), che è una logica diversa (porta il modello alla quota del dato di riferimento, non alla quota della zona); non ho trovato un riferimento che indichi l'ordine opposto per questo caso.

### Fonti

- Gradiente verticale reale diverso dallo standard: [Minder, Mote e Lundquist 2010](https://doi.org/10.1029/2009JD013493) (Cascade Mountains: medie annue di 3,9-5,2 °C/km sul versante al vento, da 2,5-3,5 °C/km nei minimi di fine estate a 6,5-7,5 °C/km nei massimi di primavera); [Dutra et al. 2020](https://doi.org/10.1029/2019EA000984) (nell'ovest degli Stati Uniti gradiente osservato di 4,5 K/km e uso di campi di gradiente ricavati da ERA5 per la correzione di quota); [Rolland 2003](https://doi.org/10.1175/1520-0442(2003)016%3C1032:SASVOA%3E2.0.CO;2) (variazioni spaziali e stagionali dei gradienti nelle Alpi; non riletto: solo titolo verificato).
- Temperatura corretta con un gradiente e umidità relativa invariata nei prodotti a griglia: [Muñoz-Sabater et al. 2021](https://doi.org/10.5194/essd-13-4349-2021) (ERA5-Land) e [Cucchi et al. 2020](https://doi.org/10.5194/essd-12-2097-2020) (WFDE5, letto in PDF: correzione di quota con gradiente per la temperatura, umidità specifica ricalcolata a umidità relativa fissa, poi correzione dei bias).
- Estrapolazione dell'umidità con la quota: [Kunkel 1989](https://doi.org/10.1175/1520-0442(1989)002%3C0656:SPFEOH%3E2.0.CO;2) (procedure semplici per le variabili di umidità sulle montagne dell'ovest degli Stati Uniti; non riletto: solo titolo verificato) e [Feld, Cristea e Lundquist 2013](https://doi.org/10.1002/wrcr.20318) (Sierra Nevada: gli algoritmi che estrapolano il punto di rugiada da una sola misura al livello del mare hanno errori fino a 9,9 °C, e quelli che ricavano il punto di rugiada dalla temperatura hanno un errore stagionale).
- Tutti i DOI sono stati verificati su Crossref (autori, anno, titolo, rivista); le voci sono in `docs/BIBLIOGRAFIA.md` e nel registro `edh_bibliografia.py`.

### Limiti

- Gradiente standard costante (6,5 K/km): quello reale cambia con stagione, ora del giorno, esposizione e area (valori osservati più bassi in molte regioni montuose); nessun campo di gradiente (come in Dutra et al. 2020) è usato.
- Inversioni termiche e aria fredda stagnante nelle valli (notti, inverno): la quota maggiore non implica temperatura minore; il metodo non le rappresenta.
- Effetto città e isola di calore urbana: la correzione sposta la serie della cella del modello alla quota della zona ma non aggiunge né toglie l'effetto urbano, che il modello a 0,044 gradi non risolve.
- Punto di rugiada con umidità relativa circa costante: è la scelta più semplice e usata nei prodotti a griglia, ma le misure lungo i versanti mostrano gradienti del punto di rugiada diversi e variabili (Feld et al. 2013); l'errore sull'umidità e sugli indici che la usano (heat index, UTCI, WBGT) può essere di alcuni gradi in condizioni locali.
- Pressione, vento, precipitazione e radiazione non sono corretti; la temperatura media radiante da flussi radiativi non dipende dalla quota.
- La quota di zona è la media del terreno: una zona con grande dislivello ha un solo ΔT.
- La differenza fra la quota della cella e quella reale del punto dipende dall'orografia del modello (0,044 gradi): se l'orografia ERA5/Climate DT è liscia, ΔT è grande nei rilievi ripidi e la correzione va letta con prudenza.

### Costo misurato (dati sintetici)

Caso sintetico 20 zone × 50 anni orari (25 storici 1990-2014 e 25 futuri 2025-2049), griglia di 80 celle da 0,044 gradi, 4 celle per zona (80 coppie), file annuali su disco, 4 CPU, `python3 tools/bench_quota_serie.py` (ogni scenario in un processo separato; picco di RAM = massimo della memoria residente del processo, comprende circa 230 MB di librerie caricate):

| Scenario | Tempo | Picco RAM |
|---|---|---|
| Indicatori per cella senza correzione (80 celle × 50 anni), senza UTCI | 17,6 s | 386 MB |
| Correzione per coppia, cache vuota (4000 coppie-anno), senza UTCI | 31,0 s | 421 MB |
| Correzione per coppia, cache piena | 0,4 s | 261 MB |
| Come sopra, con UTCI: senza correzione / cache vuota / cache piena | 30,0 s / 45,6 s / 0,5 s | 420 / 458 / 226 MB |
| Cache vuota, `memoria_quota_mb` = 100 (lotti più piccoli) | 72,9 s | 383 MB |

Tempo per coppia e anno circa 7,8 ms senza UTCI (11 ms con UTCI); l'aggiunta della correzione al calcolo per cella costa circa il 75 % in più senza UTCI e il 50 % in più con UTCI. La stima precedente di questo documento (circa 0,1 s per coppia e anno, 200 s per l'esempio) era basata su una misura su pochi anni e su poche coppie e sovrastimava il costo: sulla misura da 50 anni il tempo per coppia e anno è molto più basso. Misura in sandbox su dati sintetici con CPU condivisa: la RAM e il tempo reali con dati EDH, ritagli grandi e Colab non sono misurati.


## Sky View Factor

Non usato. TINITALY pubblica lo SVF come immagine con contrasto modificato (clipping a 2,5σ o equalizzazione) e descrive solo il terreno, senza edifici; per l'effetto sul calore in città servirebbe lo SVF di terreno più edifici, che non è disponibile da questa fonte. Riferimento dei prodotti derivati: [Favalli e Fornaciai 2017](https://doi.org/10.1016/j.geomorph.2017.02.029).

## Provato e non provato

Provato in sandbox: servizio WCS INGV reale con piccoli ritagli (Roma, Castelli Romani: risposta in circa 3 s, cache al secondo giro); correzione di quota esatta per coppia con quota di cella sintetica (orog e geopotenziale), da capo a fondo con `run_climate` e `run_pipeline` (con e senza basso consumo) e salto con messaggio quando manca; tempo e RAM su 20 zone × 50 anni sintetici; derivate, indicatori per zona, ombre con pendio sintetico, correzione e integrazione nel rischio con dati sintetici; sezione del report, mappe e PNG; strati 7b e 7c; configurazione e notebook. Non provato: ritaglio TINITALY di aree molto grandi, Copernicus DEM su CDSE reale (credenziali), `orog` ERA5/Climate DT reale, dati EDH reali, Colab, prestazioni su ritagli molto grandi.

Limiti: TINITALY usa la sola zona UTM 32N per tutta l'Italia (lieve distorsione di scala a est, trascurabile per quota e pendenza); le derivate dipendono dalla risoluzione (10 m TINITALY, 30 o 90 m Copernicus DEM); il gradiente standard è un'approssimazione (limiti della correzione di quota sopra).
