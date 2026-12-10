# SAL del 10/12/2026: CLMS, soglie, legacy, tabelle del report (ramo `sviluppo`)

Punto di partenza: `2c1e9a4` (= `main`). Nessun push su `main`, nessun force push. Rischio predefinito invariato dal punto 1-4; il punto 5 rimuove il modello `legacy`, già non predefinito.

## Che cosa c'è
1. Impermeabilizzazione Copernicus HRL 2024 via API CLMS (`edh_clms.py`, `docs/CLMS.md`), ripiego ISPRA dichiarato. Provata solo con risposte simulate.
2. Soglie NDVI 0,2 e 0,8 confermate, citazioni corrette: `docs/SOGLIE_NDVI_LST_MOBILITA.md`.
3. Modulatore LST: proposta di rimozione, non applicata (stesso documento).
4. Peso della mobilità: proposta E 0,05, V 0,10, non applicata (stesso documento).
5. Rimosso il modello `legacy` dal notebook (inventario in `docs/PULIZIA_REPOSITORY.md`); la calibrazione dei sotto-indici esclude il mare (maschera `mask` ∩ `lsm` > 0,5).
6. Tabelle lunghe del report con intestazione ripetuta e righe divisibili tra pagine.
7. Righe «Variazione delle statistiche (futuro − storico)» con nota; nessun min/max della differenza.
8. Non applicabile: nel repository non esistono mappe o tabelle per un'ora fissa; le schede orarie usano la media su tutte le ore con minimo, mediana, media e massimo tra le celle.

## Non provato
Colab, rete, dati EDH, CDSE e CLMS reali; ordine del BoundingBox e UID del dataset 2024 CLMS (servizio non raggiungibile il 10/12); soglie del semaforo, tetto 3,0 del pericolo e soglie di avviso ERA5 non calibrate.
