# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Cache per unione di file e scarico delle sole celle mancanti (16/12/2026): dati sintetici, nessuna rete."""
import numpy as np
import pytest
import xarray as xr

import edh_cache as C
import edh_cache_indice as IX
import edh_climate as E
from test_cache_indice import VARS, Rete, area, ext, mk, riferimento


class ReteLarga(Rete):
    """Come Rete, ma ricorda anche la forma (lat, lon) del pezzo letto."""

    def __init__(self, monkeypatch, **k):
        super().__init__(monkeypatch, **k)
        self.forme = []

    def __call__(self, sub, v, ys, ye, **k):
        self.forme.append((int(sub.sizes["latitude"]), int(sub.sizes["longitude"]), tuple(v)))
        return super().__call__(sub, v, ys, ye, **k)

    def reset(self):
        super().reset()
        self.forme.clear()


@pytest.fixture
def amb(monkeypatch, tmp_path):
    C.apply()
    C.reset_stats()
    monkeypatch.setattr(C, "_sleep", lambda s: None)
    monkeypatch.setattr(C, "RISCARICA", False)
    IX._INDICI.clear()
    yield ReteLarga(monkeypatch), tmp_path / "cache"
    C.restore()
    IX._INDICI.clear()


def _uguale_al_diretto(ds, g, r, m, variabili=VARS, start="1990-01-01", end="1994-12-31"):
    ref, mref = riferimento(ds, g, variabili, start, end)
    assert r.sizes["latitude"] == ref.sizes["latitude"] and r.sizes["longitude"] == ref.sizes["longitude"]
    assert np.array_equal(r.latitude.values, ref.latitude.values) and np.array_equal(r.longitude.values, ref.longitude.values)
    for v in variabili:
        assert r[v].dtype == ref[v].dtype
        assert np.array_equal(r[v].values, ref[v].values), v
    assert np.array_equal(r.lsm.values, ref.lsm.values)
    assert (m.values == mref.values).all()


def test_bordo_ovest_spostato_scarica_solo_una_colonna(amb):
    """Caso reale (Parco della Maiella): il bordo ovest si sposta di poco e passa un confine della griglia: serve una colonna in piu, non tutta l'area."""
    rete, cache = amb
    ds = mk()
    prima, dopo = area(10.18, 40.15, 10.35, 40.35), area(10.17, 40.15, 10.35, 40.35)
    ext(cache, ds, g=prima)
    rete.reset()
    r, m, _ = ext(cache, ds, g=dopo)
    assert rete.anni == [1990, 1991, 1992, 1993, 1994]
    assert {f[1] for f in rete.forme} == {1}                          # una sola colonna di longitudine per ogni anno
    assert all(f[0] >= 5 for f in rete.forme)
    _uguale_al_diretto(ds, dopo, r, m)
    rete.reset()
    r2, m2, _ = ext(cache, ds, g=dopo)                                  # la seconda volta: zero download
    assert rete.chiamate == []
    _uguale_al_diretto(ds, dopo, r2, m2)
    rete.reset()
    ext(cache, ds, g=prima)                                             # e la richiesta di prima resta in cache
    assert rete.chiamate == []


def test_stato_finale_stessi_valori_del_download_intero(amb, tmp_path):
    rete, cache = amb
    ds = mk()
    g1, g2 = area(10.18, 40.15, 10.35, 40.35), area(10.10, 40.10, 10.45, 40.45)
    ext(cache, ds, g=g1)
    a, ma, _ = ext(cache, ds, g=g2)                                      # parziale: unione di file
    C.restore()
    IX._INDICI.clear()
    C.apply()
    b, mb, _ = ext(tmp_path / "cache2", ds, g=g2)                       # intero, cache nuova
    for v in VARS:
        assert np.array_equal(a[v].values, b[v].values)
    assert (ma.values == mb.values).all()
    _uguale_al_diretto(ds, g2, a, ma)


