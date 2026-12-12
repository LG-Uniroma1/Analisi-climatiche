# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Dati censuari ISTAT 2021 automatici da un punto o da zone: servizi REST del Geoportale ISTAT + zip regionale delle basi territoriali.

Fonti e verifiche (eseguite dall'utente su servizi reali, 28/11/2026; questo modulo e i test sono invece verificati solo con sessioni finte):
- REST ArcGIS Server https://geoportale.istat.it/server/rest/services (query per punto/rettangolo sugli attributi);
  i layer sezioni e griglia NON restituiscono la geometria via REST (verificato con piu parametri).
- layer 12 (Regioni), 24 (Comuni) di btviewer/webcensus2021: attributi COD_REG/DEN_REG/PRO_COM/COMUNE/POP21 -> localizzazione.
- griglia 1 km, layer 3 di Griglia/GrigliaCensPop2021_1kmq_Ind: GRD_ID, TOT_P_2021, Y_GE65 (la geometria si ricostruisce da GRD_ID, EPSG:3035).
- sezioni: zip regionale R{NN}_21.zip (link letto dalla pagina ISTAT) con shapefile SHP/R{NN}_21_WGS84.shp e campo POP21.
Limiti da dichiarare: la quota 65+ e a scala di 1 km (cella), non di sezione; anno 2021; POP21 nullo in sezioni non residenziali.

Sezioni fittizie (SEZIONI_FITTIZIE, predefinito «escludi»): le basi territoriali 2021 contengono sezioni che non sono territorio abitato:
- «88888xx» (7 cifre: 8888801 osservata a Roma, 8888881-8888889 nella nota ISTAT; il prefisso a 5 cifre le copre entrambe, con COD_TIPO_S = 100 «Senza tetto, Senza fissa dimora»; nessuna sezione reale arriva a 8 milioni di progressivo): poligoni fittizi, almeno uno per comune, in cui sono collocate
  le persone senza dimora iscritte in anagrafe (a Roma e Genova una per municipio): la popolazione e vera ma non risiede in quell'area, quindi la densita della sezione
  (per esempio 7,6e6 ab/km2 su 900 m2) e un artefatto;
- «999999x»: zone in contestazione tra comuni, con i residenti riportati in una sezione fittizia.
Fonti: ISTAT, Nota informativa sulla diffusione dei dati per sezioni di censimento
https://www.istat.it/wp-content/uploads/2023/06/Nota-Informativa-sezioni-censimento-2021.pdf ; Nota informativa Basi territoriali 2021
https://www.istat.it/wp-content/uploads/2024/07/Nota-informativa-Basi-territoriali-2021.pdf ; metadati COD_TIPO_S (tipo 100, macro-area M99)
https://www.istat.it/storage/sezioni-censimento/Pdf/M99-META21.pdf ; nota metodologica 2023 (Roma e Genova con piu sezioni fittizie)
https://www.istat.it/wp-content/uploads/2025/12/Nota-Metodologica-sezioni-censimento-2023_6marzo2026.pdf .
Con «escludi» sono tolte da popolazione, densita e quota anziani e contate per zona; con «mantieni» restano (comportamento precedente) ma sono comunque contate.
Controllo generale (senza escludere): sezioni con densita > 100000 ab/km2 o con residenti e zero edifici (EDI21) o zero abitazioni (ABI21).
"""
import json
import re
import time
import warnings
import zipfile
from pathlib import Path
from urllib.parse import urljoin

import numpy as np
import pandas as pd
import geopandas as gpd
import edh_cache_servizi as CS
import edh_margini as MG
import shapely
from shapely.geometry import box

ISTAT_PAGE = "https://www.istat.it/notizia/basi-territoriali-e-variabili-censuarie/"
REST = "https://geoportale.istat.it/server/rest/services"
LAYER_REGIONI = "btviewer/webcensus2021/MapServer/12"
LAYER_COMUNI = "btviewer/webcensus2021/MapServer/24"
LAYER_GRIGLIA = "Griglia/GrigliaCensPop2021_1kmq_Ind/MapServer/3"
SEZIONI_FITTIZIE_MODI = ("escludi", "mantieni")
PREFISSI_FITTIZIE = {"88888": "sezione fittizia 88888xx (senza dimora)", "999999": "sezione fittizia 999999x (zona in contestazione)"}
TIPO_SENZA_DIMORA = 100          # COD_TIPO_S 100: Senza tetto, Senza fissa dimora
SOGLIA_DENSITA_AB_KM2 = 100000.0   # soglia dell'avviso di densita implausibile (scelta del progetto, come edh_autodata.verify_census)
MAX_ELENCO = 50                  # righe massime degli elenchi conservati nel riepilogo (conteggi sempre completi)
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; analisi-climatiche/1.0)"}
_GRD = re.compile(r"RES(\d+)mN(\d+)E(\d+)$")


def _get(url, params=None, session=None, retries=3, pause=2.0, timeout=90, stream=False):
    import requests
    s = session or requests
    last = None
    for attempt in range(retries):
        try:
            r = s.get(url, params=params, headers=HEADERS, timeout=timeout, stream=stream)
        except Exception as ex:
            last = str(ex)
        else:
            if r.status_code == 200:
                return r
            last = f"HTTP {r.status_code}"
            if r.status_code not in (429, 500, 502, 503, 504):
                break
        time.sleep(pause * (attempt + 1))
    raise RuntimeError(f"Richiesta non riuscita ({last}): {url}")


def rest_query(layer, params, session=None, max_pages=50, **kw):
    """Query a un layer ArcGIS; segue la paginazione se exceededTransferLimit. Ritorna la lista di attributi (dict)."""
    out, offset = [], 0
    for _ in range(max_pages):
        p = {"f": "json", "returnGeometry": "false", **params}
        if offset:
            p["resultOffset"] = offset
        d = _get(f"{REST}/{layer}/query", p, session, **kw).json()
        if "error" in d:
            raise RuntimeError(f"Servizio ISTAT ha risposto con errore: {d['error']}")
        feats = d.get("features", [])
        out += [f["attributes"] for f in feats]
        if not d.get("exceededTransferLimit") or not feats:
            return out
        offset += len(feats)
    raise RuntimeError("Troppe pagine di risultati: restringere l'area")


def _point_params(lat, lon, fields):
    return {"geometry": json.dumps({"x": float(lon), "y": float(lat), "spatialReference": {"wkid": 4326}}),
            "geometryType": "esriGeometryPoint", "inSR": 4326, "spatialRel": "esriSpatialRelIntersects", "outFields": fields}


def _env_params(west, south, east, north, fields):
    return {"geometry": json.dumps({"xmin": west, "ymin": south, "xmax": east, "ymax": north, "spatialReference": {"wkid": 4326}}),
            "geometryType": "esriGeometryEnvelope", "inSR": 4326, "spatialRel": "esriSpatialRelIntersects", "outFields": fields}


# ---------------------------------------------------------------- localizzazione
def locate_point(lat, lon, session=None, **kw):
    """Regione e comune (confini ISTAT 2021) del punto. Ritorna dict(cod_reg, regione, pro_com, comune, pop_comune_2021)."""
    reg = rest_query(LAYER_REGIONI, _point_params(lat, lon, "COD_REG,DEN_REG"), session, **kw)
    com = rest_query(LAYER_COMUNI, _point_params(lat, lon, "PRO_COM,COMUNE,POP21"), session, **kw)
    if not reg:
        raise RuntimeError("Il punto non cade in nessuna regione ISTAT (fuori dall'Italia?)")
    r, c = reg[0], (com[0] if com else {})
    return {"cod_reg": int(r["COD_REG"]), "regione": r.get("DEN_REG"), "pro_com": c.get("PRO_COM"),
            "comune": c.get("COMUNE"), "pop_comune_2021": c.get("POP21")}


# ---------------------------------------------------------------- griglia 1 km
def grid_polygons(grd_ids):
    """Poligoni EPSG:3035 dai codici GRD_ID (es. CRS3035RES1000mN2089000E4527000: angolo in basso a sinistra, lato in metri)."""
    geoms = []
    for g in grd_ids:
        m = _GRD.search(str(g))
        if not m:
            raise ValueError(f"GRD_ID non riconosciuto: {g}")
        res, n, e = (int(x) for x in m.groups())
        geoms.append(box(e, n, e + res, n + res))
    return geoms


def fetch_grid(zones, margin_km=None, session=None, **kw):
    """Celle della griglia 2021 (1 km) attorno alle zone, in EPSG:3035, con tot, ge65, quota65 (NaN se tot = 0)."""
    w, s, e, n = MG.bbox_wsen(zones, margin_km)   # None: MARGINE_RICERCA_KM
    rows = rest_query(LAYER_GRIGLIA, _env_params(w, s, e, n, "GRD_ID,CNTR_ID,TOT_P_2021,Y_GE65"), session, **kw)
    if not rows:
        raise RuntimeError("Nessuna cella della griglia ISTAT nell'area")
    df = pd.DataFrame(rows).drop_duplicates("GRD_ID")
    df["tot"] = pd.to_numeric(df["TOT_P_2021"], errors="coerce")
    df["ge65"] = pd.to_numeric(df["Y_GE65"], errors="coerce")
    df["quota65"] = (df["ge65"] / df["tot"]).where(df["tot"] > 0)
    g = gpd.GeoDataFrame(df[["GRD_ID", "CNTR_ID", "tot", "ge65", "quota65"]], geometry=grid_polygons(df["GRD_ID"]), crs=3035)
    g.attrs["fonte"] = "ISTAT griglia di popolazione 2021, 1 km"
    return g


# ---------------------------------------------------------------- sezioni (zip regionale)
def discover_region_zip(cod_reg, session=None, page=ISTAT_PAGE):
    """URL dello zip 2021 della regione, letto dalla pagina ISTAT (nome R{NN}_21.zip)."""
    nn = f"{int(cod_reg):02d}"
    html = _get(page, session=session).text
    for href in re.findall(r'href="([^"]+?\.zip)"', html, flags=re.I):
        if re.search(rf"/R{nn}_21\.zip$", href, flags=re.I):
            return urljoin(page, href)
    raise RuntimeError(f"Link R{nn}_21.zip non trovato nella pagina ISTAT (struttura cambiata?): scaricarlo a mano")


def _download(url, dest, session=None, chunk=1 << 20):
    dest = Path(dest)
    if CS.fresco(dest, "istat"):
        print(f"[cache] istat: da cache ({dest.name}), nessuna richiesta al servizio", flush=True)
        return dest
    try:
        r = _get(url, session=session, stream=True, timeout=600)
    except Exception as e:
        if dest.exists() and dest.stat().st_size > 0:      # scaduto o forzato, ma il servizio non risponde: meglio il file vecchio che niente
            warnings.warn(f"ISTAT non raggiungibile ({type(e).__name__}): uso il file in cache {dest.name}, piu vecchio della scadenza o con RISCARICA")
            return dest
        raise
    print(f"[cache] istat: da scaricare ({dest.name})", flush=True)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    n = 0
    with open(tmp, "wb") as f:
        for part in r.iter_content(chunk_size=chunk):
            if part:
                f.write(part)
                n += len(part)
    if n == 0:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"File vuoto da {url}")
    tmp.replace(dest)
    return dest


def load_sections(cod_reg, zones, cache_dir="/content/dati_aperti", session=None, url=None, margin_km=None):
    """Sezioni 2021 della regione che intersecano le zone (lettura con filtro per rettangolo), con POP21 e FAM21."""
    nn = f"{int(cod_reg):02d}"
    cache = Path(cache_dir) / "istat"
    zpath = _download(url or discover_region_zip(cod_reg, session), cache / f"R{nn}_21.zip", session)
    stem = f"SHP/R{nn}_21_WGS84"
    out = cache / f"R{nn}_21"
    with zipfile.ZipFile(zpath) as z:
        names = [n for n in z.namelist() if n.startswith(stem + ".")]
        if not any(n.endswith(".shp") for n in names):
            raise FileNotFoundError(f"{stem}.shp non presente nello zip: {z.namelist()[:10]}")
        for n in names:
            target = (out / n).resolve()
            if out.resolve() not in target.parents:
                raise ValueError(f"Percorso non sicuro nello zip: {n}")
        if not (out / (stem + ".shp")).exists():
            z.extractall(out, members=names)
    shp = out / (stem + ".shp")
    import pyogrio
    crs = pyogrio.read_info(shp)["crs"]
    minx, miny, maxx, maxy = zones.to_crs(crs).total_bounds
    margin_m = MG.metri(margin_km)   # None: MARGINE_RICERCA_KM
    g = gpd.read_file(shp, bbox=(minx - margin_m, miny - margin_m, maxx + margin_m, maxy + margin_m))
    if g.empty:
        raise ValueError("Nessuna sezione nell'area: regione sbagliata?")
    area = shapely.union_all(zones.to_crs(g.crs).geometry.values)
    g = g[g.geometry.intersects(area)].copy()
    if g.empty:
        raise ValueError("Nessuna sezione interseca le zone")
    g.attrs["fonte"] = f"ISTAT basi territoriali 2021, sezioni di censimento (R{nn}_21.zip)"
    return g


# ---------------------------------------------------------------- sezioni fittizie e controlli di plausibilita
def _codice_sezione(x):
    """Codice di sezione come testo senza decimali (SEZ21 puo arrivare come testo, intero o float); vuoto se mancante."""
    if x is None or (not isinstance(x, str) and pd.isna(x)):
        return ""
    if isinstance(x, (float, np.floating)) and float(x).is_integer():
        x = int(x)
    return str(x).strip()


def codici_sezione(sections):
    """Serie dei codici SEZ21 (7 cifre) delle sezioni; se manca la colonna SEZ21 usa le ultime 7 cifre di SEZ21_ID. Vuota se nessuna delle due."""
    if "SEZ21" in sections.columns:
        return sections["SEZ21"].map(_codice_sezione)
    if "SEZ21_ID" in sections.columns:
        return sections["SEZ21_ID"].map(_codice_sezione).str[-7:]
    return pd.Series([""] * len(sections), index=sections.index)


def motivo_fittizia(sections):
    """Serie di testo: motivo per cui la sezione e fittizia (prefisso SEZ21 88888 o 999999, oppure COD_TIPO_S = 100), stringa vuota per le sezioni reali."""
    cod = codici_sezione(sections)
    motivi = []
    tipo = pd.to_numeric(sections["COD_TIPO_S"], errors="coerce") if "COD_TIPO_S" in sections.columns else pd.Series(np.nan, index=sections.index)
    for c, t in zip(cod, tipo):
        m = [v for k, v in PREFISSI_FITTIZIE.items() if c.startswith(k)]
        if t == TIPO_SENZA_DIMORA:
            m.append("COD_TIPO_S 100 (senza tetto, senza fissa dimora)")
        motivi.append("; ".join(m))
    return pd.Series(motivi, index=sections.index)


def _num(g, col):
    return pd.to_numeric(g[col], errors="coerce") if col in g.columns else pd.Series(np.nan, index=g.index)


def _zone_su(zones, g):
    """Intersezione zone x sezioni (UTM delle zone) con la frazione di ogni sezione dentro la zona. Vuota se non c'e sovrapposizione."""
    crs = zones.estimate_utm_crs()
    z = zones[["zone_id", "geometry"]].to_crs(crs)
    s = g[["_k", "geometry"]].to_crs(crs).copy()
    s["_a"] = s.geometry.area
    s = s[s["_a"] > 0]
    ov = gpd.overlay(z, s, how="intersection", keep_geom_type=True)
    ov["frac"] = ov.geometry.area / ov["_a"]
    return ov[ov.geometry.area > 0]


def riepilogo_sezioni(g, modo, zones=None):
    """Riepilogo serializzabile (JSON) delle sezioni fittizie e dei controlli di plausibilita su `g` (tutte le sezioni con pop_tot, colonna `motivo_fittizia`).
    modo: 'escludi' o 'mantieni' (solo per il testo: il riepilogo e uguale). Con `zones` i conteggi per zona e il totale sono ripartiti per area (come la popolazione delle zone);
    senza zone sono quelli delle sezioni intere. Non solleva eccezioni sui controlli: colonne assenti sono dichiarate in `colonne_assenti`."""
    g = g.copy().reset_index(drop=True)
    g["_k"] = np.arange(len(g))
    pop = _num(g, "pop_tot").fillna(0.0)
    fam = _num(g, "FAM21").fillna(0.0)
    fitt = g["motivo_fittizia"].astype(str) != ""
    utm = g.estimate_utm_crs() if len(g) else None
    area_m2 = g.to_crs(utm).geometry.area if len(g) else pd.Series(dtype=float)
    out = {"modo": modo, "fonte": "ISTAT, Nota informativa sezioni di censimento 2021 e metadati COD_TIPO_S (docs/FORMULE.md, sezione 8.1)", "n_sezioni_area": int(len(g))}
    # --- fittizie
    ef = [{"sez21": r, "motivo": m, "residenti": float(p), "famiglie": float(f), "area_m2": round(float(a), 1)}
          for r, m, p, f, a in zip(codici_sezione(g)[fitt], g["motivo_fittizia"][fitt], pop[fitt], fam[fitt], area_m2[fitt])]
    fi = {"n_sezioni_intere": int(fitt.sum()), "residenti_sezioni_intere": float(pop[fitt].sum()), "elenco": ef[:MAX_ELENCO], "per_zona": [], "n_sezioni": int(fitt.sum()), "residenti": float(pop[fitt].sum()),
          "famiglie": float(fam[fitt].sum()), "residenti_area": float(pop.sum())}
    if zones is not None and len(zones):
        ov = _zone_su(zones, g[["_k", "geometry"]]) if len(g) else pd.DataFrame()
        if len(ov):
            ov["_pop"] = pop.reindex(ov["_k"]).values * ov["frac"]
            ov["_fam"] = fam.reindex(ov["_k"]).values * ov["frac"]
            f = ov[fitt.reindex(ov["_k"]).values]
            tot_pop = ov.groupby("zone_id")["_pop"].sum()
            pz = f.groupby("zone_id").agg(n=("_k", "nunique"), r=("_pop", "sum"), fa=("_fam", "sum"))
            fi["residenti_area"] = float(ov["_pop"].sum())
            fi["n_sezioni"] = int(f["_k"].nunique())
        else:
            tot_pop, pz = pd.Series(dtype=float), pd.DataFrame(columns=["n", "r", "fa"])
            fi["residenti_area"], fi["n_sezioni"] = 0.0, 0
        fi["per_zona"] = [{"zone_id": str(zid), "n_sezioni": int(pz["n"].get(zid, 0)), "residenti": float(pz["r"].get(zid, 0.0)), "famiglie": float(pz["fa"].get(zid, 0.0)),
                           "residenti_zona": float(tot_pop.get(zid, 0.0))} for zid in zones["zone_id"]]
        fi["residenti"] = float(sum(r["residenti"] for r in fi["per_zona"]))
        fi["famiglie"] = float(sum(r["famiglie"] for r in fi["per_zona"]))
    fi["quota_residenti_area_%"] = round(100 * fi["residenti"] / fi["residenti_area"], 2) if fi["residenti_area"] > 0 else None
    out["fittizie"] = fi
    # --- controllo generale sulle sezioni reali (non esclude nulla)
    reali = ~fitt
    km2 = area_m2 / 1e6
    dens = (pop / km2.where(km2 > 0))
    alte = reali & (dens > SOGLIA_DENSITA_AB_KM2)
    assenti = [c for c in ("EDI21", "ABI21") if c not in g.columns]
    zero_edi = (_num(g, "EDI21") == 0) if "EDI21" in g.columns else pd.Series(False, index=g.index)
    zero_abi = (_num(g, "ABI21") == 0) if "ABI21" in g.columns else pd.Series(False, index=g.index)
    senza = reali & (pop > 0) & (zero_edi | zero_abi)
    def _rec(i):
        return {"sez21": codici_sezione(g).iloc[i], "residenti": float(pop.iloc[i]), "area_m2": round(float(area_m2.iloc[i]), 1), "densita_ab_km2": (round(float(dens.iloc[i]), 1) if np.isfinite(dens.iloc[i]) else None),
                "edifici": (None if "EDI21" not in g.columns else (None if pd.isna(_num(g, "EDI21").iloc[i]) else float(_num(g, "EDI21").iloc[i]))),
                "abitazioni": (None if "ABI21" not in g.columns else (None if pd.isna(_num(g, "ABI21").iloc[i]) else float(_num(g, "ABI21").iloc[i])))}
    out["anomalie"] = {"soglia_densita_ab_km2": SOGLIA_DENSITA_AB_KM2, "colonne_assenti": assenti,
                       "densita_alta": {"n": int(alte.sum()), "residenti": float(pop[alte].sum()), "elenco": [_rec(i) for i in np.flatnonzero(alte.values)[:MAX_ELENCO]]},
                       "residenti_senza_edifici_o_abitazioni": {"n": int(senza.sum()), "residenti": float(pop[senza].sum()), "elenco": [_rec(i) for i in np.flatnonzero(senza.values)[:MAX_ELENCO]]}}
    return out


def _n0(x):
    return f"{x:,.0f}".replace(",", " ")


def testo_sezioni(info, max_righe=10):
    """Righe di testo (italiano) con le sezioni fittizie escluse o mantenute e le anomalie, per notebook e report. Lista vuota se non c'e nulla da dire."""
    if not info:
        return []
    righe = []
    fi, an, modo = info["fittizie"], info["anomalie"], info["modo"]
    q = fi.get("quota_residenti_area_%")
    if fi["n_sezioni"] > 0:
        verbo = "escluse da popolazione, densità e quota di anziani" if modo == "escludi" else "MANTENUTE (SEZIONI_FITTIZIE = \"mantieni\") in popolazione, densità e quota di anziani"
        righe.append(f"Sezioni di censimento fittizie ISTAT (senza dimora 88888xx, zone in contestazione 999999x): {fi['n_sezioni']} {verbo}; "
                     f"{_n0(fi['residenti'])} residenti" + (f" ({str(q).replace('.', ',')} % dei residenti dell'area)" if q is not None else "") + f", {_n0(fi['famiglie'])} famiglie.")
        for r in fi["per_zona"]:
            if r["n_sezioni"]:
                righe.append(f"  zona {r['zone_id']}: {r['n_sezioni']} sezioni, {_n0(r['residenti'])} residenti di {_n0(r['residenti_zona'])}.")
        for e in fi["elenco"][:max_righe]:
            righe.append(f"  sezione {e['sez21']}: {_n0(e['residenti'])} residenti, {_n0(e['famiglie'])} famiglie, {_n0(e['area_m2'])} m2 ({e['motivo']}).")
    else:
        righe.append("Sezioni di censimento fittizie ISTAT (88888xx, 999999x): nessuna nell'area.")
    d, s = an["densita_alta"], an["residenti_senza_edifici_o_abitazioni"]
    if d["n"]:
        righe.append(f"AVVISO: {d['n']} sezioni con densità > {_n0(an['soglia_densita_ab_km2'])} ab/km2 ({_n0(d['residenti'])} residenti), non escluse: " +
                     "; ".join(f"{e['sez21']} ({_n0(e['residenti'])} ab su {_n0(e['area_m2'])} m2)" for e in d["elenco"][:max_righe]) + ("; ..." if d["n"] > max_righe else "") + ".")
    if s["n"]:
        righe.append(f"AVVISO: {s['n']} sezioni con residenti ma zero edifici o zero abitazioni ({_n0(s['residenti'])} residenti), non escluse: " +
                     "; ".join(f"{e['sez21']} ({_n0(e['residenti'])} ab, edifici {_n0(e['edifici']) if e['edifici'] is not None else 'n.d.'}, abitazioni {_n0(e['abitazioni']) if e['abitazioni'] is not None else 'n.d.'})" for e in s["elenco"][:max_righe]) + ("; ..." if s["n"] > max_righe else "") + ".")
    if an["colonne_assenti"]:
        righe.append("Controllo edifici/abitazioni non eseguito per le colonne assenti: " + ", ".join(an["colonne_assenti"]) + ".")
    return righe


# ---------------------------------------------------------------- unione sezioni + griglia
def build_census(sections, grid, pop_col="POP21", fill_missing_pop=0.0, out_total="pop_tot", out_elderly="pop_65p", sezioni_fittizie="escludi", zones=None):
    """GeoDataFrame compatibile con enrich_zones_open: pop_tot = POP21 della sezione; pop_65p = pop_tot x quota 65+ della griglia 1 km,
    media delle celle che toccano la sezione pesata per area di sovrapposizione. Stima a scala di 1 km, non dato per sezione.
    sezioni_fittizie: 'escludi' (predefinito) toglie dal risultato le sezioni fittizie ISTAT (88888xx senza dimora, 999999x zone in contestazione, COD_TIPO_S 100);
    'mantieni' le lascia (comportamento precedente). In entrambi i casi attrs['sezioni_istat'] contiene il riepilogo (riepilogo_sezioni): sezioni e residenti per zona
    (con `zones`) e totale, e l'elenco delle anomalie (densita > 100000 ab/km2, residenti senza edifici o abitazioni), che non sono escluse."""
    if sezioni_fittizie not in SEZIONI_FITTIZIE_MODI:
        raise ValueError(f"sezioni_fittizie deve essere uno tra {SEZIONI_FITTIZIE_MODI}, non {sezioni_fittizie!r}")
    if pop_col not in sections.columns:
        raise KeyError(f"{pop_col} non e nelle sezioni: {list(sections.columns)[:15]}")
    g = sections.copy().reset_index(drop=True)
    g["_i"] = np.arange(len(g))
    pop = pd.to_numeric(g[pop_col], errors="coerce")
    n_null = int(pop.isna().sum())
    if fill_missing_pop is not None and n_null:
        warnings.warn(f"{n_null} sezioni con POP21 nullo (di norma non residenziali): poste a {fill_missing_pop}")
        pop = pop.fillna(fill_missing_pop)
    g[out_total] = pop
    gr = grid.to_crs(g.crs)[["quota65", "tot", "geometry"]].dropna(subset=["quota65"])
    ov = gpd.overlay(g[["_i", "geometry"]], gr, how="intersection", keep_geom_type=True)
    ov["a"] = ov.geometry.area
    ov = ov[ov["a"] > 0]
    w = ov.assign(wq=ov["a"] * ov["quota65"]).groupby("_i").agg(wq=("wq", "sum"), a=("a", "sum"))
    g["quota65"] = g["_i"].map(w["wq"] / w["a"])
    g["quota65_fonte"] = np.where(g["quota65"].notna(), "griglia 1 km", "media area")
    miss = g["quota65"].isna()
    if miss.any():
        tot = gr["tot"].sum()
        mean_q = float((gr["quota65"] * gr["tot"]).sum() / tot) if tot > 0 else np.nan
        warnings.warn(f"{int(miss.sum())} sezioni senza cella della griglia: uso la quota media dell'area ({mean_q:.3f})")
        g.loc[miss, "quota65"] = mean_q
    g[out_elderly] = g[out_total] * g["quota65"]
    zero = ~(shapely.area(g.geometry.values) > 0)
    if zero.any():
        g = g[~zero]
    g = g.drop(columns="_i")
    g["motivo_fittizia"] = motivo_fittizia(g)
    info = riepilogo_sezioni(g, sezioni_fittizie, zones)
    if sezioni_fittizie == "escludi":
        g = g[g["motivo_fittizia"] == ""]
    an = info["anomalie"]
    if an["densita_alta"]["n"]:
        warnings.warn(f"ISTAT: {an['densita_alta']['n']} sezioni con densita > {an['soglia_densita_ab_km2']:.0f} ab/km2, non escluse (elenco in attrs['sezioni_istat'] e nel report)")
    if an["residenti_senza_edifici_o_abitazioni"]["n"]:
        warnings.warn(f"ISTAT: {an['residenti_senza_edifici_o_abitazioni']['n']} sezioni con residenti e zero edifici o zero abitazioni, non escluse (elenco in attrs['sezioni_istat'] e nel report)")
    fonte = ("ISTAT censimento 2021: popolazione per sezione (basi territoriali) + quota 65+ dalla griglia 1 km; "
             "pop_65p e una stima a scala di cella")
    if sezioni_fittizie == "escludi" and info["fittizie"]["n_sezioni_intere"]:
        fonte += f"; {info['fittizie']['n_sezioni_intere']} sezioni fittizie (senza dimora, zone in contestazione) escluse"
    out = gpd.GeoDataFrame(g, geometry="geometry", crs=sections.crs)
    out.attrs["fonte"] = fonte
    out.attrs["sezioni_istat"] = info
    return out


# ---------------------------------------------------------------- orchestrazione
def fetch_istat(zones, point=None, cod_reg=None, cache_dir="/content/dati_aperti", session=None, zip_url=None, margin_km=None, sezioni_fittizie="escludi", **kw):
    """Recupera localizzazione, griglia, sezioni e le unisce. Ogni passo riporta il proprio stato; non solleva eccezioni.
    sezioni_fittizie: 'escludi' (predefinito) o 'mantieni' (vedi build_census). Ritorna dict(census, location, grid, sections, status, sezioni_istat)."""
    if sezioni_fittizie not in SEZIONI_FITTIZIE_MODI:
        raise ValueError(f"sezioni_fittizie deve essere uno tra {SEZIONI_FITTIZIE_MODI}, non {sezioni_fittizie!r}")
    status, loc, grid, sections, census = {}, None, None, None, None
    if point is None:
        c = zones.to_crs(4326).geometry.union_all().centroid
        point = (c.y, c.x)
    if cod_reg is None:
        try:
            loc = locate_point(point[0], point[1], session, **kw)
            cod_reg = loc["cod_reg"]
            status["localizzazione"] = {"stato": "ok", "dettaglio": f"{loc['comune']} ({loc['regione']})", "fonte": "ISTAT REST 2021"}
        except Exception as ex:
            status["localizzazione"] = {"stato": "errore", "dettaglio": f"{type(ex).__name__}: {ex}"}
    else:
        status["localizzazione"] = {"stato": "ok", "dettaglio": f"cod_reg indicato: {cod_reg}"}
    try:
        grid = fetch_grid(zones, margin_km=margin_km, session=session, **kw)
        status["griglia"] = {"stato": "ok", "dettaglio": f"{len(grid)} celle", "fonte": grid.attrs["fonte"]}
    except Exception as ex:
        status["griglia"] = {"stato": "errore", "dettaglio": f"{type(ex).__name__}: {ex}"}
    if cod_reg is None:
        status["sezioni"] = {"stato": "non disponibile", "dettaglio": "regione sconosciuta: passare cod_reg=..."}
    else:
        try:
            sections = load_sections(cod_reg, zones, cache_dir, session, zip_url, margin_km=margin_km)
            status["sezioni"] = {"stato": "ok", "dettaglio": f"{len(sections)} sezioni", "fonte": sections.attrs["fonte"]}
        except Exception as ex:
            status["sezioni"] = {"stato": "errore", "dettaglio": f"{type(ex).__name__}: {ex}"}
    if sections is not None and grid is not None:
        try:
            census = build_census(sections, grid, sezioni_fittizie=sezioni_fittizie, zones=zones)
            fi = census.attrs["sezioni_istat"]["fittizie"]
            status["censimento"] = {"stato": "ok", "fonte": census.attrs["fonte"],
                                    "dettaglio": {"pop_tot": float(census["pop_tot"].sum()), "pop_65p": round(float(census["pop_65p"].sum()), 1),
                                                  "sezioni_quota_da_media_area": int((census["quota65_fonte"] == "media area").sum()),
                                                  "sezioni_fittizie": {"modo": sezioni_fittizie, "sezioni": fi["n_sezioni"], "residenti": fi["residenti"]}}}
        except Exception as ex:
            status["censimento"] = {"stato": "errore", "dettaglio": f"{type(ex).__name__}: {ex}"}
    else:
        status["censimento"] = {"stato": "non disponibile", "dettaglio": "servono sezioni e griglia"}
    return {"census": census, "location": loc, "grid": grid, "sections": sections, "status": status,
            "sezioni_istat": (census.attrs.get("sezioni_istat") if census is not None else None)}


def aggiungi_al_manifest(outdir, zones, name="pipeline_manifest.json"):
    """Aggiunge a pipeline_manifest.json la voce 'sezioni_istat' (modo SEZIONI_FITTIZIE, sezioni e residenti fittizi per zona e totale, anomalie) letta da zones.attrs['sezioni_istat'];
    le altre voci restano. Ritorna il percorso, oppure None se le zone non hanno il riepilogo (censimento non caricato) o se manca la cartella."""
    info = (getattr(zones, "attrs", None) or {}).get("sezioni_istat")
    if not info or not outdir:
        return None
    import edh_metadata as MD
    p = Path(outdir) / name
    data = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    data["sezioni_istat"] = MD.sanitize(info) if hasattr(MD, "sanitize") else info
    return MD.write_json_atomic(p, data)
