# SAL 09/12/2026 - descrizioni degli indicatori nelle schede

Ramo `sviluppo`. Provato solo con dati sintetici: nessun dato EDH reale, nessuna esecuzione in Colab.

## Che cosa e stato fatto

- `edh_descrizioni.py`: dizionario unico (`DESCRIZIONI`, `descrizione(chiave)`) con una descrizione di 1-3 frasi per ogni indicatore: che cosa misura (unita), come leggerlo (valori alti = piu o meno pericolo), perche conta per il caldo e il clima. Copre gli indicatori annuali (clima, ETCCDI, Eurostat, nuovi indici, UNEP, Winkler, Huglin), le variabili orarie, i conteggi orari `h_<indice>_<condizione>_ge<soglia>` (generati dalla soglia), le classi UTCI, H, E, V, R, i sotto-indici, le componenti Z_*, la mobilita (`mob_*`) e le colonne satellitari `sat_*`.
- Report: ogni scheda ha la descrizione sotto il titolo (prima della definizione tecnica e dell'unita gia presenti); le sezioni di rischio, il rischio a sotto-indici e la mobilita hanno un elenco «etichetta: descrizione»; la sezione Sentinel ha la descrizione sopra la definizione.
- Mappa 7b: la legenda mostra la stessa descrizione (campo `nota`, anche per gli indici a classi). La definizione estesa degli indici aggiuntivi (`desc`) resta separata.
- `test_descrizioni.py` (11 test, in `TEST_FILES`): fallisce se un indicatore dell'universo del report non ha descrizione; verifica 1-3 frasi, presenza della lettura, assenza di residui, che ogni numero della descrizione compaia nell'etichetta, nella definizione o nelle formule della stessa scheda, soglie dei conteggi orari e limiti delle classi UTCI, formula del rischio e pesi, pericoli a parte fuori dal rischio complessivo.

## Limiti

- I testi sono scritti a mano e verificati sulle etichette e sulle formule del report, non su fonti esterne nuove; le soglie e le definizioni scientifiche restano quelle delle schede e della bibliografia.
- La coerenza con la formula e controllata sui numeri, non sul significato: una frase sbagliata senza numeri non verrebbe segnalata.
- Le descrizioni dei conteggi orari mettono insieme indice e condizione (ombra, sole) con frasi generate: leggerle nel report reale.
