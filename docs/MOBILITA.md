# Accessibilita e mobilita (`edh_mobilita.py`)

Analisi (cella 5d, sempre attiva nel notebook dal 09/12/2026) dell'**offerta** di mobilita per zona, con mappe nella 7c, sezione del report Word e, opt-in, sotto-indice diagnostico di rischio. Fonti e limiti: `docs/MOBILITA_FONTI.md`.

## Indicatori per zona (colonne `mob_*` nella tabella delle zone)
- Rete stradale: km e km/km2 per gruppo OSM `highway` (principali, locali, ciclopedonali).
- Trasporto pubblico: fermate per modo (bus, tram, metro, ferrovia) con eliminazione dei doppioni, fermate/km2, copertura della zona entro 300 e 500 m (quota di area), copertura 500 m con modi rapidi, distanza dal centroide, partenze orarie solo con un GTFS dell'utente.
- Taxi: posteggi `amenity=taxi`, posti noti, per km2.
- Sosta: stalli noti (solo parcheggi non privati con `capacity`), stalli singoli `parking_space` contati a parte; e un minimo noto, non il totale.
- Ricarica: colonnine OSM (`amenity=charging_station`, `capacity`, `socket`), stalli dedicati e punti PUN. La fonte e dichiarata e le due fonti non sono mai sommate.
- Verde e impermeabilizzazione: collegate dalle colonne gia calcolate.

## Regole
- Dato mancante diverso da zero: un conteggio e 0 solo dopo una richiesta riuscita per tutta l'area; con tessere mancanti o fonte non raggiunta e NaN.
- Offerta separata dalla domanda: nessuna occupazione stimata, nessun dato personale.
- Cache per tessera OSM (0,05 gradi) e per comune PUN, indipendente da finestra e area: stessa richiesta = zero download, area ridotta = zero, area allargata = solo tessere nuove, file corrotto = rigenerato solo quello (`test_mobilita.py`). Limite di 60 tessere per richiesta (uso equo di Overpass).
- Un errore di rete non interrompe la pipeline: avviso e indicatori mancanti.

## Sotto-indice «accessibilita e mobilita» (attivo nel notebook dal 09/12/2026)
Nel notebook la cella 5d gira sempre (`RUN_MOBILITA = True` fisso) e `MOBILITA_NEL_RISCHIO = True` e il predefinito della sezione «Avanzate – sezione 5d»; il modello a sotto-indici è l'unico del notebook (il modello `legacy` è stato rimosso il 10/12/2026). Nella libreria (`config_predefinita()`) `attiva` resta False, cosi chi usa i moduli fuori dal notebook ottiene R come prima.

Direzione: piu fermate, ricarica e taxi = minore vulnerabilita (capacita di adattamento, range invertito); rete stradale e sosta densa = maggiore esposizione al calore urbano. I due gruppi sono sotto-indici distinti: «esposizione» entra in E con `MOBILITA_PESO_E`, «capacita» entra in V con `MOBILITA_PESO_V`.

### Pesi prima e dopo (`edh_rischio_sottoindici.MOBILITA_PREDEFINITI`)

| Indicatore | Gruppo | Prima | Dopo | Motivo |
|---|---|---|---|---|
| `mob_strade_km_km2` | esposizione | 0,40 | 0,70 | dato OSM piu completo; diventa l'indicatore principale del gruppo dopo aver tolto l'impermeabilizzazione |
| `mob_sosta_stalli_noti_km2` | esposizione | 0,25 | 0,30 | superfici scure e auto ferme al sole, ma solo posti noti (minimo noto, spesso incompleto): peso minore delle strade |
| `impermeabilizzazione_pct` | esposizione | 0,35 | 0,00 | gia in V con peso 0,35: con 0,35 anche qui contava due volte; resta come colonna di contesto |
| `mob_tpl_cop500_pct` | capacita | 0,30 | 0,40 | quota dell'area entro 500 m da una fermata: misura diretta dell'accesso al trasporto pubblico |
| `mob_tpl_cop300_pct` | capacita | 0,15 | 0,20 | soglia pedonale per anziani; e contenuta nella 500 m, quindi pesa la meta |
| `mob_tpl_fermate_km2` | capacita | 0,15 | 0,15 | in parte correlata alla copertura: invariato |
| `mob_ricarica_n_km2` | capacita | 0,25 | 0,10 | legame solo indiretto con il calore (meno motori termici) |
| `mob_taxi_n_km2` | capacita | 0,10 | 0,05 | pochi punti per zona, alternativa marginale |
| `mob_tpl_partenze_ora` | capacita | 0,00 | 0,10 | frequenza reale del servizio; esiste solo con un GTFS dell'utente, altrimenti la colonna manca e il peso si ridistribuisce |