def test_unione_di_piu_file_zero_download(amb):
    rete, cache = amb
    ds = mk()
    ext(cache, ds, g=area(10.10, 40.10, 10.25, 40.45))
    ext(cache, ds, g=area(10.22, 40.10, 10.45, 40.45))
    rete.reset()
    g = area(10.15, 40.15, 10.40, 40.40)                                # sta nell'unione dei due file, in nessuno da solo
    r, m, _ = ext(cache, ds, g=g)
    assert rete.chiamate == []
    _uguale_al_diretto(ds, g, r, m)
    p = C.piano("historical", g, VARS, "1990-01-01", "1994-12-31", "timeseries", str(cache))
    assert p["anni_da_scaricare"] == 0 and p["usa_unione"]


def test_variabile_nuova_scarica_intera_le_altre_solo_il_mancante(amb):
    rete, cache = amb
    ds = mk(vars_=tuple(VARS + ["ssrd"]))
    ext(cache, ds, g=area(10.18, 40.15, 10.35, 40.35))
    rete.reset()
    g = area(10.17, 40.15, 10.35, 40.35)
    r, m, _ = ext(cache, ds, g=g, variables=VARS + ["ssrd"])
    for forma in rete.forme:
        if forma[2] == ("ssrd",):
            assert forma[1] > 1                                        # variabile mai scaricata: intera area
        else:
            assert forma[1] == 1                                       # le altre: solo la colonna
    _uguale_al_diretto(ds, g, r, m, VARS + ["ssrd"])


def test_nessuna_cella_in_comune_scarica_tutto_come_prima(amb):
    rete, cache = amb
    ds = mk(n=24)
    ext(cache, ds, g=area(10.15, 40.15, 10.25, 40.25))
    rete.reset()
    g = area(10.70, 40.70, 10.85, 40.85)
    r, m, _ = ext(cache, ds, g=g)
    sub, _ = E.select_region(ds[VARS], g)
    assert {(f[0], f[1]) for f in rete.forme} == {(sub.sizes["latitude"], sub.sizes["longitude"])}
    _uguale_al_diretto(ds, g, r, m)


def test_pezzi_molti_diventano_il_rettangolo_che_li_contiene():
    ix = IX.IndiceCache.__new__(IX.IndiceCache)
    rif = dict(lat_min=40.0, lon_min=10.0, passo_lat=0.044, passo_lon=0.044)

    def voce(k0, k1, m0, m1):
        return dict(rif, lat_min=40 + 0.044 * k0, lat_max=40 + 0.044 * k1, lon_min=10 + 0.044 * m0, lon_max=10 + 0.044 * m1)
    iv = (40.0, 40.0 + 0.044 * 6, 10.0, 10.0 + 0.044 * 6)
    m = ix.mancanti_area([voce(2, 3, 2, 3)], iv, rif=rif)
    assert m["richieste"] == 49 and m["mancanti"] == 45 and m["sovrapposte"] == 4
    assert sum((r[1] - r[0] + 1) * (r[3] - r[2] + 1) for r in m["rettangoli"]) == 45
    tutto = ix.mancanti_area([voce(0, 6, 0, 6)], iv, rif=rif)
    assert tutto["mancanti"] == 0 and tutto["rettangoli"] == []
    nulla = ix.mancanti_area([], iv, rif=rif)
    assert nulla["mancanti"] == 49


def test_intervallo_reale_prende_esattamente_le_celle_del_rettangolo():
    ix = IX.IndiceCache.__new__(IX.IndiceCache)
    rif = dict(lat_min=40.0, lon_min=10.0, passo_lat=0.044, passo_lon=0.044)
    lat = 40 + 0.044 * np.arange(14)
    a, b, _, _ = ix.intervallo_reale(rif, (3, 6, 0, 1))
    assert list(np.nonzero((lat >= a) & (lat <= b))[0]) == [3, 4, 5, 6]


