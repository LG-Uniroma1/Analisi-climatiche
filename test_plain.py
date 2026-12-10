# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""edh_plain: sigle e codici sostituiti da nomi in italiano in grafici e report; figure CMCC escluse. Dati finti, nessuna rete."""
import io
import sys
import types

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest

import edh_plain as P


@pytest.fixture(autouse=True)
def _pulito():
    yield
    P.restore()
    P.RESIDUI.clear()
    plt.close("all")


def test_plain_codici_e_sigle():
    assert P.plain("tmean") == "Temperatura media"
    assert P.plain("Variazione di tmean e rx1day") == "Variazione di Temperatura media e Precipitazione massima in 1 giorno"
    assert P.plain("Giorni estivi (Tmax > 25 °C)") == "Giorni estivi (temperatura massima > 25 °C)"
    assert P.plain("Gradi-giorno di raffrescamento (CDD)") == "Gradi-giorno di raffrescamento"
    assert P.plain("Futuro (SSP3-7.0)") == "Futuro (scenario di emissioni elevate)"
    assert P.plain("WBGT massimo all'ombra") == "Temperatura a bulbo umido e globo massimo all'ombra"
    assert P.plain("Ora (UTC)") == "Ora (tempo universale coordinato)"
    assert P.plain("pericolo climatico (H), esposizione (E) e vulnerabilità (V)") == "pericolo climatico, esposizione e vulnerabilità"
    assert P.plain("Dev. std.") == "Deviazione standard" and P.plain("Var. %") == "Variazione percentuale"
    assert "UTCI" not in P.plain("h_utci_ge32") and "utci" not in P.plain("h_utci_ge32").lower().replace("indice universale", "")
    assert P.plain("Heat Index") == "Heat Index" and P.plain("Temperatura media") == "Temperatura media"


def test_plain_idempotente_e_numeri_intatti():
    for s in ("tmean [°C]", "TXx: futuro - storico", "R_futuro", "12,5 → 14,0", "h_wbgt_shade_ge28", "Rischio (R_storico)"):
        assert P.plain(P.plain(s)) == P.plain(s)
    assert P.plain("12,5 → 14,0") == "12,5 → 14,0" and P.plain("") == "" and P.plain(None) is None


def test_figura_testi_assi_legenda_barre_e_colorbar():
    P.apply(cmcc=False)
    fig, ax = plt.subplots()
    im = ax.imshow([[0, 1], [1, 2]])
    ax.set_title("tmean: futuro - storico"); ax.set_xlabel("Ora (UTC)"); ax.set_ylabel("TXx [°C]")
    fig.colorbar(im, label="wbgt_shade_max")
    ax.plot([0, 1], [0, 1], label="Futuro (SSP3-7.0)"); ax.legend()
    fig2, ax2 = plt.subplots()
    ax2.barh([0, 1], [1, 2]); ax2.set_yticks([0, 1]); ax2.set_yticklabels(["R_storico", "zone_id"])
    fig.savefig(io.BytesIO(), format="png"); fig2.savefig(io.BytesIO(), format="png")
    assert ax.get_title() == "Temperatura media: futuro - storico" and ax.get_xlabel() == "Ora (tempo universale coordinato)"
    assert ax.get_ylabel() == "Temperatura massima assoluta [°C]"
    assert [t.get_text() for t in ax.get_legend().get_texts()] == ["Futuro (scenario di emissioni elevate)"]
    assert fig.axes[1].get_ylabel() == "Temperatura a bulbo umido e globo massimo all'ombra"
    fig2.canvas.draw()
    assert isinstance(ax.xaxis.get_major_formatter(), matplotlib.ticker.ScalarFormatter) and [x.get_text() for x in ax.get_xticklabels()][:1] != [""]
    assert [t.get_text() for t in ax2.get_yticklabels()] == ["Rischio storico", "Zona"]


