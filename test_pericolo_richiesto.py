"""Pericolo richiesto, eseguito ed escluso (AC-03): motivazioni, pesi e range originali degli esclusi, mancante diverso da zero, pesi non arrotondati."""
import copy
import json
import warnings

import numpy as np
import pytest
from docx import Document

import edh_metadata as MD
import edh_pipeline as P
import edh_report_weights as RW
from test_pipeline import _synthetic_ds, _zones


@pytest.fixture(scope="module")
def res(tmp_path_factory):
    d = tmp_path_factory.mktemp("cache")
    return P.run_climate(P.prepare_zones(_zones()), hist_window=(2013, 2014), fut_window=(2030, 2031), cache_dir=d,
                         ds_hist=_synthetic_ds((2013, 2014)), ds_fut=_synthetic_ds((2030, 2031), temp_offset=2.5))


def _risk(res, cfg, **kw):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return P.run_risk(P.prepare_zones(_zones()), res, hazard="caldo_sole", hazard_cfg={"caldo_sole": cfg}, **kw)["risk"]


CFG = {"tropical_nights": (1.0, (0, 60)), "very_hot_days": (1.0, (0, 40)), "h_utci_ge32": (1.0, (0, 900))}      # il terzo richiede il sole: assente senza radiazione


def test_richiesto_effettivo_ed_escluso_con_motivo_e_valori_originali(res):
    r = _risk(res, CFG)
    at = r.attrs
    assert set(at["hazard_requested"]) == set(CFG) and at["hazard_requested"]["h_utci_ge32"] == {"peso": 1.0, "intervallo": [0.0, 900.0]}
    assert set(at["hazard_effective"]) == {"tropical_nights", "very_hot_days"} and at["hazard_missing"] == ["h_utci_ge32"]
    assert at["hazard_missing_detail"]["h_utci_ge32"] == {"motivo": "input_assente", "peso": 1.0, "intervallo": [0.0, 900.0]}     # peso e range originali dell'escluso conservati
    assert at["hazard_effective"]["tropical_nights"]["peso_inserito"] == 1.0 and at["hazard_effective"]["tropical_nights"]["peso_effettivo"] == 0.5


def test_pesi_non_arrotondati_nei_dati_e_arrotondati_solo_in_presentazione(res):
    cfg = {"tropical_nights": (1.0, (0, 60)), "very_hot_days": (1.0, (0, 40)), "hot_days": (1.0, (0, 150))}
    r = _risk(res, cfg)
    assert r.attrs["hazard_effective"]["hot_days"]["peso_effettivo"] == 1.0 / 3.0 and r.attrs["hazard_used"]["hot_days"] == 0.3333        # attributo storico arrotondato, esatto accanto
    d = MD.weights_dict(r)
    assert d["pericolo"]["hot_days"]["peso_usato"] == 1.0 / 3.0 and json.loads(MD.dumps(d))["pericolo"]["hot_days"]["peso_usato"] == 1.0 / 3.0
    doc = Document()
    RW.add_weights_section(doc, 1, r)
    assert "0,333" in [c.text for t in doc.tables for row in t.rows for c in row.cells]


def test_non_richiesto_e_motivi_nel_manifest_e_nel_report(res):
    r = _risk(res, CFG)
    d = MD.weights_dict(r)
    assert d["pericolo_esclusi"] == ["h_utci_ge32"] and d["pericolo_esclusi_dettaglio"]["h_utci_ge32"]["motivo"] == "input_assente"
    assert "h_wbgt_ge28" in d["pericolo_non_richiesto"] and "tropical_nights" not in d["pericolo_non_richiesto"]
    doc = Document()
    RW.add_weights_section(doc, 1, r)
    testo = "\n".join(p.text for p in doc.paragraphs)
    assert "h_utci_ge32 (peso inserito 1,000, intervallo 0-900)" in testo and "non vale zero" in testo


def test_indicatore_senza_valori_resta_mancante_non_zero(res):
    r2 = copy.deepcopy(res)
    r2["ind_h"] = r2["ind_h"].copy()
    r2["ind_h"]["tropical_nights"] = r2["ind_h"]["tropical_nights"] * np.nan
    r = _risk(r2, {"tropical_nights": (0.5, (0, 60)), "very_hot_days": (0.5, (0, 40))})
    assert r["H_storico"].isna().all() and r["R_storico"].isna().all()                  # non diventa 0 ne viene ignorato in silenzio
    q = r.attrs["hazard_quality"]["tropical_nights"]["storico"]
    assert q["stato"] == "dominio_non_valido" and q["zone_senza_valore"] == q["zone"] == 2
    assert "dominio_non_valido" in {v["stato"] for v in MD.weights_dict(r)["pericolo_qualita"]["tropical_nights"].values()}
    doc = Document()
    RW.add_weights_section(doc, 1, r)
    assert any("H non calcolabile (non zero)" in p.text for p in doc.paragraphs)


def test_valori_di_H_e_R_invariati(res):
    import edh_climate as E
    r = _risk(res, {"tropical_nights": (0.5, (0, 60)), "very_hot_days": (0.5, (0, 40))})
    for sc in ("storico", "futuro"):
        np.testing.assert_allclose(r[f"R_{sc}"].to_numpy(), E.risk_index(r[f"H_{sc}"], r["E"], r["V"], "geometric").to_numpy())
    assert r.attrs["hazard_missing"] == [] and r.attrs["hazard_missing_detail"] == {} and r.attrs["hazard_quality"] == {}
