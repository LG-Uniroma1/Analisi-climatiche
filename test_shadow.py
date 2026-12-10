# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
import numpy as np
import pandas as pd
import geopandas as gpd
import pytest
from shapely.geometry import box

import edh_shadow as S

LAT, LON = 41.89, 12.49


def test_posizione_del_sole_mezzogiorno_solstizi_ed_equinozio():
    for doy, atteso in ((172, 90 - LAT + 23.44), (80, 90 - LAT), (355, 90 - LAT - 23.44)):
        el, az = S.sun_position(LAT, doy, 12)
        assert el == pytest.approx(atteso, abs=0.6) and az == pytest.approx(180.0, abs=0.5)


def test_posizione_del_sole_simmetria_mattina_pomeriggio():
    e1, a1 = S.sun_position(LAT, 196, 9)
    e2, a2 = S.sun_position(LAT, 196, 15)
    assert e1 == pytest.approx(e2) and a1 < 180 < a2 and a1 + a2 == pytest.approx(360.0)


def test_sun_positions_filtra_elevazione_bassa():
    sp = S.sun_positions(LAT, months=(6,), solar_hours=range(4, 21), min_elev_deg=10)
    assert len(sp) and (sp["elevazione"] >= 10).all() and sp["ora_solare"].min() > 5


def _blocco():
    h = np.zeros((100, 100), "float32")
    h[40:50, 45:55] = 20.0
    return h


def test_ombra_a_nord_con_sole_a_sud():
    m = S.shadow_mask(_blocco(), 1.0, 45, 180)
    assert m[35, 50] and m[21, 50] and not m[15, 50]          # ombra lunga 20 m verso nord
    assert not m[60, 50] and not m[35, 30] and not m[45, 50]  # sud, lato e tetto non in ombra


def test_ombra_a_ovest_con_sole_a_est_e_lunghezza_con_elevazione():
    m = S.shadow_mask(_blocco(), 1.0, 45, 90)
    assert m[45, 40] and not m[45, 70]
    m30 = S.shadow_mask(_blocco(), 1.0, 30, 180)
    assert m30[10, 50] and not m30[4, 50]                     # 20 / tan(30) = 34.6 m


def test_nessun_ostacolo_bordo_e_sole_sotto_orizzonte():
    assert not S.shadow_mask(np.zeros((20, 20)), 2.0, 40, 200).any()
    h = np.zeros((30, 30), "float32"); h[0:3, 0:3] = 15
    S.shadow_mask(h, 1.0, 20, 315)                            # sole da nord-ovest: ostacolo sul bordo, nessun errore
    assert S.shadow_mask(np.zeros((5, 5)), 1.0, -5, 180).all()


def _zone_e_edifici(altezza=30.0):
    c = gpd.GeoSeries(gpd.points_from_xy([LON], [LAT]), crs=4326)
    utm = c.estimate_utm_crs()
    x, y = c.to_crs(utm).iloc[0].x, c.to_crs(utm).iloc[0].y
    zona = gpd.GeoSeries([box(x - 100, y - 100, x + 100, y + 100)], crs=utm).to_crs(4326)
    lontana = gpd.GeoSeries([box(x + 5000, y - 100, x + 5200, y + 100)], crs=utm).to_crs(4326)
    zones = gpd.GeoDataFrame({"zone_id": ["A", "B"]}, geometry=[zona.iloc[0], lontana.iloc[0]], crs=4326)
    edifici = gpd.GeoSeries([box(x - 100, y - 160, x + 100, y - 110), box(x + 110, y - 100, x + 160, y + 100),
                             box(x - 160, y - 100, x - 110, y + 100)], crs=utm).to_crs(4326)
    b = gpd.GeoDataFrame({"height": [altezza] * 3}, geometry=list(edifici), crs=4326)
    return zones, b


def test_compute_shade_zona_con_edifici_vs_zona_senza():
    zones, b = _zone_e_edifici()
    t = S.compute_shade(zones, buildings=b, res=5.0, margin_m=200, solar_hours=range(10, 19))
    assert t.loc["B", "ombra_pct"] == 0.0 and t.loc["A", "ombra_pct"] > 0
    assert t.loc["A", "ombra_pct_lo"] <= t.loc["A", "ombra_pct"] <= t.loc["A", "ombra_pct_hi"]
    assert 0 <= t.loc["A", "ombra_pct_hi"] <= 100 and t.loc["B", "edificato_pct"] == 0
    assert t.attrs["n_posizioni_sole"] > 0 and t.attrs["n_edifici"] == 3 and "terreno piano" in t.attrs["metodo"]
    t2 = S.compute_shade(zones, buildings=b, res=5.0, margin_m=200, height_factor=0.4, uncertainty=0)
    assert t2.loc["A", "ombra_pct"] < t.loc["A", "ombra_pct"] and "ombra_pct_lo" not in t2.columns


