# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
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
    epsg, b = AD.utm_bounds(zones, 0.1)
    W, H, *_ = AD.plan_tiles(b, 10)
    arr = np.full((H, W), 40, dtype="uint8")
    arr[0, 0], arr[0, 1] = AD.NODATA, 120            # nodata e valore fuori scala
    fake_read.arr = arr
    sess = _Session(_Resp(200, {}, b"tiff"))
    da, crs = AD.fetch_cdse_raster(zones, AD.TCD_COLLECTION, "TCD", 2024, "tok", session=sess, cache_dir=tmp_path, margin_km=0.1)
    assert da.shape == (H, W) and np.isnan(da.values[0, 0]) and np.isnan(da.values[0, 1]) and da.values[1, 1] == 40
    assert crs.to_epsg() == epsg and da["y"].values[0] > da["y"].values[-1]
    url, kw = sess.calls[0]
    assert url == AD.CDSE_PROCESS_URL and kw["headers"]["Authorization"] == "Bearer tok"
    assert kw["json"]["input"]["data"][0]["type"] == f"byoc-{AD.TCD_COLLECTION}"
    n = len(sess.calls)
    AD.fetch_cdse_raster(zones, AD.TCD_COLLECTION, "TCD", 2024, "tok", session=sess, cache_dir=tmp_path, margin_km=0.1)
    assert len(sess.calls) == n                      # seconda esecuzione dalla cache


def test_fetch_cdse_raster_errore_http_e_area_troppo_grande():
    with pytest.raises(RuntimeError, match="403"):
        AD.fetch_cdse_raster(_zones(), AD.TCD_COLLECTION, "TCD", 2024, "t", session=_Session(_Resp(403)), margin_km=0.1)
    with pytest.raises(ValueError, match="milioni di pixel"):
        AD.fetch_cdse_raster(_zones(), AD.TCD_COLLECTION, "TCD", 2024, "t", max_total_px=10, margin_km=0.1)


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
    out = AD.fetch_all(zones=_zones(), use_osm=False, use_cdse=False, margin_km=0.1)
    st = out["status"]
    assert st["censimento"]["stato"] == "non configurato" and st["verde"]["stato"] == "non richiesto"
    assert st["impermeabilizzazione"]["stato"] == "non disponibile" and out["enrich_kwargs"]["use_osm"] is False


def test_fetch_all_cdse_senza_credenziali_non_blocca(monkeypatch):
    monkeypatch.delenv("CDSE_CLIENT_ID", raising=False)
    monkeypatch.delenv("CDSE_CLIENT_SECRET", raising=False)
    out = AD.fetch_all(zones=_zones(), use_osm=False, margin_km=0.1)
    assert out["status"]["verde"]["stato"] == "errore" and "CDSE_CLIENT_ID" in out["status"]["verde"]["dettaglio"]
    assert "tree_cover" not in out["enrich_kwargs"]


# ---------------------------------------------------------------- copertura arborea (TCD): anni, ripetizioni, quota, ripiego
class _RespH(_Resp):
    def __init__(self, status=200, payload=None, content=b"", headers=None):
        super().__init__(status, payload, content)
        self.headers = headers or {}


def _arr_tcd(zones, valore=40):
    epsg, b = AD.utm_bounds(zones, 0.1)
    W, H, *_ = AD.plan_tiles(b, 10)
    return np.full((H, W), valore, dtype="uint8")


def test_fetch_cdse_raster_anno_fuori_disponibilita():
    for anno in (2017, 2100):
        with pytest.raises(ValueError, match="non valido"):
            AD.fetch_cdse_raster(_zones(), AD.TCD_COLLECTION, "TCD", anno, "t", session=_Session(_Resp(200, {}, b"x")), margin_km=0.1)


