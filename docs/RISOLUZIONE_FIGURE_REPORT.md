<!-- SPDX-FileCopyrightText: 2026 Luca Gugliermetti -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->

# Risoluzione dei dati nelle figure e nelle tabelle del report

Aggiornato al 14/12/2026 (ramo `sviluppo_report_mappe`). Per ogni figura e tabella del report Word, compatto e completo, indica a quale risoluzione è il dato mostrato e che cosa resta una media d'area, e perché. Regola: la figura mostra il dato alla sua risoluzione nativa nell'area analizzata; il valore per zona resta nella tabella. Una media d'area resta solo se il dato è davvero un valore d'area o di zona, oppure se è un'aggregazione richiesta (serie annue, clima mensile, riassunti).

## Classi di risoluzione

| Classe | Dato | Risoluzione nativa |
|---|---|---|
| Celle climatiche | Climate DT (IFS-NEMO) sulla griglia del modello | circa 0,044° (circa 4,9 × 3,7 km a 42° N); il passo reale si legge sulla griglia ed è scritto nell'etichetta del dominio |
| ERA5 | rianalisi per la validazione (sezione 13) | 0,25° |
| Raster satellitari e del terreno | consumo di suolo ISPRA, Copernicus HRL Imperviousness, Sentinel-2 (NDVI, albedo), Landsat 8-9 (LST diurna), Sentinel-3 SLSTR (LST notturna), Copernicus HER e HRWL, ESA WorldCover (quota costruita), TINITALY (quota e pendenza) | 10 m; Landsat 30 m; SLSTR circa 1 km |
| Sezioni di censimento | ISTAT (popolazione, densità, anziani) | sezione di censimento |
| Punti | Overture Maps Places, OpenStreetMap, Ministero della Salute (ospedali, scuole, strutture per anziani, fermate, taxi, colonnine) | punto |
| Zone | indicatori calcolati per zona (rischio, sotto-indici, quote e distanze di zona) | zona di analisi |
| Punto CAMS | radiazione CAMS (sezione 11) | punto P1 e cella più vicina |

## Figure e tabelle

