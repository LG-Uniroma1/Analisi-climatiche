# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Caricamento dei file d'ingresso (edh_caricamento): finestra di Colab simulata, domanda da terminale simulata, lettura di GeoPackage
(anche multilayer), GeoJSON, Shapefile (anche senza .prj) e ZIP (gpkg, geojson, shapefile in sottocartella, piu candidati, path traversal),
CRS diverso da 4326, ingressi facoltativi delle sezioni avanzate. Solo file sintetici in tmp_path."""
import sys
import types
import zipfile
from pathlib import Path

import geopandas as gpd
import pytest
from shapely.geometry import LineString, Point, Polygon, box

import edh_caricamento as CAR


def _zone(n=2):
    return gpd.GeoDataFrame({"nome": [f"Zona {i + 1}" for i in range(n)], "pop": [100 * (i + 1) for i in range(n)]},
                            geometry=[box(12.40 + 0.05 * i, 41.80, 12.44 + 0.05 * i, 41.84) for i in range(n)], crs=4326)


def _shp(cartella, nome="zone", prj=True, gdf=None):
    cartella.mkdir(parents=True, exist_ok=True)
    p = cartella / f"{nome}.shp"
    (gdf if gdf is not None else _zone()).to_file(p)
    if not prj:
        (cartella / f"{nome}.prj").unlink()
    return p


def _zip(dest, file_e_nomi):
    with zipfile.ZipFile(dest, "w") as zf:
        for f, arc in file_e_nomi:
            zf.writestr(zipfile.ZipInfo(arc), Path(f).read_bytes())        # nome interno conservato tale e quale (anche «../» o «/»)
    return dest


class _Messaggi(list):
    def __call__(self, *a):
        self.append(" ".join(str(x) for x in a))


# ---------------------------------------------------------------- formati
def test_geojson_e_colonna_nome_riconosciuta(tmp_path):
    p = tmp_path / "z.geojson"
    _zone().to_file(p, driver="GeoJSON")
    g = CAR.leggi_zone(p, stampa=_Messaggi())
    assert list(g["name"]) == ["Zona 1", "Zona 2"] and g.crs.to_epsg() == 4326 and "pop" in g.columns
    assert g.attrs["caricamento"]["colonna_id"] == "nome"


def test_gpkg_multilayer_scelta_per_parametro_o_unico_poligonale(tmp_path):
    p = tmp_path / "m.gpkg"
    _zone().to_file(p, layer="zone", driver="GPKG")
    gpd.GeoDataFrame({"n": [1]}, geometry=[Point(12.4, 41.8)], crs=4326).to_file(p, layer="punti", driver="GPKG")
    gpd.GeoDataFrame({"n": [1]}, geometry=[box(12.3, 41.7, 12.5, 41.9)], crs=4326).to_file(p, layer="confine", driver="GPKG")
    assert {n for n, _t in CAR.layer_gpkg(p)} == {"zone", "punti", "confine"}
    g = CAR.leggi_vettoriale(p, layer="confine", solo_poligoni=True, stampa=_Messaggi(), modalita="nessuna")
    assert len(g) == 1 and g.attrs["caricamento"]["layer"] == "confine"
    with pytest.raises(ValueError, match="piu layer"):
        CAR.leggi_vettoriale(p, solo_poligoni=True, stampa=_Messaggi(), modalita="nessuna")      # due layer poligonali: serve la scelta
    with pytest.raises(ValueError, match="assente"):
        CAR.leggi_vettoriale(p, layer="manca", modalita="nessuna")
    q = tmp_path / "due.gpkg"
    _zone().to_file(q, layer="zone", driver="GPKG")
    gpd.GeoDataFrame({"n": [1]}, geometry=[Point(12.4, 41.8)], crs=4326).to_file(q, layer="punti", driver="GPKG")
    g = CAR.leggi_vettoriale(q, solo_poligoni=True, stampa=_Messaggi(), modalita="nessuna")
    assert g.attrs["caricamento"]["layer"] == "zone" and any("unico poligonale" in a for a in g.attrs["caricamento"]["avvisi"])


def test_gpkg_multilayer_scelta_da_terminale(tmp_path, monkeypatch):
    p = tmp_path / "m.gpkg"
    _zone(2).to_file(p, layer="a", driver="GPKG")
    _zone(3).to_file(p, layer="b", driver="GPKG")
    risposte = iter(["7", "1"])                          # una scelta non valida, poi la seconda voce
    monkeypatch.setattr("builtins.input", lambda *_a: next(risposte))
    m = _Messaggi()
    g = CAR.leggi_vettoriale(p, solo_poligoni=True, stampa=m, modalita="terminale")
    assert len(g) == 3 and any("Scelta non valida" in x for x in m)


def test_crs_diverso_da_4326_riproiettato(tmp_path):
    p = tmp_path / "utm.gpkg"
    _zone().to_crs(32633).to_file(p, driver="GPKG")
    g = CAR.leggi_zone(p, stampa=_Messaggi())
    assert g.crs.to_epsg() == 4326 and g.attrs["caricamento"]["crs_originale"] is not None and "32633" in g.attrs["caricamento"]["crs_originale"]
    assert abs(g.total_bounds[0] - 12.40) < 1e-6 and abs(g.total_bounds[3] - 41.84) < 1e-6


def test_shapefile_sciolto_e_senza_prj(tmp_path):
    p = _shp(tmp_path / "con")
    assert len(CAR.leggi_zone(p, stampa=_Messaggi())) == 2
    q = _shp(tmp_path / "senza", prj=False)
    m = _Messaggi()
    g = CAR.leggi_zone(q, stampa=m)
    assert g.crs.to_epsg() == 4326 and any("manca il file .prj" in a and "EPSG:4326" in a for a in g.attrs["caricamento"]["avvisi"])
    assert any(".prj" in x for x in m)                                                          # avviso stampato
    r = _shp(tmp_path / "utm_senza", prj=False, gdf=_zone().to_crs(32633))
    with pytest.raises(ValueError, match="fuori dall'intervallo"):                               # coordinate metriche senza .prj: niente ipotesi silenziosa
        CAR.leggi_zone(r, stampa=_Messaggi())
    s = _shp(tmp_path / "senza_dbf")
    s.with_suffix(".dbf").unlink()
    with pytest.raises(ValueError, match=r"\.dbf"):
        CAR.leggi_zone(s, stampa=_Messaggi())


def test_zip_con_gpkg(tmp_path):
    g0 = tmp_path / "z.gpkg"
    _zone(3).to_file(g0, driver="GPKG")
    z = _zip(tmp_path / "a.zip", [(g0, "z.gpkg")])
    g = CAR.leggi_zone(z, stampa=_Messaggi())
    assert len(g) == 3 and g.attrs["caricamento"]["file_letto"].endswith("z.gpkg")


def test_zip_con_geojson(tmp_path):
    j = tmp_path / "z.geojson"
    _zone().to_file(j, driver="GeoJSON")
    z = _zip(tmp_path / "b.zip", [(j, "dati/zone.json")])
    g = CAR.leggi_zone(z, stampa=_Messaggi())
    assert len(g) == 2 and list(g["name"]) == ["Zona 1", "Zona 2"]


def test_zip_con_shapefile_in_sottocartella(tmp_path):
    p = _shp(tmp_path / "src")
    voci = [(f, f"progetto/strati/{f.name}") for f in sorted((tmp_path / "src").iterdir())]
    z = _zip(tmp_path / "c.zip", voci + [(p, "__MACOSX/progetto/._zone.shp")])
    g = CAR.leggi_zone(z, stampa=_Messaggi())
    assert len(g) == 2 and g.crs.to_epsg() == 4326 and "progetto/strati/zone.shp" in g.attrs["caricamento"]["file_letto"].replace("\\", "/")


def test_zip_con_piu_candidati(tmp_path):
    a, b = tmp_path / "a.geojson", tmp_path / "b.gpkg"
    _zone(2).to_file(a, driver="GeoJSON")
    _zone(4).to_file(b, driver="GPKG")
    z = _zip(tmp_path / "d.zip", [(a, "a.geojson"), (b, "sotto/b.gpkg")])
    assert sorted(CAR.candidati_zip(z)) == ["a.geojson", "sotto/b.gpkg"]
    with pytest.raises(ValueError, match="piu possibilita"):
        CAR.leggi_zone(z, stampa=_Messaggi(), modalita="nessuna")
    assert len(CAR.leggi_zone(z, scegli="b.gpkg", stampa=_Messaggi())) == 4
    assert len(CAR.leggi_zone(z, scegli=0, stampa=_Messaggi())) == 2


def test_zip_senza_vettoriali_e_path_traversal(tmp_path):
    t = tmp_path / "leggimi.txt"
    t.write_text("x")
    with pytest.raises(ValueError, match="nessun GeoPackage"):
        CAR.leggi_zone(_zip(tmp_path / "e.zip", [(t, "leggimi.txt")]), stampa=_Messaggi())
    j = tmp_path / "z.geojson"
    _zone().to_file(j, driver="GeoJSON")
    z = _zip(tmp_path / "f.zip", [(j, "../../fuori.geojson"), (j, "/assoluto.geojson"), (j, "buono.geojson")])
    m = _Messaggi()
    g = CAR.leggi_zone(z, stampa=m)
    assert len(g) == 2 and any("percorsi non sicuri" in x for x in m)
    assert not (tmp_path.parent / "fuori.geojson").exists() and not Path("/assoluto.geojson").exists()


def test_solo_poligoni_geometrie_riparate_e_area(tmp_path):
    farfalla = Polygon([(12.40, 41.80), (12.44, 41.84), (12.44, 41.80), (12.40, 41.84)])      # autointersecante
    g = gpd.GeoDataFrame({"id": ["a", "b", "c"]}, geometry=[farfalla, LineString([(12.4, 41.8), (12.5, 41.9)]), box(12.5, 41.8, 12.52, 41.82)], crs=4326)
    p = tmp_path / "misto.gpkg"
    g.to_file(p, driver="GPKG")
    z = CAR.leggi_zone(p, stampa=_Messaggi())
    assert list(z["name"]) == ["a", "c"] and z.geometry.is_valid.all() and z.geom_type.isin(["Polygon", "MultiPolygon"]).all()
    av = " ".join(z.attrs["caricamento"]["avvisi"])
    assert "riparate" in av and "non poligonali" in av
    q = tmp_path / "linee.gpkg"
    gpd.GeoDataFrame({"id": [1]}, geometry=[LineString([(12.4, 41.8), (12.5, 41.9)])], crs=4326).to_file(q, driver="GPKG")
    with pytest.raises(ValueError, match="nessun poligono"):
        CAR.leggi_zone(q, stampa=_Messaggi())


def test_colonne_id_riconosciute_e_numerazione(tmp_path):
    g = _zone().rename(columns={"nome": "ZONA"})
    assert CAR.colonna_id(g) == "ZONA"
    g2 = _zone().drop(columns=["nome"])
    p = tmp_path / "senza_id.geojson"
    g2.to_file(p, driver="GeoJSON")
    assert list(CAR.leggi_zone(p, stampa=_Messaggi())["name"]) == ["Z01", "Z02"]
    g3 = _zone().assign(nome=["x", "x"], codice=["c1", "c2"])                                # nome duplicato: si passa alla colonna successiva
    assert CAR.colonna_id(g3) == "codice"
    import edh_climate as E                                                                       # stessa regola di zones_from_file
    g4 = _zone().drop(columns=["nome"]).assign(LABEL=["a", "b"])
    assert CAR.colonna_id(g4) == E._colonna_id_zone(g4) == "LABEL"


def test_prepare_zones_da_percorso_zip(tmp_path):
    import edh_pipeline as P
    p = _shp(tmp_path / "src")
    z = _zip(tmp_path / "zone.zip", [(f, f"zone/{f.name}") for f in (tmp_path / "src").iterdir()])
    zz = P.prepare_zones(str(z))
    assert list(zz["zone_id"]) == ["Zona 1", "Zona 2"] and zz.crs.to_epsg() == 4326


# ---------------------------------------------------------------- richiesta del file
def test_percorso_della_configurazione_usato_senza_chiedere(tmp_path, monkeypatch):
    p = tmp_path / "z.gpkg"
    _zone().to_file(p, driver="GPKG")
    monkeypatch.setattr("builtins.input", lambda *_a: pytest.fail("non doveva chiedere"))
    m = _Messaggi()
    assert CAR.chiedi_file("Zone", (".gpkg",), percorso=str(p), modalita="terminale", stampa=m) == p
    assert any("uso il file indicato nella configurazione" in x for x in m)


def test_terminale_con_input_simulato(tmp_path, monkeypatch):
    p = tmp_path / "z.geojson"
    _zone().to_file(p, driver="GeoJSON")
    t = tmp_path / "x.txt"
    t.write_text("x")
    risposte = iter([str(tmp_path / "manca.gpkg"), str(t), f'"{p}"'])                        # inesistente, estensione sbagliata, poi tra virgolette
    monkeypatch.setattr("builtins.input", lambda *_a: next(risposte))
    m = _Messaggi()
    q = CAR.chiedi_file("Zone", CAR.ESTENSIONI_SHP_CARICAMENTO, obbligatorio=True, percorso="/non/esiste.gpkg", modalita="terminale", stampa=m)
    assert q == p and any("non esiste" in x for x in m) and any("non ammessa" in x for x in m)
    monkeypatch.setattr("builtins.input", lambda *_a: "")
    assert CAR.chiedi_file("Facoltativo", (".csv",), modalita="terminale", stampa=_Messaggi()) is None
    with pytest.raises(FileNotFoundError, match="obbligatorio"):
        CAR.chiedi_file("Zone", (".gpkg",), obbligatorio=True, modalita="terminale", stampa=_Messaggi())


def test_non_interattivo_non_chiede(monkeypatch):
    monkeypatch.setattr("builtins.input", lambda *_a: pytest.fail("non doveva chiedere"))
    assert CAR.chiedi_file("X", (".csv",), modalita="nessuna", stampa=_Messaggi()) is None
    monkeypatch.setenv("EDH_CARICAMENTO", "no")
    assert CAR.modalita_predefinita() == "nessuna"


def _colab_finto(monkeypatch, caricati):
    files = types.SimpleNamespace(upload=lambda: caricati)
    colab = types.ModuleType("google.colab")
    colab.files = files
    google = types.ModuleType("google")
    google.colab = colab
    monkeypatch.setitem(sys.modules, "google", google)
    monkeypatch.setitem(sys.modules, "google.colab", colab)


def test_colab_simulato_zip_e_shapefile_sciolto(tmp_path, monkeypatch):
    p = _shp(tmp_path / "src")
    zipdati = _zip(tmp_path / "zone.zip", [(f, f"cartella/{f.name}") for f in (tmp_path / "src").iterdir()]).read_bytes()
    _colab_finto(monkeypatch, {"zone.zip": zipdati})
    monkeypatch.delenv("EDH_CARICAMENTO", raising=False)
    assert CAR.in_colab() and CAR.modalita_predefinita() == "colab"
    m = _Messaggi()
    g, percorso = CAR.chiedi_zone(cartella=tmp_path / "ingressi", stampa=m)
    assert percorso.name == "zone.zip" and percorso.parent.parent == CAR.cartella_sessione(tmp_path / "ingressi")
    assert len(g) == 2 and any("finestra" in x for x in m) and g.attrs["caricamento"]["origine"] == "finestra di caricamento di Colab"
    sciolti = {f.name: f.read_bytes() for f in (tmp_path / "src").iterdir()}                  # .shp, .dbf, .shx, .prj caricati insieme
    _colab_finto(monkeypatch, sciolti)
    g, percorso = CAR.chiedi_zone("", cartella=tmp_path / "ingressi2", stampa=_Messaggi())
    assert percorso.name == "zone.shp" and len(g) == 2 and g.attrs["caricamento"]["avvisi"] == []
    _colab_finto(monkeypatch, {"../../trucco.txt": b"x"})                                     # nome con cartelle: solo il nome; estensione non ammessa
    with pytest.raises(FileNotFoundError):
        CAR.chiedi_zone("", cartella=tmp_path / "ingressi3", stampa=_Messaggi())
    assert list((tmp_path / "ingressi3").rglob("trucco.txt")) and not (tmp_path.parent / "trucco.txt").exists()
    _colab_finto(monkeypatch, {})
    assert CAR.chiedi_file("CSV", (".csv",), cartella=tmp_path / "i4", stampa=_Messaggi()) is None



# ---------------------------------------------------------------- AOI: sempre il caricamento, mai i file locali
def test_aoi_chiede_sempre_il_caricamento_anche_con_file_locali(tmp_path, monkeypatch):
    """Un file con lo stesso nome gia nella cartella degli ingressi (o nella cartella corrente) non si usa: si apre sempre la finestra;
    ogni caricamento ha la sua sottocartella univoca e il secondo non sovrascrive il primo."""
    base = tmp_path / "ingressi"
    base.mkdir()
    _zone(5).to_file(base / "zone.gpkg", driver="GPKG")                                       # file vecchio: 5 zone
    monkeypatch.chdir(base)
    nuovo = tmp_path / "nuovo.gpkg"
    _zone(2).to_file(nuovo, driver="GPKG")
    chiamate = []
    files = types.SimpleNamespace(upload=lambda: chiamate.append(1) or {"zone.gpkg": nuovo.read_bytes()})
    colab = types.ModuleType("google.colab")
    colab.files = files
    google = types.ModuleType("google")
    google.colab = colab
    monkeypatch.setitem(sys.modules, "google", google)
    monkeypatch.setitem(sys.modules, "google.colab", colab)
    monkeypatch.delenv("EDH_CARICAMENTO", raising=False)
    g1, p1 = CAR.chiedi_zone(cartella=base, stampa=_Messaggi())
    g2, p2 = CAR.chiedi_zone(cartella=base, stampa=_Messaggi())
    assert len(chiamate) == 2 and len(g1) == len(g2) == 2                                     # mai le 5 zone del file vecchio
    assert p1 != p2 and p1.parent != p2.parent and p1.exists() and p2.exists()
    assert p1.parent.parent == p2.parent.parent == CAR.cartella_sessione(base) and p1.parent.name.startswith("aoi_")
    assert len(gpd.read_file(base / "zone.gpkg")) == 5                                        # il file vecchio resta com'era


def test_aoi_terminale_copia_nella_cartella_del_caricamento(tmp_path, monkeypatch):
    p = _shp(tmp_path / "src")                                                                 # Shapefile: .shp con i compagni
    monkeypatch.setattr("builtins.input", lambda *_a: str(p))
    m = _Messaggi()
    g, q = CAR.chiedi_zone(cartella=tmp_path / "ingressi", modalita="terminale", stampa=m)
    assert q.name == "zone.shp" and q.parent.parent == CAR.cartella_sessione(tmp_path / "ingressi") and len(g) == 2
    assert {f.suffix for f in q.parent.iterdir()} >= {".shp", ".dbf", ".shx", ".prj"} and any("copiato" in x for x in m)
    assert g.attrs["caricamento"]["origine"] == "percorso indicato da terminale" and g.attrs["caricamento"]["colonna_id"] == "nome"


def test_aoi_non_interattivo_si_ferma_e_indica_l_opzione(tmp_path, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda *_a: pytest.fail("non doveva chiedere"))
    with pytest.raises(FileNotFoundError, match="AOI_FILE_SENZA_CARICAMENTO"):
        CAR.chiedi_zone(cartella=tmp_path / "ingressi", modalita="nessuna", stampa=_Messaggi())
    assert not (tmp_path / "ingressi").exists()                                               # nessuna cartella creata senza file


def test_aoi_opzione_senza_caricamento_salta_la_richiesta(tmp_path, monkeypatch):
    p = tmp_path / "zone.gpkg"
    _zone(3).to_file(p, driver="GPKG")
    monkeypatch.setattr("builtins.input", lambda *_a: pytest.fail("non doveva chiedere"))
    m = _Messaggi()
    g, q = CAR.chiedi_zone(str(p), modalita="terminale", stampa=m)
    assert q == p and len(g) == 3 and any("salto la richiesta" in x for x in m)
    with pytest.raises(FileNotFoundError, match="non esiste"):
        CAR.chiedi_zone(str(tmp_path / "manca.gpkg"), modalita="terminale", stampa=_Messaggi())
    (tmp_path / "x.csv").write_text("a")
    with pytest.raises(FileNotFoundError, match="estensione"):
        CAR.chiedi_zone(str(tmp_path / "x.csv"), modalita="terminale", stampa=_Messaggi())


def test_notebook_aoi_senza_file_path(monkeypatch):
    import json
    import edh_config as CFG
    nb = json.loads(Path("pipeline_unica_edh.ipynb").read_text(encoding="utf-8"))
    src = {c["id"]: "".join(c["source"]) for c in nb["cells"]}
    assert "FILE_PATH" not in src["c00cfg001"].replace("IMPERVIOUS_TIF_PATH", "")
    assert "CAR.chiedi_zone(AOI_FILE_SENZA_CARICAMENTO)" in src["c0872dfee"] and "FILE_PATH" not in src["c0872dfee"]
    assert CFG.predefiniti()["AOI_FILE_SENZA_CARICAMENTO"] == ""
    ns = {"SHADE_SOURCE": "gba", "AOI_MODE": "coordinate"}
    CFG.completa(ns)
    ns["AOI_FILE_SENZA_CARICAMENTO"] = None
    with pytest.raises(ValueError, match="AOI_FILE_SENZA_CARICAMENTO"):
        CFG.applica(ns, "4", mostra=False)


# ---------------------------------------------------------------- altri ingressi
def test_ingressi_facoltativi_attivi_solo_se_indicati(tmp_path, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda *_a: pytest.fail("non doveva chiedere"))
    assert CAR.percorso_se_attivo(None, "PUN", (".csv",), modalita="terminale", stampa=_Messaggi()) is None
    assert CAR.percorso_se_attivo("  ", "PUN", (".csv",), modalita="terminale", stampa=_Messaggi()) is None
    c = tmp_path / "pun.csv"
    c.write_text("lat,lon\n41.8,12.4\n")
    assert CAR.percorso_se_attivo(str(c), "PUN", (".csv",), modalita="terminale", stampa=_Messaggi()) == str(c)


def test_risolvi_sezioni_avanzate_con_terminale(tmp_path, monkeypatch):
    c, g, png, tif, xl = tmp_path / "pun.csv", tmp_path / "gtfs.zip", tmp_path / "f.png", tmp_path / "h.tif", tmp_path / "scuole.csv"
    for f in (c, png, tif, xl):
        f.write_bytes(b"x")
    _zip(g, [(c, "stops.txt")])
    risposte = iter([str(c), str(g)])
    monkeypatch.setattr("builtins.input", lambda *_a: next(risposte))
    ns = {"MOBILITA_PUN_CSV": "/manca/pun.csv", "MOBILITA_GTFS_ZIP": "/manca/gtfs.zip"}
    assert CAR.risolvi_sezione(ns, "5d", modalita="terminale", stampa=_Messaggi()) == ["MOBILITA_PUN_CSV", "MOBILITA_GTFS_ZIP"]
    assert ns == {"MOBILITA_PUN_CSV": str(c), "MOBILITA_GTFS_ZIP": str(g)}
    monkeypatch.setattr("builtins.input", lambda *_a: str(tif))
    ns = {"SHADE_SOURCE": "file", "BUILDINGS_PATH": None, "HEIGHT_RASTER_PATH": None}
    CAR.risolvi_sezione(ns, "5c", modalita="terminale", stampa=_Messaggi())
    assert ns["HEIGHT_RASTER_PATH"] == ns["HEIGHT_RASTER"] == str(tif)
    e = _shp(tmp_path / "edifici", nome="edifici")
    ez = _zip(tmp_path / "edifici.zip", [(f, f"e/{f.name}") for f in (tmp_path / "edifici").iterdir()])
    ns = {"SHADE_SOURCE": "file", "BUILDINGS_PATH": str(ez), "HEIGHT_RASTER_PATH": None}
    CAR.risolvi_sezione(ns, "5c", modalita="nessuna", stampa=_Messaggi())
    assert ns["BUILDINGS_PATH"].endswith("edifici.shp") and Path(ns["BUILDINGS_PATH"]).exists() and e.exists()
    ns = {"SHADE_SOURCE": "file", "BUILDINGS_PATH": None, "HEIGHT_RASTER_PATH": None}
    with pytest.raises(FileNotFoundError, match="SHADE_SOURCE = file"):
        CAR.risolvi_sezione(ns, "5c", modalita="nessuna", stampa=_Messaggi())
    ns = {"SHADE_SOURCE": "gba", "BUILDINGS_PATH": None, "HEIGHT_RASTER_PATH": None}
    assert CAR.risolvi_sezione(ns, "5c", modalita="nessuna", stampa=_Messaggi()) == []
    monkeypatch.setattr("builtins.input", lambda *_a: str(xl))
    ns = {"OFFICIAL_SOURCES": [dict(nome="Scuole MIM", path="/manca/scuole.csv", categoria="scuola")]}
    CAR.risolvi_sezione(ns, "5b", modalita="terminale", stampa=_Messaggi())
    assert ns["OFFICIAL_SOURCES"][0]["path"] == str(xl) and ns["OFFICIAL_SOURCES"][0]["nome"] == "Scuole MIM"
    monkeypatch.setattr("builtins.input", lambda *_a: str(png))
    ns = {"FRAME_PNG_PATH": "/manca/f.png", "FRAME_PNG": "/manca/f.png", "VALIDAZIONE_PERCORSO": "/manca/cartella"}
    CAR.risolvi_sezione(ns, "11", modalita="terminale", stampa=_Messaggi())
    assert ns["FRAME_PNG_PATH"] == ns["FRAME_PNG"] == str(png) and ns["VALIDAZIONE_PERCORSO"] == "/manca/cartella"   # cartella: non si chiede


def test_applica_5c_senza_file_errore_chiaro_se_non_interattivo(monkeypatch):
    import edh_config as CFG
    monkeypatch.setenv("EDH_CARICAMENTO", "no")
    ns = CFG.predefiniti()
    ns.update(SHADE_SOURCE="file", BUILDINGS_PATH="", HEIGHT_RASTER_PATH="")
    with pytest.raises(ValueError, match="SHADE_SOURCE = file: indica BUILDINGS_PATH oppure HEIGHT_RASTER_PATH"):
        CFG.applica(ns, "5c", mostra=False)
