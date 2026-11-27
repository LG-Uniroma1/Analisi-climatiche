"""Orchestratore unico della pipeline EDH (clima -> indicatori -> rischio -> export).

Collega edh_contract, edh_climate, edh_risk_norm, edh_risk_sun e edh_windows_ranges
applicando i controlli del contratto a ogni passaggio (zone, finestre, griglia, indicatori, output).
"""
import json
import warnings
from pathlib import Path
import geopandas as gpd
from shapely.geometry import Point

import edh_contract as C
import edh_climate as E
import edh_risk_norm as N
import edh_risk_sun as S
import edh_windows_ranges as WR


def check_environment():
    """Verifica la coerenza tra i moduli caricati e il contratto edh_contract."""
    mods = {"E": E, "S": S, "WR": WR, "N": N}
    for key, modname in [("R", "edh_radiation"), ("W", "edh_weather_years"), ("SO", "edh_socio")]:
        try:
            mods[key] = __import__(modname)
        except ImportError:
            pass
    return C.verify_against_modules(mods)


def prepare_zones(zones_or_point, id_col="name", buffer_km=1.0, need_ev=False, ev_cols=None):
    """Normalizza l'input spaziale (GeoDataFrame, percorso file o punto (lat, lon)) in zone valide EPSG:4326 con zone_id."""
    if isinstance(zones_or_point, (str, Path)):
        z = E.zones_from_file(zones_or_point, id_col=id_col)
    elif isinstance(zones_or_point, tuple) and len(zones_or_point) == 2:
        lat, lon = float(zones_or_point[0]), float(zones_or_point[1])
        pt = gpd.GeoDataFrame({"zone_id": ["P01"]}, geometry=[Point(lon, lat)], crs=C.CRS)
        utm = pt.estimate_utm_crs()
        z = pt.to_crs(utm)
        z["geometry"] = z.geometry.buffer(float(buffer_km) * 1000.0)
        z = z.to_crs(C.CRS)
    elif isinstance(zones_or_point, gpd.GeoDataFrame):
        z = zones_or_point.copy()
        z = z.set_crs(C.CRS) if z.crs is None else z.to_crs(C.CRS)
        if (z.geom_type == "Point").all():
            utm = z.estimate_utm_crs()
            z = z.to_crs(utm)
            z["geometry"] = z.geometry.buffer(float(buffer_km) * 1000.0)
            z = z.to_crs(C.CRS)
        z = C.ensure_zone_id(z, id_col=id_col)
    else:
        raise TypeError("zones_or_point deve essere GeoDataFrame, percorso file o tupla (lat, lon)")
    C.check_zones(z, need_ev=need_ev, ev_cols=ev_cols)
    return z


def run_climate(zones, hist_window=(1995, 2014), fut_window=(2030, 2049), variables=None, mode="auto",
                token=None, cache_dir="/content/edh_cache", with_utci=False, thr=E.THR, land_only=False,
                max_gb=3.0, pad_cells=1, ds_hist=None, ds_fut=None, today=None):
    """Valida le finestre, estrae su bbox di copertura (AREA), calcola indicatori e verifica il contratto."""
    C.check_zones(zones)
    windows, win_info = N.make_windows(hist_window, fut_window, today=today)
    res_deg = E.RES_DEG.get(mode, E.RES_DEG["timeseries"]) if mode in E.RES_DEG else E.RES_DEG["timeseries"]
    bbox = C.extraction_bbox(zones, pad_cells=pad_cells, res_deg=res_deg)
    res = E.run_analysis(
        bbox, hist_window=windows[0], fut_window=windows[1], variables=variables, mode=mode,
        token=token, cache_dir=cache_dir, with_utci=with_utci, thr=thr, land_only=land_only,
        max_gb=max_gb, ds_hist=ds_hist, ds_fut=ds_fut,
    )
    C.check_res(res)
    C.check_extraction(zones, res["ind_h"])
    res["windows_info"] = win_info
    res["extraction_bbox"] = bbox
    return res


def run_risk(zones, res, hazard="caldo_sole", hazard_cfg=None, ev_spec=None, method="geometric",
             shade_col="ombra_pct", shade_default=0.0, shade_override=None,
             with_sensitivity=False, sens_n=500, sens_spread=0.4, sens_seed=0):
    """Calcola il rischio H x E x V normalizzato per zona e, se richiesto, la sensibilita Monte Carlo."""
    C.check_zones(zones)
    C.check_res(res)
    C.check_extraction(zones, res["ind_h"])
    risk = N.compute_risk_abs(
        zones, res, hazard=hazard, hazard_cfg=hazard_cfg, ev_spec=ev_spec, method=method,
        shade_col=shade_col, shade_default=shade_default, shade_override=shade_override,
    )
    sens = None
    if with_sensitivity:
        sens = N.sensitivity_abs(zones, risk, n=sens_n, spread=sens_spread, seed=sens_seed)
    return {"risk": risk, "sensitivity": sens}


def save_all(outdir, res, risk_out=None, env_checks=None):
    """Salva manifest del contratto, indicatori climatici, griglia delta e risultati di rischio."""
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    E.save_outputs(res, outdir=out)
    if risk_out is not None and risk_out.get("risk") is not None:
        E.save_risk(risk_out["risk"], sens=risk_out.get("sensitivity"), outdir=out)
    meta = {
        "contract": C.manifest(),
        "windows": res["windows"],
        "env_checks": env_checks if env_checks is not None else [],
    }
    (out / "pipeline_manifest.json").write_text(json.dumps(meta, indent=2, default=str), encoding="utf-8")
    return out


def run_pipeline(zones_or_point, hist_window=(1995, 2014), fut_window=(2030, 2049), hazard="caldo_sole",
                 hazard_cfg=None, ev_spec=None, method="geometric", shade_col="ombra_pct",
                 shade_default=0.0, shade_override=None, with_sensitivity=False, sens_n=500,
                 compute_risk_flag=True, outdir=None, id_col="name", buffer_km=1.0, **climate_kw):
    """Flusso completo end-to-end: verifica contratto -> zone -> clima -> rischio -> salvataggio."""
    env_checks = check_environment()
    errors = [x for x in env_checks if x["livello"] == "errore"]
    if errors:
        raise RuntimeError(f"Errori di contratto tra moduli: {errors}")
    for w in env_checks:
        if w["livello"] == "avviso":
            warnings.warn(w["messaggio"])
    zones = prepare_zones(zones_or_point, id_col=id_col, buffer_km=buffer_km)
    res = run_climate(zones, hist_window=hist_window, fut_window=fut_window, **climate_kw)
    risk_out = None
    if compute_risk_flag:
        risk_out = run_risk(
            zones, res, hazard=hazard, hazard_cfg=hazard_cfg, ev_spec=ev_spec, method=method,
            shade_col=shade_col, shade_default=shade_default, shade_override=shade_override,
            with_sensitivity=with_sensitivity, sens_n=sens_n,
        )
    saved = save_all(outdir, res, risk_out=risk_out, env_checks=env_checks) if outdir else None
    return {"zones": zones, "climate": res, "risk": risk_out, "env_checks": env_checks, "outdir": saved}
