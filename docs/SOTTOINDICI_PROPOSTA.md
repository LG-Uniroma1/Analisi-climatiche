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

Nota: esiste una vecchia configurazione di pericolo per precipitazione intensa, siccità e vento (`HAZARD_CFG` in `edh_climate.py`), non usata dal flusso principale.

## Esposizione (E)

| Categoria | Indicatore | Fonte | Nel rischio |
|---|---|---|---|
| Popolazione | `densita_ab_km2` (peso 0,5, range assoluto 0-10.000) | ISTAT sezioni di censimento | sì, E |
| Servizi sensibili | `funzioni_sensibili`: conteggio di ospedali, scuole, strutture per anziani nella zona (peso 0,5, normalizzazione relativa tra zone) | Ministero Salute, MIM, Overture, OSM | sì, E |

## Vulnerabilità (V)

| Categoria | Indicatore | Fonte | Nel rischio |
|---|---|---|---|
| Popolazione fragile | `anziani_pct` (0,35, range 0-40 %) | ISTAT | sì, V |
| Suolo | `impermeabilizzazione_pct` (0,35, 0-100): HRL se il raster è fornito, altrimenti consumo di suolo | Copernicus HRL, ISPRA | sì, V |
| Verde | `verde_pct` (0,30, direzione inversa) | copertura arborea | sì, V |
| Ombra | `ombra_pct` da edifici GBA LoD1: non è in V ma modifica H (miscela sole/ombra) | GBA | indiretto |

## Proposta di sotto-indici
Ogni sotto-indice è un punteggio 0-1 con pesi e range propri, riportato con mappa e tabella; il rischio complessivo resta come oggi finché non decidi altrimenti.

1. **Caldo diurno e comfort** (H): UTCI, WBGT, heat index, `tmr_sun`.
2. **Caldo notturno e ondate** (H): `tropical_nights`, `heatwave_days`, `EHF`, `lancet_giorni`, `TN90p`.
3. **Precipitazioni intense** (H): `rx1day`, `rx5day`, `heavy_rain_days`, `R95pTOT`.
4. **Siccità e aridità** (H): `cdd_dry`, `prcptot_etccdi`, `aridity_index`, `cwb`.
5. **Vento** (H): `wind_max`.
6. **Popolazione** (E/V): `densita_ab_km2`, `anziani_pct`.
7. **Servizi sensibili** (E): `funzioni_sensibili` suddiviso in ospedali, scuole, anziani.
8. **Suolo e verde** (V): `impermeabilizzazione_pct`, `verde_pct`, `ombra_pct`.
9. **Energia** (non rischio): `HDD`, `CDD`, Eurostat, come indicatori informativi.

Decisioni da prendere: pesi dentro ogni sotto-indice, se i pericoli diversi dal caldo entrano nel rischio, se i sotto-indici si combinano con lo stesso metodo (media geometrica) e quali range assoluti usare. Gli indici agroclimatici restano fuori dal rischio.
