# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""edh_gridarea: celle colorate se intersecano l'area, anche con il centro fuori. Griglia 2 x 2 sintetica, nessuna rete."""
import numpy as np
import pytest
import xarray as xr
import geopandas as gpd
from shapely.geometry import Point, box

import edh_gridarea as GA
import edh_gridmap as G

LAT, LON, D = np.array([41.90, 41.95]), np.array([12.40, 12.45]), 0.05   # celle 41,875-41,925 / 41,925-41,975 e 12,375-12,425 / 12,425-12,475


def _res(area, mask_cell=(0, 0)):
    shape = (20, 2, 2)
    base = np.arange(4, dtype=float).reshape(2, 2)
    mk = lambda off: xr.Dataset({"tmean": (("year", "latitude", "longitude"), np.broadcast_to(base + off, shape).copy())},
                                coords={"year": np.arange(1995, 2015) if off == 0 else np.arange(2030, 2050), "latitude": LAT, "longitude": LON})
    mask = np.zeros((2, 2)); mask[mask_cell] = 1
    return {"windows": ((1995, 2014), (2030, 2049)), "ind_h": mk(0), "ind_f": mk(10), "raw_h": None, "raw_f": None,
            "mask": xr.DataArray(mask, coords={"latitude": LAT, "longitude": LON}, dims=("latitude", "longitude")), "gdf": area}


def _vis(cs):
    return np.isfinite(cs["data"]["tmean"]["futuro"]["media"])


@pytest.fixture(autouse=True)
def _pulito():
    GA.restore()
    yield
    GA.restore()


def _gdf(geom, crs=4326):
    return gpd.GeoDataFrame({"zone_id": ["z"]}, geometry=[geom], crs=crs)


A_CAVALLO = _gdf(box(12.38, 41.92, 12.40, 41.93))   # nella colonna di sinistra, a cavallo delle due celle (centro cella a nord fuori)


def test_senza_gancio_resta_il_comportamento_originale():
    assert _vis(G.cell_stats(_res(A_CAVALLO))).tolist() == [[True, False], [False, False]]


def test_area_a_cavallo_colora_le_celle_intersecate_e_solo_quelle():
    assert GA.apply() is True and GA.apply() is False
    cs = G.cell_stats(_res(A_CAVALLO))
    assert _vis(cs).tolist() == [[True, False], [True, False]] and cs["area_celle"] == 2
    assert cs["data"]["tmean"]["differenza"]["media"][1, 0] == pytest.approx(10.0)   # valori per cella invariati
    assert cs["data"]["tmean"]["futuro"]["media"][1, 0] == pytest.approx(12.0) and np.isnan(cs["data"]["tmean"]["futuro"]["media"][0, 1])
    GA.restore()
    assert _vis(G.cell_stats(_res(A_CAVALLO))).tolist() == [[True, False], [False, False]]


def test_punto_senza_buffer_e_con_buffer():
    GA.apply()
    assert _vis(G.cell_stats(_res(_gdf(Point(12.43, 41.94))))).tolist() == [[False, False], [False, True]]
    # buffer di 3 km (circa 0,027 gradi) attorno al punto vicino al centro della griglia: tocca tutte e quattro le celle
    assert _vis(G.cell_stats(_res(_gdf(Point(12.425, 41.925).buffer(0.027))))).all()
    assert _vis(G.cell_stats(_res(_gdf(Point(12.40, 41.90).buffer(0.01))))).sum() == 1


def test_crs_diverso_e_geometrie_multiple():
    GA.apply()
    in3857 = A_CAVALLO.to_crs(3857)
    assert _vis(G.cell_stats(_res(in3857))).tolist() == [[True, False], [True, False]]
    due = gpd.GeoDataFrame({"zone_id": ["a", "b"]}, geometry=[box(12.38, 41.88, 12.39, 41.89), box(12.46, 41.96, 12.47, 41.97)], crs=4326)
    assert _vis(G.cell_stats(_res(due))).tolist() == [[True, False], [False, True]]


def test_fallback_senza_area_o_senza_intersezioni():
    GA.apply()
    r = _res(None)
    assert _vis(G.cell_stats(r)).tolist() == [[True, False], [False, False]]
    lontano = _res(_gdf(box(13.0, 42.5, 13.1, 42.6)))
    assert _vis(G.cell_stats(lontano)).tolist() == [[True, False], [False, False]]
    vuota = _res(gpd.GeoDataFrame({"zone_id": []}, geometry=[], crs=4326))
    assert _vis(G.cell_stats(vuota)).tolist() == [[True, False], [False, False]]


def test_scala_comune_sulle_sole_celle_visibili():
    GS = pytest.importorskip("edh_gridscale")
    GA.apply()
    r = GS.scale_ranges(G.cell_stats(_res(A_CAVALLO)), "periodi")["tmean"]["futuro"]["media"]
    assert r == [0.0, 12.0]   # storico 0 e 2, futuro 10 e 12 sulle celle (0,0) e (1,0); con la maschera dei centri sarebbe [0, 10]
    GA.restore()
    assert GS.scale_ranges(G.cell_stats(_res(A_CAVALLO)), "periodi")["tmean"]["futuro"]["media"] == [0.0, 10.0]
