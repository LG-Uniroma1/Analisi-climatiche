# Indicatori per categoria e proposta di sotto-indici di rischio

Elenco ricavato dal codice su `main` (`d9bb9c4`): `edh_climate.py`, `edh_risk_sun.py`, `edh_risk_norm.py`, `edh_indici_nuovi.py`, `edh_socio.py`, `edh_soil.py`, `edh_mappe_esposizione.py`. Nessun valore qui e validato: pesi e intervalli sono scelte del valutatore. Colonna «Nel rischio»: sì se entra oggi in H, E o V.

## Pericolo (H): clima

| Categoria | Indicatori | Nel rischio |
|---|---|---|
| Temperatura media ed estremi | `tmean`, `TXx`, `TNx`, `TNn`, `TXn`, `DTR`, `GSL` | no |
| Giorni sopra o sotto soglia | `summer_days` (>25), `hot_days` (>30), `very_hot_days` (>35), `tropical_nights` (Tmin>20), `frost_days`, `ID` | solo `tropical_nights` |
| Ondate di calore (definizione del progetto) | `heatwave_events`, `heatwave_days`, `heatwave_maxlen` | solo `heatwave_days` |
| Ondate di calore (letteratura) | `WSDI`, `CSDI`, `EHF_max`, `EHF_giorni`, `EHF_severi`, `EHF_estremi`, `lancet_giorni`, `lancet_eventi` | no |
| Percentili di temperatura | `TX10p`, `TN10p`, `TX90p`, `TN90p` (base dichiarata) | no |
| Comfort termico, ore sopra soglia | `h_t2m_c_ge30/35`, `h_heat_index_ge32/39`, `h_wbgt_shade_ge28/31`, `h_utci_shade_ge32/38/46`; massimi `heat_index_max`, `wbgt_shade_max`; ore per classe UTCI | no (versione all'ombra) |
| Comfort termico al sole (con radiazione e ombra) | `h_utci_sun_ge32/38`, `h_wbgt_sun_ge28/31`, `h_utci_shade_tmr_ge32/38`, `h_tmr_sun_ge60/70`, `tmr_sun` | sì: `h_utci_ge32`, `h_utci_ge38`, `h_wbgt_ge28`, `h_wbgt_ge31` (miscelati con l'ombra della zona) |
| Energia (gradi-giorno) | `HDD`, `CDD` (progetto); `HDD_eurostat`, `CDD_eurostat` | no |
| Precipitazione | `prcptot`, `prcptot_etccdi`, `rx1day`, `rx5day`, `wet_days`, `heavy_rain_days`, `R10mm`, `SDII`, `CWD`, `R95pTOT`, `R99pTOT` | no |
| Siccità e aridità | `cdd_dry`, `et0_hargreaves`, `aridity_index`, `cwb` | no |
| Vento e umidità | `wind_mean`, `wind_max`, `rh_mean` | no |
| Agroclimatici | `GDD_winkler`, `winkler_class`, `huglin` | no (poco rilevanti per il demanio) |

Nota: esisteva una vecchia configurazione di pericolo per precipitazione intensa, siccità e vento (`HAZARD_CFG` in `edh_climate.py`), non usata dal flusso principale e rimossa il 10/12/2026; i suoi range sono ripresi in `INDICATORI_PREDEFINITI`.

## Esposizione (E)

| Categoria | Indicatore | Fonte | Nel rischio |
|---|---|---|---|
| Popolazione | `densita_ab_km2` (peso 0,5, range assoluto 0-10.000) | ISTAT sezioni di censimento | sì, E |
| Servizi sensibili | `funzioni_sensibili`: conteggio di ospedali, scuole, strutture per anziani nella zona (peso 0,5, scala assoluta in funzioni pesate per km², limite alto 16,5: `docs/RANGE_FUNZIONI_SENSIBILI.md`) | Ministero Salute, MIM, Overture, OSM | sì, E |

## Vulnerabilità (V)

| Categoria | Indicatore | Fonte | Nel rischio |
|---|---|---|---|
| Popolazione fragile | `anziani_pct` (0,35, range 0-40 %) | ISTAT | sì, V |
| Suolo | `impermeabilizzazione_pct` (0,35, 0-100): HRL se il raster è fornito, altrimenti consumo di suolo | Copernicus HRL, ISPRA | sì, V |
| Verde | `verde_pct` (0,30, direzione inversa) | copertura arborea | sì, V |
| Ombra | `ombra_pct` da edifici GBA LoD1: non è in V ma modifica H (miscela sole/ombra) | GBA | indiretto |

## Modello implementato (8/12/2026)

[Nota 10/12/2026: il modello `legacy` e l'opzione `MODELLO_RISCHIO` sono stati rimossi; `multi` è l'unico modello del notebook.] Questa sezione sostituisce la proposta iniziale: il modello e stato implementato come opt-in (`MODELLO_RISCHIO = "multi"`; predefinito `"legacy"`, risultati invariati) e approvato dal proprietario con le risposte del 8/12/2026. Formule: `docs/FORMULE.md` sezione 13. Pesi e range sono scelte non validate.

| N. | Sotto-indice | Ruolo | Indicatori e pesi preimpostati |
|---|---|---|---|
| 1 | Caldo diurno e comfort | H del rischio complessivo (peso 0,60) | `h_utci_ge32` 0,25; `h_utci_ge38` 0,15; `h_wbgt_ge28` 0,20; `h_wbgt_ge31` 0,10; `heat_index_ge32` 0,10; `h_tmr_sun_ge60` 0,10; `heat_index_max` 0,05 e `wbgt_shade_max` 0,05 se disponibili |
| 2 | Caldo notturno e ondate | H del rischio complessivo (peso 0,40) | `tropical_nights` 0,30; `heatwave_days` 0,25; `EHF_giorni` 0,15; `lancet_giorni` 0,15; `TN90p` 0,15 |
| 3 | Precipitazioni intense | pericolo a parte: H_sub e R_sub = H_sub x E x V, fuori dal rischio complessivo | `rx1day` 0,30; `rx5day` 0,20; `heavy_rain_days` 0,25; `R95pTOT` 0,25 |
| 4 | Siccita e aridita | come sopra | `cdd_dry` 0,32; `prcptot_etccdi` 0,16 (basso = peggio); `aridity_index` 0,20 (basso = peggio); `cwb` 0,12 (basso = peggio); `SPEI12_mesi_secchi` 0,12; `SPEI12_min` 0,08 (basso = peggio) (pesi aggiornati il 13/12/2026, vedi nota sotto) |
| 5 | Vento | come sopra | `wind_max` 1,0 (`wind_mean` e `rh_mean` esclusi) |
| 6 | Popolazione | E e V | densita 0,50 (E); anziani 0,35 (V) |
| 7 | Servizi sensibili | E | conteggi separati per categoria, peso per punto: ospedali 1,5, strutture per anziani 1,5, scuole 1,0; E = 0,50 densita + 0,50 funzioni |
| 8 | Suolo e verde | V | impermeabilizzazione 0,35; verde (inverso) 0,30; l'ombra resta in H |
| 10 | Incendi (FWI), dal 13/12/2026 | come sopra | `FWI_giorni_alto` 0,60; `FWI_max` 0,40 |
| 9 | Energia | solo informativo | `HDD`, `CDD`, Eurostat |

Motivazione dei pesi: le soglie di maggiore diffusione (UTCI >= 32, WBGT >= 28) pesano piu delle soglie estreme (>= 38, >= 31) per evitare che pochi episodi dominino; il caldo notturno e le ondate sono in un sotto-indice distinto per non mescolare esposizione diurna all'aperto e carico notturno; `rx1day` pesa piu di `rx5day` per l'allagamento urbano; `cdd_dry` e l'indicatore piu diretto di siccita e prevale su aridita e bilancio idrico (derivati con altri input). La motivazione e di progetto, non un risultato empirico.

Il rischio complessivo del modello `multi` e solo caldo (H caldo x E x V); precipitazioni, siccita e vento hanno H_sub e R_sub con mappe e tabelle in una sezione distinta del report e non sono mai mediati tra pericoli. Ogni sotto-indice ha mappa e tabella per zona (H per sotto-indice, E, V, R), valori grezzi, indicatori usati ed esclusi, pesi.

Doppio conteggio dichiarato (>= 38 dentro >= 32, UTCI e WBGT correlati, ombra in H e non in V). Bande disgiunte: non implementate, documentate come alternativa. Servizi: capacita e occupazione non sono stimate; dato mancante non e zero; i punti mostrati nelle mappe sono deduplicati come quelli contati.

Pesi opzionali ottimizzati (`PESI_METODO`: preimpostati, uguali, entropia, critic, monte_carlo): mai applicati senza dichiararlo e sempre affiancati ai preimpostati; con meno di 5 zone distinte si torna ai preimpostati con avviso.

Nota 13/12/2026: lo SPEI a 12 mesi è entrato nel sotto-indice siccità (`SPEI12_mesi_secchi` 0,12 con range 2-8 mesi, `SPEI12_min` 0,08 con range da -1 a -2; i quattro pesi precedenti sono scalati di 0,8, quindi senza SPEI il punteggio non cambia) ed è nato il sotto-indice «incendi» (`FWI_giorni_alto` 0,60 con range 0-90 giorni, soglia FWI >= 21,3; `FWI_max` 0,40 con range 11,2-70), a parte e fuori dal rischio complessivo. Motivazioni, soglie e fonti (McKee et al. 1993, classi EFFIS/JRC) in `docs/FORMULE.md`, sezione 13.1. Range e pesi sono scelte di progetto non validate.
