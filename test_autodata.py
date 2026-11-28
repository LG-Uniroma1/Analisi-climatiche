import numpy as np
import geopandas as gpd
import pytest
from shapely.geometry import box

import edh_autodata as AD


class _Resp:
    def __init__(self, status=200, payload=None, content=b""):
        self.status_code, self._p, self.content, self.text = status, payload, content, ""

    def json(self):
        return self._p


class _Session:
    def __init__(self, resp):
        self.resp, self.calls = resp, []

    def post(self, url, **kw):
        self.calls.append((url, kw))
        return self.resp(url, kw) if callable(self.resp) else self.resp


def _zones():
    return gpd.GeoDataFrame({"zone_id": ["Z1"]}, geometry=[box(12.40, 41.80, 12.41, 41.81)], crs=4326)


def test_locate_point_regione_e_comune():
    data = {"elements": [
        {"type": "area", "tags": {"admin_level": "8", "name": "Roma", "ref:ISTAT": "058091"}},
        {"type": "area", "tags": {"admin_level": "4", "name": "Lazio", "ISO3166-2": "IT-62"}}]}
    out = AD.locate_point(41.9, 12.5, session=_Session(_Resp(200, data)))
    assert out == {"regione": "Lazio", "regione_iso": "IT-62", "comune": "Roma", "comune_istat": "058091"}


def test_locate_point_senza_regione():
    with pytest.raises(RuntimeError, match="Regione non trovata"):
        AD.locate_point(0, 0, session=_Session(_Resp(200, {"elements": []})))


def test_locate_point_server_non_raggiungibile():
    with pytest.raises(RuntimeError, match="non raggiungibile"):
        AD.locate_point(41.9, 12.5, session=_Session(_Resp(503, {})))


def test_cdse_token_senza_credenziali(monkeypatch):
    monkeypatch.delenv("CDSE_CLIENT_ID", raising=False)
    monkeypatch.delenv("CDSE_CLIENT_SECRET", raising=False)
    with pytest.raises(ValueError, match="CDSE_CLIENT_ID"):
        AD.cdse_token()


def test_cdse_token_ok_e_errore():
    assert AD.cdse_token("a", "b", session=_Session(_Resp(200, {"access_token": "xyz"}))) == "xyz"
    with pytest.raises(RuntimeError, match="401"):
        AD.cdse_token("a", "b", session=_Session(_Resp(401, {})))


def test_plan_tiles_coprono_l_area_senza_sovrapposizioni():
    W, H, minx, maxy, tiles = AD.plan_tiles((0, 0, 45000, 52000), res=10, max_px=2000)
    assert (W, H) == (4500, 5200)
    assert sum(w * h for _, _, w, h in tiles) == W * H
    assert all(w <= 2000 and h <= 2000 for _, _, w, h in tiles)


def test_fetch_cdse_raster_compone_riquadri_e_nodata(monkeypatch, tmp_path):
    def fake_read(content):
        return fake_read.arr
    monkeypatch.setattr(AD, "_read_tiff", fake_read)
    zones = _zones()
    epsg, b = AD.utm_bounds(zones, 100)
    W, H, *_ = AD.plan_tiles(b, 10)
    arr = np.full((H, W), 40, dtype="uint8")
    arr[0, 0], arr[0, 1] = AD.NODATA, 120            # nodata e valore fuori scala
    fake_read.arr = arr
    sess = _Session(_Resp(200, {}, b"tiff"))
    da, crs = AD.fetch_cdse_raster(zones, AD.TCD_COLLECTION, "TCD", 2024, "tok", session=sess, cache_dir=tmp_path)
    assert da.shape == (H, W) and np.isnan(da.values[0, 0]) and np.isnan(da.values[0, 1]) and da.values[1, 1] == 40
    assert crs.to_epsg() == epsg and da["y"].values[0] > da["y"].values[-1]
    url, kw = sess.calls[0]
    assert url == AD.CDSE_PROCESS_URL and kw["headers"]["Authorization"] == "Bearer tok"
    assert kw["json"]["input"]["data"][0]["type"] == f"byoc-{AD.TCD_COLLECTION}"
    n = len(sess.calls)
    AD.fetch_cdse_raster(zones, AD.TCD_COLLECTION, "TCD", 2024, "tok", session=sess, cache_dir=tmp_path)
    assert len(sess.calls) == n                      # seconda esecuzione dalla cache


def test_fetch_cdse_raster_errore_http_e_area_troppo_grande():
    with pytest.raises(RuntimeError, match="403"):
        AD.fetch_cdse_raster(_zones(), AD.TCD_COLLECTION, "TCD", 2024, "t", session=_Session(_Resp(403)))
    with pytest.raises(ValueError, match="milioni di pixel"):
        AD.fetch_cdse_raster(_zones(), AD.TCD_COLLECTION, "TCD", 2024, "t", max_total_px=10)


def test_load_census_regione_non_configurata():
    with pytest.raises(KeyError, match="regione"):
        AD.load_census(_zones(), "Umbria", {"Lazio": {}}, {})


def test_load_census_colonne_mancanti():
    with pytest.raises(KeyError, match="census_cols"):
        AD.load_census(_zones(), "Lazio", {"Lazio": {"sezioni": "a", "dati": "b"}}, {"key_geo": "x"})


def test_verify_census_segnala_anomalie():
    g = gpd.GeoDataFrame({"pop_tot": [100.0, 50.0], "pop_65p": [20.0, 80.0]},
                         geometry=[box(12.40, 41.80, 12.401, 41.801), box(12.402, 41.80, 12.403, 41.801)], crs=4326)
    r = AD.verify_census(g, comune_total=140)
    assert r["65+_oltre_totale"] == 1 and r["sezioni"] == 2 and r["negativi"] == 0
    assert r["scarto_vs_riferimento_%"] == pytest.approx(7.1, abs=0.1) and r["entro_tolleranza"] is False


def test_fetch_all_stati_senza_fonti():
    out = AD.fetch_all(zones=_zones(), use_osm=False, use_cdse=False)
    st = out["status"]
    assert st["censimento"]["stato"] == "non configurato" and st["verde"]["stato"] == "non richiesto"
    assert st["impermeabilizzazione"]["stato"] == "non disponibile" and out["enrich_kwargs"]["use_osm"] is False


def test_fetch_all_cdse_senza_credenziali_non_blocca(monkeypatch):
    monkeypatch.delenv("CDSE_CLIENT_ID", raising=False)
    monkeypatch.delenv("CDSE_CLIENT_SECRET", raising=False)
    out = AD.fetch_all(zones=_zones(), use_osm=False)
    assert out["status"]["verde"]["stato"] == "errore" and "CDSE_CLIENT_ID" in out["status"]["verde"]["dettaglio"]
    assert "tree_cover" not in out["enrich_kwargs"]
