# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Raster alla risoluzione nativa sovrapposti in trasparenza alla mappa per cella (edh_raster_nativo, edh_gridmap): solo dati sintetici, nessuna rete."""
import base64
import io
import json
import re
import shutil
import subprocess

import numpy as np
import pytest
import xarray as xr
import geopandas as gpd
from PIL import Image
from pyproj import Transformer
from shapely.geometry import box

import edh_gridmap as G
import edh_raster_nativo as RN
from test_gridmap import res  # noqa: F401  (fixture)

EPSG = 32633
LON0, LAT0 = 12.40, 41.80


def _griglia(w_m=6000, h_m=4000, passo=10.0, f=None):
    t = Transformer.from_crs(4326, EPSG, always_xy=True)
    x0, y0 = t.transform(LON0, LAT0)
    x = x0 + np.arange(0, w_m, passo)
    y = y0 + np.arange(h_m, 0, -passo)
    X, Y = np.meshgrid(x, y)
    f = f or (lambda X, Y: 30 + (X - x0) / w_m * 40)
    return xr.DataArray(f(X, Y), coords={"y": y, "x": x}, dims=("y", "x")), (x0, y0)


@pytest.fixture
def zone():
    return gpd.GeoDataFrame({"zone_id": ["Z1", "Z2"], "quota_media_m": [41.0, 55.0]},
                            geometry=[box(12.41, 41.81, 12.44, 41.84), box(12.44, 41.81, 12.47, 41.84)], crs=4326)


def _decodifica_png(uri):
    return Image.open(io.BytesIO(base64.b64decode(uri.split(",", 1)[1])))


def _griglia_valori(g):
    q = np.frombuffer(base64.b64decode(g["b64"]), dtype="<u2").reshape(g["h"], g["w"]).astype(float)
    return np.where(q == 65535, np.nan, g["v0"] + q / 65534 * (g["v1"] - g["v0"]))


def test_riquadro_e_risoluzione_nativa(zone):
    dem, _ = _griglia()
    assert RN.risoluzione_nativa_m(dem, EPSG) == pytest.approx(10.0)
    w, s, e, n = RN.riquadro_area(zone, 200.0)
    zw, zs, ze, zn = zone.total_bounds
    assert w < zw and s < zs and e > ze and n > zn
    assert (zn - n) * -111320 == pytest.approx(200.0, rel=0.02) or abs((n - zn) * 111320 - 200) < 5


def test_strato_nativo_png_palette_e_valori(zone):
    dem, _ = _griglia()
    r = RN.costruisci({"quota": (dem, EPSG)}, zone)
    assert not r["avvisi"] and len(r["layers"]) == 1
    L = r["layers"][0]
    assert L["res_mostrata_m"] == pytest.approx(10.0) and not L["sottocampionato"]
    im = _decodifica_png(L["png"])
    assert im.mode == "P" and im.size == tuple(L["pixel"]) and im.info.get("transparency") == 0
    # il riquadro e quello delle zone con margine, non l'intero raster (8 x 6 km)
    (s, w), (n, e) = L["bounds"]
    assert w == pytest.approx(RN.riquadro_area(zone)[0]) and (e - w) * 111320 * np.cos(np.radians(41.82)) < 6000
    # pixel nativi: larghezza in pixel = larghezza a terra / 10 m
    assert abs(im.size[0] - (e - w) * 111320 * np.cos(np.radians((s + n) / 2)) / 10.0) < 1.5
    # griglia del clic: valore del centro del riquadro vicino al valore del raster nello stesso punto
    g = _griglia_valori(L["grid"])
    cy, cx = g.shape[0] // 2, g.shape[1] // 2
    lon = w + (cx + 0.5) / g.shape[1] * (e - w)
    X, Y = Transformer.from_crs(4326, EPSG, always_xy=True).transform(lon, n - (cy + 0.5) / g.shape[0] * (n - s))
    atteso = float(dem.sel(x=X, y=Y, method="nearest"))
    assert g[cy, cx] == pytest.approx(atteso, abs=0.05)
    # scala e legenda coerenti: la tavolozza del PNG parte dal colore di lo e finisce in quello di hi
    pal = np.array(im.getpalette()[:768]).reshape(256, 3)
    idx = np.array(im)
    assert idx.min() >= 0 and idx.max() <= 255 and (idx > 0).mean() > 0.7
    import matplotlib
    assert tuple(pal[1]) == tuple((matplotlib.colormaps["terrain"](0.0)[:3] * np.array([255, 255, 255])).round().astype(int))


