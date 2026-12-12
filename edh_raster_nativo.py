# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Raster alla risoluzione nativa da sovrapporre in trasparenza alle mappe interattive (7b, 7c).

Per ogni strato raster gia in memoria (quota e pendenza TINITALY 10 m, copertura erbacea e corpi idrici 10 m, e, se disponibili, NDVI 10 m, LST Landsat 30 m,
LST Sentinel-3 1 km e le loro anomalie) costruisce:
- il ritaglio sull'area d'indagine (riquadro delle zone piu un margine in metri), mai l'intero raster;
- un PNG a tavolozza (256 colori, indice 0 trasparente) alla risoluzione nativa, con la stessa scala e la stessa tavolozza della legenda;
- una griglia di valori (uint16 in base64) per leggere il valore del pixel al clic: la stessa del PNG se l'area e piccola, altrimenti la media di blocchi;
- i limiti di dimensione: se l'insieme supera il bilancio in byte, i raster piu grandi sono sottocampionati (media a blocchi) e la dichiarazione e in `avvisi`.

Nessun download: lavora solo su DataArray 2D (dims y, x) con il loro CRS, gli stessi di STRATI_MAPPA (sezioni 5b2 e 5f).
I valori per zona restano nei livelli a poligoni della mappa (edh_gridmap) e nel popup al clic (chiave `zone_key`).
"""
import base64
import io

import numpy as np

# chiave in STRATI_MAPPA -> definizione (etichetta, unita, tavolozza matplotlib, (lo, hi) con None = percentili 2 e 98, intervallo valido, decimali, chiave del valore per zona, fonte)
STRATI = {
    "ndvi": ("NDVI estivo (Sentinel-2)", "", "YlGn", (0.0, 0.9), (-1.0, 1.0), 2, "sat_ndvi_estivo", "Copernicus Sentinel-2 L2A (ESA)"),
    "albedo": ("Albedo (Sentinel-2)", "", "YlOrBr", (None, None), (0.0, 1.0), 3, "albedo_s2", "Copernicus Sentinel-2 L2A (ESA), albedo a banda larga con i coefficienti di Bonafoni e Sekertekin 2020"),
    "f_costruito": ("Quota costruita (emissività)", "%", "Greys", (0.0, 100.0), (0.0, 100.0), 0, "f_imp_pct", "Quota costruita per pixel Landsat di 30 m da 10 m, dalla prima fonte della catena EMISSIVITA_COSTRUITO che copre le zone: Copernicus HRL Imperviousness Density 2024, consumo di suolo ISPRA 2024 (consumo permanente) o ESA WorldCover 2021 (CC BY 4.0); fonte e anno usati nel manifest"),
    "lst_giorno": ("Temperatura superficiale diurna (Landsat 8-9)", "°C", "YlOrRd", (None, None), (-40.0, 90.0), 1, "sat_lst_giorno_c", "Landsat 8-9 Collection 2 (USGS/NASA)"),
    "lst_notte": ("Temperatura superficiale notturna (Sentinel-3 SLSTR)", "°C", "YlOrRd", (None, None), (-40.0, 70.0), 1, "sat_lst_notte_c", "Copernicus Sentinel-3 SLSTR L2 LST (ESA/EUMETSAT)"),
    "lst_giorno_anomalia": ("Anomalia della temperatura superficiale diurna", "K", "RdBu_r", ("simm", None), None, 2, "sat_suhi_giorno_k", "Landsat 8-9 Collection 2 (USGS/NASA)"),
    "lst_notte_anomalia": ("Anomalia della temperatura superficiale notturna", "K", "RdBu_r", ("simm", None), None, 2, "sat_suhi_notte_k", "Copernicus Sentinel-3 SLSTR L2 LST (ESA/EUMETSAT)"),
    "quota": ("Quota del terreno (TINITALY 1.1)", "m", "terrain", (None, None), (-500.0, 9000.0), 1, "quota_media_m", "TINITALY 1.1 (INGV), CC BY 4.0"),
    "pendenza": ("Pendenza del terreno", "°", "YlOrBr", (0.0, None), (0.0, 90.0), 1, "pendenza_media_deg", "TINITALY 1.1 (INGV), CC BY 4.0"),
    "erba": ("Copertura erbacea (Copernicus HER)", "%", "YlGn", (0.0, 100.0), (0.0, 100.0), 0, "erba_pct", "Copernicus Herbaceous Cover 10 m"),
    "acqua": ("Corpi idrici (Copernicus HRWL)", "%", "Blues", (0.0, 100.0), (0.0, 100.0), 0, "acqua_pct", "Copernicus High Resolution Water Layer 10 m"),
}
ORDINE = tuple(STRATI)
ANOMALIE = {"lst_giorno_anomalia": "lst_giorno", "lst_notte_anomalia": "lst_notte"}   # anomalia = pixel meno media dei pixel dentro le zone
MARGINE_M = 200.0              # margine attorno al riquadro delle zone (m)
BILANCIO_MB = 10.0             # byte massimi (PNG + griglie in base64) dell'insieme dei raster; il resto del limite di 25 MB e per la mappa
GRIGLIA_MAX_PX = 250_000       # pixel massimi della griglia dei valori al clic per strato (500 x 500)
PX_MAX_STRATO = 4_000_000      # pixel massimi di un PNG anche con bilancio ampio
PX_MIN_STRATO = 40_000         # sotto questo numero di pixel non si sottocampiona per il bilancio
NODATA16 = 65535
M_PER_GRADO = 111_320.0


def risoluzione_nativa_m(da, crs):
    """Passo del raster in metri (media dei passi in x e y; per CRS geografici converte i gradi alla latitudine centrale)."""
    from pyproj import CRS
    x, y = np.asarray(da["x"].values, float), np.asarray(da["y"].values, float)
    dx = abs(x[1] - x[0]) if len(x) > 1 else 1.0
    dy = abs(y[1] - y[0]) if len(y) > 1 else 1.0
    if CRS.from_user_input(crs).is_geographic:
        lat = float(np.mean(y))
        return float(0.5 * (dx * M_PER_GRADO * max(np.cos(np.radians(lat)), 0.05) + dy * M_PER_GRADO))
    return float(0.5 * (dx + dy))


def riquadro_area(zones, margine_m=MARGINE_M):
    """(west, south, east, north) in gradi: riquadro delle zone piu il margine in metri."""
    w, s, e, n = (float(v) for v in zones.to_crs(4326).total_bounds)
    lat = 0.5 * (s + n)
    dlat = margine_m / M_PER_GRADO
    dlon = margine_m / (M_PER_GRADO * max(np.cos(np.radians(lat)), 0.05))
    return w - dlon, s - dlat, e + dlon, n + dlat


def _blocchi(v, k):
    """Media a blocchi k x k ignorando i NaN (blocchi senza dati = NaN). Ritorna anche il numero di righe e colonne usate."""
    h, w = (v.shape[0] // k) * k, (v.shape[1] // k) * k
    r = v[:h, :w].reshape(h // k, k, w // k, k)
    ok = np.isfinite(r)
    s = np.where(ok, r, 0.0).sum(axis=(1, 3))
    c = ok.sum(axis=(1, 3))
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(c > 0, s / c, np.nan), h, w


def _etichetta_numero(x, dec):
    return f"{x:.{dec}f}".replace(".", ",")


def campiona(da, crs, bbox, passo_m=None, valid_range=None):
    """Ritaglia `da` (2D, dims y, x, coordinate regolari nel CRS `crs`) sul riquadro lon/lat `bbox` e lo porta su una griglia lon/lat regolare con il vicino piu prossimo.
    passo_m: passo di arrivo in metri (predefinito: nativo). Se e almeno doppio del nativo si fa prima la media a blocchi (meno aliasing).
    Ritorna (valori float HxW con NaN, (w, s, e, n) effettivo, passo_m usato, passo nativo m)."""
    from pyproj import Transformer
    x, y = np.asarray(da["x"].values, float), np.asarray(da["y"].values, float)
    v = np.asarray(da.values, float)
    if v.ndim != 2 or v.shape != (len(y), len(x)):
        raise ValueError("Raster 2D con coordinate x, y coerenti richiesto")
    if valid_range is not None:
        v = np.where((v >= valid_range[0]) & (v <= valid_range[1]), v, np.nan)
    nat = risoluzione_nativa_m(da, crs)
    passo = float(passo_m) if passo_m else nat
    passo = max(passo, 1e-6)
    w, s, e, n = bbox
    lat0 = 0.5 * (s + n)
    coslat = max(np.cos(np.radians(lat0)), 0.05)
    nx = max(1, int(np.ceil((e - w) * M_PER_GRADO * coslat / passo)))
    ny = max(1, int(np.ceil((n - s) * M_PER_GRADO / passo)))
    t_inv = Transformer.from_crs(4326, crs, always_xy=True)
    lon = w + (np.arange(nx) + 0.5) * (e - w) / nx
    lat = n - (np.arange(ny) + 0.5) * (n - s) / ny
    LON, LAT = np.meshgrid(lon, lat)
    X, Y = t_inv.transform(LON, LAT)
    X, Y = np.asarray(X), np.asarray(Y)
    dx = (x[1] - x[0]) if len(x) > 1 else 1.0
    dy = (y[1] - y[0]) if len(y) > 1 else 1.0
    i = np.rint((X - x[0]) / dx).astype(np.int64)
    j = np.rint((Y - y[0]) / dy).astype(np.int64)
    ok = (i >= 0) & (i < len(x)) & (j >= 0) & (j < len(y)) & np.isfinite(X) & np.isfinite(Y)
    k = int(passo // nat) if passo >= 2 * nat else 1
    if k > 1 and ok.any():
        i0, i1, j0, j1 = int(i[ok].min()), int(i[ok].max()) + 1, int(j[ok].min()), int(j[ok].max()) + 1
        blocco, _, _ = _blocchi(v[j0:j1, i0:i1], k)   # i blocchi partono dal pixel (j0, i0): l'indice del blocco e (j - j0) // k
        ii = np.clip((i - i0) // k, 0, blocco.shape[1] - 1)
        jj = np.clip((j - j0) // k, 0, blocco.shape[0] - 1)
        out = np.full((ny, nx), np.nan)
        out[ok] = blocco[jj[ok], ii[ok]]
    else:
        out = np.full((ny, nx), np.nan)
        out[ok] = v[j[ok], i[ok]]
    return out, (w, s, e, n), passo, nat


def _tavolozza(cmap, n=255):
    import matplotlib
    c = matplotlib.colormaps[cmap](np.linspace(0, 1, n))[:, :3]
    return (c * 255).round().astype(np.uint8)


def png_palette(valori, lo, hi, cmap):
    """PNG a tavolozza (indice 0 = trasparente, 1..255 = scala lo-hi con la tavolozza cmap) come bytes."""
    from PIL import Image
    v = np.asarray(valori, float)
    ok = np.isfinite(v)
    idx = np.zeros(v.shape, dtype=np.uint8)
    t = np.clip((v[ok] - lo) / (hi - lo if hi > lo else 1.0), 0, 1)
    idx[ok] = (1 + np.rint(t * 254)).astype(np.uint8)
    im = Image.fromarray(idx, "P")
    pal = np.zeros((256, 3), dtype=np.uint8)
    pal[1:] = _tavolozza(cmap, 255)
    im.putpalette(pal.ravel().tolist())
    buf = io.BytesIO()
    im.save(buf, format="PNG", optimize=True, transparency=0)
    return buf.getvalue()


def griglia_valori(valori, max_px=GRIGLIA_MAX_PX):
    """Griglia per il valore al clic: dict(w, h, v0, v1, b64, k) con uint16 little-endian (65535 = n.d.). Se i pixel superano max_px, media a blocchi k x k."""
    v = np.asarray(valori, float)
    k = 1
    if v.size > max_px:
        k = int(np.ceil(np.sqrt(v.size / max_px)))
        v, _, _ = _blocchi(v, k)
    ok = np.isfinite(v)
    if ok.any():
        v0, v1 = float(v[ok].min()), float(v[ok].max())
    else:
        v0, v1 = 0.0, 1.0
    if v1 <= v0:
        v1 = v0 + 1e-9
    q = np.full(v.shape, NODATA16, dtype="<u2")
    q[ok] = np.rint((v[ok] - v0) / (v1 - v0) * (NODATA16 - 1)).astype("<u2")
    return {"w": int(v.shape[1]), "h": int(v.shape[0]), "v0": v0, "v1": v1, "k": k, "b64": base64.b64encode(q.tobytes()).decode("ascii")}


def _scala(valori, lo, hi):
    """Estremi della scala: None = percentili 2 e 98 dei valori; 'simm' = simmetrica attorno a zero sul massimo assoluto."""
    f = np.asarray(valori, float)
    f = f[np.isfinite(f)]
    if lo == "simm":
        m = float(np.percentile(np.abs(f), 98)) if f.size else 1.0
        m = max(m, 1e-9)
        return -m, m
    if lo is None:
        lo = float(np.percentile(f, 2)) if f.size else 0.0
    if hi is None:
        hi = float(np.percentile(f, 98)) if f.size else 1.0
    if hi <= lo:
        hi = lo + 1.0
    return float(lo), float(hi)


def media_nelle_zone(da, zones, crs):
    """Media dei pixel validi dentro le zone (per l'anomalia); NaN se non ci sono."""
    import edh_erba_acqua as EA
    lab = EA.etichette_zone(da, zones, crs)
    v = np.asarray(da.values, float)
    m = (lab > 0) & np.isfinite(v)
    return float(v[m].mean()) if m.any() else float("nan")


def strato(chiave, da, crs, bbox, zones=None, passo_m=None, dec=None):
    """Costruisce lo strato `chiave` (vedi STRATI) da un DataArray 2D. dict pronto per edh_gridmap (raster_layers)."""
    nome, un, cmap, (lo, hi), vr, dd, zkey, fonte = STRATI[chiave]
    if chiave in ANOMALIE:
        if zones is None:
            raise ValueError("Per l'anomalia servono le zone (media dei pixel dentro le zone)")
        base = np.asarray(da.values, float)
        mz = media_nelle_zone(da, zones, crs)
        if not np.isfinite(mz):
            raise ValueError("Nessun pixel valido dentro le zone: anomalia non calcolabile")
        da = da.copy(data=base - mz)
    v, b, passo, nat = campiona(da, crs, bbox, passo_m=passo_m, valid_range=vr)
    if not np.isfinite(v).any():
        raise ValueError("Nessun pixel valido nel riquadro dell'area")
    lo2, hi2 = _scala(v, lo, hi)
    png = png_palette(v, lo2, hi2, cmap)
    gr = griglia_valori(v)
    w, s, e, n = b
    return {"key": chiave, "label": nome, "unit": un, "lo": lo2, "hi": hi2, "nd": dd if dec is None else dec,
            "pal": [_hex(c) for c in _tavolozza(cmap, 9)], "png": "data:image/png;base64," + base64.b64encode(png).decode("ascii"),
            "bounds": [[s, w], [n, e]], "grid": gr, "zone_key": zkey, "fonte": fonte,
            "pixel": [int(v.shape[1]), int(v.shape[0])], "res_nativa_m": nat, "res_mostrata_m": passo,
            "sottocampionato": bool(passo > nat * 1.05), "byte": len(png) * 4 // 3 + len(gr["b64"])}


def _hex(c):
    return "#%02x%02x%02x" % tuple(int(x) for x in c)


def costruisci(strati, zones, margine_m=MARGINE_M, bilancio_mb=BILANCIO_MB, extra=None):
    """Strati raster per la mappa a partire da STRATI_MAPPA (chiavi quota, pendenza, erba, acqua; `extra`: dict chiave -> (DataArray, crs) per ndvi, albedo, f_costruito, lst_giorno, lst_notte).
    Le anomalie LST sono derivate se c'e il raster LST. Ritorna dict(layers, avvisi, riquadro, byte, bilancio_byte): `avvisi` dichiara ogni sottocampionamento e ogni strato non costruito.
    Il bilancio e in byte (PNG + griglie base64): se lo si supera, il raster con piu pixel e portato a un passo piu largo (media a blocchi), fino a PX_MIN_STRATO pixel."""
    fonti = {}
    for k in ("quota", "pendenza", "erba", "acqua"):
        s = (strati or {}).get(k)
        if s is not None:
            fonti[k] = s
    for k, s in (extra or {}).items():
        if s is not None and k in STRATI:
            fonti[k] = s
    for a, b in ANOMALIE.items():
        if b in fonti and a not in fonti:
            fonti[a] = fonti[b]
    bbox = riquadro_area(zones, margine_m)
    avvisi, res, passi = [], {}, {}
    for k in ORDINE:
        if k not in fonti:
            continue
        da, crs = fonti[k]
        try:
            res[k] = strato(k, da, crs, bbox, zones=zones)
            passi[k] = (da, crs)
        except Exception as ex:   # uno strato non preparato non ferma gli altri
            avvisi.append(f"{STRATI[k][0]}: non costruito ({type(ex).__name__}: {ex})")
    limite = float(bilancio_mb) * 1e6
    for _ in range(12):
        tot = sum(r["byte"] for r in res.values())
        if tot <= limite:
            break
        cand = [k for k, r in res.items() if r["pixel"][0] * r["pixel"][1] > PX_MIN_STRATO]
        if not cand:
            break
        k = max(cand, key=lambda q: res[q]["byte"])
        r = res[k]
        npx = r["pixel"][0] * r["pixel"][1]
        nuovi = max(PX_MIN_STRATO, int(npx * 0.6))
        passo = r["res_mostrata_m"] * np.sqrt(npx / nuovi)
        da, crs = passi[k]
        res[k] = strato(k, da, crs, bbox, zones=zones, passo_m=passo)
    tot = sum(r["byte"] for r in res.values())
    for r in res.values():
        if r["sottocampionato"]:
            avvisi.append(f"{r['label']}: sottocampionato da {_etichetta_numero(r['res_nativa_m'], 0)} m a {_etichetta_numero(r['res_mostrata_m'], 0)} m (media a blocchi) per restare nel bilancio di "
                          f"{_etichetta_numero(bilancio_mb, 1)} MB della pagina; il valore per zona non cambia")
    if tot > limite:
        avvisi.append(f"i raster occupano {_etichetta_numero(tot / 1e6, 1)} MB, oltre il bilancio di {_etichetta_numero(bilancio_mb, 1)} MB anche al passo piu largo: ridurre l'area o il margine")
    return {"layers": [res[k] for k in ORDINE if k in res], "avvisi": avvisi, "riquadro": bbox, "byte": tot, "bilancio_byte": limite}


def sintesi(ris):
    """Righe di testo per il notebook: strato, pixel, passo nativo e mostrato, dimensione."""
    righe = []
    for r in ris["layers"]:
        righe.append(f"{r['label']}: {r['pixel'][0]} x {r['pixel'][1]} pixel, nativo {_etichetta_numero(r['res_nativa_m'], 0)} m, mostrato {_etichetta_numero(r['res_mostrata_m'], 0)} m, "
                     f"{_etichetta_numero(r['byte'] / 1e6, 2)} MB")
    return righe