def test_fetch_cdse_raster_429_con_retry_after_e_quota(monkeypatch):
    import edh_sentinel as SE
    monkeypatch.setattr(AD, "_read_tiff", lambda c: _arr_tcd(_zones()))
    attese = []
    risposte = [_RespH(429, headers={"Retry-After": "7"}), _RespH(200, {}, b"tiff")]
    sess = _Session(lambda url, kw: risposte.pop(0))
    q = SE.Quota(cache_dir=None, pu_max=100)
    da, _ = AD.fetch_cdse_raster(_zones(), AD.TCD_COLLECTION, "TCD", 2024, "tok", session=sess, quota=q, sleep=attese.append, margin_km=0.1)
    assert attese == [7.0] and len(sess.calls) == 2 and da.shape[0] > 0
    assert q.run["richieste"] == 2 and q.run["pu_stimate"] > 0           # la risposta 429 conta una richiesta ma nessuna PU


def test_fetch_cdse_raster_errore_persistente_non_cade_in_loop():
    sess = _Session(_RespH(503))
    with pytest.raises(RuntimeError, match="tentativi"):
        AD.fetch_cdse_raster(_zones(), AD.TCD_COLLECTION, "TCD", 2024, "tok", session=sess, sleep=lambda s: None, margin_km=0.1)
    assert len(sess.calls) == 4


def test_fetch_cdse_raster_cache_illeggibile_un_solo_riscarico(monkeypatch, tmp_path):
    monkeypatch.setattr(AD, "_read_tiff", lambda c: _arr_tcd(_zones()))
    sess = _Session(_Resp(200, {}, b"tiff"))
    AD.fetch_cdse_raster(_zones(), AD.TCD_COLLECTION, "TCD", 2024, "tok", session=sess, cache_dir=tmp_path, margin_km=0.1)
    f = next((tmp_path / "cdse").glob("*.nc"))
    f.write_bytes(b"non e un netcdf")
    AD.fetch_cdse_raster(_zones(), AD.TCD_COLLECTION, "TCD", 2024, "tok", session=sess, cache_dir=tmp_path, margin_km=0.1)
    assert len(sess.calls) == 2                                          # un solo nuovo scarico, poi la cache torna valida
    AD.fetch_cdse_raster(_zones(), AD.TCD_COLLECTION, "TCD", 2024, "tok", session=sess, cache_dir=tmp_path, margin_km=0.1)
    assert len(sess.calls) == 2


def test_fetch_all_ripiego_sull_anno_precedente_dichiarato(monkeypatch, tmp_path):
    monkeypatch.setattr(AD, "_read_tiff", lambda c: _arr_tcd(_zones()))
    nodata = _arr_tcd(_zones(), AD.NODATA)

    def risposta(url, kw):
        anno = kw["json"]["input"]["data"][0]["dataFilter"]["timeRange"]["from"][:4]
        risposta.anni.append(anno)
        return _Resp(200, {}, b"vuoto" if anno == "2025" else b"tiff")
    risposta.anni = []
    letture = {b"vuoto": nodata, b"tiff": _arr_tcd(_zones())}
    monkeypatch.setattr(AD, "_read_tiff", lambda c: letture[c])
    out = AD.fetch_all(zones=_zones(), use_osm=False, tcd_year=2025, token="tok", session=_Session(risposta), cache_dir=tmp_path, margin_km=0.1)
    v = out["status"]["verde"]
    assert v["stato"] == "ok" and v["anno"] == 2024 and "2025" in v["dettaglio"] and risposta.anni == ["2025", "2024"]
    assert "tree_cover" in out["enrich_kwargs"]


def test_fetch_all_nessun_ripiego_oltre_il_limite(monkeypatch, tmp_path):
    monkeypatch.setattr(AD, "_read_tiff", lambda c: _arr_tcd(_zones(), AD.NODATA))
    out = AD.fetch_all(zones=_zones(), use_osm=False, tcd_year=2024, token="tok", session=_Session(_Resp(200, {}, b"x")), tcd_anni_ripiego=0, cache_dir=tmp_path, margin_km=0.1)
    assert out["status"]["verde"]["stato"] == "errore" and "Nessun pixel valido" in out["status"]["verde"]["dettaglio"]
    assert "tree_cover" not in out["enrich_kwargs"]


