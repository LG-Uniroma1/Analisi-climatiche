# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Pesi effettivi di E e V per zona (AC-02): tracciabilita senza cambiare i valori di E, V e R."""
import json

import numpy as np
import pandas as pd
import pytest
from docx import Document

import edh_metadata as MD
import edh_pipeline as P
import edh_report_weights as RW
import edh_risk_norm as N
from test_pipeline import _synthetic_ds, _zones



def _attrs(**cols):
    base = {"densita_ab_km2": [5000.0, 5000.0, 5000.0], "funzioni_sensibili": [0.0, 8.25, 16.5], "anziani_pct": [20.0] * 3,
            "impermeabilizzazione_pct": [50.0] * 3, "verde_pct": [10.0] * 3}
    base.update(cols)
    return pd.DataFrame(base, index=pd.Index(["a", "b", "c"], name="zone_id"))


def _d(out):
    return out.attrs["ev_diag"]


def test_valori_di_E_e_V_invariati_con_e_senza_diagnostica():
    a = _attrs(densita_ab_km2=[5000.0, np.nan, 12000.0])
    with pytest.warns(UserWarning, match="fuori dal range"):
        con, _ = N.ev_scores(a)
        senza, _ = N.ev_scores(a, diagnostics=False)
    pd.testing.assert_frame_equal(con, senza)
    assert "ev_diag" not in senza.attrs
    # valori a mano (funzioni pesate per km2 0, 8,25, 16,5 su scala assoluta 0-16,5 -> 0, 0,5, 1): a: E = 0,5*0,5 + 0,5*0 = 0,25; b: solo funzioni = 0,5; c: densita saturata a 1, funzioni 1 -> 1
    assert con["E"].round(6).tolist() == [0.25, 0.5, 1.0]
    assert con["E_n"].tolist() == [2, 1, 2]


def test_componente_mancante_in_una_sola_zona():
    out, _ = N.ev_scores(_attrs(densita_ab_km2=[5000.0, np.nan, 5000.0]))
    d = _d(out)
    w = d["effective_weights"]
    assert w[("b", "densita_ab_km2")] == 0.0 and w[("b", "funzioni_sensibili")] == 1.0
    assert w[("a", "densita_ab_km2")] == pytest.approx(0.5) and w[("a", "funzioni_sensibili")] == pytest.approx(0.5)
    assert d["quality_flags"][("b", "densita_ab_km2")] == "valore_mancante" and not d["valid_mask"][("b", "densita_ab_km2")]
    assert d["configured_weights"][("b", "densita_ab_km2")] == 0.5          # il peso configurato resta quello inserito


EV_REL = dict(N.EV_SPEC, funzioni_sensibili=dict(N.EV_SPEC["funzioni_sensibili"], norm="relative"))   # caso relativo (min-max tra zone): solo con specifica esplicita


def test_una_zona_funzioni_assolute_calcolate():
    a = _attrs().iloc[[0]]
    out, _ = N.ev_scores(a)
    d = _d(out)
    assert d["quality_flags"][("a", "funzioni_sensibili")] == "ok"
    assert d["effective_weights"][("a", "densita_ab_km2")] == pytest.approx(0.5) and d["effective_weights"][("a", "funzioni_sensibili")] == pytest.approx(0.5)
    assert out["E"].iloc[0] == pytest.approx(0.25) and out["E_n"].iloc[0] == 2          # 0,5 x 0,5 (densita) + 0,5 x 0 (nessuna funzione per km2)


def test_una_zona_funzioni_relative_escluse_con_specifica_esplicita():
    out, _ = N.ev_scores(_attrs().iloc[[0]], EV_REL)
    d = _d(out)
    assert d["quality_flags"][("a", "funzioni_sensibili")] == "normalizzazione_non_calcolabile"
    assert d["effective_weights"][("a", "densita_ab_km2")] == pytest.approx(1.0) and d["effective_weights"][("a", "funzioni_sensibili")] == 0.0
    assert out["E"].iloc[0] == pytest.approx(0.5) and out["E_n"].iloc[0] == 1


