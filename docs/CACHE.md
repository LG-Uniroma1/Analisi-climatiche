# Cache e download (Blocco 2)

Requisito del proprietario: non riscaricare se non e necessario. Questo documento descrive l'indice di cache per anno, la cache dei servizi esterni, i download paralleli, i sotto-tempi di `performance.json` e le misure su un banco sintetico. Tutto e provato solo con dati sintetici e latenza simulata; non in Colab e non con dati Earth Data Hub reali.

## Indice di cache EDH (`edh_cache_indice.py`, `edh_cache.extract`)

- Con `edh_cache.apply()` (come nel notebook) la richiesta di un'area (poligoni) non guarda piu una cartella con chiave, ma un manifest `indice_cache.json` nella cartella di cache. Ogni file annuale `.nc` e descritto da: esperimento (historical, SSP3-7.0, ERA5), griglia (fine ~0,044 gradi per timeseries e maps, standard ~0,35, era5), anno, intervallo di date, variabili, copertura spaziale (celle e passo), byte, data e origine (`nuovo` o `legacy`).
- Un anno e coperto variabile per variabile, anche da file diversi, se esiste un file che contiene il periodo e un'area che contiene quella richiesta (anche piu grande: si ritaglia, con la stessa regola di `select_region`, intervallo [minimo - passo, massimo + passo]). Finestra, `BUFFER_KM`, `PAD_CELLS`, ordine delle variabili e variabili in meno non cambiano nulla.
- Si scaricano solo anni, variabili e area che mancano. Prima di partire ogni estrazione stampa `[cache] ... da cache: N anni, da scaricare: M anni`; `edh_cache.piano()` fa lo stesso senza scaricare.
- File con esattamente area, periodo e variabili richiesti: il file stesso se coincide, altrimenti una vista ritagliata in `cache_dir/_viste/<impronta>/` (scritta una volta, riusata). Le viste sono copie: occupano disco e si possono cancellare in sicurezza (si rigenerano dalla cache).
- Le sottocartelle storiche `std` (radiazione a griglia standard) e `era5rad` (ERA5 per la radiazione) condividono l'indice della cartella madre: la griglia e l'esperimento stanno nell'indice, non nel percorso. ERA5 della validazione, della radiazione e dei confronti usano gli stessi file.
- Con tutto in cache i dataset remoti non vengono aperti (`ds` puo essere una funzione chiamata solo se serve scaricare): validazione ERA5 e radiazione standard/ERA5 non toccano la rete.
- Per i punti (dimensione `site`) resta la vecchia cartella con chiave esatta.

### Migrazione delle cache esistenti
Le cache gia prodotte (cartella `<chiave>/<anno>.nc`, `std/`, `era5rad/`) non sono invalidate ne spostate: alla prima richiesta l'indice legge i metadati dei file e li registra con origine `legacy`. Esperimento e griglia, quando non sono nel file, sono dedotti con regole dichiarate nel manifest (`regola`): cartella `era5rad` o variabile `tp` = ERA5; passo 0,25 senza `avg_tprate` = ERA5; cartella `std` o passo > 0,1 = griglia standard; altrimenti griglia fine, con esperimento historical per anni fino al 2014 e SSP3-7.0 dopo. Un file che non si riesce a classificare non e mai riusato. La sincronizzazione successiva e rapida (dimensione e data).
Limite: la deduzione dell'esperimento dall'anno e una convenzione; se qualcuno avesse messo dati diversi in quelle cartelle, `RISCARICA=True` o l'eliminazione del file correggono.

### Coerenza e quarantena (AC-07)
Un file illeggibile, vuoto, troncato, con anno diverso da quello del nome o senza le coordinate attese e spostato in `cache_dir/_quarantena/` (mai cancellato), tolto dall'indice e rigenerato da solo. Il manifest corrotto e messo da parte e ricostruito dai file. Scrittura sempre atomica con file temporaneo unico (nome con processo e codice casuale) e `os.replace`.

