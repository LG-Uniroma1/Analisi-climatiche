# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Registro unico dei riferimenti del report: letteratura e documenti tecnici ([n]), «Normativa europea e nazionale» ([N1...]), fonti dati e licenze ([D1...]).

Ogni voce ha: tipo, autori (o ente/atto), anno, titolo, fonte (rivista/ente/gazzetta con volume, numero, pagine), doi o url, metodo di verifica e data.
Il formato di stampa e uniforme: «Autori (anno), Titolo, Fonte. Link» (formatta). L'elenco della sezione Riferimenti del report e i riferimenti delle formule derivano da qui
(edh_report_methods.REFS), cosi una citazione nel testo senza voce in bibliografia, o viceversa, e un errore intercettato da test_bibliografia.py.

Verifica delle voci: DOI risolti con l'API Crossref (autori, anno, titolo, rivista e pagine confrontati) e pagine ufficiali raggiunte (stato HTTP 200 o, per EUR-Lex, lettura del documento);
metodo e data per voce nel campo `metodo`; ripetibile con tools/verifica_riferimenti.py (richiede rete). Data della verifica: VERIFICATO.
Dove una formula e una scelta del progetto o una definizione elementare, nel report compare «scelta di progetto» o «definizione elementare» invece di una citazione (vedi edh_report_methods.etichetta_formula).
"""
import re
from urllib.parse import quote

VERIFICATO = "09/12/2026"
SEZIONI = {"L": "Letteratura e documenti tecnici", "N": "Normativa europea e nazionale", "D": "Fonti dei dati e licenze"}

# tipo: articolo | libro | rapporto | standard | web | norma | dato
_C = "Crossref (autori, anno, titolo, rivista, pagine)"
_P = "pagina ufficiale raggiunta (HTTP 200)"
_E = "EUR-Lex (estremi e titolo letti sul documento ufficiale)"

REG = {
    # ------------------------------------------------------------------ letteratura e documenti tecnici
    "etccdi": dict(sez="L", tipo="articolo", autori="Zhang X. et al.", anno="2011", titolo="Indices for monitoring changes in extremes based on daily temperature and precipitation data",
                   fonte="WIREs Climate Change 2(6), 851-870", doi="10.1002/wcc.147", metodo=_C),
    "etccdi27": dict(sez="L", tipo="web", autori="ETCCDI (Expert Team on Climate Change Detection and Indices)", anno="s.d.", titolo="Climate Change Indices: definitions of the 27 core indices",
                     fonte="Pacific Climate Impacts Consortium", url="https://etccdi.pacificclimate.org/list_27_indices.shtml", metodo=_P + ", testo letto"),
    "climdex": dict(sez="L", tipo="web", autori="Pacific Climate Impacts Consortium (PCIC)", anno="s.d.", titolo="climdex.pcic: PCIC implementation of Climdex routines (pacchetto R)",
                    fonte="CRAN", url="https://cran.r-project.org/package=climdex.pcic", metodo=_P),
    "rothfusz": dict(sez="L", tipo="rapporto", autori="Rothfusz L.P.", anno="1990", titolo="The Heat Index «Equation» (or, More Than You Ever Wanted to Know About Heat Index)",
                     fonte="NWS Southern Region, Technical Attachment SR 90-23, Fort Worth (TX)", url="https://www.weather.gov/media/ffc/ta_htindx.PDF", metodo="PDF ufficiale NWS scaricato e titolo/autore letti"),
    "steadman79": dict(sez="L", tipo="articolo", autori="Steadman R.G.", anno="1979", titolo="The assessment of sultriness. Part I: a temperature-humidity index based on human physiology and clothing science",
                       fonte="Journal of Applied Meteorology 18(7), 861-873", doi="10.1175/1520-0450(1979)018<0861:TAOSPI>2.0.CO;2", metodo=_C),
    "steadman84": dict(sez="L", tipo="articolo", autori="Steadman R.G.", anno="1984", titolo="A universal scale of apparent temperature",
                       fonte="Journal of Climate and Applied Meteorology 23(12), 1674-1687", doi="10.1175/1520-0450(1984)023<1674:AUSOAT>2.0.CO;2", metodo=_C),
    "bom_at": dict(sez="L", tipo="web", autori="Australian Bureau of Meteorology", anno="s.d.", titolo="The Thermal Comfort observations: Apparent Temperature (AT) e formula AT = Ta + 0,33 e - 0,70 ws - 4,00 (versione senza radiazione)",
                   fonte="Bureau of Meteorology, Commonwealth of Australia", url="http://www.bom.gov.au/info/thermal_stress/", metodo=_P + ", formula letta sulla pagina (versione in ombra, Steadman)"),
    "humidex": dict(sez="L", tipo="rapporto", autori="Masterton J.M., Richardson F.A.", anno="1979", titolo="Humidex: a method of quantifying human discomfort due to excessive heat and humidity",
                    fonte="Environment Canada, Atmospheric Environment Service, CLI 1-79, Downsview (Ontario)", url="https://publications.gc.ca/site/eng/9.865813/publication.html", metodo="scheda del catalogo del governo canadese (autori, titolo, serie, anno)"),
    "stull": dict(sez="L", tipo="articolo", autori="Stull R.", anno="2011", titolo="Wet-bulb temperature from relative humidity and air temperature",
                  fonte="Journal of Applied Meteorology and Climatology 50(11), 2267-2269", doi="10.1175/JAMC-D-11-0143.1", metodo=_C),
    "thorsson": dict(sez="L", tipo="articolo", autori="Thorsson S., Lindberg F., Eliasson I., Holmer B.", anno="2007", titolo="Different methods for estimating the mean radiant temperature in an outdoor urban setting",
                     fonte="International Journal of Climatology 27(14), 1983-1993", doi="10.1002/joc.1537", metodo=_C),
    "lindberg": dict(sez="L", tipo="articolo", autori="Lindberg F., Holmer B., Thorsson S.", anno="2008", titolo="SOLWEIG 1.0 - Modelling spatial variations of 3D radiant fluxes and mean radiant temperature in complex urban settings",
                     fonte="International Journal of Biometeorology 52(7), 697-713", doi="10.1007/s00484-008-0162-7", metodo=_C),
    "utci": dict(sez="L", tipo="articolo", autori="Bröde P. et al.", anno="2012", titolo="Deriving the operational procedure for the Universal Thermal Climate Index (UTCI)",
                 fonte="International Journal of Biometeorology 56(3), 481-494", doi="10.1007/s00484-011-0454-1", metodo=_C),
    "pytc": dict(sez="L", tipo="articolo", autori="Tartarini F., Schiavon S.", anno="2020", titolo="pythermalcomfort: a Python package for thermal comfort research",
                 fonte="SoftwareX 12, 100578", doi="10.1016/j.softx.2020.100578", metodo=_C),
    "iso7243": dict(sez="L", tipo="standard", autori="ISO", anno="2017", titolo="ISO 7243:2017 Ergonomics of the thermal environment - Assessment of heat stress using the WBGT (wet bulb globe temperature) index",
                    fonte="International Organization for Standardization, Ginevra (3a edizione)", url="https://www.iso.org/standard/67188.html", metodo="pagina ISO letta (titolo, edizione, stato «Published»); testo della norma non consultato (a pagamento)"),
    "iso7726": dict(sez="L", tipo="standard", autori="ISO", anno="2025", titolo="ISO 7726:2025 Ergonomics of the thermal environment - Instruments for measuring and monitoring physical quantities",
                    fonte="International Organization for Standardization, Ginevra (3a edizione, ottobre 2025; sostituisce ISO 7726:1998, ritirata)", url="https://www.iso.org/standard/78238.html",
                    metodo=("pagina ISO letta (titolo, edizione 3, 2025-10, stato «Published», ISO 7726:1998 «Withdrawn»); preambolo (Foreword) dell'anteprima gratuita letto: le modifiche principali sono la "
                            "divisione delle grandezze in fondamentali e derivate e l'introduzione dell'incertezza di misura; l'Annex B (informativo) tratta misura e calcolo della temperatura media radiante; "
                            "testo integrale a pagamento NON consultato. La formula del globo usata dal codice (convezione forzata, c = 1,1e8 v^0,6/(eps D^0,4)) e quella dell'edizione 1998: non riverificata sul testo "
                            "della 2025; compare identica in MDPI Atmosphere 17(12) 1214 (2026, https://www.mdpi.com/2073-4433/17/12/1214), che dichiara di aver consultato entrambe le edizioni "
                            "ma non afferma esplicitamente che la formula sia invariata")),
    "liljegren": dict(sez="L", tipo="articolo", autori="Liljegren J.C., Carhart R.A., Lawday P., Tschopp S., Sharp R.", anno="2008", titolo="Modeling the wet bulb globe temperature using standard meteorological measurements",
                      fonte="Journal of Occupational and Environmental Hygiene 5(10), 645-655", doi="10.1080/15459620802310770", metodo=_C),
    "noaa_solar": dict(sez="L", tipo="web", autori="NOAA Global Monitoring Laboratory", anno="s.d.", titolo="General Solar Position Calculations (equazione del tempo e declinazione da serie di Fourier)",
                       fonte="NOAA GML, Solar Calculator", url="https://gml.noaa.gov/grad/solcalc/calcdetails.html", metodo=_P + ", pagina letta"),
    "spencer": dict(sez="L", tipo="articolo", autori="Spencer J.W.", anno="1971", titolo="Fourier series representation of the position of the sun",
                    fonte="Search 2(5), 172", metodo="citazione bibliografica; il testo originale non e disponibile online: le stesse espressioni (coefficienti) sono riportate dalla pagina NOAA GML [noaa_solar]"),
    "erbs": dict(sez="L", tipo="articolo", autori="Erbs D.G., Klein S.A., Duffie J.A.", anno="1982", titolo="Estimation of the diffuse radiation fraction for hourly, daily and monthly-average global radiation",
                 fonte="Solar Energy 28(4), 293-302", doi="10.1016/0038-092X(82)90302-4", metodo=_C),
    "schroedter2022": dict(sez="L", tipo="articolo", autori="Schroedter-Homscheidt M. et al.", anno="2022", titolo="Surface solar irradiation retrieval from MSG/SEVIRI based on APOLLO Next Generation and HELIOSAT-4 methods",
                           fonte="Meteorologische Zeitschrift 31(6), 455-476", doi="10.1127/metz/2022/1132", metodo=_C),
    "qu2017": dict(sez="L", tipo="articolo", autori="Qu Z. et al.", anno="2017", titolo="Fast radiative transfer parameterisation for assessing the surface solar irradiance: The Heliosat-4 method",
                   fonte="Meteorologische Zeitschrift 26(1), 33-57", doi="10.1127/metz/2016/0781", metodo=_C),
    "gschwind2019": dict(sez="L", tipo="articolo", autori="Gschwind B. et al.", anno="2019", titolo="Improving the McClear model estimating the downwelling solar radiation at ground level in cloud-free conditions - McClear-v3",
                         fonte="Meteorologische Zeitschrift 28(2), 147-163", doi="10.1127/metz/2019/0946", metodo=_C),
    "lefevre2013": dict(sez="L", tipo="articolo", autori="Lefèvre M. et al.", anno="2013", titolo="McClear: a new model estimating downwelling solar radiation at ground level in clear-sky conditions",
                        fonte="Atmospheric Measurement Techniques 6(9), 2403-2418", doi="10.5194/amt-6-2403-2013", metodo=_C),
    "gueymard2016": dict(sez="L", tipo="articolo", autori="Gueymard C.A., Ruiz-Arias J.A.", anno="2016", titolo="Extensive worldwide validation and climate sensitivity analysis of direct irradiance predictions from 1-min global irradiance",
                         fonte="Solar Energy 128, 1-30", doi="10.1016/j.solener.2015.10.010", metodo=_C),
    "duffie": dict(sez="L", tipo="libro", autori="Duffie J.A., Beckman W.A.", anno="2013", titolo="Solar Engineering of Thermal Processes (4a ed.)",
                   fonte="Wiley, Hoboken (NJ)", doi="10.1002/9781118671603", metodo=_C),
    "kopp": dict(sez="L", tipo="articolo", autori="Kopp G., Lean J.L.", anno="2011", titolo="A new, lower value of total solar irradiance: evidence and climate significance",
                 fonte="Geophysical Research Letters 38, L01706", doi="10.1029/2010GL045777", metodo=_C),
    "wmo8": dict(sez="L", tipo="rapporto", autori="WMO (Organizzazione meteorologica mondiale)", anno="2025", titolo="Guide to Instruments and Methods of Observation (WMO-No. 8), Volume I - Measurement of Meteorological Variables, cap. 4 (umidita)",
                 fonte="WMO, Ginevra", url="https://library.wmo.int/records/item/41650-guide-to-instruments-and-methods-of-observation",
                 metodo="pagina della biblioteca WMO letta (edizione 2025 del volume I); la formula 6,112 exp[17,62 t/(243,12 + t)] (allegato 4.B delle edizioni 2018 e 2023) e riportata da fonti secondarie, non riverificata sul volume 2025"),
    "sonntag": dict(sez="L", tipo="articolo", autori="Sonntag D.", anno="1990", titolo="Important new values of the physical constants of 1986, vapour pressure formulations based on the ITS-90, and psychrometer formulae",
                    fonte="Zeitschrift fur Meteorologie 40(5), 340-344", metodo="citazione bibliografica (volume e pagine concordi in piu fonti); il testo originale non e disponibile online"),
    "eurostat_dd": dict(sez="L", tipo="web", autori="Eurostat", anno="s.d.", titolo="Cooling and heating degree days by country - annual data (nrg_chdd_a), metadati di riferimento (ESMS)",
                        fonte="Commissione europea, Eurostat", url="https://ec.europa.eu/eurostat/cache/metadata/en/nrg_chdd_esms.htm", metodo=_P + ", metadati letti"),
    "nairn": dict(sez="L", tipo="articolo", autori="Nairn J., Fawcett R.", anno="2015", titolo="The excess heat factor: a metric for heatwave intensity and its use in classifying heatwave severity",
                  fonte="International Journal of Environmental Research and Public Health 12(1), 227-253", doi="10.3390/ijerph120100227", metodo=_C),
    "lancet": dict(sez="L", tipo="web", autori="Lancet Countdown", anno="s.d.", titolo="Indicatore 1.1.1 - Heatwave exposure (data explorer e definizione)",
                   fonte="The Lancet Countdown on health and climate change", url="https://data.lancetcountdown.org/data-explorer/1.1.1-heatwave-exposure", metodo=_P + ", definizione letta"),
    "fao56": dict(sez="L", tipo="rapporto", autori="Allen R.G., Pereira L.S., Raes D., Smith M.", anno="1998", titolo="Crop evapotranspiration - Guidelines for computing crop water requirements",
                  fonte="FAO Irrigation and Drainage Paper 56, FAO, Roma (cap. 3)", url="https://www.fao.org/4/x0490e/x0490e07.htm", metodo=_P + ", equazioni di Ra lette"),
    "hargreaves": dict(sez="L", tipo="articolo", autori="Hargreaves G.H., Samani Z.A.", anno="1985", titolo="Reference crop evapotranspiration from temperature",
                       fonte="Applied Engineering in Agriculture 1(2), 96-99", doi="10.13031/2013.26773", metodo=_C),
    "unccd": dict(sez="L", tipo="rapporto", autori="UNCCD", anno="2024", titolo="The Global Threat of Drying Lands: regional and global aridity trends and future projections",
                  fonte="United Nations Convention to Combat Desertification, Bonn", url="https://www.unccd.int/sites/default/files/2024-12/aridity_report.pdf", metodo="PDF ufficiale scaricato, titolo letto; classi UNEP dell'indice di aridita riportate nel documento"),
    "oiv": dict(sez="L", tipo="rapporto", autori="OIV (Organizzazione internazionale della vigna e del vino)", anno="2012", titolo="Resolution OIV-VITI 423-2012 REV1: OIV guidelines for vitiviniculture zoning (indici di Huglin e di Winkler)",
                fonte="OIV, Parigi", url="https://www.oiv.int/public/medias/400/viti-2012-1-en.pdf", metodo="PDF ufficiale scaricato; la risoluzione cita gli indici di Winkler e Huglin tra i gradi-giorno"),
    "huglin": dict(sez="L", tipo="articolo", autori="Huglin P.", anno="1978", titolo="Nouveau mode d'evaluation des possibilites heliothermiques d'un milieu viticole",
                   fonte="Comptes Rendus de l'Academie d'Agriculture de France 64, 1117-1126", metodo="citazione bibliografica; il testo originale non e disponibile online; i coefficienti k per latitudine sono quelli dello standard OIV [oiv]"),

    # SPI, SPEI e FWI (sviluppo_fasi_bc)
    "mckee1993": dict(sez="L", tipo="articolo", autori="McKee T.B., Doesken N.J., Kleist J.", anno="1993", titolo="The relationship of drought frequency and duration to time scales",
                      fonte="Proceedings of the 8th Conference on Applied Climatology, American Meteorological Society, Boston, 179-184", url="https://climate.colostate.edu/pdfs/relationshipofdroughtfrequency.pdf",
                      metodo="PDF ufficiale raggiunto (HTTP 200), titolo e metodo dello SPI letti"),
    "vicente2010": dict(sez="L", tipo="articolo", autori="Vicente-Serrano S.M., Begueria S., Lopez-Moreno J.I.", anno="2010", titolo="A multiscalar drought index sensitive to global warming: the Standardized Precipitation Evapotranspiration Index",
                        fonte="Journal of Climate 23(7), 1696-1718", doi="10.1175/2009JCLI2909.1", metodo=_C),
    "begueria2014": dict(sez="L", tipo="articolo", autori="Begueria S., Vicente-Serrano S.M., Reig F., Latorre B.", anno="2014", titolo="Standardized precipitation evapotranspiration index (SPEI) revisited: parameter fitting, evapotranspiration models, tools, datasets and drought monitoring",
                         fonte="International Journal of Climatology 34(10), 3001-3023", doi="10.1002/joc.3887", metodo=_C),
    "thom1958": dict(sez="L", tipo="articolo", autori="Thom H.C.S.", anno="1958", titolo="A note on the gamma distribution", fonte="Monthly Weather Review 86(4), 117-122",
                     doi="10.1175/1520-0493(1958)086<0117:ANOTGD>2.0.CO;2", metodo=_C),
    "vanwagner1987": dict(sez="L", tipo="rapporto", autori="Van Wagner C.E.", anno="1987", titolo="Development and structure of the Canadian Forest Fire Weather Index System",
                          fonte="Forestry Technical Report 35, Canadian Forestry Service, Ottawa", url="https://cfs.nrcan.gc.ca/publications?id=19927", metodo=_P + ", titolo letto"),
    "vanwagner1985": dict(sez="L", tipo="rapporto", autori="Van Wagner C.E., Pickett T.L.", anno="1985", titolo="Equations and FORTRAN program for the Canadian Forest Fire Weather Index System",
                          fonte="Forestry Technical Report 33, Canadian Forestry Service, Ottawa", url="https://cfs.nrcan.gc.ca/publications?id=19973", metodo=_P + ", titolo letto"),
    "wang2015": dict(sez="L", tipo="rapporto", autori="Wang Y., Anderson K.R., Suddaby R.M.", anno="2015",
                     titolo="Updated source code for calculating fire danger indices in the Canadian Forest Fire Weather Index System",
                     fonte="Information Report NOR-X-424, Natural Resources Canada, Canadian Forest Service, Northern Forestry Centre, Edmonton", url="https://cfs.nrcan.gc.ca/publications?id=36461",
                     metodo=_P + ", codice e tabella 7 letti"),
    "effis": dict(sez="L", tipo="web", autori="EFFIS (European Forest Fire Information System)", anno="s.d.", titolo="Fire danger forecast: classi di pericolo del Fire Weather Index",
                  fonte="Copernicus Emergency Management Service", url="https://forest-fire.emergency.copernicus.eu/about-effis/technical-background/fire-danger-forecast", metodo=_P + ", soglie delle classi lette"),
    "winkler": dict(sez="L", tipo="libro", autori="Amerine M.A., Winkler A.J.", anno="1944", titolo="Composition and quality of musts and wines of California grapes",
                    fonte="Hilgardia 15(6), 493-675", doi="10.3733/hilg.v15n06p493", metodo=_C),
    "nmsu": dict(sez="L", tipo="rapporto", autori="New Mexico State University, Cooperative Extension Service", anno="s.d.", titolo="Guida H-338: growing degree days e regioni climatiche (Winkler 1974)",
                 fonte="NMSU College of ACES", url="https://pubs.nmsu.edu/_h/H338/", metodo=_P + ", tabella delle regioni in gradi-giorno letta"),
    # indici bioclimatici e mensili (sviluppo_indici)
    "odonnell2012": dict(sez="L", tipo="rapporto", autori="O'Donnell M.S., Ignizio D.A.", anno="2012", titolo="Bioclimatic predictors for supporting ecological applications in the conterminous United States",
                         fonte="U.S. Geological Survey Data Series 691", doi="10.3133/ds691", metodo="PDF ufficiale USGS letto (definizioni BIO1-BIO19, trimestri e coefficiente di variazione con 1 + media)"),
    "worldclim": dict(sez="L", tipo="web", autori="WorldClim", anno="s.d.", titolo="Bioclimatic variables",
                      fonte="WorldClim", url="https://www.worldclim.org/data/bioclim.html", metodo=_P + ", elenco BIO1-BIO19 letto"),
    "demartonne1926": dict(sez="L", tipo="articolo", autori="De Martonne E.", anno="1926", titolo="Une nouvelle fonction climatologique: l'indice d'aridité",
                           fonte="La Météorologie 2, 449-458", metodo="citazione bibliografica; il testo originale non è stato consultato: formula P/(T + 10) da fonti secondarie (Banca Mondiale, Baltas 2007)"),
    "baltas2007": dict(sez="L", tipo="articolo", autori="Baltas E.", anno="2007", titolo="Spatial distribution of climatic indices in northern Greece",
                       fonte="Meteorological Applications 14(1), 69-78", doi="10.1002/met.7", metodo="Wiley (autori, anno, titolo, rivista, pagine); classi dell'indice di De Martonne lette su articoli che le riportano"),
    "lang1920": dict(sez="L", tipo="libro", autori="Lang R.", anno="1920", titolo="Verwitterung und Bodenbildung als Einführung in die Bodenkunde",
                     fonte="Schweizerbart, Stoccarda", metodo="citazione bibliografica; il testo originale non è stato consultato: formula P/T e classi da Češljar et al. 2021"),
    "cesljar2021": dict(sez="L", tipo="articolo", autori="Češljar G. et al.", anno="2021", titolo="Determination of forest decline due to the action of dominant stress factor through monitoring of defoliation - case study of Maljen, Serbia",
                        fonte="Agriculture and Forestry 67(2), 211-226", doi="10.17707/AgricultForest.67.2.15", metodo="PDF dell'articolo letto (tabella delle classi del pluviofattore di Lang)"),
    "emberger1930": dict(sez="L", tipo="articolo", autori="Emberger L.", anno="1930", titolo="La végétation de la région méditerranéenne. Essai d'une classification des groupements végétaux",
                         fonte="Revue générale de botanique 42, 641-662 e 705-721", metodo="citazione bibliografica; il testo originale non è stato consultato: formula e piani da fonti secondarie [emberger_ee, pik_indici]"),
    "emberger_ee": dict(sez="L", tipo="web", autori="Encyclopédie de l'environnement", anno="2025", titolo="The Emberger index",
                        fonte="Encyclopédie de l'environnement", url="https://www.encyclopedie-environnement.org/en/zoom/the-emberger-index/", metodo=_P + ", testo letto (M e m in kelvin, piani bioclimatici)"),
    "pik_indici": dict(sez="L", tipo="rapporto", autori="Potsdam-Institut für Klimafolgenforschung (PIK)", anno="s.d.", titolo="Climatic indices (documento tecnico con le classi degli indici di aridità)",
                       fonte="PIK", url="https://www.pik-potsdam.de/~lasch/Dokumente/climatic_indices.docx", metodo="documento scaricato e letto (limiti dei piani del quoziente di Emberger)"),
    "rapetti1989": dict(sez="L", tipo="articolo", autori="Rapetti F., Vittorini S.", anno="1989", titolo="Aspetti del clima nei versanti tirrenico ed adriatico lungo l'allineamento Livorno-Monte Cimone-Modena",
                        fonte="Atti della Società Toscana di Scienze Naturali, Memorie, Serie A 96, 159-192", url="http://www.stsn.it/AttiA1989/piccini-pranzini/rapetti-vittorini.pdf", metodo="PDF letto (il sito della Società risponde solo in http): sigla del regime con le iniziali delle stagioni in ordine decrescente"),
    "zhang2005": dict(sez="L", tipo="articolo", autori="Zhang X., Hegerl G., Zwiers F.W., Kenyon J.", anno="2005", titolo="Avoiding inhomogeneity in percentile-based indices of temperature extremes",
                      fonte="Journal of Climate 18(11), 1641-1651", doi="10.1175/JCLI3366.1", metodo="pagina dell'editore (AMS) letta; procedura confrontata con xclim (bootstrap=True)"),
    "xclim": dict(sez="L", tipo="articolo", autori="Bourgault P. et al.", anno="2023", titolo="xclim: xarray-based climate data analytics",
                  fonte="Journal of Open Source Software 8(85), 5415", doi="10.21105/joss.05415", metodo=_C),
    "critic": dict(sez="L", tipo="articolo", autori="Diakoulaki D., Mavrotas G., Papayannakis L.", anno="1995", titolo="Determining objective weights in multiple criteria problems: the CRITIC method",
                   fonte="Computers & Operations Research 22(7), 763-770", doi="10.1016/0305-0548(94)00059-H", metodo=_C),
    "shannon": dict(sez="L", tipo="articolo", autori="Shannon C.E.", anno="1948", titolo="A mathematical theory of communication",
                    fonte="Bell System Technical Journal 27(3), 379-423", doi="10.1002/j.1538-7305.1948.tb01338.x", metodo=_C),
    "hwang": dict(sez="L", tipo="libro", autori="Hwang C.L., Yoon K.", anno="1981", titolo="Multiple Attribute Decision Making: Methods and Applications",
                  fonte="Springer, Berlino (Lecture Notes in Economics and Mathematical Systems 186)", doi="10.1007/978-3-642-48318-9", metodo=_C),
    "ipcc": dict(sez="L", tipo="libro", autori="IPCC", anno="2014", titolo="Climate Change 2014: Impacts, Adaptation, and Vulnerability. Part A: Global and Sectoral Aspects (contributo del GdL II al quinto rapporto di valutazione)",
                 fonte="Cambridge University Press", doi="10.1017/CBO9781107415379", metodo=_C),
    "oecd_jrc": dict(sez="L", tipo="libro", autori="OECD, Commissione europea - JRC", anno="2008", titolo="Handbook on Constructing Composite Indicators: Methodology and User Guide",
                     fonte="OECD Publishing, Parigi", doi="10.1787/9789264043466-en", metodo=_C),
    "cannon": dict(sez="L", tipo="articolo", autori="Cannon A.J., Sobie S.R., Murdock T.Q.", anno="2015", titolo="Bias correction of GCM precipitation by quantile mapping: how well do methods preserve changes in quantiles and extremes?",
                   fonte="Journal of Climate 28(17), 6938-6959", doi="10.1175/JCLI-D-14-00754.1", metodo=_C),
    "hyndman": dict(sez="L", tipo="articolo", autori="Hyndman R.J., Fan Y.", anno="1996", titolo="Sample quantiles in statistical packages",
                    fonte="The American Statistician 50(4), 361-365", doi="10.1080/00031305.1996.10473566", metodo=_C),
    "spearman": dict(sez="L", tipo="articolo", autori="Spearman C.", anno="1904", titolo="The proof and measurement of association between two things",
                     fonte="The American Journal of Psychology 15(1), 72-101", doi="10.2307/1412159", metodo=_C),
    "hersbach": dict(sez="L", tipo="articolo", autori="Hersbach H. et al.", anno="2020", titolo="The ERA5 global reanalysis",
                     fonte="Quarterly Journal of the Royal Meteorological Society 146(730), 1999-2049", doi="10.1002/qj.3803", metodo=_C),
    "rouse": dict(sez="L", tipo="rapporto", autori="Rouse J.W., Haas R.H., Schell J.A., Deering D.W.", anno="1974", titolo="Monitoring vegetation systems in the Great Plains with ERTS",
                  fonte="Third ERTS-1 Symposium, NASA SP-351, vol. 1, 309-317", url="https://ntrs.nasa.gov/citations/19740022614", metodo="scheda NASA NTRS letta (titolo, autori, anno)"),
    "bowler2010": dict(sez="L", tipo="articolo", autori="Bowler D.E., Buyung-Ali L., Knight T.M., Pullin A.S.", anno="2010", titolo="Urban greening to cool towns and cities: A systematic review of the empirical evidence",
                       fonte="Landscape and Urban Planning 97(3), 147-155", doi="10.1016/j.landurbplan.2010.05.006", metodo=_C + "; riassunto letto (26 effetti da 16 studi, parco in media 0,94 °C più fresco di giorno)"),
    "armson2012": dict(sez="L", tipo="articolo", autori="Armson D., Stringer P., Ennos A.R.", anno="2012", titolo="The effect of tree shade and grass on surface and globe temperatures in an urban area",
                       fonte="Urban Forestry & Urban Greening 11(3), 245-255", doi="10.1016/j.ufug.2012.05.002", metodo=_C + "; riassunto letto (erba: superficie fino a 24 °C in meno, ombra degli alberi: globo 5-7 °C in meno)"),
    "voelker2013": dict(sez="L", tipo="articolo", autori="Völker S., Baumeister H., Claßen T., Hornberg C., Kistemann T.", anno="2013", titolo="Evidence for the temperature-mitigating capacity of urban blue space: a health geographic perspective",
                        fonte="Erdkunde 67(4), 355-371", doi="10.3112/erdkunde.2013.04.05", metodo=_C + "; riassunto letto (meta-analisi: raffrescamento di 2,5 K, IC 95 % 1,9-3,2, in estate)"),
    "horn1981": dict(sez="L", tipo="articolo", autori="Horn B.K.P.", anno="1981", titolo="Hill shading and the reflectance map",
                     fonte="Proceedings of the IEEE 69(1), 14-47", doi="10.1109/PROC.1981.11918", metodo=_C + "; metodo delle differenze finite 3x3 pesate per pendenza ed esposizione"),
    "tarquini2007": dict(sez="D", tipo="articolo", autori="Tarquini S., Isola I., Favalli M., Mazzarini F., Bisson M., Pareschi M.T., Boschi E.", anno="2007", titolo="TINITALY/01: a new Triangular Irregular Network of Italy",
                         fonte="Annals of Geophysics 50(3), 407-425", doi="10.4401/ag-4424", metodo=_C + "; citazione richiesta dalla pagina TINITALY"),
    "tarquini2012": dict(sez="D", tipo="articolo", autori="Tarquini S., Vinci S., Favalli M., Doumaz F., Fornaciai A., Nannipieri L.", anno="2012", titolo="Release of a 10-m-resolution DEM for the Italian territory: Comparison with global-coverage DEMs and anaglyph-mode exploration via the web",
                         fonte="Computers & Geosciences 38(1), 168-170", doi="10.1016/j.cageo.2011.04.018", metodo=_C),
    "favalli2017": dict(sez="D", tipo="articolo", autori="Favalli M., Fornaciai A.", anno="2017", titolo="Visualization and comparison of DEM-derived parameters. Application to volcanic areas",
                        fonte="Geomorphology 290, 69-84", doi="10.1016/j.geomorph.2017.02.029", metodo=_C + "; indicata dall'INGV come riferimento dei prodotti derivati TINITALY (SVF, apertura, pendenza)"),
    "isa": dict(sez="L", tipo="web", autori="Young A.T.", anno="s.d.", titolo="The Standard Atmosphere (atmosfera standard ICAO/ISA: gradiente verticale troposferico di 6,5 °C per km, 15 °C al livello del mare)",
            fonte="San Diego State University (aty.sdsu.edu)", url="https://aty.sdsu.edu/explain/thermal/std_atm.html", metodo=_P + ", testo letto (gradiente 6,5 °C/km; il documento ICAO 7488 non è ad accesso libero)"),
    "dutra2020": dict(sez="L", tipo="articolo", autori="Dutra E. et al.", anno="2020", titolo="Environmental Lapse Rate for High-Resolution Land Surface Downscaling: An Application to ERA5",
                      fonte="Earth and Space Science 7(5), e2019EA000984", doi="10.1029/2019EA000984", metodo=_C + "; riassunto letto (gradiente osservato di 4,5 K/km nell'ovest degli USA, minore del 6,5 K/km usato di solito; correzione di quota di ERA5 con gradiente costante e con campi di gradiente)"),
    "munoz2021": dict(sez="L", tipo="articolo", autori="Muñoz-Sabater J. et al.", anno="2021", titolo="ERA5-Land: a state-of-the-art global reanalysis dataset for land applications",
                      fonte="Earth System Science Data 13(9), 4349-4383", doi="10.5194/essd-13-4349-2021", metodo=_C + "; pagina dell'articolo letta (correzione di quota di ERA5 con gradiente verticale per la temperatura e umidità relativa costante)"),
    "cucchi2020": dict(sez="L", tipo="articolo", autori="Cucchi M. et al.", anno="2020", titolo="WFDE5: bias-adjusted ERA5 reanalysis data for impact studies",
                       fonte="Earth System Science Data 12(3), 2097-2120", doi="10.5194/essd-12-2097-2020", metodo=_C + "; testo letto (prima la correzione di quota con gradiente per la temperatura, poi la correzione dei bias; umidità specifica a umidità relativa fissa)"),
    "weedon2014": dict(sez="L", tipo="articolo", autori="Weedon G.P. et al.", anno="2014", titolo="The WFDEI meteorological forcing data set: WATCH Forcing Data methodology applied to ERA-Interim reanalysis data",
                       fonte="Water Resources Research 50(9), 7505-7514", doi="10.1002/2014WR015638", metodo=_C + "; citata per la sequenza correzione di quota poi correzione dei bias (lo stesso schema di WFDE5): il contenuto non è stato riletto qui"),
    "kunkel1989": dict(sez="L", tipo="articolo", autori="Kunkel K.E.", anno="1989", titolo="Simple Procedures for Extrapolation of Humidity Variables in the Mountainous Western United States",
                       fonte="Journal of Climate 2(7), 656-670", doi="10.1175/1520-0442(1989)002<0656:SPFEOH>2.0.CO;2", metodo=_C),
    "feld2013": dict(sez="L", tipo="articolo", autori="Feld S.I., Cristea N.C., Lundquist J.D.", anno="2013", titolo="Representing atmospheric moisture content along mountain slopes: Examination using distributed sensors in the Sierra Nevada, California",
                     fonte="Water Resources Research 49(7), 4424-4441", doi="10.1002/wrcr.20318", metodo=_C + "; riassunto letto (algoritmi empirici di estrapolazione del punto di rugiada con errori fino a 9,9 °C; errore stagionale per il punto di rugiada ricavato dalla temperatura)"),
    "rolland2003": dict(sez="L", tipo="articolo", autori="Rolland C.", anno="2003", titolo="Spatial and Seasonal Variations of Air Temperature Lapse Rates in Alpine Regions",
                        fonte="Journal of Climate 16(7), 1032-1046", doi="10.1175/1520-0442(2003)016<1032:SASVOA>2.0.CO;2", metodo=_C),
    "minder2010": dict(sez="L", tipo="articolo", autori="Minder J.R., Mote P.W., Lundquist J.D.", anno="2010", titolo="Surface temperature lapse rates over complex terrain: Lessons from the Cascade Mountains",
                       fonte="Journal of Geophysical Research: Atmospheres 115(D14)", doi="10.1029/2009JD013493", metodo=_C + "; riassunto letto (gradiente medio annuo 3,9-5,2 °C/km sul versante al vento, da 2,5-3,5 a 6,5-7,5 °C/km fra stagioni e ore)"),
    "carlson": dict(sez="L", tipo="articolo", autori="Carlson T.N., Ripley D.A.", anno="1997", titolo="On the relation between NDVI, fractional vegetation cover, and leaf area index",
                    fonte="Remote Sensing of Environment 62(3), 241-252", doi="10.1016/S0034-4257(97)00104-1", metodo=_C),
    "montandon": dict(sez="L", tipo="articolo", autori="Montandon L.M., Small E.E.", anno="2008", titolo="The impact of soil reflectance on the quantification of the green vegetation fraction from NDVI",
                      fonte="Remote Sensing of Environment 112(4), 1835-1845", doi="10.1016/j.rse.2007.09.007", metodo=_C + "; scheda NASA NTRS letta (NDVI medio del suolo 0,2, deviazione standard 0,1, 2906 campioni)"),
    "bonafoni2020": dict(sez="L", tipo="articolo", autori="Bonafoni S., Sekertekin A.", anno="2020", titolo="Albedo Retrieval From Sentinel-2 by New Narrow-to-Broadband Conversion Coefficients",
                         fonte="IEEE Geoscience and Remote Sensing Letters 17(9), 1618-1622", doi="10.1109/LGRS.2020.2967085",
                         metodo=_C + "; abstract letto (Università di Perugia); i sei coefficienti riletti da due fonti secondarie indipendenti che li riportano integralmente (Cheng et al. 2025, ESSD 17, 2147, eq. 2, e tesi Lund University)"),
    "ranjbar2025": dict(sez="L", tipo="articolo", autori="Ranjbar S., Losos D., Hoffman S., Arabi S., Desai A., Stoy P.C.", anno="2025", titolo="Near Real-Time Mapping of All-Sky Land Surface Temperature From GOES-R Using Machine Learning",
                        fonte="Journal of Geophysical Research: Machine Learning and Computation 2(2), e2024JH000464", doi="10.1029/2024JH000464",
                        metodo=_C + "; tabella 1 letta sulla pagina dell'editore (emissività ASTER spectral library per classe IGBP: «Urban and Built-up» 0,960 ± 0,008 a 10,25-10,95 µm e 0,969 ± 0,006 a 10,95-11,65 µm)"),
    "snyder1998": dict(sez="L", tipo="articolo", autori="Snyder W.C., Wan Z., Zhang Y., Feng Y.-Z.", anno="1998", titolo="Classification-based emissivity for land surface temperature measurement from space",
                       fonte="International Journal of Remote Sensing 19(14), 2753-2774", doi="10.1080/014311698214497", metodo=_C + "; valori MODIS di banda 31 per classe letti per intero (tabella 1) nel rapporto ATBD di Wan (1997), https://modis.gsfc.nasa.gov/MODIS/LAND/REPORTS/wan.1997.4.pdf: urbano verde 0,970 e secco 0,966, acqua 0,992, foreste verdi 0,987-0,989, erba verde 0,987 e secca 0,973, arbusti 0,970-0,972, suoli nudi 0,965-0,977, con lo scarto rms_m_em di ogni classe (dal 12/12/2026 anche per la tabella per classe di superficie)"),
    "stewart_oke2012": dict(sez="L", tipo="articolo", autori="Stewart I.D., Oke T.R.", anno="2012", titolo="Local Climate Zones for Urban Temperature Studies",
                            fonte="Bulletin of the American Meteorological Society 93(12), 1879-1900", doi="10.1175/BAMS-D-11-00019.1",
                            metodo=_C + "; tabella 4 letta il 12/12/2026 in una copia universitaria (albedo di superficie: LCZ A 0,10-0,20, B 0,15-0,25, C 0,15-0,30, D 0,15-0,25, E 0,15-0,30, F 0,20-0,35, G 0,02-0,10; LCZ 1-10 da 0,10 a 0,35)"),
    "bretz1992": dict(sez="L", tipo="documento", autori="Bretz S., Akbari H., Rosenfeld A., Taha H.", anno="1992", titolo="Implementation of Solar-Reflective Surfaces: Materials and Utility Programs (rapporto LBL-32467)",
                      fonte="Lawrence Berkeley Laboratory", url="https://www.osti.gov/servlets/purl/10172670",
                      metodo=_P + ", tabella letta il 12/12/2026 (aree urbane di città di latitudine media senza neve: intervallo 0,10-0,27, media 0,15, da Martien et al. 1989)"),
    "oke1987": dict(sez="L", tipo="web", autori="Keogh S., Mills G., Fealy R.", anno="s.d.", titolo="The energy budget of the urban surface: two locations in Dublin (tabella 1, modificata da Oke 1987: erba con albedo 0,26 ed emissività 0,95)",
                    fonte="Maynooth University, archivio istituzionale", url="https://mural.maynoothuniversity.ie/id/eprint/5602/1/RF_energy.pdf", metodo=_P + ", tabella letta il 12/12/2026 (fonte secondaria della tabella di Oke 1987, Boundary Layer Climates)"),
    "umep_solweig": dict(sez="L", tipo="web", autori="UMEP, Urban Multi-scale Environmental Predictor", anno="s.d.", titolo="SOLWEIG, manuale: parametri ambientali (suolo: albedo 0,15 ed emissività 0,95; pareti: 0,20 e 0,90, valori predefiniti)",
                         fonte="UMEP documentation", url="https://umep-docs.readthedocs.io/en/latest/OtherManuals/SOLWEIG.html", metodo=_P + ", testo letto il 12/12/2026"),
    "eea_imd2024": dict(sez="L", tipo="web", autori="Agenzia europea dell'ambiente (EEA), Copernicus Land Monitoring Service", anno="2026", titolo="Imperviousness Density 2024 (raster 10 m), Europe, 3-yearly, May 2026: scheda del catalogo (codici dei pixel: 0 non impermeabile, 1-100 densità in %, 255 fuori area; Sentinel-2 gennaio-dicembre 2024)",
                        fonte="EEA, catalogo dei metadati SDI", url="https://sdi.eea.europa.eu/catalogue/srv/api/records/f0bcb6f0-d775-4218-bec1-13adea01ff8f?language=all", metodo=_P + ", scheda letta il 12/12/2026 (creata 21/04/2026, pubblicata 22/04/2026, edizione 01.00, DOI 10.2909/f0bcb6f0-d775-4218-bec1-13adea01ff8f risolto)"),
    "ispra_definizioni": dict(sez="L", tipo="web", autori="ISPRA (Istituto superiore per la protezione e la ricerca ambientale)", anno="s.d.", titolo="Il consumo di suolo: definizioni (consumo di suolo permanente e reversibile)",
                              fonte="ISPRA", url="https://www.isprambiente.gov.it/it/attivita/suolo-e-territorio/suolo/il-consumo-di-suolo/definizioni", metodo=_P + ", testo letto il 12/12/2026 (permanente: edifici, strade pavimentate, ferrovia, piste, piazzali impermeabilizzati o pavimentati, serre permanenti pavimentate, discariche; reversibile: aree non pavimentate, cantieri, terra battuta, fotovoltaico a terra, aree estrattive)"),
    "sobrino2000": dict(sez="L", tipo="articolo", autori="Sobrino J.A., Raissouni N.", anno="2000", titolo="Toward remote sensing methods for land cover dynamic monitoring: application to Morocco",
                        fonte="International Journal of Remote Sensing 21(2), 353-366", doi="10.1080/014311600210876", metodo=_C),
    "sobrino2004": dict(sez="L", tipo="articolo", autori="Sobrino J.A., Jiménez-Muñoz J.C., Paolini L.", anno="2004", titolo="Land surface temperature retrieval from LANDSAT TM 5",
                        fonte="Remote Sensing of Environment 90(4), 434-440", doi="10.1016/j.rse.2004.02.003", metodo=_C),
    "sobrino2008": dict(sez="L", tipo="articolo", autori="Sobrino J.A., Jiménez-Muñoz J.C., Sòria G., Romaguera M., Guanter L., Moreno J., Plaza A., Martínez P.", anno="2008",
                        titolo="Land surface emissivity retrieval from different VNIR and TIR sensors", fonte="IEEE Transactions on Geoscience and Remote Sensing 46(2), 316-327",
                        doi="10.1109/TGRS.2007.904834", metodo=_C),
    "artis": dict(sez="L", tipo="articolo", autori="Artis D.A., Carnahan W.H.", anno="1982", titolo="Survey of emissivity variability in thermography of urban areas",
                  fonte="Remote Sensing of Environment 12(4), 313-329", doi="10.1016/0034-4257(82)90043-8", metodo=_C),
    "avdan": dict(sez="L", tipo="articolo", autori="Avdan U., Jovanovska G.", anno="2016", titolo="Algorithm for automated mapping of land surface temperature using Landsat 8 satellite data",
                  fonte="Journal of Sensors 2016, 1480307", doi="10.1155/2016/1480307", metodo=_C),
    "mcfeeters": dict(sez="L", tipo="articolo", autori="McFeeters S.K.", anno="1996", titolo="The use of the Normalized Difference Water Index (NDWI) in the delineation of open water features",
                      fonte="International Journal of Remote Sensing 17(7), 1425-1432", doi="10.1080/01431169608948714", metodo=_C),
    "peng": dict(sez="L", tipo="articolo", autori="Peng S. et al.", anno="2012", titolo="Surface urban heat island across 419 global big cities",
                 fonte="Environmental Science & Technology 46(2), 696-703", doi="10.1021/es2030438", metodo=_C),
    "cdse_lst": dict(sez="L", tipo="web", autori="Copernicus Data Space Ecosystem", anno="s.d.", titolo="Custom script «Land surface temperature mapping» per Landsat 8-9 (Sentinel Hub custom scripts repository)",
                     fonte="Sentinel Hub / CDSE", url="https://custom-scripts.sentinel-hub.com/custom-scripts/landsat-8/land_surface_temperature_mapping/", metodo=_P + ", script letto"),
    "cdse_doc": dict(sez="L", tipo="web", autori="Copernicus Data Space Ecosystem", anno="s.d.", titolo="Documentazione dell'API Sentinel Hub: Sentinel-2 L2A, Landsat 8-9 e Sentinel-3 SLSTR L2",
                     fonte="CDSE Documentation", url="https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/S3SLSTRL2.html", metodo=_P),
    "osm_wiki": dict(sez="L", tipo="web", autori="OpenStreetMap contributors", anno="s.d.", titolo="OpenStreetMap Wiki: chiavi e tag usati (highway, amenity=taxi, amenity=charging_station, parking)",
                     fonte="OpenStreetMap Wiki", url="https://wiki.openstreetmap.org/wiki/Key:highway", metodo=_P + " (pagine Key:highway, Tag:amenity=taxi, Tag:amenity=charging_station, Key:parking)"),
    # ------------------------------------------------------------------ normativa europea e nazionale
    "n_clima": dict(sez="N", tipo="norma", autori="Parlamento europeo e Consiglio", anno="2021", titolo="Regolamento (UE) 2021/1119 del 30 giugno 2021 che istituisce il quadro per il conseguimento della neutralita climatica («Normativa europea sul clima»), art. 5 (adattamento ai cambiamenti climatici)",
                    fonte="GU L 243 del 9.7.2021, pp. 1-17", url="https://eur-lex.europa.eu/eli/reg/2021/1119/oj", metodo=_E),
    "n_adatt": dict(sez="N", tipo="norma", autori="Commissione europea", anno="2021", titolo="COM(2021) 82 final del 24.2.2021: Plasmare un'Europa resiliente ai cambiamenti climatici - la nuova strategia dell'UE di adattamento ai cambiamenti climatici",
                    fonte="Comunicazione al Parlamento europeo, al Consiglio, al Comitato economico e sociale e al Comitato delle regioni", url="https://eur-lex.europa.eu/legal-content/IT/TXT/?uri=CELEX:52021DC0082", metodo=_E),
    "n_tass": dict(sez="N", tipo="norma", autori="Parlamento europeo e Consiglio", anno="2020", titolo="Regolamento (UE) 2020/852 del 18 giugno 2020 relativo all'istituzione di un quadro che favorisce gli investimenti sostenibili (Tassonomia), art. 17 (principio di non arrecare un danno significativo, DNSH)",
                   fonte="GU L 198 del 22.6.2020, pp. 13-43", url="https://eur-lex.europa.eu/eli/reg/2020/852/oj", metodo=_E),
    "n_tass_del": dict(sez="N", tipo="norma", autori="Commissione europea", anno="2021", titolo="Regolamento delegato (UE) 2021/2139 del 4 giugno 2021 (criteri di vaglio tecnico per mitigazione e adattamento ai cambiamenti climatici), allegato II, appendice A: criteri DNSH generici per l'adattamento (valutazione del rischio climatico e della vulnerabilita)",
                       fonte="GU L 442 del 9.12.2021, pp. 1-349", url="https://eur-lex.europa.eu/eli/reg_del/2021/2139/oj", metodo=_E + "; appendice A letta nella versione consolidata"),
    "n_tass_app": dict(sez="N", tipo="atto", autori="Commissione europea", anno="2021", titolo="EU Taxonomy Compass, Appendix A: Generic criteria for DNSH to climate change adaptation (regolamento delegato (UE) 2021/2139, sezione I: screening dei pericoli, valutazione del rischio climatico e della vulnerabilita, valutazione delle soluzioni di adattamento; sezione II: classificazione dei pericoli legati al clima)",
                       fonte="Commissione europea, EU Taxonomy Compass (testo dell'appendice A all'allegato II del regolamento delegato (UE) 2021/2139; elenco dei pericoli non esaustivo, nota 190)", url="https://ec.europa.eu/sustainable-finance-taxonomy/assets/documents/TCE%20Appendix%20A.pdf", metodo="PDF ufficiale letto l'11/12/2026: sezioni I e II (tabella dei pericoli cronici e acuti per temperatura, vento, acqua e massa solida)"),
    "n_dnsh": dict(sez="N", tipo="norma", autori="Ministero dell'economia e delle finanze, Ragioneria generale dello Stato", anno="2024", titolo="Circolare del 14 maggio 2024, n. 22: aggiornamento della Guida operativa per il rispetto del principio di non arrecare danno significativo all'ambiente (DNSH)",
                   fonte="MEF-RGS (aggiorna le circolari n. 32 del 30.12.2021 e n. 33 del 13.10.2022; riferita al PNRR)", url="https://www.rgs.mef.gov.it/VERSIONE-I/circolari/2024/circolare_n_22_2024/", metodo="pagina RGS letta (titolo, data e numero)"),
    "n_epbd": dict(sez="N", tipo="norma", autori="Parlamento europeo e Consiglio", anno="2024", titolo="Direttiva (UE) 2024/1275 del 24 aprile 2024 sulla prestazione energetica nell'edilizia (rifusione)",
                   fonte="GU L, 2024/1275, 8.5.2024", url="https://eur-lex.europa.eu/eli/dir/2024/1275/oj", metodo=_E),
    "n_psi": dict(sez="N", tipo="norma", autori="Parlamento europeo e Consiglio", anno="2019", titolo="Direttiva (UE) 2019/1024 del 20 giugno 2019 relativa all'apertura dei dati e al riutilizzo dell'informazione del settore pubblico (rifusione)",
                  fonte="GU L 172 del 26.6.2019, pp. 56-83", url="https://eur-lex.europa.eu/eli/dir/2019/1024/oj", metodo=_E),
    "n_dlgs200": dict(sez="N", tipo="norma", autori="Repubblica italiana", anno="2021", titolo="Decreto legislativo 8 novembre 2021, n. 200: attuazione della direttiva (UE) 2019/1024 relativa all'apertura dei dati e al riutilizzo dell'informazione del settore pubblico",
                      fonte="GU Serie Generale n. 285 del 30-11-2021, S.O. n. 42", url="https://www.normattiva.it/uri-res/N2Ls?urn:nir:stato:decreto.legislativo:2021-11-08;200", metodo="Normattiva raggiunta (HTTP 200); estremi da Normattiva/GU"),
    "n_spazio": dict(sez="N", tipo="norma", autori="Parlamento europeo e Consiglio", anno="2021", titolo="Regolamento (UE) 2021/696 del 28 aprile 2021 che istituisce il programma spaziale dell'Unione e l'Agenzia dell'Unione europea per il programma spaziale, art. 53 (politica dei dati Copernicus)",
                     fonte="GU L 170 del 12.5.2021, pp. 69-148", url="https://eur-lex.europa.eu/eli/reg/2021/696/oj", metodo=_E),
    "n_gmes": dict(sez="N", tipo="norma", autori="Commissione europea", anno="2013", titolo="Commission Delegated Regulation (EU) No 1159/2013 of 12 July 2013 supplementing Regulation (EU) No 911/2010 on the European Earth monitoring programme (GMES) by establishing registration and licensing conditions for GMES users and defining criteria for restricting access to GMES dedicated data and GMES service information (titolo ufficiale in inglese)",
                   fonte="GU L 309 del 19.11.2013, p. 1", url="https://eur-lex.europa.eu/eli/reg_del/2013/1159/oj", metodo=_E),
    "n_pnacc": dict(sez="N", tipo="norma", autori="Ministero dell'ambiente e della sicurezza energetica", anno="2023", titolo="Decreto n. 434 del 21 dicembre 2023: approvazione del Piano nazionale di adattamento ai cambiamenti climatici (PNACC)",
                    fonte="GU Serie Generale n. 42 del 20-02-2024 (in attuazione della Strategia nazionale di adattamento, SNAC, 2015)", url="https://climadat.isprambiente.it/pnacc/", metodo="pagina ISPRA/MASE del PNACC raggiunta (HTTP 200); estremi del decreto e della GU da pagina MASE"),
    "n_pnacc_az": dict(sez="N", tipo="atto", autori="Ministero dell'ambiente e della sicurezza energetica", anno="2023", titolo="PNACC, Allegato IV: Database delle azioni (361 azioni, foglio LISTA_MISURE, codici «ID 13/07», macro-categorie, settori e tipo di misura soft, green, grey)",
                     fonte="Allegato IV al PNACC approvato con decreto n. 434 del 21 dicembre 2023, file xlsx pubblicato dal MASE", url="https://www.mase.gov.it/portale/documents/d/guest/pnacc_iv_allegato_database-azioni-xlsx", metodo="file xlsx scaricato e letto l'11/12/2026 (codici, titoli, settori e tipi delle azioni citate)"),
    "n_salute": dict(sez="N", tipo="norma", autori="Ministero della Salute", anno="2026", titolo="Linee di indirizzo per la prevenzione: ondate di calore e inquinamento atmosferico (aggiornamento luglio 2026), nell'ambito del Piano nazionale per la prevenzione degli effetti del caldo sulla salute",
                     fonte="Ministero della Salute, Roma (aggiornano le linee del 2019)", url="https://www.salute.gov.it/new/it/pubblicazione/linee-di-indirizzo-su-ondate-di-calore-e-inquinamento-atmosferico-0/", metodo="pagina del Ministero raggiunta (HTTP 200) e letta"),
    "n_censimento": dict(sez="N", tipo="norma", autori="Repubblica italiana", anno="2017", titolo="Legge 27 dicembre 2017, n. 205, art. 1, commi 227-237 (indizione del Censimento permanente della popolazione e delle abitazioni)",
                         fonte="GU Serie Generale n. 302 del 29-12-2017, S.O. n. 62", url="https://www.istat.it/statistiche-per-temi/censimenti/popolazione-e-abitazioni/normativa-e-privacy/", metodo="pagina ISTAT «Normativa e privacy» letta; Normattiva raggiunta (HTTP 200)"),
    # ------------------------------------------------------------------ fonti dei dati e licenze
    "d_osm": dict(sez="D", tipo="dato", autori="OpenStreetMap contributors", anno="s.d.", titolo="Dati OpenStreetMap, licenza Open Database License (ODbL) 1.0: attribuzione «© OpenStreetMap contributors»",
                  fonte="OpenStreetMap Foundation", url="https://www.openstreetmap.org/copyright", metodo=_P),
    "d_odbl": dict(sez="D", tipo="dato", autori="Open Data Commons", anno="s.d.", titolo="Open Database License (ODbL) v1.0, testo della licenza",
                   fonte="Open Data Commons", url="https://opendatacommons.org/licenses/odbl/1-0/", metodo=_P),
    "d_istat": dict(sez="D", tipo="dato", autori="ISTAT", anno="s.d.", titolo="Note legali: dati e prodotti ISTAT diffusi con licenza Creative Commons Attribuzione 4.0 (CC BY 4.0)",
                    fonte="Istituto nazionale di statistica", url="https://www.istat.it/note-legali/", metodo=_P),
    "d_ccby": dict(sez="D", tipo="dato", autori="Creative Commons", anno="s.d.", titolo="Attribuzione 4.0 Internazionale (CC BY 4.0), testo della licenza",
                   fonte="Creative Commons", url="https://creativecommons.org/licenses/by/4.0/deed.it", metodo=_P),
    "d_copernicus": dict(sez="D", tipo="dato", autori="Commissione europea, ESA", anno="s.d.", titolo="Legal notice on the use of Copernicus Sentinel data and service information (attribuzione «Contains modified Copernicus Sentinel data [anno]»)",
                         fonte="Copernicus Sentinel Data", url="https://sentinels.copernicus.eu/documents/247904/690755/Sentinel_Data_Legal_Notice", metodo=_P),
    "d_cams": dict(sez="D", tipo="dato", autori="Copernicus Atmosphere Monitoring Service (ECMWF)", anno="2020", titolo="CAMS solar radiation time-series (Atmosphere Data Store, DOI 10.24381/5cab0912; licenza indicata dal catalogo: CC BY 4.0, con le condizioni d'uso Copernicus da accettare; attribuzione «Contains modified Copernicus Atmosphere Monitoring Service information [anno]»)",
                   fonte="Atmosphere Data Store", url="https://ads.atmosphere.copernicus.eu/datasets/cams-solar-radiation-timeseries", metodo=_P + ", scheda del dataset letta"),
    "d_cams_licenza": dict(sez="D", tipo="dato", autori="ECMWF per conto della Commissione europea", anno="s.d.", titolo="Licence to use Copernicus Products (clausola di attribuzione per le informazioni modificate del servizio CAMS)",
                           fonte="ECMWF, European Climate Data Store", url="https://ecds.ecmwf.int/licences/licence-to-use-copernicus-products", metodo=_P + ", testo letto"),
    "d_clms": dict(sez="D", tipo="dato", autori="Agenzia europea dell'ambiente (EEA)", anno="s.d.", titolo="CLMS API documentation: authentication and download (servizio di download Copernicus Land Monitoring Service, HRL Imperviousness Density)",
                   fonte="EEA, Copernicus Land Monitoring Service", url="https://eea.github.io/clms-api-docs/download.html", metodo=_P + ", testo letto"),
    "d_clms_policy": dict(sez="D", tipo="dato", autori="Copernicus Land Monitoring Service", anno="s.d.", titolo="Data policy (uso libero anche commerciale con citazione della fonte e indicazione delle modifiche; copertura erbacea HER e High Resolution Water Layer)",
                          fonte="Copernicus Land Monitoring Service", url="https://land.copernicus.eu/en/data-policy", metodo="pagina ufficiale letta (testo) il 10/12/2026; il controllo automatico riceve HTTP 503 dai client non browser"),
    "d_tinitaly": dict(sez="D", tipo="dato", autori="Tarquini S., Isola I., Favalli M., Battistini A., Dotta G.", anno="2023", titolo="TINITALY, a digital elevation model of Italy with a 10 meters cell size (Version 1.1), licenza CC BY 4.0",
                       fonte="Istituto Nazionale di Geofisica e Vulcanologia (INGV)", doi="10.13127/tinitaly/1.1", metodo="DOI risolto (DataCite: titolo, autori, anno, editore) e pagina https://tinitaly.pi.ingv.it/ letta (modello del terreno nudo, CC BY 4.0, citazione richiesta)"),
    "d_copdem": dict(sez="D", tipo="dato", autori="European Space Agency, Airbus", anno="2022", titolo="Copernicus DEM (GLO-30, GLO-90): modello digitale della superficie (DSM)",
                     fonte="ESA", doi="10.5270/ESA-c5d3d65", metodo="DOI risolto (Crossref/DataCite) e pagina CDSE letta: licenza gratuita per GLO-30 e GLO-90, avviso «© DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved»"),
    "d_cdse": dict(sez="D", tipo="dato", autori="Copernicus Data Space Ecosystem", anno="s.d.", titolo="Terms and conditions (accesso ai dati e ai servizi, quote)",
                   fonte="CDSE", url="https://dataspace.copernicus.eu/terms-and-conditions", metodo=_P),
    "d_worldcover": dict(sez="D", tipo="dato", autori="Zanaga D., Van De Kerchove R., Daems D., De Keersmaecker W., Brockmann C., Kirches G., Wevers J., Cartus O., Santoro M., Fritz S., Lesiv M., Herold M., Tsendbazar N.E., Xu P., Ramoino F., Arino O.", anno="2022",
                         titolo="ESA WorldCover 10 m 2021 v200, licenza CC BY 4.0 (citazione richiesta; i tasselli COG riportano «ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium»)",
                         fonte="Zenodo (v200)", doi="10.5281/zenodo.7254221", metodo="DOI risolto (DataCite: titolo, autori, anno, versione v200, licenza CC BY 4.0) e tag di un tassello COG del bucket pubblico ESA letti con rasterio (licenza, copyright, legenda delle classi)"),
    "d_clms_imd": dict(sez="D", tipo="dato", autori="Agenzia europea dell'ambiente (EEA), Copernicus Land Monitoring Service", anno="2026", titolo="Imperviousness Density 2024 (raster 10 m), Europe, 3-yearly, May 2026 (HRL Imperviousness; condizioni d'uso Copernicus: citare la fonte e indicare le modifiche)",
                       fonte="EEA, Copernicus Land Monitoring Service", doi="10.2909/f0bcb6f0-d775-4218-bec1-13adea01ff8f", metodo="DOI risolto e pagina del prodotto https://land.copernicus.eu/en/products/high-resolution-layer-imperviousness/imperviousness-density-2024 letta il 12/12/2026 (10 m e 100 m; licenza e citazione secondo la data policy)"),
    "d_ispra_consumo": dict(sez="D", tipo="dato", autori="ISPRA, SNPA (Sistema nazionale per la protezione dell'ambiente); distribuzione Arpa Piemonte", anno="2025", titolo="Mappatura del suolo consumato in Italia - 2024 (progetto di Monitoraggio del Consumo di suolo 2025, 10 m), licenza CC BY 4.0 (attribuzione: Arpa Piemonte - Geoportale)",
                            fonte="Arpa Piemonte - Geoportale", url="https://www.geoportale.piemonte.it/geonetwork/serv/api/records/arlpa_to:CS_Italia_2024", metodo="scheda dei metadati letta il 12/12/2026 (creata il 01/07/2025, griglia 10 m, licenza CC BY 4.0, citare la fonte del dato originale)"),
    "d_landsat": dict(sez="D", tipo="dato", autori="USGS", anno="s.d.", titolo="Landsat data access (dati Landsat USGS/NASA, accesso libero)",
                      fonte="U.S. Geological Survey", url="https://www.usgs.gov/landsat-missions/landsat-data-access", metodo=_P),
    "d_esri": dict(sez="D", tipo="dato", autori="Esri", anno="s.d.", titolo="Master agreement: condizioni d'uso dei servizi cartografici (sfondi World Imagery nelle mappe)",
                   fonte="Esri", url="https://www.esri.com/en-us/legal/terms/full-master-agreement", metodo=_P),
    "d_pun": dict(sez="D", tipo="dato", autori="Piattaforma Unica Nazionale (PUN)", anno="s.d.", titolo="Punti di ricarica per veicoli elettrici (dati aperti della piattaforma)",
                  fonte="PUN - Piattaforma Unica Nazionale", url="https://www.piattaformaunicanazionale.it", metodo=_P + "; licenza dei dati non riletta: verificare prima del riuso"),
    "d_destine": dict(sez="D", tipo="dato", autori="Commissione europea", anno="2025", titolo="Terms and Conditions for Destination Earth (DestinE) users granted upgraded access, versione 2.1 (dati dei Digital Twin, tra cui Climate DT: niente ridistribuzione dei dati originali, menzione di DestinE e della Commissione europea)",
                      fonte="Destination Earth Platform", url="https://platform.destine.eu/wp-content/uploads/2025/12/Terms-and-conditions-for-Destination-Earth-DestinE-v2.1.pdf", metodo="PDF ufficiale letto l'11/12/2026 (versione 2.1, aggiornamento del 03/12/2025)"),
    "d_edh": dict(sez="D", tipo="dato", autori="Earth Data Hub (Destination Earth)", anno="s.d.", titolo="Catalogo Earth Data Hub: Climate DT generation 2 Zarr mirror, ERA5 Zarr mirror",
                  fonte="Earth Data Hub", url="https://earthdatahub.destine.eu/", metodo=_P + ", catalogo letto l'11/12/2026"),
    "d_era5": dict(sez="D", tipo="dato", autori="Copernicus Climate Change Service (ECMWF)", anno="s.d.", titolo="ERA5 hourly data on single levels from 1940 to present (licenza CC BY 4.0 nei Data Store Copernicus dal 2 luglio 2025, al posto della Licence to use Copernicus Products)",
                   fonte="Climate Data Store", url="https://cds.climate.copernicus.eu/datasets/reanalysis-era5-single-levels",
                   metodo=_P + "; licenza letta su https://cds.climate.copernicus.eu/licences/cc-by e nell'annuncio ECMWF del 13/06/2025 (forum.ecmwf.int, 11/12/2026)"),
    "d_gba": dict(sez="D", tipo="dato", autori="Zhu X.X. et al. (TUM, zhu-xlab)", anno="s.d.", titolo="GlobalBuildingAtlas: poligoni ODbL (GBA.ODbLPolygon), poligoni e modelli LoD1 CC BY-NC 4.0 (GBA.Polygon, GBA.LoD1), mappe delle altezze CC BY-NC 4.0 (GBA.Height)",
                  fonte="GitHub, zhu-xlab/GlobalBuildingAtlas", url="https://github.com/zhu-xlab/GlobalBuildingAtlas", metodo="README del repository letto l'11/12/2026 (avviso di licenza)"),
    "d_overture": dict(sez="D", tipo="dato", autori="Overture Maps Foundation", anno="s.d.", titolo="Attribution and Licensing (citazione «Overture Maps Foundation, overturemaps.org»; licenze per tema e fornitore)",
                       fonte="Overture Maps Documentation", url="https://docs.overturemaps.org/attribution/", metodo=_P + ", testo letto l'11/12/2026"),
    "d_overture_stac": dict(sez="D", tipo="dato", autori="Overture Maps Foundation", anno="s.d.", titolo="Accessing the Overture Catalog (catalogo STAC con il campo latest) e Releases (conservazione delle release per un massimo di 60 giorni)",
                            fonte="Overture Maps Documentation", url="https://docs.overturemaps.org/getting-data/cloud-sources/",
                            metodo=_P + "; catalogo https://stac.overturemaps.org/catalog.json e politica di conservazione (https://docs.overturemaps.org/release-calendar/) letti il 12/12/2026"),
    "d_salute": dict(sez="D", tipo="dato", autori="Ministero della Salute", anno="s.d.", titolo="Open Data - Note: contenuti del portale con licenza IODL (Italian Open Data License), salvo materiali indicati come diversamente tutelati",
                     fonte="Portale open data del Ministero della Salute", url="https://www.dati.salute.gov.it/it/pagina-opendata/note/",
                     metodo="pagina ufficiale letta l'11/12/2026 (licenza nel piè di pagina); il controllo automatico può ricevere HTTP 502"),
}

PAT_DOI = re.compile(r"^10\.\d{4,9}/\S+$")


def link(k):
    """Link del riferimento: DOI (https://doi.org/..., con < > codificati) oppure URL ufficiale; stringa vuota se assente."""
    v = REG[k]
    if v.get("doi"):
        return "https://doi.org/" + quote(v["doi"], safe="/():;.-_")
    return v.get("url", "")


def formatta(k):
    """Formato uniforme: «Autori (anno), Titolo, Fonte. Link»."""
    v = REG[k]
    s = f"{v['autori']} ({v['anno']}), {v['titolo']}, {v['fonte']}."
    lk = link(k)
    return s + (f" {lk}" if lk else " [senza link: citazione bibliografica non disponibile online]")


def chiavi(sez):
    return [k for k, v in REG.items() if v["sez"] == sez]


def etichette(usate):
    """Numerazione nell'ordine d'uso: dict chiave -> etichetta («1», «N1», «D1»). Una chiave non registrata solleva KeyError."""
    out, c = {}, {"L": 0, "N": 0, "D": 0}
    for k in usate:
        if k in out:
            continue
        s = REG[k]["sez"]
        c[s] += 1
        out[k] = str(c[s]) if s == "L" else f"{s}{c[s]}"
    return out


def numerazione(order_L):
    """Etichette di tutte le voci: letteratura nell'ordine di citazione (order_L), poi tutta la normativa [N1...] e tutte le fonti dati [D1...] nell'ordine del registro."""
    return etichette(list(order_L) + chiavi("N") + chiavi("D"))


def etichetta_testo(lab):
    return f"[{lab}]"
