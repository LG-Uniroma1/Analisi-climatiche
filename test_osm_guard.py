# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""edh_osm_guard: area massima, margine ridotto e cache delle richieste a Overpass. Funzione finta al posto di edh_open_data.osm_fetch: nessuna rete."""
import json
import sys
import types
import warnings
from datetime import datetime, timedelta, timezone

import geopandas as gpd
import pytest
from shapely.geometry import Point, box

import edh_osm_guard as OG


def _zones(*boxes):
    return gpd.GeoDataFrame({"zone_id": [f"z{i}" for i in range(len(boxes))]}, geometry=[box(*b) for b in boxes], crs=4326)


def _fake(calls):
    def orig(zones, categories=None, margin_km=None, **kw):
        calls.append(dict(margin=margin_km, categories=categories, kw=kw))
        g = gpd.GeoDataFrame({"categoria": ["scuola", "ospedale"], "osm_id": ["node/1", "way/2"], "nome": ["S", None]}, geometry=[Point(12.49, 41.89), Point(12.5, 41.9)], crs=4326)
        g.attrs.update(osm_base="2026-11-29T10:00:00Z", scaricato_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"), fonte="OpenStreetMap contributors (ODbL), via Overpass API")
        return g
    return orig


ZONA = (12.48, 41.88, 12.50, 41.90)


def test_margine_di_ricerca_unico_di_default_e_argomenti_passati_all_originale():
    calls = []
    g = OG.make_guarded(_fake(calls))
    g(_zones(ZONA), urls=("u",), retries=2, session="s")
    assert calls[0]["margin"] is None and not hasattr(OG, "MARGIN_DEG") and calls[0]["kw"] == {"urls": ("u",), "retries": 2, "session": "s"}
    g(_zones(ZONA), margin_km=2.0)
    assert calls[1]["margin"] == 2.0


def test_rettangolo_grande_non_e_piu_rifiutato_ma_diviso_in_tessere():
    calls = []
    g = OG.make_guarded(_fake(calls), sleep=lambda s: None)
    with pytest.warns(UserWarning):         # tessera non ottenuta o zone sparse: comunque nessuna eccezione
        out = g(_zones((12.0, 41.4, 12.8, 42.2)))
    assert len(calls) > 1 and out.attrs["tessere"]["suddivisa"] and all(c["margin"] == 0.0 for c in calls)
    calls.clear()
    OG.make_guarded(_fake(calls), max_area_km2=20000)(_zones((12.0, 41.4, 12.8, 42.2)))
    assert len(calls) == 1          # con un limite alto resta una sola richiesta


def test_avviso_con_zone_sparse():
    calls = []
    g = OG.make_guarded(_fake(calls))
    with pytest.warns(UserWarning, match="volte l'area delle zone"):
        g(_zones((12.0, 41.4, 12.01, 41.41), (12.2, 41.6, 12.21, 41.61)))
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        g(_zones(ZONA))


def test_cache_evita_la_seconda_richiesta_e_rispetta_area_e_scadenza(tmp_path):
    calls = []
    g = OG.make_guarded(_fake(calls), cache_dir=tmp_path)
    a = g(_zones(ZONA))
    b = g(_zones(ZONA))
    assert len(calls) == 1 and len(b) == 2 and b.attrs["da_cache"] is True and b.attrs["osm_base"] == a.attrs["osm_base"]
    assert sorted(b["categoria"]) == ["ospedale", "scuola"] and b.crs.to_epsg() == 4326 and abs(b.geometry.iloc[0].x - 12.49) < 1e-9
    g(_zones((12.0, 41.4, 12.02, 41.42)))
    assert len(calls) == 2, "un rettangolo diverso e una nuova richiesta"
    import edh_margini as MG
    f = tmp_path / "osm" / f"overpass_{OG._key(MG.bbox_swne(_zones(ZONA)), None)}.json"
    assert f.exists()
    d = json.loads(f.read_text(encoding="utf-8"))
    d["scaricato_utc"] = (datetime.now(timezone.utc) - timedelta(days=60)).isoformat(timespec="seconds")
    f.write_text(json.dumps(d), encoding="utf-8")
    g(_zones(ZONA))
    assert len(calls) == 3, "cache scaduta: nuova richiesta"


def test_nome_mancante_salvato_come_null_non_NaN(tmp_path):
    """pandas 3: il nome mancante e nan; il file di cache deve restare JSON valido (null) e rileggersi come valore mancante."""
    calls = []
    g = OG.make_guarded(_fake(calls), cache_dir=tmp_path)
    a = g(_zones(ZONA))
    assert a["nome"].isna().sum() == 1
    testo = next((tmp_path / "osm").glob("overpass_*.json")).read_text(encoding="utf-8")
    assert "NaN" not in testo and json.loads(testo, parse_constant=lambda c: (_ for _ in ()).throw(ValueError(c)))["rows"][1]["nome"] is None
    b = g(_zones(ZONA))
    assert len(calls) == 1 and b.attrs["da_cache"] is True and b["nome"].isna().sum() == 1 and b["nome"].iloc[0] == "S"


def test_risposta_vuota_in_cache_e_file_corrotto(tmp_path):
    calls = []

    def vuota(zones, categories=None, margin_km=None, **kw):
        calls.append(1)
        g = gpd.GeoDataFrame({"categoria": [], "osm_id": [], "nome": []}, geometry=[], crs=4326)
        g.attrs["scaricato_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        return g

    g = OG.make_guarded(vuota, cache_dir=tmp_path)
    g(_zones(ZONA))
    again = g(_zones(ZONA))
    assert len(calls) == 1 and len(again) == 0
    next((tmp_path / "osm").glob("overpass_*.json")).write_text("{non json", encoding="utf-8")
    g(_zones(ZONA))
    assert len(calls) == 2, "file di cache illeggibile: si rifa la richiesta"


def test_apply_sostituisce_e_ripristina_osm_fetch(monkeypatch, tmp_path):
    calls = []
    fake_mod = types.ModuleType("edh_open_data")
    fake_mod.osm_fetch = _fake(calls)
    fake_mod.SENSITIVE_TAGS = {"scuola": [("amenity", "school")]}
    monkeypatch.setitem(sys.modules, "edh_open_data", fake_mod)
    original = fake_mod.osm_fetch
    OG.apply(cache_dir=tmp_path)
    assert fake_mod.osm_fetch is not original
    fake_mod.osm_fetch(_zones(ZONA))
    fake_mod.osm_fetch(_zones(ZONA))
    assert len(calls) == 1
    OG.apply(cache_dir=tmp_path)
    fake_mod.osm_fetch(_zones(ZONA))
    assert len(calls) == 1, "dopo una seconda apply() la cache vale ancora"
    OG.restore()
    assert fake_mod.osm_fetch is original
