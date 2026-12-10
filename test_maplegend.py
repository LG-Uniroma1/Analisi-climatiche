# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
import numpy as np
import pytest
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

import edh_maplegend as ML


def test_fmt_value():
    assert ML.fmt_value(0) == "0.00" and ML.fmt_value(5) == "5.00" and ML.fmt_value(10) == "10.0"
    assert ML.fmt_value(632.82) == "633" and ML.fmt_value(float("nan")) == "n.d." and ML.fmt_value(None) == "n.d."
    assert ML.fmt_value(2e-5) == "2e-05"


def test_inset_colorbar_in_alto_a_sinistra_su_riquadro_semitrasparente(tmp_path):
    fig, ax = plt.subplots()
    cb = ML.add_inset_colorbar(ax, ML.scalar_mappable("YlOrRd", 0, 10), label="Temperatura media [gradi C]")
    box = [p for p in ax.patches if p.get_zorder() == 20][0]
    assert box.get_x() < 0.1 and box.get_y() + box.get_height() > 0.9
    assert box.get_alpha() == pytest.approx(0.85) and box.get_facecolor()[:3] == (1.0, 1.0, 1.0)
    assert len(ax.child_axes) == 1 and cb.ax in ax.child_axes
    fig.canvas.draw()
    assert [t.get_text() for t in cb.ax.get_xticklabels()] == ["0.00", "5.00", "10.0"]
    assert any("Temperatura" in t.get_text() for t in ax.texts)
    out = tmp_path / "m.png"
    fig.savefig(out)
    assert out.stat().st_size > 0
    plt.close(fig)


def test_etichette_con_value_range():
    fig, ax = plt.subplots()
    cb = ML.add_inset_colorbar(ax, ML.scalar_mappable("RdBu_r", 0, 1), label="dR", value_range=(-1, 1))
    fig.canvas.draw()
    assert [t.get_text() for t in cb.ax.get_xticklabels()] == ["-1.00", "0.00", "1.00"]
    plt.close(fig)


def _folium_map():
    folium = pytest.importorskip("folium")
    from branca.colormap import LinearColormap
    m = folium.Map(location=[41.9, 12.5], zoom_start=9, tiles=None)
    folium.TileLayer("OpenStreetMap", name="Stradale (OSM)").add_to(m)
    folium.TileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}", attr="Esri", name="Satellite").add_to(m)
    LinearColormap(["#ffffcc", "#800026"], vmin=0, vmax=10, caption="Valore test").add_to(m)
    folium.LayerControl().add_to(m)
    return m


def test_style_map_senza_osm_con_legenda_in_alto_a_sinistra():
    m = ML.style_map(_folium_map())
    html = m.get_root().render()
    assert "tile.openstreetmap.org" not in html
    assert "World_Street_Map" in html and "Satellite" in html
    assert "rgba(255,255,255,0.85)" in html and "topleft" in html and "Valore test" in html
    assert "color_map" not in html, "la legenda branca in alto a destra deve essere rimossa"
    assert html.index("World_Street_Map") < html.index("L.control.layers"), "il controllo dei livelli deve seguire i livelli"


def test_style_map_idempotente():
    m = ML.style_map(_folium_map())
    n = len(m._children)
    ML.style_map(m)
    assert len(m._children) == n


def test_make_map_reale_ha_stile():
    pytest.importorskip("folium")
    import xarray as xr
    import edh_climate as E
    da = xr.DataArray(np.arange(6.0).reshape(2, 3), coords={"latitude": [41.8, 41.85], "longitude": [12.4, 12.45, 12.5]}, dims=("latitude", "longitude"))
    html = E.make_map(da, title="t").get_root().render()
    assert "tile.openstreetmap.org" not in html and "rgba(255,255,255,0.85)" in html
