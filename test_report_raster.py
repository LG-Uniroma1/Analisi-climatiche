# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Mappe del report alla risoluzione nativa dei dati (edh_report_raster), piccoli multipli orientati e distribuzione tra le celle (edh_report_compatto),
percentili annui (edh_report_vars) e compressione dei PNG del documento (edh_figure.comprimi_png, comprimi_docx). Solo dati sintetici, nessuna rete."""
import io

import matplotlib
matplotlib.use("Agg")
import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import xarray as xr
from docx import Document
from shapely.geometry import box

import edh_figure as F
import edh_report_compatto as CP
import edh_report_raster as RR
import edh_report_vars as V


@pytest.fixture(autouse=True)
def _rc():
    salvati = matplotlib.rcParams.copy()
    try:
        yield
    finally:
        matplotlib.rcParams.update(salvati)


def _zone():
    return gpd.GeoDataFrame({"zone_id": ["A", "B"]}, geometry=[box(12.45, 41.85, 12.50, 41.90), box(12.50, 41.85, 12.55, 41.88)], crs=4326)


def _raster(passo=10.0, crs=32633, f=lambda a, b: 0.2 + 0.6 * a):
    from pyproj import Transformer
    tr = Transformer.from_crs(4326, crs, always_xy=True)
    x0, y0 = tr.transform(12.40, 41.80)
    x1, y1 = tr.transform(12.60, 41.95)
    x = np.arange(x0, x1, passo) + passo / 2
    y = np.arange(y1, y0, -passo) - passo / 2
    A, B = np.meshgrid((x - x0) / (x1 - x0), (y - y0) / (y1 - y0))
    return xr.DataArray(f(A, B), dims=("y", "x"), coords={"y": y, "x": x}), crs


def _mappa(v0=1.0, shape=(4, 5), lat0=41.84, lon0=12.44, passo=0.044):
    lat = lat0 + passo * np.arange(shape[0])
    lon = lon0 + passo * np.arange(shape[1])
    v = v0 + np.arange(shape[0] * shape[1], dtype=float).reshape(shape)
    v[0, 0] = np.nan
    return xr.DataArray(v, dims=("latitude", "longitude"), coords={"latitude": lat, "longitude": lon})


def _scheda(var="tmean", label="Temperatura media", unit="°C"):
    h, f = _mappa(10.0), _mappa(12.0)
    return {"var": var, "label": label, "unit_d": unit, "kind": "annuale",
            "d": {"h": {"map": h, "x": np.arange(2000, 2006), "mean": np.linspace(10, 11, 6), "window": (2000, 2005),
                        "p05": np.linspace(9, 10, 6), "p95": np.linspace(11, 12, 6)},
                  "f": {"map": f, "x": np.arange(2040, 2046), "mean": np.linspace(12, 13, 6), "window": (2040, 2045),
                        "p05": np.linspace(11, 12, 6), "p95": np.linspace(13, 14, 6)}}}


# ---------------------------------------------------------------- raster nativi
def test_raccogli_chiavi_e_anomalie():
    nd = _raster()
    r = RR.raccogli({"quota": _raster(), "mobilita": object(), "erba": None}, {"lst_giorno": nd, "sconosciuto": nd})
    assert set(r) == {"quota", "lst_giorno", "lst_giorno_anomalia"}
    assert r["lst_giorno_anomalia"][0] is r["lst_giorno"][0]
    assert RR.raccogli(None, None) == {}


def test_chiave_da_colonna():
    assert RR.chiave("sat_lst_giorno_c") == "lst_giorno" and RR.chiave("sat_suhi_notte_k") == "lst_notte_anomalia"
    assert RR.chiave("erba_pct") == "erba" and RR.chiave("albedo_s2") == "albedo" and RR.chiave("f_imp_pct") == "f_costruito"
    assert RR.chiave("sat_verde_ndvi_pct") is None and RR.chiave("acqua_dist_media_m") is None   # valori di zona per costruzione


def test_motivo_assente_dal_tetto_pu_o_dalla_sezione():
    es = {"anno": 2025, "esiti": [{"indicatore": "lst_notte", "etichetta": "LST notturna Sentinel-3 SLSTR 1 km", "anno": 2025, "stato": "saltato",
                                   "motivo": "stima 812,0 PU, oltre il tetto"}]}
    assert "oltre il tetto" in RR.motivo_assente("lst_notte", es) and "2025" in RR.motivo_assente("lst_notte", es)
    assert "SENTINEL_RASTER" in RR.motivo_assente("ndvi", es)
    assert "5f" in RR.motivo_assente("erba", None)
    assert RR.periodo("ndvi", es) == "composita mediana giugno-agosto 2025"
    assert RR.periodo("erba", None, {"erba": {"anno": 2023}}) == "anno 2023"


def test_scala_fissa_percentile_e_simmetrica():
    v = np.linspace(20.3, 44.7, 1000)
    assert RR.scala("ndvi", v)[:2] == (0.0, 0.9)
    lo, hi, d = RR.scala("lst_giorno", v)
    assert lo <= np.percentile(v, 2) and hi >= np.percentile(v, 98) and "percentile" in d
    a, b, _ = RR.scala("lst_giorno_anomalia", np.linspace(-3, 1, 100))
    assert a == -b and b >= 2.9


def test_mappa_png_alla_risoluzione_nativa(tmp_path):
    da, crs = _raster(30.0)
    m = RR.mappa_png("lst_giorno", da.copy(data=30 + 10 * np.asarray(da.values)), crs, _zone(), tmp_path / "l.png", dpi=60, margine_m=200)
    assert m["res_nativa_m"] == pytest.approx(30.0) and not m["sottocampionato"] and m["res_mostrata_m"] == pytest.approx(30.0)
    meta = F.leggi_meta(m["path"])
    assert meta["tipo"] == "mappa_raster" and meta["statistiche"] == "pixel" and meta["font_min_pt"] >= 8.0
    assert meta["scala_grafica"] and meta["problemi_scala"] == 0 and meta["pannelli_mappa"] == 1
    assert meta["dati_n"] > 1000 and meta["dati_min"] < meta["dati_max"]          # non un colore unico per zona
    t = RR.didascalia(m, {"anno": 2025})
    assert "risoluzione nativa 30 m" in t and "giugno-agosto 2025" in t and "contorno blu" in t and "tabella" in t


def test_mappa_png_sottocampiona_oltre_il_limite_e_lo_dichiara(tmp_path):
    da, crs = _raster(10.0)
    m = RR.mappa_png("ndvi", da, crs, _zone(), tmp_path / "n.png", dpi=40, px_max=20_000)
    assert m["sottocampionato"] and m["res_mostrata_m"] > 10.0 and m["pixel"][0] * m["pixel"][1] <= 25_000
    assert "mostrata a" in RR.didascalia(m)


def test_anomalia_centrata_sulle_zone(tmp_path):
    da, crs = _raster(30.0)
    m = RR.mappa_png("lst_giorno_anomalia", da.copy(data=30 + 10 * np.asarray(da.values)), crs, _zone(), tmp_path / "a.png", dpi=40)
    assert m["vmin"] == -m["vmax"] and m["dati_min"] < 0 < m["dati_max"]
    assert "Anomalia = pixel meno" in RR.didascalia(m)


def test_mappa_o_ripiego_inserisce_raster_o_zona_con_motivo(tmp_path):
    z = _zone()
    z["erba_pct"] = [20.0, 40.0]
    import edh_erba_acqua as EA
    import edh_report_indicatori as RI
    rip = lambda: RI.mappa_png(EA, z, "erba_pct", tmp_path / "zona.png", dpi=40, basemap=False)
    doc, st = Document(), {"fig": 0}
    ras = RR.raccogli({"erba": _raster(10.0, f=lambda a, b: 100 * a)})
    assert RR.mappa_o_ripiego(doc, st, "erba", ras, z, tmp_path / "r.png", rip, "Copertura erbacea per zona", dpi=40, basemap=False) == "raster"
    assert RR.mappa_o_ripiego(doc, st, "erba", {}, z, tmp_path / "r2.png", rip, "Copertura erbacea per zona", dpi=40, basemap=False) == "zona"
    cap = [p.text for p in doc.paragraphs if p.text.startswith("Figura")]
    assert len(cap) == 2 and "risoluzione nativa 10 m" in cap[0]
    assert "al posto del raster" in cap[1] and "5f" in cap[1]
    assert len(doc.inline_shapes) == 2


def test_sezione_indicatori_usa_gli_strati_del_risultato(tmp_path):
    import edh_erba_acqua as EA
    import edh_report_indicatori as RI
    z = _zone()
    for c in EA.COLONNE:
        z[c] = [10.0, 30.0]
    doc, st = Document(), {"fig": 0}
    ris = {"meta": {"erba": {"anno": 2024}}, "strati": {"erba": _raster(10.0, f=lambda a, b: 100 * a)}}
    RI.add_section(doc, st, 5, EA, ris, z, "Copertura erbacea e corpi idrici", "Introduzione.", png_dir=tmp_path, basemap=False, dpi=40)
    cap = [p.text for p in doc.paragraphs if p.text.startswith("Figura")]
    erba = [c for c in cap if "alla risoluzione del dato" in c]
    assert len(erba) == 1 and "anno 2024" in erba[0]
    assert sum("al posto del raster" in c for c in cap) == 1       # acqua senza raster: ripiego dichiarato; le distanze sono valori di zona per costruzione


# ---------------------------------------------------------------- piccoli multipli e distribuzione
def test_piccoli_multipli_orientati_con_scala_nord_e_dominio(tmp_path):
    cs = [_scheda(), _scheda("prcptot", "Precipitazione totale", "mm"), _scheda("TXx", "Massimo delle temperature massime", "°C"), _scheda("su", "Giorni estivi", "giorni")]
    p = CP.multipli_mappe(cs, tmp_path / "m.png", dpi=60, zones=_zone())
    m = F.leggi_meta(p)
    assert m["pannelli_mappa"] == 4 and m["font_min_pt"] >= 8.0 and m["problemi_scala"] == 0
    assert len(m["scala_grafica"]) == 4 and all(s["nord"] for s in m["scala_grafica"])
    assert "19 celle con dato" in m["dominio"] and "0,044°" in m["dominio"] and "contorno blu" in m["dominio"]


def test_piccoli_multipli_proporzione_metrica(tmp_path):
    fig_axes = []
    orig = CP._chiudi_scala
    CP._chiudi_scala = lambda fig, assi: fig_axes.extend(assi)
    try:
        CP.multipli_mappe([_scheda()], tmp_path / "m.png", dpi=40, zones=_zone())
    finally:
        CP._chiudi_scala = orig
    ax = fig_axes[0]
    y_dati, y1 = ax._edh_est["y_dati"], ax.get_ylim()[1]          # proporzione sui dati (la fascia sud non cambia la scala)
    assert ax.get_aspect() == pytest.approx(1 / np.cos(np.deg2rad((y_dati + y1) / 2)), rel=0.02)
    assert ax.get_xticklabels() and ax.get_yticks().size >= 2


def test_nord_e_scala_fuori_dai_dati_in_ogni_riquadro(tmp_path):
    """Nord e barra della scala nella fascia sud di ogni riquadro: il loro riquadro non tocca celle ne zone."""
    import edh_scala_grafica as SG
    fig_axes = []
    orig = CP._chiudi_scala

    def _cattura(fig, assi):
        orig(fig, assi)
        fig_axes.extend(assi)
    CP._chiudi_scala = _cattura
    try:
        cs = [_scheda(), _scheda("su", "Giorni estivi", "giorni"), _scheda("TXx", "Massimo delle temperature massime", "°C")]
        CP.multipli_mappe(cs, tmp_path / "m.png", dpi=60, zones=_zone())
        CP.mappe_gruppo(cs, tmp_path / "g.png", zones=_zone(), dpi=50)
    finally:
        CP._chiudi_scala = orig
    assert len(fig_axes) == 3 + 6
    for ax in fig_axes:
        ren = ax.figure.canvas.get_renderer()
        fondo = ax._edh_scala_parti["fondo"].get_window_extent(ren)
        y_dati_px = ax.transData.transform((ax.get_xlim()[0], ax._edh_est["y_dati"]))[1]
        assert fondo.y1 <= y_dati_px + 0.5 and ax._edh_scala_grafica["nord"]
        celle = [c for c in ax.collections if c.get_array() is not None]
        assert celle and all(fondo.y1 <= c.get_window_extent(ren).y0 + 0.5 for c in celle)
    assert not SG.controlla(fig_axes[0].figure)


def test_mappe_gruppo_storico_futuro_una_pagina_ogni_sei(tmp_path):
    cs = [_scheda(f"v{i}", f"Indicatore {i}") for i in range(10)] + [{"var": "x", "label": "x", "d": {"h": {"map": None}, "f": {"map": None}}}]
    out = CP.mappe_gruppo(cs, tmp_path / "g.png", zones=_zone(), dpi=50)
    assert [len(b) for _, b in out] == [6, 4] and out[1][0].name == "g_2.png"
    from PIL import Image
    m = F.leggi_meta(out[0][0])
    assert m["pannelli_mappa"] == 12 and m["font_min_pt"] >= 8.0 and m["problemi_scala"] == 0 and m["problemi_testo"] == 0
    assert all(s["nord"] for s in m["scala_grafica"]) and "19 celle con dato" in m["dominio"]
    assert Image.open(out[0][0]).height / 50 * 2.54 <= F.ALTEZZA_MAX_CM + 0.05     # tre righe in una pagina
    assert CP.mappe_gruppo(cs[-1:], tmp_path / "x.png") == []


def test_inserisci_mappe_gruppo_con_didascalia(tmp_path):
    doc, st = Document(), {"fig": 0, "zone_mappe": _zone()}
    assert CP.inserisci_mappe_gruppo(doc, st, [_scheda(), _scheda("su", "Giorni estivi", "giorni")], tmp_path, "Temperatura e caldo") == 1
    t = doc.paragraphs[-1].text
    assert st["fig"] == 1 and "storico 2000-2005 e futuro 2040-2045" in t and "Giorni estivi" in t and "19 celle con dato" in t and not t.endswith("..")


def test_righe_distribuzione_percentili_tra_le_celle():
    r = CP.righe_distribuzione([_scheda(), {"var": "y", "label": "y", "d": {"h": {"map": None}, "f": {"map": None}}}])
    assert len(r) == 1 and r[0]["Celle"] == "19"
    p = r[0]["Storico"]
    a, b = p.split(" (")[0].split(" - ")
    assert float(a.replace(",", ".")) < float(b.replace(",", ".")) and p.endswith("(11,00 - 29,00)")
    assert r[0]["Differenza"] == "2,00 - 2,00 (2,00 - 2,00)"
    doc = Document()
    t = CP.tabella_distribuzione(doc, [_scheda()])
    assert list(t.columns) == ["Indicatore", "Celle", "Storico", "Futuro", "Differenza"] and len(doc.tables) == 1


def test_serie_con_fascia_dei_percentili(tmp_path):
    p = CP.multipli_serie([_scheda()], tmp_path / "s.png", dpi=40)
    assert p.exists()


def test_percentili_annui_pesati():
    import edh_pesature as P
    v = np.random.default_rng(0).normal(size=(3, 4, 5))
    da = xr.DataArray(v, dims=("year", "latitude", "longitude"), coords={"year": [1, 2, 3], "latitude": np.linspace(40, 42, 4), "longitude": np.linspace(12, 13, 5)})
    p5, p95 = V.percentili_annui(da)
    w = np.broadcast_to(np.cos(np.deg2rad(np.linspace(40, 42, 4)))[:, None], (4, 5))
    assert p5[1] == pytest.approx(P.quantile_pesato(v[1], w, 0.05)) and p95[2] == pytest.approx(P.quantile_pesato(v[2], w, 0.95))
    assert (p5 < p95).all()


def test_valori_celle_con_p5_e_p95():
    t = V.valori_celle(_mappa(10.0), _mappa(12.0))
    assert list(t.columns) == ["Periodo", "Celle", "Min", "P5", "Mediana", "Media", "P95", "Max"]
    assert (t["Min"] <= t["P5"]).all() and (t["P5"] <= t["P95"]).all() and (t["P95"] <= t["Max"]).all()


# ---------------------------------------------------------------- peso delle immagini
def _png(w=900, h=700, meta=True):
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    fig = Figure(figsize=(w / 100, h / 100), dpi=100)
    FigureCanvasAgg(fig)
    ax = fig.add_axes([0, 0, 1, 1])
    yy, xx = np.mgrid[0:200, 0:260]
    ax.imshow(np.sin(xx / 17.0) * np.cos(yy / 23.0) + xx / 260, cmap="viridis")
    ax.text(0.5, 0.5, "Etichetta di prova", transform=ax.transAxes, fontsize=14)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", metadata={F.CHIAVE_META: '{"tipo": "prova"}'} if meta else None)
    return buf.getvalue()


def test_comprimi_png_riduce_e_conserva_i_metadati():
    from PIL import Image
    b = _png()
    c = F.comprimi_png(b, 600)
    im = Image.open(io.BytesIO(c))
    assert len(c) < len(b) and im.mode == "P" and im.width == 600
    assert F.leggi_meta(c) == {"tipo": "prova"}
    assert F.comprimi_png(b"non e un png") == b"non e un png"
    assert F.comprimi_png(c) is c                                   # gia a tavolozza: invariato


def test_comprimi_docx_alla_misura_di_stampa(tmp_path):
    from docx.shared import Cm
    from PIL import Image
    p = tmp_path / "a.png"
    p.write_bytes(_png(1600, 1200))
    doc = Document()
    doc.add_picture(str(p), width=Cm(8))
    doc.add_paragraph("testo invariato")
    r = F.comprimi_docx(doc, dpi=150)
    assert r["immagini"] == 1 and r["byte_dopo"] < r["byte_prima"]
    blob = next(rel.target_part.blob for rel in doc.part.rels.values() if "image" in rel.reltype)
    assert Image.open(io.BytesIO(blob)).width == round(8 / 2.54 * 150)
    out = tmp_path / "d.docx"
    doc.save(out)
    d2 = Document(out)
    assert d2.paragraphs[-1].text == "testo invariato" and len(d2.inline_shapes) == 1


# ---------------------------------------------------------------- sotto-indici per zona nel report compatto
def _zone_rischio(geo):
    g = gpd.GeoDataFrame({"zone_id": [f"Z{i}" for i in range(1, len(geo) + 1)]}, geometry=geo, crs=4326)
    g["E"] = np.linspace(0.1, 0.9, len(g))
    g["R_futuro"] = np.linspace(0.2, 1.3, len(g))         # oltre 1: scala estesa al massimo
    return g


@pytest.mark.parametrize("geo", [
    [box(12.38 + 0.08 * (i % 3), 41.78 + 0.1 * (i // 3), 12.44 + 0.08 * (i % 3), 41.82 + 0.1 * (i // 3)) for i in range(6)],
    [box(12.40, 41.80, 12.62, 42.07)],                                                  # una zona alta e stretta (circa 24 x 30 km)
])
def test_multipli_zone_nove_per_pagina_leggibili(tmp_path, geo):
    g = _zone_rischio(geo)
    voci = [("E", "Esposizione E")] * 7 + [("R_futuro", "R complessivo, solo caldo (futuro)")] * 3 + [("assente", "x")]
    out = CP.multipli_zone(g, voci, tmp_path / "z.png", dpi=50)
    assert [len(b) for _, b in out] == [9, 1]
    for p, _b in out:
        m = F.leggi_meta(p)
        assert m["statistiche"] == "zone" and m["font_min_pt"] >= 8.0 and m["problemi_testo"] == 0 and m["problemi_scala"] == 0
        assert all(s["nord"] for s in m["scala_grafica"])
    from PIL import Image
    assert Image.open(out[0][0]).height / 50 * 2.54 <= F.ALTEZZA_MAX_CM + 0.05


def test_scala_coppia_e_barra_con_campo_costante():
    """Campo costante nei due periodi: scala centrata sul valore, numeri della barra distinti e senza notazione esponenziale (non «2,23607 2,23607» o «5e-10»)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib as mpl
    import matplotlib.pyplot as plt
    import xarray as xr
    import edh_report_compatto as CP
    prima = dict(mpl.rcParams)
    try:
        for v in (0.0, 2.2360679):
            m = xr.DataArray(np.full((2, 3), v), dims=("lat", "lon"))
            lo, hi = CP._scala_coppia(m, m)
            assert lo < v < hi
            fig = plt.figure(figsize=(3, 1))
            bx = fig.add_axes([0.1, 0.5, 0.8, 0.2])
            cb = CP._barra(fig, mpl.cm.ScalarMappable(norm=mpl.colors.Normalize(lo, hi), cmap="YlOrRd"), bx)
            fig.canvas.draw()
            testi = [t.get_text() for t in cb.ax.get_xticklabels() if t.get_text()]
            assert testi and len(set(testi)) == len(testi) and not any("e-" in t for t in testi)
            plt.close(fig)
    finally:
        mpl.rcParams.update(prima)


