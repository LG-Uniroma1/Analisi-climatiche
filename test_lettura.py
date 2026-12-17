# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Test di edh_lettura: diagnostica dei chunk, cache locale dei chunk, blocchi allineati, thread di I/O, scheduler con risorse, valori identici.
Zarr sintetici locali, anche serviti da un server HTTP locale con autenticazione di base (nessuna rete, nessun token)."""
import importlib.util
import os
import threading
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import xarray as xr

import edh_cache as C
import edh_climate as E
import edh_lettura as L

warnings.simplefilter("ignore")
_QUI = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("bench_edh_lettura", _QUI / "tools" / "bench_edh_lettura.py")
B = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(B)

ANNI, N, CH = 4, 12, 6


@pytest.fixture(scope="module")
def radice(tmp_path_factory):
    r = tmp_path_factory.mktemp("zarr")
    B.crea_zarr(str(r / "d.zarr"), anni=ANNI, n=N, chunk_anni=2, chunk_sp=CH)
    return r


@pytest.fixture
def cfg():
    prima = L.configurazione()
    yield
    L.configura(cache_chunk=prima["cache"], max_gb=prima["max_gb"], io_threads=prima["io_threads"], cartella=prima["cartella"])


@pytest.fixture
def server(radice):
    srv, stat, base = B.avvia_server(str(radice), 0.0, 1000.0, utente="edh", password="segretissimo")
    yield stat, f"http://edh:segretissimo@{base[len('http://'):]}/d.zarr"
    srv.shutdown()
    srv.server_close()


def locale(radice):
    return xr.open_dataset(str(radice / "d.zarr"), chunks={}, engine="zarr", zarr_format=3)


# ------------------------------------------------------------------------------------------------ apertura e cache
def test_senza_credenziali():
    u, a, p = L._senza_credenziali("https://edh:abc@api.x.eu/a/b.zarr")
    assert u == "https://api.x.eu/a/b.zarr" and a == "edh" and p == "abc"
    assert L._senza_credenziali("https://api.x.eu/a") == ("https://api.x.eu/a", None, None)
    assert "abc" not in L._senza_token("errore https://edh:abc@api.x.eu/p")


def test_apri_zarr_senza_cache_ogni_lettura_e_una_richiesta(server, cfg):
    stat, url = server
    L.configura(cache_chunk=False)
    ds = L.apri_zarr(url, zarr_format=3)
    # senza cache aiohttp non ha le credenziali di base nell'URL? zarr/fsspec le passano nell'URL: la lettura deve funzionare
    a = ds.t2m.isel(time=slice(0, 5), latitude=slice(0, 3), longitude=slice(0, 3)).load()
    stat.reset()
    ds.t2m.isel(time=slice(0, 5), latitude=slice(0, 3), longitude=slice(0, 3)).load()
    assert stat.sommario()["richieste_chunk"] == 1          # nessuna cache: il chunk si rilegge
    assert a.shape == (5, 3, 3)


def test_apri_zarr_con_cache_stessi_valori_e_una_richiesta_per_chunk(server, radice, tmp_path, cfg):
    stat, url = server
    L.configura(cache_chunk=True, cartella=str(tmp_path / "cc"))
    ds = L.apri_zarr(url, zarr_format=3)
    ref = locale(radice)
    sel = dict(time=slice(0, 20000), latitude=slice(2, 9), longitude=slice(3, 8))     # attraversa 2 chunk in tempo e 2 in spazio
    stat.reset()
    a = ds.t2m.isel(**sel).load()
    n1 = stat.sommario()["richieste_chunk"]
    assert n1 == 2 * 2 * 2                                  # una richiesta (non due: niente exists + get) per chunk nuovo
    assert np.array_equal(a.values, ref.t2m.isel(**sel).values)
    stat.reset()
    b = ds.t2m.isel(**sel).load()
    assert stat.sommario()["richieste_chunk"] == 0          # tutto dalla cache locale
    assert np.array_equal(a.values, b.values)
    # un altro periodo dentro lo stesso chunk: ancora nessuna richiesta
    ds.t2m.isel(time=slice(100, 200), latitude=slice(2, 5), longitude=slice(0, 4)).load()
    assert stat.sommario()["richieste_chunk"] == 0 or stat.sommario()["richieste_chunk"] == 1   # al piu il chunk spaziale (0,0) non letto prima
    # la password non e nei nomi ne nei contenuti piccoli della cartella
    for p, _d, fs in os.walk(tmp_path / "cc"):
        for f in fs:
            assert "segretissimo" not in f


def test_apri_zarr_credenziali_sbagliate_non_si_leggono(radice, tmp_path, cfg):
    srv, stat, base = B.avvia_server(str(radice), 0.0, 1000.0, utente="edh", password="giusta")
    try:
        L.configura(cache_chunk=True, cartella=str(tmp_path / "cc"))
        url = f"http://edh:sbagliata@{base[len('http://'):]}/d.zarr"
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            try:
                ds = L.apri_zarr(url, zarr_format=3)
                ds.t2m.isel(time=slice(0, 3), latitude=slice(0, 2), longitude=slice(0, 2)).load()
                letto = True
            except Exception:
                letto = False
        assert not letto
    finally:
        srv.shutdown()
        srv.server_close()


def test_apri_zarr_ripiego_se_la_cache_non_si_apre(radice, tmp_path, cfg, monkeypatch):
    L.configura(cache_chunk=True, cartella=str(tmp_path / "cc"))
    orig = xr.open_dataset
    chiamate = []

    def finto(path, *a, **k):
        chiamate.append("storage_options" in k)
        if "storage_options" in k:
            raise RuntimeError("catena non supportata https://edh:tokensegreto@x.eu/z")
        return orig(path, *a, **k)
    monkeypatch.setattr(xr, "open_dataset", finto)
    with pytest.warns(UserWarning) as w:
        ds = L.apri_zarr(str(radice / "d.zarr"), zarr_format=3)
    assert chiamate == [True, False]
    assert "tokensegreto" not in " ".join(str(x.message) for x in w)
    assert "t2m" in ds.data_vars


def test_apri_zarr_cache_spenta_apertura_semplice(radice, cfg, monkeypatch):
    L.configura(cache_chunk=False)
    visti = []
    orig = xr.open_dataset
    monkeypatch.setattr(xr, "open_dataset", lambda path, *a, **k: (visti.append((path, dict(k))), orig(path, *a, **k))[1])
    L.apri_zarr(str(radice / "d.zarr"), zarr_format=3)
    assert visti[0][1] == dict(chunks={}, engine="zarr", zarr_format=3)


def test_pota_cache(tmp_path):
    for i in range(10):
        f = tmp_path / f"f{i}"
        f.write_bytes(b"x" * 1_000_000)
        os.utime(f, (1000 + i, 1000 + i))
    assert L.pota_cache(max_gb=0.02, cartella=str(tmp_path)) == 0.0          # 10 MB sotto 20 MB
    lib = L.pota_cache(max_gb=0.006, cartella=str(tmp_path))                   # tetto 6 MB: si scende a 3 MB togliendo i piu vecchi
    resti = sorted(p.name for p in tmp_path.iterdir())
    assert lib == pytest.approx(7.0) and resti == ["f7", "f8", "f9"]
    assert L.pota_cache(max_gb=1, cartella=str(tmp_path / "non_esiste")) == 0.0


# ------------------------------------------------------------------------------------------------ chunk in tempo e blocchi
def da_dask(chunk_ore, anni=6, y0=1990):
    t = pd.date_range(f"{y0}-01-01", f"{y0 + anni - 1}-12-31 23:00", freq="h")
    import dask.array as dsa
    return xr.DataArray(dsa.zeros((t.size, 2, 2), chunks=(chunk_ore, 2, 2), dtype="float32"), dims=("time", "latitude", "longitude"), coords=dict(time=t))


def interv(y):
    return f"{y}-01-01", f"{y}-12-31"


def test_ids_e_anni_per_chunk():
    da = da_dask(17532)                                       # 2 anni
    assert L.anni_per_chunk(da) == pytest.approx(2.0, abs=0.01)
    assert L.ids_chunk_tempo(da, "1990-01-01", "1990-12-31") == {0}
    assert L.ids_chunk_tempo(da, "1991-01-01", "1992-12-31") == {0, 1}
    assert L.ids_chunk_tempo(da, "1990-01-01", "1995-12-31") == {0, 1, 2}
    assert L.ids_chunk_tempo(da, "2050-01-01", "2050-12-31") == set()
    nd = xr.DataArray(np.zeros((3, 2)), dims=("time", "x"), coords=dict(time=pd.date_range("1990-01-01", periods=3)))
    assert L.ids_chunk_tempo(nd, "1990-01-01", "1990-12-31") == set() and L.anni_per_chunk(nd) == 0.0


def test_blocchi_allineati():
    da = da_dask(17532)
    assert L.blocchi_allineati(range(1990, 1996), da, interv) == [[1990, 1991], [1992, 1993], [1994, 1995]]
    assert L.blocchi_allineati(range(1990, 1996), da, interv, tetto=1) == [[y] for y in range(1990, 1996)]
    assert L.blocchi_allineati([1990, 1991, 1993, 1994], da, interv) == [[1990, 1991], [1993], [1994]]         # anni non consecutivi: mai uniti; 1993 e 1994 sono in chunk diversi
    assert L.blocchi_allineati([1991, 1992], da, interv) == [[1991], [1992]]                                    # a cavallo di due chunk
    lungo = da_dask(8766 * 8, anni=12)                                                                          # chunk da 8 anni, tetto 5
    assert L.blocchi_allineati(range(1990, 2002), lungo, interv, tetto=5) == [[1990, 1991, 1992, 1993, 1994], [1995, 1996, 1997], [1998, 1999, 2000, 2001]]
    corto = da_dask(24 * 30)                                                                                    # chunk da un mese
    assert L.blocchi_allineati(range(1990, 1993), corto, interv) == [[1990], [1991], [1992]]
    nd = xr.DataArray(np.zeros((3,)), dims=("time",), coords=dict(time=pd.date_range("1990-01-01", periods=3)))
    assert L.blocchi_allineati([1990, 1991], nd, interv) == [[1990], [1991]]
    assert sorted(y for b in L.blocchi_allineati(range(1990, 2002), lungo, interv, tetto=5) for y in b) == list(range(1990, 2002))


def test_soglia_thread_io(cfg):
    L.configura(io_threads=8)
    assert L.soglia_thread_io([], None) == 8
    assert L.soglia_thread_io([dict(chunk_mb=100.0)], 100_000) == 8
    assert L.soglia_thread_io([dict(chunk_mb=100.0)], 1000) == 2                    # 0.5 x 1000 / 200
    assert L.soglia_thread_io([dict(chunk_mb=1000.0)], 500) == 1                    # sempre almeno 1
    assert L.soglia_thread_io([dict(chunk_mb=1.0)], 10_000, max_thread=16) == 16
    assert L.configura(io_threads=99)["io_threads"] == 16 and L.configura(io_threads=0)["io_threads"] == 1


# ------------------------------------------------------------------------------------------------ diagnostica
def regione(ds, lato=4):
    c0 = (N - lato) // 2
    return ds.isel(latitude=slice(c0, c0 + lato), longitude=slice(c0, c0 + lato))


def test_diagnostica_trasferimento_metadati_e_amplificazione(radice):
    ds = locale(radice)
    sub = regione(ds)
    d = L.diagnostica_trasferimento(ds, sub, B.VARS, [1990, 1991, 1992, 1993])
    r = {x["variabile"]: x for x in d["righe"]}["t2m"]
    assert r["chunk_dask"] == dict(time=17532, latitude=CH, longitude=CH)
    assert r["chunk_codifica"] == dict(time=17532, latitude=CH, longitude=CH) and r["shards"] is None
    assert r["anni_per_chunk"] == pytest.approx(2.0, abs=0.01) and r["celle_per_chunk"] == CH * CH and r["celle_regione"] == 16
    assert r["chunk_spaziali"] == 4 and r["chunk_unici"] == 2 * 4 and r["chunk_anno_somma"] == 5 * 4          # 1992 inizia 12 ore prima della fine del primo chunk: ne tocca due
    p = d["primo_anno"]
    assert p["chunk"] == 5 * 4                                   # 5 variabili x 4 chunk in spazio, un chunk in tempo
    assert p["fattore"] == pytest.approx(p["mb"] / p["mb_utili"]) and p["fattore"] > 2 * (CH * CH * 4 / 16) * 0.9      # gli anni (2 per chunk) e le celle (144/16)
    assert d["attuale"]["chunk"] == 5 * 5 * 4 and d["nuova"]["chunk"] == 5 * 2 * 4 and d["attuale"]["richieste"] == 2.5 * d["nuova"]["richieste"]
    assert d["attuale"]["fattore"] > d["nuova"]["fattore"] > 1
    assert 0 < d["attuale"]["quota_pct"] < 1
    t = L.testo_trasferimento(d)
    assert "fattore di amplificazione" in t and "quota mensile" in t and "attuale" in t and "nuova" in t and "segret" not in t


def test_diagnostica_non_legge_valori(radice, monkeypatch):
    ds = locale(radice)
    sub = regione(ds)
    import dask

    def vietato(*a, **k):
        raise AssertionError("la diagnostica non deve calcolare nulla")
    monkeypatch.setattr(dask, "compute", vietato)
    monkeypatch.setattr(xr.DataArray, "load", vietato)
    monkeypatch.setattr(xr.DataArray, "values", property(vietato))
    L.testo_trasferimento(L.diagnostica_trasferimento(ds, sub, B.VARS, [1990, 1991]))


def test_diagnostica_con_sharding(tmp_path):
    n, t = 12, pd.date_range("1990-01-01", "1993-12-31 23:00", freq="h")
    ds = xr.Dataset(coords=dict(time=t, latitude=40 + 0.044 * np.arange(n), longitude=10 + 0.044 * np.arange(n)))
    ds["t2m"] = (("time", "latitude", "longitude"), np.zeros((t.size, n, n), dtype="float32"))
    ds.to_zarr(str(tmp_path / "s.zarr"), zarr_format=3, encoding={"t2m": {"chunks": (4383, 3, 3), "shards": (17532, 6, 6)}}, consolidated=True)
    o = xr.open_dataset(str(tmp_path / "s.zarr"), chunks={}, engine="zarr", zarr_format=3)
    d = L.diagnostica_trasferimento(o, regione(o), ["t2m"], [1990, 1991])
    r = d["righe"][0]
    assert r["shards"] == dict(time=17532, latitude=6, longitude=6) and r["chunk_codifica"]["time"] == 4383
    assert r["richieste_anno_somma"] > 0 and "shards" in L.testo_trasferimento(d)


def test_diagnostica_dati_in_memoria():
    ds = xr.Dataset(dict(t2m=(("time", "latitude", "longitude"), np.zeros((24, 3, 3)))), coords=dict(time=pd.date_range("1990-01-01", periods=24, freq="h"), latitude=[0, 1, 2], longitude=[0, 1, 2]))
    d = L.diagnostica_trasferimento(ds, ds, ["t2m"], [1990])
    assert not d["righe"][0]["dask"] and d["attuale"]["richieste"] == 0
    assert "gia in memoria" in L.testo_trasferimento(d)


def test_diagnostica_notebook_dichiara_errori_e_non_stampa_il_token(monkeypatch, capsys):
    import edh_scarico as SC
    pm = dict(bbox=None, blocchi=[dict(esperimento="historical", modo="auto", variabili=None, start="1990-01-01", end="1991-12-31", standard=False, anni_da_scaricare=2),
                                  dict(esperimento="SSP3-7.0", modo="auto", variabili=None, start="2020-01-01", end="2020-12-31", standard=False, anni_da_scaricare=0)])
    monkeypatch.setattr(SC, "piano_modello", lambda *a, **k: pm)
    monkeypatch.setattr(C, "piano", lambda *a, **k: dict(mode="maps", anni=[1990, 1991]))

    def apri(*a, **k):
        raise OSError("connessione rifiutata a https://edh:TOKENSEGRETO@api.earthdatahub.destine.eu/x.zarr")
    monkeypatch.setattr(E, "open_edh", apri)
    out = L.diagnostica_notebook(None, None, None)
    t = capsys.readouterr().out
    assert out == [] and "=== DA INCOLLARE" in t and "=== FINE ===" in t and "TOKENSEGRETO" not in t
    assert "modo maps (quello usato da" in t and "modo timeseries" in t and "gia in cache" in t and "nessuna diagnostica" in t


# ------------------------------------------------------------------------------------------------ scheduler con risorse
def test_scheduler_blocchi_con_chunk_in_comune_non_partono_insieme():
    attivi, massimo, per_coppia = set(), [0], []
    lock = threading.Lock()

    def lavoro(nome):
        def f():
            with lock:
                attivi.add(nome)
                massimo[0] = max(massimo[0], len(attivi))
                per_coppia.append(frozenset(attivi))
            time.sleep(0.08)
            with lock:
                attivi.discard(nome)
            return nome
        return f
    comuni = frozenset({("t2m", 0)})
    compiti = [("a", lavoro("a"), comuni), ("b", lavoro("b"), comuni), ("c", lavoro("c"), frozenset({("t2m", 1)})), ("d", lavoro("d"), frozenset({("t2m", 2)}))]
    fatti = []
    C._scarica_blocchi(compiti, lambda k, r: fatti.append(k), 4, stampa=False)
    assert sorted(fatti) == ["a", "b", "c", "d"]
    assert all(not {"a", "b"} <= s for s in per_coppia)             # a e b condividono un chunk: mai insieme
    assert massimo[0] >= 2                                           # gli altri sono in parallelo


def test_scheduler_compatibile_con_coppie_e_riprova_tenendo_le_risorse(monkeypatch):
    monkeypatch.setattr(C, "_sleep", lambda s: None)
    fatti = []
    C._scarica_blocchi([("x", lambda: 1), ("y", lambda: 2)], lambda k, r: fatti.append((k, r)), 2, stampa=False)       # vecchio formato a coppie
    assert sorted(fatti) == [("x", 1), ("y", 2)]
    eventi, lock, prima = [], threading.Lock(), [True]

    def a():
        with lock:
            eventi.append("a+")
        time.sleep(0.05)
        with lock:
            eventi.append("a-")
        if prima[0]:
            prima[0] = False
            raise OSError("rete")
        return "ok"

    def b():
        with lock:
            eventi.append("b+")
        with lock:
            eventi.append("b-")
        return "ok"
    r = frozenset({("v", 0)})
    C._scarica_blocchi([("a", a, r), ("b", b, r)], lambda k, x: None, 2, stampa=False)
    assert eventi.index("b+") > max(i for i, e in enumerate(eventi) if e == "a-")      # b parte solo dopo l'ultimo tentativo di a
    assert eventi.count("a+") == 2


# ------------------------------------------------------------------------------------------------ valori identici
def regione_gdf():
    return B._regione(N, 4)


def test_carica_anno_tutti_i_modi_stessi_valori(radice, monkeypatch):
    ds = locale(radice)
    sub, _ = E.select_region(ds[B.VARS + ["lsm", "orog"]], regione_gdf())
    ref = sub[B.VARS].sel(time=slice("1990-01-01", "1991-12-31")).load()
    chiamate = []
    import dask
    orig = dask.compute
    monkeypatch.setattr(dask, "compute", lambda *a, **k: (chiamate.append(k.get("num_workers")), orig(*a, **k))[1])
    auto = E.carica_anno(sub, B.VARS, "1990-01-01", "1991-12-31", ds=ds)
    assert len(chiamate) == 1 and chiamate[0] >= 1                              # un solo calcolo per tutte le variabili
    for w in (1, 2):
        altro = E.carica_anno(sub, B.VARS, "1990-01-01", "1991-12-31", ds=ds, workers=w)
        for v in B.VARS:
            assert np.array_equal(altro[v].values, ref[v].values), (w, v)
    for v in B.VARS:
        assert np.array_equal(auto[v].values, ref[v].values) and auto[v].dims == ref[v].dims and auto[v].dtype == ref[v].dtype
        assert (auto[v].time.values == ref[v].time.values).all() and (auto[v].latitude.values == ref[v].latitude.values).all()
    assert list(auto.data_vars) == B.VARS


def test_carica_anno_dati_in_memoria_invariato():
    t = pd.date_range("1990-01-01", "1990-12-31 23:00", freq="h")
    ds = xr.Dataset(dict(t2m=(("time", "latitude", "longitude"), np.random.default_rng(0).random((t.size, 2, 2)))), coords=dict(time=t, latitude=[0, 1], longitude=[0, 1]))
    assert E.carica_anno(ds, ["t2m"], "1990-01-01", "1990-12-31").identical(ds[["t2m"]].load())


def test_estrazione_automatica_uguale_a_un_anno_per_richiesta_e_meno_richieste(radice, tmp_path, cfg):
    srv, stat, base = B.avvia_server(str(radice), 0.0, 1000.0)
    try:
        url = f"{base}/d.zarr"
        ris = {}
        for nome, dopo in (("prima", False), ("dopo", True)):
            cart = tmp_path / nome
            cart.mkdir()
            ris[nome] = B.esegui(url, stat, str(cart), ANNI, N, 4, dopo)
        (mp, vp), (md, vd) = ris["prima"], ris["dopo"]
        assert B.confronta(vp, vd) and len(vp) >= ANNI * 5 // 5          # stessi file annuali, stessi valori
        assert md["richieste_chunk"] < mp["richieste_chunk"]
        assert md["richieste_chunk"] <= 5 * 2 * 4 + 2 * 4 + 4           # chunk unici delle 5 variabili + statici + coordinate
        assert mp["richieste_chunk"] >= 2 * 5 * 4                        # almeno una per anno, variabile e chunk in spazio
    finally:
        srv.shutdown()
        srv.server_close()
    assert L.configurazione()["cache"] is False                         # il banco ripristina la configurazione


def test_estrazione_blocco_esplicito_invariato(radice, tmp_path):
    ds = locale(radice)
    C.apply()
    try:
        r1, m1, _ = E.extract("historical", regione_gdf(), variables=B.VARS, start="1990-01-01", end="1993-12-31", mode="timeseries", cache_dir=str(tmp_path / "c1"), ds=ds, stampa=False, blocco_anni=1)
        r2, m2, _ = E.extract("historical", regione_gdf(), variables=B.VARS, start="1990-01-01", end="1993-12-31", mode="timeseries", cache_dir=str(tmp_path / "c2"), ds=ds, stampa=False)
    finally:
        C.restore()
    for v in B.VARS:
        assert np.array_equal(r1[v].values, r2[v].values)
    assert (m1.values == m2.values).all()


def test_tetto_blocco_riduce_con_poca_ram(radice, monkeypatch):
    import edh_memoria as MEM
    ds = locale(radice)
    sub, _ = E.select_region(ds[B.VARS], regione_gdf())
    assert C._tetto_blocco(sub, B.VARS) == 5
    monkeypatch.setattr(MEM, "ram_disponibile_mb", lambda: 1.0)
    assert C._tetto_blocco(sub, B.VARS) == 1


# ------------------------------------------------------------------------------------------------ configurazione e notebook
def test_parametri_sezione_2_validazione_e_applicazione(cfg):
    import edh_config as CFG
    ns = {}
    CFG.completa(ns)
    assert ns["CACHE_CHUNK_EDH"] is True and ns["CACHE_CHUNK_MAX_GB"] == 20 and ns["LETTURA_THREAD_IO"] == 8
    assert not [x for x in CFG.controlla(ns, "2") if "CHUNK" in x or "THREAD" in x]
    for k, v in (("CACHE_CHUNK_EDH", "si"), ("CACHE_CHUNK_MAX_GB", 0), ("LETTURA_THREAD_IO", 17), ("LETTURA_THREAD_IO", 0), ("LETTURA_THREAD_IO", 2.5)):
        assert [x for x in CFG.controlla(dict(ns, **{k: v}), "2") if x.startswith(k)], (k, v)
    ns.update(CACHE_CHUNK_EDH=False, CACHE_CHUNK_MAX_GB=5, LETTURA_THREAD_IO=4)
    CFG.deriva(ns, "2")
    c = L.configurazione()
    assert c["cache"] is False and c["max_gb"] == 5.0 and c["io_threads"] == 4
    ns.update(CACHE_CHUNK_EDH=True)
    CFG.deriva(ns, "2")
    assert L.configurazione()["cache"] is True


def test_notebook_cella_6_0_ha_la_diagnostica_dei_chunk():
    import json
    nb = json.loads((_QUI / "pipeline_unica_edh.ipynb").read_text(encoding="utf-8"))
    c = {x["id"]: "".join(x["source"]) for x in nb["cells"]}
    t = c["c60diag01"]
    assert "DIAGNOSTICA_CHUNK_EDH = False  #@param {type:\"boolean\"}" in t and "LET.diagnostica_notebook(zones, HIST_WINDOW, FUT_WINDOW, PAD_CELLS, with_radiation=WITH_RADIATION)" in t
    assert "test_lettura.py" in "".join(c["c27a88c15"])
    assert "CACHE_CHUNK_EDH" in c["cav002000"] and "LETTURA_THREAD_IO" in c["cav002000"]
