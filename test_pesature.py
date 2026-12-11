# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""AC-09: pesature (area, popolazione, celle contate), area di intersezione cella-zona, regole di selezione e di aggregazione separate,
zona molto piu piccola della cella, alias tree_canopy_pct, dichiarazione della risoluzione della radiazione. Geometrie e dati sintetici: nessuna rete."""
import numpy as np
import pandas as pd
import pytest
import xarray as xr
import geopandas as gpd
from shapely.geometry import box

import edh_gridarea as GA
import edh_metadata as MD
import edh_pesature as P
import edh_radiation as RAD
import edh_report_indici_nuovi as RN
from test_report_indici_nuovi import _clim_sint, _res_sintetico

LAT, LON = np.array([41.8, 41.9, 42.0]), np.array([12.4, 12.5, 12.6])   # celle di 0,1 gradi; la cella centrale e 41,85-41,95 / 12,45-12,55


def _mappa(vals=None):
    v = np.arange(9.0).reshape(3, 3) if vals is None else np.asarray(vals, float)
    return xr.DataArray(v, coords={"latitude": LAT, "longitude": LON}, dims=("latitude", "longitude"))


def _zone(geoms, pop=None):
    d = {"zone_id": [str(i) for i in range(len(geoms))]}
    if pop is not None:
        d["popolazione"] = pop
    return gpd.GeoDataFrame(d, geometry=geoms, crs=4326)


@pytest.fixture(autouse=True)
def _pulito():
    GA.restore()
    yield
    GA.restore()


# ---------------------------------------------------------------------------------------------------------------
# Zona molto piu piccola della cella
# ---------------------------------------------------------------------------------------------------------------
def test_zona_piccola_cella_colorata_ma_senza_peso_se_tocca_solo_il_bordo():
    z = _zone([box(12.45, 41.89, 12.48, 41.91)], [500.0])       # dentro la cella centrale, sul bordo ovest: tocca la cella a ovest in una linea
    colorate = GA.area_cell_mask(LAT, LON, z)
    assert colorate[1, 1] and colorate[1, 0]                       # map_selection_rule: la cella a ovest e colorata (contesto)
    w, regola = P.pesi(LAT, LON, "area", area=z)
    assert w.values[1, 1] > 0 and w.values[1, 0] == 0              # aggregation_rule: la cella a ovest non pesa
    assert (w.values > 0).sum() == 1 and regola["celle_con_intersezione"] == 1
    m = _mappa()
    st = P.statistiche_pesate(m, w)
    assert st["n_celle"] == 1 and st["media"] == pytest.approx(4.0) and st["minimo"] == st["massimo"] == 4.0
    # includere tutte le celle colorate nella media cambierebbe la quantita stimata
    assert float(m.values[colorate].mean()) != pytest.approx(st["media"])


def test_area_intersezione_conserva_l_area_della_zona():
    g = box(12.47, 41.88, 12.53, 41.92)       # tutta dentro la cella centrale
    ins = P.area_intersezione_km2(LAT, LON, _zone([g]))
    ref = float(gpd.GeoSeries([g], crs=4326).to_crs(6933).area.iloc[0] / 1e6)
    assert ins.sum() == pytest.approx(ref, rel=1e-9) and ins[1, 1] == pytest.approx(ref, rel=1e-9)
    g2 = box(12.4, 41.8, 12.6, 42.0)          # a cavallo di piu celle: la somma delle intersezioni resta l'area della zona
    ins2 = P.area_intersezione_km2(LAT, LON, _zone([g2]))
    ref2 = float(gpd.GeoSeries([g2], crs=4326).to_crs(6933).area.iloc[0] / 1e6)
    assert ins2.sum() == pytest.approx(ref2, rel=1e-9)


def test_zone_sovrapposte_non_contano_due_volte():
    g = box(12.47, 41.88, 12.53, 41.92)
    una = P.area_intersezione_km2(LAT, LON, _zone([g]))
    due = P.area_intersezione_km2(LAT, LON, _zone([g, g]))
    assert due.sum() == pytest.approx(una.sum(), rel=1e-9)


# ---------------------------------------------------------------------------------------------------------------
# Tre pesature
# ---------------------------------------------------------------------------------------------------------------
def _due_zone():
    # zona A tutta nella cella (0,0) con 1000 abitanti; zona B a cavallo delle celle (1,1) e (1,2) con 3000 abitanti, meta e meta
    a = box(12.36, 41.76, 12.39, 41.79)
    b = box(12.50, 41.88, 12.60, 41.92)
    return _zone([a, b], [1000.0, 3000.0])


def test_popolazione_conservata_nell_intersezione():
    z = _due_zone()
    w, r = P.pesi(LAT, LON, "popolazione", zone=z)
    assert w.values.sum() == pytest.approx(4000.0, rel=1e-9) and r["popolazione_coperta_pct"] == pytest.approx(100.0)
    assert w.values[0, 0] == pytest.approx(1000.0, rel=1e-9)
    assert w.values[1, 1] + w.values[1, 2] == pytest.approx(3000.0, rel=1e-9) and w.values[1, 1] == pytest.approx(w.values[1, 2], rel=1e-3)


def test_popolazione_fuori_dalla_griglia_non_e_assegnata_e_lo_dichiara():
    z = _zone([box(12.55, 41.88, 12.75, 41.92)], [1000.0])    # solo un quarto dentro la griglia (fino a 12,65)
    w, r = P.pesi(LAT, LON, "popolazione", zone=z)
    assert r["popolazione_coperta_pct"] < 100 and w.values.sum() == pytest.approx(r["popolazione_assegnata"])


def test_invarianza_al_riordino_delle_zone():
    z = _due_zone()
    zr = z.iloc[::-1].reset_index(drop=True)
    for p in P.PESATURE:
        w1, _ = P.pesi(LAT, LON, p, area=z, zone=z)
        w2, _ = P.pesi(LAT, LON, p, area=zr, zone=zr)
        np.testing.assert_allclose(w1.values, w2.values, rtol=1e-9)


def test_tre_pesature_danno_risultati_diversi_e_dichiarano_la_regola():
    z = _due_zone()
    m = _mappa()
    t = P.confronto_pesature(m, area=z, zone=z).set_index("pesatura")
    assert set(t.index) == {"area", "popolazione", "celle"}
    assert t.loc["celle", "n_celle"] == 3 and t.loc["celle", "media"] == pytest.approx((0 + 4 + 5) / 3)
    # popolazione: (0*1000 + 4*1500 + 5*1500)/4000 ; area: A piccola (0,03x0,03) e B (0,1x0,04) ripartita metà e metà
    assert t.loc["popolazione", "media"] == pytest.approx((0 * 1000 + 4 * 1500 + 5 * 1500) / 4000, rel=1e-3)
    assert len({round(t.loc[p, "media"], 4) for p in P.PESATURE}) == 3
    assert t.loc["area", "aggregation_rule"] == "area_intersezione" and t.loc["popolazione", "aggregation_rule"] == "popolazione_ripartita"
    assert t.loc["celle", "aggregation_rule"] == "celle_contate"
    assert (t["map_selection_rule"] == "intersezione_qualsiasi_punto").all()


def test_popolazione_senza_zone_non_viene_sostituita_in_silenzio():
    t = P.confronto_pesature(_mappa(), area=_zone([box(12.47, 41.88, 12.53, 41.92)])).set_index("pesatura")   # zone senza colonna popolazione
    assert "non calcolabile" in t.loc["popolazione", "nota"] and np.isnan(t.loc["popolazione", "media"])
    assert t.loc["area", "n_celle"] == 1
    with pytest.raises(ValueError):
        P.pesi(LAT, LON, "popolazione")
    with pytest.raises(ValueError):
        P.pesi(LAT, LON, "volume")


def test_senza_geometria_ripiego_cos_lat_dichiarato():
    mask = xr.DataArray(np.array([[0, 0, 0], [0, 1, 1], [0, 0, 0]], float), coords={"latitude": LAT, "longitude": LON}, dims=("latitude", "longitude"))
    w, r = P.pesi(LAT, LON, "area", mask=mask)
    assert r["aggregation_rule"]["id"] == "cos_lat_centri" and r["map_selection_rule"]["id"] == "centro_in_geometria"
    np.testing.assert_allclose(w.values[1, 1:], np.cos(np.deg2rad(41.9)))
    assert w.values[0, 0] == 0
    wc, rc = P.pesi(LAT, LON, "celle", mask=mask)
    assert wc.values.sum() == 2 and rc["aggregation_rule"]["id"] == "celle_contate"


def test_area_pesa_come_la_cella_e_segue_cos_lat_su_griglia_regolare():
    lat = np.array([60.0, 60.5]); lon = np.array([0.0, 0.5])
    z = _zone([box(-1.0, 59.0, 2.0, 62.0)])      # contiene tutte le celle intere
    w, _ = P.pesi(lat, lon, "area", area=z)
    ac = P.area_celle_km2(lat, lon)
    np.testing.assert_allclose(w.values, ac, rtol=1e-9)
    assert w.values[1, 0] / w.values[0, 0] == pytest.approx(np.cos(np.deg2rad(60.5)) / np.cos(np.deg2rad(60.0)), rel=2e-3)


# ---------------------------------------------------------------------------------------------------------------
# Quantili pesati e comportamento esistente
# ---------------------------------------------------------------------------------------------------------------
def test_quantili_pesati_regola_invariata_e_condivisa():
    assert RN.quantile_pesato is P.quantile_pesato
    v = np.array([3.0, 1.0, 7.0, 5.0, 9.0])
    assert P.quantile_pesato(v, np.ones(5), 0.5) == pytest.approx(np.median(v))
    assert P.quantile_pesato([1, 2, 3], [1, 1, 2], 0.5) == pytest.approx(2 + 0.125 / 0.375)
    assert "posizione" in P.REGOLA_QUANTILE


def test_statistiche_pesate_pesi_uguali_mediana_semplice_e_peso_zero_escluso():
    m = _mappa()
    w = xr.ones_like(m)
    st = P.statistiche_pesate(m, w)
    assert st["mediana"] == pytest.approx(np.median(m.values)) and st["n_celle"] == 9
    w0 = w.copy(); w0[0, 0] = 0.0
    st0 = P.statistiche_pesate(m, w0)
    assert st0["n_celle"] == 8 and st0["minimo"] == 1.0
    assert P.statistiche_pesate(m * np.nan, w)["n_celle"] == 0


def test_statistiche_spaziali_senza_pesi_invariate():
    mp = xr.DataArray([[1.0, 3.0], [5.0, 7.0]], dims=("latitude", "longitude"), coords={"latitude": [0.0, 60.0], "longitude": [12.0, 12.1]})
    st = RN.statistiche_spaziali(mp)
    assert st["n"] == 4 and st["media"] == pytest.approx((1 + 3 + 0.5 * 5 + 0.5 * 7) / 3)
    uguale = RN.statistiche_spaziali(mp, xr.ones_like(mp))
    assert uguale["media"] == pytest.approx(4.0) and uguale["n"] == 4 and set(uguale) == set(st)


def test_tabella_spaziale_con_pesi_esplicit_e_default_invariato():
    res = _res_sintetico({"R10mm": ([10, 20], [12, 26])})
    base = RN.tabella_spaziale(_clim_sint(), res)
    r0 = base[(base.indice == "R10mm") & (base.periodo == "storico")].iloc[0]
    assert r0.media == pytest.approx((10 + 0.5 * 20) / 1.5)
    pw = xr.DataArray([[1.0], [3.0]], coords={"latitude": [0.0, 60.0], "longitude": [12.0]}, dims=("latitude", "longitude"))
    t = RN.tabella_spaziale(_clim_sint(), res, pesi=pw)
    r1 = t[(t.indice == "R10mm") & (t.periodo == "storico")].iloc[0]
    assert r1.media == pytest.approx((10 * 1 + 20 * 3) / 4) and r1.n_celle == 2
    pw0 = pw.copy(); pw0[1, 0] = 0.0
    r2 = RN.tabella_spaziale(_clim_sint(), res, pesi=pw0).query("indice == 'R10mm' and periodo == 'storico'").iloc[0]
    assert r2.n_celle == 1 and r2.massimo == 10


# ---------------------------------------------------------------------------------------------------------------
# Regole separate: gancio, manifest, report
# ---------------------------------------------------------------------------------------------------------------
def test_regole_separate_e_predefinite():
    r = P.regole("area", True)
    assert r["map_selection_rule"]["id"] != r["aggregation_rule"]["id"]
    assert set(r) >= {"map_selection_rule", "aggregation_rule"}
    r0 = P.regole_predefinite({"gdf": _zone([box(12.47, 41.88, 12.53, 41.92)])})
    assert r0["map_selection_rule"]["id"] == "centro_in_geometria" and r0["aggregation_rule"]["id"] == "cos_lat_centri"   # gancio non attivo
    GA.apply()
    r1 = P.regole_predefinite({"gdf": _zone([box(12.47, 41.88, 12.53, 41.92)])})
    assert r1["map_selection_rule"]["id"] == "intersezione_qualsiasi_punto" and r1["aggregation_rule"]["id"] == "cos_lat_centri"


def test_gridarea_salva_la_regola_di_selezione_nel_risultato():
    import edh_gridmap as G
    from test_gridarea import _res
    GA.apply()
    cs = G.cell_stats(_res(_zone([box(12.41, 41.91, 12.44, 41.94)])), include_hourly=False)
    assert cs["map_selection_rule"] == "intersezione_qualsiasi_punto" and "aggregation_rule" not in cs


def test_manifest_contiene_le_due_regole_separate():
    res = _res_sintetico({"R10mm": ([10, 20], [12, 26])})
    man = MD.build_manifest(res)
    assert man["regole_spaziali"]["map_selection_rule"]["id"] and man["regole_spaziali"]["aggregation_rule"]["id"]
    assert "quantili" in man["regole_spaziali"]["aggregation_rule"]
    esplicite = MD.build_manifest(dict(res, regole_spaziali=P.regole("popolazione", True)))
    assert esplicite["regole_spaziali"]["aggregation_rule"]["id"] == "popolazione_ripartita"
    MD.dumps(man)    # serializzabile
    assert "regole_spaziali" not in MD.build_manifest(None) and "radiazione_risoluzione" not in man


# ---------------------------------------------------------------------------------------------------------------
# Radiazione e verde
# ---------------------------------------------------------------------------------------------------------------
def test_dichiarazione_risoluzione_radiazione():
    rad = xr.Dataset(coords={"latitude": [41.6, 41.95, 42.3], "longitude": [12.2, 12.55]})
    fine = xr.Dataset(coords={"latitude": np.arange(41.8, 42.0, 0.044), "longitude": np.arange(12.4, 12.6, 0.044)})
    d = RAD.dichiarazione_risoluzione(rad, fine)
    assert d["risoluzione_nativa_gradi"] == pytest.approx(0.35, abs=1e-3) and d["risoluzione_nativa_misurata"] is True
    assert d["griglia_fine_gradi"] == pytest.approx(0.044, abs=1e-3)
    assert "interpolazione lineare" in d["ricampionamento"] and "non aumenta" in d["avvertenza"]
    assert all("modellata" in v for v in d["variabili"].values())
    nd = RAD.dichiarazione_risoluzione()
    assert nd["risoluzione_nativa_misurata"] is False and nd["risoluzione_nativa_gradi"] == 0.35


def test_run_sun_analysis_registra_la_risoluzione(monkeypatch):
    import edh_risk_sun as S
    rad = xr.Dataset({"avg_sdswrf": (("latitude", "longitude"), np.ones((2, 2)))}, coords={"latitude": [41.6, 41.95], "longitude": [12.2, 12.55]})
    res = _res_sintetico({"R10mm": ([10, 20], [12, 26])})
    res["windows"] = ((2000, 2001), (2030, 2031))
    res["raw_h"] = res["raw_f"] = xr.Dataset(coords={"latitude": [0.0, 60.0], "longitude": [12.0]})
    monkeypatch.setattr(RAD, "extract_standard", lambda *a, **k: (rad, None))
    monkeypatch.setattr(S, "compute_sun_indicators", lambda raw, rad_, **kw: xr.Dataset({"sole_x": ((), 1.0)}))
    monkeypatch.setattr(S, "merge_sun", lambda r, h, f: dict(r))
    out = S.run_sun_analysis(None, res)
    assert out["radiazione_risoluzione"]["risoluzione_nativa_gradi"] == pytest.approx(0.35, abs=1e-3)
    assert MD.build_manifest(out)["radiazione_risoluzione"]["risoluzione_nativa_misurata"] is True


def test_tree_canopy_pct_alias_di_verde_pct():
    import edh_socio as SO
    z = _zone([box(0, 0, 1, 1), box(1, 0, 2, 1)])
    demo = pd.DataFrame({"popolazione": [100.0, 200.0], "anziani_pct": [10.0, 20.0]}, index=pd.Index(["0", "1"], name="zone_id"))
    tc = pd.DataFrame({"media": [30.0, 40.0]}, index=demo.index)
    t = SO.build_zone_table(z, demo, tree_cover=tc)
    assert list(t["verde_pct"]) == [30.0, 40.0] and list(t["tree_canopy_pct"]) == list(t["verde_pct"])
    assert "chioma" in t.attrs["fonti"]["tree_canopy_pct"] and "chioma" in t.attrs["fonti"]["verde_pct"]
    assert "tree_canopy_pct" not in SO.build_zone_table(z, demo).columns


def test_sezione_report_dichiara_le_regole_e_le_tre_pesature(tmp_path):
    from docx import Document
    pt = lambda y0, k: xr.Dataset({v: (("site", "year"), [[k, k + 1.0]]) for v in ("TX90p", "GDD_winkler", "winkler_class")}, coords={"site": [0], "year": [y0, y0 + 1]})
    tab = P.confronto_pesature(_mappa(), area=_due_zone(), zone=_due_zone())
    res = dict(ind_h=pt(2000, 10.0), ind_f=pt(2030, 20.0), base=dict(base=(2000, 2001), n_anni=2, origine="automatico", storico=(2000, 2001), avviso=""),
               tabella_pesature=tab)
    clim = dict(windows=((2000, 2001), (2030, 2031)), mask=None, ind_h=pt(2000, 0.0), ind_f=pt(2030, 0.0))
    cards = RN.schede(clim, res, None, outdir=tmp_path / "png", basemap=False, dpi=50)
    doc = Document(); RN.add_section(doc, {"fig": 0}, 3, clim, res, cards)
    testo = "\n".join(p.text for p in doc.paragraphs) + "\n" + "\n".join(c.text for t in doc.tables for r in t.rows for c in r.cells)
    assert "Regola di selezione delle celle" in testo and "distinta dalla selezione delle celle" in testo and "map_selection_rule" not in testo
    assert "area_intersezione" in testo and "popolazione_ripartita" in testo and "celle_contate" in testo
    assert "Tre pesature distinte" in testo
