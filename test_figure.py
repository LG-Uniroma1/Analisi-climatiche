# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Test di edh_figure (impaginazione A4 delle figure del report): area utile letta dal docx, inserimento a larghezza utile senza deformare,
estensione delle mappe con il rapporto della pagina, scala dei colori sui valori reali, controllo automatico dei testi sovrapposti o fuori figura,
didascalie con i valori della mappa. Dati sintetici, nessuna rete. I test che toccano matplotlib ripristinano rcParams nel finally."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pytest
from docx import Document
from docx.shared import Cm

import edh_figure as F


@pytest.fixture(autouse=True)
def _rc():
    salvati = matplotlib.rcParams.copy()
    try:
        yield
    finally:
        matplotlib.rcParams.update(salvati)
        plt.close("all")


def test_imposta_a4_e_area_utile():
    doc = Document()
    F.imposta_a4(doc)
    s = doc.sections[0]
    assert abs(s.page_width.cm - 21.0) < 0.01 and abs(s.page_height.cm - 29.7) < 0.01
    w, h = F.area_utile_cm(doc)
    assert abs(w - F.LARGHEZZA_UTILE_CM) < 0.01 and abs(h - F.ALTEZZA_UTILE_CM) < 0.01
    s.left_margin = Cm(3.0)               # l'area utile si legge dai margini del documento, non da costanti
    assert abs(F.area_utile_cm(doc)[0] - (21.0 - 3.0 - 2.2)) < 0.01


@pytest.mark.parametrize("wh", [(16.6, 9.0), (16.6, 24.0), (8.0, 4.0)])
def test_inserisci_mantiene_le_proporzioni(tmp_path, wh):
    w, h = wh
    fig = plt.figure(figsize=(w * F.CM, h * F.CM))
    fig.text(0.5, 0.5, "prova", ha="center")
    p = F.salva(fig, tmp_path / "f.png", dpi=50)
    doc = Document()
    F.imposta_a4(doc)
    F.inserisci(doc, p)
    shp = doc.inline_shapes[0]
    lw, _ = F.area_utile_cm(doc)
    assert shp.width.cm <= lw + 0.01
    assert shp.height.cm <= F.ALTEZZA_MAX_CM + 0.01
    px_w, px_h, _ = F.misura_png(p)
    assert abs(shp.height / shp.width - px_h / px_w) < 0.01           # nessuna deformazione
    if h / w * lw <= F.ALTEZZA_MAX_CM:
        assert abs(shp.width.cm - lw) < 0.01                          # piena larghezza utile se l'altezza lo consente


def test_estensione_rapporto_e_margine():
    e = F.estensione((12.40, 41.80, 12.60, 41.85), margine=0.06)
    assert e["x0"] < 12.40 and e["x1"] > 12.60 and e["y0"] < 41.80 and e["y1"] > 41.85     # l'area resta dentro con margine
    r = (e["y1"] - e["y0"]) / ((e["x1"] - e["x0"]) * e["coslat"])
    assert F.ASPETTO[0] - 1e-6 <= r <= F.ASPETTO[1] + 1e-6
    alta = F.estensione((12.50, 41.0, 12.52, 42.0))
    assert (alta["y1"] - alta["y0"]) / ((alta["x1"] - alta["x0"]) * alta["coslat"]) <= F.ASPETTO[1] + 1e-6


def test_scala_differenza_sui_valori_reali():
    cmap, vmin, vmax = F.scala_differenza(np.array([1.0, 2.0, 3.0]))
    assert (vmin, vmax) == (1.0, 3.0) and cmap == "Reds"               # tutte positive: sequenziale sul minimo e massimo reali
    cmap, vmin, vmax = F.scala_differenza(np.array([-1.0, 0.5, 2.0]))
    assert vmin == -vmax == -2.0                                       # segno misto: scala simmetrica attorno a zero
    cmap, vmin, vmax = F.scala_differenza(np.array([-3.0, -1.0]), pioggia=True)
    assert (vmin, vmax) == (-3.0, -1.0)


