# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Nomi italiani leggibili per ogni indicatore (decisione del proprietario del 9/12/2026): niente identificativi tecnici (heatwave_events, h_utci_*, rh_mean...) nelle
etichette, nei titoli delle figure, nel report e nei fogli Excel; l'identificativo compare solo come nota secondaria (schede di metodo, foglio Codici_indicatori).
Dati sintetici: nessuna rete."""
import re

import matplotlib
matplotlib.use("Agg")
import matplotlib.text as mtext
import pandas as pd
import pytest
from docx import Document
from matplotlib.backend_bases import FigureCanvasBase

import edh_climate as E
import edh_excel as X
import edh_export as EX
import edh_indici_nuovi as IN
import edh_labels as LB
import edh_mobilita as MOB
import edh_report_layout as RL
from test_report import _raw
import geopandas as gpd
from shapely.geometry import box

SNAKE = re.compile(r"(?<![A-Za-z0-9_])[A-Za-z0-9]+(?:_[A-Za-z0-9]+)+(?![A-Za-z0-9_])")
EXTRA = ("h_utci_sun_ge32", "h_utci_sun_ge38", "h_utci_shade_tmr_ge32", "h_utci_shade_tmr_ge38", "h_wbgt_sun_ge28", "h_wbgt_sun_ge31", "h_wbgt_shade_tmr_ge28", "h_tmr_sun_ge55", "h_tmr_sun_ge60")


@pytest.fixture(scope="module")
def out():
    rh, rf = _raw(2008, 2009, 0.0, 1), _raw(2030, 2031, 3.0, 2)
    ih, if_ = E.compute_indicators(rh, with_utci=True), E.compute_indicators(rf, with_utci=True)
    zones = gpd.GeoDataFrame({"zone_id": ["Z1", "Z2"]}, geometry=[box(12.38, 41.78, 12.45, 41.84), box(12.45, 41.84, 12.52, 41.88)], crs=4326)
    return {"zones": zones, "climate": {"raw_h": rh, "raw_f": rf, "ind_h": ih, "ind_f": if_, "delta": if_.mean("year") - ih.mean("year"), "mask": None,
                                          "windows": ((2008, 2009), (2030, 2031))}}


def _chiavi(out):
    return list(out["climate"]["ind_h"].data_vars) + list(EXTRA) + list(IN.ETICHETTE)


def test_ogni_indicatore_ha_un_nome_italiano(out):
    chiavi = _chiavi(out)
    assert "h_utci_shade_ge32" in chiavi and "heatwave_events" in chiavi and "rh_mean" in chiavi and "utci_h_caldo_forte" in chiavi
    for k in chiavi:
        nome = LB.indicator_label(k)
        assert nome != k and not SNAKE.search(nome), (k, nome)
        assert LB.var_label(k) == nome


def test_nomi_con_unita_e_soglia():
    assert LB.indicator_label("h_utci_shade_ge32") == "Ore con UTCI all'ombra ≥ 32 °C"
    assert LB.indicator_label("heatwave_events").startswith("Ondate di calore")
    assert LB.indicator_label("rh_mean") == "Umidità relativa media" and LB.indicator_label("wind_max").startswith("Velocità massima")
    assert LB.indicator_label_unit("wet_days", "giorni/anno") == "Giorni piovosi (almeno 1 mm) [giorni/anno]"
    assert LB.indicator_tech("heavy_rain_days") == "heavy_rain_days"
    assert LB.indicator_label("sconosciuto_x") == "sconosciuto_x"       # nessun nome inventato


def test_colonne_mobilita_e_zone_hanno_nome():
    for c in MOB.COLONNE:
        assert LB.indicator_label("mob_" + c) != "mob_" + c and not SNAKE.search(LB.indicator_label("mob_" + c)), c
    assert LB.indicator_label_unit("mob_strade_km_km2") == "Densità di strade [km/km²]"
    assert LB.indicator_label("zone_id") == "Zona"


def test_excel_predefinito_senza_identificativi(out, tmp_path):
    p = X.export_excel(out, tmp_path / "d.xlsx")
    x = pd.read_excel(p, sheet_name=None)
    for foglio in ("Stat_indicatori", "Delta_indicatori"):
        assert not any(SNAKE.search(str(v)) for v in x[foglio]["indicatore"]), foglio
        assert "Giorni caldi (Tmax > 30 °C)" in set(x[foglio]["indicatore"])
    d = x["Delta_indicatori"]
    r = d[(d.tipo == "area") & (d.indicatore == "Temperatura media")].iloc[0]
    assert r["delta_media"] == pytest.approx(r["media_futuro"] - r["media_storico"]) and r["delta_media"] > 1.0 and r["unita"] == "°C"
    ann = [c for c in x["Indicatori_annuali"].columns if c not in ("periodo", "tipo", "unita_spaziale", "anno")]
    assert "Ore con UTCI all'ombra ≥ 32 °C" in ann and not any(SNAKE.search(c) for c in ann)
    assert list(x["Serie_orarie_storico"].columns)[0] == "time_utc" and not any(SNAKE.search(c) for c in list(x["Serie_orarie_storico"].columns)[1:])
    assert not any(SNAKE.search(str(v)) for v in x["Stat_orarie"]["variabile"])
    cod = x["Codici_indicatori"]
    assert set(cod.columns) == {"nome", "unita", "identificativo_tecnico"} and "h_utci_shade_ge32" in set(cod["identificativo_tecnico"])
    assert "Zona" in x["Zone"].columns


def test_report_senza_identificativi_fuori_dalle_formule(out, tmp_path):
    p = RL.build_report(out, tmp_path / "r.docx", location="Test")
    d = Document(p)
    chiavi = {k for k in _chiavi(out) if "_" in k}
    nota = False        # dopo il titolo «Formule e metodi di calcolo» (scheda di metodo) l'identificativo tecnico e ammesso come nota secondaria
    trovati = []
    for el in d.element.body.iterchildren():
        tag = el.tag.split("}")[1]
        if tag == "p":
            from docx.text.paragraph import Paragraph
            par = Paragraph(el, d)
            if par.style.name == "Heading 1":
                nota = "Formule e metodi" in par.text
            testo = par.text
        elif tag == "tbl":
            from docx.table import Table
            testo = " | ".join(c.text for r in Table(el, d).rows for c in r.cells)
        else:
            continue
        if not nota:
            trovati += [m.group(0) for m in SNAKE.finditer(testo) if m.group(0) in chiavi]
    assert not trovati, sorted(set(trovati))
    assert any("Formule e metodi" in x.text for x in d.paragraphs)


def test_figure_senza_identificativi(out, tmp_path):
    visti = []
    orig = FigureCanvasBase.print_figure

    def pf(self, *a, **k):
        visti.extend(t.get_text() for t in self.figure.findobj(mtext.Text))
        return orig(self, *a, **k)
    FigureCanvasBase.print_figure = pf
    try:
        EX.export_images(out, tmp_path / "img", dpi=50, html=False, indicators=["hot_days", "h_utci_shade_ge32", "rh_mean", "heatwave_maxlen"], n_series=4)
    finally:
        FigureCanvasBase.print_figure = orig
    assert any("Ore con UTCI all'ombra ≥ 32 °C" in t for t in visti)
    chiavi = {k for k in _chiavi(out) if "_" in k}
    assert not [t for t in visti if any(m.group(0) in chiavi for m in SNAKE.finditer(t))]


def test_massimi_annui_con_il_sole_hanno_un_nome_italiano():
    import edh_descrizioni as D
    for k, atteso in (("utci_sun_max", "UTCI al sole"), ("utci_shade_tmr_max", "UTCI all'ombra"), ("wbgt_sun_max", "WBGT al sole"), ("tmr_sun_max", "temperatura media radiante")):
        assert atteso in LB.indicator_label(k) and "_" not in LB.indicator_label(k)
        d = D.descrizione(k)
        assert d and "Valore massimo dell'anno" in d and "_" not in d
