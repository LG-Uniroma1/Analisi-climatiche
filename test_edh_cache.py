# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""edh_cache: ogni anno si scarica una sola volta anche con date diverse; stessi risultati di edh_climate.extract; serie dei grafici identiche e piu rapide. Dati sintetici."""
import numpy as np
import pandas as pd
import pytest
import xarray as xr

import edh_climate as E
import edh_cache as K

ORIG_EXTRACT = E.extract
ORIG_LOAD = xr.Dataset.load
CALLS = []


def _contato(self, **kw):
    """Conta i caricamenti di un anno dal dataset 'remoto' (in memoria nel test); le letture dei file di cache hanno encoding['source'] e non contano."""
    if self.sizes.get("time", 0) > 0 and "source" not in self.encoding:
        CALLS.append(self.sizes["time"])
    return ORIG_LOAD(self, **kw)


def _ds(y0=1995, y1=1998, nlat=4, nlon=5):
    t = pd.date_range(f"{y0}-01-01", f"{y1}-12-31 23:00", freq="h")
    lat, lon = 41.7 + 0.044 * np.arange(nlat), 12.3 + 0.044 * np.arange(nlon)
    rng = np.random.default_rng(1)
    shape = (len(t), nlat, nlon)
    doy = t.dayofyear.to_numpy()[:, None, None]
    base = {"t2m": 288 + 8 * np.sin(2 * np.pi * (doy - 110) / 365.25) + rng.normal(0, 1, shape), "u10": rng.normal(1, 2, shape), "v10": rng.normal(0, 2, shape),
            "avg_tprate": np.abs(rng.normal(0, 1e-5, shape))}
    base["d2m"] = base["t2m"] - 5 - np.abs(rng.normal(0, 1, shape))
    data = {}
    for k, a in base.items():
        data[k] = (("time", "latitude", "longitude"), a.astype("float32"))
    data["lsm"] = (("latitude", "longitude"), np.ones((nlat, nlon), "float32"))
    data["orog"] = (("latitude", "longitude"), np.full((nlat, nlon), 50.0, "float32"))
    return xr.Dataset(data, coords={"time": t, "latitude": lat, "longitude": lon})


def _bbox():
    return E.geom_from_bbox(12.36, 41.76, 12.40, 41.80)


@pytest.fixture(autouse=True)
def pulito(monkeypatch):
    K.restore()
    CALLS.clear()
    monkeypatch.setattr(xr.Dataset, "load", _contato)
    yield
    K.restore()


def test_anni_gia_scaricati_non_si_scaricano_di_nuovo_con_date_diverse(tmp_path):
    K.apply()
    ds, g = _ds(), _bbox()
    E.extract("historical", g, start="1995-01-01", end="1996-12-31", ds=ds, cache_dir=tmp_path)
    n1 = len(CALLS)
    assert n1 == 2, "2 anni scaricati"
    E.extract("historical", g, start="1995-01-01", end="1998-12-31", ds=ds, cache_dir=tmp_path)
    assert len(CALLS) - n1 == 2, "solo i 2 anni mancanti (1997 e 1998)"
    n2 = len(CALLS)
    E.extract("historical", g, start="1996-01-01", end="1997-12-31", ds=ds, cache_dir=tmp_path)
    assert len(CALLS) == n2, "nessun nuovo calcolo: gli anni sono gia su disco"
    assert len([p for p in tmp_path.iterdir() if p.is_dir()]) == 1, "una sola cartella per area, esperimento e variabili"


def test_stessi_risultati_di_edh_climate_extract(tmp_path):
    ds, g = _ds(), _bbox()
    ref, mref, pref = ORIG_EXTRACT("historical", g, start="1995-01-01", end="1997-12-31", ds=ds, cache_dir=tmp_path / "orig")
    K.apply()
    new, mnew, pnew = E.extract("historical", g, start="1995-01-01", end="1997-12-31", ds=ds, cache_dir=tmp_path / "new")
    xr.testing.assert_allclose(new, ref)
    assert set(new.data_vars) == set(ref.data_vars) and new.attrs == ref.attrs and pnew == pref
    assert np.array_equal(mnew.values, mref.values)
    again, _, _ = E.extract("historical", g, start="1995-01-01", end="1997-12-31", ds=ds, cache_dir=tmp_path / "new")
    xr.testing.assert_allclose(again, ref)


def test_anno_parziale_non_si_scambia_con_anno_intero(tmp_path):
    ds, g = _ds(), _bbox()
    ref, _, _ = ORIG_EXTRACT("historical", g, start="1995-01-01", end="1995-12-31", ds=ds, cache_dir=tmp_path / "orig")
    K.apply()
    parz, _, _ = E.extract("historical", g, start="1995-06-01", end="1995-12-31", ds=ds, cache_dir=tmp_path / "new")
    assert parz.sizes["time"] < ref.sizes["time"]
    intero, _, _ = E.extract("historical", g, start="1995-01-01", end="1995-12-31", ds=ds, cache_dir=tmp_path / "new")
    xr.testing.assert_allclose(intero, ref)


def test_run_analysis_usa_la_cache_condivisa(tmp_path):
    K.apply()
    assert E.run_analysis.__globals__["extract"] is K.extract
    ds, g = _ds(), _bbox()
    E.run_analysis(g, hist_window=(1995, 1996), fut_window=(1997, 1998), ds_hist=ds, ds_fut=ds, cache_dir=tmp_path)
    n = len(CALLS)
    assert n == 4
    E.extract("historical", g, start="1995-01-01", end="1997-12-31", ds=ds, cache_dir=tmp_path)
    assert len(CALLS) - n == 1, "solo il 1997 dell'esperimento storico non era ancora stato scaricato"


def test_serie_dei_grafici_identiche_alle_originali():
    def originale(raw_list, mask=None, site=None):
        parts = {}
        for raw in raw_list:
            d = E.compute_bio(E.derive(raw))
            for v in ("t2m_c", "d2m_c", "rh", "heat_index", "humidex", "apparent_t", "wind10", "pr_mm_h"):
                if v in d:
                    x = E.area_mean(d[v], mask)
                    if "site" in x.dims:
                        x = x.sel(site=site) if site is not None else x.isel(site=0)
                    parts.setdefault(v, []).append(x.to_series())
            for v in ("u10", "v10"):
                x = E.area_mean(raw[v], mask)
                if "site" in x.dims:
                    x = x.sel(site=site) if site is not None else x.isel(site=0)
                parts.setdefault(v, []).append(x.to_series())
        return {k: pd.concat(v).sort_index().loc[lambda s: ~s.index.duplicated()] for k, v in parts.items()}

    a, b = _ds(1995, 1996).load(), _ds(1997, 1998).load()
    ref, new = originale([a, b]), K.build_series([a, b])
    assert set(ref) == set(new)
    for k in ref:
        pd.testing.assert_series_equal(new[k], ref[k], check_names=False, check_freq=False, rtol=1e-6, atol=1e-6)