### Download paralleli
`PARALLELO_DOWNLOAD` (predefinito 4 dal 14/12/2026 per decisione del proprietario, prima 2; massimo 4; scende da solo dopo un errore o se la RAM non basta). Solo la lettura di rete e in thread; la scrittura su disco, il manifest e la quarantena sono del thread principale (un solo writer). Ogni blocco ha un file per anno, quindi il risultato non dipende dall'ordine di arrivo. Errore: retry con backoff esponenziale (`BACKOFF_S`, `RETRY` tentativi), a ogni errore la concorrenza scende di uno; `MemoryError` e interruzioni non sono ritentati. La concorrenza e ridotta se la stima RAM dei blocchi in parallelo supera il 60% della RAM disponibile. `RISCARICA=False` e il predefinito.

### Cache dei servizi esterni (`edh_cache_servizi.py`)
Cartella `<DATI_DIR>/servizi/<servizio>/`, registro `registro_servizi.json` (URL senza query), scadenza configurabile per servizio e `RISCARICA`:

| Servizio | Scadenza predefinita (giorni) | Cablaggio |
|---|---|---|
| istat | 365 | `edh_istat._download` (con ripiego sul file vecchio se il servizio non risponde) |
| overture | 90 | `edh_overture.fetch_places` (risultato della query in parquet) |
| overture_release | 7 | `edh_overture.risolvi_release` (JSON con l'ultima release di Overture con il tema places e l'elenco delle release, scoperte dal catalogo STAC o dall'elenco anonimo del bucket; una scoperta fallita non va in cache) |
| overpass / osm | 30 | `edh_osm_guard` (ha gia la cache JSON; ora rispetta `RISCARICA` e la scadenza); un rettangolo oltre `OSM_MAX_AREA_KM2` si divide in tessere con una cache per tessera e per categorie (dal 14/12/2026) |
| cdse / copernicus | 30 | `edh_autodata.fetch_cdse_raster` |
| gba | 365 | `edh_gba.fetch_height` (rispetta `RISCARICA`) |
| ispra, pun, nap, gtfs, dati_gov | 180 / 30 / 30 / 30 / 7 | funzioni generiche pronte (`ottieni_*`), usate dal modulo mobilita |

Un file illeggibile va in quarantena e si riscarica solo quello. Limite: la scadenza e a tempo; non si accorge di aggiornamenti della fonte prima di quella data.

## Sotto-tempi in `performance.json`
Ogni fase ha `sotto_tempi_s` (secondi): `download` (somma dei tempi dei thread di rete; con download paralleli puo superare la durata della fase), `download_parete` (secondi di orologio da muro in cui almeno un download era attivo, dal 14/12/2026: con 4 thread `download` e circa 4 volte `download_parete`), `lettura_cache` (solo la lettura dei file in cache e la costruzione degli array, dal 14/12/2026 senza i secondi di rete: prima il tempo di un anno scaricato finiva anche qui e l'etichetta sovrastimava la lettura), e il calcolo `utci`, `tmr` (temperatura media radiante) e `ombra` (`edh_cronometri`). Il totale per fase e in `sotto_tempi_per_fase_s`; anche `cache` ha ora `secondi_download`, `secondi_download_parete`, `secondi_lettura_cache`, `mb_scaricati`, `ritentativi`, `file_quarantena`. Non sono ancora cronometrati il calcolo della radiazione solare diversa dalla Tmr e la lettura delle statiche.

## Banco sintetico (prima e dopo)
`tools/bench_cache.py` (griglia 12x12 a 0,044 gradi, 5 variabili orarie, 15 anni, latenza simulata di 0,3 s per anno letto). "Vecchio" e la cache a cartella con chiave (area e variabili ordinate), "nuovo" l'indice. Secondi totali inclusa la lettura dei file; una sola esecuzione.

| Scenario | Anni scaricati (vecchio) | Secondi (vecchio) | Anni scaricati (nuovo) | Secondi (nuovo) |
|---|---|---|---|---|
| 1. prima esecuzione, 15 anni | 15 | 5,9 | 15 | 5,6 |
| 2. stessa richiesta | 0 | 0,3 | 0 | 0,3 |
| 2b. finestra allungata a 1990-2014 (dopo 1990-2004) | 10 | 3,6 | 10 | 4,1 |
| 3. finestra accorciata (1995-2004) | 0 | 0,1 | 0 | 0,2 |
| 4. area ridotta (`BUFFER_KM` minore) | 15 | 4,9 | 0 | 0,7 |
| 5. variabile aggiunta (ssrd) | 15 (tutte le variabili) | 5,1 | 15 (solo ssrd, 1 variabile su 6) | 5,8 |
| 6. ordine delle variabili diverso | 15 | 4,9 | 0 | 0,3 |
| 7. area piu grande (calibrazione 6b-1) | 15 | 5,4 | 15 | 6,7 |
| 8. poi di nuovo l'area di partenza | 0 | 0,2 | 0 | 0,4 |

Download paralleli, cache fredda, 15 anni: 1 worker 5,6 s; 2 workers 3,5 s; 3 workers 2,7 s; 4 workers 2,1 s (la latenza simulata si sovrappone; in rete reale il guadagno dipende dal servizio e dai limiti di Earth Data Hub, da verificare).

Letture del banco:
- Il vecchio schema qui e quello di `edh_cache.apply()` (la chiave dipende da area e variabili ordinate, non dalle date): allungare la finestra scaricava gia solo gli anni nuovi. Il vecchio schema senza `apply()` (chiave di `edh_climate` con start e end) riscarica tutto a ogni cambio di finestra.
- I guadagni nuovi sono: area contenuta in una gia in cache (scenario 4, dopo la calibrazione con area piu grande o con `BUFFER_KM` minore), ordine delle variabili (6), una variabile aggiunta (5: stessi anni ma un sesto dei dati) e la migrazione delle cache gia presenti.
- Scenario 7: un'area piu grande della cache scarica di nuovo gli anni (necessario); dopo, le aree piu piccole sono gratis (scenario 8). Per questo la calibrazione 6b-1 conviene eseguirla dopo o con la stessa area.

## Radiazione: richiesta unica per anno?
La radiazione standard (griglia ~0,35 gradi, `edh_radiation.extract_standard`) e uno store diverso da quello fine (~0,044 gradi): non si possono unire in una sola richiesta. Le variabili di radiazione standard (`STD_WANTED`) sono gia chieste insieme per anno con una sola lettura per blocco (variabili affiancate), quindi non c'e una richiesta per variabile da accorpare; i valori non cambiano. La lettura dask delle variabili e gia concorrente (2 thread, vedi `docs/MEMORIA.md`). Il tempo di 1387 s della fase radiazione nel run reale era 49 anni x 2 dataset su cache fredda: con la cache indicizzata e senza cambiare area o variabili, la seconda esecuzione non scarica nulla. Non provato su dati reali.
GPU: non applicabile. Il collo di bottiglia e la latenza di rete e la lettura di chunk zarr; il calcolo (UTCI, Tmr, ombra) e vettoriale su CPU con array piccoli e non trarrebbe vantaggio da una GPU senza riscrivere i modelli (UTCI e polinomiale su pochi milioni di valori).

## Test
`test_cache_indice.py` (stessa richiesta due volte = zero download; finestra allungata = solo anni nuovi; area ridotta = zero download con ritaglio identico alla lettura diretta; area maggiore; variabile aggiunta = solo quella; ordine delle variabili; file corrotto = solo quel file rigenerato e quarantena; manifest corrotto; migrazione di cache legacy con chiave diversa; griglia standard e cartelle `std`/`era5rad`; esperimenti separati; `RISCARICA`; parallelo deterministico con un solo writer; retry con backoff e riduzione della concorrenza; sotto-tempi), `test_cache_servizi.py` (scadenza, `RISCARICA`, quarantena, registro senza segreti, cablaggio in Overture, ISTAT, osm_guard) e, in `test_era5_memoria.py`, la validazione ERA5 senza accesso alla rete con tutto in cache.
