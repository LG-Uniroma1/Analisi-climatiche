# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Test sintetici di edh_report_methods: sezioni aggiunte con e senza rischio. Nessun dato EDH reale."""
import tempfile
from pathlib import Path
import numpy as np
import pandas as pd
from docx import Document
import edh_report_methods as M
import edh_report_sections as RS

NAMES = ["tmean", "TXx", "summer_days", "heatwave_days", "HDD", "prcptot", "rx1day", "heat_index_max", "h_heat_index_ge32", "wbgt_sun", "h_utci_sun_ge32", "h_tmr_sun_ge55", "h_tmr_sun_ge60", "h_utci_ge32", "h_utci_shade_ge32", "humidex", "twb", "apparent_t"]


def _inputs():
    tab = pd.DataFrame({"unita": "degC", "h_mean": 1.0, "h_std": 0.2, "f_mean": 2.0, "f_std": 0.3, "delta": 1.0, "delta_pct": np.nan, "rumore": False}, index=NAMES)
    cards = [dict(var=v, kind="annuale") for v in NAMES] + [dict(var="t2m_c", kind="oraria")]
    risk = pd.DataFrame({"zone_id": ["a", "b"], "H_futuro": [.3, .4], "E": [.5, .5], "V": [.2, .3], "R_storico": [.1, .2], "R_futuro": [.3, .4], "dR": [.2, .2], "classe_futuro": ["media", "alta"]})
    sens = pd.DataFrame({"R_p5": [.2, .3], "R_p95": [.4, .5]}, index=["a", "b"])
    return tab, cards, risk, sens


def _run(risk, sens, cards):
    tab = _inputs()[0]
    d = Path(tempfile.mkdtemp()); (d / "immagini").mkdir(); (d / "immagini" / "delta_tmean.png").write_bytes(b"x"); (d / "dati_climatici.xlsx").write_bytes(b"x")
    doc = Document(); n = RS.add_appendices(doc, 5, tab, cards, risk, sens, d, d / "r.docx", d / "immagini", None, [])
    heads = [p.text for p in doc.paragraphs if p.style.name.startswith("Heading")]
    cells = " ".join(c.text for t in doc.tables for row in t.rows for c in row.cells)
    return n, heads, cells, "\n".join(p.text for p in doc.paragraphs)


def test_sections_with_risk():
    _, cards, risk, sens = _inputs()
    n, heads, cells, txt = _run(risk, sens, cards)
    assert n == 11
    for h in ("6. Copertura del report", "7. Formule e metodi di calcolo", "8. Riferimenti", "9. Limiti dell'approccio", "10. Output grafici", "11. Output in forma di dati"):
        assert h in heads
    assert "Rischio da caldo" in " ".join(heads) and "inclusa (2 zone)" in cells and "Tabella completa del rischio per zona" in heads
    assert "[1]" in txt and "PNG/HTML" in cells and "dati_climatici.xlsx" in cells


def test_sections_without_risk_say_so():
    _, cards, _, _ = _inputs()
    n, heads, cells, txt = _run(None, None, cards)
    assert "NON inclusa" in cells and "Rischio da caldo" not in " ".join(heads) and "Tabella completa del rischio per zona" not in heads


def test_missing_card_is_reported():
    _, cards, _, _ = _inputs()
    n, heads, cells, txt = _run(None, None, [c for c in cards if c["var"] != "humidex"])
    assert "humidex" in cells
