# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Test di edh_terreno e dell'ombra con terreno non piano (edh_shadow): derivate, indicatori per zona, WCS INGV simulato, cache senza secondo download,
ripiego Copernicus DEM, correzione di quota. Solo raster e risposte sintetiche: INGV e CDSE reali non raggiunti."""
import io

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import xarray as xr
from pyproj import CRS, Transformer
from shapely.geometry import box

import edh_shadow as S
import edh_terreno as T

CRS32 = CRS.from_epsg(32632)


def _da(arr, x0=700000.0, y0=4640000.0, res=10.0):
    h, w = arr.shape
    xs = x0 + (np.arange(w) + 0.5) * res
    ys = y0 - (np.arange(h) + 0.5) * res
    return xr.DataArray(np.asarray(arr, float), dims=("y", "x"), coords={"y": ys, "x": xs}, attrs={"crs": CRS32})


def _zone(*boxes, crs=32632):
    return gpd.GeoDataFrame({"zone_id": [f"Z{i + 1}" for i in range(len(boxes))]}, geometry=[box(*b) for b in boxes], crs=crs)


def _pendio(verso, pend_deg=20.0, n=60, res=10.0):
    """Piano inclinato che SCENDE verso `verso` ('sud', 'nord', 'est', 'ovest')."""
    j, i = np.mgrid[0:n, 0:n]            # j righe (nord->sud), i colonne (ovest->est)
    g = np.tan(np.radians(pend_deg)) * res
    q = {"sud": -j, "nord": j, "est": -i, "ovest": i}[verso] * g + 500.0
    return q


# ---------------------------------------------------------------- derivate
@pytest.mark.parametrize("verso,az", [("sud", 180.0), ("nord", 0.0), ("est", 90.0), ("ovest", 270.0)])
def test_pendenza_e_azimut_di_un_piano_inclinato(verso, az):
    p, a = T.pendenza_esposizione(_pendio(verso), 10.0)
    c = (slice(5, -5), slice(5, -5))
    assert np.allclose(p[c], 20.0, atol=1e-6)
    d = np.abs((a[c] - az + 180.0) % 360.0 - 180.0)
    assert d.max() < 1e-6


def test_terreno_piano_pendenza_zero_e_nessuna_esposizione():
    p, a = T.pendenza_esposizione(np.full((20, 20), 100.0), 10.0)
    assert np.allclose(p, 0.0)
    assert not T.esposto_sud(p, a).any()


def test_esposto_sud_solo_sud_e_sudovest_e_sopra_soglia():
    az = np.array([0, 90, 157.4, 157.5, 180, 225, 247.4, 247.5, 270, 359.0])
    p = np.full(az.shape, 10.0)
    assert T.esposto_sud(p, az).tolist() == [False, False, False, True, True, True, True, False, False, False]
    assert not T.esposto_sud(np.full(az.shape, 4.9), az).any()      # sotto i 5 gradi l'esposizione non e definita


# ---------------------------------------------------------------- per zona
def test_indicatori_per_zona_su_due_versanti():
    n = 60
    q = np.where(np.arange(n)[None, :] < 30, _pendio("sud", 20.0, n), _pendio("nord", 20.0, n))   # meta ovest scende a sud, meta est a nord
    z = _zone((700000, 4639400, 700290, 4640000), (700310, 4639400, 700600, 4640000))
    t = T.terreno_per_zona(_da(q), z, CRS32)
    assert t["pendenza_media_deg"].iloc[0] == pytest.approx(20.0, abs=0.5)
    assert t["esposizione_sud_pct"].iloc[0] > 95.0 and t["esposizione_sud_pct"].iloc[1] < 5.0
    assert t["quota_media_m"].iloc[0] == pytest.approx(np.nanmean(q[:, :29]), abs=15)


def test_zona_con_troppi_nodata_e_nd():
    a = np.full((60, 60), 100.0)
    a[:40, :] = np.nan
    t = T.terreno_per_zona(_da(a), _zone((700000, 4639400, 700600, 4640000)), CRS32)
    assert t.isna().all().all()


# ---------------------------------------------------------------- ombra con terreno
def test_ombra_con_pendio_verso_nord_a_sole_a_sud():
    n = 80
    h = np.zeros((n, n), "float32")
    piano = S.shadow_mask(h, 5.0, 30, 180)
    assert not piano.any()                                          # senza edifici e a terreno piano nessuna ombra
    # il terreno sale verso sud (il pendio guarda a nord): il sole da sud e coperto dal rilievo
    salita_a_sud = _pendio("nord", 40.0, n, 5.0)                    # scende a nord, sale a sud
    ombra = S.shadow_mask(h, 5.0, 30, 180, terreno=salita_a_sud)
    assert ombra[10:-10, 10:-10].mean() > 0.9                       # pendio a nord con sole a 30 gradi: tutto in ombra del rilievo
    scende_a_sud = _pendio("sud", 40.0, n, 5.0)
    assert not S.shadow_mask(h, 5.0, 30, 180, terreno=scende_a_sud)[10:-10, 10:-10].any()   # pendio a sud: tutto al sole


def test_con_terreno_piano_il_risultato_non_cambia():
    h = np.zeros((100, 100), "float32")
    h[40:50, 45:55] = 20.0
    a = S.shadow_mask(h, 1.0, 45, 180)
    b = S.shadow_mask(h, 1.0, 45, 180, terreno=np.full(h.shape, 730.0))
    assert (a == b).all()


def test_altezza_ostacolo_e_quota_piu_edificio():
    # un edificio basso (6 m) su un colle di 30 m sopra la piana a nord: ombra su un pixel di piana piu lunga di quella dell'edificio da solo
    n = 80
    h = np.zeros((n, n), "float32")
    h[38:42, 38:42] = 6.0
    quota = np.zeros((n, n))
    quota[:42, :] = 0.0
    quota[38:42, 38:42] = 30.0
    a = S.shadow_mask(h, 2.0, 45, 180, terreno=np.zeros((n, n)))
    b = S.shadow_mask(h, 2.0, 45, 180, terreno=quota)
    assert b.sum() > a.sum() and b[:38, 38:42].sum() > a[:38, 38:42].sum()


def test_terreno_forma_diversa_errore():
    with pytest.raises(ValueError):
        S.shadow_mask(np.zeros((10, 10)), 1.0, 30, 180, terreno=np.zeros((5, 5)))


def test_compute_shade_con_terreno_e_pendio_sintetico():
    # zona di 200 x 200 m su un pendio a nord (35 gradi) con il sole d inverno a 22-25 gradi: con il terreno ombra alta, senza terreno nulla
    zones = _zone((700000, 4639800, 700200, 4640000))
    bld = gpd.GeoDataFrame({"height": [3.0]}, geometry=[box(700500, 4639000, 700510, 4639010)], crs=32632)     # un edificio lontano (solo per dati validi)
    n = 80
    dem = _da(_pendio("nord", 35.0, n, 10.0), x0=699600.0, y0=4640400.0)
    senza = S.compute_shade(zones, buildings=bld, res=10.0, margin_m=200.0, months=(12,), solar_hours=(11, 12, 13), uncertainty=0, min_height_m=0)
    con = S.compute_shade(zones, buildings=bld, res=10.0, margin_m=200.0, months=(12,), solar_hours=(11, 12, 13), uncertainty=0, min_height_m=0, terreno=(dem, CRS32), fonte_terreno="DEM di prova")
    assert senza["ombra_pct"].iloc[0] < 5.0
    assert con["ombra_pct"].iloc[0] > 80.0
    assert con.attrs["terreno_usato"] and "terreno da modello digitale" in con.attrs["metodo"] and con.attrs["fonte_terreno"] == "DEM di prova"
    assert not senza.attrs["terreno_usato"] and "terreno piano" in senza.attrs["metodo"]


def test_compute_shade_terreno_fuori_area_ripiega_a_terreno_piano():
    zones = _zone((700000, 4639800, 700200, 4640000))
    bld = gpd.GeoDataFrame({"height": [3.0]}, geometry=[box(700100, 4639900, 700110, 4639910)], crs=32632)
    lontano = _da(_pendio("nord", 35.0, 20, 10.0), x0=800000.0, y0=4700000.0)
    with pytest.warns(UserWarning, match="non copre"):
        t = S.compute_shade(zones, buildings=bld, res=10.0, margin_m=100.0, months=(12,), solar_hours=(12,), uncertainty=0, min_height_m=0, terreno=(lontano, CRS32))
    assert not t.attrs["terreno_usato"]


# ---------------------------------------------------------------- WCS INGV simulato
def _tiff(arr, x0, y1, res=10.0, nodata=-9999.0):
    import rasterio
    from rasterio.io import MemoryFile
    from rasterio.transform import from_origin
    with MemoryFile() as mf:
        with mf.open(driver="GTiff", height=arr.shape[0], width=arr.shape[1], count=1, dtype="float32", crs=CRS32.to_wkt(), transform=from_origin(x0, y1, res, res), nodata=nodata) as d:
            d.write(arr.astype("float32"), 1)
        return mf.read()


class Risposta:
    def __init__(self, status=200, content=b"", tipo="image/tiff", text=""):
        self.status_code, self.content, self.headers, self.text = status, content, {"content-type": tipo}, text


class WCS:
    """Servizio WCS finto: quota = 100 + (x - 700000) / 10 + 2 (y - 4600000) / 10; registra le richieste; fuori da un rettangolo restituisce nodata."""
    def __init__(self, nodata_fuori=None, errore=None):
        self.chiamate, self.nodata_fuori, self.errore = [], nodata_fuori, errore

    def get(self, url, params=None, timeout=None):
        self.chiamate.append(params)
        if self.errore is not None:
            if isinstance(self.errore, Exception):
                raise self.errore
            return Risposta(self.errore, text="errore")
        E = [float(v) for v in params["subset"][0][2:-1].split(",")]
        N = [float(v) for v in params["subset"][1][2:-1].split(",")]
        w, h = int(round((E[1] - E[0]) / 10)), int(round((N[1] - N[0]) / 10))
        xs, ys = E[0] + (np.arange(w) + 0.5) * 10, N[1] - (np.arange(h) + 0.5) * 10
        q = 100 + (xs[None, :] - 700000) / 10 + 2 * (ys[:, None] - 4600000) / 10
        if self.nodata_fuori is not None:
            q = np.where(self.nodata_fuori(xs[None, :], ys[:, None]), q, -9999.0)
        return Risposta(content=_tiff(q, E[0], N[1]))


def _zone_it():
    """Due zone vicino a Roma (UTM 32N: x ~ 789000, y ~ 4645000), come coordinate WGS84."""
    t = Transformer.from_crs(32632, 4326, always_xy=True)
    x0, y0 = 788000.0, 4644000.0
    return _zone((x0, y0, x0 + 300, y0 + 300), (x0 + 400, y0, x0 + 700, y0 + 300)).to_crs(4326), (x0, y0)


def test_wcs_ritaglio_con_margine_cache_e_nessun_secondo_download(tmp_path):
    zones, _ = _zone_it()
    s = WCS()
    da, crs, orig = T.scarica_tinitaly(zones, 500.0, tmp_path, session=s, sleep=lambda x: None)
    assert orig == "rete" and len(s.chiamate) == 1 and crs.to_epsg() == 32632
    assert all(p["service"] == "WCS" and p["coverageId"] == "TINItaly_1_1__tinitaly_dem" and p["format"] == "image/tiff" for p in s.chiamate)
    b = T.bounds_wcs(zones, 500.0)
    assert da.sizes["x"] == round((b[2] - b[0]) / 10) and da.sizes["y"] == round((b[3] - b[1]) / 10)
    assert da.attrs["crs"].to_epsg() == 32632 and np.isfinite(da.values).all()
    xc, yc = float(da["x"][3]), float(da["y"][5])
    assert float(da[5, 3]) == pytest.approx(100 + (xc - 700000) / 10 + 2 * (yc - 4600000) / 10, abs=1e-3)
    # stessa area: nessun secondo download; margine piu piccolo: anche (il file in cache contiene l'area)
    for m in (500.0, 200.0):
        da2, _, o2 = T.scarica_tinitaly(zones, m, tmp_path, session=s, sleep=lambda x: None)
        assert o2 == "cache"
    assert len(s.chiamate) == 1
    # margine piu grande: nuova richiesta (la cache non contiene l'area)
    T.scarica_tinitaly(zones, 900.0, tmp_path, session=s, sleep=lambda x: None)
    assert len(s.chiamate) == 2


def test_wcs_a_riquadri_per_aree_grandi(tmp_path, monkeypatch):
    zones, _ = _zone_it()
    monkeypatch.setattr(T, "WCS_TILE_PX", 40)
    s = WCS()
    da, _, _ = T.scarica_tinitaly(zones, 500.0, tmp_path, session=s, sleep=lambda x: None)
    assert len(s.chiamate) > 4
    assert np.isfinite(da.values).all() and np.nanmin(da.values) < np.nanmax(da.values)


def test_wcs_fuori_estensione_non_chiama_la_rete(tmp_path):
    z = _zone((2.20, 48.8, 2.30, 48.9), crs=4326)        # Parigi
    s = WCS()
    with pytest.raises(ValueError, match="fuori"):
        T.scarica_tinitaly(z, 500.0, tmp_path, session=s)
    assert s.chiamate == []


def test_wcs_area_senza_valori_non_e_italia(tmp_path):
    zones, _ = _zone_it()
    s = WCS(nodata_fuori=lambda x, y: x < 0)               # tutto nodata
    with pytest.raises(ValueError, match="non copre"):
        T.scarica_tinitaly(zones, 500.0, tmp_path, session=s, sleep=lambda x: None)


def test_wcs_non_risponde_errore_dopo_ripetizioni(tmp_path):
    zones, _ = _zone_it()
    s = WCS(errore=503)
    with pytest.raises(RuntimeError, match="4 tentativi"):
        T.scarica_tinitaly(zones, 500.0, tmp_path, session=s, sleep=lambda x: None)
    assert len(s.chiamate) == 4
    with pytest.raises(RuntimeError, match="rete"):
        T.scarica_tinitaly(zones, 500.0, tmp_path, session=WCS(errore=ConnectionError("x")), sleep=lambda x: None)


# ---------------------------------------------------------------- CDSE (ripiego)
class Cdse:
    def __init__(self, rifiuta_30=False, status=200):
        self.richieste, self.rifiuta_30, self.status = [], rifiuta_30, status

    def post(self, url, headers=None, json=None, timeout=None):
        self.richieste.append(json)
        ist = json["input"]["data"][0]["dataFilter"]["demInstance"]
        if self.status != 200:
            return Risposta(self.status, text="x")
        if self.rifiuta_30 and ist == "COPERNICUS_30":
            return Risposta(403, text="CCM registration required")
        w, h = json["output"]["width"], json["output"]["height"]
        return Risposta(content=_tiff(np.full((h, w), 250.0), 0, 0, 30.0))


def test_cdse_dem_30_con_cache_e_nessun_secondo_download(tmp_path):
    zones = _zone((2.20, 48.8, 2.22, 48.82), crs=4326)
    c = Cdse()
    da, crs, ist = T.scarica_cdse_dem(zones, 300.0, "tok", tmp_path, session=c, sleep=lambda x: None)
    assert ist == "COPERNICUS_30" and len(c.richieste) >= 1 and np.allclose(da.values, 250.0)
    assert c.richieste[0]["input"]["data"][0]["type"] == "dem" and c.richieste[0]["input"]["data"][0]["dataFilter"]["demInstance"] == "COPERNICUS_30"
    n = len(c.richieste)
    da2, _, ist2 = T.scarica_cdse_dem(zones, 300.0, None, tmp_path, session=c)           # senza token: dalla cache
    assert ist2 == "COPERNICUS_30" and len(c.richieste) == n


def test_cdse_30_non_accessibile_ripiega_su_90_e_lo_dichiara(tmp_path):
    zones = _zone((2.20, 48.8, 2.22, 48.82), crs=4326)
    c = Cdse(rifiuta_30=True)
    with pytest.warns(UserWarning, match="COPERNICUS_90"):
        da, crs, ist = T.scarica_cdse_dem(zones, 300.0, "tok", tmp_path, session=c, sleep=lambda x: None)
    assert ist == "COPERNICUS_90" and any(r["input"]["data"][0]["dataFilter"]["demInstance"] == "COPERNICUS_90" for r in c.richieste)


def test_cdse_senza_credenziali_e_senza_cache_errore_chiaro(tmp_path):
    zones = _zone((2.20, 48.8, 2.22, 48.82), crs=4326)
    with pytest.raises(RuntimeError, match="credenziali"):
        T.scarica_cdse_dem(zones, 300.0, None, tmp_path)


# ---------------------------------------------------------------- esegui
def test_esegui_italia_usa_ingv_e_riempie_le_colonne(tmp_path):
    zones, _ = _zone_it()
    zones["zone_id"] = ["A", "B"]
    r = T.esegui(zones, cache_dir=tmp_path, margin_km=0.3, shade_margin_m=100.0, session=WCS(), sleep=lambda x: None)
    assert r["meta"]["stato"] == "completo" and r["meta"]["terreno"]["sorgente"] == "ingv" and r["meta"]["terreno"]["margine_m"] == 300.0
    assert set(T.COLONNE) <= set(r["zones"].columns) and r["zones"][list(T.COLONNE)].notna().all().all()
    assert r["dem"] is not None and set(r["strati"]) == {"quota", "pendenza"} and r["meta"]["avvisi"] == []
    assert r["zones"]["pendenza_media_deg"].iloc[0] == pytest.approx(np.degrees(np.arctan(np.hypot(0.1, 0.2))), abs=0.05)    # gradiente 0,1 in x e 0,2 in y
    assert "INGV" in r["meta"]["fonti"][0] and "CC BY 4.0" in r["meta"]["fonti"][0]


def test_esegui_margine_e_il_maggiore_fra_ricerca_e_ombra(tmp_path):
    zones, _ = _zone_it()
    r = T.esegui(zones, cache_dir=tmp_path, margin_km=0.1, shade_margin_m=400.0, session=WCS(), sleep=lambda x: None)
    assert r["meta"]["terreno"]["margine_m"] == 400.0


def test_esegui_ingv_non_risponde_ripiega_su_cdse_e_lo_dichiara(tmp_path):
    zones, _ = _zone_it()
    r = T.esegui(zones, cache_dir=tmp_path, token="tok", margin_km=0.3, session=WCS(errore=503), session_cdse=Cdse(), sleep=lambda x: None)
    assert r["meta"]["stato"] == "completo" and r["meta"]["terreno"]["sorgente"] == "cdse30"
    assert any("TINITALY non usato" in a for a in r["meta"]["avvisi"]) and "Copernicus DEM" in r["meta"]["fonti"][0]


def test_esegui_senza_dati_e_nd_non_zero(tmp_path):
    zones, _ = _zone_it()
    r = T.esegui(zones, cache_dir=tmp_path, token=None, margin_km=0.3, session=WCS(errore=503), sleep=lambda x: None)
    assert r["meta"]["stato"] == "non_eseguito" and r["dem"] is None and r["zones"].get("quota_media_m") is None
    assert r["tab"].isna().all().all() and any("n.d." in a for a in r["meta"]["avvisi"])


def test_esegui_cdse_90_dichiara_la_risoluzione(tmp_path):
    zones = _zone((2.20, 48.8, 2.22, 48.82), crs=4326)
    zones["zone_id"] = ["P"]
    with pytest.warns(UserWarning):
        r = T.esegui(zones, cache_dir=tmp_path, token="tok", margin_km=0.3, session_cdse=Cdse(rifiuta_30=True), sleep=lambda x: None)
    assert r["meta"]["terreno"]["sorgente"] == "cdse90" and any("90 m" in a for a in r["meta"]["avvisi"])


# ---------------------------------------------------------------- correzione di quota
def test_correzione_temperatura_gradiente_6_5_k_km():
    assert float(T.correzione_temperatura_k(1000.0, 0.0).iloc[0]) == pytest.approx(-6.5)
    assert float(T.correzione_temperatura_k(0.0, 500.0).iloc[0]) == pytest.approx(3.25)
    assert float(T.correzione_temperatura_k(300.0, 300.0).iloc[0]) == 0.0
    assert np.isnan(T.correzione_temperatura_k(np.nan, 300.0).iloc[0])
    assert T.QUOTA_GRADIENTE_K_KM == 6.5


def test_applica_correzione_solo_a_indicatori_in_gradi():
    t = pd.DataFrame({"heat_index_max": [35.0, 36.0], "h_utci_ge32": [20.0, 30.0]}, index=["A", "B"])
    r = T.applica_correzione(t, pd.Series({"A": -2.0, "B": 1.0}))
    assert r["heat_index_max"].tolist() == [33.0, 37.0] and r["h_utci_ge32"].tolist() == [20.0, 30.0]
    assert t["heat_index_max"].tolist() == [35.0, 36.0]      # l'originale non cambia


def test_correzione_zone_con_quota_di_cella():
    zones = gpd.GeoDataFrame({"zone_id": ["A"]}, geometry=[box(12.40, 41.40, 12.45, 41.45)], crs=4326)
    lat, lon = np.array([41.35, 41.55]), np.array([12.35, 12.55])
    orog = xr.DataArray(np.full((2, 2), 100.0), dims=("latitude", "longitude"), coords={"latitude": lat, "longitude": lon})
    d = T.correzione_zone_k(zones, pd.Series([900.0]), orog)
    assert float(d.iloc[0]) == pytest.approx(-6.5 * 0.8, abs=1e-6)       # zona 800 m sopra la cella: -5,2 K


def test_correzione_nel_rischio_senza_correzione_identica_e_effetto_sui_soli_indicatori_in_gradi():
    import edh_rischio_sottoindici as R
    from test_rischio_sottoindici import sint_res, sint_zone
    res, ind = sint_res()
    z = sint_zone()
    base = R.prepara_contesto(z, res, ind)
    assert base["correzione_quota"] is None
    delta = pd.Series(-2.0, index=z["zone_id"].values)
    con = R.prepara_contesto(z, res, ind, correzione_k=delta)
    assert con["correzione_quota"]["gradiente_k_km"] == 6.5
    for sc in ("storico", "futuro"):
        a, b = base["tabelle"][sc], con["tabelle"][sc]
        for c in a.columns:
            if c in T.TEMPERATURE_INDICATORI:
                assert np.allclose(b[c] - a[c], -2.0, equal_nan=True)
            else:
                assert np.allclose(b[c], a[c], equal_nan=True)
    r = R.calcola_rischio_multi(z, res, ind, ctx=con)
    assert r.attrs["correzione_quota"]["delta_k"]


# ---------------------------------------------------------------- correzione di quota: solo con la quota REALE della cella
def _zone_a(quota=900.0):
    z = gpd.GeoDataFrame({"zone_id": ["A", "B"]}, geometry=[box(12.40, 41.40, 12.45, 41.45), box(12.46, 41.40, 12.49, 41.45)], crs=4326)
    z["quota_media_m"] = [quota, 20.0]
    return z


def _clima(nome="orog", valore=100.0, fattore=1.0):
    lat, lon = np.array([41.35, 41.55]), np.array([12.35, 12.55])
    da = xr.DataArray(np.full((2, 2), valore * fattore), dims=("latitude", "longitude"), coords={"latitude": lat, "longitude": lon})
    return {nome: da}


def test_quota_cella_clima_da_orografia_e_da_geopotenziale_e_mai_assunta():
    da, orig = T.quota_cella_clima(_clima("orog", 250.0))
    assert float(da.mean()) == pytest.approx(250.0) and "orog" in orig
    da, orig = T.quota_cella_clima(_clima("z", 250.0, fattore=T.G_STD))            # geopotenziale in m2 s-2
    assert float(da.mean()) == pytest.approx(250.0) and "geopotenziale" in orig
    da, motivo = T.quota_cella_clima({})
    assert da is None and "non contiene la quota" in motivo
    da, motivo = T.quota_cella_clima(None)
    assert da is None
    da, motivo = T.quota_cella_clima(_clima("orog", np.nan))
    assert da is None and "mancante" in motivo
    da, motivo = T.quota_cella_clima(_clima("orog", 2.0e5))                          # geopotenziale scambiato per metri: non plausibile
    assert da is None and "plausibile" in motivo


def test_prepara_correzione_applicata_con_tabella_per_zona():
    c = T.prepara_correzione(_zone_a(), _clima("orog", 100.0), attiva=True)
    assert c["applicata"] and c["attiva"] and "APPLICATA" in c["messaggio"]
    t = c["tabella"]
    assert list(t.columns) == ["zone_id", "quota_zona_m", "quota_cella_m", "differenza_m", "correzione_k", "stato"]
    assert t["quota_cella_m"].tolist() == pytest.approx([100.0, 100.0])
    assert t["differenza_m"].tolist() == pytest.approx([800.0, -80.0]) and t["correzione_k"].tolist() == pytest.approx([-5.2, 0.52])
    assert c["delta_k"]["A"] == pytest.approx(-5.2) and c["indicatori_corretti"] == list(T.TEMPERATURE_INDICATORI)
    r = T.tabella_correzione_report(t)
    assert list(r.columns) == ["Zona", "Quota zona (m)", "Quota cella (m)", "Differenza (m)", "Correzione (K)", "Stato"] and r["Correzione (K)"].tolist() == ["-5,20", "0,52"]


def test_prepara_correzione_senza_quota_di_cella_salta_con_messaggio_chiaro():
    c = T.prepara_correzione(_zone_a(), {}, attiva=True)
    assert not c["applicata"] and c["delta_k"] is None and c["tabella"] is None
    assert "NON applicata" in c["messaggio"] and "mai una quota assunta" in c["messaggio"] and "non contiene la quota" in c["messaggio"]


def test_prepara_correzione_senza_quota_delle_zone_o_disattivata():
    z = _zone_a().drop(columns="quota_media_m")
    c = T.prepara_correzione(z, _clima(), attiva=True)
    assert not c["applicata"] and "manca la quota delle zone" in c["messaggio"]
    c = T.prepara_correzione(_zone_a(), _clima(), attiva=False)
    assert not c["applicata"] and not c["attiva"] and "disattivata" in c["messaggio"]
    z = _zone_a()
    z["quota_media_m"] = np.nan
    assert not T.prepara_correzione(z, _clima(), attiva=True)["applicata"]


def test_prepara_correzione_zona_senza_quota_resta_non_corretta():
    z = _zone_a()
    z.loc[1, "quota_media_m"] = np.nan
    c = T.prepara_correzione(z, _clima("orog", 100.0), attiva=True)
    assert c["applicata"] and c["tabella"]["stato"].tolist()[0] == "applicata" and "non applicata" in c["tabella"]["stato"].tolist()[1]
    assert "1 zone senza" in c["messaggio"]


def test_report_correzione_di_quota_applicata_e_non_applicata():
    from docx import Document
    import edh_report_layout as RL
    d = Document()
    RL._correzione_quota(d, "9.9", T.prepara_correzione(_zone_a(), _clima("orog", 100.0)))
    testo = "\n".join(p.text for p in d.paragraphs)
    assert "Correzione della temperatura per differenza di quota" in testo and "APPLICATA" in testo and "non sono corretti" in testo
    assert len(d.tables) == 1 and [c.text for c in d.tables[0].rows[0].cells] == ["Zona", "Quota zona (m)", "Quota cella (m)", "Differenza (m)", "Correzione (K)", "Stato"]
    d = Document()
    RL._correzione_quota(d, "9.9", T.prepara_correzione(_zone_a(), {}))
    assert len(d.tables) == 0 and "NON applicata" in "\n".join(p.text for p in d.paragraphs)


# ---------------------------------------------------------------- etichette, descrizioni, strati
def test_etichette_descrizioni_e_unita_dei_nuovi_indicatori():
    import edh_descrizioni as D
    import edh_labels as L
    for c in T.COLONNE:
        assert L.indicator_label(c) == T.ETICHETTE[c] and D.descrizione(c)
        assert c in T.NOME_FILE and c in T.CMAP and c in T.DESCRIZIONI
    assert "[°]" in L.indicator_label_unit("pendenza_media_deg") or "°" in L.indicator_label_unit("pendenza_media_deg")


def test_strati_zone_e_sintesi():
    zones, _ = _zone_it()
    z = T.aggiungi_a_zone(zones, pd.DataFrame({"quota_media_m": [100.0, 300.0], "pendenza_media_deg": [2.0, 6.0], "esposizione_sud_pct": [10.0, 30.0]}, index=zones.index))
    st = T.strati_zone(z)
    assert [s["key"] for s in st] == list(T.COLONNE) and st[2]["hi"] == 100.0 and st[0]["lo"] == 100.0
    sv = T.sintesi_valori(z)
    assert sv.loc[0, "Media"] == pytest.approx(200.0) and list(sv.columns)[:2] == ["Indicatore", "Zone con dato"]


def test_strati_quota_e_pendenza_nella_mappa_di_esposizione():
    import edh_mappe_esposizione as ME
    z = _zone((700100, 4639700, 700300, 4639900))
    q = _da(_pendio("sud", 20.0, n=100))
    strati = {"quota": T.strato_quota(q, CRS32), "pendenza": T.strato_pendenza(q, CRS32)}
    st = ME.prepara_strati(z, strati, max_px=60)
    assert st["errori"] == [] and st["quota"]["cmap"] == "terrain" and st["pendenza"]["cmap"] == "YlOrBr"
    assert st["quota"]["unita"] == "m" and st["pendenza"]["unita"] == "gradi" and st["pendenza"]["vmin"] == 0.0
    assert st["quota"]["vmax"] > st["quota"]["vmin"] and st["pendenza"]["vmax"] > st["pendenza"]["vmin"]
    assert ME.disponibilita(st)["quota"] and "quota" not in ME.disponibilita(ME.prepara_strati(z, None))
    spec = ME.spec_mappa(st)
    assert {"quota", "pendenza"} <= {r["id"] for r in spec["raster"]}
    assert all(r["legenda"]["tipo"] == "gradiente" for r in spec["raster"] if r["id"] in ("quota", "pendenza"))


def test_configurazione_della_sezione_terreno():
    import edh_config as CFG
    assert CFG.predefiniti("5b2") == {"TERRENO_USA": True, "OMBRA_CON_TERRENO": True, "OMBRA_TERRENO_COPERNICUS": False, "SOGLIA_PENDENZA_DEG": 5.0,
                                      "QUOTA_CORREGGI_T": True, "QUOTA_GRADIENTE_K_KM": 6.5, "SHADE_MARGIN_M": 200.0}      # correzione di quota attiva di default (solo con la quota reale della cella)
    assert CFG.predefiniti("5b2")["QUOTA_GRADIENTE_K_KM"] == T.QUOTA_GRADIENTE_K_KM and CFG.predefiniti("5b2")["SOGLIA_PENDENZA_DEG"] == T.SOGLIA_PENDENZA_DEG
    for n, v in (("TERRENO_USA", "si"), ("QUOTA_CORREGGI_T", 1), ("SOGLIA_PENDENZA_DEG", 95), ("QUOTA_GRADIENTE_K_KM", 0)):
        g = dict(CFG.predefiniti("5b2"), **{n: v})
        with pytest.raises(Exception, match=n):
            CFG.applica(g, "5b2", mostra=False)


def test_terreno_per_ombra_solo_terreno_nudo_salvo_scelta_esplicita():
    dem = (_da(np.zeros((5, 5))), CRS32)
    ing = {"dem": dem, "meta": {"terreno": {"sorgente": "ingv", "fonte": "F-ingv", "fonte_dati": "TINITALY"}}}
    cop = {"dem": dem, "meta": {"terreno": {"sorgente": "cdse30", "fonte": "F-cop", "fonte_dati": "Copernicus DEM"}}}
    assert T.terreno_per_ombra(ing)[:2] == (dem, "F-ingv")
    assert T.terreno_per_ombra(ing, usa=False)[0] is None
    d, f, nota = T.terreno_per_ombra(cop)
    assert d is None and f is None and "due volte" in nota and "OMBRA_TERRENO_COPERNICUS" in nota
    assert T.terreno_per_ombra(cop, copernicus=True)[:2] == (dem, "F-cop")
    assert T.terreno_per_ombra(None)[0] is None and T.terreno_per_ombra({"dem": None, "meta": {}})[0] is None


def test_correzione_con_quota_di_cella_unica_vale_per_tutte_le_zone():
    k = T.correzione_temperatura_k(pd.Series({"A": 150.0, "B": 950.0}), 150.0)
    assert k["A"] == 0.0 and k["B"] == pytest.approx(-5.2) and k.notna().all()
