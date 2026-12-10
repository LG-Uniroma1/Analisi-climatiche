# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Valori di riferimento calcolati a mano per HDD_eurostat, CDD_eurostat e prcptot_etccdi (edh_climate), confrontati con HDD, CDD e prcptot del progetto.

Definizioni (fonti ufficiali, lette il 07/12/2026):
- Eurostat, metadati nrg_chdd (https://ec.europa.eu/eurostat/cache/metadata/en/nrg_chdd_esms.htm): HDD = somma di (18 - Tm) se Tm <= 15 degC, altrimenti 0;
  CDD = somma di (Tm - 21) se Tm >= 24 degC, altrimenti 0. Esempi Eurostat: Tm 12 -> HDD 6; Tm 16 -> HDD 0; Tm 26 -> CDD 5; Tm 22 -> CDD 0.
- ETCCDI (https://etccdi.pacificclimate.org/list_27_indices.shtml): PRCPTOT = totale annuo della precipitazione nei giorni umidi (RR >= 1 mm).
Serie sintetiche piccole, risultati attesi scritti per esteso; nessun dato EDH reale.
"""
import numpy as np
import pandas as pd
import pytest
import xarray as xr

import edh_climate as E


def _daily(values, start="2001-01-01"):
    return xr.DataArray(np.asarray(values, dtype=float), dims="time", coords={"time": pd.date_range(start, periods=len(values), freq="D")})


def _raw_hourly(tm_days, rr_days=None, year=2001):
    """Grezzo orario su 1 cella: temperatura costante nel giorno (Tm,d), pioggia del giorno tutta nella prima ora (kg m-2 s-1)."""
    n = len(tm_days)
    t = pd.date_range(f"{year}-01-01", periods=24 * n, freq="h")
    t2m = np.repeat(np.asarray(tm_days, dtype=float), 24) + 273.15
    ds = {"t2m": t2m, "d2m": t2m - 5.0, "u10": np.full(24 * n, 2.0), "v10": np.zeros(24 * n)}
    if rr_days is not None:
        pr = np.zeros(24 * n)
        pr[::24] = np.asarray(rr_days, dtype=float) / 3600.0
        ds["avg_tprate"] = pr
    return xr.Dataset({k: (("time", "latitude", "longitude"), v.reshape(-1, 1, 1)) for k, v in ds.items()},
                      coords={"time": t, "latitude": [41.9], "longitude": [12.5]})


# Tm,d          10  15  15.5 16  17  18  20  21  23.9 24  26  30
# HDD_eurostat   8   3   0   0   0   0   0   0   0    0   0   0   -> 11
# HDD (18, tutti) 8  3   2.5 2   1   0   0   0   0    0   0   0   -> 16.5
# CDD_eurostat   0   0   0   0   0   0   0   0   0    3   5   9   -> 17
# CDD (24, tutti) 0  0   0   0   0   0   0   0   0    0   2   6   -> 8
TM = [10, 15, 15.5, 16, 17, 18, 20, 21, 23.9, 24, 26, 30]
# RR,d           0  0.5  0.99  1.0  2.5  20  0.2
# prcptot (tutti)                               -> 25.19
# prcptot_etccdi (solo RR >= 1 mm): 1 + 2.5 + 20 -> 23.5
RR = [0, 0.5, 0.99, 1.0, 2.5, 20, 0.2]


def test_costanti_ufficiali():
    assert E.EUROSTAT_DD == dict(hdd_base=18.0, hdd_tm_max=15.0, cdd_base=21.0, cdd_tm_min=24.0)
    assert E.ETCCDI_WET_DAY == 1.0
    assert E.THR["hdd_base"] == 18.0 and E.THR["cdd_base"] == 24.0, "le basi del progetto restano invariate"


def test_esempi_eurostat():
    assert float(E.hdd_eurostat(_daily([12]))) == 6.0
    assert float(E.hdd_eurostat(_daily([16]))) == 0.0
    assert float(E.cdd_eurostat(_daily([26]))) == 5.0
    assert float(E.cdd_eurostat(_daily([22]))) == 0.0


def test_soglie_incluse_e_salto_eurostat():
    # Tm = 15 conta (<=) e vale 3, non 0: la funzione ha un salto tra 15 e 15,01; idem per Tm = 24 (vale 3)
    assert float(E.hdd_eurostat(_daily([15.0]))) == 3.0 and float(E.hdd_eurostat(_daily([15.01]))) == 0.0
    assert float(E.cdd_eurostat(_daily([24.0]))) == 3.0 and float(E.cdd_eurostat(_daily([23.99]))) == 0.0


def test_serie_giornaliera_valori_a_mano():
    tm = _daily(TM)
    assert float(E.hdd_eurostat(tm)) == pytest.approx(11.0)
    assert float(E.cdd_eurostat(tm)) == pytest.approx(17.0)
    rr = _daily(RR)
    assert float(E.prcptot_etccdi(rr)) == pytest.approx(23.5)
    assert float(E.prcptot_etccdi(_daily([0.999, 0.0]))) == 0.0 and float(E.prcptot_etccdi(_daily([1.0]))) == 1.0


def test_valori_mancanti_ignorati():
    assert float(E.hdd_eurostat(_daily([np.nan, 12.0]))) == 6.0
    assert float(E.cdd_eurostat(_daily([np.nan, 26.0]))) == 5.0
    assert float(E.prcptot_etccdi(_daily([np.nan, 0.5, 3.0]))) == 3.0


def test_indicators_year_nuovi_e_vecchi_indicatori():
    ind = E.indicators_year(_raw_hourly(TM, RR + [0.0] * (len(TM) - len(RR))))
    v = lambda k: float(ind[k].values.squeeze())
    assert v("HDD_eurostat") == pytest.approx(11.0, abs=1e-6)
    assert v("CDD_eurostat") == pytest.approx(17.0, abs=1e-6)
    assert v("HDD") == pytest.approx(16.5, abs=1e-6), "HDD del progetto invariato"
    assert v("CDD") == pytest.approx(8.0, abs=1e-6), "CDD del progetto invariato"
    assert v("prcptot") == pytest.approx(25.19, abs=1e-6), "prcptot del progetto invariato (tutti i giorni)"
    assert v("prcptot_etccdi") == pytest.approx(23.5, abs=1e-6)
    assert v("wet_days") == 3


def test_media_giornaliera_su_24_ore():
    # 23 ore a 13 degC e 1 ora a 37 degC: media delle 24 ore = 14 -> HDD_eurostat = 4, CDD_eurostat = 0.
    # Con (Tmax + Tmin)/2 = 25 sarebbe HDD_eurostat = 0 e CDD_eurostat = 4: il progetto usa la media oraria.
    raw = _raw_hourly([13.0])
    raw["t2m"][23, 0, 0] = 37.0 + 273.15
    ind = E.indicators_year(raw)
    assert float(ind["HDD_eurostat"].values.squeeze()) == pytest.approx(4.0, abs=1e-6)
    assert float(ind["CDD_eurostat"].values.squeeze()) == pytest.approx(0.0, abs=1e-6)


def test_senza_precipitazione_nessun_prcptot_etccdi():
    ind = E.indicators_year(_raw_hourly([10.0, 12.0]))
    assert "prcptot_etccdi" not in ind and "prcptot" not in ind
    assert float(ind["HDD_eurostat"].values.squeeze()) == pytest.approx(14.0, abs=1e-6)


def test_nomi_unita_e_descrizioni_dei_nuovi_indicatori():
    import edh_excel as X
    import edh_labels as LB
    import edh_report as R
    import edh_report_layout as RL
    import edh_report_vars as V
    for k, unit in (("HDD_eurostat", "degC giorno"), ("CDD_eurostat", "degC giorno"), ("prcptot_etccdi", "mm")):
        assert X.indicator_unit(k) == unit
        assert LB.indicator_label(k) != k and R.label(k) != k and k in V.DESCR and k in RL.IND_ORDER
    assert "15 °C" in LB.indicator_label("HDD_eurostat") and "24 °C" in LB.indicator_label("CDD_eurostat") and "1 mm" in LB.indicator_label("prcptot_etccdi")
    assert "prcptot_etccdi" in V.RAIN
    assert LB.indicator_label("HDD") == "Gradi-giorno di riscaldamento (base 18 °C)" and LB.indicator_label("prcptot") == "Precipitazione totale annua"
    ind = list(RL.IND_ORDER)
    assert ind.index("CDD") < ind.index("HDD_eurostat") < ind.index("CDD_eurostat") < ind.index("rh_mean")
    assert ind.index("prcptot") < ind.index("prcptot_etccdi") < ind.index("rx1day")


def test_nomi_in_chiaro_non_spezzano_le_chiavi_nuove():
    import edh_plain as PL
    assert PL.plain("HDD_eurostat").startswith("Gradi-giorno di riscaldamento, definizione Eurostat")
    assert PL.plain("prcptot_etccdi").startswith("Precipitazione annua nei giorni piovosi")
    assert "ETCCDI" in PL.ALLOWED


def test_report_dichiara_le_due_definizioni_e_l_ondata_di_calore():
    import edh_report_methods as M
    import edh_report_sections as S
    txt = " ".join(S.assumptions("indicatori", {}))
    assert "HDD Eurostat" in txt and "≤ 15 °C" in txt and "CDD Eurostat" in txt and "≥ 24 °C" in txt and "18 °C" in txt and "21 °C" in txt
    assert "ETCCDI PRCPTOT" in txt and "prcptot_etccdi" not in txt and "almeno 1 mm" in txt      # nome leggibile: l'identificativo tecnico sta solo nelle note di metodo and "tutti i giorni" in txt
    assert "Tmax > 35 °C" in txt and "Lancet" in txt and "EHF" in txt and "WSDI" in txt
    g = {x["name"]: x for x in M.GROUPS}
    assert {"HDD_eurostat", "CDD_eurostat"} <= g["Gradi-giorno"]["exact"] and "eurostat_dd" in g["Gradi-giorno"]["refs"]
    assert "prcptot_etccdi" in g["Precipitazione"]["exact"]
    assert "nrg_chdd_esms" in M.REFS["eurostat_dd"]


def test_offset_della_radiazione_nel_report_coerente_con_il_codice():
    import edh_radiation as RAD
    import edh_report_methods as M
    import edh_report_sections as S
    assert RAD.OFFSET_CLIMATE_DT == 30 and RAD.OFFSET_ERA5 == -30
    txt = " ".join(S.assumptions("composti", {}))
    assert "+30 min" in txt and "−30 min assunto" not in txt
    sol = next(g for g in M.GROUPS if g["name"].startswith("Geometria solare"))
    testo = " ".join(sol["formulas"] + sol["limits"])
    assert "+30 min" in testo and "offset_min = −30 min)" not in testo
