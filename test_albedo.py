# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Albedo a onde corte da Sentinel-2 (edh_albedo, opzione ALBEDO_FONTE): coefficienti di Bonafoni e Sekertekin 2020, evalscript eseguito con node, richiesta a due bande con risposte simulate
(nessuna chiamata reale a Copernicus), media di zona, ripiego sul modello, applicazione alla radiazione riflessa e confronto prima/dopo su Tmr, UTCI e WBGT, sezione del report e manifest.
Solo dati sintetici: nessuna rete, nessun dato EDH o Sentinel reale."""
import json
import shutil
import subprocess
from datetime import date

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import xarray as xr
from rasterio.io import MemoryFile
from rasterio.transform import from_bounds
from shapely.geometry import box

import edh_albedo as AL
import edh_quota_serie as QS
import edh_raster_nativo as RN
import edh_risk_sun as S
import edh_sentinel as SE
import edh_sentinel_raster as SR
import edh_cache_servizi as CS

OGGI = date(2025, 1, 10)      # l'ultima estate conclusa e 2024
needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node non disponibile")


# ---------------------------------------------------------------- coefficienti e formula
def test_coefficienti_di_bonafoni_e_sekertekin_2020():
    assert AL.COEFF == {"B02": 0.2266, "B03": 0.1236, "B04": 0.1573, "B08": 0.3417, "B11": 0.1170, "B12": 0.0338}
    assert sum(AL.COEFF.values()) == pytest.approx(1.0, abs=1e-12)           # nessun termine noto: una superficie grigia ha albedo uguale alla riflettanza
    assert AL.albedo_da_bande(0.2, 0.2, 0.2, 0.2, 0.2, 0.2) == pytest.approx(0.2)
    assert AL.albedo_da_bande(0.1, 0.2, 0.3, 0.4, 0.5, 0.6) == pytest.approx(0.2266 * 0.1 + 0.1236 * 0.2 + 0.1573 * 0.3 + 0.3417 * 0.4 + 0.117 * 0.5 + 0.0338 * 0.6)
    assert "10.1109/LGRS.2020.2967085" in AL.RIFERIMENTO and AL.DOI == "10.1109/LGRS.2020.2967085"
    # i coefficienti di Liu et al. (B8A, termine noto) non sono quelli di questo modulo
    assert "B8A" not in AL.COEFF and set(AL.COEFF) == {"B02", "B03", "B04", "B08", "B11", "B12"}


def test_fonte_valida():
    assert AL.controlla_fonte("sentinel2") == "sentinel2" and AL.controlla_fonte("modello") == "modello"
    with pytest.raises(ValueError, match="ALBEDO_FONTE"):
        AL.controlla_fonte("landsat")


# ---------------------------------------------------------------- evalscript e richiesta
def test_evalscript_albedo_ha_due_bande_e_i_coefficienti():
    e = SR.evalscript_ndvi(con_albedo=True)
    assert "bands: 2" in e and "UINT16" in e and "ORBIT" in e
    for b in ("B02", "B03", "B04", "B08", "B11", "B12"):
        assert f'"{b}"' in e and f"W_{b} = {AL.COEFF[b]}" in e
    assert "B8A" not in e
    assert "bands: 2" not in SR.evalscript_ndvi() and SR._evalscript("ndvi", con_albedo=False) == SR.evalscript_ndvi()    # senza albedo l'NDVI resta quello di prima


@needs_node
def test_evalscript_albedo_mediana_stesse_osservazioni_e_maschere():
    def s(b02, b03, b04, b08, b11, b12, scl=4, mask=1):
        return {"B02": b02, "B03": b03, "B04": b04, "B08": b08, "B11": b11, "B12": b12, "SCL": scl, "dataMask": mask}
    js = SR.evalscript_ndvi(con_albedo=True)

    def run(campioni):
        r = subprocess.run(["node", "-e", js + "\nconsole.log(JSON.stringify(evaluatePixel(" + json.dumps(campioni) + ")));\n"], capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, r.stderr
        return json.loads(r.stdout)
    a1 = AL.albedo_da_bande(0.1, 0.1, 0.1, 0.3, 0.2, 0.1)
    a2 = AL.albedo_da_bande(0.1, 0.1, 0.1, 0.4, 0.2, 0.1)
    q = run([s(0.1, 0.1, 0.1, 0.3, 0.2, 0.1), s(0.1, 0.1, 0.1, 0.4, 0.2, 0.1), s(0.9, 0.9, 0.9, 0.9, 0.9, 0.9, scl=9), s(0.9, 0.9, 0.9, 0.9, 0.9, 0.9, mask=0)])
    assert q[0] == 15500                                              # NDVI come senza albedo (0,5 e 0,6: mediana 0,55)
    assert abs(q[1] / 1e4 - 0.5 * (a1 + a2)) < 1e-4                  # albedo = mediana delle STESSE osservazioni (nuvole e dataMask 0 escluse)
    assert run([s(0.1, 0.1, 0.1, 0.3, 0.2, 0.1)]) == [0, 0]          # una sola osservazione: sotto il minimo
    assert run([s(0.1, 0.1, 0.1, 0.3, 0.2, 0.1, scl=8), s(0.1, 0.1, 0.1, 0.3, 0.2, 0.1, scl=3)]) == [0, 0]
    assert run([s(1, 1, 1, 1, 1, 1), s(1, 1, 1, 1, 1, 1)])[1] == 10000   # albedo limitata a 1
    assert run([s(0.1, 0.1, 0.1, 0.3, 0.2, 0.1), s(0.1, 0.1, 0.1, 0.3, 0.2, 0.1), s(0.1, 0.1, 0.1, 0.3, 0.2, 0.1, scl=9)]) != [0, 0]


def test_stima_pu_con_albedo_sette_bande():
    base = SR.stima_pu("ndvi", 400, 400)
    con = SR.stima_pu("ndvi", 400, 400, con_albedo=True)
    assert con == pytest.approx(base * 7.0 / 3.0, rel=1e-9) and SR.BANDE_NDVI_ALBEDO == 7
    assert SR.stima_pu("lst_giorno", 400, 400, con_albedo=True) == SR.stima_pu("lst_giorno", 400, 400)   # l'albedo riguarda solo la richiesta dell'NDVI


def test_nome_file_e_payload_con_albedo():
    epsg, b, w, h, res = SR.riquadro(_zones(), 200.0, 10.0)
    n0, n1 = SR._nome_file("ndvi", 2024, epsg, b, res, None), SR._nome_file("ndvi", 2024, epsg, b, res, None, True)
    assert n0 != n1 and "_albedo_" in n1 and "_albedo_" not in n0
    # la cache dell'NDVI senza albedo non cambia: stessa chiave di prima (parti storiche della chiave)
    k = CS.chiave("sentinel_raster", SR.VERSIONE, "ndvi", int(epsg), [round(float(x), 1) for x in b], float(res), 2024, list(SE.SCL_VALIDE), None, SE.MIN_GIORNI["ndvi"], SR.MAX_NUVOLE_S2)
    assert n0 == f"raster_ndvi_2024_{k}.tif"
    assert SR._nome_file("lst_giorno", 2024, epsg, b, res, None, True) == SR._nome_file("lst_giorno", 2024, epsg, b, res, None)
    p = SR.payload("ndvi", epsg, b, w, h, 2024, con_albedo=True)
    assert "bands: 2" in p["input"]["data"][0]["evalscript"] if "evalscript" in p["input"]["data"][0] else "bands: 2" in p["evalscript"]


# ---------------------------------------------------------------- Process API simulata (GeoTIFF a due bande)
class _R:
    def __init__(self, status=200, content=b"", headers=None):
        self.status_code, self.content, self.headers, self.text = status, content, headers or {}, ""

    def json(self):
        return {"access_token": "TOKEN-SEGRETO-1"}


def _zones():
    return gpd.GeoDataFrame({"zone_id": ["A", "B"]}, geometry=[box(12.40, 41.80, 12.405, 41.805), box(12.405, 41.80, 12.41, 41.805)], crs=4326)


def _tiff2(p, q1, q2):
    b = p["input"]["bounds"]["bbox"]
    w, h = p["output"]["width"], p["output"]["height"]
    epsg = int(p["input"]["bounds"]["properties"]["crs"].rsplit("/", 1)[1])
    with MemoryFile() as mf:
        with mf.open(driver="GTiff", height=h, width=w, count=2, dtype="uint16", crs=f"EPSG:{epsg}", transform=from_bounds(*b, w, h)) as dst:
            dst.write(np.asarray(q1(h, w), dtype="uint16"), 1)
            dst.write(np.asarray(q2(h, w), dtype="uint16"), 2)
        return mf.read()


class _Sess:
    def __init__(self, albedo_q=2500, solo_una_banda=False):
        self.calls, self.albedo_q, self.una = [], albedo_q, solo_una_banda

    def post(self, url, **kw):
        self.calls.append((url, kw))
        if url == SE.TOKEN_URL:
            return _R(200)
        p = kw["json"]
        if self.una:
            return _R(200, _tiff_una(p), headers={"x-processingunits-spent": "1.0"})
        return _R(200, _tiff2(p, lambda h, w: np.full((h, w), 15000), lambda h, w: np.full((h, w), self.albedo_q) if np.isscalar(self.albedo_q) else self.albedo_q(h, w)), headers={"x-processingunits-spent": "1.0"})

    def richieste(self):
        return [c for c in self.calls if c[0] != SE.TOKEN_URL]


def _tiff_una(p):
    b = p["input"]["bounds"]["bbox"]
    w, h = p["output"]["width"], p["output"]["height"]
    epsg = int(p["input"]["bounds"]["properties"]["crs"].rsplit("/", 1)[1])
    with MemoryFile() as mf:
        with mf.open(driver="GTiff", height=h, width=w, count=1, dtype="uint16", crs=f"EPSG:{epsg}", transform=from_bounds(*b, w, h)) as dst:
            dst.write(np.full((h, w), 15000, dtype="uint16"), 1)
        return mf.read()


def _cliente(tmp_path, sess, pu_max=1000.0, creds=True):
    return SE.nuovo_cliente(cache_dir=str(tmp_path), pu_max=pu_max, oggi=OGGI, client_id="id" if creds else None, client_secret="SEGRETO-X" if creds else None, session=sess)


def test_prepara_una_sola_richiesta_a_due_bande_e_cache(tmp_path):
    sess = _Sess(2500)
    cli = _cliente(tmp_path, sess)
    r = SR.prepara(_zones(), indicatori=["ndvi"], margine_m=200.0, cache_dir=str(tmp_path), cliente=cli, oggi=OGGI, con_albedo=True)
    assert sorted(r["extra"]) == ["albedo", "ndvi"] and r["avvisi"] == [] and len(sess.richieste()) == 1
    da, crs = r["extra"]["albedo"]
    assert np.nanmean(da.values) == pytest.approx(0.25, abs=1e-6) and np.nanmean(r["extra"]["ndvi"][0].values) == pytest.approx(0.5, abs=1e-6)   # q 2500 -> 0,25; q 15000 -> NDVI 0,5
    assert r["esiti"][0]["albedo"] is True and r["pu_stimate"] == pytest.approx(SR.stima_pu("ndvi", *r["esiti"][0]["pixel"], con_albedo=True), abs=0.05)
    assert "albedo" in SR.sintesi(r)[0].lower()
    cli2 = _cliente(tmp_path, _Sess())
    r2 = SR.prepara(_zones(), indicatori=["ndvi"], margine_m=200.0, cache_dir=str(tmp_path), cliente=cli2, oggi=OGGI, con_albedo=True)
    assert cli2.session.calls == [] if hasattr(cli2, "session") else True
    assert r2["esiti"][0]["stato"] == "cache" and r2["pu_stimate"] == 0.0 and sorted(r2["extra"]) == ["albedo", "ndvi"]


def test_prepara_solo_albedo_senza_ndvi_tra_gli_indicatori(tmp_path):
    sess = _Sess(3000)
    r = SR.prepara(_zones(), indicatori=[], margine_m=200.0, cache_dir=str(tmp_path), cliente=_cliente(tmp_path, sess), oggi=OGGI, con_albedo=True)
    assert sorted(r["extra"]) == ["albedo"] and len(sess.richieste()) == 1                 # nessun livello NDVI se non richiesto
    r0 = SR.prepara(_zones(), indicatori=["ndvi"], margine_m=200.0, cache_dir=str(tmp_path / "z"), cliente=_cliente(tmp_path / "z", _Sess()), oggi=OGGI)
    assert sorted(r0["extra"]) == ["ndvi"] and r0["esiti"][0]["albedo"] is False      # senza albedo il comportamento e quello di prima


def test_prepara_senza_credenziali_tetto_di_pu_e_risposta_a_una_banda(tmp_path):
    r = SR.prepara(_zones(), indicatori=[], margine_m=200.0, cache_dir=str(tmp_path), cliente=None, oggi=OGGI, con_albedo=True)
    assert r["extra"] == {} and r["avvisi"] and r["pu_stimate"] == 0.0                   # nessuna rete: solo cache, vuota
    sess = _Sess()
    r2 = SR.prepara(_zones(), indicatori=[], margine_m=200.0, cache_dir=str(tmp_path / "b"), cliente=_cliente(tmp_path / "b", sess, pu_max=0.0001), oggi=OGGI, con_albedo=True)
    assert r2["extra"] == {} and sess.richieste() == [] and r2["avvisi"]                # tetto di PU: la richiesta non parte
    sess3 = _Sess(solo_una_banda=True)
    r3 = SR.prepara(_zones(), indicatori=[], margine_m=200.0, cache_dir=str(tmp_path / "c"), cliente=_cliente(tmp_path / "c", sess3), oggi=OGGI, con_albedo=True)
    assert r3["extra"] == {} and r3["avvisi"]                                          # GeoTIFF a una banda: scartato, mai un'albedo inventata


# ---------------------------------------------------------------- media di zona
def _raster(vals, x0=500000.0, y1=4640000.0, passo=10.0):
    v = np.asarray(vals, float)
    h, w = v.shape
    return xr.DataArray(v, dims=("y", "x"), coords={"y": y1 - passo * (np.arange(h) + 0.5), "x": x0 + passo * (np.arange(w) + 0.5)})


def _zone_utm(poligoni, ids):
    return gpd.GeoDataFrame({"zone_id": ids}, geometry=poligoni, crs=32633)


def test_media_zone_pixel_validi_e_frazione():
    v = np.full((10, 10), 0.2)
    v[:, 5:] = 0.4
    v[0, 0] = np.nan
    v[1, 1] = 1.5            # fuori intervallo: scartato
    da = _raster(v)
    z = _zone_utm([box(500000, 4639900, 500050, 4640000), box(500050, 4639900, 500100, 4640000), box(500000, 4639960, 500020, 4640000)], ["A", "B", "C"])
    t = AL.media_zone(da, 32633, z).set_index("zone_id")
    assert t.loc["A", "n_pixel"] == 50 and t.loc["A", "n_validi"] == 48 and t.loc["A", "albedo_s2"] == pytest.approx(0.2) and t.loc["A", "frac_valida"] == pytest.approx(48 / 50)
    assert t.loc["B", "albedo_s2"] == pytest.approx(0.4) and t.loc["B", "n_validi"] == 50 and bool(t.loc["B", "usata"])
    assert t.loc["C", "n_pixel"] == 8 and t.loc["C", "n_validi"] == 6 and t.loc["C", "albedo_s2"] == pytest.approx(0.2)


def test_media_zone_poco_valida_zona_piccola_e_senza_dati():
    v = np.full((10, 10), 0.3)
    v[:, :8] = np.nan                                   # solo 2 colonne valide su 10
    da = _raster(v)
    z = _zone_utm([box(500000, 4639900, 500100, 4640000), box(500082, 4639990, 500085, 4639993)], ["A", "P"])   # P: piu piccola di un pixel
    t = AL.media_zone(da, 32633, z).set_index("zone_id")
    assert t.loc["A", "frac_valida"] == pytest.approx(0.2) and not bool(t.loc["A", "usata"]) and t.loc["A", "albedo_s2"] == pytest.approx(0.3)   # meno del 50 %: non entra nel modello
    assert t.loc["P", "metodo"].startswith("pixel piu vicino") and t.loc["P", "n_pixel"] == 1 and bool(t.loc["P", "usata"]) and t.loc["P", "albedo_s2"] == pytest.approx(0.3)
    vuoto = _raster(np.full((4, 4), np.nan))
    t2 = AL.media_zone(vuoto, 32633, _zone_utm([box(500000, 4639960, 500040, 4640000)], ["A"]))
    assert not bool(t2["usata"].iloc[0]) and np.isnan(t2["albedo_s2"].iloc[0])


def test_media_zone_riproietta_le_zone_dal_wgs84():
    z = gpd.GeoDataFrame({"zone_id": ["A"]}, geometry=[box(12.4005, 41.8005, 12.4025, 41.8025)], crs=4326)
    utm = z.to_crs(32633)
    x0, y0, x1, y1 = utm.total_bounds
    da = _raster(np.full((60, 60), 0.35), x0=x0 - 100, y1=y1 + 100)
    t = AL.media_zone(da, 32633, z)
    assert t["albedo_s2"].iloc[0] == pytest.approx(0.35) and t["n_validi"].iloc[0] > 20


# ---------------------------------------------------------------- oggetto ALBEDO e ripiego
def _ris(valori, zone=None):
    z = zone if zone is not None else _zone_utm([box(500000, 4639900, 500050, 4640000), box(500050, 4639900, 500100, 4640000)], ["A", "B"])
    return {"extra": {"albedo": (_raster(valori), 32633)}, "avvisi": [], "anno": 2024}, z


def test_prepara_zone_ok_parziale_e_ripiego():
    v = np.full((10, 10), 0.2)
    v[:, 5:] = 0.4
    r, z = _ris(v)
    a = AL.prepara_zone(r, z, "sentinel2")
    assert a["stato"] == "ok" and a["fonte_usata"] == "sentinel2" and a["zona"] == {"A": pytest.approx(0.2), "B": pytest.approx(0.4)} and a["n_zone_usate"] == 2 and a["anno"] == 2024
    v2 = v.copy()
    v2[:, 5:] = np.nan
    r2, _ = _ris(v2)
    a2 = AL.prepara_zone(r2, z, "sentinel2")
    assert a2["stato"] == "parziale" and list(a2["zona"]) == ["A"] and "meno del 50" in a2["motivo"] and AL.avviso_fallback(a2)
    r3, _ = _ris(np.full((10, 10), np.nan))
    a3 = AL.prepara_zone(r3, z, "sentinel2")
    assert a3["stato"] == "modello" and a3["fonte_usata"] == "modello" and a3["zona"] == {} and "resta l'albedo del modello" in AL.avviso_fallback(a3)
    a4 = AL.prepara_zone({"extra": {}, "avvisi": ["NDVI Sentinel-2 10 m (2024): raster saltato, senza credenziali"]}, z, "sentinel2")
    assert a4["stato"] == "modello" and "senza credenziali" in a4["motivo"] and a4["zona"] == {}
    a5 = AL.prepara_zone(None, z, "sentinel2", motivo_assente="RUN_SENTINEL = False")
    assert a5["stato"] == "modello" and "RUN_SENTINEL = False" in a5["motivo"]
    a6 = AL.prepara_zone(r, z, "modello")
    assert a6["stato"] == "non_richiesto" and a6["zona"] == {} and a6["tab"] is None and "modello" in AL.testo_albedo(a6)[0]
    assert AL.avviso_fallback(a6) is None and AL.avviso_fallback(a) is None
    assert AL.prepara_zone(r, z, "boh")["stato"] == "modello"                       # fonte non valida: mai eccezioni, ripiego dichiarato


# ---------------------------------------------------------------- radiazione riflessa
def _fp(refl=True):
    t = pd.date_range("2010-07-01", periods=4, freq="h")
    ghi = np.array([[100.0, 100.0, 100.0], [500.0, 500.0, 500.0], [800.0, 800.0, 800.0], [0.0, 0.0, 0.0]])
    d = {"ghi": (("time", "coppia"), ghi)}
    if refl:
        d["refl"] = (("time", "coppia"), 0.15 * ghi)
    return xr.Dataset(d, coords={"time": t, "coppia": np.arange(3)})


def _coppie3():
    return pd.DataFrame({"zone_id": ["A", "A", "B"], "i_lat": [0, 0, 1], "i_lon": [0, 1, 1]})


def test_applica_albedo_sostituisce_refl_solo_dove_c_e_albedo():
    fp = _fp()
    out = AL.applica_albedo(fp, _coppie3(), {"A": 0.35})
    np.testing.assert_allclose(out["refl"].values[:, :2], 0.35 * fp["ghi"].values[:, :2])
    np.testing.assert_allclose(out["refl"].values[:, 2], 0.15 * fp["ghi"].values[:, 2])          # zona B senza albedo: resta il modello
    np.testing.assert_allclose(fp["refl"].values, 0.15 * fp["ghi"].values)                       # l'ingresso non e modificato
    assert AL.applica_albedo(fp, _coppie3(), {}) is fp and AL.applica_albedo(fp, _coppie3(), {"Z": 0.3}) is fp
    out2 = AL.applica_albedo(_fp(refl=False), _coppie3(), {"A": 0.35})
    np.testing.assert_allclose(out2["refl"].values[:, 2], 0.2 * fp["ghi"].values[:, 2])          # senza refl del modello: 0,2 x GHI dichiarato
    alfa, da_modello = AL.albedo_implicita(fp, ghi_min=300.0)
    assert da_modello is True and alfa.values == pytest.approx([0.15, 0.15, 0.15])
    assert AL.albedo_implicita(_fp(refl=False))[1] is False


# ---------------------------------------------------------------- sole per coppia con albedo
LAT = np.array([41.80, 41.85])
LON = np.array([12.40, 12.45, 12.50])


def _raw(y):
    t = pd.date_range(f"{y}-01-01", f"{y}-12-31 23:00", freq="h")
    base = 288 + 10 * np.sin(2 * np.pi * (t.day_of_year.to_numpy() - 110) / 365.25) + 4 * np.sin(2 * np.pi * (t.hour.to_numpy() - 9) / 24)
    n = (len(t), 2, 3)
    a = np.broadcast_to(base[:, None, None], n).astype("float32").copy()
    mk = lambda v: (("time", "latitude", "longitude"), v.astype("float32"))
    return xr.Dataset({"t2m": mk(a), "d2m": mk(a - 6), "u10": mk(np.full(n, 2.0)), "v10": mk(np.full(n, 1.0)), "avg_tprate": mk(np.full(n, 1e-5))},
                      coords={"time": t, "latitude": LAT, "longitude": LON})


def _rad(y):
    t = pd.date_range(f"{y}-01-01", f"{y}-12-31 23:00", freq="h")
    lat, lon = np.array([41.7, 41.95]), np.array([12.3, 12.6])
    sole = np.clip(np.sin(2 * np.pi * (t.hour.to_numpy() - 6) / 24), 0, None) * (600 + 250 * np.sin(2 * np.pi * (t.day_of_year.to_numpy() - 80) / 365.25))
    n = (len(t), 2, 2)
    mk = lambda v: (("time", "latitude", "longitude"), np.broadcast_to(v[:, None, None], n).astype("float32").copy())
    return xr.Dataset({"avg_sdswrf": mk(sole), "avg_sdlwrf": mk(np.full(len(t), 340.0)), "avg_snswrf": mk(sole * 0.8), "avg_snlwrf": mk(np.full(len(t), -60.0))},   # albedo implicita 0,2
                      coords={"time": t, "latitude": lat, "longitude": lon})


@pytest.fixture(scope="module")
def coppie():
    zone = gpd.GeoDataFrame({"zone_id": ["A", "B"], "quota_media_m": [600.0, 20.0]}, geometry=[box(12.41, 41.80, 12.47, 41.84), box(12.46, 41.82, 12.52, 41.86)], crs=4326)
    c = QS.coppie_zona_cella(zone, LAT, LON)
    return QS.quote_coppie(c, pd.Series({"A": 600.0, "B": 20.0}), xr.DataArray(np.full((2, 3), 150.0), dims=("latitude", "longitude"), coords={"latitude": LAT, "longitude": LON}))


def test_sole_per_coppia_albedo_uguale_a_quella_del_modello_non_cambia_nulla_e_maggiore_albedo_scalda(coppie):
    r, rad = _raw(2010), _rad(2010)
    base = S.compute_sun_indicators(r, rad, kind="climate_dt", coppie=coppie)
    uguale = S.compute_sun_indicators(r, rad, kind="climate_dt", coppie=coppie, albedo_zona={"A": 0.2, "B": 0.2})
    for v in base.data_vars:
        if "wbgt_sun" in v:
            continue      # la WBGT usa 0,45 senza albedo di zona e l'albedo di zona (0,2) con: vedi test_wbgt_albedo_suolo.py
        np.testing.assert_allclose(uguale[v].values, base[v].values, rtol=1e-5, atol=1e-5, equal_nan=True, err_msg=v)
    alto = S.compute_sun_indicators(r, rad, kind="climate_dt", coppie=coppie, albedo_zona={"A": 0.45})
    a, b = np.where(coppie["zone_id"].values == "A")[0], np.where(coppie["zone_id"].values == "B")[0]
    assert (alto["tmr_sun_max"].values[:, a] > base["tmr_sun_max"].values[:, a] + 0.5).all()      # albedo 0,45 contro 0,2 con cielo sereno: la Tmr sale
    np.testing.assert_allclose(alto["tmr_sun_max"].values[:, b], base["tmr_sun_max"].values[:, b])   # zona senza albedo: modello
    np.testing.assert_allclose(alto["wbgt_sun_max"].values[:, b], base["wbgt_sun_max"].values[:, b])   # zona senza albedo: WBGT a 0,45, invariata
    np.testing.assert_allclose(alto["wbgt_sun_max"].values[:, a], base["wbgt_sun_max"].values[:, a])   # albedo di zona 0,45 = valore fisso di Liljegren: stessa WBGT
    basso = S.compute_sun_indicators(r, rad, kind="climate_dt", coppie=coppie, albedo_zona={"A": 0.10})
    assert (basso["wbgt_sun_max"].values[:, a] < base["wbgt_sun_max"].values[:, a] - 0.05).all()       # albedo di zona minore di 0,45: la WBGT al sole scende
    senza_coppie = S.compute_sun_indicators(r, rad, kind="climate_dt", albedo_zona={"A": 0.45})
    np.testing.assert_allclose(senza_coppie["tmr_sun_max"].values, S.compute_sun_indicators(r, rad, kind="climate_dt")["tmr_sun_max"].values)   # senza coppie ignorata


def test_effetto_albedo_prima_dopo_per_zona(coppie):
    r, rad = _raw(2010), _rad(2010)
    tab, mot = S.effetto_albedo(r, rad, coppie, {"A": 0.40, "B": 0.10}, with_utci=True)
    assert mot is None and set(tab["zone_id"]) == {"A", "B"} and tab.attrs["anno"] == 2010 and tab.attrs["mesi"] == [6, 7, 8]
    t = tab.set_index("zone_id")
    assert t.loc["A", "alpha_cella"] == pytest.approx(0.2, abs=1e-6) and t.loc["A", "alpha_s2"] == 0.40 and t.loc["A", "d_alpha"] == pytest.approx(0.2, abs=1e-6)
    assert t.loc["A", "d_tmr"] > 1.0 and t.loc["B", "d_tmr"] < -0.5                                        # albedo maggiore: Tmr sale; minore: scende
    assert t.loc["A", "tmr_s2"] == pytest.approx(t.loc["A", "tmr_modello"] + t.loc["A", "d_tmr"])
    assert t.loc["A", "d_utci"] > 0 > t.loc["B", "d_utci"] and abs(t.loc["A", "d_utci"]) < abs(t.loc["A", "d_tmr"])
    assert tab.attrs["wbgt_metodo"] in ("liljegren", "approssimato") and (tab["n_ore"] > 100).all() and tab.attrs["wbgt_albedo_suolo"] is True
    assert t.loc["A", "d_wbgt"] < -0.05 and t.loc["B", "d_wbgt"] < t.loc["A", "d_wbgt"]       # albedo 0,40 e 0,10 invece di 0,45: la WBGT scende, di piu con 0,10 (d_wbgt non e piu nullo)
    # con il metodo approssimato la WBGT dipende dalla Tmr e cambia
    import edh_wbgt_liljegren as WL
    prima = WL.metodo_corrente()
    try:
        WL.imposta_metodo("approssimato")
        tab2, _ = S.effetto_albedo(r, rad, coppie, {"A": 0.40}, with_utci=False)
    finally:
        WL.imposta_metodo(prima)
    assert tab2.set_index("zone_id").loc["A", "d_wbgt"] > 0.1 and tab2["utci_modello"].isna().all()
    # motivi dichiarati, mai eccezioni
    assert S.effetto_albedo(r, rad, None, {"A": 0.4})[0] is None and S.effetto_albedo(r, rad, coppie, {})[1]
    assert S.effetto_albedo(r, rad, coppie, {"Z": 0.4})[0] is None


# ---------------------------------------------------------------- testi, manifest, strati, report
def _alb_completo(coppie):
    v = np.full((10, 10), 0.2)
    v[:, 5:] = 0.4
    z = _zone_utm([box(500000, 4639900, 500050, 4640000), box(500050, 4639900, 500100, 4640000)], ["A", "B"])
    alb = AL.prepara_zone(_ris(v)[0], z, "sentinel2")
    tab, _ = S.effetto_albedo(_raw(2010), _rad(2010), coppie, alb["zona"], with_utci=True)
    return AL.metti_effetto(alb, tab), z


def test_testi_manifest_e_strato_per_zona(tmp_path, coppie):
    alb, z = _alb_completo(coppie)
    testo = " ".join(AL.testo_albedo(alb))
    assert "Bonafoni e Sekertekin 2020" in testo and "2 su 2" in testo and "Tmr al sole" in testo and "Liljegren" in testo
    t = AL.tabella_zone(alb)
    assert {"albedo_s2", "alpha_cella", "d_alpha", "d_tmr", "d_utci", "d_wbgt"} <= set(t.columns) and len(t) == 2
    info = AL.info_json(alb)
    assert info["coefficienti"] == AL.COEFF and info["fonte_usata"] == "sentinel2" and info["effetto"]["wbgt_metodo"] and len(info["zone"]) == 2 and "raster" not in info
    json.dumps(info)
    (tmp_path / "pipeline_manifest.json").write_text(json.dumps({"altro": 1}), encoding="utf-8")
    p = AL.aggiungi_al_manifest(str(tmp_path), alb)
    m = json.loads(open(p, encoding="utf-8").read())
    assert m["altro"] == 1 and m["albedo"]["fonte_usata"] == "sentinel2" and m["albedo"]["albedo_s2"]["massimo"] == pytest.approx(0.4, abs=1e-3)
    assert AL.aggiungi_al_manifest(str(tmp_path), None) is None
    sz = AL.strati_zone(alb, gpd.GeoDataFrame({"zone_id": ["A", "B"]}, geometry=z.geometry, crs=32633))
    assert len(sz) == 1 and sz[0]["key"] == "albedo_s2" and sz[0]["values"] == [pytest.approx(0.2), pytest.approx(0.4)] and sz[0]["lo"] < sz[0]["hi"]
    assert AL.strati_zone(None, z) == [] and AL.strati_zone(AL.prepara_zone(None, z, "modello"), z) == []


def test_livello_raster_albedo_nella_mappa_7b():
    assert "albedo" in RN.STRATI and RN.STRATI["albedo"][0] == "Albedo (Sentinel-2)" and "albedo" in RN.ORDINE and RN.STRATI["albedo"][4] == (0.0, 1.0)
    zo = _zone_utm([box(500000, 4639900, 500100, 4640000)], ["A"]).to_crs(4326)
    r = RN.costruisci({}, zo, margine_m=50.0, extra={"albedo": (_raster(np.linspace(0.1, 0.4, 100).reshape(10, 10)), 32633)})
    assert [l["key"] for l in r["layers"]] == ["albedo"] and r["layers"][0]["label"] == "Albedo (Sentinel-2)" and r["layers"][0]["zone_key"] == "albedo_s2"


def test_sezione_del_report(tmp_path, coppie):
    from docx import Document
    import edh_report_albedo as RA
    alb, z = _alb_completo(coppie)
    assert RA.da_includere(alb) and not RA.da_includere(AL.prepara_zone(None, z, "modello")) and not RA.da_includere(None)
    assert RA.da_includere(AL.prepara_zone({"extra": {}}, z, "sentinel2"))                  # ripiego sul modello: dichiarato nel report
    ta = RA.tabella_albedo(alb)
    assert list(ta.columns)[:3] == ["Zona", "Albedo Sentinel-2", "Albedo del modello"] and ta["Albedo usata"].tolist() == ["Sentinel-2", "Sentinel-2"]
    te = RA.tabella_effetto(alb)
    assert te is not None and "Δ Tmr" in te.columns and len(te) == 2
    doc = Document()
    state = {"fig": 0}
    zz = gpd.GeoDataFrame({"zone_id": ["A", "B"]}, geometry=[box(12.40, 41.80, 12.405, 41.805), box(12.405, 41.80, 12.41, 41.805)], crs=4326)
    RA.add_section(doc, state, 9, alb, zz, png_dir=str(tmp_path), basemap=False, dpi=60)
    testo = "\n".join(p.text for p in doc.paragraphs)
    assert "9. Albedo da Sentinel-2" in testo and "Bonafoni" in testo and "0,2266 B02" in testo and "Liljegren" in testo and "correzione di quota" in testo
    assert state["fig"] == 1 and (tmp_path / RA.NOME_FILE).exists() and len(doc.tables) >= 2
    # senza confronto: motivo dichiarato
    alb2 = AL.metti_effetto(dict(alb), None, "senza correzione di quota")
    doc2 = Document()
    RA.add_section(doc2, {"fig": 0}, 5, alb2, zz, png_dir=str(tmp_path), basemap=False, dpi=60)
    assert "senza correzione di quota" in "\n".join(p.text for p in doc2.paragraphs)


# ---------------------------------------------------------------- albedo senza correzione di quota: coppie con DT = 0
def test_prepara_solo_albedo_dt_zero_e_dichiarato(coppie):
    zone = gpd.GeoDataFrame({"zone_id": ["A", "B"]}, geometry=[box(12.41, 41.80, 12.47, 41.84), box(12.46, 41.82, 12.52, 41.86)], crs=4326)
    clima = {"ind_h": xr.Dataset({"x": (("year", "latitude", "longitude"), np.zeros((1, 2, 3)))}, coords={"year": [2010], "latitude": LAT, "longitude": LON})}
    sa = QS.prepara_solo_albedo(zone, clima, "Correzione di quota NON applicata: prova.")
    assert sa["applicata"] and sa["solo_albedo"] and sa["quota_applicata"] is False and sa["attiva"] is False
    assert (sa["coppie"]["delta_k_usata"] == 0).all() and len(sa["coppie"]) == len(coppie)
    assert "NON applicata: prova." in sa["messaggio"] and "DT = 0" in sa["messaggio"] and "Sentinel-2" in sa["messaggio"]
    assert sa["tabella"]["correzione_k"].isna().all() and QS.tabella_correzione_report(sa["tabella"]).shape[0] == 2
    assert not QS.prepara_solo_albedo(zone, {"ind_h": None}, "")["applicata"]


def test_run_climate_con_albedo_senza_quota_usa_le_coppie_con_dt_zero_e_costo(tmp_path, monkeypatch):
    import sys
    import time
    sys.path.insert(0, "tools")
    import bench_memoria as B
    import edh_pipeline as P
    HW, FW = (2013, 2014), (2048, 2049)
    zone = P.prepare_zones((41.8902, 12.4922), buffer_km=1.0)
    d = dict(hist=B.dataset_fine(HW[0], HW[1], 6, 6, 1), fut=B.dataset_fine(FW[0], FW[1], 6, 6, 2), std_h=B.dataset_standard(*HW), std_f=B.dataset_standard(*FW))
    kw = dict(hist_window=HW, fut_window=FW, ds_hist=d["hist"], ds_fut=d["fut"], ds_std_hist=d["std_h"], ds_std_fut=d["std_f"], with_radiation=True)
    t0 = time.perf_counter()
    base = P.run_climate(zone, cache_dir=str(tmp_path / "a"), **kw)
    t_base = time.perf_counter() - t0
    assert base.get("correzione_quota") is None and "albedo_effetto" not in base
    zid = str(zone["zone_id"].iloc[0])
    t0 = time.perf_counter()
    alb = P.run_climate(zone, cache_dir=str(tmp_path / "b"), albedo_zona={zid: 0.45}, **kw)
    t_alb = time.perf_counter() - t0
    cq = alb["correzione_quota"]
    assert cq["applicata"] and cq["solo_albedo"] and cq["quota_applicata"] is False and (cq["coppie"]["delta_k_usata"] == 0).all()
    assert alb["albedo_effetto"]["applicata"] is True and alb["albedo_effetto"]["tabella"] is not None
    ef = alb["albedo_effetto"]["tabella"].set_index("zone_id")
    assert "tmr_sun_max" in cq["ind_h"].data_vars and ef.loc[zid, "d_tmr"] > 0.5    # albedo di zona 0,45 contro quella implicita del modello: la Tmr al sole sale
    # i valori di cella (mappe) non cambiano
    np.testing.assert_allclose(alb["ind_h"]["tmr_sun_max"].values, base["ind_h"]["tmr_sun_max"].values, equal_nan=True)
    print(f"\nCosto in tempo (6x6 celle, 2+2 anni, sintetico): senza albedo {t_base:.1f} s, con albedo e DT = 0 {t_alb:.1f} s, rapporto {t_alb / t_base:.2f}")
