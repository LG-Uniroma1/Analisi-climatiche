# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""edh_report_weights: pesi del rischio nel report e nel manifest. Documenti Word veri (python-docx), dati finti, nessuna rete."""
import json

import pytest
from docx import Document

import edh_report_sections as S
import edh_report_weights as RW

EV = {"x": {"group": "E", "weight": 3.0, "direction": 1, "norm": "absolute", "lo": 0.0, "hi": 10.0},
      "y": {"group": "E", "weight": 1.0, "direction": 1, "norm": "relative"},
      "z": {"group": "V", "weight": 0.3, "direction": -1, "norm": "absolute", "lo": 0.0, "hi": 100.0}}


class Rischio(list):
    """Segnaposto di un GeoDataFrame del rischio: lunghezza e attrs."""

    def __init__(self, **attrs):
        super().__init__([1, 2])
        self.attrs = attrs


def _risk(method="geometric", missing=()):
    return Rischio(hazard_cfg={"a": (0.5, (0.0, 10.0)), "b": (1.5, (0.0, 20.0))}, hazard_used={"a": 0.25, "b": 0.75}, hazard_missing=list(missing), ev_spec=EV, method=method)


@pytest.fixture(autouse=True)
def _pulito():
    RW.restore()
    yield
    RW.restore()


def test_weights_dict_pesi_inseriti_e_usati():
    d = RW.weights_dict(_risk(missing=["c"]), sens_n=200, sens_spread=0.5)
    assert d["pericolo"]["a"] == {"peso_inserito": 0.5, "peso_usato": 0.25, "intervallo": [0.0, 10.0]} and d["pericolo_esclusi"] == ["c"]
    ev = d["esposizione_vulnerabilita"]
    assert ev["x"]["peso_usato"] == pytest.approx(0.75) and ev["y"]["peso_usato"] == pytest.approx(0.25) and ev["z"]["peso_usato"] == pytest.approx(1.0)
    assert ev["x"]["normalizzazione"] == "assoluta 0-10" and ev["y"]["normalizzazione"] == "relativa tra le zone" and ev["z"]["normalizzazione"] == "assoluta 0-100 (inversa)"
    assert d["sensibilita"] == {"estrazioni": 200, "scarto": 0.5} and "scelte del valutatore" in d["nota"]
    json.dumps(d)


def test_manifest_aggiunge_la_voce_e_conserva_le_altre(tmp_path):
    (tmp_path / "pipeline_manifest.json").write_text(json.dumps({"windows": [[1995, 2014], [2030, 2049]]}), encoding="utf-8")
    p = RW.add_to_manifest(tmp_path, _risk(), 500, 0.4)
    m = json.loads(p.read_text(encoding="utf-8"))
    assert m["windows"] == [[1995, 2014], [2030, 2049]] and m["pesi_rischio"]["metodo"] == "geometric" and m["pesi_rischio"]["sensibilita"]["estrazioni"] == 500
    p2 = RW.add_to_manifest(tmp_path / "nuova", _risk("sum"))
    assert json.loads(p2.read_text(encoding="utf-8"))["pesi_rischio"]["metodo"] == "sum"


def test_sezione_del_documento():
    doc = Document()
    assert RW.add_weights_section(doc, 11, _risk("sum", missing=["c"]), 200, 0.5) == 11
    assert any(p.text == "11. Pesi e intervalli del rischio" for p in doc.paragraphs)
    t = doc.tables[0]
    assert len(t.rows) == 1 + 2 + 3 and t.rows[1].cells[1].text == "a" and t.rows[1].cells[2].text == "0,500" and t.rows[1].cells[3].text == "0,250"
    testo = "\n".join(p.text for p in doc.paragraphs)
    assert "scelte del valutatore" in testo and "(H + E + V) / 3" in testo and "esclusi" in testo and "200 estrazioni" in testo and "0,50" in testo


def _appendici_finte(doc, n, tab, cards, risk, sens, outdir, report_path, images_dir, png_dir, figures, ctx=None):
    n += 1
    doc.add_heading(f"{n}. Output dati", 1)
    return n


def test_ganci_assunzioni_e_appendice(monkeypatch):
    monkeypatch.setattr(S, "add_appendices", _appendici_finte)   # la vera add_appendices richiede il report completo: qui si prova solo il gancio
    ctx = {"risk": True}
    prima = S.assumptions("rischio", ctx)
    senza = S.assumptions("rischio", {"risk": False})   # testo fisso senza rischio calcolato, diverso da quello con rischio
    assert any(s.startswith("Sensibilità: Monte Carlo (500 estrazioni, σ = 0,4 lognormale)") for s in prima), "il testo fisso del rischio e cambiato: aggiornare edh_report_weights"
    originale = S.add_appendices
    try:
        assert RW.apply({"risk": {"risk": _risk("product"), "sensitivity": "tabella"}}, sens_n=200, sens_spread=0.5) is True
        assert RW.apply({"risk": {"risk": _risk("product"), "sensitivity": "tabella"}}, sens_n=300, sens_spread=1.0) is False
        dopo = S.assumptions("rischio", ctx)
        assert any(s.startswith("Sensibilità: Monte Carlo (300 estrazioni, σ = 1 lognormale)") for s in dopo)
        assert any(s.startswith("R = prodotto H x E x V") for s in dopo) and not any(s.startswith("R = media geometrica") for s in dopo)
        assert dopo[-1].startswith("Pesi di H, E e V usati") and S.assumptions("area", {}) == S.assumptions("area", {"risk": True})
        assert S.assumptions("rischio", {"risk": False}) == senza, "senza rischio calcolato i testi non cambiano"
        doc = Document()
        n = S.add_appendices(doc, 8, None, None, _risk(), None, None, "r.docx", None, None, [], {})
        assert n == 10 and [p.text for p in doc.paragraphs if p.style.name == "Heading 1"] == ["9. Output dati", "10. Pesi e intervalli del rischio"]
    finally:
        RW.restore()   # anche se un'asserzione fallisce, i ganci non restano installati per gli altri test
    assert S.add_appendices is originale and S.assumptions("rischio", ctx) == prima


def test_senza_sensibilita_non_dichiara_estrazioni():
    RW.apply({"risk": {"risk": _risk(), "sensitivity": None}}, sens_n=200, sens_spread=0.5)
    assert any(s.startswith("Sensibilità: Monte Carlo (500 estrazioni, σ = 0,4") for s in S.assumptions("rischio", {"risk": True}))


def test_senza_rischio_non_installa_nulla():
    o = S.add_appendices
    vuoto = Rischio()
    vuoto.clear()
    assert RW.apply({"risk": None}) is False and RW.apply({}) is False and RW.apply({"risk": {"risk": vuoto}}) is False
    assert S.add_appendices is o
