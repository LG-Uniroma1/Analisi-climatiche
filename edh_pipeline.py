# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Orchestratore unico della pipeline EDH (clima -> radiazione -> socio -> taratura -> rischio -> ERA5 -> EPW -> export).

Collega edh_contract, edh_climate, edh_radiation, edh_socio, edh_risk_calibration, edh_risk_norm, edh_risk_sun,
edh_windows_ranges, era5_compare e edh_weather_years applicando i controlli del contratto a ogni passaggio.
"""
import inspect
import warnings
from pathlib import Path
import numpy as np
import geopandas as gpd
from shapely.geometry import Point

import edh_contract as C
import edh_metadata as MD
import edh_performance as PF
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
        import edh_caricamento as CAR      # GeoPackage (layer), GeoJSON, Shapefile o ZIP; poligoni validi in EPSG:4326; colonna d'identificativo riconosciuta
        z = CAR.leggi_zone(zones_or_point, id_col=id_col)
        z = C.ensure_zone_id(z, id_col="name" if "name" in z.columns else id_col)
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


def enrich_zones_socio(zones, demo_source, total_col, elderly_col, impervious=None, tree_cover=None,
                       sensitive_official=None, sensitive_osm=None, dedupe_m=50, category_weights=None,
                       min_coverage=0.9):
    """Arricchisce le zone con demografia (popolazione, densita_ab_km2, anziani_pct), raster E/V e funzioni sensibili."""
    import edh_socio as SO
    C.check_zones(zones)
    demo = SO.zone_demography(zones, demo_source, total_col, elderly_col, id_col="zone_id", min_coverage=min_coverage)
    sens_gdf, sens_rep = SO.merge_sensitive(official=sensitive_official, osm=sensitive_osm, dedupe_m=dedupe_m)
    sens_df = SO.sensitive_counts(zones, sens_gdf, id_col="zone_id", category_weights=category_weights)
    tbl = SO.build_zone_table(zones, demo, impervious=impervious, tree_cover=tree_cover, sensitive=sens_df, id_col="zone_id")
    tbl = N.attach_density(tbl, demo, id_col="zone_id")
    tbl.attrs["sensitive_report"] = sens_rep
    ev_present = [c for c in ("densita_ab_km2", "anziani_pct", "impermeabilizzazione_pct", "verde_pct", "funzioni_sensibili") if c in tbl.columns]
    C.check_zones(tbl, need_ev=False, ev_cols=ev_present)
    return tbl


def calibrate_hazard(table, ahp_matrix=None, names=None, weights=None, lo_q=0.05, hi_q=0.95,
                     overrides=None, min_n=30, sat_flag=0.5, red_thr=0.9):
    """Calibra range e pesi del pericolo con edh_risk_calibration (AHP opzionale + quantili + diagnostica)."""
    import edh_risk_calibration as CAL
    cr = None
    if ahp_matrix is not None:
        if names is None:
            raise ValueError("Con ahp_matrix occorre passare names")
        w_s, cr = CAL.ahp_weights(ahp_matrix, names)
        weights = w_s.to_dict()
    if weights is None:
        raise ValueError("Passare weights oppure ahp_matrix + names")
    cfg = CAL.calibrate_cfg(table, weights, lo_q=lo_q, hi_q=hi_q, overrides=overrides, min_n=min_n)
    sat = CAL.saturation_report(table, cfg, flag=sat_flag)
    red = CAL.redundancy(table, list(cfg), thr=red_thr)
    return {"cfg": cfg, "cr": cr, "saturation": sat, "redundancy": red}


def _riassunto_cams(cams, rs_h, rs_f, offset_min):
    """Parte di edh_cams.esegui da tenere in res['cams'] (senza le serie orarie) con il confronto climatologico e l'effetto sulla Tmr per punto (non solleva)."""
    import edh_cams as CA
    r = {k: v for k, v in cams.items() if k != "serie"}
    r["confronto"], r["avvisi_confronto"] = {}, []
    if cams.get("stato") == "ok":
        try:
            r["confronto"], r["avvisi_confronto"] = CA.confronta_con_modello(cams, rs_h, rs_f, offset_min=30 if offset_min is None else offset_min)
        except Exception as ex:
            r["avvisi_confronto"] = [f"Confronto con il modello non riuscito ({type(ex).__name__}: {ex})"]
    return r


