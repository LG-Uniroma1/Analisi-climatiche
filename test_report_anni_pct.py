# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Variazione percentuale con un decimale e zero senza segno; anni delle finestre nei testi del report (non 20 fissi). Solo dati sintetici."""
import re

import numpy as np
import pandas as pd
import pytest

import edh_nd as ND
import edh_report as R
import edh_report_methods as M
from test_report import out  # noqa: F401  (fixture)
from test_report_compatto import _build


def test_zero_senza_segno():
    for x in (-0.04, -0.0, 0.0, 0.04, -0.049):
        assert ND.zero_senza_segno(x) == 0.0 and str(ND.zero_senza_segno(x)) == "0.0"
    assert ND.zero_senza_segno(-0.14) == -0.1 and ND.zero_senza_segno(80.94) == 80.9


def test_cella_e_testo_un_decimale():
    f = R.fnum
    assert ND.cella_report(-0.044, 315.65, "mm", f) == "0,0"
    assert ND.cella_report(-0.14, 315.65, "mm", f) == "-0,1"
    assert ND.cella_report(80.94, 100.0, "giorni/anno", f) == "80,9"
    assert ND.cella_report(80.9, 2.0, "giorni/anno", f) == "n.d."           # base piccola: invariato
    assert ND.cella_report(float("nan"), 15.0, "degC", f) == "—"                       # unita senza percentuale: invariato
    assert R.pct_txt(-0.04) == "0,0%" and R.pct_txt(0.0) == "0,0%" and R.pct_txt(80.94) == "+80,9%" and R.pct_txt(-0.14) == "-0,1%"


def test_colonna_var_pct_arrotonda_e_non_ha_meno_zero():
    d = pd.DataFrame({"p": [-0.04, 12.345, np.nan, np.nan], "s": [100.0, 100.0, 0.0, 100.0], "u": ["mm", "mm", "mm", "degC"]})
    o = ND.colonna_var_pct(d, "p", "s", "u")
    assert o["p"].iloc[0] == 0.0 and str(float(o["p"].iloc[0])) == "0.0" and o["p"].iloc[1] == 12.3
    assert o["p"].iloc[2] == ND.ND_STORICO_ZERO and o["p"].iloc[3] == ND.NON_APPLICABILE


def _testo(d):
    t = "\n".join(p.text for p in d.paragraphs)
    return t + "\n" + "\n".join(c.text for tb in d.tables for r in tb.rows for c in r.cells)


@pytest.mark.parametrize("layout", ["completo", "compatto"])
def test_report_anni_reali_e_nessun_meno_zero(out, tmp_path, layout):
    d, _ = _build(out, tmp_path, layout)
    t = _testo(d)
    (h0, h1), (f0, f1) = out["climate"]["windows"]
    n = h1 - h0 + 1
    assert n != 20 and f1 - f0 + 1 == n
    assert "20 anni" not in t and "20 valori" not in t
    assert f"tra gli anni di ciascuna finestra (storico {h0}-{h1}: {n} anni; futuro {f0}-{f1}: {n} anni)" in t
    assert f"Finestre di {n} anni" in t and f"(storico {n} anni, futuro {n} anni)" in t
    assert not re.search(r"(?<![\w.,])[-−]0(?![\d,.])", "\n".join(c.text for tb in d.tables for r in tb.rows for c in r.cells if len(c.text) < 8))   # nessuna cella «-0»


def test_finestre_di_durata_diversa():
    M.imposta_anni(2008, 2013, 2030, 2039)
    try:
        assert M.testo_anni() == "6 e 10 anni" and M.sost_anni("Finestre di {ANNI}; storico {NH}, futuro {NF}") == "Finestre di 6 e 10 anni; storico 6, futuro 10"
    finally:
        M.imposta_anni(None, None, None, None)
    assert M.testo_anni() == "20 anni"
