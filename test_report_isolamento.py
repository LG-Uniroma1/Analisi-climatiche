# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Isolamento dei report (AC-04): report A con rischio e pesi, poi report B senza rischio nello stesso processo: nessun dato di A in B."""
import warnings

import matplotlib
matplotlib.use("Agg")
import pytest
from docx import Document

import edh_climate as E
import edh_pipeline as P
import edh_report_layout as RL
import edh_report_sections as S
import edh_report_weights as RW
from test_report import _raw
from test_rischio_sottoindici import rischio_senza_modello, sint_res, sint_zone

TITOLO = "Pesi e intervalli del rischio"


@pytest.fixture(scope="module")
def ctx(tmp_path_factory):
    saved = matplotlib.rcParams.copy()
    orig = (S.assumptions, S.add_appendices)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            r, n = sint_res()
            z = sint_zone()
            rh, rf = _raw(2008, 2013, 0.0, 1), _raw(2030, 2035, 3.0, 2)
            ih, if_ = E.compute_indicators(rh), E.compute_indicators(rf)
            clim = {"raw_h": rh, "raw_f": rf, "ind_h": ih, "ind_f": if_, "delta": if_.mean("year") - ih.mean("year"), "mask": None, "windows": ((2008, 2013), (2030, 2035))}
            risk = P.run_risk_multi(z, r, with_sensitivity=True, sens_n=20)
            d = tmp_path_factory.mktemp("iso")
            yield {"a": {"zones": z, "climate": clim, "risk": risk}, "b": {"zones": z, "climate": clim, "risk": None}, "dir": d}
    finally:
        RW.restore()
        S.assumptions, S.add_appendices = orig
        matplotlib.rcParams.update(saved)
        import matplotlib.pyplot as plt
        plt.close("all")


def _build(out, path):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return RL.build_report(out, path, location="Test", per_variable=False, basemap=False)


def _titoli(p):
    return [x.text for x in Document(p).paragraphs if x.style.name.startswith("Heading") and TITOLO in x.text]


def _testo(p):
    d = Document(p)
    return "\n".join(x.text for x in d.paragraphs) + "\n" + "\n".join(c.text for t in d.tables for r in t.rows for c in r.cells)


def test_report_A_con_rischio_poi_B_senza_rischio_con_apply(ctx):
    assert RW.apply(ctx["a"], 20, 0.4) is True
    pa = _build(ctx["a"], ctx["dir"] / "a.docx")
    assert _titoli(pa) and TITOLO in _testo(pa) and RW._state["risk"] is not None
    assert RW.apply(ctx["b"], 20, 0.4) is False             # nessun rischio: ganci e stato di A rimossi
    assert RW._state["risk"] is None and S.assumptions is not RW._assumptions and S.add_appendices is not RW._add_appendices
    pb = _build(ctx["b"], ctx["dir"] / "b.docx")
    tb = _testo(pb)
    assert not _titoli(pb) and "Pesi di H, E e V usati in questa elaborazione" not in tb
    assert "Peso configurato normalizzato" not in tb and "Rischio per sotto-indice" not in tb


def test_report_B_senza_apply_non_eredita_il_rischio_di_A(ctx):
    RW.restore()
    RW.apply(ctx["a"], 20, 0.4)                              # A lascia i ganci attivi (come in una sessione che non chiama restore)
    assert RW._state["risk"] is not None
    pb = _build(ctx["b"], ctx["dir"] / "b2.docx")            # B senza rischio e senza nuova apply
    assert not _titoli(pb) and "Pesi di H, E e V usati in questa elaborazione" not in _testo(pb)
    pa = _build(ctx["a"], ctx["dir"] / "a2.docx")            # e A, rifatto dopo B, ha ancora i suoi pesi
    assert len(_titoli(pa)) == 1


def test_apply_ripetuto_con_rischio_ripristina_e_non_duplica(ctx):
    RW.restore()
    assert RW.apply(ctx["a"], 20, 0.4) is True and RW.apply(ctx["a"], 20, 0.4) is False
    assert len(_titoli(_build(ctx["a"], ctx["dir"] / "a3.docx"))) == 1
    RW.apply(ctx["b"], 20, 0.4)
    assert S.assumptions is not RW._assumptions
