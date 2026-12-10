# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Test di edh_report.delta_map_png: scala di colore in una fascia sotto la mappa (edh_figure), non una barra a destra né un riquadro sui dati;
scala sequenziale sui valori reali se le variazioni sono tutte positive. Dati sintetici."""
import inspect
import matplotlib
matplotlib.use("Agg")
import numpy as np
import xarray as xr
import edh_figure as F
import edh_report as R


def _clim(const=False):
    lat, lon = np.array([41.8, 41.9, 42.0]), np.array([12.4, 12.5, 12.6])
    years = np.arange(2000, 2005).tolist() + np.arange(2030, 2035).tolist()
    rng = np.random.default_rng(0)
    base = np.zeros((len(years), 3, 3)) if const else rng.normal(15, 1, (len(years), 3, 3))
    base[5:] += 0 if const else 2.0
    ds = xr.Dataset({"tmean": (("year", "latitude", "longitude"), base)}, coords={"year": years, "latitude": lat, "longitude": lon})
    return {"ind_h": ds.sel(year=slice(2000, 2004)), "ind_f": ds.sel(year=slice(2030, 2034)), "windows": ((2000, 2004), (2030, 2034))}


def test_scala_in_fascia_e_png_creato(tmp_path):
    p = R.delta_map_png(_clim(), "tmean", tmp_path / "m.png", basemap=False, dpi=60)
    assert p.exists() and p.stat().st_size > 0
    m = F.leggi_meta(p)
    assert m["tipo"] == "mappa_continua" and m["problemi_testo"] == 0
    assert m["vmin"] <= m["dati_min"] <= m["dati_max"] <= m["vmax"]
    assert m["dati_min"] > 0 and m["vmin"] >= 0          # variazioni tutte positive: niente scala simmetrica attorno a zero


def test_maschera_applicata(tmp_path):
    c = _clim()
    mask = c["ind_h"]["tmean"].isel(year=0).drop_vars("year") * 0 + 1
    mask[0, 0] = 0
    c["mask"] = mask
    m = F.leggi_meta(R.delta_map_png(c, "tmean", tmp_path / "m.png", basemap=False, dpi=60))
    assert m["dati_n"] == 8


def test_nessuna_barra_a_destra_nel_sorgente():
    assert "fig.colorbar" not in inspect.getsource(R.delta_map_png)


def test_campo_costante_non_da_errore(tmp_path):
    p = R.delta_map_png(_clim(const=True), "tmean", tmp_path / "c.png")
    assert p.exists() and p.stat().st_size > 0
