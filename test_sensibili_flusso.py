# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Test di comuni_istat e enrich_zones_complete: servizi, Ministero e enrich_zones_open sostituiti da copie sintetiche (nessuna rete)."""
import datetime as dt

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import box, Point

import edh_sensibili as SS

OGGI = dt.date(2026, 11, 29)
LON, LAT = 12.49, 41.89
GEN = ["education", "place_of_learning", "school"]


def _zones():
    return gpd.GeoDataFrame({"zone_id": ["A"]}, geometry=[box(LON - 0.005, LAT - 0.005, LON + 0.005, LAT + 0.005)], crs=4326)


def _df():
    r = lambda i, n, p, g, dx=0.0, dy=0.0: dict(id=str(i), nome=n, basic_category=p, cat_primaria=p, gerarchia=g, confidence=0.9, operating_status="open", dataset="meta", lon=LON + dx, lat=LAT + dy)
    return pd.DataFrame([r(1, "Scuola Primaria Rossi", "elementary_school", GEN + ["elementary_school"]), r(2, "Glass of Rome", "school", GEN, dx=0.002),
                         r(3, "Casa Serena", "retirement_home", ["health_care", "retirement_home"], dy=-0.001)])


def _osp(seen):
    def f(istat, zones=None, overture=None, **kw):
        seen.update(istat=istat, kw=kw)
        g = gpd.GeoDataFrame({"categoria": ["ospedale"], "nome": ["OSPEDALE ALFA"], "fonte_dato": ["Ministero"]}, geometry=[Point(LON, LAT + 0.001)], crs=4326)
        return g, {"stato": "ok", "n": 1, "note": []}
    return f


def _fake_enrich(seen):
    def f(zones, census, **kw):
        seen["kw"] = kw
        out = zones.copy()
        out["funzioni_sensibili"] = 1.0
        return out
    return f


def _rotto(sql):
    raise ConnectionError("rete assente")


def test_comuni_istat_codici_a_sei_cifre_senza_duplicati(monkeypatch):
    import edh_istat as IS
    monkeypatch.setattr(IS, "rest_query", lambda layer, params, session=None, **kw: [{"PRO_COM": 58091, "COMUNE": "Roma"}, {"PRO_COM": "058092", "COMUNE": "Rocca"}, {"PRO_COM": 58091.0, "COMUNE": "Roma"}, {"PRO_COM": None}])
    cod, nomi = SS.comuni_istat(_zones())
    assert cod == ["058091", "058092"] and nomi == ["Roma", "Rocca"]
    monkeypatch.setattr(IS, "rest_query", lambda *a, **k: [])
    with pytest.raises(RuntimeError):
        SS.comuni_istat(_zones())


def test_flusso_completo_collega_le_fonti(monkeypatch):
    import edh_open_data as O
    seen_o, seen_e = {}, {}
    monkeypatch.setattr(SS, "comuni_istat", lambda z, **k: (["058091", "058092"], ["Roma", "Rocca"]))
    monkeypatch.setattr(SS.SA, "ospedali_ufficiali", _osp(seen_o))
    monkeypatch.setattr(O, "enrich_zones_open", _fake_enrich(seen_e), raising=False)
    out, stato = SS.enrich_zones_complete(_zones(), "census", enrich_kwargs={"tree_cover": "tc", "use_osm": True}, user_agent="ua", cache_dir="/tmp/c",
                                          overture_reader=lambda sql: _df(), oggi=OGGI)
    kw = seen_e["kw"]
    assert seen_o["istat"] == ["058091", "058092"] and seen_o["kw"]["user_agent"] == "ua" and seen_o["kw"]["cache_dir"] == "/tmp/c"
    assert kw["tree_cover"] == "tc" and kw["use_osm"] is False and "osm_categories" not in kw
    assert kw["sensitive_official"]["categoria"].value_counts().to_dict() == {"scuola": 1, "ospedale": 1, "struttura_anziani": 1}
    assert out.attrs["funzioni_sensibili_stato"] is stato and set(stato) == {"comuni_istat", "ospedali_ministero", "overture_scuole", "overture_anziani"}
    assert stato["comuni_istat"]["n"] == 2 and "Roma" in stato["comuni_istat"]["note"][0] and stato["overture_scuole"]["n_generiche_scartate_per_nome"] == 1


