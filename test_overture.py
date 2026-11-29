"""Test di edh_overture con un lettore sintetico: nessuna rete, nessun dato Overture reale."""
import datetime as dt
import numpy as np
import pandas as pd
import geopandas as gpd
from shapely.geometry import box
import pytest

import edh_overture as OV

OGGI = dt.date(2026, 11, 29)
LON, LAT = 12.49, 41.89


def _zones():
    return gpd.GeoDataFrame({"zone_id": ["A"]}, geometry=[box(LON - 0.005, LAT - 0.005, LON + 0.005, LAT + 0.005)], crs=4326)


def _df():
    rows = [
        dict(id="1", nome="Scuola A", basic_category="place_of_learning", cat_primaria="private_school", gerarchia=["education", "place_of_learning", "school", "private_school"], confidence=0.9, operating_status="open", dataset="meta", lon=LON, lat=LAT),
        dict(id="2", nome="Ospedale B", basic_category="hospital", cat_primaria="hospital", gerarchia=["health_care", "hospital"], confidence=0.8, operating_status="open", dataset="Foursquare", lon=LON + 0.001, lat=LAT),
        dict(id="3", nome="Scuola chiusa", basic_category="place_of_learning", cat_primaria="school", gerarchia=["education", "place_of_learning", "school"], confidence=0.0, operating_status="permanently_closed", dataset="meta", lon=LON, lat=LAT + 0.001),
        dict(id="4", nome="Scuola dubbia", basic_category="place_of_learning", cat_primaria="school", gerarchia=["education", "place_of_learning", "school"], confidence=0.2, operating_status="open", dataset="meta", lon=LON, lat=LAT + 0.002),
        dict(id="5", nome="Bar", basic_category="bar", cat_primaria="bar", gerarchia=["food_and_drink", "bar"], confidence=0.99, operating_status="open", dataset="meta", lon=LON, lat=LAT),
        dict(id="6", nome="Scuola lontana", basic_category="place_of_learning", cat_primaria="school", gerarchia=["education", "place_of_learning", "school"], confidence=0.9, operating_status="open", dataset="meta", lon=LON + 0.5, lat=LAT),
        dict(id="7", nome="Scuola senza conf", basic_category="place_of_learning", cat_primaria="school", gerarchia=["education", "place_of_learning", "school"], confidence=np.nan, operating_status="open", dataset="meta", lon=LON - 0.001, lat=LAT),
    ]
    return pd.DataFrame(rows)


def test_release_date():
    assert OV.release_date("2026-11-18.0") == "2026-11-18"
    for bad in ("2026-11-18", "x", "2026-11-18.0; DROP"):
        with pytest.raises(ValueError):
            OV.release_date(bad)


def test_build_query_contiene_percorso_bbox_e_colonne():
    sql = OV.build_query((12.4, 41.8, 12.5, 41.9), "2026-11-18.0")
    assert "release/2026-11-18.0/theme=places/type=place/*" in sql
    assert "bbox.xmin BETWEEN 12.4 AND 12.5" in sql and "bbox.ymin BETWEEN 41.8 AND 41.9" in sql
    assert "taxonomy.hierarchy AS gerarchia" in sql and "categories" not in sql
    with pytest.raises(ValueError):
        OV.build_query((1, 2, 3, 4), "boh")


def test_fetch_categorie_scarti_e_stato():
    g, st = OV.fetch_places(_zones(), reader=lambda sql: _df(), oggi=OGGI)
    assert st["stato"] == "ok" and st["n"] == 3
    assert sorted(g["categoria"]) == ["ospedale", "scuola", "scuola"]
    assert st["n_chiusi_scartati"] == 1 and st["n_confidenza_bassa_scartati"] == 1 and st["n_senza_confidenza"] == 1
    assert st["n_per_categoria"] == {"scuola": 2, "ospedale": 1, "struttura_anziani": 0}
    assert st["dati_al"] == "2026-11-18" and st["eta_giorni"] == 11 and st["datata"] is False
    assert set(st["fornitori"]) == {"meta", "Foursquare"}
    assert all(g["fonte_dato"].str.startswith("Overture Maps Places 2026-11-18.0"))
    assert st["token_trovati"]["nursing_home"] == 0 and any("nursing_home" in n for n in st["note"])


def test_soglia_di_confidenza_modificabile():
    g, st = OV.fetch_places(_zones(), min_confidence=0.95, reader=lambda sql: _df(), oggi=OGGI)
    assert st["n_confidenza_bassa_scartati"] >= 2 and (g is None or (g["confidence"].dropna() >= 0.95).all())


def test_rettangolo_vuoto_e_errori_non_sollevano():
    g, st = OV.fetch_places(_zones(), reader=lambda sql: _df().iloc[0:0], oggi=OGGI)
    assert g is None and st["stato"] == "vuoto" and any("non prova" in n for n in st["note"])

    def rotto(sql):
        raise ConnectionError("rete assente")
    g, st = OV.fetch_places(_zones(), reader=rotto, oggi=OGGI)
    assert g is None and st["stato"] == "errore" and any("rete assente" in n for n in st["note"])
    g, st = OV.fetch_places(_zones(), release="boh", reader=lambda sql: _df())
    assert st["stato"] == "errore"


def test_fonte_vecchia_segnalata():
    g, st = OV.fetch_places(_zones(), reader=lambda sql: _df(), oggi=dt.date(2028, 1, 1))
    assert st["datata"] is True


def test_drop_near_stessa_categoria_entro_raggio():
    g, _ = OV.fetch_places(_zones(), reader=lambda sql: _df(), oggi=OGGI)
    rif = gpd.GeoDataFrame({"categoria": ["scuola", "ospedale"]}, geometry=gpd.points_from_xy([LON + 0.0001, LON + 0.003], [LAT, LAT]), crs=4326)
    out, n = OV.drop_near(g, rif, radius_m=50)
    assert n == 1 and len(out) == 2 and "Scuola A" not in set(out["nome"])
    out2, n2 = OV.drop_near(g, None)
    assert n2 == 0 and len(out2) == len(g)
