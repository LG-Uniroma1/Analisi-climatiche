"""Misura del picco di memoria per fase con dati SINTETICI di dimensione realistica (AC-11). Script, non test.

Uso:  python3 tools/bench_memoria.py --fase pipeline --anni 2 [--modo legacy|basso] [--celle 36]
Ogni misura gira in un processo separato (lancia_tutto) per avere picchi indipendenti. Dati: dataset dask lazy (nessun dato resta in RAM prima di
essere letto), griglia fine 0,044 gradi e griglia standard 0,35 gradi attorno a Roma; storico 2013..(2013+anni-1), futuro 2048-anni+1..2048.
Il risultato e una riga JSON: baseline RSS (cio che il processo gia tiene), picco RSS assoluto, incremento, picco tracemalloc.
Non sostituisce una misura in Colab: la RAM reale dipende da dimensione dell'area, versioni delle librerie e dal server EDH.
"""
import argparse
import gc
import json
import os
import subprocess
import sys
import tempfile
import time
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # i moduli edh_* sono nella radice del repository

import numpy as np
import pandas as pd
import xarray as xr

warnings.filterwarnings("ignore")
import edh_memoria as MEM  # noqa: E402


def griglia(centro, n, passo):
    c0 = np.round(centro / passo) * passo
    return np.round(c0 + (np.arange(n) - (n - 1) / 2) * passo, 6)


def _tempo(y0, y1):
    return pd.date_range(f"{y0}-01-01", f"{y1}-12-31 23:00", freq="h")


def _dask_rumore(shape, seed, chunks):
    import dask.array as da
    return da.random.RandomState(seed).standard_normal(shape, chunks=chunks).astype("float32")


def dataset_fine(y0, y1, nlat, nlon, seed=0, vars_=("t2m", "d2m", "u10", "v10", "avg_tprate")):
    """Dataset lazy a 0,044 gradi: variabili orarie float32 con ciclo giornaliero e stagionale piu rumore, piu lsm e orog statiche."""
    t = _tempo(y0, y1)
    lat, lon = griglia(41.89, nlat, 0.044), griglia(12.49, nlon, 0.044)
    doy = t.dayofyear.values
    ora = t.hour.values
    stag = np.sin(2 * np.pi * (doy - 110) / 365.25)
    giorn = np.sin(2 * np.pi * (ora - 9) / 24)
    sh = (len(t), nlat, nlon)
    ch = (8784, nlat, nlon)
    T = xr.DataArray((288.0 + 9 * stag + 4 * giorn).astype("float32"), coords={"time": t}, dims="time")
    ds = xr.Dataset(coords={"time": t, "latitude": lat, "longitude": lon})
    rum = lambda s: xr.DataArray(_dask_rumore(sh, seed + s, ch), dims=("time", "latitude", "longitude"), coords={"time": t, "latitude": lat, "longitude": lon})
    ds["t2m"] = (T + 1.5 * rum(1)).astype("float32")
    ds["d2m"] = (T - 5 - 2 * np.abs(rum(2))).astype("float32")
    ds["u10"] = (2 * rum(3)).astype("float32")
    ds["v10"] = (2 * rum(4)).astype("float32")
    ds["avg_tprate"] = ((np.abs(rum(5)) - 1.3).clip(min=0) * 1e-5).astype("float32")
    ds = ds[[v for v in vars_ if v in ds]]
    ds["lsm"] = xr.DataArray(np.ones((nlat, nlon), "float32"), dims=("latitude", "longitude"), coords={"latitude": lat, "longitude": lon})
    ds["orog"] = xr.DataArray(np.full((nlat, nlon), 50.0, "float32"), dims=("latitude", "longitude"), coords={"latitude": lat, "longitude": lon})
    return ds