def test_edifici_dentro_la_zona_riducono_area_aperta():
    zones, b = _zone_e_edifici()
    z = zones.iloc[[0]].copy()
    dentro = gpd.GeoDataFrame({"height": [20.0]}, geometry=[z.to_crs(z.estimate_utm_crs()).geometry.iloc[0].buffer(-40)], crs=z.estimate_utm_crs()).to_crs(4326)
    t = S.compute_shade(z, buildings=dentro, res=5.0)
    assert 0 < t.loc["A", "edificato_pct"] < 100 and t.loc["A", "area_aperta_pct"] == pytest.approx(100 - t.loc["A", "edificato_pct"])


def test_argomenti_e_zone():
    zones, b = _zone_e_edifici()
    with pytest.raises(ValueError, match="esattamente"):
        S.compute_shade(zones)
    with pytest.raises(ValueError, match="esattamente"):
        S.compute_shade(zones, buildings=b, height_raster="x.tif")
    with pytest.raises(ValueError, match="univoco"):
        S.compute_shade(pd.concat([zones, zones]), buildings=b)


def test_load_buildings_crs_etichettato_4326_con_metri_altezze_mancanti_e_colonna():
    zones, b = _zone_e_edifici()
    m = b.to_crs(3857)
    m = m.set_crs(4326, allow_override=True)                      # file etichettato 4326 con coordinate in metri
    with pytest.warns(UserWarning, match="EPSG:3857"):
        g = S.load_buildings(m, zones)
    assert len(g) == 3 and g.crs.to_epsg() == 4326 and (g["altezza_m"] == 30).all()
    b2 = b.copy(); b2.loc[b2.index[:2], "height"] = [np.nan, 0.0]
    with pytest.warns(UserWarning, match="senza altezza valida"):
        g2 = S.load_buildings(b2, zones)
    assert len(g2) == 1 and g2.attrs["n_senza_altezza"] == 2
    with pytest.raises(KeyError, match="altezza"):
        S.load_buildings(b.rename(columns={"height": "x"}), zones)
    assert len(S.load_buildings(b.rename(columns={"height": "x"}), zones, height_col="x")) == 3


def test_crs_assente_dedotto_dalle_coordinate():
    zones, b = _zone_e_edifici()
    in_gradi = b.copy(); in_gradi.crs = None
    with pytest.warns(UserWarning, match="dedotto EPSG:4326"):
        g1 = S.load_buildings(in_gradi, zones)
    in_metri = b.to_crs(3857); in_metri.crs = None
    with pytest.warns(UserWarning, match="dedotto EPSG:3857"):
        g2 = S.load_buildings(in_metri, zones)
    assert len(g1) == 3 and len(g2) == 3
    assert g1.geometry.iloc[0].centroid.x == pytest.approx(g2.geometry.iloc[0].centroid.x, abs=1e-6)


def test_crs_4326_con_gradi_non_viene_modificato_e_info_gba_senza_ipotesi_non_verificate():
    import warnings
    zones, b = _zone_e_edifici()
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        g = S.load_buildings(b, zones)
    assert len(g) == 3
    assert "CC BY-NC 4.0" in S.GBA_INFO["licenza"] and "3857" not in " ".join(S.GBA_INFO.values())


def test_attach_to_zones():
    zones, b = _zone_e_edifici()
    t = S.compute_shade(zones, buildings=b, res=5.0)
    z = S.attach_to_zones(zones, t)
    assert {"ombra_pct", "ombra_pct_lo", "ombra_pct_hi"} <= set(z.columns) and z.attrs["ombreggiamento"]["n_edifici"] == 3
    with pytest.raises(ValueError, match="esiste"):
        S.attach_to_zones(z, t)
    assert S.attach_to_zones(z, t, overwrite=True)["ombra_pct"].equals(z["ombra_pct"])
    with pytest.raises(ValueError, match="non coincidono"):
        S.attach_to_zones(zones, t.iloc[[0]])


def test_compatibile_con_edh_risk_sun():
    R = pytest.importorskip("edh_risk_sun")
    zones, b = _zone_e_edifici()
    z = S.attach_to_zones(zones, S.compute_shade(zones, buildings=b, res=5.0))
    s = R._shade_fraction(z, "ombra_pct", 0.0, None)
    assert ((s >= 0) & (s <= 1)).all() and s.loc["A"] > 0


def test_altezze_da_raster(tmp_path):
    rasterio = pytest.importorskip("rasterio")
    from rasterio.transform import from_origin
    zones, _ = _zone_e_edifici()
    utm = zones.estimate_utm_crs()
    minx, miny, maxx, maxy = zones.iloc[[0]].to_crs(utm).total_bounds
    arr = np.zeros((120, 120), "float32"); arr[10:40, 10:110] = 25.0
    p = tmp_path / "h.tif"
    with rasterio.open(p, "w", driver="GTiff", height=120, width=120, count=1, dtype="float32", crs=utm,
                       transform=from_origin(minx - 150, maxy + 150, 5.0, 5.0)) as dst:
        dst.write(arr, 1)
    t = S.compute_shade(zones.iloc[[0]], height_raster=p, res=5.0, margin_m=150)
    assert t.loc["A", "ombra_pct"] > 0 and t.attrs["n_edifici"] is None
