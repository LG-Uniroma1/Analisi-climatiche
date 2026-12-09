"""Test di edh_report_limiti: sezione «Limiti dell'approccio» con i numeri del rapporto di validazione (sintetico, bias imposto di +0,8 °C) o con il riferimento dichiarato."""
import json

import numpy as np
import pandas as pd
import pytest
import xarray as xr
from docx import Document

import edh_report_limiti as LIM
import edh_scala_pericolo as SP
import edh_validazione as V


def _ds(off, seed):
    idx = pd.date_range("2000-01-01", "2003-12-31")
    rng = np.random.default_rng(seed)
    t = 15 + 10 * np.sin(2 * np.pi * (idx.day_of_year - 110) / 365.25) + rng.normal(0, 2, len(idx)) + off
    d = {"tx": t + 5, "tn": t - 5, "tmedia": t, "rr": np.maximum(0, rng.normal(1, 3, len(idx)))}
    return xr.Dataset({k: (("time",), v) for k, v in d.items()}, coords={"time": idx})


@pytest.fixture(scope="module")
def rapporto():
    base = _ds(0.0, 1)
    mod = base + 0.8                                    # bias costante +0,8 °C su temperature (anche rr: irrilevante)
    mod["rr"] = base["rr"]
    return V.valida(mod, base, etichette={"area": "Roma (prova)"}, giornalieri=True)


def test_numeri_dal_rapporto(rapporto):
    n = LIM.numeri_validazione(rapporto)
    assert n["bias_tmedia"] == pytest.approx(0.8) and n["bias_tx"] == pytest.approx(0.8) and n["bias_tn"] == pytest.approx(0.8)
    assert n["area"] == "Roma (prova)" and n["n_siti"] == 1 and n["soglie_fisse"]
    assert any(v["differenza"] > 0 for v in n["soglie_fisse"].values())          # bias positivo: giorni sopra soglia sovrastimati


def test_testo_con_rapporto_ha_numeri_coerenti(rapporto):
    n = LIM.numeri_validazione(rapporto)
    t = LIM.testo_bias(n)
    assert "+0,80 °C sulla temperatura media" in t and "Roma (prova)" in t and "sovrastimati" in t
    k = max(n["soglie_fisse"], key=lambda i: abs(n["soglie_fisse"][i]["differenza"]))
    assert f"{n['soglie_fisse'][k]['modello']:.1f} giorni/anno contro {n['soglie_fisse'][k]['riferimento']:.1f}" in t


def test_senza_rapporto_dichiara_il_riferimento_non_rilevato():
    t = LIM.testo_bias(None)
    assert "+0,8 °C" in t and "non sono stati rilevati" in t and "proprietario" in t
    assert LIM.numeri_validazione(None) is None and LIM.numeri_validazione({"risultati": {}}) is None


def test_trova_rapporto_nelle_cartelle(tmp_path, rapporto):
    (tmp_path / "altro.json").write_text(json.dumps({"x": 1}), encoding="utf-8")
    (tmp_path / "rotto.json").write_text("{", encoding="utf-8")
    assert LIM.trova_rapporto([tmp_path, None, tmp_path / "manca"]) is None
    sub = tmp_path / "validazione"
    sub.mkdir()
    (sub / "rapporto.json").write_text(json.dumps(rapporto), encoding="utf-8")
    assert LIM.trova_rapporto([tmp_path])["contenuto_sha256"] == rapporto["contenuto_sha256"]


def test_limiti_coprono_i_temi_richiesti():
    t = " ".join(" ".join(f) for _, f in LIM.limiti_approccio())
    for parola in ("Screening", "5 km", "centroide", "Quantile Delta Mapping", "LST", "OpenStreetMap", "ISPRA", "Pesi preimpostati", "oltre la saturazione"):
        assert parola in t, parola
    with SP.usa(False):
        assert "troncata a 1" in " ".join(" ".join(f) for _, f in LIM.limiti_approccio())
    assert "tetto 3" in t and "1,44" in t


def test_documento_contiene_le_sezioni(rapporto):
    doc = Document()
    LIM.add_limiti_approccio(doc, LIM.numeri_validazione(rapporto))
    testo = "\n".join(p.text for p in doc.paragraphs)
    for titolo, _ in LIM.limiti_approccio():
        assert titolo in testo
    assert "+0,80 °C" in testo


def test_limiti_emissivita_superfici_non_urbane():
    testo = " ".join(f for _, fs in LIM.limiti_approccio() for f in fs)
    assert "Sobrino et al. 2004" in testo and "superfici non urbane" in testo and "0,97 e 0,99" in testo
