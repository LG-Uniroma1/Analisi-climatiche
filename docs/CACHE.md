# Cache e download (Blocco 2)

Requisito del proprietario: non riscaricare se non e necessario. Questo documento descrive l'indice di cache per anno, la cache dei servizi esterni, i download paralleli, i sotto-tempi di `performance.json` e le misure su un banco sintetico. Tutto e provato solo con dati sintetici e latenza simulata; non in Colab e non con dati Earth Data Hub reali.

## Indice di cache EDH (`edh_cache_indice.py`, `edh_cache.extract`)

- Con `edh_cache.apply()` (come nel notebook) la richiesta di un'area (poligoni) non guarda piu una cartella con chiave, ma un manifest `indice_cache.json` nella cartella di cache. Ogni file annuale `.nc` e descritto da: esperimento (historical, SSP3-7.0, ERA5), griglia (fine ~0,044 gradi per timeseries e maps, standard ~0,35, era5), anno, intervallo di date, variabili, copertura spaziale (celle e passo), byte, data e origine (`nuovo` o `legacy`).
- Un anno e coperto variabile per variabile, anche da file diversi, se esiste un file che contiene il periodo e un'area che contiene quella richiesta (anche piu grande: si ritaglia, con la stessa regola di `select_region`, intervallo [minimo - passo, massimo + passo]). Finestra, `BUFFER_KM`, `PAD_CELLS`, ordine delle variabili e variabili in meno non cambiano nulla.
- Si scaricano solo anni, variabili e celle che mancano (dal 16/12/2026 anche per l'area: vedi «Copertura per unione di file e celle mancanti»). Prima di partire ogni estrazione stampa `[cache] ... da cache: N anni, da scaricare: M anni`; `edh_cache.piano()` fa lo stesso senza scaricare.
- File con esattamente area, periodo e variabili richiesti: il file stesso se coincide, altrimenti una vista ritagliata in `cache_dir/_viste/<impronta>/` (scritta una volta, riusata). Le viste sono copie: occupano disco e si possono cancellare in sicurezza (si rigenerano dalla cache).
- Le sottocartelle storiche `std` (radiazione a griglia standard) e `era5rad` (ERA5 per la radiazione) condividono l'indice della cartella madre: la griglia e l'esperimento stanno nell'indice, non nel percorso. ERA5 della validazione, della radiazione e dei confronti usano gli stessi file.
- Con tutto in cache i dataset remoti non vengono aperti (`ds` puo essere una funzione chiamata solo se serve scaricare): validazione ERA5 e radiazione standard/ERA5 non toccano la rete.
- Per i punti (dimensione `site`) resta la vecchia cartella con chiave esatta.

### Copertura per unione di file e celle mancanti (16/12/2026)
Difetto trovato con il caso reale «Parco della Maiella»: la copertura spaziale era TUTTO O NIENTE per file (`copre_area` richiede che UN solo file contenga tutte le celle richieste). Bastava che il bordo ovest si spostasse di 0,006 gradi (13,86478 -> 13,85863), passando un confine della griglia a 0,044 gradi, perche serva una colonna di celle in piu e nessun file la contenesse: tutti gli anni e tutta l'area erano «da scaricare» (nel caso reale 4 blocchi: historical e SSP3-7.0, griglia fine e standard), anche se i file erano nella cartella.
Ora, per ogni anno e variabile (`IndiceCache.copertura_anno`):
1. se un solo file contiene l'area richiesta si usa come prima (stessi risultati);
2. se l'UNIONE dei rettangoli di piu file (stesso esperimento, griglia, periodo e variabile) contiene l'area, l'anno e coperto e la vista unisce i pezzi variabile per variabile (`combine_first`, valori identici alla lettura diretta; test di uguaglianza esatta);
3. se l'unione la copre solo in parte si scaricano SOLO le celle mancanti: aritmetica sugli indici interi del reticolo (`mancanti_area`), rettangoli da leggere con `sel(slice)` esattamente sulle celle mancanti. Con piu di 4 rettangoli si legge il rettangolo che li contiene; se il mancante e almeno il 90 % dell'area, o non c'e nessuna cella in comune, si scarica l'intera area come prima. Ogni pezzo e un file annuale a se (nome con l'impronta delle sue coordinate); le statiche (lsm, orog) si leggono sull'intera area richiesta (pochi KB).
I risultati non cambiano: le celle scelte sono sempre quelle di `select_region` (nessuna tolleranza sul bordo: una colonna in piu cambierebbe le dimensioni dei dati e la maschera). Cambia solo quanto si scarica: nel caso del bordo spostato, una colonna per anno invece dell'intera area.

### Motivo per ogni anno non coperto e diagnostica
- Il log dell'estrazione stampa, sotto la riga `da cache: N anni, da scaricare: M anni`, una riga `[cache]   motivo (anni): ...` per ogni causa (anni uguali raggruppati): `nessun file per l'esperimento X con griglia Y (in cache: ...)`, `nessun file per il periodo ... (in cache gli anni ...)`, `variabili mancanti: ... (i file dell'anno hanno: ...)`, `area non coperta per t2m: richiesta lat/lon ...; file lat/lon ...; mancano N celle su M: si scaricano solo quelle` (oppure `nessuna cella in comune: si scarica l'intera area`), `RISCARICA attivo`. `piano()` ritorna anche `motivi`, `copertura`, `parziali`, `anni_parziali`.
- `edh_cache.diagnostica(zones, cache_dir="/content/edh_cache", hist_window=..., fut_window=..., pad_cells=1)` (cella «6-0» del notebook, nessun download e nessuna apertura dei dataset) stampa: cartella, numero e MB dei file .nc, indicizzati, in quarantena, non classificabili (mai riusati); la tabella dell'indice (`cache_indice_report`); per ogni finestra e griglia l'area richiesta (stessa della sezione 6: zone + `pad_cells` celle da 0,044 gradi; la radiazione standard usa lo stesso rettangolo), gli anni in cache, parziali e da scaricare per intero e i motivi. Ritorna dict(riepilogo, blocchi, motivi, testo).

### Cache su Google Drive (`CACHE_SU_DRIVE`, `edh_cache_drive.py`)
Spenta di default (Avanzate 2: `CACHE_SU_DRIVE`, `CACHE_DRIVE_CARTELLA`, `CACHE_DRIVE_DATI`). Scelta: la cache viva resta sul disco locale e Drive e uno specchio, non la cache viva. Motivi: Drive montato (FUSE) e lento con molti file piccoli e letture ripetute; `os.replace` su FUSE non e garantito atomico (si copia con nome temporaneo univoco, si prova `os.replace`, se fallisce si ripiega su `shutil.move`, si verifica la dimensione e che l'origine non sia cambiata durante la copia, e si scarta una copia troncata); la pipeline legge e scrive di continuo indice e viste.

Caso reale che ha motivato la copia incrementale (17/12/2026): con la versione del 16/12 la copia avveniva solo a fine estrazione; il runtime di Colab e stato ricreato durante le 6 ore e la cache e passata da circa 980 MB a 135 MB. Ora si copia durante il lavoro.

- **Ripristino all'avvio, prima del piano.** Cella 2 con `CACHE_SU_DRIVE = True`: monta Drive (un errore e un avviso, non ferma nulla e non si riprova), crea `MyDrive/<CACHE_DRIVE_CARTELLA>` e copia sul disco locale i file mancanti (stessa dimensione = gia presente), stampando `[drive] ripristinati N file da Drive (X MB, M su Drive)`. Il ripristino avviene prima di ogni piano della cache (`edh_cache.piano` lo richiama se non e ancora avvenuto), quindi dopo un runtime nuovo non si riscarica da Earth Data Hub quanto e su Drive.
- **Copia incrementale durante l'estrazione.** Ogni file `.nc` appena scritto viene messo in coda (`edh_cache_drive.notifica`, non bloccante) e copiato da due thread di sfondo; il download non aspetta la copia. In piu un thread di scansione (ogni 60 s) riprende i file completi non ancora in coda. Garanzie: nome temporaneo (`.tmp`), `os.replace` con ripiego su `shutil.move`, verifica della dimensione, mai due copie contemporanee dello stesso file (insieme per destinazione), errori solo avviso; dopo 8 errori di fila la copia si sospende con un avviso e la pipeline continua. Alla fine di ogni estrazione e nella cella 12 (Riepilogo e ZIP) si attende la coda per al piu 300 s e si dichiarano file copiati, MB ed eventuali errori. I temporanei orfani di un runtime ucciso a meta copia si cancellano al ripristino successivo (piu vecchi di 10 minuti).
- **Cosa si copia.** Tutti i `.nc` della cache EDH di `/content/edh_cache`, in qualunque sottocartella: modello a griglia fine (`anni/`), radiazione a griglia standard (`std/`), ERA5 (`anni/ERA5_*`, `era5rad/`), cartelle per punto e statiche; i risultati per coppia della correzione di quota (`quota_serie/**/*.json`); con `CACHE_DRIVE_DATI = True` (predefinito) anche `DATI_DIR`, cioe le cache dei servizi a quota (Sentinel con PU e contatore di quota, CAMS) e degli altri servizi (OSM, ISTAT, ...), con limiti di dimensione: 500 MB per file e 3000 MB in tutto (i file oltre il limite non si copiano e la dichiarazione li conta).
- **Cosa NON si copia.** `indice_cache.json` (si ricostruisce dai file, che vengono validati), `_viste` (derivate), `_quarantena`, file nascosti, temporanei (`.tmp`, `.part`, `.partial`, `.lock`), la cartella di output `OUTDIR` (va scaricata con lo ZIP della cella 12).
- Dichiara MB della cache locale e su Drive e spazio libero del disco montato. Un errore di Drive (montaggio rifiutato, copia fallita, spazio finito) e un avviso: la pipeline continua con la cache locale. Fuori da Colab non fa nulla e lo dice.
- Provato solo con Drive simulato (cartelle locali, modulo `google.colab` finto, processo ucciso a meta copia): velocita, quote e comportamento reale di FUSE non sono provati.

### Celle di solo download (6-1 e 13-1, `edh_scarico.py`, `edh_avanzamento.py`)
La cella **6-1** scarica solo cio che manca per la sezione 6 (modello a griglia fine e, con `WITH_RADIATION`, radiazione a griglia standard; storico e futuro) con lo stesso piano della sezione 6 (`edh_cache.piano`, stesse zone preparate, stessa area `PAD_CELLS`, stesse variabili, stesse finestre) e gli stessi download a blocchi (`edh_cache._scarica_blocchi`); `edh_cache.extract(..., solo_scarico=True)` si ferma dopo i download e non costruisce viste ne legge dati (RAM minima). La cella **13-1** fa lo stesso per la validazione ERA5 (storico del modello e ERA5 sugli ultimi `ERA5_ANNI_MAX` anni, o finestra intera con `ERA5_COMPLETA`), con apertura di ERA5 solo se serve e controllo di RAM e disco prima di scaricare. Nessun parametro nuovo e nessun cambiamento dei risultati: si riavviano saltando quanto e in cache e si interrompono con sicurezza (file annuali atomici). Con `CACHE_SU_DRIVE` ogni anno e messo in coda per Drive appena scritto. Avanzamento a video: anni completati su totali per blocco, MB, velocita media, tempo residuo dalla media degli anni completati, percentuale e totale; in Colab una riga che si aggiorna, altrove una riga all'inizio e alla fine di ogni blocco e al piu una ogni 30 s. I MB sono la dimensione non compressa dei dati letti da Earth Data Hub (il file `.nc` su disco e piu piccolo); il tempo residuo e una stima. Le fasi della cella 6 (e 6d, 13) usano lo stesso modulo come callback del recorder (`ExecutionRecorder(progresso=...)`).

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
`test_cache_parziale.py` (copertura per unione, celle mancanti, caso Maiella, motivi, diagnostica) e `test_cache_drive.py` (specchio su Drive simulato, parametri), `test_cache_drive_incrementale.py` (copia durante l'estrazione, interruzione a meta, ripristino prima del piano, radiazione standard, `DATI_DIR`, cella 2 con runtime nuovo e montaggio fallito) e `test_avanzamento.py` (celle 6-1 e 13-1, avanzamento e fasi). `test_cache_indice.py` (stessa richiesta due volte = zero download; finestra allungata = solo anni nuovi; area ridotta = zero download con ritaglio identico alla lettura diretta; area maggiore; variabile aggiunta = solo quella; ordine delle variabili; file corrotto = solo quel file rigenerato e quarantena; manifest corrotto; migrazione di cache legacy con chiave diversa; griglia standard e cartelle `std`/`era5rad`; esperimenti separati; `RISCARICA`; parallelo deterministico con un solo writer; retry con backoff e riduzione della concorrenza; sotto-tempi), `test_cache_servizi.py` (scadenza, `RISCARICA`, quarantena, registro senza segreti, cablaggio in Overture, ISTAT, osm_guard) e, in `test_era5_memoria.py`, la validazione ERA5 senza accesso alla rete con tutto in cache.