def test_conteggi_uguali_relativi_con_specifica_esplicita_e_assoluti_di_default():
    out, _ = N.ev_scores(_attrs(funzioni_sensibili=[3.0, 3.0, 3.0]), EV_REL)
    d = _d(out)
    assert set(d["quality_flags"].xs("funzioni_sensibili", level="componente")) == {"normalizzazione_non_calcolabile"}
    assert (d["effective_weights"].xs("funzioni_sensibili", level="componente") == 0).all()
    assert out["E"].tolist() == [0.5, 0.5, 0.5]
    out2, _ = N.ev_scores(_attrs(funzioni_sensibili=[3.0, 3.0, 3.0]))                 # scala assoluta: valori uguali non sono un caso degenere
    assert out2["E_n"].tolist() == [2, 2, 2] and out2["E"].iloc[0] == pytest.approx(0.5 * 0.5 + 0.5 * 3.0 / 16.5)


def test_peso_zero_non_contribuisce_e_somma_uno():
    spec = {k: dict(v) for k, v in N.EV_SPEC.items()}
    spec["funzioni_sensibili"]["weight"] = 0.0
    out, _ = N.ev_scores(_attrs(), spec)
    d = _d(out)
    assert set(d["quality_flags"].xs("funzioni_sensibili", level="componente")) == {"peso_zero"}
    assert (d["effective_weights"].xs("funzioni_sensibili", level="componente") == 0).all()
    assert (d["effective_weights"].xs("densita_ab_km2", level="componente") == 1.0).all()
    assert out["E"].tolist() == [0.5, 0.5, 0.5]


def test_gruppo_senza_dati_errore_e_diagnostica_senza_peso():
    a = _attrs(densita_ab_km2=[np.nan] * 3, funzioni_sensibili=[np.nan] * 3)
    with pytest.raises(ValueError, match="Componente E non calcolabile"):
        N.ev_scores(a)
    d = N.ev_diagnostics(a)
    assert (d["gruppo_somma_pesi"]["E"] == 0).all() and (d["gruppo_somma_pesi"]["V"] == 1).all()
    assert (d["effective_weights"].xs("densita_ab_km2", level="componente") == 0).all()


def test_colonna_assente_nel_diagnostico():
    a = _attrs().drop(columns=["verde_pct"])
    with pytest.warns(UserWarning, match="Colonne assenti"):
        out, _ = N.ev_scores(a)
    d = _d(out)
    assert (d["quality_flags"].xs("verde_pct", level="componente") == "colonna_assente").all()
    w = d["effective_weights"]
    assert w[("a", "anziani_pct")] == pytest.approx(0.35 / 0.70) and w[("a", "impermeabilizzazione_pct")] == pytest.approx(0.35 / 0.70)


@pytest.mark.parametrize("attrs", [_attrs(), _attrs(densita_ab_km2=[5000.0, np.nan, 12000.0]), _attrs().iloc[[0]], _attrs(funzioni_sensibili=[3.0] * 3)])
def test_somma_pesi_effettivi_del_gruppo_uguale_a_uno(attrs):
    d = _d(N.ev_scores(attrs)[0])
    assert np.allclose(d["gruppo_somma_pesi"].to_numpy(), 1.0)
    assert d["effective_weights"].index.names == ["zone_id", "componente"]


def test_fuori_range_segnalato_ma_usato():
    with pytest.warns(UserWarning, match="fuori dal range"):
        out, _ = N.ev_scores(_attrs(densita_ab_km2=[5000.0, 20000.0, 5000.0]))
    d = _d(out)
    assert d["quality_flags"][("b", "densita_ab_km2")] == "fuori_range" and d["valid_mask"][("b", "densita_ab_km2")]
    assert d["component_scores"][("b", "densita_ab_km2")] == 1.0


