# Mappa per cella 7b: indici aggiuntivi nel selettore

Dal Blocco 4 (08/12/2026) il selettore della mappa per cella (cella 7b) comprende, oltre agli indicatori annuali e orari, gli indici aggiuntivi del registro (`docs/REGISTRO_INDICI.md`), raggruppati per famiglia e con nome italiano.

## Famiglie nel selettore
Indicatori annuali; Gradi-giorno (Eurostat: HDD e CDD); ETCCDI: temperatura; ETCCDI: precipitazione; Ondate di calore: EHF; Ondate di calore: Lancet Countdown; Aridita e bilancio idrico; Accumulo termico stagionale: Winkler e Huglin; Valori orari. L'elenco e in `edh_gridmap.FAMIGLIE` e l'ordine in `ORDINE_GRUPPI`.

Il selettore mostra il nome breve (`edh_indici_nuovi.NOMI_BREVI`, p.es. «TX90p: giorni caldi»); la legenda aggiunge la definizione estesa (`ETICHETTE`) e l'unita. Le statistiche per cella sono le stesse degli altri indicatori (media, mediana, minimo, massimo, deviazione standard, per storico, futuro e differenza).

## Parametro `INDICI_NELLA_MAPPA` (predefinito True)
- Se gli indici aggiuntivi sono gia stati calcolati dalla cella 6c (`RUN_INDICI_NUOVI` True), la 7b li riusa: nessun calcolo e nessun download.
- Altrimenti la 7b li calcola una sola volta dai dati gia in memoria o in cache (`edh_gridmap.indici_per_mappa`); non scarica nulla. Con `RISPARMIA_RAM` i dati grezzi sono letti un anno alla volta dai file in cache (`giornalieri_da_raw` gestisce il basso consumo, coperto da `test_indici_nuovi.py`); il percorso completo 7b con `RISPARMIA_RAM` non e stato provato con dati reali.
- Il tempo stimato (`stima_indici_s`: circa 45 s fissi piu 0,01 s per cella e anno, misurato su banco sintetico sotto carico) e stampato prima di partire. Se supera 900 s gli indici sono saltati con un avviso e la mappa resta quella di prima; `INDICI_NELLA_MAPPA = False` li esclude.
- Un errore nel calcolo non interrompe la mappa: avviso e mappa senza gli indici aggiuntivi.

## Dimensione della pagina
Circa 5,5 KB per cella con 65 variabili e 12 combinazioni periodo-statistica (circa 11 MB con 2000 celle). Sopra 25 MB `mostra_html` non incorpora la pagina e indica il file HTML, che resta nello ZIP della sezione 12 (nessun download automatico).

## Non provato
Colab reale e dati EDH reali: i test usano dati sintetici (valori a mano per le statistiche, banco sintetico per i tempi) e Chromium headless con tile sostituiti.
