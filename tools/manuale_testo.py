# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Testo dei capitoli del manuale del software (Premessa e capitoli 1-6). I capitoli 7-11 e le appendici sono in manuale_testo_b.py.

Regole di scrittura: frasi brevi, nomi per esteso con la sigla tra parentesi la prima volta, un esempio numerico per le formule
principali, ogni formula con simboli, unità e fonte; valori predefiniti letti dal codice (funzioni di manuale_capitoli).
"""
import edh_adattamento as AD
import edh_climate as CL
import edh_config as CFG
import edh_rischio_sottoindici as RS
import edh_scala_pericolo as SP

import manuale_capitoli as H
from manuale_capitoli import cit, codice, elenco, figura, formula, nota, num, stato, tabella


# ---------------------------------------------------------------------------------------------------- premessa
def premessa():
    return f"""# Premessa e licenza

Questo manuale descrive il software Analisi-climatiche: a che cosa serve, come si avvia, come è fatto, quali dati usa, quali formule applica,
quali file produce e quali limiti ha. È scritto per chi deve usare lo strumento o leggerne i risultati, anche senza conoscere il codice.

Il manuale segue il codice del repository nella versione indicata in copertina. I valori predefiniti, i pesi, i range, le soglie, le
formule del report e la bibliografia sono letti direttamente dai moduli Python quando il manuale viene generato. Se il codice cambia,
basta rigenerare il manuale con il comando:

```
python3 tools/genera_manuale.py
```

Nel testo ogni verifica è dichiarata con una di queste tre espressioni, sempre le stesse:

- «{stato('sandbox')}»: controllato con la batteria di test del repository, su dati inventati con valori noti;
- «{stato('reale')}» o «{stato('colab')}»: controllato su dati veri, nella sandbox di sviluppo o in una sessione Google Colab;
- «{stato('no')}»: il codice esiste, ma nessuno lo ha ancora verificato su dati veri.

Le figure con mappe e grafici di esempio sono costruite con dati sintetici: lo dice la didascalia. Non vanno lette come risultati su
un'area reale.

**Licenza.** Testo e figure del manuale: Creative Commons Attribuzione 4.0 Internazionale (CC BY 4.0). Software: European Union Public
Licence 1.2 (EUPL-1.2). Titolare: Luca Gugliermetti, 2026. I dati scaricati dal software hanno licenze proprie (Appendice E). In
particolare i dati di Destination Earth (DestinE) non si possono ridistribuire: il software li scarica per ogni utente con il suo token.

**Come leggere il manuale.** Chi vuole solo usare lo strumento legge i capitoli 1, 2, 5 e 8. Chi deve capire i risultati legge anche i
capitoli 6, 7, 9 e 10. Chi deve modificare il codice parte dal capitolo 3 e dalle appendici B e C.

"""


# ---------------------------------------------------------------------------------------------------- 1
def cap1():
    return f"""# 1. Introduzione allo strumento

## 1.1 A che cosa serve

Analisi-climatiche raccoglie gli elementi per l'adattamento ai cambiamenti climatici a scala di zona, con il rischio da caldo urbano al
centro. Lo strumento fa uno screening, cioè un primo esame: confronta le zone di una città e indica dove le criticità sono più alte e come
cambiano tra il clima recente e quello dei prossimi decenni. Le criticità si calcolano con lo schema del rischio climatico dell'IPCC
(pericolo × esposizione × vulnerabilità), che resta lo strumento di calcolo. Lo strumento non sostituisce uno studio di dettaglio, una
simulazione microclimatica o una valutazione sanitaria.

Per ogni zona dell'area di studio lo strumento:

- scarica i dati climatici orari del modello Climate Digital Twin (Climate DT) di Destination Earth da Earth Data Hub (EDH), per un
  periodo storico (1990–2014) e uno futuro nello scenario SSP3-7.0 (2015–2049);
- calcola indicatori di caldo, comfort termico, precipitazioni, siccità, vento ed energia, con formule della letteratura;
- raccoglie dati sul territorio: popolazione e anziani (Istituto nazionale di statistica, ISTAT), suolo impermeabilizzato, alberi,
  ospedali, scuole, strutture per anziani, strade, trasporto pubblico, quota e pendenza del terreno, ombra degli edifici;
- combina tutto in un indice di rischio per zona, con classi da «molto basso» a «critico»;
- riassume le criticità per l'adattamento in un radar a 13 assi e le collega alle famiglie d'intervento e alle azioni del Piano nazionale
  di adattamento ai cambiamenti climatici (PNACC) {cit('n_pnacc', 'n_pnacc_az')}. Indica anche quali pericoli dell'elenco UE
  (Appendice A del regolamento delegato (UE) 2021/2139) sono coperti {cit('n_tass_del', 'n_tass_app')};
- produce mappe, grafici, un file Excel, il report Word «{H.esc(AD.TITOLO_REPORT)}» e un archivio ZIP con tutti i file.

## 1.2 Il concetto di rischio usato

Lo strumento usa lo schema del Quinto rapporto di valutazione dell'Intergovernmental Panel on Climate Change (IPCC) {cit('ipcc')}: il
rischio nasce dall'incontro di tre fattori.

- Pericolo (H, dall'inglese hazard): quanto caldo fa, di giorno e di notte. Viene dai dati climatici.
- Esposizione (E): quante persone e quante funzioni sensibili (ospedali, scuole, strutture per anziani) per km² ci sono nella zona.
- Vulnerabilità (V): quanto la zona e chi la abita sono fragili rispetto al caldo: anziani, suolo impermeabilizzato, poca ombra degli
  alberi, scarso accesso ai trasporti.

Ogni fattore è un numero tra 0 e 1. Il rischio R è la media geometrica dei tre: se uno dei tre è basso, anche il rischio scende. Il
capitolo 7 spiega il calcolo passo per passo, con un esempio numerico.

## 1.3 Per chi è pensato

Lo strumento è pensato per tecnici di enti locali, progettisti, consulenti ambientali e ricercatori che devono confrontare zone (quartieri,
lotti di un masterplan, aree di intervento) e documentare la scelta. Il report Word contiene già la premessa normativa, il metodo, le
formule, i limiti e la bibliografia, così si può allegare a una relazione tecnica.

## 1.4 Che cosa non fa

- Non prevede il tempo di un giorno preciso: lavora su statistiche di molti anni.
- Non simula il microclima strada per strada: la griglia del modello climatico ha celle di circa 5 km (0,05°). L'effetto locale di
  edifici, alberi e superfici entra solo tramite esposizione e vulnerabilità, la correzione di quota e l'ombra degli edifici.
- Non stima effetti sanitari (ricoveri, mortalità): i pesi del modello sono scelte di progetto, non coefficienti epidemiologici.
- Non usa la temperatura superficiale da satellite nel rischio: è solo descrittiva (sezione 5e). L'isola di calore che se ne ricava
  compare come asse del radar delle criticità, su una scala fissa dichiarata, ma non cambia R.

## 1.5 Stato del software

La batteria di test del repository conta oltre 1.300 test ed è {stato('sandbox')}. Alcuni servizi sono stati provati con dati veri
scaricati in sandbox (ISTAT, suolo, alberi e funzioni sensibili su Roma; piccoli ritagli TINITALY). Una prima esecuzione reale in Colab,
con una sola zona a Roma, è documentata in {codice('docs/SAL_2026-12-11_prima_prova_colab.md')}. Le correzioni successive (WBGT di
Liljegren, scala assoluta delle funzioni sensibili, raster nella mappa 7b, caricamento dei file, cornice dell'adattamento) sono provate
solo in sandbox. Il capitolo 10 elenca con precisione che cosa è verificato e che cosa no.

"""


# ---------------------------------------------------------------------------------------------------- 2
def cap2():
    return f"""# 2. Avvio rapido in Colab

## 2.1 Che cosa serve

- Un account Google per usare Google Colab.
- Un token di Earth Data Hub (EDH_TOKEN), obbligatorio: senza dati climatici lo strumento non calcola il pericolo. Si ottiene registrandosi
  alla piattaforma Destination Earth e accettandone le condizioni d'uso.
- Facoltativi, per dati aggiuntivi: le credenziali del Copernicus Data Space Ecosystem (CDSE_CLIENT_ID e CDSE_CLIENT_SECRET) per le
  immagini Sentinel-2 e Landsat; la chiave del Copernicus Land Monitoring Service (CLMS_SERVICE_KEY) per l'impermeabilizzazione ad alta
  risoluzione; la chiave dell'Atmosphere Data Store (ADS_API_KEY) per la radiazione solare del Copernicus Atmosphere Monitoring Service
  (CAMS); un token GitHub (GH_TOKEN) perché il repository è privato.

Tutti i token si inseriscono nei Secrets di Colab (icona a forma di chiave nella barra laterale). Non vanno mai scritti nelle celle del
notebook. Se un Secret facoltativo manca, la sezione relativa si salta con un messaggio e senza errore.

### 2.1.1 Come ottenere le chiavi

Ogni chiave si copia poi nei Secrets di Colab con il nome indicato, senza scriverla nelle celle. I link sono le pagine ufficiali dei servizi (controllati il 13/12/2026): le schermate possono cambiare.

**EDH_TOKEN** (Earth Data Hub, obbligatorio)

1. Registrarsi alla piattaforma Destination Earth: <https://platform.destine.eu>.
2. Aprire le impostazioni dell'account di Earth Data Hub, <https://earthdatahub.destine.eu/account-settings>, sezione «My personal access tokens»: copiare il token predefinito o crearne uno nuovo.
3. I dati climatici del progetto sono ad accesso riservato: serve l'accesso potenziato, che si chiede da <https://platform.destine.eu/access-policy-upgrade/> (senza, le richieste ricevono l'errore 403). Guida all'accesso: <https://earthdatahub.destine.eu/docs/data-access.html>.

**CDSE_CLIENT_ID e CDSE_CLIENT_SECRET** (client OAuth del Copernicus Data Space Ecosystem)

1. Creare un account su <https://dataspace.copernicus.eu>.
2. Aprire il dashboard di Sentinel Hub, <https://shapps.dataspace.copernicus.eu/dashboard/>, poi User Settings e la sezione «OAuth clients», pulsante Create.
3. Dare un nome, scegliere il tipo di concessione «Client Credentials» e una scadenza (o nessuna), poi «Create client».
4. Copiare subito l'ID del client (CDSE_CLIENT_ID) e il secret (CDSE_CLIENT_SECRET): il secret si vede una sola volta. Guida: <https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Overview/Authentication.html>.

**CLMS_SERVICE_KEY** (Copernicus Land Monitoring Service)

1. Registrarsi o accedere con EU Login da <https://land.copernicus.eu> (un account del Data Space Ecosystem non vale).
2. Aprire «My settings», sezione «API Tokens», scegliere «Create new Token» e dargli un nome.
3. Copiare tutto il contenuto JSON del token (si mostra una sola volta) e incollarlo per intero nel Secret. Guida: <https://land.copernicus.eu/en/how-to-guides/how-to-download-spatial-data/how-to-create-api-tokens>.

**ADS_API_KEY** (Atmosphere Data Store, radiazione CAMS)

1. Registrarsi all'account ECMWF su <https://ads.atmosphere.copernicus.eu>.
2. Copiare la chiave dalla pagina del profilo, <https://ads.atmosphere.copernicus.eu/profile>, oppure da <https://ads.atmosphere.copernicus.eu/how-to-api>.
3. Accettare una sola volta la licenza in fondo alla scheda Download di <https://ads.atmosphere.copernicus.eu/datasets/cams-solar-radiation-timeseries?tab=download>: senza questa accettazione le richieste falliscono.
4. Creare il Secret di Colab ADS_API_KEY con la sola chiave, senza la riga url.

**GH_TOKEN** (token GitHub a sola lettura, perché il repository è privato)

1. Su GitHub aprire Settings, Developer settings, Personal access tokens, «Fine-grained tokens», «Generate new token»: <https://github.com/settings/personal-access-tokens/new>.
2. Dare un nome e una scadenza; come Resource owner scegliere LG-Uniroma1; in «Repository access» scegliere «Only select repositories» e indicare Analisi-climatiche.
3. In «Permissions», sezione Repository, impostare Contents su «Read-only» (Metadata in sola lettura è automatico), poi «Generate token» e copiare il valore. Guida: <https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens>.

## 2.2 I passi

1. Aprire il notebook {codice('pipeline_unica_edh.ipynb')} in Colab.
2. Nella cella «Configurazione dell'analisi» scegliere l'area di studio. Il modo più semplice: {codice('AOI_MODE = "coordinate"')},
   latitudine, longitudine e raggio {codice('BUFFER_KM')}. In alternativa un indirizzo, un disegno sulla mappa, un file con le zone
   (GeoPackage, GeoJSON, Shapefile o un archivio ZIP che li contiene) o un testo GeoJSON. Con il file delle zone il notebook chiede
   sempre di caricarlo: in Colab con una finestra di caricamento, altrove con una domanda da terminale; non cerca file nelle cartelle
   locali (paragrafo 4.6).
3. Controllare i periodi (storico e futuro) e, se serve, i pesi del modello nel blocco «Pesi».
4. Menu Runtime, poi «Esegui tutto». Le celle girano in ordine; le sezioni facoltative si saltano da sole se disattivate.
5. Alla fine la sezione 12 crea l'archivio {codice('/content/edh_output_completo.zip')} e lo scarica sul computer.

Il disco di Colab (/content) è temporaneo: tutto si cancella alla chiusura della sessione. Lo ZIP va scaricato prima di chiudere.

## 2.3 Quanto tempo e quanta memoria

La durata dipende dall'area, dai periodi e dalla rete. Il passo più lungo è lo scarico dei dati orari (sezione 6): per ogni anno e ogni
variabile il software scarica solo le celle che servono e le salva in una cache su disco. Se la sessione si interrompe, rieseguendo il
notebook gli anni già scaricati non si scaricano di nuovo; se l'area cambia di poco (per esempio un bordo spostato), si scaricano solo le celle che mancano e il log dice il motivo di ogni anno da scaricare. La cella «6-0» ({codice('edh_cache.diagnostica')}) mostra cosa c'è nella cache e il confronto con l'area richiesta. Con {codice('CACHE_SU_DRIVE')} acceso (sezione 2, solo Colab) la cache è copiata su Google Drive durante il download, anno per anno, e all'avvio i file mancanti sono ripristinati prima del piano («ripristinati N file da Drive»): un runtime ricreato non fa perdere il lavoro. Si copiano i file della cache EDH (modello, radiazione standard, ERA5), la correzione di quota e, con {codice('CACHE_DRIVE_DATI')}, le cache dei servizi in {codice('DATI_DIR')} (Sentinel, CAMS, OpenStreetMap, ISTAT); non si copiano l'indice (si ricostruisce), le viste, la quarantena e la cartella dei risultati. Il log della copia è breve: al massimo una riga al minuto e un riepilogo a fine fase; i file piccoli sono raggruppati in archivi su Drive e al riavvio si ripristinano da lì; a fine cella il programma attende la copia («attendo il completamento della copia su Drive», al massimo due minuti, senza perdere file). Le celle «6-1» e «13-1» scaricano soltanto i dati mancanti, con avanzamento (anni, MB, velocità, tempo residuo), senza elaborare nulla e riavviabili; la cella 6 stampa poi le fasi con percentuale e tempo. L'ottimizzazione della memoria è sempre attiva: i dati orari restano su disco e
si leggono un anno alla volta, con gli stessi risultati (verificato da un test di equivalenza). Con poca memoria conviene ridurre
{codice('IMG_DPI')} a 120–150 e i periodi a 10–15 anni; sotto i 10 anni il notebook avvisa che gli indicatori sono poco robusti.

## 2.4 Primo controllo dei risultati

Dopo l'esecuzione conviene guardare, in quest'ordine: la tabella di riepilogo della configurazione e dei pesi (stampata dopo la cella
1b); l'inquadramento delle zone (sezione 4b); la mappa del rischio futuro e la graduatoria delle zone (sezione 7); il quadro iniziale per
l'adattamento (radar delle criticità e tabella delle famiglie d'intervento) e la sintesi esecutiva del report Word; il capitolo «Limiti dell'approccio» del report. L'Appendice D elenca i problemi più comuni e come risolverli.

