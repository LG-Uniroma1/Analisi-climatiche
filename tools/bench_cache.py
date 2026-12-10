# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Banco sintetico della cache per anno (Blocco 2): confronto tra la chiave del vecchio schema (finestra + area + variabili) e l'indice per anno,
con latenza di rete simulata (LATENZA_S per lettura di un blocco). Stampa una tabella Markdown.
Uso: python3 tools/bench_cache.py [latenza_s]   (predefinita 0,3). Non misura la rete reale."""
import sys
import tempfile
import time
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # i moduli edh_* sono nella radice del repository

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely.geometry as sg
import xarray as xr

import edh_cache as C
import edh_climate as E

warnings.simplefilter("ignore")
LAT = float(sys.argv[1]) if len(sys.argv) > 1 else 0.3
VARS = ["t2m", "d2m", "u10", "v10", "avg_tprate"]


def sintetico(y0, y1, n=12, extra=("ssrd",)):
    t = pd.date_range(f"{y0}-01-01", f"{y1}-12-31 23:00", freq="h")
    rng = np.random.default_rng(0)
    ds = xr.Dataset(coords=dict(time=t, latitude=40 + 0.044 * np.arange(n), longitude=10 + 0.044 * np.arange(n)))
    for v in VARS + list(extra):
        ds[v] = (("time", "latitude", "longitude"), rng.random((t.size, n, n), dtype="float32"))
    ds["lsm"] = (("latitude", "longitude"), np.ones((n, n), dtype="float32"))
    ds["orog"] = (("latitude", "longitude"), np.full((n, n), 50, dtype="float32"))
    return ds


def area(m):
    return gpd.GeoDataFrame(geometry=[sg.box(10.15 - m, 40.15 - m, 10.35 + m, 40.35 + m)], crs=4326)


class Rete:
    def __init__(self):
        self.letture = 0
        self.orig = E.carica_anno

    def __call__(self, sub, v, ys, ye, **k):
        self.letture += int(ye[:4]) - int(ys[:4]) + 1
        time.sleep(LAT)
        return self.orig(sub, v, ys, ye, **k)


def esegui(nuovo, rete, d, ds, g, y0, y1, variabili=VARS, parallelo=1):
    rete.letture = 0
    t0 = time.perf_counter()
    if nuovo:
        E.extract("historical", g, variables=variabili, start=f"{y0}-01-01", end=f"{y1}-12-31", mode="timeseries", cache_dir=d, ds=ds, stampa=False, parallelo=parallelo)
    else:
        C._extract_chiave("historical", g, variabili, f"{y0}-01-01", f"{y1}-12-31", "timeseries", None, d, ds, 3.0, False, False)
    return rete.letture, time.perf_counter() - t0


def main():
    ds = sintetico(1990, 2004)
    rete = Rete()
    E.carica_anno = rete
    righe = []
    scen = [("1. prima esecuzione, 15 anni", dict(g=area(0), y0=1990, y1=2004)),
            ("2. stessa richiesta", dict(g=area(0), y0=1990, y1=2004)),
            ("3. finestra accorciata (1995-2004)", dict(g=area(0), y0=1995, y1=2004)),
            ("4. area ridotta (BUFFER_KM minore)", dict(g=area(-0.05), y0=1990, y1=2004)),
            ("5. variabile aggiunta (ssrd)", dict(g=area(0), y0=1990, y1=2004, variabili=VARS + ["ssrd"])),
            ("6. ordine delle variabili diverso", dict(g=area(0), y0=1990, y1=2004, variabili=list(reversed(VARS)))),
            ("7. area piu grande (calibrazione 6b-1)", dict(g=area(0.1), y0=1990, y1=2004)),
            ("8. poi di nuovo l'area di partenza", dict(g=area(0), y0=1990, y1=2004))]
    ris = {}
    for nome, nuovo in (("vecchio", False), ("nuovo", True)):
        d = tempfile.mkdtemp()
        C.apply() if nuovo else C.restore()
        for etichetta, kw in scen:
            if nuovo is False:
                pass
            n, s = esegui(nuovo, rete, d, ds, **kw)
            ris[(etichetta, nome)] = (n, s)
    for etichetta, _ in scen:
        a, b = ris[(etichetta, "vecchio")], ris[(etichetta, "nuovo")]
        righe.append(f"| {etichetta} | {a[0]} | {a[1]:.1f} | {b[0]} | {b[1]:.1f} |")
    # finestra allungata: ds piu lungo
    ds2 = sintetico(1990, 2014)
    for nome, nuovo in (("vecchio", False), ("nuovo", True)):
        d = tempfile.mkdtemp()
        C.apply() if nuovo else C.restore()
        esegui(nuovo, rete, d, ds2, area(0), 1990, 2004)
        ris[("ext", nome)] = esegui(nuovo, rete, d, ds2, area(0), 1990, 2014)
    righe.insert(2, f"| 2b. finestra allungata a 1990-2014 (dopo 1990-2004) | {ris[('ext', 'vecchio')][0]} | {ris[('ext', 'vecchio')][1]:.1f} | {ris[('ext', 'nuovo')][0]} | {ris[('ext', 'nuovo')][1]:.1f} |")
    # parallelismo (cache fredda, 15 anni)
    C.apply()
    par = []
    for p in (1, 2, 3, 4):
        d = tempfile.mkdtemp()
        n, s = esegui(True, rete, d, ds, area(0), 1990, 2004, parallelo=p)
        par.append(f"| {p} | {n} | {s:.1f} |")
    C.restore()
    print(f"Latenza simulata: {LAT} s per anno letto (la lettura e eseguita in thread: il tempo si sovrappone).\n")
    print("| Scenario | Anni scaricati (vecchio) | Secondi (vecchio) | Anni scaricati (nuovo) | Secondi (nuovo) |\n|---|---|---|---|---|")
    print("\n".join(righe))
    print("\n| Download in parallelo | Anni scaricati | Secondi |\n|---|---|---|")
    print("\n".join(par))


if __name__ == "__main__":
    main()
