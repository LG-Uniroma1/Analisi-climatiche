# SAL del 08/12/2026, Blocco 1: RAM della cella 13 (ramo `sviluppo`)

Punto di partenza: `8841a8f` (main = sviluppo). Nessun push su `main`, nessun force push. Dato reale dal proprietario: la run usava 25 anni storici (1990-2014) e 24 futuri; prima della cella 13 il processo aveva 1.629 MB e restavano 10.624 di 13.287 MB; la cella 13 poi esauriva la RAM con `RISPARMIA_RAM=True` e `ERA5_COMPLETA=False`. R e risultati scientifici non cambiano: la validazione sugli ultimi anni e dichiarata nel rapporto.

## Commit

| Commit | Contenuto |
|---|---|
| `f0d83c7` | `edh_era5_memoria.py` (finestra ridotta agli ultimi `ERA5_ANNI_MAX` anni, sottoselezione spaziale con isel prima di standardize/sortby, stima RAM e disco dai chunk reali, rifiuto preventivo con messaggio); `era5_compare` (`run_era5_validazione` con `anni_max`, `blocco_anni`, `workers`); `edh_climate`/`edh_cache` (lettura a blocchi di anni consecutivi, scheduler dask sincrono con un solo worker); etichette `finestra_validata` e `anni_validati` nel rapporto; `test_era5_memoria.py` (23 test) |
| `8032deb` | Notebook (53 celle): parametri `ERA5_ANNI_MAX`, `ERA5_BLOCCO_ANNI`, `ERA5_WORKERS`; cella 13 aggiornata; cella 13a solo metadati (ERA5 e Climate DT: nome, dimensioni, chunk), eseguibile prima della 13 |

## Misure e limiti
Misure su zarr sintetico e soglie: `docs/MEMORIA.md`. Non provato: Colab reale, dati EDH reali, layout reale dei chunk di ERA5 e Climate DT; la causa precisa dell'esaurimento in Colab non e stata riprodotta (ipotesi: standardize/sortby su griglia globale e chunk lunghi in tempo, entrambi mitigati).

## Cosa serve al proprietario
Rilanciare la cella 13a prima della 13 e inviare l'output (nome, dimensioni, chunk); se la RAM si esaurisce ancora, inviare `/content/ram_log.txt` e provare `ERA5_ANNI_MAX=5`.
