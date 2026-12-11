# SAL 11/12/2026: raster nativi nella mappa 7b

## Fatto
- `edh_raster_nativo.py`: ritaglio su riquadro zone più margine, ricampionamento al passo nativo, PNG a tavolozza con trasparenza, griglia di valori per il clic, bilancio di peso con sottocampionamento dichiarato.
- `edh_gridmap.py`: livelli «Raster <risoluzione>: <strato>» nel selettore (spenti di default), legenda con barra colori, cursore dell'opacità, popup con valore del pixel e valore della zona; `save_stat_map` limita la pagina a 24 MB.
- Parametri Avanzate 7b: `RASTER_MAPPA`, `RASTER_MARGINE_M`, `RASTER_BILANCIO_MB`; la cella 7b stampa livelli, avvisi e peso della pagina.
- 7c: cursore dell'opacità dei raster nella legenda; notebook riordinato (7, 7b, 7c). Verifica dell'output allegato della 7c: nessun errore, iframe da 4,2 MB, avvisi solo informativi (impermeabilizzazione proxy).
- `test_raster_nativo.py` (11 test, anche in Chromium), aggiunto a `TEST_FILES`.
- `docs/RASTER_NATIVI_7B.md`: progetto, bilancio, proposta Process API per NDVI e LST con costo in PU.

## Non fatto
NDVI e LST come raster (servono scaricamenti Process API a pagamento in PU): proposta da approvare. Valore al clic e passo nativo sulla 7c: valutati e rinviati.

## Non provato
Dati EDH reali, Colab, aree grandi reali, Process API. Provato con dati sintetici in Chromium headless.
