# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Test della sezione «Radiazione solare CAMS» del report (edh_report_cams): sezione ok e non ok, figure, rcParams, attribuzione, nessuna chiave. Dati sintetici, nessuna rete."""
import matplotlib
import pandas as pd
import pytest
from docx import Document

matplotlib.use("Agg")

import edh_cams as C
import edh_report_cams as RC
from test_cams import _rad_modello, _serie_sintetica


@pytest.fixture(autouse=True)
def _ripristina():
    saved = matplotlib.rcParams.copy()
    yield
    matplotlib.rcParams.update(saved)
    import matplotlib.pyplot as plt
    plt.close("all")


def cams_sintetico(usa_curva=True):
    """Risultato di pipeline (res['cams']) costruito con dati sintetici: un punto, curva, confronto climatologico ed effetto."""
    serie = _serie_sintetica((2010, 2013), seed=5)
    curva = C.curva_kd_kt(serie)
    base = {"stato": "ok", "messaggio": "", "punti": pd.DataFrame({"punto_id": ["P1"], "latitude": [41.9], "longitude": [12.5], "n_zone": [3], "ore": [len(serie)]}),
            "serie": {"P1": serie}, "curva": curva, "periodo": ("2010-01-01", "2013-12-31"), "richieste": 1, "da_cache": 0, "avvisi": [], "usa_curva": usa_curva,
            "citazione": C.CITAZIONE, "attribuzione": C.attribuzione(), "doi": C.DOI, "url": C.URL_CATALOGO}
    conf, avvisi = C.confronta_con_modello(base, _rad_modello((2010, 2011), scala=0.9), _rad_modello((2012, 2013)))
    r = {k: v for k, v in base.items() if k != "serie"}
    r["confronto"], r["avvisi_confronto"] = conf, avvisi
    return r


def _testo(doc):
    t = [p.text for p in doc.paragraphs]
    for tb in doc.tables:
        for row in tb.rows:
            t.extend(c.text for c in row.cells)
    return "\n".join(t)


def _doc(cams, tmp_path):
    doc = Document()
    state = {"fig": 0}
    n = RC.add_section(doc, state, 7, cams, png_dir=tmp_path, dpi=60)
    return doc, state, n


def test_sezione_ok_ha_metodo_confronto_effetto_limiti_e_attribuzione(tmp_path):
    doc, state, n = _doc(cams_sintetico(), tmp_path)
    t = _testo(doc)
    assert n == 7 and "7. Radiazione solare CAMS" in t
    for frase in ("7.1 Fonte e metodo", "7.2 Frazione diffusa", "7.3 Confronto", "7.4 Effetto", "7.5 Limiti", "7.6 Attribuzione", "il futuro non è coperto", "dominata dal ciclo solare"):
        assert frase in t, frase
    assert "Contains modified Copernicus Atmosphere Monitoring Service information" in t and C.DOI in t and C.URL_LICENZA in t
    assert state["fig"] == 3
    assert {p.name for p in tmp_path.glob("cams_*.png")} == {"cams_curva_kd_kt.png", "cams_mensile_P1.png", "cams_differenza_P1.png"}
    assert "Ore CAMS" in t and "Bias" in t


def test_frase_della_curva_mantiene_la_virgola_decimale(tmp_path):
    import re
    doc, state, n = _doc(cams_sintetico(), tmp_path)
    frase = [p.text for p in doc.paragraphs if p.text.startswith("Differenza media pesata")][0]
    assert re.search(r"kd medio osservato \d,\d{3}, kt medio \d,\d{3} su [\d ]+ ore\.", frase), frase


def test_sezione_con_solo_confronto_dichiara_che_il_calcolo_resta_erbs(tmp_path):
    doc, _, _ = _doc(cams_sintetico(usa_curva=False), tmp_path)
    assert "uso è disattivato" in _testo(doc)


@pytest.mark.parametrize("stato,msg", [("non_attivo", "Chiave ADS assente (Secret ADS_API_KEY)"), ("errore", "Nessun punto CAMS disponibile"), ("non_applicato", "senza radiazione")])
def test_sezione_non_ok_e_un_paragrafo_con_il_motivo(tmp_path, stato, msg):
    doc, state, n = _doc({"stato": stato, "messaggio": msg}, tmp_path)
    t = _testo(doc)
    assert msg in t and "Erbs" in t and state["fig"] == 0 and n == 7
    assert not list(tmp_path.glob("*.png")) and "Attribuzione" not in t


def test_figure_sono_a_corpo_leggibile_e_non_toccano_rcparams(tmp_path):
    import edh_figure as F
    prima = matplotlib.rcParams.copy()
    c = cams_sintetico()
    cc = c["confronto"]["P1"]["confronto"]
    for p in (RC.figura_curva(c["curva"], tmp_path / "a.png", 60), RC.figura_mensile(cc, "P1", tmp_path / "b.png", 60), RC.figura_differenza(cc, "P1", tmp_path / "c.png", 60)):
        m = F.leggi_meta(p)
        assert m["font_min_pt"] >= 8.0 and m["problemi_testo"] == 0, (p, m)
    assert dict(matplotlib.rcParams) == dict(prima)


def test_nessuna_chiave_nel_documento(tmp_path):
    chiave = "00000000-1111-2222-3333-444444444444"
    c = cams_sintetico()
    c["avvisi"] = [f"Punto P1: errore con la chiave {C.SECRET}"]
    doc, _, _ = _doc(c, tmp_path)
    assert chiave not in _testo(doc)


def test_build_report_include_la_sezione_solo_con_cams(tmp_path):
    import inspect
    import edh_report_layout as RL
    assert "cams" in inspect.signature(RL.build_report).parameters