def _attach_radiation(res, bbox, windows, token=None, cache_dir="/content/edh_cache", land_only=False,
                      with_utci=False, offset_min=None, svf_shade=0.5, ds_std_hist=None, ds_std_fut=None, recorder=None, correzione=None, memoria_quota_mb=400.0, cams=None, albedo_zona=None, albedo_banda=None):
    """Estrae i campi radiativi dal dataset standard, calcola gli indicatori con il sole ANNO PER ANNO
    (edh_risk_sun.compute_sun_indicators: errore se i dati di radiazione validi sono meno del 99%, nessun NaN contato
    come 'sotto soglia') e li fonde in ind_h/ind_f con allineamento esatto (edh_risk_sun.merge_sun).
    Con with_utci=True l'UTCI e calcolato con la Tmr da radiazione (h_utci_sun_*, h_utci_shade_tmr_*).
    offset_min=None: +30 min per il Climate DT (edh_radiation.OFFSET_CLIMATE_DT).
    correzione (facoltativa): dizionario della correzione di quota per coppia (edh_quota_serie.calcola_clima_coppie, applicata): si calcolano anche gli indicatori
    con il sole per coppia, con t2m e d2m spostati di DT, uniti a correzione['ind_h'] e ['ind_f'].
    cams (facoltativo): risultato di edh_cams.esegui con stato 'ok' (e usa_curva True): la scomposizione diretta/diffusa usa la curva kd(kt) locale CAMS al posto di Erbs, con la STESSA curva per
    storico e futuro (R.kd_personalizzata, ripristinata sempre); il confronto climatologico con la GHI del modello e l'effetto sulla Tmr sono in res['cams']. Con stato diverso da 'ok'
    nulla cambia (Erbs) e res['cams'] porta solo lo stato e il messaggio.
    albedo_zona (facoltativo: dict zone_id -> albedo 0-1 di Sentinel-2, edh_albedo.prepara_zone): negli indicatori per coppia (con la correzione di quota applicata, oppure con DT = 0 se non lo e) la radiazione riflessa
    e albedo_zona x GHI al posto di quella implicita della cella; res['albedo_effetto'] = {applicata, motivo, tabella prima/dopo per zona (primo anno storico), anno}. Senza correzione di quota
    applicata si usano comunque le coppie con DT = 0 (edh_quota_serie.prepara_solo_albedo), a un costo in tempo dichiarato nel SAL.
    albedo_banda (facoltativo: dict basso/centro/alto -> dict zone_id -> albedo, edh_superfici.componi_albedo): la tabella del confronto prima/dopo ha anche la Tmr con la banda basso-alto della tabella per classe."""
    import edh_radiation as R
    import edh_cams as CA
    kd_fn = CA.funzione_kd(cams["curva"]) if cams and cams.get("stato") == "ok" and cams.get("curva") and cams.get("usa_curva", True) else None
    with PF.fase(recorder, "radiazione", with_utci=with_utci):
        (h0, h1), (f0, f1) = windows
        n_anni = (int(h1) - int(h0) + 1) + (int(f1) - int(f0) + 1)
        PF.pianifica("lettura", n_anni)                       # avanzamento a video (solo con un recorder con progresso)
        rs_h, _ = R.extract_standard("historical", bbox, f"{h0}-01-01", f"{h1}-12-31", token=token,
                                     cache_dir=cache_dir, ds=ds_std_hist, land_only=land_only)
        rs_f, _ = R.extract_standard("SSP3-7.0", bbox, f"{f0}-01-01", f"{f1}-12-31", token=token,
                                     cache_dir=cache_dir, ds=ds_std_fut, land_only=land_only)
        kw = dict(with_utci=with_utci, offset_min=offset_min, svf_shade=svf_shade)
        PF.pianifica("radiazione", n_anni * (2 if (correzione is not None and correzione.get("applicata")) else 1))
        with R.kd_personalizzata(kd_fn):
            sun_h = S.compute_sun_indicators(res["raw_h"], rs_h, **kw)
            sun_f = S.compute_sun_indicators(res["raw_f"], rs_f, **kw)
        res = S.merge_sun(res, sun_h, sun_f)
        if correzione is not None and correzione.get("applicata"):
            import edh_quota_serie as QS
            cp = correzione["coppie"]
            with R.kd_personalizzata(kd_fn):
                correzione["ind_h"] = QS.unisci_coppie(correzione["ind_h"], S.compute_sun_indicators(res["raw_h"], rs_h, coppie=cp, memoria_mb=memoria_quota_mb, albedo_zona=albedo_zona, **kw))
                correzione["ind_f"] = QS.unisci_coppie(correzione["ind_f"], S.compute_sun_indicators(res["raw_f"], rs_f, coppie=cp, memoria_mb=memoria_quota_mb, albedo_zona=albedo_zona, **kw))
            if albedo_zona:
                with R.kd_personalizzata(kd_fn):
                    tab, mot = S.effetto_albedo(res["raw_h"], rs_h, cp, albedo_zona, offset_min=offset_min, with_utci=with_utci, svf_shade=svf_shade, albedo_banda=albedo_banda)
                res["albedo_effetto"] = {"applicata": True, "motivo": mot, "tabella": tab, "anno": (tab.attrs.get("anno") if tab is not None else None)}
        elif albedo_zona:
            res["albedo_effetto"] = {"applicata": False, "tabella": None, "anno": None,
                                     "motivo": "l'albedo di Sentinel-2 entra negli indicatori per coppia zona-cella, ma le coppie non sono calcolabili (le zone non intersecano la griglia o il clima non e per area); resta l'albedo del modello"}
        if cams is not None:
            res["cams"] = _riassunto_cams(cams, rs_h, rs_f, offset_min)
        res["delta"] = E.window_mean(res["ind_f"], f0, f1) - E.window_mean(res["ind_h"], h0, h1)
        res["table"] = E.summary_table(res["ind_h"], res["ind_f"], res["mask"], (h0, h1), (f0, f1))
        return res


