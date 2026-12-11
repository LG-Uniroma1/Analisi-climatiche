<!-- SPDX-FileCopyrightText: 2026 Luca Gugliermetti -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# SAL 11/12/2026: prima prova reale in Colab (zona P01, Roma)

Ramo `sviluppo`, partenza da `2eb16ea`. Analisi del dump delle variabili del notebook (3819 righe) della prima esecuzione reale: una zona P01 a Roma (12,52-12,57 E, 41,82-41,96 N), storico 1990-2014, futuro SSP3-7.0 2026-2049.

## Fatto
- Erba e acqua (5f): la causa di «Nessun pixel valido» per HER e HRWL non era la banda né la collezione. Il catalogo Sentinel Hub rispondeva HTTP 406 (header `Accept: application/json`), l'anno ricadeva su 2025 e la ricerca non provava gli anni precedenti. HER nel catalogo STAC pubblico CDSE ha per Roma solo 2021-2024; HRWL ha le edizioni 2021 e 2024. Ora: catalogo senza l'header, ripiego su anni precedenti per HER, edizioni 2024 e 2021 con finestra standard e ampia per HRWL, anno usato dichiarato, errore con gli anni provati. Dettagli e URL in `docs/ERBA_ACQUA.md`.
- Una sola zona: `SI_servizi` NaN e componente esclusa in silenzio. Ora avviso nel notebook e nel report, `SI_servizi` n.d. dichiarato, parametro `NORM_RELATIVA_DEGENERE` (`esclusa` predefinito, numeri invariati; `neutro` = 0,5 dichiarato). Nessun altro sotto-indice usa il minimo-massimo tra zone.
- Correlazioni LST: con meno di 5 zone «non calcolabile: servono almeno 5 zone» (colonna Stato, tabella e report).
- Δ% con storico 0: «n.d. (storico = 0)» o «—» nelle tabelle, in Excel (foglio `Delta_indicatori`), nel CSV `sintesi_indicatori.csv` e nel report (forma breve con nota); NaN solo in memoria. Modulo `edh_nd.py`.
- Statistiche degli indici nuovi: «non applicabile» e colonne vuote non esportate (`tabella_spaziale_esporta`).
- Secret: i valori di `CDSE_CLIENT_SECRET`, `GH_TOKEN`, `EDH_TOKEN` e `_cred` non restano più in variabili globali del notebook (nel dump erano in chiaro).
- Test: `test_nd.py`, `test_risk_norm.py`, aggiunte a `test_erba_acqua.py`, `test_rischio_sottoindici.py`, `test_sentinel_analisi.py`, `test_report_sentinel.py`, `test_report_indici_nuovi.py`, `test_excel.py`; nuovi file nella sezione 14 del notebook.

## Non provato
- Colab: il servizio CDSE reale con le correzioni (catalogo senza `Accept`, finestra ampia HRWL), il comportamento dei dati HER 2024 e HRWL 2024/2021 per Roma.
- Dati EDH reali dopo la modifica; il report Word completo con una sola zona su dati reali.

## Decisioni aperte
- Una zona: `esclusa` (E = solo densità) o `neutro` (0,5)? Una scala assoluta di riferimento per i servizi richiede una fonte ufficiale, non individuata.
- Strutture sanitarie escluse come sospette (`AURELIA HOSPITAL`, `OSPEDALE SAN CARLO DI NANCY`) e non localizzate (2): resta da decidere se recuperarle con un controllo manuale.
- Overpass: la mobilità usava un solo indirizzo (due tessere su quattro non scaricate, HTTP 502); ora `MOB.esegui(osm_urls=...)` riceve gli specchi `OVERPASS_MIRRORS` della 5b. Non provato in Colab: se lo specchio risponde e con quali tempi.


## Nota dell'11/12/2026 (sera)
Le decisioni aperte su raster satellitari, servizi sensibili con una sola zona (scala assoluta per km², limite alto 16,5) e indicatori sempre nulli sono state risolte: vedi `docs/SAL_2026-12-11_scala_assoluta_e_raster_sentinel.md`. Il testo sopra resta come cronologia.