# ---------------------------------------------------------------- TCD_YEAR "auto": ultimo anno dal catalogo CDSE (risposte simulate)
from datetime import date


def _catalogo(ultimo, richieste):
    def risposta(url, kw):
        richieste.append((url, kw))
        assert url == AD.CDSE_CATALOG_URL
        anno = int(kw["json"]["datetime"][:4])
        return _Resp(200, {"features": [{"id": "x"}] if anno <= ultimo else []})
    return risposta


def test_ultimo_anno_collezione_dal_catalogo():
    ric = []
    out = AD.ultimo_anno_collezione(_zones(), token="tok", session=_Session(_catalogo(2024, ric)), oggi=date(2026, 12, 10))
    assert out["anno"] == 2024 and out["origine"] == "catalogo" and "2024" in out["dettaglio"]
    assert [int(k["json"]["datetime"][:4]) for _, k in ric] == [2026, 2025, 2024]                   # dall'anno corrente a ritroso, si ferma al primo con dati
    j = ric[0][1]["json"]
    assert j["collections"] == [f"byoc-{AD.TCD_COLLECTION}"] and j["limit"] == 1 and j["datetime"] == "2026-01-01T00:00:00Z/2026-12-31T23:59:59Z"
    w, s, e, n = j["bbox"]
    assert w < 12.40 < 12.41 < e and s < 41.80 < 41.81 < n and (12.40 - w) * 111320 * 0.745 == pytest.approx(1000, rel=0.02)    # margine di ricerca unico: 1 km attorno alle zone
    assert ric[0][1]["headers"]["Authorization"] == "Bearer tok"


@pytest.mark.parametrize("risposta,parola", [
    (lambda u, k: _Resp(503, {}), "503"),
    (lambda u, k: _Resp(401, {}), "401"),
    (lambda u, k: (_ for _ in ()).throw(ConnectionError("rete")), "ConnectionError"),
    (lambda u, k: _Resp(200, {"features": []}), "nessun elemento"),
])
def test_ultimo_anno_collezione_ripiego_dichiarato_senza_eccezioni(risposta, parola):
    out = AD.ultimo_anno_collezione(_zones(), token="tok", session=_Session(risposta), oggi=date(2026, 12, 10), sleep=lambda s: None)
    assert out["anno"] == 2025 and out["origine"] == "ripiego" and "ripiego" in out["dettaglio"] and parola in out["dettaglio"]
    assert AD.ultimo_anno_collezione(_zones(), token="t", session=_Session(risposta), oggi=date(2018, 3, 1), sleep=lambda s: None)["anno"] == 2018      # mai sotto il 2018


def _sessione_auto(monkeypatch, ultimo, anni_vuoti=()):
    ric = []
    monkeypatch.setattr(AD, "_read_tiff", lambda c: _arr_tcd(_zones(), AD.NODATA if c == b"vuoto" else None) if c == b"vuoto" else _arr_tcd(_zones()))

    def risposta(url, kw):
        if url == AD.CDSE_CATALOG_URL:
            return _catalogo(ultimo, ric)(url, kw)
        anno = int(kw["json"]["input"]["data"][0]["dataFilter"]["timeRange"]["from"][:4])
        ric.append(("process", anno))
        return _Resp(200, {}, b"vuoto" if anno in anni_vuoti else b"tiff")
    return _Session(risposta), ric


def test_fetch_all_tcd_year_auto_e_il_predefinito(monkeypatch, tmp_path):
    import inspect
    assert inspect.signature(AD.fetch_all).parameters["tcd_year"].default == "auto"
    sess, ric = _sessione_auto(monkeypatch, 2024)
    out = AD.fetch_all(zones=_zones(), use_osm=False, token="tok", session=sess, cache_dir=tmp_path, margin_km=0.1)
    v = out["status"]["verde"]
    assert v["stato"] == "ok" and v["anno"] == 2024 and v["anno_richiesto"] == 2024 and v["anno_origine"] == "catalogo" and "catalogo CDSE" in v["dettaglio"]
    assert ("process", 2024) in ric and ("process", 2025) not in ric and "tree_cover" in out["enrich_kwargs"]