def run_climate(zones, hist_window=(1995, 2014), fut_window=(2030, 2049), variables=None, mode="auto",
                token=None, cache_dir="/content/edh_cache", with_utci=False, with_radiation=False,
                offset_min=None, svf_shade=0.5, thr=E.THR, land_only=False, max_gb=3.0, pad_cells=1,
                ds_hist=None, ds_fut=None, ds_std_hist=None, ds_std_fut=None, today=None, recorder=None, retain_raw=True,
                correzione_quota=False, quota_gradiente_k_km=None, memoria_quota_mb=400.0, cams=None, albedo_zona=None, albedo_banda=None):
    """Valida le finestre, estrae su bbox di copertura (AREA), calcola indicatori (e opzionalmente radiazione) e verifica il contratto.
    retain_raw=True (predefinito, contratto legacy): res['raw_h'] e res['raw_f'] sono Dataset in RAM. retain_raw=False (basso consumo, AC-11): sono edh_raw.RawAnnuale,
    riferimenti ai file annuali della cache letti un anno alla volta; gli indicatori sono identici e i consumatori (CMCC, Excel, report, mappe) leggono dal disco.

    with_utci=True: senza radiazione edh_climate calcola l'UTCI all'ombra (Tmr = T: h_utci_shade_ge*, utci_h_*); con
    with_radiation=True l'UTCI e calcolato solo con la Tmr da radiazione (h_utci_sun_*, h_utci_shade_tmr_*), per non
    calcolarlo due volte (e un calcolo costoso). offset_min=None: +30 min per i flussi del Climate DT.

    correzione_quota=True (predefinito False qui, True nel notebook con QUOTA_CORREGGI_T): correzione di quota con il metodo esatto per coppia (zona, cella)
    (edh_quota_serie): DT = -gradiente x (quota zona - quota cella) somma a t2m e d2m orari prima di ogni indicatore; il risultato e in res['correzione_quota']
    (con 'applicata', 'messaggio', 'tabella' per zona e gli indicatori per coppia 'ind_h' e 'ind_f'). Richiede la colonna quota_media_m delle zone e la quota reale della
    cella (orog o geopotenziale del dataset): altrimenti NON si applica e il messaggio lo dichiara. quota_gradiente_k_km: None = 6,5 K/km. memoria_quota_mb: budget per i lotti
    di coppie. Le cache dei risultati per coppia stanno in cache_dir/quota_serie. Gli indicatori per cella (mappe, Excel) non cambiano.

    cams: None (predefinito: Erbs, risultati invariati) o il risultato di edh_cams.esegui; con stato 'ok' e with_radiation=True la scomposizione diretta/diffusa usa la curva
    kd(kt) locale CAMS (stessa curva per storico e futuro) e res['cams'] ha confronto climatologico ed effetto; senza with_radiation e ignorato con un avviso.

    albedo_banda: None o dict basso/centro/alto -> dict zone_id -> albedo (tabella per classe, edh_superfici): solo per la sensibilita della Tmr nel confronto prima/dopo; non cambia gli indicatori.
    albedo_zona: None (albedo implicita del modello, invariato) o dict zone_id -> albedo di Sentinel-2 o della tabella per classe (edh_albedo): con with_radiation la Tmr, UTCI e WBGT per coppia (anche con DT = 0 se la correzione di quota non e applicata) usano la radiazione riflessa albedo_zona x GHI; confronto prima/dopo in res['albedo_effetto']. Senza with_radiation e ignorato con un avviso."""
    C.check_zones(zones)
    windows, win_info = N.make_windows(hist_window, fut_window, today=today)
    res_deg = E.RES_DEG.get(mode, E.RES_DEG["timeseries"]) if mode in E.RES_DEG else E.RES_DEG["timeseries"]
    bbox = C.extraction_bbox(zones, pad_cells=pad_cells, res_deg=res_deg)
    res = E.run_analysis(
        bbox, hist_window=windows[0], fut_window=windows[1], variables=variables, mode=mode,
        token=token, cache_dir=cache_dir, with_utci=(with_utci and not with_radiation), thr=thr, land_only=land_only,
        max_gb=max_gb, ds_hist=ds_hist, ds_fut=ds_fut, **({"recorder": recorder} if recorder is not None else {}),
        **({} if retain_raw else {"retain_raw": False}),
    )
    corr = None
    if correzione_quota:
        import edh_quota_serie as QS
        with PF.fase(recorder, "correzione_quota", with_utci=with_utci):
            PF.pianifica("correzione_quota", sum(int(w1) - int(w0) + 1 for (w0, w1) in windows))
            corr = QS.prepara(zones, res, True, QS.GRADIENTE_K_KM if quota_gradiente_k_km is None else quota_gradiente_k_km)
            if corr["applicata"]:
                corr = QS.calcola_clima_coppie(res, corr, thr, with_utci and not with_radiation, None, cache_dir=cache_dir, memoria_mb=memoria_quota_mb)
            if not corr["applicata"]:
                warnings.warn(corr["messaggio"])
    if albedo_zona and with_radiation and (corr is None or not corr.get("applicata")):
        # albedo di Sentinel-2 senza orografia: stesso percorso per coppia con DT = 0 (le temperature restano quelle della cella)
        import edh_quota_serie as QS
        with PF.fase(recorder, "albedo_coppie", with_utci=with_utci):
            PF.pianifica("correzione_quota", sum(int(w1) - int(w0) + 1 for (w0, w1) in windows))
            sa = QS.prepara_solo_albedo(zones, res, corr["messaggio"] if corr else "Correzione di quota non richiesta (QUOTA_CORREGGI_T = False).")
            if sa["applicata"]:
                corr = QS.calcola_clima_coppie(res, sa, thr, False, None, cache_dir=cache_dir, memoria_mb=memoria_quota_mb)
            else:
                warnings.warn(sa["messaggio"])
    if with_radiation:
        res = _attach_radiation(
            res, bbox, windows, token=token, cache_dir=cache_dir, land_only=land_only,
            with_utci=with_utci, offset_min=offset_min, svf_shade=svf_shade,
            ds_std_hist=ds_std_hist, ds_std_fut=ds_std_fut, correzione=corr, memoria_quota_mb=memoria_quota_mb, cams=cams, albedo_zona=albedo_zona, albedo_banda=albedo_banda,
            **({"recorder": recorder} if recorder is not None else {}),
        )
    if albedo_zona and not with_radiation:
        warnings.warn("albedo_zona ignorato: serve with_radiation=True (la radiazione riflessa esiste solo con la radiazione).")
        res["albedo_effetto"] = {"applicata": False, "tabella": None, "anno": None, "motivo": "radiazione disattivata (with_radiation=False): resta l'albedo del modello"}
    if cams is not None and not with_radiation:
        warnings.warn("cams ignorato: serve with_radiation=True (la scomposizione diretta/diffusa esiste solo con la radiazione).")
        res["cams"] = {"stato": "non_applicato", "messaggio": "CAMS non applicata: radiazione disattivata (with_radiation=False)."}
    if corr is not None:
        res["correzione_quota"] = corr
    C.check_res(res)
    C.check_extraction(zones, res["ind_h"])
    res["windows_info"] = win_info
    res["extraction_bbox"] = bbox
    return res


