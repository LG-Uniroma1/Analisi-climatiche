# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""edh_osm_tessere e la divisione a tessere di edh_osm_guard / edh_osm_nome: suddivisione, deduplica per id OSM, zone sparse, tessera fallita, cache per tessera,
tetto di tessere, pausa solo dopo richieste di rete, manifest e report. Funzioni finte al posto di Overpass: nessuna rete."""
import json
import math

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import Point, box

import edh_osm_guard as OG
import edh_osm_nome as ON
import edh_osm_tessere as OT
import edh_report_sections as RS


def _zones(*boxes):
    return gpd.GeoDataFrame({"zone_id": [f"z{i}" for i in range(len(boxes))]}, geometry=[box(*b) for b in boxes], crs=4326)


GRANDE = (12.0, 41.5, 12.5, 41.9)        # circa 41 x 44 km = oltre 1800 km2, margine escluso
LIM = 250.0


def _mondo(passo=0.02):
    """Punti OSM (id, lat, lon) su una griglia fitta nel rettangolo grande: ogni punto cade in una sola tessera."""
    pts, k = [], 0
    lat = 41.5
    while lat <= 41.9:
        lon = 12.0
        while lon <= 12.5:
            k += 1
            pts.append((f"node/{k}", lat, lon))
            lon += passo
        lat += passo
    return pts


def _orig(calls, mondo, fallisci=lambda b: False, doppioni=False):
    """Finta osm_fetch: restituisce i punti del mondo dentro il rettangolo delle zone ricevute (la tessera). doppioni: i punti entro 0,01 gradi dal bordo compaiono anche nella tessera vicina."""
    def orig(zones, categories=None, margin_km=None, **kw):
        w, s, e, n = zones.total_bounds
        calls.append(dict(bbox=(s, w, n, e), margin=margin_km, categories=categories))
        if fallisci((s, w, n, e)):
            raise RuntimeError("Overpass 504")
        d = 0.01 if doppioni else 0.0
        righe = [(i, la, lo) for i, la, lo in mondo if s - d <= la <= n + d and w - d <= lo <= e + d]
        g = gpd.GeoDataFrame({"categoria": ["scuola"] * len(righe), "osm_id": [r[0] for r in righe], "nome": [None] * len(righe)},
                             geometry=[Point(r[2], r[1]) for r in righe], crs=4326)
        g.attrs.update(osm_base="2026-12-01T00:00:00Z", scaricato_utc="2026-12-14T10:00:00+00:00", fonte="OpenStreetMap contributors (ODbL), via Overpass API")
        return g
    return orig


def _guard(calls, tmp_path=None, mondo=None, pause=None, **kw):
    kw.setdefault("max_area_km2", LIM)
    return OG.make_guarded(_orig(calls, mondo if mondo is not None else _mondo(), kw.pop("fallisci", lambda b: False), kw.pop("doppioni", False)),
                           cache_dir=tmp_path, sleep=(pause.append if pause is not None else (lambda s: None)), **kw)


# ---------------------------------------------------------------- suddivisione
def test_suddivisione_lato_e_area_entro_il_limite():
    z = _zones(GRANDE)
    bb = OG.MG.bbox_swne(z, 0.5)
    p = OT.piano(z, bb, 0.5, LIM, 400)
    assert p["tessere_nel_riquadro"] == len(p["tessere"]) > 4
    for t in p["tessere"]:
        s, w, n, e = t["bbox_swne"]
        assert OT.area_km2(t["bbox_swne"]) <= LIM
        assert (n - s) * 111.32 <= 15.0 + 1e-3 and (e - w) * 111.32 * math.cos(math.radians(s)) <= 15.0 + 1e-3
    # le tessere coprono tutto il rettangolo
    u = pd.concat([gpd.GeoSeries([box(t["bbox_swne"][1], t["bbox_swne"][0], t["bbox_swne"][3], t["bbox_swne"][2])]) for t in p["tessere"]]).union_all()
    assert u.contains(box(bb[1], bb[0], bb[3], bb[2]))


def test_il_limite_per_tessera_riduce_il_lato():
    assert OT.passo_gradi(100.0) == pytest.approx(10.0 / 111.32)
    assert OT.passo_gradi(1000.0) == pytest.approx(15.0 / 111.32)      # lato massimo 15 km anche se l'area ammessa e maggiore


def test_griglia_fissa_stesse_tessere_per_rettangoli_diversi():
    passo = OT.passo_gradi(LIM)
    a = {t: OT.bbox_tessera(t, passo) for t in OT.indici_tessere((41.5, 12.0, 41.9, 12.5), passo)}
    b = {t: OT.bbox_tessera(t, passo) for t in OT.indici_tessere((41.6, 12.1, 42.0, 12.6), passo)}
    comuni = set(a) & set(b)
    assert comuni and all(a[t] == b[t] for t in comuni)


def test_rettangolo_entro_il_limite_resta_una_sola_richiesta():
    calls = []
    g = _guard(calls, max_area_km2=1000)(_zones((12.48, 41.88, 12.50, 41.90)))
    assert len(calls) == 1 and "tessere" not in g.attrs


# ---------------------------------------------------------------- guardia: tessere, deduplica, sparse
def test_il_rettangolo_grande_non_ferma_piu_la_pipeline_e_unisce_senza_duplicati(tmp_path, capsys):
    calls, mondo = [], _mondo()
    g = _guard(calls, tmp_path, mondo, doppioni=True)(_zones(GRANDE), margin_km=0.5)
    t = g.attrs["tessere"]
    assert t["suddivisa"] and len(calls) == t["tessere_interrogate"] > 4 and not t["parziale"] and t["tessere_mancanti"] == []
    assert g["osm_id"].is_unique and len(g) == len(mondo) and set(g["osm_id"]) == {m[0] for m in mondo}
    assert t["elementi_duplicati_scartati"] > 0 and t["elementi"] == len(g)
    assert all(c["margin"] == 0.0 for c in calls)               # ogni tessera e interrogata con il suo riquadro esatto
    out = capsys.readouterr().out
    assert "Rettangolo OpenStreetMap di" in out and "tempo stimato" in out


def test_zone_sparse_interrogano_solo_le_tessere_che_toccano_le_zone():
    calls = []
    z = _zones((12.00, 41.50, 12.01, 41.51), (12.49, 41.89, 12.50, 41.90))        # due angoli opposti del rettangolo
    g = _guard(calls)(z, margin_km=0.5)
    p_tutte = OT.piano(z, OG.MG.bbox_swne(z, 0.5), 0.5, LIM, 400)
    assert 2 <= len(calls) < p_tutte["tessere_nel_riquadro"] / 2 and len(calls) == p_tutte["tessere_vicine"]
    assert g.attrs["tessere"]["tessere_nel_riquadro"] == p_tutte["tessere_nel_riquadro"]
    ok = pd.Series([(c["bbox"][1] <= 12.01 + 0.01 and c["bbox"][0] <= 41.51 + 0.01) or (c["bbox"][3] >= 12.49 - 0.01 and c["bbox"][2] >= 41.89 - 0.01) for c in calls])
    assert ok.all()


# ---------------------------------------------------------------- tessera fallita e cache
def test_tessera_fallita_le_altre_proseguono_e_l_esito_e_parziale(tmp_path):
    calls = []
    cattiva = lambda b: b[0] < 41.6 and b[1] < 12.1          # la tessera dell'angolo sud-ovest
    with pytest.warns(UserWarning, match="esito parziale"):
        g = _guard(calls, tmp_path, fallisci=cattiva)(_zones(GRANDE), margin_km=0.5)
    t = g.attrs["tessere"]
    assert t["parziale"] and len(t["tessere_mancanti"]) >= 1 and "504" in t["tessere_mancanti"][0]["motivo"]
    assert t["tessere_ottenute"] + len(t["tessere_mancanti"]) == t["tessere_interrogate"] and len(g) > 0
    assert len(calls) == t["tessere_interrogate"]            # le tessere successive sono state interrogate comunque
    json.dumps(t)                                            # riepilogo adatto al manifest


def test_tutte_le_tessere_fallite_restituisce_vuoto_con_avviso_senza_eccezione():
    with pytest.warns(UserWarning) as w:
        g = _guard([], fallisci=lambda b: True)(_zones(GRANDE), margin_km=0.5)
    assert len(g) == 0 and g.attrs["tessere"]["tessere_ottenute"] == 0 and g.attrs["tessere"]["parziale"]
    assert any("prova l'assenza" in str(x.message) for x in w)


def test_cache_per_tessera_nessun_secondo_download(tmp_path):
    calls = []
    g1 = _guard(calls, tmp_path)(_zones(GRANDE), margin_km=0.5)
    n1 = len(calls)
    g2 = _guard(calls, tmp_path)(_zones(GRANDE), margin_km=0.5)
    assert len(calls) == n1 and g2.attrs["tessere"]["tessere_da_cache"] == n1 and g2.attrs["tessere"]["tessere_da_rete"] == 0 and g2.attrs["da_cache"]
    assert set(g1["osm_id"]) == set(g2["osm_id"])
    # un'area vicina che si sovrappone riusa le tessere comuni: si scaricano solo quelle nuove
    calls.clear()
    g3 = _guard(calls, tmp_path)(_zones((12.1, 41.6, 12.6, 42.0)), margin_km=0.5)
    t = g3.attrs["tessere"]
    assert t["tessere_da_cache"] > 0 and len(calls) == t["tessere_da_rete"] and len(calls) < t["tessere_interrogate"]


def test_la_cache_distingue_le_categorie(tmp_path):
    calls = []
    z = _zones(GRANDE)
    _guard(calls, tmp_path)(z, categories=["scuola"], margin_km=0.5)
    n = len(calls)
    _guard(calls, tmp_path)(z, categories=["ospedale"], margin_km=0.5)
    assert len(calls) == 2 * n


def test_pausa_solo_dopo_richieste_di_rete_e_non_dopo_l_ultima(tmp_path):
    pause = []
    calls = []
    _guard(calls, tmp_path, pause=pause, pausa_s=3.5)(_zones(GRANDE), margin_km=0.5)
    assert pause and set(pause) == {3.5} and len(pause) == len(calls) - 1
    pause.clear()
    _guard([], tmp_path, pause=pause, pausa_s=3.5)(_zones(GRANDE), margin_km=0.5)      # tutto da cache
    assert pause == []


# ---------------------------------------------------------------- tetto di tessere
def test_tetto_di_tessere_messaggio_chiaro_e_tessere_mancanti_dichiarate(tmp_path):
    calls = []
    with pytest.warns(UserWarning, match=r"OSM_MAX_TESSERE"):
        g = _guard(calls, tmp_path, max_tessere=3)(_zones(GRANDE), margin_km=0.5)
    t = g.attrs["tessere"]
    assert len(calls) == 3 == t["tessere_interrogate"] and t["tessere_vicine"] > 3 and t["parziale"]
    ol = [m for m in t["tessere_mancanti"] if "oltre il tetto" in m["motivo"]]
    assert len(ol) == t["tessere_vicine"] - 3
    assert any("stima" in a for a in t["avvisi"])


def test_stima_del_tempo():
    assert OT.stima_secondi(0) == 0
    assert OT.stima_secondi(10, pausa=2.0) == pytest.approx(10 * OT.SECONDI_PER_RICHIESTA + 9 * 2.0, rel=0.2)


# ---------------------------------------------------------------- ospedali per nome (edh_osm_nome)
class _Risp:
    def __init__(self, data=None, status=200, boom=False):
        self.status_code, self._d, self.boom = status, data, boom

    def json(self):
        return self._d


class _SessTessere:
    """Finta sessione Overpass: risponde con gli elementi del mondo dentro il riquadro della query; fallisce per le tessere indicate."""
    def __init__(self, els, fallisci=lambda b: False):
        self.els, self.fallisci, self.chiamate = els, fallisci, []

    def post(self, url, data=None, timeout=None):
        import re
        q = data["data"]
        s, w, n, e = [float(x) for x in re.search(r"\(([-\d.]+),([-\d.]+),([-\d.]+),([-\d.]+)\)", q).groups()]
        self.chiamate.append((s, w, n, e))
        if self.fallisci((s, w, n, e)):
            return _Risp(status=403)
        els = [x for x in self.els if s - 0.01 <= x["lat"] <= n + 0.01 and w - 0.01 <= x["lon"] <= e + 0.01]
        return _Risp({"elements": els, "osm3s": {"timestamp_osm_base": "2026-12-01T00:00:00Z"}})


def _els():
    return [{"type": "node", "id": i, "lat": la, "lon": lo, "tags": {"amenity": "hospital", "name": f"Ospedale {i}"}}
            for i, (la, lo) in enumerate([(41.52, 12.02), (41.70, 12.25), (41.88, 12.48), (41.60, 12.40)], start=1)]


def test_osm_nome_divide_in_tessere_deduplica_e_dichiara(tmp_path):
    OG.apply(cache_dir=tmp_path, max_area_km2=LIM, max_tessere=40)
    try:
        s = _SessTessere(_els())
        df, info = ON.scarica(_zones(GRANDE), margin_km=0.5, cache_dir=tmp_path, session=s, urls=("https://a/api",), pause=0.0, pausa_tessere=0.0)
        assert len(df) == 4 and df["osm_id"].is_unique
        t = info["tessere"]
        assert t["suddivisa"] and len(s.chiamate) == t["tessere_interrogate"] > 4 and not t["parziale"] and info["n_elementi"] == 4
        s2 = _SessTessere(_els())
        df2, info2 = ON.scarica(_zones(GRANDE), margin_km=0.5, cache_dir=tmp_path, session=s2, urls=("https://a/api",), pause=0.0, pausa_tessere=0.0)
        assert s2.chiamate == [] and len(df2) == 4 and info2["da_cache"] and info2["tessere"]["tessere_da_cache"] == t["tessere_interrogate"]
    finally:
        OG.CONFIG.update(max_area_km2=OG.MAX_AREA_KM2, max_tessere=OG.MAX_TESSERE)


def test_osm_nome_tessera_fallita_e_parziale_e_tutte_fallite_e_errore(tmp_path):
    s = _SessTessere(_els(), fallisci=lambda b: b[0] < 41.6 and b[1] < 12.1)
    df, info = ON.scarica(_zones(GRANDE), margin_km=0.5, cache_dir=tmp_path, session=s, urls=("https://a/api",), pause=0.0, retries=1, max_area_km2=LIM, pausa_tessere=0.0)
    assert info["tessere"]["parziale"] and len(info["tessere"]["tessere_mancanti"]) >= 1 and len(df) >= 1
    with pytest.raises(RuntimeError, match="nessuna tessera ottenuta"):
        ON.scarica(_zones(GRANDE), margin_km=0.5, cache_dir=tmp_path / "x", session=_SessTessere(_els(), fallisci=lambda b: True), urls=("https://a/api",), pause=0.0, retries=1,
                   max_area_km2=LIM, pausa_tessere=0.0)


def test_osm_nome_riquadro_piccolo_invariato(tmp_path):
    s = _SessTessere(_els())
    df, info = ON.scarica(_zones((12.47, 41.87, 12.49, 41.89)), margin_km=0.5, cache_dir=tmp_path, session=s, urls=("https://a/api",), max_area_km2=1000)
    assert info["tessere"] is None and len(s.chiamate) == 1 and len(df) == 1


# ---------------------------------------------------------------- manifest e report
def _tess(parziale=True):
    return {"suddivisa": True, "lato_km": 15.0, "max_area_km2": 1000.0, "max_tessere": 40, "tessere_nel_riquadro": 20, "tessere_vicine": 12, "tessere_interrogate": 12,
            "tessere_da_rete": 9, "tessere_da_cache": 3, "tessere_ottenute": 11 if parziale else 12, "rettangolo_km2": 1223.0, "elementi": 340, "elementi_duplicati_scartati": 17,
            "tessere_mancanti": [{"idx": [370, 112], "bbox_swne": [41.1, 12.1, 41.2, 12.2], "motivo": "RuntimeError: Overpass 504"}] if parziale else [], "parziale": parziale}


def test_manifest_osm_tessere(tmp_path):
    z = _zones((12.0, 41.5, 12.01, 41.51))
    assert OG.sezione_manifest(z) is None and OG.aggiungi_al_manifest(tmp_path, z) is None
    z.attrs["osm_tessere"] = _tess()
    z.attrs["funzioni_sensibili_stato"] = {"ospedali_ministero": {"osm_per_nome": {"overpass": {"tessere": _tess(False)}}}}
    (tmp_path / "pipeline_manifest.json").write_text(json.dumps({"altra": 1}), encoding="utf-8")
    OG.aggiungi_al_manifest(tmp_path, z)
    m = json.loads((tmp_path / "pipeline_manifest.json").read_text(encoding="utf-8"))
    assert m["altra"] == 1 and m["osm_tessere"]["parziale"] is True and m["osm_tessere"]["funzioni_sensibili"]["tessere_mancanti"][0]["idx"] == [370, 112]
    assert m["osm_tessere"]["ospedali_per_nome"]["parziale"] is False and m["osm_tessere"]["tetto_tessere"] == OG.CONFIG["max_tessere"]


def test_report_dichiara_tessere_e_mancanti():
    righe = RS.osm_tessere_lines(_tess(), "Strutture sensibili")
    testo = " ".join(righe)
    assert "1223.0 km2" in testo and "12 tessere su 12" in testo and "PARZIALE" in testo and "Overpass 504" in testo and "non prova l'assenza" in testo
    assert RS.osm_tessere_lines(None) == [] and RS.osm_tessere_lines({"suddivisa": False}) == []
    assert not any("PARZIALE" in r for r in RS.osm_tessere_lines(_tess(False)))


# ---------------------------------------------------------------- valori letti al momento della chiamata (nessun valore congelato in apply)
@pytest.fixture
def ripristina_config():
    import edh_cache as K
    import edh_cache_servizi as CS
    vecchi = (dict(OG.CONFIG), K.PARALLELO_DOWNLOAD, dict(CS.SCADENZE_GIORNI))
    yield
    OG.CONFIG.clear()
    OG.CONFIG.update(vecchi[0])
    K.PARALLELO_DOWNLOAD = vecchi[1]
    CS.SCADENZE_GIORNI.clear()
    CS.SCADENZE_GIORNI.update(vecchi[2])


def test_limite_e_tetto_cambiati_dopo_la_creazione_valgono_alla_chiamata_successiva(ripristina_config):
    """Caso dell'utente: OSM_MAX_AREA_KM2 alzato dopo la cella 2 restava al valore vecchio. Ora basta configura() (che la cella Avanzate 2 chiama)."""
    calls = []
    g = OG.make_guarded(_orig(calls, _mondo()), sleep=lambda s: None)          # nessun valore fisso: usa CONFIG
    z = _zones((12.0, 41.5, 12.4, 41.8))
    OG.configura(max_area_km2=250, max_tessere=40)
    n250 = len(calls) if g(z, margin_km=0.5) is not None else 0
    n250 = len(calls)
    assert n250 > 1
    calls.clear()
    OG.configura(max_area_km2=5000)
    g(z, margin_km=0.5)
    assert len(calls) == 1                       # ora il rettangolo sta in una richiesta
    calls.clear()
    OG.configura(max_area_km2=250, max_tessere=2)
    with pytest.warns(UserWarning, match="OSM_MAX_TESSERE"):
        g(z, margin_km=0.5)
    assert len(calls) == 2


