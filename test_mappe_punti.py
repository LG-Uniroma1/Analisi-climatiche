# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Mappe singole per categoria di punti (edh_mappe_punti): funzioni sensibili e mobilita. Dati sintetici, sfondo senza rete (conftest).

Controlla: conteggi per zona e totale in legenda, fonte (OSM ODbL / elenchi ufficiali) e nota «conteggio zero non prova l'assenza» nel piede,
barra di scala senza sovrapposizioni, riga di testo (niente mappa vuota) per le categorie senza punti, inserimento nel report con didascalia.
"""
import geopandas as gpd
import matplotlib
import pandas as pd
import pytest
from docx import Document
from shapely.geometry import Point, box

matplotlib.use("Agg")

import edh_figure as F
import edh_mappe_esposizione as ME
import edh_mappe_punti as MP
import edh_mobilita as MOB


@pytest.fixture(autouse=True)
def _rc():
    saved = matplotlib.rcParams.copy()
    try:
        yield
    finally:
        matplotlib.rcParams.update(saved)
        import matplotlib.pyplot as plt
        plt.close("all")


def _zone():
    return gpd.GeoDataFrame({"zone_id": ["A", "B"]}, geometry=[box(12.40, 41.80, 12.45, 41.84), box(12.50, 41.80, 12.55, 41.84)], crs=4326)


def _punti():
    pts = [(12.42, 41.82, "scuola", "OpenStreetMap"), (12.43, 41.83, "scuola", "MIM anagrafe scuole"), (12.52, 41.81, "scuola", "OpenStreetMap"),
           (12.47, 41.82, "scuola", "OpenStreetMap"), (12.51, 41.82, "ospedale", "Ministero della Salute")]
    return gpd.GeoDataFrame({"categoria": [p[2] for p in pts], "nome": [f"p{i}" for i in range(len(pts))], "fonte_dato": [p[3] for p in pts]},
                            geometry=[Point(p[0], p[1]) for p in pts], crs=4326)


def test_conteggi_per_zona_e_punti_dentro():
    cz, dentro = MP.conteggi_per_zona(_punti()[lambda d: d.categoria == "scuola"], _zone())
    assert list(cz["Zona"]) == ["A", "B"] and list(cz["Punti"]) == [2, 1] and dentro == 3


def test_zone_puntiformi_conteggio_nd():
    z = gpd.GeoDataFrame({"zone_id": ["P"]}, geometry=[Point(12.42, 41.82)], crs=4326)
    cz, dentro = MP.conteggi_per_zona(_punti(), z)
    assert pd.isna(cz["Punti"].iloc[0]) and dentro == 0


def test_testo_fonte_osm_e_ufficiali():
    t = MP.testo_fonte(["OpenStreetMap", "MIM anagrafe scuole", None])
    assert "ODbL" in t and "elenchi ufficiali: MIM anagrafe scuole" in t
    assert MP.testo_fonte([]) == "Fonte: non dichiarata."
    assert "ODbL" in MP.testo_fonte([MOB.FONTE_OSM])


def test_png_categoria_legenda_piede_scala(tmp_path):
    p = MP.png_categoria(_punti()[lambda d: d.categoria == "scuola"], _zone(), "Scuole", "#1f77b4", tmp_path / "poi_scuola.png", dpi=70, categoria="scuola")
    m = F.leggi_meta(p)
    assert m["tipo"] == "mappa_punti_categoria" and m["categoria"] == "scuola"
    assert m["punti_totale"] == 4 and m["punti_nelle_zone"] == 3 and m["conteggi_zone"] == {"A": 2, "B": 1}
    assert m["etichetta_legenda"].startswith("Totale: 4 punti nella mappa, 3 dentro le zone") and "A: 2" in m["voci"] and "B: 1" in m["voci"]
    assert "ODbL" in m["fonte"] and "elenchi ufficiali" in m["fonte"] and "non prova l'assenza" in m["fonte"] and "Bordo blu" in m["fonte"]
    assert m["problemi_testo"] == 0 and m["problemi_scala"] == 0 and m["pannelli_mappa"] == 1
    assert abs(m["larghezza_cm"] - F.LARGHEZZA_UTILE_CM) < 0.01           # larghezza utile di pagina


def test_categoria_senza_punti_riga_di_testo(tmp_path):
    r = MP.mappe_categorie(_punti(), _zone(), ME.CATEGORIE, tmp_path, dpi=60)
    assert [x["categoria"] for x in r] == list(ME.CATEGORIE)
    per = {x["categoria"]: x for x in r}
    assert per["scuola"]["png"].exists() and per["ospedale"]["png"].exists()
    assert per["struttura_anziani"]["png"] is None and not (tmp_path / "poi_struttura_anziani.png").exists()
    assert "nessun punto disponibile" in per["struttura_anziani"]["testo"] and "non prova l'assenza" in per["struttura_anziani"]["testo"]


def test_report_mappa_o_testo_per_ogni_categoria(tmp_path):
    r = MP.mappe_categorie(_punti(), _zone(), ME.CATEGORIE, tmp_path, dpi=60)
    doc, state = Document(), {"fig": 0}
    assert MP.aggiungi_al_report(doc, state, r, introduzione="Mappe per categoria:") == 2
    testi = [p.text for p in doc.paragraphs]
    assert state["fig"] == 2 and len(doc.inline_shapes) == 2
    assert any(t.startswith("Figura 1. Ospedali: 1 punto nella mappa, 1 dentro le zone") for t in testi)
    assert any(t.startswith("Figura 2. Scuole: 4 punti nella mappa, 3 dentro le zone") for t in testi)
    assert any(t.startswith("Strutture per anziani: nessun punto disponibile") for t in testi)


def test_mobilita_una_mappa_per_categoria_nel_report(tmp_path):
    from test_mobilita import nodo
    z = _zone()
    el = [nodo(1, {"highway": "bus_stop"}, (12.42, 41.82)), nodo(2, {"highway": "bus_stop"}, (12.52, 41.82)), nodo(3, {"amenity": "taxi"}, (12.43, 41.81))]
    punti = MOB.parse_punti(el)
    mob = {"tab": MOB.indicatori_zone(z, punti=punti), "strati": MOB.strati_mappa(punti), "meta": {"avvisi": [], "fonti": [MOB.FONTE_OSM]}, "punti": punti, "strade": None, "pun": None}
    doc, state = Document(), {"fig": 0}
    MOB.add_section(doc, state, 4, mob, zones=z, png_dir=tmp_path, dpi=60)
    testi = [p.text for p in doc.paragraphs]
    assert (tmp_path / "mobilita_poi.png").exists()                                       # la combinata resta come panoramica
    assert (tmp_path / "poi_tpl_bus.png").exists() and (tmp_path / "poi_taxi.png").exists()
    assert state["fig"] == 3 and len(doc.inline_shapes) == 3
    for cat, (nome, _c) in MOB.CATEGORIE.items():                                         # ogni categoria: mappa con didascalia o riga di testo
        assert any(t.startswith("Figura") and f". {nome}: " in t for t in testi) or any(t.startswith(f"{nome}: nessun punto disponibile") for t in testi), cat
    m = F.leggi_meta(tmp_path / "poi_tpl_bus.png")
    assert m["conteggi_zone"] == {"A": 1, "B": 1} and "Al massimo" in m["fonte"] and "ODbL" in m["fonte"]


def test_salva_mappe_esposizione_scrive_png_per_categoria(tmp_path):
    st = {"zone": _zone(), "funzioni": _punti(), "errori": []}
    r = ME.png_categorie(st, tmp_path, dpi=60)
    assert [x["png"] is not None for x in r] == [True, True, False]
