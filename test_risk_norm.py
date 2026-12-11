# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Normalizzazione relativa tra zone con una sola zona (o valori tutti uguali): min-max 0/0, componente dichiarata e non esclusa in silenzio."""
import warnings

import numpy as np
import pandas as pd
import pytest

import edh_risk_norm as N

SPEC_REL = {"norm": "relative", "group": "E", "weight": 0.5, "direction": 1}


def _attrs(n=1, **cols):
    base = {"densita_ab_km2": [5000.0] * n, "funzioni_sensibili": [228.0] * n, "anziani_pct": [26.0] * n, "impermeabilizzazione_pct": [50.0] * n, "verde_pct": [8.0] * n}
    base.update(cols)
    return pd.DataFrame(base, index=pd.Index([f"P{i + 1:02d}" for i in range(n)], name="zone_id"))


def test_relativa_degenere():
    assert N.relativa_degenere([5.0]) and N.relativa_degenere([3.0, 3.0]) and N.relativa_degenere([np.nan, 4.0])
    assert not N.relativa_degenere([1.0, 2.0])


def test_norm_component_una_zona_esclusa_e_neutro():
    z, info = N.norm_component(pd.Series([228.0]), SPEC_REL)
    assert z.isna().all() and info["degenere"] == "esclusa" and "non calcolabile" in info["norma"]
    z, info = N.norm_component(pd.Series([228.0]), SPEC_REL, "neutro")
    assert z.tolist() == [N.NEUTRO] == [0.5] and info["degenere"] == "neutro" and "neutro" in info["norma"]
    z, info = N.norm_component(pd.Series([3.0, 3.0, np.nan]), SPEC_REL, "neutro")      # valori tutti uguali: neutro solo dove il valore c'e
    assert z.iloc[:2].tolist() == [0.5, 0.5] and np.isnan(z.iloc[2])
    z, info = N.norm_component(pd.Series([1.0, 3.0]), SPEC_REL, "neutro")             # con 2 zone distinte il neutro non interviene
    assert z.tolist() == [0.0, 1.0] and "degenere" not in info


def test_degenere_non_valido():
    with pytest.raises(ValueError, match="degenere"):
        N.norm_component(pd.Series([1.0]), SPEC_REL, "zero")
    with pytest.raises(ValueError):
        N.ev_scores(_attrs(), degenere="zero")


def test_una_zona_esclusa_dichiarata_con_avviso_e_valori_invariati():
    with pytest.warns(UserWarning, match="funzioni_sensibili: normalizzazione relativa tra zone non calcolabile") as w:
        out, prov = N.ev_scores(_attrs())
    assert any("esclusa" in str(x.message) for x in w)
    # E = solo densita 5000/10000 = 0,5; E_n = 1: come prima (numeri invariati), ma ora l'esclusione e dichiarata
    assert out["E"].iloc[0] == pytest.approx(0.5) and out["E_n"].iloc[0] == 1
    assert prov["funzioni_sensibili"]["degenere"] == "esclusa"
    d = out.attrs["ev_diag"]
    assert d["quality_flags"][("P01", "funzioni_sensibili")] == "normalizzazione_non_calcolabile"


def test_una_zona_neutro_dichiarato():
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        out, prov = N.ev_scores(_attrs(), degenere="neutro")
    assert any("neutro" in str(x.message) and "funzioni_sensibili" in str(x.message) for x in w)
    assert out["E"].iloc[0] == pytest.approx(0.5 * 0.5 + 0.5 * 0.5) and out["E_n"].iloc[0] == 2
    d = out.attrs["ev_diag"]
    assert d["quality_flags"][("P01", "funzioni_sensibili")] == "neutro_dichiarato"
    assert d["effective_weights"][("P01", "funzioni_sensibili")] == pytest.approx(0.5)


def test_valori_tutti_uguali_tra_piu_zone():
    with pytest.warns(UserWarning, match="valori tutti uguali"):
        out, _ = N.ev_scores(_attrs(3, funzioni_sensibili=[4.0, 4.0, 4.0]))
    assert out["E_n"].tolist() == [1, 1, 1]


def test_due_zone_distinte_nessun_avviso():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        out, _ = N.ev_scores(_attrs(2, funzioni_sensibili=[2.0, 6.0]))
    assert out["E_n"].tolist() == [2, 2]
