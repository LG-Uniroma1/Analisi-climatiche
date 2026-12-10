# SAL 10/12/2026: correzione di quota esatta per coppia (indicatori a soglia)

Ramo `sviluppo`. Descrizione completa, fonti, limiti e misure in `docs/TERRENO.md`.

## Decisione dell'utente
Estendere la correzione di quota agli indicatori a soglia con il metodo esatto per coppia (zona, cella): ΔT = −γ (z_zona − z_cella), γ = 6,5 K/km, sulle serie orarie di t2m e d2m, prima di `indicators_year` e di UTCI, WBGT e heat index; soglie percentili ricalcolate sulla serie corretta; aggregazione con i pesi d'area; lettura anno per anno; cache per coppia; solo con la quota reale della cella.

## Fatto
- Nuovo `edh_quota_serie.py` (coppie, ΔT, serie corrette, indicatori per coppia con lotti e cache JSON per anno, aggregazione alle zone, tabella del report) e `test_quota_serie.py` (29 test, compresi da capo a fondo con `run_climate` e `run_pipeline`, con e senza basso consumo).
- `edh_pipeline.run_climate(correzione_quota=, quota_gradiente_k_km=, memoria_quota_mb=)`; esito in `res["correzione_quota"]`. Il notebook passa `QUOTA_CORREGGI_T` e `QUOTA_GRADIENTE_K_KM` nella sezione 6; la 6d legge l'esito dal clima.
- `edh_indici_nuovi`: indici nuovi per coppia con soglie percentili ricalcolate sulla serie corretta; `edh_risk_sun`: WBGT al sole per coppia; `edh_rischio_sottoindici`: tabelle per zona dalle coppie.
- Rimossa la correzione separata su `heat_index_max` e `wbgt_shade_max` (`edh_terreno.prepara_correzione`, `applica_correzione`, `correzione_quota_k`).
- Report: sottosezione «Correzione di quota (temperatura e punto di rugiada)» con tabella a 7 colonne (zona, quota zona, quota cella, differenza, correzione in K, celle, stato), metodo, ordine con la QDM e limiti; formule e limiti in `edh_report_methods.py`.
- Bibliografia: Dutra 2020, Muñoz-Sabater 2021, Cucchi 2020, Weedon 2014, Kunkel 1989, Feld 2013, Rolland 2003, Minder 2010 (DOI verificati su Crossref).
- `tools/bench_quota_serie.py`: misura di tempo e RAM.

## Scelte
- Ordine con la QDM: correzione di quota dopo la QDM (la QDM additiva è invariante a uno spostamento uniforme, quindi prima verrebbe annullata; dopo, la quota di riferimento è l'orografia ERA5). Motivazione e letteratura in `docs/TERRENO.md`.
- Punto di rugiada spostato dello stesso ΔT (umidità relativa circa costante).

## Misure (sintetiche, 20 zone × 50 anni, 80 coppie)
Senza UTCI: 31,0 s con cache vuota (17,6 s il calcolo per cella senza correzione), 0,4 s con cache piena; picco di memoria 421 MB (386 MB senza correzione, di cui circa 230 MB di librerie). Con UTCI: 45,6 s (30,0 s senza correzione).

## Provato e non provato
Provato: dati sintetici, test, notebook e configurazione. Non provato: orografia ERA5/Climate DT reale, dati EDH reali, Copernicus DEM su CDSE, Colab, ritagli molto grandi. Mappe per cella, Excel per anno e `res["table"]` restano valori della cella del modello.
