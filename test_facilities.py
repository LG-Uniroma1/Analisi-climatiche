# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
import pandas as pd
import geopandas as gpd
import pytest
from shapely.geometry import box

import edh_facilities as FA

ZONES = gpd.GeoDataFrame({"zone_id": ["P01"]}, geometry=[box(12.48, 41.88, 12.50, 41.90)], crs=4326)


def _csv(tmp_path, text, name="x.csv", enc="utf-8"):
    p = tmp_path / name
    p.write_bytes(text.encode(enc))
    return p


def test_categorie_coerenti_con_osm():
    O = pytest.importorskip("edh_open_data")
    assert set(FA.CATEGORIES) == set(O.SENSITIVE_TAGS)


def test_virgola_decimale_e_separatore_puntoevirgola(tmp_path):
    p = _csv(tmp_path, "NOME;LATITUDINE;LONGITUDINE\nScuola A;41,89;12,49\nScuola B;41,95;12,60\n")
    df = FA.read_table(p)
    g, info = FA.to_points(df, "scuola", name_col="NOME")
    assert len(g) == 2 and g.crs.to_epsg() == 4326 and set(g["categoria"]) == {"scuola"}
    assert g.geometry.iloc[0].x == pytest.approx(12.49) and g.geometry.iloc[0].y == pytest.approx(41.89)
    assert info["n_senza_coordinate"] == 0 and info["n_fuori_italia"] == 0


def test_codifica_latin1(tmp_path):
    p = _csv(tmp_path, "NOME,LAT,LON\nIstituto Perugia,41.89,12.49\nScuola Università,41.9,12.5\n", enc="latin-1")
    assert list(FA.read_table(p)["NOME"])[1] == "Scuola Università"


def test_righe_senza_coordinate_e_fuori_italia_contate():
    df = pd.DataFrame({"lat": [41.89, None, 0.0, 41.9], "lon": [12.49, 12.5, 0.0, 12.5], "n": list("abcd")})
    with pytest.warns(UserWarning, match="fuori dall'Italia"):
        g, info = FA.to_points(df, "ospedale", name_col="n")
    assert len(g) == 2 and info["n_senza_coordinate"] == 1 and info["n_fuori_italia"] == 1


def test_coordinate_invertite_scambiate():
    df = pd.DataFrame({"lat": [12.49, 12.5, 12.6], "lon": [41.89, 41.9, 41.95]})
    with pytest.warns(UserWarning, match="invertite"):
        g, info = FA.to_points(df, "scuola")
    assert info["coordinate_scambiate"] and g.geometry.iloc[0].y == pytest.approx(41.89)


def test_colonne_ambigue_o_assenti_errore_esplicito():
    df = pd.DataFrame({"lat": [1], "latitudine": [2], "lon": [3]})
    with pytest.raises(ValueError, match="non univoche"):
        FA.find_coord_columns(df)
    with pytest.raises(KeyError):
        FA.to_points(pd.DataFrame({"a": [1]}), "scuola", lat_col="x", lon_col="y")
    with pytest.raises(ValueError, match="categoria"):
        FA.to_points(df, "bar", "lat", "lon")


def test_geocodifica_con_geocodificatore_finto_e_tetto_righe():
    df = pd.DataFrame({"ind": ["Via A 1", "Via B 2", "Via C 3"], "com": ["Roma", "Roma", "Roma"]})
    calls = []

    def fake(q):
        calls.append(q)
        if "Via B" in q:
            raise LookupError("nessun risultato")
        return [{"lat": 41.89, "lon": 12.49}]

    out, rep = FA.geocode_rows(df, "ind", "com", geocoder=fake)
    assert rep == {"n_geocodificate": 2, "n_geocodifica_falliti": 1} and out["lat"].isna().sum() == 1
    assert calls[0] == "Via A 1, Roma, Italia"
    with pytest.raises(ValueError, match="restringere"):
        FA.geocode_rows(df, "ind", "com", geocoder=fake, max_rows=2)


def test_geocodifica_predefinita_richiede_user_agent_reale():
    pytest.importorskip("edh_aoi")
    with pytest.raises(ValueError, match="User-Agent|USER_AGENT"):
        FA.geocode_rows(pd.DataFrame({"ind": ["Via A 1"]}), "ind", user_agent="analisi-climatiche/1.0 (INSERISCI-CONTATTO)")


def test_load_official_stato_per_fonte_e_ritaglio(tmp_path):
    ok = _csv(tmp_path, "NOME,LAT,LON\nVicina,41.89,12.49\nLontana,45.0,9.0\n", "ok.csv")
    vuota = _csv(tmp_path, "NOME,LAT,LON\nMilano,45.46,9.19\n", "vuota.csv")
    ricovero = _csv(tmp_path, "DENOM,INDIRIZZO,COMUNE\nOsp X,Via A 1,Roma\nOsp Y,Via B 2,Milano\n", "ric.csv")
    fake = lambda q: [{"lat": 41.891, "lon": 12.491}]
    sources = [
        dict(nome="scuole", path=ok, categoria="scuola", name_col="NOME", anno="2024/25"),
        dict(nome="vuota", path=vuota, categoria="scuola"),
        dict(nome="guasta", path=tmp_path / "manca.csv", categoria="scuola"),
        dict(nome="ricovero", path=ricovero, categoria="ospedale", name_col="DENOM", filter_col="COMUNE", filter_values=["roma"],
             geocode=True, address_col="INDIRIZZO", comune_col="COMUNE", geocoder=fake),
    ]
    gdf, st = FA.load_official(sources, ZONES, margin_km=2.0)
    assert st["scuole"]["stato"] == "ok" and st["scuole"]["n"] == 1 and st["scuole"]["anno"] == "2024/25"
    assert st["vuota"]["stato"] == "vuoto" and "non prova" in st["vuota"]["note"][0]
    assert st["guasta"]["stato"] == "errore" and "FileNotFoundError" in st["guasta"]["note"][0]
    assert st["ricovero"]["stato"] == "ok" and st["ricovero"]["n_righe_dopo_filtro"] == 1 and st["ricovero"]["n_geocodificate"] == 1
    assert set(gdf["categoria"]) == {"scuola", "ospedale"} and len(gdf) == 2
    assert "geocodifica" in gdf[gdf["categoria"] == "ospedale"]["fonte_dato"].iloc[0]
    tab = FA.summarize(ZONES, gdf)
    assert tab.loc["P01", "scuola"] == 1 and tab.loc["P01", "ospedale"] == 1


def test_nessun_punto_restituisce_none(tmp_path):
    p = _csv(tmp_path, "LAT,LON\n45.46,9.19\n")
    gdf, st = FA.load_official([dict(nome="m", path=p, categoria="scuola")], ZONES)
    assert gdf is None and st["m"]["stato"] == "vuoto"
    assert FA.summarize(ZONES, gdf).empty


def test_compatibile_con_edh_socio(tmp_path):
    SO = pytest.importorskip("edh_socio")
    p = _csv(tmp_path, "LAT,LON\n41.89,12.49\n")
    gdf, _ = FA.load_official([dict(nome="s", path=p, categoria="scuola")], ZONES)
    merged, rep = SO.merge_sensitive(official=gdf, osm=None)
    cnt = SO.sensitive_counts(ZONES, merged)
    assert rep["ufficiale"] == 1 and cnt.loc["P01", "funzioni_sensibili"] == 1.0