def dataset_standard(y0, y1, nlat=4, nlon=4, seed=100):
    """Dataset lazy a 0,35 gradi con i campi radiativi del Climate DT standard (W m-2)."""
    t = _tempo(y0, y1)
    lat, lon = griglia(41.89, nlat, 0.35), griglia(12.49, nlon, 0.35)
    sh, ch = (len(t), nlat, nlon), (8784, nlat, nlon)
    sole = np.clip(np.sin(2 * np.pi * (t.hour.values - 6) / 24), 0, None) * (600 + 250 * np.sin(2 * np.pi * (t.dayofyear.values - 80) / 365.25))
    S = xr.DataArray(sole.astype("float32"), coords={"time": t}, dims="time")
    rum = lambda s: xr.DataArray(_dask_rumore(sh, seed + s, ch), dims=("time", "latitude", "longitude"), coords={"time": t, "latitude": lat, "longitude": lon})
    ds = xr.Dataset(coords={"time": t, "latitude": lat, "longitude": lon})
    ds["avg_sdswrf"] = (S + 20 * rum(1)).clip(min=0).astype("float32")
    ds["avg_snswrf"] = (0.8 * ds["avg_sdswrf"]).astype("float32")
    ds["avg_sdlwrf"] = (330 + 20 * rum(2)).astype("float32")
    ds["avg_snlwrf"] = (-60 + 5 * rum(3)).astype("float32")
    ds["avg_tdswrf"] = (S * 1.3).astype("float32")
    ds["skt"] = (290 + 2 * rum(4)).astype("float32")
    ds["tcc"] = np.abs(rum(5)).clip(max=1).astype("float32")
    ds["lsm"] = xr.DataArray(np.ones((nlat, nlon), "float32"), dims=("latitude", "longitude"), coords={"latitude": lat, "longitude": lon})
    ds["orog"] = xr.DataArray(np.full((nlat, nlon), 50.0, "float32"), dims=("latitude", "longitude"), coords={"latitude": lat, "longitude": lon})
    return ds


def dataset_era5(y0, y1, nlat, nlon, seed=7):
    d = dataset_fine(y0, y1, nlat, nlon, seed=seed, vars_=("t2m", "d2m", "u10", "v10"))
    t = d["time"]
    rr = xr.DataArray(_dask_rumore((len(t), nlat, nlon), seed + 9, (8784, nlat, nlon)), dims=("time", "latitude", "longitude"), coords=d.coords)
    d["tp"] = ((np.abs(rr) - 1.3).clip(min=0) * 1e-5).astype("float32")
    return d


def zone_da_punto(buffer_km=2.5):
    import edh_pipeline as P
    return P.prepare_zones((41.8902, 12.4922), buffer_km=buffer_km)


def lato_celle(zones, pad_cells=1):
    """Numero di celle per lato della griglia di estrazione per l'area data: lo ricava l'estrazione reale, qui basta una stima per costruire la griglia sintetica."""
    import edh_contract as C
    b = C.extraction_bbox(zones, pad_cells=pad_cells, res_deg=0.044)
    w, s, e, n = b.total_bounds
    return int(np.ceil((n - s) / 0.044)) + 4, int(np.ceil((e - w) / 0.044)) + 4


def prepara(args):
    """Oggetti di partenza comuni a tutte le fasi: zone, dataset lazy, finestre."""
    import edh_cache as K
    K.apply()
    zones = zone_da_punto(args.buffer_km)
    nlat, nlon = lato_celle(zones, args.pad_cells) if args.celle is None else (args.celle, args.celle)
    h1, f1 = 2014, 2049
    hw, fw = (h1 - args.anni + 1, h1), (f1 - args.anni + 1, f1)
    ds = dict(
        hist=dataset_fine(hw[0], hw[1], nlat, nlon, 1), fut=dataset_fine(fw[0], fw[1], nlat, nlon, 2),
        std_h=dataset_standard(hw[0], hw[1]), std_f=dataset_standard(fw[0], fw[1]), era5=dataset_era5(hw[0], hw[1], nlat, nlon),
    )
    return zones, hw, fw, ds, (nlat, nlon)