def test_nodata_e_codici_non_validi_trasparenti(zone):
    erba, _ = _griglia(f=lambda X, Y: np.where(X % 200 < 100, 100.0, 254.0))     # 254 = fuori intervallo 0-100
    erba[:, :40] = np.nan
    r = RN.costruisci({"erba": (erba, EPSG)}, zone)
    L = r["layers"][0]
    idx = np.array(_decodifica_png(L["png"]))
    assert (idx == 0).mean() > 0.3                     # NaN e 254 non sono dipinti
    assert np.nanmax(_griglia_valori(L["grid"])) <= 100.0 + 1e-6


def test_sottocampionamento_dichiarato_nel_bilancio(zone):
    rng = np.random.default_rng(1)
    big, _ = _griglia(w_m=9000, h_m=7000, f=lambda X, Y: 30 + rng.normal(0, 8, X.shape))
    zone_g = gpd.GeoDataFrame({"zone_id": ["A"]}, geometry=[box(12.40, 41.80, 12.50, 41.86)], crs=4326)
    pieno = RN.costruisci({"quota": (big, EPSG)}, zone_g, bilancio_mb=50)
    stretto = RN.costruisci({"quota": (big, EPSG)}, zone_g, bilancio_mb=0.4)
    a, b = pieno["layers"][0], stretto["layers"][0]
    assert not a["sottocampionato"] and b["sottocampionato"] and b["res_mostrata_m"] > 10.0 and b["res_nativa_m"] == pytest.approx(10.0)
    assert b["pixel"][0] * b["pixel"][1] < a["pixel"][0] * a["pixel"][1]
    assert any("sottocampionato da 10 m" in x for x in stretto["avvisi"]) and not pieno["avvisi"]
    assert stretto["byte"] < pieno["byte"]
    assert a["grid"]["k"] >= 1 and a["grid"]["w"] * a["grid"]["h"] <= RN.GRIGLIA_MAX_PX


def test_anomalia_lst_rispetto_alla_media_nelle_zone(zone):
    lst, _ = _griglia(f=lambda X, Y: 35 + (X - X.min()) / 6000 * 6)
    r = RN.costruisci({}, zone, extra={"lst_giorno": (lst, EPSG)})
    chiavi = [x["key"] for x in r["layers"]]
    assert chiavi == ["lst_giorno", "lst_giorno_anomalia"]
    an = r["layers"][1]
    assert an["lo"] == pytest.approx(-an["hi"]) and an["unit"] == "K" and an["zone_key"] == "sat_suhi_giorno_k"
    g = _griglia_valori(an["grid"])
    assert abs(np.nanmean(g)) < 0.5 and np.nanmin(g) < 0 < np.nanmax(g)
    with pytest.raises(ValueError):
        RN.strato("lst_giorno_anomalia", lst, EPSG, RN.riquadro_area(zone), zones=None)


def test_strato_senza_pixel_validi_non_ferma_gli_altri(zone):
    dem, _ = _griglia()
    vuoto = dem.copy(data=np.full(dem.shape, np.nan))
    r = RN.costruisci({"quota": (dem, EPSG), "pendenza": (vuoto, EPSG)}, zone)
    assert [x["key"] for x in r["layers"]] == ["quota"]
    assert any("Pendenza" in a and "non costruito" in a for a in r["avvisi"])


def test_raster_fuori_dall_area_non_costruito(zone):
    t = Transformer.from_crs(4326, EPSG, always_xy=True)
    x0, y0 = t.transform(9.0, 45.0)   # Milano: lontano dalle zone
    x, y = x0 + np.arange(0, 1000, 10.0), y0 + np.arange(1000, 0, -10.0)
    lontano = xr.DataArray(np.ones((len(y), len(x))), coords={"y": y, "x": x}, dims=("y", "x"))
    r = RN.costruisci({"quota": (lontano, EPSG)}, zone)
    assert r["layers"] == [] and r["avvisi"]


# ---------------------------------------------------------------- pagina HTML
def _pagina(res, zone, tmp_path, **kw):
    cs = G.cell_stats(res)
    dem, _ = _griglia(w_m=8000, h_m=6000)
    info = {}
    zl = [{"key": "quota_media_m", "label": "Quota media del terreno", "unit": "m", "values": [41.0, 55.0], "lo": 30.0, "hi": 70.0, "pal": ["#000000"] * 9, "nd": 1}]
    p = G.save_stat_map(cs, tmp_path / "m.html", gdf_user=zone, title="Prova", zone_layers=zl, raster_strati={"quota": (dem, EPSG)}, raster_info=info, **kw)
    return p, info


