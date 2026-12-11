# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Recupero automatico dei dati aperti per le zone di analisi, a partire da un punto (lat, lon) o da zone gia definite.

Strati e fonti (ognuno e opzionale: se manca o fallisce, gli altri proseguono e lo stato e riportato in 'status'):
- localizzazione regione/comune: OpenStreetMap (Overpass, is_in) -> serve solo a scegliere la fonte regionale del censimento;
- demografia: sezioni di censimento ISTAT (zip regionali indicati dall'utente in census_sources) -> edh_open_data.join_census;
- copertura arborea: Copernicus HRL Tree Cover Density 10 m via Sentinel Hub su Copernicus Data Space (OAuth client dell'utente);
- impermeabilizzazione: GeoTIFF indicato dall'utente (HRL Imperviousness, scaricabile con login da CLMS/WEkEO) oppure una
  collezione BYOC di Sentinel Hub se se ne conosce l'identificativo;
- funzioni sensibili: OpenStreetMap (Overpass), gestito da edh_open_data.enrich_zones_open.

NON verificato su servizi reali in questa versione: chiamate a Overpass is_in, a Sentinel Hub (collezione, banda, evalscript, limiti di
pixel e quote di elaborazione) e gli indirizzi degli zip ISTAT. I test usano sessioni finte.
"""
import math
import os
import re
import time
import warnings
from pathlib import Path
from urllib.parse import urlparse

import numpy as np
import xarray as xr

import edh_cache_servizi as CS
import edh_margini as MG
import edh_open_data as OD

CDSE_TOKEN_URL = "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
CDSE_PROCESS_URL = "https://sh.dataspace.copernicus.eu/api/v1/process"
TCD_COLLECTION = "3751d55a-7370-4071-9543-493ec3341d16"   # CLMS HRL Tree Cover Density 10 m yearly (documentazione CDSE)
TCD_BAND = "TCD"
CDSE_CATALOG_URL = "https://sh.dataspace.copernicus.eu/api/v1/catalog/1.0.0/search"   # Catalog API (STAT) di Sentinel Hub su CDSE; collezioni BYOC come "byoc-<id>"
TCD_ANNO_MIN = 2018                                        # la serie annuale a 10 m parte dal 2018 (documentazione CDSE)
NODATA = 255
MAX_TILE_PX = 2000                                         # lato massimo per richiesta (prudenziale)
MAX_TOTAL_PX = 80_000_000


def _norm(s):
    return re.sub(r"[^a-z]", "", str(s).lower())


# ---------------------------------------------------------------- localizzazione
def locate_point(lat, lon, session=None, urls=None, timeout=60):
    """Regione (admin_level 4) e comune (admin_level 8) del punto, da OpenStreetMap (Overpass is_in).
    Ritorna dict(regione, regione_iso, comune, comune_istat). Solleva RuntimeError se non trova la regione."""
    import requests
    s = session or requests
    q = (f'[out:json][timeout:{int(timeout)}];is_in({float(lat):.6f},{float(lon):.6f})->.a;'
         f'area.a["boundary"="administrative"]["admin_level"~"^(4|8)$"];out tags;')
    last = None
    for url in (urls or OD.OVERPASS_URLS):
        try:
            r = s.post(url, data={"data": q}, timeout=timeout + 30)
        except Exception as ex:
            last = str(ex)
            continue
        if r.status_code != 200:
            last = f"HTTP {r.status_code}"
            continue
        out = {"regione": None, "regione_iso": None, "comune": None, "comune_istat": None}
        for el in r.json().get("elements", []):
            t = el.get("tags", {})
            if t.get("admin_level") == "4" and out["regione"] is None:
                out["regione"], out["regione_iso"] = t.get("name"), t.get("ISO3166-2")
            elif t.get("admin_level") == "8" and out["comune"] is None:
                out["comune"], out["comune_istat"] = t.get("name"), t.get("ref:ISTAT")
        if out["regione"] is None:
            raise RuntimeError("Regione non trovata (punto fuori dall'Italia o dati OSM incompleti): indicare region=...")
        return out
    raise RuntimeError(f"Overpass non raggiungibile: {last}")


# ---------------------------------------------------------------- Copernicus Data Space (Sentinel Hub)
def cdse_token(client_id=None, client_secret=None, session=None):
    """Token OAuth2 (client credentials). Usa CDSE_CLIENT_ID / CDSE_CLIENT_SECRET (Secrets di Colab) se non passati."""
    import requests
    cid = client_id or os.environ.get("CDSE_CLIENT_ID")
    sec = client_secret or os.environ.get("CDSE_CLIENT_SECRET")
    if not cid or not sec:
        raise ValueError("Credenziali Copernicus mancanti: imposta CDSE_CLIENT_ID e CDSE_CLIENT_SECRET (OAuth client di Sentinel Hub)")
    r = (session or requests).post(CDSE_TOKEN_URL, data={"grant_type": "client_credentials", "client_id": cid, "client_secret": sec},
                                   timeout=60)
    if r.status_code != 200:
        raise RuntimeError(f"Token Copernicus non ottenuto (HTTP {r.status_code})")
    tok = r.json().get("access_token")
    if not tok:
        raise RuntimeError("Risposta del servizio token senza access_token")
    return tok


def utm_bounds(zones, margin_km=None):
    """(epsg UTM, (minx, miny, maxx, maxy)) delle zone, con margine in km (None: MARGINE_RICERCA_KM)."""
    margin_m = MG.metri(margin_km)
    z4 = zones.to_crs(4326)
    utm = z4.estimate_utm_crs()
    minx, miny, maxx, maxy = z4.to_crs(utm).total_bounds
    return utm.to_epsg(), (minx - margin_m, miny - margin_m, maxx + margin_m, maxy + margin_m)


def plan_tiles(bounds, res=10.0, max_px=MAX_TILE_PX):
    """Griglia di riquadri allineata a res: (W, H, minx, maxy, [(i0, j0, w, h), ...])."""
    minx, miny, maxx, maxy = bounds
    W, H = int(math.ceil((maxx - minx) / res)), int(math.ceil((maxy - miny) / res))
    tiles = [(i0, j0, min(max_px, W - i0), min(max_px, H - j0)) for j0 in range(0, H, max_px) for i0 in range(0, W, max_px)]
    return W, H, minx, miny + H * res, tiles


def _evalscript(band):
    return ("//VERSION=3\nfunction setup() { return { input: [{bands: [\"%s\", \"dataMask\"]}], "
            "output: { bands: 1, sampleType: \"UINT8\" } }; }\n"
            "function evaluatePixel(s) { return [s.dataMask === 1 ? s.%s : %d]; }" % (band, band, NODATA))


def _read_tiff(content):
    from rasterio.io import MemoryFile
    with MemoryFile(content) as mf:
        with mf.open() as src:
            return src.read(1)


def _post_con_ripetizioni(s, url, headers, payload, quota=None, pu=0.0, max_retry=3, sleep=time.sleep, timeout=300):
    """POST alla Process API con ripetizioni su 429/5xx e errori di rete (rispetta Retry-After); conta richieste e PU stimate in quota (edh_sentinel.Quota)."""
    ultimo = "nessuna risposta"
    for tentativo in range(max_retry + 1):
        if quota is not None:
            quota.attendi()
        try:
            r = s.post(url, headers=headers, json=payload, timeout=timeout)
        except Exception as ex:
            ultimo = f"errore di rete ({type(ex).__name__})"
            sleep(min(2.0 ** tentativo, 30.0))
            continue
        if r.status_code == 200:
            if quota is not None:
                quota.registra(pu)
            return r
        if quota is not None:
            quota.registra(0.0)
        if r.status_code in (429, 500, 502, 503, 504):
            ultimo = f"HTTP {r.status_code}"
            try:
                att = float((getattr(r, "headers", None) or {}).get("Retry-After", ""))
            except (TypeError, ValueError):
                att = min(2.0 ** (tentativo + 1), 60.0)
            sleep(min(max(att, 0.0), 120.0))
            continue
        raise RuntimeError(f"Sentinel Hub ha risposto {r.status_code}: {getattr(r, 'text', '')[:300]}")
    raise RuntimeError(f"Sentinel Hub non ha risposto correttamente dopo {max_retry + 1} tentativi ({ultimo})")


def _cerca_raster_contenuto(cache_dir, collection, band, year, epsg, bounds, res):
    """File in cache_dir/cdse della stessa collezione, banda, anno, UTM e risoluzione il cui riquadro contiene bounds (nessuna nuova elaborazione se si riduce il margine
    di ricerca). Ritorna il percorso del file piu piccolo che basta, oppure None."""
    pref = re.sub(r"[^A-Za-z0-9_.-]", "_", f"{collection}_{band}_{year}_{epsg}_")
    suff = re.sub(r"[^A-Za-z0-9_.-]", "_", f"_{res:g}") + ".nc"
    migliore = None
    for p in (Path(cache_dir) / "cdse").glob(pref + "*" + suff):
        parti = p.name[len(pref):-len(suff)].split("_")
        try:
            b = [float(x) for x in parti]
        except ValueError:
            continue
        if len(b) != 4 or not (b[0] <= bounds[0] + 1e-6 and b[1] <= bounds[1] + 1e-6 and b[2] >= bounds[2] - 1e-6 and b[3] >= bounds[3] - 1e-6):
            continue
        area = (b[2] - b[0]) * (b[3] - b[1])
        if migliore is None or area < migliore[0]:
            migliore = (area, p)
    return migliore[1] if migliore else None


def _marca_finestra(finestra_da):
    """Suffisso della chiave di cache per una finestra temporale non standard (stringa vuota per il solo anno)."""
    return "f" + re.sub(r"[^0-9]", "", str(finestra_da)) if finestra_da else ""


def fetch_cdse_raster(zones, collection, band, year, token, res=10.0, margin_km=None, valid_max=100, session=None,
                      cache_dir=None, max_total_px=MAX_TOTAL_PX, quota=None, anno_min=TCD_ANNO_MIN, sleep=time.sleep, finestra_da=None):
    """Raster annuale di una collezione BYOC (CLMS) sulle zone, via Sentinel Hub Process API. Ritorna (DataArray y,x in UTM, CRS pyproj).
    Valori > valid_max e nodata diventano NaN. Con cache_dir i risultati sono riutilizzati (le elaborazioni hanno una quota).
    year deve essere tra anno_min (2018 per il TCD a 10 m) e l'anno corrente. Le richieste 429/5xx sono ripetute (Retry-After); quota (edh_sentinel.Quota) conta
    richieste e PU stimate (1 banda UINT8: area/512^2 x 1/3 per riquadro) senza cambiare i risultati.
    finestra_da (AAAA-MM-GG, opzionale): data iniziale della finestra temporale al posto del 1 gennaio dell'anno (da finestra_da al 31 dicembre di year, mosaico «mostRecent»):
    serve ai prodotti multi-annuali (High Resolution Water Layer) la cui data nel catalogo BYOC non e il 1 gennaio dell'anno di riferimento."""
    import requests
    from pyproj import CRS
    from datetime import date
    year = int(year)
    if year < anno_min or year > date.today().year:
        raise ValueError(f"Anno {year} non valido per questa collezione: disponibile dal {anno_min} all'anno corrente")
    epsg, bounds = utm_bounds(zones, margin_km)
    crs = CRS.from_epsg(epsg)
    W, H, minx, maxy, tiles = plan_tiles(bounds, res)
    if W * H > max_total_px:
        raise ValueError(f"{W * H / 1e6:.0f} milioni di pixel richiesti (max {max_total_px / 1e6:.0f}): riduci l'area o aumenta res")
    cache = None
    if cache_dir is not None:
        key = f"{collection}_{band}{_marca_finestra(finestra_da)}_{year}_{epsg}_" + "_".join(f"{v:.0f}" for v in bounds) + f"_{res:g}"
        cache = Path(cache_dir) / "cdse" / (re.sub(r"[^A-Za-z0-9_.-]", "_", key) + ".nc")
        if CS.fresco(cache, "cdse"):
            try:
                da = xr.open_dataarray(cache).load()
                print("[cache] cdse: da cache, nessuna elaborazione richiesta (quota risparmiata)", flush=True)
                return da, crs
            except Exception:
                cache.unlink(missing_ok=True)   # file illeggibile: un solo nuovo scarico
        grande = _cerca_raster_contenuto(cache_dir, collection, band + _marca_finestra(finestra_da), year, epsg, bounds, res)
        if grande is not None and CS.fresco(grande, "cdse"):
            try:
                da = xr.open_dataarray(grande).load()
                da = da.sel(x=slice(bounds[0], bounds[2]), y=slice(bounds[3], bounds[1]) if float(da["y"][0]) > float(da["y"][-1]) else slice(bounds[1], bounds[3]))
                if da.sizes["x"] > 0 and da.sizes["y"] > 0:
                    print("[cache] cdse: da un file in cache che contiene l'area (margine di ricerca piu piccolo), nessuna elaborazione richiesta", flush=True)
                    return da, crs
            except Exception:
                pass   # illeggibile: si procede con una nuova elaborazione (il file grande non viene toccato)
    s = session or requests
    headers = {"Authorization": f"Bearer {token}", "Accept": "image/tiff"}
    full = np.full((H, W), np.nan, dtype="float32")
    for i0, j0, w, h in tiles:
        x0, y1 = minx + i0 * res, maxy - j0 * res
        payload = {
            "input": {"bounds": {"bbox": [x0, y1 - h * res, x0 + w * res, y1],
                                 "properties": {"crs": f"http://www.opengis.net/def/crs/EPSG/0/{epsg}"}},
                      "data": [{"type": f"byoc-{collection}",
                                "dataFilter": {"timeRange": {"from": f"{finestra_da or f'{year}-01-01'}T00:00:00Z", "to": f"{year}-12-31T23:59:59Z"},
                                               "mosaickingOrder": "mostRecent"}}]},
            "output": {"width": w, "height": h, "responses": [{"identifier": "default", "format": {"type": "image/tiff"}}]},
            "evalscript": _evalscript(band),
        }
        pu = max(0.005, w * h / 512.0 ** 2) / 3.0
        r = _post_con_ripetizioni(s, CDSE_PROCESS_URL, headers, payload, quota=quota, pu=pu, sleep=sleep)
        arr = _read_tiff(r.content).astype("float32")
        if arr.shape != (h, w):
            raise RuntimeError(f"Riquadro di forma {arr.shape} invece di {(h, w)}")
        arr[(arr == NODATA) | (arr > valid_max)] = np.nan
        full[j0:j0 + h, i0:i0 + w] = arr
    if not np.isfinite(full).any():
        raise RuntimeError("Nessun pixel valido restituito: collezione, banda o anno non corretti, o area senza copertura")
    xs = minx + (np.arange(W) + 0.5) * res
    ys = maxy - (np.arange(H) + 0.5) * res
    da = xr.DataArray(full, dims=("y", "x"), coords={"y": ys, "x": xs}, name=band,
                      attrs={"fonte": f"CLMS via Copernicus Data Space (byoc-{collection})", "anno": year, "risoluzione_m": res})
    if cache is not None:
        cache.parent.mkdir(parents=True, exist_ok=True)
        tmp = cache.with_name("." + cache.name + f".{os.getpid()}.tmp")
        try:
            da.to_netcdf(tmp)
            os.replace(tmp, cache)
        finally:
            tmp.unlink(missing_ok=True)
    return da, crs


# ---------------------------------------------------------------- censimento ISTAT
def _get(src, cache, default_name):
    if str(src).startswith("http"):
        suffix = Path(urlparse(str(src)).path).suffix or ".zip"
        return OD.download_file(src, Path(cache) / (default_name + suffix))
    return Path(src)


def load_census(zones, region, sources, cols, cache_dir="/content/dati_aperti", buffer_m=0.0, min_match=0.9):
    """Sezioni + variabili censuarie della regione, ritagliate sulle zone e unite (edh_open_data.join_census).
    sources: {regione: {'sezioni': percorso|URL, 'dati': percorso|URL, 'file': sottostringa opzionale del file nello zip}}.
    cols: {'key_geo', 'key_tab', 'total', 'elderly' (str o lista), 'key_width', 'sep', 'encoding'}."""
    table = {_norm(k): v for k, v in sources.items()}
    src = table.get(_norm(region))
    if src is None:
        raise KeyError(f"Nessuna fonte del censimento configurata per la regione '{region}'. Configurate: {list(sources)}")
    missing = [k for k in ("key_geo", "key_tab", "total", "elderly") if k not in cols]
    if missing:
        raise KeyError(f"Colonne da configurare in census_cols: {missing} (usa edh_open_data.list_columns per vederle)")
    key = _norm(region)
    sez = _get(src["sezioni"], cache_dir, f"sezioni_{key}")
    dat = _get(src["dati"], cache_dir, f"dati_{key}")
    if dat.suffix.lower() == ".zip":
        files = OD.find_files(Path(cache_dir) / f"dati_{key}_estratti", [".csv", ".txt", ".xls", ".xlsx"]) \
            if (Path(cache_dir) / f"dati_{key}_estratti").exists() else \
            [f for f in OD.extract_zip(dat, Path(cache_dir) / f"dati_{key}_estratti") if f.suffix.lower() in (".csv", ".txt", ".xls", ".xlsx")]
        pat = src.get("file")
        if pat:
            files = [f for f in files if pat.lower() in f.name.lower()]
        if len(files) != 1:
            raise ValueError(f"Servono esattamente 1 file di dati nello zip, trovati {len(files)}: {[f.name for f in files][:10]} (usa 'file')")
        dat = files[0]
    tab = OD.read_table(dat, sep=cols.get("sep"), encoding=cols.get("encoding", "utf-8"), key_cols=[cols["key_tab"]])
    sections = OD.read_sections(sez, zones=zones, buffer_m=buffer_m)
    return OD.join_census(sections, tab, cols["key_geo"], cols["key_tab"], cols["total"], cols["elderly"],
                          key_width=cols.get("key_width"), min_match=min_match)


def verify_census(g, comune_total=None, tol=0.05):
    """Controlli di plausibilita su sezioni unite (pop_tot, pop_65p). Le soglie sono dell'autore, non dell'ISTAT."""
    pop, old = g["pop_tot"], g["pop_65p"]
    area_km2 = g.to_crs(g.estimate_utm_crs()).area / 1e6
    dens = pop / area_km2.where(area_km2 > 0)
    tot = float(pop.sum())
    res = {"sezioni": int(len(g)), "con_dati_%": round(100 * float(pop.notna().mean()), 1),
           "negativi": int(((pop < 0) | (old < 0)).sum()), "65+_oltre_totale": int((old > pop).sum()),
           "pop_somma": tot, "quota_65+_%": round(100 * float(old.sum()) / tot, 1) if tot > 0 else None,
           "densita_max_ab_km2": float(dens.max()), "sezioni_densita_>100000": int((dens > 1e5).sum())}
    if comune_total:
        res["scarto_vs_riferimento_%"] = round(100 * (tot / comune_total - 1), 1)
        res["entro_tolleranza"] = abs(tot / comune_total - 1) <= tol
    return res


def ultimo_anno_collezione(zones, collection=TCD_COLLECTION, token=None, session=None, margin_km=None, anno_min=TCD_ANNO_MIN, oggi=None, sleep=time.sleep):
    """Ultimo anno con dati nella collezione BYOC sulle zone, interrogando il catalogo Sentinel Hub/STAC di Copernicus Data Space (POST /catalog/1.0.0/search,
    collections=["byoc-<id>"], bbox WGS84 delle zone piu margin_km (None: MARGINE_RICERCA_KM), un anno alla volta dall'anno corrente a ritroso fino a anno_min, limit=1).
    Ritorna dict(anno, origine, dettaglio): origine "catalogo" se il catalogo ha risposto (anno = ultimo con almeno un elemento sulle zone); origine "ripiego" se il catalogo non e
    raggiungibile, risponde con errore o non ha elementi per nessun anno: anno = anno precedente a quello corrente (dichiarato), mai sotto anno_min. Non solleva eccezioni di rete.
    Fonte: https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Catalog.html . Non verificato sul servizio reale (test con risposte simulate)."""
    from datetime import date
    oggi = oggi or date.today()
    ripiego = max(int(anno_min), oggi.year - 1)
    try:
        import requests
        bbox = list(MG.bbox_wsen(zones, margin_km))
        sess = session or requests
        # nessun Accept: application/json: nella prima prova in Colab la richiesta con quell'intestazione ha avuto HTTP 406 (la risposta e GeoJSON); correzione non ancora provata sul servizio
        headers = {"Authorization": f"Bearer {token}"}
        for anno in range(oggi.year, int(anno_min) - 1, -1):
            payload = {"collections": [f"byoc-{collection}"], "bbox": bbox, "limit": 1,
                       "datetime": f"{anno}-01-01T00:00:00Z/{anno}-12-31T23:59:59Z"}
            r = _post_con_ripetizioni(sess, CDSE_CATALOG_URL, headers, payload, max_retry=1, sleep=sleep, timeout=60)
            feats = (r.json() or {}).get("features")
            if feats:
                return {"anno": anno, "origine": "catalogo", "dettaglio": f"ultimo anno con dati nel catalogo CDSE sulle zone: {anno}"}
        motivo = f"nessun elemento nel catalogo CDSE sulle zone dal {anno_min} al {oggi.year}"
    except Exception as ex:
        motivo = f"catalogo CDSE non interrogabile ({type(ex).__name__}: {str(ex)[:150]})"
    return {"anno": ripiego, "origine": "ripiego", "dettaglio": f"{motivo}: ripiego all'anno precedente a quello corrente ({ripiego})"}


def registra_stato_verde(zones, st):
    """Registra nelle zone (zones.attrs['copertura_arborea_stato']) lo stato della copertura arborea (anno usato, origine dell'anno), per la provenienza del report. Ritorna zones."""
    if isinstance(st, dict) and st.get("stato"):
        zones.attrs["copertura_arborea_stato"] = dict(st)
    return zones


# ---------------------------------------------------------------- orchestrazione
def fetch_all(point=None, zones=None, buffer_km=1.0, region=None, census_sources=None, census_cols=None,
              cache_dir="/content/dati_aperti", use_osm=True, use_cdse=True, tcd_year="auto", tcd_collection=TCD_COLLECTION,
              impervious=None, impervious_cdse=None, comune_total=None, token=None, session=None, margin_km=None, tcd_anni_ripiego=2, quota=None):
    """Recupera tutti gli strati possibili per un punto (lat, lon) o per zone gia definite.
    tcd_year: "auto" (predefinito) = ultimo anno disponibile della collezione TCD sulle zone (catalogo CDSE; ripiego dichiarato all'anno precedente), oppure un anno intero (>= 2018).
    impervious: percorso di un GeoTIFF (opzionale); impervious_cdse: (collezione, banda, anno) BYOC se noto.
    Ritorna dict(zones, location, census, enrich_kwargs, status): passare a edh_open_data.enrich_zones_open(zones, census, **enrich_kwargs)."""
    status, kw = {}, {"use_osm": bool(use_osm)}
    if zones is None:
        if point is None:
            raise ValueError("Indicare point=(lat, lon) oppure zones")
        import edh_pipeline as P
        zones = P.prepare_zones((float(point[0]), float(point[1])), buffer_km=buffer_km)
    if point is None:
        c = zones.to_crs(4326).geometry.union_all().centroid if hasattr(zones.geometry, "union_all") else zones.to_crs(4326).unary_union.centroid
        point = (c.y, c.x)

    loc = None
    if region is None and census_sources:
        try:
            loc = locate_point(point[0], point[1], session=session)
            region = loc["regione"]
            status["localizzazione"] = {"stato": "ok", "dettaglio": f"{loc['comune']} ({region})", "fonte": "OpenStreetMap"}
        except Exception as ex:
            status["localizzazione"] = {"stato": "errore", "dettaglio": str(ex)}
    elif region is not None:
        status["localizzazione"] = {"stato": "ok", "dettaglio": f"regione indicata: {region}"}

    census = None
    if not census_sources or not census_cols:
        status["censimento"] = {"stato": "non configurato", "dettaglio": "servono census_sources e census_cols"}
    elif region is None:
        status["censimento"] = {"stato": "non disponibile", "dettaglio": "regione sconosciuta: passare region=..."}
    else:
        try:
            census = load_census(zones, region, census_sources, census_cols, cache_dir=cache_dir)
            status["censimento"] = {"stato": "ok", "dettaglio": verify_census(census, comune_total), "fonte": "ISTAT sezioni di censimento"}
        except Exception as ex:
            status["censimento"] = {"stato": "errore", "dettaglio": f"{type(ex).__name__}: {ex}"}

    tok = token
    def _token():
        nonlocal tok
        if tok is None:
            tok = cdse_token(session=session)
        return tok

    if use_cdse:
        anno_usato = anno_rich = origine = dett_anno = None
        try:
            if isinstance(tcd_year, str) and tcd_year.strip().lower() == "auto":
                ua = ultimo_anno_collezione(zones, tcd_collection, _token(), session=session, margin_km=margin_km)
                anno_rich, origine, dett_anno = ua["anno"], ua["origine"], ua["dettaglio"]
            else:
                anno_rich, origine = int(tcd_year), "utente"
            anno_usato = anno_rich
            while True:
                try:
                    da, crs = fetch_cdse_raster(zones, tcd_collection, TCD_BAND, anno_usato, _token(), margin_km=margin_km,
                                                session=session, cache_dir=cache_dir, quota=quota)
                    break
                except RuntimeError as ex:
                    # anno non ancora pubblicato o senza pixel validi: ripiego dichiarato sull'anno precedente (al massimo tcd_anni_ripiego anni indietro)
                    if "Nessun pixel valido" in str(ex) and anno_usato - 1 >= TCD_ANNO_MIN and anno_rich - (anno_usato - 1) <= tcd_anni_ripiego:
                        anno_usato -= 1
                        continue
                    raise
            kw.update(tree_cover=da, raster_crs=crs)
            status["verde"] = {"stato": "ok", "fonte": da.attrs.get("fonte"), "anno": anno_usato, "anno_richiesto": anno_rich, "anno_origine": origine}
            det = []
            if dett_anno:
                det.append(dett_anno)
            if anno_usato != anno_rich:
                det.append(f"anno {anno_rich} senza pixel validi: usato il {anno_usato}")
            if det:
                status["verde"]["dettaglio"] = "; ".join(det)
        except Exception as ex:
            status["verde"] = {"stato": "errore", "dettaglio": f"{type(ex).__name__}: {ex}"}
            if anno_rich is not None:
                status["verde"].update(anno_richiesto=anno_rich, anno_origine=origine)
    else:
        status["verde"] = {"stato": "non richiesto"}

    if impervious is not None:
        kw["impervious"] = impervious
        status["impermeabilizzazione"] = {"stato": "ok", "fonte": f"file indicato: {impervious}"}
    elif impervious_cdse is not None and use_cdse:
        try:
            coll, band, year = impervious_cdse
            da, crs = fetch_cdse_raster(zones, coll, band, year, _token(), margin_km=margin_km, session=session, cache_dir=cache_dir)
            kw["impervious"] = da
            kw.setdefault("raster_crs", crs)
            status["impermeabilizzazione"] = {"stato": "ok", "fonte": da.attrs.get("fonte"), "anno": year}
        except Exception as ex:
            status["impermeabilizzazione"] = {"stato": "errore", "dettaglio": f"{type(ex).__name__}: {ex}"}
    else:
        status["impermeabilizzazione"] = {"stato": "non disponibile",
                                          "dettaglio": "indicare impervious=<GeoTIFF HRL Imperviousness> (download con login da CLMS/WEkEO) o impervious_cdse"}
    status["funzioni_sensibili"] = {"stato": "ok" if use_osm else "non richiesto", "fonte": "OpenStreetMap (Overpass), ripiego da dichiarare"}
    if census is None:
        warnings.warn("Censimento non caricato: enrich_zones_open richiede comunque una tabella demografica (passare un GeoDataFrame)")
    return {"zones": zones, "location": loc, "census": census, "enrich_kwargs": kw, "status": status}
