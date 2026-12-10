# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Test di edh_cams con risposte simulate (nessuna rete, nessuna chiave ADS reale)."""
import io
import zipfile
from datetime import date

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import xarray as xr
from shapely.geometry import Point

import edh_cams as C
import edh_radiation as R

CHIAVE = "00000000-1111-2222-3333-444444444444"
INTEST = "# Observation period;TOA;Clear sky GHI;Clear sky BHI;Clear sky DHI;Clear sky BNI;GHI;BHI;DHI;BNI;Reliability"


def _kd_vero(kt):
    return np.clip(1.0 - 0.9 * kt, 0.1, 1.0)


def _serie_sintetica(anni=(2010, 2011), lat=41.9, seed=1, scala_ghi=1.0):
    """Serie oraria sintetica (W m-2): TOA da geometria solare semplice, kt casuale, DHI = kd_vero(kt) * GHI."""
    t = pd.date_range(f"{anni[0]}-01-01", f"{anni[1]}-12-31 23:00", freq="h")
    doy = t.day_of_year.to_numpy()
    dec = np.radians(23.44) * np.sin(2 * np.pi * (doy - 81) / 365.0)
    ha = np.radians(15 * (t.hour.to_numpy() + 0.5 - 12))
    cz = np.sin(np.radians(lat)) * np.sin(dec) + np.cos(np.radians(lat)) * np.cos(dec) * np.cos(ha)
    toa = 1361 * (1 + 0.033 * np.cos(2 * np.pi * doy / 365.0)) * np.clip(cz, 0, None)
    rng = np.random.default_rng(seed)
    kt = np.clip(rng.beta(3, 1.6, len(t)) * 0.95, 0.02, 0.85)
    ghi = scala_ghi * kt * toa
    dhi = _kd_vero(kt) * ghi
    return pd.DataFrame({"toa": toa, "ghi": ghi, "dhi": dhi, "bhi": ghi - dhi, "bni": (ghi - dhi) / np.clip(cz, 0.05, None)}, index=pd.DatetimeIndex(t, name="inizio"))


def _csv(serie, durata_min=60, affidabilita=1.0, riga_vuota=False):
    righe = ["# Title: CAMS solar radiation time-series", "# Latitude (positive North): 41.900", "# Longitude (positive East): 12.500",
             "# Time reference: Universal time (UT)", INTEST]
    for t, r in serie.iterrows():
        fine = t + pd.Timedelta(minutes=durata_min)
        f = durata_min / 60.0
        righe.append(f"{t:%Y-%m-%dT%H:%M:%S.0}/{fine:%Y-%m-%dT%H:%M:%S.0};{r['toa'] * f:.3f};{r['ghi'] * f * 1.2:.3f};0;0;0;{r['ghi'] * f:.3f};{r['bhi'] * f:.3f};{r['dhi'] * f:.3f};{r['bni'] * f:.3f};{affidabilita}")
    return "\n".join(righe) + "\n"


class ClienteFinto:
    def __init__(self, serie, zip_=False, errore=None):
        self.serie, self.zip, self.errore, self.chiamate = serie, zip_, errore, []

    def retrieve(self, nome, richiesta, target):
        self.chiamate.append((nome, richiesta))
        if self.errore:
            raise self.errore
        testo = _csv(self.serie)
        if self.zip:
            with zipfile.ZipFile(target, "w") as z:
                z.writestr("dati.csv", testo)
        else:
            open(target, "w", encoding="utf-8").write(testo)
        return target


def _zone(coords):
    g = gpd.GeoDataFrame({"zone_id": [f"z{i}" for i in range(len(coords))]}, geometry=[Point(x, y).buffer(0.001) for x, y in coords], crs=4326)
    return g


# ---------------------------------------------------------------- richiesta, periodo, attribuzione
def test_richiesta_campi_e_validazione():
    r = C.richiesta(41.9, 12.5, date(2005, 1, 1), date(2014, 12, 31))
    assert r["sky_type"] == "observed_cloud" and r["time_step"] == "1hour" and r["time_reference"] == "universal_time" and r["data_format"] == "csv"
    assert r["date"] == ["2005-01-01/2014-12-31"] and r["altitude"] == ["-999."] and r["location"] == {"longitude": 12.5, "latitude": 41.9}
    assert C.richiesta(41.9, 12.5, "2005-01-01", "2005-01-31", quota_m=120.4)["altitude"] == ["120"]
    for lat, lon in ((91, 0), (0, 181)):
        with pytest.raises(ValueError):
            C.richiesta(lat, lon, "2005-01-01", "2005-01-02")
    with pytest.raises(ValueError):
        C.richiesta(41, 12, "2005-02-01", "2005-01-01")


