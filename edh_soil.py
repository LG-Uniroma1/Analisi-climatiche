# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Consumo di suolo 2024 (mappa SNPA/ISPRA) per zona, dal servizio ArcGIS di Arpa Piemonte, usato anche come indicatore di impermeabilizzazione.

Fonte verificata dall'utente il 28/11/2026: https://webgis.arpa.piemonte.it/server/rest/services/suolo/Consumo_Suolo_Italia_2024/MapServer
(layer 1 'Suolo consumato 2024', raster in EPSG:32632, ritaglio massimo 4096 x 4096 pixel per richiesta). Il servizio pubblica immagini, non tabelle:
le classi si leggono dal colore del pixel, secondo la legenda del servizio:
  (245,122,122) consumo suolo permanente | (255,190,232) consumo permanente viabilita | (255,211,127) consumo reversibile
  (200,245,232) corpi idrici artificiali, (211,227,242) rotonde e svincoli, (211,237,190) serre non pavimentate (tutti NON consumati)
  trasparente: suolo non consumato (ma anche fuori dall'Italia: il servizio non distingue le due cose).
Limiti da dichiarare: il consumo di suolo permanente e una proxy della sigillatura (non e la percentuale di Copernicus HRL Imperviousness),
la risoluzione nativa (10 m) non e verificata, il servizio e di un'agenzia regionale (stabilita non garantita), e nessun dato fuori dall'Italia.
"""
import io
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import shapely

import edh_margini as MG

SERVICE = "https://webgis.arpa.piemonte.it/server/rest/services/suolo/Consumo_Suolo_Italia_2024/MapServer"
LAYER = 1
SERVICE_CRS = 32632
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; analisi-climatiche/1.0)"}
MAX_TILE_PX = 4000
CODES = {0: "non_consumato", 1: "permanente", 2: "permanente_viabilita", 3: "reversibile",
         4: "non_consumato_idrici_artificiali", 5: "non_consumato_rotonde_svincoli", 6: "non_consumato_serre", 255: "colore_sconosciuto"}
COLORS = {(245, 122, 122): 1, (255, 190, 232): 2, (255, 211, 127): 3, (200, 245, 232): 4, (211, 227, 242): 5, (211, 237, 190): 6}


def classify_rgba(rgba):
    """Array RGBA (H, W, 4) -> codici classe uint8 (0 = trasparente/non consumato, 255 = colore non in legenda)."""
    rgba = np.asarray(rgba)
    out = np.full(rgba.shape[:2], 255, dtype=np.uint8)
    out[rgba[..., 3] == 0] = 0
    opaque = rgba[..., 3] > 0
    for rgb, code in COLORS.items():
        out[opaque & (rgba[..., 0] == rgb[0]) & (rgba[..., 1] == rgb[1]) & (rgba[..., 2] == rgb[2])] = code
    return out


def _export(bbox, w, h, session=None, retries=3, pause=2.0, timeout=120):
    import requests
    from PIL import Image
    s = session or requests
    params = {"f": "image", "bbox": ",".join(f"{v:.3f}" for v in bbox), "bboxSR": SERVICE_CRS, "imageSR": SERVICE_CRS,
              "size": f"{w},{h}", "format": "png32", "transparent": "true", "layers": f"show:{LAYER}"}
    last = None
    for attempt in range(retries):
        try:
            r = s.get(f"{SERVICE}/export", params=params, headers=HEADERS, timeout=timeout)
        except Exception as ex:
            last = str(ex)
        else:
            if r.status_code == 200:
                try:
                    return np.array(Image.open(io.BytesIO(r.content)).convert("RGBA"))
                except Exception:
                    last = f"risposta non immagine: {r.content[:200]!r}"
                    break
            else:
                last = f"HTTP {r.status_code}"
                if r.status_code not in (429, 500, 502, 503, 504):
                    break
        time.sleep(pause * (attempt + 1))
    raise RuntimeError(f"Servizio consumo di suolo non raggiungibile o risposta non valida ({last})")


def fetch_soil_codes(zones, res=10.0, margin_km=None, session=None, cache_dir=None, max_total_px=100_000_000, max_tile_px=MAX_TILE_PX, **kw):
    """Codici di classe del consumo di suolo sul rettangolo delle zone. Ritorna dict(codes (H,W), x0, y_top, res, crs)."""
    z = zones.to_crs(SERVICE_CRS)
    margin_m = MG.metri(margin_km)   # None: MARGINE_RICERCA_KM
    minx, miny, maxx, maxy = z.total_bounds
    x0, y0 = np.floor((minx - margin_m) / res) * res, np.floor((miny - margin_m) / res) * res
    W, H = int(np.ceil((maxx + margin_m - x0) / res)), int(np.ceil((maxy + margin_m - y0) / res))
    if W * H > max_total_px:
        raise ValueError(f"{W * H / 1e6:.0f} milioni di pixel richiesti (max {max_total_px / 1e6:.0f}): ridurre l'area")
    y_top = y0 + H * res
    cache = None
    if cache_dir is not None:
        cache = Path(cache_dir) / "consumo_suolo" / f"cs2024_{int(x0)}_{int(y0)}_{W}_{H}_{res:g}.npz"
        if cache.exists():
            d = np.load(cache)
            return {"codes": d["codes"], "x0": float(x0), "y_top": float(y_top), "res": res, "crs": SERVICE_CRS}
    codes = np.zeros((H, W), dtype=np.uint8)
    for j0 in range(0, H, max_tile_px):
        for i0 in range(0, W, max_tile_px):
            w, h = min(max_tile_px, W - i0), min(max_tile_px, H - j0)
            tx0, ty1 = x0 + i0 * res, y_top - j0 * res
            img = _export((tx0, ty1 - h * res, tx0 + w * res, ty1), w, h, session, **kw)
            if img.shape[:2] != (h, w):
                raise RuntimeError(f"Riquadro di forma {img.shape[:2]} invece di {(h, w)}")
            codes[j0:j0 + h, i0:i0 + w] = classify_rgba(img)
    unknown = float((codes == 255).mean())
    if unknown > 0.005:
        warnings.warn(f"{unknown:.1%} dei pixel ha un colore non presente nella legenda: legenda del servizio cambiata?")
    if cache is not None:
        cache.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(cache, codes=codes)
    return {"codes": codes, "x0": float(x0), "y_top": float(y_top), "res": res, "crs": SERVICE_CRS}


def zonal_soil(zones, soil, id_col="zone_id", chunk_px=2_000_000):
    """Quote (%) di pixel per classe dentro ciascuna zona (centro del pixel dentro il poligono)."""
    codes, x0, y_top, res = soil["codes"], soil["x0"], soil["y_top"], soil["res"]
    H, W = codes.shape
    z = zones.to_crs(soil["crs"]).reset_index(drop=True)
    ids = zones[id_col].tolist() if id_col in zones.columns else list(range(len(zones)))
    rows = []
    for zid, geom in zip(ids, z.geometry):
        c0, c1 = max(0, int(np.floor((geom.bounds[0] - x0) / res))), min(W, int(np.ceil((geom.bounds[2] - x0) / res)))
        r0, r1 = max(0, int(np.floor((y_top - geom.bounds[3]) / res))), min(H, int(np.ceil((y_top - geom.bounds[1]) / res)))
        counts = np.zeros(256, dtype=np.int64)
        if c1 > c0 and r1 > r0:
            xs = x0 + (np.arange(c0, c1) + 0.5) * res
            step = max(1, chunk_px // max(1, c1 - c0))
            for r in range(r0, r1, step):
                rr = np.arange(r, min(r + step, r1))
                ys = y_top - (rr + 0.5) * res
                X, Y = np.meshgrid(xs, ys)
                m = shapely.contains_xy(geom, X, Y)
                counts += np.bincount(codes[r:rr[-1] + 1, c0:c1][m], minlength=256)
        n = int(counts.sum())
        if n == 0:
            warnings.warn(f"Zona {zid}: nessun pixel di consumo di suolo al suo interno (zona piu piccola di un pixel o fuori area)")
            rows.append({id_col: zid, "pixel": 0, "consumo_permanente_pct": np.nan, "consumo_viabilita_pct": np.nan,
                         "consumo_reversibile_pct": np.nan, "consumo_totale_pct": np.nan})
            continue
        pct = lambda *cl: 100.0 * float(sum(counts[c] for c in cl)) / n
        rows.append({id_col: zid, "pixel": n, "consumo_permanente_pct": pct(1, 2), "consumo_viabilita_pct": pct(2),
                     "consumo_reversibile_pct": pct(3), "consumo_totale_pct": pct(1, 2, 3)})
    df = pd.DataFrame(rows)
    df.attrs["fonte"] = "Consumo di suolo 2024 (SNPA/ISPRA), servizio Arpa Piemonte; classi dal colore del pixel"
    return df


def fetch_soil(zones, **kw):
    """Recupero + statistiche per zona. Non solleva eccezioni: ritorna dict(table, soil, status)."""
    try:
        soil = fetch_soil_codes(zones, **kw)
        table = zonal_soil(zones, soil)
        return {"table": table, "soil": soil,
                "status": {"stato": "ok", "fonte": table.attrs["fonte"],
                           "dettaglio": {"zone": int(len(table)), "pixel_totali": int(table["pixel"].sum())}}}
    except Exception as ex:
        return {"table": None, "soil": None, "status": {"stato": "errore", "dettaglio": f"{type(ex).__name__}: {ex}"}}


def attach_to_table(tbl, soil_table, id_col="zone_id", use_as_impervious=True):
    """Aggiunge le colonne del consumo di suolo alla tabella zone. Con use_as_impervious=True crea 'impermeabilizzazione_pct'
    dal consumo permanente solo se la colonna manca (proxy, da dichiarare); non sovrascrive un valore gia presente."""
    cols = [id_col, "consumo_permanente_pct", "consumo_viabilita_pct", "consumo_reversibile_pct", "consumo_totale_pct"]
    out = tbl.merge(soil_table[cols], on=id_col, how="left", suffixes=("", "_cs"))
    if use_as_impervious and "impermeabilizzazione_pct" not in out.columns:
        out["impermeabilizzazione_pct"] = out["consumo_permanente_pct"]
        out.attrs["impermeabilizzazione_fonte"] = "proxy: consumo di suolo permanente 2024 (SNPA/ISPRA), non HRL Imperviousness"
    out.attrs.update({k: v for k, v in tbl.attrs.items() if k not in out.attrs})
    return out
