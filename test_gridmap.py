# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
import re, json, subprocess, shutil
import numpy as np, pandas as pd, xarray as xr, geopandas as gpd
from shapely.geometry import box
import pytest
import edh_climate as E
import edh_gridmap as G


def _raw(y0, y1, off, seed):
    t = pd.date_range(f"{y0}-01-01", f"{y1}-12-31 23:00", freq="h")
    rng = np.random.default_rng(seed)
    n = (len(t), 2, 3)
    base = 288 + off + 8 * np.sin(2 * np.pi * (t.dayofyear.to_numpy() - 110) / 365.25)
    a = base[:, None, None] + np.array([0.0, 0.5, 1.0])[None, None, :] + rng.normal(0, 0.5, n)
    mk = lambda v: (("time", "latitude", "longitude"), v.astype("float32"))
    return xr.Dataset({"t2m": mk(a), "d2m": mk(a - 6), "u10": mk(np.full(n, 2.0)), "v10": mk(np.full(n, 1.0)), "avg_tprate": mk(np.full(n, 1e-5))},
                      coords={"time": t, "latitude": [41.8, 41.85], "longitude": [12.4, 12.45, 12.5]})


@pytest.fixture(scope="module")
def res():
    rh, rf = _raw(2010, 2013, 0.0, 1), _raw(2030, 2033, 3.0, 2)
    return {"raw_h": rh, "raw_f": rf, "ind_h": E.compute_indicators(rh), "ind_f": E.compute_indicators(rf), "mask": None, "windows": ((2010, 2013), (2030, 2033))}


def test_statistiche_per_cella_coerenti(res):
    cs = G.cell_stats(res)
    d = cs["data"]["tmean"]
    assert d["storico"]["media"].shape == (2, 3)
    for p in ("storico", "futuro"):
        assert (d[p]["minimo"] <= d[p]["mediana"] + 1e-9).all() and (d[p]["mediana"] <= d[p]["massimo"] + 1e-9).all()
        assert (d[p]["minimo"] <= d[p]["media"] + 1e-9).all() and (d[p]["media"] <= d[p]["massimo"] + 1e-9).all()
    assert np.allclose(d["differenza"]["minimo"], d["futuro"]["minimo"] - d["storico"]["minimo"])
    assert np.allclose(d["differenza"]["media"], d["futuro"]["media"] - d["storico"]["media"])
    ref = res["ind_h"]["tmean"].sel(year=slice(2010, 2013)).mean("year").transpose("latitude", "longitude").values
    assert np.allclose(d["storico"]["media"], ref)
    keys = [k for k, _, _ in cs["vars"]]
    assert {"tmean", "TXx", "summer_days", "t2m_c", "rh"} <= set(keys)
    assert np.allclose(cs["data"]["t2m_c"]["storico"]["massimo"], E.derive(res["raw_h"])["t2m_c"].max("time").transpose("latitude", "longitude").values)


