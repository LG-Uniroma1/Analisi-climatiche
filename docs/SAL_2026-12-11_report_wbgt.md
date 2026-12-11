# SAL 11/12/2026: revisione del report reale, WBGT di Liljegren, soglie Tmr, impaginazione compatta

Ramo `sviluppo`. Dopo la prima prova in Colab (una zona P01 a Roma) il report da 277 pagine è stato rivisto (REVISIONE.md); decisioni del proprietario dell'11/12/2026.

## Fatto
- Testi di stato condizionali, nota di quota non ambigua, avvertenza sul bias, sommario compilato (`edh_report_stato.py`, `edh_toc.py`).
- Unità corrette per eventi, durata e periodo secco; variazione percentuale non mostrata su basi piccole (`SOGLIA_BASE_PICCOLA = 5`).
- Caso a una zona (niente classifica, tabelle collassate, singolare), nomi tecnici tolti dalle tabelle, manifest con sensibilità e seme.
- Mappe di copertura arborea e consumo di suolo vuote: causa trovata in `edh_figure.sfondo`, che portava a zorder 0 anche i raster già presenti; ora solo le immagini aggiunte (`test_sfondo_raster.py`). Mappe dei punti con margine 0,30.
- WBGT di Liljegren predefinito (`edh_wbgt_liljegren.py`, `WBGT_METODO`), sole e ombra; confronto con thermofeel nei test (differenza massima 4e-13 °C su 3000 campioni).
- Soglie Tmr 55 e 60 °C; peso interno 0,06 + 0,04 (stessa quota 0,10 di prima).
- `REPORT_LAYOUT` compatto o completo, schede in appendice (`edh_report_compatto.py`).

## Misura prima/dopo (caso sintetico tipo Roma)
Serie oraria sintetica giugno-settembre, 5 anni, un punto (41,9 N; 12,5 E), clima storico e futuro (+3 K); script `docs/misura_wbgt_roma_sintetico.py`. Ore per anno di giugno-settembre.

| Indicatore | storico: prima | storico: dopo | futuro +3 K: prima | futuro +3 K: dopo |
|---|---|---|---|---|
| WBGT sole ≥ 28 | 12,6 | 168,2 | 75,2 | 395,2 |
| WBGT sole ≥ 31 | 0,0 | 11,8 | 1,0 | 51,2 |
| WBGT ombra ≥ 28 | 3,2 | 0,6 | 38,6 | 19,8 |
| WBGT ombra ≥ 31 | 0,0 | 0,0 | 0,0 | 0,0 |
| Tmr ≥ 60 (vecchia soglia) | 0,6 | 0,6 | 12,2 | 12,2 |
| Tmr ≥ 70 (vecchia soglia) | 0,0 | 0,0 | 0,0 | 0,0 |
| Tmr ≥ 55 (nuova) | 113,0 | 113,0 | 315,8 | 315,8 |

Prima = metodo approssimato; dopo = Liljegren. La Tmr non dipende dal metodo WBGT: con le vecchie soglie le ore erano quasi sempre 0 (≥ 70 °C mai raggiunta), con 55 e 60 gli indicatori distinguono le zone. WBGT massimo al sole: 30,2 contro 33,5 °C (storico), 31,4 contro 35,4 °C (futuro). Con Liljegren all'ombra il valore scende di circa 0,3-0,6 °C rispetto a Stull.

## Non provato
Dati EDH reali, Colab, confronto con misure di campo (il porting è verificato solo contro thermofeel); la serie sintetica non è un clima reale di Roma (mediamente un po' più calda). Le soglie Tmr 55 e 60 °C sono scelte del proprietario, senza fonte ufficiale citata.

## In attesa del proprietario
Esclusione degli indicatori a varianza nulla e `NORM_RELATIVA_DEGENERE` (resta `esclusa`): non toccati.

## Aggiornamento 11/12/2026 (pomeriggio)
- Variazione percentuale con un decimale e zero senza segno («0,0», mai «-0») nelle tabelle del report, nel testo e nelle tabelle Excel/CSV/notebook (`edh_nd.zero_senza_segno`, `testo_pct`); basi piccole, «n.d.» e «—» invariati.
- Anni delle finestre: i testi che dicevano «20 anni» (assunzioni, limiti, formule, radar, classificazione UNEP) riportano ora gli anni reali di storico e futuro (`edh_report_methods.imposta_anni`, token `{ANNI}`, `{NH}`, `{NF}`). Restano fissi solo i «30 anni» della definizione WMO e UNEP. Provato con `test_report_anni_pct.py` (finestre di 6 anni, layout compatto e completo).


## Nota dell'11/12/2026 (sera)
Le decisioni aperte su raster satellitari, servizi sensibili con una sola zona (scala assoluta per km², limite alto 16,5) e indicatori sempre nulli sono state risolte: vedi `docs/SAL_2026-12-11_scala_assoluta_e_raster_sentinel.md`. Il testo sopra resta come cronologia.
