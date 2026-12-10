# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Barra di scala grafica (in metri o chilometri, etichetta in italiano) e indicatore del nord per le mappe statiche, controllo della scala nelle mappe interattive.

Mappe statiche (matplotlib, PNG del report):
- aggiungi(ax, crs=4326) disegna in un angolo della mappa, su un riquadro chiaro semitrasparente, una barra a due tratti (nero e bianco) con la lunghezza
  sopra («500 m», «2 km») e la freccia del nord; la lunghezza e un numero tondo 1-2-5 x 10^n vicino a FRAZIONE (1/5) della larghezza della mappa;
- il calcolo e esplicito e in metri lungo il parallelo della barra, sull'ellissoide WGS84: in EPSG:4326 un grado di longitudine vale
  a cos(lat) / sqrt(1 - e^2 sin^2 lat) * pi/180 m; in EPSG:3857 (Web Mercator) le coordinate x sono R * longitudine, quindi lo stesso tratto e
  moltiplicato per R / (N cos(lat)) (la correzione per cos(lat)); negli altri sistemi proiettati (per esempio UTM) gli estremi passano per pyproj;
- l'angolo e il primo (in basso a sinistra, in basso a destra, in alto a sinistra, in alto a destra) dove il riquadro non tocca testi (etichette delle zone,
  attribuzione, titoli), altri assi (legende, scale dei colori nella mappa) e dove copre meno zone disegnate; la legenda e l'attribuzione delle figure
  del report stanno fuori dalla mappa (edh_figure), quindi non si toccano mai;
- informazioni(fig) restituisce, per ogni barra, lunghezza, etichetta, estremi in longitudine e latitudine (per il confronto con la distanza geodetica)
  e i riquadri a schermo; controlla(fig) le eventuali sovrapposizioni. edh_figure.Impaginazione.chiudi la aggiunge a ogni pannello di mappa e
  edh_figure.salva la scrive nei metadati del PNG (chiave «scala_grafica»).
Mappe interattive (Leaflet):
- JS_SCALA: L.control.scale metrico (imperial false), in basso a sinistra in tutte le pagine (POSIZIONE_LEAFLET); scala_folium(m) lo mette in una mappa
  folium al posto del controllo predefinito di folium (che mostra anche le miglia); scala_ipyleaflet(m) per AoiPicker.
Provato in sandbox (matplotlib Agg, folium 1.0 renderizzato in HTML, pagina aperta con Chromium); non provato in Colab ne con ipyleaflet installato.
"""
import math

import numpy as np

FRAZIONE = 0.2
PASSI = (1, 2, 5)
ANGOLI = ("basso_sinistra", "basso_destra", "alto_sinistra", "alto_destra")
POSIZIONE_LEAFLET = "bottomleft"
MAX_LARGHEZZA_PX = 160
JS_SCALA = f"L.control.scale({{metric: true, imperial: false, position: '{POSIZIONE_LEAFLET}', maxWidth: {MAX_LARGHEZZA_PX}}})"
WGS84_A = 6378137.0
WGS84_F = 1 / 298.257223563
WGS84_E2 = WGS84_F * (2 - WGS84_F)
FONT_PT = 8.0
Z = 40                      # sopra sfondo, celle, zone ed etichette delle zone
FONDO = dict(facecolor="white", alpha=0.80, edgecolor="#666666", linewidth=0.5)


# ---------------------------------------------------------------- calcolo in metri
def lunghezza_tonda(larghezza_m, frazione=FRAZIONE):
    """Numero tondo 1, 2 o 5 x 10^n (in metri) piu vicino, in scala logaritmica, a frazione x larghezza_m."""
    t = float(larghezza_m) * frazione
    if not np.isfinite(t) or t <= 0:
        raise ValueError("lunghezza_tonda: larghezza non valida")
    n = math.floor(math.log10(t))
    cand = [p * 10 ** k for k in (n - 1, n, n + 1) for p in PASSI]
    return float(min(cand, key=lambda c: abs(math.log10(c / t))))


def etichetta(lunghezza_m):
    """«500 m», «1 km», «20 km», «0,5 m»: metri sotto il chilometro, virgola decimale."""
    L = float(lunghezza_m)
    s = f"{L:g} m" if L < 1000 else f"{L / 1000:g} km"
    return s.replace(".", ",")


def metri_grado_longitudine(lat):
    """Metri di un grado di longitudine lungo il parallelo lat (ellissoide WGS84)."""
    p = math.radians(float(lat))
    return WGS84_A * math.cos(p) / math.sqrt(1 - WGS84_E2 * math.sin(p) ** 2) * math.pi / 180.0


def distanza_geodetica(lon0, lon1, lat):
    """Distanza geodetica (m) tra (lon0, lat) e (lon1, lat): pyproj.Geod se disponibile, altrimenti lunghezza dell'arco di parallelo."""
    try:
        from pyproj import Geod
        return float(Geod(ellps="WGS84").inv(lon0, lat, lon1, lat)[2])
    except Exception:
        return abs(lon1 - lon0) * metri_grado_longitudine(lat)


