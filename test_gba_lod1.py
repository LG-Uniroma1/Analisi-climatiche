# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""edh_gba_lod1: lettura di edifici da file GeoParquet locali creati per la prova (stessa struttura della copia su Source Cooperative); nessuna rete."""
import geopandas as gpd
import pytest
from shapely.geometry import box

duckdb = pytest.importorskip("duckdb")
import edh_gba_lod1 as L


def _scrivi(path, edifici):
    """edifici: lista di (xmin, ymin, xmax, ymax, height). Colonne come nella copia GBA: bbox (struct), height, geometry (WKB)."""
    con = duckdb.connect()
    con.execute("CREATE TABLE t(bbox STRUCT(xmin DOUBLE, ymin DOUBLE, xmax DOUBLE, ymax DOUBLE), height DOUBLE, geometry BLOB)")
    for x0, y0, x1, y1, h in edifici:
        wkb = box(x0, y0, x1, y1).wkb.hex()
        con.execute(f"INSERT INTO t VALUES ({{'xmin': {x0}, 'ymin': {y0}, 'xmax': {x1}, 'ymax': {y1}}}, {h}, unhex('{wkb}'))")
    con.execute(f"COPY t TO '{path}' (FORMAT parquet)")


def _zones():
    return gpd.GeoDataFrame({"zone_id": ["A"]}, geometry=[box(12.48, 41.88, 12.50, 41.90)], crs=4326)


EDIFICI = [(12.485, 41.885, 12.486, 41.886, 20.0), (12.490, 41.890, 12.491, 41.891, -999.0), (12.700, 41.700, 12.701, 41.701, 30.0)]


def test_legge_solo_gli_edifici_nel_rettangolo_e_conta_le_altezze_assenti(tmp_path):
    _scrivi(tmp_path / "e010_n45_e015_n40.parquet", EDIFICI)
    gdf, info = L.fetch_buildings(_zones(), dest_dir=tmp_path / "cache", url_templates=[str(tmp_path / "{tile}.parquet")])
    assert len(gdf) == 2 and gdf.crs.to_epsg() == 4326 and sorted(gdf["height"]) == [-999.0, 20.0]
    assert info["riquadri"] == ["e010_n45_e015_n40"] and info["n_edifici"] == 2 and info["n_senza_altezza"] == 1 and info["cache"] is False
    assert "CC BY-NC" in info["licenza"] and "OpenStreetMap" in info["licenza"]


def test_cache_evita_la_seconda_lettura(tmp_path):
    f = tmp_path / "e010_n45_e015_n40.parquet"
    _scrivi(f, EDIFICI)
    g1, _ = L.fetch_buildings(_zones(), dest_dir=tmp_path / "cache", url_templates=[str(tmp_path / "{tile}.parquet")])
    f.unlink()
    g2, info = L.fetch_buildings(_zones(), dest_dir=tmp_path / "cache", url_templates=[str(tmp_path / "{tile}.parquet")])
    assert info["cache"] is True and len(g2) == len(g1) == 2


def test_secondo_indirizzo_e_errore_con_i_tentativi(tmp_path):
    _scrivi(tmp_path / "e010_n45_e015_n40.parquet", EDIFICI)
    gdf, _ = L.fetch_buildings(_zones(), dest_dir=tmp_path / "c1", url_templates=[str(tmp_path / "assente_{tile}.parquet"), str(tmp_path / "{tile}.parquet")])
    assert len(gdf) == 2
    with pytest.raises(RuntimeError, match="Nessun indirizzo ha risposto"):
        L.fetch_buildings(_zones(), dest_dir=tmp_path / "c2", url_templates=[str(tmp_path / "assente_{tile}.parquet")])


def test_nessun_edificio_nell_area(tmp_path):
    _scrivi(tmp_path / "e010_n45_e015_n40.parquet", [(12.7, 41.7, 12.701, 41.701, 30.0)])
    gdf, info = L.fetch_buildings(_zones(), dest_dir=tmp_path / "cache", url_templates=[str(tmp_path / "{tile}.parquet")])
    assert len(gdf) == 0 and info["n_edifici"] == 0
