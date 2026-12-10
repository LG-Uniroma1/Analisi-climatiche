# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Test del Blocco 1: validazione ERA5 a basso consumo di RAM (edh_era5_memoria, extract a blocchi, carica_anno sincrono, run_era5_validazione).
Dataset sintetici su zarr con chunk lunghi nel tempo (10 anni); nessuna rete."""
import threading
from pathlib import Path
import tracemalloc
import warnings

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import shapely.geometry as sg
import xarray as xr

import edh_climate as E
import edh_era5_memoria as EM
import era5_compare as EC

BASE = {"t2m": (288.0, 10.0), "d2m": (282.0, 8.0), "u10": (1.0, 2.0), "v10": (1.0, 2.0), "tp": (3e-4, 1e-4), "avg_tprate": (8e-5, 3e-5)}


def _crea(percorso, variabili, y0, y1, chunk_anni, n, seed):
    t = pd.date_range(f"{y0}-01-01", f"{y1}-12-31 23:00", freq="h")
    lat, lon = np.linspace(40, 42, n), np.linspace(10, 12, n)
    rng = np.random.default_rng(seed)
    doy = t.day_of_year.values / 365.25 * 2 * np.pi
    ds = xr.Dataset(coords=dict(time=t, latitude=lat, longitude=lon))
    for v in variabili:
        base, amp = BASE[v]
        a = (base + amp * np.sin(doy)[:, None, None] * np.ones((1, n, n))).astype("float32")
        a = np.abs(a + (rng.random(a.shape, dtype="float32") - 0.5) * amp * 0.2)
        ds[v] = (("time", "latitude", "longitude"), a)
    ds.chunk({"time": int(chunk_anni * 8766), "latitude": n, "longitude": n}).to_zarr(percorso, mode="w", consolidated=False)
    return xr.open_zarr(percorso, consolidated=False)


VAR_MOD = ["t2m", "d2m", "u10", "v10", "avg_tprate"]
VAR_ERA = ["t2m", "d2m", "u10", "v10", "tp"]


@pytest.fixture(scope="module")
def area():
    return gpd.GeoDataFrame(geometry=[sg.box(10.4, 40.4, 11.6, 41.6)], crs=4326)


@pytest.fixture(scope="module")
def piccoli(tmp_path_factory):
    """12 anni (1990-2001), griglia 3x3, chunk di 10 anni nel tempo."""
    d = tmp_path_factory.mktemp("zarr_piccoli")
    return _crea(d / "era.zarr", VAR_ERA, 1990, 2001, 10, 3, 1), _crea(d / "mod.zarr", VAR_MOD, 1990, 2001, 10, 3, 2)


@pytest.fixture(scope="module")
def venticinque(tmp_path_factory):
    """25 anni (1990-2014), griglia 5x5, chunk di 10 anni nel tempo: 5 variabili x 25 anni = 110 MB di dati orari."""
    d = tmp_path_factory.mktemp("zarr_25")
    return _crea(d / "mod.zarr", VAR_MOD, 1990, 2014, 10, 5, 3)


@pytest.fixture(autouse=True)
def _senza_avvisi():
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        yield


# ------------------------------------------------------------------ finestra ridotta
def test_finestra_ridotta_ultimi_anni():
    w, d = EM.finestra_ridotta((1990, 2014), 10)
    assert w == (2005, 2014) and d["anni_validati"] == 10 and d["anni_finestra"] == 25 and d["ridotta"]
    assert "ultimi 10 anni (2005-2014) su 25" in d["testo"] and "ERA5_ANNI_MAX=10" in d["testo"]


def test_finestra_ridotta_none_e_oltre_la_finestra():
    for amax in (None, 25, 40):
        w, d = EM.finestra_ridotta((1990, 2014), amax)
        assert w == (1990, 2014) and not d["ridotta"] and d["anni_validati"] == 25 and "tutti i 25 anni" in d["testo"]
    assert EM.finestra_ridotta((1990, 2014), None)[1]["anni_max"] is None


def test_finestra_ridotta_rifiuta_zero():
    with pytest.raises(ValueError, match="ERA5_ANNI_MAX"):
        EM.finestra_ridotta((1990, 2014), 0)


# ------------------------------------------------------------------ sottoselezione spaziale prima del load
def _globo(lon0360=True):
    lat = np.arange(90, -90.25, -0.25)                        # decrescente come ERA5
    lon = np.arange(0, 360, 0.25) if lon0360 else np.arange(-180, 180, 0.25)
    t = pd.date_range("2000-01-01", periods=48, freq="h")
    import dask.array as da
    a = da.from_array(np.zeros((48, lat.size, lon.size), dtype="float32"), chunks=(24, 721, 1440))
    return xr.Dataset({"t2m": (("valid_time", "latitude", "longitude"), a)}, coords=dict(valid_time=t, latitude=lat, longitude=lon))


@pytest.mark.parametrize("lon0360", [True, False])
def test_sottoseleziona_riduce_prima_di_standardize(area, lon0360):
    g = _globo(lon0360)
    piccolo = EM.sottoseleziona(g, area)
    assert piccolo.sizes["latitude"] < 20 and piccolo.sizes["longitude"] < 20 < 1440
    assert hasattr(piccolo["t2m"].data, "dask")                    # ancora lazy: nessun dato letto
    intero = E.standardize(g)
    s_int, m_int = E.select_region(intero, area)
    s_pic, m_pic = E.select_region(E.standardize(piccolo), area)
    assert np.array_equal(s_int.latitude.values, s_pic.latitude.values) and np.array_equal(s_int.longitude.values, s_pic.longitude.values)
    assert np.array_equal(m_int.values, m_pic.values)


def test_sottoseleziona_longitudine_a_cavallo_dello_zero():
    g = _globo(True)
    a = gpd.GeoDataFrame(geometry=[sg.box(-0.4, 40.0, 0.4, 41.0)], crs=4326)
    piccolo = EM.sottoseleziona(g, a)
    lon = EM._lonfix(piccolo.longitude.values)
    assert lon.min() <= -0.25 and lon.max() >= 0.25 and piccolo.sizes["longitude"] < 20
    s_int, _ = E.select_region(E.standardize(g), a)
    s_pic, _ = E.select_region(E.standardize(piccolo), a)
    assert np.array_equal(s_int.longitude.values, s_pic.longitude.values)


def test_sottoseleziona_area_fuori_copertura(area):
    g = _globo(True).isel(latitude=slice(0, 40))
    with pytest.raises(ValueError, match="non e coperta"):
        EM.sottoseleziona(g, area)


# ------------------------------------------------------------------ chunk reali e preflight
def test_blocco_automatico_segue_i_chunk(piccoli):
    era, _ = piccoli
    assert EM.anni_per_chunk(era, VAR_ERA) == pytest.approx(10.0, rel=0.01)
    assert EM.blocco_automatico(era, VAR_ERA) == 5                 # tetto
    assert EM.blocco_automatico(era, VAR_ERA, tetto=20) == 10
    corto = era.chunk({"time": 8766 * 2})
    assert EM.blocco_automatico(corto, VAR_ERA) == 2
    assert EM.blocco_automatico(era.compute(), VAR_ERA) == 1          # dati in memoria: nessun chunk


def test_stima_lettura_dai_chunk_reali(piccoli, area):
    era, _ = piccoli
    sub, _ = E.select_region(era[VAR_ERA], area)
    s1, s3 = EM.stima_lettura(sub, VAR_ERA, 1, 1), EM.stima_lettura(sub, VAR_ERA, 3, 1)
    chunk_mb = 87660 * 3 * 3 * 4 / 1e6
    assert s1["chunk_mb"] == pytest.approx(chunk_mb, rel=0.01) and s1["chunk_ore"] == 87660
    assert s3["risultato_mb"] == pytest.approx(3 * s1["risultato_mb"], rel=1e-9)
    assert s1["picco_mb"] == pytest.approx(EM.FATTORE_PICCO * chunk_mb + s1["risultato_mb"], rel=1e-9)
    assert EM.stima_lettura(sub, VAR_ERA, 1, 2)["picco_mb"] > s1["picco_mb"]


def test_preflight_rifiuta_ram_e_propone_era5_anni_max(piccoli, area):
    era, _ = piccoli
    sub, _ = E.select_region(era[VAR_ERA], area)
    with pytest.raises(MemoryError) as ex:
        EM.preflight(sub, VAR_ERA, (1990, 2001), 1, 1, disponibile_mb=1.0, disco_libero_mb=1e9, anni_max=None)
    t = str(ex.value)
    assert "rifiutata prima di partire" in t and "ERA5_ANNI_MAX" in t and "chunk piu grande" in t and "87,660 ore" in t


def test_preflight_rifiuta_disco_e_propone_era5_anni_max(piccoli, area):
    era, _ = piccoli
    sub, _ = E.select_region(era[VAR_ERA], area)
    with pytest.raises(MemoryError) as ex:
        EM.preflight(sub, VAR_ERA, (1990, 2001), 1, 1, disponibile_mb=1e9, disco_libero_mb=1.0, anni_max=None)
    assert "disco" in str(ex.value) and "ERA5_ANNI_MAX" in str(ex.value)


def test_preflight_accetta_e_stima_il_disco(piccoli, area):
    era, _ = piccoli
    sub, _ = E.select_region(era[VAR_ERA], area)
    st = EM.preflight(sub, VAR_ERA, (1990, 2001), 2, 1, disponibile_mb=1e9, disco_libero_mb=1e9)
    celle = sub.sizes["latitude"] * sub.sizes["longitude"]
    assert st["disco_mb"] == pytest.approx(celle * 8766 * 5 * 4 / 1e6 * 12 * 2, rel=1e-9)
    assert st["anni_blocco"] == 2 and st["workers"] == 1


# ------------------------------------------------------------------ extract a blocchi e scheduler
def test_extract_a_blocchi_stessi_dati_e_meno_richieste(piccoli, area, tmp_path, monkeypatch):
    _, mod = piccoli
    chiamate = []
    orig = E.carica_anno
    monkeypatch.setattr(E, "carica_anno", lambda sub, v, ys, ye, **k: (chiamate.append((ys, ye)), orig(sub, v, ys, ye, **k))[1])
    r1, _, _ = E.extract("historical", area, start="1990-01-01", end="2001-12-31", cache_dir=str(tmp_path / "a"), ds=mod, mode="timeseries", blocco_anni=1)
    n1 = len(chiamate)
    chiamate.clear()
    r3, _, _ = E.extract("historical", area, start="1990-01-01", end="2001-12-31", cache_dir=str(tmp_path / "b"), ds=mod, mode="timeseries", blocco_anni=5)
    assert n1 == 12 and len(chiamate) == 3                          # 5 + 5 + 2 anni
    assert chiamate[0] == ("1990-01-01", "1994-12-31") and chiamate[-1] == ("2000-01-01", "2001-12-31")
    xr.testing.assert_identical(r1.drop_attrs() if hasattr(r1, "drop_attrs") else r1, r3.drop_attrs() if hasattr(r3, "drop_attrs") else r3)


def test_extract_blocchi_solo_anni_mancanti_consecutivi(piccoli, area, tmp_path, monkeypatch):
    _, mod = piccoli
    kw = dict(start="1990-01-01", end="2001-12-31", cache_dir=str(tmp_path), ds=mod, mode="timeseries", lazy=True)
    r, _, _ = E.extract("historical", area, blocco_anni=4, **kw)
    cartella = next(iter(r.files.values())).parent
    for y in (1993, 1994, 1999):
        (cartella / f"{y}.nc").unlink()
    chiamate = []
    orig = E.carica_anno
    monkeypatch.setattr(E, "carica_anno", lambda sub, v, ys, ye, **k: (chiamate.append((ys[:4], ye[:4])), orig(sub, v, ys, ye, **k))[1])
    E.extract("historical", area, blocco_anni=4, **kw)
    assert chiamate == [("1993", "1994"), ("1999", "1999")]            # nessun anno gia presente e riletto


def test_workers_uno_usa_lo_scheduler_sincrono(piccoli, area, monkeypatch):
    era, _ = piccoli
    sub, _ = E.select_region(era[VAR_ERA], area)
    visti = []
    orig = xr.DataArray.compute
    monkeypatch.setattr(xr.DataArray, "compute", lambda self, **k: (visti.append(dict(k)), orig(self, **k))[1])
    E.carica_anno(sub, VAR_ERA, "1990-01-01", "1990-12-31", workers=1)
    E.carica_anno(sub, VAR_ERA, "1990-01-01", "1990-12-31", workers=2)
    assert visti[:5] == [{"scheduler": "synchronous"}] * 5
    assert visti[5:] == [{"scheduler": "threads", "num_workers": 2}] * 5


def test_workers_uno_non_crea_thread_di_lettura(piccoli, area):
    era, _ = piccoli
    sub, _ = E.select_region(era[VAR_ERA], area)
    prima = {t.ident for t in threading.enumerate()}
    massimo = []
    ferma = threading.Event()

    def spia():
        while not ferma.is_set():
            massimo.append(len({t.ident for t in threading.enumerate()} - prima))
            ferma.wait(0.002)
    th = threading.Thread(target=spia)
    th.start()
    try:
        E.carica_anno(sub, VAR_ERA, "1990-01-01", "1990-12-31", workers=1)
    finally:
        ferma.set()
        th.join()
    assert max(massimo + [0]) <= 2                                   # il solo thread spia (+ eventuale thread di sistema); nessun pool di lettura


# ------------------------------------------------------------------ picco di RAM: proporzionale al blocco, non alla finestra
def _picco_extract(ds, area, cartella, y1, blocco, ripetizioni=1):
    """Picco tracemalloc (MB) dell'estrazione; con ripetizioni > 1 il minimo: il carico della macchina (causa probabile: letture dello zarr sovrapposte, non verificata) puo solo aggiungere allocazioni
    sovrapposte (misurato: 21,6 contro 37,4 MB sotto carico per la stessa configurazione), mai toglierne, quindi il minimo e la stima stabile del fabbisogno reale."""
    import gc
    import zarr
    picchi = []
    for r in range(ripetizioni):
        gc.collect()
        tracemalloc.start()
        try:
            with zarr.config.set({"async.concurrency": 1, "threading.max_workers": 1}):      # niente decodifiche di chunk sovrapposte: il picco non dipende dal carico della macchina
                E.extract("historical", area, start="1990-01-01", end=f"{y1}-12-31", cache_dir=str(Path(cartella) / f"r{r}"), ds=ds, mode="timeseries", lazy=True, blocco_anni=blocco, workers=1)
            picchi.append(tracemalloc.get_traced_memory()[1] / 1e6)
        finally:
            tracemalloc.stop()
    return min(picchi)


def test_picco_ram_dipende_dal_blocco_non_dalla_finestra(venticinque, area, tmp_path):
    """Soglia dichiarata: picco <= BASE_MB + 2,5 x (stima dai chunk reali per il blocco), con BASE_MB = 12 MB (indice temporale pandas, import, NetCDF).
    I dati orari delle 5 variabili x 25 anni sono 110 MB: il picco deve restare ben sotto, e uguale per finestra di 12 e di 25 anni."""
    BASE_MB = 12.0
    sub, _ = E.select_region(venticinque[VAR_MOD], area)
    totale_mb = sub.sizes["latitude"] * sub.sizes["longitude"] * 25 * 8766 * 5 * 4 / 1e6
    p = {}
    _picco_extract(venticinque, area, tmp_path / "riscaldamento", 1990, 1)       # scarto: la prima estrazione del processo alloca import e cache di libreria e falserebbe il picco (misurato: +9 MB solo la prima volta)
    for y1, blocco in [(2001, 1), (2014, 1), (2014, 5)]:
        p[(y1, blocco)] = _picco_extract(venticinque, area, tmp_path / f"c{y1}_{blocco}", y1, blocco, ripetizioni=2)
        soglia = BASE_MB + 2.5 * EM.stima_lettura(sub, VAR_MOD, blocco, 1)["picco_mb"]
        assert p[(y1, blocco)] <= soglia, (y1, blocco, p[(y1, blocco)], soglia)
    assert p[(2014, 1)] < 0.5 * totale_mb                            # molto meno dell'intera finestra
    assert p[(2014, 1)] <= 1.25 * p[(2001, 1)] + 2.0                 # finestra 25 anni = finestra 12 anni, a parita di blocco
    assert p[(2014, 5)] > 1.5 * p[(2014, 1)]                         # il picco cresce con gli anni del blocco: misurato 38,1 contro 20,7 MB (rapporto 1,84), non due picchi quasi uguali


# ------------------------------------------------------------------ validazione: ERA5_ANNI_MAX, preflight prima di partire
def test_validazione_ultimi_anni_uguali_alla_finestra_intera(piccoli, area, tmp_path):
    era, mod = piccoli
    kw = dict(cache_dir=str(tmp_path), ds_hist=mod, ds_era5=era, workers=1, controllo=False)
    piena = EC.run_era5_validazione(area, (1990, 2001), anni_max=None, blocco_anni=1, **kw)
    corta = EC.run_era5_validazione(area, (1990, 2001), anni_max=4, blocco_anni=3, **kw)
    av = corta["anni_validazione"]
    assert av["finestra_validata"] == (1998, 2001) and av["blocco_anni"] == 3 and av["anni_validati"] == 4 and av["ridotta"]
    assert piena["anni_validazione"]["finestra_validata"] == (1990, 2001) and not piena["anni_validazione"]["ridotta"]
    assert int(corta["fields_m"].time.dt.year.min()) == 1998 and int(corta["fields_m"].time.dt.year.max()) == 2001
    for k in ("fields_m", "fields_o"):
        a = piena[k].sel(time=slice("1998-01-01", "2001-12-31 23:00"))
        for v in a.data_vars:
            np.testing.assert_allclose(corta[k][v].values, a[v].values, rtol=1e-6)
    assert corta["completo"] is False and corta["correction_effect"] is None


def test_validazione_blocchi_e_anni_non_cambiano_i_numeri(piccoli, area, tmp_path):
    era, mod = piccoli
    kw = dict(ds_hist=mod, ds_era5=era, controllo=False, anni_max=3)
    a = EC.run_era5_validazione(area, (1990, 2001), cache_dir=str(tmp_path / "a"), blocco_anni=1, workers=1, **kw)
    b = EC.run_era5_validazione(area, (1990, 2001), cache_dir=str(tmp_path / "b"), blocco_anni=3, workers=2, **kw)
    pd.testing.assert_frame_equal(a["indicator_bias"], b["indicator_bias"])
    xr.testing.assert_allclose(a["fields_m"], b["fields_m"])


def test_rapporto_dichiara_gli_anni_validati(piccoli, area, tmp_path):
    import edh_validazione as V
    era, mod = piccoli
    r = EC.run_era5_validazione(area, (1990, 2001), cache_dir=str(tmp_path), ds_hist=mod, ds_era5=era, anni_max=10, workers=1)
    rep = V.valida_da_confronto(r, etichette={"note": "prova"})
    et = rep["etichette"]
    assert et["finestra_validata"] == "1992-2001" and et["anni_validati"] == 10
    assert et["note"].startswith("prova") and "ERA5_ANNI_MAX=10" in et["note"] and "ultimi 10 anni (1992-2001) su 12" in et["note"]
    assert "ERA5_ANNI_MAX=10" in V.rapporto_markdown(rep)


def test_validazione_rifiuta_prima_di_scaricare(piccoli, area, tmp_path, monkeypatch):
    era, mod = piccoli
    monkeypatch.setattr(EM, "preflight", lambda *a, **k: (_ for _ in ()).throw(MemoryError("rifiutata prima di partire: proponi ERA5_ANNI_MAX")))

    def _no(*a, **k):
        raise AssertionError("estrazione avviata nonostante il rifiuto")
    monkeypatch.setattr(E, "extract", _no)
    with pytest.raises(MemoryError, match="ERA5_ANNI_MAX"):
        EC.run_era5_validazione(area, (1990, 2001), cache_dir=str(tmp_path), ds_hist=mod, ds_era5=era)
    assert not list(tmp_path.iterdir())                               # nessuna cartella di cache creata


def test_validazione_con_controllo_attivo_passa_su_dati_piccoli(piccoli, area, tmp_path):
    era, mod = piccoli
    r = EC.run_era5_validazione(area, (1990, 2001), cache_dir=str(tmp_path), ds_hist=mod, ds_era5=era, anni_max=3)
    st = r["anni_validazione"]["stima"]
    assert st["chunk_ore"] == 87660 and st["picco_mb"] > st["chunk_mb"] and r["anni_validazione"]["blocco_anni"] == 3


# ------------------------------------------------------------------ percorso del notebook: edh_cache.apply() sostituisce E.extract
def test_con_cache_condivisa_blocchi_e_finestre_diverse(piccoli, area, tmp_path):
    """Con edh_cache.apply() (come nel notebook) la validazione a blocchi funziona e gli anni gia in cache non sono riletti,
    anche se la finestra cambia (ERA5_ANNI_MAX): chiave indipendente dalle date."""
    import edh_cache as C
    era, mod = piccoli
    C.apply()
    try:
        C.reset_stats()
        EC.run_era5_validazione(area, (1990, 2001), cache_dir=str(tmp_path), ds_hist=mod, ds_era5=era, anni_max=None, blocco_anni=5, workers=1, controllo=False)
        s1 = C.stats()
        assert s1["anni_miss"] == 24 and s1["anni_hit"] == 0                  # 12 anni x (modello + ERA5)
        C.reset_stats()
        r = EC.run_era5_validazione(area, (1990, 2001), cache_dir=str(tmp_path), ds_hist=mod, ds_era5=era, anni_max=4, blocco_anni=2, workers=1, controllo=False)
        s2 = C.stats()
        assert s2["anni_miss"] == 0 and s2["anni_hit"] == 8                   # 4 anni x 2 dataset, tutti dalla cache
        assert r["anni_validazione"]["finestra_validata"] == (1998, 2001)
    finally:
        C.restore()


def test_validazione_tutto_in_cache_non_apre_la_rete(piccoli, area, tmp_path, monkeypatch):
    """Requisito 'evita di riscaricare': con ERA5 e storico gia in cache la validazione non apre alcun dataset remoto."""
    import edh_cache as C
    era, mod = piccoli
    C.apply()
    try:
        EC.run_era5_validazione(area, (1990, 2001), cache_dir=str(tmp_path), ds_hist=mod, ds_era5=era, anni_max=4, blocco_anni=2, workers=1, controllo=False)

        def _no(*a, **k):
            raise AssertionError("accesso alla rete con tutto in cache")
        monkeypatch.setattr(EC, "open_era5", _no)
        monkeypatch.setattr(C, "_open", _no)
        C.reset_stats()
        r = EC.run_era5_validazione(area, (1990, 2001), cache_dir=str(tmp_path), anni_max=3)
        assert C.stats()["anni_miss"] == 0 and C.stats()["anni_hit"] == 6
        assert "interamente in cache" in r["anni_validazione"]["stima"]["nota"]
    finally:
        C.restore()


def test_std_ed_era5rad_condividono_l_indice_della_cartella_madre(piccoli, area, tmp_path):
    import edh_cache as C
    era, mod = piccoli
    assert C.radice(str(tmp_path / "std")) == str(tmp_path) and C.radice(str(tmp_path / "era5rad")) == str(tmp_path)
    C.apply()
    try:
        EC.run_era5_validazione(area, (1990, 2001), cache_dir=str(tmp_path), ds_hist=mod, ds_era5=era, anni_max=2, blocco_anni=2, workers=1, controllo=False)
        C.reset_stats()
        import edh_climate as E
        E.extract("ERA5", area, variables=EC.ERA5_VARS, start="2000-01-01", end="2001-12-31", mode="timeseries", cache_dir=str(tmp_path / "era5rad"), ds=era, stampa=False)
        assert C.stats()["anni_miss"] == 0 and C.stats()["anni_hit"] == 2
    finally:
        C.restore()