def test_intervallo_e_periodo_predefinito():
    oggi = date(2026, 12, 10)
    assert C.intervallo_disponibile("1995-01-01", "2014-12-31", oggi) == (date(2004, 2, 1), date(2014, 12, 31))
    assert C.intervallo_disponibile("2030-01-01", "2049-12-31", oggi) is None
    assert C.intervallo_disponibile("2020-01-01", "2030-12-31", oggi) == (date(2020, 1, 1), date(2026, 12, 8))
    assert C.periodo_predefinito((1995, 2014), oggi) == (date(2004, 2, 1), date(2014, 12, 31))
    assert C.periodo_predefinito((2013, 2014), oggi) == (date(2016, 1, 1), date(2025, 12, 31))     # sovrapposizione troppo corta: ultimi 10 anni conclusi
    assert C.periodo_predefinito(None, oggi) == (date(2016, 1, 1), date(2025, 12, 31))


def test_attribuzione_testo_obbligatorio():
    t = C.attribuzione(date(2026, 5, 1))
    assert t.startswith("Contains modified Copernicus Atmosphere Monitoring Service information 2026.")
    assert "Neither the European Commission nor ECMWF is responsible" in t
    assert C.DOI in C.CITAZIONE and "ads.atmosphere.copernicus.eu" in C.CITAZIONE


# ---------------------------------------------------------------- punti rappresentativi
def test_punti_rappresentativi_unisce_zone_vicine_e_rispetta_il_massimo():
    z = _zone([(12.50, 41.90), (12.51, 41.90), (12.52, 41.91), (13.40, 42.30), (11.20, 43.80), (14.50, 40.80), (9.2, 45.5)])
    p, ass = C.punti_rappresentativi(z, max_punti=4)
    assert len(p) == 4 and p["n_zone"].sum() == 7 and set(ass) == {f"z{i}" for i in range(7)}
    assert ass["z0"] == ass["z1"] == ass["z2"]                                  # le tre zone vicine (<5 km) condividono il punto
    p1, ass1 = C.punti_rappresentativi(z.iloc[:3], max_punti=4)
    assert len(p1) == 1 and set(ass1.values()) == {"P1"}                       # tutte entro un pixel: una sola richiesta
    p2, _ = C.punti_rappresentativi(z, max_punti=1)
    assert len(p2) == 1


# ---------------------------------------------------------------- lettura CSV
def test_leggi_csv_unita_indice_e_filtri(tmp_path):
    s = _serie_sintetica((2010, 2010)).iloc[:200]
    p = tmp_path / "a.csv"
    p.write_text(_csv(s), encoding="utf-8")
    d = C.leggi_csv(p)
    assert d.index[0] == s.index[0] and d.index.name == "inizio"                # indice = inizio del periodo
    assert np.allclose(d["ghi"], s["ghi"], rtol=1e-4, atol=2e-3) and np.allclose(d["toa"], s["toa"], rtol=1e-4, atol=2e-3)   # Wh m-2 su 1 h = W m-2
    assert (d["fine"] - d.index == pd.Timedelta("1h")).all()
    p.write_text(_csv(s, durata_min=15), encoding="utf-8")                      # passo 15 min: Wh -> W (x4)
    d15 = C.leggi_csv(p)
    assert np.allclose(d15["ghi"], s["ghi"], rtol=1e-4, atol=5e-3)
    p.write_text(_csv(s, affidabilita=0.2), encoding="utf-8")
    assert len(C.leggi_csv(p)) == 0 and len(C.leggi_csv(p, affidabilita_min=0.1)) == len(s)


def test_controlla_csv_rifiuta_file_non_validi(tmp_path):
    for testo in ("<html>errore</html>", INTEST + "\n", "# Time reference: True solar time\n" + INTEST + "\n2010-01-01T00:00:00.0/2010-01-01T01:00:00.0;1;1;1;1;1;1;1;1;1;1\n"):
        p = tmp_path / "x.csv"
        p.write_text(testo, encoding="utf-8")
        with pytest.raises(ValueError):
            C.controlla_csv(p)


