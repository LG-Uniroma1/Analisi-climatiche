# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Test di edh_erba_acqua: quote per zona, distanza dall'acqua, anno «auto», cache, ripiego senza credenziali, strati e tabelle (raster sintetici e risposte simulate; CDSE non raggiunto)."""
from datetime import date

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import xarray as xr
from pyproj import CRS
from shapely.geometry import box

import edh_autodata as AD
import edh_erba_acqua as EA

CRS_UTM = CRS.from_epsg(32633)


def _da(arr, x0=700000.0, y0=4640000.0, res=10.0):
    h, w = arr.shape
    xs = x0 + (np.arange(w) + 0.5) * res
    ys = y0 - (np.arange(h) + 0.5) * res
    return xr.DataArray(np.asarray(arr, float), dims=("y", "x"), coords={"y": ys, "x": xs}, attrs={"crs": CRS_UTM})


def _zone(*boxes):
    return gpd.GeoDataFrame({"zone_id": [f"Z{i + 1}" for i in range(len(boxes))]}, geometry=[box(*b) for b in boxes], crs=32633)


# ---------------------------------------------------------------- erba
def test_erba_quota_per_zona_con_nodata():
    a = np.zeros((100, 100))
    a[:, :50] = 1                                   # metà sinistra erbacea
    a[0, :] = np.nan                                # una riga di nodata (1 %: la zona resta valida)
    z = _zone((700000, 4639000, 700500, 4640000), (700500, 4639000, 701000, 4640000))
    q = EA.erba_per_zona(_da(a), z, CRS_UTM)
    assert q.iloc[0] == pytest.approx(100.0) and q.iloc[1] == pytest.approx(0.0)


def test_erba_zona_con_troppi_nodata_e_nd():
    a = np.ones((100, 100))
    a[:60, :] = np.nan
    q = EA.erba_per_zona(_da(a), _zone((700000, 4639000, 701000, 4640000)), CRS_UTM)
    assert np.isnan(q.iloc[0])                      # 60 % di pixel validi (< 80 %): n.d., non zero


def test_erba_ignora_codici_diversi_da_0_e_1():
    a = np.ones((10, 10)) * 7
    q = EA.erba_per_zona(_da(a), _zone((700000, 4639900, 700100, 4640000)), CRS_UTM)
    assert np.isnan(q.iloc[0])


# ---------------------------------------------------------------- acqua
def test_maschera_acqua_classi():
    wl = _da(np.array([[0, 1, 2], [205, 253, np.nan]]))
    valido, acqua = EA.maschera_acqua(wl)
    assert valido.tolist() == [[True, True, True], [False, True, False]]
    assert acqua.tolist() == [[False, True, False], [False, True, False]]            # permanente + mare, non temporanea
    assert EA.maschera_acqua(wl, temporanea=True, mare=False)[1].tolist() == [[False, True, True], [False, False, False]]


def _scena():
    """Striscia d'acqua permanente nelle colonne 0-9 (x 700000-700100); due zone a 200-300 m e 700-800 m dalla striscia."""
    a = np.zeros((100, 100))
    a[:, :10] = 1
    z = _zone((700300, 4639500, 700400, 4639600), (700800, 4639500, 700900, 4639600))
    return _da(a), z


def test_distanze_esatte_tra_centri_di_pixel():
    wl, z = _scena()
    t, av = EA.acqua_per_zona(wl, z, CRS_UTM, raggio_m=500, margin_km=1.0)
    # zona 1: pixel con centro da x = 700305 a 700395; ultimo centro d'acqua x = 700095 -> distanza minima 210 m
    assert t["acqua_dist_min_m"].iloc[0] == pytest.approx(210.0)
    assert t["acqua_dist_media_m"].iloc[0] == pytest.approx(255.0)                  # media di 210..300 = 255
    assert t["acqua_entro_raggio_pct"].iloc[0] == pytest.approx(100.0)
    assert t["acqua_pct"].iloc[0] == pytest.approx(0.0)
    # zona 2: oltre il raggio di 500 m (distanza minima 710 m): distanze n.d., quota entro raggio 0 %
    assert np.isnan(t["acqua_dist_min_m"].iloc[1]) and np.isnan(t["acqua_dist_media_m"].iloc[1])
    assert t["acqua_entro_raggio_pct"].iloc[1] == pytest.approx(0.0)
    assert av == []


