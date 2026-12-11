# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""edh_mappa_web e mappa HTML di esposizione: struttura della pagina (senza browser) e, se Chromium e la rete verso unpkg.com sono disponibili, prova in un browser reale
(rendering, filtri, legenda come livello, selettore sfondo, download del PNG). I tile sono sostituiti da un'immagine fissa: nessun servizio cartografico e raggiunto."""
import base64
import json
import re
import socket

import numpy as np
import pandas as pd
import geopandas as gpd
import pytest
from shapely.geometry import Point, box

import edh_mappa_web as W
import edh_mappe_esposizione as ME
import test_mappe_esposizione as T


# ---------------------------------------------------------------- senza browser
def test_geojson_compatto_semplifica_arrotonda_e_gestisce_nan():
    g = gpd.GeoDataFrame({"v": [1.23456, np.nan], "t": ["a", None]},
                         geometry=[box(12.123456789, 41.123456789, 12.223456789, 41.223456789), Point(12.5, 41.5).buffer(0)], crs=4326)
    j = W.geojson_compatto(g, ("v", "t"), semplifica_m=1.0, decimali=5)
    assert len(j["features"]) == 1                                  # la geometria vuota e scartata
    f = j["features"][0]
    assert f["properties"] == {"v": 1.235, "t": "a"}
    xs = [c[0] for c in f["geometry"]["coordinates"][0]]
    assert 12.12346 in xs and all(round(x, 5) == x for x in xs)
    # NaN diventa null, non NaN (JSON valido)
    h = W.geojson_compatto(g.iloc[[0]].assign(v=np.nan), ("v",))
    assert h["features"][0]["properties"]["v"] is None and "NaN" not in json.dumps(h)


def test_categoria_punti_indicizza_tipi_e_distingue_mancante_da_zero():
    c = W.categoria_punti("x", "Prova", "#123456", [(41.5, 12.5, "A", "t1", "OSM", 0.0), (41.6, 12.6, None, "t2", None, 120.4), (41.7, 12.7, pd.NA, None, "OSM", None),
                                                    (np.nan, 12.0, "fuori", "t1", "OSM", 1)])
    assert c["tipi"] == ["t1", "t2", "n.d."] and len(c["punti"]) == 3        # il punto senza coordinata e scartato
    assert c["punti"][0] == [41.5, 12.5, "A", 0, "OSM", 0]                    # distanza zero = dentro le zone, non mancante
    assert c["punti"][1][2] is None and c["punti"][1][5] == 120 and c["punti"][2][5] is None
    assert c["punti"][2][2] is None and c["punti"][2][3] == 2


def _spec_minimo():
    return {"bounds": [[41.8, 12.4], [41.95, 12.6]], "categorie": [W.categoria_punti("a", "Aaa </script><script>alert(1)</script>", "#d62728", [(41.85, 12.45, "n", "t", "f", 0)])]}


def test_pagina_ordine_degli_script_e_json_sicuro():
    h = W.pagina(_spec_minimo(), titolo="Titolo <b>", nome_png="mappa di prova/1")
    i_l, i_s, i_d = h.index(W.LEAFLET_JS), h.index(W.SCREENSHOTER_JS), h.index("var D=")
    assert i_l < i_s < i_d                                  # Leaflet prima del plugin PNG: era la causa di `L is not defined`
    assert "</script><script>alert(1)" not in h and "<\\/script><script>alert(1)<\\/script>" in h      # la chiusura dentro il JSON e neutralizzata
    assert h.count("</script>") == 4
    assert "<title>Titolo &lt;b&gt;</title>" in h and '"nome_png":"mappa_di_prova_1"' in h
    m = re.search(r"var D=(\{.*?\});\nfunction edhCarica", h, re.S)
    assert json.loads(m.group(1).replace("<\\/", "</"))["categorie"][0]["punti"][0][0] == 41.85
    # ripiego su un secondo CDN e banner d'errore visibile
    assert W.LEAFLET_JS_ALT in h and W.SCREENSHOTER_JS_ALT in h and 'id="edh-err"' in h
    with pytest.raises(ValueError):
        W.pagina({"categorie": []})


def test_png_data_uri_e_png_valido():
    u = W.png_data_uri(np.zeros((3, 4, 4), dtype=np.uint8))
    assert u.startswith("data:image/png;base64,") and base64.b64decode(u.split(",")[1])[:8] == b"\x89PNG\r\n\x1a\n"