# ---------------------------------------------------------------- scaricamento e cache
def test_scarica_una_richiesta_e_nessun_secondo_download(tmp_path):
    cl = ClienteFinto(_serie_sintetica((2010, 2010)).iloc[:100])
    p, cache = C.scarica_punto(41.9, 12.5, date(2010, 1, 1), date(2010, 12, 31), CHIAVE, tmp_path, riscarica=False, client=cl)
    assert not cache and len(cl.chiamate) == 1 and cl.chiamate[0][0] == C.DATASET and p.parent == tmp_path / "servizi" / "cams"
    p2, cache2 = C.scarica_punto(41.9, 12.5, date(2010, 1, 1), date(2010, 12, 31), CHIAVE, tmp_path, riscarica=False, client=cl)
    assert cache2 and p2 == p and len(cl.chiamate) == 1                         # nessun secondo download
    C.scarica_punto(41.9, 12.5, date(2010, 1, 1), date(2011, 12, 31), CHIAVE, tmp_path, riscarica=False, client=cl)
    assert len(cl.chiamate) == 2                                                # altro periodo: altra richiesta e altro file
    assert len(list((tmp_path / "servizi" / "cams").glob("cams_*.csv"))) == 2


def test_scarica_accetta_archivio_zip(tmp_path):
    cl = ClienteFinto(_serie_sintetica((2010, 2010)).iloc[:50], zip_=True)
    p, _ = C.scarica_punto(41.9, 12.5, date(2010, 1, 1), date(2010, 1, 31), CHIAVE, tmp_path, client=cl)
    assert len(C.leggi_csv(p)) == 50


def test_errore_servizio_senza_chiave_nel_messaggio(tmp_path):
    cl = ClienteFinto(None, errore=RuntimeError(f"401 Client Error: Unauthorized for url with key {CHIAVE}"))
    with pytest.raises(C.CamsErrore) as ex:
        C.scarica_punto(41.9, 12.5, date(2010, 1, 1), date(2010, 1, 31), CHIAVE, tmp_path, client=cl)
    m = str(ex.value)
    assert CHIAVE not in m and "***" in m and "ADS_API_KEY" in m
    assert not list((tmp_path / "servizi" / "cams").glob("cams_*.csv"))         # nessun file parziale in cache


# ---------------------------------------------------------------- curva kd(kt)
def test_curva_recupera_la_relazione_vera_e_scarta_i_campioni_piccoli():
    s = _serie_sintetica((2010, 2013))
    c = C.curva_kd_kt(s)
    kt, kd = np.array(c["kt"]), np.array(c["kd"])
    assert len(kt) >= 10 and np.allclose(kd, _kd_vero(kt), atol=0.03)
    assert c["n_totale"] > 5000 and c["periodo"][0] == "2010-01-01" and abs(c["scarto_medio_vs_erbs"]) < 0.5
    assert C.curva_kd_kt(s.iloc[:300]) is None                                  # campione troppo piccolo: nessuna curva (resta Erbs)
    assert C.curva_kd_kt([]) is None
    assert len(C.campioni_kt_kd(s)) < len(s)                                    # notte e TOA < 100 W m-2 esclusi


def test_funzione_kd_interpola_e_funziona_con_dask():
    c = {"kt": [0.1, 0.5, 0.9], "kd": [0.9, 0.5, 0.1]}
    f = C.funzione_kd(c)
    out = f(xr.DataArray([0.0, 0.3, 0.7, 1.1], dims="x"))
    assert np.allclose(out.values, [0.9, 0.7, 0.3, 0.1])
    lazy = f(xr.DataArray(np.array([0.3, 0.7]), dims="x").chunk({"x": 1}))
    assert np.allclose(lazy.compute().values, [0.7, 0.3])


