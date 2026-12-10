# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Misura di tempo e RAM della correzione di quota per coppia (edh_quota_serie) su un caso SINTETICO: 20 zone, 50 anni orari, file annuali su disco. Script, non test.

Uso:  python3 tools/bench_quota_serie.py [--dir /tmp/bench_qs] [--zone 20] [--anni 50] [--utci] [--memoria-mb 400]
Ogni scenario gira in un processo separato (picchi di RAM indipendenti): base (indicatori per cella, senza correzione), freddo (correzione per coppia, cache vuota),
caldo (stessa correzione con la cache dei risultati per coppia piena). Dati: griglia 0,044 gradi, zone da 2 x 2 celle (circa 4 coppie per zona), orografia di cella
sintetica fra 0 e 300 m, quota di zona fra 0 e 900 m. Non sostituisce una misura in Colab: la macchina e i dati reali (celle piu numerose) cambiano i tempi.
"""
import argparse
import json
import resource
import subprocess
import sys
import time
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
import pandas as pd
import xarray as xr

warnings.filterwarnings("ignore")
PASSO = 0.044


def griglia(zone, righe_zone=4):
    """Zone in una griglia di colonne x righe_zone riquadri da 2 x 2 celle."""
    colonne = int(np.ceil(zone / righe_zone))
    nlat, nlon = 2 * righe_zone, 2 * colonne
    lat = np.round(41.5 + np.arange(nlat) * PASSO, 6)
    lon = np.round(12.0 + np.arange(nlon) * PASSO, 6)
    return lat, lon, righe_zone, colonne


def zone_gdf(zone, lat, lon, righe_zone):
    import geopandas as gpd
    from shapely.geometry import box
    rng = np.random.default_rng(3)
    geo, ids = [], []
    for k in range(zone):
        r, c = k % righe_zone, k // righe_zone
        la0, lo0 = lat[2 * r] - PASSO / 2 + 0.004, lon[2 * c] - PASSO / 2 + 0.004
        geo.append(box(lo0, la0, lo0 + 2 * PASSO - 0.008, la0 + 2 * PASSO - 0.008))
        ids.append(f"Z{k + 1:02d}")
    return gpd.GeoDataFrame({"zone_id": ids, "quota_media_m": rng.uniform(0, 900, zone)}, geometry=geo, crs=4326)


def anno_ds(y, lat, lon, seed):
    t = pd.date_range(f"{y}-01-01", f"{y}-12-31 23:00", freq="h")
    rng = np.random.default_rng(seed + y)
    n = (len(t), len(lat), len(lon))
    base = 288 + 0.03 * (y - 2000) + 10 * np.sin(2 * np.pi * (t.day_of_year.to_numpy() - 110) / 365.25) + 4 * np.sin(2 * np.pi * (t.hour.to_numpy() - 9) / 24)
    a = base[:, None, None] + rng.normal(0, 1.5, n)
    mk = lambda v: (("time", "latitude", "longitude"), v.astype("float32"))
    return xr.Dataset({"t2m": mk(a), "d2m": mk(a - 5 - 2 * np.abs(rng.normal(0, 1, n))), "u10": mk(rng.normal(0, 2, n)), "v10": mk(rng.normal(0, 2, n)),
                       "avg_tprate": mk(np.abs(rng.normal(0, 1e-5, n)))}, coords={"time": t, "latitude": lat, "longitude": lon})


def anni_di(anni):
    meta = anni // 2
    return list(range(2015 - meta, 2015)) + list(range(2025, 2025 + anni - meta))


def genera(dir_, zone, anni):
    lat, lon, rz, _ = griglia(zone)
    dir_.mkdir(parents=True, exist_ok=True)
    for y in anni_di(anni):
        p = dir_ / f"y{y}.nc"
        if not p.exists():
            anno_ds(y, lat, lon, 11).to_netcdf(str(p) + ".tmp")   # scrittura atomica: un file troncato (disco pieno) non resta
            Path(str(p) + ".tmp").rename(p)
    rng = np.random.default_rng(5)
    orog = xr.DataArray(rng.uniform(0, 300, (len(lat), len(lon))).astype("float32"), dims=("latitude", "longitude"), coords={"latitude": lat, "longitude": lon})
    orog.to_dataset(name="orog").to_netcdf(dir_ / "orog.nc")


def carica(dir_, zone, anni):
    import edh_raw as RAW
    lat, lon, rz, _ = griglia(zone)
    ys = anni_di(anni)
    meta = anni // 2
    mk = lambda yy: RAW.RawAnnuale({y: dir_ / f"y{y}.nc" for y in yy}, variabili=["t2m", "d2m", "u10", "v10", "avg_tprate"])
    return mk(ys[:meta]), mk(ys[meta:]), lat, lon, rz


def scenario(nome, dir_, zone, anni, utci, memoria):
    import edh_climate as E
    import edh_quota_serie as QS
    dir_ = Path(dir_)
    rh, rf, lat, lon, rz = carica(dir_, zone, anni)
    t0 = time.perf_counter()
    info = {}
    if nome == "base":
        for raw in (rh, rf):
            for y in raw.anni:
                E.indicators_year(raw.anno(y), E.THR, utci, None)
    else:
        z = zone_gdf(zone, lat, lon, rz)
        orog = xr.open_dataset(dir_ / "orog.nc")["orog"].load()
        c = QS.coppie_zona_cella(z, lat, lon)
        c = QS.quote_coppie(c, pd.Series(z["quota_media_m"].values, index=z["zone_id"].values), orog)
        info["coppie"] = int(len(c))
        for raw in (rh, rf):
            i = {}
            QS.indicatori_coppie(raw, c, E.THR, utci, None, cache_dir=dir_ / "cache", memoria_mb=memoria, info=i)
            info.setdefault("calcolate", 0); info["calcolate"] += i["calcolate"]
            info.setdefault("da_cache", 0); info["da_cache"] += i["da_cache"]
    dt = time.perf_counter() - t0
    # ru_maxrss e in kB su Linux
    return dict(scenario=nome, zone=zone, anni=anni, utci=utci, memoria_mb=memoria, secondi=round(dt, 1), picco_rss_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 0), **info)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="/tmp/bench_qs")
    ap.add_argument("--zone", type=int, default=20)
    ap.add_argument("--anni", type=int, default=50)
    ap.add_argument("--utci", action="store_true")
    ap.add_argument("--memoria-mb", type=float, default=400.0)
    ap.add_argument("--scenario", choices=["base", "freddo", "caldo"])
    ap.add_argument("--solo", nargs="*", default=["base", "freddo", "caldo"])
    a = ap.parse_args()
    d = Path(a.dir)
    if a.scenario:
        print("RISULTATO " + json.dumps(scenario(a.scenario, d, a.zone, a.anni, a.utci, a.memoria_mb)))
        return
    genera(d, a.zone, a.anni)
    import shutil
    shutil.rmtree(d / "cache", ignore_errors=True)
    for s in a.solo:
        r = subprocess.run([sys.executable, __file__, "--dir", str(d), "--zone", str(a.zone), "--anni", str(a.anni), "--memoria-mb", str(a.memoria_mb), "--scenario", s] + (["--utci"] if a.utci else []),
                           capture_output=True, text=True)
        riga = [l for l in r.stdout.splitlines() if l.startswith("RISULTATO ")]
        print(riga[0][10:] if riga else f"ERRORE {s}: {r.stderr[-500:]}", flush=True)


if __name__ == "__main__":
    main()