| Sezione del report | Figura o tabella | Mostrato a | Note |
|---|---|---|---|
| Quadro iniziale | radar delle criticità, tabella delle criticità e dei pericoli UE | area e zone | aggregazione richiesta: un valore per l'area e per zona per asse |
| 1 Inquadramento | mappa dell'area con le celle del modello, contesto territoriale | celle e zone | invariata |
| 4-7 Dati di base, indicatori, indici composti, indici aggiuntivi (compatto) | piccoli multipli «variazione futuro - storico per cella» | celle climatiche | ora orientati: nord, barra della scala, coordinate in gradi, contorno blu delle zone, proporzione metrica, etichetta del dominio (celle con dato, passo in gradi e km, riquadro) |
| idem | piccoli multipli «andamento annuo» o «ciclo mensile» | media d'area (pesata con cos lat) | aggregazione richiesta; ora con la fascia tra il 5° e il 95° percentile delle celle per anno |
| idem | tabella per famiglia (media di finestra) | media d'area | aggregazione richiesta; accanto la nuova tabella «Distribuzione tra le celle» (P5-P95 e minimo-massimo tra le celle, storico, futuro e differenza) |
| idem (completo) | mappa della differenza per cella di ogni scheda | celle climatiche | invariata |
| Schede (appendice compatta e corpo del completo) | tabella tra gli anni | media d'area | aggregazione richiesta (statistiche tra gli anni della finestra) |
| idem | tabella «Valori tra le celle» | celle climatiche | ora con P5 e P95 oltre a minimo, mediana, media e massimo |
| Appendice compatta | mappe per cella storico e futuro (all'inizio di ogni gruppo) | celle climatiche | nuove; la differenza è nei piccoli multipli del corpo |
| Indici di classe (UNEP, Winkler, De Martonne, Lang, Emberger, regime) | mappa delle classi storico e futuro | celle climatiche | invariata |
| Clima mensile d'area | ciclo mensile di temperatura e precipitazione | media d'area | aggregazione richiesta (climatologia mensile dell'area) |
| SPI e SPEI | serie annue | media d'area | nel report sintetico la famiglia ha solo le serie (nessuna mappa per cella): da verificare con dati reali se la mappa per cella è disponibile |
| 8 Esposizione | densità e anziani | sezioni ISTAT | invariata |
| idem | impermeabilizzazione | raster HRL 10 m, oppure (proxy) pixel di consumo permanente ISPRA 10 m | prima il proxy ISPRA colorava ogni zona con la media; ora mostra i pixel di consumo permanente (classi 1 e 2), la quota per zona resta nella tabella; senza nessun raster resta la mappa per zona, dichiarata |
| idem | copertura arborea | pixel | invariata |
| idem | funzioni sensibili, ospedali, scuole, strutture per anziani | punti | invariata |
| 9 Mobilità | punti per categoria, fermate, taxi, colonnine | punti | invariata; gli indicatori di mobilità per zona restano per zona (sono conteggi e distanze di zona) |
| 10 Osservazioni satellitari | NDVI estivo | raster Sentinel-2 10 m | nuovo (prima valore per zona) |
| idem | verde da NDVI (frazione) | zona | valore di zona per costruzione (quota di pixel sopra soglia nella zona) |
| idem | LST diurna e anomalia diurna | raster Landsat 30 m | nuovo; anomalia = pixel meno la media d'area delle zone |
| idem | LST notturna e anomalia notturna | raster SLSTR circa 1 km | nuovo; se il raster manca (per esempio saltato per il tetto delle Processing Unit) resta la mappa per zona con il motivo nella didascalia |
| Albedo | albedo Sentinel-2 | raster 10 m | nuovo; con `ALBEDO_FONTE = "tabella"` resta per zona (è una media per classe) |
| Emissività | quota costruita | raster 10 m (catena CLMS, ISPRA, WorldCover) | nuovo |
| 11 CAMS | curva kd(kt), radiazione per mese, differenza per mese e ora | punto | invariata (dato per punto) |
| 12 Erba e acqua | copertura erbacea, quota d'acqua | raster HER e HRWL 10 m | nuovo; senza raster in memoria resta la mappa per zona con il motivo |
| idem | distanze dal corpo idrico, superficie entro il raggio | zona | valori di zona per costruzione |
| 13 Terreno | quota e pendenza | raster TINITALY 10 m | nuovo |
| idem | versanti a sud e sud-ovest | zona | valore di zona per costruzione (quota della zona con esposizione sud) |
| 14 Criticità | mappe del rischio storico, futuro, variazione, classifica | zona | il rischio è definito per zona |
| 15 Sotto-indici | mappe di H, E, V, R per zona | zona | nel compatto piccoli multipli (nove per pagina) al posto di una mappa per pagina; valori e scala invariati |
| Validazione ERA5 (sezione 13 del notebook, se eseguita) | confronto con ERA5 | celle ERA5 0,25° e punti | invariata |

## Che cosa resta media d'area e perché

- Serie annue e cicli mensili dei piccoli multipli, tabella per famiglia e tabella tra gli anni delle schede: sono aggregazioni richieste (andamento dell'area); la distribuzione tra le celle è ora accanto (fascia P5-P95, tabella della distribuzione, valori tra le celle con P5 e P95, mappe per cella storico e futuro).
- Clima mensile d'area e radar delle criticità: aggregazioni richieste.
- Rischio, sotto-indici, verde da NDVI, versanti a sud, distanze dai corpi idrici, mobilità per zona: il dato è definito per zona.
- Albedo da tabella per classe: è una media per classe di superficie pesata sulle frazioni della zona.

## Come si legge il ripiego

Se un raster non è in memoria (sezione non eseguita, `SENTINEL_RASTER = False`, raster saltato per il tetto delle Processing Unit `SENTINEL_PU_MAX`), la figura è la mappa per zona di prima e la didascalia dice «mappa per zona al posto del raster alla risoluzione nativa: …» con il motivo letto dagli esiti di `edh_sentinel_raster.prepara` o la sezione da eseguire. Nessun dato viene scaricato per il report.