"""


# ---------------------------------------------------------------------------------------------------- 3
def cap3():
    return f"""# 3. Architettura del software

## 3.1 Visione d'insieme

Il software ha due livelli.

- Il notebook {codice('pipeline_unica_edh.ipynb')} è l'interfaccia: contiene le celle di configurazione e le celle che eseguono le sezioni,
  nell'ordine giusto. Ogni sezione ha sopra una cella «Avanzate – sezione X» con i parametri meno usati.
- I moduli Python {codice('edh_*.py')} contengono tutta la logica: scarico dei dati, calcolo degli indicatori, modello di rischio, mappe,
  esportazioni e report. Il notebook chiama le loro funzioni.

I dati passano da una sezione all'altra in memoria (variabili del notebook) e su disco (cartella di output e cache). Ogni passo scrive
che cosa ha fatto nel manifest {codice('pipeline_manifest.json')}: fonti, parametri, avvisi, tempi.

{figura('architettura.png', "Architettura e flusso dei dati: dalla configurazione e dalle fonti esterne alle elaborazioni (sezioni 1-6) e agli output (sezioni 7-14). Schema disegnato per il manuale.", 16)}
## 3.2 Le sezioni del notebook

{tabella("Sezioni del notebook nell'ordine di esecuzione. Le sezioni 13a e 13 girano prima del report (11), così il report trova già la validazione ERA5.",
          ["Sezione", "Che cosa fa", "Si attiva con"],
          [("Configurazione", "area, periodi, dati del territorio, mappe, pesi, sezioni da eseguire, cartelle", "sempre"),
           ("1a, 1b", "installa le librerie; clona il repository e carica i Secrets", "sempre"),
           ("2", "verifica l'ambiente, attiva cache, nomi in chiaro, scala dei colori", "sempre"),
           ("4a, 4b", "definisce l'area di studio (anche da file caricato), crea le zone e mostra l'inquadramento", "sempre"),
           ("5", "dati aperti: ISTAT, consumo di suolo, copertura arborea, impermeabilizzazione", "sempre"),
           ("5b", "funzioni sensibili: ospedali, scuole, strutture per anziani", "sempre"),
           ("5b2", "terreno: quota, pendenza, esposizione a sud (TINITALY)", "sempre"),
           ("5c", "ombreggiamento da edifici (Global Building Atlas o file propri)", "SHADE_SOURCE diverso da «nessuno»"),
           ("5d", "accessibilità e mobilità (strade, sosta, trasporto pubblico, ricarica, taxi)", "sempre"),
           ("5e", "osservazioni satellitari: NDVI e temperatura superficiale, anche come raster per la 7b", "sempre; si salta senza Secrets CDSE"),
           ("5f", "copertura erbacea e corpi idrici (ultimo anno disponibile)", "sempre"),
           ("5g", "radiazione CAMS: frazione diffusa locale", "sempre; si salta senza ADS_API_KEY"),
           ("6", "scarico Climate DT, correzione di quota, indicatori, rischio di base", "sempre"),
           ("6b-1", "campione su un'area più ampia per calibrare i range", "RUN_CALIBRAZIONE"),
           ("6c", "nuovi indici giornalieri (EHF, Lancet, percentili ETCCDI, aridità, SPI, SPEI) e FWI orario", "RUN_INDICI_NUOVI"),
           ("6c2", "calibrazione dei range dei sotto-indici", "RUN_CALIBRAZIONE"),
           ("6d", "criticità per l'adattamento: rischio a sotto-indici (modello predefinito), pesi, sensibilità", "sempre"),
           ("7, 7b, 7c", "mappe interattive del rischio; mappa per cella con raster alla risoluzione nativa; mappe di E e V", "RUN_MAPPE_RISCHIO, RUN_MAPPA_CELLE, RUN_MAPPE_DATI"),
           ("8", "file Excel con statistiche per periodo", "RUN_EXCEL"),
           ("9", "immagini PNG con sfondo satellitare", "RUN_IMMAGINI"),
           ("10", "grafici nello stile dei notebook del CMCC", "RUN_CMCC"),
           ("13a, 13", "diagnostica e validazione contro ERA5", "RUN_ERA5 (ERA5_COMPLETA per la correzione QDM)"),
           ("11", "report Word sull'adattamento climatico (impaginazione compatta o completa)", "RUN_REPORT"),
           ("12", "riepilogo dei file e archivio ZIP", "RUN_ZIP, SCARICA_FILE"),
           ("14", "test sintetici del repository", "RUN_TESTS")],
          [1.4, 6, 3.6])}
## 3.3 I moduli

I moduli sono {len(H.moduli())} file. La tabella seguente li raggruppa per funzione; la descrizione è la prima frase del commento iniziale
di ogni file, quindi resta allineata al codice.

{H.tabella_moduli()}
## 3.4 Scelte di progetto

- Una sola fonte dei valori predefiniti: il modulo {codice('edh_config.py')} contiene i parametri delle celle «Avanzate» con valore,
  tipo e descrizione; un test controlla che le celle del notebook coincidano.
- Cache su disco per ogni servizio esterno: ogni dato scaricato ha un indice ({codice('indice_cache.json')}) e non si scarica due volte.
- Nessun valore inventato: se un dato manca, la componente è esclusa per quella zona e i pesi si rinormalizzano; il report lo dichiara.
- Trasparenza: ogni sezione registra fonte, licenza e stato nel manifest e nel registro dei servizi ({codice('registro_servizi.json')}).
- Nomi in chiaro: grafici e report usano nomi italiani al posto delle sigle (modulo {codice('edh_labels.py')}).

