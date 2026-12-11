# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Variazione percentuale non definita (storico = 0): testo coerente in tabelle, Excel, CSV e report."""
import numpy as np
import pandas as pd

import edh_nd as ND
import edh_report as R
import edh_report_methods as RM


def test_testo_var_pct():
    assert ND.testo_var_pct(5.0, 1.0, "giorni/anno") is None
    assert ND.testo_var_pct(np.nan, 0.0, "ore") == "n.d. (storico = 0)"
    assert ND.testo_var_pct(np.nan, 0.0, "ore", breve=True) == "n.d."
    assert ND.testo_var_pct(np.nan, 0.0, "degC") == "—"          # l'unita ha la precedenza
    assert ND.testo_var_pct(np.nan, 3.0, "ore") == "n.d."        # NaN per altro motivo: nessun testo falso su storico = 0
    assert ND.testo_var_pct(None, 0.0) == "n.d. (storico = 0)"


def test_colonna_var_pct_non_cambia_i_dati():
    df = pd.DataFrame({"indicatore": ["a", "b", "c"], "storico": [0.0, 2.0, 1.0], "futuro": [3.0, 3.0, 1.0], "delta_pct": [np.nan, 50.0, 0.0]})
    t = ND.colonna_var_pct(df, "delta_pct", "storico")
    assert list(t["delta_pct"]) == ["n.d. (storico = 0)", 50.0, 0.0]
    assert pd.isna(df.loc[0, "delta_pct"]) and df["delta_pct"].dtype.kind == "f"      # originale intatto
    assert ND.colonna_var_pct(df.drop(columns="delta_pct"), "delta_pct", "storico").equals(df.drop(columns="delta_pct"))


def test_cella_e_nota_report():
    tab = pd.DataFrame({"unita": ["ore", "ore", "degC"], "h_mean": [0.0, 4.0, 15.0], "delta_pct": [np.nan, 25.0, np.nan]}, index=["a", "b", "c"])
    assert [ND.cella_report(tab.loc[k, "delta_pct"], tab.loc[k, "h_mean"], tab.loc[k, "unita"], R.fnum) for k in tab.index] == ["n.d.", "25", "—"]
    assert ND.serve_nota(tab)
    assert not ND.serve_nota(tab.loc[["b"]])
    assert "storico è 0" in ND.NOTA_BREVE


def test_tabella_metodi_con_storico_zero():
    from docx import Document
    tab = pd.DataFrame({"unita": ["ore", "ore"], "h_mean": [0.0, 4.0], "h_std": [0.0, 0.2], "f_mean": [2.0, 5.0], "f_std": [0.3, 0.2], "delta": [2.0, 1.0],
                        "delta_pct": [np.nan, 25.0], "rumore": [False, False]}, index=["h_wbgt_shade_ge31", "h_utci_ge32"])
    doc = Document()
    RM.add_data_outputs(doc, [], tab, None, None)
    celle = [c.text for t in doc.tables for row in t.rows for c in row.cells]
    assert "n.d." in celle and "25" in celle and "nan" not in " ".join(celle).lower()
    assert any("storico è 0" in p.text for p in doc.paragraphs)