def run_risk_multi(zones, res, indici_nuovi=None, config=None, pesi_metodo="preimpostati", method=None, shade_col="ombra_pct", shade_default=0.0,
                   shade_override=None, with_sensitivity=False, sens_n=500, sens_spread=0.4, sens_seed=0, n_min_zone=5, limite_mc=0.5, recorder=None,
                   calibrazione=None, applica_calibrati=False):
    """Rischio del modello multi-sotto-indice (edh_rischio_sottoindici; rischio complessivo = solo caldo, pericoli diversi dal caldo a parte).
    config: configurazione dei pesi (edh_rischio_sottoindici.config_predefinita / da_namespace); pesi_metodo: preimpostati | uguali | entropia | critic | monte_carlo
    (edh_pesi_ottimizzazione). I pesi ottimizzati sono dichiarati in risk.attrs['pesi_metodo'] accanto ai preimpostati e, se il metodo li ha cambiati, il rischio con i soli
    preimpostati e in 'risk_preimpostati'. La sensibilita (with_sensitivity) perturba tutti i pesi con scarto sens_spread e seme sens_seed.
    calibrazione (risultato di edh_calibra_sottoindici.calibra_sottoindici, facoltativa): range calibrati sul campione ampio. Opt-in: con applica_calibrati=False (predefinito) il
    rischio usa i range preimpostati e quello con i calibrati e solo in 'risk_range_calibrati' (mai applicati in silenzio); con True il rischio usa i calibrati e quello coi
    preimpostati e in 'risk_range_preimpostati'. La sensibilita (Monte Carlo) usa i range in vigore. Un range impostato a mano in config non e sostituito. risk.attrs['calibrazione']
    dichiara tabella, campione, avvisi e se la calibrazione e applicata; senza calibrazione l'output e identico a prima.
    La correzione di quota (res['correzione_quota'], run_climate con correzione_quota=True) e usata automaticamente se applicata: vedere edh_rischio_sottoindici.prepara_contesto.
    Ritorna {'risk', 'sensitivity', 'pesi', 'risk_preimpostati', 'config_preimpostata', 'risk_range_preimpostati', 'risk_range_calibrati'}. Provato solo con dati sintetici."""
    import edh_rischio_sottoindici as RM
    import edh_pesi_ottimizzazione as OP
    _check_sens(sens_seed, sens_n, sens_spread)
    C.check_zones(zones)
    C.check_res(res)
    C.check_extraction(zones, res["ind_h"])
    cfg_pre = RM.valida_config(config if config is not None else RM.config_predefinita())
    cfg_cal, det_cal = None, None
    if calibrazione is not None:
        import edh_calibra_sottoindici as CS
        cfg_cal, det_cal = CS.applica(cfg_pre, calibrazione)
        for k in det_cal["utente"]:
            warnings.warn(f"calibrazione: il range di {k} e impostato a mano in config e non viene sostituito")
        if applica_calibrati:
            cfg_pre = cfg_cal
    with PF.fase(recorder, "rischio", modello="multi", pesi_metodo=pesi_metodo, zone=int(len(zones))):
        ctx = RM.prepara_contesto(zones, res, indici_nuovi, shade_col, shade_default, shade_override)
        cfg_usata, rap = OP.ottimizza(ctx, cfg_pre, pesi_metodo, method=method, n_min_zone=n_min_zone, n=sens_n, spread=sens_spread, seed=sens_seed, limite=limite_mc)
        for w in rap["avvisi"]:
            warnings.warn(w)
        risk = RM.calcola_rischio_multi(zones, res, indici_nuovi, config=cfg_usata, method=method, ctx=ctx)
        risk.attrs["pesi_metodo"] = rap
        risk.attrs["config_preimpostata"] = cfg_pre
        risk_pre = None
        if rap["applicato"]:
            risk_pre = RM.calcola_rischio_multi(zones, res, indici_nuovi, config=cfg_pre, method=method, ctx=ctx)
        risk_rp = risk_rc = None
        if calibrazione is not None:
            # il rischio con l'altro insieme di range (stessi pesi in vigore): serve solo per dichiararlo accanto, non per applicarlo
            ranges_cal = {k: (v[0], v[1]) for k, v in det_cal["applicati"].items()}
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                if applica_calibrati:
                    risk_rc = risk
                    risk_rp = RM.calcola_rischio_multi(zones, res, indici_nuovi, config=CS.con_range_preimpostati_selettivi(cfg_usata, ranges_cal), method=method, ctx=ctx)
                else:
                    risk_rp = risk
                    risk_rc = RM.calcola_rischio_multi(zones, res, indici_nuovi, config=RM.applica_override(cfg_usata, range_indicatori=ranges_cal), method=method, ctx=ctx)
            tab = calibrazione["tabella"].copy()
            tab["applicato"] = [bool(a) and k in det_cal["applicati"] for a, k in zip(tab["applicato"], tab["indicatore"])]
            tab["range_utente"] = tab["indicatore"].isin(det_cal["utente"])
            risk.attrs["calibrazione"] = {**{k: v for k, v in calibrazione.items() if k != "tabella"}, "tabella": tab, "applicata": bool(applica_calibrati),
                                          "applicati": {k: (v[0], v[1]) for k, v in det_cal["applicati"].items()},
                                          "range_prima": {k: (v[2], v[3]) for k, v in det_cal["applicati"].items()}, "range_utente": det_cal["utente"]}
    sens = None
    if with_sensitivity:
        with PF.fase(recorder, "sensibilita", n=sens_n, spread=sens_spread, seed=sens_seed):
            sens = OP.monte_carlo(ctx, cfg_usata, method, n=sens_n, spread=sens_spread, seed=sens_seed, limite=None)["sens"]
    return {"risk": risk, "sensitivity": sens, "pesi": rap, "risk_preimpostati": risk_pre, "config_preimpostata": cfg_pre,
            "risk_range_preimpostati": risk_rp, "risk_range_calibrati": risk_rc}


