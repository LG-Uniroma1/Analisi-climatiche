# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""AC-11: misura e controllo della RAM (edh_memoria), lettura per anno di dataset dask con chunk lunghi nel tempo, limite effettivo del volume,
e sola validazione ERA5 (run_era5_validazione) senza futuro. Dati sintetici; non provato in Colab ne su zarr reali."""
import os
import sys
import time
import warnings

import numpy as np
import pandas as pd
import pytest
import xarray as xr

import edh_climate as E
import edh_memoria as M
import edh_pipeline as P
import era5_compare as EC

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools"))   # bench_memoria e in tools/
import bench_memoria as B  # noqa: E402

HW, FW = (2013, 2014), (2048, 2049)


def _ds_dask(anni=3, n=4, chunk_tempo=None):
    t = pd.date_range("2010-01-01", periods=anni * 8760, freq="h")
    lat, lon = 41.7 + 0.25 * np.arange(n), 12.3 + 0.25 * np.arange(n)
    rng = np.random.default_rng(3)
    d = {v: (("time", "latitude", "longitude"), rng.normal(285, 5, (len(t), n, n)).astype("float32")) for v in ("t2m", "d2m", "u10", "v10")}
    ds = xr.Dataset(d, coords={"time": t, "latitude": lat, "longitude": lon})
    return ds, ds.chunk({"time": chunk_tempo or len(t), "latitude": n, "longitude": n})


def test_rss_e_ram_disponibile_sono_numeri():
    assert M.rss_mb() > 10
    d = M.ram_disponibile_mb()
    assert d is None or d > 0
    assert "[RAM]" in M.riga_ram("x")


def test_controlla_ram_avvisa_oltre_soglia():
    with pytest.warns(UserWarning, match="RAM elevata"):
        r = M.controlla_ram(800, "prova", disponibile_mb=1000)
    assert r["oltre_soglia"] and r["frazione"] == pytest.approx(0.8)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert not M.controlla_ram(500, "prova", disponibile_mb=1000)["oltre_soglia"]


def test_monitore_picco_vede_allocazione():
    with M.MonitorePicco(0.005) as m:
        a = np.ones(40_000_000)         # ~320 MB
        a[::4096] = 2
        time.sleep(0.05)
        del a
    assert m.picco_mb - m.inizio_mb > 150


def test_rilascia_non_solleva():
    assert M.rilascia() is None or isinstance(M.rilascia(), float)


def test_diagnostica_dataset_chunk_lunghi():
    _, ds = _ds_dask(anni=3)
    sub = ds.sel(latitude=slice(41.7, 42.0))
    righe = M.diagnostica_dataset(ds, ["t2m", "u10"], sub, "2011-01-01", "2011-12-31")
    r = righe[0]
    assert r["variabile"] == "t2m" and r["chunk"]["time"] == 3 * 8760
    assert r["chunk_mb"] == pytest.approx(3 * 8760 * 16 * 4 / 1e6)
    assert r["chunk_letti"] == 1 and r["decompressi_mb"] == pytest.approx(r["chunk_mb"])
    assert r["risultato_mb"] == pytest.approx(8760 * 2 * 4 * 4 / 1e6)       # 1 anno x 2 lat x 4 lon
    assert "chunk da leggere" in M.stampa_diagnostica(righe)


def test_diagnostica_dataset_numpy_senza_chunk():
    ds, _ = _ds_dask()
    r = M.diagnostica_dataset(ds, ["t2m"])[0]
    assert r["chunk_mb"] is None and r["chunk"] is None


def test_carica_anno_dask_uguale_al_load_legacy():
    _, ds = _ds_dask(anni=3)
    sub = ds.sel(latitude=slice(41.7, 42.2), longitude=slice(12.3, 12.8))
    a = sub[["t2m", "d2m", "u10", "v10"]].sel(time=slice("2011-01-01", "2011-12-31")).load()
    for w in (1, 2):
        b = E.carica_anno(sub, ["t2m", "d2m", "u10", "v10"], "2011-01-01", "2011-12-31", ds=ds, workers=w)
        xr.testing.assert_identical(a, b)
        assert not hasattr(b["t2m"].data, "dask")


def test_carica_anno_numpy_invariato():
    ds, _ = _ds_dask()
    a = ds[["t2m"]].sel(time=slice("2011-01-01", "2011-12-31")).load()
    xr.testing.assert_identical(a, E.carica_anno(ds, ["t2m"], "2011-01-01", "2011-12-31", ds=ds))


def test_controlla_lettura_rifiuta_chunk_troppo_grandi(monkeypatch):
    _, ds = _ds_dask(anni=3)
    monkeypatch.setattr(M, "ram_disponibile_mb", lambda: 1.0)       # RAM finta: 1 MB
    with pytest.raises(MemoryError, match="chunk piu grande"):
        M.controlla_lettura(ds, ds, ["t2m"], "2011-01-01", "2011-12-31")
    monkeypatch.setattr(M, "ram_disponibile_mb", lambda: 100000.0)
    assert M.controlla_lettura(ds, ds, ["t2m"], "2011-01-01", "2011-12-31")["oltre_soglia"] is False


def test_controllo_volume_limite_effettivo(monkeypatch):
    ds, _ = _ds_dask(anni=2, n=4)
    monkeypatch.setattr(M, "ram_disponibile_mb", lambda: 0.5)
    with pytest.raises(MemoryError, match="RISPARMIA_RAM"):
        E.controllo_volume(ds, ["t2m", "d2m"], "2010-01-01", "2011-12-31")
    monkeypatch.setattr(M, "ram_disponibile_mb", lambda: 100000.0)
    r = E.controllo_volume(ds, ["t2m", "d2m"], "2010-01-01", "2011-12-31")
    assert r["celle_reali"] == 16 and r["dati_mb"] == pytest.approx(16 * (2 * 8760 + 24 - 24 + 24) * 2 * 4 / 1e6, rel=0.01)


def test_registro_ram_scrive_righe(tmp_path):
    p = tmp_path / "ram.txt"
    r = M.RegistroRam(p, intervallo=0.05).avvia()
    r.cella = "cella di prova"
    time.sleep(0.2)
    r.ferma()
    t = p.read_text(encoding="utf-8")
    assert "cella di prova" in t and "kernel" in t
    assert "kernel" in "\n".join(M.ultime_righe(p, 3))


# ---------------------------------------------------------------- sola validazione ERA5
@pytest.fixture(scope="module")
def dati():
    return dict(hist=B.dataset_fine(HW[0], HW[1], 6, 6, 1), fut=B.dataset_fine(FW[0], FW[1], 6, 6, 2), era5=B.dataset_era5(HW[0], HW[1], 6, 6))


@pytest.fixture(scope="module")
def zone():
    return P.prepare_zones((41.8902, 12.4922), buffer_km=1.0)


def test_validazione_senza_futuro_stessi_numeri(zone, dati, tmp_path):
    bbox = P.C.extraction_bbox(zone, pad_cells=1, res_deg=0.044)
    kw = dict(hist_window=HW, cache_dir=str(tmp_path), ds_hist=dati["hist"], ds_era5=dati["era5"])

    class Vieta:
        def __getattr__(self, k):
            raise AssertionError("il futuro non deve essere toccato")

        def __getitem__(self, k):
            raise AssertionError("il futuro non deve essere toccato")
    completo = EC.run_era5_comparison(bbox, fut_window=FW, ds_fut=dati["fut"], **kw)
    sola = EC.run_era5_validazione(bbox, **kw)
    for k in ("fields_m", "fields_o"):
        xr.testing.assert_identical(completo[k], sola[k])
    pd.testing.assert_frame_equal(completo["indicator_bias"], sola["indicator_bias"])
    assert completo["diag"].keys() == sola["diag"].keys()
    assert sola["correction_effect"] is None and sola["validation"] is None and sola["raw_future"] is None and sola["completo"] is False
    # via run_era5_comparison(completo=False): il dataset del futuro non e nemmeno letto
    via = EC.run_era5_comparison(bbox, fut_window=FW, ds_fut=Vieta(), completo=False, **kw)
    xr.testing.assert_identical(completo["fields_m"], via["fields_m"])


def test_valida_da_confronto_accetta_la_sola_validazione(zone, dati, tmp_path):
    import edh_validazione as V
    bbox = P.C.extraction_bbox(zone, pad_cells=1, res_deg=0.044)
    kw = dict(hist_window=HW, cache_dir=str(tmp_path), ds_hist=dati["hist"], ds_era5=dati["era5"])
    sola = EC.run_era5_validazione(bbox, **kw)
    completo = EC.run_era5_comparison(bbox, fut_window=FW, ds_fut=dati["fut"], **kw)
    ra, rb = V.valida_da_confronto(sola), V.valida_da_confronto(completo)
    assert ra["contenuto_sha256"] == rb["contenuto_sha256"] and ra["giudizio"] == rb["giudizio"]


def test_pipeline_run_era5_validation_completo_false(zone, dati, tmp_path, monkeypatch):
    visti = {}
    monkeypatch.setattr(EC, "run_era5_comparison", lambda *a, **k: (visti.update(k), {"fields_m": 1, "fields_o": 2})[1])
    P.run_era5_validation(zone, HW, FW, cache_dir=str(tmp_path), completo=False)
    assert visti.get("completo") is False
    visti.clear()
    P.run_era5_validation(zone, HW, FW, cache_dir=str(tmp_path))
    assert "completo" not in visti          # default invariato: comportamento completo


# ---------------------------------------------------------------- DuckDB (GBA LOD1): limite di memoria e chiusura
def test_duckdb_limite_memoria_e_chiusura(monkeypatch, tmp_path):
    import sys
    import types
    import edh_gba_lod1 as L

    class Con:
        def __init__(self):
            self.sql, self.chiusa = [], False

        def execute(self, q):
            self.sql.append(q)

        def close(self):
            self.chiusa = True

    con = Con()
    finto = types.ModuleType("duckdb")
    finto.connect = lambda: con
    monkeypatch.setitem(sys.modules, "duckdb", finto)
    monkeypatch.setattr(M, "ram_disponibile_mb", lambda: 4000.0)
    L._connect()
    lim = [q for q in con.sql if "memory_limit" in q]
    assert lim == ["SET memory_limit='1400MB'"] and "SET threads=2" in con.sql
    monkeypatch.setattr(M, "ram_disponibile_mb", lambda: 100000.0)
    con.sql.clear()
    L._connect()
    assert "SET memory_limit='3072MB'" in con.sql           # tetto di 3 GB

    # la connessione aperta da fetch_buildings viene chiusa anche in caso di errore
    import geopandas as gpd
    from shapely.geometry import box
    zone = gpd.GeoDataFrame({"zone_id": ["a"]}, geometry=[box(12.40, 41.80, 12.41, 41.81)], crs=4326)
    con2 = Con()
    monkeypatch.setattr(L, "_connect", lambda timeout_s=120: con2)
    monkeypatch.setattr(L, "_read_tile", lambda c, url, bbox: (_ for _ in ()).throw(OSError("rete assente")))
    with pytest.raises(RuntimeError, match="Nessun indirizzo"):
        L.fetch_buildings(zone, dest_dir=str(tmp_path))
    assert con2.chiusa