"""


# ---------------------------------------------------------------------------------------------------- 4
def cap4():
    return f"""# 4. Dati di ingresso e fonti

Questo capitolo elenca i dati che il software scarica o legge. Per ogni dato indica la fonte, la risoluzione, come si usa e che cosa
succede se manca. Le licenze sono nell'Appendice E.

## 4.1 Dati climatici: Climate DT su Earth Data Hub

Il Climate Digital Twin di Destination Earth fornisce simulazioni climatiche globali ad alta risoluzione. Il software usa i dati orari
su una griglia regolare di circa 0,05° (circa 5 km a Roma), per due periodi: storico 1990–2014 e futuro 2015–2049 nello scenario
SSP3-7.0, uno scenario di emissioni elevate. Le variabili usate sono: temperatura dell'aria a 2 m, temperatura di rugiada a 2 m,
componenti del vento a 10 m, precipitazione, radiazione solare e termica (onde lunghe) verso il basso e, se disponibile, la quota della
cella del modello (orografia).

Il software scarica solo le celle che coprono le zone, più un bordo di {num(CFG.predefiniti()['PAD_CELLS'])} cella ({codice('PAD_CELLS')}). Ogni zona riceve i valori
delle celle che la toccano, pesati per l'area di sovrapposizione. Il periodo storico e quello futuro sono simulazioni del modello, non
osservazioni: per questo la sezione 13 confronta lo storico con la rianalisi ERA5 {cit('hersbach')}.

## 4.2 Popolazione e territorio

- Popolazione e anziani: sezioni di censimento ISTAT 2021 {cit('n_censimento', 'd_istat')}. Densità di popolazione [ab/km²] e quota di
  residenti con 65 anni e oltre [%]. Le sezioni fittizie dell'ISTAT (senza dimora, zone in contestazione) sono escluse di base
  ({codice('SEZIONI_FITTIZIE = "escludi"')}): hanno residenti ma un'area convenzionale e falserebbero la densità; il numero di persone escluse è dichiarato.
- Impermeabilizzazione: Copernicus High Resolution Layer Imperviousness Density (CLMS) con la chiave CLMS_SERVICE_KEY {cit('d_clms', 'd_clms_policy')};
  senza chiave si usa il consumo di suolo dell'Istituto superiore per la protezione e la ricerca ambientale (ISPRA) come approssimazione,
  dichiarata nel report.
- Copertura arborea: Copernicus Tree Cover Density (TCD), anno scelto in automatico ({codice('TCD_YEAR = "auto"')}).
- Funzioni sensibili: ospedali (dati aperti del Ministero della Salute) {cit('d_salute')}, scuole e strutture per anziani (OpenStreetMap
  e Overture Maps) {cit('d_osm', 'd_overture')}. La release di Overture Maps Places è scelta all'esecuzione ({codice('OVERTURE_RELEASE = \\"auto\\"')}):
  l'ultima release con il tema places dal catalogo STAC ufficiale {cit('d_overture_stac')}, con l'esito in cache per 7 giorni e, se il catalogo non risponde,
  l'elenco anonimo del bucket; se anche questo fallisce si usa una release predefinita di ripiego e il report lo dichiara. Una release fissa (per ripetere
  un'analisi con gli stessi dati) non viene mai sostituita: se Overture l'ha rimossa dal bucket, il report e il manifest riportano un avviso. Release usata, modo e
  metodo di scoperta sono nel manifest e nel report. Le letture di Overture su S3 sono protette contro i blocchi di rete: tempo massimo di ogni lettura
  ({codice('OVERTURE_TIMEOUT_S')}, 180 s; oltre, la query è interrotta e la connessione chiusa), impostazioni di rete di DuckDB per richiesta (tempo massimo in secondi,
  tentativi e attese interne; nomi nella documentazione di configurazione di DuckDB, https://duckdb.org/docs/current/configuration/overview) e nuovi tentativi
  ({codice('OVERTURE_TENTATIVI')}, 3, con attese {codice('OVERTURE_ATTESA_S')} di 10, 30 e 60 s) solo per errori di rete, timeout o interruzione, ciascuno con una
  connessione nuova e un messaggio a video; un errore di query o una release inesistente non si ripete. Un rettangolo grande è diviso in tessere con una cache
  per tessera ({codice('OVERTURE_MAX_AREA_KM2')}), così un nuovo tentativo riparte dalle tessere mancanti. Se tutti i tentativi falliscono Overture è in errore
  (motivo e numero di tentativi nel report e nel manifest) e la pipeline prosegue con i ripieghi: scuole e strutture per anziani da OpenStreetMap, ospedali dall'elenco
  del Ministero e da OpenStreetMap per nome; lo stesso vale per le letture DuckDB di GlobalBuildingAtlas LoD1. Ogni categoria ha un peso per punto; la somma pesata si divide per l'area della zona
  (funzioni pesate per km², paragrafo 7.3). Ogni ospedale dell'elenco è localizzato in quest'ordine: coordinate manuali
  ({codice('COORDINATE_MANUALI_OSPEDALI')}), indirizzo (Nominatim), Overture per nome, infine ricerca per nome su OpenStreetMap
  ({codice('OSPEDALI_OSM_NOME')}: una piccola richiesta Overpass con cache sul rettangolo delle zone più il margine). Il nome è
  normalizzato (minuscole, senza accenti, punteggiatura e parole generiche come «casa di cura» o «fondazione») e confrontato con
  una somiglianza tra insiemi di parole; si abbina solo con somiglianza ≥ {codice('OSM_NOME_SOGLIA')}, stesso comune, entro
  {codice('OSM_NOME_DISTANZA_M')} se la via è geocodificata e con un distacco di almeno {codice('OSM_NOME_DISTACCO')} punti sul secondo
  candidato. Le strutture trovate così sono «da verificare» nel report e nella mappa (simbolo vuoto); le non trovate restano elencate.
- Mobilità: rete stradale e sosta da OpenStreetMap, fermate del trasporto pubblico, punti di ricarica dalla Piattaforma Unica Nazionale
  (PUN) {cit('d_pun')}, taxi; se è disponibile un feed GTFS, anche le partenze per ora. Le richieste a OpenStreetMap (Overpass) usano gli
  stessi server della sezione 5b ({codice('OVERPASS_MIRRORS')}): se uno risponde con un errore si prova il successivo.
  Un rettangolo (zone più margine) più grande di {codice('OSM_MAX_AREA_KM2')} non ferma più la pipeline: si divide in tessere di lato al massimo
  15 km (area al massimo {codice('OSM_MAX_AREA_KM2')}), si interrogano solo quelle che toccano le zone più il margine, una alla volta con una pausa
  di 2 s, al massimo {codice('OSM_MAX_TESSERE')}; ogni tessera ha la sua cache (nessun secondo download), i risultati si uniscono eliminando i
  duplicati per id OSM. Se una tessera non risponde le altre proseguono, l'esito è dichiarato parziale con le tessere mancanti nel manifest
  (voce {codice('osm_tessere')}) e nel report, e un conteggio nullo non prova l'assenza di strutture. Oltre il tetto di tessere si interrogano quelle
  con più superficie di zona e le altre sono dichiarate mancanti, con la stima del tempo. Provato con risposte simulate, non su Overpass reale.
- Terreno: modello digitale del terreno TINITALY a 10 m dell'Istituto nazionale di geofisica e vulcanologia (INGV) {cit('d_tinitaly', 'tarquini2007', 'tarquini2012')};
  fuori Italia o se il servizio non risponde, Copernicus DEM a 30 m {cit('d_copdem')}, che però è un modello della superficie (include
  edifici e alberi).
- Edifici e ombra: Global Building Atlas (GBA), edifici con altezza (LoD1) {cit('d_gba')}, oppure file propri dell'utente.
- Copertura erbacea e corpi idrici: Copernicus (Herbaceous Cover, HER, e High Resolution Water Layer, HRWL) e OpenStreetMap
  (sezione 5f), solo descrittivi. Con l'anno «auto» si usa l'ultimo anno pubblicato nel catalogo. Se manca, HER prova gli anni precedenti
  e HRWL le edizioni 2024 e 2021; la sezione dichiara l'anno usato.

## 4.3 Osservazioni satellitari e radiazione

- Sentinel-2 L2A (indice di vegetazione NDVI) e Landsat 8-9 (temperatura superficiale, LST) dal Copernicus Data Space Ecosystem {cit('cdse_doc', 'd_cdse', 'd_landsat')}.
  Sono descrittivi: non entrano nel rischio, salvo il verde da NDVI se l'utente gli assegna un peso.
- Con {codice('SENTINEL_RASTER')} (predefinito {codice('True')}) la sezione 5e scarica anche NDVI e temperatura superficiale come raster per
  la mappa 7b. Usa la Process API: una sola immagine estiva composita dell'ultimo anno concluso (NDVI Sentinel-2 a 10 m, LST Landsat a
  30 m di giorno, SLSTR a 1 km di notte), salvata in cache. Prima di ogni richiesta stima le Processing Unit (PU) e la salta, dichiarandolo,
  se il costo supera il tetto {codice('SENTINEL_PU_MAX')}.
- Risoluzione e Processing Unit (dal 14/12/2026): l'NDVI resta a 10 m. Se la stima, corretta con il rapporto tra PU lette e stimate delle richieste già
  fatte, supera il tetto, il passo cresce al minimo necessario per stare nel budget (10, 20 o 30 m), prima per l'albedo e poi per l'NDVI; le serie della
  temperatura superficiale non cambiano. Un'area che sta nel budget resta a 10 m. Il passo usato per ogni indicatore, le PU stimate e quelle lette e l'elenco
  delle richieste (indicatore, zona, anno, stato, motivo) sono nel report, nel manifest e nella cella 5e. Il tetto conta il maggiore tra stima e PU lette.
  Il consumo reale di PU a 20 e 30 m non è provato.
- Albedo a onde corte da Sentinel-2 ({codice('ALBEDO_FONTE')} = {codice('"sentinel2"')}, predefinito): la stessa richiesta dell'NDVI porta una seconda
  banda con l'albedo, calcolata con i coefficienti di Bonafoni e Sekertekin {cit('bonafoni2020')} sulle bande B02, B03, B04, B08, B11 e B12
  (errore quadratico medio dichiarato circa 0,02, superficie lambertiana e cielo sereno). La media d'area dei pixel validi di ogni zona
  sostituisce l'albedo della cella del modello nella radiazione riflessa dal suolo della temperatura media radiante (circa 4 K ogni 0,1 di
  albedo al sole di mezzogiorno). Vale negli indicatori per coppia zona-cella (con la correzione di quota applicata o, se manca, con DT = 0: temperature della cella) e con la
  radiazione; senza credenziali, quota o pixel validi resta l'albedo del modello e il report lo dichiara. Dal 14/12/2026 anche la WBGT di Liljegren la usa come albedo del suolo (al posto del valore fisso 0,45), se {codice('WBGT_ALBEDO_SUOLO')} è acceso (predefinito); senza albedo di zona resta 0,45.
  Il report ha una sezione con mappa, tabella per zona e confronto prima e dopo; la 7b ha il livello «Albedo (Sentinel-2)». Con
  {codice('ALBEDO_FONTE = "modello"')} il comportamento è quello precedente. Non provata con dati Sentinel-2 reali.
