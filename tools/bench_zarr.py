# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Esperimento sintetico: memoria della lettura di UN anno da uno zarr con chunk lunghi nel tempo (struttura ipotizzata per ERA5 'timeseries', AC-11).
Uso:  python3 tools/bench_zarr.py crea ANNI CARTELLA   |   python3 tools/bench_zarr.py leggi CARTELLA legacy|basso [workers]
Il layout reale del dataset EDH non e noto: serve confermarlo in Colab con la cella diagnostica (edh_memoria.diagnostica_dataset)."""
import json
import sys
import warnings

import numpy as np
import pandas as pd
import xarray as xr

warnings.filterwarnings("ignore")
VARS = ["t2m", "d2m", "u10", "v10"]
N = 16          # celle per lato (griglia 0,25 gradi attorno a Roma)


def crea(anni, cartella):
    import dask.array as da
    t = pd.date_range("2000-01-01", periods=anni * 8760, freq="h")
    lat = 43.0 - 0.25 * np.arange(N)
    lon = 10.0 + 0.25 * np.arange(N)
    ds = xr.Dataset(coords=dict(time=t, latitude=lat, longitude=lon))
    ore = da.arange(len(t), chunks=8760, dtype="float32")[:, None, None]
    for i, v in enumerate(VARS):
        base = 280 + 10 * da.sin(ore / 8760 * 2 * np.pi + i) + 3 * da.sin(ore / 24 * 2 * np.pi)
        ds[v] = (("time", "latitude", "longitude"), (base + da.zeros((1, N, N), chunks=(8760, N, N), dtype="float32")).astype("float32"))
    enc = {v: {"chunks": (len(t), N, N)} for v in VARS}          # chunk = tutto il tempo e tutta l'area
    ds = ds.chunk({"time": -1})
    ds.to_zarr(cartella, mode="w", encoding=enc, zarr_format=2)


def leggi(cartella, modo, workers=2):
    import edh_climate as E
    import edh_memoria as MEM
    ds = xr.open_zarr(cartella, chunks={}, zarr_format=2)
    sub = ds.sel(latitude=slice(43.0, 41.5), longitude=slice(12.0, 13.0))
    r0 = MEM.rss_mb()
    with MEM.MonitorePicco(0.02) as m:
        if modo == "legacy":
            ch = sub[VARS].sel(time=slice("2003-01-01", "2003-12-31")).load()
        else:
            ch = E.carica_anno(sub, VARS, "2003-01-01", "2003-12-31", ds=ds, workers=workers)
    info = MEM.diagnostica_dataset(ds, VARS, sub, "2003-01-01", "2003-12-31")[0]
    print("RISULTATO " + json.dumps(dict(modo=modo, workers=workers if modo != "legacy" else "default(4)", anni_zarr=int(ds.sizes["time"] / 8760),
          chunk_mb=round(info["chunk_mb"], 1), rss_prima=round(r0, 1), picco_mb=round(m.picco_mb, 1), incremento_mb=round(m.picco_mb - r0, 1), n=int(ch.sizes["time"]))))


if __name__ == "__main__":
    if sys.argv[1] == "crea":
        crea(int(sys.argv[2]), sys.argv[3])
    else:
        leggi(sys.argv[2], sys.argv[3], int(sys.argv[4]) if len(sys.argv) > 4 else 2)
