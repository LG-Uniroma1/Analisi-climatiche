# Analisi-climatiche

Elementi per l'adattamento ai cambiamenti climatici a scala di zona (criticità calcolate con lo schema IPCC del rischio: pericolo × esposizione × vulnerabilità; riferimenti PNACC e Appendice A della Tassonomia UE): pipeline in Python (moduli `edh_*.py`) e notebook per Google Colab con dati Earth Data Hub (DestinE Climate DT), ERA5, dati aperti del territorio (OpenStreetMap, ISTAT, Copernicus, ISPRA, Ministero della Salute, Overture Maps) e osservazioni satellitari. Produce mappe, tabelle Excel e un report Word (titolo predefinito «Report sull'adattamento climatico: analisi delle criticità e indirizzi per il progetto»).

- Notebook di ingresso: `pipeline_unica_edh.ipynb` ([apri in Colab](https://colab.research.google.com/github/LG-Uniroma1/Analisi-climatiche/blob/main/pipeline_unica_edh.ipynb)); manuale in `docs/MANUALE_NOTEBOOK.md`; manuale completo del software in Word in `docs/MANUALE_SOFTWARE.docx` (introduzione, architettura, configurazione, formule, modello di rischio, output, limiti e riferimenti; si rigenera dal codice con `python3 tools/genera_manuale.py`).
- Documentazione e metodo: cartella `docs/` (formule, bibliografia, margini, calibrazione, stato di avanzamento) e schede degli indicatori in `indicatori/`.
- Test: `python3 -m pytest -q -p no:cacheprovider` (dati sintetici, nessuna rete).

## Licenza

Titolare: Luca Gugliermetti. Il repository segue la specifica [REUSE](https://reuse.software/spec/) (`reuse lint` passa); la licenza di ogni file è dichiarata nell'intestazione SPDX dei file `.py` e in `REUSE.toml` per tutti gli altri.

| Parte | Licenza | Testo |
| --- | --- | --- |
| Codice (moduli `edh_*.py`, test, strumenti in `tools/`, notebook) | [EUPL-1.2](https://interoperable-europe.ec.europa.eu/collection/eupl/eupl-text-eupl-12) | `LICENSE`, `LICENSES/EUPL-1.2.txt`; versione italiana ufficiale in `LICENSE-IT.txt` |
| Contenuti: documentazione (`docs/`, `indicatori/`, questo README), testo e figure del report prodotti dal codice, cataloghi e risultati dei test del progetto | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/legalcode.it) | `LICENSES/CC-BY-4.0.txt` |

I testi delle licenze sono quelli ufficiali (EUPL-1.2 dal portale Interoperable Europe della Commissione europea, CC BY 4.0 da creativecommons.org), scaricati e non riscritti; dettagli di verifica in `docs/LICENZE.md`. Il report Word generato riporta in colophon e a piè di pagina la riga «© anno Luca Gugliermetti — testo e figure con licenza CC BY 4.0; software EUPL-1.2; i dati di terze parti restano soggetti alle rispettive licenze», e ha come autore del file il titolare.

## Come citare

Usa `CITATION.cff` (autore Luca Gugliermetti; GitHub propone «Cite this repository»). Esempio: Gugliermetti L., Analisi-climatiche: analisi climatica e rischio da caldo (Earth Data Hub), 2026, https://github.com/LG-Uniroma1/Analisi-climatiche.

## Dati di terze parti

I dati non fanno parte della licenza del progetto: restano soggetti alle licenze dei rispettivi titolari, da rispettare (attribuzione, uso non commerciale dove indicato) anche per i risultati che li contengono. Il repository contiene un solo dato di terze parti, `data/salute/Strutture_di_ricovero_attive-al-01-10-2026.xlsx`; gli altri sono scaricati a runtime dall'utente. Verifica del 10/12/2026 sulle pagine citate; non è un parere legale.

| Dato | Uso nel progetto | Licenza e condizioni | Fonte |
| --- | --- | --- | --- |
| OpenStreetMap (Overpass, Nominatim) | funzioni sensibili, mobilità, indirizzi | ODbL 1.0; attribuzione «© OpenStreetMap contributors» | [openstreetmap.org/copyright](https://www.openstreetmap.org/copyright) |
| ISTAT (censimento, sezioni, griglia) | popolazione, anziani | CC BY 4.0 | [istat.it/note-legali](https://www.istat.it/note-legali/) |
| Copernicus Sentinel (Sentinel-2, Sentinel-3 via CDSE) | NDVI, temperatura superficiale | accesso libero, completo e aperto; attribuzione «Contains modified Copernicus Sentinel data [anno]» | [Legal notice Sentinel](https://sentinels.copernicus.eu/documents/247904/690755/Sentinel_Data_Legal_Notice) |
| Copernicus Land Monitoring Service (HRL Imperviousness Density, Tree Cover Density) | impermeabilizzazione, verde | accesso libero, completo e aperto; indicare la fonte e le modifiche, senza suggerire un'approvazione dell'UE | [land.copernicus.eu/en/data-policy](https://land.copernicus.eu/en/data-policy) |
| Copernicus Land Monitoring Service (Herbaceous Cover 10 m, High Resolution Water Layer 10 m, via Copernicus Data Space) | copertura erbacea, corpi idrici | accesso libero, completo e aperto; indicare la fonte e le modifiche (quote per zona e distanze sono elaborazioni), senza suggerire un'approvazione dell'UE | [land.copernicus.eu/en/data-policy](https://land.copernicus.eu/en/data-policy) |
| INGV TINITALY 1.1 (modello digitale del terreno a 10 m) | quota, pendenza, esposizione dei versanti, ombre dei rilievi, correzione di quota | CC BY 4.0; citazione richiesta: Tarquini et al. (2023), INGV, doi:10.13127/tinitaly/1.1 | [tinitaly.pi.ingv.it](https://tinitaly.pi.ingv.it/) |
| Copernicus DEM GLO-30 e GLO-90 (via Copernicus Data Space), ripiego fuori dall'Italia | quota, pendenza, esposizione (modello della superficie, non del terreno) | licenza gratuita; avviso «© DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved»; se modificato «produced using Copernicus WorldDEM-30 ...»; DOI 10.5270/ESA-c5d3d65 | [doi.org/10.5270/ESA-c5d3d65](https://doi.org/10.5270/ESA-c5d3d65) |
| CAMS solar radiation time-series (Copernicus Atmosphere Monitoring Service, ECMWF; DOI 10.24381/5cab0912) | frazione diretta/diffusa locale, validazione della radiazione del modello | CC-BY-4.0 nel catalogo e licenza d'uso Copernicus; attribuzione «Contains modified Copernicus Atmosphere Monitoring Service information [anno]»; chiave personale ADS | [Atmosphere Data Store](https://ads.atmosphere.copernicus.eu/datasets/cams-solar-radiation-timeseries) |
| ERA5 (Copernicus Climate Change Service, ECMWF) | validazione, correzione del bias | CC BY 4.0 (dal 2 luglio 2025 sostituisce la «Licence to use Copernicus Products»); citare il dataset | [Climate Data Store](https://cds.climate.copernicus.eu/licences) |
| Landsat (USGS/NASA) | temperatura superficiale | accesso libero (USGS) | [usgs.gov/landsat-missions/landsat-data-access](https://www.usgs.gov/landsat-missions/landsat-data-access) |
| Tessere Esri World Imagery | sfondo delle mappe | termini d'uso Esri: attribuzione obbligatoria, nessuna ridistribuzione delle tessere | [Esri master agreement](https://www.esri.com/en-us/legal/terms/full-master-agreement) |
| PUN e Cruscotto Italia (AgID) | punti di ricarica | CC BY 4.0 (indicata dal titolare del progetto; da riverificare sul portale) | [cruscotto-italia.dati.gov.it](https://cruscotto-italia.dati.gov.it) |
| DestinE Climate DT via Earth Data Hub | clima storico e futuro | CC BY sul dataset, con i Terms and Conditions DestinE: accesso personale, nessuna ridistribuzione dei dati originali, menzione di DestinE e della Commissione europea nei prodotti derivati | [Terms and Conditions DestinE](https://platform.destine.eu/wp-content/uploads/2025/12/Terms-and-conditions-for-Destination-Earth-DestinE-v2.1.pdf), [Earth Data Hub](https://earthdatahub.destine.eu) |
| ISPRA/SNPA, consumo di suolo | ripiego per l'impermeabilizzazione | CC BY 4.0 | [ISPRA](https://indicatoriambientali.isprambiente.it/it/uso-e-consumo-di-suolo/impermeabilizzazione-e-consumo-di-suolo) |
| Ministero della Salute, strutture di ricovero | ospedali | Italian Open Data License 2.0 (indicare fonte e titolare) | [dati.gov.it/iodl](https://www.dati.gov.it/content/italian-open-data-license-v20), testo in `LICENSES/LicenseRef-IODL-2.0.txt` |
| Overture Maps, tema Places | scuole, strutture per anziani | CDLA Permissive 2.0, Apache-2.0 o CC0-1.0 secondo la fonte | [docs.overturemaps.org/attribution](https://docs.overturemaps.org/attribution/) |
| GlobalBuildingAtlas (TUM) | ombreggiamento da edifici (`SHADE_SOURCE = gba`) | poligoni e LoD1 CC BY-NC 4.0 (solo uso non commerciale), poligoni derivati da OSM/Microsoft ODbL | [GitHub zhu-xlab/GlobalBuildingAtlas](https://github.com/zhu-xlab/GlobalBuildingAtlas) |

Le librerie Python usate (licenze e compatibilità con EUPL-1.2) sono verificate con `tools/verifica_licenze.py`; esito in `docs/LICENZE.md`.