def _motivi(p):
    return " | ".join(f for _, f in C.motivi_raggruppati(p))


def test_motivi_nel_log_e_nel_piano(amb, capsys):
    rete, cache = amb
    ds = mk()
    ext(cache, ds, g=area(10.18, 40.15, 10.35, 40.35))
    g = area(10.10, 40.10, 10.45, 40.45)
    p = C.piano("historical", g, VARS, "1990-01-01", "1994-12-31", "timeseries", str(cache))
    assert "area non coperta" in _motivi(p) and "richiesta lat" in _motivi(p) and "file lat" in _motivi(p) and "solo quelle" in _motivi(p)
    p = C.piano("SSP3-7.0", g, VARS, "2030-01-01", "2034-12-31", "timeseries", str(cache))
    assert "nessun file per l'esperimento SSP3-7.0" in _motivi(p)
    p = C.piano("historical", area(10.18, 40.15, 10.35, 40.35), VARS + ["ssrd"], "1990-01-01", "1994-12-31", "timeseries", str(cache))
    assert "variabili mancanti: ssrd" in _motivi(p)
    p = C.piano("historical", area(10.18, 40.15, 10.35, 40.35), VARS, "1980-01-01", "1984-12-31", "timeseries", str(cache))
    assert "nessun file per il periodo" in _motivi(p)
    p = C.piano("historical", area(10.18, 40.15, 10.35, 40.35), VARS, "1990-01-01", "1994-12-31", "standard", str(cache))
    assert "nessun file per l'esperimento historical con griglia standard" in _motivi(p)
    p = C.piano("historical", area(10.18, 40.15, 10.35, 40.35), VARS, "1990-01-01", "1994-12-31", "timeseries", str(cache), riscarica=True)
    assert "RISCARICA" in _motivi(p)
    capsys.readouterr()
    E.extract("historical", g, variables=VARS, start="1990-01-01", end="1994-12-31", mode="timeseries", cache_dir=str(cache), ds=ds)
    out = capsys.readouterr().out
    assert "da cache: 0 anni, da scaricare: 5 anni" in out and "motivo (1990-1994): area non coperta" in out and "solo le celle mancanti" in out


def test_periodo_fuori_dalla_cache_e_riscarica_forzata(amb):
    rete, cache = amb
    ds = mk(1990, 1996)
    ext(cache, ds, g=area())
    rete.reset()
    ext(cache, ds, g=area(), start="1993-01-01", end="1996-12-31")
    assert rete.anni == [1995, 1996]                                  # gli anni 1993-1994 restano in cache
    rete.reset()
    C.RISCARICA = True
    try:
        ext(cache, ds, g=area())
    finally:
        C.RISCARICA = False
    assert rete.anni == [1990, 1991, 1992, 1993, 1994]