- Tabella per classe di superficie ({codice('ALBEDO_FONTE = \"tabella\"')}, e ripiego di {codice('\"sentinel2\"')}): il modulo {codice('edh_superfici.py')} ha una tabella
  per sei classi WorldCover (alberi, arbusti, prato e coltivo, costruito, suolo nudo, acqua) con albedo ed emissività basso, centro e alto, ciascuna con
  fonte e nota. L'albedo viene dalle zone climatiche locali {cit('stewart_oke2012')}, dal rapporto LBL per il costruito {cit('bretz1992')}, da Oke {cit('oke1987')}
  e dai valori predefiniti di SOLWEIG {cit('umep_solweig')}; l'emissività dalle classi MODIS di banda 31 {cit('snyder1998')}. I centri sono scelte di progetto
  (punto medio, 0,15 per il costruito); le corrispondenze tra classi WorldCover, LCZ e IGBP sono ipotesi dichiarate nel report. Per ogni zona si leggono le frazioni
  di classe dal ritaglio WorldCover già in cache (se non c'è, una sola lettura dei tasselli pubblici) {cit('d_worldcover')} e si calcola α = Σ f α_c con la banda
  basso-alto. Con {codice('\"sentinel2\"')} la tabella vale solo per le zone senza Sentinel-2, prima del modello. Il report mostra la tabella, le frazioni, il confronto tra
  Sentinel-2, tabella e albedo del modello e la sensibilità della temperatura media radiante alla banda. Un file CSV o JSON dell'utente
  ({codice('ALBEDO_TABELLA_FILE')}) sostituisce le classi presenti. L'emissività per classe entra nella LST dal 13/12/2026 (vedi sotto); il valore 0,964 del costruito non cambia.
  Non provata con una zona reale.
- Emissività del costruito ({codice('EMISSIVITA_COSTRUITO')} = {codice('\"auto\"')}, predefinito): nella temperatura superficiale diurna di Landsat l'emissività
  non è più solo quella di Sobrino da NDVI. Per ogni pixel di 30 m si calcola la quota costruita f dai pixel di 10 m di una fonte scelta con una
  catena, nell'ordine: (1) la densità di impermeabilizzazione 2024 di Copernicus (HRL Imperviousness Density, 0-100 %, f = densità / 100) {cit('d_clms_imd')},
  con la stessa chiave e la stessa cache dell'impermeabilizzazione della sezione 5; (2) il consumo di suolo ISPRA 2024, solo Italia {cit('d_ispra_consumo')},
  già in cache, dove conta come costruito il consumo permanente (edifici, strade pavimentate, ferrovia, aeroporti, porti, altre aree impermeabili o
  pavimentate, serre pavimentate, discariche) e non il consumo reversibile, le rotonde e gli svincoli e le coperture non consumate {cit('ispra_definizioni')};
  (3) la mappa ESA WorldCover 2021 di classe «Built-up» {cit('d_worldcover')}, ripiego finale e unica fonte fuori dall'Italia. Vince la prima fonte che
  copre tutte le zone; una fonte non disponibile (per esempio senza chiave CLMS) è saltata in silenzio e il motivo è nel manifest e nel report, con la
  fonte usata e l'anno. Si usa ε = f x 0,964 + (1 - f) x ε di Sobrino, qualunque sia la fonte. Il valore 0,964
  (intervallo 0,956-0,972) è la media della classe urbana nella banda 10 di Landsat {cit('ranjbar2025', 'snyder1998')}. La LST è ricalcolata alla stessa
  temperatura di brillanza: per un pixel interamente costruito sono circa 0,5 K in più a 320 K, e 0,008 su ε valgono circa 0,6 K. Il valore di zona
  (mediana pluriennale) riceve la differenza media pixel per pixel dell'ultima estate e la SUHI è ricalcolata; la LST notturna Sentinel-3 (1 km) resta
  invariata. Il report ha una sezione con tabella prima e dopo per zona e limiti della fonte usata; la 7b ha il livello «Quota costruita». È un valore di
  classe e non di materiale; la validazione del prodotto Copernicus 2024 è indicata come in sospeso, il consumo di suolo è binario a 10 m e la mappa
  WorldCover è del 2021 con accuratezza globale 76,7 %. Con {codice('EMISSIVITA_COSTRUITO = \"nessuno\"')}, o se nessuna fonte è disponibile, il
  comportamento è quello precedente e il report lo dichiara. LST e SUHI non entrano nel rischio. Non provata con dati Landsat reali né con il servizio
  CLMS reale.
- Emissività per classe nella LST ({codice('EMISSIVITA_CLASSI = \"tabella\"')}, predefinito dal 13/12/2026): la parte non costruita del pixel non usa più l'emissività
  di Sobrino da NDVI ma la media, sui pixel WorldCover di 10 m dentro il pixel di 30 m, delle emissività della tabella per classe di superficie (alberi, arbusti, prato
  e coltivo, suolo nudo, acqua), cioè ε = f x 0,964 + (1 - f) x ε delle classi. Il costruito di WorldCover non conta in questa media, perché la quota costruita viene dalla catena
  delle fonti. Se i pixel non costruiti di classi tabulate sono meno del 10 % o WorldCover non è disponibile, nel pixel resta Sobrino e il report lo dichiara. Le emissività sono
  quelle della banda 31 di MODIS {cit('snyder1998')}, non della banda 10 di Landsat, e le corrispondenze tra le classi IGBP e quelle di WorldCover per arbusti, prato e coltivo
  e suolo nudo sono ipotesi. Il report ha una sezione con tabella per zona. Con {codice('EMISSIVITA_CLASSI = \"nessuna\"')} la parte non costruita torna a Sobrino.
  Non provata con dati Landsat reali.
- CAMS solar radiation time-series dall'Atmosphere Data Store {cit('d_cams', 'd_cams_licenza')}: radiazione globale e diffusa osservata
  da satellite, usata per tarare la frazione diffusa locale (sezione 5g).

## 4.4 Dati di confronto

- ERA5, rianalisi del Centro europeo per le previsioni meteorologiche a medio termine (ECMWF) {cit('hersbach')}, usata nella sezione 13
  per confrontare le distribuzioni dello storico del Climate DT.

## 4.5 Che cosa succede se un dato manca

Il software non si ferma per un dato facoltativo mancante. La componente si esclude per le zone senza valore, i pesi del suo gruppo si
rinormalizzano sulle componenti presenti e il report lo scrive nella tabella dei pesi effettivi ({codice('pesi_effettivi_zone.csv')}). Un
dato mancante non vale mai zero: per esempio, se mancano i conteggi delle scuole, la zona non ha «zero scuole», ha un dato assente.

## 4.6 Caricamento dei file d'ingresso

Con {codice('AOI_MODE = "file"')} la cella 4a legge le zone con {codice('edh_caricamento.chiedi_zone(AOI_FILE_SENZA_CARICAMENTO)')}
e chiede sempre di caricare il file: non cerca e non riusa file nelle cartelle locali.

- In Colab si apre la finestra di caricamento; in Jupyter o da terminale il notebook chiede il percorso e controlla che esista e abbia
  un'estensione ammessa (3 tentativi; con invio si annulla), poi copia il file (per uno Shapefile anche i file compagni).
- Ogni caricamento va in una sottocartella univoca della cartella di sessione
  ({codice('/content/ingressi/sessione_<data-ora>_<codice>/aoi_<ora>_<codice>/')}): non si confonde con file vecchi della stessa cartella
  e un secondo caricamento non sovrascrive il primo.
- In un'esecuzione non interattiva, o con la variabile d'ambiente {codice('EDH_CARICAMENTO=no')}, non chiede nulla e si ferma con un
  messaggio. Per le esecuzioni riproducibili fuori da Colab l'opzione {codice('AOI_FILE_SENZA_CARICAMENTO')} (Avanzate 4, vuota per
  default) salta la richiesta e usa il file indicato, che deve esistere.
- Formati ammessi: GeoPackage (con più layer si sceglie da un elenco), GeoJSON, Shapefile sciolto (in Colab si selezionano insieme
  {codice('.shp')}, {codice('.dbf')}, {codice('.shx')} e {codice('.prj')}) e ZIP che contiene uno di questi, anche in una sottocartella.
  Le voci dello ZIP con percorsi pericolosi ({codice('../')}, percorsi assoluti, collegamenti) non si estraggono mai.
- Senza {codice('.prj')} si ipotizza EPSG:4326 e lo si dichiara; se le coordinate non sono in gradi la lettura si ferma con un errore.
- Le zone sono riproiettate in EPSG:4326, le geometrie non valide sono riparate, punti e linee sono esclusi con un avviso e l'area totale
  deve essere maggiore di zero.
- L'identificativo della zona è la prima colonna con valori univoci tra {", ".join(codice(c) for c in CL.ID_COL_CANDIDATE)}
  ({codice('edh_climate.ID_COL_CANDIDATE')}); se non c'è, le zone si numerano Z01, Z02, …

Per gli altri file d'ingresso il comportamento resta quello di prima: un percorso esistente si usa senza chiedere e il file si chiede
solo quando l'opzione è attiva e il file manca: impermeabilizzazione
({codice('IMPERVIOUS_TIF_PATH')}, cella 5), fonti ufficiali delle funzioni sensibili (Avanzate 5b), edifici o raster delle altezze con
{codice('SHADE_SOURCE = "file"')} (Avanzate 5c), punti di ricarica PUN e feed GTFS (Avanzate 5d), immagine dell'inquadramento e rapporto
di validazione (Avanzate 11). Un parametro vuoto vuol dire opzione non attiva: non si chiede nulla. Provato in sandbox con file sintetici,
con Colab e terminale simulati; {stato('no')} nel Colab reale.

