# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""AC-11 (cella 9, immagini): sfondo cartografico richiesto UNA volta per area e sorgente, nessuna figura trattenuta, solo percorsi restituiti."""
import sys
import types
import warnings

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest
import xarray as xr

import edh_export as X
from test_export import _delta, _zones


class _Prov(dict):
    attribution = "(c) test"


def _finto_contextily(monkeypatch, chiamate):
    cx = types.ModuleType("contextily")
    cx.providers = {"Esri": {"WorldImagery": _Prov()}}

    def bounds2img(w, s, e, n, ll=True, source=None, **kw):
        chiamate["tessere"] += 1
        return np.full((64, 64, 3), 128, dtype="uint8"), (w, e, s, n)

    cx.bounds2img = bounds2img
    cx.warp_tiles = lambda img, ext, t_crs="EPSG:4326", **kw: (img, ext)
    cx.add_attribution = lambda ax, text=None, font_size=None, **kw: chiamate.__setitem__("attr", chiamate.get("attr", 0) + 1)
    monkeypatch.setitem(sys.modules, "contextily", cx)


def _out():
    idx = pd.Index([2013, 2014], name="year")
    ind = xr.Dataset({"hot_days": (("year", "latitude", "longitude"), np.ones((2, 3, 3))), "wet": (("year", "latitude", "longitude"), np.ones((2, 3, 3)))},
                     coords={"year": idx, "latitude": [41.80, 41.85, 41.90], "longitude": [12.40, 12.45, 12.50]})
    d = _delta(); d["wet"] = d["hot_days"] * 2
    g = _zones(); g["R_storico"] = [0.2, 0.4]; g["R_futuro"] = [0.3, 0.8]; g["dR"] = [0.1, 0.4]
    return {"zones": _zones(), "climate": {"delta": d, "ind_h": ind, "ind_f": ind, "mask": None}, "risk": {"risk": g, "sensitivity": None}}


def test_sfondo_richiesto_una_volta_per_area(tmp_path, monkeypatch):
    c = {"tessere": 0}
    _finto_contextily(monkeypatch, c)
    X.basemap_cache_clear()
    X._BASEMAP_STATS.update(richieste=0, riusi=0)
    files = X.export_images(_out(), tmp_path, html=False, basemap=True, dpi=40)
    # 2 mappe delta (stessa estensione) + 3 mappe di rischio (stessa estensione, diversa dalle prime): 2 richieste, 3 riusi
    assert c["tessere"] == 2 and X._BASEMAP_STATS == {"richieste": 2, "riusi": 3}
    assert c["attr"] == 5
    assert not X._BASEMAP_CACHE            # cache in memoria svuotata a fine esportazione
    assert all(f.exists() for f in files)


def test_nessuna_figura_trattenuta_e_solo_percorsi(tmp_path):
    plt.close("all")
    files = X.export_images(_out(), tmp_path, html=False, basemap=False, dpi=40)
    assert plt.get_fignums() == []
    assert all(hasattr(f, "exists") and f.exists() for f in files)      # percorsi, non immagini in memoria


def test_stessi_file_con_e_senza_riuso(tmp_path, monkeypatch):
    c = {"tessere": 0}
    _finto_contextily(monkeypatch, c)
    a = {f.name for f in X.export_images(_out(), tmp_path / "a", html=False, basemap=True, dpi=40)}
    b = {f.name for f in X.export_images(_out(), tmp_path / "b", html=False, basemap=False, dpi=40)}
    assert a == b and {"delta_hot_days.png", "delta_wet.png", "serie_hot_days.png", "rischio_dR.png", "classifica_rischio.png"} <= a


def test_avviso_costo_dpi_alto_senza_limite(tmp_path):
    with pytest.warns(UserWarning, match="oltre 100 MB"):
        X.export_images(_out(), tmp_path, html=False, basemap=False, dpi=200, max_indicators=None, n_series=1)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        X.export_images(_out(), tmp_path / "x", html=False, basemap=False, dpi=40, max_indicators=None, n_series=1)


def test_sfondo_non_disponibile_non_blocca(tmp_path, monkeypatch):
    cx = types.ModuleType("contextily")
    cx.providers = {"Esri": {"WorldImagery": _Prov()}}
    cx.bounds2img = lambda *a, **k: (_ for _ in ()).throw(OSError("rete assente"))
    monkeypatch.setitem(sys.modules, "contextily", cx)
    X.basemap_cache_clear()
    with pytest.warns(UserWarning, match="Sfondo cartografico non disponibile"):
        p = tmp_path / "m.png"
        X.static_map(_delta()["hot_days"], _zones(), basemap=True, path=p, dpi=40)
    assert p.exists()