def test_media_troncata_al_raggio_e_minimo_nd_oltre():
    wl, z = _scena()
    t, _ = EA.acqua_per_zona(wl, z, CRS_UTM, raggio_m=250, margin_km=1.0)
    # distanze 210..300 con raggio 250: i pixel oltre 250 contano 250; entro il raggio solo quelli fino a 250 (5 colonne su 10)
    assert t["acqua_entro_raggio_pct"].iloc[0] == pytest.approx(50.0)
    assert t["acqua_dist_media_m"].iloc[0] == pytest.approx((210 + 220 + 230 + 240 + 250 + 5 * 250) / 10)
    assert t["acqua_dist_min_m"].iloc[0] == pytest.approx(210.0)


def test_zona_con_acqua_dentro_ha_distanza_minima_zero():
    wl, _ = _scena()
    z = _zone((700000, 4639500, 700200, 4639600))
    t, _ = EA.acqua_per_zona(wl, z, CRS_UTM, raggio_m=500, margin_km=1.0)
    assert t["acqua_dist_min_m"].iloc[0] == 0.0 and t["acqua_pct"].iloc[0] == pytest.approx(50.0)


def test_senza_acqua_nell_area_distanze_nd_e_quota_zero():
    z = _zone((700300, 4639500, 700400, 4639600))
    t, av = EA.acqua_per_zona(_da(np.zeros((100, 100))), z, CRS_UTM, margin_km=1.0)
    assert t["acqua_pct"].iloc[0] == 0.0
    assert np.isnan(t["acqua_dist_min_m"].iloc[0]) and any("nessun pixel d'acqua" in a for a in av)


def test_nuvole_non_contano_come_acqua_ne_come_validi():
    a = np.zeros((10, 10))
    a[:5, :] = 205
    a[5:, :2] = 1
    t, _ = EA.acqua_per_zona(_da(a), _zone((700000, 4639900, 700100, 4640000)), CRS_UTM, margin_km=1.0)
    assert np.isnan(t["acqua_pct"].iloc[0])                                          # 50 % di pixel validi: n.d.


def test_raggio_ridotto_al_margine():
    r, av = EA.raggio_effettivo(2000, 1.0)
    assert r == 1000.0 and "margine" in av
    assert EA.raggio_effettivo(500, 1.0) == (500.0, None)
    with pytest.raises(ValueError):
        EA.raggio_effettivo(0, 1.0)


# ---------------------------------------------------------------- tabelle e strati
def test_aggiungi_a_zone_sintesi_e_strati():
    wl, z = _scena()
    her = _da(np.ones((100, 100)))
    tab, _ = EA.calcola(her, wl, z, CRS_UTM, CRS_UTM, margin_km=1.0)
    zz = EA.aggiungi_a_zone(z, tab, {"stato": "completo"})
    assert set(EA.COLONNE) <= set(zz.columns) and zz.attrs["erba_acqua_stato"]["stato"] == "completo"
    s = EA.sintesi_valori(zz)
    assert list(s.columns) == ["Indicatore", "Zone con dato", "Min", "Mediana", "Media", "Max"] and len(s) == 5
    sl = EA.strati_zone(zz)
    assert {l["key"] for l in sl} >= {"erba_pct", "acqua_pct"} and all(l["label"] == EA.ETICHETTE[l["key"]] for l in sl)
    da, _ = EA.strato_acqua(wl, CRS_UTM)
    assert np.nansum(da.values == 100) == 1000 and np.isnan(da.values[:, 20:]).all()


