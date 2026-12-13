# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Test di edh_fwi: valori di riferimento pubblicati (tabella 7 di Wang, Anderson e Suddaby 2015, NOR-X-424, da Van Wagner e Pickett 1985),
confronto con xclim, funzioni passo, mezzogiorno locale e indici annuali. Dati sintetici, nessuna rete."""
import numpy as np
import pandas as pd
import pytest
import xarray as xr

import edh_fwi as F

# (mese, giorno, T, UR, vento km/h, pioggia mm, FFMC, DMC, DC, ISI, BUI, FWI): 49 giorni dal 13 aprile al 31 maggio, valori iniziali FFMC 85, DMC 6, DC 15
TABELLA_7 = [
    (4, 13, 17.0, 42.0, 25.0, 0.0, 87.7, 8.5, 19.0, 10.9, 8.5, 10.1),
    (4, 14, 20.0, 21.0, 25.0, 2.4, 86.2, 10.4, 23.6, 8.8, 10.4, 9.3),
    (4, 15, 8.5, 40.0, 17.0, 0.0, 87.0, 11.8, 26.1, 6.5, 11.7, 7.6),
    (4, 16, 6.5, 25.0, 6.0, 0.0, 88.8, 13.2, 28.2, 4.9, 13.1, 6.2),
    (4, 17, 13.0, 34.0, 24.0, 0.0, 89.1, 15.4, 31.5, 12.6, 15.3, 14.8),
    (4, 18, 6.0, 40.0, 22.0, 0.4, 88.7, 16.5, 33.5, 10.7, 16.4, 13.5),
    (4, 19, 5.5, 52.0, 6.0, 0.0, 87.4, 17.2, 35.4, 4.0, 17.1, 5.9),
    (4, 20, 8.5, 46.0, 16.0, 0.0, 87.4, 18.5, 37.9, 6.6, 18.4, 9.7),
    (4, 21, 9.5, 54.0, 20.0, 0.0, 86.8, 19.7, 40.6, 7.4, 19.6, 11.0),
    (4, 22, 7.0, 93.0, 14.0, 9.0, 29.9, 10.1, 29.5, 0.0, 10.9, 0.0),
    (4, 23, 6.5, 71.0, 17.0, 1.0, 49.4, 10.7, 31.6, 0.4, 11.6, 0.2),
    (4, 24, 6.0, 59.0, 17.0, 0.0, 67.3, 11.4, 33.7, 1.3, 12.3, 0.9),
    (4, 25, 13.0, 52.0, 4.0, 0.0, 77.8, 13.0, 37.0, 1.1, 13.9, 0.8),
    (4, 26, 15.5, 40.0, 11.0, 0.0, 85.5, 15.4, 40.7, 3.9, 15.9, 5.5),
    (4, 27, 23.0, 25.0, 9.0, 0.0, 91.5, 19.8, 45.8, 8.4, 19.8, 12.2),
    (4, 28, 19.0, 46.0, 16.0, 0.0, 89.9, 22.5, 50.2, 9.5, 22.4, 14.3),
    (4, 29, 18.0, 41.0, 20.0, 0.0, 90.0, 25.2, 54.4, 11.7, 25.1, 17.7),
    (4, 30, 14.5, 51.0, 16.0, 0.0, 88.4, 27.0, 57.9, 7.7, 27.0, 13.3),
    (5, 1, 14.5, 69.0, 11.0, 0.0, 85.7, 28.3, 63.0, 4.0, 28.2, 8.0),
    (5, 2, 15.5, 42.0, 8.0, 0.0, 87.4, 30.8, 68.2, 4.4, 30.8, 9.1),
    (5, 3, 21.0, 37.0, 8.0, 0.0, 89.4, 34.5, 74.3, 5.9, 34.4, 12.3),
    (5, 4, 23.0, 32.0, 16.0, 0.0, 91.0, 38.8, 80.9, 11.1, 38.7, 21.0),
    (5, 5, 23.0, 32.0, 14.0, 0.0, 91.2, 43.1, 87.4, 10.3, 43.0, 21.1),
    (5, 6, 27.0, 33.0, 12.0, 0.0, 91.7, 48.1, 94.7, 9.9, 47.9, 21.7),
    (5, 7, 28.0, 17.0, 27.0, 0.0, 95.2, 54.5, 102.1, 34.5, 54.3, 52.6),
    (5, 8, 23.5, 54.0, 20.0, 0.0, 89.7, 57.4, 108.8, 11.3, 57.2, 25.9),
    (5, 9, 16.0, 50.0, 22.0, 12.2, 62.2, 29.9, 91.8, 1.4, 33.0, 3.0),
    (5, 10, 11.5, 58.0, 20.0, 0.0, 76.7, 31.3, 96.3, 2.3, 34.5, 5.4),
    (5, 11, 16.0, 54.0, 16.0, 0.0, 83.5, 33.4, 101.6, 3.8, 36.7, 8.9),
    (5, 12, 21.5, 37.0, 9.0, 0.0, 88.7, 37.1, 107.8, 5.6, 39.9, 12.8),
    (5, 13, 14.0, 61.0, 22.0, 0.2, 86.7, 38.7, 112.8, 8.1, 41.6, 17.3),
    (5, 14, 15.0, 30.0, 27.0, 0.0, 89.6, 41.7, 117.9, 15.9, 44.2, 28.8),
    (5, 15, 20.0, 23.0, 11.0, 0.0, 92.1, 45.9, 123.9, 10.1, 47.7, 21.9),
    (5, 16, 14.0, 95.0, 3.0, 16.4, 21.3, 20.1, 97.0, 0.0, 26.5, 0.0),
    (5, 17, 20.0, 53.0, 4.0, 2.8, 51.0, 18.3, 103.0, 0.2, 25.3, 0.2),
    (5, 18, 19.5, 30.0, 16.0, 0.0, 82.3, 22.1, 108.9, 3.3, 29.3, 6.8),
    (5, 19, 25.5, 51.0, 20.0, 6.0, 75.4, 16.4, 106.4, 2.1, 23.7, 3.8),
    (5, 20, 10.0, 38.0, 24.0, 0.0, 84.3, 18.2, 110.6, 6.4, 25.8, 11.3),
    (5, 21, 19.0, 27.0, 16.0, 0.0, 90.3, 22.1, 116.4, 10.0, 29.9, 17.2),
    (5, 22, 26.0, 46.0, 11.0, 4.2, 77.6, 18.7, 117.7, 1.6, 26.8, 2.9),
    (5, 23, 30.0, 38.0, 22.0, 0.0, 90.2, 23.8, 125.5, 13.4, 32.3, 22.0),
    (5, 24, 25.5, 67.0, 19.0, 12.6, 65.3, 13.1, 108.5, 1.4, 20.2, 1.9),
    (5, 25, 12.0, 53.0, 28.0, 11.8, 55.4, 7.7, 91.6, 1.2, 12.8, 0.8),
    (5, 26, 21.0, 38.0, 8.0, 0.0, 80.8, 11.3, 97.8, 1.9, 17.6, 2.6),
    (5, 27, 13.0, 70.0, 20.0, 3.8, 61.7, 8.4, 97.9, 1.2, 13.8, 0.9),
    (5, 28, 9.0, 78.0, 24.0, 1.4, 64.5, 9.0, 101.9, 1.7, 14.7, 2.0),
    (5, 29, 11.0, 54.0, 16.0, 0.0, 77.6, 10.5, 106.3, 2.0, 16.8, 2.8),
    (5, 30, 15.5, 39.0, 9.0, 0.0, 85.4, 13.1, 111.5, 3.5, 20.3, 5.8),
    (5, 31, 18.0, 36.0, 5.0, 0.0, 88.5, 16.3, 117.1, 4.4, 24.2, 7.9),
]
ATT = np.array(TABELLA_7, dtype=float)


def _serie_tabella():
    return F.serie_codici(ATT[:, 2], ATT[:, 3], ATT[:, 4], ATT[:, 5], ATT[:, 0].astype(int))


# ---------------------------------------------------------------- valori pubblicati
@pytest.mark.parametrize("k,col", [("FFMC", 6), ("DMC", 7), ("DC", 8), ("ISI", 9), ("BUI", 10), ("FWI", 11)])
def test_tabella_7_arrotondata_a_un_decimale(k, col):
    c = _serie_tabella()[k]
    assert np.array_equal(np.round(c, 1), ATT[:, col])


def test_primo_giorno_tabella_7():
    c = _serie_tabella()
    assert [round(float(c[k][0]), 1) for k in F.CODICI] == [87.7, 8.5, 19.0, 10.9, 8.5, 10.1]


def test_valori_iniziali_standard():
    assert (F.FFMC_INIZIALE, F.DMC_INIZIALE, F.DC_INIZIALE) == (85.0, 6.0, 15.0)


# ---------------------------------------------------------------- confronto con xclim
def test_differenziale_xclim_tabella_7():
    C = pytest.importorskip("xclim.compute")
    t = pd.date_range("2001-04-13", periods=len(ATT))

    def da(v, u, n):
        return xr.DataArray(v, dims="time", coords={"time": t}, attrs={"units": u}, name=n)
    r = C.cffwis_indices(tas=da(ATT[:, 2], "degC", "tas"), pr=da(ATT[:, 5], "mm/d", "pr"), sfcWind=da(ATT[:, 4], "km/h", "sfcWind"), hurs=da(ATT[:, 3], "%", "hurs"),
                         lat=xr.DataArray(46.0, attrs={"units": "degrees_north"}), season_method=None, overwintering=False, dry_start=None,
                         ffmc_start=85, dmc_start=6, dc_start=15)
    mio = _serie_tabella()
    for x, k in zip(r, ("DC", "DMC", "FFMC", "ISI", "BUI", "FWI")):    # ordine dei campi di xclim: DC, DMC, FFMC, ISI, BUI, FWI
        assert np.allclose(x.values, mio[k], atol=0.01, rtol=1e-3), k


# ---------------------------------------------------------------- funzioni passo
def test_ffmc_senza_pioggia_tende_all_equilibrio_e_resta_in_scala():
    f = 85.0
    for _ in range(200):
        f = float(F.ffmc(30.0, 20.0, 20.0, 0.0, f))
    assert 85 < f <= 101
    f2 = float(F.ffmc(10.0, 100.0, 0.0, 0.0, 60.0))
    assert 0 <= f2 <= 101


def test_ffmc_pioggia_abbassa_il_codice_e_oltre_250_e_limitata():
    assert float(F.ffmc(15.0, 60.0, 10.0, 10.0, 90.0)) < float(F.ffmc(15.0, 60.0, 10.0, 0.0, 90.0))
    assert float(F.ffmc(15.0, 60.0, 10.0, 0.4, 90.0)) == pytest.approx(float(F.ffmc(15.0, 60.0, 10.0, 0.0, 90.0)))   # sotto 0,5 mm la pioggia non conta
    assert float(F.ffmc(15.0, 100.0, 0.0, 500.0, 0.0)) <= 101.0


def test_dmc_pioggia_soglia_e_minimo():
    assert float(F.dmc(20.0, 40.0, 1.5, 30.0, 7)) > 30            # 1,5 mm: nessun effetto della pioggia
    assert float(F.dmc(20.0, 40.0, 20.0, 30.0, 7)) < 30
    assert float(F.dmc(-10.0, 100.0, 50.0, 1.5, 1)) == 1.0          # minimo 1 come nel codice di riferimento
    assert float(F.dmc(-5.0, 50.0, 0.0, 10.0, 1)) == 10.0          # sotto -1,1 gradi la temperatura non asciuga


def test_dc_pioggia_soglia_e_stagionalita():
    assert float(F.dc(20.0, 2.8, 100.0, 7)) > 100
    assert float(F.dc(20.0, 30.0, 100.0, 7)) < 100
    assert float(F.dc(20.0, 5000.0, 100.0, 7)) >= 0.0               # pioggia enorme: DC non negativo
    assert float(F.dc(-10.0, 0.0, 100.0, 1)) == 100.0               # inverno freddo: nessuna evapotraspirazione
    assert float(F.dc(25.0, 0.0, 100.0, 7)) > float(F.dc(25.0, 0.0, 100.0, 4))


def test_isi_bui_fwi_valori_noti_e_limiti():
    assert float(F.isi(87.7, 25.0)) == pytest.approx(10.9, abs=0.05)
    assert float(F.bui(0.0, 0.0)) == 0.0
    assert float(F.bui(8.5, 19.0)) == pytest.approx(8.5, abs=0.1)     # DMC e DC della tabella sono arrotondati
    assert float(F.fwi(0.0, 50.0)) == 0.0
    # continuita a BUI = 80 tra le due forme di B
    a, b = float(F.fwi(10.0, 80.0)), float(F.fwi(10.0, 80.0001))
    assert abs(a - b) < 0.05
    # continuita a B = 1 tra le due forme di S
    assert float(F.fwi(1.0, 0.0)) < 1.0 and float(F.fwi(10.0, 100.0)) > 10


def test_passi_vettoriali_uguali_agli_scalari():
    rng = np.random.default_rng(3)
    T, H, W, P = rng.uniform(-5, 35, (4, 6)), rng.uniform(10, 100, (4, 6)), rng.uniform(0, 40, (4, 6)), rng.choice([0, 0, 0, 3, 12], (4, 6)).astype(float)
    ff = F.ffmc(T, H, W, P, np.full((4, 6), 85.0))
    for i in range(4):
        for j in range(6):
            assert float(ff[i, j]) == pytest.approx(float(F.ffmc(T[i, j], H[i, j], W[i, j], P[i, j], 85.0)))


def test_serie_codici_su_griglia_e_nan_si_propaga():
    T = np.tile(ATT[:, 2][:, None, None], (1, 2, 3))
    H = np.tile(ATT[:, 3][:, None, None], (1, 2, 3))
    W = np.tile(ATT[:, 4][:, None, None], (1, 2, 3))
    P = np.tile(ATT[:, 5][:, None, None], (1, 2, 3))
    T[5, 0, 0] = np.nan
    c = F.serie_codici(T, H, W, P, ATT[:, 0].astype(int))
    ref = _serie_tabella()
    assert c["FWI"].shape == (49, 2, 3)
    assert np.allclose(c["FWI"][:, 1, 2], ref["FWI"])
    assert np.isnan(c["FWI"][5:, 0, 0]).all() and not np.isnan(c["FWI"][:5, 0, 0]).any()
    assert not np.isnan(c["FWI"][:, 0, 1]).any()
    with pytest.raises(ValueError):
        F.serie_codici(T, H, W, P, [4, 5])


def test_umidita_oltre_100_e_riportata_a_100():
    a = F.serie_codici([20.0, 20.0], [105.0, 105.0], [10.0, 10.0], [0.0, 0.0], [7, 7])
    b = F.serie_codici([20.0, 20.0], [100.0, 100.0], [10.0, 10.0], [0.0, 0.0], [7, 7])
    assert np.allclose(a["FWI"], b["FWI"])


# ---------------------------------------------------------------- mezzogiorno locale
@pytest.mark.parametrize("lon,ora", [(0.0, 12), (12.5, 11), (7.0, 12), (18.5, 11), (-75.0, 17), (177.0, 0), (-179.0, 0), (15.0, 11)])
def test_ora_utc_mezzogiorno(lon, ora):
    assert int(F.ora_utc_mezzogiorno(lon)) == ora


def _orario(giorni=6, lon=12.5, lat=42.0, inizio="2020-06-01"):
    t = pd.date_range(inizio, periods=24 * giorni, freq="h")
    n = len(t)
    h = t.hour.values
    t2m = 288.15 + 10 * np.sin((h - 9) / 24 * 2 * np.pi)
    return xr.Dataset({"t2m_c": ("time", t2m - 273.15), "rh": ("time", 40 + h.astype(float)), "wind10": ("time", np.full(n, 5.0)),
                       "pr_mm_h": ("time", np.where(np.arange(n) == 30, 12.0, 0.0))},
                      coords={"time": t, "longitude": lon, "latitude": lat})


def test_valori_mezzogiorno_ora_e_unita():
    mz = F.valori_mezzogiorno(_orario(lon=12.5))
    assert list(mz["time"].dt.strftime("%Y-%m-%d").values)[0] == "2020-06-01"
    assert np.allclose(mz["H"].values, 40 + 11)        # 11 UTC
    assert np.allclose(mz["W"].values, 5.0 * 3.6)
    assert np.allclose(mz["T"].values, 10 * np.sin((11 - 9) / 24 * 2 * np.pi) + 15.0 - 0.0, atol=1e-9)
    mz2 = F.valori_mezzogiorno(_orario(lon=-75.0))
    assert np.allclose(mz2["H"].values, 40 + 17)


def test_valori_mezzogiorno_pioggia_24_ore_che_terminano_a_mezzogiorno():
    d = _orario()
    mz = F.valori_mezzogiorno(d)
    # il picco e all'indice 30 = 2 giugno ore 06; la finestra delle 24 h che termina il 2 giugno alle 11 UTC (dal 1 alle 12) lo contiene,
    # quella che termina il 3 giugno alle 11 UTC (dal 2 alle 12) no
    p = mz["P"].values
    assert np.isnan(p[0])                              # meno di 24 valori prima del primo mezzogiorno
    assert p[1] == pytest.approx(12.0) and p[2] == 0.0 and p[3] == 0.0


def test_valori_mezzogiorno_errori():
    d = _orario()
    with pytest.raises(KeyError):
        F.valori_mezzogiorno(d.drop_vars("rh"))
    irr = d.isel(time=[0, 1, 2, 5, 6, 7])
    with pytest.raises(ValueError):
        F.valori_mezzogiorno(irr)
    with pytest.raises(ValueError):
        F.valori_mezzogiorno(d.drop_vars("longitude"))
    assert F.valori_mezzogiorno(d.drop_vars("longitude"), lon=12.5)["H"].size == 6


def test_valori_mezzogiorno_griglia_con_ora_per_cella():
    base = _orario().drop_vars("longitude")
    d = xr.concat([base.assign_coords(longitude=0.0), base.assign_coords(longitude=12.5)], dim="longitude")
    mz = F.valori_mezzogiorno(d)
    assert np.allclose(mz["H"].isel(longitude=0).values, 40 + 12) and np.allclose(mz["H"].isel(longitude=1).values, 40 + 11)


# ---------------------------------------------------------------- indici annuali
def _mz_anno(anno=2021, lat=2, lon=2, tabella=True):
    t = pd.date_range(f"{anno}-01-01", f"{anno}-12-31")
    n = len(t)
    doy = t.day_of_year.values.astype(float)
    T = 12 + 12 * np.sin((doy - 100) / 365 * 2 * np.pi)
    H = np.full(n, 45.0)
    W = np.full(n, 12.0)
    P = np.where(doy % 9 == 0, 8.0, 0.0)
    mk = lambda x: xr.DataArray(np.broadcast_to(x[:, None, None], (n, lat, lon)).copy(), dims=("time", "latitude", "longitude"), coords={"time": t, "latitude": [41.0, 42.0][:lat], "longitude": [12.0, 13.0][:lon]})
    return xr.Dataset({"T": mk(T), "H": mk(H), "W": mk(W), "P": mk(P)})


def test_indici_annuali_solo_stagione_e_coerenti_con_la_serie():
    mz = _mz_anno()
    out = F.indici_annuali_anno(mz)
    assert out["FWI_max"].dims == ("year", "latitude", "longitude") and list(out["year"].values) == [2021]
    sel = mz.sel(time=slice("2021-03-01", "2021-10-31"))
    ref = F.serie_codici(sel["T"].values, sel["H"].values, sel["W"].values, sel["P"].values, sel["time"].dt.month.values)
    for c in F.CODICI:
        assert float(out[f"{c}_max"][0, 0, 0]) == pytest.approx(float(ref[c][:, 0, 0].max()))
    assert float(out["FWI_giorni_alto"][0, 0, 0]) == float((ref["FWI"][:, 0, 0] >= 21.3).sum())
    assert float(out["FWI_giorni_molto_alto"][0, 0, 0]) == float((ref["FWI"][:, 0, 0] >= 38.0).sum())
    assert float(out["FWI_giorni_molto_alto"][0, 0, 0]) <= float(out["FWI_giorni_alto"][0, 0, 0])


def test_indici_annuali_stagione_diversa_cambia_il_risultato():
    mz = _mz_anno()
    a = F.indici_annuali_anno(mz, inizio=(3, 1), fine=(10, 31))
    b = F.indici_annuali_anno(mz, inizio=(6, 1), fine=(8, 31))
    assert float(b["DC_max"][0, 0, 0]) != float(a["DC_max"][0, 0, 0])
    assert float(b["FWI_giorni_alto"][0, 0, 0]) <= float(a["FWI_giorni_alto"][0, 0, 0])   # la stagione corta e contenuta in quella lunga


def test_indici_annuali_un_giorno_mancante_nella_stagione_da_nan_solo_in_quella_cella():
    mz = _mz_anno()
    T = mz["T"].copy()
    T.loc[dict(time="2021-07-10", latitude=41.0, longitude=12.0)] = np.nan
    T.loc[dict(time="2021-12-10", latitude=42.0, longitude=13.0)] = np.nan       # fuori stagione: ininfluente
    out = F.indici_annuali_anno(mz.assign(T=T))
    assert np.isnan(out["FWI_max"].sel(latitude=41.0, longitude=12.0).values).all()
    assert not np.isnan(out["FWI_max"].sel(latitude=42.0, longitude=13.0).values).any()
    assert not np.isnan(out["FWI_giorni_alto"].sel(latitude=41.0, longitude=13.0).values).any()


def test_indici_annuali_senza_giorni_in_stagione():
    mz = _mz_anno().sel(time=slice("2021-11-01", "2021-12-31"))
    with pytest.raises(ValueError):
        F.indici_annuali_anno(mz)


def _raw_orario(anni=(2020, 2021), lon=12.5, lat=42.0):
    t = pd.date_range(f"{anni[0]}-01-01", f"{anni[-1]}-12-31 23:00", freq="h")
    n = len(t)
    doy = t.day_of_year.values + t.hour.values / 24
    t2m = 288.0 + 10 * np.sin((doy - 100) / 365 * 2 * np.pi) + 4 * np.sin((t.hour.values - 9) / 24 * 2 * np.pi)
    d2m = t2m - 8.0
    u10 = np.full(n, 3.0)
    v10 = np.full(n, 4.0)
    rate = np.where((np.arange(n) % 200) == 0, 5.0 / 3600, 0.0)
    return xr.Dataset({"t2m": ("time", t2m), "d2m": ("time", d2m), "u10": ("time", u10), "v10": ("time", v10), "avg_tprate": ("time", rate)},
                      coords={"time": t, "longitude": lon, "latitude": lat})


def test_indici_fwi_da_raw_due_anni():
    raw = _raw_orario()
    out = F.indici_fwi_da_raw(raw)
    assert list(out["year"].values) == [2020, 2021]
    assert set(out.data_vars) == set(F.INDICI)
    assert out["FWI_max"].attrs["units"] == "" and out["FWI_giorni_alto"].attrs["units"] == "giorni/anno"
    assert "long_name" in out["DC_max"].attrs and out.attrs["fwi_valori_iniziali"].startswith("FFMC 85")
    import edh_climate as E
    mz = F.valori_mezzogiorno(E.derive(raw.sel(time=slice("2021-01-01", "2021-12-31"))))
    ref = F.indici_annuali_anno(mz, 2021)
    for v in F.INDICI:
        assert float(out[v].sel(year=2021)) == pytest.approx(float(ref[v].sel(year=2021)))
    assert np.isfinite(out["FWI_max"].values).all() and (out["FWI_max"].values > 0).all()


def test_indici_fwi_da_raw_primo_anno_senza_gennaio_non_serve():
    # l'anno 2020 parte dal 1 gennaio: la pioggia delle 24 h del 1 gennaio manca, ma la stagione inizia il 1 marzo: nessun NaN
    out = F.indici_fwi_da_raw(_raw_orario(anni=(2020, 2020)))
    assert np.isfinite(out["FWI_max"].values).all()


def test_etichette_complete():
    for d in (F.ETICHETTE, F.NOMI_BREVI, F.UNITA, F.DESCRIZIONI):
        assert set(d) == set(F.INDICI)


def test_indici_nuovi_da_clim_aggiunge_il_fwi_con_attributi_e_senza_alterare_clim():
    import edh_indici_nuovi as N
    clim = {"raw_h": _raw_orario((2001, 2002)), "raw_f": _raw_orario((2030, 2031))}
    r = N.indici_nuovi_da_clim(clim, base=(2001, 2002), famiglie=("etccdi", "fwi"))
    for chiave, anni in (("ind_h", [2001, 2002]), ("ind_f", [2030, 2031])):
        ind = r[chiave]
        assert list(ind["year"].values) == anni and set(F.INDICI) <= set(ind.data_vars)
        assert ind["FWI_max"].attrs["tipo_indice"] == "estremo" and ind["FWI_giorni_alto"].attrs["tipo_indice"] == "conteggio" and ind["FWI_max"].attrs["versione_definizione"] == "1"
        assert ind.attrs["fwi_valori_iniziali"].startswith("FFMC 85") and np.isfinite(ind["FWI_max"].values).all()
    solo = N.indici_nuovi_da_clim(clim, base=(2001, 2002), famiglie=("etccdi",))
    assert "FWI_max" not in solo["ind_h"].data_vars and "TX90p" in solo["ind_h"].data_vars
    assert set(clim) == {"raw_h", "raw_f"}
