# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Funzioni sensibili (scuole, ospedali, strutture per anziani) da elenchi UFFICIALI scaricati dall'utente, da passare a enrich_zones_open(sensitive_official=...).

Cosa fa: legge CSV/XLSX/ODS, trova (o riceve) le colonne delle coordinate, controlla le coordinate (decimali con la virgola, valori fuori Italia, latitudine e
longitudine invertite), ritaglia sull'area di studio e restituisce un GeoDataFrame EPSG:4326 con colonne categoria, nome, fonte_dato, piu uno stato per fonte
(ok, vuoto, errore): una fonte che fallisce non blocca le altre. Se l'elenco ha solo indirizzi, geocodifica solo le righe dell'area (Nominatim: 1 richiesta/s, cache, tetto max_rows).
Lo stato per fonte e anche salvato in gdf.attrs['stato_fonti'] (quando c'e almeno un punto): enrich_zones_open lo porta in zones.attrs['funzioni_sensibili_stato'] per il report.
Data di aggiornamento: per ogni fonte si puo indicare dati_al (data del flusso, AAAA-MM-GG o GG/MM/AAAA, come riportata nella pagina della fonte): lo stato registra dati_al,
eta_giorni (rispetto a oggi) e datata (eta > max_eta_giorni, default 365) e aggiunge una nota se la fonte e vecchia; senza dati_al lo stato ha dati_al = None.
La data non e letta dal file (non assumiamo colonne) e non e verificata dal codice: va copiata dalla pagina della fonte (CATALOGO riporta l'ultima data verificata).
Cosa NON fa: non scarica nulla (i link cambiano: copiare il file dalla pagina della fonte, vedi CATALOGO), non assume i nomi delle colonne dei file ufficiali (non verificati),
non completa le fonti: gli elenchi ufficiali possono coprire solo una parte delle strutture (vedi 'copertura' in CATALOGO), quindi un conteggio zero non prova l'assenza.
Non provato con file ufficiali reali.
"""
import datetime as dt
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd
import shapely

import edh_margini as MG

CATEGORIES = ("scuola", "ospedale", "struttura_anziani")   # stesse chiavi di edh_open_data.SENSITIVE_TAGS
ITALY_BBOX = (6.0, 35.0, 19.0, 47.5)                       # ovest, sud, est, nord (margine ampio)
MAX_ETA_GIORNI = 365                                       # oltre questa eta la fonte e segnalata come datata (modificabile per fonte con max_eta_giorni)

CATALOGO = {
    "scuole_mim": dict(
        ente="Ministero dell'Istruzione e del Merito", categoria="scuola",
        pagina="https://dati.istruzione.it/opendata/opendata/catalogo/elements1/?area=Edilizia%20Scolastica",
        copertura="edifici scolastici ATTIVI delle scuole statali e della Regione autonoma Valle d'Aosta: scuole paritarie e non statali non risultano incluse",
        anno_scolastico="2024/25", dati_al="2025-08-06", verificato_il="2026-11-29",
        note="CSV per anno scolastico; pagina letta il 29/11/2026: ultimo flusso 2024/25, dati al 06/08/2025 (nessun 2025/26 pubblicato); la pagina descrive 'elenco e localizzazione degli edifici scolastici attivi'; colonne e coordinate non verificate qui: usare edh_open_data.list_columns. Ricontrollare la pagina prima di ogni uso: passare dati_al alla fonte"),
    "ricovero_salute": dict(
        ente="Ministero della Salute", categoria="ospedale",
        pagina="https://www.salute.gov.it/new/it/banche-dati/elenco-aziende-sanitarie-locali-e-strutture-di-ricovero/",
        copertura="strutture di ricovero pubbliche e private: la pagina le descrive con denominazione, codice e indirizzo",
        dati_al="2026-10-01", verificato_il="2026-12-07",
        note="pagina letta il 07/12/2026: file 'Strutture di ricovero pubbliche e private attive al 1-10-2026', frequenza di aggiornamento annuale (uguale a edh_salute.DATI_AL); coordinate non indicate nella descrizione della pagina: probabile geocodifica degli indirizzi (geocode=True), solo per le righe dell'area"),
}


# ---------------------------------------------------------------- data di aggiornamento
def parse_dati_al(v):
    """Data (datetime.date) da date, datetime o testo AAAA-MM-GG, GG/MM/AAAA, GG-MM-AAAA, AAAA/MM/GG. None se vuota. ValueError se non riconosciuta."""
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return None
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    s = str(v).strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d"):
        try:
            return dt.datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    raise ValueError(f"data non riconosciuta: '{v}' (usare AAAA-MM-GG o GG/MM/AAAA)")


def freshness(dati_al, oggi=None, max_eta_giorni=MAX_ETA_GIORNI):
    """Eta della fonte: {'dati_al': ISO o None, 'eta_giorni': int o None, 'datata': bool o None, 'note': [...]}. Senza data: tutto None e nessuna nota.
    datata = eta > max_eta_giorni. Una data successiva a oggi non e un errore: nota 'controllare'."""
    d = parse_dati_al(dati_al)
    if d is None:
        return {"dati_al": None, "eta_giorni": None, "datata": None, "note": []}
    ref = parse_dati_al(oggi) or dt.date.today()
    eta = (ref - d).days
    note = []
    if eta < 0:
        note.append(f"data di aggiornamento ({d.isoformat()}) successiva alla data di riferimento ({ref.isoformat()}): controllare")
    datata = bool(eta > max_eta_giorni)
    if datata:
        note.append(f"dati vecchi di {eta} giorni (> {max_eta_giorni}): verificare se la fonte ha un aggiornamento")
    return {"dati_al": d.isoformat(), "eta_giorni": int(eta), "datata": datata, "note": note}


# ---------------------------------------------------------------- lettura e coordinate
def read_table(path, sep=None, encoding=None, sheet_name=0, dtype=None):
    """CSV/TXT (separatore rilevato, codifica utf-8 poi latin-1) oppure XLS/XLSX/ODS."""
    p = Path(path)
    if p.suffix.lower() in (".xls", ".xlsx", ".ods"):
        return pd.read_excel(p, sheet_name=sheet_name, dtype=dtype)
    errs = []
    for enc in ([encoding] if encoding else ["utf-8-sig", "latin-1"]):
        try:
            return pd.read_csv(p, sep=sep, engine="python", encoding=enc, dtype=dtype)
        except UnicodeDecodeError as ex:
            errs.append(str(ex))
    raise ValueError(f"Codifica non riconosciuta per {p.name}: {errs}")


def find_coord_columns(df):
    """(colonna lat, colonna lon) se i nomi sono univoci; altrimenti errore con l'elenco delle colonne."""
    low = {c: str(c).strip().lower() for c in df.columns}
    lat = [c for c, n in low.items() if n.startswith("lat") or "latitud" in n]
    lon = [c for c, n in low.items() if n.startswith(("lon", "lng")) or "longitud" in n]
    if len(lat) != 1 or len(lon) != 1:
        raise ValueError(f"Colonne delle coordinate non univoche (lat: {lat}, lon: {lon}): indicare lat_col e lon_col. Colonne: {list(df.columns)[:25]}")
    return lat[0], lon[0]


def _to_float(s):
    if pd.api.types.is_numeric_dtype(s):
        return s.astype(float)
    t = s.astype(str).str.strip().str.replace(",", ".", regex=False)
    return pd.to_numeric(t.replace({"": np.nan, "nan": np.nan, "None": np.nan, "NaN": np.nan}), errors="coerce")


def to_points(df, categoria, lat_col=None, lon_col=None, name_col=None, fonte="", bbox=ITALY_BBOX):
    """Tabella -> (GeoDataFrame di punti EPSG:4326, informazioni). Scarta righe senza coordinate o fuori Italia; se la maggior parte delle
    coordinate ha lat/lon invertite le scambia (con avviso). Le coordinate devono essere gradi decimali WGS84: coordinate proiettate vengono scartate come fuori Italia."""
    if categoria not in CATEGORIES:
        raise ValueError(f"categoria '{categoria}' non valida: {CATEGORIES}")
    if lat_col is None or lon_col is None:
        a, b = find_coord_columns(df)
        lat_col, lon_col = lat_col or a, lon_col or b
    for c in (lat_col, lon_col):
        if c not in df.columns:
            raise KeyError(f"Colonna '{c}' assente: {list(df.columns)[:25]}")
    lat, lon = _to_float(df[lat_col]), _to_float(df[lon_col])
    w, s, e, n = bbox
    ok = lat.notna() & lon.notna()
    inside = ok & lat.between(s, n) & lon.between(w, e)
    swapped = ok & lon.between(s, n) & lat.between(w, e)
    info = {"n_input": int(len(df)), "n_senza_coordinate": int((~ok).sum()), "coordinate_scambiate": False}
    if swapped.sum() > inside.sum():
        warnings.warn("Latitudine e longitudine sembrano invertite: valori scambiati")
        lat, lon, inside = lon, lat, swapped
        info["coordinate_scambiate"] = True
    info["n_fuori_italia"] = int((ok & ~inside).sum())
    if info["n_fuori_italia"]:
        warnings.warn(f"{info['n_fuori_italia']} righe con coordinate fuori dall'Italia scartate (CRS proiettato o coordinate errate?)")
    sel = inside.values
    names = df[name_col].astype(str).values[sel] if name_col else np.array([None] * int(sel.sum()), dtype=object)
    g = gpd.GeoDataFrame({"categoria": categoria, "nome": names, "fonte_dato": fonte},
                         geometry=gpd.points_from_xy(lon.values[sel], lat.values[sel]), crs=4326)
    return g, info


# ---------------------------------------------------------------- selezione e geocodifica
def select_rows(df, col, values):
    """Righe con df[col] uguale (senza maiuscole e spazi) a uno dei valori: serve a restringere a comune o provincia prima di geocodificare."""
    vals = {str(v).strip().upper() for v in ([values] if isinstance(values, str) else values)}
    return df[df[col].astype(str).str.strip().str.upper().isin(vals)]


def geocode_rows(df, address_col, comune_col=None, user_agent=None, cache_dir=None, geocoder=None, max_rows=200,
                 lat_col="lat", lon_col="lon", suffix=", Italia"):
    """Aggiunge lat/lon geocodificando 'indirizzo, comune'. Con il geocodificatore predefinito (edh_aoi.geocode, Nominatim) servono un USER_AGENT con contatto
    reale, 1 richiesta/s e cache; max_rows impedisce una geocodifica massiva (vietata dalla policy del servizio pubblico). Righe non trovate: NaN e conteggio.
    La posizione geocodificata e approssimata e puo essere sbagliata: va dichiarata come tale."""
    if len(df) > max_rows:
        raise ValueError(f"{len(df)} righe da geocodificare (> {max_rows}): restringere prima l'elenco (filter_col/filter_values) a comune o provincia dell'area")
    if geocoder is None:
        import edh_aoi as A
        ua = A.check_user_agent(user_agent)

        def geocoder(q):
            return A.geocode(q, ua, cache_dir=cache_dir)
    lat, lon, fail = [], [], 0
    for _, r in df.iterrows():
        parts = [str(r[c]).strip() for c in (address_col, comune_col) if c and pd.notna(r[c]) and str(r[c]).strip()]
        try:
            c0 = geocoder(", ".join(parts) + suffix)[0]
            lat.append(float(c0["lat"])); lon.append(float(c0["lon"]))
        except Exception:
            lat.append(np.nan); lon.append(np.nan); fail += 1
    out = df.copy()
    out[lat_col], out[lon_col] = lat, lon
    return out, {"n_geocodificate": int(len(df) - fail), "n_geocodifica_falliti": int(fail)}


def clip_to_zones(points, zones, margin_km=None):
    """Tiene i punti entro margin_km dalle zone (il margine serve a riconoscere i duplicati OSM ai bordi)."""
    if points is None or len(points) == 0:
        return points
    margin_km = MG.risolvi(margin_km)   # None: MARGINE_RICERCA_KM
    z = zones.to_crs(zones.estimate_utm_crs())
    area = shapely.union_all(z.geometry.values).buffer(margin_km * 1000)
    keep = points.to_crs(z.crs).geometry.within(area).values
    return points[keep].copy()


# ---------------------------------------------------------------- insieme di fonti
def load_official(sources, zones=None, margin_km=None, oggi=None):
    """sources: lista di dict. Chiavi: path, categoria (obbligatorie); nome, fonte, anno, dati_al, max_eta_giorni, sep, encoding, sheet_name, lat_col, lon_col (None = rilevamento automatico,
    errore se ambiguo), name_col, filter_col + filter_values, geocode=True + address_col (+ comune_col, user_agent, cache_dir, max_rows).
    dati_al: data di aggiornamento della fonte (come nella pagina di origine); oggi: data di riferimento per l'eta (default: oggi). Lo stato registra dati_al, eta_giorni e datata;
    una data non valida o una fonte vecchia aggiungono una nota ma non bloccano la lettura.
    Ritorna (GeoDataFrame categoria/nome/fonte_dato oppure None se nessun punto, stato per fonte). Una fonte che fallisce o e vuota non blocca le altre.
    Con almeno un punto lo stato e anche in gdf.attrs['stato_fonti'] (con nessun punto il GeoDataFrame e None: lo stato resta solo nel secondo valore restituito)."""
    layers, status = [], {}
    for i, sp in enumerate(sources):
        nome = sp.get("nome") or f"fonte_{i + 1}"
        fonte = sp.get("fonte") or nome
        st = {"stato": "errore", "fonte": fonte, "anno": sp.get("anno"), "categoria": sp.get("categoria"), "note": []}
        try:
            fr = freshness(sp.get("dati_al"), oggi, sp.get("max_eta_giorni", MAX_ETA_GIORNI))
        except ValueError as ex:
            fr = {"dati_al": None, "eta_giorni": None, "datata": None, "note": [f"data di aggiornamento non valida: {ex}"]}
        st.update({k: fr[k] for k in ("dati_al", "eta_giorni", "datata")})
        st["note"].extend(fr["note"])
        try:
            df = read_table(sp["path"], sep=sp.get("sep"), encoding=sp.get("encoding"), sheet_name=sp.get("sheet_name", 0))
            st["n_righe_file"] = int(len(df))
            if sp.get("filter_col"):
                df = select_rows(df, sp["filter_col"], sp["filter_values"])
                st["n_righe_dopo_filtro"] = int(len(df))
            lat_col, lon_col = sp.get("lat_col"), sp.get("lon_col")
            if sp.get("geocode"):
                if not sp.get("address_col"):
                    raise ValueError("geocode=True richiede address_col")
                df, g = geocode_rows(df, sp["address_col"], sp.get("comune_col"), sp.get("user_agent"), sp.get("cache_dir"),
                                     sp.get("geocoder"), sp.get("max_rows", 200))
                lat_col, lon_col = "lat", "lon"
                st.update(g)
                fonte = f"{fonte} (coordinate da geocodifica Nominatim/OSM, approssimate)"
            pts, info = to_points(df, sp["categoria"], lat_col, lon_col, sp.get("name_col"), fonte)
            st.update({k: v for k, v in info.items() if k != "n_input"})
            if zones is not None:
                pts = clip_to_zones(pts, zones, margin_km)
            st["n"] = int(len(pts))
            if len(pts):
                st["stato"] = "ok"
                layers.append(pts)
            else:
                st["stato"] = "vuoto"
                st["note"].append("nessuna struttura nell'area: non prova l'assenza (copertura della fonte limitata)")
        except Exception as ex:
            st["note"].append(f"{type(ex).__name__}: {ex}")
        status[nome] = st
    if not layers:
        return None, status
    out = gpd.GeoDataFrame(pd.concat(layers, ignore_index=True), geometry="geometry", crs=4326)
    out.attrs["stato_fonti"] = status
    return out, status


def summarize(zones, official, id_col="zone_id"):
    """Strutture per zona e categoria (tabella vuota se non ci sono punti)."""
    if official is None or len(official) == 0:
        return pd.DataFrame()
    j = gpd.sjoin(official.to_crs(zones.crs), zones[[id_col, "geometry"]], predicate="within", how="inner")
    return j.groupby([id_col, "categoria"]).size().unstack(fill_value=0).reindex(zones[id_col].values, fill_value=0)