def test_colonne_senza_valori_non_si_aggiungono():
    z = _zone((700000, 4639900, 700100, 4640000))
    tab, _ = EA.calcola(None, None, z)
    zz = EA.aggiungi_a_zone(z, tab)
    assert not any(c in zz.columns for c in EA.COLONNE) and EA.disponibili(zz) == []


def test_etichette_descrizioni_e_unita_coerenti():
    import edh_descrizioni as DD
    import edh_labels as LB
    for c in EA.COLONNE:
        assert LB.indicator_label(c) == EA.ETICHETTE[c] != c
        assert DD.descrizione(c)
        assert EA.UNITA[c] in ("%", "m")
    assert EA.ERBA_PESO_SUOLO_VERDE < 0.30


# ---------------------------------------------------------------- dati: anno auto, cache, ripiego
class _Resp:
    def __init__(self, status=200, payload=None, content=b""):
        self.status_code, self._p, self.content, self.text, self.headers = status, payload, content, "", {}

    def json(self):
        return self._p


class _Sess:
    def __init__(self, ultimo=2024):
        self.calls, self.ultimo = [], ultimo

    def post(self, url, **kw):
        self.calls.append((url, kw))
        if url == AD.CDSE_CATALOG_URL:
            anno = int(kw["json"]["datetime"][:4])
            return _Resp(200, {"features": [{"id": "x"}] if anno <= self.ultimo else []})
        return _Resp(200, {}, b"tiff")


def _zone4326():
    return gpd.GeoDataFrame({"zone_id": ["Z1", "Z2"]}, geometry=[box(12.400, 41.800, 12.402, 41.802), box(12.404, 41.800, 12.406, 41.802)], crs=4326)


