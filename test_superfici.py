# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Tabella di albedo ed emissività per classe di superficie (edh_superfici, Fase 1 di docs/INDAGINE_ALBEDO_EMISSIVITA.md): valori predefiniti e derivazione dell'emissività da MODIS,
file dell'utente (CSV e JSON), frazioni di classe per zona da un raster WorldCover sintetico, ritaglio in cache senza secondo download, composizione con l'albedo di Sentinel-2 e del modello,
banda della Tmr, testi, manifest, strati e sezione del report. Nessuna rete: tasselli e dati sintetici."""
import json

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import rasterio
import xarray as xr
from rasterio.transform import Affine
from shapely.geometry import box

import edh_albedo as AL
import edh_emissivita as EM
import edh_quota_serie as QS
import edh_risk_sun as S
import edh_superfici as SU

TR = Affine(0.001, 0, 12.40, 0, -0.001, 41.90)       # pixel di 0,001 gradi, angolo nord-ovest in (12,40; 41,90)


def _raster():
    """100 x 150: colonne 0-49 alberi (righe 0-49) e costruito (righe 50-99); colonne 50-99 acqua; colonne 100-149 neve (non tabulata)."""
    c = np.zeros((100, 150), dtype="uint8")
    c[:50, :50] = 10
    c[50:, :50] = 50
    c[:, 50:100] = 80
    c[:, 100:] = 70
    return c


def _zone4326():
    return gpd.GeoDataFrame({"zone_id": ["A", "B", "C", "E"]},
                            geometry=[box(12.400, 41.800, 12.450, 41.900), box(12.450, 41.800, 12.500, 41.900), box(12.500, 41.800, 12.550, 41.900), box(13.0, 43.0, 13.1, 43.1)], crs=4326)


def _tassello(d, lat_sw, lon_sw, classi, n=360):
    arr = classi(n) if callable(classi) else np.full((n, n), classi, dtype="uint8")
    res = 3.0 / n
    with rasterio.open(f"{d}/ESA_WorldCover_10m_2021_v200_{EM.nome_tassello(lat_sw, lon_sw)}_Map.tif", "w", driver="GTiff", height=n, width=n, count=1, dtype="uint8",
                       crs="EPSG:4326", transform=Affine(res, 0, lon_sw, 0, -res, lat_sw + 3)) as dst:
        dst.write(np.asarray(arr, dtype="uint8"), 1)


# ---------------------------------------------------------------- tabella predefinita
def test_tabella_predefinita_valori_ordine_e_fonti():
    t = SU.tabella_predefinita()
    assert list(t.index) == list(SU.CLASSI) and len(t) == 6
    atteso = {"alberi": (0.10, 0.175, 0.25), "arbusti": (0.15, 0.225, 0.30), "prato_coltivo": (0.15, 0.205, 0.26), "costruito": (0.10, 0.15, 0.27), "suolo_nudo": (0.15, 0.25, 0.35), "acqua": (0.02, 0.06, 0.10)}
    for c, (lo, ce, hi) in atteso.items():
        assert (t.loc[c, "alb_basso"], t.loc[c, "alb_centro"], t.loc[c, "alb_alto"]) == pytest.approx((lo, ce, hi))
    for c in SU.CLASSI:
        r = t.loc[c]
        assert r["alb_basso"] <= r["alb_centro"] <= r["alb_alto"] and r["eps_basso"] <= r["eps_centro"] <= r["eps_alto"] and 0.9 < r["eps_basso"] and r["eps_alto"] < 1.0
        assert r["alb_fonte"] and r["alb_nota"] and r["eps_fonte"] and r["eps_nota"] and r["stato_alb"] and r["stato_eps"] and r["origine"] == "predefinita"
    assert "Stewart" in t.loc["alberi", "alb_fonte"] and "LBL" in t.loc["costruito", "alb_fonte"] or "Bretz" in t.loc["costruito", "alb_fonte"]
    # il costruito ha l'emissività di progetto della LST, invariata
    assert (t.loc["costruito", "eps_basso"], t.loc["costruito", "eps_centro"], t.loc["costruito", "eps_alto"]) == (EM.EPS_COSTRUITO_MIN, EM.EPS_COSTRUITO, EM.EPS_COSTRUITO_MAX) == (0.956, 0.964, 0.972)
    # l'acqua ora è letta su fonte (MODIS: 0,992 ± 0,0049), le classi con associazione IGBP-WorldCover incerta sono dichiarate ipotesi
    assert (t.loc["acqua", "eps_basso"], t.loc["acqua", "eps_centro"], t.loc["acqua", "eps_alto"]) == (0.987, 0.992, 0.997) and not t.loc["acqua", "ipotesi_eps"]
    assert t.loc[["arbusti", "prato_coltivo", "suolo_nudo"], "ipotesi_eps"].all() and not t.loc["alberi", "ipotesi_eps"]
    assert all("«" in t.loc[c, "eps_nota"] for c in ("alberi", "acqua"))


def test_eps_da_modis_arrotonda_verso_l_esterno_e_usa_la_media():
    nomi = ("water surface",)
    lo, ce, hi = SU.eps_da_modis(nomi)
    e, r = SU.MODIS_B31["water surface"]
    assert lo <= e - r + 1e-12 and hi >= e + r - 1e-12 and ce == round(e, 3) and (e - r) - lo < 0.001 and hi - (e + r) < 0.001
    lo2, ce2, hi2 = SU.eps_da_modis(tuple(SU.EPS_CLASSI_MODIS["alberi"]))
    assert lo2 < ce2 < hi2 and ce2 == pytest.approx(np.mean([SU.MODIS_B31[n][0] for n in SU.EPS_CLASSI_MODIS["alberi"]]), abs=5e-4)


def test_codici_worldcover_senza_sovrapposizioni_e_non_tabulati():
    tutti = [k for ks in SU.CODICI.values() for k in ks]
    assert len(tutti) == len(set(tutti)) and set(tutti).isdisjoint(SU.CODICI_NON_TABULATI) and set(SU.CODICI_NON_TABULATI) == {70, 95, 100}
    assert set(tutti) | set(SU.CODICI_NON_TABULATI) == {10, 20, 30, 40, 50, 60, 70, 80, 90, 95, 100}


# ---------------------------------------------------------------- tabella dell'utente
INTESTAZIONE = "classe,albedo_basso,albedo_centro,albedo_alto,eps_basso,eps_centro,eps_alto,fonte,nota\n"


def test_carica_tabella_csv_sostituisce_solo_le_classi_presenti(tmp_path):
    p = tmp_path / "t.csv"
    p.write_text(INTESTAZIONE + "costruito,0.30,0.40,0.50,0.90,0.93,0.95,Misure del Comune 2025,tetti chiari\nacqua,0.03,0.05,0.08,,,,Rapporto interno,solo albedo\n", encoding="utf-8")
    t, info = SU.carica_tabella(str(p))
    pre = SU.tabella_predefinita()
    assert info["origine"] == "file" and len(info["sha256"]) == 64 and info["classi_sostituite"] == ["costruito", "acqua"]
    assert (t.loc["costruito", "alb_basso"], t.loc["costruito", "alb_centro"], t.loc["costruito", "alb_alto"]) == (0.30, 0.40, 0.50)
    assert t.loc["costruito", "alb_fonte"] == "Misure del Comune 2025" and t.loc["costruito", "alb_nota"] == "tetti chiari" and t.loc["costruito", "origine"] == "file utente"
    assert "non verificati" in t.loc["costruito", "stato_alb"]
    assert t.loc["acqua", "eps_centro"] == pre.loc["acqua", "eps_centro"] and t.loc["acqua", "alb_centro"] == 0.05      # emissività non indicata: resta quella predefinita
    assert t.loc["alberi", "alb_centro"] == pre.loc["alberi", "alb_centro"] and t.loc["alberi", "origine"] == "predefinita"
    assert any("0,964" in a for a in info["avvisi"])                                                                      # emissività del costruito: solo informativa
    # lo stesso contenuto in JSON (lista e dizionario) dà gli stessi valori
    righe = [dict(classe="costruito", albedo_basso=0.3, albedo_centro=0.4, albedo_alto=0.5, eps_basso=0.9, eps_centro=0.93, eps_alto=0.95, fonte="Misure del Comune 2025", nota="tetti chiari")]
    pj = tmp_path / "t.json"
    pj.write_text(json.dumps(righe), encoding="utf-8")
    assert SU.carica_tabella(str(pj))[0].loc["costruito", "alb_centro"] == 0.4
    pd_ = tmp_path / "d.json"
    pd_.write_text(json.dumps({"classi": {"costruito": {k: v for k, v in righe[0].items() if k != "classe"}}}), encoding="utf-8")
    assert SU.carica_tabella(str(pd_))[0].loc["costruito", "eps_centro"] == 0.93
    # senza file: predefinita
    t0, i0 = SU.carica_tabella(None)
    assert i0["origine"] == "predefinita" and t0.equals(pre) and SU.carica_tabella("  ")[1]["origine"] == "predefinita"


@pytest.mark.parametrize("riga, atteso", [
    ("tetti,0.1,0.2,0.3,,,,Fonte,", "sconosciuta"),
    ("costruito,0.1,0.2,0.3,,,,,nota", "obbligatoria"),
    ("costruito,0.1,0.2,1.3,,,,Fonte,", "tra 0.0 e 1.0"),
    ("costruito,0.4,0.2,0.5,,,,Fonte,", "basso <= centro <= alto"),
    ("costruito,0.1,0.2,,,,,Fonte,", "tutti e tre"),
    ("costruito,x,0.2,0.3,,,,Fonte,", "non è un numero"),
    ("costruito,,,,,,,Fonte,", "nessun valore"),
    ("costruito,0.1,0.2,0.3,0.2,0.5,0.9,Fonte,", "emissività deve stare"),
])
def test_carica_tabella_errori_sono_dichiarati(tmp_path, riga, atteso):
    p = tmp_path / "t.csv"
    p.write_text(INTESTAZIONE + riga + "\n", encoding="utf-8")
    with pytest.raises(SU.ErroreTabella, match=atteso):
        SU.carica_tabella(str(p))


def test_carica_tabella_file_assente_estensione_e_classe_ripetuta(tmp_path):
    with pytest.raises(SU.ErroreTabella, match="non esiste"):
        SU.carica_tabella(str(tmp_path / "no.csv"))
    p = tmp_path / "t.xlsx"
    p.write_text("x", encoding="utf-8")
    with pytest.raises(SU.ErroreTabella, match="estensione"):
        SU.carica_tabella(str(p))
    q = tmp_path / "r.csv"
    q.write_text(INTESTAZIONE + "acqua,0.03,0.05,0.08,,,,F,\nacqua,0.03,0.05,0.08,,,,F,\n", encoding="utf-8")
    with pytest.raises(SU.ErroreTabella, match="ripetuta"):
        SU.carica_tabella(str(q))
    v = tmp_path / "v.csv"
    v.write_text(INTESTAZIONE, encoding="utf-8")
    with pytest.raises(SU.ErroreTabella, match="nessuna riga|non contiene"):
        SU.carica_tabella(str(v))


# ---------------------------------------------------------------- frazioni di classe per zona
def test_frazioni_zone_su_raster_sintetico():
    fr = SU.frazioni_zone(_raster(), TR, "EPSG:4326", _zone4326()).set_index("zone_id")
    a, b, c, e = fr.loc["A"], fr.loc["B"], fr.loc["C"], fr.loc["E"]
    assert a["n_pixel"] == 5000 and a["f_alberi"] == pytest.approx(0.5) and a["f_costruito"] == pytest.approx(0.5) and a["f_acqua"] == 0 and a["usata"] and a["frac_dato"] == 1.0
    assert b["f_acqua"] == pytest.approx(1.0) and b["usata"] and b["f_non_tabulata"] == 0
    assert c["f_non_tabulata"] == pytest.approx(1.0) and not c["usata"] and c["frac_tabulata"] == 0                   # solo neve: niente tabella
    assert e["n_pixel"] == 0 and not e["usata"] and e["frac_dato"] == 0                                                # fuori dal raster
    for z in (a, b):
        assert sum(z[f"f_{k}"] for k in SU.CLASSI) + z["f_non_tabulata"] == pytest.approx(1.0)


def test_frazioni_zone_non_tabulata_senza_dato_e_zona_piccola():
    c = np.zeros((100, 100), dtype="uint8")
    c[:, :60] = 30          # prato
    c[:, 60:80] = 70        # neve
    # colonne 80-99: senza dato (0)
    z = gpd.GeoDataFrame({"zone_id": ["M", "P", "N"]}, geometry=[box(12.400, 41.800, 12.500, 41.900), box(12.4101, 41.8501, 12.4103, 41.8503), box(12.480, 41.800, 12.500, 41.900)], crs=4326)
    fr = SU.frazioni_zone(c, TR, "EPSG:4326", z).set_index("zone_id")
    m = fr.loc["M"]
    assert m["frac_dato"] == pytest.approx(0.8) and m["f_prato_coltivo"] == pytest.approx(0.75) and m["f_non_tabulata"] == pytest.approx(0.25)
    assert m["frac_tabulata"] == pytest.approx(0.6) and m["usata"]                                                      # 60 % dei pixel della zona: sopra la soglia del 50 %
    assert fr.loc["P", "n_pixel"] == 1 and "più vicino" in fr.loc["P", "metodo"] and fr.loc["P", "f_prato_coltivo"] == 1.0
    assert fr.loc["N", "n_dato"] == 0 and not fr.loc["N", "usata"] and np.isnan(fr.loc["N", "f_prato_coltivo"])
    fr2 = SU.frazioni_zone(c, TR, "EPSG:4326", z, min_frac_valida=0.7).set_index("zone_id")
    assert not fr2.loc["M", "usata"]


def test_zone_in_un_altro_crs_sono_riproiettate():
    zu = _zone4326().to_crs(32633)
    fr = SU.frazioni_zone(_raster(), TR, "EPSG:4326", zu).set_index("zone_id")
    assert fr.loc["A", "f_alberi"] == pytest.approx(0.5, abs=0.03) and fr.loc["B", "f_acqua"] > 0.95


def test_valori_zone_media_pesata_e_banda():
    t = SU.tabella_predefinita()
    fr = SU.valori_zone(SU.frazioni_zone(_raster(), TR, "EPSG:4326", _zone4326()), t).set_index("zone_id")
    a = fr.loc["A"]
    assert a["alb_centro"] == pytest.approx(0.5 * 0.175 + 0.5 * 0.15) and a["alb_basso"] == pytest.approx(0.10) and a["alb_alto"] == pytest.approx(0.5 * 0.25 + 0.5 * 0.27)
    assert a["eps_centro"] == pytest.approx(0.5 * t.loc["alberi", "eps_centro"] + 0.5 * 0.964)
    assert fr.loc["B", "alb_centro"] == pytest.approx(0.06) and fr.loc["B", "alb_basso"] == pytest.approx(0.02) and fr.loc["B", "alb_alto"] == pytest.approx(0.10)
    assert np.isnan(fr.loc["C", "alb_centro"]) and np.isnan(fr.loc["E", "eps_centro"])                                   # zona non usata: nessun valore
    assert (fr.loc[["A", "B"], "alb_basso"] <= fr.loc[["A", "B"], "alb_centro"]).all() and (fr.loc[["A", "B"], "alb_centro"] <= fr.loc[["A", "B"], "alb_alto"]).all()
    # la normalizzazione è sulle classi tabulate: la neve non abbassa la media
    c = np.full((100, 100), 70, dtype="uint8")
    c[:, :50] = 80
    z = gpd.GeoDataFrame({"zone_id": ["X"]}, geometry=[box(12.400, 41.800, 12.500, 41.900)], crs=4326)
    x = SU.valori_zone(SU.frazioni_zone(c, TR, "EPSG:4326", z), t).iloc[0]
    assert x["f_non_tabulata"] == pytest.approx(0.5) and x["alb_centro"] == pytest.approx(0.06)


# ---------------------------------------------------------------- prepara: cache e nessun secondo download
def test_prepara_scarica_una_volta_poi_usa_la_cache(tmp_path):
    d = tmp_path / "wc"
    d.mkdir()
    _tassello(d, 39, 12, 50)                                 # tutto costruito (tassello 39-42 N, 12-15 E)
    cache = str(tmp_path / "cache")
    z = gpd.GeoDataFrame({"zone_id": ["A"]}, geometry=[box(12.20, 40.0, 12.30, 40.1)], crs=4326)
    s1 = SU.prepara(z, None, cache_dir=cache, base_url=str(d))
    assert s1["stato"] == "ok" and s1["n_zone_usate"] == 1 and s1["fonte_classi"]["da_cache"] is False
    f = s1["frazioni"].iloc[0]
    assert f["f_costruito"] == pytest.approx(1.0) and f["alb_centro"] == pytest.approx(0.15) and f["eps_centro"] == pytest.approx(0.964)
    assert any((tmp_path / "cache" / "servizi" / "worldcover").glob("worldcover_v200_2021_*.tif"))
    chiamate = []

    def vieta(*a, **k):
        chiamate.append(1)
        raise AssertionError("secondo download")
    s2 = SU.prepara(z, None, cache_dir=cache, base_url=str(tmp_path / "non_esiste"), scarica=vieta)
    assert chiamate == [] and s2["stato"] == "ok" and s2["fonte_classi"]["da_cache"] is True and s2["fonte_classi"]["file"].startswith("worldcover_v200_2021_")
    assert s2["frazioni"]["alb_centro"].iloc[0] == pytest.approx(f["alb_centro"])
    # il ritaglio dell'emissività (limiti più ampi della zona) è riconosciuto: nessun download
    z2 = gpd.GeoDataFrame({"zone_id": ["B"]}, geometry=[box(12.22, 40.02, 12.25, 40.05)], crs=4326)
    s3 = SU.prepara(z2, None, cache_dir=cache, scarica=vieta)
    assert chiamate == [] and s3["fonte_classi"]["da_cache"] is True


def test_prepara_con_scarica_simulato_e_limiti_dell_emissivita(tmp_path):
    visti = []

    def finto(bounds, cache_dir, riscarica, base_url):
        visti.append(tuple(bounds))
        return _raster(), TR, "EPSG:4326"
    z = _zone4326().iloc[:3]
    s = SU.prepara(z, None, cache_dir=None, bounds4326=(12.39, 41.79, 12.56, 41.91), scarica=finto)
    assert visti == [(12.39, 41.79, 12.56, 41.91)] and s["stato"] == "parziale" and s["n_zone_usate"] == 2 and "classi tabulate" in s["motivo"]
    assert s["fonte_classi"]["da_cache"] is False and any("Nessuna cartella di cache" in a for a in s["avvisi"])
    # senza limiti: quelli delle zone
    visti.clear()
    SU.prepara(z, None, scarica=finto)
    assert len(visti) == 1 and visti[0][0] < 12.40 and visti[0][2] > 12.55


def test_prepara_errori_di_rete_e_zone_vuote():
    def guasto(*a, **k):
        raise EM.ErroreWorldCover("nessun tassello")
    s = SU.prepara(_zone4326(), None, scarica=guasto)
    assert s["stato"] == "non_disponibile" and "non disponibile" in s["motivo"] and s["frazioni"] is None and s["tabella"] is not None and s["n_zone_usate"] == 0
    s2 = SU.prepara(_zone4326(), None, scarica=lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boh")))
    assert s2["stato"] == "non_disponibile" and "RuntimeError" in s2["motivo"]
    assert SU.prepara(_zone4326().iloc[:0], None)["motivo"] == "nessuna zona"
    # il file dell'utente non valido è un errore di configurazione, non un ripiego silenzioso
    with pytest.raises(SU.ErroreTabella):
        SU.prepara(_zone4326(), "/non/esiste.csv", scarica=guasto)


def test_prepara_avvisi_per_classi_non_tabulate_e_dato_mancante():
    c = np.zeros((100, 100), dtype="uint8")
    c[:, :70] = 30
    c[:, 70:80] = 70
    z = gpd.GeoDataFrame({"zone_id": ["M"]}, geometry=[box(12.400, 41.800, 12.500, 41.900)], crs=4326)
    s = SU.prepara(z, None, scarica=lambda *a, **k: (c, TR, "EPSG:4326"))
    assert s["stato"] == "ok" and any("non tabulate" in a for a in s["avvisi"]) and any("solo per il 80 %" in a for a in s["avvisi"])


def test_prepara_con_la_catena_dell_emissivita_riporta_il_controllo():
    em = {"nome_fonte": "CLMS", "tab": pd.DataFrame({"zone_id": ["A", "B"], "f_imp": [0.4, 0.0], "eps_nuova": [0.975, 0.99]})}
    s = SU.prepara(_zone4326().iloc[:2], None, emissivita=em, scarica=lambda *a, **k: (_raster(), TR, "EPSG:4326"))
    fr = s["frazioni"].set_index("zone_id")
    assert fr.loc["A", "f_imp_catena"] == 0.4 and fr.loc["B", "eps_lst_catena"] == 0.99 and s["f_imp"] == "CLMS"
    assert fr.loc["A", "f_costruito"] == pytest.approx(0.5)              # il costruito NON è scomposto con la f_imp: resta la frazione WorldCover
    assert fr.loc["A", "alb_centro"] == pytest.approx(0.1625)


# ---------------------------------------------------------------- composizione con l'albedo di Sentinel-2 e del modello
def _sup():
    return SU.prepara(_zone4326().iloc[:3], None, scarica=lambda *a, **k: (_raster(), TR, "EPSG:4326"))     # A e B con tabella, C non tabulata


def _alb_s2(valori_b=np.nan):
    from shapely.geometry import box as bx
    zu = gpd.GeoDataFrame({"zone_id": ["A", "B", "C"]}, geometry=[bx(500000, 4639900, 500050, 4640000), bx(500050, 4639900, 500100, 4640000), bx(500100, 4639900, 500150, 4640000)], crs=32633)
    v = np.full((10, 15), np.nan)
    v[:, :5] = 0.30
    v[:, 5:10] = valori_b
    r = xr.DataArray(v, dims=("y", "x"), coords={"y": 4640000.0 - 10 * (np.arange(10) + 0.5), "x": 500000.0 + 10 * (np.arange(15) + 0.5)})
    return AL.prepara_zone({"extra": {"albedo": (r, 32633)}, "avvisi": [], "anno": 2024}, zu, "sentinel2")


def test_componi_albedo_modalita_tabella():
    alb = AL.prepara_zone(None, _zone4326().iloc[:3], "tabella")
    assert alb["fonte"] == "tabella" and alb["zona"] == {} and alb["stato"] == "modello"
    a = SU.componi_albedo(alb, _sup())
    assert a["origine"] == {"A": "tabella", "B": "tabella", "C": "modello"} and a["fonte_usata"] == "misto" and a["stato"] == "parziale" and a["n_zone_usate"] == 2
    assert a["zona"] == {"A": pytest.approx(0.1625), "B": pytest.approx(0.06)} and set(a["banda"]) == {"basso", "centro", "alto"}
    assert a["banda"]["basso"]["A"] == pytest.approx(0.10) and a["banda"]["alto"]["B"] == pytest.approx(0.10) and "C" not in a["banda"]["centro"]
    assert "senza pixel di classi tabulate" in a["motivo"] and AL.avviso_fallback(a)
    # tutte le zone con tabella: stato ok
    s = SU.prepara(_zone4326().iloc[:2], None, scarica=lambda *a, **k: (_raster(), TR, "EPSG:4326"))
    b = SU.componi_albedo(AL.prepara_zone(None, _zone4326().iloc[:2], "tabella"), s)
    assert b["stato"] == "ok" and b["fonte_usata"] == "tabella" and b["origine"] == {"A": "tabella", "B": "tabella"} and AL.avviso_fallback(b) is None
    txt = " ".join(AL.testo_albedo(b))
    assert "ALBEDO_FONTE = tabella" in txt and "2 zone su 2" in txt


def test_componi_albedo_tabella_non_disponibile_resta_il_modello():
    def guasto(*a, **k):
        raise EM.ErroreWorldCover("niente rete")
    sup = SU.prepara(_zone4326().iloc[:2], None, scarica=guasto)
    a = SU.componi_albedo(AL.prepara_zone(None, _zone4326().iloc[:2], "tabella"), sup)
    assert a["zona"] == {} and a["stato"] == "modello" and a["fonte_usata"] == "modello" and a["origine"] == {}
    assert "non applicata" in a["motivo"] and "WorldCover non disponibile" in a["motivo"] and AL.avviso_fallback(a) and a["banda"] is None


def test_componi_albedo_sentinel2_con_ripiego_tabella_prima_del_modello():
    alb = _alb_s2()
    assert list(alb["zona"]) == ["A"] and alb["stato"] == "parziale"
    a = SU.componi_albedo(alb, _sup())
    assert a["origine"] == {"A": "sentinel2", "B": "tabella", "C": "modello"} and a["zona"] == {"A": pytest.approx(0.30), "B": pytest.approx(0.06)}
    assert a["fonte_usata"] == "misto" and a["stato"] == "parziale" and a["n_zone_usate"] == 2
    assert "senza Sentinel-2 usano l'albedo della tabella" in a["motivo"] and "1 zone senza neppure la tabella" in a["motivo"]
    assert set(a["banda"]["centro"]) == {"A", "B"}                                           # la banda c'è per ogni zona con tabella, anche dove vale Sentinel-2
    txt = " ".join(AL.testo_albedo(a))
    assert "Sentinel-2 L2A" in txt and "1 su 3" in txt and "Ripiego dichiarato: 1 zone" in txt
    # stessa chiamata due volte: nessuna accumulazione del motivo
    assert SU.componi_albedo(a, _sup())["motivo"].count("senza Sentinel-2") == 1
    # Sentinel-2 completo: la tabella non cambia nulla
    pieno = SU.componi_albedo(_alb_s2(0.2), SU.prepara(_zone4326().iloc[:2], None, scarica=lambda *a, **k: (_raster(), TR, "EPSG:4326")))
    assert pieno["origine"]["A"] == pieno["origine"]["B"] == "sentinel2" and pieno["zona"]["B"] == pytest.approx(0.2)


def test_componi_albedo_senza_sentinel2_ne_tabella_e_modello_invariato():
    def guasto(*a, **k):
        raise EM.ErroreWorldCover("x")
    sup = SU.prepara(_zone4326().iloc[:3], None, scarica=guasto)
    alb = _alb_s2(np.nan)
    prima = dict(alb)
    a = SU.componi_albedo(alb, sup)
    assert a["zona"] == prima["zona"] and a["origine"]["A"] == "sentinel2" and a["origine"]["B"] == "modello"
    m = AL.prepara_zone(None, _zone4326(), "modello")
    assert SU.componi_albedo(m, _sup()) is m and "origine" not in m and m["stato"] == "non_richiesto"
    assert SU.componi_albedo(None, _sup()) is None


# ---------------------------------------------------------------- confronto, banda della Tmr, testi, manifest, strati
LAT = np.array([41.80, 41.85])
LON = np.array([12.40, 12.45, 12.50])


def _raw(y):
    t = pd.date_range(f"{y}-01-01", f"{y}-12-31 23:00", freq="h")
    base = 288 + 10 * np.sin(2 * np.pi * (t.day_of_year.to_numpy() - 110) / 365.25) + 4 * np.sin(2 * np.pi * (t.hour.to_numpy() - 9) / 24)
    n = (len(t), 2, 3)
    a = np.broadcast_to(base[:, None, None], n).astype("float32").copy()
    mk = lambda v: (("time", "latitude", "longitude"), v.astype("float32"))
    return xr.Dataset({"t2m": mk(a), "d2m": mk(a - 6), "u10": mk(np.full(n, 2.0)), "v10": mk(np.full(n, 1.0)), "avg_tprate": mk(np.full(n, 1e-5))},
                      coords={"time": t, "latitude": LAT, "longitude": LON})


def _rad(y):
    t = pd.date_range(f"{y}-01-01", f"{y}-12-31 23:00", freq="h")
    lat, lon = np.array([41.7, 41.95]), np.array([12.3, 12.6])
    sole = np.clip(np.sin(2 * np.pi * (t.hour.to_numpy() - 6) / 24), 0, None) * (600 + 250 * np.sin(2 * np.pi * (t.day_of_year.to_numpy() - 80) / 365.25))
    n = (len(t), 2, 2)
    mk = lambda v: (("time", "latitude", "longitude"), np.broadcast_to(v[:, None, None], n).astype("float32").copy())
    return xr.Dataset({"avg_sdswrf": mk(sole), "avg_sdlwrf": mk(np.full(len(t), 340.0)), "avg_snswrf": mk(sole * 0.8), "avg_snlwrf": mk(np.full(len(t), -60.0))},
                      coords={"time": t, "latitude": lat, "longitude": lon})


@pytest.fixture(scope="module")
def coppie():
    zone = gpd.GeoDataFrame({"zone_id": ["A", "B"], "quota_media_m": [600.0, 20.0]}, geometry=[box(12.41, 41.80, 12.47, 41.84), box(12.46, 41.82, 12.52, 41.86)], crs=4326)
    c = QS.coppie_zona_cella(zone, LAT, LON)
    return QS.quote_coppie(c, pd.Series({"A": 600.0, "B": 20.0}), xr.DataArray(np.full((2, 3), 150.0), dims=("latitude", "longitude"), coords={"latitude": LAT, "longitude": LON}))


@pytest.fixture(scope="module")
def completo(coppie):
    """(sup, alb) con modalità tabella su due zone, con confronto prima/dopo e banda della Tmr."""
    z = _zone4326().iloc[:2]
    sup = SU.prepara(z, None, scarica=lambda *a, **k: (_raster(), TR, "EPSG:4326"))
    alb = SU.componi_albedo(AL.prepara_zone(None, z, "tabella"), sup)
    tab, mot = S.effetto_albedo(_raw(2010), _rad(2010), coppie, alb["zona"], with_utci=False, albedo_banda=alb["banda"])
    assert mot is None
    return sup, AL.metti_effetto(alb, tab), z


def test_effetto_albedo_con_banda_aggiunge_le_colonne_e_ordina_la_tmr(completo):
    sup, alb, z = completo
    e = alb["effetto"].set_index("zone_id")
    for k in ("basso", "centro", "alto"):
        assert f"tmr_tab_{k}" in e.columns and f"alpha_tab_{k}" in e.columns
    assert e.loc["A", "alpha_tab_basso"] == pytest.approx(0.10) and e.loc["A", "alpha_tab_alto"] == pytest.approx(0.26)
    assert (e["tmr_tab_basso"] < e["tmr_tab_centro"]).all() and (e["tmr_tab_centro"] < e["tmr_tab_alto"]).all()           # più albedo, più radiazione riflessa, Tmr più alta
    assert e.loc["A", "tmr_tab_centro"] == pytest.approx(e.loc["A", "tmr_s2"], abs=1e-6)                                    # il centro è l'albedo usata
    b = SU.effetto_banda(alb).set_index("zone_id")
    assert (b["ampiezza_k"] > 0.5).all() and np.allclose(b["k_per_0_1"], 0.1 * b["ampiezza_k"] / (b["alpha_tab_alto"] - b["alpha_tab_basso"]))
    assert b["k_per_0_1"].between(0.5, 10).all()


def test_effetto_albedo_senza_banda_non_cambia_e_banda_difettosa_non_ferma(coppie):
    r, rad = _raw(2010), _rad(2010)
    t0, _ = S.effetto_albedo(r, rad, coppie, {"A": 0.3})
    assert not any(c.startswith("tmr_tab_") for c in t0.columns) and SU.effetto_banda({"effetto": t0}) is None and SU.effetto_banda(None) is None
    t1, _ = S.effetto_albedo(r, rad, coppie, {"A": 0.3}, albedo_banda={"basso": {"A": 0.1}, "centro": {"A": 0.3}, "alto": {"Z": 0.5}})
    assert t1 is not None and t1.loc[t1["zone_id"] == "A", "tmr_tab_basso"].notna().all()
    for c in t0.columns:
        if c in t1.columns and t0[c].dtype.kind == "f":
            np.testing.assert_allclose(t1[c].to_numpy(), t0[c].to_numpy(), equal_nan=True)


def test_confronto_tre_albedo(completo):
    sup, alb, z = completo
    c = SU.confronto_albedo(sup, alb).set_index("zone_id")
    assert c.loc["A", "alb_centro"] == pytest.approx(0.1625) and c.loc["A", "alb_modello"] == pytest.approx(0.2, abs=1e-6) and np.isnan(c.loc["A", "alb_s2"])
    assert c.loc["A", "d_tab_modello"] == pytest.approx(0.1625 - 0.2, abs=1e-6) and c.loc["B", "origine"] == "tabella"
    # con Sentinel-2: tutte e tre
    alb2 = SU.componi_albedo(_alb_s2(0.2), SU.prepara(_zone4326().iloc[:2], None, scarica=lambda *a, **k: (_raster(), TR, "EPSG:4326")))
    c2 = SU.confronto_albedo(sup, alb2).set_index("zone_id")
    assert c2.loc["A", "alb_s2"] == pytest.approx(0.30) and c2.loc["A", "d_tab_s2"] == pytest.approx(0.1625 - 0.30) and c2.loc["A", "origine"] == "sentinel2"
    assert SU.confronto_albedo(None, alb) is None


def test_testi_e_ipotesi(completo):
    sup, alb, z = completo
    righe = SU.testo_superfici(sup, alb)
    testo = " ".join(righe)
    assert "tabella predefinita" in testo and "2 su 2" in testo and "Tmr al sole con la banda" in testo and "per 0,1 di albedo" in testo
    ip = " ".join(SU.ipotesi_non_verificate(sup["tabella"]))
    assert "scelta di progetto" in ip and "arbusti" in ip and "prato e coltivo" in ip and "suolo nudo" in ip and "alberi" not in ip.split("Emissività per classe")[-1].split(":")[0]
    v, f = SU.tabella_classi_testo(sup)
    assert list(v["Classe"]) == [SU.NOMI[c] for c in SU.CLASSI] and len(f) == 6 and (f["Fonte albedo"].str.len() > 5).all()
    assert SU.testo_superfici(None) == []
    nd = SU.prepara(_zone4326(), None, scarica=lambda *a, **k: (_ for _ in ()).throw(EM.ErroreWorldCover("x")))
    assert "non disponibile" in SU.testo_superfici(nd)[0]


def test_manifest_e_strato_per_zona(tmp_path, completo):
    sup, alb, z = completo
    info = SU.info_json(sup, alb)
    json.dumps(info)
    assert info["stato"] == "ok" and info["tabella"]["costruito"]["alb_centro"] == 0.15 and info["fonti"]["stewart_oke2012"]["url"] and len(info["zone"]) == 2
    assert info["tmr_banda"]["ampiezza_media_k"] > 0 and info["ipotesi_non_verificate"] and "costruito_non_scomposto" in info and info["confronto_albedo"][0]["zone_id"] == "A"
    (tmp_path / "pipeline_manifest.json").write_text(json.dumps({"altro": 1}), encoding="utf-8")
    p = SU.aggiungi_al_manifest(str(tmp_path), sup, alb)
    m = json.loads(open(p, encoding="utf-8").read())
    assert m["altro"] == 1 and m["superfici"]["n_zone_usate"] == 2 and m["superfici"]["info_tabella"]["origine"] == "predefinita"
    assert SU.aggiungi_al_manifest(str(tmp_path), None) is None and SU.info_json(None) is None
    sz = SU.strati_zone(sup, z)
    assert len(sz) == 1 and sz[0]["key"] == "albedo_tabella" and sz[0]["values"] == [pytest.approx(0.1625), pytest.approx(0.06)] and sz[0]["lo"] < sz[0]["hi"]
    assert SU.strati_zone(None, z) == [] and SU.strati_zone(sup, None) == []


def test_info_di_albedo_con_origine_e_banda(completo):
    sup, alb, z = completo
    info = AL.info_json(alb)
    json.dumps(info)
    assert info["origine"] == {"A": "tabella", "B": "tabella"} and info["albedo_usata"]["A"] == pytest.approx(0.1625) and info["banda_tabella"]["alto"]["B"] == pytest.approx(0.10)


# ---------------------------------------------------------------- report
def test_sezione_del_report_superfici(tmp_path, completo):
    from docx import Document
    import edh_report_superfici as RS
    sup, alb, z = completo
    assert RS.da_includere(sup) and not RS.da_includere(None) and not RS.da_includere({"tabella": None})
    tf = RS.tabella_frazioni(sup)
    assert list(tf["Zona"]) == ["A", "B"] and tf.loc[0, "Alberi [%]"] == "50" and tf.loc[0, "Costruito [%]"] == "50" and tf.loc[1, "Acqua [%]"] == "100"
    tc = RS.tabella_confronto(sup, alb)
    assert list(tc.columns)[:3] == ["Zona", "Albedo tabella (centro)", "Banda tabella"] and tc.loc[0, "Albedo usata"] == "tabella" and tc.loc[0, "Albedo tabella (centro)"] == "0,162"
    tb = RS.tabella_banda_tmr(alb)
    assert tb is not None and len(tb) == 2 and "Ampiezza [K]" in tb.columns
    te = RS.tabella_emissivita_zone(sup)
    assert te.loc[0, "Banda"].count("-") == 1
    doc = Document()
    RS.add_section(doc, {"fig": 0}, 7, sup, alb, z)
    testo = "\n".join(p.text for p in doc.paragraphs)
    assert "7. Albedo e emissività per classe di superficie" in testo and "Valori che restano ipotesi" in testo and "Stewart" in testo and "7.5 Sensibilità della Tmr" in testo
    assert "Σ f_c α_c" in testo and "EMISSIVITA_CLASSI" in testo and "65,9" in testo and len(doc.tables) >= 6
    # senza banda: motivo dichiarato
    doc2 = Document()
    RS.add_section(doc2, {"fig": 0}, 7, sup, AL.metti_effetto(dict(alb), None, "senza correzione di quota"), z)
    assert "senza correzione di quota" in "\n".join(p.text for p in doc2.paragraphs)


def test_report_albedo_con_fonte_tabella(tmp_path, completo):
    from docx import Document
    import edh_report_albedo as RA
    sup, alb, z = completo
    assert RA.da_includere(alb) and RA.titolo(alb) == "Albedo del suolo (tabella per classe)" and RA.titolo({"fonte": "sentinel2"}) == RA.TITOLO
    ta = RA.tabella_albedo(alb)
    assert ta["Albedo usata"].tolist() == ["tabella per classe", "tabella per classe"] and ta["Albedo Sentinel-2"].tolist() == ["n.d.", "n.d."]
    te = RA.tabella_effetto(alb)
    assert te is not None and "Tmr usata" in te.columns
    doc = Document()
    RA.add_section(doc, {"fig": 0}, 4, alb, z, png_dir=str(tmp_path), basemap=False, dpi=60)
    testo = "\n".join(p.text for p in doc.paragraphs)
    assert "4. Albedo del suolo (tabella per classe)" in testo and "Σ f_c" in testo and "Bonafoni" not in testo and "Limiti dell'albedo dalla tabella" in testo


def test_report_layout_e_metodi_conoscono_le_superfici():
    import inspect
    import edh_report_layout as L
    assert "superfici" in inspect.signature(L.build_report).parameters
    import edh_report_methods as M
    g = [x for x in M.GROUPS if x.get("ctx_key") == "superfici"]
    assert len(g) == 1 and g[0]["name"].startswith("Albedo ed emissività per classe") and g[0]["tags"] == ["progetto,stewart_oke2012,bretz1992,oke1987", "progetto", "snyder1998,umep_solweig,progetto", "progetto"]


# ---------------------------------------------------------------- configurazione
def test_fonti_e_controllo_della_fonte_albedo():
    assert AL.FONTI == ("sentinel2", "tabella", "modello")
    for f in AL.FONTI:
        assert AL.controlla_fonte(f) == f
    with pytest.raises(ValueError):
        AL.controlla_fonte("altro")


def test_parametri_avanzati_albedo_fonte_e_file(tmp_path):
    import edh_config as CFG
    ns = {p[0]: p[1] for p in CFG.SEZIONI["5e"]["parametri"]} if hasattr(CFG, "SEZIONI") else None
    assert ns is not None and ns["ALBEDO_FONTE"] == "sentinel2" and ns["ALBEDO_TABELLA_FILE"] == ""
    assert CFG.controlla(dict(ns), "5e") == []
    for f in ("sentinel2", "tabella", "modello"):
        assert CFG.controlla(dict(ns, ALBEDO_FONTE=f), "5e") == []
    assert any("ALBEDO_FONTE" in e for e in CFG.controlla(dict(ns, ALBEDO_FONTE="altro"), "5e"))
    p = tmp_path / "t.csv"
    p.write_text(INTESTAZIONE, encoding="utf-8")
    assert CFG.controlla(dict(ns, ALBEDO_TABELLA_FILE=str(p)), "5e") == []
    assert any("ALBEDO_TABELLA_FILE" in e for e in CFG.controlla(dict(ns, ALBEDO_TABELLA_FILE=str(tmp_path / "no.csv")), "5e"))
    assert any("ALBEDO_TABELLA_FILE" in e for e in CFG.controlla(dict(ns, ALBEDO_TABELLA_FILE=str(tmp_path)), "5e"))
    assert any("ALBEDO_TABELLA_FILE" in e for e in CFG.controlla(dict(ns, ALBEDO_TABELLA_FILE=5), "5e"))


def test_cella_5e_del_notebook_con_tabella_senza_rete(monkeypatch, tmp_path, capsys):
    import os
    import edh_config as CFG
    nbk = json.load(open(os.path.join(os.path.dirname(__file__), "pipeline_unica_edh.ipynb"), encoding="utf-8"))
    cella = "".join(next(c for c in nbk["cells"] if c["id"] == "c5e000002")["source"])
    chiamate = []
    monkeypatch.setattr(EM, "scarica_classi", lambda b, cache, riscarica=False, base_url=None: chiamate.append(b) or (_raster(), TR, "EPSG:4326"))
    base = {"_richiede": lambda *n: None, "_secret": lambda k: None, "RUN_SENTINEL": False, "zones": _zone4326().iloc[:2], "DATI_DIR": str(tmp_path), "os": os, "display": lambda x: None, **CFG.predefiniti("5e")}
    g = dict(base, ALBEDO_FONTE="tabella")
    exec(compile(cella, "cella_5e", "exec"), g)
    assert len(chiamate) == 1 and g["SUPERFICI"]["stato"] == "ok" and g["ALBEDO"]["fonte_usata"] == "tabella" and g["ALBEDO"]["zona"]["B"] == pytest.approx(0.06)
    assert g["ALBEDO"]["banda"]["alto"]["A"] == pytest.approx(0.26)
    out = capsys.readouterr().out
    assert "Albedo per classe di superficie" in out and "ALBEDO_FONTE = tabella" in out
    # sentinel2 senza credenziali: la tabella è il ripiego dichiarato prima del modello
    g2 = dict(base, ALBEDO_FONTE="sentinel2")
    exec(compile(cella, "cella_5e", "exec"), g2)
    assert g2["ALBEDO"]["fonte_usata"] == "tabella" and g2["ALBEDO"]["origine"] == {"A": "tabella", "B": "tabella"} and g2["ALBEDO"]["fonte"] == "sentinel2"
    # modello: tabella non usata, nessun ritaglio letto
    g3 = dict(base, ALBEDO_FONTE="modello")
    exec(compile(cella, "cella_5e", "exec"), g3)
    assert g3["SUPERFICI"] is None and g3["ALBEDO"]["stato"] == "non_richiesto" and len(chiamate) == 2
    # file dell'utente non valido: errore chiaro, nessun ripiego silenzioso
    q = tmp_path / "x.csv"
    q.write_text(INTESTAZIONE + "tetti,0.1,0.2,0.3,,,,F,\n", encoding="utf-8")
    with pytest.raises(SU.ErroreTabella, match="sconosciuta"):
        exec(compile(cella, "cella_5e", "exec"), dict(base, ALBEDO_FONTE="tabella", ALBEDO_TABELLA_FILE=str(q)))
