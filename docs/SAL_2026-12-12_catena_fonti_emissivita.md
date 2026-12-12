<!-- SPDX-FileCopyrightText: 2026 Luca Gugliermetti -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# SAL 12/12/2026: catena di fonti per la quota costruita dell'emissività

Ramo `sviluppo`, partenza da `02b4b95`. Decisione del proprietario: sostituire la sola fonte WorldCover della frazione costruita f dell'emissività (`EMISSIVITA_COSTRUITO`) con una catena di fonti.

## Cosa è cambiato
- `EMISSIVITA_COSTRUITO` accetta `"auto"` (nuovo predefinito, catena), `"clms"`, `"ispra"`, `"worldcover"` e `"nessuno"`; `"sobrino"` resta come alias di `"nessuno"`.
- Catena in ordine: (1) Copernicus HRL Imperviousness Density 2024, 10 m, 0-100 %, f = IMD / 100, con lo stesso accesso, la stessa chiave e la stessa cache di `edh_clms.py`; (2) consumo di suolo ISPRA/SNPA 2024, 10 m, solo Italia, dal raster già in cache per il proxy d'impermeabilizzazione (nessun nuovo download); (3) ESA WorldCover v200 2021, ripiego finale e unica fonte fuori dall'Italia.
- Formula invariata: ε = f x 0,964 + (1 - f) x ε di Sobrino, solo sulla LST diurna Landsat. Il valore di f è aggregato alla griglia Landsat (media dei pixel 10 m contenuti in ogni pixel 30 m) come per WorldCover.
- Fonte e anno effettivamente usati, avvisi dei tentativi falliti e esito per fonte sono nel manifest (`emissivita`) e nel report (titolo, didascalia, limiti, tabella, attribuzioni). Una fonte non disponibile è saltata in silenzio, con avviso nel manifest.
- Bibliografia: `eea_imd2024`, `ispra_definizioni`, `d_clms_imd`, `d_ispra_consumo`. Aggiornati `docs/FORMULE.md` (16.2), `docs/MANUALE_NOTEBOOK.md`, `docs/SENTINEL.md`, `docs/RASTER_NATIVI_7B.md`, nota datata in `docs/INDAGINE_ALBEDO_EMISSIVITA.md`, il manuale (capitolo 4.3) e la cella 5e del notebook (nelle Avanzate la voce con le opzioni).

## Scelte
- Classi ISPRA conteggiate come costruito: 1 (consumo permanente) e 2 (consumo permanente della viabilità, strade pavimentate), come proxy d'impermeabilizzazione di `edh_soil`. Non costruite: 0 (non consumato), 3 (consumo reversibile), 4 (idrici artificiali), 5 (rotonde e svincoli) e 6 (serre non pavimentate); 255 (colore sconosciuto) è senza dato. Un raster senza classi 1, 2 o 3 è trattato come privo di informazione (fuori dall'Italia il servizio è trasparente). Il consumo è binario a 10 m: f per pixel 10 m è 0 o 1.
- Regola «prima fonte che copre tutte le zone»: non si mescolano fonti tra zone diverse. Se una fonte copre solo in parte si passa alla successiva e l'esito resta annotato; se nessuna copre tutto, vince quella con più zone coperte (a parità la prima della catena), stato `parziale`.
- Scelta forzata (`"clms"`, `"ispra"`, `"worldcover"`): nessun ripiego su altre fonti; se non disponibile, comportamento Sobrino con avviso.

## Limiti
- La validazione del prodotto IMD 2024 è indicata «pending» sulla pagina del prodotto. Il consumo di suolo è binario, quindi f non ha valori intermedi a 10 m. WorldCover è del 2021, accuratezza globale 76,7 %. Tutte le fonti danno una classe, non il materiale.
- Il servizio CLMS oggi è offline o senza chiave: la prima fonte non è stata provata con il servizio reale.

## Provato e non provato
Provati con dati sintetici e senza rete: lettura IMD in UTM e WGS84, valori non validi, mappatura delle classi ISPRA, catena clms, ispra, worldcover, copertura parziale, scelta forzata, alias, manifest, report, bibliografia, cella 5e con moduli finti. Non provati: servizio CLMS reale (offline o senza chiave), raster ISPRA reale con Landsat reali, LST Landsat reale, Colab, dati EDH reali.

## Suite completa
`python3 -m pytest -v --timeout 600` (pytest-timeout 2.4.0): 1603 passed, 2 skipped (`ipyleaflet` e `rioxarray` non installati), 0 failed, in 47 minuti. Nessun test ha superato il limite di 600 s. Il blocco al 27 % segnalato su `02b4b95` non si è riprodotto: in quel punto del log c'è `test_etichette_indicatori.py::test_report_senza_identificativi_fuori_dalle_formule`, che costruisce un intero report (circa 44 s qui, 90 s per il file); con un controllo sulle connessioni di rete il file non apre nessuna connessione esterna. Test più lenti: `test_era5_memoria.py::test_picco_ram_dipende_dal_blocco_non_dalla_finestra` (160 s) e le fixture di `test_report_copertura.py`, `test_figure_report.py` e `test_report_indici_nuovi.py` (90-115 s ciascuna). Ipotesi: lentezza sotto carico (suite in parallelo) e non un blocco di rete.

## Fonti
[CLMS HRL Imperviousness Density 2024](https://land.copernicus.eu/en/products/high-resolution-layer-imperviousness/imperviousness-density-2024), [catalogo EEA](https://sdi.eea.europa.eu/catalogue/srv/api/records/f0bcb6f0-d775-4218-bec1-13adea01ff8f?language=all), [DOI del dato](https://doi.org/10.2909/f0bcb6f0-d775-4218-bec1-13adea01ff8f), [politica dati CLMS](https://land.copernicus.eu/en/data-policy), [definizioni ISPRA sul consumo di suolo](https://www.isprambiente.gov.it/it/attivita/suolo-e-territorio/suolo/il-consumo-di-suolo/definizioni), [mappa del consumo di suolo 2024 (Arpa Piemonte, CC BY 4.0)](https://www.geoportale.piemonte.it/geonetwork/serv/api/records/arlpa_to:CS_Italia_2024), [WorldCover v200 (Zanaga et al., 2022)](https://doi.org/10.5281/zenodo.7254221).
