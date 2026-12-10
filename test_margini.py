# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""edh_margini: margine unico delle ricerche di dati (MARGINE_RICERCA_KM), tabella dei margini, riuso della cache per contenimento. Nessuna rete."""
import ast
import json
import re
from pathlib import Path

import geopandas as gpd
import numpy as np
import pytest
import shapely

import edh_autodata as AD
import edh_clms as CL
import edh_config as CFG
import edh_margini as MG
import edh_mobilita as MOB
import edh_overture as OV

ROOT = Path(__file__).parent


def _zone(w=12.40, s=41.80, e=12.41, n=41.81):
    return gpd.GeoDataFrame({"zone_id": ["a"]}, geometry=[shapely.box(w, s, e, n)], crs=4326)


def test_valore_proposto_e_motivazione_coerente_con_le_distanze():
    assert MG.MARGINE_RICERCA_KM == 1.0
    assert MG.MARGINE_RICERCA_KM * 1000 >= 2 * 500          # almeno il doppio del raggio massimo di accessibilita
    assert MG.MARGINE_RICERCA_KM * 1000 > 400 + 50           # abbinamento ospedali (400 m) + duplicati (50 m)
    assert "500 m" in MG.MOTIVAZIONE and "400 m" in MG.MOTIVAZIONE


def test_conversioni_e_bbox():
    assert MG.gradi_lat(1.0) == pytest.approx(1000 / 111320.0)
    assert MG.gradi_lon(41.9, 1.0) > MG.gradi_lat(1.0)
    w, s, e, n = MG.bbox_wsen(_zone(), 1.0)
    assert (41.80 - s) * 111320 == pytest.approx(1000, rel=1e-6) and (12.40 - w) * 111320 * np.cos(np.radians(41.805)) == pytest.approx(1000, rel=1e-3)
    assert MG.bbox_swne(_zone(), 1.0) == (s, w, n, e)
    assert MG.bbox_wsen(_zone()) == MG.bbox_wsen(_zone(), MG.MARGINE_RICERCA_KM)
    assert MG.bbox_contiene((0, 0, 2, 2), (0.5, 0.5, 1, 1)) and not MG.bbox_contiene((0, 0, 1, 1), (0.5, 0.5, 2, 2))


@pytest.mark.parametrize("v", [-1, float("nan"), "1", True, None.__class__, 11])
def test_valori_non_validi_rifiutati(v):
    with pytest.raises(ValueError, match="MARGINE_RICERCA_KM"):
        MG.valida(v)


def test_imposta_cambia_il_valore_in_vigore_e_si_ripristina():
    prima = MG.MARGINE_RICERCA_KM
    try:
        MG.imposta(2.0)
        assert MG.risolvi() == 2.0 and MG.bbox_wsen(_zone())[1] == pytest.approx(41.80 - 2000 / 111320.0)
    finally:
        MG.imposta(prima)


def test_le_funzioni_senza_margine_esplicito_usano_il_valore_unico():
    z = _zone()
    box = OV.zones_bbox(z)
    assert box == OV.zones_bbox(z, MG.MARGINE_RICERCA_KM) and box[3] - 41.81 == pytest.approx(MG.gradi_lat(), rel=0.02)
    epsg, b = AD.utm_bounds(z)
    assert b == AD.utm_bounds(z, MG.MARGINE_RICERCA_KM)[1]
    assert CL.bbox_zone(z) == MG.bbox_wsen(z)


def test_mobilita_cerca_le_tessere_sul_margine_unico(monkeypatch):
    visti = []
    monkeypatch.setattr(MOB, "tessere", lambda bbox, *a, **k: visti.append(bbox) or [])
    MOB.scarica_osm(_zone(), cache_dir=None, post=lambda q: {"elements": []}, stampa=False)
    assert visti and visti[0] == pytest.approx(MG.bbox_swne(_zone()))


# ---- nessun margine numerico proprio, tranne quelli separati e documentati
SEPARATI = {("edh_shadow.py", "margin_m"), ("edh_gba.py", "margin_m"), ("edh_gba_lod1.py", "margin_m"), ("edh_era5_memoria.py", "margine_celle"),
            ("era5_compare.py", "margine_celle"), ("edh_radiation.py", "margine_celle"), ("edh_figure.py", "margine")}
NOMI_MARGINE = re.compile(r"^(margin|margine)")