def test_controlla_testi_trova_sovrapposizioni_e_uscite():
    fig = plt.figure(figsize=(8 * F.CM, 6 * F.CM))
    fig.text(0.3, 0.5, "testo uno lungo")
    fig.text(0.32, 0.5, "testo due lungo")
    prob = F.controlla_testi(fig)
    assert any("sovrapposti" in p for p in prob)
    fig2 = plt.figure(figsize=(8 * F.CM, 6 * F.CM))
    fig2.text(0.9, 0.5, "questo testo esce dal bordo destro")
    assert any("fuori dalla figura" in p for p in F.controlla_testi(fig2))
    fig3, ax = plt.subplots(figsize=(8 * F.CM, 6 * F.CM), layout="constrained")
    ax.plot([0, 1], [0, 1])
    ax.set_title("Titolo")
    assert F.controlla_testi(fig3) == []


def test_tick_affollati_rilevati():
    fig, ax = plt.subplots(figsize=(6 * F.CM, 5 * F.CM), layout="constrained")
    ax.plot(range(40), range(40))
    ax.set_xticks(range(40))
    ax.set_xticklabels([f"etichetta {i}" for i in range(40)])
    assert any("sovrapposti" in p for p in F.controlla_testi(fig))


def test_grafico_a4_legenda_sotto_e_etichette_a_capo():
    fig, ax = F.figura_grafico(dpi=60)
    for i in range(4):
        ax.plot(range(12), np.arange(12) + i, label=f"serie numero {i}: media d'area con nome lungo")
    ax.legend()
    ax.set_ylabel("Temperatura massima assoluta (massimo annuo di Tmax, media dell'area) (°C)")
    ax.set_title("Un titolo molto lungo " * 6)
    F.stile_grafico(ax)
    assert ax.get_legend() is None and len(fig.legends) == 1          # legenda fuori dall'area dei dati
    assert "\n" in ax.get_title()
    assert F.controlla_testi(fig) == []
    assert F.font_min(fig) >= F.FONT_MIN_PT


def test_a_capo_rispetta_la_larghezza():
    t = F.a_capo("parola " * 40, 5.0, 8)
    n = int(5.0 / (8 * F.EM_CARATTERE * 2.54 / 72))
    assert all(len(r) <= n for r in t.split("\n"))


def test_salva_scrive_metadati(tmp_path):
    fig = plt.figure(figsize=(16.6 * F.CM, 8 * F.CM))
    fig.text(0.1, 0.5, "x", fontsize=9)
    p = F.salva(fig, tmp_path / "m.png", dpi=40, meta={"tipo": "grafico", "valore": np.float32(1.5)})
    m = F.leggi_meta(p)
    assert m["tipo"] == "grafico" and m["valore"] == 1.5
    assert abs(m["larghezza_cm"] - 16.6) < 0.01 and abs(m["altezza_cm"] - 8) < 0.01
    assert m["font_min_pt"] == 9 and m["problemi_testo"] == 0


def test_testo_valori():
    m = {"tipo": "mappa_continua", "dati_min": 1.0, "dati_max": 2044.756, "dati_mediana": 3.0, "dati_media": 4.5, "statistiche": "celle, cos lat"}
    assert F.testo_valori(m) == ", valori mostrati tra le celle da 1,00 a 2 044,76 (mediana 3,00, media 4,50)"
    assert "tra le zone" in F.testo_valori(dict(m, statistiche="zone, non pesate"))
    assert F.testo_valori({"tipo": "mappa_classi", "classi_presenti": ["A", "B"]}) == ", classi presenti: A, B"
    assert F.testo_valori(None) == ""


@pytest.mark.parametrize("v", ["SDII", "TXx", "CDD_eurostat", "TX10p", "h_wbgt_shade_ge28"])
def test_plain_idempotente_anche_a_capo(v):
    """edh_plain.plain non deve annidare il nome esteso quando la sigla e gia dentro il nome (es. «... piovosi (SDII)»), anche se il testo
    e andato a capo: altrimenti ogni salvataggio allunga i testi delle figure e li fa uscire (trovato dal controllo dei testi)."""
    import edh_plain as PL
    import edh_report as R
    for t in (R.label(v), F.a_capo(R.label(v) + " (mm/giorno)", 4.0, 9)):
        a = PL.plain(t)
        assert PL.plain(a) == a and PL.plain(PL.plain(a)) == a


