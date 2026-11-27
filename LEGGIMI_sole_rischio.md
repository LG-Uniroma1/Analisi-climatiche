# Integrazione indici con il sole nel modulo di rischio - stato

Modulo: `edh_risk_sun.py` (nuovo, non modifica `edh_climate.py` ne `edh_radiation.py`).

## Cosa fa
1. `compute_sun_indicators(raw, rad_raw, with_utci=False)`: per ogni anno costruisce Tmr, WBGT e (opz.) UTCI con il sole e all'ombra
   (via `edh_radiation.add_sun_indices`) e restituisce le ore sopra soglia annuali. Se la radiazione copre meno del 99% di ore/celle -> errore
   (le ore NaN non vengono contate come "sotto soglia").
2. `merge_sun(res, ind_sun_h, ind_sun_f)`: unisce gli indicatori a `res['ind_h']` / `res['ind_f']` con allineamento esatto; errore su
   griglie/anni diversi o nomi duplicati.
3. `compute_risk_sun(zones, res, ...)`: rischio = pericolosita x esposizione x vulnerabilita (stessa formula di `edh_climate`), con pericolosita
   "caldo_sole" (UTCI, WBGT, notti tropicali, giorni di ondata di calore). Ogni zona ha una quota di ombra `ombra_pct` (0-100):
   ore_zona = (1 - s) * ore_sole + s * ore_ombra. E una combinazione lineare, NON un modello di ombreggiamento.
4. `shade_scenarios`, `sensitivity_sun`: scenari 0/50/100 % di ombra e Monte Carlo sui pesi.
5. `run_sun_analysis(gdf, res, token)`: collega tutto a `run_analysis` (estrae la radiazione 'standard' per le finestre di res). NON provata su EDH reale.

## Uso (dopo `res = E.run_analysis(gdf_area, ...)`)
```python
import edh_risk_sun as S
res2 = S.run_sun_analysis(gdf_area, res, with_utci=False)      # UTCI: with_utci=True (richiede pythermalcomfort, lento)
risk = S.compute_risk_sun(zones, res2)                          # zones con zone_id, attributi E/V e ombra_pct
print(risk.attrs["hazard_used"], risk.attrs["hazard_missing"])  # pesi effettivi e indicatori esclusi
scen = S.shade_scenarios(zones, res2)
sens = S.sensitivity_sun(zones, risk)
```

## Verifiche eseguite (21 controlli, `test_results_sole_rischio.csv`)
Dati SINTETICI (griglia 4x4, 2+2 anni, radiazione su griglia 2x2). I moduli `edh_climate` / `edh_radiation` usati nei test erano
TRASCRIZIONI PARZIALI del codice letto da Drive, non i file originali. UTCI e stato sostituito da una funzione FINTA (pythermalcomfort assente):
verifica solo il flusso dei dati, non i valori UTCI.
Verificato: dimensioni, coerenza sole/ombra, errore su radiazione mancante, disallineamenti e duplicati, formula di miscela, monotonia rispetto
all'ombra, esclusione degli indicatori mancanti con rinormalizzazione dei pesi, intervallo del rischio, sensibilita.

## NON verificato / limiti
- Nessun dato EDH reale; nomi, unita, passo temporale e offset della radiazione 'standard' restano da controllare.
- `run_sun_analysis` e il caso a punti non provati. Il modulo di rischio richiede estrazione per area.
- Range e pesi di `HAZARD_SUN_CFG` sono SEGNAPOSTO, da tarare sul sito. Con i range attuali un punteggio non e interpretabile in assoluto.
- Radiazione e skt dalla griglia 'standard' (~0.35-0.44 gradi) interpolata sulla griglia fine: la variabilita spaziale dei flussi e quella grossolana.
  Radiazione storica e futura non sono corrette con ERA5 (esiste `correct_radiation`, non integrata qui).
- Tmr in campo aperto senza ostacoli; "ombra" = fattore di vista del cielo uniforme (svf=0.5), non alberi/edifici reali.
- WBGT con il sole e approssimato (Tnw ~ bulbo umido psicrometrico): sottostima l'effetto del sole. WBGT "ombra" di edh_climate usa Tg ~ T:
  il confronto sole/ombra mescola due approssimazioni diverse.
- Serie non pesate per la probabilita di essere in sole o ombra nei diversi momenti della giornata: la quota `ombra_pct` e costante nelle ore.
