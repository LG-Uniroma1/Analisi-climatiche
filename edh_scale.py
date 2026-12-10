# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Scala dei colori sempre visibile nelle mappe statiche (PNG): su riquadro bianco semitrasparente, in alto a sinistra, collegata ai dati mostrati.

edh_export.static_map aggiunge gia la scala con edh_maplegend.add_inset_colorbar (zorder 20-22). Due cause possibili di scala assente nei PNG con sfondo satellitare: (1) il modulo caricato in Colab e una versione
precedente alla scala (dopo un git pull serve riavviare l'ambiente, i moduli gia importati non si aggiornano); (2) un livello disegnato sopra la scala (immagine di sfondo con zorder alto).
ensure_scale(fig), chiamata prima di salvare o mostrare ogni figura (apply() la installa su print_figure), fa questo per ogni asse: se c'e gia una scala la porta sopra a tutti i livelli della mappa;
se non c'e e l'asse e l'unico della figura con celle o poligoni colorati da un valore (per esempio GeoDataFrame.plot(column=...)), ne aggiunge una con la stessa tavolozza e gli stessi minimo e massimo dei dati,
titolo dell'asse come etichetta, minimo, valore centrale e massimo. Non tocca le figure con piu assi (hanno gia una barra dei colori), le immagini RGB di sfondo e le figure marcate da edh_plain come CMCC.
Non provato con contextily e tessere Esri reali: provato con uno sfondo simulato.
"""
from matplotlib.backend_bases import FigureCanvasBase
from matplotlib.collections import Collection
from matplotlib.patches import FancyBboxPatch
import numpy as np

_ORIG = {}
LEGEND_Z = (20, 22)


def _legend_parts(ax):
    return list(ax.child_axes) + [p for p in ax.patches if isinstance(p, FancyBboxPatch)] + [t for t in ax.texts if t.get_zorder() == LEGEND_Z[1]]


def _top_zorder(ax, skip):
    arts = list(ax.images) + list(ax.collections) + list(ax.lines) + [p for p in ax.patches if p not in skip] + [t for t in ax.texts if t not in skip]
    return max((a.get_zorder() for a in arts), default=0)


def _colored_collection(ax):
    for c in ax.collections:
        if isinstance(c, Collection) and c.get_array() is not None and np.ma.count(c.get_array()) > 0 and getattr(c, "norm", None) is not None:
            c.autoscale_None()
            if c.norm.vmin is not None and c.norm.vmax is not None and np.isfinite(c.norm.vmin) and np.isfinite(c.norm.vmax):
                return c
    return None


def ensure_scale(fig):
    """Garantisce una scala dei colori visibile per ogni mappa colorata della figura. Ritorna {'aggiunte': n, 'sollevate': n}."""
    import edh_maplegend as ML
    n_add = n_up = 0
    if getattr(fig, "_plain_skip", False):
        return {"aggiunte": 0, "sollevate": 0}
    for ax in list(fig.axes):
        parts = _legend_parts(ax)
        if parts:
            top = _top_zorder(ax, parts)
            low = [a for a in parts if a.get_zorder() <= top]
            if low:
                for a in parts:
                    a.set_zorder(top + 1 + (a.get_zorder() - LEGEND_Z[0]) * 0.01 if a.get_zorder() >= LEGEND_Z[0] else top + 1)
                n_up += 1
        elif len(fig.axes) == 1:
            c = _colored_collection(ax)
            if c is not None:
                ML.add_inset_colorbar(ax, c, label=ax.get_title() or ax.get_ylabel() or "")
                n_add += 1
    return {"aggiunte": n_add, "sollevate": n_up}


def apply():
    """Installa ensure_scale su print_figure (richiamabile piu volte). Ritorna True se installata ora."""
    if "print_figure" in _ORIG:
        return False
    _ORIG["print_figure"] = FigureCanvasBase.print_figure
    pf = _ORIG["print_figure"]

    def _pf(self, *a, **k):
        try:
            ensure_scale(self.figure)
        except Exception:
            pass
        return pf(self, *a, **k)

    FigureCanvasBase.print_figure = _pf
    return True


def restore():
    if "print_figure" in _ORIG:
        FigureCanvasBase.print_figure = _ORIG.pop("print_figure")
    return True
