# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""sens_seed esplicito nel rischio a sotto-indici (AC-05): arriva al Monte Carlo, e nel manifest; validazioni prima del calcolo e prima dei download del clima."""
import json
import warnings

import pandas as pd
import pytest

import edh_pesi_ottimizzazione as OP
import edh_pipeline as P
from test_pipeline import _synthetic_ds, _zones

BASE = dict(with_sensitivity=True, sens_n=30)


@pytest.fixture(scope="module")
def res(tmp_path_factory):
    d = tmp_path_factory.mktemp("cache")
    return P.run_climate(P.prepare_zones(_zones()), hist_window=(2013, 2014), fut_window=(2030, 2031), cache_dir=d,
                         ds_hist=_synthetic_ds((2013, 2014)), ds_fut=_synthetic_ds((2030, 2031), temp_offset=2.5))


@pytest.fixture
def semi(monkeypatch):
    visti = []
    orig = OP.monte_carlo
    monkeypatch.setattr(OP, "monte_carlo", lambda *a, **k: (visti.append((k["seed"], k["spread"])), orig(*a, **k))[1])
    return visti


def _rischio(res, **kw):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return P.run_risk_multi(P.prepare_zones(_zones()), res, **{**BASE, **kw})


def test_seed_e_spread_inoltrati_al_monte_carlo(res, semi):
    _rischio(res, sens_seed=7)
    _rischio(res)
    _rischio(res, sens_spread=1.0)
    assert semi == [(7, 0.4), (0, 0.4), (0, 1.0)]


def test_predefinito_zero_e_risultati_riproducibili(res):
    d = _rischio(res)["sensitivity"]
    e = _rischio(res, sens_seed=0)["sensitivity"]
    f = _rischio(res, sens_seed=1)["sensitivity"]
    g = _rischio(res, sens_seed=1)["sensitivity"]
    pd.testing.assert_frame_equal(d, e)
    pd.testing.assert_frame_equal(f, g)
    assert not d.equals(f)
    assert not d.equals(_rischio(res, sens_spread=1.0)["sensitivity"])


def test_seed_nel_manifest_e_manifest_riproducibile(res, tmp_path):
    for x in "ab":
        P.save_all(tmp_path / x, res, risk_out=_rischio(res, sens_seed=5), params=dict(sens_n=30, sens_spread=0.4, sens_seed=5))
    ma, mb = (json.loads((tmp_path / x / "pipeline_manifest.json").read_text(encoding="utf-8")) for x in "ab")
    assert ma["sensibilita"] == {"calcolata": True, "n": 30, "spread": 0.4, "seed": 5} and ma["parametri"]["sens_seed"] == 5
    for m in (ma, mb):
        for k in ("run_id", "creato_il", "artifacts"):
            m.pop(k)
    assert ma == mb                                                         # stessa configurazione e stesso seed: stesso manifest tranne identificativo e istante


def test_seed_senza_sensibilita_non_e_dichiarato_come_usato(res, tmp_path):
    P.save_all(tmp_path, res, risk_out=_rischio(res, with_sensitivity=False), params=dict(sens_n=30, sens_spread=0.4, sens_seed=9))
    m = json.loads((tmp_path / "pipeline_manifest.json").read_text(encoding="utf-8"))
    assert m["sensibilita"] == {"calcolata": False, "n": None, "spread": None, "seed": None}


@pytest.mark.parametrize("kw", [{"sens_seed": -1}, {"sens_seed": 1.5}, {"sens_seed": True}, {"sens_seed": "a"}, {"sens_n": 0}, {"sens_spread": 0}, {"sens_spread": float("nan")}])
def test_parametri_non_validi_rifiutati_prima_del_calcolo(res, kw, semi):
    with pytest.raises(ValueError):
        _rischio(res, **kw)
    assert semi == []


def test_argomento_climatico_sconosciuto_rifiutato_prima_dei_download(monkeypatch):
    chiamate = []
    monkeypatch.setattr(P.E, "run_analysis", lambda *a, **k: chiamate.append(1))
    with pytest.raises(TypeError, match="sconosciuti per il clima.*sens_sed"):
        P.run_pipeline(_zones(), sens_sed=3, hist_window=(2013, 2014), fut_window=(2030, 2031))               # refuso: non deve finire nel clima
    assert chiamate == []
