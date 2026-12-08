"""sens_seed esplicito in run_pipeline (AC-05): arriva solo al rischio, e nel manifest, validazioni prima dei download."""
import json

import pandas as pd
import pytest

import edh_pipeline as P
from test_pipeline import _synthetic_ds, _zones

HZ = {"caldo_sole": {"tropical_nights": (0.5, (0, 60)), "very_hot_days": (0.5, (0, 40))}}
BASE = dict(hist_window=(2013, 2014), fut_window=(2030, 2031), hazard="caldo_sole", hazard_cfg=HZ, with_sensitivity=True, sens_n=30)


@pytest.fixture(scope="module")
def res(tmp_path_factory):
    d = tmp_path_factory.mktemp("cache")
    return P.run_climate(P.prepare_zones(_zones()), hist_window=(2013, 2014), fut_window=(2030, 2031), cache_dir=d,
                         ds_hist=_synthetic_ds((2013, 2014)), ds_fut=_synthetic_ds((2030, 2031), temp_offset=2.5))


@pytest.fixture
def spie(res, monkeypatch):
    clima, semi = [], []
    monkeypatch.setattr(P, "run_climate", lambda *a, **k: (clima.append(k), res)[1])
    orig = P.N.sensitivity_abs
    monkeypatch.setattr(P.N, "sensitivity_abs", lambda *a, **k: (semi.append(k["seed"]), orig(*a, **k))[1])
    return clima, semi


def test_seed_inoltrato_solo_al_rischio_e_non_al_clima(spie):
    clima, semi = spie
    P.run_pipeline(_zones(), sens_seed=7, **BASE)
    assert semi == [7] and "sens_seed" not in clima[0] and not {"sens_n", "sens_spread"} & set(clima[0])


def test_predefinito_zero_e_risultati_riproducibili(spie):
    clima, semi = spie
    d = P.run_pipeline(_zones(), **BASE)["risk"]["sensitivity"]
    e = P.run_pipeline(_zones(), sens_seed=0, **BASE)["risk"]["sensitivity"]
    f = P.run_pipeline(_zones(), sens_seed=1, **BASE)["risk"]["sensitivity"]
    g = P.run_pipeline(_zones(), sens_seed=1, **BASE)["risk"]["sensitivity"]
    assert semi == [0, 0, 1, 1]
    pd.testing.assert_frame_equal(d, e)
    pd.testing.assert_frame_equal(f, g)
    assert not d.equals(f)


def test_seed_nel_manifest_e_manifest_riproducibile(spie, tmp_path):
    P.run_pipeline(_zones(), sens_seed=5, outdir=tmp_path / "a", **BASE)
    P.run_pipeline(_zones(), sens_seed=5, outdir=tmp_path / "b", **BASE)
    ma, mb = (json.loads((tmp_path / x / "pipeline_manifest.json").read_text(encoding="utf-8")) for x in "ab")
    assert ma["sensibilita"] == {"calcolata": True, "n": 30, "spread": 0.4, "seed": 5} and ma["parametri"]["sens_seed"] == 5
    for m in (ma, mb):
        for k in ("run_id", "creato_il", "artifacts"):
            m.pop(k)
    assert ma == mb                                                         # stessa configurazione e stesso seed: stesso manifest tranne identificativo e istante
    pd.testing.assert_frame_equal(pd.read_csv(tmp_path / "a" / "rischio_caldo_sole_sensibilita.csv"), pd.read_csv(tmp_path / "b" / "rischio_caldo_sole_sensibilita.csv"))


def test_seed_senza_sensibilita_non_e_dichiarato_come_usato(spie, tmp_path):
    P.run_pipeline(_zones(), sens_seed=9, outdir=tmp_path, **{**BASE, "with_sensitivity": False})
    m = json.loads((tmp_path / "pipeline_manifest.json").read_text(encoding="utf-8"))
    assert m["sensibilita"] == {"calcolata": False, "n": None, "spread": None, "seed": None}


@pytest.mark.parametrize("kw", [{"sens_seed": -1}, {"sens_seed": 1.5}, {"sens_seed": True}, {"sens_seed": "a"}, {"sens_n": 0}, {"sens_spread": 0}, {"sens_spread": float("nan")}])
def test_parametri_non_validi_rifiutati_prima_del_clima(spie, kw):
    clima, _ = spie
    with pytest.raises(ValueError):
        P.run_pipeline(_zones(), **{**BASE, **kw})
    assert clima == []


def test_argomento_climatico_sconosciuto_rifiutato_prima_dei_download(monkeypatch):
    chiamate = []
    monkeypatch.setattr(P.E, "run_analysis", lambda *a, **k: chiamate.append(1))
    with pytest.raises(TypeError, match="sconosciuti per il clima.*sens_sed"):
        P.run_pipeline(_zones(), sens_sed=3, **BASE)               # refuso del seed: non deve finire nel clima
    assert chiamate == []
