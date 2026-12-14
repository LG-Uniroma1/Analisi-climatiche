# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""edh_mappe_esposizione, raccolta degli strati (parametro `strati`) e sezione del report. Solo dati sintetici: nessuna rete, nessun servizio ISTAT, Overture, Overpass, ISPRA o Copernicus."""
import numpy as np
import pandas as pd
import geopandas as gpd
import pytest
import xarray as xr
from docx import Document
from shapely.geometry import Point, box

import edh_mappe_esposizione as ME

W, S, E, N = 12.40, 41.80, 12.60, 41.95


def _zones():
    z = gpd.GeoDataFrame({"zone_id": ["A", "B"], "popolazione": [1200.0, 800.0], "densita_ab_km2": [5000.0, 3000.0], "anziani_pct": [22.0, 15.5],
                          "impermeabilizzazione_pct": [60.0, 35.0], "verde_pct": [10.0, 30.0], "funzioni_sensibili": [3.0, 0.0]},
                         geometry=[box(W, S, 12.5, N), box(12.5, S, E, N)], crs=4326)
    z.attrs["sensitive_report"] = {"Ministero": 1, "OSM": 1, "OSM_duplicati_scartati": 0}
    z.attrs["funzioni_sensibili_stato"] = {"ospedali_ministero": {"stato": "ok", "n": 1}}
    z.attrs["fonti_dati_aperti"] = {"demografia": "ISTAT sintetico", "impermeabilizzazione": "raster di prova", "verde": None}
    return z


def _census():
    g = gpd.GeoDataFrame({"pop_tot": [1000.0, 0.0, 500.0], "pop_65p": [200.0, 0.0, 50.0]},
                         geometry=[box(W, S, 12.5, 41.9), box(12.5, S, E, 41.9), box(W, 41.9, E, N)], crs=4326)
    return g


def _ufficiali():
    return gpd.GeoDataFrame({"categoria": ["ospedale", "scuola"], "nome": ["Ospedale Alfa", pd.NA], "fonte_dato": ["Ministero", "MIM"]},
                            geometry=[Point(12.45, 41.85), Point(12.55, 41.9)], crs=4326)


def _osm():
    return gpd.GeoDataFrame({"categoria": ["struttura_anziani"], "osm_id": ["node/1"], "nome": [None]}, geometry=[Point(12.5, 41.88)], crs=4326)


def _raster(crs_epsg=32633):
    from pyproj import Transformer
    t = Transformer.from_crs(4326, crs_epsg, always_xy=True)
    x0, y1 = t.transform(W, N)
    x1, y0 = t.transform(E, S)
    xs = np.linspace(x0 - 200, x1 + 200, 40)
    ys = np.linspace(y1 + 200, y0 - 200, 30)   # y decrescente come nei GeoTIFF
    v = np.tile(np.linspace(0, 100, len(xs)), (len(ys), 1))
    return xr.DataArray(v, dims=("y", "x"), coords={"y": ys, "x": xs}), crs_epsg


def _suolo():
    from pyproj import Transformer
    x0, y1 = Transformer.from_crs(4326, 32633, always_xy=True).transform(W, N)
    codes = np.zeros((300, 400), dtype=np.uint8)
    codes[:100, :100] = 1
    codes[100:150, 100:200] = 3
    codes[200:, 300:] = 6
    return {"codes": codes, "x0": x0, "y_top": y1, "res": 40.0, "crs": 32633}


def _strati():
    return {"istat": _census(), "funzioni_ufficiali": _ufficiali(), "osm": _osm(), "impermeabilizzazione": _raster(), "verde": _raster()}


def test_sezioni_istat_densita_e_anziani_a_mano():
    g = ME.sezioni_istat(_census())
    a = gpd.GeoSeries([box(W, S, 12.5, 41.9)], crs=4326).to_crs(3035).area.iloc[0] / 1e6
    assert g["densita_ab_km2"].iloc[0] == pytest.approx(1000.0 / a)
    assert g["anziani_pct"].iloc[0] == pytest.approx(20.0) and g["anziani_pct"].iloc[2] == pytest.approx(10.0)
    assert np.isnan(g["anziani_pct"].iloc[1]) and g["densita_ab_km2"].iloc[1] == 0.0
    assert ME.sezioni_istat(None) is None and ME.sezioni_istat(pd.DataFrame({"pop_tot": [1]})) is None