"""


# ---------------------------------------------------------------------------------------------------- 5
def _tab_config():
    gruppi = {}
    for gruppo, nome, val, spec, comm in H.config_principale():
        gruppi.setdefault(gruppo, []).append((H.grezzo(codice(nome)), H.valore(val), H.tipo_param(spec), comm or DESCR.get(nome, "")))
    out = []
    for gruppo, righe in gruppi.items():
        out.append(tabella(f"Cella «Configurazione dell'analisi», gruppo «{gruppo}»: parametri e valori predefiniti letti dal notebook (cella c00cfg001).",
                           ["Parametro", "Predefinito", "Tipo", "Significato"], righe, [3.7, 2.0, 2.4, 4.6]))
    return "".join(out)


DESCR = {
    "AOI_MODE": "modo di definire l'area: coordinate e raggio, indirizzo, disegno su mappa, file con le zone, testo GeoJSON",
    "LAT": "latitudine del centro [gradi decimali]",
    "LON": "longitudine del centro [gradi decimali]",
    "BUFFER_KM": "raggio attorno al punto [km]; il controllo accetta valori fino a 50 km",
    "ADDRESS": "indirizzo da cercare su OpenStreetMap (modo «indirizzo»)",
    "GEOJSON_TEXT": "testo GeoJSON su una riga (modo «geojson»)",
    "HIST_START": "primo anno del periodo storico (1990–2014)",
    "HIST_END": "ultimo anno del periodo storico",
    "FUT_START": "primo anno del periodo futuro (2015–2049, scenario SSP3-7.0)",
    "FUT_END": "ultimo anno del periodo futuro",
    "WITH_RADIATION": "calcola radiazione solare, temperatura media radiante e indicatori al sole",
    "WITH_UTCI": "calcola l'indice UTCI (più lento)",
    "IMPERVIOUS_TIF_PATH": "GeoTIFF dell'impermeabilizzazione; vuoto = scarico automatico da CLMS o approssimazione ISPRA",
    "SHADE_SOURCE": "fonte degli edifici per l'ombra: GBA, GBA con altezze, file propri, nessuna",
    "LOCATION_NAME": "nome dell'area nei titoli",
    "REPORT_TITLE": "titolo del report Word (predefinito: report sull'adattamento climatico)",
    "REPORT_LAYOUT": "impaginazione del report: compatto (tabelle e piccoli multipli, schede in appendice) o completo (schede nel corpo)",
    "AUTHOR": "autore nel report",
    "BASEMAP_SOURCE": "sfondo delle mappe (servizi Esri)",
    "IMG_DPI": "risoluzione delle immagini; sopra 150 cresce molto la memoria usata",
    "OUTDIR": "cartella degli output",
    "DATI_DIR": "cartella dei dati aperti scaricati",
}


def cap5():
    sez = H.sezioni_avanzate()
    avanzate = "".join(H.tabella_sezione(s) for s in sez)
    sa = H.sempre_attivi()
    return f"""# 5. Configurazione

## 5.1 Dove si configura

La configurazione si fa in due posti.

- La cella «Configurazione dell'analisi», in cima al notebook: area, periodi, dati del territorio, mappe e report, tutti i pesi del
  modello, sezioni da eseguire, cartelle. Basta questa cella per un primo calcolo.
- Le celle «Avanzate – sezione X», sopra ogni sezione: range, cache, server, memoria. I valori predefiniti vanno bene nella maggior parte
  dei casi. Ogni cella chiama {codice('CFG.applica')}, che controlla i valori e li rende disponibili alla sezione.

La cella di configurazione controlla subito i valori: periodo storico tra 1990 e 2014, futuro tra 2015 e 2049, anno iniziale non oltre
quello finale, coordinate valide, raggio tra 0 e 50 km, testo presente per i modi «indirizzo» e «geojson». Se qualcosa non va, si ferma
con un messaggio che spiega l'errore.

## 5.2 Cella di configurazione

{_tab_config()}
Esempio. Per studiare un quartiere di Milano con un raggio di 2 km e lo stesso periodo futuro:
{codice('AOI_MODE = "coordinate"')}, {codice('LAT = 45.4642')}, {codice('LON = 9.1900')}, {codice('BUFFER_KM = 2.0')}. Con
{codice('AOI_MODE = "coordinate"')} il software crea una griglia di zone attorno al punto; con un file proprio le zone sono quelle del file.

## 5.3 Opzioni sempre attive

Alcune opzioni non sono più modificabili: sono sempre attive perché danno gli stessi risultati con meno risorse o perché le sezioni
relative si saltano da sole quando manca un Secret.

{tabella("Opzioni sempre attive (edh_config.SEMPRE_ATTIVI).", ["Opzione", "Valore", "Che cosa vuol dire"],
          [(H.grezzo(codice(k)), num(v), d) for k, v, d in sa], [2.2, 1, 8])}
## 5.4 Celle «Avanzate»

Le tabelle seguenti riportano tutti i parametri delle celle «Avanzate», sezione per sezione, letti da {codice('edh_config.SEZIONI')}.
Per cambiare un valore si modifica la cella «Avanzate» sopra la sezione e si riesegue la sezione. Nella sezione 2 basta rieseguire la sola cella
«Avanzate» per {codice('PARALLELO_DOWNLOAD')}, {codice('CACHE_CHUNK_EDH')}, {codice('CACHE_CHUNK_MAX_GB')}, {codice('LETTURA_THREAD_IO')}, {codice('SCADENZE_SERVIZI_GIORNI')}, {codice('OSM_MAX_AREA_KM2')} e {codice('OSM_MAX_TESSERE')} (i moduli leggono i valori a ogni chiamata);
{codice('DATI_DIR')}, {codice('NOMI_IN_CHIARO')}, {codice('SCALA_COLORI')}, {codice('CACHE_SU_DRIVE')} e {codice('RUN_CMCC')} richiedono di rieseguire anche la cella 2, che installa i ganci e la cartella della cache.

{avanzate}
## 5.5 Pesi personalizzati

Due parametri accettano un dizionario Python:

- {codice('PESI_INDICATORI')} cambia il peso di uno o più indicatori dentro i sotto-indici di pericolo. Esempio:
  {codice('{"rx1day": 0.4}')}. Gli altri indicatori del sotto-indice restano ai valori predefiniti; un nome sconosciuto è un errore.
- {codice('PESI_MOBILITA')} cambia i pesi degli indicatori di mobilità. Esempio: {codice('{"mob_strade_km_km2": 0.5}')}.

Un peso 0 esclude la componente. I pesi di un gruppo non devono sommare a 1: il software li divide per la loro somma. Per esempio in E i
pesi predefiniti sono 0,5 + 0,5 + 0,05 = 1,05, quindi la densità vale 0,5 / 1,05 = 47,6 % di E.

"""


# ---------------------------------------------------------------------------------------------------- 6
def cap6():
    t = CL.THR
    return f"""# 6. Indicatori climatici e formule

Questo capitolo spiega le formule principali. Per ognuna indica i simboli, le unità e la fonte. Il catalogo completo, con tutte le
formule che il report dichiara, è nell'Appendice B. Nelle formule le temperature sono in gradi Celsius (°C) salvo dove indicato.

## 6.1 Dal dato orario alla zona

