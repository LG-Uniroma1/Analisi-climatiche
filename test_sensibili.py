# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Test di edh_sensibili con Overture sintetico e un elenco del Ministero simulato (monkeypatch): nessuna rete."""
import datetime as dt

import geopandas as gpd
import pandas as pd
from shapely.geometry import box, Point

import edh_sensibili as SS

OGGI = dt.date(2026, 11, 29)
LON, LAT = 12.49, 41.89
GEN = ["education", "place_of_learning", "school"]


def _zones():
    return gpd.GeoDataFrame({"zone_id": ["A"]}, geometry=[box(LON - 0.005, LAT - 0.005, LON + 0.005, LAT + 0.005)], crs=4326)


def _r(i, nome, prim, ger, dx=0.0, dy=0.0):
    return dict(id=str(i), nome=nome, basic_category=prim, cat_primaria=prim, gerarchia=ger, confidence=0.9, operating_status="open", dataset="meta", lon=LON + dx, lat=LAT + dy)


def _df():
    return pd.DataFrame([
        _r(1, "Scuola Primaria Rossi", "elementary_school", GEN + ["elementary_school"]),
        _r(2, "I.C. Falcone e Borsellino", "school", GEN, dx=0.001),
        _r(3, "Glass of Rome", "school", GEN, dx=0.002),
        _r(4, "Ospedale Alfa", "hospital", ["health_care", "hospital"], dy=0.001),
        _r(5, "Studio Medico Bianchi", "hospital", ["health_care", "hospital"], dx=-0.001),
        _r(6, "Casa Serena", "retirement_home", ["health_care", "retirement_home"], dy=-0.001),
    ])


def _fake(stato="ok", seen=None):
    def f(istat, zones=None, overture=None, **kw):
        if seen is not None:
            seen.update(istat=istat, overture=overture, zones=zones, kw=kw)
        if stato == "errore":
            return None, {"stato": "errore", "note": ["file assente"]}
        g = gpd.GeoDataFrame({"categoria": ["ospedale"], "nome": ["OSPEDALE ALFA"], "fonte_dato": ["Ministero della Salute + Overture Maps (posizione)"]},
                             geometry=[Point(LON, LAT + 0.001)], crs=4326)
        return g, {"stato": "ok", "n": 1, "note": []}
    return f


def test_ospedali_solo_dal_ministero_e_stato_per_fonte(monkeypatch):
    seen = {}
    monkeypatch.setattr(SS.SA, "ospedali_ufficiali", _fake(seen=seen))
    out, stato, osm = SS.funzioni_sensibili(_zones(), "058091", overture_reader=lambda sql: _df(), ospedali_kwargs={"user_agent": "x"}, oggi=OGGI)
    assert seen["istat"] == "058091" and seen["overture"] is not None and seen["kw"]["user_agent"] == "x"
    assert out["categoria"].value_counts().to_dict() == {"scuola": 2, "ospedale": 1, "struttura_anziani": 1}
    assert list(out.loc[out["categoria"] == "ospedale", "nome"]) == ["OSPEDALE ALFA"] and "Studio Medico Bianchi" not in set(out["nome"])
    assert "Glass of Rome" not in set(out["nome"]) and "I.C. Falcone e Borsellino" in set(out["nome"])
    assert set(stato) == {"ospedali_ministero", "overture_scuole", "overture_anziani"} and out.attrs["stato_fonti"] is stato
    assert stato["overture_scuole"]["n"] == 2 and stato["overture_scuole"]["n_generiche_scartate_per_nome"] == 1 and stato["overture_anziani"]["n"] == 1
    assert "ospedale" not in osm and {"scuola", "struttura_anziani"} <= set(osm)


def test_ministero_in_errore_riattiva_osm_per_gli_ospedali(monkeypatch):
    monkeypatch.setattr(SS.SA, "ospedali_ufficiali", _fake("errore"))
    out, stato, osm = SS.funzioni_sensibili(_zones(), "058091", overture_reader=lambda sql: _df(), oggi=OGGI)
    assert "ospedale" in osm and stato["ospedali_ministero"]["stato"] == "errore" and any("OpenStreetMap" in n for n in stato["ospedali_ministero"]["note"])
    assert "ospedale" not in set(out["categoria"])


def test_scuole_ufficiali_precedono_overture(monkeypatch):
    monkeypatch.setattr(SS.SA, "ospedali_ufficiali", _fake())
    ufficiali = gpd.GeoDataFrame({"categoria": ["scuola"], "nome": ["SCUOLA ROSSI MIM"], "fonte_dato": ["MIM"]}, geometry=[Point(LON + 0.0001, LAT)], crs=4326)
    ufficiali.attrs["stato_fonti"] = {"mim": {"stato": "ok", "n": 1}}
    out, stato, _ = SS.funzioni_sensibili(_zones(), "058091", overture_reader=lambda sql: _df(), extra_official=ufficiali, oggi=OGGI)
    assert sorted(out.loc[out["categoria"] == "scuola", "nome"]) == ["I.C. Falcone e Borsellino", "SCUOLA ROSSI MIM"]
    assert stato["mim"]["stato"] == "ok" and stato["overture_scuole"]["n"] == 1 and any("entro 50 m" in n for n in stato["overture_scuole"]["note"])


def test_overture_in_errore_non_blocca_il_ministero(monkeypatch):
    monkeypatch.setattr(SS.SA, "ospedali_ufficiali", _fake())

    def rotto(sql):
        raise ConnectionError("rete assente")
    out, stato, osm = SS.funzioni_sensibili(_zones(), "058091", overture_reader=rotto, oggi=OGGI)
    assert list(out["categoria"]) == ["ospedale"] and stato["overture"]["stato"] == "errore" and "ospedale" not in osm


def test_nessun_dato_restituisce_none(monkeypatch):
    monkeypatch.setattr(SS.SA, "ospedali_ufficiali", lambda istat, **k: (None, {"stato": "vuoto", "note": []}))

    def rotto(sql):
        raise ConnectionError("rete assente")
    out, stato, osm = SS.funzioni_sensibili(_zones(), "058091", overture_reader=rotto, oggi=OGGI)
    assert out is None and stato["ospedali_ministero"]["stato"] == "vuoto" and stato["overture"]["stato"] == "errore"