def test_mostra_html_incorpora_iframe_srcdoc_e_rispetta_il_limite(tmp_path, monkeypatch, capsys):
    import sys
    import types
    visti = []

    class _HTML:
        def __init__(self, data):
            self.data = data
    ipy, disp = types.ModuleType("IPython"), types.ModuleType("IPython.display")
    disp.display, disp.HTML = (lambda o: visti.append(o)), _HTML
    ipy.display = disp
    monkeypatch.setitem(sys.modules, "IPython", ipy)
    monkeypatch.setitem(sys.modules, "IPython.display", disp)
    p = W.salva_pagina(_spec_minimo(), tmp_path / "m.html", titolo="T")
    r = W.mostra_html(p, altezza=500)
    assert r["incorporata"] and "scaricato" not in r and len(visti) == 1 and "<iframe srcdoc=" in visti[0].data and 'height="500"' in visti[0].data
    assert "&lt;!DOCTYPE html&gt;" in visti[0].data and "File HTML:" in capsys.readouterr().out
    visti.clear()
    r = W.mostra_html(p, max_mb=0.0001)
    assert not r["incorporata"] and not visti and "non e incorporata" in capsys.readouterr().out


def test_spec_mappa_a_mano_distanze_conteggi_e_dimensione():
    st = ME.prepara_strati(T._zones(), T._strati(), suolo=T._suolo(), max_px=40)
    spec = ME.spec_mappa(st)
    assert [c["id"] for c in spec["coropleti"]] == ["densita_ab_km2", "anziani_pct"] and spec["n_sezioni"] == 3
    assert [c["id"] for c in spec["categorie"]] == ["ospedale", "scuola", "struttura_anziani"]
    assert all(c["gruppo"] == "Funzioni sensibili" and len(c["punti"]) == 1 for c in spec["categorie"])
    assert all(p["punti"][0][5] == 0 for p in spec["categorie"])             # tutti i punti sintetici sono dentro le zone
    assert [r["id"] for r in spec["raster"]] == ["impermeabilizzazione", "verde", "suolo"] and spec["raster"][2]["legenda"]["tipo"] == "classi"
    assert spec["zone"]["colonne"][0]["k"] == "zone_id" and spec["bounds"][0][0] <= 41.8
    # un punto a circa 1,1 km a nord delle zone: distanza in metri a mano (1 grado di latitudine = 111,2 km)
    off = T._ufficiali().iloc[[0]].copy()
    off["geometry"] = [Point(12.45, 41.95 + 0.01)]
    st2 = ME.prepara_strati(T._zones(), {"funzioni_ufficiali": off}, max_px=40)
    d = ME.spec_mappa(st2)["categorie"][0]["punti"][0][5]
    assert 1050 <= d <= 1150
    with pytest.raises(ValueError):
        ME.spec_mappa({"zone": None})


def test_pagina_esposizione_molto_piu_piccola_della_mappa_folium(tmp_path):
    rng = np.random.default_rng(3)
    n = 40
    xs, ys = np.linspace(T.W, T.E, n + 1), np.linspace(T.S, T.N, n + 1)
    polys = [box(xs[i], ys[j], xs[i + 1], ys[j + 1]) for i in range(n) for j in range(n)]
    ist = gpd.GeoDataFrame({"pop_tot": rng.integers(1, 3000, len(polys)).astype(float), "pop_65p": rng.integers(0, 500, len(polys)).astype(float)}, geometry=polys, crs=4326)
    pts = gpd.GeoDataFrame({"categoria": rng.choice(["ospedale", "scuola"], 800), "nome": [f"S{i}" for i in range(800)], "fonte_dato": "X"},
                           geometry=[Point(T.W + rng.random() * 0.2, T.S + rng.random() * 0.15) for _ in range(800)], crs=4326)
    st = ME.prepara_strati(T._zones(), {"istat": ist, "funzioni_ufficiali": pts}, max_px=40)
    nuovo = ME.mappa_html(st, tmp_path / "n.html")
    vecchio = tmp_path / "v.html"
    ME.mappa_interattiva(st).save(str(vecchio))
    assert nuovo.stat().st_size < 0.6 * vecchio.stat().st_size and nuovo.stat().st_size < 1.0e6