def test_titoli_lunghi_a_capo_senza_troncare(tmp_path):
    """Nomi lunghi degli indicatori (fino a circa 100 caratteri) interi su più righe, mai con «…», nei piccoli multipli e nelle mappe di gruppo;
    la figura resta entro l'altezza di una pagina con corpo 8 pt."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from PIL import Image
    lungo = "Gradi-giorno di raffrescamento, definizione Eurostat (Tmedia − 21 °C nei giorni con Tmedia ≥ 24 °C)"
    cs = [_scheda(f"v{i}", lungo if i % 2 == 0 else "Temperatura minima più alta (massimo annuo di Tmin)") for i in range(9)]
    p = CP.multipli_mappe(cs, tmp_path / "m.png", dpi=50, zones=_zone())
    out = CP.mappe_gruppo(cs[:6], tmp_path / "g.png", zones=_zone(), dpi=50)
    for q in [p] + [o for o, _ in out]:
        m = F.leggi_meta(q)
        assert m["font_min_pt"] >= 8.0 and m["problemi_testo"] == 0 and m["problemi_scala"] == 0
        assert Image.open(q).height / 50 * 2.54 <= F.ALTEZZA_MAX_CM + 0.05
    fig_axes = []
    orig = CP._chiudi_scala

    def _cattura(fig, assi):
        orig(fig, assi)
        fig_axes.append(fig)
    CP._chiudi_scala = _cattura
    try:
        CP.multipli_mappe(cs, tmp_path / "m2.png", dpi=50, zones=_zone())
        CP.mappe_gruppo(cs[:6], tmp_path / "g2.png", zones=_zone(), dpi=50)
    finally:
        CP._chiudi_scala = orig
    testi = [t.get_text() for fig in fig_axes for t in fig.findobj(matplotlib.text.Text)]
    unito = " ".join(" ".join(t.split()) for t in testi)
    assert "…" not in unito and "Tmedia ≥ 24 °C) (°C)" in unito
    plt.close("all")
