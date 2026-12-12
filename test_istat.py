# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
import zipfile
import numpy as np, geopandas as gpd, pytest
from shapely.geometry import box
import edh_istat as I


class R:
    def __init__(self, status=200, payload=None, text="", content=b""):
        self.status_code, self._p, self.text, self._c = status, payload, text, content

    def json(self):
        return self._p

    def iter_content(self, chunk_size=1):
        yield self._c


class S:
    def __init__(self, fn):
        self.fn, self.calls = fn, []

    def get(self, url, params=None, **kw):
        self.calls.append((url, params))
        return self.fn(url, params or {})


def _zones():
    return gpd.GeoDataFrame({"zone_id": ["Z"]}, geometry=[box(12.47, 41.87, 12.49, 41.89)], crs=4326)


def test_grid_polygons_e_posizione_roma():
    g = I.grid_polygons(["CRS3035RES1000mN2089000E4527000"])
    c = gpd.GeoSeries(g, crs=3035).to_crs(4326).iloc[0].representative_point()
    assert g[0].bounds == (4527000, 2089000, 4528000, 2090000)
    assert abs(c.x - 12.479) < 0.01 and abs(c.y - 41.878) < 0.01


def test_grid_polygons_id_non_valido():
    with pytest.raises(ValueError):
        I.grid_polygons(["xx"])


def test_locate_point():
    def fn(url, p):
        if "MapServer/12/" in url:
            return R(payload={"features": [{"attributes": {"COD_REG": 12, "DEN_REG": "Lazio"}}]})
        return R(payload={"features": [{"attributes": {"PRO_COM": 58091, "COMUNE": "Roma", "POP21": 2749031}}]})
    out = I.locate_point(41.89, 12.49, S(fn))
    assert out == {"cod_reg": 12, "regione": "Lazio", "pro_com": 58091, "comune": "Roma", "pop_comune_2021": 2749031}


def test_locate_point_fuori_italia():
    with pytest.raises(RuntimeError, match="nessuna regione"):
        I.locate_point(0, 0, S(lambda u, p: R(payload={"features": []})))


def test_rest_query_paginazione_e_errore():
    pages = [R(payload={"features": [{"attributes": {"a": 1}}], "exceededTransferLimit": True}),
             R(payload={"features": [{"attributes": {"a": 2}}]})]
    s = S(lambda u, p: pages.pop(0))
    assert I.rest_query("x", {}, s) == [{"a": 1}, {"a": 2}]
    assert s.calls[1][1]["resultOffset"] == 1
    with pytest.raises(RuntimeError, match="errore"):
        I.rest_query("x", {}, S(lambda u, p: R(payload={"error": {"code": 400}})))


def test_get_riprova_e_fallisce():
    s = S(lambda u, p: R(status=503))
    with pytest.raises(RuntimeError, match="503"):
        I._get("u", session=s, retries=2, pause=0)
    assert len(s.calls) == 2
    s = S(lambda u, p: R(status=404))
    with pytest.raises(RuntimeError, match="404"):
        I._get("u", session=s, retries=3, pause=0)
    assert len(s.calls) == 1


def test_fetch_grid_quota():
    rows = [{"attributes": {"GRD_ID": "CRS3035RES1000mN2089000E4527000", "CNTR_ID": "IT", "TOT_P_2021": 1000, "Y_GE65": 250}},
            {"attributes": {"GRD_ID": "CRS3035RES1000mN2089000E4528000", "CNTR_ID": "IT", "TOT_P_2021": 0, "Y_GE65": 0}}]
    g = I.fetch_grid(_zones(), session=S(lambda u, p: R(payload={"features": rows})))
    assert g.crs.to_epsg() == 3035 and g["quota65"].iloc[0] == 0.25 and np.isnan(g["quota65"].iloc[1])


def test_discover_region_zip():
    html = ('<a href="/storage/cartografia/basi_territoriali/2021/R12_21.zip">x</a>'
            '<a href="/storage/cartografia/basi_territoriali/WGS_84_UTM/2011/R12_11_WGS84.zip">y</a>')
    u = I.discover_region_zip(12, S(lambda u, p: R(text=html)))
    assert u == "https://www.istat.it/storage/cartografia/basi_territoriali/2021/R12_21.zip"
    with pytest.raises(RuntimeError, match="R05_21"):
        I.discover_region_zip(5, S(lambda u, p: R(text=html)))