def test_salva_mappe_scrive_la_pagina_nuova_con_il_pulsante_png(tmp_path):
    st = ME.prepara_strati(T._zones(), T._strati(), max_px=40)
    r = ME.salva_mappe(st, tmp_path / "o", dpi=50)
    h = r["html"].read_text(encoding="utf-8")
    assert r["errori"] == [] and "png" not in r and len(r["png_temi"]) == 5 and all(p.exists() for p in r["png_temi"]) and h.index(W.LEAFLET_JS) < h.index(W.SCREENSHOTER_JS) and "folium" not in h.lower()
    assert "Ospedale Alfa" in h and "Satellite" in h and "Legenda" in h
    assert "L.simpleMapScreenshoter" in h


# ---------------------------------------------------------------- con browser reale
def _rete_unpkg():
    try:
        socket.create_connection(("unpkg.com", 443), timeout=4).close()
        return True
    except OSError:
        return False


def _browser_ok():
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            p.chromium.launch().close()
        return True
    except Exception:
        return False


BROWSER = _browser_ok() and _rete_unpkg()
saltare = pytest.mark.skipif(not BROWSER, reason="serve Chromium (playwright) e la rete verso unpkg.com")
_TILE = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")


def _apri(pg, path, modo):
    import html as _h
    def tile(route):
        route.fulfill(status=200, body=_TILE, headers={"content-type": "image/png", "access-control-allow-origin": "*"})
    pg.route(re.compile(r".*(arcgisonline|tile\.openstreetmap)\..*"), tile)
    if modo == "file":
        pg.goto("file://" + str(path))
        fr = pg
    else:
        page = open(path, encoding="utf-8").read()
        pg.set_content('<body style="margin:0"><iframe id="f" srcdoc="' + _h.escape(page, quote=True) + '" width="100%" height="780" style="border:0"></iframe></body>')
        pg.wait_for_selector("#f")
        fr = None
        for _ in range(50):
            fs = [f for f in pg.frames if f != pg.main_frame]
            if fs:
                fr = fs[0]
                break
            pg.wait_for_timeout(100)
    fr.wait_for_function("() => window.edhMappa && document.querySelectorAll('.leaflet-tile-loaded').length > 0 && document.querySelector('[class*=Screenshoter]')", timeout=30000)
    return fr


def _pagina_prova(tmp_path):
    zone = gpd.GeoDataFrame({"zone_id": ["A"], "popolazione": [10.0]}, geometry=[box(12.40, 41.80, 12.50, 41.90)], crs=4326)
    # tre punti: dentro, a ~500 m, a ~2 km dalla zona
    pts = gpd.GeoDataFrame({"categoria": ["ospedale", "ospedale", "scuola", "scuola"], "nome": ["O1", "O2", "S1", "S2"], "fonte_dato": ["Min", "OSM", "MIM", "MIM"]},
                           geometry=[Point(12.45, 41.85), Point(12.45, 41.9045), Point(12.45, 41.82), Point(12.45, 41.92)], crs=4326)
    ist = gpd.GeoDataFrame({"pop_tot": [100.0, 200.0], "pop_65p": [10.0, 20.0]}, geometry=[box(12.40, 41.80, 12.45, 41.90), box(12.45, 41.80, 12.50, 41.90)], crs=4326)
    st = ME.prepara_strati(zone, {"istat": ist, "funzioni_ufficiali": pts, "impermeabilizzazione": T._raster()}, max_px=40)
    return ME.mappa_html(st, tmp_path / "b.html")