def test_la_cella_avanzate_2_porta_i_valori_nei_moduli_senza_rieseguire_la_cella_2(ripristina_config):
    import edh_cache as K
    import edh_cache_servizi as CS
    import edh_config as CFG
    ns = {n: v for n, v, *_ in CFG.SEZIONI["2"]["parametri"]}
    ns.update(OSM_MAX_AREA_KM2=1500, OSM_MAX_TESSERE=7, PARALLELO_DOWNLOAD=2, SCADENZE_SERVIZI_GIORNI={"overpass": 3})
    CFG.applica(ns, "2", mostra=False)
    assert OG.CONFIG["max_area_km2"] == 1500.0 and OG.CONFIG["max_tessere"] == 7 and K.PARALLELO_DOWNLOAD == 2 and CS.scadenza("overpass") == 3.0
    CS.SCADENZE_GIORNI["servizio_di_un_altro_modulo"] = 5.0         # aggiunta da un altro modulo: non si tocca
    ns["SCADENZE_SERVIZI_GIORNI"] = None            # scadenze tolte: tornano le predefinite
    CFG.applica(ns, "2", mostra=False)
    assert CS.scadenza("overpass") == 30.0 and CS.SCADENZE_GIORNI["servizio_di_un_altro_modulo"] == 5.0
    ns["OSM_MAX_TESSERE"] = 0
    with pytest.raises(ValueError, match="OSM_MAX_TESSERE"):
        CFG.applica(ns, "2", mostra=False)


def test_apply_non_congela_i_limiti(ripristina_config):
    import edh_open_data as O
    orig = O.osm_fetch
    try:
        OG.apply(cache_dir=None, max_area_km2=1500, max_tessere=9)
        assert OG.CONFIG["max_area_km2"] == 1500.0 and OG.CONFIG["max_tessere"] == 9
        OG.configura(max_area_km2=800)
        assert OG.CONFIG["max_area_km2"] == 800.0
    finally:
        OG.restore()
        O.osm_fetch = orig
