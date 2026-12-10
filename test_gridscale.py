# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""edh_gridscale: scala dei colori comune a storico e futuro nella mappa per cella. Dati finti, nessuna rete; la parte JavaScript richiede node."""
import json
import re
import shutil
import subprocess

import numpy as np
import pytest

import edh_gridmap as G
import edh_gridscale as GS


def _cs(vars_=("tmean",)):
    lat, lon = np.array([41.8, 41.85]), np.array([12.4, 12.45, 12.5])
    base = np.arange(6, dtype=float).reshape(2, 3)
    data = {}
    for key in vars_:
        st = {s: base + 10 * k for k, s in enumerate(G.STATS)}
        fu = {s: v + 5 for s, v in st.items()}
        data[key] = {"storico": st, "futuro": fu, "differenza": {s: fu[s] - st[s] for s in G.STATS}}
    return dict(lat=lat, lon=lon, vars=[(k, G.G_ANN, "degC") for k in vars_], data=data, windows=((2010, 2013), (2030, 2033)))


@pytest.fixture(autouse=True)
def _pulito():
    GS.restore()
    yield
    GS.restore()


def test_periodi_stessa_scala_per_statistica():
    r = GS.scale_ranges(_cs(), "periodi")["tmean"]
    for k, s in enumerate(G.STATS):
        assert r["storico"][s] == r["futuro"][s] == [10.0 * k, 10.0 * k + 10], s
        assert r["differenza"][s] == [-5.0, 5.0]


def test_periodi_e_statistiche_scala_unica():
    r = GS.scale_ranges(_cs(), "periodi_e_statistiche")["tmean"]
    assert all(r[p][s] == [0.0, 40.0] for p in ("storico", "futuro") for s in G.STATS)
    assert all(r["differenza"][s] == [-5.0, 5.0] for s in G.STATS)


def test_singola_come_prima():
    r = GS.scale_ranges(_cs(), "singola")["tmean"]
    assert r["storico"]["massimo"] == [10.0, 15.0] and r["futuro"]["massimo"] == [15.0, 20.0]


def test_valori_mancanti_e_costanti():
    cs = _cs(("a", "c", "n"))
    cs["data"]["c"] = {"storico": {s: np.full((2, 3), 2.0) for s in G.STATS}, "futuro": {s: np.full((2, 3), 2.0) for s in G.STATS},
                       "differenza": {s: np.zeros((2, 3)) for s in G.STATS}}
    nan = np.full((2, 3), np.nan)
    cs["data"]["n"] = {p: {s: nan.copy() for s in G.STATS} for p in G.PERIODS}
    cs["data"]["a"]["storico"]["media"][0, 0] = np.nan
    r = GS.scale_ranges(cs, "periodi")
    assert r["n"]["storico"]["media"] == [0.0, 1.0] and r["n"]["differenza"]["media"] == [-1.0, 1.0]
    assert r["c"]["storico"]["media"] == [2.0, 2.0 + 1e-9] and r["c"]["differenza"]["media"][1] == pytest.approx(1e-9)
    assert r["a"]["storico"]["media"] == r["a"]["futuro"]["media"] == [31.0, 40.0]   # storico 30..35 con il valore 30 mancante, futuro 35..40
    json.dumps(r, allow_nan=False)
    with pytest.raises(ValueError, match="mode"):
        GS.scale_ranges(cs, "tutte")


def test_aggancio_mancante_da_errore_chiaro():
    with pytest.raises(ValueError, match="punto di aggancio"):
        GS.patch_html("<html><script>var DATA = {};</script></html>", _cs(), "periodi")
    assert GS.patch_html("<html></html>", _cs(), "singola") == "<html></html>"


def test_apply_idempotente_e_restore():
    orig = G.make_stat_map_html
    assert GS.apply("periodi") is True and G.make_stat_map_html is not orig
    assert GS.apply("periodi_e_statistiche") is False
    GS.restore()
    assert G.make_stat_map_html is orig
    with pytest.raises(ValueError, match="mode"):
        GS.apply("x")


HARNESS = r"""
var store = {};
var window = {addEventListener: function () {}}; var document = {getElementById: function () { return null; }};
function Layer() { var s = this; this.addTo = function () { if (s.onAdd) s.onAdd(); return s; }; this.setStyle = function () {}; this.bindTooltip = function () {}; }
var L = {
  _fit: null, _divs: [],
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
  DomUtil: {create: function () { var d = {innerHTML: '', style: {}, querySelector: function (q) { store[q] = store[q] || {}; return store[q]; }}; L._divs.push(d); return d; }},
  DomEvent: {disableClickPropagation: function () {}}
};
try {
  eval(require('fs').readFileSync(process.argv[2], 'utf8'));
  var legend = function () { return L._divs.filter(function (d) { return d.innerHTML.indexOf('linear-gradient') >= 0; })[0].innerHTML; };
  var choose = function (q, v) { store[q].value = v; store[q].onchange(); };
  var out = {ok: true, diff: legend()};
  choose('#selp', 'storico'); out.storico = legend();
  choose('#sels', 'massimo'); out.storico_max = legend();
  choose('#selp', 'futuro'); out.futuro_max = legend();
  console.log(JSON.stringify(out));
} catch (e) { console.log(JSON.stringify({ok: false, error: String(e)})); }
"""


def _legende(tmp_path, mode):
    GS.apply(mode)
    html = G.make_stat_map_html(_cs())
    s = re.findall(r"<script>(.*?)</script>", html, re.S)[-1]
    (tmp_path / "s.js").write_text(s, encoding="utf-8")
    (tmp_path / "h.js").write_text(HARNESS, encoding="utf-8")
    r = subprocess.run(["node", str(tmp_path / "h.js"), str(tmp_path / "s.js")], capture_output=True, text=True)
    out = json.loads(r.stdout.strip().splitlines()[-1])
    assert out["ok"], out.get("error")
    return out


def _limiti(legenda):
    m = re.search(r"<span>([^<]*)</span><span>([^<]*)</span><span>([^<]*)</span>", legenda)
    return m.group(1), m.group(3)


pytestmark_node = pytest.mark.skipif(not shutil.which("node"), reason="node non disponibile")


@pytestmark_node
def test_javascript_periodi(tmp_path):
    o = _legende(tmp_path, "periodi")
    assert _limiti(o["storico_max"]) == _limiti(o["futuro_max"]) == ("10.000", "20.000")
    assert "Scala comune a storico e futuro" in o["storico_max"] and "Scala comune a storico e futuro" in o["futuro_max"]
    assert _limiti(o["diff"]) == ("-5.000", "5.000") and "Scala simmetrica attorno a zero" in o["diff"]


@pytestmark_node
def test_javascript_periodi_e_statistiche(tmp_path):
    o = _legende(tmp_path, "periodi_e_statistiche")
    assert _limiti(o["storico_max"]) == _limiti(o["futuro_max"]) == ("0.000", "40.000")
    assert "quattro statistiche" in o["storico_max"]


@pytestmark_node
def test_javascript_singola_invariato(tmp_path):
    o = _legende(tmp_path, "singola")
    assert _limiti(o["storico_max"]) == ("10.000", "15.000") and _limiti(o["futuro_max"]) == ("15.000", "20.000")
    assert "Scala comune" not in o["storico_max"] and "Scala simmetrica" not in o["diff"]
