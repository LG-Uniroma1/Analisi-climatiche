# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Regressione: apply_fixes sostituisce era5_compare.open_era5; la sostituta deve accettare gdf e ritagliare all'area (TypeError in Colab, 09/12)."""
import inspect
import numpy as np
import xarray as xr
import era5_compare as EC
import edh_radiation as R


def test_firma_compatibile_dopo_apply_fixes():
    R.apply_fixes()
    par = inspect.signature(EC.open_era5).parameters
    assert "gdf" in par and "margine_celle" in par


def test_ritaglio_con_gdf(monkeypatch):
    ds = xr.Dataset({"t2m": (("latitude", "longitude"), np.zeros((3, 3)))},
                    coords={"latitude": [41.0, 42.0, 43.0], "longitude": [12.0, 13.0, 14.0]})
    chiamate = {}
    monkeypatch.setattr(R.xr, "open_dataset", lambda *a, **k: ds)
    import edh_era5_memoria as EM
    monkeypatch.setattr(EM, "sottoseleziona", lambda d, g, m: chiamate.setdefault("ok", (g, m)) and d)
    monkeypatch.setattr(R.E, "standardize", lambda d: d)
    R._open_era5("tok", gdf="AREA", margine_celle=3)
    assert chiamate["ok"] == ("AREA", 3)
    chiamate.clear()
    R._open_era5("tok")
    assert "ok" not in chiamate