@pytest.fixture(scope="module")
def res(tmp_path_factory):
    d = tmp_path_factory.mktemp("cache")
    return P.run_climate(P.prepare_zones(_zones()), hist_window=(2013, 2014), fut_window=(2030, 2031), cache_dir=d,
                         ds_hist=_synthetic_ds((2013, 2014)), ds_fut=_synthetic_ds((2030, 2031), temp_offset=2.5))


def test_propagazione_a_manifest_csv_e_report(res, tmp_path):
    z = _zones().iloc[[0]]                                   # una zona: scala assoluta, funzioni sensibili calcolate (E_n = 2)
    zz = P.prepare_zones(z)
    risk_out = P.run_risk_multi(zz, res)
    P.save_all(tmp_path, res, risk_out=risk_out)
    r = risk_out["risk"]
    area = float((zz.to_crs(zz.estimate_utm_crs()).area / 1e6).iloc[0])
    zf = min(1.0, float(zz["funzioni_sensibili"].iloc[0]) / area / 16.5)
    assert r["E"].iloc[0] == pytest.approx(0.5 * 0.25 + 0.5 * zf) and r["E_n"].iloc[0] == 2
    m = json.loads((tmp_path / "pipeline_manifest.json").read_text(encoding="utf-8"))
    pe = m["pesi_rischio"]["pesi_effettivi"]["funzioni_sensibili"]
    assert pe["zone_escluse"] == 0 and pe["stati"] == {"ok": 1} and pe["peso_effettivo_max"] == pytest.approx(0.5)
    assert m["pesi_rischio"]["pesi_effettivi"]["densita_ab_km2"]["peso_effettivo_medio"] == pytest.approx(0.5)
    csv = pd.read_csv(tmp_path / "pesi_effettivi_zone.csv")
    assert {"zone_id", "componente", "peso_configurato", "peso_effettivo", "stato"} <= set(csv.columns) and len(csv) == 5
    assert "pesi_effettivi_zone.csv" in m["artifacts"]
    doc = Document()
    RW.add_weights_section(doc, 1, r)
    testo = "\n".join(p.text for p in doc.paragraphs)
    assert "riparto teorico" in testo and "Componente funzioni_sensibili: esclusa" not in testo
    celle = [c.text for t in doc.tables for row in t.rows for c in row.cells]
    assert "funzioni_sensibili" in celle and "normalizzazione relativa non calcolabile (meno di 2 zone distinte o valori uguali)" not in celle


def test_weights_dict_senza_diagnostica_invariato():
    class R:
        attrs = {"hazard_cfg": {"a": (0.5, (0, 10))}, "hazard_used": {"a": 1.0}, "ev_spec": {"x": dict(group="E", weight=1.0, norm="relative", direction=1)}, "method": "geometric"}
    d = MD.weights_dict(R())
    assert "pesi_effettivi" not in d and d["esposizione_vulnerabilita"]["x"]["peso_usato"] == 1.0


def test_R_invariato_dalla_diagnostica(res):
    import edh_climate as E
    z = P.prepare_zones(_zones())
    r = P.run_risk_multi(z, res)["risk"]
    for sc in ("storico", "futuro"):
        atteso = E.risk_index(r[f"H_{sc}"], r["E"], r["V"], "geometric")
        np.testing.assert_allclose(r[f"R_{sc}"].to_numpy(), atteso.to_numpy())
    area = (z.to_crs(z.estimate_utm_crs()).area / 1e6).to_numpy()
    zf = np.clip(z["funzioni_sensibili"].to_numpy(float) / area / 16.5, 0, 1)
    assert r["E"].round(6).tolist() == [round(0.5 * 0.25 + 0.5 * zf[0], 6), round(0.5 * 0.6 + 0.5 * zf[1], 6)]       # densita 2500 e 6000 su 10000; funzioni per km2 su scala assoluta 0-16,5
    assert r.attrs["ev_diag"] is not None