def test_kd_personalizzata_cambia_la_scomposizione_e_si_ripristina():
    t = pd.date_range("2010-07-01 06:00", periods=12, freq="h")
    cz = R.cos_zenith(xr.DataArray(np.zeros(12), coords={"time": t, "latitude": 41.9, "longitude": 12.5}, dims="time"), 30)
    toa = (1361 * cz.clip(min=0)).rename("toa")
    f = xr.Dataset({"ghi": 0.5 * toa, "toa": toa})
    base = R.split_direct_diffuse(f, 30)
    assert R.KD_FN is None
    with R.kd_personalizzata(lambda kt: kt * 0 + 0.1):
        cams = R.split_direct_diffuse(f, 30)
    assert R.KD_FN is None
    assert float(cams["dif"].max()) < float(base["dif"].max()) and float(cams["bni"].max()) > float(base["bni"].max())
    with pytest.raises(RuntimeError):
        with R.kd_personalizzata(lambda kt: kt):
            raise RuntimeError("x")
    assert R.KD_FN is None                                                      # ripristinata anche con errore
    assert np.allclose(R.split_direct_diffuse(f, 30)["dif"], base["dif"], equal_nan=True)


# ---------------------------------------------------------------- confronto climatologico
def test_confronto_identico_e_scalato():
    s = _serie_sintetica((2010, 2012))["ghi"]
    c0 = C.confronto_climatologico(s, s)["metriche"]
    assert c0["bias_w_m2"] == pytest.approx(0, abs=1e-9) and c0["rmse_w_m2"] == pytest.approx(0, abs=1e-9) and c0["r_mese_ora"] == pytest.approx(1)
    r = C.confronto_climatologico(s, s * 1.1)
    assert r["metriche"]["bias_pct"] == pytest.approx(10, abs=1e-6) and r["metriche"]["r_mensile"] == pytest.approx(1)
    assert np.allclose(r["mensile"]["differenza_pct"], 10) and len(r["mensile"]) == 12 and len(r["quantili"]) == 5
    assert r["clim_cams"].shape == (12, 24) and "ciclo solare" in r["metriche"]["nota_r"]
    with pytest.raises(ValueError):
        C.confronto_climatologico(s, s.iloc[:0])


def test_confronto_con_periodi_diversi_li_dichiara():
    a, b = _serie_sintetica((2010, 2011), seed=1)["ghi"], _serie_sintetica((2020, 2021), seed=2)["ghi"]
    m = C.confronto_climatologico(a, b)["metriche"]
    assert m["periodo_cams"][0] == "2010-01-01" and m["periodo_modello"][0] == "2020-01-01" and m["giorni_cams"] > 300


# ---------------------------------------------------------------- esecuzione
def test_esegui_senza_chiave_salta_con_messaggio_e_senza_rete(tmp_path):
    z = _zone([(12.5, 41.9)])
    r = C.esegui(z, (date(2010, 1, 1), date(2010, 12, 31)), chiave=None, cache_dir=tmp_path, stampa=False)
    assert r["stato"] == "non_attivo" and "ADS_API_KEY" in r["messaggio"] and "Erbs" in r["messaggio"] and r["curva"] is None and r["richieste"] == 0
    assert not (tmp_path / "servizi").exists()
    f = C.esegui(z, (date(2030, 1, 1), date(2040, 12, 31)), chiave="x", cache_dir=tmp_path, stampa=False)
    assert f["stato"] == "non_attivo" and "fuori dalla copertura" in f["messaggio"]    # il futuro non e coperto


def test_esegui_completo_con_client_simulato(tmp_path):
    z = _zone([(12.5, 41.9), (12.51, 41.9), (13.9, 42.4)])
    cl = ClienteFinto(_serie_sintetica((2010, 2013)))
    r = C.esegui(z, (date(2010, 1, 1), date(2013, 12, 31)), chiave=CHIAVE, cache_dir=tmp_path, riscarica=False, max_punti=4, client=cl, stampa=False)
    assert r["stato"] == "ok" and len(r["punti"]) == 2 and r["richieste"] == 2 and len(cl.chiamate) == 2 and r["curva"]["n_totale"] > 5000
    assert CHIAVE not in repr(C.riepilogo_json(r)) and C.riepilogo_json(r)["attribuzione"].startswith("Contains modified")
    r2 = C.esegui(z, (date(2010, 1, 1), date(2013, 12, 31)), chiave=CHIAVE, cache_dir=tmp_path, riscarica=False, client=cl, stampa=False)
    assert r2["da_cache"] == 2 and r2["richieste"] == 0 and len(cl.chiamate) == 2      # seconda esecuzione: tutto da cache
    err = C.esegui(z, (date(2010, 1, 1), date(2013, 12, 31)), chiave=CHIAVE, cache_dir=tmp_path / "b", client=ClienteFinto(None, errore=RuntimeError("rete")), stampa=False)
    assert err["stato"] == "errore" and "Erbs" in err["messaggio"] and err["curva"] is None
    assert list(r["punti"]["ore"]) == [len(_serie_sintetica((2010, 2013)))] * 2 and r["usa_curva"] is True      # ore per punto, per la tabella del report
    assert C.esegui(z, (date(2010, 1, 1), date(2013, 12, 31)), chiave=CHIAVE, cache_dir=tmp_path, client=cl, usa_curva=False, stampa=False)["usa_curva"] is False


