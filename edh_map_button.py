# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Pulsante "scarica PNG" per le mappe folium (screenshot eseguito dal browser con leaflet-simple-map-screenshoter).

Uso:  import edh_map_button as B;  m = B.add_screenshot_button(m, filename="rischio_futuro");  display(m)
Il pulsante compare sulla mappa (in alto a sinistra): al clic il browser scarica <filename>.png.
Richiede internet (il plugin e caricato da unpkg.com). Non e stato provato in un browser reale.
La mappa riceve lo stile di edh_maplegend (legenda in alto a sinistra su riquadro semitrasparente, livello stradale Esri al posto di OSM).
"""
from pathlib import Path

import edh_maplegend as ML

SCREENSHOTER_URL = "https://unpkg.com/leaflet-simple-map-screenshoter"


def add_screenshot_button(m, filename="mappa", position="topleft", hide_selectors=None):
    """Aggiunge alla mappa folium un pulsante che scarica uno screenshot PNG.
    Di default nasconde dall'immagine i controlli zoom e livelli; la legenda resta.
    I tile devono consentire CORS, altrimenti lo screenshot puo fallire o risultare senza sfondo: per i livelli Esri non e stato verificato."""
    import folium
    from branca.element import MacroElement, Element
    from jinja2 import Template

    ML.style_map(m)
    for child in list(m._children.values()):
        if isinstance(child, folium.TileLayer) and isinstance(getattr(child, "options", None), dict):
            child.options["crossOrigin"] = True
    m.get_root().header.add_child(Element(f'<script src="{SCREENSHOTER_URL}"></script>'))

    class _Screenshot(MacroElement):
        _template = Template("""
        {% macro script(this, kwargs) %}
        L.simpleMapScreenshoter({
            position: {{ this.position|tojson }},
            screenName: {{ this.filename|tojson }},
            cropImageByInnerWH: true,
            hideElementsWithSelectors: {{ this.hide|tojson }}
        }).addTo({{ this._parent.get_name() }});
        {% endmacro %}
        """)

        def __init__(self):
            super().__init__()
            self._name = "EdhScreenshot"
            self.position = position
            self.filename = filename
            self.hide = list(hide_selectors) if hide_selectors is not None else [".leaflet-control-zoom", ".leaflet-control-layers"]

    m.add_child(_Screenshot())
    return m


def save_map_html_button(m, path, filename=None):
    """Aggiunge il pulsante e salva la mappa come HTML interattivo."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    add_screenshot_button(m, filename=filename or p.stem)
    m.save(str(p))
    return p