def _make_zip(tmp_path):
    pytest.importorskip("pyogrio")
    secs = gpd.GeoDataFrame({"SEZ21": [1, 2, 3], "POP21": [100.0, None, 300.0], "FAM21": [40, None, 120]},
                            geometry=[box(12.470, 41.870, 12.480, 41.880), box(12.480, 41.870, 12.490, 41.880),
                                      box(13.50, 42.5, 13.51, 42.51)], crs=4326).to_crs(32632)
    d = tmp_path / "w"
    d.mkdir()
    secs.to_file(d / "R12_21_WGS84.shp")
    zp = tmp_path / "R12_21.zip"
    with zipfile.ZipFile(zp, "w") as z:
        for f in d.iterdir():
            z.write(f, f"SHP/{f.name}")
    return zp


def test_load_sections_e_build_census(tmp_path):
    zp = _make_zip(tmp_path)
    cache = tmp_path / "istat"
    cache.mkdir()
    (cache / "R12_21.zip").write_bytes(zp.read_bytes())
    sec = I.load_sections(12, _zones(), tmp_path, url="http://x/R12_21.zip")
    assert sorted(sec["SEZ21"]) == [1, 2]
    grid = gpd.GeoDataFrame({"GRD_ID": ["a"], "tot": [1000.0], "ge65": [250.0], "quota65": [0.25]},
                            geometry=gpd.GeoSeries(sec.to_crs(3035).union_all().envelope, crs=3035).values, crs=3035)
    with pytest.warns(UserWarning, match="POP21 nullo"):
        c = I.build_census(sec, grid)
    assert c["pop_tot"].sum() == 100 and c["pop_65p"].sum() == pytest.approx(25.0)
    assert set(c["quota65_fonte"]) == {"griglia 1 km"}


def test_build_census_senza_celle_usa_media():
    secs = gpd.GeoDataFrame({"POP21": [100.0]}, geometry=[box(0, 0, 100, 100)], crs=32632)
    far = gpd.GeoDataFrame({"tot": [10.0], "quota65": [0.3]}, geometry=[box(1e6, 1e6, 1e6 + 10, 1e6 + 10)], crs=32632)
    with pytest.warns(UserWarning, match="quota media"):
        c = I.build_census(secs, far)
    assert c["pop_65p"].iloc[0] == pytest.approx(30.0) and c["quota65_fonte"].iloc[0] == "media area"


def test_fetch_istat_errori_indipendenti(tmp_path):
    out = I.fetch_istat(_zones(), cache_dir=tmp_path, session=S(lambda u, p: R(status=404)), retries=1, pause=0)
    st = out["status"]
    assert st["localizzazione"]["stato"] == "errore" and st["griglia"]["stato"] == "errore"
    assert st["sezioni"]["stato"] == "non disponibile" and st["censimento"]["stato"] == "non disponibile"
    assert out["census"] is None


# ---------------------------------------------------------------- sezioni fittizie (12/12/2026)
X0, Y0 = 290000.0, 4640000.0      # UTM 33N (Roma): coordinate metriche per costruire sezioni di dimensione nota


def _b(x, y, w, h):
    return box(X0 + x, Y0 + y, X0 + x + w, Y0 + y + h)


def _sez_fittizie(**extra):
    """Zona piccola (500 m x 500 m) con una sezione reale e, dentro la zona, la sezione fittizia 8888801 (30 x 30 m = 900 m2, 6825 residenti, COD_TIPO_S 100)."""
    d = {"SEZ21": ["0000001", "8888801"], "COD_TIPO_S": [1, 100], "POP21": [500.0, 6825.0], "FAM21": [200, 5807], "ABI21": [250, 0], "EDI21": [10, 0]}
    d.update(extra)
    return gpd.GeoDataFrame(d, geometry=[_b(0, 0, 500, 500), _b(100, 100, 30, 30)], crs=32633)


def _grid_plausibile():
    return gpd.GeoDataFrame({"tot": [1e4], "quota65": [0.2]}, geometry=[box(X0 - 1000, Y0 - 1000, X0 + 3000, Y0 + 3000)], crs=32633)


def _zone_piccola(ids=("Z1",), geoms=None):
    geoms = geoms or [_b(0, 0, 500, 500)]
    return gpd.GeoDataFrame({"zone_id": list(ids)}, geometry=geoms, crs=32633).to_crs(4326)


