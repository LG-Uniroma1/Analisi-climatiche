# SAL 10/12/2026: terreno (TINITALY 1.1, Copernicus DEM)

Ramo `sviluppo`. Descrizione completa in `docs/TERRENO.md`.

## Fatto
- `edh_terreno.py`: ritaglio TINITALY 1.1 (INGV, 10 m, UTM 32N, CC BY 4.0) via WCS con margine `max(MARGINE_RICERCA_KM, SHADE_MARGIN_M)`, cache e indice, nessun secondo download, mai il mosaico intero; ripiego Copernicus DEM su CDSE (30 m, altrimenti 90 m) dichiarato; senza dati n.d.
- `edh_shadow.py`: ombre con terreno non piano (altezza ostacolo = quota del terreno + altezza dell'edificio), limiti e test con pendio sintetico; con Copernicus DEM (DSM) il terreno non entra nelle ombre salvo scelta esplicita.
- Indicatori descrittivi per zona: quota media, pendenza media, versanti a sud e sud-ovest; etichette, descrizioni, tabella, grafico, mappa Esri e PNG separati, strati 7b e 7c, sezione 5b2 del notebook, sezione «Quota, pendenza ed esposizione» del report, bibliografia e licenze.
- Correzione della temperatura per differenza di quota (6,5 K/km): attiva di default (decisione utente), ma solo con la quota reale della cella del clima (orog o geopotenziale del dataset), mai assunta; senza, salta con messaggio e il report lo dichiara; tabella per zona nel report (quota zona, quota cella, differenza, correzione in K). Solo indicatori in gradi; valutazione per gli indicatori a soglia in `docs/TERRENO.md`.
- `SHADE_MARGIN_M` spostato dalla sezione 5c alla 5b2 (serve al ritaglio del terreno, eseguito prima delle ombre).
- Test: `test_terreno.py` (38), `test_report_copertura.py`, `test_figure_report.py`, `test_descrizioni.py`, `test_bibliografia.py`, `test_config_notebook.py`.

## Non provato
- Copernicus DEM su CDSE reale; `orog` reale; dati EDH reali; Colab; ritagli grandi.

## Decisioni dell'utente (10/12/2026)
- Peso erba 0,15, raggio acqua 500 m, soglia 5° e azimut 157,5°-247,5° (scelte di progetto) confermati; `QUOTA_CORREGGI_T = True` di default solo con la quota reale della cella.

## Da confermare
- Copernicus DEM è un DSM: non usato nelle ombre di default.
- Correzione di quota non applicata agli indicatori a soglia (valutazione dell'estensione in `docs/TERRENO.md`, decisione sulla temperatura di rugiada).
- Sky View Factor TINITALY non usato.

Nota del 10/12/2026 (sera): la correzione di quota descritta sopra, limitata agli indicatori in gradi, è stata sostituita dalla correzione esatta per coppia zona-cella sulle serie orarie (`edh_quota_serie.py`, `docs/SAL_2026-12-10_correzione_quota_soglia.md`).