def esegui_pipeline(args, zones, hw, fw, ds, recorder=None, radiazione=True, utci=True, risparmia=False):
    import edh_pipeline as P
    kw = dict(hist_window=hw, fut_window=fw, with_radiation=radiazione, with_utci=utci, compute_risk_flag=False, pad_cells=args.pad_cells,
              cache_dir=args.cache, ds_hist=ds["hist"], ds_fut=ds["fut"], ds_std_hist=ds["std_h"], ds_std_fut=ds["std_f"], recorder=recorder)
    if risparmia:
        kw["retain_raw"] = False
    return P.run_pipeline(zones, outdir=None, **kw)


def riempi_cache(args, zones, hw, fw, ds):
    """Scrive su disco tutti gli anni (come un primo download): processo separato, non misurato."""
    import edh_climate as E
    import edh_contract as C
    import edh_radiation as R
    import era5_compare as EC
    bbox = C.extraction_bbox(zones, pad_cells=args.pad_cells, res_deg=0.044)
    E.extract("historical", bbox, start=f"{hw[0]}-01-01", end=f"{hw[1]}-12-31", cache_dir=args.cache, ds=ds["hist"])
    E.extract("SSP3-7.0", bbox, start=f"{fw[0]}-01-01", end=f"{fw[1]}-12-31", cache_dir=args.cache, ds=ds["fut"])
    R.extract_standard("historical", bbox, f"{hw[0]}-01-01", f"{hw[1]}-12-31", cache_dir=args.cache, ds=ds["std_h"])
    R.extract_standard("SSP3-7.0", bbox, f"{fw[0]}-01-01", f"{fw[1]}-12-31", cache_dir=args.cache, ds=ds["std_f"])
    EC.era5_raw(bbox, f"{hw[0]}-01-01", f"{hw[1]}-12-31", cache_dir=args.cache, ds=ds["era5"])


A_VALLE = ("cmcc", "mappe_celle", "report_orario", "excel", "indici_nuovi", "mappe_celle_indici", "rischio")


def fase(args):
    zones, hw, fw, ds, (nlat, nlon) = prepara(args)
    nome = args.fase
    if nome == "riempi_cache":
        riempi_cache(args, zones, hw, fw, ds)
        print("RISULTATO " + json.dumps({"fase": nome, "anni": args.anni, "celle": f"{nlat}x{nlon}"}))
        return
    risp = args.modo == "basso"
    clim = None
    if nome in A_VALLE:      # stato che il notebook ha in memoria dopo la sezione 6 (non misurato)
        clim = esegui_pipeline(args, zones, hw, fw, ds, radiazione=False, utci=False, risparmia=risp)["climate"]
    gc.collect()
    base = MEM.rss_mb()
    t0 = time.perf_counter()
    with MEM.MonitorePicco(0.01, tracemalloc=args.tracemalloc) as mon:
        info = misura(nome, args, zones, hw, fw, ds, clim, risp)
    d = mon.to_dict()
    d.update(fase=nome, anni=args.anni, celle=f"{nlat}x{nlon}", modo=args.modo, baseline_mb=round(base, 1), durata_s=round(time.perf_counter() - t0, 1))
    d.update(info or {})
    if "matplotlib.pyplot" in sys.modules:
        d["figure_aperte"] = len(sys.modules["matplotlib.pyplot"].get_fignums())
    print("RISULTATO " + json.dumps(d))


