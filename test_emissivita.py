# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Emissività del costruito da ESA WorldCover nella LST diurna (edh_emissivita, EMISSIVITA_COSTRUITO): formula, tasselli COG sintetici in una cartella locale (nessuna rete),
cache senza secondo download, allineamento 3 x 3, correzione per zona, ripiego dichiarato su Sobrino, richiesta Landsat a due bande con risposte simulate (evalscript eseguito con node)."""
import json
import shutil
import subprocess

import geopandas as gpd
import numpy as np
import pytest
import rasterio
import xarray as xr
from rasterio.io import MemoryFile
from rasterio.transform import Affine, from_bounds
from shapely.geometry import box

import edh_cache_servizi as CS
import edh_emissivita as EM
import edh_sentinel as S
import edh_sentinel_analisi as SA
import edh_sentinel_raster as SR
from datetime import date


def _prepara(*a, **k):
    """EM.prepara con l'emissività per classe spenta (EMISSIVITA_CLASSI = nessuna): questi test verificano la catena di fonti del costruito, con Sobrino sul resto; l'emissività per classe ha i suoi test."""
    k.setdefault("eps_classi", "nessuna")
    return EM.prepara(*a, **k)


OGGI = date(2025, 1, 10)
needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node non disponibile")


# ---------------------------------------------------------------- formula
def test_parametri_e_fonti():
    assert EM.EPS_COSTRUITO == 0.964 and (EM.EPS_COSTRUITO_MIN, EM.EPS_COSTRUITO_MAX) == (0.956, 0.972)
    assert EM.CLASSE_COSTRUITO == 50 and EM.LAMBDA_M == S.LAMBDA_M and EM.RHO_MK == S.RHO_MK
    assert any("10.1029/2024JH000464" in f for f in EM.FONTI_EPS) and any("10.1080/014311698214497" in f for f in EM.FONTI_EPS)
    assert "CC BY 4.0" in EM.LICENZA and "10.5281/zenodo.7254221" in EM.CITAZIONE
    assert EM.SLSTR_NOTTE == "invariata"
    assert EM.controlla_scelta("worldcover") == "worldcover" and EM.controlla_scelta("sobrino") == "nessuno"
    assert EM.SCELTE == ("auto", "clms", "ispra", "worldcover", "nessuno") and EM.CATENA == ("clms", "ispra", "worldcover")
    assert all(EM.controlla_scelta(x) == x for x in EM.SCELTE)
    with pytest.raises(ValueError):
        EM.controlla_scelta("altro")


def test_emissivita_mista_agli_estremi_e_senza_f():
    e0 = np.array([0.97, 0.99, 0.991])
    assert np.allclose(EM.emissivita_mista(np.zeros(3), e0), e0)
    assert np.allclose(EM.emissivita_mista(np.ones(3), e0), 0.964)
    assert np.allclose(EM.emissivita_mista(np.full(3, 0.25), e0), 0.25 * 0.964 + 0.75 * e0)
    assert np.allclose(EM.emissivita_mista(np.full(3, np.nan), e0), e0)          # senza f resta Sobrino
    assert np.allclose(EM.emissivita_mista(np.array([-1.0, 2.0, 0.5]), e0), [e0[0], 0.964, 0.5 * 0.964 + 0.5 * e0[2]])   # f limitata a 0-1


def test_correzione_della_lst_e_esatta_a_pari_temperatura_di_brillanza():
    for bt in (290.0, 305.0, 320.0):
        for e0 in (0.97, 0.985, 0.991):
            lst0 = S.lst_da_bt(bt, e0) - 273.15
            for f in (0.0, 0.3, 1.0):
                atteso = S.lst_da_bt(bt, f * 0.964 + (1 - f) * e0) - 273.15
                assert EM.correggi_lst(lst0, e0, f) == pytest.approx(atteso, abs=1e-9)
    # costruito pieno su suolo (0,97) a 320 K: circa 0,5 K di piu; con vegetazione (0,99) circa 2 K
    d_suolo = EM.correggi_lst(S.lst_da_bt(320.0, 0.97) - 273.15, 0.97, 1.0) - (S.lst_da_bt(320.0, 0.97) - 273.15)
    d_veg = EM.correggi_lst(S.lst_da_bt(320.0, 0.99) - 273.15, 0.99, 1.0) - (S.lst_da_bt(320.0, 0.99) - 273.15)
    assert 0.3 < d_suolo < 0.6 and d_veg > 1.5 * d_suolo
    # intervallo 0,956-0,972: emissivita piu bassa -> LST piu alta
    l0 = S.lst_da_bt(315.0, 0.97) - 273.15
    assert EM.correggi_lst(l0, 0.97, 1.0, 0.956) > EM.correggi_lst(l0, 0.97, 1.0, 0.964) > EM.correggi_lst(l0, 0.97, 1.0, 0.972) >= l0 - 0.2
    # senza f, senza emissivita o senza LST il valore non cambia
    assert EM.correggi_lst(40.0, 0.97, np.nan) == pytest.approx(40.0)
    assert EM.correggi_lst(40.0, np.nan, 1.0) == pytest.approx(40.0) and np.isnan(EM.correggi_lst(np.nan, 0.97, 1.0))


# ---------------------------------------------------------------- tasselli WorldCover sintetici
def test_nomi_e_tasselli():
    assert EM.nome_tassello(39, 12) == "N39E012" and EM.nome_tassello(-36, -72) == "S36W072" and EM.nome_tassello(0, 0) == "N00E000"
    assert [n for _, n in EM.tasselli(12.3, 41.2, 12.7, 41.4)] == ["N39E012"]
    assert [n for _, n in EM.tasselli(14.9, 40.0, 15.1, 40.2)] == ["N39E012", "N39E015"]
    assert [n for _, n in EM.tasselli(-70.0, -33.5, -69.0, -33.0)] == ["S36W072", "S36W069", "S33W072", "S33W069"][:2] + [n for _, n in EM.tasselli(-70.0, -33.5, -69.0, -33.0)][2:]
    assert EM.url_tassello("N39E012", "https://x/y/") == "https://x/y/ESA_WorldCover_10m_2021_v200_N39E012_Map.tif"


def _tassello(d, lat_sw, lon_sw, classi, n=360):
    """Tassello 3 x 3 gradi di n x n pixel; classi: costante oppure funzione (n) -> array."""
    arr = classi(n) if callable(classi) else np.full((n, n), classi, dtype="uint8")
    res = 3.0 / n
    with rasterio.open(f"{d}/ESA_WorldCover_10m_2021_v200_{EM.nome_tassello(lat_sw, lon_sw)}_Map.tif", "w", driver="GTiff", height=n, width=n, count=1, dtype="uint8",
                       crs="EPSG:4326", transform=Affine(res, 0, lon_sw, 0, -res, lat_sw + 3)) as dst:
        dst.write(np.asarray(arr, dtype="uint8"), 1)


def test_ritaglio_attraverso_due_tasselli_e_assenza_di_mare(tmp_path):
    d = tmp_path / "wc"
    d.mkdir()
    _tassello(d, 39, 12, 50)
    _tassello(d, 39, 15, 30)
    c, tr, crs = EM.scarica_classi((14.9, 40.0, 15.1, 40.1), str(tmp_path / "cache"), base_url=str(d))
    assert str(crs) == "EPSG:4326" and c.dtype == np.uint8
    res = 3.0 / 360
    col_conf = int(round((15.0 - tr.c) / res))                       # colonna del confine tra i due tasselli
    assert 0 < col_conf < c.shape[1] and (c[:, :col_conf] == 50).all() and (c[:, col_conf:] == 30).all()
    # tassello a nord assente (mare): zero = senza dato, non errore
    c2, _, _ = EM.scarica_classi((12.2, 41.9, 12.4, 42.1), str(tmp_path / "cache2"), base_url=str(d))
    assert (c2[: c2.shape[0] // 2 - 2] == 0).all() and (c2[c2.shape[0] // 2 + 2:] == 50).all()
    with pytest.raises(EM.ErroreWorldCover, match="nessun tassello"):
        EM.scarica_classi((30.0, 10.0, 30.2, 10.2), str(tmp_path / "cache3"), base_url=str(d))


def test_cache_senza_secondo_download(tmp_path, monkeypatch):
    d = tmp_path / "wc"
    d.mkdir()
    _tassello(d, 39, 12, 50)
    cache = str(tmp_path / "cache")
    a = EM.scarica_classi((12.2, 40.0, 12.4, 40.2), cache, base_url=str(d))
    chiamate = []
    orig = EM._leggi_ritaglio
    monkeypatch.setattr(EM, "_leggi_ritaglio", lambda *x, **k: chiamate.append(1) or orig(*x, **k))
    b = EM.scarica_classi((12.2, 40.0, 12.4, 40.2), cache, base_url=str(tmp_path / "non_esiste"))   # anche senza il dato originale
    assert chiamate == [] and np.array_equal(a[0], b[0]) and a[1] == b[1]
    assert list((tmp_path / "cache" / "servizi" / "worldcover").glob("worldcover_v200_2021_*.tif"))
    EM.scarica_classi((12.2, 40.0, 12.4, 40.2), cache, riscarica=True, base_url=str(d))              # riscarica esplicita: nuova lettura
    assert chiamate == [1]


def test_area_troppo_grande_e_dichiarata(tmp_path, monkeypatch):
    d = tmp_path / "wc"
    d.mkdir()
    _tassello(d, 39, 12, 50)
    monkeypatch.setattr(EM, "PIXEL_MAX_RITAGLIO", 100)
    with pytest.raises(EM.ErroreWorldCover, match="troppo grande"):
        EM.scarica_classi((12.2, 40.0, 12.4, 40.2), str(tmp_path / "c"), base_url=str(d))


# ---------------------------------------------------------------- frazione costruita sulla griglia LST
def _griglia_lst(h=20, w=20, x0=500000.0, y1=4640000.0, passo=30.0, val=40.0):
    return xr.DataArray(np.full((h, w), val), dims=("y", "x"), coords={"y": y1 - passo * (np.arange(h) + 0.5), "x": x0 + passo * (np.arange(w) + 0.5)})


def test_frazione_costruita_aggregazione_3x3_allineata():
    da = _griglia_lst(4, 4)
    cl = np.full((12, 12), 30, dtype="uint8")                 # griglia a 10 m con lo stesso angolo nord-ovest del raster LST
    cl[0:3, 0:3] = 50                                         # pixel (0,0) tutto costruito
    cl[0:2, 3:6] = 50                                         # pixel (0,1): 6 su 9
    cl[3:6, 0:3] = 0                                          # pixel (1,0): nessun dato
    cl[3:6, 3:6] = 30
    cl[3, 3:6] = 0                                            # pixel (1,1): 6 sotto-pixel validi su 9
    cl[4, 3:5] = 50                                           # di cui 2 costruiti
    tr = Affine(10.0, 0, 500000.0, 0, -10.0, 4640000.0)
    f = EM.frazione_costruita(cl, tr, "EPSG:32633", da, "EPSG:32633")
    v = f.values
    assert v[0, 0] == pytest.approx(1.0) and v[0, 1] == pytest.approx(6 / 9) and np.isnan(v[1, 0]) and v[1, 1] == pytest.approx(2 / 6)
    assert v[0, 2] == pytest.approx(0.0) and v[3, 3] == pytest.approx(0.0)
    assert f.dims == ("y", "x") and np.array_equal(f["x"].values, da["x"].values) and np.array_equal(f["y"].values, da["y"].values)
    # un sotto-pixel traslato di un passo da 10 m cambia il pixel a cui appartiene (nessun sotto-pixel e contato due volte)
    tr2 = Affine(10.0, 0, 500010.0, 0, -10.0, 4640000.0)
    f2 = EM.frazione_costruita(cl, tr2, "EPSG:32633", da, "EPSG:32633")
    assert f2.values[0, 0] == pytest.approx(1.0)                                        # il pixel di bordo ha solo 6 sotto-pixel con dato (la colonna a ovest manca) e sono tutti costruiti
    assert f2.values[0, 1] == pytest.approx(7 / 9)                                      # colonne 2-4 della sorgente: 3 + 2 + 2 costruiti su 9
    # meno del 50 % dei sotto-pixel con dato: f non definita
    cl3 = np.zeros((12, 12), dtype="uint8")
    cl3[0:2, 0:2] = 50                                        # 4 su 9: sotto la meta
    assert np.isnan(EM.frazione_costruita(cl3, tr, "EPSG:32633", da, "EPSG:32633").values[0, 0])
    cl3[0:3, 0:2] = 50                                        # 6 su 9
    assert EM.frazione_costruita(cl3, tr, "EPSG:32633", da, "EPSG:32633").values[0, 0] == pytest.approx(1.0)


def test_frazione_costruita_da_griglia_in_gradi():
    # classi in EPSG:4326 (passo ~10 m) riproiettate sulla griglia UTM del raster: meta occidentale costruita, meta orientale erba
    from rasterio.warp import transform_bounds
    da = _griglia_lst(20, 20, x0=290000.0, y1=4640000.0)       # UTM 33N vicino a Roma
    b = transform_bounds("EPSG:32633", "EPSG:4326", 289900, 4639300, 290700, 4640100)
    res = 8.3333e-5
    w, h = int((b[2] - b[0]) / res) + 1, int((b[3] - b[1]) / res) + 1
    cl = np.full((h, w), 30, dtype="uint8")
    cl[:, : w // 2] = 50
    f = EM.frazione_costruita(cl, Affine(res, 0, b[0], 0, -res, b[3]), "EPSG:4326", da, "EPSG:32633").values
    assert np.nanmax(f[:, :6]) == pytest.approx(1.0) and np.nanmax(f[:, 14:]) == pytest.approx(0.0) and np.isfinite(f).all()
    assert (np.diff(np.nanmean(f, axis=0)) <= 1e-9).all()      # la quota costruita decresce da ovest a est


# ---------------------------------------------------------------- oggetto EMISSIVITA e correzione per zona
CRS = "EPSG:32633"


def _zone_utm(poligoni, ids):
    return gpd.GeoDataFrame({"zone_id": ids}, geometry=poligoni, crs=32633)


def _ris(lst=40.0, eps=0.97, anno=2024):
    da = _griglia_lst(20, 20, val=lst)
    e = _griglia_lst(20, 20, val=eps)
    return {"extra": {"lst_giorno": (da, CRS)}, "emissivita": {"lst": (da, CRS), "eps": (e, CRS)}, "avvisi": [], "anno": anno}


def _zone_AB():
    return _zone_utm([box(500000, 4639400, 500300, 4640000), box(500300, 4639400, 500600, 4640000)], ["A", "B"])   # A: colonne 0-9, B: colonne 10-19


def _scarica_meta(destra=30):
    """Sorgente WorldCover finta a 10 m sulla stessa griglia: meta sinistra costruita, destra con la classe `destra` (0 = senza dato)."""
    def f(b, cache, riscarica, base):
        cl = np.full((60, 60), destra, dtype="uint8")
        cl[:, :30] = 50
        return cl, Affine(10.0, 0, 500000.0, 0, -10.0, 4640000.0), CRS
    return f


def test_prepara_ok_correzione_per_zona():
    em = _prepara(_ris(), _zone_AB(), "worldcover", scarica=_scarica_meta())
    assert em["stato"] == "ok" and em["scelta_usata"] == "worldcover" and em["n_zone_usate"] == 2 and em["motivo"] == ""
    t = em["tab"].set_index("zone_id")
    assert t.loc["A", "f_imp"] == pytest.approx(1.0) and t.loc["B", "f_imp"] == pytest.approx(0.0)
    atteso = EM.correggi_lst(40.0, 0.97, 1.0) - 40.0
    assert em["offset"]["A"] == pytest.approx(atteso) and em["offset"]["B"] == pytest.approx(0.0, abs=1e-12) and 0.3 < atteso < 0.6
    assert t.loc["A", "eps_sobrino"] == pytest.approx(0.97) and t.loc["A", "eps_nuova"] == pytest.approx(0.964) and t.loc["B", "eps_nuova"] == pytest.approx(0.97)
    assert t.loc["A", "lst_sobrino_c"] == pytest.approx(40.0) and t.loc["A", "lst_nuova_c"] == pytest.approx(40.0 + atteso) and t.loc["A", "delta_k"] == pytest.approx(atteso)
    assert t.loc["A", "delta_k_eps_bassa"] > t.loc["A", "delta_k"] > t.loc["A", "delta_k_eps_alta"]          # 0,956 > 0,964 > 0,972 (con eps Sobrino 0,97 il limite alto da effetto negativo)
    assert t.loc["A", "delta_k_eps_bassa"] > 0.5 and t.loc["A", "delta_k_eps_alta"] < 0
    lst_n, _ = em["lst"]
    assert np.allclose(lst_n.values[:, :10], 40.0 + atteso) and np.allclose(lst_n.values[:, 10:], 40.0)         # il raster ha la correzione pixel per pixel
    f, _ = em["f"]
    assert np.allclose(f.values[:, :10], 1.0) and np.allclose(f.values[:, 10:], 0.0) and em["f_media"] == pytest.approx(0.5)
    assert em["eps_costruito"] == 0.964 and em["slstr"] == "invariata" and EM.avviso_fallback(em) is None


def test_prepara_pixel_senza_lst_non_entrano_nella_media_di_zona():
    r = _ris()
    v = r["emissivita"]["lst"][0].values.copy()
    v[:, :5] = np.nan                                         # meta dei pixel di A senza LST
    da = xr.DataArray(v, dims=("y", "x"), coords=r["emissivita"]["lst"][0].coords)
    r["emissivita"]["lst"] = (da, CRS)
    em = _prepara(r, _zone_AB(), "worldcover", scarica=_scarica_meta())
    t = em["tab"].set_index("zone_id")
    assert t.loc["A", "n_validi"] == 100 and t.loc["A", "f_imp"] == pytest.approx(1.0) and em["offset"]["A"] == pytest.approx(EM.correggi_lst(40.0, 0.97, 1.0) - 40.0)
    assert np.isnan(em["lst"][0].values[:, :5]).all()


def test_prepara_parziale_e_senza_dato_worldcover():
    em = _prepara(_ris(), _zone_AB(), "worldcover", scarica=_scarica_meta(destra=0))     # WorldCover senza dato a destra: B non ha f_imp
    assert em["stato"] == "parziale" and em["scelta_usata"] == "worldcover" and set(em["offset"]) == {"A"} and em["n_zone_usate"] == 1
    assert "1 zone" in em["motivo"] and EM.avviso_fallback(em) == em["motivo"]
    nessuno = _prepara(_ris(), _zone_AB(), "worldcover", scarica=lambda *a: (np.zeros((60, 60), "uint8"), Affine(10.0, 0, 500000.0, 0, -10.0, 4640000.0), CRS))
    assert nessuno["stato"] == "sobrino" and nessuno["scelta_usata"] == "sobrino" and nessuno["offset"] == {} and "resta l'emissività di Sobrino" in nessuno["motivo"]
    assert "non applicata" in EM.avviso_fallback(nessuno)


def test_prepara_ripiego_dichiarato_senza_eccezioni():
    def rete_assente(*a):
        raise EM.ErroreWorldCover("tassello N39E012 non raggiungibile (URLError)")
    em = _prepara(_ris(), _zone_AB(), "worldcover", scarica=rete_assente)
    assert em["stato"] == "sobrino" and "non disponibile" in em["motivo"] and "N39E012" in em["motivo"] and em["offset"] == {} and em["lst"] is None
    em2 = _prepara(_ris(), _zone_AB(), "worldcover", scarica=lambda *a: 1 / 0)
    assert em2["stato"] == "sobrino" and "ZeroDivisionError" in em2["motivo"]
    em3 = _prepara({"extra": {}, "avvisi": ["LST diurna Landsat 8-9 30 m (2024): raster saltato, quota di PU"]}, _zone_AB(), "worldcover")
    assert em3["stato"] == "sobrino" and "quota di PU" in em3["motivo"] and em3["tab"] is None
    em4 = _prepara(None, _zone_AB(), "worldcover", motivo_assente="RUN_SENTINEL = False")
    assert em4["stato"] == "sobrino" and em4["motivo"].startswith("RUN_SENTINEL = False")
    em5 = _prepara(_ris(), _zone_AB(), "sobrino")
    assert em5["stato"] == "non_richiesto" and em5["scelta_usata"] == "sobrino" and em5["offset"] == {} and EM.avviso_fallback(em5) is None
    em6 = _prepara(_ris(), _zone_AB(), "boh")
    assert em6["stato"] == "sobrino" and "non valido" in em6["motivo"]


def test_zona_piu_piccola_di_un_pixel_usa_il_pixel_piu_vicino():
    z = _zone_utm([box(500010, 4639980, 500015, 4639985)], ["P"])          # dentro il pixel (0,0), senza centri di pixel
    em = _prepara(_ris(), z, "worldcover", scarica=_scarica_meta())
    assert em["tab"]["metodo"].iloc[0].startswith("pixel piu vicino") and em["offset"]["P"] == pytest.approx(EM.correggi_lst(40.0, 0.97, 1.0) - 40.0)


def test_zone_in_wgs84_e_riproiettate():
    z = _zone_AB().to_crs(4326)
    em = _prepara(_ris(), z, "worldcover", scarica=_scarica_meta())
    assert em["n_zone_usate"] == 2 and em["offset"]["A"] > 0.3


def test_applica_a_tab_somma_la_differenza_e_ricalcola_la_suhi():
    em = _prepara(_ris(), _zone_AB(), "worldcover", scarica=_scarica_meta())
    import pandas as pd
    tab = pd.DataFrame({"ndvi_estivo": [0.3, 0.5], "lst_giorno_c": [41.0, 39.0], "lst_notte_c": [22.0, 21.0]}, index=pd.Index(["A", "B"], name="zone_id"))
    t2 = EM.applica_a_tab(tab, em)
    off = em["offset"]["A"]
    assert t2.loc["A", "lst_giorno_c"] == pytest.approx(41.0 + off) and t2.loc["B", "lst_giorno_c"] == pytest.approx(39.0)
    assert t2.loc["A", "lst_giorno_c_sobrino"] == 41.0 and tab.loc["A", "lst_giorno_c"] == 41.0                   # la tabella originale non cambia
    assert (t2["lst_notte_c"] == tab["lst_notte_c"]).all()                                                        # SLSTR notturna invariata
    z = SA.tabella_zone(t2)
    z0 = SA.tabella_zone(tab)
    assert z.loc["A", "sat_lst_giorno_c"] == pytest.approx(41.0 + off) and z.loc["A", "sat_suhi_giorno_k"] == pytest.approx(z0.loc["A", "sat_suhi_giorno_k"] + off - 0.5 * off)
    assert z.loc["A", "sat_suhi_notte_k"] == z0.loc["A", "sat_suhi_notte_k"]
    t = em["tab"].set_index("zone_id")
    assert t.loc["A", "lst_pluriennale_sobrino_c"] == 41.0 and t.loc["A", "lst_pluriennale_nuova_c"] == pytest.approx(41.0 + off)
    # senza correzione, senza LST o con altri oggetti: invariata
    assert EM.applica_a_tab(tab, None) is tab and EM.applica_a_tab(tab, {"offset": {}}) is tab and EM.applica_a_tab(None, em) is None
    assert EM.applica_a_tab(tab.drop(columns="lst_giorno_c"), em).equals(tab.drop(columns="lst_giorno_c"))


def test_applica_a_raster_lst_e_livello_f_costruito():
    em = _prepara(_ris(), _zone_AB(), "worldcover", scarica=_scarica_meta())
    da = _griglia_lst(20, 20)
    extra = {"lst_giorno": (da, CRS), "ndvi": ("n", CRS)}
    nuovo = EM.applica_a_raster(extra, em)
    assert nuovo["lst_giorno"][0] is em["lst"][0] and nuovo["ndvi"] == ("n", CRS) and extra["lst_giorno"][0] is da          # extra originale non toccato
    fc, _ = nuovo["f_costruito"]
    assert np.allclose(fc.values[:, :10], 100.0) and np.allclose(fc.values[:, 10:], 0.0)
    solo_f = EM.applica_a_raster({"ndvi": ("n", CRS)}, em)                                                             # LST non richiesta come raster: solo il livello f_imp
    assert sorted(solo_f) == ["f_costruito", "ndvi"]
    assert EM.applica_a_raster(None, em).keys() == {"f_costruito"}
    assert EM.applica_a_raster(extra, _prepara(_ris(), _zone_AB(), "sobrino")) is extra
    assert EM.applica_a_raster(extra, None) is extra
    import edh_raster_nativo as RN
    r = RN.costruisci({}, _zone_AB(), extra=nuovo)
    chiavi = [x["key"] for x in r["layers"]]
    assert "f_costruito" in chiavi and "lst_giorno" in chiavi and chiavi.index("f_costruito") < chiavi.index("lst_giorno")
    lay = [x for x in r["layers"] if x["key"] == "f_costruito"][0]
    assert lay["unit"] == "%" and lay["zone_key"] == "f_imp_pct" and "WorldCover" in lay["fonte"] and "Imperviousness" in lay["fonte"] and "ISPRA" in lay["fonte"]


# ---------------------------------------------------------------- testo, manifest, strati per zona
def test_testo_manifest_e_strato_per_zona(tmp_path):
    em = _prepara(_ris(), _zone_AB(), "worldcover", scarica=_scarica_meta())
    righe = EM.testo_emissivita(em)
    assert "WorldCover" in righe[0] and "0,964" in righe[0] and "0,956-0,972" in righe[0] and "2 su 2" in righe[0]
    assert any("SLSTR" in r and "invariata" in r for r in righe)
    assert "nessuno" in EM.testo_emissivita(_prepara(_ris(), _zone_AB(), "nessuno"))[0]
    assert "resta quella di Sobrino" in EM.testo_emissivita(_prepara(None, _zone_AB(), "worldcover"))[0]
    assert EM.testo_emissivita(None) == []
    info = EM.info_json(em)
    assert json.loads(json.dumps(info))["effetto_lst_diurna_k"]["massimo"] == pytest.approx(em["offset"]["A"], abs=1e-3) and len(info["zone"]) == 2 and info["intervallo_eps_costruito"] == [0.956, 0.972]
    p = EM.aggiungi_al_manifest(str(tmp_path), em)
    assert json.loads(open(p, encoding="utf-8").read())["emissivita"]["scelta_usata"] == "worldcover"
    assert EM.aggiungi_al_manifest(str(tmp_path), None) is None and EM.aggiungi_al_manifest(None, em) is None
    s = EM.strati_zone(em, _zone_AB())
    assert len(s) == 1 and s[0]["key"] == "f_imp_pct" and s[0]["values"] == [100.0, 0.0] and s[0]["unit"] == "%"
    assert EM.strati_zone(None, _zone_AB()) == [] and EM.strati_zone(_prepara(None, _zone_AB(), "worldcover"), _zone_AB()) == []


# ---------------------------------------------------------------- richiesta Landsat a due bande
def test_evalscript_lst_con_emissivita_ha_due_bande_e_senza_resta_come_prima():
    e1, e2 = SR.evalscript_lst_landsat(), SR.evalscript_lst_landsat(con_emissivita=True)
    assert "bands: 1" in e1 and "bands: 2" not in e1 and "bands: 2" in e2 and e2.count("sampleType") == 1
    assert SR._evalscript("lst_giorno", con_emissivita=False) == e1 and SR._evalscript("lst_giorno", con_emissivita=True) == e2
    assert SR._evalscript("ndvi", con_emissivita=True) == SR._evalscript("ndvi") and SR._evalscript("lst_notte", con_emissivita=True) == SR._evalscript("lst_notte")   # solo la LST diurna


def _campione(b10, b03=0.1, b04=0.1, b05=0.3, bqa=0, mask=1):
    return {"B03": b03, "B04": b04, "B05": b05, "B10": b10, "BQA": bqa, "dataMask": mask}


def _node(js, campioni):
    prelude = "function decodeL8C2Qa(b) { return {fill: (b & 1) !== 0, cloud: (b & 2) !== 0, dilatedCloud: false, cirrus: false, cloudShadow: false}; }\n"
    r = subprocess.run(["node", "-e", prelude + js + f"\nconsole.log(JSON.stringify(evaluatePixel({json.dumps(campioni)})));\n"], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@needs_node
def test_evalscript_con_emissivita_mediana_delle_stesse_osservazioni():
    js1, js2 = SR.evalscript_lst_landsat(), SR.evalscript_lst_landsat(con_emissivita=True)
    camp = [_campione(300.0), _campione(310.0), _campione(320.0, bqa=2), _campione(330.0, mask=0)]       # nuvola e dataMask 0 esclusi
    q1, q2 = _node(js1, camp), _node(js2, camp)
    assert q2[0] == q1[0]                                                                                 # la LST della prima banda e identica
    assert q2[1] == round(S.emissivita(0.5) * 10000)                                                      # NDVI 0,5: emissivita di Sobrino di quel pixel
    acqua = _node(js2, [_campione(305.0, b03=0.4, b05=0.1), _campione(306.0, b03=0.4, b05=0.1)])
    assert acqua[1] == round(S.EMISS_ACQUA * 10000)
    suolo = _node(js2, [_campione(305.0, b05=0.12, b04=0.1), _campione(306.0, b05=0.12, b04=0.1)])      # NDVI 0,09: suolo
    assert suolo[1] == round(S.EMISS_SUOLO * 10000)
    assert _node(js2, [_campione(305.0, mask=0)]) == [0, 0] and _node(js2, [_campione(305.0, bqa=2), _campione(305.0, bqa=1)]) == [0, 0]
    misto = _node(js2, [_campione(305.0, b05=0.3, b04=0.1), _campione(306.0, b05=0.12, b04=0.1)])         # emissivita 0,97 e quella di NDVI 0,5: mediana = media dei due
    assert misto[1] == round(0.5 * (S.emissivita(0.5) + S.EMISS_SUOLO) * 10000)


def test_stima_pu_nome_file_e_payload_con_emissivita():
    z = gpd.GeoDataFrame({"zone_id": ["A"]}, geometry=[box(12.40, 41.80, 12.405, 41.805)], crs=4326)
    epsg, b, w, h, res = SR.riquadro(z, 200.0, 30.0)
    n0, n1 = SR._nome_file("lst_giorno", 2024, epsg, b, res, None), SR._nome_file("lst_giorno", 2024, epsg, b, res, None, con_emissivita=True)
    assert n0 != n1 and "_emis_" in n1 and "_emis_" not in n0
    k = CS.chiave("sentinel_raster", SR.VERSIONE, "lst_giorno", int(epsg), [round(float(x), 1) for x in b], float(res), 2024, None, None, S.MIN_GIORNI["lst_giorno"], None)
    assert n0 == f"raster_lst_giorno_2024_{k}.tif"                                   # la cache della LST a una banda non cambia
    assert SR._nome_file("ndvi", 2024, epsg, b, res, None, con_emissivita=True) == SR._nome_file("ndvi", 2024, epsg, b, res, None)
    assert SR.stima_pu("lst_giorno", w, h) == SR.stima_pu("lst_giorno", w, h, con_albedo=True)      # le bande in ingresso sono le stesse: stesso costo stimato
    assert "bands: 2" in SR.payload("lst_giorno", epsg, b, w, h, 2024, con_emissivita=True)["evalscript"]
    assert "bands: 1" in SR.payload("lst_giorno", epsg, b, w, h, 2024)["evalscript"]


class _R:
    def __init__(self, status=200, content=b"", headers=None):
        self.status_code, self.content, self.headers, self.text = status, content, headers or {}, ""

    def json(self):
        return {"access_token": "TOKEN-SEGRETO-1"}


def _tiff_n(p, bande):
    b = p["input"]["bounds"]["bbox"]
    w, h = p["output"]["width"], p["output"]["height"]
    epsg = int(p["input"]["bounds"]["properties"]["crs"].rsplit("/", 1)[1])
    with MemoryFile() as mf:
        with mf.open(driver="GTiff", height=h, width=w, count=len(bande), dtype="uint16", crs=f"EPSG:{epsg}", transform=from_bounds(*b, w, h)) as dst:
            for i, q in enumerate(bande, 1):
                dst.write(np.full((h, w), q, dtype="uint16"), i)
        return mf.read()


class _Sess:
    def __init__(self, bande=(31000, 9700)):
        self.calls, self.bande = [], bande

    def post(self, url, **kw):
        self.calls.append((url, kw))
        if url == S.TOKEN_URL:
            return _R(200)
        return _R(200, _tiff_n(kw["json"], self.bande), headers={"x-processingunits-spent": "1.0"})

    def richieste(self):
        return [c for c in self.calls if c[0] != S.TOKEN_URL]


def _cliente(tmp_path, sess, pu_max=1000.0):
    return S.nuovo_cliente(cache_dir=str(tmp_path), pu_max=pu_max, oggi=OGGI, client_id="id", client_secret="SEGRETO-X", session=sess)


def _zones():
    return gpd.GeoDataFrame({"zone_id": ["A", "B"]}, geometry=[box(12.40, 41.80, 12.405, 41.805), box(12.405, 41.80, 12.41, 41.805)], crs=4326)


def test_prepara_una_richiesta_a_due_bande_cache_e_stesso_costo(tmp_path):
    sess = _Sess()
    r = SR.prepara(_zones(), indicatori=[], margine_m=200.0, cache_dir=str(tmp_path), cliente=_cliente(tmp_path, sess), oggi=OGGI, con_emissivita=True)
    assert len(sess.richieste()) == 1 and r["avvisi"] == [] and "lst_giorno" not in r["extra"]                  # LST non richiesta come livello: solo per l'emissivita
    em = r["emissivita"]
    assert np.nanmean(em["eps"][0].values) == pytest.approx(0.97) and np.nanmean(em["lst"][0].values) == pytest.approx(310.0 - 273.15)
    assert r["esiti"][0]["emissivita"] is True and "emissivita" in SR.sintesi(r)[0]
    base = SR.prepara(_zones(), indicatori=["lst_giorno"], margine_m=200.0, cache_dir=str(tmp_path / "b"), cliente=_cliente(tmp_path / "b", _Sess((31000,))), oggi=OGGI)
    assert r["esiti"][0]["pu_stimate"] == base["esiti"][0]["pu_stimate"] and base["emissivita"] is None         # stessa stima di PU; senza opzione nessuna emissivita
    sess2 = _Sess()
    r2 = SR.prepara(_zones(), indicatori=["lst_giorno"], margine_m=200.0, cache_dir=str(tmp_path), cliente=_cliente(tmp_path, sess2), oggi=OGGI, con_emissivita=True)
    assert sess2.richieste() == [] and r2["esiti"][0]["stato"] == "cache" and r2["pu_stimate"] == 0.0 and sorted(r2["extra"]) == ["lst_giorno"]   # nessun secondo download
    assert r2["emissivita"] is not None


def test_prepara_senza_credenziali_tetto_di_pu_e_risposta_a_una_banda(tmp_path):
    r = SR.prepara(_zones(), indicatori=[], margine_m=200.0, cache_dir=str(tmp_path), cliente=None, oggi=OGGI, con_emissivita=True)
    assert r["emissivita"] is None and r["avvisi"] and r["pu_stimate"] == 0.0
    sess = _Sess()
    r2 = SR.prepara(_zones(), indicatori=[], margine_m=200.0, cache_dir=str(tmp_path / "b"), cliente=_cliente(tmp_path / "b", sess, pu_max=0.0001), oggi=OGGI, con_emissivita=True)
    assert r2["emissivita"] is None and sess.richieste() == [] and r2["avvisi"]
    r3 = SR.prepara(_zones(), indicatori=[], margine_m=200.0, cache_dir=str(tmp_path / "c"), cliente=_cliente(tmp_path / "c", _Sess((31000,))), oggi=OGGI, con_emissivita=True)
    assert r3["emissivita"] is None and r3["avvisi"]                              # GeoTIFF a una banda: scartato, mai un'emissivita inventata
    em = _prepara(r3, _zones(), "worldcover")
    assert em["stato"] == "sobrino" and "LST diurna" in em["motivo"]              # il motivo del salto arriva nel ripiego dichiarato


# ---------------------------------------------------------------- catena delle fonti (12/12/2026): clms -> ispra -> worldcover, tutto sintetico e senza rete
def _tif(tmp_path, valori, crs, tr, nome="imd.tif", dtype="uint8"):
    p = tmp_path / nome
    with rasterio.open(p, "w", driver="GTiff", height=valori.shape[0], width=valori.shape[1], count=1, dtype=dtype, crs=crs, transform=tr) as dst:
        dst.write(valori.astype(dtype), 1)
    return str(p)


def _imd_utm(tmp_path, sinistra=60, destra=0, nome="imd.tif"):
    """HRL Imperviousness Density finta in UTM 33N a 10 m (come la griglia delle zone, con un bordo di 10 pixel): meta sinistra `sinistra`, destra `destra` (255 = fuori area)."""
    v = np.full((80, 80), destra, dtype="uint8")
    v[:, :40] = sinistra
    return _tif(tmp_path, v, "EPSG:32633", Affine(10.0, 0, 499900.0, 0, -10.0, 4640100.0), nome)


def _esito_clms(path, stato="copernicus"):
    return {"stato": stato, "path": path, "risoluzione": "10m", "fonte": "Copernicus", "dettaglio": "", "da_cache": True}


def _suolo(sinistra=1, destra=0):
    """Raster ISPRA finto (codici edh_soil) a 10 m sulla stessa area delle zone, UTM 32N dichiarato ma con le stesse coordinate (basta per il test della mappatura: usa crs 32633)."""
    c = np.full((60, 60), destra, dtype="uint8")
    c[:, :30] = sinistra
    return dict(codes=c, x0=500000.0, y_top=4640000.0, res=10.0, crs=32633)


@pytest.fixture
def senza_rete(monkeypatch):
    def vietato(*a, **k):
        raise AssertionError("la rete non va usata nei test della catena")
    monkeypatch.setattr(EM, "scarica_classi", vietato)
    monkeypatch.setattr(EM, "_esiste", vietato)


def test_codifica_imd_valori_validi_e_non_validi():
    c = EM.codifica_imd(np.array([0, 1, 50, 100, 101, 254, 255, -1, np.nan]))
    assert c.tolist() == [1, 2, 51, 101, 0, 0, 0, 0, 0] and c.dtype == np.uint8


def test_f_clms_utm_valori_continui_e_non_validi(tmp_path):
    da = _griglia_lst(20, 20)
    f, dett = EM.f_clms(da, CRS, _esito_clms(_imd_utm(tmp_path, sinistra=60, destra=255)))
    v = f.values
    assert np.allclose(v[:, :10], 0.60) and np.isnan(v[:, 10:]).all()             # f = IMD / 100; 255 = fuori area = senza dato
    assert dett["anno"] == 2024 and dett["file_utente"] is False
    f0, _ = EM.f_clms(da, CRS, _esito_clms(_imd_utm(tmp_path, sinistra=0, destra=100, nome="b.tif")))
    assert np.allclose(f0.values[:, :10], 0.0) and np.allclose(f0.values[:, 10:], 1.0)      # 0 = non impermeabile ma valido
    v2 = np.full((80, 80), 100, dtype="uint8")
    v2[:, :40] = 101                                                              # valori oltre 100 non validi
    f2, _ = EM.f_clms(da, CRS, _esito_clms(_tif(tmp_path, v2, "EPSG:32633", Affine(10.0, 0, 499900.0, 0, -10.0, 4640100.0), "c.tif")))
    assert np.isnan(f2.values[:, :10]).all() and np.allclose(f2.values[:, 10:], 1.0)


def test_f_clms_media_a_blocchi_e_wgs84(tmp_path):
    da = _griglia_lst(20, 20, x0=290000.0, y1=4640000.0)       # UTM 33N vicino a Roma
    from rasterio.warp import transform_bounds
    b = transform_bounds("EPSG:32633", "EPSG:4326", 289900, 4639300, 290700, 4640100)
    res = 8.3333e-5
    w, h = int((b[2] - b[0]) / res) + 1, int((b[3] - b[1]) / res) + 1
    v = np.full((h, w), 20, dtype="uint8")
    v[:, : w // 2] = 80
    p = _tif(tmp_path, v, "EPSG:4326", Affine(res, 0, b[0], 0, -res, b[3]), "wgs.tif")
    f, dett = EM.f_clms(da, "EPSG:32633", _esito_clms(p))
    assert np.nanmax(f.values) == pytest.approx(0.80) and np.nanmin(f.values) == pytest.approx(0.20) and np.isfinite(f.values).all()
    assert (np.diff(np.nanmean(f.values, axis=0)) <= 1e-9).all()


def test_f_clms_non_disponibile_motivi(tmp_path):
    da = _griglia_lst(20, 20)
    with pytest.raises(EM.ErroreFonte, match="non eseguito"):
        EM.f_clms(da, CRS, None)
    with pytest.raises(EM.ErroreFonte, match="CLMS_SERVICE_KEY"):
        EM.f_clms(da, CRS, {"stato": "ispra", "path": None, "dettaglio": "Secret CLMS_SERVICE_KEY assente o vuoto"})
    with pytest.raises(EM.ErroreFonte, match="assente"):
        EM.f_clms(da, CRS, _esito_clms(str(tmp_path / "manca.tif")))
    lontano = _tif(tmp_path, np.full((20, 20), 50, "uint8"), "EPSG:32633", Affine(10.0, 0, 600000.0, 0, -10.0, 4540000.0), "lontano.tif")
    with pytest.raises(EM.ErroreFonte, match="non copre"):
        EM.f_clms(da, CRS, _esito_clms(lontano))


def test_f_clms_file_dell_utente_senza_anno(tmp_path):
    em = _prepara(_ris(), _zone_AB(), "clms", clms=_esito_clms(_imd_utm(tmp_path, 50, 10), stato="file"))
    assert em["stato"] == "ok" and em["scelta_usata"] == "clms" and em["anno_fonte"] is None and "utente" in em["nome_fonte"]
    assert "n.d." in EM.testo_emissivita(em)[0] and "anno non indicato" in EM.etichetta_fonte(em)


def test_f_ispra_mappatura_delle_classi():
    da = _griglia_lst(20, 20)
    # una colonna di pixel Landsat (3 sotto-pixel) per classe: 1, 2 costruiti; 3, 4, 5, 6, 0 non costruiti; 255 senza dato
    c = np.zeros((60, 60), dtype="uint8")
    for i, cod in enumerate([1, 2, 3, 4, 5, 6, 0, 255]):
        c[:, 3 * i:3 * i + 3] = cod
    c[:, 30:] = 3                                                                 # almeno un pixel consumato: raster informativo
    s = dict(codes=c, x0=500000.0, y_top=4640000.0, res=10.0, crs=32633)
    f, dett = EM.f_ispra(da, CRS, s, in_italia=True)
    riga = f.values[0]
    assert riga[0] == pytest.approx(1.0) and riga[1] == pytest.approx(1.0) and riga[2:7].tolist() == [0.0] * 5 and np.isnan(riga[7]) and dett["anno"] == 2024
    assert np.allclose(riga[10:], 0.0)
    # la riproiezione verso un'altra zona UTM con crs come stringa
    s2 = dict(s, crs="EPSG:32633")
    assert np.allclose(EM.f_ispra(da, CRS, s2)[0].values[0, :2], 1.0)


def test_f_ispra_non_disponibile_fuori_italia_o_senza_dato():
    da = _griglia_lst(20, 20)
    with pytest.raises(EM.ErroreFonte, match="solo l'Italia"):
        EM.f_ispra(da, CRS, _suolo(), in_italia=False)
    with pytest.raises(EM.ErroreFonte, match="nessun raster"):
        EM.f_ispra(da, CRS, None, in_italia=True)
    with pytest.raises(EM.ErroreFonte, match="nessun pixel di suolo consumato"):
        EM.f_ispra(da, CRS, _suolo(0, 0), in_italia=None)
    with pytest.raises(EM.ErroreFonte, match="nessun pixel di suolo consumato"):
        EM.f_ispra(da, CRS, dict(_suolo(4, 5)), in_italia=True)                   # solo classi non consumate: stesso risultato di un raster vuoto
    assert EM.f_ispra(da, CRS, _suolo(), in_italia=None)[0].values[0, 0] == pytest.approx(1.0)     # None: si riconosce dai dati


def test_auto_prima_fonte_clms_e_le_altre_non_si_toccano(tmp_path, senza_rete):
    em = _prepara(_ris(), _zone_AB(), "auto", clms=_esito_clms(_imd_utm(tmp_path, 80, 20)), suolo=_suolo(), in_italia=True)
    assert em["stato"] == "ok" and em["scelta_usata"] == "clms" and em["fonte_usata"] == "clms" and em["anno_fonte"] == 2024 and em["avvisi"] == []
    t = em["tab"].set_index("zone_id")
    assert t.loc["A", "f_imp"] == pytest.approx(0.80) and t.loc["B", "f_imp"] == pytest.approx(0.20)
    atteso = EM.correggi_lst(40.0, 0.97, 0.80) - 40.0                                 # formula invariata: f x 0,964 + (1 - f) x eps_Sobrino
    assert em["offset"]["A"] == pytest.approx(atteso) and t.loc["A", "eps_nuova"] == pytest.approx(0.8 * 0.964 + 0.2 * 0.97)
    assert [x["fonte"] for x in em["tentativi"]] == ["clms"] and em["tentativi"][0]["esito"] == "usata"
    assert "Imperviousness" in em["citazione"] and "10.2909/f0bcb6f0" in em["citazione"] and EM.avviso_fallback(em) is None
    assert "2024" in EM.testo_emissivita(em)[0] and "Imperviousness Density" in EM.testo_emissivita(em)[0] and EM.etichetta_fonte(em) == "CLMS Imperviousness Density 2024"


def test_auto_clms_fuori_linea_ripiega_su_ispra_con_avviso_nel_manifest(tmp_path, senza_rete):
    off = {"stato": "ispra", "path": None, "dettaglio": "Secret CLMS_SERVICE_KEY assente o vuoto", "risoluzione": "10m", "da_cache": False}
    em = _prepara(_ris(), _zone_AB(), "auto", clms=off, suolo=_suolo(1, 0), in_italia=True)
    assert em["stato"] == "ok" and em["scelta_usata"] == "ispra" and em["anno_fonte"] == 2024
    t = em["tab"].set_index("zone_id")
    assert t.loc["A", "f_imp"] == pytest.approx(1.0) and t.loc["B", "f_imp"] == pytest.approx(0.0)
    assert [x["fonte"] for x in em["tentativi"]] == ["clms", "ispra"] and em["tentativi"][0]["esito"] == "non_disponibile" and "CLMS_SERVICE_KEY" in em["tentativi"][0]["motivo"]
    assert len(em["avvisi"]) == 1 and "CLMS" in em["avvisi"][0] and "consumo di suolo ISPRA 2024" in em["avvisi"][0] and EM.avviso_fallback(em)
    p = EM.aggiungi_al_manifest(str(tmp_path), em)
    m = json.loads(open(p, encoding="utf-8").read())["emissivita"]
    assert m["fonte_usata"] == "ispra" and m["anno_fonte"] == 2024 and m["catena"] == ["clms", "ispra", "worldcover"] and m["tentativi"][0]["esito"] == "non_disponibile" and m["avvisi"]
    assert "CC BY 4.0" in m["licenza"] and "Arpa Piemonte" in m["citazione"]
    assert EM.applica_a_raster({"lst_giorno": (_griglia_lst(), CRS)}, em)["f_costruito"][0].values[0, 0] == pytest.approx(100.0)


def test_auto_ispra_fuori_italia_ripiega_su_worldcover(tmp_path, senza_rete):
    off = {"stato": "ispra", "path": None, "dettaglio": "servizio non raggiungibile"}
    em = _prepara(_ris(), _zone_AB(), "auto", clms=off, suolo=_suolo(0, 0), in_italia=False, scarica=_scarica_meta())
    assert em["stato"] == "ok" and em["scelta_usata"] == "worldcover" and em["anno_fonte"] == 2021 and [x["fonte"] for x in em["tentativi"]] == ["clms", "ispra", "worldcover"]
    assert "Italia" in em["tentativi"][1]["motivo"] and len(em["avvisi"]) == 1 and "ESA WorldCover" in em["avvisi"][0]
    assert "10.5281/zenodo.7254221" in em["citazione"] and EM.etichetta_fonte(em) == "ESA WorldCover 2021"
    # senza il dato dell'Italia (None) un raster vuoto equivale a «nessuna informazione»
    em2 = _prepara(_ris(), _zone_AB(), "auto", clms=None, suolo=_suolo(0, 0), in_italia=None, scarica=_scarica_meta())
    assert em2["scelta_usata"] == "worldcover" and em2["tentativi"][1]["fonte"] == "ispra" and em2["tentativi"][1]["esito"] == "non_disponibile"


def test_auto_sceglie_la_prima_fonte_che_copre_tutte_le_zone(tmp_path, senza_rete):
    parziale = _esito_clms(_imd_utm(tmp_path, 60, 255))                               # CLMS senza dato a destra: B scoperta
    em = _prepara(_ris(), _zone_AB(), "auto", clms=parziale, suolo=_suolo(1, 0), in_italia=True)
    assert em["scelta_usata"] == "ispra" and em["stato"] == "ok" and em["n_zone_usate"] == 2
    assert [x["esito"] for x in em["tentativi"]] == ["parziale", "usata"] and "1 zone su 2" in em["tentativi"][0]["motivo"] and em["avvisi"]
    # nessuna fonte copre tutte le zone: vince la migliore, a parita la prima della catena; le fonti non sono mescolate
    suolo_a = _suolo(1, 0)
    suolo_a["codes"][:, 30:] = 0
    suolo_a["x0"] += 300.0                                                            # raster ISPRA spostato: copre solo la zona B
    em2 = _prepara(_ris(), _zone_AB(), "auto", clms=parziale, suolo=suolo_a, in_italia=True, scarica=_scarica_meta(destra=0))
    assert em2["stato"] == "parziale" and em2["scelta_usata"] == "clms" and set(em2["offset"]) == {"A"} and em2["n_zone_usate"] == 1
    assert [x["esito"] for x in em2["tentativi"]].count("usata_parziale") == 1 and "per quelle resta l'emissività di Sobrino" in em2["motivo"]
    assert np.isfinite(em2["f"][0].values[:, :10]).all() and np.isnan(em2["f"][0].values[:, 10:]).all()


def test_scelta_forzata_non_ricade_su_altre_fonti(tmp_path, senza_rete):
    off = {"stato": "ispra", "path": None, "dettaglio": "chiave assente"}
    for scelta, kw in (("clms", dict(clms=off, suolo=_suolo(), in_italia=True)), ("ispra", dict(suolo=None, in_italia=True)), ("ispra", dict(suolo=_suolo(), in_italia=False))):
        em = _prepara(_ris(), _zone_AB(), scelta, scarica=_scarica_meta(), **kw)
        assert em["stato"] == "sobrino" and em["scelta_usata"] == "sobrino" and em["fonte_usata"] is None and em["offset"] == {} and em["lst"] is None
        assert [x["fonte"] for x in em["tentativi"]] == [scelta] and "resta l'emissività di Sobrino" in em["motivo"] and "non applicata" in EM.avviso_fallback(em)
        assert em["citazione"] is None
    forzata = _prepara(_ris(), _zone_AB(), "ispra", clms=_esito_clms(_imd_utm(tmp_path)), suolo=_suolo(), in_italia=True)    # CLMS disponibile, ma si e chiesto ISPRA
    assert forzata["scelta_usata"] == "ispra" and forzata["tentativi"][0]["fonte"] == "ispra" and len(forzata["tentativi"]) == 1 and forzata["avvisi"] == []
    wc = _prepara(_ris(), _zone_AB(), "worldcover", clms=_esito_clms(_imd_utm(tmp_path)), suolo=_suolo(), in_italia=True, scarica=_scarica_meta())
    assert wc["scelta_usata"] == "worldcover" and wc["anno_fonte"] == 2021 and wc["avvisi"] == []


def test_nessuno_e_alias_sobrino_non_leggono_nessuna_fonte(senza_rete):
    for v in ("nessuno", "sobrino"):
        em = _prepara(_ris(), _zone_AB(), v, clms=_esito_clms("x"), suolo=_suolo(), in_italia=True)
        assert em["stato"] == "non_richiesto" and em["scelta"] == "nessuno" and em["scelta_usata"] == "sobrino" and em["tentativi"] == [] and EM.avviso_fallback(em) is None
        assert "nessuno" in EM.testo_emissivita(em)[0] and EM.info_json(em)["catena"] == []


def test_auto_senza_raster_lst_non_chiama_nessuna_fonte(senza_rete):
    em = _prepara({"extra": {}, "avvisi": [], "anno": 2024}, _zone_AB(), "auto", clms=_esito_clms("x"), suolo=_suolo(), in_italia=True, motivo_assente="RUN_SENTINEL = False")
    assert em["stato"] == "sobrino" and em["motivo"].startswith("RUN_SENTINEL = False") and em["tentativi"] == []


def test_auto_nessuna_fonte_disponibile_resta_sobrino_con_elenco(senza_rete):
    def rete_assente(*a):
        raise EM.ErroreWorldCover("tassello N39E012 non raggiungibile (URLError)")
    em = _prepara(_ris(), _zone_AB(), "auto", clms=None, suolo=None, in_italia=None, scarica=rete_assente)
    assert em["stato"] == "sobrino" and em["offset"] == {} and [x["fonte"] for x in em["tentativi"]] == ["clms", "ispra", "worldcover"]
    assert all(x["esito"] == "non_disponibile" for x in em["tentativi"]) and "N39E012" in em["motivo"] and "nessuna fonte" in em["motivo"]
    assert EM.info_json(em)["tentativi"][2]["fonte"] == "worldcover" and "non applicata" in EM.avviso_fallback(em)


# ---------------------------------------------------------------- emissività per classe (EMISSIVITA_CLASSI = tabella, 13/12/2026)
def _scarica_classi(sinistra=50, destra=10):
    """Sorgente WorldCover finta: meta sinistra con la classe `sinistra`, destra con `destra` (un intero o una lista alternata per colonne di 10 m)."""
    def f(b, cache, riscarica, base):
        cl = np.zeros((60, 60), dtype="uint8")
        cl[:, :30] = sinistra
        d = np.atleast_1d(destra)
        for j in range(30, 60):
            cl[:, j] = d[(j - 30) % len(d)]
        return cl, Affine(10.0, 0, 500000.0, 0, -10.0, 4640000.0), CRS
    return f


def test_eps_non_costruito_media_sui_sottopixel_e_soglia():
    import edh_superfici as SU
    lst = _ris()["emissivita"]["lst"][0]
    cl = np.full((60, 60), 50, dtype="uint8")
    cl[:3, :3] = [[10, 10, 10], [30, 30, 30], [80, 80, 80]]       # primo pixel Landsat: 3 classi non costruite in parti uguali
    cl[:3, 3:6] = [[50, 50, 50], [50, 50, 50], [10, 50, 50]]      # secondo: un solo sotto-pixel di 9 non costruito (11 %)
    cl[:3, 6:9] = [[10, 50, 50], [50, 50, 50], [50, 50, 50]]      # terzo: un sotto-pixel su 9 (11 %): sopra la soglia del 10 %
    cl[:3, 9:12] = 60                                              # quarto: tutto suolo nudo
    cl[:3, 12:15] = 0                                              # quinto: nessun dato
    mappa = SU.eps_per_codice(SU.tabella_predefinita())
    eps, frac = EM.eps_non_costruito(cl, Affine(10.0, 0, 500000.0, 0, -10.0, 4640000.0), CRS, lst, CRS, mappa)
    v = eps.values[0]
    media = (mappa[10] + mappa[30] + mappa[80]) / 3
    assert v[0] == pytest.approx(media) and v[1] == pytest.approx(mappa[10]) and v[2] == pytest.approx(mappa[10])
    assert v[3] == pytest.approx(mappa[60]) and np.isnan(v[4])
    assert frac.values[0, 0] == pytest.approx(1.0) and frac.values[0, 1] == pytest.approx(1 / 9) and frac.values[0, 4] == 0.0
    sotto, _ = EM.eps_non_costruito(cl, Affine(10.0, 0, 500000.0, 0, -10.0, 4640000.0), CRS, lst, CRS, mappa, min_frac=0.2)
    assert np.isnan(sotto.values[0, 1]) and np.isnan(sotto.values[0, 2]) and sotto.values[0, 0] == pytest.approx(media)
    assert 50 not in mappa and set(mappa) == {10, 20, 30, 40, 60, 80, 90}                      # il costruito e le classi non tabulate non entrano


def test_formula_con_eps_base_e_invariata_senza():
    f = np.array([0.0, 0.5, 1.0, np.nan])
    base = np.array([0.988, np.nan, 0.98, 0.98])
    e = EM.emissivita_mista(f, 0.97, 0.964, base)
    assert e[0] == pytest.approx(0.988) and e[1] == pytest.approx(0.5 * 0.964 + 0.5 * 0.97) and e[2] == pytest.approx(0.964) and e[3] == pytest.approx(0.97)
    assert np.allclose(EM.emissivita_mista(f, 0.97), EM.emissivita_mista(f, 0.97, 0.964, None))
    assert EM.correggi_lst(40.0, 0.97, 0.0, 0.964, 0.988) < 40.0 < EM.correggi_lst(40.0, 0.97, 0.0, 0.964, 0.95)
    assert EM.correggi_lst(40.0, 0.97, 0.3) == pytest.approx(EM.correggi_lst(40.0, 0.97, 0.3, 0.964, None))


def test_prepara_classi_e_il_predefinito_e_cambia_solo_il_non_costruito():
    import inspect
    assert inspect.signature(EM.prepara).parameters["eps_classi"].default == "tabella"
    em = EM.prepara(_ris(), _zone_AB(), "worldcover", scarica=_scarica_classi(50, 10))
    t = em["tab"].set_index("zone_id")
    nessuna = _prepara(_ris(), _zone_AB(), "worldcover", scarica=_scarica_classi(50, 10))
    assert em["classi"]["stato"] == "ok" and em["classi"]["richiesto"] == "tabella" and em["classi"]["frac_pixel"] == pytest.approx(1.0) and EM.classi_attive(em)
    assert t.loc["A", "eps_nuova"] == pytest.approx(0.964) and t.loc["A", "delta_k"] == pytest.approx(nessuna["tab"].set_index("zone_id").loc["A", "delta_k"])   # costruito invariato
    assert t.loc["B", "eps_nuova"] == pytest.approx(0.988) and t.loc["B", "eps_classi"] == pytest.approx(0.988) and t.loc["B", "frac_eps_classi"] == pytest.approx(1.0)
    atteso = EM.correggi_lst(40.0, 0.97, 0.0, 0.964, 0.988) - 40.0
    assert em["offset"]["B"] == pytest.approx(atteso) and atteso < -0.5 and nessuna["offset"]["B"] == pytest.approx(0.0, abs=1e-12)
    assert t.loc["B", "delta_k_solo_costruito"] == pytest.approx(0.0, abs=1e-12) and t.loc["B", "delta_k_classi"] == pytest.approx(atteso)
    assert t.loc["B", "delta_k_classi_eps_bassa"] > t.loc["B", "delta_k"] > t.loc["B", "delta_k_classi_eps_alta"]     # alberi 0,983 / 0,988 / 0,992
    assert np.allclose(em["lst"][0].values[:, 10:], 40.0 + atteso) and np.allclose(em["lst"][0].values[:, :10], 40.0 + em["offset"]["A"])


def test_prepara_classi_miste_media_pesata_per_pixel():
    import edh_superfici as SU
    m = SU.eps_per_codice(SU.tabella_predefinita())
    em = EM.prepara(_ris(), _zone_AB(), "worldcover", scarica=_scarica_classi(50, [30, 80, 60]))
    atteso = (m[30] + m[80] + m[60]) / 3
    assert em["tab"].set_index("zone_id").loc["B", "eps_classi"] == pytest.approx(atteso)


def test_prepara_classi_nessuna_e_il_comportamento_precedente():
    a = EM.prepara(_ris(), _zone_AB(), "worldcover", scarica=_scarica_classi(50, 10), eps_classi="nessuna")
    b = EM.prepara(_ris(), _zone_AB(), "worldcover", scarica=_scarica_meta(30), eps_classi="nessuna")
    assert a["classi"]["stato"] == "non_richiesta" and not EM.classi_attive(a) and a["offset"]["B"] == pytest.approx(0.0, abs=1e-12) and b["offset"]["A"] == pytest.approx(a["offset"]["A"])
    assert "nessuna" in EM.testo_classi(a)[0] and "EMISSIVITA_CLASSI" in EM.testo_classi(a)[0]
    assert a["tab"]["delta_k_classi"].eq(0.0).all() and a["tab"]["delta_k_classi_eps_bassa"].isna().all()
    with pytest.raises(ValueError):
        EM.controlla_classi("boh")
    assert EM.prepara(_ris(), _zone_AB(), "worldcover", scarica=_scarica_classi(), eps_classi="boh")["stato"] == "sobrino"


def test_classi_con_fonte_clms_leggono_worldcover_una_volta_e_la_cache(tmp_path):
    import rasterio
    em0 = _prepara(_ris(), _zone_AB(), "auto", clms=_esito_clms(_imd_utm(tmp_path, 80, 20)), suolo=_suolo(), in_italia=True)
    assert em0["scelta_usata"] == "clms"
    chiamate = []
    sc = _scarica_classi(10, 10)

    def conta(*a):
        chiamate.append(a)
        return sc(*a)
    em = EM.prepara(_ris(), _zone_AB(), "auto", clms=_esito_clms(_imd_utm(tmp_path, 80, 20)), suolo=_suolo(), in_italia=True, scarica=conta, cache_dir=str(tmp_path / "c"))
    assert em["scelta_usata"] == "clms" and len(chiamate) == 1 and em["classi"]["da_cache"] is False and em["classi"]["stato"] == "ok"
    # ritaglio già in cache (WGS84, copre l'area): nessun download
    b = EM._bounds4326(_ris()["emissivita"]["lst"][0], CRS)
    cart = tmp_path / "c2" / "servizi" / "worldcover"
    cart.mkdir(parents=True)
    x0, y0, x1, y1 = b[0] - 0.01, b[1] - 0.01, b[2] + 0.01, b[3] + 0.01
    n = 200
    cl = np.full((n, n), 10, dtype="uint8")
    with rasterio.open(cart / "worldcover_v200_2021_prova.tif", "w", driver="GTiff", height=n, width=n, count=1, dtype="uint8", crs="EPSG:4326", transform=from_bounds(x0, y0, x1, y1, n, n), nodata=0) as dst:
        dst.write(cl, 1)

    def vietato(*a):
        raise AssertionError("download non atteso")
    em2 = EM.prepara(_ris(), _zone_AB(), "auto", clms=_esito_clms(_imd_utm(tmp_path, 80, 20)), suolo=_suolo(), in_italia=True, scarica=vietato, cache_dir=str(tmp_path / "c2"))
    assert em2["classi"]["da_cache"] is True and em2["classi"]["stato"] == "ok" and em2["tab"]["eps_classi"].notna().all()
    assert em2["tab"].set_index("zone_id").loc["A", "eps_classi"] == pytest.approx(0.988)       # tutto alberi in cache


def test_classi_worldcover_non_disponibile_resta_sobrino_dichiarato():
    def rete(*a):
        raise EM.ErroreWorldCover("tassello N39E012 non raggiungibile (URLError)")
    em = EM.prepara(_ris(), _zone_AB(), "ispra", suolo=_suolo(), in_italia=True, scarica=rete)
    assert em["scelta_usata"] == "ispra" and em["classi"]["stato"] == "non_disponibile" and "non disponibile" in em["classi"]["motivo"] and not EM.classi_attive(em)
    assert any("Emissività per classe" in a for a in em["avvisi"]) and "non applicata" in EM.testo_classi(em)[0]
    assert em["tab"]["delta_k_classi"].eq(0.0).all() and em["offset"]["A"] == pytest.approx(_prepara(_ris(), _zone_AB(), "ispra", suolo=_suolo(), in_italia=True)["offset"]["A"])


def test_classi_tutto_costruito_o_non_tabulato_resta_sobrino():
    em = EM.prepara(_ris(), _zone_AB(), "worldcover", scarica=_scarica_classi(50, 70))       # destra neve e ghiaccio: classe non tabulata
    assert em["classi"]["stato"] == "non_disponibile" and "nessun pixel" in em["classi"]["motivo"]
    assert em["offset"]["B"] == pytest.approx(0.0, abs=1e-12)


def test_classi_con_tabella_dell_utente_e_errore_chiaro(tmp_path):
    import edh_superfici as SU
    p = tmp_path / "t.csv"
    p.write_text("classe,albedo_basso,albedo_centro,albedo_alto,eps_basso,eps_centro,eps_alto,fonte,nota\nalberi,0.1,0.2,0.3,0.94,0.95,0.96,Misure proprie,test\n", encoding="utf-8")
    em = EM.prepara(_ris(), _zone_AB(), "worldcover", scarica=_scarica_classi(50, 10), tabella_file=str(p))
    assert em["tab"].set_index("zone_id").loc["B", "eps_classi"] == pytest.approx(0.95) and em["classi"]["tabella"] == "file dell'utente"
    p.write_text("classe,albedo_basso,albedo_centro,albedo_alto,eps_basso,eps_centro,eps_alto,fonte,nota\nalberi,0.9,0.2,0.3,,,,Fonte,\n", encoding="utf-8")
    with pytest.raises(SU.ErroreTabella):
        EM.prepara(_ris(), _zone_AB(), "worldcover", scarica=_scarica_classi(50, 10), tabella_file=str(p))


def test_classi_dichiarate_nel_testo_nel_manifest_e_nel_report(tmp_path):
    import json as _json
    import edh_report_emissivita as REM
    em = EM.prepara(_ris(), _zone_AB(), "worldcover", scarica=_scarica_classi(50, 10))
    testo = " ".join(EM.testo_emissivita(em))
    assert "EMISSIVITA_CLASSI = tabella" in testo and "ipotesi di progetto" in testo and "banda 31 di MODIS" in testo and "0,964" in testo
    info = EM.info_json(em)
    assert info["classi"]["attiva"] is True and info["classi"]["banda"] == EM.BANDA_CLASSI and "ipotesi" in info["classi"]["ipotesi"] and info["classi"]["stato"] == "ok"
    p = EM.aggiungi_al_manifest(str(tmp_path), em)
    man = _json.loads(p.read_text(encoding="utf-8"))["emissivita"]
    assert man["classi"]["attiva"] is True and "banda 31" in man["classi"]["ipotesi"] and "delta_k_classi" in man["zone"][0]
    tc = REM.tabella_classi(em)
    assert tc is not None and list(tc["Zona"]) == ["A", "B"] and tc.loc[1, "ε classi (non costruito)"] == "0,988"
    import docx
    doc = docx.Document()
    REM.add_section(doc, {"fig": 0}, 5, em, _zone_AB(), png_dir=str(tmp_path), basemap=False)
    t = "\n".join(p_.text for p_ in doc.paragraphs)
    assert "Emissività per classe di superficie" in t and "ipotesi di progetto" in t and "banda 10 di Landsat" in t and len(doc.tables) >= 2
    nessuna = EM.prepara(_ris(), _zone_AB(), "worldcover", scarica=_scarica_classi(50, 10), eps_classi="nessuna")
    assert REM.tabella_classi(nessuna) is None and EM.info_json(nessuna)["classi"]["attiva"] is False


def test_classi_nessuna_correzione_con_costruito_nessuno():
    em = EM.prepara(_ris(), _zone_AB(), "nessuno", scarica=_scarica_classi(50, 10))
    assert em["stato"] == "non_richiesto" and em["lst"] is None and not EM.classi_attive(em)


def test_classi_parziale_dove_worldcover_e_tutto_costruito_e_la_fonte_dice_di_no(tmp_path):
    em = EM.prepara(_ris(), _zone_AB(), "auto", clms=_esito_clms(_imd_utm(tmp_path, 80, 20)), suolo=_suolo(), in_italia=True, scarica=_scarica_classi(50, 10))
    t = em["tab"].set_index("zone_id")
    assert em["classi"]["stato"] == "parziale" and 0.4 < em["classi"]["frac_pixel"] < 0.6 and "sugli altri resta quella di Sobrino" in em["classi"]["motivo"]
    assert t.loc["A", "frac_eps_classi"] == 0.0 and t.loc["B", "frac_eps_classi"] == pytest.approx(1.0) and EM.classi_attive(em)
