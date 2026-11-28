"""Test di edh_report.delta_map_png: la scala di colore e quella in alto a sinistra di edh_maplegend, non una barra a destra. Dati sintetici."""
import inspect
import matplotlib
matplotlib.use("Agg")
import numpy as np
import xarray as xr
import edh_maplegend as ML
import edh_report as R


def _clim(const=False):
    lat, lon = np.array([41.8, 41.9, 42.0]), np.array([12.4, 12.5, 12.6])
    years = np.arange(2000, 2005).tolist() + np.arange(2030, 2035).tolist()
    rng = np.random.default_rng(0)
    base = np.zeros((len(years), 3, 3)) if const else rng.normal(15, 1, (len(years), 3, 3))
    base[5:] += 0 if const else 2.0
    ds = xr.Dataset({"tmean": (("year", "latitude", "longitude"), base)}, coords={"year": years, "latitude": lat, "longitude": lon})
    return {"ind_h": ds.sel(year=slice(2000, 2004)), "ind_f": ds.sel(year=slice(2030, 2034)), "windows": ((2000, 2004), (2030, 2034))}


def test_scala_inset_chiamata_e_png_creato(tmp_path, monkeypatch):
    calls = []
    orig = ML.add_inset_colorbar
    monkeypatch.setattr(ML, "add_inset_colorbar", lambda *a, **k: (calls.append((a, k)), orig(*a, **k))[1])
    p = R.delta_map_png(_clim(), "tmean", tmp_path / "m.png")
    assert p.exists() and p.stat().st_size > 0
    assert len(calls) == 1


def test_nessuna_barra_a_destra_nel_sorgente():
    assert "fig.colorbar" not in inspect.getsource(R.delta_map_png)


def test_campo_costante_non_da_errore(tmp_path):
    p = R.delta_map_png(_clim(const=True), "tmean", tmp_path / "c.png")
    assert p.exists() and p.stat().st_size > 0
