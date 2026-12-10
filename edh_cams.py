# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Radiazione solare CAMS (Copernicus Atmosphere Monitoring Service, «CAMS solar radiation time-series»): frazione diffusa locale e confronto con il modello.

Che cosa fa (fonti, quote e limiti: docs/CAMS.md):
- scarica dall'Atmosphere Data Store (ADS) la serie oraria di GHI, BHI, DHI, BNI e dell'irradianza extraterrestre (TOA) per pochi punti rappresentativi (una richiesta
  per punto e periodo, non una per zona: limite di 100 richieste al giorno), con cache persistente e nessun secondo download;
- da DHI/GHI e GHI/TOA calibra una curva locale kd(kt) (frazione diffusa in funzione dell'indice di serenita) che sostituisce Erbs et al. (1982) nella scomposizione
  diretta/diffusa del modello (edh_radiation.KD_FN), sia nello storico sia nel futuro (stessa curva: nessun artefatto nel delta);
- confronta in modo CLIMATOLOGICO (mese x ora, medie mensili, distribuzione della radiazione giornaliera) la GHI CAMS con quella del modello nella cella piu vicina.
  Il confronto NON e appaiato ora per ora: il Climate DT storico e una simulazione libera, senza corrispondenza sinottica con le osservazioni.

Il futuro non e coperto da CAMS (serie osservata dal 2004-02 a ieri). La chiave ADS (Secret ADS_API_KEY) non viene mai stampata ne salvata; senza chiave, senza rete o con errore
nessuna eccezione: l'esito e uno stato chiaro e il resto dell'analisi resta invariato (metodo Erbs).
"""
import io
import re
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

import edh_cache_servizi as CS

DATASET = "cams-solar-radiation-timeseries"
URL_ADS = "https://ads.atmosphere.copernicus.eu/api"
URL_CATALOGO = "https://ads.atmosphere.copernicus.eu/datasets/cams-solar-radiation-timeseries"
URL_LICENZA = "https://ecds.ecmwf.int/licences/licence-to-use-copernicus-products"
DOI = "10.24381/5cab0912"
SECRET = "ADS_API_KEY"
INIZIO_DATI = date(2004, 2, 1)          # prima data con Meteosat (MSG) nel catalogo ADS
RITARDO_GIORNI = 2                       # dati disponibili con ~1 giorno di ritardo: margine di sicurezza
LIMITE_RICHIESTE_GIORNO = 100
PASSO = "1hour"
CIELO = "observed_cloud"                 # cielo reale (all-sky); le colonne clear-sky sono comunque nel CSV
TOA_MIN = 100.0                          # W m-2: sotto, kt e kd sono troppo rumorosi (sole molto basso)
BIN_KT = 0.05
N_MIN_BIN = 30
KT_MAX = 1.2
S0 = 1361.0
SERVIZIO_CACHE = "cams"
AFFIDABILITA_MIN = 0.5

CITAZIONE = (f"Copernicus Atmosphere Monitoring Service (2020): CAMS solar radiation time-series. Atmosphere Data Store (ADS), DOI {DOI}, {URL_CATALOGO}.")
RIFERIMENTI = (
    "Schroedter-Homscheidt M. et al. (2022), Meteorologische Zeitschrift 31, doi:10.1127/metz/2022/1132 (CAMS Radiation Service, Heliosat-4).",
    "Qu Z. et al. (2017), Meteorologische Zeitschrift 26, doi:10.1127/metz/2016/0781 (Heliosat-4).",
    "Gschwind B. et al. (2019), Meteorologische Zeitschrift 28, doi:10.1127/metz/2019/0946 (McClear v3, cielo sereno).",
    "Lefevre M. et al. (2013), Atmos. Meas. Tech. 6, 2403, doi:10.5194/amt-6-2403-2013 (McClear).",
)
COLONNE = ("toa", "ghi_sereno", "bhi_sereno", "dhi_sereno", "bni_sereno", "ghi", "bhi", "dhi", "bni", "affidabilita")
_INTESTAZIONI = {"TOA": "toa", "Clear sky GHI": "ghi_sereno", "Clear sky BHI": "bhi_sereno", "Clear sky DHI": "dhi_sereno", "Clear sky BNI": "bni_sereno",
                 "GHI": "ghi", "BHI": "bhi", "DHI": "dhi", "BNI": "bni", "Reliability": "affidabilita"}


class CamsErrore(RuntimeError):
    """Errore del servizio CAMS con un messaggio leggibile (mai la chiave)."""


def anno_attribuzione(oggi=None):
    return (oggi or date.today()).year


def attribuzione(oggi=None):
    """Testo obbligatorio (licenza Copernicus, dati modificati): da riportare in report, README e LICENZE."""
    return (f"Contains modified Copernicus Atmosphere Monitoring Service information {anno_attribuzione(oggi)}. Neither the European Commission nor ECMWF is responsible "
            "for any use that may be made of the Copernicus information or data it contains.")


# ----------------------------------------------------------------------------------------------------------------- periodo e richiesta
def _data(x):
    if isinstance(x, datetime):
        return x.date()
    if isinstance(x, date):
        return x
    return pd.Timestamp(x).date()


def ultimo_giorno_disponibile(oggi=None):
    return _data(oggi or date.today()) - timedelta(days=RITARDO_GIORNI)


def intervallo_disponibile(inizio, fine, oggi=None):
    """Interseca [inizio, fine] con la copertura temporale di CAMS (2004-02-01 .. oggi-2 giorni). None se vuota."""
    a, b = max(_data(inizio), INIZIO_DATI), min(_data(fine), ultimo_giorno_disponibile(oggi))
    return (a, b) if a <= b else None


def periodo_predefinito(hist_window=None, oggi=None, anni_min=5, anni_ripiego=10):
    """Periodo da scaricare: la finestra storica del modello ristretta a CAMS se resta almeno anni_min anni; altrimenti gli ultimi anni_ripiego anni conclusi.
    La relazione kd(kt) non dipende dalla finestra: la sovrapposizione serve al confronto climatologico."""
    oggi = _data(oggi or date.today())
    if hist_window:
        iv = intervallo_disponibile(date(int(hist_window[0]), 1, 1), date(int(hist_window[1]), 12, 31), oggi)
        if iv and (iv[1].year - iv[0].year + 1) >= anni_min:
            return iv
    y1 = oggi.year - 1
    return date(y1 - anni_ripiego + 1, 1, 1), date(y1, 12, 31)


def richiesta(lat, lon, inizio, fine, quota_m=None, passo=PASSO, cielo=CIELO):
    """Corpo della richiesta ADS (CSV, tempo universale). quota_m None = quota automatica del servizio (-999)."""
    lat, lon = float(lat), float(lon)
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError(f"Coordinate non valide: lat={lat}, lon={lon}")
    a, b = _data(inizio), _data(fine)
    if a > b:
        raise ValueError("Periodo non valido: inizio dopo la fine")
    return {"sky_type": cielo, "location": {"longitude": round(lon, 4), "latitude": round(lat, 4)}, "altitude": ["-999." if quota_m is None else f"{float(quota_m):.0f}"],
            "date": [f"{a.isoformat()}/{b.isoformat()}"], "time_step": passo, "time_reference": "universal_time", "data_format": "csv"}


def nome_file(lat, lon, inizio, fine, passo=PASSO, cielo=CIELO):
    return f"cams_{float(lat):.3f}_{float(lon):.3f}_{_data(inizio):%Y%m%d}_{_data(fine):%Y%m%d}_{passo}_{cielo}.csv"


# ----------------------------------------------------------------------------------------------------------------- punti rappresentativi
def _km(lat1, lon1, lat2, lon2):
    k = 111.195
    dy = (lat1 - lat2) * k
    dx = (lon1 - lon2) * k * np.cos(np.radians((lat1 + lat2) / 2))
    return float(np.hypot(dx, dy))


def centroidi(zones, id_col="zone_id"):
    """DataFrame (zone_id, latitude, longitude) dei centroidi (calcolati in EPSG:3035 e riportati in 4326)."""
    import geopandas as gpd
    z = zones.to_crs(3035)
    c = gpd.GeoSeries(z.geometry.centroid, crs=3035).to_crs(4326)
    ids = zones[id_col] if id_col in zones.columns else pd.Series(range(len(zones)), index=zones.index)
    return pd.DataFrame({"zone_id": ids.astype(str).to_numpy(), "latitude": c.y.to_numpy(), "longitude": c.x.to_numpy()})


def punti_rappresentativi(zones, max_punti=4, distanza_min_km=5.0, id_col="zone_id"):
    """Pochi punti rappresentativi (non uno per zona): campionamento del punto piu lontano tra i centroidi, fermo a max_punti o quando ogni zona dista meno di
    distanza_min_km da un punto (un pixel Meteosat e ~4-5 km: punti piu vicini darebbero la stessa serie). Ogni zona e assegnata al punto piu vicino.
    Ritorna (punti: DataFrame punto_id, latitude, longitude, n_zone; assegnazione: dict zone_id -> punto_id)."""
    c = centroidi(zones, id_col)
    if c.empty:
        raise ValueError("Nessuna zona: impossibile scegliere i punti CAMS")
    max_punti = max(1, int(max_punti))
    la, lo = c["latitude"].to_numpy(), c["longitude"].to_numpy()
    d_med = [_km(la[i], lo[i], la.mean(), lo.mean()) for i in range(len(c))]
    sel = [int(np.argmin(d_med))]
    while len(sel) < min(max_punti, len(c)):
        dmin = np.array([min(_km(la[i], lo[i], la[j], lo[j]) for j in sel) for i in range(len(c))])
        i = int(np.argmax(dmin))
        if dmin[i] < distanza_min_km:
            break
        sel.append(i)
    ass = {}
    for i in range(len(c)):
        k = int(np.argmin([_km(la[i], lo[i], la[j], lo[j]) for j in sel]))
        ass[str(c["zone_id"].iloc[i])] = f"P{k + 1}"
    punti = pd.DataFrame({"punto_id": [f"P{k + 1}" for k in range(len(sel))], "latitude": [float(la[j]) for j in sel], "longitude": [float(lo[j]) for j in sel]})
    punti["n_zone"] = [sum(1 for v in ass.values() if v == p) for p in punti["punto_id"]]
    return punti, ass


# ----------------------------------------------------------------------------------------------------------------- scaricamento e lettura
def _crea_client(chiave, timeout_s, retry_max):
    try:
        import cdsapi
    except ImportError as ex:
        raise CamsErrore("Il pacchetto cdsapi non e installato (pip install \"cdsapi>=0.7.7\").") from ex
    return cdsapi.Client(url=URL_ADS, key=chiave, quiet=True, progress=False, timeout=int(timeout_s), retry_max=int(retry_max), sleep_max=60)


def _messaggio_errore(ex, chiave=None):
    t = f"{type(ex).__name__}: {ex}"
    if chiave:
        t = t.replace(str(chiave), "***")
    t = re.sub(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}", "***", t)
    low = t.lower()
    if "401" in low or "unauthor" in low or "authentication" in low:
        t += f" | Chiave ADS non valida o scaduta (Secret {SECRET}: copiala dalla pagina del profilo ADS)."
    if "licence" in low or "licenc" in low or "terms" in low:
        t += f" | Accetta la licenza nella pagina del dataset ({URL_CATALOGO}) con lo stesso account."
    return t


def _estrai_csv(path):
    """Se il file scaricato e uno ZIP (archivio CSV) lo sostituisce con il primo CSV contenuto."""
    p = Path(path)
    with open(p, "rb") as fh:
        testa = fh.read(4)
    if testa[:2] == b"PK":
        with zipfile.ZipFile(p) as z:
            nomi = [n for n in z.namelist() if n.lower().endswith((".csv", ".txt"))]
            if not nomi:
                raise CamsErrore("Archivio scaricato senza file CSV")
            dati = z.read(nomi[0])
        p.write_bytes(dati)


def scarica_punto(lat, lon, inizio, fine, chiave, cache_dir, riscarica=None, quota_m=None, client=None, timeout_s=600, retry_max=5, stampa=False):
    """Scarica (o legge dalla cache) la serie oraria CAMS di un punto e un periodo. Una sola richiesta; con il file in cache nessuna richiesta (anche con riscarica=None:
    RISCARICA e False di norma). Ritorna (percorso, da_cache). Solleva CamsErrore."""
    if cache_dir is None:
        raise CamsErrore("Serve una cartella di cache per la radiazione CAMS")
    nome = nome_file(lat, lon, inizio, fine)
    cart = Path(cache_dir) / "servizi" / SERVIZIO_CACHE
    gia = CS.fresco(cart / nome, SERVIZIO_CACHE, riscarica, scadenza_giorni=None)
    req = richiesta(lat, lon, inizio, fine, quota_m)

    def _scarica(tmp):
        cl = client if client is not None else _crea_client(chiave, timeout_s, retry_max)
        try:
            cl.retrieve(DATASET, req, str(tmp))
        except Exception as ex:
            raise CamsErrore(_messaggio_errore(ex, chiave)) from None
        _estrai_csv(tmp)

    try:
        p = CS.ottieni_file(SERVIZIO_CACHE, nome, _scarica, cache_dir=str(cache_dir), riscarica=riscarica, scadenza_giorni=None, url=URL_CATALOGO,
                            stampa=stampa, controlla=controlla_csv)
    except CamsErrore:
        raise
    except Exception as ex:
        raise CamsErrore(_messaggio_errore(ex, chiave)) from None
    return Path(p), bool(gia)


def _leggi_testo(path):
    return Path(path).read_text(encoding="utf-8", errors="replace")


def _parse(testo):
    righe = testo.splitlines()
    meta, intest, dati = {}, None, []
    for r in righe:
        s = r.strip()
        if not s:
            continue
        if s.startswith("#"):
            t = s.lstrip("#").strip()
            if t.lower().startswith("observation period"):
                intest = [x.strip() for x in t.split(";")]
            elif ":" in t:
                k, v = t.split(":", 1)
                meta[k.strip()] = v.strip()
            continue
        dati.append(s)
    if intest is None and dati and dati[0].lower().startswith("observation period"):
        intest = [x.strip() for x in dati.pop(0).split(";")]
    return meta, intest, dati


def controlla_csv(path):
    """Solleva ValueError se il file non e un CSV CAMS leggibile (intestazione attesa e almeno una riga di dati)."""
    meta, intest, dati = _parse(_leggi_testo(path))
    if not intest or "GHI" not in intest or "TOA" not in intest or "DHI" not in intest:
        raise ValueError("CSV CAMS senza le colonne attese (Observation period, TOA, GHI, DHI)")
    if not dati:
        raise ValueError("CSV CAMS senza righe di dati")
    if any("true solar time" in v.lower() for k, v in meta.items() if "time reference" in k.lower()):
        raise ValueError("CSV CAMS in tempo solare vero: serve il tempo universale")


def leggi_csv(path, affidabilita_min=AFFIDABILITA_MIN):
    """DataFrame orario in W m-2 (Wh m-2 su 1 h = potenza media oraria), indicizzato sull'INIZIO del periodo di integrazione (UTC, senza fuso), coerente con le
    ore del Climate DT con offset +30 min. Colonne COLONNE; 'fine' = fine del periodo. Righe con GHI o DHI mancanti o affidabilita sotto soglia sono scartate."""
    meta, intest, dati = _parse(_leggi_testo(path))
    if not intest or not dati:
        raise CamsErrore("CSV CAMS vuoto o senza intestazione")
    df = pd.read_csv(io.StringIO("\n".join(dati)), sep=";", header=None, names=intest, na_values=["nan", "NaN", "-999", "-999.0"], usecols=range(len(intest)))
    per = df[intest[0]].astype(str).str.split("/", n=1, expand=True)
    ini = pd.to_datetime(per[0], utc=True, errors="coerce").dt.tz_localize(None)
    fin = pd.to_datetime(per[1], utc=True, errors="coerce").dt.tz_localize(None)
    durata_h = ((fin - ini).dt.total_seconds() / 3600.0).where(lambda x: x > 0)
    out = pd.DataFrame(index=pd.DatetimeIndex(ini, name="inizio"))
    for nome, col in _INTESTAZIONI.items():
        if nome in df.columns:
            v = pd.to_numeric(df[nome], errors="coerce")
            out[col] = (v / durata_h).to_numpy() if col != "affidabilita" else v.to_numpy()
    out["fine"] = fin.to_numpy()
    for c in COLONNE:
        if c not in out:
            out[c] = np.nan
    out = out[out.index.notna()]
    ok = out["ghi"].notna() & out["dhi"].notna() & out["toa"].notna()
    if out["affidabilita"].notna().any():
        ok &= out["affidabilita"].fillna(1.0) >= affidabilita_min
    out = out[ok].sort_index()
    out = out[~out.index.duplicated(keep="first")]
    out.attrs["meta"] = meta
    return out[["fine", *COLONNE]]


# ----------------------------------------------------------------------------------------------------------------- curva kd(kt)
def erbs(kt):
    """Erbs et al. (1982), frazione diffusa oraria (stessa forma di edh_radiation.erbs_diffuse_fraction, su array)."""
    kt = np.clip(np.asarray(kt, dtype=float), 0, 1)
    mid = 0.9511 - 0.1604 * kt + 4.388 * kt**2 - 16.638 * kt**3 + 12.336 * kt**4
    return np.where(kt <= 0.22, 1 - 0.09 * kt, np.where(kt <= 0.80, mid, 0.165))


def campioni_kt_kd(serie, toa_min=TOA_MIN):
    """Coppie (kt, kd) orarie: kt = GHI/TOA e kd = DHI/GHI con TOA >= toa_min e GHI > 0."""
    s = serie[(serie["toa"] >= toa_min) & (serie["ghi"] > 0) & serie["dhi"].notna()]
    kt = (s["ghi"] / s["toa"]).clip(0, KT_MAX)
    kd = (s["dhi"] / s["ghi"]).clip(0, 1)
    return pd.DataFrame({"kt": kt, "kd": kd})


def curva_kd_kt(serie, bin_kt=BIN_KT, n_min=N_MIN_BIN, toa_min=TOA_MIN):
    """Curva kd(kt) a classi di kt (mediana per classe, almeno n_min campioni) da una serie (o da un elenco di serie, unite). Ritorna un dict con kt, kd, n, erbs
    (stessi centri), n_totale, periodo e differenza media pesata kd - Erbs; None se il campione e troppo piccolo (meno di 6 classi valide o kt coperto < 0,5)."""
    serie = [serie] if isinstance(serie, pd.DataFrame) else list(serie)
    cam = [campioni_kt_kd(s, toa_min) for s in serie if s is not None and len(s)]
    if not cam:
        return None
    c = pd.concat(cam)
    if c.empty:
        return None
    bordi = np.arange(0, KT_MAX + bin_kt / 2, bin_kt)
    cl = pd.cut(c["kt"], bordi, include_lowest=True, right=False)
    g = c.groupby(cl, observed=True)
    n = g["kd"].size()
    med = g["kd"].median()
    ktm = g["kt"].mean()
    ok = n >= n_min
    if int(ok.sum()) < 6:
        return None
    kt_v, kd_v, n_v = ktm[ok].to_numpy(float), med[ok].to_numpy(float), n[ok].to_numpy(int)
    if kt_v.max() - kt_v.min() < 0.5:
        return None
    ind = [i for s in serie if s is not None and len(s) for i in (s.index.min(), s.index.max())]
    er = erbs(kt_v)
    return {"kt": kt_v.tolist(), "kd": kd_v.tolist(), "n": n_v.tolist(), "erbs": er.tolist(), "n_totale": int(len(c)), "bin_kt": float(bin_kt),
            "periodo": (min(ind).strftime("%Y-%m-%d"), max(ind).strftime("%Y-%m-%d")),
            "scarto_medio_vs_erbs": float(np.average(kd_v - er, weights=n_v)), "kd_medio": float(c["kd"].mean()), "kt_medio": float(c["kt"].mean())}


def funzione_kd(curva):
    """Funzione kd(kt) per edh_radiation.KD_FN (DataArray in, DataArray out; interpolazione lineare, costante fuori dalle classi valide; compatibile con dask)."""
    import xarray as xr
    x, y = np.asarray(curva["kt"], float), np.asarray(curva["kd"], float)

    def _f(kt):
        return xr.apply_ufunc(lambda a: np.interp(np.clip(a, 0, KT_MAX), x, y).astype(a.dtype if a.dtype.kind == "f" else float), kt, dask="parallelized", output_dtypes=[float])
    return _f


# ----------------------------------------------------------------------------------------------------------------- confronto climatologico
def climatologia_mese_ora(serie):
    """Media di una serie oraria (pd.Series, indice = inizio periodo, UTC) per mese (righe 1-12) e ora UTC (colonne 0-23); celle senza dati = NaN."""
    s = serie.dropna()
    return s.groupby([s.index.month, s.index.hour]).mean().unstack().reindex(index=range(1, 13), columns=range(24))


def _giornaliera_kwh(serie):
    s = serie.dropna()
    n = s.groupby(s.index.floor("D")).count()
    d = s.groupby(s.index.floor("D")).sum() / 1000.0          # W m-2 medi orari -> kWh m-2 giorno-1
    return d[n >= 22]                                         # solo giorni (quasi) completi


def confronto_climatologico(cams_ghi, modello_ghi):
    """Confronto della GHI oraria CAMS (osservata da satellite) con quella del modello nella stessa cella, SENZA appaiare ora per ora (il Climate DT storico e una
    simulazione libera): climatologia mese x ora, medie mensili della radiazione giornaliera e quantili della radiazione giornaliera. Entrambe: pd.Series W m-2,
    indice = inizio periodo UTC. I periodi possono differire (sono dichiarati). Ritorna un dict con metriche, tabelle mensili, climatologie e quantili."""
    a, b = cams_ghi.dropna(), modello_ghi.dropna()
    if a.empty or b.empty:
        raise ValueError("Serie vuota: confronto impossibile")
    ca, cb = climatologia_mese_ora(a), climatologia_mese_ora(b)
    va, vb = ca.to_numpy().ravel(), cb.to_numpy().ravel()
    ok = np.isfinite(va) & np.isfinite(vb)
    da, db = _giornaliera_kwh(a), _giornaliera_kwh(b)
    ma = da.groupby(da.index.month).mean().reindex(range(1, 13))
    mb = db.groupby(db.index.month).mean().reindex(range(1, 13))
    okm = ma.notna() & mb.notna()
    mensile = pd.DataFrame({"mese": range(1, 13), "cams_kwh_m2_giorno": ma.to_numpy(), "modello_kwh_m2_giorno": mb.to_numpy()})
    mensile["differenza_pct"] = 100 * (mensile["modello_kwh_m2_giorno"] / mensile["cams_kwh_m2_giorno"] - 1)
    qs = (0.1, 0.25, 0.5, 0.75, 0.9)
    quant = pd.DataFrame({"quantile": qs, "cams_kwh_m2_giorno": [float(da.quantile(q)) for q in qs] if len(da) else [np.nan] * 5,
                          "modello_kwh_m2_giorno": [float(db.quantile(q)) for q in qs] if len(db) else [np.nan] * 5})
    bias = float(np.nanmean(vb[ok] - va[ok])) if ok.any() else float("nan")
    media_a = float(np.nanmean(va[ok])) if ok.any() else float("nan")
    met = {"bias_w_m2": bias, "bias_pct": 100 * bias / media_a if media_a else float("nan"),
           "rmse_w_m2": float(np.sqrt(np.nanmean((vb[ok] - va[ok]) ** 2))) if ok.any() else float("nan"),
           "r_mese_ora": float(np.corrcoef(va[ok], vb[ok])[0, 1]) if ok.sum() > 2 else float("nan"),
           "r_mensile": float(np.corrcoef(ma[okm], mb[okm])[0, 1]) if okm.sum() > 2 else float("nan"),
           "bias_mensile_kwh": float((mb[okm] - ma[okm]).mean()) if okm.any() else float("nan"),
           "periodo_cams": (a.index.min().strftime("%Y-%m-%d"), a.index.max().strftime("%Y-%m-%d")),
           "periodo_modello": (b.index.min().strftime("%Y-%m-%d"), b.index.max().strftime("%Y-%m-%d")),
           "giorni_cams": int(len(da)), "giorni_modello": int(len(db)), "n_celle_mese_ora": int(ok.sum()),
           "nota_r": "La correlazione della climatologia mese x ora e dominata dal ciclo solare: non misura l'accordo sul tempo meteorologico."}
    return {"metriche": met, "mensile": mensile, "quantili": quant, "clim_cams": ca, "clim_modello": cb}


# ----------------------------------------------------------------------------------------------------------------- uso con il modello
def serie_modello_ghi(rad, lat, lon, kind="climate_dt"):
    """GHI (pd.Series W m-2, indice = tempo del modello) nella cella piu vicina al punto, da un dataset di radiazione standard (R.extract_standard)."""
    import edh_radiation as R
    sel = rad.sel(latitude=lat, longitude=lon, method="nearest")
    f = R.radiation_fields(sel, kind)
    g = f["ghi"].load()
    return pd.Series(g.values, index=pd.DatetimeIndex(g["time"].values), name="ghi"), f


def effetto_curva(f, curva, offset_min=30, mesi=(6, 7, 8), elev_min=30.0):
    """Effetto della curva CAMS rispetto a Erbs su una serie del modello in un punto (campi di radiation_fields): kd medio, BNI medio e Tmr al sole (ore estive con il sole
    oltre elev_min gradi, aria a 25 degC di riferimento). Ritorna un dict di valori (Erbs, CAMS, differenza)."""
    import edh_radiation as R
    geo_e = R.split_direct_diffuse(f, offset_min)
    with R.kd_personalizzata(funzione_kd(curva)):
        geo_c = R.split_direct_diffuse(f, offset_min)
    t_ref = f["skt_c"] * 0 + 25.0 if "skt_c" in f else f["ghi"] * 0 + 25.0
    tm_e = R.mean_radiant_temperature(f, geo_e, t_ref)
    tm_c = R.mean_radiant_temperature(f, geo_c, t_ref)
    t = pd.DatetimeIndex(f["time"].values)
    m = np.isin(t.month, mesi) & (geo_e["elev"].values > elev_min)
    if not m.any():
        return {"n_ore": 0}
    kd_e = (geo_e["dif"] / f["ghi"].where(f["ghi"] > 0)).values[m]
    kd_c = (geo_c["dif"] / f["ghi"].where(f["ghi"] > 0)).values[m]
    r = {"n_ore": int(m.sum()), "kd_erbs": float(np.nanmean(kd_e)), "kd_cams": float(np.nanmean(kd_c)),
         "bni_erbs": float(np.nanmean(geo_e["bni"].values[m])), "bni_cams": float(np.nanmean(geo_c["bni"].values[m])),
         "tmr_erbs": float(np.nanmean(tm_e.values[m])), "tmr_cams": float(np.nanmean(tm_c.values[m])), "mesi": list(mesi), "elev_min": elev_min}
    r["delta_kd"], r["delta_bni"], r["delta_tmr"] = r["kd_cams"] - r["kd_erbs"], r["bni_cams"] - r["bni_erbs"], r["tmr_cams"] - r["tmr_erbs"]
    return r


def confronta_con_modello(cams, rad_h, rad_f=None, offset_min=30, kind="climate_dt"):
    """Per ogni punto CAMS: confronto climatologico con la GHI del modello nella cella piu vicina (storico) ed effetto della curva su storico e futuro.
    Non solleva: eventuali problemi sono in 'avvisi'. Ritorna {punto_id: {...}}, avvisi."""
    out, avvisi = {}, []
    if not cams or cams.get("stato") != "ok":
        return out, avvisi
    for _, p in cams["punti"].iterrows():
        pid = p["punto_id"]
        serie = cams["serie"].get(pid)
        if serie is None or rad_h is None:
            continue
        try:
            ghi_m, f_h = serie_modello_ghi(rad_h, p["latitude"], p["longitude"], kind)
            r = {"confronto": confronto_climatologico(serie["ghi"], ghi_m)}
            r["effetto_storico"] = effetto_curva(f_h, cams["curva"], offset_min)
            if rad_f is not None:
                _, f_f = serie_modello_ghi(rad_f, p["latitude"], p["longitude"], kind)
                r["effetto_futuro"] = effetto_curva(f_f, cams["curva"], offset_min)
            out[pid] = r
        except Exception as ex:
            avvisi.append(f"Punto {pid}: confronto con il modello non riuscito ({type(ex).__name__}: {ex})")
    return out, avvisi


# ----------------------------------------------------------------------------------------------------------------- esecuzione
def esegui(zones, periodo=None, chiave=None, cache_dir=None, riscarica=None, max_punti=4, client=None, timeout_s=600, retry_max=5, hist_window=None, oggi=None,
           soglia_n_min=N_MIN_BIN, usa_curva=True, stampa=print):
    """Sceglie i punti, scarica (o legge dalla cache) la serie CAMS e calibra la curva kd(kt). Senza chiave o con errore non solleva: stato 'non_attivo' o 'errore'
    con 'messaggio'. Risultato: dict (stato, messaggio, punti, assegnazione, serie, curva, periodo, richieste, da_cache, avvisi, citazione, attribuzione).
    riscarica: passa False (predefinito del progetto): con il file in cache non parte nessuna richiesta.
    usa_curva: True = la curva sostituisce Erbs nella scomposizione del modello; False = solo confronto e effetto stimato (validazione), risultati del modello invariati."""
    pr = print if stampa is True else (stampa or (lambda *a, **k: None))
    base = {"stato": "non_attivo", "messaggio": "", "punti": None, "assegnazione": {}, "serie": {}, "curva": None, "periodo": None, "richieste": 0, "da_cache": 0,
            "avvisi": [], "usa_curva": bool(usa_curva), "citazione": CITAZIONE, "attribuzione": attribuzione(oggi), "doi": DOI, "url": URL_CATALOGO}
    per = periodo or periodo_predefinito(hist_window, oggi)
    iv = intervallo_disponibile(per[0], per[1], oggi)
    base["periodo"] = tuple(d.isoformat() for d in iv) if iv else None
    if iv is None:
        base["messaggio"] = f"Periodo {per[0]}..{per[1]} fuori dalla copertura CAMS (2004-02-01 .. ieri): radiazione CAMS non usata, resta il metodo Erbs."
        pr("[CAMS] " + base["messaggio"])
        return base
    if not chiave and client is None:
        base["messaggio"] = (f"Chiave ADS assente (Secret {SECRET}): radiazione CAMS saltata, la scomposizione diretta/diffusa resta quella di Erbs. "
                             f"Registrazione e licenza: {URL_CATALOGO}")
        pr("[CAMS] " + base["messaggio"])
        return base
    punti, ass = punti_rappresentativi(zones, max_punti=max_punti)
    base.update(punti=punti, assegnazione=ass)
    for _, p in punti.iterrows():
        try:
            pth, cache = scarica_punto(p["latitude"], p["longitude"], iv[0], iv[1], chiave, cache_dir, riscarica=riscarica, client=client, timeout_s=timeout_s, retry_max=retry_max)
            base["da_cache" if cache else "richieste"] += 1
            base["serie"][p["punto_id"]] = leggi_csv(pth)
            pr(f"[CAMS] {p['punto_id']} ({p['latitude']:.3f}, {p['longitude']:.3f}): {len(base['serie'][p['punto_id']])} ore, {'da cache' if cache else 'scaricato'}")
        except Exception as ex:
            base["avvisi"].append(f"Punto {p['punto_id']}: {_messaggio_errore(ex, chiave)}")
            pr("[CAMS] " + base["avvisi"][-1])
    if not base["serie"]:
        base.update(stato="errore", messaggio="Nessun punto CAMS disponibile: la scomposizione resta quella di Erbs. " + " ".join(base["avvisi"]))
        return base
    base["punti"]["ore"] = [int(len(base["serie"][q])) if q in base["serie"] else 0 for q in base["punti"]["punto_id"]]
    curva = curva_kd_kt(list(base["serie"].values()), n_min=soglia_n_min)
    if curva is None:
        base.update(stato="errore", messaggio="Campione CAMS troppo piccolo per calibrare la curva kd(kt): resta Erbs.")
        return base
    base.update(stato="ok", curva=curva, messaggio=f"Curva kd(kt) calibrata su {curva['n_totale']} ore CAMS ({len(base['serie'])} punti, {base['periodo'][0]}..{base['periodo'][1]}).")
    pr("[CAMS] " + base["messaggio"])
    return base


def riepilogo_json(cams):
    """Parte serializzabile del risultato (senza serie orarie), per metadati e manifest."""
    if not cams:
        return {"stato": "non_attivo"}
    d = {k: cams.get(k) for k in ("stato", "messaggio", "periodo", "richieste", "da_cache", "avvisi", "usa_curva", "citazione", "attribuzione", "doi", "url")}
    d["curva"] = cams.get("curva")
    if cams.get("punti") is not None:
        d["punti"] = cams["punti"].to_dict("records")
    return d


def nota_performance(cams):
    """Riassunto per performance.json: stato, richieste ADS, letture da cache, punti e periodo (mai la chiave)."""
    if not cams:
        return {"stato": "non_attivo"}
    return {"stato": cams.get("stato"), "richieste_ads": int(cams.get("richieste") or 0), "da_cache": int(cams.get("da_cache") or 0),
            "punti": 0 if cams.get("punti") is None else int(len(cams["punti"])), "periodo": cams.get("periodo")}