def run_era5_validation(zones, hist_window=(1995, 2014), fut_window=(2030, 2049), token=None,
                        cache_dir="/content/edh_cache", hour_blocks=1, ds_hist=None, ds_fut=None,
                        ds_era5=None, thr=E.THR, pad_cells=1, today=None, retain_raw=True, completo=True,
                        anni_max=10, blocco_anni=None, workers=1):
    """Esegue il confronto storico modello vs ERA5 e la correzione QDM tramite era5_compare.
    retain_raw=False (basso consumo, AC-11): i dati orari restano su disco e sono letti un anno alla volta (stessi risultati).
    completo=False (AC-11): SOLA validazione storica sull'area d'analisi: non estrae il futuro ne calcola la correzione QDM (restano None correction_effect/validation/raw_*);
    con la finestra storica identica i numeri di fields_m, fields_o, diag e indicator_bias sono quelli del confronto completo.
    Blocco 1: con completo=False anni_max (ERA5_ANNI_MAX, predefinito 10, None = tutti) limita la validazione agli ULTIMI anni della finestra storica (dichiarato in out['anni_validazione']);
    blocco_anni (None = automatico, allineato ai chunk) e workers (1 = scheduler sincrono) governano la lettura; prima di scaricare si stimano RAM (chunk reali) e disco."""
    import era5_compare as EC
    C.check_zones(zones)
    windows, win_info = N.make_windows(hist_window, fut_window, today=today)
    bbox = C.extraction_bbox(zones, pad_cells=pad_cells, res_deg=E.RES_DEG["timeseries"])
    out = EC.run_era5_comparison(
        bbox, hist_window=windows[0], fut_window=windows[1], token=token, cache_dir=cache_dir,
        hour_blocks=hour_blocks, ds_hist=ds_hist, ds_fut=ds_fut, ds_era5=ds_era5, thr=thr,
        **({} if retain_raw else {"retain_raw": False}), **({} if completo else {"completo": False, "anni_max": anni_max, "blocco_anni": blocco_anni, "workers": workers}),
    )
    out["windows_info"] = win_info
    out["qdm"] = stato_qdm(out)
    return out


