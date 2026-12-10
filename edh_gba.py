# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Altezze degli edifici da GlobalBuildingAtlas (GBA.Height, TUM) per edh_shadow, scaricando solo i riquadri che servono.

Cosa fa: GBA.Height e pubblicato su mediaTUM (doi:10.14459/2025mp1782307) come raster GeoTIFF a 3 m dentro file ZIP di 5x5 gradi, per esempio Height/europe/e010_n45_e015_n40.zip;
secondo un resoconto di terzi (blog di M. Litwintschik, 2025, non verificato qui) uno ZIP puo pesare decine di GB e contenere centinaia di GeoTIFF da 0,2x0,2 gradi (circa 250 MB l'uno,
nome 'lonmin_latmax_lonmax_latmin_sr_ss.tif'). Questo modulo apre lo ZIP remoto con richieste HTTP a intervalli (si legge solo l'elenco dei file e i riquadri che intersecano le zone),
estrae quei GeoTIFF, li unisce in un unico raster ritagliato sulle zone (con margine) e restituisce il percorso da passare a edh_shadow.compute_shade(height_raster=...).
Non usa il servizio WFS del visualizzatore TUM: il progetto ne vieta l'uso per interrogazioni automatiche e prelievi massivi (README di zhu-xlab/GlobalBuildingAtlas).
Licenza: CC BY-NC 4.0 (uso non commerciale) e termini d'uso del dataset (https://tubvsig-so2sat-vm1.srv.mwn.de/terms_of_use.html): da verificare per l'uso previsto; citazione: Zhu et al., ESSD 17, 6647-6668 (2025).
Cosa NON fa: non e stato provato sul server TUM reale (i test usano uno ZIP e un server simulati): indirizzi, credenziali pubbliche, supporto delle richieste a intervalli, nomi delle cartelle per continente e formato dei raster
vanno verificati alla prima esecuzione; se nessun indirizzo risponde la funzione solleva RuntimeError con i tentativi fatti (alternativa: scaricare a mano un GeoTIFF e passarlo a compute_shade).
Non copre aree fuori dal continente indicato; le altezze sono stime da satellite con errori anche di piani interi. Richiede rasterio per l'unione e il ritaglio.
"""
import hashlib
import io
import math
import re
import shutil
import zipfile
from collections import OrderedDict
from pathlib import Path

import edh_cache_servizi as CS

SHARE = "m1782307"
URL_SHARE = "https://dataserv.ub.tum.de/s/{share}/download?path=%2FHeight%2F{continent}&files={tile}.zip"
URL_WEBDAV = "https://dataserv.ub.tum.de/public.php/dav/files/{share}/Height/{continent}/{tile}.zip"
GBA_HEIGHT_INFO = dict(
    fonte="GlobalBuildingAtlas GBA.Height (TUM, mediaTUM doi:10.14459/2025mp1782307), raster 3 m",
    licenza="CC BY-NC 4.0 (GBA.Height): uso non commerciale; verificare i termini d'uso del dataset",
    note="altezze stimate da immagini satellitari con modello di apprendimento automatico: errori possibili anche di piani interi",
)
_MEMBER = re.compile(r"(?:^|/)(-?\d+(?:\.\d+)?)_(-?\d+(?:\.\d+)?)_(-?\d+(?:\.\d+)?)_(-?\d+(?:\.\d+)?)_sr_ss\.tif$", re.I)


# ---------------------------------------------------------------- nomi dei riquadri
def _lon(v):
    return f"{'e' if v >= 0 else 'w'}{abs(int(v)):03d}"


def _lat(v):
    return f"{'n' if v >= 0 else 's'}{abs(int(v)):02d}"


def tile_name(lon_min, lat_max):
    """Nome del riquadro 5x5 gradi: 'e010_n45_e015_n40' per lon_min=10, lat_max=45."""
    return f"{_lon(lon_min)}_{_lat(lat_max)}_{_lon(lon_min + 5)}_{_lat(lat_max - 5)}"


def tiles_for_bbox(west, south, east, north):
    """Nomi dei riquadri 5x5 gradi che intersecano il rettangolo (ovest, sud, est, nord) in gradi."""
    if not (west < east and south < north):
        raise ValueError("Rettangolo non valido")
    out = []
    lon0, lat0 = math.floor(west / 5.0) * 5, math.floor(south / 5.0) * 5
    lon = lon0
    while lon < east:
        lat = lat0
        while lat < north:
            out.append(tile_name(lon, lat + 5))
            lat += 5
        lon += 5
    return out


def guess_continent(lon, lat):
    """'europe' per l'Europa; altrimenti ValueError (indicare continent a mano: i nomi delle cartelle diversi da 'europe' e 'africa' non sono verificati)."""
    if -25.0 <= lon <= 45.0 and 34.0 <= lat <= 72.0:
        return "europe"
    raise ValueError("Continente non riconosciuto per queste coordinate: indicare continent (nome della cartella in Height/ sul server TUM)")


def parse_member(name):
    """(lon_min, lat_min, lon_max, lat_max) dal nome di un GeoTIFF dello ZIP, oppure None se il nome non ha il formato atteso."""
    m = _MEMBER.search(str(name))
    if not m:
        return None
    lon0, lat1, lon1, lat0 = (float(x) for x in m.groups())
    return (min(lon0, lon1), min(lat0, lat1), max(lon0, lon1), max(lat0, lat1))


def padded_bbox(zones, margin_m=200.0):
    """Rettangolo (ovest, sud, est, nord) in gradi delle zone con un margine in metri."""
    w, s, e, n = (float(v) for v in zones.to_crs(4326).total_bounds)
    dlat = margin_m / 111320.0
    dlon = margin_m / (111320.0 * max(math.cos(math.radians((s + n) / 2.0)), 0.05))
    return w - dlon, s - dlat, e + dlon, n + dlat


# ---------------------------------------------------------------- file remoto a intervalli
class HttpRangeFile(io.RawIOBase):
    """File di sola lettura su HTTP con richieste a intervalli (Range) e una piccola cache a blocchi; basta a zipfile.ZipFile."""

    def __init__(self, url, size, session=None, auth=None, block=4 << 20, max_blocks=6, timeout=120):
        self.url, self.size, self.auth, self.block, self.max_blocks, self.timeout = url, int(size), auth, int(block), int(max_blocks), timeout
        if session is None:
            import requests
            session = requests
        self.session, self.pos, self._cache = session, 0, OrderedDict()

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        self.pos = {0: offset, 1: self.pos + offset, 2: self.size + offset}[whence]
        self.pos = max(0, min(self.pos, self.size))
        return self.pos

    def _block(self, b):
        if b in self._cache:
            self._cache.move_to_end(b)
            return self._cache[b]
        start, end = b * self.block, min((b + 1) * self.block, self.size) - 1
        r = self.session.get(self.url, headers={"Range": f"bytes={start}-{end}"}, auth=self.auth, timeout=self.timeout, stream=False)
        if r.status_code != 206:
            raise OSError(f"Il server ha risposto {r.status_code} a una richiesta a intervalli (attesi 206): {self.url}")
        data = r.content
        self._cache[b] = data
        while len(self._cache) > self.max_blocks:
            self._cache.popitem(last=False)
        return data

    def read(self, n=-1):
        if n is None or n < 0:
            n = self.size - self.pos
        n = min(n, self.size - self.pos)
        out = []
        while n > 0:
            b = self.pos // self.block
            data = self._block(b)
            off = self.pos - b * self.block
            chunk = data[off: off + n]
            if not chunk:
                break
            out.append(chunk)
            self.pos += len(chunk)
            n -= len(chunk)
        return b"".join(out)

    def readinto(self, buf):
        d = self.read(len(buf))
        buf[: len(d)] = d
        return len(d)


def _probe(url, auth, session, timeout=60):
    """Dimensione totale del file se il server accetta richieste a intervalli, altrimenti None."""
    r = session.get(url, headers={"Range": "bytes=0-0"}, auth=auth, timeout=timeout, stream=True, allow_redirects=True)
    try:
        if r.status_code == 206:
            m = re.search(r"/(\d+)\s*$", r.headers.get("Content-Range", ""))
            return int(m.group(1)) if m else None
        return None
    finally:
        close = getattr(r, "close", None)
        if close:
            close()


def open_remote_zip(tile, continent, session=None, urls=None, share=SHARE):
    """(ZipFile, url, dimensione) dello ZIP del riquadro: prova gli indirizzi in ordine e usa il primo che accetta richieste a intervalli.
    urls: lista di (url, auth) per sostituire quelli predefiniti. RuntimeError con i tentativi se nessuno risponde."""
    if session is None:
        import requests
        session = requests
    cand = urls or [(URL_SHARE.format(share=share, continent=continent, tile=tile), None),
                    (URL_WEBDAV.format(share=share, continent=continent, tile=tile), (share, ""))]
    errori = []
    for url, auth in cand:
        try:
            size = _probe(url, auth, session)
        except Exception as ex:
            errori.append(f"{url}: {type(ex).__name__}: {ex}")
            continue
        if not size:
            errori.append(f"{url}: nessuna risposta a intervalli (206)")
            continue
        try:
            return zipfile.ZipFile(HttpRangeFile(url, size, session=session, auth=auth)), url, size
        except Exception as ex:
            errori.append(f"{url}: ZIP non leggibile ({type(ex).__name__}: {ex})")
    raise RuntimeError("Nessun indirizzo TUM ha risposto per il riquadro " + tile + ": " + " | ".join(errori))


def select_members(zf, bbox):
    """Elementi dello ZIP (ZipInfo) i cui riquadri intersecano il rettangolo (ovest, sud, est, nord)."""
    w, s, e, n = bbox
    out = []
    for info in zf.infolist():
        b = parse_member(info.filename)
        if b and b[0] < e and b[2] > w and b[1] < n and b[3] > s:
            out.append(info)
    return sorted(out, key=lambda i: i.filename)


def extract_members(zf, infos, dest_dir):
    """Estrae gli elementi in dest_dir (solo il nome del file, nessun percorso dello ZIP) e ritorna i percorsi."""
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    paths = []
    for info in infos:
        p = dest / Path(info.filename).name
        if not (p.exists() and p.stat().st_size == info.file_size):
            with zf.open(info) as src, open(p, "wb") as dst:
                shutil.copyfileobj(src, dst, 1 << 20)
        paths.append(p)
    return paths


def clip_mosaic(paths, bbox, out_path):
    """Unisce i GeoTIFF e li ritaglia sul rettangolo (ovest, sud, est, nord in gradi); scrive un GeoTIFF float32 con nodata 0. Richiede rasterio."""
    import rasterio
    from rasterio.merge import merge
    from rasterio.warp import transform_bounds
    srcs = [rasterio.open(p) for p in paths]
    try:
        crs = srcs[0].crs
        if crs is None:
            raise ValueError("Raster delle altezze senza CRS")
        bounds = transform_bounds("EPSG:4326", crs, *bbox)
        data, transform = merge(srcs, bounds=bounds, nodata=0.0, dtype="float32")
        profile = {"driver": "GTiff", "height": data.shape[1], "width": data.shape[2], "count": data.shape[0], "dtype": "float32",
                   "crs": crs, "transform": transform, "nodata": 0.0, "compress": "deflate"}
    finally:
        for s in srcs:
            s.close()
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(out_path, "w", **profile) as dst:
        dst.write(data)
    return Path(out_path)


def fetch_height(zones, dest_dir="/content/dati_aperti", margin_m=200.0, continent=None, max_gb=3.0, session=None, urls=None, keep_tiles=False):
    """(percorso del GeoTIFF ritagliato, info) con le altezze GBA.Height attorno alle zone (margine margin_m).
    max_gb: tetto al volume dei GeoTIFF da estrarre (ValueError se superato: ridurre l'area). Con il file gia nella cache non scarica nulla.
    info: fonte, licenza, note, riquadri, n_membri, mb, url. Errori di rete o di formato: RuntimeError."""
    bbox = padded_bbox(zones, margin_m)
    base = Path(dest_dir) / "gba_height"
    key = hashlib.sha1(("%.5f_%.5f_%.5f_%.5f" % bbox).encode()).hexdigest()[:12]
    out_path = base / f"altezze_{key}.tif"
    info = dict(GBA_HEIGHT_INFO, bbox=tuple(round(v, 5) for v in bbox))
    if out_path.exists() and not CS.RISCARICA:
        info.update(cache=True, riquadri=None, n_membri=None, mb=None, url=None)
        return str(out_path), info
    lon_c, lat_c = (bbox[0] + bbox[2]) / 2.0, (bbox[1] + bbox[3]) / 2.0
    cont = continent or guess_continent(lon_c, lat_c)
    tmp = base / f"tmp_{key}"
    paths, tiles, url_usati, totale = [], tiles_for_bbox(*bbox), [], 0
    for tile in tiles:
        zf, url, _ = open_remote_zip(tile, cont, session=session, urls=urls)
        with zf:
            infos = select_members(zf, bbox)
            totale += sum(i.file_size for i in infos)
            if totale > max_gb * 1e9:
                raise ValueError(f"{totale / 1e9:.1f} GB da estrarre (> max_gb={max_gb}): ridurre l'area o aumentare max_gb")
            if not infos:
                raise RuntimeError(f"Nessun GeoTIFF dello ZIP {tile} interseca le zone: nome dei file diverso da quello atteso o area senza dati")
            paths += extract_members(zf, infos, tmp)
            url_usati.append(url)
    clip_mosaic(paths, bbox, out_path)
    if not keep_tiles:
        shutil.rmtree(tmp, ignore_errors=True)
    info.update(cache=False, riquadri=tiles, n_membri=len(paths), mb=round(totale / 1e6, 1), url=url_usati)
    return str(out_path), info