Il software lavora su serie orarie. Per ogni cella e ogni ora calcola le grandezze derivate (umidità, indici di comfort); poi calcola gli
indicatori annuali (per esempio le ore all'anno sopra una soglia) e ne fa la media sugli anni del periodo. Il valore della zona è la media
delle celle che la toccano, pesata per l'area di sovrapposizione. Il confronto tra futuro e storico è la differenza delle due medie.

{formula(r"\bar{{x}}_{{z}} = \frac{{\sum_{{c}} a_{{zc}}\, \bar{{x}}_{{c}}}}{{\sum_{{c}} a_{{zc}}}} \qquad \Delta x = \bar{{x}}_{{\text{{futuro}}}} - \bar{{x}}_{{\text{{storico}}}}".replace("{{", "{").replace("}}", "}"),
          [r"\(\bar{x}_c\): media dell'indicatore sugli anni del periodo nella cella c", r"\(a_{zc}\): area di sovrapposizione tra la zona z e la cella c [km²]"],
          "pesatura per area delle celle (edh_pesature, edh_gridarea)")}
## 6.2 Soglie degli indicatori di base

Gli indicatori più semplici contano i giorni o le ore oltre una soglia. Le soglie sono nel modulo {codice('edh_climate.py')} e seguono le
definizioni del gruppo di esperti ETCCDI {cit('etccdi', 'etccdi27')}, dove esistono.

{H.tabella_soglie()}
Esempio. Le notti tropicali sono i giorni con temperatura minima sopra {num(t['tropical_night'])} °C. Se in un anno 34 giorni hanno Tmin
maggiore di 20 °C, l'indicatore vale 34 per quell'anno; la media sui 25 anni dello storico è il valore del periodo.

## 6.3 Gradi-giorno

I gradi-giorno misurano il fabbisogno di riscaldamento e raffrescamento. Il software calcola due definizioni: quella semplice con le basi
di Tabella precedente e quella di Eurostat {cit('eurostat_dd')}.

{formula(r"\text{HDD}_{\text{Eurostat}} = \sum_{d:\,T_m \le 15} (18 - T_m) \qquad \text{CDD}_{\text{Eurostat}} = \sum_{d:\,T_m \ge 24} (T_m - 21)",
          [r"\(T_m\): temperatura media giornaliera [°C]", "la somma è sui giorni d dell'anno che rispettano la condizione"],
          f"Eurostat, gradi-giorno nrg_chdd_a {cit('eurostat_dd')}", "°C·giorno")}
Esempio. Un giorno con temperatura media 27 °C aggiunge 27 − 21 = 6 gradi-giorno di raffrescamento Eurostat. Un giorno con 23 °C non
aggiunge nulla, perché è sotto la soglia di 24 °C.

## 6.4 Umidità relativa

L'umidità relativa si ricava dalla temperatura dell'aria e da quella di rugiada con la formula di Magnus, coefficienti di Sonntag
{cit('wmo8', 'sonntag')}.

{formula(r"e_s(T) = 6.112\, \exp\!\left(\frac{17.62\, T}{243.12 + T}\right) \qquad \text{RH} = 100\, \frac{e_s(T_d)}{e_s(T)}",
          [r"\(T\): temperatura dell'aria [°C]", r"\(T_d\): temperatura di rugiada [°C]", r"\(e_s\): pressione di vapore saturo [hPa]",
           r"\(\text{RH}\): umidità relativa [%], limitata a 0–100"],
          f"WMO-No. 8 e Sonntag 1990 {cit('wmo8', 'sonntag')}")}
Esempio. Con T = 30 °C e Td = 20 °C: es(30) = 42,4 hPa, es(20) = 23,4 hPa, quindi RH = 100 · 23,4 / 42,4 ≈ 55 %.

## 6.5 Indici di caldo percepito

### Heat Index

L'Heat Index del National Weather Service statunitense (NWS) stima la temperatura percepita all'ombra con vento debole. Si calcola in
gradi Fahrenheit (°F) con la regressione di Rothfusz {cit('rothfusz')}, poi si converte in °C.

{formula(r"\begin{aligned} \text{HI} = {} & -42.379 + 2.04901523\,T + 10.14333127\,R - 0.22475541\,T R \\ & - 0.00683783\,T^2 - 0.05481717\,R^2 + 0.00122874\,T^2 R \\ & + 0.00085282\,T R^2 - 0.00000199\,T^2 R^2 \end{aligned}",
          [r"\(T\): temperatura dell'aria [°F]", r"\(R\): umidità relativa [%]"],
          f"Rothfusz 1990, NWS {cit('rothfusz')}; sotto 80 °F si usa la formula semplice di Steadman {cit('steadman79')}, con le correzioni NWS per umidità molto bassa o molto alta")}
{formula(r"\text{HI}_{\text{semplice}} = 0.5\,\left[T + 61 + 1.2\,(T - 68) + 0.094\,R\right]", [r"\(T\) in °F, \(R\) in %"], f"NWS {cit('rothfusz')}")}
Esempio. Con 32 °C (89,6 °F) e 60 % di umidità l'Heat Index vale circa 105 °F, cioè circa 41 °C: si percepisce un caldo molto più forte
della temperatura dell'aria.

### Humidex

{formula(r"\begin{aligned} e &= 6.11\, \exp\!\left[5417.753 \left(\frac{1}{273.16} - \frac{1}{273.15 + T_d}\right)\right] \\ \text{Humidex} &= T + 0.5555\,(e - 10) \end{aligned}",
          [r"\(e\): pressione di vapore [hPa]", r"\(T, T_d\): temperatura dell'aria e di rugiada [°C]"],
          f"Masterton e Richardson 1979, Environment Canada {cit('humidex')}")}
### Temperatura apparente

{formula(r"\text{AT} = T + 0.33\,e - 0.70\,v - 4.00 \qquad e = \frac{\text{RH}}{100}\, 6.105\, \exp\!\left(\frac{17.27\,T}{237.7 + T}\right)",
          [r"\(v\): velocità del vento a 10 m [m/s]", r"\(e\): pressione di vapore [hPa]"],
          f"Steadman 1984, Australian Bureau of Meteorology {cit('steadman84', 'bom_at')}")}
## 6.6 Temperatura di bulbo umido e WBGT

La temperatura di bulbo umido psicrometrico Tw si calcola con la formula empirica di Stull {cit('stull')}, valida per umidità tra 5 e 99 %.
Serve agli indicatori sul bulbo umido e al metodo WBGT «approssimato».

{formula(r"\begin{aligned} T_w = {} & T\,\arctan\!\left[0.151977\,(\text{RH} + 8.313659)^{1/2}\right] + \arctan(T + \text{RH}) - \arctan(\text{RH} - 1.676331) \\ & + 0.00391838\,\text{RH}^{3/2}\arctan(0.023101\,\text{RH}) - 4.686035 \end{aligned}",
          [r"\(T\) [°C]", r"\(\text{RH}\) [%], limitata a 5–99", r"arcotangenti in radianti"], f"Stull 2011 {cit('stull')}")}
Il Wet Bulb Globe Temperature (WBGT) misura lo stress da caldo per chi lavora o fa attività fisica, secondo la norma ISO 7243
{cit('iso7243')}. Al sole entra la temperatura di globo Tg; all'ombra, cioè senza carico solare, Tg coincide con la temperatura dell'aria.

{formula(r"\text{WBGT}_{\text{sole}} = 0.7\,T_{nw} + 0.2\,T_g + 0.1\,T_a \qquad \text{WBGT}_{\text{ombra}} = 0.7\,T_{nw} + 0.3\,T_a",
          [r"\(T_{nw}\): temperatura di bulbo umido naturale [°C]", r"\(T_g\): temperatura del globo nero [°C]", r"\(T_a\): temperatura dell'aria [°C]"],
          f"ISO 7243:2017 {cit('iso7243')}")}
Il metodo si sceglie con {codice('WBGT_METODO')} nella cella «Avanzate – sezione 6» (predefinito {codice(CFG.predefiniti()['WBGT_METODO'])}).

- {codice('liljegren')}: Tnw e Tg vengono dal bilancio di energia dello stoppino bagnato e del globo nero, con radiazione globale e
  diretta, vento e pressione (modulo {codice('edh_wbgt_liljegren.py')}) {cit('liljegren')}. È il metodo di riferimento usato anche dal KNMI e da Kong e
  Huber (2022, https://doi.org/10.1029/2021EF002334).
- {codice('approssimato')}: la formula delle versioni precedenti all'11/12/2026. Tnw è sostituita dal bulbo umido psicrometrico di Stull
  e Tg viene dalla temperatura media radiante (paragrafo 6.8). Al sole sottostima il WBGT di circa 3–4 °C; resta per i confronti.

Il bilancio del globo nero, risolto per Tg in kelvin, è:

{formula(r"\begin{aligned} T_g^4 = {} & \tfrac{1}{2}\left(\varepsilon_a + \varepsilon_s\right) T_a^4 - \frac{h_g}{\sigma\,\varepsilon_g}\,(T_g - T_a) \\ & + \frac{S}{2\,\sigma\,\varepsilon_g}\,(1 - \alpha_g)\left[f_{\text{dir}}\left(\frac{1}{2\cos z} - 1\right) + 1 + \alpha_s\right] \end{aligned}",
          [r"\(S\): radiazione globale orizzontale GHI [W/m²]", r"\(f_{\text{dir}}\): quota diretta della radiazione, limitata a 0–0,9 (0 se \(\cos z < 0.00873\))",
           r"\(z\): angolo zenitale", r"\(\varepsilon_a = 0.575\,e_a^{0.143}\): emissività dell'atmosfera (\(e_a\) in hPa); \(\varepsilon_s = 0.999\): del suolo; \(\varepsilon_g = 0.95\): del globo",
           r"\(\alpha_g = 0.05\): albedo del globo (non è l'albedo del suolo); \(\alpha_s\): albedo del suolo, 0.45 di Liljegren et al. (2008) oppure l'albedo di zona (Sentinel-2, tabella) con WBGT_ALBEDO_SUOLO acceso", r"\(h_g\): coefficiente di scambio convettivo di una sfera di 5,08 cm [W/(m²K)]"],
          f"Liljegren et al. 2008 {cit('liljegren')}")}
Il bulbo umido naturale segue il bilancio dello stoppino, un cilindro bagnato di 7 mm di diametro e 25,4 mm di lunghezza:

{formula(r"T_{nw} = T_a - \frac{L}{c_p}\,\frac{M_w}{M_a}\,\frac{e_w(T_{nw}) - e_a}{p - e_w(T_{nw})}\left(\frac{\mathrm{Pr}}{\mathrm{Sc}}\right)^{0.56} + \frac{F_{\text{rad}}}{h_w}",
          [r"\(L\): calore latente di evaporazione [J/kg]", r"\(e_w, e_a\): pressione di vapore saturo alla superficie dello stoppino e pressione di vapore dell'aria [hPa]",
           r"\(p\): pressione dell'aria [hPa], dalla quota con l'atmosfera standard o 1013,25 hPa", r"\(\mathrm{Pr}, \mathrm{Sc}\): numeri di Prandtl e di Schmidt",
           r"\(M_w, M_a\): masse molari dell'acqua e dell'aria secca", r"\(F_{\text{rad}}\): radiazione netta assorbita dallo stoppino [W/m²]; \(h_w\): coefficiente di scambio convettivo del cilindro"],
          f"Liljegren et al. 2008 {cit('liljegren')}")}
Le due equazioni si risolvono per iterazione di punto fisso, fino a una differenza di 0,02 K tra due passi. Il vento a 10 m del modello si
porta a 2 m con un profilo di potenza: l'esponente urbano, tra 0,15 e 0,30, dipende dalla classe di stabilità di Pasquill. All'ombra si usa
il profilo neutro (esponente 0,25). Il codice è scritto dalle equazioni dell'articolo. Il pacchetto thermofeel dell'ECMWF (licenza
Apache-2.0, https://github.com/ecmwf/thermofeel) serve solo nei test, come riferimento indipendente: su 3.000 campioni la differenza
massima è di 4 · 10⁻¹³ °C ({stato('sandbox')}). Il modello non conosce edifici e alberi: l'ombra è solo l'assenza di radiazione solare.
{codice('WBGT_ALBEDO_SUOLO')} (Avanzate, sezione 6; predefinito {codice(str(CFG.predefiniti()['WBGT_ALBEDO_SUOLO']))}) sceglie l'albedo del suolo nella radiazione riflessa di globo e stoppino: acceso, dove la zona ha un'albedo di Sentinel-2 o della tabella per classe si usa quella (la stessa di Tmr e UTCI, riflessa = albedo · GHI), altrimenti 0,45 come Liljegren et al. (2008); spento, 0,45 sempre e risultati identici a quelli precedenti al 14/12/2026. L'albedo del globo (0,05) e dello stoppino (0,4) non cambiano. A parità di condizioni (T 32 °C, UR 40 %, GHI 800 W/m²) un'albedo di 0,2 invece di 0,45 abbassa il WBGT al sole di circa 1,2 °C ({stato('sandbox')}).

Esempio. Con Ta = 34 °C e Tnw = 25 °C il WBGT all'ombra vale 0,7 · 25 + 0,3 · 34 = 27,7 °C, appena sotto la soglia di 28 °C usata per
le ore di stress. In una serie oraria sintetica di tipo romano (giugno–settembre, 5 anni, clima storico) le ore all'anno con WBGT al sole ≥ 28 °C passano da
12,6 con il metodo approssimato a 168,2 con Liljegren ({codice('docs/SAL_2026-12-11_report_wbgt.md')}).

## 6.7 Posizione del sole e radiazione

Per le ore di sole il software calcola la posizione del sole con le serie di Fourier di Spencer e della NOAA {cit('spencer', 'noaa_solar')}.

{formula(r"\Gamma = \frac{2\pi}{365}\left(n - 1 + \frac{h - 12}{24}\right)", [r"\(n\): giorno dell'anno", r"\(h\): ora UTC"], f"Spencer 1971 {cit('spencer')}")}
{formula(r"\begin{aligned} \delta = {} & 0.006918 - 0.399912\cos\Gamma + 0.070257\sin\Gamma - 0.006758\cos 2\Gamma \\ & + 0.000907\sin 2\Gamma - 0.002697\cos 3\Gamma + 0.00148\sin 3\Gamma \end{aligned}",
          [r"\(\delta\): declinazione solare [rad]"], f"Spencer 1971 {cit('spencer')}")}
{formula(r"\begin{aligned} E_t = {} & 229.18\,(0.000075 + 0.001868\cos\Gamma - 0.032077\sin\Gamma \\ & - 0.014615\cos 2\Gamma - 0.040849\sin 2\Gamma) \end{aligned}",
          [r"\(E_t\): equazione del tempo [min]"], f"NOAA {cit('noaa_solar')}")}
{formula(r"\begin{aligned} t_s &= 60\,h + E_t + 4\,\lambda \qquad \omega = \left(\frac{t_s}{4} - 180\right)^{\circ} \\ \cos z &= \sin\varphi\sin\delta + \cos\varphi\cos\delta\cos\omega \end{aligned}",
          [r"\(t_s\): tempo solare vero [min]", r"\(\lambda\): longitudine [°]", r"\(\varphi\): latitudine", r"\(\omega\): angolo orario",
           r"\(z\): angolo zenitale"], f"NOAA {cit('noaa_solar')}")}
I dati orari del Climate DT sono medie o cumulate sull'ora: per questo la posizione del sole si calcola a metà ora, con uno scarto di
+30 minuti (−30 per ERA5). La scelta dello scarto è stata verificata solo su Roma, 1–5 luglio 2010 ({stato('reale')}).

La radiazione extraterrestre su piano orizzontale e l'indice di serenità kt sono:

{formula(r"I_{0h} = S_0\,\left[1 + 0.033\cos\!\left(\frac{2\pi n}{365}\right)\right]\cos z \qquad k_t = \frac{\text{GHI}}{I_{0h}}",
          [r"\(S_0 = 1361\) W/m²: costante solare", r"\(\text{GHI}\): radiazione globale orizzontale [W/m²]", r"\(k_t\) limitato a 0–1,2; ora di giorno se \(\cos z > 0.05\)"],
          f"Duffie e Beckman 2013; Kopp e Lean 2011 {cit('duffie', 'kopp')}")}
La frazione diffusa kd = DHI / GHI si stima con la correlazione di Erbs {cit('erbs')}:

{formula(r"k_d = \begin{{cases}} 1 - 0.09\,k_t & k_t \le 0.22 \\ 0.9511 - 0.1604\,k_t + 4.388\,k_t^2 - 16.638\,k_t^3 + 12.336\,k_t^4 & 0.22 < k_t \le 0.80 \\ 0.165 & k_t > 0.80 \end{{cases}}".replace("{{", "{").replace("}}", "}"),
          [r"\(k_d\): frazione diffusa della radiazione globale"], f"Erbs, Klein e Duffie 1982 {cit('erbs')}")}
Con la chiave ADS la sezione 5g sostituisce la curva di Erbs con una curva locale: per ogni classe di kt larga 0,05 prende la mediana di
kd osservata da CAMS, se la classe ha almeno 30 ore con radiazione extraterrestre di almeno 100 W/m² {cit('schroedter2022', 'qu2017')}.
La radiazione diretta normale è BNI = (GHI − DHI) / cos z, limitata a 1,2 · S0.

{figura('cams_curva_kd_kt.png', "Esempio di curva locale della frazione diffusa kd in funzione dell'indice di serenità kt (sezione 5g), confrontata con Erbs. Dati sintetici.", 14)}
## 6.8 Temperatura media radiante e temperatura di globo

La temperatura media radiante Tmr riassume il calore radiante che arriva al corpo da sole, cielo e superfici. Il software usa il metodo
a sei direzioni semplificato per una persona in piedi {cit('thorsson', 'lindberg')}.

{formula(r"\begin{aligned} S_{\text{str}} &= 0.7\left[0.5\,(D + R) + f_p\,\text{BNI}\right] + 0.97 \cdot 0.5\,(L_d + L_u) \\ T_{mr} &= \left(\frac{S_{\text{str}}}{0.97\,\sigma}\right)^{1/4} - 273.15 \end{aligned}",
          [r"\(D\): radiazione diffusa [W/m²]", r"\(R\): radiazione riflessa dal suolo [W/m²], se manca \(0.2 \cdot \text{GHI}\)",
           r"\(L_d, L_u\): radiazione a onde lunghe dal cielo e dal suolo [W/m²]", r"\(f_p = 0.308 \cos[\beta(0.998 - \beta^2/50000)]\): fattore di proiezione, \(\beta\) elevazione solare [°]",
           r"\(\sigma = 5.67 \cdot 10^{-8}\) W/(m²K⁴)", r"0,7 e 0,97: assorbimento delle onde corte e lunghe del corpo"],
          f"Thorsson et al. 2007; Lindberg et al. 2008 {cit('thorsson', 'lindberg')}")}
All'ombra (sky view factor svf = 0,5) la radiazione diretta è zero, la diffusa è ridotta a D · svf e la radiazione dal cielo si mescola con
quella delle pareti: Ld,ombra = svf · Ld + (1 − svf) · 0,95 σ T⁴. La radiazione riflessa e quella del suolo non sono ridotte.

Con il metodo predefinito di Liljegren la temperatura di globo Tg viene dal bilancio del paragrafo 6.6. Con il metodo WBGT «approssimato»
si ricava invece da Tmr con il bilancio del globo nero di 15 cm {cit('iso7726')}, risolto con 12 passi del metodo di Newton:

{formula(r"T_g^4 + c\,(T_g - T_a) = T_{mr}^4 \qquad c = \frac{1.1 \cdot 10^8\, v^{0.6}}{0.95 \cdot 0.15^{0.4}}",
          [r"temperature in kelvin", r"\(v\): velocità del vento [m/s], almeno 0,3"], f"ISO 7726 {cit('iso7726')}")}
## 6.9 UTCI

L'Universal Thermal Climate Index (UTCI) è la temperatura dell'aria che, in condizioni di riferimento, darebbe al corpo lo stesso stress
termico delle condizioni reali. Dipende da temperatura, umidità, vento e Tmr. Il software usa l'approssimazione polinomiale ufficiale
{cit('utci')} implementata nella libreria pythermalcomfort {cit('pytc')}, con il vento limitato a 0,5–17 m/s.

{H.tabella_utci()}
Esempio. Un'ora con UTCI = 35 °C cade nella classe «caldo forte» e conta nell'indicatore «ore con UTCI ≥ 32 °C».

## 6.10 Ondate di calore: EHF e Lancet

L'Excess Heat Factor (EHF) di Nairn e Fawcett {cit('nairn')} combina un'anomalia rispetto al clima del luogo e una rispetto ai 30 giorni
precedenti (acclimatazione).

{formula(r"\begin{aligned} \text{DMT}_d &= \frac{T_{\max,d} + T_{\min,d+1}}{2} \\ \text{EHI}_{\text{sig}} &= \overline{\text{DMT}}_{d \ldots d+2} - T_{95} \\ \text{EHI}_{\text{acc}} &= \overline{\text{DMT}}_{d \ldots d+2} - \overline{\text{DMT}}_{d-30 \ldots d-1} \end{aligned}",
          [r"\(\text{DMT}\): temperatura media giornaliera secondo Nairn [°C]", r"\(T_{95}\): 95° percentile di DMT nel periodo di riferimento"],
          f"Nairn e Fawcett 2015 {cit('nairn')}")}
{formula(r"\text{EHF} = \text{EHI}_{\text{sig}} \cdot \max(1,\, \text{EHI}_{\text{acc}})",
          ["un giorno è in ondata di calore se EHF > 0", "severa se EHF ≥ EHF85 (85° percentile degli EHF positivi), estrema se EHF ≥ 3 · EHF85"],
          f"Nairn e Fawcett 2015 {cit('nairn')}", "°C²")}
L'ondata di calore secondo il Lancet Countdown {cit('lancet')} è una sequenza di almeno 2 giorni (parametro {codice('INDICI_LANCET_MIN_GIORNI')}
nella cella «Avanzate – sezione 6c») con temperatura minima e massima entrambe sopra il 95° percentile.

I percentili di calendario (TX90p, TN90p e simili) usano una finestra di ±2 giorni attorno a ogni giorno dell'anno e il quantile di tipo 8
di Hyndman e Fan {cit('hyndman')}; il periodo di base sono gli ultimi 30 anni dello storico, o tutto lo storico se è più corto
{cit('etccdi', 'climdex')}.

Negli anni interni al periodo di base le soglie contengono l'anno stesso e i conteggi risultano lievemente distorti. Con
{codice('INDICI_BOOTSTRAP_ZHANG')} (Avanzate della sezione 6c, spento per default) TX10p, TX90p, TN10p e TN90p di quegli anni si calcolano con il
bootstrap di Zhang et al. {cit('zhang2005')}: per ciascun anno j della base si ricalcolano le soglie sostituendo j con ognuno degli altri anni e
si fa la media degli n − 1 risultati. Con una base di n anni servono n(n − 1) serie di soglie; WSDI, CSDI, R95pTOT, R99pTOT, EHF e Lancet
restano senza bootstrap. Su una base di 5 anni il risultato coincide con xclim {cit('xclim')}.

## 6.11 Siccità, aridità e viticoltura

L'evapotraspirazione di riferimento si stima con Hargreaves e Samani {cit('hargreaves')} e la radiazione extraterrestre della FAO-56 {cit('fao56')}:

{formula(r"\text{ET}_0 = 0.0023 \cdot 0.408\, R_a\, (T_m + 17.8)\, \sqrt{T_{\max} - T_{\min}}",
          [r"\(R_a\): radiazione extraterrestre giornaliera [MJ/(m²·giorno)]", r"0,408: conversione da MJ/m² a mm di acqua evaporata", r"\(T_m, T_{\max}, T_{\min}\) [°C]"],
          f"Hargreaves e Samani 1985; FAO-56 {cit('hargreaves', 'fao56')}", "mm/giorno")}
{formula(r"\begin{aligned} R_a &= \frac{24 \cdot 60}{\pi} G_{sc}\, d_r \left[\omega_s \sin\varphi \sin\delta + \cos\varphi \cos\delta \sin\omega_s\right] \\ \delta &= 0.409 \sin\!\left(\frac{2\pi J}{365} - 1.39\right) \end{aligned}",
          [r"\(G_{sc} = 0.0820\) MJ/(m²·min)", r"\(d_r = 1 + 0.033\cos(2\pi J/365)\)", r"\(\omega_s = \arccos(-\tan\varphi\tan\delta)\)", r"\(J\): giorno dell'anno"],
          f"FAO-56, equazioni 21–25 {cit('fao56')}", "MJ/(m²·giorno)")}
{formula(r"\text{AI} = \frac{P}{\text{ET}_0} \qquad \text{CWB} = P - \text{ET}_0",
          [r"\(P\): precipitazione annua [mm]", r"\(\text{AI}\): indice di aridità; classi UNEP: iperarido < 0,05, arido < 0,20, semiarido < 0,50, subumido secco < 0,65",
           r"\(\text{CWB}\): bilancio idrico climatico [mm]"], f"UNCCD 2024 {cit('unccd')}")}
Esempio. Con 700 mm di pioggia e 1.100 mm di evapotraspirazione l'indice vale 700 / 1.100 ≈ 0,64: zona subumida secca, appena sotto la
soglia di 0,65; il bilancio idrico è 700 − 1.100 = −400 mm.

Gli indici viticoli sono descrittivi: Winkler (gradi-giorno base 10 °C da aprile a ottobre, regioni con limiti 1.389, 1.667, 1.944 e
2.222 °C·giorno) e Huglin (aprile–settembre, coefficiente di lunghezza del giorno da 1,00 a 1,06 secondo la latitudine, non definito oltre 50°)
{cit('winkler', 'nmsu', 'huglin', 'oiv')}.

Le variabili bioclimatiche BIO1–BIO19 {cit('odonnell2012', 'worldclim')} si calcolano dalla climatologia mensile della finestra: medie mensili
di massima e minima, temperatura media mensile come loro media, precipitazione totale mensile, poi la media degli anni per ciascun mese. I
trimestri sono tre mesi consecutivi, compreso il passaggio dicembre–gennaio. BIO4 è la deviazione standard delle 12 temperature medie in °C,
senza il fattore 100 di WorldClim; BIO15 è il coefficiente di variazione della precipitazione mensile con 1 + media al denominatore (ANUSPLIN).

{formula(r"I_{DM} = \frac{P}{T + 10} \qquad I_{L} = \frac{P}{T} \qquad Q_2 = \frac{2000\, P}{M^2 - m^2}",
          [r"\(P\): precipitazione annua della climatologia [mm]", r"\(T\): temperatura media annua [°C] (Lang solo con T > 0 °C)",
           r"\(M, m\): media delle massime del mese più caldo e delle minime del mese più freddo [K]"],
          f"De Martonne 1926, Lang 1920, Emberger 1930 {cit('demartonne1926', 'lang1920', 'emberger1930')}")}
Le classi dell'indice di De Martonne sono quelle di Baltas {cit('baltas2007')} (arido sotto 10, poi limiti 20, 24, 28, 35 e 55, con 55 ancora «molto umido»); quelle del pluviofattore
di Lang hanno limiti 20, 40, 60, 100 e 160 {cit('cesljar2021')}; i piani del quoziente di Emberger hanno limiti 30, 50 e 90 {cit('pik_indici', 'emberger_ee')}
con la variante invernale dalla minima del mese più freddo (limiti −3, 0, 3, 7 e 10 °C). Il climagramma completo di Emberger, con confini curvi, non è
riprodotto. Le classi si assegnano al valore della climatologia (della cella o della media d'area), mai come media di classi.

Esempio. Con 800 mm di pioggia e 14 °C di media, De Martonne vale 800 / 24 ≈ 33,3 (umido) e Lang 800 / 14 ≈ 57,1 (steppa e savana).

Il regime pluviometrico {cit('rapetti1989')} è la sigla delle iniziali delle stagioni (I inverno con il dicembre precedente, P primavera,
E estate, A autunno) in ordine di precipitazione decrescente: AIPE indica massimo autunnale e minimo estivo. A parità si segue l'ordine
I, P, E, A. È una classe senza ordine: la mappa della sezione 7b non ne mostra la differenza.

Gli indici mensili (sezione 6c, {codice('INDICI_MENSILI')}) sono medie e totali mensili di temperatura e precipitazione, estremi mensili
(TXx, TNx, TXn, TNn, Rx1day, Rx5day), DTR e percentuali mensili sopra o sotto soglia (TX10p, TX90p, TN10p, TN90p), come prevede ETCCDI
{cit('etccdi27')}; gli altri conteggi restano annuali. Il report ne mostra la climatologia d'area, l'Excel i fogli Indici_mensili e
Clima_mensile, la mappa 7b la temperatura media e la precipitazione di ogni mese. Tutte queste grandezze sono definite su normali di 30
anni: sulle finestre brevi della pipeline sono indicative.

Gli indici di siccità standardizzati confrontano le precipitazioni (SPI {cit('mckee1993')}) o il bilancio P − ET0 (SPEI {cit('vicente2010')})
accumulati su 1, 3, 6 e 12 mesi con la distribuzione di quel mese nel periodo di riferimento, e la traducono in un punteggio normale
standard: 0 è la condizione media, valori sotto −1 indicano siccità. Lo SPI usa una gamma con probabilità di accumulo nullo e stima di
Thom {cit('thom1958')}; lo SPEI una log-logistica a momenti pesati in probabilità non distorti {cit('begueria2014')}.

{formula(r"\text{SPI} = \Phi^{-1}\!\left(q + (1-q)\, F_{\Gamma}(x;\, a,\, b)\right) \qquad \text{SPEI} = \Phi^{-1}\!\left(\left[1 + \left(\frac{\alpha}{x - \gamma}\right)^{\beta}\right]^{-1}\right)",
          [r"\(x\): accumulo su n mesi (SPI: P; SPEI: P − ET0) [mm]", r"\(q\): frazione di accumuli nulli del mese", r"\(\Phi^{-1}\): inversa della normale standard"],
          f"McKee et al. 1993; Vicente-Serrano et al. 2010 {cit('mckee1993', 'vicente2010')}")}
I parametri si stimano per ciascun mese del calendario sul periodo di base (gli ultimi 30 anni dello storico) e si applicano anche al
futuro: il futuro è letto con la distribuzione del passato. Con meno di 30 anni il software avvisa, con meno di 10 non calcola. Se
l'asimmetria del mese non permette la log-logistica, lo SPEI ripiega sulla logistica generalizzata (scelta di progetto, dichiarata nel
report). Per ogni finestra il software riporta il minimo annuale e il numero di mesi con indice ≤ −1.

Il Fire Weather Index canadese {cit('vanwagner1987', 'wang2015')} è calcolato a mezzogiorno locale dai dati orari (temperatura,
umidità relativa, vento a 10 m e pioggia delle 24 ore) con i codici FFMC, DMC, DC, ISI, BUI e FWI. La stagione va dal 1° marzo al
31 ottobre e ogni anno riparte dai valori standard 85, 6 e 15. Gli indicatori sono i massimi annuali dei codici e i giorni con FWI
≥ 21,3 (pericolo alto) e ≥ 38,0 (molto alto), classi dell'EFFIS {cit('effis')}. Dal 13/12/2026 lo SPEI a 12 mesi (mesi con indice ≤ −1 e minimo annuo) entra nel sotto-indice «siccità» e il FWI (giorni con FWI ≥ 21,3 e
massimo stagionale) nel sotto-indice «incendi», con range e pesi dichiarati nel capitolo sul rischio; lo SPI, lo SPEI a 1, 3 e 6 mesi e
gli altri codici del FWI restano fuori dal rischio. Non sono provati con dati EDH reali.

## 6.12 Correzione di quota

La cella del modello ha una quota media che può differire molto da quella della zona (per esempio una cella che comprende colline e
pianura). Il software corregge temperatura dell'aria e di rugiada con un gradiente verticale costante, dopo l'eventuale correzione QDM.

{formula(r"\Delta T = -\gamma\, (z_{\text{zona}} - z_{\text{cella}})",
          [r"\(\gamma = 6.5\) K/km: gradiente dell'atmosfera standard (parametro QUOTA_GRADIENTE_K_KM)", r"\(z_{\text{zona}}\): quota media della zona dal TINITALY [m]",
           r"\(z_{\text{cella}}\): quota della cella del modello [m] (orografia; geopotenziale diviso 9,80665)"],
          f"atmosfera standard ICAO {cit('isa')}; discussione dei gradienti reali {cit('minder2010', 'rolland2003', 'dutra2020')}", "K")}
Esempio. Zona a 120 m, cella a 280 m: ΔT = −6,5 · (0,120 − 0,280) = +1,04 K. La zona è più bassa della cella, quindi più calda di circa
1 °C. La correzione si applica solo se la quota della cella è nota; altrimenti la sezione lo dichiara e non corregge.

## 6.13 Correzione statistica QDM (facoltativa)

Con {codice('ERA5_COMPLETA')} la sezione 13 corregge le distribuzioni del modello con il Quantile Delta Mapping (QDM) di Cannon
{cit('cannon')}: ogni valore futuro prende il quantile corrispondente di ERA5 e conserva il cambiamento del modello, in forma additiva per
la temperatura e moltiplicativa per la precipitazione (rapporto massimo 10). Servono almeno 200 valori. La correzione non è applicata
agli indicatori del rischio predefinito. Con {codice('ERA5_COMPLETA')} la finestra storica resta intera in memoria e il futuro è estratto: se il runtime di Colab
si riavvia da solo per esaurimento della RAM, le variabili e il percorso del repository si perdono e la prima cella eseguita dà «No module named edh_config»: basta rieseguire dalla cella 1b.

{formula(r"\tau = \frac{\text{rango} - 0.5}{n} \qquad x^{*}_{\text{fut}} = F^{-1}_{\text{oss}}(\tau) + \left[x_{\text{fut}} - F^{-1}_{\text{mod,stor}}(\tau)\right]",
          [r"\(F^{-1}\): funzione quantile", r"forma additiva; per la precipitazione il termine tra parentesi è un rapporto"], f"Cannon et al. 2015 {cit('cannon')}")}
## 6.14 Indici da satellite (descrittivi)

{formula(r"\text{NDVI} = \frac{B_{08} - B_{04}}{B_{08} + B_{04}} \qquad \text{verde}_{\text{NDVI}} = 100\, \left[\operatorname{clip}\!\left(\frac{\text{NDVI} - 0.2}{0.6}, 0, 1\right)\right]^2",
          [r"\(B_{08}, B_{04}\): riflettanza Sentinel-2 nel vicino infrarosso e nel rosso", "solo pixel con classe di scena 2, 4, 5 o 7 (senza nuvole)"],
          f"Rouse et al. 1974; Carlson e Ripley 1997 {cit('rouse', 'carlson')}", "%")}
{formula(r"\text{LST} = \frac{\text{BT}}{1 + \left(\lambda\, \text{BT} / \rho\right) \ln \varepsilon}",
          [r"\(\text{BT}\): temperatura di brillanza Landsat [K]", r"\(\lambda = 10.895\) µm", r"\(\rho = 14380\) µm·K",
           r"\(\varepsilon\): emissività da NDVI (Sobrino 2004: 0,97 suolo nudo, 0,99 vegetazione; acqua 0,991)"],
          f"Sobrino et al. 2004; Avdan e Jovanovska 2016 {cit('sobrino2004', 'avdan')}", "K")}
La temperatura superficiale e l'isola di calore superficiale non entrano nel rischio: sono istantanee, dipendono dall'emissività stimata
e misurano il suolo, non l'aria.

Nel radar delle criticità (paragrafo 7.9) l'isola di calore superficiale è un asse su scala fissa: un'anomalia di 0 K rispetto alla media
d'area vale 0, una di {num(AD.SUHI_SCALA_K[1])} K o più vale 1, i valori negativi valgono 0. Si usa il maggiore tra il valore diurno e quello notturno.

## 6.15 Terreno

La pendenza si calcola con il metodo di Horn {cit('horn1981')} sul modello del terreno a 10 m. La quota della zona è la media delle celle
del modello del terreno; la quota media serve alla correzione del paragrafo 6.12. La quota di esposizione a sud è la percentuale di
superficie con pendenza oltre 5° ({codice('SOGLIA_PENDENZA_DEG')}) e orientamento tra 157,5° e 247,5°.

{figura('terreno_quota_media.png', "Esempio di mappa della quota media per zona (sezione 5b2). Dati sintetici.", 11)}
"""


def testo():
    import manuale_testo_b as TB
    parti = [premessa(), cap1(), cap2(), cap3(), cap4(), cap5(), cap6()] + TB.capitoli()
    return "".join(parti)