# ---------------------------------------------------------------- confronto con il modello (dataset di radiazione sintetico)
def _rad_modello(anni, lat=41.9, lon=12.5, scala=1.0):
    s = _serie_sintetica(anni, lat, seed=3)
    t = s.index.to_numpy()
    mk = lambda v: (("time", "latitude", "longitude"), np.asarray(v, float)[:, None, None] * np.ones((1, 2, 2)))
    return xr.Dataset({"avg_sdswrf": mk(s["ghi"] * scala), "avg_tdswrf": mk(s["toa"]), "avg_sdlwrf": mk(np.full(len(s), 330.0)),
                       "skt": mk(np.full(len(s), 295.0))}, coords={"time": t, "latitude": [41.9, 42.0], "longitude": [12.5, 12.6]})


def test_confronta_con_modello_effetto_e_confronto():
    serie = _serie_sintetica((2010, 2013), seed=5)
    curva = C.curva_kd_kt(serie)
    cams = {"stato": "ok", "punti": pd.DataFrame({"punto_id": ["P1"], "latitude": [41.9], "longitude": [12.5], "n_zone": [1]}), "serie": {"P1": serie}, "curva": curva}
    out, avvisi = C.confronta_con_modello(cams, _rad_modello((2010, 2011), scala=0.9), _rad_modello((2012, 2013)))
    assert not avvisi and set(out) == {"P1"}
    r = out["P1"]
    assert r["confronto"]["metriche"]["bias_pct"] == pytest.approx(-10, abs=1.5)
    eh, ef = r["effetto_storico"], r["effetto_futuro"]
    assert eh["n_ore"] > 100 and ef["n_ore"] > 100
    assert eh["kd_cams"] < eh["kd_erbs"] and eh["delta_bni"] != 0 and eh["delta_tmr"] != 0   # kd piu alto con cielo sereno (meno BNI) e piu basso con cielo velato: il segno netto dipende dai dati
    assert eh["delta_bni"] == pytest.approx(eh["bni_cams"] - eh["bni_erbs"]) and eh["mesi"] == [6, 7, 8]
    assert out and C.confronta_con_modello({"stato": "non_attivo"}, None)[0] == {}


def test_confronta_con_modello_non_solleva(tmp_path):
    serie = _serie_sintetica((2010, 2011))
    cams = {"stato": "ok", "punti": pd.DataFrame({"punto_id": ["P1"], "latitude": [41.9], "longitude": [12.5], "n_zone": [1]}), "serie": {"P1": serie}, "curva": C.curva_kd_kt(serie)}
    out, avvisi = C.confronta_con_modello(cams, xr.Dataset({"x": ("time", [1.0])}, coords={"time": [pd.Timestamp("2010-01-01")]}))
    assert out == {} and len(avvisi) == 1 and "P1" in avvisi[0]


# ---------------------------------------------------------------- integrazione nella pipeline
def _res_pipeline():
    import edh_climate as E
    from test_pipeline_sun import _raw
    raw_h, raw_f = _raw(2010, 2011), _raw(2012, 2013)
    return dict(raw_h=raw_h, raw_f=raw_f, ind_h=E.compute_indicators(raw_h), ind_f=E.compute_indicators(raw_f), mask=None, windows=((2010, 2011), (2012, 2013)))


def _cams_ok():
    serie = _serie_sintetica((2010, 2011))
    return {"stato": "ok", "punti": pd.DataFrame({"punto_id": ["P1"], "latitude": [41.8], "longitude": [12.4], "n_zone": [1]}), "serie": {"P1": serie},
            "curva": C.curva_kd_kt(serie), "periodo": ("2010-01-01", "2011-12-31"), "avvisi": []}


