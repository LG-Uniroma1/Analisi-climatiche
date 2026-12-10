# Integrazione indici con il sole nel modulo di rischio - stato

Modulo: `edh_risk_sun.py` (nuovo, non modifica `edh_climate.py` ne `edh_radiation.py`).

## Cosa fa
1. `compute_sun_indicators(raw, rad_raw, with_utci=False)`: per ogni anno costruisce Tmr, WBGT e (opz.) UTCI con il sole e all'ombra
   (via `edh_radiation.add_sun_indices`) e restituisce le ore sopra soglia annuali. Se la radiazione copre meno del 99% di ore/celle -> errore
   (le ore NaN non vengono contate come "sotto soglia").
2. `merge_sun(res, ind_sun_h, ind_sun_f)`: unisce gli indicatori a `res['ind_h']` / `res['ind_f']` con allineamento esatto; errore su
   griglie/anni diversi o nomi duplicati.
3. `blend_tables(tables, s, keys)`: ogni zona ha una quota di ombra `ombra_pct` (0-100) con cui si miscelano gli indicatori sole/ombra:
   ore_zona = (1 - s) * ore_sole + s * ore_ombra. E una combinazione lineare, NON un modello di ombreggiamento.
4. Rimossi il 10/12/2026: `compute_risk_sun`, `shade_scenarios`, `sensitivity_sun`, `HAZARD_SUN_CFG` (rischio a pericolo unico). Il rischio e in `edh_rischio_sottoindici` (`run_risk_multi`).
5. `run_sun_analysis(gdf, res, token)`: collega tutto a `run_analysis` (estrae la radiazione 'standard' per le finestre di res). NON provata su EDH reale.

## Uso (dopo `res = E.run_analysis(gdf_area, ...)`)
```python
import edh_risk_sun as S
res2 = S.run_sun_analysis(gdf_area, res, with_utci=False)      # UTCI: with_utci=True (richiede pythermalcomfort, lento)
import edh_pipeline as P
out = P.run_risk_multi(zones, res2)                             # zones con zone_id, attributi E/V e ombra_pct
print(out["risk"].attrs["hazard_used"], out["risk"].attrs["hazard_missing"])  # pesi effettivi e indicatori esclusi
```

## Da dove viene `ombra_pct`: edifici (`edh_shadow.py`, opzionale)
Se la colonna `ombra_pct` manca, il rischio la tratta come 0% (con avviso). `edh_shadow.py` la calcola dalle altezze degli edifici:
```python
import edh_shadow as SH
tab = SH.compute_shade(zones, buildings="edifici.geojson", fonte="...", licenza="...")   # oppure height_raster="altezze.tif"
zones = SH.attach_to_zones(zones, tab)      # aggiunge ombra_pct (0-100), ombra_pct_lo, ombra_pct_hi
```
- **Cosa e `ombra_pct` qui:** quota media di SPAZIO APERTO (pixel non occupati da edifici) in ombra degli edifici, mediata su posizioni del sole
  rappresentative: giorno 15 di giugno, luglio e agosto, ore SOLARI 10-18, con elevazione almeno 10 gradi. Il sole e calcolato con la declinazione di
  Spencer e l'angolo orario (nessun fuso orario). E un'approssimazione delle ore calde, non una serie oraria per anno.
- **Metodo:** griglia metrica (UTM, 5 m), un pixel e in ombra se lungo la direzione del sole c'e un ostacolo piu alto della retta di vista.
- **Ingressi:** poligoni con altezza (GeoJSON, GPKG, SHP, Parquet; campo `height` rilevato o indicato con `height_col`) oppure GeoTIFF delle altezze
  (richiede rasterio). Edifici senza altezza valida sono scartati e contati; se sono oltre il 20% c'e un avviso.
- **CRS degli edifici:** se manca, o e dichiarato EPSG:4326 con valori in metri, viene dedotto dalle coordinate (gradi = EPSG:4326, metri = EPSG:3857) con
  un avviso: e un'ipotesi da verificare sulla fonte.
- **Intervallo:** `ombra_pct_lo` e `ombra_pct_hi` ricalcolano l'ombra con altezze -20% e +20% (`uncertainty`): mostrano la sensibilita alle altezze, non un
  intervallo di confidenza.
- **Fonte e licenza:** vanno dichiarate dall'utente (`fonte`, `licenza`) e finiscono in `tab.attrs`. Per GlobalBuildingAtlas, `edh_shadow.GBA_INFO` riporta
  solo cio che e stato letto: CC BY-NC 4.0 (uso non commerciale) per la scheda del dataset GBA.LoD1 e il campo `height` aggiunto da `produce_lod1.py`;
  la licenza degli altri prodotti GBA e di eventuali poligoni derivati da OpenStreetMap (ODbL) va verificata.

