"""Funzioni sensibili per le zone da elenchi ufficiali e Overture, con stato per fonte: ingresso di enrich_zones_open(sensitive_official=..., osm_categories=...).

Cosa fa: per ospedali usa SOLO l'elenco del Ministero della Salute (edh_salute.ospedali_ufficiali) e Overture per correggere la posizione: un luogo Overture con categoria hospital non e
un ospedale (a Roma 364 luoghi su 366, in maggioranza medici e ambulatori). Per scuole usa prima un elenco ufficiale opzionale (extra_official, per esempio le scuole MIM caricate con
edh_facilities.load_official) e poi Overture (scuole entro 50 m da una scuola ufficiale scartate). Per le strutture per anziani usa Overture. Restituisce (GeoDataFrame categoria/nome/fonte_dato oppure None,
stato per fonte, osm_categories): lo stato e anche in gdf.attrs['stato_fonti'] (enrich_zones_open lo porta nel report). osm_categories sono le categorie OSM da scaricare come ultimo ripiego:
senza ospedali, a meno che l'elenco del Ministero sia in errore (allora gli ospedali tornano a OSM, con tutti i suoi falsi positivi).
Cosa NON fa: non chiama enrich_zones_open; non scarica nulla da solo (Overture richiede duckdb e rete, a meno di un overture_reader; l'elenco del Ministero e un file locale); l'elenco del Ministero non include
ambulatori, studi medici e pronto soccorso senza ricovero, quindi un comune senza strutture non prova l'assenza di servizi sanitari; la copertura delle scuole Overture e dei servizi per anziani non e verificata.
istat: codice ISTAT a 6 cifre (o lista) dei comuni che intersecano le zone: le righe del Ministero sono geocodificate solo per quei comuni.
"""
import geopandas as gpd
import pandas as pd

import edh_overture as OV
import edh_salute as SA

COLS = ["categoria", "nome", "fonte_dato", "geometry"]


def _stato_overture(st, cat, n, extra_note=None):
    s = {k: st.get(k) for k in ("fonte", "dati_al", "eta_giorni", "datata")}
    s.update(stato="ok" if n else "vuoto", categoria=cat, n=int(n), note=list(st.get("note", [])) + list(extra_note or []))
    if cat == "scuola":
        s["n_generiche_scartate_per_nome"] = st.get("n_generiche_scartate_per_nome", 0)
    if not n:
        s["note"].append("nessuna struttura Overture nell'area: non prova l'assenza")
    return s


def funzioni_sensibili(zones, istat, overture_reader=None, extra_official=None, exclude_primary=None, generic_name_filter=True,
                       margin_km=2.0, ospedali_kwargs=None, oggi=None):
    """(GeoDataFrame oppure None, stato per fonte, osm_categories). ospedali_kwargs: argomenti di edh_salute.ospedali_ufficiali (user_agent, cache_dir, geocoder, path, max_rows...)."""
    from edh_open_data import SENSITIVE_TAGS
    status, layers = {}, []
    extra = extra_official if (extra_official is not None and len(extra_official)) else None
    if extra_official is not None:
        status.update(getattr(extra_official, "attrs", {}).get("stato_fonti", {}))
    if extra is not None:
        layers.append(extra[COLS])
    ov, st_ov = OV.fetch_places(zones, margin_km=margin_km, exclude_primary=exclude_primary, generic_name_filter=generic_name_filter,
                                reader=overture_reader, oggi=oggi)
    osp, st_osp = SA.ospedali_ufficiali(istat, zones=zones, overture=ov, margin_km=margin_km, oggi=oggi, **(ospedali_kwargs or {}))
    status["ospedali_ministero"] = st_osp
    if osp is not None and len(osp):
        layers.append(osp[COLS])
    if ov is None:
        status["overture"] = st_ov
    else:
        for cat, key in (("scuola", "overture_scuole"), ("struttura_anziani", "overture_anziani")):
            sub, note = ov[ov["categoria"] == cat], []
            if cat == "scuola" and extra is not None:
                sub, n_dup = OV.drop_near(sub, extra, radius_m=50.0)
                if n_dup:
                    note.append(f"{n_dup} scuole Overture entro 50 m da una scuola ufficiale scartate")
            if len(sub):
                layers.append(sub[COLS])
            status[key] = _stato_overture(st_ov, cat, len(sub), note)
    osm_categories = dict(SENSITIVE_TAGS)
    if st_osp.get("stato") != "errore":
        osm_categories.pop("ospedale", None)
    else:
        st_osp["note"].append("elenco del Ministero in errore: gli ospedali tornano a OpenStreetMap (con molti falsi positivi)")
    if not layers:
        return None, status, osm_categories
    out = gpd.GeoDataFrame(pd.concat(layers, ignore_index=True), geometry="geometry", crs=4326)
    out.attrs["stato_fonti"] = status
    return out, status, osm_categories