def test_con_osm_le_categorie_residue_non_includono_gli_ospedali(monkeypatch):
    import edh_open_data as O
    seen_e = {}
    monkeypatch.setattr(SS.SA, "ospedali_ufficiali", _osp({}))
    monkeypatch.setattr(O, "enrich_zones_open", _fake_enrich(seen_e), raising=False)
    SS.enrich_zones_complete(_zones(), "census", istat="058091", use_osm=True, osm_session="sess", overture_reader=lambda sql: _df(), oggi=OGGI)
    kw = seen_e["kw"]
    assert kw["use_osm"] is True and kw["osm_session"] == "sess" and "ospedale" not in kw["osm_categories"] and "scuola" in kw["osm_categories"]


def test_comuni_non_determinati_riattivano_osm_per_gli_ospedali(monkeypatch):
    import edh_open_data as O
    seen_e = {}

    def rotto(z, **k):
        raise ConnectionError("rete assente")
    monkeypatch.setattr(SS, "comuni_istat", rotto)
    monkeypatch.setattr(SS.SA, "ospedali_ufficiali", lambda *a, **k: pytest.fail("non deve essere chiamato senza codici ISTAT"))
    monkeypatch.setattr(O, "enrich_zones_open", _fake_enrich(seen_e), raising=False)
    out, stato = SS.enrich_zones_complete(_zones(), "census", use_osm=True, overture_reader=lambda sql: _df(), oggi=OGGI)
    assert stato["comuni_istat"]["stato"] == "errore" and stato["ospedali_ministero"]["stato"] == "errore"
    assert "ospedale" in seen_e["kw"]["osm_categories"] and "ospedale" not in set(seen_e["kw"]["sensitive_official"]["categoria"])


def test_elenchi_ufficiali_e_stato_senza_punti(monkeypatch, tmp_path):
    import edh_open_data as O
    seen_e = {}
    pd.DataFrame({"lat": [41.8905], "lon": [12.4905], "nome": ["SCUOLA MIM"]}).to_csv(tmp_path / "s.csv", index=False)
    pd.DataFrame({"lat": [45.0], "lon": [9.0], "nome": ["X"]}).to_csv(tmp_path / "l.csv", index=False)
    monkeypatch.setattr(SS.SA, "ospedali_ufficiali", lambda *a, **k: (None, {"stato": "vuoto", "n": 0, "note": []}))
    monkeypatch.setattr(O, "enrich_zones_open", _fake_enrich(seen_e), raising=False)
    src = [dict(nome="mim", path=str(tmp_path / "s.csv"), categoria="scuola", name_col="nome"), dict(nome="lontano", path=str(tmp_path / "l.csv"), categoria="scuola")]
    out, stato = SS.enrich_zones_complete(_zones(), "census", istat="058091", official_sources=src, overture_reader=_rotto, oggi=OGGI)
    assert stato["mim"]["stato"] == "ok" and stato["lontano"]["stato"] == "vuoto" and stato["overture"]["stato"] == "errore"
    assert list(seen_e["kw"]["sensitive_official"]["nome"]) == ["SCUOLA MIM"]
    assert out.attrs["funzioni_sensibili_stato"] is stato


def test_nessun_punto_porta_comunque_lo_stato_nelle_zone(monkeypatch):
    import edh_open_data as O
    monkeypatch.setattr(SS.SA, "ospedali_ufficiali", lambda *a, **k: (None, {"stato": "vuoto", "n": 0, "note": []}))
    seen_e = {}
    monkeypatch.setattr(O, "enrich_zones_open", _fake_enrich(seen_e), raising=False)
    out, stato = SS.enrich_zones_complete(_zones(), "census", istat="058091", overture_reader=_rotto, oggi=OGGI)
    assert "sensitive_official" not in seen_e["kw"] and out.attrs["funzioni_sensibili_stato"]["overture"]["stato"] == "errore"
