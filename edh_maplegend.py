# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Scala di colore (legenda) in alto a sinistra su riquadro bianco semitrasparente, per mappe matplotlib e folium, e basemap senza OSM.

- matplotlib: add_inset_colorbar(ax, scalar_mappable(cmap, vmin, vmax), label) disegna nel riquadro la barra di colore con minimo, valore centrale e massimo.
- folium: style_map(m) sostituisce la legenda in alto a destra di branca con una in alto a sinistra su riquadro semitrasparente e sostituisce il livello
  OpenStreetMap con Esri World Street Map. Motivo: le mappe folium mostrate nel notebook o salvate come HTML locale non inviano l'intestazione Referer richiesta
  dalla tile usage policy di OpenStreetMap, quindi i server OSM restituiscono la tessera 'Access blocked'. install() applica style_map a edh_climate.make_map e make_risk_map.
Limiti: la parte folium non e stata provata in un browser reale; World_Street_Map di Esri e un servizio 'legacy' (puo essere ritirato); nessuna chiave API.
"""
import functools
import html as _html
import textwrap
import warnings

import numpy as np
from matplotlib.cm import ScalarMappable
from matplotlib.colors import Normalize
from matplotlib.patches import FancyBboxPatch

ESRI_STREET = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}"
ESRI_STREET_ATTR = "Tiles &copy; Esri &mdash; Esri, HERE, Garmin, USGS, &copy; OpenStreetMap contributors, and the GIS User Community"
STREET_NAME = "Stradale (Esri World Street Map)"
BOX_RGBA = "rgba(255,255,255,0.85)"


def fmt_value(x):
    """Numero compatto per le etichette della scala."""
    if x is None or not np.isfinite(x):
        return "n.d."
    a = abs(float(x))
    if a != 0 and (a >= 1e5 or a < 1e-3):
        return f"{x:.3g}"
    if a >= 100:
        return f"{x:.0f}"
    if a >= 10:
        return f"{x:.1f}"
    return f"{x:.2f}"


def scalar_mappable(cmap, vmin, vmax):
    sm = ScalarMappable(norm=Normalize(vmin=float(vmin), vmax=float(vmax)), cmap=cmap)
    sm.set_array([])
    return sm


def add_inset_colorbar(ax, mappable, label="", value_range=None, x=0.02, y=0.98, width=0.42, height=0.20, alpha=0.85, fontsize=7):
    """Barra di colore orizzontale nell'angolo in alto a sinistra dell'asse, su riquadro bianco semitrasparente.
    value_range=(a, b): etichette mostrate come valori a..b invece di vmin..vmax della scala (es. dR salvato come (dR+1)/2: (-1, 1))."""
    vmin, vmax = float(mappable.norm.vmin), float(mappable.norm.vmax)
    x0, y0 = x, y - height
    ax.add_patch(FancyBboxPatch((x0, y0), width, height, boxstyle="round,pad=0,rounding_size=0.012", transform=ax.transAxes,
                                facecolor="white", edgecolor="0.55", linewidth=0.6, alpha=alpha, zorder=20, clip_on=False))
    lines = textwrap.wrap(str(label), 36)[:3] if label else []
    if lines:
        ax.text(x0 + 0.03 * width, y - 0.02, "\n".join(lines), transform=ax.transAxes, ha="left", va="top", fontsize=fontsize, zorder=22, linespacing=1.1)
    cax = ax.inset_axes([x0 + 0.10 * width, y0 + 0.30 * height, 0.80 * width, 0.22 * height], zorder=22)
    cb = ax.figure.colorbar(mappable, cax=cax, orientation="horizontal")
    ticks = [vmin, (vmin + vmax) / 2, vmax]
    if value_range is not None:
        a, b = value_range
        labels = [fmt_value(a + (t - vmin) / (vmax - vmin) * (b - a)) for t in ticks]
    else:
        labels = [fmt_value(t) for t in ticks]
    cb.set_ticks(ticks)
    cb.set_ticklabels(labels)
    cb.ax.tick_params(labelsize=fontsize - 0.5, length=2, pad=1)
    cb.outline.set_linewidth(0.4)
    return cb


def _legend_html(colors, vmin, vmax, caption):
    mid = (vmin + vmax) / 2
    return (f'<div style="font-weight:bold;margin-bottom:4px">{_html.escape(str(caption))}</div>'
            f'<div style="height:12px;background:linear-gradient(to right,{",".join(colors)});border:1px solid #888"></div>'
            f'<div style="display:flex;justify-content:space-between;margin-top:2px"><span>{fmt_value(vmin)}</span><span>{fmt_value(mid)}</span><span>{fmt_value(vmax)}</span></div>')


def add_folium_legend(m, colors, vmin, vmax, caption="", position="topleft"):
    """Legenda Leaflet (gradiente con minimo, centro e massimo) su riquadro bianco semitrasparente."""
    from branca.element import MacroElement
    from jinja2 import Template
    body = _legend_html(colors, vmin, vmax, caption)
    pos = position

    class _Legend(MacroElement):
        _template = Template("""
        {% macro script(this, kwargs) %}
        var legend_{{ this.get_name() }} = L.control({position: {{ this.position|tojson }}});
        legend_{{ this.get_name() }}.onAdd = function () {
            var div = L.DomUtil.create('div', 'edh-legend');
            div.style.cssText = {{ this.css|tojson }};
            div.innerHTML = {{ this.body|tojson }};
            return div;
        };
        legend_{{ this.get_name() }}.addTo({{ this._parent.get_name() }});
        {% endmacro %}
        """)

        def __init__(self):
            super().__init__()
            self._name = "EdhLegend"
            self.position = pos
            self.body = body
            self.css = f"background:{BOX_RGBA};padding:6px 9px;border-radius:4px;box-shadow:0 0 5px rgba(0,0,0,.35);font:12px Arial,sans-serif;min-width:170px;max-width:260px"

    leg = _Legend()
    m.add_child(leg)
    return leg


def style_map(m, caption=None):
    """Applica a una mappa folium: livello OSM -> Esri World Street Map (stradale predefinito), legende branca -> legenda in alto a sinistra,
    controllo dei livelli per ultimo (deve seguire i livelli che elenca). Idempotente; in caso di errore avvisa e restituisce la mappa."""
    try:
        import folium
        from branca.colormap import ColorMap
    except ImportError:
        return m
    try:
        street = None
        for t in [c for c in m._children.values() if isinstance(c, folium.TileLayer)]:
            if "openstreetmap.org" in str(getattr(t, "tiles", "")).lower() or "tile.osm.org" in str(getattr(t, "tiles", "")).lower():
                t.tiles = ESRI_STREET
                if isinstance(getattr(t, "options", None), dict):
                    t.options["attribution"] = ESRI_STREET_ATTR
                for attr in ("layer_name", "tile_name"):
                    if hasattr(t, attr):
                        setattr(t, attr, STREET_NAME)
            if "World_Street_Map" in str(getattr(t, "tiles", "")):
                street = t
        if street is None:
            street = folium.TileLayer(ESRI_STREET, attr=ESRI_STREET_ATTR, name=STREET_NAME)
            street.add_to(m)
        for t in [c for c in m._children.values() if isinstance(c, folium.TileLayer)]:
            if hasattr(t, "show") and not getattr(t, "overlay", False):
                t.show = t is street
        for k, cm in [(k, c) for k, c in m._children.items() if isinstance(c, ColorMap)]:
            del m._children[k]
            colors = [cm.rgb_hex_str(v) for v in np.linspace(cm.vmin, cm.vmax, 9)]
            add_folium_legend(m, colors, cm.vmin, cm.vmax, caption or getattr(cm, "caption", ""))
        import edh_scala_grafica as SG
        SG.scala_folium(m)                     # scala metrica (imperial false) in basso a sinistra, come le altre pagine Leaflet
        for k, c in [(k, c) for k, c in m._children.items() if isinstance(c, folium.LayerControl)]:
            del m._children[k]
            m._children[k] = c
    except Exception as ex:
        warnings.warn(f"style_map: stile della mappa non applicato ({type(ex).__name__}: {ex})")
    return m


def install():
    """Applica style_map a edh_climate.make_map e make_risk_map (una sola volta)."""
    import edh_climate as E
    for name in ("make_map", "make_risk_map"):
        f = getattr(E, name, None)
        if f is None or getattr(f, "_edh_styled", False):
            continue

        def wrap(f=f):
            @functools.wraps(f)
            def g(*a, **k):
                return style_map(f(*a, **k))
            g._edh_styled = True
            return g
        setattr(E, name, wrap())


try:
    install()
except ImportError:
    pass