@saltare
@pytest.mark.parametrize("modo", ["file", "srcdoc"])
def test_browser_rende_filtri_legenda_sfondo_e_png(tmp_path, modo):
    from playwright.sync_api import sync_playwright
    path = _pagina_prova(tmp_path)
    with sync_playwright() as p:
        b = p.chromium.launch()
        try:
            ctx = b.new_context(viewport={"width": 1300, "height": 850}, accept_downloads=True)
            pg = ctx.new_page()
            errori = []
            pg.on("pageerror", lambda e: errori.append(str(e)))
            fr = _apri(pg, path, modo)
            stato = lambda: fr.evaluate("() => Object.fromEntries(Object.entries(window.edhStato.cat).map(([k, v]) => [k, v.vis]))")
            assert stato() == {"ospedale": 2, "scuola": 2, "struttura_anziani": 0} or stato() == {"ospedale": 2, "scuola": 2}
            assert fr.evaluate("document.getElementById('edh-err').textContent") == ""
            assert fr.locator(".leaflet-control-layers-base label").count() == 3
            # legenda come livello
            assert fr.locator(".edh-leg").count() == 1
            fr.locator(".leaflet-control-layers-overlays label:has-text('Legenda')").click()
            assert fr.locator(".edh-leg").count() == 0
            fr.locator(".leaflet-control-layers-overlays label:has-text('Legenda')").click()
            assert fr.locator(".edh-leg").count() == 1 and "Ospedali (2 visibili su 2)" in fr.locator(".edh-leg").inner_text()
            # filtro per distanza dalle zone: dentro = 1 ospedale e 1 scuola; entro 1000 m = 2 + 1 (la scuola a ~2 km esce)
            fr.select_option("select[data-a=dist]", "0")
            assert stato()["ospedale"] == 1 and stato()["scuola"] == 1
            fr.select_option("select[data-a=dist]", "1000")
            assert stato()["ospedale"] == 2 and stato()["scuola"] == 1
            fr.select_option("select[data-a=dist]", "")
            assert stato()["scuola"] == 2
            # filtro per tipo (fonte): togliendo OSM resta un ospedale
            fr.locator("summary:near(:text('Ospedali'))").first.click()
            fr.locator("input[data-tc=ospedale][data-t='1']").uncheck()
            assert stato()["ospedale"] == 1
            fr.locator("input[data-tc=ospedale][data-t='1']").check()
            assert stato()["ospedale"] == 2
            # Nessuno / Tutti
            fr.click("button[data-a=nessuno]")
            assert fr.evaluate("Object.values(window.edhStato.cat).filter(c => window.edhMappa.hasLayer(c.g)).length") == 0
            fr.click("button[data-a=tutti]")
            assert fr.evaluate("Object.values(window.edhStato.cat).filter(c => window.edhMappa.hasLayer(c.g)).length") == 2
            # cursore dell'opacita dei raster: compare quando un raster e attivo e cambia l'opacita dell'immagine
            if fr.locator("img.leaflet-image-layer").count() == 0:
                fr.locator(".leaflet-control-layers-overlays label:has-text('mpermeabil')").first.click()
            assert fr.locator(".edh-op").count() == 1
            fr.locator(".edh-op").evaluate("e => { e.value = '0.3'; e.dispatchEvent(new Event('input')); }")
            assert float(fr.evaluate("document.querySelector('img.leaflet-image-layer').style.opacity")) == pytest.approx(0.3)
            # sfondo satellitare
            fr.locator(".leaflet-control-layers-base label").nth(1).click()
            fr.wait_for_function("() => Array.from(document.querySelectorAll('.leaflet-tile-loaded')).some(t => t.src.includes('World_Imagery'))", timeout=15000)
            # PNG
            with pg.expect_download(timeout=30000) as d:
                fr.locator("[class*=Screenshoter]").first.click()
            out = tmp_path / "scarico.png"
            d.value.save_as(str(out))
            assert d.value.suggested_filename == "esposizione.png" and out.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n" and out.stat().st_size > 3000
            assert errori == []
        finally:
            b.close()


@saltare
def test_browser_ripiego_su_jsdelivr_e_banner_se_la_rete_blocca_tutto(tmp_path):
    from playwright.sync_api import sync_playwright
    path = _pagina_prova(tmp_path)
    with sync_playwright() as p:
        b = p.chromium.launch()
        try:
            # unpkg.com bloccato: Leaflet e il plugin PNG arrivano da jsdelivr
            pg = b.new_page()
            pg.route(re.compile(r".*unpkg\.com.*"), lambda r: r.abort())
            fr = _apri(pg, path, "file")
            assert fr.evaluate("document.getElementById('edh-err').textContent") == "" and fr.locator("[class*=Screenshoter]").count() > 0
            pg.close()
            # tutto bloccato: nessuna mappa, ma un messaggio visibile (non un riquadro bianco)
            pg = b.new_page()
            pg.route(re.compile(r".*(unpkg\.com|jsdelivr\.net).*"), lambda r: r.abort())
            pg.goto("file://" + str(path))
            pg.wait_for_function("() => document.getElementById('edh-err').style.display === 'block'", timeout=20000)
            assert "Leaflet non caricato" in pg.evaluate("document.getElementById('edh-err').textContent")
        finally:
            b.close()
