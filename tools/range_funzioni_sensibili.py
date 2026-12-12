# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Riproduce il limite alto della scala assoluta delle funzioni sensibili (edh_risk_norm.RANGE_FUNZIONI_KM2, docs/RANGE_FUNZIONI_SENSIBILI.md).

Grandezza: funzioni sensibili pesate per km2 = (1,5 ospedali + 1,0 scuole + 1,5 strutture per anziani) / km2, su celle quadrate di 1 km2 entro 6 km dal centro di Roma,
Milano e Napoli. Scuole e strutture per anziani: Overture Maps Places (edh_overture); ospedali: righe dell'elenco del Ministero della Salute (data/salute) abbinate per nome a un
punto Overture di categoria ospedale (Overture da solo conta anche ambulatori e cliniche: 498 «hospital» a Roma entro 7 km contro 97 righe ufficiali del comune).
Richiede rete e duckdb: NON fa parte dei test. Uso: python3 tools/range_funzioni_sensibili.py [lato_cella_m]
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd
from shapely.geometry import Point

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import edh_overture as OV   # noqa: E402
import edh_salute as SA     # noqa: E402

CITTA = {"Roma": (41.8960, 12.4820, "058091"), "Milano": (45.4642, 9.1900, "015146"), "Napoli": (40.8518, 14.2681, "063049")}   # piazza Venezia, Duomo, piazza Municipio (circa)
PESI = {"ospedale": 1.5, "scuola": 1.0, "struttura_anziani": 1.5}
RAGGIO_M = 6000
SOGLIA_NOME = 0.6


def punti(nome, lat, lon, istat, rv):
    c = gpd.GeoSeries([Point(lon, lat)], crs=4326)
    u = c.estimate_utm_crs()
    centro = c.to_crs(u).iloc[0]
    zona = gpd.GeoDataFrame({"zone_id": [nome]}, geometry=[centro.buffer(RAGGIO_M + 1000)], crs=u).to_crs(4326)
    g, st = OV.fetch_places(zona, release="2026-11-18.0", margin_km=0)   # release fissa della calibrazione (docs/RANGE_FUNZIONI_SENSIBILI.md): il risultato resta riproducibile se Overture la tiene nel bucket
    g = g.to_crs(u)
    osp = g[g["categoria"] == "ospedale"]
    sel = set()
    for _, r in rv[rv["istat"] == istat].iterrows():
        sim = [SA.somiglianza_nome(r["nome"], n or "") for n in osp["nome"]]
        if sim and max(sim) >= SOGLIA_NOME:
            sel.add(osp.index[int(np.argmax(sim))])
    d = pd.concat([g[g["categoria"] != "ospedale"], osp.loc[sorted(sel)]])
    d["w"] = d["categoria"].map(PESI)
    return d, centro, st


def densita(d, centro, lato_m):
    n = int(2 * RAGGIO_M // lato_m)
    x0, y0 = centro.x - RAGGIO_M, centro.y - RAGGIO_M
    ix, iy = ((d.geometry.x - x0) // lato_m).astype(int), ((d.geometry.y - y0) // lato_m).astype(int)
    ok = (ix >= 0) & (ix < n) & (iy >= 0) & (iy < n)
    m = np.zeros((n, n))
    np.add.at(m, (iy[ok], ix[ok]), d["w"][ok])
    cx, cy = (np.arange(n) + .5) * lato_m + x0 - centro.x, (np.arange(n) + .5) * lato_m + y0 - centro.y
    X, Y = np.meshgrid(cx, cy)
    return (m / (lato_m / 1000) ** 2)[np.hypot(X, Y) <= RAGGIO_M]


if __name__ == "__main__":
    lato = float(sys.argv[1]) if len(sys.argv) > 1 else 1000.0
    rv = SA.load_ricoveri()
    tutte = []
    for nome, (lat, lon, istat) in CITTA.items():
        d, centro, st = punti(nome, lat, lon, istat, rv)
        v = densita(d, centro, lato)
        tutte.append(v)
        print(nome, d["categoria"].value_counts().to_dict(), "celle", v.size, "p50/p90/p95/p99/max", [round(float(np.percentile(v, p)), 1) for p in (50, 90, 95, 99)], round(float(v.max()), 1))
    a = np.concatenate(tutte)
    print("tutte", "celle", a.size, "p50/p90/p95/p99/max", [round(float(np.percentile(a, p)), 1) for p in (50, 90, 95, 99)], round(float(a.max()), 1))
