<!-- SPDX-FileCopyrightText: 2026 Luca Gugliermetti -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Indagine: albedo ed emissività per classe di superficie

Data: 10/12/2026. Solo indagine: nessun codice è stato scritto o modificato per questa parte. I numeri di sensibilità sono calcolati con le funzioni attuali del progetto su un caso di prova (sintetico); le fonti sono pagine raggiunte il 10/12/2026. Dove una fonte è secondaria lo si dice.

## Sintesi e raccomandazione

La tabella per classe di superficie è fattibile con dati aperti e già vicini all'infrastruttura del progetto (ESA WorldCover a 10 m, HRL Imperviousness già usato, quote Sentinel Hub già in uso). Il valore scientifico è alto per la Tmr al sole: nel modello attuale 0,1 di albedo del suolo valgono circa 4 K di Tmr con cielo sereno a mezzogiorno. Proprio per questo i valori per classe sono ipotesi con un intervallo largo (±0,05 e oltre) e non vanno applicati di nascosto.

Raccomandazione:
1. **Fase 1: FATTA il 12/12/2026 (vedi l'ultima nota in fondo, `docs/SAL_2026-12-12_tabella_superfici.md`).** Testo originale: tabella per classe come ipotesi dichiarate (basso, centrale, alto con fonte), frazioni di classe per zona da WorldCover e imperviousness, albedo di zona usata solo per la parte riflessa della Tmr, interruttore spento di default, con la Tmr del modello come riferimento e la banda basso-alto nel report. Costo stimato 4-6 giorni.
2. Fase 2 (facoltativa): albedo misurata da Sentinel-2 (coefficienti di Bonafoni e Sekertekin) come controllo della tabella per zona, con lo stesso meccanismo delle statistiche per zona di Sentinel. Costo stimato 3-4 giorni più quota Processing Units.
3. Non fare ora: tabella per materiale (tetti, asfalto, colori), classi LCZ, emissività per la Tmr.

Decisioni da chiedere al proprietario in fondo al documento.

## Che cosa fa oggi il codice

| Elemento | Dove | Valore attuale |
| --- | --- | --- |
| Radiazione riflessa dal suolo nella Tmr | `edh_radiation.radiation_fields` e `mean_radiant_temperature` | `refl` = SW giù − SW netta del modello (albedo implicita della cella, circa 5 km); se manca, 0,2 · GHI |
| Assorbimento di onda corta e emissività della persona | `mean_radiant_temperature` | `alpha_k` = 0,7 e `eps_p` = 0,97 |
| Onda lunga verso l'alto | `radiation_fields` | `lu` da flussi netti del modello; altrimenti ε_p σ T_skt⁴ |
| Emissività nella LST | `edh_sentinel.py` (soglie), `edh_sentinel_analisi.py` | NDVI < 0,2 suolo, NDVI > 0,5 vegetazione, ε 0,97 e 0,99, mista tra le due (Sobrino et al. 2004); dichiarata nel report come approssimazione per il tessuto urbano |
| Ombre e SVF | `edh_shadow.py` | geometria; nessuna albedo di pareti o di suolo |

Il modello non ha riflessione tra pareti, né albedo o emissività per materiale. Il Climate DT fornisce già un'albedo di cella media: la tabella la sostituirebbe, a scala di zona.

## Classi disponibili

| Fonte | Classi e risoluzione | Pro | Contro | Fonte |
| --- | --- | --- | --- | --- |
| ESA WorldCover 2021 v200 | 11 classi, 10 m, accuratezza globale 76,7 %, Europa 77,9 %; Built-up 65,9 % (utente) e 73,2 % (produttore) | aperto, 10 m, gratuito, una sola classe edificato | una sola classe di edificato (niente tetti, strade, tessuto denso o rado); accuratezza moderata sul costruito | [manuale d'uso](https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/docs/WorldCover_PUM_V2.0.pdf), [rapporto di validazione](https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/docs/WorldCover_PVR_V2.0.pdf) |
| CORINE Land Cover 2018 | 44 classi, unità minima 25 ha, raster 100 m | classi di uso del suolo, serie storica | troppo grossolano per zone piccole | [linee guida](https://land.copernicus.eu/en/technical-library/clc-2018-technical-guidelines/@@download/file) |
| Urban Atlas 2018 | 27 classi, unità minima 0,25 ha in aree urbane, tessuto urbano diviso per grado di sigillatura (continuo oltre 80 %, denso 50-80 %, medio 30-50 %, basso 10-30 %, molto basso sotto 10 %), strade e ferrovie | classi urbane utili (industriale, strade, verde urbano) | solo aree urbane funzionali (FUA), non tutta Italia | [PUM](https://library.land.copernicus.eu/products/Urban_Atlas_Land_Cover-Land_Use_and_Street_Tree_Layer_2012_and_2018_PUM_v6.html) |
| HRL Imperviousness | grado di sigillatura 0-100 %, 10 m (2018) | già nel progetto; frazione impermeabile per zona | non distingue edifici e strade né i materiali | già citata nei documenti del progetto |
| NDVI Sentinel-2 | continuo, 10 m | già nel progetto (Statistical API); frazione di verde | non distingue il costruito | `docs/SENTINEL.md` |
| Classi LCZ (Stewart e Oke) | 10 classi costruite e 7 naturali, con intervalli di albedo | tabella pronta e citabile | servirebbe una mappa LCZ (esistono mappe globali, non verificate qui) o una classificazione propria | [Stewart e Oke 2012](https://journals.ametsoc.org/view/journals/bams/93/12/bams-d-11-00019.1.xml) |

Scelta consigliata: WorldCover per le frazioni di classe e HRL Imperviousness per scomporre il costruito in impermeabile e permeabile. Urban Atlas solo come opzione dove esiste. Le classi LCZ come lettura qualitativa, non come base.

## Valori con fonte

Per ogni classe si propone un intervallo (basso, alto) e un centro dichiarato come scelta di progetto. Tutti i valori sono ipotesi: derivano da letteratura su materiali o su zone tipiche, non da misure sull'area.

| Classe (WorldCover) | Albedo, intervallo | Fonte e nota | Emissività | Fonte e nota |
| --- | --- | --- | --- | --- |
| Tree cover | 0,10-0,20 (alberi fitti); 0,15-0,25 (alberi radi) | LCZ A e B in [Stewart e Oke 2012, tabella 4](https://is.muni.cz/el/sci/podzim2014/Z7000/um/51517398/local_climate_zones.pdf) (copia universitaria) | 0,97-0,985 | vegetazione piena 0,985 nel metodo di [Sobrino et al. 2008](https://www2.umbc.edu/rssipl/people/aplaza/Papers/Journals/2008.TGARS.LandSurface.pdf); limite basso 0,97 assunto (non verificato per le chiome) |
| Shrubland | 0,15-0,30 | LCZ C, Stewart e Oke 2012 | 0,96-0,98 | stessa famiglia vegetazione (assunta) |
| Grassland e cropland | 0,15-0,25 (LCZ D); erba 0,26 in Oke | LCZ D; [Oke 1987 in Maynooth](https://mural.maynoothuniversity.ie/id/eprint/5602/1/RF_energy.pdf) per l'erba | 0,95-0,98 | erba 0,95 in Oke (stessa fonte); estremo alto assunto |
| Built-up | 0,10-0,27, media 0,15 (aree urbane); per materiale: asfalto 0,05-0,20, calcestruzzo 0,10-0,35, mattone 0,20-0,40, tegole 0,10-0,35 | [rapporto LBL con i dati di Oke 1983](https://www.osti.gov/servlets/purl/10172670); tabella di Oke 1987 in [Maynooth](https://mural.maynoothuniversity.ie/id/eprint/5602/1/RF_energy.pdf); per le classi urbane LCZ 1-10: 0,10-0,35 ([Stewart e Oke 2012](https://is.muni.cz/el/sci/podzim2014/Z7000/um/51517398/local_climate_zones.pdf)) | 0,90-0,95 per i materiali comuni (asfalto 0,95; mattone 0,90-0,92; calcestruzzo 0,71-0,94 secondo la fonte) | Oke 1987 (Maynooth) e LBL; la forte dispersione del calcestruzzo mostra che il valore dipende dall'intervallo spettrale e dalla fonte |
| Bare / sparse vegetation | 0,15-0,35 | LCZ E (roccia nuda o pavimentato 0,15-0,30) e F (suolo nudo o sabbia 0,20-0,35) | 0,90-0,97 | Oke e ASTER (vedi sotto); dipende dal suolo |
| Permanent water | 0,02-0,10 | LCZ G, Stewart e Oke 2012 | 0,95-0,99 | non verificato su una fonte: valore da confermare |
| Snow and ice, mangroves, moss | non rilevanti in Italia a bassa quota, da non tabulare | | | |

Misure su materiali urbani (secondarie, solo per l'ordine di grandezza): in una tabella di misure su 15 materiali (Data in Brief 2026, ambiente urbano tropicale, quindi non trasferibile all'Italia) l'asfalto ha media 0,111 e intervallo 0,016-0,252, il calcestruzzo 0,218 (0,089-0,403), le tegole 0,344 (0,112-0,675) ([Data in Brief]((https://pmc.ncbi.nlm.nih.gov/articles/PMC13315441/table/tbl0002/)). L'intervallo entro una stessa classe di materiale è più largo della differenza tra classi.

Impianto per la modellazione della Tmr: il manuale SOLWEIG di UMEP usa come valori predefiniti albedo 0,20 ed emissività 0,90 per le pareti, albedo 0,15 ed emissività 0,95 per il suolo, e ammette uno schema per classi di copertura del suolo con file proprio ([UMEP, manuale SOLWEIG](https://umep-docs.readthedocs.io/en/latest/OtherManuals/SOLWEIG.html)). Il progetto usa 0,2 · GHI di riserva, vicino a questi valori.

Aggregazione per zona: l'albedo di zona è la media pesata sulle frazioni di classe, α_zona = Σ f_c α_c, e l'emissività si media nello stesso modo (approssimazione: la media radiativa vera dipende anche dalla temperatura delle classi).

### Emissività: ASTER e ECOSTRESS

La libreria spettrale ASTER v2.0 ([Baldridge et al. 2009](https://speclib.jpl.nasa.gov/downloads/2009-Baldridge.pdf), DOI 10.1016/j.rse.2008.11.007) è confluita nella ECOSTRESS spectral library (Meerdink et al. 2019, Remote Sensing of Environment 230, 111196). L'emissività si ricava con la legge di Kirchhoff ε = 1 − R dalla riflettanza emisferica. Per le classi servirebbe mediare gli spettri di asfalto, calcestruzzo, tegole e suoli sulla banda termica di Landsat 8-9 (circa 10,6-11,2 µm): lavoro di elaborazione (1-2 giorni), non una tabella già pronta. Non ho verificato qui i valori per banda.

Per la vegetazione il progetto usa già il metodo di Sobrino: soglie NDVI 0,2 e 0,5 e emissività della vegetazione 0,985 secondo le citazioni consultate ([Sobrino et al. 2008](https://www2.umbc.edu/rssipl/people/aplaza/Papers/Journals/2008.TGARS.LandSurface.pdf)); il metodo non vale per acqua, neve e rocce, e per il costruito è un'approssimazione.

## Albedo misurata: alternativa alla tabella

| Metodo | Risoluzione | Note | Fonte |
| --- | --- | --- | --- |
| Sentinel-2 a banda larga, coefficienti di Bonafoni e Sekertekin 2020 | 10 m | combinazione lineare delle bande B2, B3, B4, B8, B11, B12; RMSE circa 0,02 su stazioni SURFRAD e in un test urbano a Perugia; migliore di Landsat 8 in ambiente eterogeneo | [Bonafoni e Sekertekin 2020](https://research.unipg.it/handle/11391/1476851), DOI 10.1109/LGRS.2020.2967085 |
| Sentinel-2 con i coefficienti di Liang 2001 (nati per Landsat TM/ETM+, applicati a Sentinel-2 da altri) | 10-20 m | albedo = 0,356 B2 + 0,130 B4 + 0,373 B8 + 0,085 B11 + 0,072 B12 − 0,0018, usata in lavori di terzi; per Sentinel-2 meglio i coefficienti di Bonafoni | [Liang 2001](https://misr.jpl.nasa.gov/media/documents/ShunlinLiang2000-RSE.pdf) (coefficienti per Landsat) |
| MODIS MCD43A3 | 500 m, giornaliero (su 16 giorni di dati), albedo di cielo nero (a mezzogiorno solare) e di cielo bianco, a banda larga | confronto con l'albedo implicita del Climate DT (cella 5 km) più che dati di zona | [guida utente](https://www.umb.edu/spectralmass/modis-user-guide-v006-and-v0061/mcd43a3-albedo-product/), [catalogo](https://www.earthdata.nasa.gov/data/catalog/lpcloud-mcd43a3-061) |

Limiti dell'albedo da Sentinel-2 (da letteratura e da fisica, non misurati qui): un lavoro recente osserva che a 10 m l'albedo di Sentinel-2 sovrastima i tetti scuri e sottostima quelli chiari per la scala dei pixel ([Nature Communications 2026](https://www.nature.com/articles/s41467-026-73436-y), anche [arXiv](https://arxiv.org/html/2509.25096v1)); le riprese sono a cielo sereno, in tarda mattinata e con angolo di vista quasi al nadir, quindi non sono albedo di cielo bianco né a mezzogiorno solare; le ombre di edifici e alberi abbassano il valore dei pixel. Poiché la formula è lineare, la media di zona dell'albedo si ottiene dalle medie di zona delle bande (le stesse statistiche per zona di Sentinel Hub già usate per l'NDVI), senza scaricare i pixel.

## Dove entra nel modello e con che peso

Sensibilità calcolata con `mean_radiant_temperature` su un'ora di prova (luglio, circa 41,9° N, GHI 900 W/m², kt 0,78, aria a 32 °C, onda lunga giù 380 W/m², temperatura al suolo 45 °C):

| Albedo del suolo | Tmr al sole (°C) | Differenza dal valore 0,15 |
| --- | --- | --- |
| 0,05 | 45,8 | −4,3 K |
| 0,10 | 48,0 | −2,1 K |
| 0,15 | 50,1 | 0 |
| 0,20 | 52,2 | +2,1 K |
| 0,30 | 56,3 | +6,2 K |

Circa 4 K ogni 0,1 di albedo a cielo sereno a mezzogiorno. La stessa prova per l'emissività del suolo (onda lunga verso l'alto da ε σ T⁴ con temperatura fissa) dà circa +1,1 K ogni 0,03 di emissività (0,90: 52,9 °C; 0,99: 56,2 °C).

Conseguenze:
- Tmr (UTCI, WBGT al sole e indicatori derivati): è il punto in cui l'albedo pesa di più. Il valore di zona sostituirebbe o riscalerebbe `refl` (albedo implicita del modello × GHI).
- Emissività per la Tmr: effetto minore e incoerente se la temperatura superficiale resta quella del modello; a più alta albedo dovrebbe corrispondere una superficie più fredda (compensazione), che il progetto non calcola. Per questo non va usata da sola per la Tmr.
- LST: l'emissività da NDVI per il costruito è la scelta di Sobrino per superfici non urbane (0,97 sotto NDVI 0,2). Con emissività più bassa per asfalto e tetti, a 310 K un errore di 0,02 corrisponde a circa 1,5 K (stima con l'approssimazione di Wien, calcolo mio): su zone costruite la LST attuale è probabilmente sottostimata di circa 1 K. Si può correggere con la tabella nelle classi di costruito (WorldCover + imperviousness), senza toccare la parte vegetata.
- Ombre e SVF (`edh_shadow.py`): nessuna albedo oggi. Una tabella per pareti (albedo 0,20 in SOLWEIG) permetterebbe la radiazione riflessa dalle pareti, ma è un'estensione del modello dell'ombra, non della tabella.
- Differenza futuro − storico: l'albedo è la stessa nei due periodi, quindi cambia soprattutto il livello assoluto, poco il delta. La tabella non rappresenta cambiamenti futuri di uso del suolo.

## Incertezze e limiti

- Variabilità entro classe maggiore di quella tra classi (asfalto 0,016-0,252 nelle misure citate); i valori di tabella sono ipotesi e vanno presentati con la banda.
- Una sola classe di costruito in WorldCover: niente differenze tra tetti chiari e scuri, tra asfalto vecchio e nuovo, tra strade e piazze; HRL Imperviousness distingue solo il grado di sigillatura.
- WorldCover ha accuratezza di circa 66-73 % sul costruito; il rumore di classificazione si somma all'ipotesi di tabella.
- Albedo e emissività dipendono dalla lunghezza d'onda: i valori per materiali citati sono a banda larga e da fonti storiche, con grandi differenze tra fonti (calcestruzzo 0,71-0,94).
- Il modello Tmr è a persona in campo aperto, senza canyon: l'albedo del suolo vale al massimo per la parte di vista del suolo; con SVF e pareti l'effetto cambierebbe.
- Coerenza energetica: albedo e emissività senza una temperatura superficiale coerente.
- Il modello ha già un'albedo implicita di cella (`refl`/`ghi`): prima di sostituirla conviene confrontarla con la tabella, cella per cella; è una verifica a costo quasi nullo con i dati EDH reali, non provata qui.

## Costo di sviluppo (stime)

| Fase | Contenuto | Giorni (stima) |
| --- | --- | --- |
| 1 | `edh_superfici.py` (tabella basso-centrale-alto con fonte), frazioni di classe per zona da WorldCover (scarico del ritaglio, cache) e imperviousness, albedo di zona, aggancio a `mean_radiant_temperature` (parametro e interruttore spento), sezione 5h del notebook, sezione del report con tabella, banda e confronto con l'albedo del modello, test sintetici, documentazione | 4-6 |
| 2 | albedo da Sentinel-2 con le statistiche per zona (6 bande), maschere SCL, confronto con la tabella, quota Processing Units | 3-4 |
| 3 | albedo implicita del Climate DT e confronto con MODIS MCD43A3 (accesso Earthdata) | circa 3, bassa priorità |
| 4 | emissività per il costruito nella LST dalla tabella o dalla libreria spettrale integrata sulla banda del sensore | 1-2 |

Le stime non includono la prova in Colab con dati reali.

## Proposta da sottoporre al proprietario

Raccomandazione: fare la Fase 1 con interruttore spento di default e la Fase 4 solo per il costruito nella LST; valutare la Fase 2 dopo aver visto la Fase 1. Non rendere la tabella un valore predefinito finché non è confrontata con l'albedo implicita del modello e, per qualche zona, con quella misurata da Sentinel-2.

Decisioni richieste:
1. La tabella deve restare una sensibilità dichiarata (consigliato) o diventare il valore predefinito della Tmr?
2. Fonte delle classi: solo WorldCover più imperviousness (consigliato), oppure anche Urban Atlas dove esiste?
3. Emissività per la LST nel costruito: sì o no (si cambia la LST attuale di circa 1 K nelle zone dense)?
4. Valori centrali: usare il centro di ogni intervallo o i valori di UMEP e di Oke elencati sopra (suolo 0,15, pareti 0,20)?
5. Albedo misurata da Sentinel-2 (Fase 2) come controllo, con costo in Processing Units: sì o no?

## Non verificato

- Valori spettrali di emissività da ASTER e ECOSTRESS integrati sulla banda del sensore.
- Disponibilità di WorldCover tramite Sentinel Hub su CDSE (alternativa: tessere COG sul bucket S3 pubblico di WorldCover, non verificata qui).
- Sensibilità calcolata solo su un'ora sintetica; non su dati EDH reali.
- Coefficienti numerici di Bonafoni e Sekertekin non letti: da copiare dal testo dell'articolo prima dell'uso.

## Nota del 12/12/2026: albedo da Sentinel-2 realizzata (Fase 2) e proposta per l'emissività

### Albedo da Sentinel-2
La Fase 2 è realizzata, con `ALBEDO_FONTE = "sentinel2"` come predefinito: albedo misurata al posto della tabella per classe (decisione del proprietario, perché l'errore è minore: RMSE circa 0,02 contro la variabilità entro classe, vedi sopra). Dettagli in `docs/FORMULE.md` (16.1), `docs/SENTINEL.md` e `docs/SAL_2026-12-12_albedo_sentinel2.md`. La tabella per classe WorldCover non è stata implementata. Non provata con dati Sentinel-2 reali.

### Emissività del costruito per la LST Landsat: proposta, NON implementata
Richiesta: per i pixel impermeabili un valore da letteratura, con intervallo, pesato con la frazione impermeabile `f_imp`: `ε = f_imp · ε_imp + (1 − f_imp) · ε_Sobrino` al posto dello 0,97 di Sobrino. Valori proposti (banda 10 di Landsat 8-9, 10,6-11,19 µm):

| Grandezza | Valore proposto | Intervallo | Fonte |
| --- | --- | --- | --- |
| `ε_imp` (costruito, banda 10 Landsat) | 0,964 | 0,956-0,972 (± 1 deviazione standard della classe) | classe «Urban and Built-up» derivata dalla libreria spettrale ASTER: 0,960 ± 0,008 su 10,25-10,95 µm e 0,969 ± 0,006 su 10,95-11,65 µm, riportate in [Wiley, 2024 (mappatura LST da GOES-R)](https://onlinelibrary.wiley.com/doi/10.1029/2024JH000464); media pesata sull'intervallo 10,6-11,19 µm (0,35 µm a 0,960 e 0,24 µm a 0,969) |
| Controllo indipendente | 0,966-0,970 | | classi «urban and built-up» (verde e secca) del canale 31 di MODIS (10,78-11,28 µm) nella [tabella di Snyder, Wan et al.](https://modis.gsfc.nasa.gov/MODIS/LAND/REPORTS/wan.1997.4.pdf) (Snyder et al. 1998, [doi 10.1080/014311698214497](https://doi.org/10.1080/014311698214497)) |
| Intervallo della banda | 10,6-11,19 µm | | [descrizione della banda 10 di TIRS](https://iamdonovan.github.io/teaching/egm703/practicals/week1.html) (da confermare sulla pagina USGS) |

Effetto stimato: con `ΔT ≈ (λ T² / c₂) · Δε/ε` (λ = 10,9 µm, T = 305 K, c₂ = 14 388 µm K) uno scarto di 0,006 su 0,97 (da 0,970 a 0,964) vale circa 0,4 K di LST per f_imp = 1; zone con f_imp = 0,6 circa 0,25 K. È molto meno del «circa 1 K» scritto sopra per i valori broadband (0,90-0,95) di Oke, che non sono valori della banda 10.

Non verificato: gli spettri ASTER/ECOSTRESS per singolo materiale (asfalto, calcestruzzo, tegole) non sono stati integrati sulla banda 10; il valore sopra è quello della classe «costruito» delle librerie, che mescola i materiali. I valori broadband 0,90-0,95 (Oke 1987) e 0,71-0,94 (calcestruzzo) restano quelli dell'indagine e non vanno usati per la banda 10. La frazione impermeabile `f_imp` non è nella richiesta Process API della LST: servirebbe in input per zona, dal rilevatore di impermeabilizzazione già nelle zone (`impermeabilizzazione_pct`) o per pixel (WorldCover o HRL Imperviousness), scelta da fare. Nessuna modifica al codice finché il proprietario non conferma valori e metodo.

### Emissività nella Tmr
Nella Tmr l'emissività del suolo è `lu` (radiazione a onde lunghe emessa) dal modello; `eps_p` = 0,97 è l'emissività della persona. Il valore 0,95 citato per il suolo è quello di SOLWEIG/UMEP, non quello del codice (`edh_radiation.mean_radiant_temperature`). Resta invariato.

## Nota del 12/12/2026 (sera): emissività del costruito realizzata con ESA WorldCover per pixel
Decisione del proprietario: la proposta della nota precedente è realizzata con `EMISSIVITA_COSTRUITO = "worldcover"` (predefinito; `"sobrino"` = comportamento precedente). `ε = f_imp · 0,964 + (1 − f_imp) · ε_Sobrino` per pixel Landsat di 30 m, con `f_imp` = quota di pixel WorldCover 2021 (v200, 10 m) di classe 50 «Built-up» nel pixel (aggregazione 3 x 3 allineata ai bordi del pixel Landsat). Dettagli e formule: `docs/FORMULE.md` 16.2; riepilogo: `docs/SAL_2026-12-12_emissivita_worldcover.md`.
- **Accesso scelto.** I tasselli COG pubblici ESA (`https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/`), senza credenziali. L'alternativa Sentinel Hub (collezione BYOC `0b940c63-45dd-4e6b-8019-c3660b81b884`, [catalogo](https://collections.sentinel-hub.com/worldcover/)) è sul servizio Sentinel Hub di Planet, non su `sh.dataspace.copernicus.eu` usato dal codice, e su Copernicus Data Space WorldCover è solo in federazione openEO/Terrascope ([pagina CDSE](https://dataspace.copernicus.eu/federated-data-sets-WorldCoverWorldCereal)): entrambe richiederebbero nuove credenziali.
- **Controllo indipendente del valore 0,964.** ASTER GEDv3, classe urbana in banda larga 0,969 (0,966 tropicale, 0,969 temperato; [pubblicazione RSE 2021](https://tc25.github.io/Papers/RSE_2021.pdf)); MODIS banda 31 urbano 0,966-0,970 (Snyder et al. 1998). Coerenti con 0,956-0,972, leggermente più alti: il valore 0,964 è prudente verso l'alto della LST.
- **Provato in sandbox.** Lettura a finestra di un tassello reale su Roma (circa 1,8 s per 360 x 480 pixel), tassello assente sul mare (404); il resto con tasselli e risposte simulate. Non provato: Process API e Landsat reali con la seconda banda, Colab.

## Nota del 12/12/2026 (notte): la quota costruita diventa una catena di fonti
Decisione del proprietario: la sola fonte WorldCover per `f_imp` è sostituita da una catena, `EMISSIVITA_COSTRUITO = "auto"` (predefinito; `"clms"`, `"ispra"`, `"worldcover"` forzano una fonte, `"nessuno"` = Sobrino, `"sobrino"` sinonimo). Ordine: (1) Copernicus HRL Imperviousness Density 2024, 10 m, `f = IMD / 100` ([prodotto](https://land.copernicus.eu/en/products/high-resolution-layer-imperviousness/imperviousness-density-2024), [catalogo EEA](https://sdi.eea.europa.eu/catalogue/srv/api/records/f0bcb6f0-d775-4218-bec1-13adea01ff8f?language=all), maggio 2026) con l'accesso CLMS della sezione 5; (2) consumo di suolo ISPRA/SNPA 2024, solo Italia, raster già in cache, costruito = consumo permanente (codici 1 e 2; [definizioni ISPRA](https://www.isprambiente.gov.it/it/attivita/suolo-e-territorio/suolo/il-consumo-di-suolo/definizioni)); (3) WorldCover 2021 come ripiego finale e fuori dall'Italia. La nota precedente resta valida per il valore 0,964, per l'accesso ai tasselli WorldCover e per l'esclusione della LST notturna; la formula non cambia. Dettagli in `docs/FORMULE.md` 16.2 e `docs/SAL_2026-12-12_catena_fonti_emissivita.md`.

## Nota del 12/12/2026 (tarda notte): Fase 1 realizzata, tabella per classe di superficie

La Fase 1 è realizzata (approvata dal proprietario) nel modulo `edh_superfici.py`, con `ALBEDO_FONTE = "tabella"` (nuovo valore) e il parametro `ALBEDO_TABELLA_FILE` (file CSV o JSON dell'utente che sostituisce le classi predefinite). Il predefinito resta `"sentinel2"`; la tabella fa da ripiego dichiarato per le zone senza Sentinel-2, prima del modello. Riepilogo, valori finali e fonti: `docs/SAL_2026-12-12_tabella_superfici.md`; formule: `docs/FORMULE.md` 16.3.

- **Sei classi.** alberi (WorldCover 10), arbusti (20), prato e coltivo (30, 40 e 90 zone umide erbacee: assegnazione di progetto), costruito (50), suolo nudo (60), acqua (80). Neve e ghiaccio (70), mangrovie (95) e muschi e licheni (100) non sono tabulati: i loro pixel non entrano nella media e sono segnalati se superano il 5 % della zona.
- **Valori dell'indagine controllati.** Le albedo (LCZ A-G di Stewart e Oke 2012, tabella 4; rapporto LBL con dati Martien 1989; Oke 1987 via Maynooth; UMEP/SOLWEIG) sono state rilette alle fonti il 12/12/2026 e coincidono con l'indagine. Le emissività NON sono quelle dell'indagine: gli intervalli «assunti» (0,97-0,985 alberi; 0,96-0,98 arbusti; 0,95-0,98 prato; 0,90-0,97 suolo nudo; 0,95-0,99 acqua, quest'ultimo segnato «non verificato») sono sostituiti da valori letti per intero nella tabella 1 di Wan 1997 / Snyder et al. 1998 (MODIS banda 31, 10,78-11,28 µm, ε ± rms): acqua 0,992 ± 0,0049, quindi 0,987-0,997 (prima «non verificato», ora verificata sulla fonte). Per il costruito resta 0,964 (0,956-0,972), valore di progetto della LST, non modificato.
- **Centri.** Scelte di progetto dichiarate: punto medio dell'intervallo, tranne il costruito (0,15 = media pubblicata del rapporto LBL).
- **Costruito non scomposto con la frazione impermeabile della catena.** Scelta motivata: WorldCover (classe 50), CLMS Imperviousness Density e consumo di suolo ISPRA sono prodotti con definizioni diverse (la IMD conta anche strade e piazzali fuori dal «Built-up»); la tabella ha un solo valore di albedo per il costruito, quindi una scomposizione non avrebbe valori distinti da assegnare alle due parti; usare due fonti per la stessa superficie la conterebbe due volte. La `f_imp` della catena e l'emissività media dei pixel della LST sono riportate come colonne di controllo nel report, non entrano nella media.
- **Emissività per classe: informativa.** Compare nel report; non entra nella LST (formula con 0,964 invariata) né da sola nella Tmr, per le ragioni della nota «Emissività nella Tmr».
- **Opzione proposta, NON attivata.** Un parametro `EMISSIVITA_CLASSI = "tabella"` che usi l'emissività per classe di zona al posto di quella di Sobrino per i pixel non costruiti nella correzione della LST (stessa formula di correzione della temperatura di brillanza, `edh_emissivita.correggi_lst`), con effetto stimato di 0,1-0,5 K sulla LST per scarti di 0,003-0,01 su ε. Non attivata perché le corrispondenze tra classi MODIS e WorldCover per arbusti, prato e coltivo e suolo nudo sono ipotesi e perché MODIS banda 31 non è la banda 10 di Landsat. Per la Tmr non si propone nulla: l'emissività del suolo da sola, senza una LST coerente, darebbe un effetto incoerente.
- **Ancora non verificato.** Valori sulle zone reali (il ritaglio WorldCover reale è stato letto solo su Roma, nessuna zona reale con la tabella), Colab, l'associazione delle classi WorldCover alle LCZ e alle classi IGBP, l'integrazione degli spettri ASTER/ECOSTRESS per materiale e il coefficiente di Sobrino 2008 (letto solo come richiamo nel metodo NDVI del progetto). Sentinel-2 reale non provato.

## Nota del 13/12/2026: l'emissività per classe è attiva di base

Il proprietario ha approvato l'opzione proposta il 12/12/2026 (nota «tarda notte»). Dal 13/12/2026 `EMISSIVITA_CLASSI = "tabella"` è il predefinito: nella LST diurna Landsat la parte non costruita del pixel usa le emissività per classe (banda 31 di MODIS) al posto di quella di Sobrino; `"nessuna"` torna a Sobrino. La formula del costruito (0,964, catena delle fonti) non cambia. Le corrispondenze IGBP-WorldCover e la banda 31 al posto della banda 10 di Landsat restano ipotesi, dichiarate nel report e nel manifest. Dettagli: `docs/FORMULE.md` 16.4 e `docs/SAL_2026-12-13_emissivita_classi.md`. Per la Tmr non cambia nulla.