### Limiti da dichiarare
- Terreno piano (nessun DTM), edifici come blocchi con tetto piatto, nessuna vegetazione, ombra solo su spazio aperto (non su facciate e tetti).
- Altezze stimate (non misurate edificio per edificio): errori anche di piani interi.
- Solo edifici entro `margin_m` (200 m) dalla zona; i valori dipendono dalla risoluzione (nel test sintetico 35,0% a 5 m contro 38,1% a 3 m).
- Senza dati sugli edifici `ombra_pct` non esiste: zero edifici nell'area non e un risultato misurato.
- Con zone senza spazio aperto `ombra_pct` resta NaN e il calcolo del rischio si ferma con un errore esplicito.
- La tabella `attrs` con fonte, licenza e limiti resta in `zones.attrs['ombreggiamento']`: NON e propagata automaticamente al risultato del rischio ne al
  report Word.

### Verifiche eseguite e non eseguite (edh_shadow)
- Verificato in un ambiente senza i moduli EDH (`test_shadow.py`, 13 test passati, 2 saltati): posizione del sole (a Roma, latitudine 41,89, 71,56 gradi a mezzogiorno solare
  del solstizio d'estate, giorno 172; il codice usa il 15 giugno, giorno 166, e a mezzogiorno dà 71,40 gradi: tabella in `docs/FORMULE.md` sezione 7), geometria dell'ombra su blocchi sintetici, tabella per zona, CRS, errori e dati mancanti.
- NON eseguiti: il test di compatibilita con `edh_risk_sun._shade_fraction` e quello con GeoTIFF (moduli mancanti nell'ambiente di verifica).
- NON provato con edifici reali, ne confrontato con LiDAR, immagini o SOLWEIG.

## Verifiche eseguite (21 controlli, `test_results_sole_rischio.csv`)
Dati SINTETICI (griglia 4x4, 2+2 anni, radiazione su griglia 2x2). I moduli `edh_climate` / `edh_radiation` usati nei test erano
TRASCRIZIONI PARZIALI del codice letto da Drive, non i file originali. UTCI e stato sostituito da una funzione FINTA (pythermalcomfort assente):
verifica solo il flusso dei dati, non i valori UTCI.
Verificato: dimensioni, coerenza sole/ombra, errore su radiazione mancante, disallineamenti e duplicati, formula di miscela, monotonia rispetto
all'ombra, esclusione degli indicatori mancanti con rinormalizzazione dei pesi, intervallo del rischio, sensibilita.

## NON verificato / limiti
- Nessun dato EDH reale; nomi, unita e passo temporale della radiazione 'standard' restano da controllare.
- Offset della geometria solare: `compute_sun_indicators` e `run_sun_analysis` con `offset_min=None` usano +30 min per il Climate DT
  (`edh_radiation.OFFSET_CLIMATE_DT`: flusso medio dell'ora che inizia al timestamp) e -30 min per ERA5 (`OFFSET_ERA5`). Il +30 deriva da una
  sola verifica di correlazione ghi/cos(zenit) su Roma, 1-5 luglio 2010 (0,9965 contro 0,955 con -30): da ripetere su un anno intero con
  `check_solar_timing`. Le funzioni di basso livello di `edh_radiation` (`solar_geometry`, `split_direct_diffuse`, `add_sun_indices`) hanno -30
  come valore predefinito, ma la pipeline passa sempre l'offset esplicito.
- `run_sun_analysis` e il caso a punti non provati. Il modulo di rischio richiede estrazione per area.
- Range e pesi di `INDICATORI_PREDEFINITI` (edh_rischio_sottoindici) sono SEGNAPOSTO, da tarare sul sito. Con i range attuali un punteggio non e interpretabile in assoluto.
- Radiazione e skt dalla griglia 'standard' (~0.35-0.44 gradi) interpolata sulla griglia fine: la variabilita spaziale dei flussi e quella grossolana.
  Radiazione storica e futura non sono corrette con ERA5 (la funzione `correct_radiation`, mai integrata, e stata rimossa il 09/12/2026: recupero con `git show 28e019d:edh_radiation.py`).
- Tmr in campo aperto senza ostacoli; "ombra" nei calcoli radiativi = fattore di vista del cielo uniforme (svf=0.5), non alberi/edifici reali.
  `ombra_pct` (da `edh_shadow` o indicato a mano) decide solo QUANTA quota di ore e contata all'ombra: non cambia il modello dell'ombra.
- WBGT con il sole e approssimato (Tnw ~ bulbo umido psicrometrico): sottostima l'effetto del sole. WBGT "ombra" di edh_climate usa Tg ~ T:
  il confronto sole/ombra mescola due approssimazioni diverse.
- Serie non pesate per la probabilita di essere in sole o ombra nei diversi momenti della giornata: la quota `ombra_pct` e costante nelle ore.