def test_nessuna_firma_ha_un_margine_numerico_proprio_fuori_dai_separati():
    trovati = []
    for p in sorted(ROOT.glob("*.py")):
        if p.name.startswith("test_"):
            continue
        for nodo in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef)):
                a = nodo.args
                pos = a.posonlyargs + a.args
                coppie = list(zip(pos[len(pos) - len(a.defaults):], a.defaults)) + [(k, d) for k, d in zip(a.kwonlyargs, a.kw_defaults) if d is not None]
                for arg, d in coppie:
                    if NOMI_MARGINE.match(arg.arg) and isinstance(d, ast.Constant) and isinstance(d.value, (int, float)) and (p.name, arg.arg) not in SEPARATI:
                        trovati.append(f"{p.name}:{nodo.name}({arg.arg}={d.value})")
    assert not trovati, f"margini numerici propri da ricondurre a MARGINE_RICERCA_KM o da documentare come separati: {trovati}"


def test_nomi_vecchi_dei_margini_rimossi():
    for p in ROOT.glob("*.py"):
        if p.name.startswith("test_"):
            continue
        t = p.read_text(encoding="utf-8")
        for vecchio in ("MARGINE_FUNZIONI_KM", "MARGINE_GRADI", "MARGIN_DEG", "margin_deg"):
            assert vecchio not in t, (p.name, vecchio)
    nb = json.dumps(json.loads((ROOT / "pipeline_unica_edh.ipynb").read_text(encoding="utf-8")), ensure_ascii=False)
    assert "MARGINE_FUNZIONI_KM" not in nb and nb.count("MARGINE_RICERCA_KM = ") == 1


def test_il_notebook_passa_il_margine_unico_a_tutte_le_ricerche():
    celle = [("".join(c["source"])) for c in json.loads((ROOT / "pipeline_unica_edh.ipynb").read_text(encoding="utf-8"))["cells"] if c["cell_type"] == "code"]
    testo = "\n".join(celle)
    for chiamata in ("IS.fetch_istat(", "SO.fetch_soil(", "AD.fetch_all(", "CL.ottieni_impermeabilizzazione(", "MOB.esegui(", "SS.enrich_zones_complete("):
        i = testo.index(chiamata)
        assert "margin_km=MARGINE_RICERCA_KM" in testo[i:i + 700], chiamata


def test_config_ha_un_solo_parametro_di_margine_e_lo_controlla():
    assert "MARGINE_RICERCA_KM" in CFG.nomi("5") and not any("MARGINE" in n for n in CFG.nomi("5b"))
    assert CFG.predefiniti("5")["MARGINE_RICERCA_KM"] == MG.MARGINE_RICERCA_KM
    ns = {"SHADE_SOURCE": "gba", "AOI_MODE": "coordinate"}
    CFG.completa(ns)
    ns["MARGINE_RICERCA_KM"] = 0
    with pytest.raises(ValueError, match="MARGINE_RICERCA_KM"):
        CFG.applica(ns, "5", mostra=False)
    ns["MARGINE_RICERCA_KM"] = 2.0
    try:
        CFG.applica(ns, "5", mostra=False)
        assert MG.risolvi() == 2.0
    finally:
        MG.imposta(1.0)


# ---- tabella dei margini e documento
def test_tabella_margini_elenca_unico_e_separati_e_il_documento_la_riporta():
    t = MG.tabella_margini()
    nomi = [r["nome"] for r in t]
    for n in ("MARGINE_RICERCA_KM", "SHADE_MARGIN_M", "CAL_BUFFER_KM", "PAD_CELLS", "raggi di accessibilita 300 / 500 m", "Sentinel-2 (NDVI, LST)"):
        assert n in nomi, n
    assert t[0]["gruppo"] == "unico" and all(r["gruppo"] in ("unico", "separato", "nessuno") and r["significato"] and r["nota"] for r in t)
    doc = (ROOT / "docs" / "MARGINI.md").read_text(encoding="utf-8")
    for r in t:
        assert r["nome"] in doc, r["nome"]
    assert MG.MOTIVAZIONE.split(",")[0] in doc


def test_valori_dei_margini_separati_coincidono_con_il_codice():
    pred = {n: v for sez in CFG.SEZIONI for n, v, *_ in CFG.SEZIONI[sez]["parametri"]}
    t = {r["nome"]: r for r in MG.tabella_margini()}
    assert t["SHADE_MARGIN_M"]["valore"] == pred["SHADE_MARGIN_M"] and t["CAL_BUFFER_KM"]["valore"] == pred["CAL_BUFFER_KM"] and t["PAD_CELLS"]["valore"] == pred["PAD_CELLS"]
    from edh_osm_guard import MAX_AREA_KM2
    assert t["OSM_MAX_AREA_KM2"]["valore"] == pred["OSM_MAX_AREA_KM2"] == MAX_AREA_KM2


