# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Funzioni sensibili per le zone da elenchi ufficiali e Overture, con stato per fonte: ingresso di enrich_zones_open(sensitive_official=..., osm_categories=...).

Cosa fa: per ospedali usa SOLO l'elenco del Ministero della Salute (edh_salute.ospedali_ufficiali) e Overture per correggere la posizione: un luogo Overture con categoria hospital non e
un ospedale (a Roma 364 luoghi su 366, in maggioranza medici e ambulatori). Per scuole usa prima un elenco ufficiale opzionale (extra_official, per esempio le scuole MIM caricate con
edh_facilities.load_official) e poi Overture (scuole entro 50 m da una scuola ufficiale scartate). Per le strutture per anziani usa Overture. Restituisce (GeoDataFrame categoria/nome/fonte_dato oppure None,
stato per fonte, osm_categories): lo stato e anche in gdf.attrs['stato_fonti'] (enrich_zones_open lo porta nel report). osm_categories sono le categorie OSM da scaricare come ultimo ripiego:
senza ospedali, a meno che l'elenco del Ministero sia in errore (allora gli ospedali tornano a OSM, con tutti i suoi falsi positivi).
enrich_zones_complete fa tutto il passaggio in una chiamata: ricava i codici ISTAT dei comuni delle zone (comuni_istat), carica gli elenchi ufficiali indicati, chiama funzioni_sensibili e
edh_open_data.enrich_zones_open; lo stato per fonte finisce in zones.attrs['funzioni_sensibili_stato'] (lo legge il report) anche quando non ci sono punti.
comuni_istat usa il rettangolo delle zone, non il loro contorno (il servizio ISTAT non restituisce la geometria dei comuni): puo includere comuni confinanti, che costano solo una geocodifica in piu.
Cosa NON fa: non scarica nulla da solo (Overture richiede duckdb e rete, a meno di un overture_reader; l'elenco del Ministero e un file locale; ISTAT e Nominatim richiedono la rete); l'elenco del Ministero non include
ambulatori, studi medici e pronto soccorso senza ricovero, quindi un comune senza strutture non prova l'assenza di servizi sanitari; la copertura delle scuole Overture e dei servizi per anziani non e verificata;
con piu di max_rows righe da geocodificare (200 predefinito) l'elenco del Ministero va in errore e gli ospedali tornano a OSM. Non provato su piu comuni.
istat: codice ISTAT a 6 cifre (o lista) dei comuni che intersecano le zone: le righe del Ministero sono geocodificate solo per quei comuni.
"""
import geopandas as gpd
import pandas as pd

import edh_overture as OV
import edh_salute as SA

COLS = ["categoria", "nome", "fonte_dato", "geometry"]
COLS_OSPEDALI = ["metodo_localizzazione", "da_verificare"]   # solo per gli ospedali del Ministero (edh_salute)


def _codice(x):
    return str(x).strip().split(".")[0].zfill(6)


def comuni_istat(zones, session=None, **kw):
    """(codici ISTAT a 6 cifre ordinati, nomi) dei comuni il cui riquadro interseca il rettangolo delle zone (servizio REST ISTAT, layer comuni). RuntimeError se non ne trova."""
    import edh_istat as IS
    w, s, e, n = (float(v) for v in zones.to_crs(4326).total_bounds)
    rows = IS.rest_query(IS.LAYER_COMUNI, IS._env_params(w, s, e, n, "PRO_COM,COMUNE"), session, **kw)
    cod = {_codice(r["PRO_COM"]): r.get("COMUNE") for r in rows if r.get("PRO_COM") is not None}
    if not cod:
        raise RuntimeError("Nessun comune ISTAT nel rettangolo delle zone (fuori dall'Italia o servizio non raggiungibile)")
    return sorted(cod), [cod[k] for k in sorted(cod)]


def _stato_overture(st, cat, n, extra_note=None):
    s = {k: st.get(k) for k in ("fonte", "dati_al", "eta_giorni", "datata")}
    s.update({k: st[k] for k in ("release", "release_richiesta", "release_modo", "release_metodo", "release_da_cache", "release_scoperta_il", "release_avvisi", "rete", "tessere") if k in st})
    s.update(stato="ok" if n else "vuoto", categoria=cat, n=int(n), note=list(st.get("note", [])) + list(extra_note or []))
    if cat == "scuola":
        s["n_generiche_scartate_per_nome"] = st.get("n_generiche_scartate_per_nome", 0)
    if not n:
        s["note"].append("nessuna struttura Overture nell'area: non prova l'assenza")
    return s


def funzioni_sensibili(zones, istat, overture_reader=None, extra_official=None, exclude_primary=None, generic_name_filter=True,
                       margin_km=None, ospedali_kwargs=None, oggi=None, overture_release="auto", overture_release_get=None):
    """(GeoDataFrame oppure None, stato per fonte, osm_categories). ospedali_kwargs: argomenti di edh_salute.ospedali_ufficiali (user_agent, cache_dir, geocoder, path, max_rows...).
    Senza codici ISTAT (istat vuoto o None) l'elenco del Ministero non e usato: stato errore con la nota, e gli ospedali tornano a OSM."""
    from edh_open_data import SENSITIVE_TAGS
    status, layers = {}, []
    extra = extra_official if (extra_official is not None and len(extra_official)) else None
    if extra_official is not None:
        status.update(getattr(extra_official, "attrs", {}).get("stato_fonti", {}))
    if extra is not None:
        layers.append(extra[COLS])
    ov, st_ov = OV.fetch_places(zones, release=overture_release, margin_km=margin_km, exclude_primary=exclude_primary, generic_name_filter=generic_name_filter,
                                reader=overture_reader, oggi=oggi, release_get=overture_release_get)
    if not istat:
        osp, st_osp = None, {"stato": "errore", "fonte": SA.FONTE, "categoria": "ospedale", "note": ["codici ISTAT dei comuni non disponibili: elenco del Ministero non usato"]}
    else:
        osp, st_osp = SA.ospedali_ufficiali(istat, zones=zones, overture=ov, margin_km=margin_km, oggi=oggi, **(ospedali_kwargs or {}))
    status["ospedali_ministero"] = st_osp
    if osp is not None and len(osp):
        layers.append(osp[COLS + [c for c in COLS_OSPEDALI if c in osp.columns]])   # da_verificare: posizione trovata per nome su OSM (stile diverso nelle mappe)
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
        st_osp.setdefault("note", []).append("elenco del Ministero in errore: gli ospedali tornano a OpenStreetMap (con molti falsi positivi)")
    if not layers:
        return None, status, osm_categories
    out = gpd.GeoDataFrame(pd.concat(layers, ignore_index=True), geometry="geometry", crs=4326)
    out.attrs["stato_fonti"] = status
    return out, status, osm_categories


def enrich_zones_complete(zones, census, enrich_kwargs=None, istat=None, use_osm=False, official_sources=None, user_agent=None,
                          cache_dir="/content/dati_aperti", overture_reader=None, ospedali_kwargs=None, osm_session=None,
                          exclude_primary=None, generic_name_filter=True, margin_km=None, oggi=None, strati=None, overture_release="auto", overture_release_get=None):
    """Arricchisce le zone in un solo passaggio. Ritorna (zone arricchite, stato per fonte).
    enrich_kwargs: AUTO['enrich_kwargs'] (raster, use_osm...). istat: codici dei comuni; None = ricavati con comuni_istat (se il servizio non risponde, l'elenco del Ministero non e usato).
    strati: dict facoltativo riempito sul posto per le mappe (edh_mappe_esposizione): 'funzioni_ufficiali' (punti ufficiali/Overture, colonne categoria, nome, fonte_dato, geometry) piu le chiavi di edh_open_data.enrich_zones_open. Non cambia i risultati.
    overture_release: 'auto' (ultima release di Overture con il tema places, scoperta all'esecuzione) o una release fissa AAAA-MM-GG.N (OVERTURE_RELEASE del notebook).
    official_sources: lista per edh_facilities.load_official (per esempio le scuole MIM). use_osm=True aggiunge OSM come ultimo ripiego per le categorie non coperte dall'elenco del Ministero."""
    import edh_open_data as O
    import edh_facilities as FA
    kw = dict(enrich_kwargs or {})
    pre = {}
    if istat is None:
        try:
            istat, nomi = comuni_istat(zones)
            pre["comuni_istat"] = {"stato": "ok", "n": len(istat), "note": ["comuni (riquadro delle zone): " + ", ".join(str(x) for x in nomi)]}
        except Exception as ex:
            istat = None
            pre["comuni_istat"] = {"stato": "errore", "note": [f"{type(ex).__name__}: {ex}"]}
    extra, st_extra = None, {}
    if official_sources:
        extra, st_extra = FA.load_official(official_sources, zones=zones, margin_km=margin_km)
    ok = dict(ospedali_kwargs or {})
    ok.setdefault("user_agent", user_agent)
    ok.setdefault("cache_dir", cache_dir)
    off, stato, osm_cats = funzioni_sensibili(zones, istat, overture_reader=overture_reader, extra_official=extra, exclude_primary=exclude_primary,
                                              generic_name_filter=generic_name_filter, margin_km=margin_km, ospedali_kwargs=ok, oggi=oggi,
                                              overture_release=overture_release, overture_release_get=overture_release_get)
    for k, v in {**pre, **st_extra}.items():
        stato.setdefault(k, v)
    if off is not None:
        kw["sensitive_official"] = off
        if strati is not None:
            strati["funzioni_ufficiali"] = off
    if strati is not None:
        kw["strati"] = strati
    kw["use_osm"] = bool(use_osm)
    if use_osm:
        kw["osm_categories"] = osm_cats
        if osm_session is not None:
            kw["osm_session"] = osm_session
    out = O.enrich_zones_open(zones, census, **kw)
    out.attrs["funzioni_sensibili_stato"] = stato
    return out, stato
