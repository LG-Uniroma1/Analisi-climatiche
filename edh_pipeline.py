"""Orchestratore unico della pipeline EDH (clima -> radiazione -> indicatori -> rischio -> EPW -> export).

Collega edh_contract, edh_climate, edh_radiation, edh_risk_norm, edh_risk_sun, edh_windows_ranges e edh_weather_years
applicando i controlli del contratto a ogni passaggio (zone, finestre, griglia, indicatori, serie EPW, output).
"""
import json
import warnings
from pathlib import Path
import xarray as xr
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


def _attach_radiation(res, bbox, windows, token=None, cache_dir="/content/edh_cache", land_only=False,
                      with_utci=False, offset_min=-30, svf_shade=0.5, ds_std_hist=None, ds_std_fut=None):
    """Estrae i campi radiativi dal dataset standard, calcola gli indici al sole e li fonde in ind_h/ind_f."""
    import edh_radiation as R
    (h0, h1), (f0, f1) = windows
    rs_h, _ = R.extract_standard("historical", bbox, f"{h0}-01-01", f"{h1}-12-31", token=token,
                                 cache_dir=cache_dir, ds=ds_std_hist, land_only=land_only)
    rs_f, _ = R.extract_standard("SSP3-7.0", bbox, f"{f0}-01-01", f"{f1}-12-31", token=token,
                                 cache_dir=cache_dir, ds=ds_std_fut, land_only=land_only)
    f_h = R.radiation_fields(R.to_fine_grid(rs_h, res["raw_h"]))
    f_f = R.radiation_fields(R.to_fine_grid(rs_f, res["raw_f"]))
    d_h = R.add_sun_indices(E.compute_bio(E.derive(res["raw_h"])), f_h, offset_min=offset_min,
                            with_utci=with_utci, svf_shade=svf_shade)
    d_f = R.add_sun_indices(E.compute_bio(E.derive(res["raw_f"])), f_f, offset_min=offset_min,
                            with_utci=with_utci, svf_shade=svf_shade)
    sun_h = R.sun_indicators(d_h)
    sun_f = R.sun_indicators(d_f)
    res["ind_h"] = xr.merge([res["ind_h"], sun_h], compat="override")
    res["ind_f"] = xr.merge([res["ind_f"], sun_f], compat="override")
    res["delta"] = E.window_mean(res["ind_f"], f0, f1) - E.window_mean(res["ind_h"], h0, h1)
    res["table"] = E.summary_table(res["ind_h"], res["ind_f"], res["mask"], (h0, h1), (f0, f1))
    res["rad_h"], res["rad_f"] = f_h, f_f
    return res


def run_climate(zones, hist_window=(1995, 2014), fut_window=(2030, 2049), variables=None, mode="auto",
                token=None, cache_dir="/content/edh_cache", with_utci=False, with_radiation=False,
                offset_min=-30, svf_shade=0.5, thr=E.THR, land_only=False, max_gb=3.0, pad_cells=1,
                ds_hist=None, ds_fut=None, ds_std_hist=None, ds_std_fut=None, today=None):
    """Valida le finestre, estrae su bbox di copertura (AREA), calcola indicatori (e opzionalmente radiazione) e verifica il contratto."""
    C.check_zones(zones)
    windows, win_info = N.make_windows(hist_window, fut_window, today=today)
    res_deg = E.RES_DEG.get(mode, E.RES_DEG["timeseries"]) if mode in E.RES_DEG else E.RES_DEG["timeseries"]
    bbox = C.extraction_bbox(zones, pad_cells=pad_cells, res_deg=res_deg)
    res = E.run_analysis(
        bbox, hist_window=windows[0], fut_window=windows[1], variables=variables, mode=mode,
        token=token, cache_dir=cache_dir, with_utci=with_utci, thr=thr, land_only=land_only,
        max_gb=max_gb, ds_hist=ds_hist, ds_fut=ds_fut,
    )
    if with_radiation:
        res = _attach_radiation(
            res, bbox, windows, token=token, cache_dir=cache_dir, land_only=land_only,
            with_utci=with_utci, offset_min=offset_min, svf_shade=svf_shade,
            ds_std_hist=ds_std_hist, ds_std_fut=ds_std_fut,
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


def run_epw(raw_site, rad_site, site, outdir, selection="typical", offset_min=-30, pressure_pa=None,
            rad_kind="climate_dt", min_years=10, extreme_mode="hot", extreme_metric=None,
            radiation_tolerance=100, filename=None):
    """Genera file EPW (+ JSON QA e .sources.csv) da serie orarie di un singolo sito tramite edh_contract.weather_frame e edh_weather_years."""
    import edh_radiation as R
    import edh_weather_years as W

    d = E.derive(raw_site)
    f = R.radiation_fields(R.to_fine_grid(rad_site, raw_site), kind=rad_kind)
    geo = R.split_direct_diffuse(f, offset_min=offset_min)
    wf = C.weather_frame(d, f, geo, site_elev_m=site.elevation, pressure_pa=pressure_pa)
    local_df = W.normalize_time(wf, site.timezone, stamp=wf.attrs["stamp"])

    if selection == "typical":
        year_df, meta = W.typical_year(local_df, min_years=min_years)
    elif selection == "extreme":
        year_df, meta = W.extreme_year(local_df, mode=extreme_mode, metric=extreme_metric)
    else:
        raise ValueError("selection deve essere 'typical' o 'extreme'")

    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    epw_name = filename or f"{site.name.replace(' ', '_')}_{selection}.epw"
    epw_path = out / epw_name
    prov = {"selection": meta, "pressure_source": wf.attrs.get("pressure_source"), "contract": C.CONTRACT_VERSION}
    details = W.export_epw(year_df, site, epw_path, provenance=prov, radiation_tolerance=radiation_tolerance)
    return {"epw_path": epw_path, "weather_frame": wf, "year_frame": year_df, "details": details}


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
    """Flusso completo end-to-end: verifica contratto -> zone -> clima (+ radiazione) -> rischio -> salvataggio."""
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