def test_html_e_javascript_valido(res, tmp_path):
    cs = G.cell_stats(res)
    zone = gpd.GeoDataFrame({"name": ["a"]}, geometry=[box(12.4, 41.8, 12.45, 41.85)], crs=4326)
    p = G.save_stat_map(cs, tmp_path / "m.html", gdf_user=zone, title="Test")
    html = p.read_text(encoding="utf-8")
    script = re.findall(r"<script>(.*?)</script>", html, re.S)[-1]
    assert "__DATA__" not in script and "__CELLS__" not in script and "NaN" not in script
    assert "Area/punti utente" in script and "differenza" in script
    if shutil.which("node"):
        (tmp_path / "s.js").write_text(script, encoding="utf-8")
        r = subprocess.run(["node", "--check", str(tmp_path / "s.js")], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr


def test_limite_celle_e_export(res, tmp_path):
    cs = G.cell_stats(res)
    with pytest.raises(ValueError):
        G.make_stat_map_html(cs, max_cells=4)
    gp, csv = G.export_cell_stats(cs, tmp_path)
    g = gpd.read_file(gp)
    assert len(g) == 6 and "tmean__differenza__media" in g.columns
    txt = csv.read_text(encoding="utf-8-sig")
    assert ";" in txt.splitlines()[0] and "," in txt.splitlines()[1]


def test_solo_area_non_punti(res):
    bad = dict(res); bad["ind_h"] = res["ind_h"].isel(latitude=0, longitude=0, drop=True)
    with pytest.raises(ValueError):
        G.cell_stats(bad)


# ---- legenda in alto a sinistra, tile senza OSM predefinito, mappa che non resta vuota ----
HARNESS = r"""
var window = {addEventListener: function () {}}; var document = {getElementById: function () { return null; }};
function Layer() { var s = this; this.addTo = function () { if (s.onAdd) s.onAdd(); return s; }; this.setStyle = function () {}; this.bindTooltip = function (t) { if (typeof t === 'function') t(); }; this.on = function (e, fn) { s.h = s.h || {}; s.h[e] = fn; return s; }; L._all.push(this); }
var L = {
  _fit: null, _divs: [], _all: [],
  map: function () { return {fitBounds: function (b) { L._fit = b; }}; },
  tileLayer: function () { return new Layer(); },
  geoJSON: function (data, opts) {
    var l = new Layer();
    data.features.forEach(function (f) { if (opts && typeof opts.style === 'function') opts.style(f); if (opts && opts.onEachFeature) opts.onEachFeature(f, new Layer()); });
    l.setStyle = function (fn) { data.features.forEach(function (f) { if (typeof fn === 'function') fn(f); }); };
    return l;
  },
  circleMarker: function () { return new Layer(); },
  control: Object.assign(function () { return new Layer(); }, {layers: function () { return new Layer(); }, scale: function () { return new Layer(); }}),
  DomUtil: {create: function () { var d = {innerHTML: '', style: {}, querySelector: function () { return {}; }}; L._divs.push(d); return d; }},
  DomEvent: {disableClickPropagation: function () {}}
};
try { eval(require('fs').readFileSync(process.argv[2], 'utf8'));
  L._all.forEach(function (l) { if (l.h && l.h.add) l.h.add(); if (l.h && l.h.remove) l.h.remove(); });
  console.log(JSON.stringify({ok: true, fit: L._fit !== null, legend: L._divs.map(function (d) { return d.innerHTML.length; })})); }
catch (e) { console.log(JSON.stringify({ok: false, error: String(e), fit: L._fit !== null})); }
"""


def _cs_manuale(con_nan=False):
    lat, lon = np.array([41.8, 41.85]), np.array([12.4, 12.45, 12.5])
    base = np.arange(6, dtype=float).reshape(2, 3)
    if con_nan:
        base[0, 0] = np.nan
    data = {p: {s: base + i for s in G.STATS} for i, p in enumerate(G.PERIODS)}
    return dict(lat=lat, lon=lon, vars=[("tmean", G.G_ANN, "degC")], data={"tmean": data}, windows=((2010, 2013), (2030, 2033)))


def _script(html):
    return re.findall(r"<script>(.*?)</script>", html, re.S)[-1]


def test_html_legenda_a_sinistra_e_livello_stradale_esri():
    html = G.make_stat_map_html(_cs_manuale())
    s = _script(html)
    assert "L.control({position: 'topleft'})" in s and "rgba(255,255,255,0.85)" in html
    assert "World_Street_Map" in s
    osm = re.search(r"var osm = L\.tileLayer\(.*?\);\n", s, re.S).group(0)
    assert ".addTo" not in osm and "referrerPolicy" in osm, "OSM solo opzionale, con referrerPolicy"
    assert "edh-err" in html, "gli errori JavaScript devono essere visibili"


def test_stato_inizializzato_prima_dei_livelli():
    s = _script(G.make_stat_map_html(_cs_manuale()))
    assert s.index("  recompute();\n  var cells") < s.index("L.geoJSON(CELLS, {style: style")
    assert s.index("map.fitBounds") < s.index("L.geoJSON(CELLS")


@pytest.mark.skipif(not shutil.which("node"), reason="node non disponibile")
@pytest.mark.parametrize("con_nan", [False, True])
def test_javascript_si_inizializza_senza_errori(tmp_path, con_nan):
    s = _script(G.make_stat_map_html(_cs_manuale(con_nan), gdf_user=gpd.GeoDataFrame({"name": ["a"]}, geometry=[box(12.4, 41.8, 12.45, 41.85)], crs=4326)))
    (tmp_path / "s.js").write_text(s, encoding="utf-8"); (tmp_path / "h.js").write_text(HARNESS, encoding="utf-8")
    r = subprocess.run(["node", str(tmp_path / "h.js"), str(tmp_path / "s.js")], capture_output=True, text=True)
    out = json.loads(r.stdout.strip().splitlines()[-1])
    assert out["ok"], out.get("error")
    assert out["fit"] and max(out["legend"]) > 50, "la legenda deve contenere gradiente e valori"


# ---------------------------------------------------------------- strati per zona (osservazioni satellitari, sezione 5e)
def _zone_sat():
    import edh_sentinel_analisi as SN
    z = gpd.GeoDataFrame({"zone_id": ["A", "B"]}, geometry=[box(12.4, 41.8, 12.45, 41.85), box(12.45, 41.8, 12.5, 41.85)], crs=4326)
    t = pd.DataFrame({"ndvi_estivo": [0.3, np.nan], "lst_giorno_c": [38.0, 42.0], "lst_notte_c": [20.0, 22.0]}, index=pd.Index(["A", "B"], name="zone_id"))
    return SN.aggiungi_a_zone(z, t)


def test_zone_layers_predefinito_html_invariato_e_con_strati():
    z = _zone_sat()
    h0 = G.make_stat_map_html(_cs_manuale(), gdf_user=z)
    assert "ZL = null" in h0
    import edh_sentinel_analisi as SN
    h1 = G.make_stat_map_html(_cs_manuale(), gdf_user=z, zone_layers=SN.strati_zone(z))
    assert "Osservazione satellitare" in h1 and SN.ETICHETTE["sat_lst_giorno_c"] in h1 and "World_Imagery" in h1     # sfondo satellitare Esri tra i livelli di base
    # il valore mancante e null (n.d.), non zero
    dati = json.loads(re.search(r"ZL = (\{.*?\});\n", h1, re.S).group(1)) if re.search(r"ZL = (\{.*?\});\n", h1, re.S) else None
    if dati:
        nd = next(l for l in dati["layers"] if l["key"] == "sat_ndvi_estivo")
        assert nd["values"][1] is None and nd["values"][0] == pytest.approx(0.3)


@pytest.mark.skipif(not shutil.which("node"), reason="node non disponibile")
def test_javascript_con_strati_per_zona_senza_errori(tmp_path):
    import edh_sentinel_analisi as SN
    z = _zone_sat()
    s = _script(G.make_stat_map_html(_cs_manuale(), gdf_user=z, zone_layers=SN.strati_zone(z)))
    (tmp_path / "s.js").write_text(s, encoding="utf-8"); (tmp_path / "h.js").write_text(HARNESS, encoding="utf-8")
    r = subprocess.run(["node", str(tmp_path / "h.js"), str(tmp_path / "s.js")], capture_output=True, text=True)
    out = json.loads(r.stdout.strip().splitlines()[-1])
    assert out["ok"], out.get("error")
