# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Sfondi Esri del selettore d'area (nessun tile OpenStreetMap). Senza ipyleaflet i test sulla mappa sono saltati."""
import pytest

import edh_aoi as A


def test_sfondi_esri_stradale_e_satellitare():
    s = A.basemap_specs("stradale")
    assert [x["chiave"] for x in s] == ["stradale", "satellite"] and [x["attivo"] for x in s] == [True, False]
    assert all("server.arcgisonline.com" in x["url"] and "openstreetmap" not in x["url"].lower() for x in s)
    assert "World_Street_Map" in s[0]["url"] and "World_Imagery" in s[1]["url"]
    assert [x["attivo"] for x in A.basemap_specs("satellite")] == [False, True]


def test_sfondo_non_valido():
    with pytest.raises(ValueError, match="basemap"):
        A.basemap_specs("osm")
    with pytest.raises(ValueError, match="basemap"):
        A.AoiPicker(basemap="mapnik")


def test_picker_costruisce_la_mappa_con_esri():
    pytest.importorskip("ipyleaflet")
    pytest.importorskip("ipywidgets")
    p = A.AoiPicker(center=(41.89, 12.49), basemap="satellite")
    w = p.show()
    urls = [getattr(layer, "url", "") for layer in p._map.layers]
    assert any("World_Imagery" in u for u in urls) and not any("openstreetmap" in u.lower() for u in urls)
    p._selector.value = "stradale"
    urls = [getattr(layer, "url", "") for layer in p._map.layers]
    assert any("World_Street_Map" in u for u in urls) and not any("World_Imagery" in u for u in urls)
    assert w.children[1] is p._map
