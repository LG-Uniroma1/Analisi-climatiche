# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Misura prima/dopo di WBGT e Tmr su un caso sintetico tipo Roma (giugno-settembre, 5 anni, un punto). Eseguire dalla radice del repository: python3 docs/misura_wbgt_roma_sintetico.py"""
import warnings; warnings.simplefilter("ignore")
import sys; sys.path.insert(0, '.')
import numpy as np, pandas as pd, xarray as xr
import edh_climate as E, edh_radiation as R, edh_wbgt_liljegren as WL
LAT, LON = 41.9, 12.5
def scenario(offset, seed, years):
    rng = np.random.default_rng(seed)
    parts = []
    for y in years:
        t = pd.date_range(f"{y}-06-01", f"{y}-09-30 23:00", freq="h")
        nd = len(t) // 24
        # anomalia sinottica giornaliera AR(1)
        a = np.zeros(nd)
        for i in range(1, nd): a[i] = 0.8 * a[i-1] + rng.normal(0, 1.7)
        doy = t.dayofyear.to_numpy(); hr = t.hour.to_numpy()
        seas = 24.0 + 3.0 * np.sin(2*np.pi*(doy - 150)/ (2*122)) * 1.0
        T = seas + np.repeat(a, 24)[:len(t)] + offset + 6.0*np.sin(2*np.pi*(hr - 9)/24) + rng.normal(0, .5, len(t))
        dew = 14.0 + 0.25*(np.repeat(a, 24)[:len(t)]) + rng.normal(0, 1.5, len(t)) - 2.0*np.sin(2*np.pi*(hr-9)/24)
        dew = np.minimum(dew, T - 1.0)
        w = np.clip(rng.weibull(2.0, len(t)) * 2.8 * (1 + 0.3*np.sin(2*np.pi*(hr-9)/24)), 0.2, 15)
        ang = rng.uniform(0, 2*np.pi, len(t))
        cl = np.repeat(np.clip(rng.beta(0.8, 2.2, nd), 0, 1), 24)[:len(t)]   # nuvolosita giornaliera
        parts.append(dict(t=t, T=T, dew=dew, u=w*np.cos(ang), v=w*np.sin(ang), cl=cl))
    t = pd.DatetimeIndex(np.concatenate([p["t"] for p in parts]))
    g = lambda k: np.concatenate([p[k] for p in parts])
    shp = (len(t), 1, 1)
    mk = lambda x: (("time", "latitude", "longitude"), x.reshape(shp).astype("float32"))
    coords = {"time": t, "latitude": [LAT], "longitude": [LON]}
    raw = xr.Dataset({"t2m": mk(g("T") + 273.15), "d2m": mk(g("dew") + 273.15), "u10": mk(g("u")), "v10": mk(g("v")), "avg_tprate": mk(np.zeros(len(t)))}, coords=coords)
    # radiazione: cielo sereno x nuvolosita (Climate DT: ora che inizia al timestamp, offset +30)
    cz = R.cos_zenith(xr.DataArray(np.zeros(shp), coords=coords, dims=("time", "latitude", "longitude")), R.OFFSET_CLIMATE_DT).values.reshape(-1)
    doy = t.dayofyear.to_numpy()
    s0 = 1361 * (1 + 0.033*np.cos(2*np.pi*doy/365))
    ghi = np.clip(0.76 * s0 * np.clip(cz, 0, None)**1.15, 0, None) * (1 - 0.75*g("cl")**2)
    Tk = g("T") + 273.15; sig = 5.670374e-8
    ld = sig * (0.75 + 0.1*g("cl")) * Tk**4 * 1.0 + 0
    lu = 0.97 * sig * (Tk + 4*np.clip(cz,0,None) * (1-0.5*g("cl")))**4
    rad = xr.Dataset({"avg_sdswrf": mk(ghi), "avg_snswrf": mk(ghi*0.8), "avg_sdlwrf": mk(ld), "avg_snlwrf": mk(ld - lu)}, coords=coords)
    return raw, rad

def run(raw, rad, metodo):
    WL.imposta_metodo(metodo)
    d = E.compute_bio(E.derive(raw))
    f = R.radiation_fields(rad, "climate_dt")
    d = R.add_sun_indices(d, f, offset_min=R.OFFSET_CLIMATE_DT, with_utci=False)
    return d
def ore(d, v, thr):
    n = len(set(d["time"].dt.year.values.tolist()))
    return float((d[v] >= thr).sum()) / n
righe = []
for nome, off, seed in (("storico", 0.0, 1), ("futuro (+3 K)", 3.0, 2)):
    raw, rad = scenario(off, seed, range(2001, 2006))
    res = {}
    for m in ("approssimato", "liljegren"):
        d = run(raw, rad, m); res[m] = d
    a, l = res["approssimato"], res["liljegren"]
    print(f"\n== {nome}: T max {float(a.t2m_c.max()):.1f}, T media {float(a.t2m_c.mean()):.1f}, GHI max {float(rad.avg_sdswrf.max()):.0f} W/m2")
    for v, thrs in (("wbgt_sun", (28, 31)), ("wbgt_shade", (28, 31)), ("tmr_sun", (55, 60, 70))):
        for t in thrs:
            print(f"{v:11s} >={t}: approssimato {ore(a, v, t):7.1f} h/anno | liljegren {ore(l, v, t):7.1f} h/anno")
    for v in ("wbgt_sun", "wbgt_shade", "tmr_sun"):
        print(f"{v:11s} max: approssimato {float(a[v].max()):.1f}  liljegren {float(l[v].max()):.1f}   media ore diurne(cz>.05): {float(a[v].where(a.t2m_c>-99).mean()):.1f} / {float(l[v].mean()):.1f}")
WL.imposta_metodo("liljegren")
