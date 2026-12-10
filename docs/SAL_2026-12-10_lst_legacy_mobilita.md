# SAL del 10/12/2026: modulatore LST, funzioni legacy, peso mobilità (ramo `sviluppo`)

Punto di partenza: `7bb77f2` (= `origin/sviluppo`). Nessun push su `main`, nessun force push.

## Che cosa c'è
1. Modulatore LST rimosso dal rischio (`modula_H`, `LST_MODULA_PERICOLO`, `PESO_MODULATORE`, `SCALA_SUHI_K`, testi, Avanzate 5e, test, docs). LST e SUHI restano descrittivi: mappe, valori e correlazioni diagnostiche.
2. Metodo dei pesi `lst_riferimento` rimosso: è circolare, perché verde e impermeabilizzazione guidano sia V sia la LST (la LST non è la temperatura dell'aria né una misura di rischio; Voogt e Oke 2003, https://doi.org/10.1016/S0034-4257(03)00079-8).
3. Funzioni legacy residue rimosse (rischio a pericolo unico): `run_risk`, `compute_risk_abs`, `sensitivity_abs`, `shade_scenarios_abs`, `compute_risk_sun`, `HAZARD_SUN_CFG`, `build_all` e collegate; `run_pipeline` calcola solo il clima. Inventario in `docs/PULIZIA_REPOSITORY.md`. Resta ciò che usa il modello multi (`ev_scores`, `EV_SPEC`, `blend_tables`, `risk_index` ...).
4. Peso della mobilità in E ridotto da 0,10 a 0,05 (V invariato a 0,10), scelta di progetto approvata dall'utente: parziale ridondanza di strade e sosta con l'impermeabilizzazione già in V, completezza non uniforme di OpenStreetMap, correttivo e non pilastro di E. Documentato in `docs/MOBILITA.md`; peso non validato su dati reali.

## Non provato
Colab, rete, dati EDH, CDSE e CLMS reali; solo dati sintetici. Pesi e range restano scelte non validate.
