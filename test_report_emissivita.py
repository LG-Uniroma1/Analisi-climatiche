# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Sezione «Emissività del costruito» del report (edh_report_emissivita, edh_report_layout): tabella per zona, mappa, limiti, ripiego dichiarato e report invariato con
EMISSIVITA_COSTRUITO = nessuno. Solo dati sintetici, nessuna rete."""
import warnings

import matplotlib
import numpy as np
import pytest
from docx import Document

matplotlib.use("Agg")

import edh_emissivita as EM
import edh_report_emissivita as REM
import edh_report_layout as RL
from test_emissivita import _ris, _scarica_meta, _zone_AB
from test_report import out  # noqa: F401  (fixture)


def _prepara(*a, **k):
    """EM.prepara con l'emissività per classe spenta (EMISSIVITA_CLASSI = nessuna): questi test verificano la catena di fonti del costruito, con Sobrino sul resto; l'emissività per classe ha i suoi test."""
    k.setdefault("eps_classi", "nessuna")
    return EM.prepara(*a, **k)



@pytest.fixture(autouse=True)
def _ripristina():
    saved = matplotlib.rcParams.copy()
    yield
    matplotlib.rcParams.update(saved)
    import matplotlib.pyplot as plt
    plt.close("all")


def _em():
    return _prepara(_ris(), _zone_AB(), "worldcover", scarica=_scarica_meta())


def test_da_includere():
    assert REM.da_includere(_em()) and REM.da_includere(_prepara(None, _zone_AB(), "worldcover"))          # ripiego: dichiarato nel report
    assert not REM.da_includere(_prepara(_ris(), _zone_AB(), "nessuno")) and not REM.da_includere(None)


def test_tabella_zone_valori_e_colonne():
    t = REM.tabella_zone(_em())
    assert list(t.columns)[:4] == ["Zona", "Costruito [%]", "ε Sobrino", "ε nuova"] and len(t.columns) == 11 and t["Zona"].tolist() == ["A", "B"]
    a = t.iloc[0]
    assert a["Costruito [%]"] == "100" and a["ε Sobrino"] == "0,970" and a["ε nuova"] == "0,964" and a["LST estate prima [°C]"] == "40,0" and a["Emissività usata"] == "WorldCover"
    assert a["Δ LST [K]"].startswith("0,4") and "/" in a["Δ a ε 0,972 / 0,956 [K]"]
    assert t.iloc[1]["Δ LST [K]"] == "0,00" and REM.tabella_zone({"tab": None}) is None


def test_mappa_senza_dati_non_disegna(tmp_path):
    assert REM.mappa_png({"tab": None}, _zone_AB(), tmp_path / "a.png") is None
    em = _prepara(_ris(), _zone_AB(), "worldcover", scarica=_scarica_meta(destra=0))
    p = REM.mappa_png(em, _zone_AB().to_crs(4326), tmp_path / "b.png", dpi=50, basemap=False)
    assert p.exists() and p.stat().st_size > 1000


def test_sezione_del_report(tmp_path):
    doc = Document()
    state = {"fig": 0}
    n = REM.add_section(doc, state, 9, _em(), _zone_AB().to_crs(4326), png_dir=str(tmp_path), basemap=False, dpi=60)
    testo = "\n".join(p.text for p in doc.paragraphs)
    assert n == 9 and "9. Emissività del costruito (ESA WorldCover 2021)" in testo and "anno 2021" in testo and "0,964" in testo and "Zanaga" in testo and "CC BY 4.0" in testo and "SLSTR" in testo
    assert "76,7" in testo and "valore di classe" in testo or "non di materiale" in testo
    assert state["fig"] == 1 and (tmp_path / REM.NOME_FILE).exists() and len(doc.tables) >= 1
    # ripiego sul valore di Sobrino: nessuna tabella, motivo dichiarato
    doc2 = Document()
    REM.add_section(doc2, {"fig": 0}, 5, _prepara(None, _zone_AB(), "worldcover", motivo_assente="RUN_SENTINEL = False"), None, png_dir=str(tmp_path), basemap=False)
    t2 = "\n".join(p.text for p in doc2.paragraphs)
    assert "RUN_SENTINEL = False" in t2 and not doc2.tables


def _titoli(p):
    return [x.text for x in Document(p).paragraphs if x.style.name.startswith("Heading")]


def test_report_con_e_senza_la_sezione(out, tmp_path):  # noqa: F811
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        base = RL.build_report(out, tmp_path / "base.docx", location="Test", per_variable=False, basemap=False)
        sob = RL.build_report(out, tmp_path / "sob.docx", location="Test", per_variable=False, basemap=False, emissivita=_prepara(_ris(), _zone_AB(), "nessuno"))
        con = RL.build_report(out, tmp_path / "con.docx", location="Test", per_variable=False, basemap=False, emissivita=_em())
    assert _titoli(base) == _titoli(sob)                                                             # con «sobrino» il report non cambia
    nuovi = [t for t in _titoli(con) if "Emissività del costruito (ESA WorldCover 2021)" in t]
    assert len(nuovi) == 1 and not [t for t in _titoli(base) if "Emissività del costruito (ESA WorldCover 2021)" in t]
    testo = "\n".join(x.text for x in Document(con).paragraphs)
    assert "Ranjbar" in testo or "ranjbar" in testo.lower()                                          # le formule citano le fonti del valore 0,964


def _imd_tif(tmp_path):
    import rasterio
    from rasterio.transform import Affine
    v = np.full((80, 80), 30, dtype="uint8")
    v[:, :40] = 80
    p = tmp_path / "imd.tif"
    with rasterio.open(p, "w", driver="GTiff", height=80, width=80, count=1, dtype="uint8", crs="EPSG:32633", transform=Affine(10.0, 0, 499900.0, 0, -10.0, 4640100.0)) as d:
        d.write(v, 1)
    return {"stato": "copernicus", "path": str(p), "risoluzione": "10m", "dettaglio": "", "da_cache": True}


def test_sezione_con_fonte_clms_e_ispra_dichiara_fonte_anno_e_limiti(tmp_path):
    from docx import Document
    em = _prepara(_ris(), _zone_AB(), "auto", clms=_imd_tif(tmp_path))
    assert em["scelta_usata"] == "clms" and REM.titolo(em) == "Emissività del costruito (CLMS Imperviousness Density 2024)"
    doc = Document()
    REM.add_section(doc, {"fig": 0}, 4, em, _zone_AB().to_crs(4326), png_dir=str(tmp_path), basemap=False, dpi=50)
    testo = "\n".join(p.text for p in doc.paragraphs)
    assert "4. Emissività del costruito (CLMS Imperviousness Density 2024)" in testo and "anno 2024" in testo and "10.2909/f0bcb6f0" in testo and "in sospeso" in testo
    assert "76,7" not in testo and "ISPRA/SNPA" not in testo.split("Limiti.")[1] and REM.tabella_zone(em).iloc[0]["Emissività usata"] == "CLMS IMD"
    codes = np.zeros((60, 60), "uint8")
    codes[:, :30] = 1                                                                 # meta sinistra in consumo permanente
    ispra = _prepara(_ris(), _zone_AB(), "auto", clms=None, suolo={"codes": codes, "x0": 500000.0, "y_top": 4640000.0, "res": 10.0, "crs": 32633}, in_italia=True)
    assert ispra["scelta_usata"] == "ispra" and REM.tabella_zone(ispra).iloc[0]["Emissività usata"] == "ISPRA"
    doc2 = Document()
    REM.add_section(doc2, {"fig": 0}, 4, ispra, None, png_dir=str(tmp_path), basemap=False)
    t2 = "\n".join(p.text for p in doc2.paragraphs)
    assert "4. Emissività del costruito (consumo di suolo ISPRA 2024)" in t2 and "PERMANENTE" in t2 and "Arpa Piemonte" in t2 and "CC BY 4.0" in t2 and "Imperviousness Density 2024 non usata" in t2
    nessuna = _prepara(_ris(), _zone_AB(), "auto", clms=None, suolo=None, scarica=lambda *a: (_ for _ in ()).throw(EM.ErroreWorldCover("rete assente")))
    assert REM.titolo(nessuna) == "Emissività del costruito" and all(x in REM.limiti(nessuna) for x in ("Imperviousness", "PERMANENTE", "76,7"))      # senza fonte usata: i limiti di tutta la catena
    assert "76,7" not in REM.limiti(em) and "PERMANENTE" not in REM.limiti(em)