Entrambi i gruppi sommano a 1,00 (con il GTFS; senza, la capacita si rinormalizza sugli altri cinque).

### Peso nel rischio (`peso_in_E`, `peso_in_V`)

Dal 10/12/2026 `MOBILITA_PESO_E`, `MOBILITA_PESO_V` e `PESI_MOBILITA` si impostano nella sezione «Pesi» della cella di configurazione (non più nella Avanzata 5d), con la quota normalizzata mostrata dalla cella 1b e nel report.

| Parametro | Prima | Dopo | Motivo |
|---|---|---|---|
| `MOBILITA_PESO_E` | 0,10 (09/12/2026) | 0,05 (10/12/2026) | scelta di progetto approvata dal proprietario: densita e funzioni sensibili pesano 0,5 ciascuna, quindi 0,05 / 1,05 = circa il 4,8 % di E. Motivi: (1) strade e sosta sono in parte ridondanti con l'impermeabilizzazione, gia in V; (2) i dati OSM hanno completezza variabile (la sosta e un minimo noto); (3) il gruppo e un correttivo, non un pilastro, come negli altri pesi preimpostati; nessuna evidenza che la densita stradale aggiunga esposizione al caldo oltre densita abitativa e funzioni sensibili. Alternativa non adottata: 0 |
| `MOBILITA_PESO_V` | 0,0 | 0,10 | anziani 0,35, impermeabilizzazione 0,35, verde 0,30: circa il 9 % di V |
| `MOBILITA_NEL_RISCHIO` (notebook) | False | True | richiesta del proprietario (09/12/2026): calcolo della mobilita sempre attivo |

Doppio conteggio: l'impermeabilizzazione resta solo in V. Resta una correlazione spaziale tra densita stradale e impermeabilizzazione (le strade sono superficie impermeabile), dichiarata ma non eliminabile senza un dato separato; con circa il 5 % di E l'effetto e ancora piu contenuto. I pesi si cambiano con `PESI_MOBILITA` (sezione «Pesi» della cella di configurazione), i range con `RANGE_MOBILITA` (Avanzate – sezione 5d); i pesi si possono ottimizzare con i metodi dei pesi (uguali, entropia, Monte Carlo). Sono scelte motivate ma non validate con dati reali.

## Mappa e report
La 7c mostra le categorie (fermate bus/tram/metro/ferrovia, taxi, parcheggi, stalli, colonnine OSM, stalli di ricarica, PUN) nel gruppo «Mobilita», con filtri per tipo e distanza. Il report ha la sezione «Accessibilita e mobilita» con tabella, fonti e limiti.

## Non provato
Rete reale (Overpass, Cruscotto Italia, NAP), Colab, dati EDH reali, validazione scientifica di pesi e range.

## PUN: timeout, limiti di frequenza e stato dichiarato (10/12/2026)

- `MOBILITA_PUN_COMUNI = True` di base. Codici ISTAT da `pro_com`, altrimenti dal layer Comuni ISTAT (riquadro per zona; un solo riquadro complessivo oltre 60 zone); se non determinabili la PUN è saltata con messaggio.
- Frequenza: massimo 2 richieste al secondo e 3.000 in 10 minuti; su 429 si attende `Retry-After` (altrimenti 1, 2, 4 s), su 5xx e timeout si ripete fino a 3 tentativi.
- `PUN_TIMEOUT_S` (120 s) è il tempo complessivo, `PUN_TIMEOUT_RICHIESTA_S` (20 s) l'attesa per singola richiesta. Allo scadere, o dopo 3 comuni consecutivi non raggiungibili, la raccolta si ferma senza errore: si usano i comuni già scaricati e la cache valida, più OSM per la ricarica delle zone con comuni mancanti (colonne PUN a n.d., non zero).
- Dichiarazione in report (sezione mobilità e tabella di provenienza) e in `zones.attrs["mobilita_pun"]`: «PUN completo: M comuni», «PUN parziale: N comuni su M», «PUN non disponibile».
- Non provato: servizio reale (solo risposte simulate lente, 429, 502, 404 con orologio simulato).

