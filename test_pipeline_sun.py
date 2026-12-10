# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Test della pipeline per l'UTCI con Tmr da radiazione (dati sintetici; nessuna rete, nessun dato EDH)."""
import numpy as np
import pandas as pd
import pytest
import xarray as xr

import edh_climate as E
import edh_pipeline as P


def _raw(y0, y1):
    t = pd.date_range(f"{y0}-01-01", f"{y1}-12-31 23:00", freq="h")
    n = (len(t), 2, 2)
    rng = np.random.default_rng(y0)
    base = 288 + 9 * np.sin(2 * np.pi * (t.dayofyear.to_numpy() - 110) / 365.25) + 4 * np.sin(2 * np.pi * (t.hour.to_numpy() - 9) / 24)
    a = base[:, None, None] + rng.normal(0, 0.8, n)
    mk = lambda v: (("time", "latitude", "longitude"), v.astype("float32"))
    return xr.Dataset({"t2m": mk(a), "d2m": mk(a - 6), "u10": mk(np.full(n, 2.0)), "v10": mk(np.full(n, 1.0)),
                       "avg_tprate": mk(np.full(n, 1e-5))},
                      coords={"time": t, "latitude": [41.8, 41.85], "longitude": [12.4, 12.45]})


class _Stop(Exception):
    pass


@pytest.mark.parametrize("with_utci, with_radiation, atteso", [
    (True, False, True),     # senza radiazione: UTCI all'ombra di edh_climate (h_utci_shade_ge*)
    (True, True, False),     # con radiazione: UTCI solo con Tmr da radiazione (niente doppio calcolo)
    (False, True, False),
    (False, False, False),
])
def test_with_utci_passato_a_edh_climate(monkeypatch, with_utci, with_radiation, atteso):
    seen = {}

    def fake_run_analysis(bbox, **kw):
        seen.update(kw)
        raise _Stop

    monkeypatch.setattr(P.E, "run_analysis", fake_run_analysis)
    zones = P.prepare_zones((41.8902, 12.4922), buffer_km=1.0)
    with pytest.raises(_Stop):
        P.run_climate(zones, with_utci=with_utci, with_radiation=with_radiation)
    assert seen["with_utci"] is atteso


def test_attach_radiation_usa_il_calcolo_annuale_e_non_crea_chiavi_vietate(monkeypatch):
    import edh_radiation as R
    raw_h, raw_f = _raw(2010, 2011), _raw(2012, 2013)
    ind_h, ind_f = E.compute_indicators(raw_h), E.compute_indicators(raw_f)
    res = dict(raw_h=raw_h, raw_f=raw_f, ind_h=ind_h, ind_f=ind_f, mask=None, windows=((2010, 2011), (2012, 2013)))
    calls = []

    def fake_extract(exp, bbox, start, end, **kw):
        calls.append((exp, start, end))
        return xr.Dataset(), None

    def fake_sun(raw, rs, **kw):
        calls.append(("sun", kw["with_utci"]))
        src = ind_h if raw is raw_h else ind_f
        return src[["tmean"]].rename({"tmean": "h_utci_sun_ge32"})

    monkeypatch.setattr(R, "extract_standard", fake_extract)
    monkeypatch.setattr(P.S, "compute_sun_indicators", fake_sun)
    out = P._attach_radiation(res, bbox=None, windows=res["windows"], with_utci=True)
    assert "h_utci_sun_ge32" in out["ind_h"] and "h_utci_sun_ge32" in out["delta"]
    assert "h_utci_ge32" not in out["ind_h"] and "h_utci_ge32" not in out["ind_f"]
    assert ("historical", "2010-01-01", "2011-12-31") in calls and ("SSP3-7.0", "2012-01-01", "2013-12-31") in calls
    assert ("sun", True) in calls
