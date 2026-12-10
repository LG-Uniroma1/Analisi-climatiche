# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
import numpy as np
import pandas as pd
import geopandas as gpd
import pytest
import shapely
import xarray as xr

import edh_open_data as O


def _sections():
    geoms = [shapely.box(12.0 + i * 0.01, 41.0, 12.01 + i * 0.01, 41.01) for i in range(3)]
    return gpd.GeoDataFrame({"SEZ21": ["010", "011", "012"]}, geometry=geoms, crs=4326)


def _table(dups=False):
    d = pd.DataFrame({"COD": ["10", "11", "12"], "P1": ["100", "200", "50"], "A": ["10", "20", "5"], "B": ["5", "5", "1"]})
    return pd.concat([d, d.iloc[:1]]) if dups else d


def test_join_census_sums_elderly_and_pads_keys():
    g = O.join_census(_sections(), _table(), "SEZ21", "COD", "P1", ["A", "B"], key_width=3)
    assert list(g["pop_tot"]) == [100, 200, 50]
    assert list(g["pop_65p"]) == [15, 25, 6]


def test_join_census_errors():
    with pytest.raises(ValueError, match="duplicate"):
        O.join_census(_sections(), _table(dups=True), "SEZ21", "COD", "P1", ["A"], key_width=3)
    with pytest.raises(ValueError, match="chiave"):
        O.join_census(_sections(), _table(), "SEZ21", "COD", "P1", ["A"])
    with pytest.raises(KeyError):
        O.join_census(_sections(), _table(), "SEZ21", "COD", "XX", ["A"], key_width=3)


def test_join_census_partial_match_warns_and_keeps_nan():
    t = _table().iloc[:2]
    s = _sections()
    with pytest.warns(UserWarning, match="senza dati"):
        g = O.join_census(s, t, "SEZ21", "COD", "P1", ["A"], key_width=3, min_match=0.5)
    assert g["pop_tot"].isna().sum() == 1


def test_osm_query_and_parse():
    q = O.osm_query((41.0, 12.0, 41.1, 12.1))
    assert '"amenity"="school"' in q and "out center tags" in q and "(41.000000,12.000000,41.100000,12.100000)" in q
    data = {"elements": [
        {"type": "node", "id": 1, "lat": 41.05, "lon": 12.05, "tags": {"amenity": "school", "name": "S"}},
        {"type": "way", "id": 2, "center": {"lat": 41.06, "lon": 12.06}, "tags": {"amenity": "hospital"}},
        {"type": "node", "id": 1, "lat": 41.05, "lon": 12.05, "tags": {"amenity": "school"}},
        {"type": "node", "id": 3, "lat": 41.07, "lon": 12.07, "tags": {"shop": "bakery"}},
        {"type": "relation", "id": 4, "tags": {"amenity": "school"}},
    ]}
    g = O.parse_overpass(data)
    assert sorted(g["categoria"]) == ["ospedale", "scuola"]
    assert len(g) == 2 and g.crs.to_epsg() == 4326


class _Resp:
    def __init__(self, code, payload=None, content=b""):
        self.status_code, self._p, self._c = code, payload, content

    def json(self):
        return self._p

    def iter_content(self, chunk_size=0):
        yield self._c


class _Sess:
    def __init__(self, resps):
        self.resps, self.calls = list(resps), 0

    def post(self, *a, **k):
        self.calls += 1
        return self.resps.pop(0)

    def get(self, *a, **k):
        self.calls += 1
        return self.resps.pop(0)


def test_osm_fetch_retries_then_succeeds(monkeypatch):
    monkeypatch.setattr(O.time, "sleep", lambda s: None)
    ok = _Resp(200, {"osm3s": {"timestamp_osm_base": "T"}, "elements": [{"type": "node", "id": 1, "lat": 41.0, "lon": 12.0, "tags": {"amenity": "school"}}]})
    sess = _Sess([_Resp(429), ok])
    zones = gpd.GeoDataFrame({"zone_id": ["a"]}, geometry=[shapely.box(11.9, 40.9, 12.1, 41.1)], crs=4326)
    g = O.osm_fetch(zones, session=sess)
    assert len(g) == 1 and sess.calls == 2 and g.attrs["osm_base"] == "T"


def test_osm_fetch_hard_error_and_exhaustion(monkeypatch):
    monkeypatch.setattr(O.time, "sleep", lambda s: None)
    zones = gpd.GeoDataFrame({"zone_id": ["a"]}, geometry=[shapely.box(11.9, 40.9, 12.1, 41.1)], crs=4326)
    with pytest.raises(RuntimeError, match="400"):
        O.osm_fetch(zones, session=_Sess([_Resp(400)]))
    with pytest.raises(RuntimeError, match="tentativi"):
        O.osm_fetch(zones, session=_Sess([_Resp(504)] * 3), retries=3)


def test_download_file(tmp_path):
    d = O.download_file("u", tmp_path / "a" / "f.bin", session=_Sess([_Resp(200, content=b"abc")]))
    assert d.read_bytes() == b"abc"
    again = O.download_file("u", d, session=_Sess([]))
    assert again == d
    with pytest.raises(RuntimeError):
        O.download_file("u", tmp_path / "x", session=_Sess([_Resp(404)]))
    with pytest.raises(RuntimeError, match="vuoto"):
        O.download_file("u", tmp_path / "y", session=_Sess([_Resp(200, content=b"")]))


def test_extract_zip_blocks_traversal(tmp_path):
    import zipfile
    z = tmp_path / "z.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("../evil.txt", "x")
    with pytest.raises(ValueError, match="sicuro"):
        O.extract_zip(z, tmp_path / "out")


def test_load_raster_clips_and_masks():
    x = np.linspace(12.0, 12.5, 51)
    y = np.linspace(41.5, 41.0, 51)
    vals = np.full((51, 51), 50.0)
    vals[0:5, 0:5] = 255
    da = xr.DataArray(vals, coords={"y": y, "x": x}, dims=("y", "x"))
    zones = gpd.GeoDataFrame({"zone_id": ["a"]}, geometry=[shapely.box(12.2, 41.2, 12.3, 41.3)], crs=4326)
    out, crs = O.load_raster(da, zones, crs=4326, margin_km=2.0, nodata_codes=(255,))
    assert out.sizes["x"] < 51 and out.sizes["y"] < 51
    assert float(out.x.min()) <= 12.2 and float(out.x.max()) >= 12.3
    full, _ = O.load_raster(da, gpd.GeoDataFrame({"zone_id": ["a"]}, geometry=[shapely.box(12.0, 41.4, 12.05, 41.5)], crs=4326), crs=4326, margin_km=0.0, nodata_codes=(255,))
    assert np.isnan(full.values).any()
    with pytest.raises(ValueError):
        O.load_raster(da, gpd.GeoDataFrame({"zone_id": ["a"]}, geometry=[shapely.box(20, 50, 20.1, 50.1)], crs=4326), crs=4326, margin_km=0.0)
    with pytest.raises(ValueError):
        O.load_raster(da, zones)
