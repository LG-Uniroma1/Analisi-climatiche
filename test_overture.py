# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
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


def _riga(i, nome, cat, gerarchia, conf=0.9, stato="open", dataset="meta", dx=0.0, dy=0.0, base=None):
    return dict(id=str(i), nome=nome, basic_category=base or cat, cat_primaria=cat, gerarchia=gerarchia, confidence=conf, operating_status=stato,
                dataset=dataset, lon=LON + dx, lat=LAT + dy)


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


def test_scarti_contati_solo_sulle_categorie_richieste():
    extra = pd.DataFrame([dict(id="8", nome="Bar chiuso", basic_category="bar", cat_primaria="bar", gerarchia=["food_and_drink", "bar"], confidence=0.9, operating_status="permanently_closed", dataset="meta", lon=LON, lat=LAT),
                          dict(id="9", nome="Bar dubbio", basic_category="bar", cat_primaria="bar", gerarchia=["food_and_drink", "bar"], confidence=0.1, operating_status="open", dataset="meta", lon=LON, lat=LAT),
                          dict(id="10", nome="Bar senza conf", basic_category="bar", cat_primaria="bar", gerarchia=["food_and_drink", "bar"], confidence=np.nan, operating_status="open", dataset="meta", lon=LON, lat=LAT)])
    g, st = OV.fetch_places(_zones(), reader=lambda sql: pd.concat([_df(), extra], ignore_index=True), oggi=OGGI)
    assert st["n_righe_bbox"] == 10 and st["n_righe_categoria"] == 6
    assert st["n_chiusi_scartati"] == 1 and st["n_confidenza_bassa_scartati"] == 1 and st["n_senza_confidenza"] == 1 and st["n"] == 3


def test_primarie_per_categoria_ed_esclusione():
    g, st = OV.fetch_places(_zones(), reader=lambda sql: _df(), oggi=OGGI)
    assert st["primarie_per_categoria"] == {"scuola": {"private_school": 1, "school": 1}, "ospedale": {"hospital": 1}, "struttura_anziani": {}}
    assert st["n_esclusi_per_primaria"] == {} and set(g["cat_primaria"]) == {"private_school", "school", "hospital"}
    g2, st2 = OV.fetch_places(_zones(), exclude_primary={"school"}, reader=lambda sql: _df(), oggi=OGGI)
    assert st2["n"] == 2 and st2["n_esclusi_per_primaria"] == {"school": 2}
    assert st2["n_chiusi_scartati"] == 1 and st2["n_confidenza_bassa_scartati"] == 1  # esclusi: scuola lontana e scuola senza confidenza, contate nel rettangolo e non nella zona
    assert sorted(g2["cat_primaria"]) == ["hospital", "private_school"]


def test_filtro_nome_scuole_generiche():
    gen = ["education", "place_of_learning", "school"]
    spec = gen + ["elementary_school"]
    df = pd.DataFrame([_riga(1, "I.C. Falcone e Borsellino", "school", gen, dx=0.0001), _riga(2, "Glass of Rome", "school", gen, dx=0.0002),
                       _riga(3, "Petali e Pennelli", "elementary_school", spec, dx=0.0003), _riga(4, "Rome International School", "school", gen, dx=0.0004),
                       _riga(5, "Cesform srl", "school", gen, dx=0.0005)])
    g, st = OV.fetch_places(_zones(), reader=lambda sql: df, oggi=OGGI)
    assert sorted(g["nome"]) == ["I.C. Falcone e Borsellino", "Petali e Pennelli", "Rome International School"]
    assert st["n_generiche_scartate_per_nome"] == 2 and any("generic_name_filter" in n for n in st["note"])
    g2, st2 = OV.fetch_places(_zones(), generic_name_filter=False, reader=lambda sql: df, oggi=OGGI)
    assert len(g2) == 5 and st2["n_generiche_scartate_per_nome"] == 0


def test_espressione_dei_nomi_di_scuola():
    si = ["I.I.S. Leonardo da Vinci", "Convitto Nazionale Vittorio Emanuele II", "I.C. Falcone and Borsellino", "Rome International School", "Instituto Salesiano pio XI (oratorio)",
          "Katolicka Polska Szkola Podstawowa", "Scuola dell'infanzia Rossi", "IC Via Roma", "Asilo nido Girotondo", "Liceo Classico Visconti"]
    no = ["Kintsugi", "Glass of Rome Italy", "Comitato Roberto Gualtieri Sindaco", "Federmanager Academy", "Facolta Di Ingegneria, Via Eudossiana", "Cesform srl", "ITCCA Roma", "Interno7"]
    assert all(OV.SCHOOL_NAME_RE.search(n) for n in si), [n for n in si if not OV.SCHOOL_NAME_RE.search(n)]
    assert not any(OV.SCHOOL_NAME_RE.search(n) for n in no), [n for n in no if OV.SCHOOL_NAME_RE.search(n)]


def test_soglia_di_confidenza_modificabile():
    g, st = OV.fetch_places(_zones(), min_confidence=0.95, reader=lambda sql: _df(), oggi=OGGI)
    assert st["n_confidenza_bassa_scartati"] >= 2 and (g is None or (g["confidence"].dropna() >= 0.95).all())


def test_rettangolo_vuoto_e_errori_non_sollevano():
    g, st = OV.fetch_places(_zones(), reader=lambda sql: _df().iloc[0:0], oggi=OGGI)
    assert g is None and st["stato"] == "vuoto" and any("non prova" in n for n in st["note"])

    def rotto(sql):
        raise ConnectionError("rete assente")
    g, st = OV.fetch_places(_zones(), reader=rotto, oggi=OGGI, sleep=lambda s: None)   # errore di rete: nuovi tentativi, senza attese vere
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