def test_file_in_quarantena_non_e_usato_e_il_motivo_e_nel_log(amb):
    rete, cache = amb
    ds = mk()
    ext(cache, ds)
    f = sorted((cache / "anni" / "historical_fine").glob("1992_*.nc"))[0]
    f.write_bytes(f.read_bytes()[: f.stat().st_size // 2])
    rete.reset()
    ext(cache, ds)
    assert rete.anni == [1992]


def test_statiche_con_unione_di_file(amb):
    rete, cache = amb
    ds = mk()
    ext(cache, ds, g=area(10.10, 40.10, 10.25, 40.45))
    ext(cache, ds, g=area(10.22, 40.10, 10.45, 40.45))
    rete.reset()
    g = area(10.15, 40.15, 10.40, 40.40)
    r, m, _ = ext(cache, ds, g=g, land_only=True)
    assert rete.chiamate == []                                         # gli anni non si scaricano
    assert "lsm" in r and "orog" in r
    _uguale_al_diretto(ds, g, r, m)
    ix = IX.indice(str(cache), sincronizza=False)
    assert ix.statico("historical", "fine", g.total_bounds) is not None


def test_lazy_con_unione_ha_gli_stessi_valori(amb):
    rete, cache = amb
    ds = mk()
    ext(cache, ds, g=area(10.10, 40.10, 10.25, 40.45))
    ext(cache, ds, g=area(10.22, 40.10, 10.45, 40.45))
    g = area(10.15, 40.15, 10.40, 40.40)
    raw, m, _ = ext(cache, ds, g=g, lazy=True)
    pieno, m2, _ = ext(cache, ds, g=g)
    a = raw.anno(1991)
    assert np.array_equal(a["t2m"].values, pieno.sel(time=slice("1991-01-01", "1991-12-31"))["t2m"].values)


def test_diagnostica_stampa_riepilogo_e_confronto(amb, capsys, tmp_path):
    rete, cache = amb
    ds = mk(1990, 1991)
    ext(cache, ds, g=area(10.18, 40.15, 10.35, 40.35), start="1990-01-01", end="1991-12-31")
    capsys.readouterr()
    rete.reset()
    d = C.diagnostica(area(10.17, 40.15, 10.35, 40.35), cache_dir=str(cache), hist_window=(1990, 1991), fut_window=(2030, 2031), pad_cells=0)
    out = capsys.readouterr().out
    assert "Cache:" in out and "historical|fine" in out and "richiesta lat" in out and "file in cache: lat" in out
    assert "motivo" in out and "nessun file per l'esperimento SSP3-7.0" in out and "standard" in out
    assert set(d) == {"riepilogo", "blocchi", "motivi", "testo"}
    b = d["blocchi"]
    h = b[(b.esperimento == "historical") & (b.griglia == "fine")].iloc[0]
    assert h["anni"] == 2 and h["parziali"] == 2 and h["in_cache"] == 0
    assert C.diagnostica(area(), cache_dir=str(tmp_path / "vuota"), stampa=False)["testo"].startswith("Cache:")
    assert rete.chiamate == []                                         # nessun download dalla diagnostica


def test_caso_maiella_bordo_ovest_spostato_di_0_006_gradi(amb):
    """Riproduce il caso dell'utente: stessa area con il bordo ovest 13.86478 -> 13.85863; un confine della griglia a 0.044 e in mezzo."""
    rete, cache = amb
    ds = mk(n=4)
    n_lat, n_lon = 14, 20
    t = ds.time
    lat = 41.95 + 0.044 * np.arange(n_lat)
    lon = 13.5097 + 0.044 * np.arange(n_lon)
    rng = np.random.default_rng(3)
    ds = xr.Dataset(coords=dict(time=t, latitude=lat, longitude=lon))
    for v in VARS:
        ds[v] = (("time", "latitude", "longitude"), rng.random((t.size, n_lat, n_lon), dtype="float32"))
    ds["lsm"] = (("latitude", "longitude"), np.ones((n_lat, n_lon), dtype="float32"))
    ds["orog"] = (("latitude", "longitude"), np.full((n_lat, n_lon), 900, dtype="float32"))
    prima = area(13.86478, 42.07307, 14.13309, 42.32509)
    dopo = area(13.85863, 42.07307, 14.13309, 42.32509)
    sp, _ = E.select_region(ds[VARS], prima)
    sd, _ = E.select_region(ds[VARS], dopo)
    assert sd.sizes["longitude"] == sp.sizes["longitude"] + 1 and sd.sizes["latitude"] == sp.sizes["latitude"]    # serve una sola colonna in piu
    ext(cache, ds, g=prima)
    rete.reset()
    r, m, _ = ext(cache, ds, g=dopo)
    assert {f[1] for f in rete.forme} == {1} and {f[0] for f in rete.forme} == {sd.sizes["latitude"]}
    _uguale_al_diretto(ds, dopo, r, m)
    p = C.piano("historical", dopo, VARS, "1990-01-01", "1994-12-31", "timeseries", str(cache))
    assert p["anni_da_scaricare"] == 0