# ---- riuso della cache per contenimento (anti-riscarico)
def test_clms_riusa_un_file_che_contiene_l_area(tmp_path):
    cart = tmp_path / CL.SOTTOCARTELLA
    cart.mkdir()
    (cart / "grande.tif").write_bytes(b"x")
    bb_grande = MG.bbox_wsen(_zone(), 2.0)
    idx = {"k1": {"stato": "scaricato", "file": "grande.tif", "risoluzione": "10m", "anno": 2024, "uid": "", "bbox_wsen": list(bb_grande)},
           "k2": {"stato": "scaricato", "file": "manca.tif", "risoluzione": "10m", "anno": 2024, "uid": "", "bbox_wsen": list(bb_grande)},
           "k3": {"stato": "scaricato", "file": "grande.tif", "risoluzione": "100m", "anno": 2024, "uid": "", "bbox_wsen": list(bb_grande)},
           "k4": {"stato": "scaricato", "file": "grande.tif", "risoluzione": "10m", "bbox_wsen": list(bb_grande)}}   # senza anno: non riusata
    k, v = CL.cerca_in_cache_contenuta(idx, cart, 2024, "10m", None, MG.bbox_wsen(_zone(), 1.0))
    assert k == "k1" and v["file"] == "grande.tif"
    assert CL.cerca_in_cache_contenuta(idx, cart, 2024, "10m", None, MG.bbox_wsen(_zone(), 3.0)) == (None, None)    # area piu grande: serve un nuovo download
    assert CL.cerca_in_cache_contenuta(idx, cart, 2023, "10m", None, MG.bbox_wsen(_zone(), 1.0)) == (None, None)    # altro anno
    assert CL.cerca_in_cache_contenuta(idx, cart, 2024, "10m", "uid-x", MG.bbox_wsen(_zone(), 1.0)) == (None, None)  # altro dataset


class _Resp:
    status_code = 200
    content = b"tiff"
    headers = {}
    text = ""


class _Sess:
    def __init__(self):
        self.calls = 0

    def post(self, *a, **k):
        self.calls += 1
        return _Resp()


def test_tcd_riusa_il_raster_in_cache_che_contiene_l_area(monkeypatch, tmp_path):
    zone = _zone()
    righe = {}

    def fake_read(content):
        return righe["arr"]
    monkeypatch.setattr(AD, "_read_tiff", fake_read)
    _, b2 = AD.utm_bounds(zone, 2.0)
    W, H, *_ = AD.plan_tiles(b2, 10)
    righe["arr"] = np.full((H, W), 40, dtype="uint8")
    s = _Sess()
    grande, _ = AD.fetch_cdse_raster(zone, AD.TCD_COLLECTION, "TCD", 2024, "t", session=s, cache_dir=tmp_path, margin_km=2.0)
    n = s.calls
    assert n >= 1
    piccolo, _ = AD.fetch_cdse_raster(zone, AD.TCD_COLLECTION, "TCD", 2024, "t", session=s, cache_dir=tmp_path, margin_km=1.0)
    assert s.calls == n, "nessuna nuova elaborazione: il file in cache contiene l'area"
    assert piccolo.sizes["x"] < grande.sizes["x"] and piccolo.sizes["y"] < grande.sizes["y"] and np.nanmax(piccolo.values) == 40
    _, b3 = AD.utm_bounds(zone, 3.0)
    W3, H3, *_ = AD.plan_tiles(b3, 10)
    righe["arr"] = np.full((H3, W3), 40, dtype="uint8")
    AD.fetch_cdse_raster(zone, AD.TCD_COLLECTION, "TCD", 2024, "t", session=s, cache_dir=tmp_path, margin_km=3.0)
    assert s.calls > n, "area piu grande di quella in cache: nuova elaborazione"


def test_provenienza_del_report_riporta_il_margine_di_ricerca():
    import edh_report_sections as S
    from docx import Document
    z = _zone()
    assert S.provenance(z)["margine_km"] is None and S._margine_status(S.provenance(z)) is None
    z.attrs["margine_ricerca_km"] = 1.0
    t = S._margine_status(S.provenance(z))
    assert t.startswith("1 km attorno alle zone") and "Sentinel-2 senza margine" in t and "300/500 m" in t
    d = Document()
    S.add_provenance_coverage(d, {"prov": S.provenance(z)})
    celle = [c.text for tb in d.tables for r in tb.rows for c in r.cells]
    assert "Margine di ricerca dei dati" in celle
