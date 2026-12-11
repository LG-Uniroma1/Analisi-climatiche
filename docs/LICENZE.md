# Licenze: struttura, dipendenze, dati

Verifica del 10/12/2026. Non è un parere legale: le valutazioni vanno confermate dal titolare o da un legale prima di una distribuzione commerciale.

## Struttura delle licenze

- Titolare: Luca Gugliermetti. Codice: EUPL-1.2. Contenuti (documentazione, testo e figure del report, cataloghi e risultati dei test del progetto): CC BY 4.0.
- Conformità [REUSE 3.3](https://reuse.software/spec/): `reuse lint` passa (reuse 6.3.0). I file `.py` portano l'intestazione SPDX `# SPDX-FileCopyrightText: 2026 Luca Gugliermetti` e `# SPDX-License-Identifier: EUPL-1.2`; tutti gli altri file sono dichiarati in `REUSE.toml`.
- Anno: tutti i commit del repository sono del 2026 (primo commit 27/11/2026), quindi l'anno è scritto «2026» e non «2026-2026».
- `LICENSES/EUPL-1.2.txt`: testo ufficiale dal [portale Interoperable Europe](https://interoperable-europe.ec.europa.eu/collection/eupl/eupl-text-eupl-12); coincide con il testo SPDX a meno degli spazi.
- `LICENSES/CC-BY-4.0.txt`: [legalcode ufficiale](https://creativecommons.org/licenses/by/4.0/legalcode.txt); rispetto a SPDX differisce solo per titolo, separatore e virgolette tipografiche.
- `LICENSES/LicenseRef-IODL-2.0.txt`: testo della [Italian Open Data License 2.0](https://www.dati.gov.it/content/italian-open-data-license-v20), per il file `data/salute/*.xlsx` del Ministero della Salute.
- `LICENSE-IT.txt` (radice): versione italiana ufficiale della EUPL-1.2. Non sta in `LICENSES/` perché `reuse lint` rifiuta nomi non SPDX come `EUPL-1.2-it.txt` (licenza «non valida» e «non usata»). Tutte le versioni linguistiche della EUPL hanno lo stesso valore.
- `edh_wbgt_liljegren.py` (11/12/2026): scritto dalle equazioni di Liljegren et al. (2008) e Kong e Huber (2022), senza codice di terzi. Il pacchetto thermofeel (ECMWF, Apache-2.0, https://github.com/ecmwf/thermofeel) è usato solo come riferimento nei test (`test_wbgt_liljegren.py`, saltato se non installato) e non è una dipendenza né è distribuito con il progetto.
- Report Word: colophon dopo la tabella iniziale e riga a piè di pagina con titolare e licenze; autore del file Luca Gugliermetti (`edh_licenza.py`).

## Dipendenze

`tools/verifica_licenze.py` legge i pacchetti installati dalla cella dei prerequisiti del notebook e le librerie importate dai moduli, risale alle dipendenze transitive con `importlib.metadata` e classifica le licenze secondo l'appendice dell'art. 5 della EUPL-1.2 (licenze di cui l'EUPL dichiara la compatibilità: GPL v2 e v3, AGPL v3, OSL 2.1 e 3.0, EPL 1.0, CeCILL 2.0 e 2.1, MPL 2, LGPL 2.1 e 3, CC BY-SA 3.0 per le opere non software, LiLiQ). Esce con codice 1 se trova licenze incompatibili. Comando: `python tools/verifica_licenze.py [--md] [--json] [--solo-diretti]`.

Esito (ambiente di prova con Python 3.14, versioni più recenti; Colab può avere versioni diverse): 165 pacchetti (35 diretti), nessuno incompatibile, nessuno da verificare.

| Esito | Pacchetti |
| --- | --- |
| permissiva (MIT, BSD, Apache-2.0, PSF, ISC e simili) | 163 |
| copyleft in appendice | 2: certifi (MPL-2.0), tqdm (MPL-2.0 AND MIT) |
| da verificare | 0 |
| incompatibile | 0 |

Note:

- Il progetto non include né ridistribuisce le librerie: le installa l'utente (`pip`) a runtime. Le licenze delle dipendenze non vincolano quindi la licenza del codice del progetto. Con la sola EUPL-1.2 sul codice, una eventuale distribuzione di un'opera combinata con librerie GPL o AGPL (non presenti) richiederebbe la distribuzione sotto la licenza compatibile; la clausola di compatibilità dell'art. 5 EUPL lo consente.
- MPL-2.0 (certifi, tqdm) è nell'appendice e i file non sono modificati né ridistribuiti.
- Per i pacchetti con il testo integrale nel campo licenza (es. numbagg, BSD 3-clause) la licenza è letta dall'inizio del testo.
- La classificazione delle stringhe di licenza è automatica: licenze nuove o scritte in modo insolito finiscono in «da verificare» e non sono dichiarate compatibili.

Elenco completo:

| Pacchetto | Versione | Licenza dichiarata | Esito con EUPL-1.2 | Dipendenza |
| --- | --- | --- | --- | --- |
| certifi | 2026.11.20 | MPL-2.0 | copyleft in appendice | transitiva |
| tqdm | 4.70.1 | MPL-2.0 AND MIT | copyleft in appendice | transitiva |
| affine | 3.0.1 | BSD-3-Clause | permissiva | transitiva |
| annotated-types | 0.8.0 | MIT | permissiva | transitiva |
| anywidget | 0.11.0 | MIT | permissiva | transitiva |
| asttokens | 3.0.2 | Apache 2.0 | permissiva | transitiva |
| attrs | 26.1.0 | MIT | permissiva | transitiva |
| beautifulsoup4 | 4.15.0 | MIT License | permissiva | transitiva |
| boltons | 26.2.0 | BSD License | permissiva | transitiva |
| bqplot | 0.13.1 | Apache-2.0 | permissiva | transitiva |
| bqscales | 0.3.7 | Apache License Version 2.0, January 2004 http://www.apache.org/license (testo nel pacchetto) | permissiva | transitiva |
| branca | 0.8.2 | MIT | permissiva | diretta |
| cf_xarray | 0.11.3 | Apache Software License | permissiva | transitiva |
| cffi | 2.1.1 | MIT-0 | permissiva | transitiva |
| cftime | 1.6.6.1 | MIT | permissiva | transitiva |
| charset-normalizer | 3.5.3 | MIT | permissiva | transitiva |
| click | 8.5.1 | BSD-3-Clause | permissiva | transitiva |
| cloudpickle | 3.1.3 | BSD-3-Clause | permissiva | transitiva |
| comm | 0.2.3 | BSD License | permissiva | transitiva |
| contextily | 1.7.1 | BSD-3-Clause | permissiva | diretta |
| contourpy | 1.4.0 | BSD-3-Clause | permissiva | transitiva |
| cryptography | 51.0.1 | Apache-2.0 OR BSD-3-Clause | permissiva | diretta |
| cycler | 0.12.1 | BSD License | permissiva | transitiva |
| dask | 2026.11.0 | BSD-3-Clause | permissiva | diretta |
| distributed | 2026.11.0 | BSD-3-Clause | permissiva | diretta |
| docstring_parser | 0.18.0 | MIT | permissiva | transitiva |
| donfig | 0.8.1.post1 | MIT | permissiva | transitiva |
| duckdb | 2.0.1 | MIT License | permissiva | diretta |
| et_xmlfile | 2.0.0 | MIT | permissiva | transitiva |
| eval_type_backport | 0.4.0 | MIT | permissiva | transitiva |
| executing | 2.3.0 | MIT | permissiva | transitiva |
| filelock | 4.4.2 | MIT | permissiva | transitiva |
| flexcache | 0.3 | BSD | permissiva | transitiva |
| flexparser | 0.4 | BSD-3-Clause | permissiva | transitiva |
| folium | 1.0.0 | MIT | permissiva | diretta |
| fonttools | 4.69.1 | MIT | permissiva | transitiva |
| fsspec | 2026.9.0 | BSD-3-Clause | permissiva | transitiva |
| gdown | 6.5.2 | MIT | permissiva | transitiva |
| geographiclib | 2.1 | MIT | permissiva | transitiva |
| geojson | 3.3.0 | BSD | permissiva | transitiva |
| geopandas | 1.2.1 | BSD-3-Clause | permissiva | diretta |
| geopy | 2.5.0 | MIT | permissiva | transitiva |
| google-crc32c | 1.9.1 | Apache-2.0 | permissiva | transitiva |
| greenlet | 3.5.6 | MIT AND PSF-2.0 | permissiva | transitiva |
| idna | 3.21 | BSD-3-Clause | permissiva | transitiva |
| iniconfig | 2.3.1 | MIT | permissiva | transitiva |
| ipyevents | 2.0.4 | BSD 3-clause | permissiva | transitiva |
| ipyfilechooser | 0.6.0 | MIT | permissiva | transitiva |
| ipyleaflet | 0.20.0 | MIT License | permissiva | diretta |
| ipython | 9.19.1 | BSD-3-Clause | permissiva | diretta |
| ipython_pygments_lexers | 1.2.0 | BSD-3-Clause | permissiva | transitiva |
| ipytree | 0.2.2 | MIT License | permissiva | transitiva |
| ipyvue | 3.2.1 | MIT | permissiva | transitiva |
| ipyvuetify | 3.1.1 | MIT | permissiva | transitiva |
| ipywidgets | 8.1.9 | BSD 3-Clause License | permissiva | diretta |
| jedi | 0.20.2 | MIT | permissiva | transitiva |
| Jinja2 | 3.1.6 | BSD License | permissiva | diretta |
| joblib | 1.6.0 | BSD-3-Clause | permissiva | transitiva |
| jupyter-leaflet | 0.20.0 | MIT License | permissiva | transitiva |
| jupyterlab_widgets | 3.0.17 | BSD License | permissiva | transitiva |
| kiwisolver | 1.5.1 | BSD License | permissiva | transitiva |
| leafmap | 0.64.8 | MIT license | permissiva | diretta |
| llvmlite | 0.50.0 | BSD-2-Clause AND Apache-2.0 WITH LLVM-exception | permissiva | transitiva |
| locket | 1.0.0 | BSD-2-Clause | permissiva | transitiva |
| lxml | 6.2.1 | BSD-3-Clause | permissiva | transitiva |
| maplibre | 0.3.6 | MIT | permissiva | transitiva |
| MarkupSafe | 3.0.4 | BSD-3-Clause | permissiva | transitiva |
| matplotlib | 3.11.2 | Python Software Foundation License | permissiva | diretta |
| matplotlib-inline | 0.2.2 | BSD-3-Clause | permissiva | transitiva |
| mercantile | 1.2.1 | BSD | permissiva | transitiva |
| msgpack | 1.2.4 | Apache-2.0 | permissiva | transitiva |
| msgspec | 0.23.0 | BSD-3-Clause | permissiva | transitiva |
| narwhals | 2.31.0 | MIT | permissiva | transitiva |
| netCDF4 | 1.7.5.1.post1 | MIT | permissiva | diretta |
| numba | 0.68.1 | BSD | permissiva | transitiva |
| numbagg | 0.9.6 | License Numbagg is distributed under a BSD 3 clause license. It includ (testo nel pacchetto) | permissiva | transitiva |
| numcodecs | 0.17.1 | MIT | permissiva | transitiva |
| numpy | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | permissiva | diretta |
| openpyxl | 3.1.5 | MIT | permissiva | diretta |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause | permissiva | diretta |
| pandas | 3.1.2 | BSD-3-Clause | permissiva | diretta |
| parso | 0.8.8 | MIT | permissiva | transitiva |
| partd | 1.4.2 | BSD | permissiva | transitiva |
| pexpect | 4.9.0 | ISC license | permissiva | transitiva |
| pillow | 13.0.0 | MIT-CMU | permissiva | diretta |
| Pint | 0.26.2 | BSD-3-Clause | permissiva | transitiva |
| platformdirs | 4.14.10 | MIT | permissiva | transitiva |
| playwright | 1.65.3 | Apache-2.0 | permissiva | diretta |
| plotly | 7.2.0 | MIT | permissiva | transitiva |
| pluggy | 1.7.0 | MIT | permissiva | transitiva |
| prompt_toolkit | 3.0.53 | BSD License | permissiva | transitiva |
| psutil | 7.2.2 | BSD-3-Clause | permissiva | transitiva |
| psygnal | 0.17.0 | BSD 3-Clause License | permissiva | transitiva |
| ptyprocess | 0.7.0 | ISC License (ISCL) | permissiva | transitiva |
| pure_eval | 0.2.4 | MIT | permissiva | transitiva |
| pyarrow | 26.0.1 | Apache-2.0 | permissiva | transitiva |
| pycparser | 3.12 | BSD-3-Clause | permissiva | transitiva |
| pydantic | 2.14.4 | MIT | permissiva | transitiva |
| pydantic_core | 2.50.5 | MIT | permissiva | transitiva |
| Pygments | 2.21.0 | BSD-2-Clause | permissiva | transitiva |
| pyogrio | 0.13.0 | MIT License | permissiva | diretta |
| pyparsing | 3.3.3 | MIT | permissiva | transitiva |
| pyproj | 3.8.0 | MIT | permissiva | diretta |
| pystac | 1.16.1 | Apache-2.0 | permissiva | transitiva |
| pystac-client | 0.9.1 | Apache-2.0 | permissiva | transitiva |
| pystac-core | 1.16.1 | Apache-2.0 | permissiva | transitiva |
| pystac-ext-classification | 2.0.2 | Apache-2.0 | permissiva | transitiva |
| pystac-ext-datacube | 2.2.2 | Apache-2.0 | permissiva | transitiva |
| pystac-ext-eo | 1.1.2 | Apache-2.0 | permissiva | transitiva |
| pystac-ext-file | 2.1.2 | Apache-2.0 | permissiva | transitiva |
| pystac-ext-grid | 1.1.2 | Apache-2.0 | permissiva | transitiva |
| pystac-ext-item-assets | 1.0.2 | Apache-2.0 | permissiva | transitiva |
| pystac-ext-label | 1.0.3 | Apache-2.0 | permissiva | transitiva |
| pystac-ext-mgrs | 1.0.2 | Apache-2.0 | permissiva | transitiva |
| pystac-ext-mlm | 1.4.2 | Apache-2.0 | permissiva | transitiva |
| pystac-ext-pointcloud | 1.0.2 | Apache-2.0 | permissiva | transitiva |
| pystac-ext-projection | 2.0.2 | Apache-2.0 | permissiva | transitiva |
| pystac-ext-raster | 1.1.2 | Apache-2.0 | permissiva | transitiva |
| pystac-ext-render | 2.0.1 | Apache-2.0 | permissiva | transitiva |
| pystac-ext-sar | 1.0.2 | Apache-2.0 | permissiva | transitiva |
| pystac-ext-sat | 1.0.2 | Apache-2.0 | permissiva | transitiva |
| pystac-ext-scientific | 1.0.2 | Apache-2.0 | permissiva | transitiva |
| pystac-ext-storage | 2.0.2 | Apache-2.0 | permissiva | transitiva |
| pystac-ext-table | 1.2.2 | Apache-2.0 | permissiva | transitiva |
| pystac-ext-timestamps | 1.1.2 | Apache-2.0 | permissiva | transitiva |
| pystac-ext-version | 1.2.2 | Apache-2.0 | permissiva | transitiva |
| pystac-ext-view | 1.0.2 | Apache-2.0 | permissiva | transitiva |
| pystac-ext-xarray-assets | 1.0.2 | Apache-2.0 | permissiva | transitiva |
| pytest | 9.2.0 | MIT | permissiva | diretta |
| pythermalcomfort | 4.8.1 | MIT | permissiva | diretta |
| python-box | 8.1.0 | MIT | permissiva | transitiva |
| python-dateutil | 4.0.0 | BSD-3-Clause | permissiva | transitiva |
| python-docx | 1.2.0 | MIT | permissiva | diretta |
| PyYAML | 6.0.4 | MIT | permissiva | transitiva |
| rasterio | 1.5.2 | BSD-3-Clause | permissiva | diretta |
| requests | 2.34.2 | Apache-2.0 | permissiva | diretta |
| rioxarray | 0.25.2 | Apache-2.0 | permissiva | diretta |
| scikit-learn | 1.10.0 | BSD-3-Clause | permissiva | transitiva |
| scipy | 1.18.1 | BSD License | permissiva | diretta |
| scooby | 0.12.1 | MIT | permissiva | transitiva |
| shapely | 2.2.0 | BSD-3-Clause | permissiva | diretta |
| sortedcontainers | 2.4.0 | Apache 2.0 | permissiva | transitiva |
| soupsieve | 4.1.4 | MIT | permissiva | transitiva |
| stack-data | 0.6.3 | MIT | permissiva | transitiva |
| tblib | 3.2.2 | BSD-2-Clause | permissiva | transitiva |
| threadpoolctl | 3.8.0 | BSD-3-Clause | permissiva | transitiva |
| toolz | 1.2.0 | BSD-3-Clause | permissiva | transitiva |
| tornado | 6.6.2 | Apache-2.0 | permissiva | transitiva |
| traitlets | 5.16.1 | BSD License | permissiva | transitiva |
| traittypes | 0.2.3 | BSD | permissiva | transitiva |
| typing-inspection | 0.4.5 | MIT | permissiva | transitiva |
| typing_extensions | 4.16.0 | PSF-2.0 | permissiva | transitiva |
| tzdata | 2026.6 | Apache-2.0 | permissiva | transitiva |
| urllib3 | 2.8.0 | MIT | permissiva | transitiva |
| wcwidth | 0.9.6 | MIT License | permissiva | transitiva |
| whitebox | 2.3.6 | MIT license | permissiva | transitiva |
| whiteboxgui | 2.3.1 | MIT license | permissiva | transitiva |
| widgetsnbextension | 4.0.16 | BSD 3-Clause License | permissiva | transitiva |
| xarray | 2026.12.0 | Apache-2.0 | permissiva | diretta |
| xclim | 1.0.1 | Apache-2.0 | permissiva | diretta |
| xlsxwriter | 3.3.5 | BSD-2-Clause | permissiva | diretta |
| xyzservices | 2026.9.1 | BSD-3-Clause | permissiva | transitiva |
| yamale | 6.1.0 | MIT | permissiva | transitiva |
| zarr | 3.4.2 | MIT | permissiva | diretta |
| zict | 3.0.0 | BSD | permissiva | transitiva |

## Dati di terze parti

Le licenze dei dati sono nel README (sezione «Dati di terze parti»); i dati restano soggetti a esse. Punti da seguire:

- GlobalBuildingAtlas (`SHADE_SOURCE = gba`): poligoni e LoD1 sono CC BY-NC 4.0, cioè solo uso non commerciale; il vincolo passa ai risultati che li usano. Verificato sul [README del dataset](https://huggingface.co/datasets/zhu-xlab/GBA.LoD1/raw/main/README.md) e sul [repository](https://github.com/zhu-xlab/GlobalBuildingAtlas).
- DestinE/Earth Data Hub: i [Terms and Conditions](https://platform.destine.eu/wp-content/uploads/2025/12/Terms-and-conditions-for-Destination-Earth-DestinE-v2.1.pdf) vietano di ridistribuire i dati originali (art. 2.5) e ammettono di diffondere solo prodotti da cui il dato originale non sia ricostruibile (art. 2.3); chiedono la menzione di DestinE e della Commissione europea (art. 3). La licenza CC BY 4.0 del report si applica al contributo del progetto, non ai dati DestinE.
- ERA5: dal 2 luglio 2025 la licenza del Climate Data Store è CC BY 4.0 ([annuncio ECMWF](https://forum.ecmwf.int/t/cc-by-licence-to-replace-licence-to-use-copernicus-products-on-02-july-2025/13464)). Se i dati ERA5 arrivano via Earth Data Hub valgono anche i termini di quel servizio.
- Ministero della Salute: il portale dati.salute.gov.it indica la [IODL 2.0](https://www.dati.salute.gov.it/it/pagina-opendata/note/); una fonte secondaria indica CC BY 4.0 nelle note legali di salute.gov.it: da riverificare con l'ente.
- Esri: tessere soggette ai termini d'uso Esri, non coperte da CC BY; PUN/Cruscotto Italia CC BY 4.0 secondo l'incarico, non riverificata sul portale.
- ISPRA: licenza CC BY 4.0 verificata sulle [note del portale](https://indicatoriambientali.isprambiente.it/it/uso-e-consumo-di-suolo/impermeabilizzazione-e-consumo-di-suolo) e sui metadati RNDT.
- Copernicus Land Monitoring Service: [politica dei dati](https://land.copernicus.eu/en/data-policy) con obbligo di citare la fonte e le modifiche. Vale anche per Herbaceous Cover e High Resolution Water Layer (copertura erbacea e corpi idrici, `docs/ERBA_ACQUA.md`): le quote per zona e le distanze sono elaborazioni dei dati originali e il report lo dichiara.
- INGV TINITALY 1.1: CC BY 4.0, [doi:10.13127/tinitaly/1.1](https://doi.org/10.13127/tinitaly/1.1); la citazione (Tarquini et al. 2023 e 2007) è richiesta dalla [pagina del servizio](https://tinitaly.pi.ingv.it/) ed è riportata in bibliografia e nel report. Si scarica solo il ritaglio dell'area (`docs/TERRENO.md`); le quote medie, le pendenze e le quote di versante per zona sono elaborazioni del dato, da indicare come modificate.
- CAMS solar radiation time-series (ADS, DOI 10.24381/5cab0912): catalogo con CC-BY-4.0 e licenza d'uso Copernicus; attribuzione «Contains modified Copernicus Atmosphere Monitoring Service information [anno]» (la curva kd(kt) e il confronto sono elaborazioni) e avvertenza che né la Commissione europea né ECMWF rispondono dell'uso. Fonti: [licenza](https://ecds.ecmwf.int/licences/licence-to-use-copernicus-products), [come citare](https://confluence.ecmwf.int/spaces/CKB/pages/58131166/How+to+reference+or+acknowledge+data+from+CAMS+Copernicus+Atmosphere+Monitoring+Service+in+a+publication). Serve una chiave personale ADS e l'accettazione della licenza sul sito. Vedere `docs/CAMS.md`.
- Copernicus DEM GLO-30 e GLO-90 (ripiego fuori dall'Italia): licenza gratuita di ESA/Airbus con l'avviso «© DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved»; per i dati modificati «produced using Copernicus WorldDEM-30 ...»; DOI [10.5270/ESA-c5d3d65](https://doi.org/10.5270/ESA-c5d3d65). È un modello della superficie (DSM). Non verificato in sandbox su CDSE reale.
