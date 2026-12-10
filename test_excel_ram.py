# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""AC-11 (cella 8, Excel): scrittura un foglio alla volta, modalita streaming riga per riga e opzione include_hourly='auto'. Contenuto dei fogli invariato."""
import warnings

import numpy as np
import pandas as pd
import pytest

import edh_excel as X
from test_excel import out  # noqa: F401  (fixture del modulo test_excel)


def _leggi(p):
    return pd.read_excel(p, sheet_name=None)


def test_streaming_identico_a_scrittura_normale(out, tmp_path):  # noqa: F811
    a = X.export_excel(out, tmp_path / "a.xlsx", streaming=False)
    b = X.export_excel(out, tmp_path / "b.xlsx", streaming=True)
    sa, sb = _leggi(a), _leggi(b)
    assert list(sa) == list(sb)          # stessi fogli, stesso ordine
    for k in sa:
        x, y = sa[k], sb[k]
        if k == "LEGGIMI":   # la prima riga contiene l'orario di generazione (minuti): non e un dato da confrontare
            x, y = x.iloc[1:].reset_index(drop=True), y.iloc[1:].reset_index(drop=True)
        pd.testing.assert_frame_equal(x, y, check_dtype=False, obj=k)


def test_ordine_fogli_invariato(out, tmp_path):  # noqa: F811
    p = X.export_excel(out, tmp_path / "o.xlsx")
    nomi = list(_leggi(p))
    assert nomi[:4] == ["LEGGIMI", "Zone", "Stat_indicatori", "Delta_indicatori"]
    assert nomi[-4:] == ["Serie_orarie_storico", "Serie_orarie_futuro", "Stat_orarie", "Stat_Tmin_Tmax"][-4:] or "Stat_orarie" in nomi
    assert nomi.index("Serie_orarie_storico") < nomi.index("Serie_orarie_futuro") < nomi.index("Stat_orarie") < nomi.index("Stat_Tmin_Tmax")


def test_streaming_con_valori_mancanti_e_inf(tmp_path):
    import xlsxwriter  # noqa: F401
    df = pd.DataFrame({"t": pd.date_range("2020-01-01", periods=4, freq="h"), "x": [1.5, np.nan, np.inf, -np.inf],
                       "n": [1, 2, 3, 4], "b": [True, False, True, False], "s": ["a", None, "c", "d"]})
    p1, p2 = tmp_path / "1.xlsx", tmp_path / "2.xlsx"
    for p, stream in ((p1, False), (p2, True)):
        with pd.ExcelWriter(p, engine="xlsxwriter", **({"engine_kwargs": {"options": {"constant_memory": True}}} if stream else {})) as w:
            X._scrivi_foglio(w, "F", df, "xlsxwriter", stream)
    a, b = pd.read_excel(p1), pd.read_excel(p2)
    pd.testing.assert_frame_equal(a, b, check_dtype=False)


def test_include_hourly_auto_omette_oltre_soglia(out, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(X, "SOGLIA_RIGHE_ORARIE", 100)
    with pytest.warns(UserWarning, match="Fogli orari omessi"):
        p = X.export_excel(out, tmp_path / "au.xlsx", include_hourly="auto")
    nomi = list(_leggi(p))
    assert not any(n.startswith("Serie_orarie") for n in nomi) and "Stat_orarie" in nomi


def test_include_hourly_auto_sotto_soglia_include(out, tmp_path):  # noqa: F811
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        p = X.export_excel(out, tmp_path / "ok.xlsx", include_hourly="auto")
    assert "Serie_orarie_storico" in _leggi(p)


def test_streaming_auto_attivato_oltre_soglia(out, tmp_path, monkeypatch):  # noqa: F811
    visti = []
    orig = X._scrivi_foglio
    monkeypatch.setattr(X, "_scrivi_foglio", lambda w, n, d, e, s: (visti.append(s), orig(w, n, d, e, s))[1])
    monkeypatch.setattr(X, "SOGLIA_CELLE_STREAMING", 10)
    X.export_excel(out, tmp_path / "s.xlsx")
    assert visti and all(visti)
    visti.clear()
    monkeypatch.setattr(X, "SOGLIA_CELLE_STREAMING", 10 ** 9)
    X.export_excel(out, tmp_path / "n.xlsx")
    assert visti and not any(visti)
