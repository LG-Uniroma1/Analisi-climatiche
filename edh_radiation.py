# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Correzioni a edh_climate.py + integrazione di radiazione e temperatura superficiale (Climate DT standard / ERA5).
Uso:  import edh_climate as E; import era5_compare as C; import edh_radiation as R   (R applica le correzioni all'import)"""
import contextlib, os, warnings
import numpy as np
import pandas as pd
import xarray as xr
import edh_climate as E
import edh_wbgt_liljegren as WL
import edh_cronometri as _CR

SIGMA = 5.670374419e-8
S0 = 1361.0
STD_PATTERN = "IFS-NEMO-{exp}-sfc-hourly-standard-v0"
STD_EXP = {"historical": "hist", "SSP3-7.0": "SSP3-7.0", "control": "cont"}
# avg_sdirswrf (diretta) non esiste nel dataset standard (verificato su Earth Data Hub): la diretta si stima con Erbs.
# Se in futuro comparisse, radiation_fields la usa (aggiungerla qui).
STD_WANTED = ["skt", "avg_sdswrf", "avg_sdlwrf", "avg_snswrf", "avg_snlwrf", "avg_tdswrf", "tcc"]
ERA5_RAD = ["ssrd", "strd", "ssr", "str", "fdir", "skt"]       # J m-2 accumulati nell'ora (da verificare su Earth Data Hub)
# Climate DT: il flusso medio al timestamp t si riferisce all'ora successiva (t -> t+1h); su Roma, 1-5 luglio 2010, la correlazione
# ghi/cos(zenit) e massima con offset +30 (0.9965) contro -30 (0.955). ERA5 resta a -30 (accumulo dell'ora precedente).
OFFSET_CLIMATE_DT = 30
OFFSET_ERA5 = -30


# =========================== 1. CORREZIONI A edh_climate ===========================
def _plan_request(gdf, variables, start, end, mode="auto", max_gb=3.0, maps_min_cells=100):
    """mode: 'auto' | 'timeseries' | 'maps' (entrambe ~0.044 gradi, chunking diverso) | 'standard' (~0.35 gradi, piu variabili).
    auto: punti o poche celle -> 'timeseries'; molte celle -> 'maps'. 'standard' solo se richiesto."""
    variables = variables or getattr(E, "CORE_VARS", ["t2m", "d2m", "u10", "v10", "avg_tprate"])
    hours = int((pd.Timestamp(end) - pd.Timestamp(start)).total_seconds() / 3600) + 24

    def cells(res):
        if E.is_points(gdf):
            return len(gdf)
        w, s, e, n = gdf.total_bounds
        return max(1, int(np.ceil((e - w) / res + 2)) * int(np.ceil((n - s) / res + 2)))

    gb = lambda m: cells(E.RES_DEG[m]) * hours * len(variables) * 4 / 1e9
    chosen = mode
    if mode == "auto":
        chosen = "timeseries" if cells(E.RES_DEG["timeseries"]) < maps_min_cells else "maps"
    plan = dict(mode=chosen, hours=hours, cells=cells(E.RES_DEG[chosen]), est_gb=round(gb(chosen), 3),
                gb_fine=round(gb("timeseries"), 3), gb_standard=round(gb("standard"), 3))
    if plan["est_gb"] > max_gb:
        warnings.warn(f"Volume stimato {plan['est_gb']} GB > {max_gb} GB (alta risoluzione). "
                      f"Con mode='standard' ~{plan['gb_standard']} GB, ma a risoluzione ~0.35 gradi: riduci anche periodo o variabili.")
    if chosen == "standard":
        warnings.warn("Dataset 'standard': risoluzione ~0.35 gradi (misurata su Earth Data Hub: 0.352 x 0.352): "
                      "i punti usano la cella piu vicina (fino a ~20 km di distanza).")
    return plan


def _open_edh(experiment="SSP3-7.0", mode="timeseries", token=None):
    token = token or os.environ.get("EDH_TOKEN")
    if not token:
        raise ValueError("Token EDH mancante: imposta EDH_TOKEN nei Secrets di Colab.")
    if mode == "standard":
        name = STD_PATTERN.format(exp=STD_EXP.get(experiment, experiment))
    else:
        name = E.DATASET_PATTERN.format(exp=E.EXPERIMENTS[experiment], mode=mode)
    url = f"https://edh:{token}@api.earthdatahub.destine.eu/climate-dt-2/{name}.zarr"
    return E.standardize(xr.open_dataset(url, chunks={}, engine="zarr", zarr_format=3))


def _open_era5(token=None, gdf=None, margine_celle=2):
    """Apre ERA5 (zarr_format=3). Stessa firma di era5_compare.open_era5: con gdf ritaglia all'area (piu margine_celle) prima di standardize."""
    import era5_compare as C
    token = token or os.environ.get("EDH_TOKEN")
    if not token:
        raise ValueError("Token EDH mancante (EDH_TOKEN).")
    ds = xr.open_dataset(C.ERA5_URL.format(token=token), chunks={}, engine="zarr", zarr_format=3)
    if gdf is not None:
        import edh_era5_memoria as EM
        ds = EM.sottoseleziona(ds, gdf, margine_celle)
    return E.standardize(ds)


def apply_fixes():
    """Correzioni: (1) 'maps' alta risoluzione ha la stessa griglia di 'timeseries' (~0.044), la variante grossolana e 'standard';
    (2) plan_request: scelta auto timeseries/maps per numero di celle; (3) open_edh supporta 'standard'; (4) ERA5 con zarr_format=3."""
    E.RES_DEG = {"timeseries": 0.044, "maps": 0.044, "standard": 0.35}   # 0.35 = valore piu cautelativo per la stima dei volumi
    E.plan_request = _plan_request
    E.open_edh = _open_edh
    try:
        import era5_compare as C
        C.open_era5 = _open_era5
    except ImportError:
        pass
    return True


# =========================== 2. DATI STANDARD / ERA5 ===========================
def _gia_in_cache(experiment, gdf, want, start, end, mode, cache_dir):
    """True se edh_cache e attivo e tutti gli anni e le variabili richiesti sono gia nell'indice: allora il dataset remoto non si apre (nessun accesso alla rete)."""
    try:
        import edh_cache as K
        if E.extract is not K.extract or E.is_points(gdf) or K.RISCARICA:
            return False
        return K.piano(experiment, gdf, want, start, end, mode, cache_dir)["anni_da_scaricare"] == 0
    except Exception:
        return False


def extract_standard(experiment, gdf, start, end, variables=None, token=None, cache_dir="/content/edh_cache", ds=None,
                     land_only=False, solo_scarico=False):
    """Radiazione e skt dal Climate DT standard. Le variabili assenti nel dataset vengono segnalate e ignorate.
    solo_scarico=True (cella 6-1): scarica in cache quanto manca e ritorna (None, None) senza leggere i dati (richiede edh_cache attivo)."""
    want = list(variables or STD_WANTED)
    if ds is None and _gia_in_cache(experiment, gdf, want, start, end, "standard", os.path.join(cache_dir, "std")):
        have = want                                           # tutto in cache: nessuna apertura del dataset remoto
    else:
        ds = ds if ds is not None else E.open_edh(experiment, "standard", token)
        have = [v for v in want if v in ds.data_vars]
        if set(want) - set(have):
            warnings.warn(f"Variabili non presenti nel dataset standard: {sorted(set(want) - set(have))}")
        if not have:
            raise ValueError(f"Nessuna variabile richiesta presente. Disponibili: {list(ds.data_vars)}")
    raw, mask, plan = E.extract(experiment, gdf, variables=have, start=start, end=end, mode="standard", token=token,
                                cache_dir=os.path.join(cache_dir, "std"), ds=ds, land_only=land_only, **({"solo_scarico": True} if solo_scarico else {}))
    return raw, mask


def era5_radiation_raw(gdf, start, end, token=None, cache_dir="/content/edh_cache", ds=None, land_only=False):
    if ds is None and _gia_in_cache("ERA5", gdf, list(ERA5_RAD), start, end, "timeseries", os.path.join(cache_dir, "era5rad")):
        have = list(ERA5_RAD)                                 # tutto in cache: nessun accesso alla rete
    else:
        ds = ds if ds is not None else _open_era5(token)
        have = [v for v in ERA5_RAD if v in ds.data_vars]
        if set(ERA5_RAD) - set(have):
            warnings.warn(f"Variabili ERA5 assenti: {sorted(set(ERA5_RAD) - set(have))}")
    raw, mask, _ = E.extract("ERA5", gdf, variables=have, start=start, end=end, mode="timeseries",
                             cache_dir=os.path.join(cache_dir, "era5rad"), ds=ds, land_only=land_only)
    return raw, mask


def dichiarazione_risoluzione(rad=None, fine=None):
    """Dichiarazione (dict, salvabile nel manifest e nel report) di risoluzione nativa, ricampionamento e natura delle variabili radiative.
    La radiazione viene dal Climate DT 'standard' (~0.35 gradi) e porta sulla griglia fine (~0.044) con interpolazione lineare: la griglia fine NON aggiunge
    informazione radiativa a scala di cella, e la radiazione e modellata (non osservata). rad/fine (Dataset o DataArray) servono a misurare le griglie reali."""
    def passo(x, d):
        try:
            v = np.asarray(x[d].values, dtype=float)
            return round(float(np.abs(np.diff(np.sort(v))).mean()), 4) if len(v) > 1 else None
        except Exception:
            return None
    nat = passo(rad, "latitude") if rad is not None else None
    fin = passo(fine, "latitude") if fine is not None else None
    return {"sorgente": "Climate DT standard (IFS-NEMO, orario)", "risoluzione_nativa_gradi": nat if nat is not None else E.RES_DEG["standard"],
            "risoluzione_nativa_misurata": nat is not None, "griglia_fine_gradi": fin if fin is not None else E.RES_DEG["timeseries"],
            "ricampionamento": "interpolazione lineare in latitudine e longitudine sulla griglia fine; tempo: istante piu vicino entro 31 minuti",
            "variabili": {k: "modellata (non osservata)" for k in STD_WANTED},
            "diretta": "stimata con Erbs (avg_sdirswrf assente nel dataset standard)",
            "avvertenza": "il ricampionamento non aumenta la risoluzione informativa della radiazione: le differenze tra celle fini dipendono dalle altre variabili e dall'interpolazione"}


def to_fine_grid(rad, fine):
    """Porta i campi radiativi (griglia standard) sulla griglia fine e sull'asse dei tempi di `fine`."""
    r = rad.reindex(time=fine.time, method="nearest", tolerance=pd.Timedelta("31min")) if "time" in rad.dims else rad
    if "site" in fine.dims or "latitude" not in fine.dims:
        return r
    r = r.sortby("latitude").sortby("longitude")
    if r.sizes.get("latitude", 0) >= 2 and r.sizes.get("longitude", 0) >= 2:
        return r.interp(latitude=fine.latitude, longitude=fine.longitude, method="linear",
                        kwargs={"fill_value": "extrapolate"})
    return r.reindex(latitude=fine.latitude, longitude=fine.longitude, method="nearest")


# =========================== 3. CAMPI RADIATIVI ===========================
def radiation_fields(rad, kind="climate_dt", t_c=None):
    """Campi in W m-2: ghi (SW giu), refl (SW riflessa), ld (LW giu), lu (LW su), toa (TOA giu, se presente),
    dirh (diretta orizzontale, se presente), skt_c, tcc. kind: 'climate_dt' (flussi medi, W m-2) | 'era5' (J m-2 /3600)."""
    o = xr.Dataset(coords=rad.coords)
    if kind == "climate_dt":
        o["ghi"] = rad["avg_sdswrf"].clip(min=0)
        if "avg_snswrf" in rad: o["refl"] = (rad["avg_sdswrf"] - rad["avg_snswrf"]).clip(min=0)
        o["ld"] = rad["avg_sdlwrf"]
        if "avg_snlwrf" in rad: o["lu"] = rad["avg_sdlwrf"] - rad["avg_snlwrf"]
        if "avg_tdswrf" in rad: o["toa"] = rad["avg_tdswrf"].clip(min=0)
        if "avg_sdirswrf" in rad: o["dirh"] = rad["avg_sdirswrf"].clip(min=0)
    else:
        o["ghi"] = (rad["ssrd"] / 3600.0).clip(min=0)
        if "ssr" in rad: o["refl"] = ((rad["ssrd"] - rad["ssr"]) / 3600.0).clip(min=0)
        o["ld"] = rad["strd"] / 3600.0
        if "str" in rad: o["lu"] = (rad["strd"] - rad["str"]) / 3600.0
        if "fdir" in rad: o["dirh"] = (rad["fdir"] / 3600.0).clip(min=0)
    if "skt" in rad:
        o["skt_c"] = rad["skt"] - 273.15
        if "lu" in o:                              # controllo del segno: Lu deve essere ~ sigma*skt^4
            ratio = float((o["lu"] / (SIGMA * rad["skt"] ** 4)).median())
            if not 0.7 < ratio < 1.3:
                warnings.warn(f"Lu/(sigma*skt^4)={ratio:.2f} fuori range: controllare convenzione di segno dei flussi netti.")
    if "tcc" in rad: o["tcc"] = rad["tcc"]
    return o


def solar_geometry(time, lat, lon, offset_min=-30):
    """cos(zenith) e elevazione (gradi) a meta dell'intervallo di media. offset_min=-30: flusso riferito all'ora che termina al timestamp
    (convenzione accumuli ERA5); per il Climate DT usare +30 (OFFSET_CLIMATE_DT: ora che inizia al timestamp, verificato con check_solar_timing)."""
    t = pd.DatetimeIndex(time) + pd.Timedelta(minutes=offset_min)
    doy = t.dayofyear.values.astype(float)
    hr = (t.hour.values + t.minute.values / 60.0).astype(float)
    g = 2 * np.pi / 365.0 * (doy - 1 + (hr - 12) / 24.0)
    decl = (0.006918 - 0.399912 * np.cos(g) + 0.070257 * np.sin(g) - 0.006758 * np.cos(2 * g)
            + 0.000907 * np.sin(2 * g) - 0.002697 * np.cos(3 * g) + 0.00148 * np.sin(3 * g))
    eqt = 229.18 * (0.000075 + 0.001868 * np.cos(g) - 0.032077 * np.sin(g) - 0.014615 * np.cos(2 * g)
                    - 0.040849 * np.sin(2 * g))
    lat, lon = np.atleast_1d(np.asarray(lat, float)), np.atleast_1d(np.asarray(lon, float))
    return decl, eqt, hr, lat, lon


def cos_zenith(da_like, offset_min=-30):
    """DataArray cos(zenith) con le stesse coordinate (time e lat/lon o sito) di da_like."""
    t = da_like["time"].values
    decl, eqt, hr, _, _ = solar_geometry(t, 0, 0, offset_min)
    lat = da_like["req_lat"] if "req_lat" in da_like.coords else da_like["latitude"]
    lon = da_like["req_lon"] if "req_lon" in da_like.coords else da_like["longitude"]
    D = xr.DataArray(decl, coords={"time": da_like["time"]}, dims="time")
    Q = xr.DataArray(eqt, coords={"time": da_like["time"]}, dims="time")
    H = xr.DataArray(hr, coords={"time": da_like["time"]}, dims="time")
    tst = H * 60 + Q + 4 * lon                            # tempo solare vero [min] (UTC)
    ha = np.deg2rad(tst / 4.0 - 180.0)
    la = np.deg2rad(lat)
    cz = np.sin(la) * np.sin(D) + np.cos(la) * np.cos(D) * np.cos(ha)
    return cz.clip(-1, 1)


def check_solar_timing(ghi, offsets=(-60, -30, 0, 30, 60)):
    """Quale offset (min) allinea meglio ghi con cos(zenith)? Guida la scelta di offset_min. ghi: DataArray serie (time[, site])."""
    rows = []
    for off in offsets:
        cz = cos_zenith(ghi, off).clip(min=0)
        a, b = ghi.values.ravel(), cz.broadcast_like(ghi).values.ravel()
        ok = np.isfinite(a) & np.isfinite(b)
        rows.append(dict(offset_min=off, corr=float(np.corrcoef(a[ok], b[ok])[0, 1])))
    return pd.DataFrame(rows).sort_values("corr", ascending=False)


def erbs_diffuse_fraction(kt):
    kt = kt.clip(0, 1)
    mid = 0.9511 - 0.1604 * kt + 4.388 * kt**2 - 16.638 * kt**3 + 12.336 * kt**4
    return xr.where(kt <= 0.22, 1 - 0.09 * kt, xr.where(kt <= 0.80, mid, 0.165))


KD_FN = None   # frazione diffusa kd(kt) alternativa a Erbs (curva locale da CAMS, edh_cams.funzione_kd); None = Erbs (comportamento storico)


@contextlib.contextmanager
def kd_personalizzata(fn):
    """Imposta temporaneamente KD_FN (come funzione di kt, DataArray -> DataArray) e la ripristina sempre; fn=None lascia Erbs."""
    global KD_FN
    prec = KD_FN
    KD_FN = fn
    try:
        yield
    finally:
        KD_FN = prec


def split_direct_diffuse(f, offset_min=-30):
    """Da ghi (e toa se presente) a: cosz, elev, dir_h (diretta orizzontale), dif (diffusa), bni (normale al fascio).
    Se f contiene 'dirh' (diretta misurata/modellata) la usa, altrimenti separa con la curva kd(kt) di KD_FN (locale, da CAMS) se impostata, o con Erbs."""
    cz = cos_zenith(f["ghi"], offset_min)
    elev = np.degrees(np.arcsin(cz.clip(-1, 1)))
    day = cz > 0.05
    if "toa" in f:
        i0h = f["toa"]
    else:
        doy = pd.DatetimeIndex(f["time"].values).dayofyear.values
        e0 = xr.DataArray(1 + 0.033 * np.cos(2 * np.pi * doy / 365.0), coords={"time": f["time"]}, dims="time")
        i0h = S0 * e0 * cz.clip(min=0)
    kt = xr.where(day & (i0h > 1), (f["ghi"] / i0h.where(i0h > 1)), 0.0).clip(0, 1.2)
    if "dirh" in f:
        dirh = xr.where(day, f["dirh"], 0.0)
        dif = (f["ghi"] - dirh).clip(min=0)
    else:
        kd = erbs_diffuse_fraction(kt) if KD_FN is None else KD_FN(kt).clip(0, 1)
        dif = xr.where(day, kd * f["ghi"], f["ghi"])
        dirh = (f["ghi"] - dif).clip(min=0)
    bni = xr.where(day, dirh / cz.where(day), 0.0).clip(max=1.2 * S0)
    return xr.Dataset({"cosz": cz, "elev": elev, "kt": kt, "dirh": dirh, "dif": dif, "bni": bni})


# =========================== 4. TEMPERATURA MEDIA RADIANTE E INDICI CON IL SOLE ===========================
@_CR.cronometrata("tmr")
def mean_radiant_temperature(f, geo, t_c, shade=False, svf=1.0, alpha_k=0.7, eps_p=0.97):
    """Tmr (degC) di una persona in piedi (Thorsson et al. 2007, sintesi a 6 direzioni, campo aperto o 'ombra' con fattore di vista del cielo).
    S = a_k*[0.5*(D+R) + fp*BNI] + eps_p*0.5*(Ld+Lu);  Tmr = (S/(eps_p*sigma))^0.25 - 273.15.
    Non include ostacoli (edifici, alberi): per i canyon urbani servono SVF e geometria (es. SOLWEIG)."""
    tk = t_c + 273.15
    refl = f["refl"] if "refl" in f else 0.2 * f["ghi"]
    lu = f["lu"] if "lu" in f else eps_p * SIGMA * (f["skt_c"] + 273.15) ** 4 if "skt_c" in f else SIGMA * tk**4
    ld = f["ld"]
    dif = geo["dif"]
    if shade:
        ld = svf * ld + (1 - svf) * 0.95 * SIGMA * tk**4
        dif, dire = svf * dif, 0.0
    else:
        el = geo["elev"].clip(0, 90)
        fp = 0.308 * np.cos(np.deg2rad(el * (0.998 - el**2 / 50000.0)))
        dire = fp * geo["bni"]
    S = alpha_k * (0.5 * (dif + refl) + dire) + eps_p * 0.5 * (ld + lu)
    return ((S / (eps_p * SIGMA)) ** 0.25 - 273.15).rename("tmr_shade" if shade else "tmr_sun")


def globe_temperature(t_c, tmr, wind10, d=0.15, eps_g=0.95):
    """Globo (ISO 7726) da Tmr e vento (10 m, limitato >= 0.3 m/s): risolve Tg^4 + c*(Tg - Ta) = Tmr^4 con Newton."""
    c = 1.1e8 * wind10.clip(min=0.3) ** 0.6 / (eps_g * d ** 0.4)
    tmrk, tak = tmr + 273.15, t_c + 273.15
    tg = 0.5 * (tmrk + tak)
    for _ in range(12):
        tg = tg - (tg**4 + c * (tg - tak) - tmrk**4) / (4 * tg**3 + c)
    return (tg - 273.15).rename("globe")


def wbgt_outdoor_approx(t_c, rh, wind10, tmr):
    """WBGT all'aperto (ISO 7243: 0.7 Tnw + 0.2 Tg + 0.1 Ta) con Tnw ~ bulbo umido psicrometrico (Stull): APPROSSIMAZIONE che
    sottostima l'effetto del sole su Tnw; usare per confronti relativi e verificare con un modello completo (es. Liljegren)."""
    twb = E.wet_bulb_stull(t_c, rh)
    tg = globe_temperature(t_c, tmr, wind10)
    return (0.7 * twb + 0.2 * tg + 0.1 * t_c).rename("wbgt_sun")


def wbgt_sun(d, f, geo):
    """WBGT al sole con il metodo di edh_wbgt_liljegren.metodo_corrente(): «liljegren» (predefinito: bilancio di energia di globo e bulbo umido naturale con ghi,
    diretta orizzontale e coseno dello zenit; albedo del suolo = alb_zona di f se WBGT_ALBEDO_SUOLO e la zona ha un'albedo, altrimenti 0,45; pressione dalla quota orog se presente) oppure «approssimato» (wbgt_outdoor_approx, da Tmr)."""
    if WL.metodo_corrente() == "liljegren":
        alb = f["alb_zona"] if (WL.albedo_suolo_attiva() and "alb_zona" in f) else None   # albedo di zona (Sentinel-2 o tabella, da edh_albedo.applica_albedo); altrimenti 0,45 di Liljegren
        return WL.wbgt_xr(d["t2m_c"], d["rh"], d["wind10"], ghi=f["ghi"], dirh=geo["dirh"], cosz=geo["cosz"], quota=d["orog"] if "orog" in d else None, nome="wbgt_sun", alb_suolo=alb)
    return wbgt_outdoor_approx(d["t2m_c"], d["rh"], d["wind10"], d["tmr_sun"])


def add_sun_indices(d, f, offset_min=-30, with_utci=True, svf_shade=0.5):
    """d: Dataset di E.derive(raw) (t2m_c, rh, wind10 ...); f: radiation_fields su griglia di d. Aggiunge tmr_sun, tmr_shade, wbgt_sun,
    utci_sun, utci_shade_tmr (UTCI con Tmr)."""
    geo = split_direct_diffuse(f, offset_min)
    d = d.copy()
    d["tmr_sun"] = mean_radiant_temperature(f, geo, d["t2m_c"], shade=False)
    d["tmr_shade"] = mean_radiant_temperature(f, geo, d["t2m_c"], shade=True, svf=svf_shade)
    d["wbgt_sun"] = wbgt_sun(d, f, geo)
    if with_utci:
        d["utci_sun"] = E.utci_shade(d["t2m_c"], d["rh"], d["wind10"], d["tmr_sun"]).rename("utci_sun")
        d["utci_shade_tmr"] = E.utci_shade(d["t2m_c"], d["rh"], d["wind10"], d["tmr_shade"]).rename("utci_shade_tmr")
    return d


def sun_indicators(d, thr_hours=None):
    """Indicatori annuali con il sole (ore sopra soglia, massimi) da add_sun_indices, per anno."""
    thr_hours = thr_hours or {"utci_sun": [32, 38, 46], "utci_shade_tmr": [32, 38], "wbgt_sun": [28, 31], "tmr_sun": [55, 60]}
    out = []
    for y, g in d.groupby("time.year"):
        o = xr.Dataset()
        for v, lv in thr_hours.items():
            if v in g:
                for t in lv:
                    o[f"h_{v}_ge{t}"] = (g[v] >= t).sum("time")
                o[f"{v}_max"] = g[v].max("time")
        out.append(o.expand_dims(year=[int(y)]))
    return xr.concat(out, dim="year")


# =========================== 5. VALIDAZIONE DELLA RADIAZIONE ===========================
def validate_tmr_decomposition(era5_rad_raw, t_c, wind10=None, offset_min=-30):
    """ERA5 ha la diretta (fdir): confronta Tmr con diretta nota e con diretta stimata da ghi (Erbs). Misura l'errore dell'approssimazione."""
    f = radiation_fields(era5_rad_raw, "era5")
    if "dirh" not in f:
        raise ValueError("ERA5 senza fdir: validazione non possibile.")
    f_app = f.drop_vars("dirh")
    tm_full = mean_radiant_temperature(f, split_direct_diffuse(f, offset_min), t_c)
    tm_app = mean_radiant_temperature(f_app, split_direct_diffuse(f_app, offset_min), t_c)
    day = split_direct_diffuse(f, offset_min)["cosz"] > 0.05
    a, b = tm_app.where(day).values.ravel(), tm_full.where(day).values.ravel()
    ok = np.isfinite(a) & np.isfinite(b)
    return dict(bias_C=float(np.mean(a[ok] - b[ok])), rmse_C=float(np.sqrt(np.mean((a[ok] - b[ok]) ** 2))),
                p95_abs_err_C=float(np.quantile(np.abs(a[ok] - b[ok]), 0.95)), n_ore_giorno=int(ok.sum()))


# =========================== 6. CORREZIONI APPLICATE ALL'IMPORTAZIONE ===========================
apply_fixes()
