# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""AC-11: modalita a basso consumo di RAM (retain_raw=False): stessi risultati della modalita legacy, nessun caricamento dell'intera serie nei consumatori
convertiti, picco di memoria inferiore. Dati sintetici (griglia piccola, 2+2 anni): non provato su dati EDH reali ne in Colab."""
import os
import sys
import tracemalloc

import numpy as np
import pandas as pd
import pytest
import xarray as xr

import edh_cache as K
import edh_climate as E
import edh_excel as X
import edh_gridmap as G
import edh_indici_nuovi as IN
import edh_pipeline as P
import edh_raw as RAW
import edh_report_vars as RV
import edh_cmcc_windows as CW
import era5_compare as EC

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools"))   # bench_memoria e in tools/
import bench_memoria as B  # noqa: E402

HW, FW = (2013, 2014), (2048, 2049)
NLAT = NLON = 6


@pytest.fixture(autouse=True)
def pulito():
    K.restore()
    yield
    K.restore()


@pytest.fixture(scope="module")
def dati():
    return dict(hist=B.dataset_fine(HW[0], HW[1], NLAT, NLON, 1), fut=B.dataset_fine(FW[0], FW[1], NLAT, NLON, 2),
                std_h=B.dataset_standard(HW[0], HW[1]), std_f=B.dataset_standard(FW[0], FW[1]), era5=B.dataset_era5(HW[0], HW[1], NLAT, NLON))


@pytest.fixture(scope="module")
def zone():
    return P.prepare_zones((41.8902, 12.4922), buffer_km=1.0)


def _clim(zone, dati, tmp, retain, **kw):
    return P.run_climate(zone, hist_window=HW, fut_window=FW, cache_dir=str(tmp), ds_hist=dati["hist"], ds_fut=dati["fut"],
                         ds_std_hist=dati["std_h"], ds_std_fut=dati["std_f"], retain_raw=retain, **kw)


@pytest.fixture(params=["base", "cache"])
def coppia(request, zone, dati, tmp_path_factory):
    """(legacy, basso consumo) sulla stessa cache; con le due implementazioni di extract (edh_climate e edh_cache)."""
    if request.param == "cache":
        K.apply()
    tmp = tmp_path_factory.mktemp("cache_" + request.param)
    a = _clim(zone, dati, tmp, True)
    b = _clim(zone, dati, tmp, False)
    return a, b


def test_tipi_e_nessun_dato_in_ram(coppia):
    a, b = coppia
    assert isinstance(a["raw_h"], xr.Dataset) and isinstance(a["raw_f"], xr.Dataset)
    assert RAW.e_lazy(b["raw_h"]) and RAW.e_lazy(b["raw_f"])
    assert b["raw_h"].anni == [2013, 2014] and b["raw_f"].anni == [2048, 2049]
    assert b["raw_h"].caricamenti_completi == 0 and b["raw_f"].caricamenti_completi == 0, "gli indicatori leggono un anno alla volta"
    assert "t2m" in b["raw_h"] and "lsm" in b["raw_h"] and "nonesiste" not in b["raw_h"]
    assert b["raw_h"].caricamenti_completi == 0, "'in' non carica i dati"


def test_indicatori_identici(coppia):
    a, b = coppia
    xr.testing.assert_identical(a["ind_h"], b["ind_h"])
    xr.testing.assert_identical(a["ind_f"], b["ind_f"])
    xr.testing.assert_identical(a["delta"], b["delta"])
    pd.testing.assert_frame_equal(a["table"], b["table"])


def test_radiazione_indicatori_identici(zone, dati, tmp_path):
    a = _clim(zone, dati, tmp_path, True, with_radiation=True)
    b = _clim(zone, dati, tmp_path, False, with_radiation=True)
    assert any("sun" in v or "utci" in v or "tmr" in v for v in a["ind_h"].data_vars) or len(a["ind_h"].data_vars) > 0
    xr.testing.assert_identical(a["ind_h"], b["ind_h"])
    xr.testing.assert_identical(a["ind_f"], b["ind_f"])
    assert b["raw_h"].caricamenti_completi == 0 and b["raw_f"].caricamenti_completi == 0


def test_statistiche_per_cella_identiche_senza_caricare(coppia):
    a, b = coppia
    ca, cb = G.cell_stats(a), G.cell_stats(b)
    assert ca["vars"] == cb["vars"]
    for k in ca["data"]:
        for p in ca["data"][k]:
            for s in ca["data"][k][p]:
                np.testing.assert_array_equal(ca["data"][k][p][s], cb["data"][k][p][s])
    assert b["raw_h"].caricamenti_completi == 0 and b["raw_f"].caricamenti_completi == 0


def test_serie_cmcc_identiche_senza_caricare(coppia):
    a, b = coppia
    sa, sb = CW.series_from_climate(a), CW.series_from_climate(b)
    assert sorted(sa) == sorted(sb)
    for k in sa:
        x, y = sa[k].copy(), sb[k].copy()
        x.index, y.index = x.index.astype("datetime64[ns]"), y.index.astype("datetime64[ns]")      # i file NetCDF decodificano il tempo in ns: stessi istanti, risoluzione diversa
        pd.testing.assert_series_equal(x, y)
    assert CW.window_years(b["raw_h"]) == HW and CW.window_years(a["raw_h"]) == HW
    assert b["raw_h"].caricamenti_completi == 0


def test_indici_nuovi_identici_senza_caricare(coppia):
    a, b = coppia
    ra, rb = IN.indici_nuovi_da_clim(a), IN.indici_nuovi_da_clim(b)
    for k in ("ind_h", "ind_f"):
        xr.testing.assert_allclose(ra[k], rb[k], rtol=0, atol=0)
    assert b["raw_h"].caricamenti_completi == 0 and b["raw_f"].caricamenti_completi == 0


def test_excel_serie_orarie_identiche_senza_caricare(coppia):
    a, b = coppia
    vs = ("t2m_c", "rh", "wind10", "pr_mm_h")
    for k in ("raw_h", "raw_f"):
        da = X._hourly_series(a[k], a["mask"], vs)
        db = X._hourly_series(b[k], b["mask"], vs)
        da.index, db.index = da.index.astype("datetime64[ns]"), db.index.astype("datetime64[ns]")   # stessi istanti, risoluzione diversa (NetCDF in ns)
        pd.testing.assert_frame_equal(da, db, check_freq=False)
        assert b[k].caricamenti_completi == 0


def test_schede_orarie_report_identiche_senza_caricare(coppia):
    a, b = coppia
    for v in ("t2m_c", "rh"):
        ha, hb = RV._hourly(a, v), RV._hourly(b, v)
        for k in ("h", "f"):
            np.testing.assert_array_equal(ha[k]["mean"], hb[k]["mean"])
            np.testing.assert_array_equal(ha[k]["lo"], hb[k]["lo"])
            xr.testing.assert_identical(ha[k]["map"], hb[k]["map"])
    assert b["raw_h"].caricamenti_completi == 0 and b["raw_f"].caricamenti_completi == 0


def test_raw_lazy_equivale_al_dataset(coppia):
    """RawAnnuale.carica() (usato dai consumatori non convertiti) restituisce gli stessi valori del Dataset legacy."""
    a, b = coppia
    r = b["raw_h"].carica()
    for v in ("t2m", "d2m", "u10", "v10", "avg_tprate", "lsm", "orog"):
        np.testing.assert_array_equal(r[v].values, a["raw_h"][v].values)
    assert b["raw_h"].caricamenti_completi == 1
    xr.testing.assert_identical(E.derive(r)["rh"], E.derive(a["raw_h"])["rh"])


def test_era5_identico_con_raw_su_disco(zone, dati, tmp_path):
    bbox = P.C.extraction_bbox(zone, pad_cells=1, res_deg=0.044)
    kw = dict(hist_window=HW, fut_window=FW, cache_dir=str(tmp_path), ds_hist=dati["hist"], ds_fut=dati["fut"], ds_era5=dati["era5"])
    a = EC.run_era5_comparison(bbox, **kw)
    b = EC.run_era5_comparison(bbox, retain_raw=False, **kw)
    xr.testing.assert_identical(a["fields_m"], b["fields_m"])
    xr.testing.assert_identical(a["fields_o"], b["fields_o"])
    pd.testing.assert_frame_equal(a["indicator_bias"], b["indicator_bias"])
    pd.testing.assert_frame_equal(a["correction_effect"], b["correction_effect"])
    xr.testing.assert_identical(a["raw_corrected"], b["raw_corrected"])


def test_file_di_cache_mancante_da_errore_chiaro(zone, dati, tmp_path):
    b = _clim(zone, dati, tmp_path, False)
    b["raw_h"].files[2013].unlink()
    with pytest.raises(FileNotFoundError, match="cache"):
        list(RAW.per_anno(b["raw_h"]))


def test_utci_a_blocchi_identico(monkeypatch):
    pytest.importorskip("pythermalcomfort")
    rng = np.random.default_rng(0)
    shp = (5, 40, 6)
    t = xr.DataArray(rng.uniform(5, 40, shp), dims=("time", "y", "x"))
    rh = xr.DataArray(rng.uniform(20, 95, shp), dims=("time", "y", "x"))
    w = xr.DataArray(rng.uniform(0, 8, shp), dims=("time", "y", "x"))
    monkeypatch.setattr(E, "UTCI_BLOCCO", 10_000_000)
    intero = E.utci_shade(t, rh, w).values
    monkeypatch.setattr(E, "UTCI_BLOCCO", 97)       # blocchi piccoli e non divisori della dimensione
    blocchi = E.utci_shade(t, rh, w).values
    np.testing.assert_array_equal(intero, blocchi)


def _picco_mb(fun):
    tracemalloc.start()
    tracemalloc.reset_peak()
    try:
        fun()
        return tracemalloc.get_traced_memory()[1] / 1e6
    finally:
        tracemalloc.stop()


def test_picco_memoria_basso_consumo_inferiore(zone, tmp_path_factory):
    """Su 4+4 anni, 12x12 celle: estrazione + indicatori + serie CMCC + statistiche per cella; il picco tracemalloc della modalita a basso consumo e inferiore."""
    hw, fw = (2011, 2014), (2046, 2049)
    ds = dict(hist=B.dataset_fine(hw[0], hw[1], 12, 12, 1), fut=B.dataset_fine(fw[0], fw[1], 12, 12, 2))
    tmp = tmp_path_factory.mktemp("picco")

    def esegui(retain):
        r = P.run_climate(zone, hist_window=hw, fut_window=fw, cache_dir=str(tmp), ds_hist=ds["hist"], ds_fut=ds["fut"], retain_raw=retain)
        CW.series_from_climate(r)
        G.cell_stats(r)
        return r

    esegui(True)                               # riempie la cache: la misura confronta solo le due modalita, a cache calda
    leg = _picco_mb(lambda: esegui(True))
    bas = _picco_mb(lambda: esegui(False))
    assert bas < 0.6 * leg, f"picco basso consumo {bas:.1f} MB non inferiore al 60% del legacy {leg:.1f} MB"