def test_figure_cmcc_non_modificate_e_altre_si(monkeypatch):
    cmcc = types.ModuleType("edh_cmcc")

    def grafico_cmcc():
        fig, ax = plt.subplots(); ax.set_title("tmean CMCC"); fig.savefig(io.BytesIO(), format="png"); return fig

    def _privata():
        return 1

    grafico_cmcc.__module__ = "edh_cmcc"
    cmcc.grafico_cmcc, cmcc._privata = grafico_cmcc, _privata
    monkeypatch.setitem(sys.modules, "edh_cmcc", cmcc)
    try:
        done = P.apply()
        assert "edh_cmcc.grafico_cmcc" in done and not any("_privata" in d for d in done)
        f1 = cmcc.grafico_cmcc()
        assert f1.axes[0].get_title() == "tmean CMCC"
        fig, ax = plt.subplots(); ax.set_title("tmean"); fig.savefig(io.BytesIO(), format="png")
        assert ax.get_title() == "Temperatura media"
        assert P._SKIP[0] == 0
    finally:
        P.restore()   # prima che monkeypatch ripristini sys.modules: restore() cerca i moduli per nome


def test_apply_due_volte_e_restore():
    orig = matplotlib.backend_bases.FigureCanvasBase.print_figure
    a = P.apply(cmcc=False)
    b = P.apply(cmcc=False)
    assert "figure" in a and "figure" not in b
    P.restore()
    assert matplotlib.backend_bases.FigureCanvasBase.print_figure is orig


def test_residui_segnalati():
    P.apply(cmcc=False)
    fig, ax = plt.subplots(); ax.set_title("codice_nuovo e ZYXW"); fig.savefig(io.BytesIO(), format="png")
    assert "codice_nuovo" in P.residui() and "ZYXW" in P.residui() and "ISTAT" not in P.residui()


def test_docx_testo_tabelle_e_campi(tmp_path):
    docx = pytest.importorskip("docx")
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    d = docx.Document()
    d.add_heading("Tmax e tmean", 1)
    d.add_paragraph("Il confronto usa WBGT e UTCI nello scenario SSP3-7.0.")
    t = d.add_table(rows=1, cols=2); t.rows[0].cells[0].text = "Dev. std."; t.rows[0].cells[1].text = "TXx"
    run = d.add_paragraph().add_run()
    for kind, txt in (("begin", None), (None, " PAGE "), ("end", None)):
        if kind:
            el = OxmlElement("w:fldChar"); el.set(qn("w:fldCharType"), kind)
        else:
            el = OxmlElement("w:instrText"); el.set(qn("xml:space"), "preserve"); el.text = txt
        run._r.append(el)
    p = tmp_path / "r.docx"
    d.save(p)
    assert "WBGT" in P.scan_docx(p) or "UTCI" in P.scan_docx(p)
    P.humanize_docx(p)
    d2 = docx.Document(p)
    txt = chr(10).join(x.text for x in d2.paragraphs)
    assert "Temperatura massima e Temperatura media" in txt or "temperatura massima e Temperatura media" in txt
    assert "temperatura a bulbo umido e globo" in txt and "indice universale di clima termico" in txt and "scenario di emissioni elevate" in txt
    assert d2.tables[0].rows[0].cells[0].text == "Deviazione standard" and d2.tables[0].rows[0].cells[1].text == "Temperatura massima assoluta"
    assert " PAGE " in "".join(e.text for e in d2.element.body.iter(qn("w:instrText")))
    assert "WBGT" not in P.scan_docx(p)


def test_build_report_e_label_avvolti(monkeypatch, tmp_path):
    docx = pytest.importorskip("docx")
    rep = types.ModuleType("edh_report")
    rep.LABELS = {"TXx": "Massima assoluta giornaliera (TXx)", "tmean": "Temperatura media"}
    rep.label = lambda v: rep.LABELS.get(v, v)

    def build_report(out, path):
        d = docx.Document(); d.add_paragraph("tmean in aumento"); d.save(path); return path

    rep.build_report = build_report
    monkeypatch.setitem(sys.modules, "edh_report", rep)
    try:
        P.apply(cmcc=False)
        assert rep.label("TXx") == "Massima assoluta giornaliera" and rep.label("tmean") == "Temperatura media" and rep.label("rx5day") == "Precipitazione massima in 5 giorni consecutivi"
        p = rep.build_report(None, tmp_path / "x.docx")
        assert docx.Document(p).paragraphs[0].text == "Temperatura media in aumento"
    finally:
        P.restore()   # prima che monkeypatch ripristini sys.modules: altrimenti restore() scrive la build_report finta nel vero edh_report