def test_punti_funzioni_unisce_ufficiali_e_osm_senza_nomi():
    g = ME.punti_funzioni(_ufficiali(), _osm())
    assert len(g) == 3 and set(g["fonte_dato"]) == {"Ministero", "MIM", "OpenStreetMap"}
    assert g["nome"].isna().sum() == 2 and g.crs.to_epsg() == 4326
    assert ME.punti_funzioni(None, None) is None and ME.punti_funzioni(_ufficiali().iloc[0:0], None) is None
    solo_osm = ME.punti_funzioni(None, _osm())
    assert len(solo_osm) == 1


def test_ricampionamento_rispetta_i_valori_e_i_bordi():
    da, crs = _raster()
    ov = ME.overlay_da(da, crs, "Prova", max_px=60)
    v = ov["valori"]
    w, s, e, n = ov["bounds"]
    assert w < W and e > E and s < S and n > N
    assert max(v.shape) <= 60 and np.isfinite(v).sum() > 0.5 * v.size
    # il valore cresce da sinistra a destra (0 -> 100) come nel raster di partenza
    riga = v[v.shape[0] // 2]
    ok = riga[np.isfinite(riga)]
    assert ok[0] < 10 and ok[-1] > 90 and np.all(np.diff(ok) >= -1e-9)


def test_ricampionamento_con_y_crescente_e_fuori_estensione():
    x = np.array([0.0, 10.0, 20.0]); y = np.array([0.0, 10.0])
    v, b = ME._ricampiona(x, y, np.array([[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]]), 3857, max_px=10)
    assert np.nanmin(v) >= 1.0 and np.nanmax(v) <= 6.0
    with pytest.raises(ValueError):
        ME._ricampiona(x, y, np.ones((3, 3)), 3857)


def test_overlay_suolo_solo_classi_di_consumo_e_colori():
    ov = ME.overlay_suolo(_suolo(), max_px=120)
    vals = set(np.unique(ov["valori"][np.isfinite(ov["valori"])]))
    assert vals <= {1.0, 3.0} and 1.0 in vals and 3.0 in vals       # la classe 6 (serre) non e consumo: trasparente
    img = ME.rgba(ov)
    assert img.dtype == np.uint8 and img.shape[2] == 4
    assert (img[..., 3] > 0).sum() == np.isfinite(ov["valori"]).sum()
    assert tuple(img[np.isclose(ov["valori"], 1.0)][0][:3]) == (245, 122, 122)


def test_rgba_trasparente_dove_nan_e_scala_continua():
    ov = {"valori": np.array([[0.0, 100.0], [np.nan, 50.0]]), "vmin": 0.0, "vmax": 100.0, "cmap": "viridis"}
    img = ME.rgba(ov, alpha=200)
    assert img[1, 0, 3] == 0 and img[0, 0, 3] == 200 and img[0, 0, :3].tolist() != img[0, 1, :3].tolist()


def test_prepara_strati_completo_e_con_strati_mancanti():
    st = ME.prepara_strati(_zones(), _strati(), suolo=_suolo(), max_px=80)
    assert all(ME.disponibilita(st).values()) and st["errori"] == []
    c = ME.conteggi(st)
    assert set(c["Categoria"]) == {"Ospedali", "Scuole", "Strutture per anziani"} and c["N"].sum() == 3
    vuoto = ME.prepara_strati(_zones(), None)
    assert not any(ME.disponibilita(vuoto).values()) and vuoto["errori"] == [] and len(ME.conteggi(vuoto)) == 0
    assert vuoto["zone"] is not None


def test_prepara_strati_errore_in_uno_strato_non_blocca_gli_altri():
    s = _strati()
    s["verde"] = "non un raster"
    st = ME.prepara_strati(_zones(), s, max_px=50)
    assert st["verde"] is None and any(e.startswith("verde:") for e in st["errori"])
    assert st["istat"] is not None and st["impermeabilizzazione"] is not None


def test_mappa_interattiva_contiene_livelli_e_punti():
    st = ME.prepara_strati(_zones(), _strati(), suolo=_suolo(), max_px=60)
    m = ME.mappa_interattiva(st)
    html = m.get_root().render()
    for nome in ("ISTAT: densita di popolazione", "ISTAT: anziani 65+ (%)", "Ospedali (1)", "Scuole (1)", "Strutture per anziani (1)",
                 "Impermeabilizzazione (%)", "Copertura arborea (%)", "Consumo di suolo 2024", "Zone di analisi"):
        assert nome in html, nome
    assert "Ospedale Alfa" in html and "senza nome" in html and "non prova l&#x27;assenza" in html or "non prova l'assenza" in html
    with pytest.raises(ValueError):
        ME.mappa_interattiva({"zone": None})


def test_mappa_interattiva_solo_zone():
    m = ME.mappa_interattiva(ME.prepara_strati(_zones(), None))
    assert "Zone di analisi" in m.get_root().render()


def test_png_tema_scrive_il_file_e_non_tocca_rcparams(tmp_path):
    import matplotlib
    prima = dict(matplotlib.rcParams)
    aperte = matplotlib.get_backend()
    st = ME.prepara_strati(_zones(), _strati(), suolo=_suolo(), max_px=60)
    p = ME.png_tema(st, "densita", tmp_path / "x" / "e.png", dpi=60)
    assert p.exists() and p.stat().st_size > 5000 and p.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert dict(matplotlib.rcParams) == prima and matplotlib.get_backend() == aperte


def test_tavola_a_sei_pannelli_eliminata_il_10_12_2026():
    """Niente piu esposizione.png combinato: ne la funzione, ne il parametro panoramica, ne la chiave `png` di salva_mappe, ne il parametro del notebook."""
    import inspect
    assert not hasattr(ME, "png_esposizione")
    assert "panoramica" not in inspect.signature(ME.salva_mappe).parameters
    import edh_config as CFG
    assert "ESPOSIZIONE_PANORAMICA" not in CFG.nomi() and "7c" not in CFG.SEZIONI


def test_salva_mappe_scrive_html_e_png_e_riferisce_gli_errori(tmp_path):
    st = ME.prepara_strati(_zones(), _strati(), max_px=50)
    out = ME.salva_mappe(st, tmp_path / "o", dpi=60)
    assert out["html"].exists() and "png" not in out and out["errori"] == []          # nessuna tavola a sei pannelli
    assert out["temi"] == ["densita", "anziani", "funzioni_sensibili", "impermeabilizzazione", "verde"]
    assert [p.name for p in out["png_temi"]] == [f"esposizione_{t}.png" for t in out["temi"]] and all(p.exists() for p in out["png_temi"])
    assert out["note"] == ["consumo_suolo: dato non disponibile, mappa saltata"]
    out2 = ME.salva_mappe({"errori": ["x: prova"]}, tmp_path / "o2")
    assert out2["html"] is None and out2["png_temi"] == [] and out2["errori"][0] == "x: prova" and len(out2["errori"]) == 2
    assert len(out2["note"]) == len(ME.TEMI)


def test_mappe_singole_per_tema_a_larghezza_utile_con_valori_in_didascalia(tmp_path):
    import edh_figure as F
    st = ME.prepara_strati(_zones(), _strati(), suolo=_suolo(), max_px=50)
    r = ME.png_temi(st, tmp_path, dpi=60, basemap=False)
    assert r["temi"] == list(ME.TEMI) and r["note"] == []
    m = {t: F.leggi_meta(p) for t, p in zip(r["temi"], r["png"])}
    for t, mm in m.items():
        assert mm["tipo"] == "mappa_esposizione" and mm["tema"] == t and mm["larghezza_cm"] == pytest.approx(F.LARGHEZZA_UTILE_CM, abs=0.01)
        assert mm["problemi_testo"] == 0 and mm["didascalia"].startswith(mm["titolo"])
    d = ME.sezioni_istat(_census())["anziani_pct"].dropna()
    assert m["anziani"]["statistiche"] == "sezioni" and m["anziani"]["dati_min"] == pytest.approx(d.min()) and m["anziani"]["dati_max"] == pytest.approx(d.max())
    assert "tra le sezioni di censimento da 10,00 a 20,00" in m["anziani"]["didascalia"]
    assert m["impermeabilizzazione"]["statistiche"] == "pixel" and "raster indicato" in m["impermeabilizzazione"]["titolo"]
    assert m["funzioni_sensibili"]["punti"] == {"Ospedali": 1, "Scuole": 1, "Strutture per anziani": 1}
    assert m["consumo_suolo"]["classi_presenti"] == ["Consumo permanente", "Consumo reversibile"]
    assert "classi presenti: Consumo permanente, Consumo reversibile" in ME.didascalia_png(r["png"][-1])
    assert "punti mostrati: ospedali 1, scuole 1, strutture per anziani 1" in ME.didascalia_png(r["png"][2])
    with pytest.raises(ValueError):
        ME.spec_tema(st, "nessuno")


def test_senza_raster_hrl_il_proxy_ispra_e_mostrato_per_pixel(tmp_path):
    """Proxy ISPRA con il raster del consumo di suolo in memoria: la mappa mostra i pixel di consumo permanente (classi 1 e 2), non un colore per zona;
    la quota per zona resta nella tabella e la didascalia dichiara il passo mostrato."""
    import edh_figure as F
    st = ME.prepara_strati(_zones_proxy(), None, suolo=_suolo(), max_px=40)
    assert st["impermeabilizzazione"] is None and st["impermeabilizzazione_stato"]["stato"] == "proxy"
    assert st["impermeabilizzazione_stato"]["testo"].startswith("Impermeabilizzazione: consumo di suolo ISPRA 2024 (proxy). Non e un errore")
    d = ME.spec_tema(st, "impermeabilizzazione")
    assert d["tipo"] == "classi" and set(d["overlay"]["classi"]) == {1, 2}
    assert set(np.unique(d["overlay"]["valori"][np.isfinite(d["overlay"]["valori"])])) <= {1.0, 2.0}
    p = ME.png_tema(st, "impermeabilizzazione", tmp_path / "i.png", dpi=50, basemap=False)
    m = F.leggi_meta(p)
    assert m["titolo"].startswith("Impermeabilizzazione: consumo di suolo ISPRA 2024 (proxy)") and m["legenda"] == "classi"
    assert "SNPA/ISPRA" in m["nota"] and "nella tabella" in m["nota"] and m["res_mostrata_m"] > 0
    assert "pixel di circa" in ME.didascalia_png(p) and "ripiego" in ME.didascalia_png(p)
    assert "raster non indicato" not in json_testi(p)


def test_senza_nessun_raster_il_proxy_ispra_resta_per_zona(tmp_path):
    import edh_figure as F
    st = ME.prepara_strati(_zones_proxy(), None, suolo=None, max_px=40)
    p = ME.png_tema(st, "impermeabilizzazione", tmp_path / "i.png", dpi=50, basemap=False)
    m = F.leggi_meta(p)
    assert m["titolo"] == "Impermeabilizzazione: consumo di suolo ISPRA 2024 (proxy)" and m["statistiche"] == "zone"
    assert m["dati_min"] == pytest.approx(35.0) and m["dati_max"] == pytest.approx(60.0) and "SNPA/ISPRA" in m["nota"]


def json_testi(p):
    import json
    import edh_figure as F
    return json.dumps(F.leggi_meta(p), ensure_ascii=False)


def test_tabella_esposizione_formato_italiano_e_colonne_mancanti():
    t = ME.tabella_esposizione(_zones())
    assert list(t.columns)[:3] == ["Zona", "Popolazione", "Densita (ab/km2)"]
    assert t["Anziani 65+ (%)"].tolist() == ["22,0", "15,5"] and t["Popolazione"].iloc[0] == "1 200"
    z = _zones().drop(columns=["verde_pct", "anziani_pct"])
    assert "Verde (%)" not in ME.tabella_esposizione(z).columns
    assert ME.tabella_esposizione(gpd.GeoDataFrame({"zone_id": ["A"]}, geometry=[Point(0, 0)], crs=4326)).empty


def _docx_testi(path):
    d = Document(path)
    return d, [p.text for p in d.paragraphs]


def test_add_section_scrive_titolo_tabella_figura_e_limiti(tmp_path):
    st = ME.prepara_strati(_zones(), _strati(), max_px=50)
    png = ME.png_tema(st, "densita", tmp_path / "e.png", dpi=60)
    doc = Document()
    state = {"fig": 0}
    assert ME.add_section(doc, state, 7, _zones(), [png], strati=st) == 7
    f = tmp_path / "s.docx"
    doc.save(f)
    d, testi = _docx_testi(f)
    assert "7. Dati di esposizione e vulnerabilità" in testi
    n_poi = int(st["funzioni"]["categoria"].isin(list(ME.CATEGORIE)).groupby(st["funzioni"]["categoria"]).any().sum())    # una mappa per categoria con punti
    assert state["fig"] == 1 + n_poi and any(t.startswith("Figura 1. Densit") for t in testi)
    celle = [c.text for t in d.tables for r in t.rows for c in r.cells]
    assert "Zona" in celle and "22,0" in celle and "Ospedali" in celle and "OpenStreetMap" in celle
    assert any("non prova l'assenza" in t or "conteggio zero non prova" in t for t in testi)
    assert any(t.startswith("Fonti dichiarate dall'elaborazione: demografia: ISTAT sintetico") for t in testi)


def test_add_section_senza_png_lo_dichiara(tmp_path):
    doc = Document()
    ME.add_section(doc, {"fig": 0}, 3, _zones(), [])
    assert any("nessun PNG di esposizione" in p.text for p in doc.paragraphs)


def test_build_report_sezione_solo_se_richiesta(tmp_path, monkeypatch):
    import test_report_layout as T
    import edh_report_layout as RL
    T._fake_modules(monkeypatch)
    st = ME.prepara_strati(_zones(), _strati(), max_px=40)
    png = ME.png_tema(st, "densita", tmp_path / "e.png", dpi=50)
    z = _zones()
    out = T._out(tmp_path)
    out["zones"] = z
    senza = RL.build_report(out, tmp_path / "a" / "r.docx", images_dir=tmp_path / "i", png_dir=tmp_path / "p")
    con = RL.build_report(out, tmp_path / "b" / "r.docx", images_dir=tmp_path / "i", png_dir=tmp_path / "p", esposizione_png=png, esposizione_strati=st)
    h0 = [p.text for p in Document(senza).paragraphs if p.style.name == "Heading 1"]
    h1 = [p.text for p in Document(con).paragraphs if p.style.name == "Heading 1"]
    assert not any("esposizione" in h.lower() for h in h0)
    k = [i for i, h in enumerate(h1) if "esposizione e vulnerabilità" in h]
    assert len(k) == 1 and h1[k[0] + 1].split(".")[1].strip().startswith("Criticità per l'adattamento")
    assert [h.split(". ", 1)[1] for h in h1 if h[0].isdigit() and "esposizione" not in h.lower()][:3] == [h.split(". ", 1)[1] for h in h0 if h[0].isdigit()][:3]
    assert int(h1[k[0]].split(".")[0]) == int(h0[k[0]].split(".")[0]) and len(h1) == len(h0) + 1


# ---------------------------------------------------------------- raccolta degli strati nel flusso di arricchimento
def test_enrich_zones_open_riempie_strati_senza_cambiare_il_risultato(monkeypatch):
    import edh_open_data as O
    import edh_pipeline as P
    monkeypatch.setattr(P, "enrich_zones_socio", lambda zones, census, *a, **k: zones.assign(imp=1.0))
    da, crs = _raster()
    kw = dict(use_osm=True, impervious=da, tree_cover=da, raster_crs=crs)
    monkeypatch.setattr(O, "osm_fetch", lambda zones, **k: _osm())
    monkeypatch.setattr("edh_socio.raster_zonal_mean", lambda da, zones, crs, valid_range=None: pd.Series([1.0] * len(zones), index=zones.index), raising=False)
    senza = O.enrich_zones_open(_zones(), _census(), **kw)
    st = {}
    con = O.enrich_zones_open(_zones(), _census(), strati=st, **kw)
    pd.testing.assert_frame_equal(pd.DataFrame(senza.drop(columns="geometry")), pd.DataFrame(con.drop(columns="geometry")))
    assert senza.attrs["fonti_dati_aperti"].keys() == con.attrs["fonti_dati_aperti"].keys()
    assert set(st) == {"istat", "osm", "impermeabilizzazione", "impermeabilizzazione_origine", "verde"} and st["impermeabilizzazione_origine"] == "DataArray"
    assert st["impermeabilizzazione"][1] == crs and st["impermeabilizzazione"][0].dims == ("y", "x")
    assert "strati" not in con.attrs and "istat" not in con.attrs
    st2 = {}
    O.enrich_zones_open(_zones(), _census(), use_osm=False, strati=st2)
    assert set(st2) == {"istat"}


def test_enrich_zones_complete_passa_strati_solo_se_richiesto(monkeypatch):
    import edh_sensibili as SS
    import edh_open_data as O
    visti = []

    def finto(zones, census, **kw):
        visti.append(kw)
        if kw.get("strati") is not None:
            kw["strati"]["istat"] = census
        return zones.assign(funzioni_sensibili=1.0)

    off = ME.punti_funzioni(_ufficiali())
    monkeypatch.setattr(SS, "funzioni_sensibili", lambda *a, **k: (off, {"ospedali_ministero": {"stato": "ok", "n": 1}}, None))
    monkeypatch.setattr(O, "enrich_zones_open", finto, raising=False)
    out1, _ = SS.enrich_zones_complete(_zones(), "censimento", istat=["058091"])
    st = {}
    out2, _ = SS.enrich_zones_complete(_zones(), "censimento", istat=["058091"], strati=st)
    assert "strati" not in visti[0] and visti[1]["strati"] is st
    assert st["funzioni_ufficiali"] is off and st["istat"] == "censimento"
    pd.testing.assert_frame_equal(pd.DataFrame(out1.drop(columns="geometry")), pd.DataFrame(out2.drop(columns="geometry")))


# ---------------------------------------------------------------- impermeabilizzazione vera (raster HRL) e ripiego sul proxy
def _raster_hrl(crs_epsg=32633, fascia=1):
    """Raster sintetico con la codifica HRL Imperviousness Density: 0, 1-100, 254 (non classificabile), 255 (fuori area)."""
    da, crs = _raster(crs_epsg)
    v = np.full(da.shape, 40.0)
    v[:, : da.shape[1] // 2] = 80.0           # meta ovest (zona A) 80 %
    v[:fascia, :] = 254.0                     # fascia nord non classificabile
    v[-fascia:, :] = 255.0                    # fascia sud fuori area
    v[10:12, 30:32] = 0.0                     # alcuni pixel non impermeabili (0 e un valore valido)
    return da.copy(data=v), crs


def _zones_proxy():
    z = _zones()
    z["consumo_permanente_pct"] = [55.0, 30.0]
    z.attrs["fonti_dati_aperti"] = {"demografia": "ISTAT sintetico", "impermeabilizzazione": None, "verde": None}
    z.attrs["impermeabilizzazione_fonte"] = "proxy: " + ME.FONTE_PROXY
    return z


def test_overlay_da_valid_range_toglie_i_codici_254_255():
    da, crs = _raster_hrl()
    grezzo = ME.overlay_da(da, crs, "x", max_px=60)
    ok = ME.overlay_da(da, crs, "x", max_px=60, valid_range=(0, 100))
    assert np.nanmax(grezzo["valori"]) == 255.0                 # senza intervallo i codici finirebbero dipinti come il massimo
    assert np.nanmax(ok["valori"]) <= 100.0 and np.nanmin(ok["valori"]) >= 0.0 and np.isfinite(ok["valori"]).sum() > 0
    assert ok["bounds"] == grezzo["bounds"]
    a = ME.rgba(ok)
    assert a[~np.isfinite(ok["valori"])][:, 3].max() == 0       # NaN trasparenti


def test_media_zonale_esclude_254_255_e_conta_lo_zero():
    import edh_socio as SO
    da, crs = _raster_hrl()
    z = _zones()
    t = SO.raster_zonal_mean(da, z, crs, valid_range=(0, 100))
    media = np.asarray(t["media"], dtype=float)
    assert np.all((media >= 0) & (media <= 100))                # nessun 254/255 nella media
    assert media[0] > media[1]                                  # zona ovest 80 %, zona est 40 %
    with pytest.warns(UserWarning, match="pixel validi"):       # troppi pixel 254/255: valore non calcolato, non contaminato dai codici
        t2 = SO.raster_zonal_mean(_raster_hrl(fascia=5)[0], z, crs, valid_range=(0, 100))
    assert np.isnan(np.asarray(t2["media"], dtype=float)).all()


def test_carica_impermeabilizzazione_mette_nan_ai_codici():
    da, crs = _raster_hrl()
    d, c = ME.carica_impermeabilizzazione(da, _zones(), crs=crs)
    v = d.values
    assert c == crs and not np.isin(v[np.isfinite(v)], [254, 255]).any() and np.isfinite(v).any() and np.isnan(v).any()
    assert (v[np.isfinite(v)] == 0).any()                       # lo zero resta valido
    with pytest.raises(ValueError):
        ME.carica_impermeabilizzazione(da, _zones())            # DataArray senza crs
    with pytest.raises(Exception):
        ME.carica_impermeabilizzazione("/percorso/inesistente.tif", _zones())


def test_stato_impermeabilizzazione_quattro_casi():
    ras = {"impermeabilizzazione": _raster_hrl()}
    assert ME.stato_impermeabilizzazione(_zones(), ras)["stato"] == "raster"
    assert ME.stato_impermeabilizzazione(_zones_proxy(), {})["stato"] == "proxy"
    s = ME.stato_impermeabilizzazione(_zones_proxy(), ras)
    assert s["stato"] == "proxy_con_raster_visualizzato" and "IMPERVIOUS_TIF_PATH" in s["testo"]
    z = _zones().drop(columns="impermeabilizzazione_pct")
    assert ME.stato_impermeabilizzazione(z, {})["stato"] == "assente"
    z2 = _zones(); z2.attrs.pop("fonti_dati_aperti")
    assert ME.stato_impermeabilizzazione(z2, {})["stato"] == "non_dichiarata"
    assert ME.stato_impermeabilizzazione(_zones(), {**ras, "impermeabilizzazione_origine": "/x/hrl.tif"})["origine"] == "/x/hrl.tif"


def test_prepara_strati_con_raster_indicato_e_ripiego_dichiarato():
    # raster usato nei calcoli: nome senza «non usato», overlay senza 254/255
    st = ME.prepara_strati(_zones(), {"impermeabilizzazione": _raster_hrl()}, suolo=_suolo(), max_px=60)
    assert st["impermeabilizzazione_stato"]["stato"] == "raster" and "non usato" not in st["impermeabilizzazione"]["nome"]
    assert np.nanmax(st["impermeabilizzazione"]["valori"]) <= 100.0 and "ripiego" not in st["suolo"]["nome"]
    # nessun raster, zone sul proxy: nessuno strato raster, il suolo e dichiarato come ripiego
    st = ME.prepara_strati(_zones_proxy(), None, suolo=_suolo(), max_px=60)
    assert st["impermeabilizzazione_stato"]["stato"] == "proxy" and st["impermeabilizzazione"] is None and "ripiego" in st["suolo"]["nome"] and st["errori"] == []
    # raster indicato solo per la visualizzazione (DataArray): letto, mostrato, ma dichiarato non usato nei calcoli
    da, crs = _raster_hrl()
    st = ME.prepara_strati(_zones_proxy(), None, suolo=_suolo(), max_px=60, impermeabilizzazione_tif=da, crs_impermeabilizzazione=crs)
    assert st["impermeabilizzazione_stato"]["stato"] == "proxy_con_raster_visualizzato" and "non usato nei calcoli" in st["impermeabilizzazione"]["nome"]
    assert np.nanmax(st["impermeabilizzazione"]["valori"]) <= 100.0
    # percorso illeggibile: errore dichiarato, ripiego sul proxy, le altre mappe restano
    st = ME.prepara_strati(_zones_proxy(), _strati() | {"impermeabilizzazione": None}, suolo=_suolo(), max_px=40, impermeabilizzazione_tif="/percorso/inesistente.tif")
    assert st["impermeabilizzazione"] is None and st["impermeabilizzazione_stato"]["stato"] == "proxy"
    assert any("impermeabilizzazione (raster indicato)" in e for e in st["errori"]) and st["istat"] is not None and st["suolo"] is not None
    # un raster gia presente negli strati ha la precedenza sul percorso
    st = ME.prepara_strati(_zones(), {"impermeabilizzazione": _raster_hrl()}, max_px=40, impermeabilizzazione_tif="/percorso/inesistente.tif")
    assert st["errori"] == [] and st["impermeabilizzazione"] is not None


def test_prepara_strati_dal_percorso_geotiff_se_rasterio_disponibile(tmp_path):
    rxr = pytest.importorskip("rioxarray")
    pytest.importorskip("rasterio")
    da, crs = _raster_hrl()
    f = tmp_path / "hrl.tif"
    d2 = da.astype("uint8").expand_dims(band=[1]).rio.write_crs(f"EPSG:{crs}")
    d2.rio.write_nodata(255).rio.to_raster(f)
    st = ME.prepara_strati(_zones_proxy(), None, max_px=40, impermeabilizzazione_tif=str(f))
    assert st["errori"] == [] and st["impermeabilizzazione"] is not None and np.nanmax(st["impermeabilizzazione"]["valori"]) <= 100.0
    assert st["impermeabilizzazione_stato"]["origine"] == str(f)


def test_mappa_png_e_sezione_dichiarano_la_fonte(tmp_path):
    for nome, zone, strati, tif, attesi in (
        ("raster", _zones().assign(consumo_permanente_pct=[55.0, 30.0]), {"impermeabilizzazione": _raster_hrl()}, None, ("raster indicato", "Consumo di suolo perm. (%)")),
        ("proxy", _zones_proxy(), None, None, ("Impermeabilizzazione: consumo di suolo ISPRA 2024 (proxy)", "ripiego")),
        ("misto", _zones_proxy(), None, _raster_hrl(), ("non usato nei calcoli", "IMPERVIOUS_TIF_PATH")),
    ):
        kw = {}
        if tif is not None:
            kw = dict(impermeabilizzazione_tif=tif[0], crs_impermeabilizzazione=tif[1])
        st = ME.prepara_strati(zone, strati, suolo=_suolo(), max_px=40, **kw)
        r = ME.salva_mappe(st, tmp_path / nome, screenshot=False, dpi=50)
        assert r["errori"] == [] and r["html"].exists() and "png" not in r and len(r["png_temi"]) >= 3
        html = r["html"].read_text(encoding="utf-8")
        assert attesi[0] in html or nome == "proxy"
        doc = Document()
        ME.add_section(doc, {"fig": 0}, 3, zone, r["png_temi"], st)
        testi = [p.text for p in doc.paragraphs] + [c.text for t in doc.tables for row in t.rows for c in row.cells]
        assert not any("raster non indicato" in t for t in testi)
        if nome == "proxy":
            assert any(t.startswith("Figura") and "consumo di suolo ISPRA 2024 (proxy)" in t for t in testi)
        assert any(t.startswith("Impermeabilizzazione: ") for t in testi), nome
        assert any(attesi[1] in t for t in testi), nome
        if nome == "raster":
            assert not any("ripiego dell'impermeabilizzazione" in t for t in testi)
        else:
            assert any("ripiego" in t for t in testi)


def test_risultati_esistenti_invariati_senza_raster():
    """Senza raster indicato prepara_strati ritorna le stesse chiavi di prima piu lo stato; gli strati gia noti non cambiano."""
    st = ME.prepara_strati(_zones(), _strati(), suolo=_suolo(), max_px=60)
    assert set(st) == {"zone", "errori", "istat", "funzioni", "impermeabilizzazione", "verde", "suolo", "impermeabilizzazione_stato"}
    assert all(ME.disponibilita(st).values())
    t0 = ME.tabella_esposizione(_zones())
    assert list(t0.columns) == ["Zona", "Popolazione", "Densita (ab/km2)", "Anziani 65+ (%)", "Impermeab. (%)", "Verde (%)", "Funzioni sensibili (n)"]


def _cella_nb(id_):
    import json
    from pathlib import Path
    nb = json.loads((Path(__file__).parent / "pipeline_unica_edh.ipynb").read_text(encoding="utf-8"))
    return next("".join(c["source"]) for c in nb["cells"] if c["id"] == id_)


def test_cella_7c_passa_il_percorso_del_raster_e_stampa_lo_stato(tmp_path, capsys):
    codice = _cella_nb("c7d000002")
    assert "impermeabilizzazione_tif=IMPERVIOUS_TIF" in codice and "Impermeabilizzazione:" in codice
    da, crs = _raster_hrl()
    g = {"RUN_MAPPE_DATI": True, "zones": _zones_proxy(), "SOIL": {"soil": _suolo()}, "OUTDIR": str(tmp_path), "STRATI_MAPPA": _strati(),
         "IMPERVIOUS_TIF": da, "IMG_DPI": 50, "BASEMAP_SOURCE": "Esri.WorldImagery", "_richiede": lambda *n: None, "display": lambda x: None, "SCARICA_FILE": False}
    g["STRATI_MAPPA"].pop("impermeabilizzazione")
    # un DataArray non ha crs: il percorso va in errore dichiarato (AVVISO) e le mappe si fanno comunque con il ripiego
    exec(compile(codice, "cella_7c", "exec"), g)
    out = capsys.readouterr().out
    assert "AVVISO" in out and "Impermeabilizzazione: proxy" in out and g["ESPOSIZIONE_PNG"] is not None
    # senza IMPERVIOUS_TIF e senza strati: ripiego dichiarato
    g2 = dict(g, IMPERVIOUS_TIF=None)
    exec(compile(codice, "cella_7c", "exec"), g2)
    assert "Impermeabilizzazione: proxy" in capsys.readouterr().out
