# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
import json
import pytest
import geopandas as gpd
from shapely.geometry import box

import edh_aoi as A

UA = "analisi-climatiche/1.0 (prova@ente.it)"


class R:
    def __init__(self, status=200, payload=None):
        self.status_code, self._p = status, payload

    def json(self):
        return self._p


class S:
    def __init__(self, resp):
        self.resp, self.calls = resp, []

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append((url, params, headers))
        return self.resp


ITEM = [{"display_name": "Colosseo, Roma, Lazio, Italia", "lat": "41.8902", "lon": "12.4922", "type": "attraction", "importance": 0.8}]


def test_user_agent_non_valido():
    for ua in ("", "python-requests/2.31", "Mozilla/5.0", "tua@email", "app (example@x.it)", "analisi-climatiche/1.0 (INSERISCI-CONTATTO)"):
        with pytest.raises(ValueError):
            A.check_user_agent(ua)
    assert A.check_user_agent(UA) == UA
    url_ua = "analisi-climatiche/1.0 (+https://github.com/LG-Uniroma1/Analisi-climatiche)"
    assert A.check_user_agent(url_ua) == url_ua            # contatto identificabile anche con un indirizzo web


def test_notebook_user_agent_predefinito_senza_email():
    import json, re
    from pathlib import Path
    nb = Path(__file__).parent / "pipeline_unica_edh.ipynb"
    testo = nb.read_text(encoding="utf-8")
    cfg = next("".join(c["source"]) for c in json.loads(testo)["cells"] if c["id"] == "cav004000")   # USER_AGENT e in «Avanzate – sezione 4»
    riga = next(r for r in cfg.splitlines() if r.startswith("USER_AGENT = "))
    ua = re.search(r'"(.*?)"', riga).group(1)
    assert ua == "analisi-climatiche/1.0 (+https://github.com/LG-Uniroma1/Analisi-climatiche)" and "@" not in ua
    assert A.check_user_agent(ua) == ua
    assert not re.search(r"[\w.+-]+@[\w-]+\.(it|com|org)", testo)   # nessuna e-mail nel notebook (neanche negli output)


def test_geocode_parametri_e_risultato():
    s = S(R(payload=ITEM))
    out = A.geocode("Colosseo Roma", UA, session=s, min_interval=0)
    url, params, headers = s.calls[0]
    assert url == A.NOMINATIM_URL and params["format"] == "jsonv2" and params["countrycodes"] == "it"
    assert headers["User-Agent"] == UA
    assert out[0]["lat"] == pytest.approx(41.8902) and out[0]["lon"] == pytest.approx(12.4922)


def test_geocode_limite_di_frequenza():
    s = S(R(payload=ITEM))
    attese = []
    A._last_call[0] = 100.0
    A.geocode("a b", UA, session=s, min_interval=1.0, _sleep=attese.append, _now=lambda: 100.2)
    assert attese and attese[0] == pytest.approx(0.8)


def test_geocode_cache_evita_seconda_richiesta(tmp_path):
    s = S(R(payload=ITEM))
    A.geocode("Colosseo Roma", UA, session=s, cache_dir=tmp_path, min_interval=0)
    A.geocode("Colosseo Roma", UA, session=s, cache_dir=tmp_path, min_interval=0)
    assert len(s.calls) == 1


def test_geocode_errori():
    with pytest.raises(ValueError):
        A.geocode("  ", UA)
    with pytest.raises(LookupError, match="Nessun risultato"):
        A.geocode("xyz", UA, session=S(R(payload=[])), min_interval=0)
    with pytest.raises(RuntimeError, match="429"):
        A.geocode("xyz", UA, session=S(R(status=429)), min_interval=0)


def test_point_from_address_pick():
    two = ITEM + [{"display_name": "Altro", "lat": "40", "lon": "10"}]
    lat, lon, desc = A.point_from_address("x", UA, pick=1, session=S(R(payload=two)), min_interval=0)
    assert (lat, lon, desc) == (40.0, 10.0, "Altro")
    with pytest.raises(IndexError):
        A.point_from_address("x", UA, pick=5, session=S(R(payload=two)), min_interval=0)


def test_geojson_punto_e_ordine_coordinate():
    g = A.zones_from_geojson({"type": "Point", "coordinates": [12.4922, 41.8902]})
    assert g.crs.to_epsg() == 4326 and list(g["name"]) == ["Z01"]
    assert A.to_zones_input(g) == pytest.approx((41.8902, 12.4922))


def test_geojson_featurecollection_poligoni_con_nomi():
    poly = {"type": "Polygon", "coordinates": [[[12.4, 41.8], [12.5, 41.8], [12.5, 41.9], [12.4, 41.9], [12.4, 41.8]]]}
    fc = {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {"name": "Area Nord"}, "geometry": poly},
                                                    {"type": "Feature", "properties": {}, "geometry": poly}]}
    g = A.zones_from_geojson(json.dumps(fc))
    assert list(g["name"]) == ["Area Nord", "Z02"] and A.to_zones_input(g) is g


def test_geojson_rifiuta_linee_vuoti_e_coordinate_fuori_intervallo():
    with pytest.raises(ValueError, match="non ammesso"):
        A.zones_from_geojson({"type": "LineString", "coordinates": [[0, 0], [1, 1]]})
    with pytest.raises(ValueError, match="Nessuna geometria"):
        A.zones_from_geojson({"type": "FeatureCollection", "features": []})
    with pytest.raises(ValueError, match="fuori intervallo"):
        A.zones_from_geojson({"type": "Point", "coordinates": [1200000, 4600000]})
    with pytest.raises(ValueError, match="GeoJSON non valido"):
        A.zones_from_geojson("{non json")


def test_geojson_poligono_non_valido_riparato():
    bow = {"type": "Polygon", "coordinates": [[[0, 0], [1, 1], [1, 0], [0, 1], [0, 0]]]}
    with pytest.warns(UserWarning, match="riparata"):
        g = A.zones_from_geojson(bow)
    assert g.geometry.is_valid.all()


def test_describe_aoi():
    z = gpd.GeoDataFrame({"name": ["a"]}, geometry=[box(12.47, 41.87, 12.49, 41.89)], crs=4326)
    d = A.describe_aoi(z)
    assert d["zone"] == 1 and 3.0 < d["area_km2"] < 4.5


class FakeControl:
    def __init__(self, data):
        self.data = data


def test_picker_legge_il_disegno():
    p = A.AoiPicker()
    with pytest.raises(ValueError, match="Nessuna forma"):
        p.zones()
    p._control = FakeControl([{"type": "Feature", "properties": {}, "geometry": {"type": "Point", "coordinates": [12.5, 41.9]}}])
    assert p.zones_input() == pytest.approx((41.9, 12.5))
    p._control = FakeControl([])
    p._on_draw(None, "created", {"type": "Feature", "properties": {}, "geometry": {"type": "Point", "coordinates": [10.0, 45.0]}})
    assert p.zones_input() == pytest.approx((45.0, 10.0))
