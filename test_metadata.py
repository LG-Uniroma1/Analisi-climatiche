# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Manifest unico e completo (AC-01): costruito dalla pipeline senza il report, stato del rischio esplicito, nessun dato ereditato, niente NaN o Infinity, scrittura atomica."""
import json
import math
import os

import numpy as np
import pandas as pd
import pytest

import edh_metadata as MD
import edh_pipeline as P
from test_pipeline import _synthetic_ds, _zones

BASE = dict(hist_window=(2013, 2014), fut_window=(2030, 2031))


@pytest.fixture(scope="module")
def res(tmp_path_factory):
    d = tmp_path_factory.mktemp("cache")
    return P.run_climate(P.prepare_zones(_zones()), hist_window=(2013, 2014), fut_window=(2030, 2031), cache_dir=d,
                         ds_hist=_synthetic_ds((2013, 2014)), ds_fut=_synthetic_ds((2030, 2031), temp_offset=2.5))


@pytest.fixture
def pipe(res, monkeypatch):
    monkeypatch.setattr(P, "run_climate", lambda *a, **k: res)
    return P.run_pipeline


def _con_rischio(pipe, outdir, sens_n=None, **kw):
    """Clima con run_pipeline, poi rischio a sotto-indici (run_risk_multi) e salvataggio completo con il manifest (come la sezione 6d del notebook)."""
    import warnings
    out = pipe(_zones(), **{**BASE, **kw})
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        risk_out = P.run_risk_multi(out["zones"], out["climate"], with_sensitivity=sens_n is not None, **({"sens_n": sens_n} if sens_n else {}))
    params = dict(sens_n=sens_n, sens_spread=0.4, sens_seed=0)
    P.save_all(outdir, out["climate"], risk_out=risk_out, env_checks=out["env_checks"], run_id=out["run_id"], params=params)
    out["risk"] = risk_out
    return out


def _strict(path):
    def rifiuta(c):
        raise ValueError(f"costante non ammessa: {c}")
    return json.loads(path.read_text(encoding="utf-8"), parse_constant=rifiuta)


def test_run_pipeline_scrive_pesi_e_stato_senza_report(pipe, tmp_path):
    out = _con_rischio(pipe, tmp_path, sens_n=10)
    m = _strict(tmp_path / "pipeline_manifest.json")
    assert m["schema_version"] == MD.SCHEMA_VERSION and m["run_id"] == out["run_id"]
    assert m["risk_status"] == "computed"
    assert "tropical_nights" in m["pesi_rischio"]["pericolo"]
    assert m["sensibilita"]["calcolata"] is True and m["sensibilita"]["n"] == 10 and m["sensibilita"]["spread"] == 0.4
    assert {"contract", "windows", "env_checks", "software", "parametri", "artifacts"} <= set(m)
    assert "rischio_caldo_multi.csv" in m["artifacts"] and "pipeline_manifest.json" not in m["artifacts"]
    assert not list(tmp_path.glob("*.tmp"))


def test_run_senza_rischio_dichiara_not_requested(pipe, tmp_path):
    pipe(_zones(), outdir=tmp_path, **BASE)
    m = _strict(tmp_path / "pipeline_manifest.json")
    assert m["risk_status"] == "not_requested" and "pesi_rischio" not in m
    assert m["sensibilita"]["calcolata"] is False


def test_nuovo_run_non_eredita_pesi_del_precedente(pipe, tmp_path):
    a = _con_rischio(pipe, tmp_path)
    assert "pesi_rischio" in _strict(tmp_path / "pipeline_manifest.json")
    b = pipe(_zones(), outdir=tmp_path, **BASE)
    m = _strict(tmp_path / "pipeline_manifest.json")
    assert m["run_id"] == b["run_id"] != a["run_id"]
    assert "pesi_rischio" not in m and m["risk_status"] == "not_requested"


