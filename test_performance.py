"""AC-06: ExecutionRecorder e performance.json associato al run_id (tempi per fase, cache hit/miss, errori, nessun token). Dati sintetici; nessun benchmark."""
import json

import pytest

import edh_cache as K
import edh_climate as E
import edh_performance as PF
import edh_pipeline as P
from test_edh_cache import _ds, _bbox
from test_pipeline import _synthetic_ds, _zones

HZ = {"caldo_sole": {"tropical_nights": (0.5, (0, 60)), "very_hot_days": (0.5, (0, 40))}}
BASE = dict(hist_window=(2013, 2014), fut_window=(2030, 2031), hazard="caldo_sole", hazard_cfg=HZ, with_sensitivity=True, sens_n=30)


class Orologio:
    """Orologio finto: ogni lettura avanza di 1 s."""
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        self.t += 1.0
        return self.t


@pytest.fixture
def cache_pulita():
    K.restore()
    K.reset_stats()
    yield
    K.restore()


@pytest.fixture
def clima(tmp_path_factory):
    d = tmp_path_factory.mktemp("cache")
    return dict(ds_hist=_synthetic_ds((2013, 2014)), ds_fut=_synthetic_ds((2030, 2031), temp_offset=2.5), cache_dir=d)


def test_tempi_per_fase_con_orologio_finto():
    rec = PF.ExecutionRecorder("run-x", clock=Orologio())
    with rec.fase("estrazione", anni=2):
        pass
    with rec.fase("rischio"):
        pass
    with rec.fase("estrazione"):
        pass
    d = rec.to_dict()
    assert d["run_id"] == "run-x" and d["stato"] == "ok"
    assert d["tempi_per_fase_s"] == {"estrazione": 2.0, "rischio": 1.0}
    assert d["fasi"][0]["anni"] == 2 and d["fasi"][0]["stato"] == "ok" and d["fasi"][0]["livello"] == 0


def test_fase_in_errore_registra_stato_e_rilancia():
    rec = PF.ExecutionRecorder("run-e", clock=Orologio())
    with pytest.raises(ValueError):
        with rec.fase("indicatori"):
            raise ValueError("dati mancanti")
    d = rec.to_dict()
    assert d["stato"] == "errore" and d["fasi"][0]["stato"] == "errore"
    assert d["fasi"][0]["errore"] == {"tipo": "ValueError", "messaggio": "dati mancanti"} and "durata_s" in d["fasi"][0]


def test_messaggi_e_parametri_senza_token():
    rec = PF.ExecutionRecorder("run-t", clock=Orologio())
    with pytest.raises(RuntimeError):
        with rec.fase("estrazione", token="SEGRETO1", api_key="SEGRETO2", anni=3):
            raise RuntimeError("401 su https://dati.example.org/api?token=SEGRETO3&x=1 con token=SEGRETO4 e password: SEGRETO5")
    rec.nota("password", "SEGRETO6")
    rec.nota("zone", 2)
    testo = json.dumps(rec.to_dict(), ensure_ascii=False)
    assert "SEGRETO" not in testo and '"anni": 3' in testo and rec.note == {"zone": 2}


def test_cache_hit_e_miss_registrati_per_fase(tmp_path, cache_pulita):
    K.apply()
    ds, g = _ds(), _bbox()
    rec = PF.ExecutionRecorder("run-c")
    with rec.fase("estrazione"):
        E.extract("historical", g, start="1995-01-01", end="1996-12-31", ds=ds, cache_dir=tmp_path)
    with rec.fase("estrazione"):
        E.extract("historical", g, start="1995-01-01", end="1996-12-31", ds=ds, cache_dir=tmp_path)
    a, b = rec.fasi
    assert a["cache"]["anni_miss"] == 2 and a["cache"]["anni_hit"] == 0
    assert b["cache"]["anni_hit"] == 2 and b["cache"]["anni_miss"] == 0
    tot = rec.cache_totale()
    assert tot["anni_miss"] == 2 and tot["anni_hit"] == 2


def test_fase_none_non_fa_nulla():
    with PF.fase(None, "rischio"):
        pass
    rec = PF.ExecutionRecorder("r")
    with PF.fase(rec, "rischio"):
        pass
    assert [f["fase"] for f in rec.fasi] == ["rischio"]