def _epsg(crs):
    if crs is None:
        return 4326
    if isinstance(crs, int):
        return crs
    try:
        from pyproj import CRS
        e = CRS.from_user_input(crs).to_epsg()
        return int(e) if e else crs
    except Exception:
        s = str(crs).upper().replace("EPSG:", "")
        return int(s) if s.isdigit() else crs


def a_lonlat(x, y, crs):
    """(lon, lat) di un punto nelle coordinate dell'asse."""
    e = _epsg(crs)
    if e == 4326:
        return float(x), float(y)
    if e == 3857:
        return math.degrees(x / WGS84_A), math.degrees(math.atan(math.sinh(y / WGS84_A)))
    from pyproj import Transformer
    return tuple(float(v) for v in Transformer.from_crs(crs, 4326, always_xy=True).transform(x, y))


def x_dopo(x0, y0, lunghezza_m, crs=4326):
    """Ascissa (coordinate dell'asse) a lunghezza_m metri a est di (x0, y0) lungo il parallelo."""
    e = _epsg(crs)
    lon, lat = a_lonlat(x0, y0, crs)
    dlon = lunghezza_m / metri_grado_longitudine(lat)
    if e == 4326:
        return x0 + dlon
    if e == 3857:              # x = R * lambda: il tratto in metri del parallelo vale (N cos lat) * dlambda -> dx = L * R / (N cos lat)
        return x0 + math.radians(dlon) * WGS84_A
    from pyproj import Transformer
    return float(Transformer.from_crs(4326, crs, always_xy=True).transform(lon + dlon, lat)[0])


def larghezza_m(ax, y, crs=4326):
    """Larghezza della mappa in metri lungo il parallelo y (coordinate dell'asse)."""
    x0, x1 = sorted(ax.get_xlim())
    lo0, la = a_lonlat(x0, y, crs)
    lo1, _ = a_lonlat(x1, y, crs)
    return abs(lo1 - lo0) * metri_grado_longitudine(la)


# ---------------------------------------------------------------- disegno
def _bb_artisti(fig, ren, esclusi):
    """Riquadri a schermo (px) dei testi visibili della figura da non coprire (esclusi quelli della barra stessa)."""
    import edh_figure as F
    out = []
    for t, _ in F.testi(fig)[0]:
        if t not in esclusi and not getattr(t, "_edh_scala_grafica", False):
            b = t.get_window_extent(ren)
            out.append((b.x0, b.y0, b.x1, b.y1))
    return out


