# SAL del 09/12/2026: classi UNEP per cella, nomi leggibili, default True (ramo `sviluppo`)

Punto di partenza: `b43663e` (test del picco di RAM reso deterministico, pubblicato prima). Nessun push su `main`, nessun force push. R legacy e risultati scientifici invariati (cambiano presentazione, etichette e default di due parametri).

## Commit

| Commit | Contenuto |
|---|---|
| `9303ba1` | Nomi italiani con unità e soglia (es. «Ore con UTCI all'ombra ≥ 32 °C») in titoli, assi, legende, schede del report, fogli Excel e CSV di sintesi (`edh_labels`, `edh_export`, `edh_climate`, `edh_excel`, `edh_report*`, `edh_mobilita`); foglio Excel `Codici_indicatori` con l'identificativo tecnico; `test_etichette_indicatori.py` fallisce se un indicatore di `ind_h`/`indici_nuovi` non ha etichetta italiana |
| `450e615` | Classe UNEP di aridità per cella: scheda con mappa a classi (`classi_unep.png`), tabella delle frequenze e classe sulla media d'area; nella 7b variabili «Regione Winkler» e «Classe UNEP di aridità» con classe calcolata sulla media di finestra della cella (mai media di classi), legenda a classi con frequenze, differenza in numero di classi; test a valori a mano e in browser |
| `b786a42` | `RUN_INDICI_NUOVI` e `RUN_MAPPE_DATI` True; fase `mappe_celle_indici` nel banco; `docs/MEMORIA.md` |
| `800fb00` | `test_formule_eurostat.py`: le ipotesi del report usano i nomi leggibili |

## Costo dei default True (banco sintetico, `RISPARMIA_RAM`, 30 celle)
6c + 7b con indici a 10 anni: picco 688 MB contro 675 MB della sola 7b, 24 s contro 13,5 s; 7c: 3,9 s e 292 MB di RSS del processo. Sostenibile; dettagli in `docs/MEMORIA.md`.

## Non provato
Colab reale, dati EDH reali, griglie oltre 30 celle estratte; rendering della 7b in browser reale con tile veri (nei test i tile sono sostituiti). Non coperti dai nomi leggibili: intestazioni generiche in snake_case dei fogli Excel, nomi di campo del GeoPackage, colonne dei CSV `rischio_*.csv`, formule nelle schede di metodo (identificativo ammesso come nota secondaria).

## Cosa serve al proprietario
Eseguire in Colab 6c, 7b e 7c con i default True su un'area reale e riferire tempo e RAM; se troppo alti, mettere `RUN_INDICI_NUOVI = False`.