def stato_qdm(era5_res):
    """Stato della correzione QDM per il report (out["qdm"] della pipeline, letto da edh_report_limiti): True solo se run_era5_validation l'ha calcolata
    (completo=True, ERA5_COMPLETA nel notebook), cioe se c'e la tabella correction_effect; con la sola validazione storica o senza risultato e False."""
    return bool(isinstance(era5_res, dict) and era5_res.get("correction_effect") is not None)


def _restamp_climate_dt_fluxes(raw_site, rad_site):
    """Porta i flussi del Climate DT alla convenzione 'ora che termina al timestamp' del contratto (edh_contract.STAMP='end').
    Nel Climate DT il flusso con timestamp t e la media sull'ora che INIZIA a t (t -> t+1 h); la temperatura e istantanea a t.
    Il flusso con timestamp t viene quindi riassegnato a t+1 h; la serie grezza viene ridotta alle ore coperte dai flussi
    (la prima ora resta senza flusso: nessun riempimento). Ritorna (raw_site ridotto, rad_site spostato)."""
    rs = rad_site.assign_coords(time=rad_site["time"] + np.timedelta64(1, "h"))
    t0, t1 = rs["time"].values[0], rs["time"].values[-1]
    return raw_site.sel(time=slice(t0, t1)), rs


