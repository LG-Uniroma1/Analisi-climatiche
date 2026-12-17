#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Benchmark SINTETICO della lettura da Earth Data Hub: prima e dopo la correzione dell'amplificazione di lettura (17/12/2026).

Cosa fa: crea uno zarr v3 locale con chunk LUNGHI in tempo (2 anni) e LARGHI in spazio (piu della regione richiesta), lo serve con un server HTTP locale che conta
le richieste e i byte e simula una latenza per richiesta e una banda per connessione, poi esegue edh_cache.extract (stessa funzione della cella 6-1) in due modi:
- «prima»: un anno per richiesta (blocco_anni=1), 4 anni in parallelo, una variabile alla volta con 2 thread, nessuna cache dei chunk;
- «dopo»: blocchi allineati ai chunk, cache locale dei chunk (simplecache), tutte le variabili insieme con 8 thread di I/O, anni dello stesso chunk mai in parallelo.
Verifica che i file annuali scritti abbiano gli STESSI valori nei due modi. Latenza e banda sono ASSUNZIONI (parametri), non misure di Earth Data Hub: la velocita reale
e il layout reale dei chunk di EDH non sono misurabili qui (serve il token); il banco misura il numero di richieste e di byte e il tempo in un caso con la stessa struttura.
Uso: python3 tools/bench_edh_lettura.py [--anni 6] [--griglia 20] [--latenza 0.03] [--banda 5] [--json file]."""
import argparse
import base64
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import warnings
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import xarray as xr  # noqa: E402

VARS = ["t2m", "d2m", "u10", "v10", "avg_tprate"]


def crea_zarr(percorso, anni=6, n=20, chunk_anni=2, chunk_sp=10, y0=1990, seed=0):
    """Zarr v3 sintetico: variabili orarie (t, lat, lon) con chunk di `chunk_anni` anni in tempo e `chunk_sp` celle per lato, piu lsm e orog."""
    t = pd.date_range(f"{y0}-01-01", f"{y0 + anni - 1}-12-31 23:00", freq="h")
    lat = 40 + 0.044 * np.arange(n)
    lon = 10 + 0.044 * np.arange(n)
    rng = np.random.default_rng(seed)
    ds = xr.Dataset(coords=dict(time=t, latitude=lat, longitude=lon))
    base = np.sin(np.arange(t.size) / 24.0 * 2 * np.pi)[:, None, None] + np.linspace(0, 1, n)[None, :, None] + np.linspace(0, 1, n)[None, None, :]
    for i, v in enumerate(VARS):
        ds[v] = (("time", "latitude", "longitude"), (base * (i + 1) + 280 * (v == "t2m") + rng.random(base.shape) * 0.05).astype("float32"))
    ds["lsm"] = (("latitude", "longitude"), np.ones((n, n), dtype="float32"))
    ds["orog"] = (("latitude", "longitude"), np.full((n, n), 50, dtype="float32"))
    ore = int(round(chunk_anni * 8766))
    enc = {v: {"chunks": (ore, chunk_sp, chunk_sp)} for v in VARS}
    enc.update({v: {"chunks": (chunk_sp, chunk_sp)} for v in ("lsm", "orog")})
    ds.to_zarr(percorso, mode="w", zarr_format=3, encoding=enc, consolidated=True)
    return percorso


class Statistiche:
    def __init__(self):
        self.lock = threading.Lock()
        self.reset()

    def reset(self):
        with self.lock:
            self.chunk = 0
            self.meta = 0
            self.byte = 0
            self.richieste = []

    def aggiungi(self, percorso, nbyte):
        with self.lock:
            if percorso.endswith("zarr.json"):
                self.meta += 1
            else:
                self.chunk += 1
                self.byte += nbyte
            self.richieste.append(percorso)

    def sommario(self):
        with self.lock:
            return dict(richieste_chunk=self.chunk, richieste_metadati=self.meta, mb=self.byte / 1e6)


def avvia_server(radice, latenza_s=0.03, banda_mbs=2.0, utente=None, password=None):
    """Server HTTP locale (thread per connessione) che serve `radice` con Range, Basic auth opzionale, latenza per richiesta e banda per connessione (MB/s)."""
    stat = Statistiche()
    atteso = None if utente is None else "Basic " + base64.b64encode(f"{utente}:{password or ''}".encode()).decode()

    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a, **k):
            pass

        def handle_error(self, *a, **k):
            pass

        def _dati(self):
            if atteso is not None and self.headers.get("Authorization") != atteso:
                self.send_response(401)
                self.send_header("WWW-Authenticate", 'Basic realm="edh"')
                self.send_header("Content-Length", "0")
                self.end_headers()
                return None
            rel = self.path.split("?")[0].lstrip("/")
            fp = Path(radice) / rel
            if not fp.is_file():
                self.send_response(404)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return None
            return rel, fp.read_bytes()

        def do_HEAD(self):
            r = self._dati()
            if r is not None:
                self.send_response(200)
                self.send_header("Content-Length", str(len(r[1])))
                self.send_header("Accept-Ranges", "bytes")
                self.end_headers()

        def do_GET(self):
            r = self._dati()
            if r is None:
                return
            rel, dati = r
            rng = self.headers.get("Range")
            cod = 200
            if rng and rng.startswith("bytes="):
                a, _, b = rng[6:].partition("-")
                if a == "":
                    dati = dati[-int(b):]
                else:
                    dati = dati[int(a): (int(b) + 1) if b else None]
                cod = 206
            time.sleep(latenza_s + (len(dati) / 1e6) / max(banda_mbs, 1e-9))
            stat.aggiungi(rel, len(dati))
            self.send_response(cod)
            self.send_header("Content-Length", str(len(dati)))
            self.send_header("Accept-Ranges", "bytes")
            self.end_headers()
            self.wfile.write(dati)

    class S(ThreadingHTTPServer):
        def handle_error(self, request, client_address):      # connessioni chiuse dal client: nessun rumore
            pass

    srv = S(("127.0.0.1", 0), H)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, stat, f"http://127.0.0.1:{srv.server_address[1]}"


def _regione(n, lato):
    import geopandas as gpd
    import shapely.geometry as sg
    c0 = (n - lato) / 2.0
    x0, y0 = 10 + 0.044 * c0 - 0.001, 40 + 0.044 * c0 - 0.001
    x1, y1 = 10 + 0.044 * (c0 + lato - 1) + 0.001, 40 + 0.044 * (c0 + lato - 1) + 0.001
    return gpd.GeoDataFrame(geometry=[sg.box(x0, y0, x1, y1)], crs=4326)


def esegui(url, stat, cartella, anni, n, lato, dopo, parallelo=4, io_threads=8, protocollo=None):
    """Una estrazione (solo scarico) in `cartella`; ritorna (misure, valori letti dai file annuali)."""
    import edh_cache as C
    import edh_climate as E
    import edh_lettura as L
    cache_chunk = os.path.join(cartella, "chunk")
    L.configura(cache_chunk=bool(dopo), cartella=cache_chunk, io_threads=io_threads, max_gb=20)
    nome_prec = L._PROTOCOLLO_CACHE["nome"]
    if protocollo:
        L._PROTOCOLLO_CACHE["nome"] = protocollo                # «simplecache» = la cache standard di fsspec (due richieste per chunk nuovo)
    C.apply()
    C.reset_stats()
    stat.reset()
    g = _regione(n, lato)
    t0 = time.perf_counter()
    kw = dict(blocco_anni=None, workers=None) if dopo else dict(blocco_anni=1, workers=2)
    try:
        E.extract("historical", g, variables=VARS, start="1990-01-01", end=f"{1990 + anni - 1}-12-31", mode="timeseries", cache_dir=os.path.join(cartella, "cache"),
                  ds=lambda: L.apri_zarr(url, zarr_format=3), stampa=False, solo_scarico=True, parallelo=parallelo, **kw)
    finally:
        C.restore()
        L.configura(cache_chunk=False)
        L._PROTOCOLLO_CACHE["nome"] = nome_prec
    dt = time.perf_counter() - t0
    m = stat.sommario()
    m["secondi"] = dt
    valori = {}
    for p in sorted(Path(cartella, "cache").rglob("*.nc")):
        with xr.open_dataset(p) as d:
            valori[p.name] = {v: np.asarray(d[v].values) for v in d.data_vars}
    return m, valori


def confronta(v1, v2):
    """True se i due insiemi di file annuali hanno gli stessi nomi e gli stessi valori."""
    if sorted(v1) != sorted(v2) or not v1:
        return False
    return all(sorted(v1[k]) == sorted(v2[k]) and all(np.array_equal(v1[k][x], v2[k][x], equal_nan=True) for x in v1[k]) for k in v1)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--anni", type=int, default=6)
    ap.add_argument("--griglia", type=int, default=20)
    ap.add_argument("--lato", type=int, default=8, help="celle per lato della regione richiesta")
    ap.add_argument("--latenza", type=float, default=0.03, help="secondi per richiesta (assunzione)")
    ap.add_argument("--banda", type=float, default=5.0, help="MB/s per connessione (assunzione)")
    ap.add_argument("--json", default=None)
    a = ap.parse_args(argv)
    warnings.simplefilter("ignore")
    tmp = tempfile.mkdtemp(prefix="bench_lettura_")
    try:
        z = crea_zarr(os.path.join(tmp, "dati.zarr"), anni=a.anni, n=a.griglia)
        srv, stat, base = avvia_server(tmp, a.latenza, a.banda)
        url = f"{base}/dati.zarr"
        ris = {}
        vals = {}
        for nome, dopo, proto in (("prima", False, None), ("dopo", True, None), ("dopo*", True, "simplecache")):
            cart = os.path.join(tmp, nome.strip("*") + ("_std" if proto else ""))
            os.makedirs(cart)
            ris[nome], vals[nome] = esegui(url, stat, cart, a.anni, a.griglia, a.lato, dopo, protocollo=proto)
        srv.shutdown()
        uguali = confronta(vals["prima"], vals["dopo"]) and confronta(vals["prima"], vals["dopo*"])
        print(f"Banco sintetico: {a.anni} anni orari, griglia {a.griglia}x{a.griglia}, regione {a.lato}x{a.lato} celle, 5 variabili, chunk 2 anni x 10x10 celle; "
              f"latenza {a.latenza * 1000:.0f} ms/richiesta, banda {a.banda} MB/s per connessione (assunzioni)")
        print(f"{'':8}{'richieste chunk':>18}{'richieste metadati':>20}{'MB trasferiti':>16}{'secondi':>10}")
        for k in ("prima", "dopo", "dopo*"):
            r = ris[k]
            print(f"{k:8}{r['richieste_chunk']:>18}{r['richieste_metadati']:>20}{r['mb']:>16.2f}{r['secondi']:>10.1f}")
        p, d = ris["prima"], ris["dopo"]
        print(f"Rapporti prima/dopo: richieste {p['richieste_chunk'] / max(1, d['richieste_chunk']):.1f}x, MB {p['mb'] / max(1e-9, d['mb']):.1f}x, tempo {p['secondi'] / max(1e-9, d['secondi']):.1f}x")
        print("dopo* = come dopo ma con la simplecache standard di fsspec, che su un chunk nuovo fa due richieste (exists e get) invece di una")
        print(f"Valori dei file annuali identici nei due modi: {'si' if uguali else 'NO'}")
        if a.json:
            Path(a.json).write_text(json.dumps(dict(ris, uguali=uguali), indent=2, ensure_ascii=False), encoding="utf-8")
        return 0 if uguali else 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