def test_motivo_fittizia_prefissi_tipo_e_formati_del_codice():
    g = gpd.GeoDataFrame({"SEZ21": [8888801, 8888881.0, "9999991", "0000123", "8887000", None], "COD_TIPO_S": [1, 1, 1, 100, 1, 100]},
                         geometry=[box(0, 0, 1, 1)] * 6, crs=32633)
    m = I.motivo_fittizia(g)
    assert list(m != "") == [True, True, True, True, False, True]
    assert "88888xx" in m.iloc[0] and "88888xx" in m.iloc[1] and "999999x" in m.iloc[2] and "COD_TIPO_S 100" in m.iloc[3] and "COD_TIPO_S 100" in m.iloc[5]
    # senza SEZ21 si usano le ultime 7 cifre di SEZ21_ID (580918888801 = comune 58091 + sezione 8888801)
    g2 = gpd.GeoDataFrame({"SEZ21_ID": [580918888801, 580910000012]}, geometry=[box(0, 0, 1, 1)] * 2, crs=32633)
    assert list(I.motivo_fittizia(g2) != "") == [True, False]
    # senza nessuno dei campi: nessuna sezione fittizia, nessun errore
    assert (I.motivo_fittizia(gpd.GeoDataFrame({"POP21": [1.0]}, geometry=[box(0, 0, 1, 1)], crs=32633)) == "").all()


def test_escludi_toglie_la_sezione_fittizia_da_popolazione_densita_e_anziani():
    import edh_socio as SO
    z = _zone_piccola()
    esc = I.build_census(_sez_fittizie(), _grid_plausibile(), sezioni_fittizie="escludi", zones=z)
    man = I.build_census(_sez_fittizie(), _grid_plausibile(), sezioni_fittizie="mantieni", zones=z)
    assert len(esc) == 1 and esc["pop_tot"].sum() == 500 and esc["pop_65p"].sum() == pytest.approx(100.0)
    assert len(man) == 2 and man["pop_tot"].sum() == 7325 and man["pop_65p"].sum() == pytest.approx(1465.0)
    de = SO.zone_demography(z, esc, "pop_tot", "pop_65p", min_coverage=0.0)
    dm = SO.zone_demography(z, man, "pop_tot", "pop_65p", min_coverage=0.0)
    assert de["popolazione"].iloc[0] == pytest.approx(500.0) and de["densita_ab_km2"].iloc[0] == pytest.approx(500 / 0.25, rel=1e-3)
    assert dm["popolazione"].iloc[0] > 7000 and dm["densita_ab_km2"].iloc[0] > 25000
    assert "escluse" in esc.attrs["fonte"] and "escluse" not in man.attrs["fonte"]


def test_predefinito_e_escludi_e_modo_non_valido_solleva():
    assert len(I.build_census(_sez_fittizie(), _grid_plausibile())) == 1
    with pytest.raises(ValueError, match="sezioni_fittizie"):
        I.build_census(_sez_fittizie(), _grid_plausibile(), sezioni_fittizie="boh")
    with pytest.raises(ValueError, match="sezioni_fittizie"):
        I.fetch_istat(_zone_piccola(), sezioni_fittizie="boh")


