# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
import pytest

folium = pytest.importorskip("folium")
import edh_map_button as B


def _map():
    m = folium.Map(location=[41.9, 12.5], zoom_start=10, tiles=None)
    folium.TileLayer("OpenStreetMap", name="osm").add_to(m)
    return m


def test_html_contiene_plugin_e_pulsante(tmp_path):
    p = B.save_map_html_button(_map(), tmp_path / "rischio_futuro.html")
    html = p.read_text(encoding="utf-8")
    assert "leaflet-simple-map-screenshoter" in html
    assert "simpleMapScreenshoter" in html
    assert '"rischio_futuro"' in html
    assert "crossOrigin" in html


def test_nome_file_e_selettori_personalizzati(tmp_path):
    m = B.add_screenshot_button(_map(), filename="x", position="topright", hide_selectors=[".legend"])
    p = tmp_path / "m.html"
    m.save(str(p))
    html = p.read_text(encoding="utf-8")
    assert '"topright"' in html and '[".legend"]' in html.replace(" ", "").replace("\n", "")