def misura(nome, args, zones, hw, fw, ds, clim, risp):
    import edh_climate as E
    import edh_radiation as R
    import edh_risk_sun as S
    import edh_contract as C
    if nome == "estrazione_fredda":
        out = esegui_pipeline(args, zones, hw, fw, ds, radiazione=False, utci=False)
        return {}
    if nome == "estrazione":                       # cache calda: lettura dei file annuali e concatenazione
        bbox = C.extraction_bbox(zones, pad_cells=args.pad_cells, res_deg=0.044)
        rh, mask, _ = E.extract("historical", bbox, start=f"{hw[0]}-01-01", end=f"{hw[1]}-12-31", cache_dir=args.cache, ds=ds["hist"])
        rf, _, _ = E.extract("SSP3-7.0", bbox, start=f"{fw[0]}-01-01", end=f"{fw[1]}-12-31", cache_dir=args.cache, ds=ds["fut"])
        return {"raw_mb": round((rh.nbytes + rf.nbytes) / 1e6, 1), "celle_estratte": int(rh.sizes.get("latitude", 1) * rh.sizes.get("longitude", 1))}
    if nome == "ombreggiamento":
        return fase_ombra(args, zones)
    if nome == "immagini":
        return fase_immagini(args, zones, hw, fw, ds, risp)
    if nome == "catena":
        return fase_catena(args, zones, hw, fw, ds, risp)
    if nome == "pipeline":                         # clima + radiazione + UTCI, tutta insieme
        out = esegui_pipeline(args, zones, hw, fw, ds, radiazione=True, utci=True, risparmia=risp)
        return {}
    if nome in ("indicatori", "radiazione", "utci_orari_interi", "cmcc", "mappe_celle", "report_orario", "excel", "indici_nuovi", "mappe_celle_indici"):
        bbox = C.extraction_bbox(zones, pad_cells=args.pad_cells, res_deg=0.044)
        rh, mask, _ = E.extract("historical", bbox, start=f"{hw[0]}-01-01", end=f"{hw[1]}-12-31", cache_dir=args.cache, ds=ds["hist"])
        rf, _, _ = E.extract("SSP3-7.0", bbox, start=f"{fw[0]}-01-01", end=f"{fw[1]}-12-31", cache_dir=args.cache, ds=ds["fut"])
        if nome == "indicatori":
            ih, if_ = E.compute_indicators(rh, E.THR, False), E.compute_indicators(rf, E.THR, False)
            return {}
        if nome == "radiazione":
            rs_h, _ = R.extract_standard("historical", bbox, f"{hw[0]}-01-01", f"{hw[1]}-12-31", cache_dir=args.cache, ds=ds["std_h"])
            rs_f, _ = R.extract_standard("SSP3-7.0", bbox, f"{fw[0]}-01-01", f"{fw[1]}-12-31", cache_dir=args.cache, ds=ds["std_f"])
            a = S.compute_sun_indicators(rh, rs_h, with_utci=True)
            b = S.compute_sun_indicators(rf, rs_f, with_utci=True)
            return {}
        if nome == "utci_orari_interi":            # UTCI e indici biometeorologici su TUTTA la finestra in una volta (come fanno le elaborazioni orarie legacy)
            d = E.compute_bio(E.derive(rh), True)
            d.load()
            return {}
    return misura_valle(nome, args, zones, hw, fw, ds, clim, risp)


