# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Test di edh_sentinel_raster (opzione SENTINEL_RASTER): richieste alla Process API simulate (nessuna chiamata reale a Copernicus), GeoTIFF di risposta sintetici.
Coprono evalscript (eseguiti con node se disponibile), geometria e stima delle PU prima della richiesta, salto dichiarato oltre il tetto e senza credenziali,
cache GeoTIFF senza secondo download, valori fisici (NDVI, LST in Celsius), integrazione con i raster nativi della mappa 7b e assenza di segreti nei messaggi."""
import json
import shutil
import subprocess
from datetime import date

import geopandas as gpd
import numpy as np
import pytest
from rasterio.io import MemoryFile
from rasterio.transform import from_bounds
from shapely.geometry import box

import edh_raster_nativo as RN
import edh_sentinel as S
import edh_sentinel_raster as SR

OGGI = date(2025, 1, 10)      # l'ultima estate conclusa e 2024
SEGRETO = "SEGRETO-DI-PROVA-1234"


class _R:
    def __init__(self, status=200, content=b"", headers=None, text=""):
        self.status_code, self.content, self.headers, self.text = status, content, headers or {}, text

    def json(self):
        return getattr(self, "_json", {"access_token": "TOKEN-SEGRETO-1"})

    def _con_json(self, d):
        self._json = d
        return self


def _zones():
    return gpd.GeoDataFrame({"zone_id": ["A", "B"]}, geometry=[box(12.40, 41.80, 12.405, 41.805), box(12.405, 41.80, 12.41, 41.805)], crs=4326)


def _tiff(p, valori_q):
    """GeoTIFF UINT16 sul riquadro e sulla dimensione della richiesta, con valori q dati da `valori_q(h, w)`."""
    b = p["input"]["bounds"]["bbox"]
    w, h = p["output"]["width"], p["output"]["height"]
    epsg = int(p["input"]["bounds"]["properties"]["crs"].rsplit("/", 1)[1])
    q = np.asarray(valori_q(h, w), dtype="uint16")
    with MemoryFile() as mf:
        with mf.open(driver="GTiff", height=h, width=w, count=1, dtype="uint16", crs=f"EPSG:{epsg}", transform=from_bounds(*b, w, h)) as dst:
            dst.write(q, 1)
        return mf.read()


def _q_per_tipo(p):
    t = p["input"]["data"][0]["type"]
    if t == S.TIPO_S2:
        return lambda h, w: np.tile(np.linspace(3000, 18000, w), (h, 1)) * (np.arange(h)[:, None] >= 0)        # NDVI da -0,7 a 0,8
    if t == S.TIPO_LANDSAT:
        return lambda h, w: np.tile(np.linspace(30500, 31500, w), (h, 1))                                      # 305-315 K
    return lambda h, w: np.tile(np.linspace(29000, 29400, w), (h, 1))                                          # 290-294 K


class _Sess:
    def __init__(self, risposta=None, token_ok=True):
        self.calls, self.risposta, self.token_ok = [], risposta, token_ok

    def post(self, url, **kw):
        self.calls.append((url, kw))
        if url == S.TOKEN_URL:
            return _R(200) if self.token_ok else _R(401)
        if self.risposta is not None:
            return self.risposta(kw["json"])
        return _R(200, _tiff(kw["json"], _q_per_tipo(kw["json"])), headers={"x-processingunits-spent": "1.5"})

    def richieste(self):
        return [c for c in self.calls if c[0] != S.TOKEN_URL]


def _cliente(tmp_path, sess=None, pu_max=1000.0, creds=True):
    sess = sess or _Sess()
    return S.nuovo_cliente(cache_dir=str(tmp_path), pu_max=pu_max, oggi=OGGI, client_id="id-di-prova" if creds else None,
                           client_secret=SEGRETO if creds else None, session=sess), sess


# ---------------------------------------------------------------- evalscript
def _node(js, campioni, funzione="evaluatePixel"):
    """Esegue l'evalscript con node su una lista di campioni (con decodeL8C2Qa simulato: BQA bit 0 = fill, 1 = nuvola)."""
    prelude = ("function decodeL8C2Qa(b) { return {fill: (b & 1) !== 0, cloud: (b & 2) !== 0, dilatedCloud: false, cirrus: false, cloudShadow: false}; }\n")
    prog = prelude + js + f"\nconsole.log(JSON.stringify({funzione}({json.dumps(campioni)})));\n"
    r = subprocess.run(["node", "-e", prog], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node non disponibile")


def test_evalscript_struttura_uint16_orbit():
    for ind in SR.INDICATORI:
        e = SR._evalscript(ind)
        assert e.startswith("//VERSION=3") and 'sampleType: "UINT16"' in e and 'mosaicking: "ORBIT"' in e and "mediana" in e
    assert "VALIDE = [4]" in SR.evalscript_ndvi((4,))
    with pytest.raises(ValueError):
        SR.evalscript_lst_landsat(0.6, 0.5)
    assert "NDVIs = 0.1, NDVIv = 0.7" in SR.evalscript_lst_landsat(0.1, 0.7)


@needs_node
def test_evalscript_ndvi_mediana_e_minimo_osservazioni():
    def s(b04, b08, scl=4, mask=1):
        return {"B04": b04, "B08": b08, "SCL": scl, "dataMask": mask}
    e = SR.evalscript_ndvi()
    # NDVI 0,5 (0,1 e 0,3), 0,6 (0,1 e 0,4), nuvola (SCL 9) e dataMask 0 esclusi: mediana 0,55 -> q = (0,55 + 1) x 10000
    q = _node(e, [s(0.1, 0.3), s(0.1, 0.4), s(0.1, 0.9, scl=9), s(0.1, 0.9, mask=0)])
    assert q == [15500]
    assert _node(e, [s(0.1, 0.3)]) == [0]                      # una sola osservazione valida: sotto il minimo di 2
    assert _node(e, [s(0.1, 0.3, scl=8), s(0.1, 0.3, scl=3)]) == [0]
    assert _node(e, [s(0.0, 0.0), s(0.1, 0.3), s(0.1, 0.4)]) == [15500]   # denominatore nullo scartato


@needs_node
def test_evalscript_lst_landsat_coincide_con_la_formula_python():
    def s(b10, b03=0.1, b04=0.1, b05=0.3, bqa=0, mask=1):
        return {"B03": b03, "B04": b04, "B05": b05, "B10": b10, "BQA": bqa, "dataMask": mask}
    e = SR.evalscript_lst_landsat()
    # NDVI = (0,3 - 0,1)/(0,3 + 0,1) = 0,5 e NDWI < 0: emissivita da S.emissivita
    atteso = S.lst_da_bt(305.0, S.emissivita(0.5))
    q = _node(e, [s(305.0), s(305.0, bqa=2), s(305.0, mask=0)])[0]
    assert abs(q / 100.0 - atteso) < 0.01
    assert _node(e, [s(305.0, bqa=2), s(305.0, bqa=1)]) == [0]   # nuvola e fill: nessuna osservazione
    q2 = _node(e, [s(300.0), s(310.0)])[0]                       # mediana di due valori = media
    assert abs(q2 / 100.0 - 0.5 * (S.lst_da_bt(300.0, S.emissivita(0.5)) + S.lst_da_bt(310.0, S.emissivita(0.5)))) < 0.01
    assert _node(e, [s(305.0, b03=0.4, b05=0.1)]) != [0]         # acqua (NDWI > 0): emissivita 0,991
    assert _node(e, [s(305.0, b03=0.4, b05=0.1)])[0] / 100.0 == pytest.approx(S.lst_da_bt(305.0, S.EMISS_ACQUA), abs=0.01)


@needs_node
def test_evalscript_lst_slstr_maschere_e_mediana():
    def s(lst, bayes=0, conf=0, mask=1):
        return {"LST": lst, "BAYES": bayes, "CONFIDENCE": conf, "dataMask": mask}
    e = SR.evalscript_lst_slstr()
    assert _node(e, [s(290.0), s(292.0), s(300.0, bayes=2), s(300.0, conf=16384), s(300.0, conf=8192), s(300.0, conf=1024), s(330.0), s(200.0)]) == [29100]
    assert _node(e, [s(300.0, bayes=2)]) == [0]


# ---------------------------------------------------------------- geometria, stima, richiesta
def test_riquadro_allineato_e_limite_di_pixel():
    epsg, b, w, h, res = SR.riquadro(_zones(), 200.0, 10.0)
    assert res == 10.0 and epsg == 32633
    assert all(abs(v / 10.0 - round(v / 10.0)) < 1e-9 for v in b) and w == round((b[2] - b[0]) / 10) and h == round((b[3] - b[1]) / 10)
    assert 115 < w < 135 and 85 < h < 105
    # area di 40 km con passo 10 m: oltre 2500 pixel, il passo diventa multiplo del nativo
    g = gpd.GeoDataFrame({"zone_id": ["A"]}, geometry=[box(12.2, 41.7, 12.65, 42.0)], crs=4326)
    _, b2, w2, h2, res2 = SR.riquadro(g, 200.0, 10.0)
    assert max(w2, h2) <= SR.LATO_MAX_PX and res2 > 10.0 and (res2 / 10.0) == round(res2 / 10.0)
    # SLSTR a 1 km su un'area piccola: almeno un pixel
    _, _, w3, h3, res3 = SR.riquadro(_zones(), 200.0, 1000.0)
    assert res3 == 1000.0 and w3 >= 1 and h3 >= 1


def test_stima_pu_prima_della_richiesta():
    # 500 x 500 px, 3 bande, 40 scene, UINT16 (nessun raddoppio): (250000 / 262144) x 1 x 40
    assert SR.stima_pu("ndvi", 500, 500) == pytest.approx(500 * 500 / 512.0 ** 2 * 40, rel=1e-6)
    assert SR.stima_pu("lst_giorno", 100, 100) == pytest.approx(100 * 100 / 512.0 ** 2 * (5 / 3) * S.SCENE_ATTESE["lst_giorno"], rel=1e-6)
    assert SR.stima_pu("lst_notte", 5, 5) >= 0.005


def test_payload_process_api():
    epsg, b, w, h, res = SR.riquadro(_zones(), 200.0, 10.0)
    p = SR.payload("ndvi", epsg, b, w, h, 2024)
    assert p["input"]["data"][0]["type"] == S.TIPO_S2 and p["input"]["data"][0]["dataFilter"]["timeRange"] == {"from": "2024-06-01T00:00:00Z", "to": "2024-09-01T00:00:00Z"}
    assert p["input"]["data"][0]["dataFilter"]["maxCloudCoverage"] == SR.MAX_NUVOLE_S2
    assert p["input"]["bounds"]["bbox"] == list(b) and p["input"]["bounds"]["properties"]["crs"].endswith("/EPSG/0/32633")
    assert p["output"] == {"width": w, "height": h, "responses": [{"identifier": "default", "format": {"type": "image/tiff"}}]}
    assert SR.payload("lst_notte", epsg, b, 3, 3, 2024)["input"]["data"][0]["dataFilter"]["orbitDirection"] == "ASCENDING"
    assert "maxCloudCoverage" not in SR.payload("lst_giorno", epsg, b, 3, 3, 2024)["input"]["data"][0]["dataFilter"]
    assert json.dumps(p)


def test_anno_raster():
    assert SR.anno_raster(None, OGGI) == 2024
    assert SR.anno_raster(None, date(2025, 9, 1)) == 2025 and SR.anno_raster(None, date(2025, 8, 31)) == 2024
    assert SR.anno_raster([2022, 2024, 2023], OGGI) == 2024


# ---------------------------------------------------------------- scarico, cache, salti
def test_scarico_cache_e_nessun_secondo_download(tmp_path):
    cli, sess = _cliente(tmp_path)
    r = SR.prepara(_zones(), margine_m=200.0, cache_dir=str(tmp_path), cliente=cli, oggi=OGGI)
    assert sorted(r["extra"]) == ["lst_giorno", "lst_notte", "ndvi"] and r["avvisi"] == [] and r["anno"] == 2024
    assert len(sess.richieste()) == 3 and all(c[0] == SR.URL for c in sess.richieste())
    assert all(c[1]["headers"]["Accept"] == "image/tiff" and c[1]["headers"]["Authorization"] == "Bearer TOKEN-SEGRETO-1" for c in sess.richieste())
    assert [e["stato"] for e in r["esiti"]] == ["rete"] * 3 and r["pu_stimate"] == pytest.approx(sum(e["pu_stimate"] for e in r["esiti"]), abs=0.05)
    assert cli.quota.run["pu_stimate"] == pytest.approx(sum(e["pu_stimate"] for e in r["esiti"]), abs=0.05)   # la stessa Quota della sezione 5e
    n_tif = len(list((tmp_path / "servizi" / "cdse").glob("raster_*.tif")))
    assert n_tif == 3
    # seconda esecuzione: stessa cache, nuovo cliente, nessuna richiesta (nemmeno il token)
    cli2, sess2 = _cliente(tmp_path)
    r2 = SR.prepara(_zones(), margine_m=200.0, cache_dir=str(tmp_path), cliente=cli2, oggi=OGGI)
    assert sess2.calls == [] and [e["stato"] for e in r2["esiti"]] == ["cache"] * 3 and r2["pu_stimate"] == 0.0
    # e senza credenziali la cache basta
    r3 = SR.prepara(_zones(), margine_m=200.0, cache_dir=str(tmp_path), cliente=None, oggi=OGGI)
    assert sorted(r3["extra"]) == ["lst_giorno", "lst_notte", "ndvi"] and r3["avvisi"] == []
    np.testing.assert_allclose(r3["extra"]["ndvi"][0].values, r["extra"]["ndvi"][0].values, equal_nan=True)
    # cambiando il margine il riquadro cambia: nuova richiesta
    cli4, sess4 = _cliente(tmp_path)
    SR.prepara(_zones(), margine_m=600.0, cache_dir=str(tmp_path), cliente=cli4, oggi=OGGI, indicatori=["ndvi"])
    assert len(sess4.richieste()) == 1


def test_valori_fisici_e_nodata(tmp_path):
    def risposta(p):
        if p["input"]["data"][0]["type"] == S.TIPO_S2:
            def q(h, w):
                a = np.full((h, w), 12000)      # NDVI 0,2
                a[0, :] = 0                      # senza dato
                a[1, 0] = 20000                  # NDVI 1,0
                return a
            return _R(200, _tiff(p, q))
        return _R(200, _tiff(p, lambda h, w: np.full((h, w), 30815)))   # 308,15 K = 35 Celsius
    cli, _ = _cliente(tmp_path, _Sess(risposta))
    r = SR.prepara(_zones(), cache_dir=str(tmp_path), cliente=cli, oggi=OGGI)
    da, crs = r["extra"]["ndvi"]
    v = da.values
    assert np.isnan(v[0]).all() and v[1, 0] == pytest.approx(1.0) and v[2, 3] == pytest.approx(0.2)
    assert str(crs).endswith("32633") and da.dims == ("y", "x") and float(da["y"][0]) > float(da["y"][-1]) and float(da["x"][0]) < float(da["x"][-1])
    assert np.allclose(r["extra"]["lst_giorno"][0].values, 35.0) and np.allclose(r["extra"]["lst_notte"][0].values, 35.0)


def test_salto_dichiarato_se_la_stima_supera_il_tetto(tmp_path):
    cli, sess = _cliente(tmp_path, pu_max=0.1)
    r = SR.prepara(_zones(), cache_dir=str(tmp_path), cliente=cli, oggi=OGGI)
    assert sess.richieste() == [] and r["extra"] == {}
    assert len(r["avvisi"]) == 3 and all("saltato" in a and "PU" in a and "tetto di 0.1 PU" in a for a in r["avvisi"])
    assert all(e["stato"] == "saltato" and e["pu_stimate"] > 0 for e in r["esiti"])
    # tetto che basta solo per due su tre: i primi due vengono scaricati nell'ordine NDVI, LST giorno e l'ultimo e saltato
    pu = {i: SR.stima_pu(i, *SR.riquadro(_zones(), 200.0, SR.RISOLUZIONE_M[i])[2:4]) for i in SR.INDICATORI}
    cli2, sess2 = _cliente(tmp_path / "b", pu_max=pu["ndvi"] + pu["lst_giorno"] + 0.001)
    r2 = SR.prepara(_zones(), cache_dir=str(tmp_path / "b"), cliente=cli2, oggi=OGGI)
    assert sorted(r2["extra"]) == ["lst_giorno", "ndvi"] and len(sess2.richieste()) == 2 and len(r2["avvisi"]) == 1 and "LST notturna" in r2["avvisi"][0]


def test_senza_credenziali_salto_con_messaggio(tmp_path, monkeypatch):
    for k in ("CDSE_CLIENT_ID", "CDSE_CLIENT_SECRET"):
        monkeypatch.delenv(k, raising=False)   # nuovo_cliente ricade sulle variabili d'ambiente
    r = SR.prepara(_zones(), cache_dir=str(tmp_path), cliente=None, oggi=OGGI)
    assert r["extra"] == {} and len(r["avvisi"]) == 3 and all("credenziali CDSE" in a and "saltato" in a for a in r["avvisi"])
    cli, sess = _cliente(tmp_path, creds=False)
    r2 = SR.prepara(_zones(), cache_dir=str(tmp_path), cliente=cli, oggi=OGGI)
    assert sess.richieste() == [] and r2["extra"] == {} and all("credenziali" in a for a in r2["avvisi"])


def test_errori_di_rete_e_geotiff_illeggibile_non_bloccano(tmp_path):
    cli, _ = _cliente(tmp_path / "a", _Sess(lambda p: _R(403, text="vietato")))
    r = SR.prepara(_zones(), cache_dir=str(tmp_path / "a"), cliente=cli, oggi=OGGI)
    assert r["extra"] == {} and len(r["avvisi"]) == 3 and all("HTTP 403" in a for a in r["avvisi"])
    cli2, _ = _cliente(tmp_path / "b", _Sess(lambda p: _R(200, b"non e un tiff")))
    r2 = SR.prepara(_zones(), cache_dir=str(tmp_path / "b"), cliente=cli2, oggi=OGGI)
    assert r2["extra"] == {} and len(r2["avvisi"]) == 3
    assert list((tmp_path / "b" / "servizi" / "cdse").glob("raster_*.tif")) == []   # nessun file corrotto in cache


def test_estate_non_conclusa_e_anno_senza_dato(tmp_path):
    cli, sess = _cliente(tmp_path)
    r = SR.prepara(_zones(), anni=[2025], cache_dir=str(tmp_path), cliente=cli, oggi=OGGI)
    assert sess.richieste() == [] and len(r["avvisi"]) == 3 and all("non ancora conclusa" in a for a in r["avvisi"])
    r2 = SR.prepara(_zones(), anni=[2017], cache_dir=str(tmp_path), cliente=cli, oggi=OGGI, indicatori=["lst_giorno", "ndvi"])
    assert sess.richieste() == [] and len(r2["avvisi"]) == 2 and any("dal 2021" in a for a in r2["avvisi"])


def test_tutti_i_pixel_nulli_e_dichiarato(tmp_path):
    cli, _ = _cliente(tmp_path, _Sess(lambda p: _R(200, _tiff(p, lambda h, w: np.zeros((h, w))))))
    r = SR.prepara(_zones(), cache_dir=str(tmp_path), cliente=cli, oggi=OGGI, indicatori=["ndvi"])
    assert r["extra"] == {} and r["esiti"][0]["stato"] == "vuoto" and "nessun pixel valido" in r["avvisi"][0]


def test_nessun_segreto_nei_messaggi(tmp_path):
    cli, _ = _cliente(tmp_path, _Sess(lambda p: _R(500, text=f"errore {SEGRETO} Bearer TOKEN-SEGRETO-1")))
    cli.max_retry = 0
    r = SR.prepara(_zones(), cache_dir=str(tmp_path), cliente=cli, oggi=OGGI)
    testo = json.dumps(r, default=str) + json.dumps(SR.sintesi(r))
    assert SEGRETO not in testo and "TOKEN-SEGRETO-1" not in testo


def test_soglie_ndvi_nella_chiave_di_cache(tmp_path):
    cli, sess = _cliente(tmp_path)
    SR.prepara(_zones(), cache_dir=str(tmp_path), cliente=cli, oggi=OGGI, indicatori=["lst_giorno"])
    SR.prepara(_zones(), cache_dir=str(tmp_path), cliente=cli, oggi=OGGI, indicatori=["lst_giorno"], soglie_ndvi=(0.15, 0.7))
    assert len(sess.richieste()) == 2 and "NDVIs = 0.15, NDVIv = 0.7" in sess.richieste()[1][1]["json"]["evalscript"]
    SR.prepara(_zones(), cache_dir=str(tmp_path), cliente=cli, oggi=OGGI, indicatori=["ndvi"], soglie_ndvi=(0.15, 0.7))   # le soglie non riguardano l'NDVI
    SR.prepara(_zones(), cache_dir=str(tmp_path), cliente=cli, oggi=OGGI, indicatori=["ndvi"])
    assert len(sess.richieste()) == 3


# ---------------------------------------------------------------- integrazione con i raster nativi 7b
@pytest.mark.filterwarnings("ignore:Zona .* piu piccola di un pixel")
def test_integrazione_raster_nativi_con_anomalie(tmp_path):
    cli, _ = _cliente(tmp_path)
    z = _zones()
    r = SR.prepara(z, cache_dir=str(tmp_path), cliente=cli, oggi=OGGI)
    ris = RN.costruisci({}, z, margine_m=200.0, bilancio_mb=10.0, extra=r["extra"])
    chiavi = [x["key"] for x in ris["layers"]]
    assert chiavi == ["ndvi", "lst_giorno", "lst_notte", "lst_giorno_anomalia", "lst_notte_anomalia"] and ris["avvisi"] == []
    ndvi = ris["layers"][0]
    assert ndvi["png"].startswith("data:image/png;base64,") and ndvi["zone_key"] == "sat_ndvi_estivo" and ndvi["res_nativa_m"] == pytest.approx(10.0, rel=0.05)
    an = ris["layers"][3]
    assert an["lo"] == pytest.approx(-an["hi"]) and an["zone_key"] == "sat_suhi_giorno_k"
    assert ris["layers"][1]["res_nativa_m"] == pytest.approx(30.0, rel=0.05) and ris["layers"][2]["res_nativa_m"] == pytest.approx(1000.0, rel=0.05)


# ---------------------------------------------------------------- quota condivisa con la sezione 5e
def test_quota_condivisa_con_la_sezione_5e(tmp_path):
    def risposta(url, kw):
        if url == S.STATISTICAL_URL:
            giorno = {"interval": {"from": "2024-07-05T00:00:00Z", "to": "2024-07-05T23:59:59Z"},
                      "outputs": {"ndvi": {"bands": {"B0": {"stats": {"min": 0, "max": 1, "mean": 0.5, "stDev": 0.1, "sampleCount": 100, "noDataCount": 5}}}}}}
            return _R(200)._con_json({"data": [giorno, dict(giorno, interval={"from": "2024-07-15T00:00:00Z", "to": "2024-07-15T23:59:59Z"})]})
        return _R(200, _tiff(kw["json"], _q_per_tipo(kw["json"])))

    class Sess(_Sess):
        def post(self, url, **kw):
            self.calls.append((url, kw))
            return _R(200) if url == S.TOKEN_URL else risposta(url, kw)

    cli = S.nuovo_cliente(cache_dir=str(tmp_path), pu_max=1000.0, oggi=OGGI, client_id="id-di-prova", client_secret=SEGRETO, session=Sess())
    out = S.esegui(_zones(), anni=[2024], indicatori=["ndvi"], cache_dir=str(tmp_path), cliente=cli, oggi=OGGI, stampa=False)
    assert out["meta"]["soglie_ndvi"] is None and out["meta"]["quota"]["richieste_esecuzione"] == 2   # una richiesta statistica per zona
    pu_5e = cli.quota.run["pu_stimate"]
    r = SR.prepara(_zones(), anni=[2024], cache_dir=str(tmp_path), cliente=cli, oggi=OGGI, indicatori=["ndvi"])
    assert cli.quota.run["richieste"] == 3 and cli.quota.run["pu_stimate"] == pytest.approx(pu_5e + r["esiti"][0]["pu_stimate"], abs=0.05)


# ---------------------------------------------------------------- passo deciso dal tetto di PU, PU lette e elenco delle richieste
def _grande():
    return gpd.GeoDataFrame({"zone_id": ["G"]}, geometry=[box(12.0, 41.5, 12.2, 41.7)], crs=4326)


def test_raster_area_nel_budget_resta_a_10_m_e_le_pu_lette_sono_nell_elenco(tmp_path):
    cli, sess = _cliente(tmp_path)
    r = SR.prepara(_zones(), margine_m=200.0, cache_dir=str(tmp_path), cliente=cli, oggi=OGGI, indicatori=["ndvi"])
    e = r["esiti"][0]
    assert e["risoluzione_m"] == 10.0 and e["passo_richiesto_m"] == 10.0 and r["avvisi"] == []
    v = r["voci"][0]
    assert v["tipo"] == "raster" and v["indicatore"] == "ndvi" and v["zona"] == "(area)" and v["anno"] == 2024 and v["stato"] == "rete" and v["albedo"] is False
    assert v["pu_lette"] == 1.5 and v["pu_stimate"] > 0 and v["passo_m"] == 10.0


def test_raster_area_grande_passo_minimo_che_sta_nel_tetto(tmp_path):
    z = _grande()
    pu = {p: SR.costo_raster("ndvi", z, 2024, 200.0, p, oggi=OGGI)["pu"] for p in S.PASSI_NDVI_M}
    assert pu[10.0] > 400.0 > pu[20.0]
    cli, sess = _cliente(tmp_path, pu_max=400.0)
    r = SR.prepara(z, margine_m=200.0, cache_dir=str(tmp_path), cliente=cli, oggi=OGGI, indicatori=["ndvi"])
    e = r["esiti"][0]
    assert e["stato"] == "rete" and e["risoluzione_m"] == 20.0 and e["passo_richiesto_m"] == 20.0
    assert sess.richieste()[0][1]["json"]["output"]["width"] == e["pixel"][0]
    assert any("passo 20 m invece di 10 m" in a and "PU residue" in a for a in r["avvisi"])
    # senza cliente (solo cache) e con tetto largo: 10 m; con un residuo troppo basso: 30 m e non nel budget
    p, ok, _c = SR.passo_raster("ndvi", z, 2024, 200.0, cliente=None, oggi=OGGI)
    assert p == 10.0 and ok
    p2, ok2, _c2 = SR.passo_raster("ndvi", z, 2024, 200.0, residuo=10.0, oggi=OGGI)
    assert p2 == 30.0 and not ok2


def test_raster_tetto_su_max_stima_lette_salta_e_dichiara(tmp_path):
    sess = _Sess(risposta=lambda p: _R(200, _tiff(p, _q_per_tipo(p)), headers={"x-processingunits-spent": "900"}))
    cli, _s = _cliente(tmp_path, sess=sess, pu_max=1000.0)
    r = SR.prepara(_zones(), margine_m=200.0, cache_dir=str(tmp_path), cliente=cli, oggi=OGGI, indicatori=["lst_giorno", "lst_notte"])
    stati = {v["indicatore"]: v["stato"] for v in r["voci"]}
    assert stati["lst_giorno"] == "rete" and stati["lst_notte"] == "saltata"
    assert "tetto di 1000 PU" in [v for v in r["voci"] if v["indicatore"] == "lst_notte"][0]["motivo"]
    assert cli.quota.pu_effettive() == 900.0 and cli.quota.fattore() > 1.0
