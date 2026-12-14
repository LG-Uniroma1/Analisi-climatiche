# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Test di edh_report_sentinel: mappe per zona su sfondo Esri (spia sul fondo), n.d. senza dati, tabelle d'area, sezione Word. Dati sintetici."""
import warnings

import matplotlib
import numpy as np
import pandas as pd
import pytest
from docx import Document

matplotlib.use("Agg")

import edh_export as X
import edh_report_sentinel as RSE
import edh_sentinel_analisi as SN
from test_rischio_sottoindici import sint_zone

ESRI = "Esri.WorldImagery"


@pytest.fixture(autouse=True)
def _ripristina():
    saved = matplotlib.rcParams.copy()
    yield
    matplotlib.rcParams.update(saved)
    import matplotlib.pyplot as plt
    plt.close("all")


def _z(notte=True):
    z = sint_zone()
    t = pd.DataFrame({"ndvi_estivo": np.linspace(0.6, 0.25, 6), "lst_giorno_c": np.linspace(34, 45, 6), "lst_notte_c": np.linspace(19, 23, 6) if notte else np.nan},
                     index=pd.Index(z["zone_id"], name="zone_id"))
    return SN.aggiungi_a_zone(z, t)


def test_mappa_png_chiede_solo_esri_e_scrive_il_file(tmp_path, monkeypatch):
    chiamate = []
    monkeypatch.setattr(X, "_add_basemap", lambda ax, crs=4326, source="": chiamate.append(source) or True)
    z = _z()
    for col in SN.COLONNE:
        p = RSE.mappa_png(z, col, tmp_path / f"{col}.png", dpi=50)
        assert p.exists() and p.stat().st_size > 1000
    assert chiamate == [ESRI] * len(SN.COLONNE)


def test_mappa_png_senza_dati_o_senza_colonna_non_disegna(tmp_path, monkeypatch):
    chiamate = []
    monkeypatch.setattr(X, "_add_basemap", lambda ax, crs=4326, source="": chiamate.append(source) or True)
    z = _z(notte=False)
    assert RSE.mappa_png(z, "sat_lst_notte_c", tmp_path / "a.png", dpi=50) is None
    assert RSE.mappa_png(sint_zone(), "sat_lst_giorno_c", tmp_path / "b.png", dpi=50) is None
    assert chiamate == [] and not list(tmp_path.iterdir())


def test_mappa_png_zona_senza_dato_e_senza_sfondo(tmp_path, monkeypatch):
    chiamate = []
    monkeypatch.setattr(X, "_add_basemap", lambda ax, crs=4326, source="": chiamate.append(source) or True)
    z = _z()
    z.loc[z.index[1], "sat_lst_giorno_c"] = np.nan
    assert RSE.mappa_png(z, "sat_lst_giorno_c", tmp_path / "a.png", dpi=50).stat().st_size > 1000          # la zona n.d. resta con il solo contorno
    RSE.mappa_png(z, "sat_ndvi_estivo", tmp_path / "b.png", dpi=50, basemap=False)
    assert chiamate == [ESRI]


def test_senza_rete_la_mappa_resta_con_la_nota(tmp_path):
    with pytest.warns(UserWarning, match="Sfondo cartografico non disponibile"):               # conftest: nessuna rete
        p = RSE.mappa_png(_z(), "sat_lst_giorno_c", tmp_path / "a.png", dpi=50)
    assert p.stat().st_size > 1000


def test_tabelle_valori_d_area():
    z = _z()
    t = RSE.tabella_indicatore(z, "sat_lst_giorno_c")
    assert list(t.columns) == ["Voce", "Zone", "Min", "Mediana", "Media", "Max"] and t["Zone"].iloc[0] == "6"
    assert t["Min"].iloc[0] == "34,0" and t["Max"].iloc[0] == "45,0" and t["Mediana"].iloc[0] == "39,5"
    assert "°C" in t["Voce"].iloc[0]
    z.loc[:, "sat_lst_notte_c"] = np.nan
    n = RSE.tabella_indicatore(z, "sat_lst_notte_c")
    assert n["Zone"].iloc[0] == "0" and n["Media"].iloc[0] == "n.d."                                  # mai zero
    tz = RSE.tabella_zone(z, ["sat_ndvi_estivo", "sat_suhi_giorno_k"])
    assert list(tz["Zona"]) == [f"Z{i}" for i in range(1, 7)] and "0,600" in tz.iloc[0].tolist()


def test_testo_meta_senza_segreti():
    f = RSE.testo_meta({"stato": "non_eseguito", "anni": [2024], "avvisi": ["x"], "quota": {"richieste_esecuzione": 0, "pu_stimate_esecuzione": 0.0, "limiti": {"pu_mese": 10000, "richieste_mese": 10000}}})
    t = " ".join(f)
    assert "n.d." in t and "2024" in t and "10000" in t and "x" in f


