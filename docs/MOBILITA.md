# Accessibilita e mobilita (`edh_mobilita.py`)

Analisi opzionale (cella 5d, `RUN_MOBILITA`) dell'**offerta** di mobilita per zona, con mappe nella 7c, sezione del report Word e, opt-in, sotto-indice diagnostico di rischio. Fonti e limiti: `docs/MOBILITA_FONTI.md`.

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

## Sotto-indice «accessibilita e mobilita» (opt-in)
`MOBILITA_NEL_RISCHIO = True` con `MODELLO_RISCHIO = "multi"`. Direzione: piu fermate, ricarica e taxi = minore vulnerabilita (capacita di adattamento, range invertito); rete stradale e sosta densa e impermeabilizzata = maggiore esposizione al calore urbano. Il punteggio e la media dei due gruppi (esposizione e capacita), a pesi uguali. Entra in E e in V solo se `MOBILITA_PESO_E` e `MOBILITA_PESO_V` sono maggiori di zero (default 0): R legacy e complessivo di default non cambiano. Pesi e range preimpostati (`edh_rischio_sottoindici.MOBILITA_PREDEFINITI`) sono segnaposto non validati, modificabili con `PESI_MOBILITA` e `RANGE_MOBILITA` e ottimizzabili con i metodi dei pesi (uguali, entropia, Monte Carlo). L'impermeabilizzazione e gia in V: con peso in E > 0 c'e un doppio conteggio dichiarato.

## Mappa e report
La 7c mostra le categorie (fermate bus/tram/metro/ferrovia, taxi, parcheggi, stalli, colonnine OSM, stalli di ricarica, PUN) nel gruppo «Mobilita», con filtri per tipo e distanza. Il report ha la sezione «Accessibilita e mobilita» con tabella, fonti e limiti.

## Non provato
Rete reale (Overpass, Cruscotto Italia, NAP), Colab, dati EDH reali, validazione scientifica di pesi e range.
