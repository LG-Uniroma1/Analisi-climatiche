# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Funzioni sensibili (scuole, ospedali, strutture per anziani) da Overture Maps Places, ripiego DOPO gli elenchi ufficiali e PRIMA di OSM.

Cosa fa: costruisce la query per il rettangolo delle zone (colonna bbox, senza scaricare il pianeta), la esegue con DuckDB su S3 (o con un lettore fornito, per i test),
assegna la categoria dai valori di taxonomy.hierarchy / taxonomy.primary / basic_category (la vecchia colonna categories e stata rimossa dallo schema v2.0.0, settembre 2026),
scarta i luoghi chiusi (operating_status = permanently_closed) e quelli con confidence sotto la soglia, ritaglia sulle zone e restituisce (GeoDataFrame, stato).
Lo stato e indipendente da quello delle altre fonti: stato (ok, vuoto, errore), conteggi per categoria, release, dati_al (data della release), scarti, fornitori (sources[].dataset) e note.
Gli scarti (chiusi, confidenza bassa, senza confidenza) sono contati solo sui luoghi che appartengono alle categorie richieste (n_righe_categoria), non su tutti i luoghi del rettangolo.
primarie_per_categoria mostra, per ogni categoria, quali valori di taxonomy.primary contiene il risultato: serve a decidere cosa escludere con exclude_primary
(insieme di valori di taxonomy.primary da togliere; i luoghi tolti sono contati in n_esclusi_per_primaria). Nessuna esclusione per categoria e applicata di default.
Scuole generiche: la categoria primaria school (non le specifiche: elementary_school, high_school, preschool ...) contiene anche accademie, corsi, comitati e uffici;
con generic_name_filter=True (predefinito) una school generica resta solo se il nome contiene una parola da scuola (SCHOOL_NAME_RE); le altre sono contate in n_generiche_scartate_per_nome.
Il filtro perde le scuole con nomi atipici (per esempio 'Columbus Academy'): disattivarlo con generic_name_filter=False. Le categorie specifiche non sono filtrate per nome.
drop_near toglie i punti entro una distanza dai punti di una fonte di riferimento della stessa categoria (per non contare due volte la stessa struttura).
Cosa NON fa: non scarica nulla senza duckdb e rete (Colab); non decide da solo cosa e un ospedale (vedi edh_salute: gli ospedali vengono dall'elenco del Ministero e Overture serve per la posizione).
Non verificato: i valori di categoria per le strutture per anziani (nursing_home non e comparso nei dati di Roma; retirement_home e assisted_living_facility si); l'elenco di parole di SCHOOL_NAME_RE e tarato
su un campione di nomi di Roma; la soglia di confidenza (0,5) e un segnaposto; la release predefinita (2026-11-18.0) e quella letta nella documentazione il 29/11/2026: controllare l'ultima nel catalogo STAC.
Le coordinate vengono da bbox.xmin e bbox.ymin (float32, circa 0,1 m di risoluzione): per un punto coincidono con la posizione.
Licenze: per fornitore (CDLA Permissive 2.0, Apache 2.0, CC0 1.0); il tema non contiene dati OSM, ma unire dati CDLA a OSM puo richiedere la licenza ODbL sul database derivato.
"""
import re
from collections import Counter

import numpy as np
import pandas as pd
import geopandas as gpd

import edh_cache_servizi as CS
import edh_facilities as FA
import edh_margini as MG

RELEASE_DEFAULT = "2026-11-18.0"
S3_URL = "s3://overturemaps-us-west-2/release/{release}/theme=places/type=place/*"
MIN_CONFIDENCE = 0.5
CATEGORY_TOKENS = {
    "scuola": ("school",),
    "ospedale": ("hospital",),
    "struttura_anziani": ("nursing_home", "assisted_living_facility", "retirement_home"),
}
GENERIC_SCHOOL_PRIMARY = {"school"}
SCHOOL_NAME_RE = re.compile(r"scuol|school|schule|szko|istitut|instituto|liceo|asilo|nido|comprensiv|elementar|infanzia|montessori|convitto|collegio"
                            r"|(?<![a-z])i\.\s?(?:c|i\.\s?s|p\.\s?s|t\.\s?[cip])\b|(?<![a-z])(?:ic|iis|iiss|ips|itc|iti)(?![a-z])", re.I)
_RELEASE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}\.\d+$")


def release_date(release):
    """'2026-11-18.0' -> '2026-11-18'. ValueError se il formato non e AAAA-MM-GG.N."""
    if not _RELEASE_RE.match(str(release)):
        raise ValueError(f"release non valida: {release!r} (atteso AAAA-MM-GG.N, per esempio {RELEASE_DEFAULT})")
    return str(release).split(".")[0]


def zones_bbox(zones, margin_km=None):
    """(ovest, sud, est, nord) in gradi del rettangolo delle zone con un margine in km (None: MARGINE_RICERCA_KM, edh_margini)."""
    margin_km = MG.risolvi(margin_km)
    z = zones.to_crs(zones.estimate_utm_crs())
    box = z.geometry.union_all().buffer(margin_km * 1000.0)
    w, s, e, n = gpd.GeoSeries([box], crs=z.crs).to_crs(4326).total_bounds
    return float(w), float(s), float(e), float(n)


def build_query(bbox, release=RELEASE_DEFAULT):
    """SQL DuckDB per i luoghi nel rettangolo; il filtro per confidenza e categoria e fatto in Python per poter contare gli scarti."""
    release_date(release)
    w, s, e, n = (float(v) for v in bbox)
    return (f"SELECT id, names.primary AS nome, basic_category, taxonomy.primary AS cat_primaria, taxonomy.hierarchy AS gerarchia, "
            f"confidence, operating_status, sources[1].dataset AS dataset, bbox.xmin AS lon, bbox.ymin AS lat "
            f"FROM read_parquet('{S3_URL.format(release=release)}') "
            f"WHERE bbox.xmin BETWEEN {w} AND {e} AND bbox.ymin BETWEEN {s} AND {n}")


def duckdb_reader(sql):
    """Esegue la query su S3 (regione us-west-2) con DuckDB: serve il pacchetto duckdb e la rete."""
    import duckdb
    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs; SET s3_region='us-west-2';")
    return con.execute(sql).df()


def _tokens(row):
    t = set()
    h = row.get("gerarchia")
    if h is not None and not (isinstance(h, float) and np.isnan(h)):
        t.update(str(x) for x in list(h))
    for k in ("cat_primaria", "basic_category"):
        v = row.get(k)
        if isinstance(v, str) and v:
            t.add(v)
    return t


def fetch_places(zones, release=RELEASE_DEFAULT, margin_km=None, min_confidence=MIN_CONFIDENCE, categories=None, exclude_primary=None,
                 generic_name_filter=True, reader=None, oggi=None, cache_dir=None, riscarica=None):
    """(GeoDataFrame categoria/nome/fonte_dato/confidence/cat_primaria in EPSG:4326 oppure None, stato). Un errore non solleva eccezioni: stato = errore con la nota."""
    cats = dict(categories or CATEGORY_TOKENS)
    excl = set(exclude_primary or ())
    st = {"stato": "errore", "fonte": f"Overture Maps Places {release}", "release": str(release), "note": []}
    try:
        st["dati_al"] = release_date(release)
        fr = FA.freshness(st["dati_al"], oggi)
        st.update({k: fr[k] for k in ("eta_giorni", "datata")})
        st["note"].extend(fr["note"])
        sql = build_query(zones_bbox(zones, margin_km), release)
        base = reader or duckdb_reader
        # cache del risultato della query (parquet) con scadenza del servizio 'overture': stessa richiesta = nessun accesso a S3
        df = CS.ottieni_dataframe("overture", CS.chiave(sql), lambda: base(sql), cache_dir=cache_dir, riscarica=riscarica, url=S3_URL.format(release=release))
        st["n_righe_bbox"] = int(len(df))
        if len(df) == 0:
            st["stato"] = "vuoto"
            st["n"] = 0
            st["note"].append("nessun luogo nel rettangolo: non prova l'assenza di strutture")
            return None, st
        rows = df.to_dict("records")
        conf = pd.to_numeric(df["confidence"], errors="coerce")
        closed = df["operating_status"].astype(str).eq("permanently_closed").values
        low = (conf < min_confidence).fillna(False).values
        nan_conf = conf.isna().values
        found, esclusi = Counter(), Counter()
        keep, labels = [], []
        n_cat = n_chiusi = n_bassa = n_senza = n_gen = 0
        for i, r in enumerate(rows):
            tok = _tokens(r)
            lab = next((c for c, ts in cats.items() if tok & set(ts)), None)
            if lab is None:
                continue
            n_cat += 1
            n_senza += int(nan_conf[i])
            for ts in cats.values():
                for t in ts:
                    if t in tok:
                        found[t] += 1
            if closed[i]:
                n_chiusi += 1
                continue
            if low[i]:
                n_bassa += 1
                continue
            if r.get("cat_primaria") in excl:
                esclusi[r["cat_primaria"]] += 1
                continue
            if generic_name_filter and lab == "scuola" and r.get("cat_primaria") in GENERIC_SCHOOL_PRIMARY:
                nm = r.get("nome")
                if not (isinstance(nm, str) and SCHOOL_NAME_RE.search(nm)):
                    n_gen += 1
                    continue
            keep.append(i)
            labels.append(lab)
        st["n_righe_categoria"] = n_cat
        st["n_chiusi_scartati"] = n_chiusi
        st["n_confidenza_bassa_scartati"] = n_bassa
        st["n_senza_confidenza"] = n_senza
        st["n_esclusi_per_primaria"] = dict(esclusi)
        st["n_generiche_scartate_per_nome"] = n_gen
        if n_gen:
            st["note"].append(f"{n_gen} luoghi con categoria school generica scartati perche il nome non sembra quello di una scuola (generic_name_filter): possibili scuole con nome atipico perse")
        st["token_trovati"] = {t: int(found.get(t, 0)) for ts in cats.values() for t in ts}
        for t, k in st["token_trovati"].items():
            if k == 0:
                st["note"].append(f"nessun luogo con la categoria '{t}' nel rettangolo: se ti aspettavi risultati, controlla il nome nel CSV della tassonomia")
        sel = df.iloc[keep]
        g = gpd.GeoDataFrame({"categoria": labels, "nome": sel["nome"].astype(object).values,
                              "fonte_dato": [f"Overture Maps Places {release} ({d})" for d in sel["dataset"].astype(str)],
                              "confidence": pd.to_numeric(sel["confidence"], errors="coerce").values,
                              "cat_primaria": sel["cat_primaria"].astype(object).values,
                              "overture_id": sel["id"].astype(str).values},
                             geometry=gpd.points_from_xy(sel["lon"].astype(float).values, sel["lat"].astype(float).values), crs=4326)
        g = FA.clip_to_zones(g, zones, margin_km)
        st["fornitori"] = dict(Counter(g["fonte_dato"].str.extract(r"\((.*)\)$")[0].fillna("?"))) if len(g) else {}
        st["n"] = int(len(g))
        st["n_per_categoria"] = {c: int((g["categoria"] == c).sum()) for c in cats} if len(g) else {c: 0 for c in cats}
        st["primarie_per_categoria"] = ({c: {str(k): int(v) for k, v in g.loc[g["categoria"] == c, "cat_primaria"].value_counts().items()} for c in cats}
                                        if len(g) else {c: {} for c in cats})
        st["stato"] = "ok" if len(g) else "vuoto"
        if not len(g):
            st["note"].append("nessuna struttura nell'area dopo i filtri: non prova l'assenza")
        st["note"].append("licenza per fornitore (CDLA Permissive 2.0, Apache 2.0, CC0 1.0); unire a dati OSM puo richiedere la licenza ODbL sul database derivato")
        return (g if len(g) else None), st
    except Exception as ex:
        st["note"].append(f"{type(ex).__name__}: {ex}")
        return None, st


def drop_near(points, reference, radius_m=50.0):
    """Toglie i punti entro radius_m da un punto di reference della stessa categoria. Ritorna (punti rimasti, numero scartati)."""
    if points is None or len(points) == 0 or reference is None or len(reference) == 0:
        return points, 0
    from scipy.spatial import cKDTree
    crs = points.estimate_utm_crs()
    p, r = points.to_crs(crs), reference.to_crs(crs)
    drop = np.zeros(len(p), dtype=bool)
    for cat in p["categoria"].unique():
        ir = np.where(r["categoria"].values == cat)[0]
        ip = np.where(p["categoria"].values == cat)[0]
        if len(ir) == 0:
            continue
        tree = cKDTree(np.c_[r.geometry.x.values[ir], r.geometry.y.values[ir]])
        d, _ = tree.query(np.c_[p.geometry.x.values[ip], p.geometry.y.values[ip]])
        drop[ip[d <= radius_m]] = True
    return points[~drop].copy(), int(drop.sum())
