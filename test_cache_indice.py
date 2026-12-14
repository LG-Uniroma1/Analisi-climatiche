# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Test della cache per anno indipendente da finestra e area (Blocco 2, requisito 'evita di riscaricare').
Dati sintetici con valori noti; i 'download' sono contati sostituendo edh_climate.carica_anno."""
import threading
import warnings

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import shapely.geometry as sg
import xarray as xr

import edh_cache as C
import edh_cache_indice as IX
import edh_climate as E

warnings.simplefilter("ignore")
VARS = ["t2m", "d2m", "u10", "v10", "avg_tprate"]


def mk(y0=1990, y1=1994, n=14, vars_=tuple(VARS), seed=0, statici=True):
    t = pd.date_range(f"{y0}-01-01", f"{y1}-12-31 23:00", freq="h")
    lat = 40 + 0.044 * np.arange(n)
    lon = 10 + 0.044 * np.arange(n)
    rng = np.random.default_rng(seed)
    ds = xr.Dataset(coords=dict(time=t, latitude=lat, longitude=lon))
    for v in vars_:
        ds[v] = (("time", "latitude", "longitude"), rng.random((t.size, n, n), dtype="float32") + (280 if v == "t2m" else 0))
    if statici:
        ds["lsm"] = (("latitude", "longitude"), np.ones((n, n), dtype="float32"))
        ds["orog"] = (("latitude", "longitude"), np.full((n, n), 50, dtype="float32"))
    return ds


def area(x0=10.15, y0=40.15, x1=10.35, y1=40.35):
    return gpd.GeoDataFrame(geometry=[sg.box(x0, y0, x1, y1)], crs=4326)


class Rete:
    """Contatore dei 'download': ogni chiamata a carica_anno e una lettura di rete."""

    def __init__(self, monkeypatch, errori=None, latenza=0.0):
        self.chiamate = []
        self.errori = list(errori or [])
        self.latenza = latenza
        self.lock = threading.Lock()
        self.orig = E.carica_anno
        monkeypatch.setattr(E, "carica_anno", self)

    def __call__(self, sub, v, ys, ye, **k):
        import time as _t
        with self.lock:
            self.chiamate.append((tuple(v), ys, ye))
            err = self.errori.pop(0) if self.errori else None
        if self.latenza:
            _t.sleep(self.latenza)
        if err:
            raise err
        return self.orig(sub, v, ys, ye, **k)

    @property
    def anni(self):
        return sorted({int(c[1][:4]) for c in self.chiamate})

    def reset(self):
        self.chiamate.clear()


@pytest.fixture
def amb(monkeypatch, tmp_path):
    C.apply()
    C.reset_stats()
    monkeypatch.setattr(C, "_sleep", lambda s: None)
    monkeypatch.setattr(C, "RISCARICA", False)
    IX._INDICI.clear() if hasattr(IX, "_INDICI") else None
    yield Rete(monkeypatch), tmp_path / "cache"
    C.restore()


def ext(cache, ds, g=None, start="1990-01-01", end="1994-12-31", variables=None, **k):
    return E.extract("historical", g if g is not None else area(), variables=variables or VARS, start=start, end=end,
                     mode="timeseries", cache_dir=str(cache), ds=ds, stampa=False, **k)


def riferimento(ds, g, variables, start, end):
    sub, mask = E.select_region(ds[variables + ["lsm", "orog"]], g)
    return sub.sel(time=slice(start, end)), mask


def test_stessa_richiesta_due_volte_zero_download(amb):
    rete, cache = amb
    ds = mk()
    r1, m1, _ = ext(cache, ds)
    assert rete.anni == [1990, 1991, 1992, 1993, 1994]
    rete.reset()
    r2, m2, _ = ext(cache, ds)
    assert rete.chiamate == []
    assert r1.identical(r2) and (m1 == m2).all()


def test_risultato_uguale_alla_lettura_diretta(amb):
    rete, cache = amb
    ds = mk()
    r, m, _ = ext(cache, ds)
    ref, mref = riferimento(ds, area(), VARS, "1990-01-01", "1994-12-31")
    for v in VARS + ["lsm", "orog"]:
        assert np.array_equal(r[v].values, ref[v].values), v
    assert (m.values == mref.values).all()


def test_finestra_allungata_scarica_solo_anni_nuovi(amb):
    rete, cache = amb
    ds = mk(1990, 1998)
    ext(cache, ds, end="1994-12-31")
    rete.reset()
    r, _, _ = ext(cache, ds, end="1998-12-31")
    assert rete.anni == [1995, 1996, 1997, 1998]
    ref, _ = riferimento(ds, area(), VARS, "1990-01-01", "1998-12-31")
    assert np.array_equal(r.t2m.values, ref.t2m.values)
    rete.reset()
    ext(cache, ds, start="1992-01-01", end="1996-12-31")                  # finestra interna: nulla
    assert rete.chiamate == []


def test_area_ridotta_zero_download_e_ritaglio_corretto(amb):
    rete, cache = amb
    ds = mk()
    ext(cache, ds, g=area(10.10, 40.10, 10.45, 40.45))
    rete.reset()
    piccola = area(10.20, 40.20, 10.30, 40.30)
    r, m, _ = ext(cache, ds, g=piccola)
    assert rete.chiamate == []
    ref, mref = riferimento(ds, piccola, VARS, "1990-01-01", "1994-12-31")
    assert r.sizes["latitude"] == ref.sizes["latitude"] and r.sizes["longitude"] == ref.sizes["longitude"]
    assert np.array_equal(r.t2m.values, ref.t2m.values)
    assert np.array_equal(r.lsm.values, ref.lsm.values)
    assert (m.values == mref.values).all()


def test_area_maggiore_scarica_poi_la_piccola_non_scarica(amb):
    rete, cache = amb
    ds = mk()
    ext(cache, ds, g=area(10.20, 40.20, 10.30, 40.30))
    rete.reset()
    ext(cache, ds, g=area(10.10, 40.10, 10.45, 40.45))
    assert rete.anni == [1990, 1991, 1992, 1993, 1994]
    rete.reset()
    ext(cache, ds, g=area(10.20, 40.20, 10.30, 40.30))
    assert rete.chiamate == []


def test_variabile_aggiunta_scarica_solo_quella(amb):
    rete, cache = amb
    ds = mk(vars_=tuple(VARS + ["ssrd"]))
    ext(cache, ds)
    rete.reset()
    r, _, _ = ext(cache, ds, variables=VARS + ["ssrd"])
    assert {c[0] for c in rete.chiamate} == {("ssrd",)}
    assert rete.anni == [1990, 1991, 1992, 1993, 1994]
    ref, _ = riferimento(ds, area(), VARS + ["ssrd"], "1990-01-01", "1994-12-31")
    assert np.array_equal(r.ssrd.values, ref.ssrd.values) and np.array_equal(r.t2m.values, ref.t2m.values)
    rete.reset()
    ext(cache, ds, variables=VARS)                                          # sottoinsieme: nulla
    assert rete.chiamate == []


def test_ordine_delle_variabili_non_scarica(amb):
    rete, cache = amb
    ds = mk()
    ext(cache, ds)
    rete.reset()
    r, _, _ = ext(cache, ds, variables=list(reversed(VARS)))
    assert rete.chiamate == []
    assert set(VARS) <= set(r.data_vars)


def test_ds_callable_non_viene_aperto_se_tutto_in_cache(amb):
    rete, cache = amb
    ds = mk()
    ext(cache, ds)
    rete.reset()
    aperto = []
    r, _, _ = ext(cache, lambda: aperto.append(1) or ds)
    assert aperto == [] and rete.chiamate == []
    assert r.sizes["time"] == 43824


def test_cache_corrotta_rigenera_solo_quel_file(amb):
    rete, cache = amb
    ds = mk()
    ext(cache, ds)
    f = sorted((cache / "anni" / "historical_fine").glob("1992_*.nc"))[0]
    f.write_bytes(f.read_bytes()[: f.stat().st_size // 2])
    rete.reset()
    r, _, _ = ext(cache, ds)
    assert rete.anni == [1992]
    q = list((cache / "_quarantena").glob("*"))
    assert len(q) >= 1 and any(x.name.startswith("1992_") for x in q)           # spostato, mai cancellato
    ref, _ = riferimento(ds, area(), VARS, "1990-01-01", "1994-12-31")
    assert np.array_equal(r.t2m.values, ref.t2m.values)
    assert C.stats()["file_quarantena"] == 1
    rete.reset()
    ext(cache, ds)
    assert rete.chiamate == []


def test_file_con_anno_sbagliato_o_variabile_mancante_va_in_quarantena(tmp_path):
    d = mk(1991, 1991)
    p = tmp_path / "x.nc"
    d.to_netcdf(p)
    assert IX.valida_file(p, 1991)[0]
    ok, motivo = IX.valida_file(p, 1992)
    assert not ok and motivo
    p2 = tmp_path / "vuoto.nc"
    p2.write_bytes(b"")
    assert not IX.valida_file(p2, 1991)[0]
    p3 = tmp_path / "rotto.nc"
    p3.write_bytes(b"non e un netcdf")
    assert not IX.valida_file(p3, 1991)[0]


def test_migrazione_cache_legacy_senza_download(amb, monkeypatch):
    """Cache scritta dal vecchio schema (chiave con bbox, finestra e variabili): viene indicizzata e riusata."""
    rete, cache = amb
    ds = mk()
    r_old, m_old, _ = C._extract_chiave("historical", area(), VARS, "1990-01-01", "1994-12-31", "timeseries", None, str(cache), ds, 3.0, False, False)
    leg = [p for p in cache.rglob("*.nc")]
    assert leg and all("anni" not in p.parts for p in leg)
    rete.reset()
    # area contenuta, finestra interna, ordine diverso: nessun download
    r, _, _ = ext(cache, ds, g=area(10.18, 40.18, 10.30, 40.30), start="1991-01-01", end="1993-12-31", variables=list(reversed(VARS)))
    assert rete.chiamate == []
    ref, _ = riferimento(ds, area(10.18, 40.18, 10.30, 40.30), VARS, "1991-01-01", "1993-12-31")
    assert np.array_equal(r.t2m.values, ref.t2m.values)
    assert not (cache / "anni").exists() or not list((cache / "anni").rglob("1991_*"))   # le vecchie sono indicizzate, non copiate
    ix = IX.indice(str(cache))
    assert len(ix.voci) >= 5


def test_esperimenti_e_griglie_non_si_mescolano(amb):
    rete, cache = amb
    ds = mk()
    ext(cache, ds)
    rete.reset()
    E.extract("SSP3-7.0", area(), variables=VARS, start="1990-01-01", end="1994-12-31", mode="timeseries", cache_dir=str(cache), ds=ds, stampa=False)
    assert rete.anni == [1990, 1991, 1992, 1993, 1994]


def test_riscarica_forza_il_download(amb):
    rete, cache = amb
    ds = mk()
    ext(cache, ds)
    rete.reset()
    ext(cache, ds, riscarica=True)
    assert rete.anni == [1990, 1991, 1992, 1993, 1994]


def test_messaggio_da_cache_e_da_scaricare(amb, capsys):
    rete, cache = amb
    ds = mk(1990, 1996)
    ext(cache, ds, end="1994-12-31")
    E.extract("historical", area(), variables=VARS, start="1990-01-01", end="1996-12-31", mode="timeseries", cache_dir=str(cache), ds=ds)
    out = capsys.readouterr().out
    assert "da cache: 0 anni, da scaricare: 0 anni" not in out
    assert "da cache: 5 anni, da scaricare: 2 anni" in out


def test_piano_non_scarica_nulla(amb):
    rete, cache = amb
    ds = mk(1990, 1996)
    ext(cache, ds, end="1994-12-31")
    p = C.piano("historical", area(), VARS, "1990-01-01", "1996-12-31", "timeseries", str(cache))
    assert (p["anni_cache"], p["anni_da_scaricare"], p["anni"]) == (5, 2, [1995, 1996])
    assert rete.anni == [1990, 1991, 1992, 1993, 1994]


def test_parallelo_determinista_e_un_solo_writer(amb, monkeypatch):
    rete, cache = amb
    ds = mk(1990, 1997)
    scrittori = set()
    orig = IX.scrivi_netcdf_atomico

    def spia(d, p, *a, **k):
        scrittori.add(threading.get_ident())
        return orig(d, p, *a, **k)
    monkeypatch.setattr(IX, "scrivi_netcdf_atomico", spia)
    rete.latenza = 0.05
    r1, _, _ = ext(cache, ds, end="1997-12-31", parallelo=1)
    rete2 = rete
    r4, _, _ = ext(cache.parent / "c4", ds, end="1997-12-31", parallelo=4)
    assert r1.identical(r4)
    assert scrittori == {threading.get_ident()}
    assert len(rete2.chiamate) == 16
    nomi = [p.name for p in (cache.parent / "c4").rglob("*.tmp*")]
    assert nomi == []                                                       # nessun temporaneo residuo


def test_parallelo_e_piu_veloce_con_latenza(amb):
    import time
    rete, cache = amb
    ds = mk(1990, 1997)
    rete.latenza = 0.4
    t0 = time.perf_counter()
    ext(cache, ds, end="1997-12-31", parallelo=1)
    t1 = time.perf_counter() - t0
    t0 = time.perf_counter()
    ext(cache.parent / "c4", ds, end="1997-12-31", parallelo=4)
    t4 = time.perf_counter() - t0
    assert t4 < t1 * 0.8, (t1, t4)


def test_retry_con_backoff_e_riduzione_concorrenza(amb, monkeypatch):
    rete, cache = amb
    attese = []
    monkeypatch.setattr(C, "_sleep", lambda s: attese.append(s))
    rete.errori = [OSError("rete"), OSError("rete")] + [None] * 100
    ds = mk(1990, 1991)
    r, _, _ = ext(cache, ds, end="1991-12-31", parallelo=3)
    assert C.stats()["ritentativi"] == 2
    assert len(attese) == 2 and attese[0] > 0 and all(a > 0 for a in attese)
    ref, _ = riferimento(ds, area(), VARS, "1990-01-01", "1991-12-31")
    assert np.array_equal(r.t2m.values, ref.t2m.values)


def test_errore_persistente_dopo_i_tentativi_e_memoryerror_non_riprovato(amb, monkeypatch):
    rete, cache = amb
    rete.errori = [OSError("giu")] * 50
    with pytest.raises(RuntimeError, match="fallita"):
        ext(cache, mk(1990, 1990), end="1990-12-31", parallelo=2)
    assert not list((cache / "anni").rglob("1990_*.nc")) if (cache / "anni").exists() else True
    rete.errori = [MemoryError("poca ram")]
    rete.reset()
    with pytest.raises(MemoryError):
        ext(cache.parent / "m", mk(1990, 1990), end="1990-12-31", parallelo=2)
    assert len(rete.chiamate) == 1


def test_manifest_corrotto_viene_ricostruito_senza_download(amb):
    rete, cache = amb
    ds = mk()
    ext(cache, ds)
    (cache / "indice_cache.json").write_text("{non json")
    IX._INDICI.clear() if hasattr(IX, "_INDICI") else None
    rete.reset()
    ext(cache, ds)
    assert rete.chiamate == []


def test_blocchi_di_anni_un_solo_download_per_blocco(amb):
    rete, cache = amb
    ds = mk(1990, 1995)
    r, _, _ = ext(cache, ds, end="1995-12-31", blocco_anni=3)
    assert len(rete.chiamate) == 2
    assert len(list((cache / "anni" / "historical_fine").glob("19*.nc"))) == 6


def test_lazy_restituisce_rawannuale_con_gli_stessi_valori(amb):
    rete, cache = amb
    ds = mk()
    r, m, _ = ext(cache, ds)
    L, m2, _ = ext(cache, ds, lazy=True)
    assert rete.anni == [1990, 1991, 1992, 1993, 1994]
    assert (m == m2).all()
    y = L.anno(1992) if hasattr(L, "anno") else None
    if y is not None:
        assert np.array_equal(y.t2m.values, r.t2m.sel(time=slice("1992-01-01", "1992-12-31")).values)


# ------------------------------------------------------------------ sotto-tempi in performance.json
def test_sotto_tempi_download_e_calcolo_nel_performance_json(amb, tmp_path):
    import json
    import time as _t

    import edh_cronometri as CR
    import edh_performance as P
    rete, cache = amb
    rete.latenza = 0.02
    rec = P.ExecutionRecorder(memoria=False)
    with rec.fase("estrazione"):
        ext(cache, mk(1990, 1991), end="1991-12-31")
        with CR.cronometro("tmr"):
            _t.sleep(0.01)
    d = rec.to_dict()
    st = d["fasi"][0]["sotto_tempi_s"]
    assert st["download"] >= 0.04 and st["tmr"] >= 0.01 and "lettura_cache" in st
    assert d["sotto_tempi_per_fase_s"]["estrazione"]["tmr"] == st["tmr"]
    p = rec.salva(tmp_path)
    assert json.loads(open(p).read())["fasi"][0]["sotto_tempi_s"]["download"] == st["download"]


def test_lettura_cache_non_include_il_download_e_download_parete_e_separato(amb):
    import time as _t

    import edh_cache as C
    import edh_performance as P
    rete, cache = amb
    rete.latenza = 0.05
    rec = P.ExecutionRecorder(memoria=False)
    t0 = _t.perf_counter()
    with rec.fase("primo"):
        ext(cache, mk(1990, 1991), end="1991-12-31")
    totale = _t.perf_counter() - t0
    st = rec.to_dict()["fasi"][0]["sotto_tempi_s"]
    assert st["download_parete"] >= 0.09 and st["download"] >= 0.09                      # due anni in rete con 0,05 s ciascuno
    assert st.get("lettura_cache", 0.0) < st["download_parete"]                           # prima la lettura includeva il download e lo uguagliava
    assert st.get("lettura_cache", 0.0) + st["download_parete"] <= totale + 0.01          # i due tempi sono disgiunti
    rec2 = P.ExecutionRecorder(memoria=False)
    with rec2.fase("secondo"):
        ext(cache, mk(1990, 1991), end="1991-12-31")                                     # tutto in cache: nessuna rete
    st2 = rec2.to_dict()["fasi"][0]["sotto_tempi_s"]
    assert "download" not in st2 and "download_parete" not in st2
    assert C.PARALLELO_DOWNLOAD == 4


def test_cronometrata_somma_le_chiamate():
    import edh_cronometri as CR
    CR.azzera()

    @CR.cronometrata("x")
    def f():
        return 3
    assert f() == 3 and f() == 3
    assert CR.totali()["x"] >= 0


# ------------------------------------------------------------------ griglia standard, cartelle std/era5rad, rapporto
def mk_std(y0=1990, y1=1993, n=10, vars_=("ssrd", "strd", "fdir")):
    t = pd.date_range(f"{y0}-01-01", f"{y1}-12-31 23:00", freq="h")
    lat = 39 + 0.35 * np.arange(n)
    lon = 9 + 0.35 * np.arange(n)
    rng = np.random.default_rng(5)
    ds = xr.Dataset(coords=dict(time=t, latitude=lat, longitude=lon))
    for v in vars_:
        ds[v] = (("time", "latitude", "longitude"), rng.random((t.size, n, n), dtype="float32"))
    ds["lsm"] = (("latitude", "longitude"), np.ones((n, n), dtype="float32"))
    ds["orog"] = (("latitude", "longitude"), np.full((n, n), 10, dtype="float32"))
    return ds


def test_griglia_standard_in_std_e_fine_nella_madre_hanno_indici_separati(amb):
    rete, cache = amb
    g = area(10.15, 40.15, 10.35, 40.35)
    std = mk_std()
    E.extract("historical", g, variables=["ssrd", "strd"], start="1990-01-01", end="1993-12-31", mode="standard", cache_dir=str(cache / "std"), ds=std, stampa=False)
    assert rete.anni == [1990, 1991, 1992, 1993]
    rete.reset()
    E.extract("historical", g, variables=["ssrd"], start="1991-01-01", end="1992-12-31", mode="standard", cache_dir=str(cache / "std"), ds=std, stampa=False)
    assert rete.chiamate == []
    ext(cache, mk())                                        # griglia fine: non trova nulla nella standard
    assert rete.anni == [1990, 1991, 1992, 1993, 1994]
    df = C.cache_indice_report(str(cache))
    assert set(df["griglia"]) == {"fine", "standard"} and df.attrs["quarantena"] == 0


def test_migrazione_cache_legacy_standard_in_std(amb):
    rete, cache = amb
    g = area(10.15, 40.15, 10.35, 40.35)
    std = mk_std()
    C._extract_chiave("historical", g, ["ssrd", "strd"], "1990-01-01", "1993-12-31", "standard", None, str(cache / "std"), std, 3.0, False, False)
    rete.reset()
    E.extract("historical", g, variables=["strd"], start="1990-01-01", end="1993-12-31", mode="standard", cache_dir=str(cache / "std"), ds=std, stampa=False)
    assert rete.chiamate == []


def test_legacy_stesso_dato_con_chiave_diversa_non_scarica(amb):
    """Stessi contenuti, chiave del vecchio schema diversa (area leggermente diversa): nessuna nuova estrazione."""
    rete, cache = amb
    ds = mk()
    C._extract_chiave("historical", area(10.10, 40.10, 10.40, 40.40), VARS, "1990-01-01", "1994-12-31", "timeseries", None, str(cache), ds, 3.0, False, False)
    rete.reset()
    ext(cache, ds, g=area(10.15, 40.15, 10.35, 40.35))
    ext(cache, ds, g=area(10.16, 40.16, 10.36, 40.36))
    ext(cache, ds, g=area(10.15, 40.15, 10.35, 40.35), variables=VARS[:3])
    assert rete.chiamate == []


def test_radiazione_standard_con_tutto_in_cache_non_apre_il_dataset(amb, monkeypatch):
    import edh_radiation as R
    rete, cache = amb
    g = area(10.15, 40.15, 10.35, 40.35)
    std = mk_std(vars_=tuple(R.STD_WANTED))
    R.extract_standard("historical", g, "1990-01-01", "1993-12-31", cache_dir=str(cache), ds=std)
    assert rete.anni == [1990, 1991, 1992, 1993]
    rete.reset()

    def _no(*a, **k):
        raise AssertionError("accesso alla rete con tutto in cache")
    monkeypatch.setattr(E, "open_edh", _no)
    raw, mask = R.extract_standard("historical", g, "1990-01-01", "1993-12-31", cache_dir=str(cache))
    assert rete.chiamate == [] and set(R.STD_WANTED) <= set(raw.data_vars)
    raw2, _ = R.extract_standard("historical", g, "1991-01-01", "1992-12-31", cache_dir=str(cache))      # finestra interna
    assert raw2.sizes["time"] == 17544