# ---------------------------------------------------------------- scala dei colori «bella» e nomi di zona
def test_scala_tonda_estremi_includono_i_dati_e_passi_belli():
    for lo, hi in ((36.9, 707.9), (4.0, 18.5), (0.0123, 0.0456), (-3.2, 1.7), (0.0, 100.0), (1234.0, 1299.0)):
        a, b, t = F.scala_tonda(lo, hi)
        assert a <= lo and b >= hi and t[0] == a and t[-1] == b and 2 <= len(t) <= 6
        passi = np.diff(t)
        assert np.allclose(passi, passi[0])
        m = passi[0] / 10 ** np.floor(np.log10(passi[0]))
        assert min(abs(m - x) for x in (1, 2, 2.5, 5, 10)) < 1e-6, (lo, hi, t)
    assert F.scala_tonda(36.9, 707.9)[:2] == (0.0, 800.0)
    assert F.scala_tonda(5.0, 5.0) == (5.0, 5.0, [5.0])


def test_barra_senza_ticks_usa_numeri_tondi():
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    fig = Figure(figsize=(8, 2))
    FigureCanvasAgg(fig)
    lax = fig.add_axes([0.05, 0.1, 0.9, 0.8])
    lax.set_axis_off()
    cb = F.barra(lax, "viridis", 0.0, 800.0, "Quota (m)")
    assert [float(t) for t in cb.get_ticks()] == [0.0, 200.0, 400.0, 600.0, 800.0]
    fig2 = Figure(figsize=(8, 2))
    FigureCanvasAgg(fig2)
    lax2 = fig2.add_axes([0.05, 0.1, 0.9, 0.8])
    cb2 = F.barra(lax2, "viridis", 36.9, 707.9, "Quota (m)")          # estremi non tondi: i numeri restano tondi e dentro la scala
    assert all(t % 100 == 0 or t % 50 == 0 or t % 25 == 0 for t in cb2.get_ticks()), cb2.get_ticks()


def test_nome_zona_senza_trattini_bassi():
    assert F.nome_zona("Roma_Colosseo") == "Roma Colosseo"
    assert F.nome_zona("Rocca_di_Papa") == "Rocca di Papa" and F.nome_zona("Z1") == "Z1" and F.nome_zona("a__b") == "a b"


def _zone_vicine():
    import geopandas as gpd
    from shapely.geometry import box
    nomi = ["Rocca_di_Papa", "Monte_Cavo", "Marino_Castelli", "Grottaferrata_Est"]
    # quattro zone quasi coincidenti: le etichette non possono stare tutte sul proprio punto
    g = [box(12.700, 41.760 + 0.0001 * k, 12.710, 41.766 + 0.0001 * k) for k in range(4)]
    return gpd.GeoDataFrame({"zone_id": nomi}, geometry=g, crs=4326)


def test_etichette_zone_spostate_con_linea_guida_senza_sovrapposizioni():
    z = _zone_vicine()
    est = F.estensione(z.total_bounds)
    L = F.Impaginazione(est, 1, titolo="Prova", dpi=100)
    ax = L.ax
    z.boundary.plot(ax=ax)
    F.limiti(ax, est)
    n = F.etichette_zone(ax, z, "zone_id")
    assert n == 4
    testi = [t.get_text() for t in ax.texts]
    assert sorted(testi) == sorted(["Rocca di Papa", "Monte Cavo", "Marino Castelli", "Grottaferrata Est"]) and not any("_" in t for t in testi)
    assert len(ax.lines) >= 2                                   # almeno una linea guida e il suo punto
    L.chiudi(None)
    assert F.controlla_testi(L.fig) == []                       # le etichette sono testi dell'asse: nessuna sovrapposizione fra loro, con la scala o fuori dalla figura


def test_etichette_zone_non_cambiano_i_limiti_della_mappa():
    z = _zone_vicine()
    est = F.estensione(z.total_bounds)
    L = F.Impaginazione(est, 1, dpi=100)
    ax = L.ax
    F.limiti(ax, est)
    x, y = ax.get_xlim(), ax.get_ylim()
    F.etichette_zone(ax, z, "zone_id")
    assert ax.get_xlim() == x and ax.get_ylim() == y


def test_etichette_zone_con_posto_non_sono_spostate():
    import geopandas as gpd
    from shapely.geometry import box
    z = gpd.GeoDataFrame({"zone_id": ["A", "B"]}, geometry=[box(12.0, 41.0, 12.1, 41.1), box(12.5, 41.5, 12.6, 41.6)], crs=4326)
    est = F.estensione(z.total_bounds)
    L = F.Impaginazione(est, 1, dpi=100)
    F.limiti(L.ax, est)
    assert F.etichette_zone(L.ax, z, "zone_id") == 2
    assert len(L.ax.lines) == 0
