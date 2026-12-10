# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Barra di scala grafica (edh_scala_grafica) nelle mappe statiche e controllo di scala metrico nelle mappe Leaflet.

Statiche: lunghezza tonda 1-2-5 x 10^n vicina a 1/5 della larghezza, etichetta in italiano, estremi della barra a una distanza geodetica (pyproj.Geod,
ellissoide WGS84) entro il 2 % della lunghezza dichiarata in EPSG:4326, EPSG:3857 e UTM, riquadro dentro la mappa e lontano da testi e legende.
Interattive: ogni pagina HTML Leaflet prodotta dai moduli (griglia, pagina autonoma, folium, pulsante PNG) contiene L.control.scale metrico senza miglia.
Nessuna rete; ipyleaflet e ipywidgets sono simulati (non installati in sandbox).
"""
import re
import sys
import types

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pytest
import geopandas as gpd
from pyproj import Geod
from shapely.geometry import box

import edh_figure as F
import edh_scala_grafica as SG

GEOD = Geod(ellps="WGS84")


def _metri(et):
    v, u = et.split(" ")
    return float(v.replace(",", ".")) * (1000.0 if u == "km" else 1.0)


def _tonda(x):
    e = 10 ** np.floor(np.log10(x) + 1e-9)
    return any(abs(x - p * e) < 1e-6 * x for p in (1, 2, 5))


# ---------------------------------------------------------------- calcolo
@pytest.mark.parametrize("w", [37.0, 180.0, 950.0, 4_200.0, 13_000.0, 61_000.0, 480_000.0])
def test_lunghezza_tonda_vicina_a_un_quinto(w):
    L = SG.lunghezza_tonda(w)
    assert _tonda(L) and 0.2 / 1.6 <= L / w <= 0.2 * 1.6, (w, L)


def test_etichette_in_italiano():
    assert [SG.etichetta(x) for x in (50, 500, 1000, 2000, 20000, 0.5)] == ["50 m", "500 m", "1 km", "2 km", "20 km", "0,5 m"]


@pytest.mark.parametrize("lat", [0.0, 37.5, 41.9, 46.5, 60.0, 70.0])
@pytest.mark.parametrize("crs", [4326, 3857, 32633])
def test_tratto_uguale_alla_distanza_geodetica(lat, crs):
    from pyproj import Transformer
    lon = 14.0
    x0, y0 = (lon, lat) if crs == 4326 else Transformer.from_crs(4326, crs, always_xy=True).transform(lon, lat)
    for L in (200.0, 2000.0, 20000.0):
        x1 = SG.x_dopo(x0, y0, L, crs)
        a, b = SG.a_lonlat(x0, y0, crs), SG.a_lonlat(x1, y0, crs)
        d = GEOD.inv(a[0], a[1], b[0], b[1])[2]
        assert abs(d - L) <= 0.02 * L, (crs, lat, L, d)


def test_web_mercator_corregge_per_coseno_della_latitudine():
    y = np.log(np.tan(np.pi / 4 + np.radians(60.0) / 2)) * SG.WGS84_A        # 60° N in EPSG:3857
    dx = SG.x_dopo(0.0, y, 1000.0, 3857)
    assert 1.9 < dx / 1000.0 < 2.05                                         # 1/cos(60°) = 2 (ellissoide: 1,995)


# ---------------------------------------------------------------- mappe statiche
def _zone(lon=12.45, lat=41.86, d=0.02):
    return gpd.GeoDataFrame({"zone_id": ["A", "B", "C"]}, geometry=[box(lon, lat + d, lon + d, lat + 2 * d), box(lon + d, lat + d, lon + 2 * d, lat + 2 * d),
                                                                  box(lon, lat, lon + 2 * d, lat + d)], crs=4326)


def _mappa(z, n=1, n_col=1, testi=()):
    est = F.estensione(z.total_bounds)
    L = F.Impaginazione(est, n, n_col, titolo="Prova", titoli=[f"P{i}" for i in range(n)] if n > 1 else None, legende=[{"tipo": "continua", "etichetta": "Valore"}] * n, dpi=80)
    for ax in L.assi:
        z.plot(ax=ax, column=np.arange(len(z)), cmap="viridis")
        F.limiti(ax, est)
        F.etichette_zone(ax, z, "zone_id")
        for x, y, s in testi:
            ax.text(x, y, s, transform=ax.transAxes, fontsize=8, ha="left", va="bottom")
    L.chiudi(False)
    return L


@pytest.mark.parametrize("lat", [38.0, 41.86, 46.5, 60.0])
def test_mappa_statica_barra_corretta_e_senza_sovrapposizioni(tmp_path, lat):
    L = _mappa(_zone(lat=lat))
    try:
        p = F.salva(L.fig, tmp_path / "m.png", 80, dict(tipo="mappa_continua"))
        m = F.leggi_meta(p)
        assert m["pannelli_mappa"] == 1 and len(m["scala_grafica"]) == 1 and m["problemi_scala"] == 0
        s = m["scala_grafica"][0]
        d = GEOD.inv(s["lon0"], s["lat"], s["lon1"], s["lat"])[2]
        assert abs(d - s["lunghezza_m"]) <= 0.02 * s["lunghezza_m"] and _metri(s["etichetta"]) == s["lunghezza_m"]
        assert 0.12 <= s["lunghezza_m"] / s["larghezza_mappa_m"] <= 0.32 and s["nord"]
        r, a = s["riquadro_px"], s["mappa_px"]
        assert a[0] <= r[0] < r[2] <= a[2] and a[1] <= r[1] < r[3] <= a[3]
        assert SG.controlla(L.fig) == []
        # nessun testo nuovo sovrapposto (le etichette della barra sono testi della figura)
        assert not [x for x in F.controlla_testi(L.fig) if any(k in x for k in (" km", " m»", "«N»"))]
    finally:
        plt.close(L.fig)


def test_angolo_libero_se_un_testo_occupa_il_basso_a_sinistra():
    L = _mappa(_zone(), testi=[(0.01, 0.01, "Testo che occupa l'angolo in basso a sinistra")])
    try:
        info = L.ax._edh_scala_grafica
        assert info["angolo"] != "basso_sinistra" and info["testi_coperti"] == 0
        assert SG.controlla(L.fig) == []
    finally:
        plt.close(L.fig)


def test_una_barra_per_ogni_pannello():
    L = _mappa(_zone(), n=4, n_col=2)
    try:
        assert all(getattr(ax, "_edh_scala_grafica", None) for ax in L.assi)
        assert SG.controlla(L.fig) == [] and len(SG.informazioni(L.fig)) == 4
    finally:
        plt.close(L.fig)


def test_senza_barra_il_controllo_la_segnala():
    est = F.estensione(_zone().total_bounds)
    L = F.Impaginazione(est, 1, dpi=60, scala=False)
    try:
        L.chiudi(None)
        assert SG.controlla(L.fig) == ["pannello 1: barra di scala assente"]
    finally:
        plt.close(L.fig)


def test_asse_in_web_mercator():
    z = _zone(lat=55.0).to_crs(3857)
    fig, ax = plt.subplots(figsize=(6, 5), dpi=80)
    try:
        z.plot(ax=ax)
        ax._edh_mappa = True
        info = SG.aggiungi(ax, 3857)
        d = GEOD.inv(info["lon0"], info["lat"], info["lon1"], info["lat"])[2]
        assert abs(d - info["lunghezza_m"]) <= 0.02 * info["lunghezza_m"] and SG.controlla(fig) == []
    finally:
        plt.close(fig)


def test_inquadramento_una_sola_barra(tmp_path):
    import edh_report_layout as RL
    clim = {"ind_h": None}
    p, _ = RL.frame_map(_zone(), clim, tmp_path / "q.png", basemap=False, dpi=60, title="Inquadramento")
    m = F.leggi_meta(p)
    assert len(m["scala_grafica"]) == 1 and m["problemi_scala"] == 0 and m["problemi_testo"] == 0


# ---------------------------------------------------------------- mappe interattive
def _chiamate_scala(html):
    return re.findall(r"L\.control\.scale\(([^)]*)\)", html)


def _verifica_html(html):
    c = _chiamate_scala(html)
    assert len(c) == 1, c
    assert re.search(r"imperial\s*:\s*false", c[0]) and re.search(r"metric\s*:\s*true", c[0]) and f"position: '{SG.POSIZIONE_LEAFLET}'" in c[0]
    assert SG.ha_scala_metrica(html)


def test_html_griglia_7b():
    import edh_gridmap as G
    lat, lon = np.array([41.8, 41.85]), np.array([12.4, 12.45, 12.5])
    data = {p: {s: np.arange(6, dtype=float).reshape(2, 3) + i for s in G.STATS} for i, p in enumerate(G.PERIODS)}
    cs = dict(lat=lat, lon=lon, vars=[("tmean", G.G_ANN, "degC")], data={"tmean": data}, windows=((2010, 2013), (2030, 2033)))
    _verifica_html(G.make_stat_map_html(cs))


def test_html_pagina_autonoma_esposizione_e_mobilita():
    import edh_mappa_web as W
    spec = {"bounds": [[41.8, 12.4], [41.95, 12.6]], "categorie": [W.categoria_punti("a", "Fermate", "#d62728", [(41.85, 12.45, "n", "t", "f", 0)])]}
    _verifica_html(W.pagina(spec, titolo="Mobilita"))


def test_html_folium_make_map_make_risk_map_e_pulsante(tmp_path):
    pytest.importorskip("folium")
    import xarray as xr
    import edh_climate as E
    import edh_map_button as MB
    da = xr.DataArray(np.arange(6.0).reshape(2, 3), coords={"latitude": [41.8, 41.85], "longitude": [12.4, 12.45, 12.5]}, dims=("latitude", "longitude"))
    _verifica_html(E.make_map(da, title="t").get_root().render())
    rg = _zone().assign(R_futuro=[0.2, 0.5, 0.8])
    m = E.make_risk_map(rg, "R_futuro")
    _verifica_html(m.get_root().render())
    p = MB.save_map_html_button(m, tmp_path / "r.html")
    _verifica_html(open(p, encoding="utf-8").read())


def test_html_folium_generica_passata_da_style_map():
    folium = pytest.importorskip("folium")
    import edh_maplegend as ML
    m = folium.Map(location=[41.9, 12.5], zoom_start=10, tiles=None, control_scale=True)     # folium da solo: L.control.scale() con le miglia
    assert not SG.ha_scala_metrica(m.get_root().render())
    ML.style_map(m); ML.style_map(m)
    _verifica_html(m.get_root().render())


def test_html_folium_esposizione():
    pytest.importorskip("folium")
    import edh_mappe_esposizione as ME
    import test_mappe_esposizione as T
    st = ME.prepara_strati(T._zones(), T._strati(), max_px=40)
    _verifica_html(ME.mappa_interattiva(st).get_root().render())
    import edh_mappa_web as W
    _verifica_html(W.pagina(ME.spec_mappa(st), titolo="Esposizione"))


def test_aoipicker_con_scala_metrica(monkeypatch):
    aggiunti = []

    class _M:
        def __init__(self, **k):
            self.k = k

        def add(self, x):
            aggiunti.append(x)

    class _C:
        def __init__(self, **k):
            self.k = k

        def on_draw(self, f):
            pass

    ipl = types.ModuleType("ipyleaflet")
    ipl.Map, ipl.DrawControl, ipl.TileLayer, ipl.ScaleControl = _M, _C, _C, _C
    ipw = types.ModuleType("ipywidgets")
    ipw.ToggleButtons = lambda **k: types.SimpleNamespace(observe=lambda *a, **kk: None)
    ipw.VBox = lambda x: x
    monkeypatch.setitem(sys.modules, "ipyleaflet", ipl)
    monkeypatch.setitem(sys.modules, "ipywidgets", ipw)
    import edh_aoi as A
    A.AoiPicker().show()
    sc = [x for x in aggiunti if isinstance(x, _C) and "imperial" in x.k]
    assert len(sc) == 1 and sc[0].k == dict(position=SG.POSIZIONE_LEAFLET, metric=True, imperial=False, max_width=SG.MAX_LARGHEZZA_PX)