def test_conteggi_per_zona_e_totale_ripartiti_per_area():
    secs = gpd.GeoDataFrame({"SEZ21": ["0000001", "0000002", "8888801", "9999991"], "COD_TIPO_S": [1, 1, 100, 99],
                             "POP21": [500.0, 800.0, 6825.0, 40.0], "FAM21": [200, 300, 5807, 15], "ABI21": [250, 100, 0, 5], "EDI21": [10, 12, 0, 1]},
                            geometry=[_b(0, 0, 500, 500), _b(500, 0, 500, 500), _b(100, 100, 30, 30), _b(900, 900, 50, 50)], crs=32633)
    z = _zone_piccola(("Z1", "Z2"), [_b(0, 0, 500, 500), _b(500, 0, 500, 1000)])
    info = I.build_census(secs, _grid_plausibile(), zones=z).attrs["sezioni_istat"]
    fi = info["fittizie"]
    pz = {r["zone_id"]: r for r in fi["per_zona"]}
    assert info["modo"] == "escludi" and fi["n_sezioni"] == 2 and fi["n_sezioni_intere"] == 2
    assert pz["Z1"]["n_sezioni"] == 1 and pz["Z1"]["residenti"] == pytest.approx(6825.0) and pz["Z1"]["famiglie"] == pytest.approx(5807.0)
    assert pz["Z2"]["n_sezioni"] == 1 and pz["Z2"]["residenti"] == pytest.approx(40.0)
    assert fi["residenti"] == pytest.approx(6865.0) and fi["residenti_area"] == pytest.approx(500 + 800 + 6825 + 40)
    assert fi["quota_residenti_area_%"] == pytest.approx(100 * 6865 / 8165, abs=0.01)
    assert {e["sez21"] for e in fi["elenco"]} == {"8888801", "9999991"} and fi["elenco"][0]["area_m2"] == pytest.approx(900.0, rel=1e-3)
    # una zona parziale: i residenti sono ripartiti per area (meta della sezione 9999991 fuori dalla zona)
    z3 = _zone_piccola(("Z3",), [_b(900, 900, 25, 50)])
    f3 = I.build_census(secs, _grid_plausibile(), zones=z3).attrs["sezioni_istat"]["fittizie"]
    assert f3["residenti"] == pytest.approx(20.0, rel=1e-3) and f3["n_sezioni"] == 1


def test_riepilogo_senza_sezioni_fittizie_e_testo():
    secs = _sez_fittizie().iloc[[0]].reset_index(drop=True)
    info = I.build_census(secs, _grid_plausibile(), zones=_zone_piccola()).attrs["sezioni_istat"]
    assert info["fittizie"]["n_sezioni"] == 0 and info["fittizie"]["per_zona"][0]["n_sezioni"] == 0
    assert any("nessuna nell'area" in r for r in I.testo_sezioni(info))
    assert I.testo_sezioni(None) == []


def test_avvisi_densita_e_residenti_senza_edifici_o_abitazioni_non_escludono(recwarn):
    secs = gpd.GeoDataFrame({"SEZ21": ["0000001", "0000002", "0000003", "0000004"], "COD_TIPO_S": [1, 1, 1, 1], "POP21": [500.0, 300.0, 80.0, 0.0],
                             "FAM21": [200, 100, 30, 0], "ABI21": [250, 0, 40, 0], "EDI21": [10, 5, 0, 0]},
                            geometry=[_b(0, 0, 500, 500), _b(500, 0, 100, 100), _b(600, 0, 100, 100), _b(700, 0, 100, 100)], crs=32633)
    # sezione 2: 300 ab su 1 ha = 30000 ab/km2 (sotto soglia) ma zero abitazioni; sezione 3: zero edifici; sezione 4: zero residenti, non segnalata
    z = _zone_piccola(("Z1",), [_b(0, 0, 800, 500)])
    c = I.build_census(secs, _grid_plausibile(), zones=z)
    an = c.attrs["sezioni_istat"]["anomalie"]
    assert len(c) == 4 and an["densita_alta"]["n"] == 0 and an["residenti_senza_edifici_o_abitazioni"]["n"] == 2
    assert {e["sez21"] for e in an["residenti_senza_edifici_o_abitazioni"]["elenco"]} == {"0000002", "0000003"}
    assert any("zero edifici o zero abitazioni" in str(w.message) for w in recwarn.list)
    # densita > 100000 ab/km2: 2000 ab su 100 m2 (non fittizia: nessuna esclusione, solo avviso)
    secs2 = gpd.GeoDataFrame({"SEZ21": ["0000001", "0000009"], "COD_TIPO_S": [1, 1], "POP21": [500.0, 2000.0], "ABI21": [250, 900], "EDI21": [10, 40]},
                             geometry=[_b(0, 0, 500, 500), _b(10, 10, 10, 10)], crs=32633)
    c2 = I.build_census(secs2, _grid_plausibile(), zones=_zone_piccola())
    a2 = c2.attrs["sezioni_istat"]["anomalie"]
    assert len(c2) == 2 and a2["densita_alta"]["n"] == 1 and a2["densita_alta"]["elenco"][0]["sez21"] == "0000009" and a2["densita_alta"]["elenco"][0]["densita_ab_km2"] > 1e7 * 0.01
    t = " ".join(I.testo_sezioni(c2.attrs["sezioni_istat"]))
    assert "AVVISO" in t and "0000009" in t and "non escluse" in t


