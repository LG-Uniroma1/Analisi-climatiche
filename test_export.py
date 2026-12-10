# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
import numpy as np, pandas as pd, xarray as xr, geopandas as gpd
from shapely.geometry import box
import pytest
import edh_export as X


def _delta():
    lat = np.array([41.80, 41.85, 41.90]); lon = np.array([12.40, 12.45, 12.50])
    v = np.arange(9, dtype=float).reshape(3, 3) - 4
    return xr.Dataset({"hot_days": (("latitude", "longitude"), v)}, coords={"latitude": lat, "longitude": lon})


def _zones():
    return gpd.GeoDataFrame({"zone_id": ["Z1", "Z2"]}, geometry=[box(12.40, 41.80, 12.45, 41.85), box(12.45, 41.85, 12.50, 41.90)], crs=4326)


def test_static_map_png(tmp_path):
    p = tmp_path / "m.png"
    fig, ax = X.static_map(_delta()["hot_days"], _zones(), title="t", cmap="RdBu_r", path=p)
    assert p.exists() and p.stat().st_size > 2000


def test_static_risk_map_formati(tmp_path):
    g = _zones(); g["R_futuro"] = [0.3, 0.8]
    for ext in ("png", "svg", "pdf"):
        p = tmp_path / f"r.{ext}"
        X.static_risk_map(g, "R_futuro", path=p)
        assert p.exists() and p.stat().st_size > 1000


def test_basemap_non_disponibile_non_blocca(tmp_path):
    p = tmp_path / "b.png"
    with pytest.warns(UserWarning):
        X.static_map(_delta()["hot_days"], _zones(), basemap=True, path=p, basemap_source="Inesistente.Provider")
    assert p.exists()


def test_save_map_html(tmp_path):
    pytest.importorskip("folium")
    import edh_climate as E
    p = X.save_map_html(E.make_map(_delta()["hot_days"], _zones(), title="x"), tmp_path / "m.html")
    assert p.exists() and p.stat().st_size > 1000


def test_export_images_da_risultati_pipeline(tmp_path):
    idx = pd.Index([2013, 2014], name="year")
    ind = xr.Dataset({"hot_days": (("year", "latitude", "longitude"), np.ones((2, 3, 3)))},
                     coords={"year": idx, "latitude": [41.80, 41.85, 41.90], "longitude": [12.40, 12.45, 12.50]})
    g = _zones(); g["R_storico"] = [0.2, 0.4]; g["R_futuro"] = [0.3, 0.8]; g["dR"] = [0.1, 0.4]
    g["classe_storico"] = ["basso", "medio"]; g["classe_futuro"] = ["medio", "alto"]; g["H_futuro"] = [0.5, 0.6]; g["E"] = [0.5, 0.5]; g["V"] = [0.5, 0.5]
    out = {"zones": _zones(), "climate": {"delta": _delta(), "ind_h": ind, "ind_f": ind, "mask": None},
           "risk": {"risk": g, "sensitivity": None}}
    files = X.export_images(out, tmp_path, html=False)
    names = {f.name for f in files}
    assert {"delta_hot_days.png", "serie_hot_days.png", "rischio_R_storico.png", "rischio_R_futuro.png",
            "rischio_dR.png", "classifica_rischio.png"} <= names
    assert all(f.exists() and f.stat().st_size > 500 for f in files)