def edifici_sintetici(zones, n=40000, margine_m=250.0, seed=3):
    """Edifici rettangolari 8-25 m con altezze 6-30 m sparsi nell'area (EPSG:4326): densita da centro storico."""
    import geopandas as gpd
    import shapely
    rng = np.random.default_rng(seed)
    utm = zones.estimate_utm_crs()
    x0, y0, x1, y1 = zones.to_crs(utm).total_bounds
    cx = rng.uniform(x0 - margine_m, x1 + margine_m, n)
    cy = rng.uniform(y0 - margine_m, y1 + margine_m, n)
    w, h = rng.uniform(8, 25, n), rng.uniform(8, 25, n)
    geom = shapely.box(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
    return gpd.GeoDataFrame({"height": rng.uniform(6, 30, n)}, geometry=geom, crs=utm).to_crs(4326)


def fase_ombra(args, zones, n_edifici=40000):
    """Sezione 5c: compute_shade con SHADE_RES_M=5 e SHADE_MARGIN_M=200 su edifici sintetici."""
    import edh_shadow as SH
    ed = edifici_sintetici(zones, n_edifici)
    sh = SH.compute_shade(zones, buildings=ed, res=5.0, margin_m=200.0, height_col="height")
    return {"n_edifici": int(len(ed)), "n_posizioni_sole": int(sh.attrs["n_posizioni_sole"])}


def fase_immagini(args, zones, hw, fw, ds, risp):
    """Sezione 9: export_images con tutti gli indicatori, dpi 200, senza sfondo (nessuna rete)."""
    import edh_export as IX
    out = esegui_pipeline(args, zones, hw, fw, ds, radiazione=False, utci=False, risparmia=risp)
    files = IX.export_images(out, Path(args.cache) / "out_immagini", basemap=args.basemap, basemap_source="Esri.WorldImagery", max_indicators=None, n_series=None, fmt="png", dpi=200, html=False)
    return {"n_file": len(files)}


def fase_catena(args, zones, hw, fw, ds, risp):
    """Le sezioni 5c-10 e 13 nello STESSO processo (come nel kernel di Colab): RSS dopo ogni sezione, per vedere la memoria trattenuta tra le celle."""
    import matplotlib.pyplot as plt
    passi = []

    def punto(nome):
        gc.collect()
        passi.append({"dopo": nome, "rss_mb": round(MEM.rss_mb(), 1), "figure": len(plt.get_fignums())})
    punto("avvio")
    fase_ombra(args, zones); punto("5c_ombra")
    out = esegui_pipeline(args, zones, hw, fw, ds, radiazione=True, utci=True, risparmia=risp); punto("6_pipeline")
    clim = out["climate"]
    import edh_gridmap as G
    cs = G.cell_stats(clim); G.save_stat_map(cs, Path(args.cache) / "out_catena" / "m.html", gdf_user=zones, title="B"); punto("7b_mappa_celle")
    import edh_excel as X
    (Path(args.cache) / "out_catena").mkdir(parents=True, exist_ok=True)
    X.export_excel({"climate": clim, "zones": zones}, str(Path(args.cache) / "out_catena" / "b.xlsx"), include_annual=True, include_hourly=True); punto("8_excel")
    import edh_export as IX
    IX.export_images(out, Path(args.cache) / "out_catena", basemap=False, max_indicators=None, n_series=None, fmt="png", dpi=200, html=False); punto("9_immagini")
    import edh_cmcc as C, edh_cmcc_windows as CW
    CW.apply(); C.run_cmcc({"SSP3-7.0": CW.series_from_climate(clim)}, hw, fw, Path(args.cache) / "out_catena", location="B"); punto("10_cmcc")
    import edh_pipeline as P, edh_validazione as V
    r = P.run_era5_validation(zones, hist_window=hw, fut_window=fw, cache_dir=args.cache, pad_cells=args.pad_cells, ds_hist=ds["hist"], ds_fut=ds["fut"], ds_era5=ds["era5"],
                              **(dict(retain_raw=False, completo=False) if risp else {}))
    V.archivia(V.valida_da_confronto(r, etichette={"note": "b"}), Path(args.cache) / "out_catena" / "v"); punto("13_era5")
    del r, cs, out, clim; punto("dopo_del")
    return {"passi": passi}


def misura_valle(nome, args, zones, hw, fw, ds, clim, risp):
    """Fasi che lavorano su res['climate'] gia in memoria (come le sezioni 7-12 del notebook)."""
    out_dir = Path(args.cache) / f"out_{nome}"
    out_dir.mkdir(parents=True, exist_ok=True)
    if nome == "era5":
        import edh_pipeline as P
        import edh_validazione as V
        extra = dict(retain_raw=False, completo=False) if risp else {}          # basso consumo: come nel notebook (RISPARMIA_RAM, ERA5_COMPLETA=False)
        r = P.run_era5_validation(zones, hist_window=hw, fut_window=fw, cache_dir=args.cache, pad_cells=args.pad_cells,
                                  ds_hist=ds["hist"], ds_fut=ds["fut"], ds_era5=ds["era5"], **extra)
        V.archivia(V.valida_da_confronto(r, etichette={"note": "bench"}), out_dir)
    elif nome == "cmcc":
        import edh_cmcc as C
        import edh_cmcc_windows as CW
        CW.apply()
        serie = CW.series_from_climate(clim)
        C.run_cmcc({"SSP3-7.0": serie}, hw, fw, out_dir, location="Bench")
    elif nome == "mappe_celle":
        import edh_gridmap as G
        cs = G.cell_stats(clim)
        G.save_stat_map(cs, out_dir / "mappa.html", gdf_user=zones, title="Bench")
        G.export_cell_stats(cs, out_dir)
    elif nome == "mappe_celle_indici":          # 7b con gli indici aggiuntivi (INDICI_NELLA_MAPPA) e classi per cella: indici + statistiche + pagina
        import edh_gridmap as G
        import edh_indici_nuovi as IN
        nuovi = IN.indici_nuovi_da_clim(clim)
        cs = G.cell_stats(clim, indici_nuovi=nuovi)
        G.save_stat_map(cs, out_dir / "mappa.html", gdf_user=zones, title="Bench")
        G.export_cell_stats(cs, out_dir)
    elif nome == "report_orario":
        import edh_report_vars as RV
        RV.variable_cards(clim, zones, outdir=str(out_dir), basemap=False, dpi=60, include_hourly=True)
    elif nome == "excel":
        import edh_excel as X
        X.export_excel({"climate": clim, "zones": zones}, str(out_dir / "bench.xlsx"), include_annual=True, include_hourly=("auto" if risp else True))      # basso: come EXCEL_ORARIO="automatico" del notebook
    elif nome == "indici_nuovi":
        import edh_indici_nuovi as IN
        IN.indici_nuovi_da_clim(clim)
    elif nome == "rischio":
        import edh_pipeline as P
        z = zones.copy()
        for k, v in dict(densita_ab_km2=4000.0, funzioni_sensibili=3.0, anziani_pct=22.0, impermeabilizzazione_pct=60.0, verde_pct=20.0, ombra_pct=20.0).items():
            z[k] = v
        P.run_risk(z, clim, hazard="caldo", hazard_cfg={"TXx": (0.5, (30, 45)), "tropical_nights": (0.5, (0, 60))}, with_sensitivity=True, sens_n=200)
    return {}


def lancia_tutto(args):
    """Lancia ogni fase in un processo separato e stampa la tabella."""
    righe = []
    for anni in args.lista_anni:
        subprocess.run([sys.executable, __file__, "--fase", "riempi_cache", "--anni", str(anni), "--cache", args.cache] + (["--celle", str(args.celle)] if args.celle else []), capture_output=True, text=True)
        for nome in args.lista_fasi:
            cmd = [sys.executable, __file__, "--fase", nome, "--anni", str(anni), "--modo", args.modo, "--cache", args.cache]
            if args.celle:
                cmd += ["--celle", str(args.celle)]
            r = subprocess.run(cmd, capture_output=True, text=True)
            ok = [l for l in r.stdout.splitlines() if l.startswith("RISULTATO ")]
            if ok:
                righe.append(json.loads(ok[-1][10:]))
            else:
                righe.append({"fase": nome, "anni": anni, "errore": (r.stderr or r.stdout)[-300:]})
            print(righe[-1], flush=True)
    return righe


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--fase", default=None)
    ap.add_argument("--anni", type=int, default=2)
    ap.add_argument("--modo", default="legacy", choices=["legacy", "basso"])
    ap.add_argument("--celle", type=int, default=None)
    ap.add_argument("--buffer-km", dest="buffer_km", type=float, default=2.5)
    ap.add_argument("--pad-cells", dest="pad_cells", type=int, default=1)
    ap.add_argument("--cache", default=None)
    ap.add_argument("--tracemalloc", action="store_true")
    ap.add_argument("--basemap", action="store_true", help="fasi con immagini: sfondo satellitare reale (richiede rete)")
    ap.add_argument("--tutto", action="store_true")
    ap.add_argument("--lista-anni", dest="lista_anni", type=int, nargs="*", default=[2, 10])
    ap.add_argument("--lista-fasi", dest="lista_fasi", nargs="*", default=["estrazione", "indicatori", "radiazione", "utci_orari_interi", "pipeline"])
    a = ap.parse_args()
    if a.cache is None:
        a.cache = tempfile.mkdtemp(prefix="bench_cache_")
    (lancia_tutto if a.tutto else fase)(a) if (a.tutto or a.fase) else ap.print_help()