def test_colonne_edifici_abitazioni_assenti_dichiarate():
    secs = _sez_fittizie().drop(columns=["ABI21", "EDI21"])
    info = I.build_census(secs, _grid_plausibile(), zones=_zone_piccola()).attrs["sezioni_istat"]
    assert info["anomalie"]["colonne_assenti"] == ["EDI21", "ABI21"] and info["anomalie"]["residenti_senza_edifici_o_abitazioni"]["n"] == 0
    assert any("non eseguito" in r and "EDI21" in r for r in I.testo_sezioni(info))


def test_fetch_istat_passa_il_modo_e_riporta_il_riepilogo(monkeypatch):
    z = _zone_piccola()
    monkeypatch.setattr(I, "fetch_grid", lambda *a, **k: _grid_plausibile().assign(GRD_ID="x").pipe(lambda g: (g.attrs.update(fonte="griglia finta"), g)[1]))
    monkeypatch.setattr(I, "load_sections", lambda *a, **k: _sez_fittizie().pipe(lambda g: (g.attrs.update(fonte="sezioni finte"), g)[1]))
    for modo, n in (("escludi", 1), ("mantieni", 2)):
        out = I.fetch_istat(z, cod_reg=12, sezioni_fittizie=modo)
        assert len(out["census"]) == n and out["sezioni_istat"]["modo"] == modo
        d = out["status"]["censimento"]["dettaglio"]["sezioni_fittizie"]
        assert d == {"modo": modo, "sezioni": 1, "residenti": pytest.approx(6825.0)}
    assert I.fetch_istat(z, cod_reg=12, sezioni_fittizie="escludi")["status"]["censimento"]["dettaglio"]["pop_tot"] == 500


def test_report_e_manifest_dichiarano_le_sezioni(tmp_path):
    import json
    import edh_report_sections as RS
    census = I.build_census(_sez_fittizie(), _grid_plausibile(), zones=_zone_piccola())
    z = _zone_piccola()
    z.attrs["sezioni_istat"] = census.attrs["sezioni_istat"]
    prov = RS.provenance(z)
    t = RS._sezioni_status(prov)
    assert "1 sezioni fittizie escluse" in t and "6 825 residenti" in t and "%" in t
    assert any("8888801" in r for r in RS.sezioni_lines(prov))
    man = I.aggiungi_al_manifest(tmp_path, z)
    d = json.loads(man.read_text(encoding="utf-8"))
    assert d["sezioni_istat"]["modo"] == "escludi" and d["sezioni_istat"]["fittizie"]["per_zona"][0]["residenti"] == pytest.approx(6825.0)
    # le altre voci del manifest restano; senza riepilogo (censimento non caricato) non scrive nulla e senza zone in mantieni lo dichiara
    (tmp_path / "pipeline_manifest.json").write_text(json.dumps({"run_id": "r1", "risk_status": "computed"}), encoding="utf-8")
    I.aggiungi_al_manifest(tmp_path, z)
    d2 = json.loads((tmp_path / "pipeline_manifest.json").read_text(encoding="utf-8"))
    assert d2["run_id"] == "r1" and d2["risk_status"] == "computed" and "sezioni_istat" in d2
    assert I.aggiungi_al_manifest(tmp_path, _zone_piccola()) is None
    z2 = _zone_piccola()
    z2.attrs["sezioni_istat"] = I.build_census(_sez_fittizie(), _grid_plausibile(), sezioni_fittizie="mantieni", zones=z2).attrs["sezioni_istat"]
    assert "mantenute" in RS._sezioni_status(RS.provenance(z2))
    assert RS._sezioni_status(RS.provenance(_zone_piccola())) is None


def test_parametro_sezioni_fittizie_in_avanzate_sezione_5():
    import edh_config as CFG
    assert CFG.predefiniti("5")["SEZIONI_FITTIZIE"] == "escludi" and "SEZIONI_FITTIZIE" in CFG.nomi("5")
    ns = dict(CFG.predefiniti("5"), SEZIONI_FITTIZIE="boh", AOI_MODE="coordinate", SHADE_SOURCE="gba")
    CFG.completa(ns)
    ns["SEZIONI_FITTIZIE"] = "boh"
    with pytest.raises(ValueError, match="SEZIONI_FITTIZIE"):
        CFG.applica(ns, "5", mostra=False)
