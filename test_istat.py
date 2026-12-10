# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
import zipfile
import numpy as np, geopandas as gpd, pytest
from shapely.geometry import box
import edh_istat as I


class R:
    def __init__(self, status=200, payload=None, text="", content=b""):
        self.status_code, self._p, self.text, self._c = status, payload, text, content

    def json(self):
        return self._p

    def iter_content(self, chunk_size=1):
        yield self._c


class S:
    def __init__(self, fn):
        self.fn, self.calls = fn, []

    def get(self, url, params=None, **kw):
        self.calls.append((url, params))
        return self.fn(url, params or {})


def _zones():
    return gpd.GeoDataFrame({"zone_id": ["Z"]}, geometry=[box(12.47, 41.87, 12.49, 41.89)], crs=4326)


def test_grid_polygons_e_posizione_roma():
    g = I.grid_polygons(["CRS3035RES1000mN2089000E4527000"])
    c = gpd.GeoSeries(g, crs=3035).to_crs(4326).iloc[0].representative_point()
    assert g[0].bounds == (4527000, 2089000, 4528000, 2090000)
    assert abs(c.x - 12.479) < 0.01 and abs(c.y - 41.878) < 0.01


def test_grid_polygons_id_non_valido():
    with pytest.raises(ValueError):
        I.grid_polygons(["xx"])


def test_locate_point():
    def fn(url, p):
        if "MapServer/12/" in url:
            return R(payload={"features": [{"attributes": {"COD_REG": 12, "DEN_REG": "Lazio"}}]})
        return R(payload={"features": [{"attributes": {"PRO_COM": 58091, "COMUNE": "Roma", "POP21": 2749031}}]})
    out = I.locate_point(41.89, 12.49, S(fn))
    assert out == {"cod_reg": 12, "regione": "Lazio", "pro_com": 58091, "comune": "Roma", "pop_comune_2021": 2749031}


def test_locate_point_fuori_italia():
    with pytest.raises(RuntimeError, match="nessuna regione"):
        I.locate_point(0, 0, S(lambda u, p: R(payload={"features": []})))


def test_rest_query_paginazione_e_errore():
    pages = [R(payload={"features": [{"attributes": {"a": 1}}], "exceededTransferLimit": True}),
             R(payload={"features": [{"attributes": {"a": 2}}]})]
    s = S(lambda u, p: pages.pop(0))
    assert I.rest_query("x", {}, s) == [{"a": 1}, {"a": 2}]
    assert s.calls[1][1]["resultOffset"] == 1
    with pytest.raises(RuntimeError, match="errore"):
        I.rest_query("x", {}, S(lambda u, p: R(payload={"error": {"code": 400}})))


def test_get_riprova_e_fallisce():
    s = S(lambda u, p: R(status=503))
    with pytest.raises(RuntimeError, match="503"):
        I._get("u", session=s, retries=2, pause=0)
    assert len(s.calls) == 2
    s = S(lambda u, p: R(status=404))
    with pytest.raises(RuntimeError, match="404"):
        I._get("u", session=s, retries=3, pause=0)
    assert len(s.calls) == 1


def test_fetch_grid_quota():
    rows = [{"attributes": {"GRD_ID": "CRS3035RES1000mN2089000E4527000", "CNTR_ID": "IT", "TOT_P_2021": 1000, "Y_GE65": 250}},
            {"attributes": {"GRD_ID": "CRS3035RES1000mN2089000E4528000", "CNTR_ID": "IT", "TOT_P_2021": 0, "Y_GE65": 0}}]
    g = I.fetch_grid(_zones(), session=S(lambda u, p: R(payload={"features": rows})))
    assert g.crs.to_epsg() == 3035 and g["quota65"].iloc[0] == 0.25 and np.isnan(g["quota65"].iloc[1])


def test_discover_region_zip():
    html = ('<a href="/storage/cartografia/basi_territoriali/2021/R12_21.zip">x</a>'
            '<a href="/storage/cartografia/basi_territoriali/WGS_84_UTM/2011/R12_11_WGS84.zip">y</a>')
    u = I.discover_region_zip(12, S(lambda u, p: R(text=html)))
    assert u == "https://www.istat.it/storage/cartografia/basi_territoriali/2021/R12_21.zip"
    with pytest.raises(RuntimeError, match="R05_21"):
        I.discover_region_zip(5, S(lambda u, p: R(text=html)))


def _make_zip(tmp_path):
    pytest.importorskip("pyogrio")
    secs = gpd.GeoDataFrame({"SEZ21": [1, 2, 3], "POP21": [100.0, None, 300.0], "FAM21": [40, None, 120]},
                            geometry=[box(12.470, 41.870, 12.480, 41.880), box(12.480, 41.870, 12.490, 41.880),
                                      box(13.50, 42.5, 13.51, 42.51)], crs=4326).to_crs(32632)
    d = tmp_path / "w"
    d.mkdir()
    secs.to_file(d / "R12_21_WGS84.shp")
    zp = tmp_path / "R12_21.zip"
    with zipfile.ZipFile(zp, "w") as z:
        for f in d.iterdir():
            z.write(f, f"SHP/{f.name}")
    return zp


def test_load_sections_e_build_census(tmp_path):
    zp = _make_zip(tmp_path)
    cache = tmp_path / "istat"
    cache.mkdir()
    (cache / "R12_21.zip").write_bytes(zp.read_bytes())
    sec = I.load_sections(12, _zones(), tmp_path, url="http://x/R12_21.zip")
    assert sorted(sec["SEZ21"]) == [1, 2]
    grid = gpd.GeoDataFrame({"GRD_ID": ["a"], "tot": [1000.0], "ge65": [250.0], "quota65": [0.25]},
                            geometry=gpd.GeoSeries(sec.to_crs(3035).union_all().envelope, crs=3035).values, crs=3035)
    with pytest.warns(UserWarning, match="POP21 nullo"):
        c = I.build_census(sec, grid)
    assert c["pop_tot"].sum() == 100 and c["pop_65p"].sum() == pytest.approx(25.0)
    assert set(c["quota65_fonte"]) == {"griglia 1 km"}


def test_build_census_senza_celle_usa_media():
    secs = gpd.GeoDataFrame({"POP21": [100.0]}, geometry=[box(0, 0, 100, 100)], crs=32632)
    far = gpd.GeoDataFrame({"tot": [10.0], "quota65": [0.3]}, geometry=[box(1e6, 1e6, 1e6 + 10, 1e6 + 10)], crs=32632)
    with pytest.warns(UserWarning, match="quota media"):
        c = I.build_census(secs, far)
    assert c["pop_65p"].iloc[0] == pytest.approx(30.0) and c["quota65_fonte"].iloc[0] == "media area"


def test_fetch_istat_errori_indipendenti(tmp_path):
    out = I.fetch_istat(_zones(), cache_dir=tmp_path, session=S(lambda u, p: R(status=404)), retries=1, pause=0)
    st = out["status"]
    assert st["localizzazione"]["stato"] == "errore" and st["griglia"]["stato"] == "errore"
    assert st["sezioni"]["stato"] == "non disponibile" and st["censimento"]["stato"] == "non disponibile"
    assert out["census"] is None