def test_add_section_documento(tmp_path, monkeypatch):
    monkeypatch.setattr(X, "_add_basemap", lambda ax, crs=4326, source="": True)
    doc = Document()
    z = _z(notte=False)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        RSE.add_section(doc, {"fig": 0}, 7, {"meta": {"stato": "ok", "anni": [2024], "avvisi": []}}, z, png_dir=tmp_path, dpi=50)
    testo = "\n".join(p.text for p in doc.paragraphs)
    assert "7. Osservazioni satellitari" in testo and "non e la temperatura dell'aria" in testo and "non disponibile in questa elaborazione (n.d.)" in testo
    assert (tmp_path / "sentinel_lst_giorno_c.png").exists() and not (tmp_path / "sentinel_lst_notte_c.png").exists()
    assert len(doc.inline_shapes) == 4 and len(doc.tables) >= 5          # 4 mappe (NDVI, verde, LST giorno, SUHI giorno); sintesi, 4 indicatori e per zona


def test_add_section_una_zona_correlazioni_non_calcolabili(tmp_path, monkeypatch):
    monkeypatch.setattr(X, "_add_basemap", lambda ax, crs=4326, source="": True)
    doc = Document()
    z = _z(notte=False).iloc[:1]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        RSE.add_section(doc, {"fig": 0}, 7, {"meta": {"stato": "ok", "anni": [2024], "avvisi": []}}, z, png_dir=tmp_path, dpi=50)
    testo = "\n".join(p.text for p in doc.paragraphs)
    celle = " ".join(c.text for t in doc.tables for row in t.rows for c in row.cells)
    assert "Non calcolabile: servono almeno 5 zone" in testo and "nessun valore sostitutivo" in testo
    assert "nan" not in celle.lower().split() and "rho di Spearman" not in celle


def _meta_richieste():
    v = lambda ind, z, a, st, **k: dict(tipo=k.pop("tipo", "serie"), indicatore=ind, zona=z, anno=a, passo_m=k.pop("passo", 20.0), pu_stimate=k.pop("stima", 100.0), pu_lette=k.pop("lette", None),
                                          stato=st, motivo=k.pop("motivo", ""))
    r = [v("ndvi", "A", 2024, "rete", lette=120.0), v("ndvi", "A", 2023, "saltata", motivo="tetto di 1000 PU per esecuzione raggiunto"), v("ndvi", "A", 2022, "cache", stima=None),
         v("lst_giorno", "A", 2024, "rete", passo=30.0, lette=40.0), v("ndvi", "(area)", 2024, "rete", tipo="raster", passo=20.0, lette=300.0)]
    return {"stato": "parziale", "anni": [2024], "avvisi": [], "richieste": r, "passi_m": {"ndvi": 20.0, "lst_giorno": 30.0}, "passi_raster_m": {"ndvi": 20.0},
            "conteggi": S_conteggi(r), "quota": {"richieste_esecuzione": 3, "pu_stimate_esecuzione": 300.0, "pu_lette_esecuzione": 460.0, "pu_conteggiate_tetto": 460.0, "fattore_pu": 1.5,
                                                  "limiti": {"pu_mese": 10000, "richieste_mese": 10000, "pu_max_esecuzione": 1000.0}}}


def S_conteggi(r):
    import edh_sentinel as S
    return S.conteggi_richieste(r)


def test_report_richiesti_e_ottenuti_passi_e_pu_lette():
    t = " ".join(RSE.testo_meta(_meta_richieste()))
    assert "NDVI (serie per zona): richieste 3, ottenute 2 (1 dalla rete, 1 dalla cache), saltate 1" in t and "passo 20 m" in t
    assert "NDVI (raster): richieste 1, ottenute 1" in t
    assert "PU lette dall'intestazione delle risposte: 460" in t and "fattore adattivo" in t and "invece di 10 m" in t


def test_report_tabella_richieste_per_richiesta_e_aggregata_se_lunga():
    tr = RSE.tabella_richieste(_meta_richieste())
    assert list(tr.columns) == ["Indicatore", "Zona", "Anno", "Passo [m]", "Stima [PU]", "Lette [PU]", "Stato", "Motivo"] and len(tr) == 5
    assert tr.loc[1, "Stato"] == "saltata" and "tetto di 1000 PU" in tr.loc[1, "Motivo"] and tr.loc[2, "Stima [PU]"] == "n.d." and tr.loc[0, "Lette [PU]"] == "120.0"
    m = _meta_richieste()
    m["richieste"] = [dict(m["richieste"][0], anno=2000 + i) for i in range(100)] + [m["richieste"][1]]
    tl = RSE.tabella_richieste(m)
    assert len(tl) == 2 and tl.iloc[0]["Stato"] == "saltata" and tl.iloc[1]["Zona"] == "100 richieste" and "manifest" in tl.iloc[1]["Motivo"]
    assert RSE.tabella_richieste({}) is None


def test_add_section_con_tabella_delle_richieste(tmp_path, monkeypatch):
    monkeypatch.setattr(X, "_add_basemap", lambda ax, crs=4326, source="": True)
    doc = Document()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        RSE.add_section(doc, {"fig": 0}, 7, {"meta": _meta_richieste()}, _z(notte=False), png_dir=tmp_path, dpi=50)
    testo = "\n".join(p.text for p in doc.paragraphs)
    assert "Richieste a Copernicus Data Space (una riga per richiesta" in testo
    assert any(t.rows[0].cells[0].text == "Indicatore" and len(t.rows) == 6 for t in doc.tables)