def _sovrapposizione(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return max(w, 0) * max(h, 0)


def _riquadri_zone(ax, ren):
    """Riquadri a schermo dei poligoni e punti disegnati (collezioni con percorsi), esclusi quelli grandi quanto la mappa (celle a tappeto, sfondo)."""
    axb = ax.get_window_extent(ren)
    area_ax = axb.width * axb.height
    out = []
    for c in ax.collections:
        if not c.get_visible():
            continue
        try:
            tr = c.get_transform()
            paths = c.get_paths()
            if len(paths) > 3000:
                continue
            off = c.get_offsets() if len(c.get_offsets()) else None
            if off is not None and len(paths) == 1 and len(off) > 1:          # punti (scatter): un riquadro per punto
                pts = c.get_offset_transform().transform(off)
                r = 6.0
                out += [(x - r, y - r, x + r, y + r) for x, y in pts]
                continue
            for p in paths:
                e = p.get_extents(tr)
                if e.width * e.height < 0.5 * area_ax:
                    out.append((e.x0, e.y0, e.x1, e.y1))
        except Exception:
            continue
    return out


def aggiungi(ax, crs=4326, nord=True, frazione=FRAZIONE, fontsize=FONT_PT, angoli=ANGOLI):
    """Barra di scala (e nord) nell'angolo libero della mappa. Ritorna il dizionario delle informazioni (anche in ax._edh_scala_grafica)."""
    from matplotlib.patches import FancyArrow, Rectangle
    from matplotlib.transforms import blended_transform_factory
    vecchi = getattr(ax, "_edh_scala_artisti", [])
    for a in vecchi:
        try:
            a.remove()
        except Exception:
            pass
    fig = ax.figure
    fig.canvas.draw()
    ren = fig.canvas.get_renderer()
    axb = ax.get_window_extent(ren)
    px_pt = fig.dpi / 72.0
    pad, gap, spessore = 3.0 * px_pt, 2.0 * px_pt, 3.2 * px_pt
    alt_testo = fontsize * 1.15 * px_pt
    w_nord = (fontsize * 1.1 * px_pt) if nord else 0.0
    x_lo, x_hi = sorted(ax.get_xlim())
    y_lo, y_hi = sorted(ax.get_ylim())
    y_mid = (y_lo + y_hi) / 2
    L = lunghezza_tonda(larghezza_m(ax, y_mid, crs), frazione)
    px_per_x = axb.width / (x_hi - x_lo)
    lab = etichetta(L)
    t_prova = ax.text(0, 0, lab, fontsize=fontsize, fontweight="bold")
    w_lab = t_prova.get_window_extent(ren).width
    t_prova.remove()
    h_box = pad + alt_testo + gap + spessore + pad
    h_nord = alt_testo + gap + spessore + 1.0 * px_pt
    margine = 0.12 / 2.54 * fig.dpi                        # 0,12 cm dal bordo della mappa
    ostacoli = _bb_artisti(fig, ren, set(vecchi))
    for other in fig.axes:
        if other is not ax and other not in ax.child_axes and not getattr(other, "_edh_mappa", False):
            b = other.get_window_extent(ren)
            ostacoli.append((b.x0, b.y0, b.x1, b.y1))
    for ch in ax.child_axes:
        b = ch.get_window_extent(ren)
        ostacoli.append((b.x0, b.y0, b.x1, b.y1))
    if ax.get_legend() is not None:
        b = ax.get_legend().get_window_extent(ren)
        ostacoli.append((b.x0, b.y0, b.x1, b.y1))
    zone = _riquadri_zone(ax, ren)
    scelte = []
    for i, ang in enumerate(angoli):
        # la lunghezza dipende dal parallelo: si calcola alla latitudine della barra nell'angolo
        basso = ang.startswith("basso")
        y_bar_px = (axb.y0 + margine + pad + spessore / 2) if basso else (axb.y1 - margine - pad - alt_testo - gap - spessore / 2)
        y_bar = y_lo + (y_bar_px - axb.y0) / axb.height * (y_hi - y_lo)
        w_bar_px = (x_dopo(x_lo, y_bar, L, crs) - x_lo) * px_per_x
        w_box = pad + (w_nord + 2 * gap if nord else 0) + max(w_bar_px, w_lab) + pad
        x0 = axb.x0 + margine if ang.endswith("sinistra") else axb.x1 - margine - w_box
        y0 = axb.y0 + margine if basso else axb.y1 - margine - h_box
        box = (x0, y0, x0 + w_box, y0 + h_box)
        dentro = box[0] >= axb.x0 - 0.5 and box[2] <= axb.x1 + 0.5 and box[1] >= axb.y0 - 0.5 and box[3] <= axb.y1 + 0.5
        testi = sum(_sovrapposizione(box, o) > 0.25 for o in ostacoli)
        copre = sum(_sovrapposizione(box, z) for z in zone) / max(w_box * h_box, 1.0)
        scelte.append(((not dentro, testi, round(copre, 2), i), ang, box, y_bar, w_bar_px))
    (chiave, ang, box, y_bar, w_bar_px) = min(scelte, key=lambda s: s[0])
    inv = ax.transAxes.inverted()
    (fx0, fy0), (fx1, fy1) = inv.transform([(box[0], box[1]), (box[2], box[3])])
    art = []
    fondo = Rectangle((fx0, fy0), fx1 - fx0, fy1 - fy0, transform=ax.transAxes, zorder=Z, clip_on=False, **FONDO)
    ax.add_artist(fondo); art.append(fondo)
    bx0_px = box[0] + pad + (w_nord + 2 * gap if nord else 0) + max(0.0, (w_lab - w_bar_px) / 2)
    bx0 = x_lo + (bx0_px - axb.x0) / px_per_x
    bx1 = x_dopo(bx0, y_bar, L, crs)
    bmid = x_dopo(bx0, y_bar, L / 2, crs)
    tr = blended_transform_factory(ax.transData, ax.transAxes)
    fy_bar = inv.transform([(0, box[1] + pad + spessore / 2)])[0][1]
    fh = spessore / axb.height
    for xa, xb, col in ((bx0, bmid, "black"), (bmid, bx1, "white")):
        r = Rectangle((xa, fy_bar - fh / 2), xb - xa, fh, transform=tr, facecolor=col, edgecolor="black", linewidth=0.6, zorder=Z + 1, clip_on=False)
        ax.add_artist(r); art.append(r)
    fy_txt = inv.transform([(0, box[1] + pad + spessore + gap)])[0][1]
    t = ax.text((bx0 + bx1) / 2, fy_txt, lab, transform=tr, ha="center", va="bottom", fontsize=fontsize, fontweight="bold", color="black", zorder=Z + 2)
    t._plain_skip = True
    art.append(t)
    tn = None
    if nord:
        cx_px = box[0] + pad + gap + w_nord / 2
        (fnx, fny0), (_, fny1) = inv.transform([(cx_px, box[1] + pad), (cx_px, box[1] + pad + h_nord - alt_testo)])
        fr = FancyArrow(fnx, fny0, 0, fny1 - fny0, width=0.0, head_width=w_nord * 0.7 / axb.width, head_length=(fny1 - fny0) * 0.55,
                        length_includes_head=True, transform=ax.transAxes, color="black", zorder=Z + 1, clip_on=False)
        ax.add_artist(fr); art.append(fr)
        tn = ax.text(fnx, fny1, "N", transform=ax.transAxes, ha="center", va="bottom", fontsize=fontsize, fontweight="bold", color="black", zorder=Z + 2)
        tn._plain_skip = True
        art.append(tn)
    for a in art:
        a._edh_scala_grafica = True
    lon0, lat = a_lonlat(bx0, y_bar, crs)
    lon1, _ = a_lonlat(bx1, y_bar, crs)
    info = dict(lunghezza_m=L, etichetta=lab, angolo=ang, crs=str(_epsg(crs)), lon0=lon0, lon1=lon1, lat=lat,
                larghezza_mappa_m=larghezza_m(ax, y_bar, crs), nord=bool(nord), testi_coperti=int(chiave[1]), zone_coperte=float(chiave[2]))
    ax._edh_scala_artisti, ax._edh_scala_grafica = art, info
    ax._edh_scala_parti = dict(fondo=fondo, testo=t, nord=tn)
    return info


def informazioni(fig):
    """Informazioni delle barre di scala della figura (una per pannello di mappa), con i riquadri a schermo del riquadro chiaro (px)."""
    out = []
    fig.canvas.draw()
    ren = fig.canvas.get_renderer()
    for ax in fig.axes:
        info = getattr(ax, "_edh_scala_grafica", None)
        if info is None:
            continue
        b = ax._edh_scala_parti["fondo"].get_window_extent(ren)
        a = ax.get_window_extent(ren)
        out.append(dict(info, riquadro_px=[b.x0, b.y0, b.x1, b.y1], mappa_px=[a.x0, a.y0, a.x1, a.y1]))
    return out


def controlla(fig, tol_px=0.5):
    """Problemi delle barre di scala: pannelli di mappa senza barra, riquadro fuori dalla mappa, testi o legende coperti, lunghezza diversa dalla distanza geodetica."""
    import edh_figure as F
    prob = []
    fig.canvas.draw()
    ren = fig.canvas.get_renderer()
    mappe = [ax for ax in fig.axes if getattr(ax, "_edh_mappa", False)]
    altri = [ax for ax in fig.axes if not getattr(ax, "_edh_mappa", False)]
    tt = [(t, t.get_window_extent(ren)) for t, _ in F.testi(fig)[0]]
    for k, ax in enumerate(mappe):
        info = getattr(ax, "_edh_scala_grafica", None)
        if info is None:
            prob.append(f"pannello {k + 1}: barra di scala assente")
            continue
        parti = ax._edh_scala_parti
        b = parti["fondo"].get_window_extent(ren)
        a = ax.get_window_extent(ren)
        if b.x0 < a.x0 - tol_px or b.x1 > a.x1 + tol_px or b.y0 < a.y0 - tol_px or b.y1 > a.y1 + tol_px:
            prob.append(f"pannello {k + 1}: riquadro della scala fuori dalla mappa")
        propri = {parti["testo"], parti["nord"]}
        for t, bt in tt:
            if t in propri:
                if not (b.x0 - tol_px <= bt.x0 and bt.x1 <= b.x1 + tol_px and b.y0 - tol_px <= bt.y0 and bt.y1 <= b.y1 + tol_px):
                    prob.append(f"pannello {k + 1}: testo della scala fuori dal riquadro ({t.get_text()})")
                continue
            if getattr(t, "_edh_scala_grafica", False) and t.axes is not ax:      # barra di un altro pannello: si controlla con il suo
                continue
            if F._interseca(b, bt, tol_px):
                prob.append(f"pannello {k + 1}: la scala copre il testo «{t.get_text()[:40]}»")
        for o in altri + list(ax.child_axes):
            if F._interseca(b, o.get_window_extent(ren), tol_px):
                prob.append(f"pannello {k + 1}: la scala copre una legenda o un altro asse")
        d = distanza_geodetica(info["lon0"], info["lon1"], info["lat"])
        if abs(d - info["lunghezza_m"]) > 0.02 * info["lunghezza_m"]:
            prob.append(f"pannello {k + 1}: barra di {info['etichetta']} lunga {d:.0f} m")
    return prob


# ---------------------------------------------------------------- mappe interattive (Leaflet)
def scala_folium(m):
    """Controllo di scala metrico (JS_SCALA) in una mappa folium; toglie quello predefinito di folium (control_scale, metrico e imperiale). Idempotente."""
    try:
        from branca.element import MacroElement
        from jinja2 import Template
    except ImportError:
        return m
    m.control_scale = False
    if any(getattr(c, "_edh_scala", False) for c in m._children.values()):
        return m

    class _Scala(MacroElement):
        _template = Template("{% macro script(this, kwargs) %}" + JS_SCALA + ".addTo({{ this._parent.get_name() }});{% endmacro %}")

        def __init__(self):
            super().__init__()
            self._name = "ScalaMetrica"
            self._edh_scala = True

    m.add_child(_Scala())
    return m


def scala_ipyleaflet(m):
    """ScaleControl metrico in basso a sinistra in una mappa ipyleaflet (AoiPicker). Ritorna la mappa."""
    from ipyleaflet import ScaleControl
    m.add(ScaleControl(position=POSIZIONE_LEAFLET, metric=True, imperial=False, max_width=MAX_LARGHEZZA_PX))
    return m


def ha_scala_metrica(html):
    """True se la pagina HTML contiene un controllo di scala Leaflet metrico senza miglia (e nessun L.control.scale() predefinito)."""
    import re
    s = str(html)
    chiamate = re.findall(r"L\.control\.scale\(([^)]*)\)", s)
    return bool(chiamate) and all("imperial" in c and re.search(r"imperial\s*:\s*false", c) for c in chiamate)