def test_attach_radiation_usa_la_stessa_curva_per_storico_e_futuro(monkeypatch):
    import edh_pipeline as P
    seen = []
    monkeypatch.setattr(R, "extract_standard", lambda *a, **k: (_rad_modello((2010, 2011)) if a[0] == "historical" else _rad_modello((2012, 2013)), None))

    def fake_sun(raw, rs, **kw):
        seen.append(R.KD_FN)
        return xr.Dataset({"h_utci_sun_ge32": (("year",), [1.0, 2.0])}, coords={"year": [2010, 2011] if raw.time.dt.year.min() == 2010 else [2012, 2013]})

    monkeypatch.setattr(P.S, "compute_sun_indicators", fake_sun)
    monkeypatch.setattr(P.S, "merge_sun", lambda res, a, b: res)
    monkeypatch.setattr(P.E, "window_mean", lambda *a, **k: xr.Dataset())
    monkeypatch.setattr(P.E, "summary_table", lambda *a, **k: None)
    res = P._attach_radiation(_res_pipeline(), bbox=None, windows=((2010, 2011), (2012, 2013)), with_utci=False, cams=_cams_ok())
    assert len(seen) == 2 and seen[0] is not None and seen[1] is not None and R.KD_FN is None
    assert res["cams"]["stato"] == "ok" and "serie" not in res["cams"] and "P1" in res["cams"]["confronto"]
    assert "effetto_futuro" in res["cams"]["confronto"]["P1"]
    seen.clear()
    res2 = P._attach_radiation(_res_pipeline(), bbox=None, windows=((2010, 2011), (2012, 2013)), with_utci=False, cams={"stato": "non_attivo", "messaggio": "manca la chiave"})
    assert seen == [None, None] and res2["cams"]["stato"] == "non_attivo" and res2["cams"]["confronto"] == {}     # senza chiave: Erbs, nulla cambia
    seen.clear()
    P._attach_radiation(_res_pipeline(), bbox=None, windows=((2010, 2011), (2012, 2013)), with_utci=False)
    assert seen == [None, None]


def test_attach_radiation_con_usa_curva_falso_confronta_ma_non_cambia_il_calcolo(monkeypatch):
    import edh_pipeline as P
    seen = []
    monkeypatch.setattr(R, "extract_standard", lambda *a, **k: (_rad_modello((2010, 2011)) if a[0] == "historical" else _rad_modello((2012, 2013)), None))
    monkeypatch.setattr(P.S, "compute_sun_indicators", lambda raw, rs, **kw: seen.append(R.KD_FN) or xr.Dataset({"h_utci_sun_ge32": (("year",), [1.0, 2.0])}, coords={"year": [2010, 2011] if raw.time.dt.year.min() == 2010 else [2012, 2013]}))
    monkeypatch.setattr(P.S, "merge_sun", lambda res, a, b: res)
    monkeypatch.setattr(P.E, "window_mean", lambda *a, **k: xr.Dataset())
    monkeypatch.setattr(P.E, "summary_table", lambda *a, **k: None)
    cams = dict(_cams_ok(), usa_curva=False)
    res = P._attach_radiation(_res_pipeline(), bbox=None, windows=((2010, 2011), (2012, 2013)), with_utci=False, cams=cams)
    assert seen == [None, None]                                                    # il calcolo resta Erbs
    assert "P1" in res["cams"]["confronto"] and res["cams"]["confronto"]["P1"]["confronto"]["metriche"]["giorni_cams"] > 300 and res["cams"]["usa_curva"] is False


def test_run_climate_ignora_cams_senza_radiazione(monkeypatch):
    import edh_pipeline as P

    def fake_run_analysis(bbox, **kw):
        return _res_pipeline()

    monkeypatch.setattr(P.E, "run_analysis", fake_run_analysis)
    monkeypatch.setattr(P.C, "check_res", lambda r: None)
    monkeypatch.setattr(P.C, "check_extraction", lambda *a, **k: None)
    zones = P.prepare_zones((41.8902, 12.4922), buffer_km=1.0)
    with pytest.warns(UserWarning, match="cams ignorato"):
        res = P.run_climate(zones, with_radiation=False, cams=_cams_ok())
    assert res["cams"]["stato"] == "non_applicato"
