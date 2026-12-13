# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Mappa per cella 7b con gli indici aggiuntivi (ETCCDI, EHF, Lancet, aridita, Winkler, Huglin) e i gradi-giorno Eurostat raggruppati per famiglia.
Dati sintetici; la prova nel browser reale (Chromium headless, tile sostituiti da un'immagine fissa) richiede playwright e la rete verso unpkg.com."""
import re
import warnings

import numpy as np
import pytest
import xarray as xr

import edh_climate as E
import edh_gridmap as G
import edh_indici_nuovi as IN
import edh_labels as LB
from test_mappa_web import saltare, _apri
import test_gridmap as TG


def _ind(valori, anni):
    """Dataset annuale con gli indici scelti, un valore per cella a mano: valori = {nome: array 2x3}."""
    lat, lon = [41.8, 41.85], [12.4, 12.45, 12.5]
    ds = xr.Dataset(coords={"year": anni, "latitude": lat, "longitude": lon})
    for k, a in valori.items():
        v = np.stack([np.asarray(a, dtype=float) + i for i in range(len(anni))])
        ds[k] = (("year", "latitude", "longitude"), v)
    return ds


def _res_manuale():
    base = np.arange(6, dtype=float).reshape(2, 3)
    ind_h = _ind({"tmean": base}, [2010, 2011, 2012, 2013]).assign(HDD_eurostat=lambda d: d["tmean"] * 10, CDD_eurostat=lambda d: d["tmean"] * 2)
    ind_f = _ind({"tmean": base + 3}, [2030, 2031, 2032, 2033]).assign(HDD_eurostat=lambda d: d["tmean"] * 10, CDD_eurostat=lambda d: d["tmean"] * 2)
    return {"raw_h": None, "raw_f": None, "ind_h": ind_h, "ind_f": ind_f, "mask": None, "windows": ((2010, 2013), (2030, 2033))}


def _nuovi_manuale():
    base = np.arange(6, dtype=float).reshape(2, 3)
    nomi = ("TX90p", "R10mm", "EHF_max", "lancet_giorni", "aridity_index", "huglin", "winkler_class")
    return {"ind_h": _ind({k: base + 10 * j for j, k in enumerate(nomi)}, [2010, 2011, 2012, 2013]),
            "ind_f": _ind({k: base + 10 * j + 5 for j, k in enumerate(nomi)}, [2030, 2031, 2032, 2033]), "base": {}}


def test_famiglie_coprono_gli_indici_e_non_si_sovrappongono():
    tutti = [k for ks in G.FAMIGLIE.values() for k in ks]
    assert len(tutti) == len(set(tutti))
    import edh_indici_clima as CL   # indici bioclimatici e mensili (sviluppo_indici): classi di finestra e clima mensile non sono colonne annuali
    extra = set(CL.CLASSI_DERIVATE) | {k for k in tutti if CL.nome_mensile(k)}
    assert set(tutti) - {"HDD_eurostat", "CDD_eurostat", "aridity_class"} - extra == set(IN.ETICHETTE)           # ogni indice aggiuntivo ha una famiglia
    assert G.famiglia_indice("tmean") == G.G_ANN and G.famiglia_indice("HDD_eurostat") == "Gradi-giorno (Eurostat)"
    assert G.famiglia_indice("sconosciuto", "Altro") == "Altro"
    assert G.ORDINE_GRUPPI[0] == G.G_ANN and G.ORDINE_GRUPPI[-1] == G.G_HOUR


def test_cell_stats_aggiunge_gli_indici_per_famiglia_con_valori_a_mano():
    cs = G.cell_stats(_res_manuale(), include_hourly=False, indici_nuovi=_nuovi_manuale())
    gruppi = {k: g for k, g, _ in cs["vars"]}
    assert gruppi["TX90p"] == "ETCCDI: temperatura" and gruppi["R10mm"] == "ETCCDI: precipitazione" and gruppi["EHF_max"] == "Ondate di calore: EHF"
    assert gruppi["lancet_giorni"] == "Ondate di calore: Lancet Countdown" and gruppi["aridity_index"] == "Aridita e bilancio idrico"
    assert gruppi["huglin"] == gruppi["winkler_class"] == "Accumulo termico stagionale: Winkler e Huglin" and gruppi["HDD_eurostat"] == "Gradi-giorno (Eurostat)" and gruppi["tmean"] == G.G_ANN
    # ordine: base, Eurostat, ETCCDI..., come ORDINE_GRUPPI
    pos = [G.ORDINE_GRUPPI.index(g) for _, g, _ in cs["vars"]]
    assert pos == sorted(pos)
    # TX90p: base + 0; anni 2010..2013 = base, base+1, base+2, base+3 -> media base+1,5; minimo base; massimo base+3; mediana base+1,5
    b = np.arange(6, dtype=float).reshape(2, 3)
    d = cs["data"]["TX90p"]
    assert np.allclose(d["storico"]["media"], b + 1.5) and np.allclose(d["storico"]["minimo"], b) and np.allclose(d["storico"]["massimo"], b + 3)
    assert np.allclose(d["storico"]["mediana"], b + 1.5) and np.allclose(d["futuro"]["media"], b + 5 + 1.5) and np.allclose(d["differenza"]["media"], 5.0)
    assert np.allclose(cs["data"]["huglin"]["storico"]["media"], b + 50 + 1.5)       # sesto indice (j = 5): + 50
    assert np.allclose(cs["data"]["HDD_eurostat"]["storico"]["media"], (b + 1.5) * 10)
    # unita in italiano
    unita = {k: u for k, _, u in cs["vars"]}
    assert unita["TX90p"] == "%" and unita["EHF_max"] == "°C²" and unita["huglin"] == "°C giorno" and unita["aridity_index"] == ""


def test_senza_indici_nuovi_il_comportamento_resta_quello_di_prima():
    cs = G.cell_stats(_res_manuale(), include_hourly=False)
    assert {k for k, _, _ in cs["vars"]} == {"tmean", "HDD_eurostat", "CDD_eurostat"}


def test_la_maschera_si_applica_anche_agli_indici_nuovi():
    r = _res_manuale()
    r["mask"] = xr.DataArray(np.array([[1, 0, 1], [1, 1, 0]]), dims=("latitude", "longitude"), coords={"latitude": [41.8, 41.85], "longitude": [12.4, 12.45, 12.5]})
    cs = G.cell_stats(r, include_hourly=False, indici_nuovi=_nuovi_manuale())
    v = cs["data"]["TX90p"]["storico"]["media"]
    assert np.isnan(v[0, 1]) and np.isnan(v[1, 2]) and np.isfinite(v[0, 0])


def test_etichette_italiane_e_descrizione_per_ogni_indice():
    for k in IN.ETICHETTE:
        assert LB.var_label(k) != k and G._etichetta_breve(k) == IN.NOMI_BREVI[k]
        assert G._descrizione(k) == IN.ETICHETTE[k] and len(G._etichetta_breve(k)) < len(IN.ETICHETTE[k]) + 1
    assert G._descrizione("tmean") == "" and G._etichetta_breve("tmean") == LB.var_label("tmean") != "tmean"


def test_html_ha_un_gruppo_per_famiglia_e_la_descrizione_nella_legenda():
    cs = G.cell_stats(_res_manuale(), include_hourly=False, indici_nuovi=_nuovi_manuale())
    h = G.make_stat_map_html(cs)
    dati = re.search(r"var DATA = (\{.*?\}), CELLS", h, re.S).group(1)
    import json
    d = json.loads(dati)
    assert {m["group"] for m in d["meta"].values()} == {"Indicatori annuali", "Gradi-giorno (Eurostat)", "ETCCDI: temperatura", "ETCCDI: precipitazione", "Ondate di calore: EHF",
                                                        "Ondate di calore: Lancet Countdown", "Aridita e bilancio idrico", "Accumulo termico stagionale: Winkler e Huglin"}
    assert d["meta"]["TX90p"]["label"] == "TX90p: giorni caldi" and "90° percentile" in d["meta"]["TX90p"]["desc"] and d["meta"]["tmean"]["desc"] == ""
    assert "m.desc" in h


# ---------------------------------------------------------------- indici_per_mappa
class _Falso:
    def __init__(self, esito=None, errore=None):
        self.n, self.esito, self.errore = 0, esito, errore

    def __call__(self, clim, **kw):
        self.n += 1
        self.kw = kw
        if self.errore:
            raise self.errore
        return self.esito


def test_indici_per_mappa_riusa_quelli_della_6c_senza_calcolare():
    f = _Falso({"x": 1})
    r = G.indici_per_mappa(_res_manuale(), indici_nuovi={"gia": 1}, calcola=f)
    assert r["indici"] == {"gia": 1} and r["origine"] == "cella 6c" and f.n == 0


def test_indici_per_mappa_disattivata_o_troppo_costosa_avvisa_e_non_calcola():
    f = _Falso({"x": 1})
    r = G.indici_per_mappa(_res_manuale(), abilita=False, calcola=f)
    assert r["indici"] is None and r["origine"] == "non calcolati" and "INDICI_NELLA_MAPPA" in r["avviso"] and f.n == 0
    r = G.indici_per_mappa(_res_manuale(), max_s=1.0, calcola=f)
    assert r["indici"] is None and "saltati" in r["avviso"] and f.n == 0 and r["stima_s"] == pytest.approx(45.0 + 0.01 * 6 * 8)


def test_indici_per_mappa_calcola_una_volta_e_passa_i_parametri_e_gestisce_errori():
    f = _Falso({"x": 1})
    r = G.indici_per_mappa(_res_manuale(), calcola=f, base_inizio=2000, lancet_min_giorni=3)
    assert r["indici"] == {"x": 1} and r["origine"] == "calcolati" and f.n == 1 and f.kw == {"base_inizio": 2000, "lancet_min_giorni": 3}
    r = G.indici_per_mappa(_res_manuale(), calcola=_Falso(errore=ValueError("base non valida")))
    assert r["indici"] is None and "ValueError: base non valida" in r["avviso"] and r["origine"] == "non calcolati"


def test_stima_non_calcolabile_e_none():
    assert G.stima_indici_s({}) is None


# ---------------------------------------------------------------- con gli indici veri su dati sintetici
@pytest.fixture(scope="module")
def res_vero():
    rh, rf = TG._raw(2010, 2013, 0.0, 1), TG._raw(2030, 2033, 3.0, 2)
    return {"raw_h": rh, "raw_f": rf, "ind_h": E.compute_indicators(rh), "ind_f": E.compute_indicators(rf), "mask": None, "windows": ((2010, 2013), (2030, 2033))}


def test_indici_veri_arrivano_nel_selettore_con_etichette_italiane(res_vero):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        r = G.indici_per_mappa(res_vero, base_inizio=2010, base_fine=2013)
    assert r["origine"] == "calcolati" and r["indici"] is not None
    cs = G.cell_stats(res_vero, indici_nuovi=r["indici"])
    chiavi = {k for k, _, _ in cs["vars"]}
    assert set(IN.ETICHETTE) <= chiavi and {"HDD_eurostat", "CDD_eurostat"} <= chiavi
    for k, g, u in cs["vars"]:
        assert LB.var_label(k) != k or g == G.G_ANN, k
    # i valori per cella coincidono con la media degli anni dell'indice calcolato
    ref = r["indici"]["ind_h"]["DTR"].sel(year=slice(2010, 2013)).mean("year").transpose("latitude", "longitude").values
    assert np.allclose(cs["data"]["DTR"]["storico"]["media"], ref, equal_nan=True)
    # il calcolo non cambia i risultati degli altri indicatori
    base = G.cell_stats(res_vero)
    for k in base["data"]:
        assert np.allclose(cs["data"][k]["storico"]["media"], base["data"][k]["storico"]["media"], equal_nan=True)


# ---------------------------------------------------------------- browser reale
@saltare
def test_browser_selettore_con_famiglie_legenda_e_download(tmp_path):
    import html as _h
    from playwright.sync_api import sync_playwright
    cs = G.cell_stats(_res_manuale(), include_hourly=False, indici_nuovi=_nuovi_manuale())
    p = G.save_stat_map(cs, tmp_path / "m.html", title="Prova indici")
    page = p.read_text(encoding="utf-8")
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        try:
            pg = b.new_context(accept_downloads=True, viewport={"width": 1300, "height": 800}).new_page()
            errori = []
            pg.on("pageerror", lambda e: errori.append(str(e)))
            import test_mappa_web as TW
            pg.route(re.compile(r".*(arcgisonline|tile\.openstreetmap)\..*"), lambda r: r.fulfill(status=200, body=TW._TILE, headers={"content-type": "image/png", "access-control-allow-origin": "*"}))
            pg.set_content('<body style="margin:0"><iframe id="f" sandbox="allow-scripts allow-same-origin allow-downloads" srcdoc="' + _h.escape(page, quote=True)
                           + '" width="100%" height="760" style="border:0"></iframe></body>')
            pg.wait_for_selector("#f")
            fr = None
            for _ in range(50):
                fs = [f for f in pg.frames if f != pg.main_frame]
                if fs:
                    fr = fs[0]
                    break
                pg.wait_for_timeout(100)
            fr.wait_for_selector("#selv", timeout=30000)
            fr.wait_for_function("() => document.querySelector('[class*=Screenshoter]')", timeout=30000)
            gruppi = fr.evaluate("() => Array.from(document.querySelectorAll('#selv optgroup')).map(g => g.label)")
            assert gruppi == ["Indicatori annuali", "Gradi-giorno (Eurostat)", "ETCCDI: temperatura", "ETCCDI: precipitazione", "Ondate di calore: EHF",
                              "Ondate di calore: Lancet Countdown", "Aridita e bilancio idrico", "Accumulo termico stagionale: Winkler e Huglin"]
            assert fr.evaluate("document.getElementById('edh-err').style.display") in ("", "none")
            fr.select_option("#selv", "TX90p")
            testo = fr.locator(".legend").inner_text()
            assert "TX90p: giorni caldi" in testo and "90° percentile" in testo
            with pg.expect_download(timeout=30000) as d:
                fr.click("#dl-csv")
            assert d.value.suggested_filename.startswith("TX90p_")
            with pg.expect_download(timeout=30000) as d:
                fr.locator("[class*=Screenshoter]").first.click()
            out = tmp_path / "g.png"
            d.value.save_as(str(out))
            assert out.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n" and out.stat().st_size > 3000 and errori == []
        finally:
            b.close()


# ---------------------------------------------------------------------------------------------------------------
# Classi per cella (regione Winkler, classe UNEP): classe sulla media di finestra, mai media di classi
# ---------------------------------------------------------------------------------------------------------------
def _nuovi_classi():
    """Un solo cella 'critica' (indice 0) con valori che alternano tra gli anni: la classe della media differisce dalla media delle classi."""
    def ds(anni, gdd, et0, cwb):
        d = xr.Dataset(coords={"year": anni, "latitude": [41.8, 41.85], "longitude": [12.4, 12.45, 12.5]})
        for k, v in (("GDD_winkler", gdd), ("et0_hargreaves", et0), ("cwb", cwb)):
            a = np.zeros((len(anni), 2, 3))
            for i in range(len(anni)):
                a[i] = v[i % 2]
            d[k] = (("year", "latitude", "longitude"), a)
        return d
    # GDD: anni alternati 1000 e 2300 -> media 1650 (regione II); la media dei codici darebbe la III
    # ET0 alternata 500 e 1500 con P = 450 costante (cwb = P - ET0): rapporto delle medie 450/1000 = 0,45 (semiarido); la media dei rapporti (0,9 e 0,3) = 0,6 darebbe subumido secco
    h = ds([2010, 2011, 2012, 2013], (1000.0, 2300.0), (500.0, 1500.0), (-50.0, -1050.0))
    f = ds([2030, 2031, 2032, 2033], (2300.0, 2300.0), (1000.0, 1000.0), (-550.0, -550.0))
    return {"ind_h": h, "ind_f": f, "base": {}}


def test_cell_stats_classi_sulla_media_con_valori_a_mano():
    res = _res_manuale()
    cs = G.cell_stats(res, include_hourly=False, indici_nuovi=_nuovi_classi())
    chiavi = [k for k, _, _ in cs["vars"]]
    assert "winkler_class" in chiavi and "aridity_class" in chiavi
    w, a = cs["data"]["winkler_class"], cs["data"]["aridity_class"]
    assert (w["storico"]["media"] == 1).all() and (w["futuro"]["media"] == 4).all() and (w["differenza"]["media"] == 3).all()      # II -> V
    assert (a["storico"]["media"] == 2).all() and (a["futuro"]["media"] == 2).all() and (a["differenza"]["minimo"] == 0).all()    # semiarido in entrambe le finestre
    for s in G.STATS:                                  # la statistica scelta non cambia la classe
        assert (w["storico"][s] == w["storico"]["media"]).all()
    assert cs["classi"]["aridity_class"]["freq"]["storico"] == [0.0, 0.0, 100.0, 0.0, 0.0] and cs["classi"]["winkler_class"]["freq"]["futuro"][4] == 100.0
    assert cs["classi"]["aridity_class"]["nomi"][2].startswith("Semiarido") and cs["classi"]["aridity_class"]["media"]["storico"] == 2
    assert [g for k, g, _ in cs["vars"] if k == "aridity_class"] == ["Aridita e bilancio idrico"]


def test_html_classi_ha_legenda_a_classi_e_frequenze():
    cs = G.cell_stats(_res_manuale(), include_hourly=False, indici_nuovi=_nuovi_classi())
    html = G.make_stat_map_html(cs, title="t")
    assert "Classe UNEP di arid" in html and "Regione Winkler" in html      # il JSON dei dati e in ASCII (aridit\u00e0)
    assert "mai media di classi" in html and "drawClassLegend" in html and '"classi": {"nomi"' in html
    assert "aridity_class" not in re.findall(r'<option[^>]*>([^<]*)</option>', html)      # nel selettore solo il nome italiano


def test_browser_classi_legenda_a_classi_colori_e_differenza(tmp_path):
    import html as _h
    from playwright.sync_api import sync_playwright
    cs = G.cell_stats(_res_manuale(), include_hourly=False, indici_nuovi=_nuovi_classi())
    page = G.save_stat_map(cs, tmp_path / "c.html", title="Prova classi").read_text(encoding="utf-8")
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        try:
            pg = b.new_context(viewport={"width": 1300, "height": 800}).new_page()
            errori = []
            pg.on("pageerror", lambda e: errori.append(str(e)))
            import test_mappa_web as TW
            pg.route(re.compile(r".*(arcgisonline|tile\.openstreetmap)\..*"), lambda r: r.fulfill(status=200, body=TW._TILE, headers={"content-type": "image/png", "access-control-allow-origin": "*"}))
            pg.set_content('<body style="margin:0"><iframe id="f" sandbox="allow-scripts allow-same-origin" srcdoc="' + _h.escape(page, quote=True) + '" width="100%" height="760" style="border:0"></iframe></body>')
            pg.wait_for_selector("#f")
            fr = None
            for _ in range(50):
                fs = [f for f in pg.frames if f != pg.main_frame]
                if fs:
                    fr = fs[0]
                    break
                pg.wait_for_timeout(100)
            fr.wait_for_selector("#selv", timeout=30000)
            fr.select_option("#selv", "aridity_class")
            fr.select_option("#selp", "storico")
            testo = fr.locator(".legend").inner_text()
            assert "Classe UNEP di aridità" in testo and "Semiarido" in testo and "100.0" in testo and "mai media di classi" in testo and "Iperarido" in testo
            colori = fr.evaluate("() => Array.from(document.querySelectorAll('path.leaflet-interactive')).map(p => p.getAttribute('fill')).filter(c => c && c !== 'none')")
            assert colori and set(colori) == {"#f6e8c3"}                  # tutte le celle semiaride: terzo colore della scala UNEP
            fr.select_option("#selp", "differenza")
            testo = fr.locator(".legend").inner_text()
            assert "numero di classi" in testo and "% celle" not in testo
            fr.select_option("#selv", "winkler_class")
            fr.select_option("#selp", "futuro")
            assert "Regione V" in fr.locator(".legend").inner_text() and errori == []
        finally:
            b.close()


@saltare
def test_browser_strati_per_zona_attivabili_con_legenda(tmp_path):
    import html as _h
    import edh_sentinel_analisi as SN
    from playwright.sync_api import sync_playwright
    from shapely.geometry import box
    import geopandas as gpd
    import pandas as pd
    import numpy as np
    cs = G.cell_stats(_res_manuale(), include_hourly=False, indici_nuovi=_nuovi_manuale())
    lat0, lon0 = float(np.min(cs["lat"])), float(np.min(cs["lon"]))
    z = gpd.GeoDataFrame({"zone_id": ["A", "B"]}, geometry=[box(lon0, lat0, lon0 + 0.02, lat0 + 0.02), box(lon0 + 0.02, lat0, lon0 + 0.04, lat0 + 0.02)], crs=4326)
    z = SN.aggiungi_a_zone(z, pd.DataFrame({"ndvi_estivo": [0.3, np.nan], "lst_giorno_c": [38.0, 42.0]}, index=pd.Index(["A", "B"], name="zone_id")))
    page = G.save_stat_map(cs, tmp_path / "m.html", gdf_user=z, title="Prova strati", zone_layers=SN.strati_zone(z)).read_text(encoding="utf-8")
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        try:
            pg = b.new_context(viewport={"width": 1300, "height": 800}).new_page()
            errori = []
            pg.on("pageerror", lambda e: errori.append(str(e)))
            import test_mappa_web as TW
            pg.route(re.compile(r".*(arcgisonline|tile\.openstreetmap)\..*"), lambda r: r.fulfill(status=200, body=TW._TILE, headers={"content-type": "image/png", "access-control-allow-origin": "*"}))
            pg.set_content('<body style="margin:0"><iframe id="f" sandbox="allow-scripts allow-same-origin allow-downloads" srcdoc="' + _h.escape(page, quote=True) + '" width="100%" height="760" style="border:0"></iframe></body>')
            pg.wait_for_selector("#f")
            fr = None
            for _ in range(50):
                fs = [f for f in pg.frames if f != pg.main_frame]
                if fs:
                    fr = fs[0]
                    break
                pg.wait_for_timeout(100)
            fr.wait_for_selector("#selv", timeout=30000)
            etich = "Zone: " + SN.ETICHETTE["sat_lst_giorno_c"]
            lab = fr.locator(".leaflet-control-layers-overlays label", has_text=etich)
            assert lab.count() == 1
            assert fr.locator(".legend:visible", has_text="Osservazione satellitare").count() == 0       # spento di default
            lab.locator("input").check()
            fr.wait_for_selector(".legend:visible", timeout=10000)
            assert "valore per zona" in fr.locator(".legend:visible").last.inner_text() and SN.ETICHETTE["sat_lst_giorno_c"] in fr.locator(".legend:visible").last.inner_text()
            lab.locator("input").uncheck()
            assert fr.locator(".legend:visible", has_text="valore per zona").count() == 0
            assert fr.evaluate("document.getElementById('edh-err').style.display") in ("", "none")
            assert not errori
        finally:
            b.close()