def run_epw(raw_site, rad_site, site, outdir, selection="typical", offset_min=None, pressure_pa=None,
            rad_kind="climate_dt", min_years=10, extreme_mode="hot", extreme_metric=None,
            radiation_tolerance=100, filename=None, restamp_fluxes=None):
    """Genera file EPW (+ JSON QA e .sources.csv) da serie orarie di un singolo sito tramite edh_contract.weather_frame e edh_weather_years.

    Convenzione temporale: edh_contract.STAMP='end' (ogni valore riferito all'ora che termina al timestamp). I flussi del Climate DT
    sono riferiti all'ora che INIZIA al timestamp (verifica su Roma, luglio 2010): con rad_kind='climate_dt' vengono quindi
    spostati di +1 h (restamp_fluxes=None -> True) e la prima ora della serie, senza flusso, viene scartata. In questo caso la
    geometria solare usa offset -30 min. restamp_fluxes=False mantiene i flussi come sono (offset +30 min per il Climate DT).
    Per ERA5 (rad_kind='era5') non si sposta nulla e l'offset e -30 min. offset_min esplicito ha la precedenza."""
    import edh_radiation as R
    import edh_weather_years as W

    restamp = (rad_kind == "climate_dt") if restamp_fluxes is None else bool(restamp_fluxes)
    if restamp:
        raw_site, rad_site = _restamp_climate_dt_fluxes(raw_site, rad_site)
    if offset_min is None:
        offset_min = R.OFFSET_CLIMATE_DT if (rad_kind == "climate_dt" and not restamp) else R.OFFSET_ERA5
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
    prov = {"selection": meta, "pressure_source": wf.attrs.get("pressure_source"), "contract": C.CONTRACT_VERSION,
            "fluxes_restamped_plus_1h": restamp, "solar_offset_min": offset_min}
    details = W.export_epw(year_df, site, epw_path, provenance=prov, radiation_tolerance=radiation_tolerance)
    return {"epw_path": epw_path, "weather_frame": wf, "year_frame": year_df, "details": details}


def save_all(outdir, res, risk_out=None, env_checks=None, run_id=None, params=None, extra_artifacts=None):
    """Salva indicatori climatici, griglia delta, risultati di rischio e il manifest unico (edh_metadata.build_manifest: schema_version, run_id, parametri senza token,
    risk_status, pesi del rischio e sensibilita se calcolati). Il manifest e nuovo a ogni chiamata (nessun dato ereditato) e si scrive in modo atomico."""
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    E.save_outputs(res, outdir=out)
    if risk_out is not None and risk_out.get("risk") is not None:
        E.save_risk(risk_out["risk"], sens=risk_out.get("sensitivity"), outdir=out)
        pe = MD.ev_diag_table(risk_out["risk"])
        if pe is not None:
            pe.to_csv(out / "pesi_effettivi_zone.csv", index=False)
    files = sorted(f.name for f in out.iterdir() if f.is_file() and f.name != "pipeline_manifest.json" and not f.name.endswith(".tmp"))
    man = MD.build_manifest(res, risk_out=risk_out, env_checks=env_checks, run_id=run_id, params=params, contract=C.manifest(), artifacts=sorted(set(files) | set(extra_artifacts or [])))
    MD.write_json_atomic(out / "pipeline_manifest.json", man)
    return out