def test_pagina_con_raster_struttura_e_limite(res, zone, tmp_path):
    p, info = _pagina(res, zone, tmp_path)
    html = p.read_text(encoding="utf-8")
    script = re.findall(r"<script>(.*?)</script>", html, re.S)[-1]
    assert "__RL__" not in script and "NaN" not in script and "imageOverlay" in script and "Raster " in script
    assert info["pagina_byte"] == len(html.encode("utf-8")) < 25e6 and info["avvisi"] == [] and len(info["layers"]) == 1
    if shutil.which("node"):
        (tmp_path / "s.js").write_text(script, encoding="utf-8")
        assert subprocess.run(["node", "--check", str(tmp_path / "s.js")], capture_output=True, text=True).returncode == 0
    # senza raster la pagina e quella di prima: RL nullo e nessun livello raster
    p2 = G.save_stat_map(G.cell_stats(res), tmp_path / "n.html", gdf_user=zone, title="Prova")
    h2 = p2.read_text(encoding="utf-8")
    assert "RL = null" in h2 and "data:image/png" not in h2


def test_pagina_rispetta_il_limite_di_dimensione_con_area_grande(res, zone, tmp_path):
    rng = np.random.default_rng(2)
    big, _ = _griglia(w_m=12000, h_m=9000, f=lambda X, Y: 30 + rng.normal(0, 8, X.shape))   # 1,08 milioni di pixel
    zg = gpd.GeoDataFrame({"zone_id": ["A"]}, geometry=[box(12.40, 41.80, 12.52, 41.88)], crs=4326)
    info = {}
    p = G.save_stat_map(G.cell_stats(res), tmp_path / "g.html", gdf_user=zg, raster_strati={"quota": (big, EPSG)}, raster_bilancio_mb=0.5, raster_info=info)
    assert p.stat().st_size < 25e6 and info["avvisi"] and "sottocampionato" in info["avvisi"][0]


# ---------------------------------------------------------------- browser reale
from test_mappa_web import saltare, _TILE  # noqa: E402


@saltare
def test_browser_livello_opacita_clic_e_valore_per_zona(res, zone, tmp_path):
    from playwright.sync_api import sync_playwright
    p, _ = _pagina(res, zone, tmp_path)
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        try:
            pg = b.new_context(viewport={"width": 1300, "height": 850}).new_page()
            errori = []
            pg.on("pageerror", lambda e: errori.append(str(e)))
            pg.route(re.compile(r".*(arcgisonline|tile\.openstreetmap)\..*"), lambda r: r.fulfill(status=200, body=_TILE, headers={"content-type": "image/png", "access-control-allow-origin": "*"}))
            pg.goto("file://" + str(p))
            pg.wait_for_function("() => window.edhMappa && document.querySelector('.leaflet-control-layers')", timeout=30000)
            assert "Raster 10 m: Quota del terreno (TINITALY 1.1)" in pg.evaluate("Object.keys(window.edhLivelli)")
            assert pg.query_selector("img.edh-raster") is None                         # spento di default
            for lab in pg.query_selector_all(".leaflet-control-layers-overlays label"):
                if "Raster" in lab.inner_text():
                    lab.query_selector("input").click()
            pg.wait_for_selector("img.edh-raster")
            assert pg.evaluate("getComputedStyle(document.querySelector('img.edh-raster')).imageRendering") == "pixelated"
            pg.evaluate("document.querySelector('.rop').value = 30; document.querySelector('.rop').dispatchEvent(new Event('input'))")
            assert float(pg.evaluate("document.querySelector('img.edh-raster').style.opacity")) == pytest.approx(0.30)
            pt = pg.evaluate("(() => { var q = window.edhMappa.latLngToContainerPoint([41.825, 12.425]); return [q.x, q.y]; })()")
            bb = pg.query_selector("#map").bounding_box()
            pg.mouse.click(bb["x"] + pt[0], bb["y"] + pt[1])
            pg.wait_for_selector(".leaflet-popup-content")
            testo = pg.inner_text(".leaflet-popup-content")
            m = re.search(r"TINITALY 1\.1\): ([\d,]+) m", testo)
            assert m and "Zona Z1 (valore per zona): 41,0 m" in testo
            X, Y = Transformer.from_crs(4326, EPSG, always_xy=True).transform(12.425, 41.825)
            dem, _ = _griglia(w_m=8000, h_m=6000)
            assert float(m.group(1).replace(",", ".")) == pytest.approx(float(dem.sel(x=X, y=Y, method="nearest")), abs=0.1)
            for lab in pg.query_selector_all(".leaflet-control-layers-overlays label"):
                if "Raster" in lab.inner_text():
                    lab.query_selector("input").click()
            assert pg.query_selector("img.edh-raster") is None and pg.evaluate("getComputedStyle(document.querySelector('.rlegend')).display") == "none"
            assert errori == []
        finally:
            b.close()