def test_run_analysis_con_recorder_registra_estrazione_e_indicatori_senza_cambiare_risultati(clima):
    zones = P.prepare_zones(_zones())
    kw = dict(hist_window=(2013, 2014), fut_window=(2030, 2031), **clima)
    senza = P.run_climate(zones, **kw)
    rec = PF.ExecutionRecorder("r")
    con = P.run_climate(zones, recorder=rec, **kw)
    assert [f["fase"] for f in rec.fasi] == ["estrazione", "indicatori"]
    assert con["table"].equals(senza["table"]) and con["delta"].equals(senza["delta"])


def test_pipeline_scrive_performance_json_con_run_id_del_manifest(clima, tmp_path):
    out = P.run_pipeline(_zones(), outdir=tmp_path, **BASE, **clima)
    perf = json.loads((tmp_path / "performance.json").read_text(encoding="utf-8"))
    man = json.loads((tmp_path / "pipeline_manifest.json").read_text(encoding="utf-8"))
    assert perf["run_id"] == man["run_id"] == out["run_id"]
    assert "performance.json" in man["artifacts"]
    assert list(perf["tempi_per_fase_s"]) == ["zone", "estrazione", "indicatori", "rischio", "sensibilita", "export"]
    assert all(v >= 0 for v in perf["tempi_per_fase_s"].values()) and perf["stato"] == "ok"
    assert [f["fase"] for f in perf["fasi"] if f["livello"] == 0] == list(perf["tempi_per_fase_s"])


def test_performance_json_valido_senza_nan(clima, tmp_path):
    P.run_pipeline(_zones(), outdir=tmp_path, **BASE, **clima)
    testo = (tmp_path / "performance.json").read_text(encoding="utf-8")
    json.loads(testo, parse_constant=lambda c: pytest.fail(f"costante non valida {c}"))
    assert not list(tmp_path.glob("*.tmp"))


def test_pipeline_con_cache_condivisa_registra_hit_alla_seconda_esecuzione(clima, tmp_path, cache_pulita):
    K.apply()
    P.run_pipeline(_zones(), outdir=tmp_path / "a", **BASE, **clima)
    P.run_pipeline(_zones(), outdir=tmp_path / "b", **BASE, **clima)
    a, b = (json.loads((tmp_path / x / "performance.json").read_text(encoding="utf-8")) for x in "ab")
    assert a["cache"].get("anni_miss", 0) > 0 and a["cache"].get("anni_hit", 0) == 0
    assert b["cache"].get("anni_hit", 0) > 0 and b["cache"].get("anni_miss", 0) == 0


def test_token_non_compare_in_performance_ne_manifest(clima, tmp_path):
    P.run_pipeline(_zones(), outdir=tmp_path, token="SEGRETO_TOKEN", **BASE, **clima)
    for nome in ("performance.json", "pipeline_manifest.json"):
        assert "SEGRETO_TOKEN" not in (tmp_path / nome).read_text(encoding="utf-8")


def test_errore_in_una_fase_scrive_comunque_performance_json(clima, tmp_path, monkeypatch):
    def rotto(*a, **k):
        raise RuntimeError("fallito https://x.example/api?token=SEGRETO")
    monkeypatch.setattr(P.N, "compute_risk_abs", rotto)
    with pytest.raises(RuntimeError):
        P.run_pipeline(_zones(), outdir=tmp_path, **BASE, **clima)
    testo = (tmp_path / "performance.json").read_text(encoding="utf-8")
    perf = json.loads(testo)
    assert perf["stato"] == "errore" and "SEGRETO" not in testo
    assert [f["fase"] for f in perf["fasi"] if f["stato"] == "errore"] == ["rischio"]
    assert not (tmp_path / "pipeline_manifest.json").exists()


def test_recorder_fornito_dal_chiamante_e_riusato(clima):
    rec = PF.ExecutionRecorder("mio-run")
    out = P.run_pipeline(_zones(), recorder=rec, **BASE, **clima)
    assert out["run_id"] == "mio-run" and {"zone", "estrazione", "rischio"} <= set(rec.tempi_per_fase())


def test_risultati_invariati_con_e_senza_recorder(clima):
    a = P.run_pipeline(_zones(), **BASE, **clima)["risk"]["risk"]
    b = P.run_pipeline(_zones(), recorder=PF.ExecutionRecorder(), **BASE, **clima)["risk"]["risk"]
    assert a.equals(b)