def _check_sens(sens_seed, sens_n, sens_spread):
    """Valida i parametri della sensibilita Monte Carlo prima di ogni calcolo: seed intero non negativo, sens_n intero positivo, sens_spread numero finito positivo."""
    if isinstance(sens_seed, bool) or not isinstance(sens_seed, (int, np.integer)) or sens_seed < 0:
        raise ValueError(f"sens_seed deve essere un intero >= 0 (ricevuto {sens_seed!r})")
    if isinstance(sens_n, bool) or not isinstance(sens_n, (int, np.integer)) or sens_n < 1:
        raise ValueError(f"sens_n deve essere un intero >= 1 (ricevuto {sens_n!r})")
    if isinstance(sens_spread, bool) or not isinstance(sens_spread, (int, float, np.integer, np.floating)) or not np.isfinite(sens_spread) or sens_spread <= 0:
        raise ValueError(f"sens_spread deve essere un numero > 0 (ricevuto {sens_spread!r})")


def _check_params(climate_kw):
    """Valida prima di qualunque download gli argomenti del clima: devono essere noti a run_climate."""
    pars = inspect.signature(run_climate).parameters
    if not any(p.kind is inspect.Parameter.VAR_KEYWORD for p in pars.values()):
        ignoti = sorted(set(climate_kw) - set(pars))
        if ignoti:
            raise TypeError(f"Argomenti sconosciuti per il clima: {ignoti}. Validi: {sorted(pars)}")


def run_pipeline(zones_or_point, hist_window=(1995, 2014), fut_window=(2030, 2049), outdir=None, id_col="name", buffer_km=1.0, recorder=None, **climate_kw):
    """Flusso climatico end-to-end: verifica contratto -> zone -> clima (+ radiazione) -> salvataggio. Il rischio non si calcola qui: e quello a sotto-indici
    (run_risk_multi, sezione 6d del notebook); il rischio a pericolo unico (run_risk, hazard_cfg, sensibilita sens_*) e stato rimosso il 10/12/2026.
    recorder: ExecutionRecorder facoltativo; senza, ne viene creato uno e, con outdir, scritto performance.json (run_id, tempi per fase, cache hit/miss, senza token; scritto anche
    se l'esecuzione fallisce). Gli altri argomenti (climate_kw) vanno a run_climate: i nomi sconosciuti sono rifiutati prima di ogni download."""
    _check_params(climate_kw)
    env_checks = check_environment()
    errors = [x for x in env_checks if x["livello"] == "errore"]
    if errors:
        raise RuntimeError(f"Errori di contratto tra moduli: {errors}")
    for w in env_checks:
        if w["livello"] == "avviso":
            warnings.warn(w["messaggio"])
    rec = recorder if recorder is not None else PF.ExecutionRecorder()
    run_id = rec.run_id
    params = dict(hist_window=hist_window, fut_window=fut_window, id_col=id_col, buffer_km=buffer_km, climate=climate_kw)
    try:
        with rec.fase("zone"):
            zones = prepare_zones(zones_or_point, id_col=id_col, buffer_km=buffer_km)
        res = run_climate(zones, hist_window=hist_window, fut_window=fut_window, recorder=rec, **climate_kw)
        risk_out = None
        with rec.fase("export"):
            saved = save_all(outdir, res, risk_out=risk_out, env_checks=env_checks, run_id=run_id, params=params, extra_artifacts=["performance.json"]) if outdir else None
        if outdir:
            rec.salva(outdir)
    except BaseException:
        if outdir:
            try:
                rec.salva(outdir)
            except Exception:
                pass
        raise
    return {"zones": zones, "climate": res, "risk": risk_out, "env_checks": env_checks, "outdir": saved, "run_id": run_id}
