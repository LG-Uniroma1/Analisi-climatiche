# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Nessun secondo download: con la cache sempre attiva (RISCARICA = False fisso nel notebook) le stesse annate e variabili non si scaricano due volte.

I «download» sono contati sostituendo edh_climate.carica_anno (come in test_cache_indice.py): ogni chiamata e una lettura dal dataset remoto
(qui in memoria). Pipeline (sezione 6), serie dei grafici CMCC sugli stessi anni (sezione 10) e validazione ERA5 senza QDM (sezione 13) riusano la cache.
Controllo statico: nessuna cella del notebook riattiva il riscarico. Dati sintetici, nessuna rete.
"""
import json
import re
import threading
import warnings
from pathlib import Path

import pytest

import edh_cache as K
import edh_climate as E
import edh_pipeline as P
from test_pipeline import _synthetic_ds, _zones

warnings.simplefilter("ignore")
NB = json.loads((Path(__file__).parent / "pipeline_unica_edh.ipynb").read_text(encoding="utf-8"))
CODICE = {c["id"]: "".join(c["source"]) for c in NB["cells"] if c["cell_type"] == "code"}


class Rete:
    def __init__(self, monkeypatch):
        self.chiamate = []
        self.lock = threading.Lock()
        self.orig = E.carica_anno
        monkeypatch.setattr(E, "carica_anno", self)

    def __call__(self, sub, v, ys, ye, **k):
        with self.lock:
            self.chiamate.append(("ERA5" if "tp" in v else "modello", tuple(v), ys[:4]))
        return self.orig(sub, v, ys, ye, **k)

    def anni(self, fonte):
        return sorted({c[2] for c in self.chiamate if c[0] == fonte})


@pytest.fixture
def rete(monkeypatch):
    K.apply()
    K.reset_stats()
    monkeypatch.setattr(K, "_sleep", lambda s: None)
    monkeypatch.setattr(K, "RISCARICA", False)   # come la cella 2 del notebook (fisso)
    yield Rete(monkeypatch)
    K.restore()


def test_pipeline_rieseguita_zero_download_e_cmcc_e_era5_riusano_la_cache(rete, tmp_path):
    cache = tmp_path / "cache"
    ds_h, ds_f = _synthetic_ds((2013, 2014)), _synthetic_ds((2030, 2031), temp_offset=2.0)
    z = P.prepare_zones(_zones())
    kw = dict(hist_window=(2013, 2014), fut_window=(2030, 2031), cache_dir=cache, ds_hist=ds_h, ds_fut=ds_f, mode="timeseries", retain_raw=False)
    r1 = P.run_climate(z, **kw)
    assert rete.anni("modello") == ["2013", "2014", "2030", "2031"]
    primo = len(rete.chiamate)
    rete.chiamate.clear()

    r2 = P.run_climate(z, **kw)                                   # sezione 6 rieseguita: nulla da scaricare
    assert rete.chiamate == [], rete.chiamate
    assert r1["table"].equals(r2["table"])

    bbox = r1["extraction_bbox"]                                  # sezione 10, serie continua sugli stessi anni: solo cache
    E.extract("historical", bbox, start="2013-01-01", end="2014-12-31", cache_dir=str(cache), ds=ds_h, mode="timeseries", lazy=True)
    E.extract("SSP3-7.0", bbox, start="2030-01-01", end="2031-12-31", cache_dir=str(cache), ds=ds_f, mode="timeseries", lazy=True)
    assert rete.chiamate == [], rete.chiamate

    ds_e = ds_h.drop_vars("avg_tprate").assign(tp=ds_h["avg_tprate"] * 3.6)
    v = dict(hist_window=(2013, 2014), fut_window=(2030, 2031), cache_dir=cache, ds_hist=ds_h, ds_fut=ds_f, ds_era5=ds_e,
             pad_cells=1, retain_raw=False, completo=False, anni_max=None)
    r13 = P.run_era5_validation(z, **v)                           # sezione 13 senza QDM: scarica solo ERA5, non di nuovo il modello storico
    assert r13["qdm"] is False                                    # stato QDM per il report: non attiva
    assert rete.anni("modello") == [] and rete.anni("ERA5") == ["2013", "2014"]
    rete.chiamate.clear()
    P.run_era5_validation(z, **v)                                 # e rieseguita non scarica nulla
    assert rete.chiamate == []
    assert primo > 0


def test_nessuna_cella_del_notebook_riattiva_il_riscarico():
    tutto = "\n".join(CODICE.values())
    assert not re.search(r"riscarica\s*=\s*(True|RISCARICA|bool\()", tutto)
    assert re.findall(r"riscarica\s*=\s*([A-Za-z_]+)", tutto) and set(re.findall(r"riscarica\s*=\s*([A-Za-z_]+)", tutto)) == {"False"}
    assert "K.RISCARICA = False" in CODICE["c02e00001"] and "K.apply()" in CODICE["c02e00001"]
    assert re.search(r"^RISCARICA = False\s+#", CODICE["c00cfg001"], re.M) and "RISCARICA = True" not in tutto
    # le uniche estrazioni EDH dirette del notebook (sezione 10, serie continua) passano dalla cache agganciata da K.apply(): nessun cache_dir diverso
    estr = re.findall(r"E\.extract\((.*)\)", tutto)
    assert estr and all("cache_dir" not in e for e in estr)
    # 13a: la lettura di prova salta gli anni gia in cache ERA5
    assert "gia in cache, lettura di prova saltata" in CODICE["c13d000002"]