def _finto_tiff(monkeypatch):
    def leggi(content):
        leggi.chiamate += 1
        shape = leggi.shape
        arr = np.zeros(shape, dtype="uint8")
        arr[:, : shape[1] // 2] = 1                  # HER: 1 a sinistra; WL: 1 = acqua permanente a sinistra
        return arr
    leggi.chiamate, leggi.shape = 0, None
    orig = AD.plan_tiles

    def plan(bounds, res=10.0, max_px=AD.MAX_TILE_PX):
        out = orig(bounds, res, max_px)
        leggi.shape = (out[4][0][3], out[4][0][2])
        return out
    monkeypatch.setattr(AD, "plan_tiles", plan)
    monkeypatch.setattr(AD, "_read_tiff", leggi)
    return leggi


def test_esegui_anno_auto_dal_catalogo_e_seconda_esecuzione_dalla_cache(monkeypatch, tmp_path):
    leggi = _finto_tiff(monkeypatch)
    s = _Sess(ultimo=2024)
    r = EA.esegui(_zone4326(), cache_dir=tmp_path, token="tok", margin_km=0.1, session=s, sleep=lambda t: None)
    m = r["meta"]
    assert m["stato"] == "completo" and m["erba"]["anno"] == 2024 and m["acqua"]["anno"] == 2024 and m["erba"]["origine_anno"] == "catalogo"
    assert set(EA.COLONNE) <= set(r["zones"].columns) and r["strati"].keys() == {"erba", "acqua"}
    assert 0 < r["tab"]["erba_pct"].iloc[0] <= 100
    n = len(s.calls)
    # seconda esecuzione senza credenziali: raster dalla cache, nessuna richiesta, anno = ultimo in cache
    r2 = EA.esegui(_zone4326(), cache_dir=tmp_path, token=None, margin_km=0.1, session=s, sleep=lambda t: None)
    assert len(s.calls) == n and r2["meta"]["stato"] == "completo" and r2["meta"]["erba"]["origine_anno"] == "cache"
    pd.testing.assert_frame_equal(r["tab"], r2["tab"])
    # margine piu piccolo: il raster contenitore in cache basta
    r3 = EA.esegui(_zone4326(), cache_dir=tmp_path, token=None, margin_km=0.05, session=s, sleep=lambda t: None)
    assert len(s.calls) == n and r3["meta"]["stato"] == "completo"


def test_esegui_anno_indicato_non_interroga_il_catalogo(monkeypatch, tmp_path):
    _finto_tiff(monkeypatch)
    s = _Sess()
    r = EA.esegui(_zone4326(), cache_dir=tmp_path, token="tok", anno_erba=2023, anno_acqua=2021, margin_km=0.1, session=s, sleep=lambda t: None)
    assert r["meta"]["erba"]["anno"] == 2023 and r["meta"]["acqua"]["anno"] == 2021
    assert all(u != AD.CDSE_CATALOG_URL for u, _ in s.calls)
    assert any(kw["json"]["input"]["data"][0]["type"] == f"byoc-{EA.HRWL_COLLECTION}" for _, kw in s.calls)


def test_esegui_senza_credenziali_ne_cache_e_nd_senza_rete(tmp_path):
    s = _Sess()
    r = EA.esegui(_zone4326(), cache_dir=tmp_path, token=None, margin_km=0.1, session=s, sleep=lambda t: None)
    assert r["meta"]["stato"] == "non_eseguito" and s.calls == []
    assert len(r["meta"]["avvisi"]) == 2 and all("n.d." in a for a in r["meta"]["avvisi"])
    assert not any(c in r["zones"].columns for c in EA.COLONNE) and r["tab"].isna().all(axis=None)


def test_esegui_errore_http_non_solleva(monkeypatch, tmp_path):
    class Sess403:
        def post(self, url, **kw):
            return _Resp(403 if url != AD.CDSE_CATALOG_URL else 200, {"features": [{"id": "x"}]})
    r = EA.esegui(_zone4326(), cache_dir=tmp_path, token="tok", margin_km=0.1, session=Sess403(), sleep=lambda t: None)
    assert r["meta"]["stato"] == "non_eseguito" and any("403" in a for a in r["meta"]["avvisi"])


def test_esegui_solo_erba_se_acqua_fallisce(monkeypatch, tmp_path):
    leggi = _finto_tiff(monkeypatch)
    class SessMista(_Sess):
        def post(self, url, **kw):
            if url == AD.CDSE_PROCESS_URL and kw["json"]["input"]["data"][0]["type"].endswith(EA.HRWL_COLLECTION):
                return _Resp(500)
            return super().post(url, **kw)
    r = EA.esegui(_zone4326(), cache_dir=tmp_path, token="tok", margin_km=0.1, session=SessMista(), sleep=lambda t: None)
    assert r["meta"]["stato"] == "parziale" and "erba_pct" in r["zones"].columns and "acqua_pct" not in r["zones"].columns


# ---------------------------------------------------------------- prima prova in Colab: catalogo 406 e anni senza pixel
class _SessVuota(_Sess):
    """Il servizio risponde con tutti i pixel nodata (255) quando l'anno o la finestra richiesti non contengono dati."""
    def __init__(self, ha_dati, **kw):
        super().__init__(**kw)
        self.ha_dati = ha_dati

    def post(self, url, **kw):
        if url == AD.CDSE_PROCESS_URL:
            self.calls.append((url, kw))
            d = kw["json"]["input"]["data"][0]
            tipo = "acqua" if d["type"].endswith(EA.HRWL_COLLECTION) else "erba"
            tr = d["dataFilter"]["timeRange"]
            return _Resp(200, {}, b"pieno" if self.ha_dati(tipo, tr["from"][:10], tr["to"][:4]) else b"vuoto")
        return super().post(url, **kw)


def _finto_tiff_vuoto(monkeypatch):
    leggi = _finto_tiff(monkeypatch)
    pieno = leggi

    def leggi2(content):
        a = pieno(content)
        return np.full(a.shape, 255, dtype="uint8") if content == b"vuoto" else a
    monkeypatch.setattr(AD, "_read_tiff", leggi2)


def test_catalogo_senza_accept_json_che_dava_406(monkeypatch):
    s = _Sess(ultimo=2024)
    r = AD.ultimo_anno_collezione(_zone4326(), EA.HER_COLLECTION, "tok", session=s, margin_km=0.1, anno_min=2017, sleep=lambda t: None)
    cat = [kw for u, kw in s.calls if u == AD.CDSE_CATALOG_URL]
    assert cat and all("application/json" not in kw["headers"].get("Accept", "") for kw in cat) and r["origine"] == "catalogo" and r["anno"] == 2024


def test_erba_anno_senza_pixel_ripiega_sull_anno_precedente_dichiarato(monkeypatch, tmp_path):
    _finto_tiff_vuoto(monkeypatch)
    s = _SessVuota(lambda tipo, da, a: int(a) <= 2024 or tipo == "acqua")
    r = EA.esegui(_zone4326(), cache_dir=tmp_path, token="tok", anno_erba=2026, margin_km=0.1, session=s, sleep=lambda t: None)
    assert r["meta"]["erba"]["anno"] == 2024 and "senza pixel validi per: 2026, 2025" in r["meta"]["erba"]["dettaglio_anno"]
    assert "erba_pct" in r["zones"].columns


def test_erba_senza_dati_in_nessun_anno_e_nd_con_motivo(monkeypatch, tmp_path):
    _finto_tiff_vuoto(monkeypatch)
    s = _SessVuota(lambda tipo, da, a: False)
    r = EA.esegui(_zone4326(), cache_dir=tmp_path, token="tok", anno_erba=2025, anno_acqua=2024, margin_km=0.1, session=s, sleep=lambda t: None)
    assert r["meta"]["stato"] == "non_eseguito" and any("provati: 2025, 2024, 2023, 2022" in a for a in r["meta"]["avvisi"])
    assert any("provati: 2024, 2024 (finestra dal 2016-09-01), 2021, 2021 (finestra dal 2016-09-01)" in a for a in r["meta"]["avvisi"])


def test_acqua_usa_la_finestra_ampia_se_la_data_del_prodotto_non_e_nell_anno(monkeypatch, tmp_path):
    _finto_tiff_vuoto(monkeypatch)
    s = _SessVuota(lambda tipo, da, a: tipo == "erba" or da == EA.FINESTRA_AMPIA_DA)
    r = EA.esegui(_zone4326(), cache_dir=tmp_path, token="tok", anno_acqua=2025, margin_km=0.1, session=s, sleep=lambda t: None)
    a = r["meta"]["acqua"]
    assert r["meta"]["stato"] == "completo" and a["anno"] == 2024 and a["finestra_da"] == "2016-09-01" and "finestra temporale dal 2016-09-01" in a["dettaglio_anno"]
    # il raster con finestra ampia e in cache e si ritrova senza credenziali
    r2 = EA.esegui(_zone4326(), cache_dir=tmp_path, token=None, margin_km=0.1, session=s, sleep=lambda t: None)
    assert r2["meta"]["acqua"]["anno"] == 2024


def test_acqua_con_anno_nella_finestra_standard_non_usa_quella_ampia(monkeypatch, tmp_path):
    _finto_tiff_vuoto(monkeypatch)
    s = _SessVuota(lambda tipo, da, a: True)
    r = EA.esegui(_zone4326(), cache_dir=tmp_path, token="tok", anno_acqua=2025, margin_km=0.1, session=s, sleep=lambda t: None)
    assert r["meta"]["acqua"]["anno"] == 2024 and "finestra_da" not in r["meta"]["acqua"]


# ---------------------------------------------------------------- uso nel modello a sotto-indici e nelle mappe
def _tab_ea(z):
    n = len(z)
    return pd.DataFrame({"erba_pct": np.linspace(5, 60, n), "acqua_pct": np.linspace(0, 10, n)}, index=pd.Index(z["zone_id"].astype(str), name="zone_id"))


def _val(z, cfg=None):
    import warnings
    import edh_rischio_sottoindici as M
    from test_rischio_sottoindici import sint_res
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return M.calcola_rischio_multi(z, *sint_res(), config=cfg)


def test_parametri_validazione_e_da_namespace():
    import edh_rischio_sottoindici as M
    assert EA.parametri_modello() == {"peso_erba_suolo_verde": 0.15} and EA.ERBA_PESO_SUOLO_VERDE == 0.15
    assert "erba" not in M.config_predefinita() and "erba" not in M.da_namespace({})
    assert M.da_namespace({"ERBA_PESO_SUOLO_VERDE": 0.2})["erba"] == {"peso_erba_suolo_verde": 0.2}
    for v in (-0.1, "x"):
        with pytest.raises(ValueError):
            M.da_namespace({"ERBA_PESO_SUOLO_VERDE": v})


def test_erba_in_suolo_verde_descrittivo_non_cambia_il_rischio():
    import edh_rischio_sottoindici as M
    from test_rischio_sottoindici import sint_zone
    z = sint_zone()
    ze = EA.aggiungi_a_zone(z, _tab_ea(z))
    base, con = _val(z), _val(ze)
    for c in ("H_storico", "H_futuro", "E", "V", "R_storico", "R_futuro"):
        assert con[c].tolist() == pytest.approx(base[c].tolist()), c              # E, V e rischio invariati: l'erba e solo nel sotto-indice descrittivo
    assert con["SI_suolo_verde"].tolist() != base["SI_suolo_verde"].tolist() and "erba_pct" not in con.attrs["ev_spec"]
    cfg = M.config_predefinita()
    cfg["erba"] = EA.parametri_modello(0.0)
    assert _val(ze, cfg)["SI_suolo_verde"].tolist() == pytest.approx(base["SI_suolo_verde"].tolist(), nan_ok=True)    # peso 0: sotto-indice come senza erba
    cfg["erba"] = EA.parametri_modello(0.30)
    assert _val(ze, cfg)["SI_suolo_verde"].tolist() != con["SI_suolo_verde"].tolist()


def test_erba_e_ndvi_hanno_pesi_separati_nel_sotto_indice():
    import edh_sentinel_analisi as SN
    import edh_rischio_sottoindici as M
    from test_rischio_sottoindici import sint_zone
    from test_sentinel_analisi import _tab as tab_sat
    z = sint_zone()
    zz = EA.aggiungi_a_zone(SN.aggiungi_a_zone(z, tab_sat(z)), _tab_ea(z))
    cfg = M.config_predefinita()
    cfg["sentinel"] = SN.parametri_modello(peso_ndvi_suolo_verde=0.0)
    solo_erba = _val(zz, cfg)["SI_suolo_verde"].tolist()
    cfg["erba"] = EA.parametri_modello(0.0)
    nessuno = _val(zz, cfg)["SI_suolo_verde"].tolist()
    assert solo_erba != nessuno and _val(zz)["SI_suolo_verde"].tolist() not in (solo_erba, nessuno)


def test_tabella_pesi_riporta_l_erba_con_la_nota_di_sovrapposizione():
    import edh_pesi_modello as PM
    import edh_rischio_sottoindici as M
    t = PM.tabella_pesi_modello(M.da_namespace({"ERBA_PESO_SUOLO_VERDE": 0.15}))
    r = t[t["Parametro"] == "ERBA_PESO_SUOLO_VERDE"].iloc[0]
    g = t[t["Gruppo"] == r["Gruppo"]]
    assert r["Voce"] == "Copertura erbacea (Copernicus HER)" and r["Peso"] == 0.15 and "NDVI" in r["Nota"] and abs(g["Quota normalizzata"].sum() - 1.0) < 1e-9
    assert "ERBA_PESO_SUOLO_VERDE" in PM.tabella_pesi_modello(M.config_predefinita())["Parametro"].tolist()


def test_config_sezione_5f_validazione_e_predefiniti():
    import edh_config as CFG
    assert CFG.predefiniti("5f") == {"ERBA_ANNO": "auto", "ACQUA_ANNO": "auto", "RAGGIO_ACQUA_M": 500, "ACQUA_TEMPORANEA": False, "ACQUA_MARE": True}
    assert CFG.predefiniti("pesi")["ERBA_PESO_SUOLO_VERDE"] == 0.15
    for n, v in (("ERBA_ANNO", "ieri"), ("ACQUA_ANNO", 1999), ("RAGGIO_ACQUA_M", 0), ("ACQUA_MARE", "si")):
        g = dict(CFG.predefiniti("5f"), **{n: v})
        with pytest.raises(Exception, match=n):
            CFG.applica(g, "5f", mostra=False)


def test_strati_extra_nella_mappa_di_esposizione():
    import edh_mappe_esposizione as ME
    wl, z = _scena()
    her = _da(np.ones((100, 100)))
    strati = {"erba": EA.strato_erba(her, CRS_UTM), "acqua": EA.strato_acqua(wl, CRS_UTM)}
    st = ME.prepara_strati(z, strati, max_px=60)
    assert st["errori"] == [] and st["erba"]["nome"] == "Copertura erbacea (Copernicus HER)" and st["acqua"]["cmap"] == "Blues"
    assert ME.disponibilita(st)["erba"] and ME.disponibilita(st)["acqua"] and "erba" not in ME.disponibilita(ME.prepara_strati(z, None))
    spec = ME.spec_mappa(st)
    assert {"erba", "acqua"} <= {r["id"] for r in spec["raster"]}
    assert all(r["legenda"]["tipo"] == "gradiente" for r in spec["raster"] if r["id"] in ("erba", "acqua"))


def test_strati_zone_per_la_mappa_7b():
    wl, z = _scena()
    tab, _ = EA.calcola(_da(np.ones((100, 100))), wl, z, CRS_UTM, CRS_UTM, margin_km=1.0)
    zz = EA.aggiungi_a_zone(z, tab)
    sl = EA.strati_zone(zz)
    assert [l["key"] for l in sl] == [c for c in EA.COLONNE if c in zz.columns]
    for l in sl:
        assert l["unit"] == EA.UNITA[l["key"]] and len(l["values"]) == len(zz) and l["lo"] <= l["hi"]
    assert EA.strati_zone(z) == []


def test_barre_per_zona_con_molte_zone_e_report_indicatori(tmp_path):
    import edh_report_indicatori as RI
    import edh_figure as F
    z = gpd.GeoDataFrame({"zone_id": [f"Z{i}" for i in range(60)], "erba_pct": np.linspace(1, 90, 60)}, geometry=[box(700000 + 10 * i, 4639000, 700008 + 10 * i, 4639100) for i in range(60)], crs=32633)
    p = RI.grafico_barre(EA, z, "erba_pct", tmp_path / "b.png", dpi=50)
    m = F.leggi_meta(p)
    assert p.exists() and "prime 40 zone" in m["titolo"] and m["tipo"] == "grafico"
    assert RI.grafico_barre(EA, z, "acqua_pct", tmp_path / "x.png") is None and RI.mappa_png(EA, z, "acqua_pct", tmp_path / "y.png") is None
    t = RI.tabella_indicatore(EA, z, "erba_pct")
    assert t.iloc[0].tolist() == ["Copertura erbacea [%]", "60", "1,00", "45,50", "45,50", "90,00"]
    assert RI.intervallo(EA, "erba_pct", [3.0, 7.0]) == (0.0, 100.0) and RI.intervallo(EA, "acqua_dist_min_m", [3.0, 7.0]) == (3.0, 7.0)