def test_serializzazione_non_ammette_nan_e_infinity():
    d = {"a": float("nan"), "b": [math.inf, -math.inf, np.float64("nan")], "c": np.int64(3), "d": pd.NA, "e": (1, 2)}
    s = MD.dumps(d)
    assert "NaN" not in s and "Infinity" not in s
    assert json.loads(s) == {"a": None, "b": [None, None, None], "c": 3, "d": None, "e": [1, 2]}


def test_errore_di_scrittura_non_distrugge_il_manifest_precedente(tmp_path, monkeypatch):
    p = tmp_path / "m.json"
    MD.write_json_atomic(p, {"v": 1})
    prima = p.read_text(encoding="utf-8")
    monkeypatch.setattr(os, "replace", lambda *a, **k: (_ for _ in ()).throw(OSError("disco pieno")))
    with pytest.raises(OSError):
        MD.write_json_atomic(p, {"v": 2})
    monkeypatch.undo()
    assert p.read_text(encoding="utf-8") == prima
    assert not list(tmp_path.glob("*.tmp"))


def test_scritture_concorrenti_usano_temporanei_diversi(tmp_path):
    seen = []
    orig = os.replace
    def spia(a, b):
        seen.append(a)
        return orig(a, b)
    import unittest.mock as um
    with um.patch.object(os, "replace", spia):
        MD.write_json_atomic(tmp_path / "m.json", {"v": 1})
        MD.write_json_atomic(tmp_path / "m.json", {"v": 2})
    assert len(set(seen)) == 2 and json.loads((tmp_path / "m.json").read_text(encoding="utf-8")) == {"v": 2}


def test_nessun_token_nel_manifest(pipe, tmp_path):
    pipe(_zones(), outdir=tmp_path, token="SEGRETO-12345", **BASE)
    testo = (tmp_path / "pipeline_manifest.json").read_text(encoding="utf-8")
    assert "SEGRETO-12345" not in testo and "token" not in json.loads(testo)["parametri"].get("climate", {})


def test_run_id_unici():
    assert len({MD.new_run_id() for _ in range(50)}) == 50


def test_add_to_manifest_aggiorna_senza_perdere_il_resto(pipe, tmp_path):
    import edh_report_weights as RW
    out = _con_rischio(pipe, tmp_path)
    p = RW.add_to_manifest(tmp_path, out["risk"]["risk"], 500, 0.4)
    m = _strict(p)
    assert m["run_id"] == out["run_id"] and m["pesi_rischio"]["sensibilita"] == {"estrazioni": 500, "scarto": 0.4}


def test_add_to_manifest_porta_risk_status_a_computed_e_la_sensibilita_coerente(pipe, tmp_path):
    """Il manifest di run_pipeline e scritto prima del rischio (not_requested): dopo add_to_manifest non resta incoerente con pesi_rischio presenti."""
    import json
    import edh_report_weights as RW
    out = _con_rischio(pipe, tmp_path)
    p0 = tmp_path / "pipeline_manifest.json"
    m0 = json.loads(p0.read_text(encoding="utf-8")); m0["risk_status"] = "not_requested"; m0["sensibilita"] = {"calcolata": False, "n": None, "spread": None, "seed": None}
    p0.write_text(json.dumps(m0), encoding="utf-8")
    (tmp_path / "pesi_rischio.json").write_text("{}", encoding="utf-8")
    RW.add_to_manifest(tmp_path, out["risk"]["risk"], 500, 0.4, sens=object(), sens_seed=7)
    m = json.loads(p0.read_text(encoding="utf-8"))
    assert m["risk_status"] == "computed" and m["sensibilita"] == {"calcolata": True, "n": 500, "spread": 0.4, "seed": 7} and "pesi_rischio.json" in m["artifacts"]
    RW.add_to_manifest(tmp_path, out["risk"]["risk"], 500, 0.4)           # senza sensibilita: non risulta calcolata
    assert json.loads(p0.read_text(encoding="utf-8"))["sensibilita"]["calcolata"] is False
