# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Margine unico delle ricerche di dati attorno alle zone (MARGINE_RICERCA_KM) e tabella di tutti i margini del progetto.

MARGINE_RICERCA_KM vale per ogni ricerca di dati attorno alle zone: funzioni sensibili (Overture, elenchi ufficiali, ospedali), mobilita e punti di interesse
(OpenStreetMap, fermate, ricarica), raster (HRL Imperviousness CLMS, copertura arborea TCD, consumo di suolo ISPRA, caricamento di un raster indicato dall'utente),
sezioni e griglia ISTAT. Il valore predefinito e una scelta di progetto motivata (vedi MOTIVAZIONE), non una soglia ufficiale.
Restano separati, perche hanno un significato fisico o metodologico diverso, i raggi di accessibilita 300/500 m, SHADE_MARGIN_M, CAL_BUFFER_KM e PAD_CELLS.
Nessuna rete: solo aritmetica e testi."""
import math

MARGINE_RICERCA_KM = 1.0
M_PER_GRADO_LAT = 111_320.0
MARGINE_MAX_KM = 10.0

MOTIVAZIONE = (
    "1 km = il doppio del raggio massimo di accessibilita (500 m: una fermata a 500 m fuori dal bordo serve ancora una zona), "
    "copre l'abbinamento degli ospedali (400 m), il riconoscimento dei duplicati tra fonti (50 m) e il pixel dei raster (10 m), "
    "e resta piccolo rispetto all'area massima di una richiesta Overpass (1000 km2) e alla quota di elaborazioni Copernicus.")


def valida(km):
    """Ritorna il margine in km come float; ValueError se non e un numero tra 0 (escluso) e MARGINE_MAX_KM."""
    if isinstance(km, bool) or not isinstance(km, (int, float)) or not math.isfinite(km) or not 0 <= km <= MARGINE_MAX_KM:
        raise ValueError(f"MARGINE_RICERCA_KM: numero da 0 al massimo {MARGINE_MAX_KM:g} km (ricevuto {km!r})")
    return float(km)


def imposta(km):
    """Imposta il margine di ricerca in vigore per le funzioni chiamate senza margin_km (il notebook lo passa anche in modo esplicito)."""
    global MARGINE_RICERCA_KM
    MARGINE_RICERCA_KM = valida(km)
    return MARGINE_RICERCA_KM


def risolvi(km=None):
    """Il margine in km: quello indicato oppure, se None, MARGINE_RICERCA_KM."""
    return valida(MARGINE_RICERCA_KM if km is None else km)


def metri(km=None):
    return risolvi(km) * 1000.0


def gradi_lat(km=None):
    """Margine in gradi di latitudine."""
    return metri(km) / M_PER_GRADO_LAT


def gradi_lon(lat, km=None):
    """Margine in gradi di longitudine alla latitudine lat (gradi)."""
    return gradi_lat(km) / max(math.cos(math.radians(lat)), 0.05)


def bbox_wsen(zones, km=None):
    """(ovest, sud, est, nord) in EPSG:4326 del riquadro delle zone allargato di km (km in metri su meridiano e parallelo medio)."""
    w, s, e, n = (float(v) for v in zones.to_crs(4326).total_bounds)
    dla, dlo = gradi_lat(km), gradi_lon((s + n) / 2.0, km)
    return (w - dlo, s - dla, e + dlo, n + dla)


def bbox_swne(zones, km=None):
    """(sud, ovest, nord, est): ordine delle query Overpass."""
    w, s, e, n = bbox_wsen(zones, km)
    return (s, w, n, e)


def bbox_contiene(grande, piccolo, tol=1e-6):
    """True se il riquadro (w, s, e, n) grande contiene il riquadro piccolo."""
    return (grande[0] <= piccolo[0] + tol and grande[1] <= piccolo[1] + tol and grande[2] >= piccolo[2] - tol and grande[3] >= piccolo[3] - tol)


# (nome, valore, unita, cosa e, perche e separato dal margine di ricerca)
def tabella_margini(km=None):
    """Elenco di tutti i margini e le aree del progetto: il margine unico e quelli che restano separati, con il motivo."""
    k = risolvi(km)
    return [
        dict(nome="MARGINE_RICERCA_KM", valore=k, unita="km", gruppo="unico",
             significato="distanza attorno alle zone entro cui si cercano i dati: funzioni sensibili, mobilita e punti di interesse, raster HRL/TCD/ISPRA, CLMS, ISTAT",
             nota=f"vale per tutte le ricerche; {MOTIVAZIONE}"),
        dict(nome="Sentinel-2 (NDVI, LST)", valore=0.0, unita="km", gruppo="nessuno",
             significato="le statistiche sono calcolate dentro i poligoni delle zone: nessuna area attorno",
             nota="un margine consumerebbe quota di elaborazioni senza cambiare i risultati"),
        dict(nome="raggi di accessibilita 300 / 500 m", valore="0,3 / 0,5", unita="km", gruppo="separato",
             significato="definizione degli indicatori di copertura del trasporto pubblico (area entro 300 m e 500 m da una fermata)",
             nota="e una definizione dell'indicatore, non un'area di ricerca; il margine di ricerca e almeno il doppio per non perdere le fermate vicine al bordo"),
        dict(nome="SHADE_MARGIN_M", valore=200.0, unita="m", gruppo="separato",
             significato="edifici e rilievi attorno alle zone che proiettano ombra sulle zone (piu 50 m per la ricerca degli edifici GBA; il ritaglio del terreno usa il maggiore tra questo margine e MARGINE_RICERCA_KM)",
             nota="significato fisico: lunghezza massima dell'ombra, dipende dall'altezza degli edifici e dall'elevazione del sole"),
        dict(nome="CAL_BUFFER_KM", valore=10.0, unita="km", gruppo="separato",
             significato="raggio del campione ampio per la calibrazione dei range degli indicatori",
             nota="non e una ricerca di dati attorno alle zone: definisce il campione statistico della calibrazione"),
        dict(nome="PAD_CELLS", valore=1, unita="celle", gruppo="separato",
             significato="celle della griglia climatica ERA5 (0,25 gradi) aggiunte attorno alle zone per l'estrazione",
             nota="si misura in celle della griglia climatica, non in km; l'apertura di ERA5 usa un margine di 2 celle"),
        dict(nome="BUFFER_KM", valore="scelta utente", unita="km", gruppo="separato",
             significato="raggio dell'area di studio attorno al punto o all'indirizzo (definisce le zone)",
             nota="definisce le zone stesse, non una ricerca attorno ad esse"),
        dict(nome="margine delle mappe", valore=0.08, unita="frazione del lato", gruppo="separato",
             significato="spazio bianco attorno alle zone nelle mappe (edh_figure.estensione)",
             nota="solo cartografia: non cambia i dati"),
        dict(nome="RASTER_MARGINE_M", valore=200.0, unita="m", gruppo="separato",
             significato="margine attorno alle zone per il ritaglio dei raster alla risoluzione nativa della mappa 7b e dei raster Sentinel (NDVI, LST) richiesti con SENTINEL_RASTER",
             nota="solo visualizzazione e ritaglio della mappa: non entra nei calcoli delle zone; le statistiche delle zone restano dentro i poligoni"),
        dict(nome="OSM_MAX_AREA_KM2", valore=1000.0, unita="km2", gruppo="separato",
             significato="area massima del rettangolo di una richiesta Overpass (zone piu margine): oltre, il rettangolo si divide in tessere",
             nota="limite di protezione del servizio, non un margine; il margine di ricerca resta lo stesso e decide quali tessere toccano le zone"),
        dict(nome="OSM_MAX_TESSERE", valore=40, unita="tessere", gruppo="separato",
             significato="numero massimo di tessere OpenStreetMap interrogate per richiesta (circa 15 km di lato)",
             nota="tetto di protezione del servizio e del tempo, non un margine"),
    ]
