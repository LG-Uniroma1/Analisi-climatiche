# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Mappa 7b con nomi completi e download (PNG con il plugin, GeoJSON e CSV della selezione): HTML e JavaScript provati con node, dati sintetici, nessun browser."""
import json
import re
import shutil
import subprocess

import numpy as np
import pytest

import edh_gridmap as G


def _cs():
    lat, lon = np.array([41.8, 41.85]), np.array([12.4, 12.45, 12.5])
    base = np.arange(6, dtype=float).reshape(2, 3)
    mk = lambda off: {p: {s: base + off + i for s in G.STATS} for i, p in enumerate(G.PERIODS)}
    return dict(lat=lat, lon=lon, vars=[("tmean", G.G_ANN, "degC"), ("TXx", G.G_ANN, "degC"), ("t2m_c", G.G_HOUR, "degC")],
                data={"tmean": mk(0), "TXx": mk(10), "t2m_c": mk(20)}, windows=((1995, 2014), (2030, 2049)))


def _script(html):
    return re.findall(r"<script>(.*?)</script>", html, re.S)[-1]


def test_nomi_completi_e_periodi_con_gli_anni_nei_dati():
    html = G.make_stat_map_html(_cs(), title="Statistiche per cella")
    s = _script(html)
    assert "Temperatura media" in s and "Temperatura massima assoluta" in s and "Temperatura dell'aria a 2 m (valori orari)" in s
    assert "Storico 1995-2014" in s and "Futuro 2030-2049 (SSP3-7.0)" in s and "Differenza (futuro meno storico)" in s
    assert '"Minimo"' in s and '"Media"' in s
    assert "'>' + k + '</option>'" not in s, "le opzioni non devono mostrare la chiave tecnica"
    assert "u00b0C" in s and '"degC"' not in s.split("var SEQ")[0], "unita leggibili (°C) al posto di degC"


def test_pulsanti_di_download_e_plugin_png():
    html = G.make_stat_map_html(_cs(), title="Mappa di prova")
    s = _script(html)
    assert "leaflet-simple-map-screenshoter" in html and "L.simpleMapScreenshoter" in s
    assert "dl-gj" in s and "dl-csv" in s and "application/geo+json" in s
    assert '"Mappa_di_prova"' in s, "nome del file PNG dal titolo"
    assert "crossOrigin: true" in s and "var osm = L.tileLayer" in s


def test_chiavi_tecniche_restano_nei_file_esportati(tmp_path):
    _, long_ = G.cell_stats_tables(_cs())
    assert {"variabile", "variabile_nome"} <= set(long_.columns)
    assert set(long_.loc[long_["variabile"] == "tmean", "variabile_nome"]) == {"Temperatura media"}


HARNESS = r"""
var saved = [], doc_els = [];
var window = {addEventListener: function () {}};
var Blob = function (parts, o) { this.text = parts.join(''); this.type = o.type; };
var URL = {createObjectURL: function (b) { saved.push({blob: b}); return 'blob:x'; }};
var document = {getElementById: function () { return null; },
  createElement: function () { return {click: function () { saved[saved.length - 1].name = this.download; }}; },
  body: {appendChild: function () {}, removeChild: function () {}}};
var shotOptions = null;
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
  simpleMapScreenshoter: function (o) { shotOptions = o; return new Layer(); },
  DomUtil: {create: function () { var d = {innerHTML: '', style: {}, els: {}, querySelector: function (s) { d.els[s] = d.els[s] || {}; return d.els[s]; }}; L._divs.push(d); return d; }},
  DomEvent: {disableClickPropagation: function () {}}
};
try {
  eval(require('fs').readFileSync(process.argv[2], 'utf8'));
  var sel = L._divs.filter(function (d) { return d.innerHTML.indexOf('selv') >= 0; })[0];
  var dl = L._divs.filter(function (d) { return d.innerHTML.indexOf('dl-gj') >= 0; })[0];
  var legend = L._divs.filter(function (d) { return d.innerHTML.indexOf('linear-gradient') >= 0; })[0];
  var out = {ok: true, shot: shotOptions, legend1: legend.innerHTML, options: sel.innerHTML};
  dl.els['#dl-gj'].onclick(); out.gj = saved[saved.length - 1];
  sel.els['#selv'].onchange.call({value: 'TXx'}); sel.els['#selp'].onchange.call({value: 'futuro'}); sel.els['#sels'].onchange.call({value: 'massimo'});
  out.legend2 = legend.innerHTML;
  dl.els['#dl-gj'].onclick(); out.gj2 = saved[saved.length - 1];
  dl.els['#dl-csv'].onclick(); out.csv = saved[saved.length - 1];
  console.log(JSON.stringify(out));
} catch (e) { console.log(JSON.stringify({ok: false, error: String(e)})); }
"""


@pytest.mark.skipif(not shutil.which("node"), reason="node non disponibile")
def test_download_geojson_csv_e_legenda_con_nomi_completi(tmp_path):
    (tmp_path / "s.js").write_text(_script(G.make_stat_map_html(_cs(), title="Mappa di prova")), encoding="utf-8")
    (tmp_path / "h.js").write_text(HARNESS, encoding="utf-8")
    r = subprocess.run(["node", str(tmp_path / "h.js"), str(tmp_path / "s.js")], capture_output=True, text=True)
    o = json.loads(r.stdout.strip().splitlines()[-1])
    assert o["ok"], o.get("error")
    assert o["shot"]["screenName"] == "Mappa_di_prova" and ".downloads" in o["shot"]["hideElementsWithSelectors"]
    assert "Temperatura media" in o["legend1"] and "Differenza (futuro meno storico)" in o["legend1"] and "tmean" not in o["legend1"]
    assert "<option value='tmean' selected>Temperatura media</option>" in o["options"] and "Storico 1995-2014" in o["options"]
    g1 = json.loads(o["gj"]["blob"]["text"])
    assert o["gj"]["name"] == "tmean_differenza_media.geojson" and len(g1["features"]) == 6
    p = g1["features"][0]["properties"]
    assert p["variabile"] == "Temperatura media" and p["chiave"] == "tmean" and p["unita"] == "°C" and p["valore"] == pytest.approx(2.0)
    g2 = json.loads(o["gj2"]["blob"]["text"])
    q = g2["features"][0]["properties"]
    assert o["gj2"]["name"] == "TXx_futuro_massimo.geojson" and q["variabile"].startswith("Temperatura massima assoluta") and q["periodo"] == "Futuro 2030-2049 (SSP3-7.0)" and q["statistica"] == "Massimo"
    assert q["valore"] == pytest.approx(11.0) and "Temperatura massima assoluta" in o["legend2"] and "Futuro 2030-2049" in o["legend2"]
    righe = o["csv"]["blob"]["text"].lstrip(chr(0xFEFF)).splitlines()
    assert o["csv"]["name"] == "TXx_futuro_massimo.csv" and righe[0].startswith("cella;latitudine_centro;longitudine_centro;valore")
    assert len(righe) == 7 and righe[1].split(";")[3] == "11" and "," in righe[1].split(";")[1]
