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

## Correzione della temperatura per quota (spenta di default)

`QUOTA_CORREGGI_T = False`. Se attiva (sezione 5b2, applicata nella 6d): ΔT = −γ (z_zona − z_cella), con γ = `QUOTA_GRADIENTE_K_KM` = 6,5 K/km (gradiente verticale dell'atmosfera standard ICAO/ISA, [descrizione](https://aty.sdsu.edu/explain/thermal/std_atm.html)) e z_cella = quota media della cella del clima (variabile `orog` di ERA5/CMIP6, media pesata per area delle celle che intersecano la zona). La correzione si somma solo agli indicatori in gradi (`heat_index_max`, `wbgt_shade_max`); gli indicatori a soglia (giorni sopra una soglia) non sono corretti, perché richiederebbero di correggere le serie giornaliere di cella prima del calcolo: dichiarato in `risk.attrs["correzione_quota"]` e nel report. Senza l'opzione, i risultati sono identici a prima (test).

Esempio con quote reali TINITALY (ritaglio dell'INGV) e quota di cella assunta di 150 m (non letta da ERA5, non disponibile in sandbox): zona di 1 km a Roma centro, quota media 25,9 m, ΔT = +0,81 K; zona di 1 km a Rocca di Papa, quota media 613 m, ΔT = −3,01 K (un indice di calore massimo di 41 °C diventerebbe 38 °C). Su 10 estati sintetiche di Tmax (media 31 °C, deviazione 3,5 °C) i giorni a Tmax ≥ 30 °C passerebbero da 54,8 a 62,7 (Roma) e a 24,6 (Rocca di Papa) se le serie giornaliere fossero corrette: effetto che il calcolo sugli indicatori già aggregati non applica.

## Sky View Factor

Non usato. TINITALY pubblica lo SVF come immagine con contrasto modificato (clipping a 2,5σ o equalizzazione) e descrive solo il terreno, senza edifici; per l'effetto sul calore in città servirebbe lo SVF di terreno più edifici, che non è disponibile da questa fonte. Riferimento dei prodotti derivati: [Favalli e Fornaciai 2017](https://doi.org/10.1016/j.geomorph.2017.02.029).

## Provato e non provato

Provato in sandbox: servizio WCS INGV reale con piccoli ritagli (Roma, Castelli Romani: risposta in circa 3 s, cache al secondo giro); derivate, indicatori per zona, ombre con pendio sintetico, correzione e integrazione nel rischio con dati sintetici; sezione del report, mappe e PNG; strati 7b e 7c; configurazione e notebook. Non provato: ritaglio TINITALY di aree molto grandi, Copernicus DEM su CDSE reale (credenziali), `orog` ERA5/CMIP6 reale, dati EDH reali, Colab.

Limiti: TINITALY usa la sola zona UTM 32N per tutta l'Italia (lieve distorsione di scala a est, trascurabile per quota e pendenza); le derivate dipendono dalla risoluzione (10 m TINITALY, 30 o 90 m Copernicus DEM); il gradiente standard è un'approssimazione (aria libera, senza inversioni, brezze e pendii).