def test_fetch_all_tcd_year_auto_con_catalogo_irraggiungibile_usa_anno_precedente(monkeypatch, tmp_path):
    monkeypatch.setattr(AD, "_read_tiff", lambda c: _arr_tcd(_zones()))
    monkeypatch.setattr(AD.time, "sleep", lambda s: None)

    def risposta(url, kw):
        if url == AD.CDSE_CATALOG_URL:
            return _Resp(500, {})
        return _Resp(200, {}, b"tiff")
    out = AD.fetch_all(zones=_zones(), use_osm=False, tcd_year="auto", token="tok", session=_Session(risposta), cache_dir=tmp_path, margin_km=0.1)
    v = out["status"]["verde"]
    assert v["stato"] == "ok" and v["anno_origine"] == "ripiego" and v["anno"] == date.today().year - 1 and "ripiego" in v["dettaglio"]


def test_fetch_all_tcd_year_numerico_non_interroga_il_catalogo(monkeypatch, tmp_path):
    sess, ric = _sessione_auto(monkeypatch, 2024)
    out = AD.fetch_all(zones=_zones(), use_osm=False, tcd_year=2023, token="tok", session=sess, cache_dir=tmp_path, margin_km=0.1)
    v = out["status"]["verde"]
    assert v["anno"] == 2023 and v["anno_origine"] == "utente" and all(u[0] == "process" for u in ric if isinstance(u, tuple))
    assert not any(u[0] == AD.CDSE_CATALOG_URL for u in sess.calls)


def test_fetch_all_auto_mantiene_il_ripiego_se_l_anno_del_catalogo_non_ha_pixel(monkeypatch, tmp_path):
    sess, ric = _sessione_auto(monkeypatch, 2025)
    out = AD.fetch_all(zones=_zones(), use_osm=False, token="tok", session=sess, cache_dir=tmp_path, tcd_year="auto", margin_km=0.1)
    assert out["status"]["verde"]["anno"] == 2025
    sess, ric = _sessione_auto(monkeypatch, 2025, anni_vuoti={2025})
    out = AD.fetch_all(zones=_zones(), use_osm=False, token="tok", session=sess, cache_dir=tmp_path / "b", tcd_year="auto", margin_km=0.1)
    v = out["status"]["verde"]
    assert v["anno"] == 2024 and v["anno_richiesto"] == 2025 and "usato il 2024" in v["dettaglio"]


def test_registra_stato_verde_e_provenienza_del_report():
    import edh_report_sections as S
    z = _zones()
    assert S.provenance(z)["verde"] is None
    AD.registra_stato_verde(z, {"stato": "ok", "anno": 2024, "anno_richiesto": 2024, "anno_origine": "catalogo", "dettaglio": "ultimo anno con dati nel catalogo CDSE sulle zone: 2024"})
    t = S._verde_status(S.provenance(z))
    assert "Tree Cover Density" in t and "2024" in t and "catalogo" in t
    z.attrs["copertura_arborea_stato"] = {"stato": "ok", "anno": 2025, "anno_richiesto": 2025, "anno_origine": "ripiego", "dettaglio": "catalogo CDSE non interrogabile: ripiego"}
    assert "ripiego" in S._verde_status(S.provenance(z))
    z.attrs["copertura_arborea_stato"] = {"stato": "ok", "anno": 2023, "anno_richiesto": 2023, "anno_origine": "utente"}
    assert "indicato dall'utente" in S._verde_status(S.provenance(z))
    z.attrs["copertura_arborea_stato"] = {"stato": "errore", "dettaglio": "RuntimeError: x"}
    assert "non disponibile" in S._verde_status(S.provenance(z))
