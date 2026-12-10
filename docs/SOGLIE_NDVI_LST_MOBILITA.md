# Soglie NDVI del verde, modulatore LST, peso della mobilità

Data: 10/12/2026. Ramo `sviluppo`. Le fonti sono state verificate (DOI risolti con Crossref, schede degli editori). Nulla è provato su dati reali. Applicata solo la correzione delle citazioni nel punto 1; i punti 2 e 3 sono proposte non applicate, a decisione del proprietario.

## 1. Soglie NDVI del verde (0,2 e 0,8): confermate

Formula in uso: verde [%] = 100 · clip((NDVI − 0,2) / 0,6, 0, 1)² (`edh_sentinel.verde_da_ndvi`).

| Fonte | DOI | Che cosa dice | Valore |
|---|---|---|---|
| Carlson e Ripley 1997, Remote Sens. Environ. 62(3):241-252 | 10.1016/S0034-4257(97)00104-1 | Forma Fr = N*², N* = (NDVI − NDVI0)/(NDVIs − NDVI0); NDVIs dipende dalla scena (circa 0,05 sotto il massimo dell'immagine). Non dà 0,2 e 0,8 globali | forma quadratica; estremi scena-specifici |
| Montandon e Small 2008, Remote Sens. Environ. 112(4):1835-1845 | 10.1016/j.rse.2007.09.007 | NDVI medio del suolo 0,2 (σ 0,1, 2906 campioni); assumere un valore vicino a 0 sovrastima la frazione di verde | NDVI0 = 0,2 supportato |
| Gutman e Ignatov 1998, Int. J. Remote Sens. 19(8):1533-1543 | 10.1080/014311698215333 | NDVI0 = 0,04 e NDVI∞ = 0,52 su AVHRR globale a scala chilometrica | non trasferibile a Sentinel-2 a 10 m |
| Zeng et al. 2000, J. Appl. Meteorol. 39(6):826-839 | 10.1175/1520-0450(2000)039<0826:DAEOGK>2.0.CO;2 | NDVI a copertura piena per classe di uso del suolo da percentile del massimo annuo | valori urbani non verificati (tabella non letta) |
| Sobrino et al. 2004, Remote Sens. Environ. 90:434-440 | 10.1016/j.rse.2004.02.003 | NDVIs 0,2 e NDVIv 0,5 per l'emissività | altro scopo, già nel progetto |
| Sobrino et al. 2008, IEEE TGRS 46(2):316-327 | 10.1109/TGRS.2007.904834 | Soglie da istogramma della scena | opzione `SOGLIE_NDVI_DA_ISTOGRAMMA` |
| Studi urbani su Sentinel-2 (Aryal et al. 2022, Land 11(3):351; atti GeoInfo 2025) | 10.3390/land11030351 | Vegetazione piena raramente oltre 0,8; circa 0,2 su costruito e suolo nudo | 0,2 e 0,8 plausibili (fonti secondarie) |

Conclusione: 0,2 è ben supportato; 0,8 è una scelta di progetto plausibile per L2A a 10 m, non fissata dalla letteratura (NDVI∞ dipende dalla scena). Nota: `verde_da_ndvi` si applica alla media zonale dell'NDVI e non pixel per pixel; la funzione è non lineare, quindi può esserci un bias. Alternativa non applicata: NDVI∞ come percentile della scena (Zeng, Carlson e Ripley).

## 2. Modulatore LST (peso 0,10, scala 3 K): rimosso dal rischio il 10/12/2026

Decisione del proprietario: modulatore rimosso (`modula_H`, `LST_MODULA_PERICOLO`, `LST_PESO_MODULATORE`, `LST_SCALA_SUHI_K`) e metodo dei pesi `lst_riferimento` rimosso (circolare: verde e impermeabilizzazione guidano sia V sia la LST). LST e SUHI restano indicatori descrittivi con mappe, valori e correlazioni diagnostiche. Il testo seguente è l'istruttoria.

Modulatore (rimosso): H' = clip[H · (1 + 0,10 · clip(SUHI / 3 K, −1, 1)), 0, c], era spento di default: il rischio predefinito non cambia con la rimozione.

| Fonte | DOI | Evidenza | Implicazione |
|---|---|---|---|
| Voogt e Oke 2003, Remote Sens. Environ. 86(3):370-384 | 10.1016/S0034-4257(03)00079-8 | Le relazioni tra temperatura di superficie e dell'aria restano empiriche, nessuna relazione generale semplice; forte anisotropia | LST diurna ≠ temperatura dell'aria |
| Zhang et al. 2026, Nat. Commun. | 10.1038/s41467-026-73716-7 | La temperatura di superficie sovrastima grandezza e variabilità intra-urbana; r con la temperatura dell'aria 0,51 ± 0,28 | stessa conclusione |
| Naserikia et al. 2024, Environ. Res. Lett. | 10.1088/1748-9326/ad8be4 | La distribuzione intra-urbana della LST non è allineata con la temperatura dell'aria; le medie di città sì (55 città) | uso a scala di quartiere debole |
| Peng et al. 2012, Environ. Sci. Technol. 46(2):696-703 | 10.1021/es2030438 | SUHII diurno annuo medio 1,5 ± 1,2 K, notturno 1,1 ± 0,5 K su 419 città | 3 K ≈ +1,25 σ: ordine di grandezza plausibile, non calibrato |
| Cheng et al. 2021, Sci. Total Environ. (rassegna) e framework 2026 (10.1016/j.scs.2026.107535) | | LST è l'indicatore più usato nei rischi da caldo (circa 50 % di 26 lavori), come strato di pericolo con pesi uguali o da esperti | nessun coefficiente standard |

Proposta: rimuovere il modulatore dal rischio e mantenere LST e SUHI come indicatori descrittivi; se si vuole conservarlo, usarlo solo come ritocco ≤ 0,05 sulla LST notturna (correlazione con la temperatura dell'aria molto più alta di notte). Motivi: doppio conteggio con V (impermeabilizzazione e verde sono già in V); nessuna fonte fornisce 0,10 né 3 K.

## 3. Peso della mobilità: E = 0,05 applicato il 10/12/2026 (V invariato a 0,10)

Proposta accolta dal proprietario. L'istruttoria seguente resta come motivazione.

Oggi `MOBILITA_PESO_E = 0,10` (circa 9,1 % di E) e `MOBILITA_PESO_V = 0,10` (circa 9,1 % di V). Proposta: V invariato a 0,10 (capacità di adattamento: accesso al trasporto pubblico) ed E ridotto a 0,05 (circa 4,8 %), alternativa E = 0. Motivi: strade e sosta sono proxy della superficie impermeabile già contata in V (correlazione residua dichiarata in `docs/MOBILITA.md`); dati OSM di completezza variabile (la sosta è un minimo noto); nessuna evidenza che la densità stradale aggiunga esposizione al caldo oltre densità abitativa e funzioni sensibili; coerenza con i pesi preimpostati, dove i correttivi pesano meno dei pilastri. I pesi interni della mobilità restano invariati.
