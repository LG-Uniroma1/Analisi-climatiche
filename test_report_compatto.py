# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Impaginazione compatta e completa del report (edh_report_compatto, REPORT_LAYOUT): solo dati sintetici, nessuna rete."""
import re
import warnings

import matplotlib
matplotlib.use("Agg")
import pytest
from docx import Document

import edh_figure as F
import edh_report_compatto as CP
import edh_report_layout as RL
import edh_report_vars as V
from test_report import out  # noqa: F401  (fixture)

VARS = ["tmean", "tropical_nights", "TXx", "prcptot", "t2m_c", "rh"]


@pytest.fixture(scope="module")
def schede(out, tmp_path_factory):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return V.variable_cards(out["climate"], out["zones"], variables=VARS, outdir=tmp_path_factory.mktemp("sc"), dpi=40, basemap=False)


def _build(out, tmp_path, layout):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        p = RL.build_report(out, tmp_path / f"r_{layout}.docx", images_dir=tmp_path / "nessuna", variables=VARS, png_dpi=40, png_dir=tmp_path / "png", basemap=False, layout=layout)
    return Document(p), p


def _titoli(d):
    return [p.text for p in d.paragraphs if p.style.name.startswith("Heading")]


def test_normalizza():
    assert CP.normalizza(None) == "completo" and CP.normalizza(" Compatto ") == "compatto"
    with pytest.raises(ValueError):
        CP.normalizza("medio")


def test_famiglie():
    assert CP.famiglia("prcptot") == "Precipitazione" and CP.famiglia("HDD_eurostat") == "Gradi-giorno ed energia" and CP.famiglia("tmean") == "Temperatura e caldo"


def test_piccoli_multipli_leggibili(schede, tmp_path):
    ann = [c for c in schede if c["kind"] == "annuale"]
    pm = CP.multipli_mappe(ann, tmp_path / "m.png", dpi=60)
    ps = CP.multipli_serie(schede, tmp_path / "s.png", dpi=60)
    for p in (pm, ps):
        m = F.leggi_meta(p)
        assert m["tipo"] == "piccoli_multipli"
        assert m["font_min_pt"] >= F.FONT_MIN_PT and m["problemi_testo"] == 0
    assert CP.multipli_mappe([], tmp_path / "x.png") is None and CP.multipli_serie([], tmp_path / "y.png") is None


def test_compatto_ha_meno_figure_e_schede_in_appendice(out, tmp_path):
    dc, _ = _build(out, tmp_path, "compatto")
    dp, _ = _build(out, tmp_path, "completo")
    # le schede dell'appendice compatta hanno una riga bassa di mappe per cella: si confronta l'area delle figure, non il loro numero
    area = lambda d: sum(s.width.cm * s.height.cm for s in d.inline_shapes)
    assert 0 < area(dc) < area(dp) and len(dc.inline_shapes) > 0
    tit = _titoli(dc)
    assert any(re.match(r"\d+\. Schede degli indicatori", t) for t in tit)
    assert not any("Schede degli indicatori" in t for t in _titoli(dp))
    assert any("Impaginazione compatta" in p.text for p in dc.paragraphs) and any("Impaginazione completa" in p.text for p in dp.paragraphs)
    # le schede ci sono comunque: titolo di ogni indicatore nell'appendice (compatto) o nel corpo (completo), con le stesse tabelle
    for nome in ("Temperatura media", "Notti tropicali"):
        assert any(nome in t for t in tit), nome
        assert any(nome in t for t in _titoli(dp)), nome
    assert any("Media" in c.text for t in dc.tables for c in t.rows[0].cells)


def test_compatto_tabelle_per_famiglia_e_numeri_uguali(out, tmp_path):
    dc, _ = _build(out, tmp_path, "compatto")
    dp, _ = _build(out, tmp_path, "completo")
    tit = _titoli(dc)
    assert any("Temperatura e caldo" in t for t in tit) and any("Precipitazione" in t for t in tit)
    def righe(d):
        return {t.rows[i].cells[0].text: t.rows[i].cells[1].text for t in d.tables for i in range(1, len(t.rows)) if t.rows[0].cells[0].text == "Periodo"}
    # stesse tabelle di scheda (min, max, media...): i numeri dell'appendice compatta coincidono con quelli del report completo
    tab_c = [[c.text for c in r.cells] for t in dc.tables if t.rows[0].cells[0].text == "Periodo" for r in t.rows]
    tab_p = [[c.text for c in r.cells] for t in dp.tables if t.rows[0].cells[0].text == "Periodo" for r in t.rows]
    assert tab_c and sorted(map(tuple, tab_c)) == sorted(map(tuple, tab_p))


def test_layout_non_valido_ferma_il_report(out, tmp_path):
    with pytest.raises(ValueError):
        _build(out, tmp_path, "boh")
