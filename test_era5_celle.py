# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Confronto modello-ERA5 per celle (era5_compare.indicator_bias, indicator_bias_serie_area, confronto_celle) e sua dichiarazione nel rapporto di validazione.

Dati sintetici: modello a 0,044 gradi con quote da 200 a 2400 m (molte celle) contro una sola cella ERA5 di 0,25 gradi alla quota media. Nessun dato EDH reale."""
import json
import warnings

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import xarray as xr
from shapely.geometry import box

import edh_climate as E
import edh_raw as RAW
import edh_report_limiti as LIM
import edh_validazione as V
import era5_compare as EC

warnings.filterwarnings("ignore")
T = pd.date_range("2005-01-01", "2007-12-31 23:00", freq="h")
SOGLIE = ("summer_days", "hot_days", "tropical_nights", "frost_days")


def _raw(lat, lon, quota, seed):
    rng = np.random.default_rng(seed)
    n = len(T)
    d = np.arange(n) / 24
    base = 12 + 10 * np.sin(2 * np.pi * (d - 110) / 365.25) + 5 * np.sin(2 * np.pi * (np.arange(n) % 24 - 9) / 24)
    syn = np.repeat(np.random.default_rng(99).normal(0, 3, n // 24 + 1), 24)[:n]      # parte sinottica comune a tutte le celle
    t = np.empty((n, len(lat), len(lon)))
    for i in range(len(lat)):
        for j in range(len(lon)):
            t[:, i, j] = base + syn - 0.0065 * quota[i, j] + 3 + rng.normal(0, 0.3, n)
    k = t + 273.15
    dm = ("time", "latitude", "longitude")
    return xr.Dataset(dict(t2m=(dm, k), d2m=(dm, k - 4), u10=(dm, np.full(k.shape, 2.0)), v10=(dm, np.full(k.shape, 1.0)), avg_tprate=(dm, np.zeros(k.shape))),
                      coords=dict(time=T, latitude=lat, longitude=lon))


@pytest.fixture(scope="module")
def caso():
    latm, lonm = np.arange(42.03, 42.37, 0.044), np.arange(13.82, 14.18, 0.044)
    q = np.add.outer(np.linspace(200, 1800, len(latm)), np.linspace(0, 600, len(lonm)))
    gdf = gpd.GeoDataFrame({"n": ["b"]}, geometry=[box(13.82, 42.03, 14.18, 42.37)], crs=4326)
    rm, mm = E.select_region(_raw(latm, lonm, q, 1), gdf)
    ro, mo = E.select_region(_raw(np.arange(41.5, 43.0, 0.25), np.arange(13.25, 14.75, 0.25), np.full((6, 6), q.mean()), 2), gdf)
    return rm, mm, ro, mo


def test_numero_di_celle_registrato(caso):
    rm, mm, ro, mo = caso
    pc = EC.indicator_bias(rm, ro, mm, mo)
    assert pc.attrs["n_celle_modello"] == int(mm.sum()) > 4 and pc.attrs["n_celle_era5"] == int(mo.sum()) == 1
    assert (pc["n_celle_modello"] == int(mm.sum())).all() and (pc["n_celle_era5"] == 1).all()
    assert (pc["metodo"] == EC.METODO_CELLE).all()


def test_colonne_per_cella_e_gemella_serie_area(caso):
    rm, mm, ro, mo = caso
    pc, ps = EC.indicator_bias(rm, ro, mm, mo), EC.indicator_bias_serie_area(rm, ro, mm, mo)
    assert {"model_celle", "era5_celle", "bias_celle", "bias_pct_celle"} <= set(pc.columns) and "model" not in pc.columns
    assert {"model_serie", "era5_serie", "bias_serie", "bias_pct_serie"} <= set(ps.columns)
    assert list(pc["indicatore"]) == list(ps["indicatore"]) and (ps["metodo"] == EC.METODO_SERIE).all()
    assert ps.attrs["n_celle_modello"] == pc.attrs["n_celle_modello"] and ps.attrs["n_celle_era5"] == 1


def test_lineari_coincidono_e_soglie_non_lineari_divergono(caso):
    rm, mm, ro, mo = caso
    pc, ps = EC.indicator_bias(rm, ro, mm, mo).set_index("indicatore"), EC.indicator_bias_serie_area(rm, ro, mm, mo).set_index("indicatore")
    # grandezza lineare: stessi pesi, stessa maschera, stessa finestra -> stesso valore
    assert pc.loc["tmean", "model_celle"] == pytest.approx(ps.loc["tmean", "model_serie"], abs=0.002)
    # una sola cella ERA5: i due metodi coincidono per definizione
    for k in list(SOGLIE) + ["tmean"]:
        assert pc.loc[k, "era5_celle"] == pytest.approx(ps.loc[k, "era5_serie"], abs=0.002)
    # il modello con molte celle e quote diverse: la media spaziale smorza gli estremi alti
    assert pc.loc["summer_days", "model_celle"] > ps.loc["summer_days", "model_serie"] + 1.0
    assert pc.loc["hot_days", "model_celle"] >= ps.loc["hot_days", "model_serie"]
    assert pc.loc["frost_days", "model_celle"] != pytest.approx(ps.loc["frost_days", "model_serie"], abs=0.01)


def test_stessa_soglia_nelle_due_tabelle(caso):
    rm, mm, ro, mo = caso
    # soglia alzata: le due tabelle cambiano insieme (non hanno soglie proprie)
    thr = dict(E.THR, summer_day=40.0)
    pc, ps = EC.indicator_bias(rm, ro, mm, mo, thr).set_index("indicatore"), EC.indicator_bias_serie_area(rm, ro, mm, mo, thr).set_index("indicatore")
    assert pc.loc["summer_days", "model_celle"] == 0 and ps.loc["summer_days", "model_serie"] == 0 and pc.loc["summer_days", "era5_celle"] == 0


def test_lazy_e_in_memoria_danno_gli_stessi_numeri(caso, tmp_path):
    rm, mm, ro, mo = caso
    pc, ps = EC.indicator_bias(rm, ro, mm, mo), EC.indicator_bias_serie_area(rm, ro, mm, mo)
    files = {}
    for nome, r in (("m", rm), ("o", ro)):
        files[nome] = {}
        for y, g in r.groupby("time.year"):
            f = tmp_path / f"{nome}{y}.nc"
            g.to_netcdf(f)
            files[nome][int(y)] = str(f)
    lm, lo = RAW.RawAnnuale(files["m"], static=None, attrs={}), RAW.RawAnnuale(files["o"], static=None, attrs={})
    pd.testing.assert_frame_equal(pc, EC.indicator_bias(lm, lo, mm, mo))
    pd.testing.assert_frame_equal(ps, EC.indicator_bias_serie_area(lm, lo, mm, mo))
    assert EC._conta_celle(lm, mm) == int(mm.sum())


def test_avviso_oltre_quattro_celle():
    assert not any(a.startswith("Avviso") for a in EC.avvisi_celle(4, 1))
    t = EC.avvisi_celle(56, 1)
    assert any(a.startswith("Avviso") and "56" in a for a in t)
    blob = " ".join(t)
    assert "serie oraria ridotta a una sola media d'area" in blob and "conteggio per cella" in blob and "Nessuna correzione di quota" in blob


def test_rapporto_dichiara_celle_e_versione_per_cella(caso):
    rm, mm, ro, mo = caso
    cel = EC.confronto_celle(rm, ro, mm, mo)
    fm, fo = EC.reduce_fields(rm, mm), EC.reduce_fields(ro, mo)
    conf = dict(fields_m=fm, fields_o=fo, confronto_celle=cel)
    rep = V.valida_da_confronto(conf, etichette={"area": "prova"})
    assert rep["confronto_celle"]["n_celle_modello"] == int(mm.sum()) and rep["confronto_celle"]["n_celle_era5"] == 1
    assert any("Avviso" in a for a in rep["avvertenze"]) and any("Celle nella media d'area" in a for a in rep["avvertenze"])
    assert V.ricalcola_impronta(json.loads(json.dumps(rep)))            # l'impronta copre anche il confronto per celle
    md = V.rapporto_markdown(rep)
    assert "## Indici a soglia: per cella e su serie d'area" in md and "modello per cella" in md and "serie d'area" in md and "giorni estivi" in md
    # senza il confronto per celle il rapporto e quello di prima (nessuna sezione nuova)
    vecchio = V.valida_da_confronto(dict(fields_m=fm, fields_o=fo), etichette={"area": "prova"})
    assert "confronto_celle" not in vecchio and "Indici a soglia" not in V.rapporto_markdown(vecchio)
    assert V.ricalcola_impronta(vecchio)
    # i numeri del rapporto sul resto non cambiano
    assert json.dumps(vecchio["risultati"], sort_keys=True) == json.dumps(rep["risultati"], sort_keys=True)


def test_report_limiti_mostra_la_versione_per_cella(caso):
    rm, mm, ro, mo = caso
    cel = EC.confronto_celle(rm, ro, mm, mo)
    rep = V.valida_da_confronto(dict(fields_m=EC.reduce_fields(rm, mm), fields_o=EC.reduce_fields(ro, mo), confronto_celle=cel), etichette={"area": "prova"})
    rep = json.loads(json.dumps(rep))
    num = LIM.numeri_validazione(rep)
    assert num["celle"]["n_modello"] == int(mm.sum()) and num["celle"]["n_era5"] == 1 and "summer_days" in num["celle"]["per_cella"]
    ctx = LIM.prepara(rep)
    frasi = " ".join(LIM.testo_validazione(ctx))
    assert "Celle nel confronto con ERA5" in frasi and "per cella" in frasi and "serie d'area" in frasi and "Nessuna correzione di quota" in frasi
    # l'avviso di un indice a soglia indica che il conteggio del rapporto e sulla serie d'area e riporta anche il valore per cella
    av = " ".join(ctx["avvisi"].values())
    if av:
        assert "serie ridotta a media d'area" in av and "per cella" in av
    # senza il confronto per celle, i testi sono quelli di prima
    senza = dict(rep)
    senza.pop("confronto_celle")
    ctx2 = LIM.prepara(senza)
    assert "Celle nel confronto con ERA5" not in " ".join(LIM.testo_validazione(ctx2))
    assert all("serie ridotta a media d'area" not in t for t in ctx2["avvisi"].values())
