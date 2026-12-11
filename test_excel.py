# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
import numpy as np, pandas as pd, xarray as xr, geopandas as gpd
from shapely.geometry import box
import pytest
import edh_climate as E
import edh_excel as X


def _raw(years, offset):
    t = pd.date_range(f"{years[0]}-01-01", f"{years[-1]}-12-31 23:00", freq="h")
    lat = np.array([41.80, 41.85, 41.90]); lon = np.array([12.40, 12.45, 12.50])
    n = (len(t), 3, 3)
    rng = np.random.default_rng(1 + int(offset))
    t2m = 293.15 + offset + 8 * np.sin(2 * np.pi * np.arange(len(t)) / 24)[:, None, None] + rng.normal(0, 0.3, n)
    mk = lambda a: (("time", "latitude", "longitude"), a.astype("float32"))
    return xr.Dataset({"t2m": mk(t2m), "d2m": mk(t2m - 6), "u10": mk(np.full(n, 2.0)), "v10": mk(np.full(n, 1.0)),
                       "avg_tprate": mk(np.full(n, 1e-5))}, coords={"time": t, "latitude": lat, "longitude": lon})


@pytest.fixture(scope="module")
def out():
    rh, rf = _raw((2013, 2014), 0.0), _raw((2030, 2031), 2.0)
    zones = gpd.GeoDataFrame({"zone_id": ["Z1", "Z2"], "densita_ab_km2": [2500.0, 6000.0]},
                             geometry=[box(12.40, 41.80, 12.45, 41.85), box(12.45, 41.85, 12.50, 41.90)], crs=4326)
    return {"zones": zones, "risk": None,
            "climate": {"raw_h": rh, "raw_f": rf, "ind_h": E.compute_indicators(rh), "ind_f": E.compute_indicators(rf),
                        "mask": None, "windows": ((2013, 2014), (2030, 2031))}}


def test_statistiche_indicatori_corrette(out):
    c = out["climate"]
    lg = X.indicators_long(c["ind_h"], (2013, 2014), "storico", out["zones"], None)
    st = X.indicator_stats(lg)
    r = st[(st.tipo == "area") & (st.indicatore == "tmean")].iloc[0]
    am = E.area_mean(c["ind_h"]["tmean"], None).values
    assert r["n"] == 2
    assert r["minimo"] == pytest.approx(am.min()) and r["massimo"] == pytest.approx(am.max())
    assert r["media"] == pytest.approx(am.mean()) and r["mediana"] == pytest.approx(np.median(am))
    assert set(st[st.tipo == "zona"].unita_spaziale) == {"Z1", "Z2"}
    assert r["unita"] == "degC"


def test_statistiche_orarie(out):
    ser = X._hourly_series(out["climate"]["raw_h"], None, ("t2m_c",))
    st = X.hourly_stats(ser, "storico")
    tot = st[(st.suddivisione == "periodo")].iloc[0]
    assert tot["n_ore"] == len(ser) and tot["minimo"] <= tot["mediana"] <= tot["massimo"]
    assert len(st[st.suddivisione == "mese"]) == 12 and len(st[st.suddivisione == "stagione"]) == 4


def test_tmin_tmax_giornaliere(out):
    ser = X._hourly_series(out["climate"]["raw_h"], None, ("t2m_c",))
    t = X.tmin_tmax_stats(ser, "storico").iloc[0]
    assert t["n_giorni"] == 730
    assert t["tmin_assoluta_oraria"] <= t["tmin_giorn_media"] <= t["tmax_giorn_media"] <= t["tmax_assoluta_oraria"]
    assert t["tmin_giorn_minimo"] <= t["tmin_giorn_mediana"] <= t["tmin_giorn_massimo"]
    assert t["tmax_giorn_minimo"] <= t["tmax_giorn_mediana"] <= t["tmax_giorn_massimo"]
    assert t["tmin_assoluta_oraria"] == pytest.approx(ser["t2m_c"].min())


def test_nessuna_percentuale_per_gradi_celsius(out):
    c = out["climate"]
    st = X.indicator_stats(pd.concat([X.indicators_long(c["ind_h"], (2013, 2014), "h", out["zones"], None),
                                      X.indicators_long(c["ind_f"], (2030, 2031), "f", out["zones"], None)]))
    d = X.delta_table(st, "h", "f")
    gradi = d[d["unita"].isin(["degC", "%"])]
    assert len(gradi) > 0 and gradi["delta_media_pct"].isna().all()
    giorni = d[(d["unita"] == "giorni/anno") & (d["media_storico"].abs() > 1e-12)]
    assert len(giorni) > 0 and giorni["delta_media_pct"].notna().all()


def test_export_excel_fogli_e_delta(out, tmp_path):
    p = X.export_excel(out, tmp_path / "dati.xlsx", nomi_leggibili=False)   # identificativi tecnici (il caso predefinito e in test_etichette_indicatori.py)
    x = pd.read_excel(p, sheet_name=None)
    assert {"LEGGIMI", "Zone", "Stat_indicatori", "Delta_indicatori", "Indicatori_annuali", "Stat_orarie", "Stat_Tmin_Tmax",
            "Serie_orarie_storico", "Serie_orarie_futuro"} <= set(x)
    d = x["Delta_indicatori"]
    r = d[(d.tipo == "area") & (d.indicatore == "tmean")].iloc[0]
    assert r["delta_media"] == pytest.approx(r["media_futuro"] - r["media_storico"]) and r["delta_media"] > 1.0
    assert r["delta_media_pct"] == "—"      # gradi Celsius: percentuale non applicabile, testo e non cella vuota
    num = d["delta_media_pct"][d["delta_media_pct"].map(lambda v: not isinstance(v, str))]
    assert num.notna().all()                 # nessuna cella vuota: o un numero o un testo (n.d. / —)
    assert len(x["Serie_orarie_storico"]) == 17520
    assert list(x["Serie_orarie_storico"].columns) == ["time_utc", "t2m_c", "rh", "wind10", "pr_mm_h"]
    assert len(x["Stat_Tmin_Tmax"]) == 2


def test_celle_orarie_solo_se_nel_limite(out, tmp_path):
    p = X.export_excel(out, tmp_path / "c.xlsx", include_cells=True)
    assert "Celle_orarie_storico" in pd.read_excel(p, sheet_name=None)
