# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Test della cache dei servizi esterni: scadenza, RISCARICA, file corrotto, registro senza segreti; cablaggio in Overture, ISTAT e osm_guard."""
import json
import os
import time

import pandas as pd
import pytest

import edh_cache_servizi as CS


@pytest.fixture(autouse=True)
def _pulito():
    prima = (CS.RISCARICA, CS.CACHE_DIR, dict(CS.SCADENZE_GIORNI))
    CS.reset_stats()
    yield
    CS.RISCARICA, CS.CACHE_DIR = prima[0], prima[1]
    CS.SCADENZE_GIORNI.clear()
    CS.SCADENZE_GIORNI.update(prima[2])


def _conta():
    n = {"n": 0}

    def scarica():
        n["n"] += 1
        return {"valore": n["n"]}
    return n, scarica


def test_stessa_richiesta_due_volte_una_sola_chiamata(tmp_path):
    n, f = _conta()
    a = CS.ottieni_json("pun", "abc", f, cache_dir=tmp_path, stampa=False)
    b = CS.ottieni_json("pun", "abc", f, cache_dir=tmp_path, stampa=False)
    assert n["n"] == 1 and a == b == {"valore": 1}
    assert CS.STATS["hit"] == 1 and CS.STATS["miss"] == 1


def test_richieste_diverse_non_si_mescolano(tmp_path):
    n, f = _conta()
    CS.ottieni_json("pun", "a", f, cache_dir=tmp_path, stampa=False)
    CS.ottieni_json("pun", "b", f, cache_dir=tmp_path, stampa=False)
    CS.ottieni_json("nap", "a", f, cache_dir=tmp_path, stampa=False)
    assert n["n"] == 3


def test_scadenza_configurabile(tmp_path):
    n, f = _conta()
    CS.configura(scadenze={"pun": 10})
    CS.ottieni_json("pun", "a", f, cache_dir=tmp_path, stampa=False)
    p = next((tmp_path / "servizi" / "pun").glob("pun_a.json"))
    vecchio = time.time() - 11 * 86400
    os.utime(p, (vecchio, vecchio))
    CS.ottieni_json("pun", "a", f, cache_dir=tmp_path, stampa=False)
    assert n["n"] == 2 and CS.STATS["scaduti"] == 1
    CS.configura(scadenze={"pun": None})                       # None = non scade
    os.utime(p, (vecchio, vecchio))
    CS.ottieni_json("pun", "a", f, cache_dir=tmp_path, stampa=False)
    assert n["n"] == 2


def test_riscarica_forza_e_di_default_falso(tmp_path):
    assert CS.RISCARICA is False
    n, f = _conta()
    CS.ottieni_json("istat", "a", f, cache_dir=tmp_path, stampa=False)
    CS.configura(riscarica=True)
    r = CS.ottieni_json("istat", "a", f, cache_dir=tmp_path, stampa=False)
    assert n["n"] == 2 and r == {"valore": 2}
    CS.configura(riscarica=False)
    CS.ottieni_json("istat", "a", f, cache_dir=tmp_path, stampa=False)
    assert n["n"] == 2


def test_file_corrotto_in_quarantena_e_riscaricato_solo_quello(tmp_path):
    n, f = _conta()
    CS.ottieni_json("nap", "a", f, cache_dir=tmp_path, stampa=False)
    CS.ottieni_json("nap", "b", f, cache_dir=tmp_path, stampa=False)
    (tmp_path / "servizi" / "nap" / "nap_a.json").write_text("{rotto")
    CS.ottieni_json("nap", "a", f, cache_dir=tmp_path, stampa=False)
    CS.ottieni_json("nap", "b", f, cache_dir=tmp_path, stampa=False)
    assert n["n"] == 3 and CS.STATS["quarantena"] == 1
    assert len(list((tmp_path / "servizi" / "nap" / "_quarantena").glob("nap_a.json.*"))) == 1


def test_senza_cartella_chiama_sempre():
    CS.configura()
    n, f = _conta()
    CS.CACHE_DIR = None
    CS.ottieni_json("pun", "a", f, stampa=False)
    CS.ottieni_json("pun", "a", f, stampa=False)
    assert n["n"] == 2


def test_cartella_predefinita_con_configura(tmp_path):
    CS.configura(cache_dir=tmp_path)
    n, f = _conta()
    CS.ottieni_json("gtfs", "x", f, stampa=False)
    CS.ottieni_json("gtfs", "x", f, stampa=False)
    assert n["n"] == 1


def test_registro_senza_query_e_riepilogo(tmp_path):
    n, f = _conta()
    CS.ottieni_json("pun", "a", f, cache_dir=tmp_path, url="https://api.example.org/dati?token=SEGRETO&x=1", stampa=False)
    reg = json.loads((tmp_path / "servizi" / "pun" / "registro_servizi.json").read_text())
    assert "SEGRETO" not in json.dumps(reg) and reg["pun_a.json"]["url"] == "https://api.example.org/dati"
    r = CS.riepilogo(tmp_path)
    assert r["pun"]["file"] == 1 and r["pun"]["scadenza_giorni"] == 30


def test_dataframe_con_colonne_lista_e_ritorno_identico(tmp_path):
    df = pd.DataFrame({"id": ["a", "b"], "lat": [1.0, 2.0], "gerarchia": [["x", "y"], ["z"]]})
    n = {"n": 0}

    def f():
        n["n"] += 1
        return df
    a = CS.ottieni_dataframe("overture", "k", f, cache_dir=tmp_path, stampa=False)
    b = CS.ottieni_dataframe("overture", "k", f, cache_dir=tmp_path, stampa=False)
    assert n["n"] == 1 and list(b["id"]) == ["a", "b"] and list(b["gerarchia"][0]) == ["x", "y"]


def test_ottieni_file_scrive_atomico_e_non_lascia_temporanei(tmp_path):
    chiamate = []

    def scarica(p):
        chiamate.append(1)
        p.write_bytes(b"contenuto")
    p1 = CS.ottieni_file("ispra", "d.csv", scarica, cache_dir=tmp_path, stampa=False)
    p2 = CS.ottieni_file("ispra", "d.csv", scarica, cache_dir=tmp_path, stampa=False)
    assert p1 == p2 and len(chiamate) == 1 and p1.read_bytes() == b"contenuto"
    assert not [x for x in (tmp_path / "servizi" / "ispra").iterdir() if x.suffix in (".part", ".tmp")]


def test_ottieni_file_fallimento_non_lascia_file(tmp_path):
    def scarica(p):
        p.write_bytes(b"x")
        raise OSError("rete")
    with pytest.raises(OSError):
        CS.ottieni_file("ispra", "d.csv", scarica, cache_dir=tmp_path, stampa=False)
    assert not (tmp_path / "servizi" / "ispra" / "d.csv").exists()
    assert not [x for x in (tmp_path / "servizi" / "ispra").iterdir() if x.suffix == ".part"]


# ------------------------------------------------------------------ cablaggio
def test_overture_stessa_query_una_sola_lettura_s3(tmp_path):
    import geopandas as gpd
    import shapely.geometry as sg

    import edh_overture as O
    zones = gpd.GeoDataFrame(geometry=[sg.box(12.4, 41.8, 12.5, 41.9)], crs=4326)
    chiamate = []

    def lettore(sql):
        chiamate.append(sql)
        return pd.DataFrame({"id": ["a"], "nome": ["Ospedale Test"], "basic_category": ["hospital"], "cat_primaria": ["hospital"],
                             "gerarchia": [["health_and_medical", "hospital"]], "confidence": [0.9], "operating_status": ["open"], "dataset": ["x"],
                             "lon": [12.45], "lat": [41.85]})
    a = O.fetch_places(zones, reader=lettore, cache_dir=tmp_path)
    b = O.fetch_places(zones, reader=lettore, cache_dir=tmp_path)
    assert len(chiamate) == 1
    assert a[1]["stato"] == b[1]["stato"]
    assert len(a[0]) == len(b[0]) and list(a[0]["nome"]) == list(b[0]["nome"])
    O.fetch_places(zones, reader=lettore, cache_dir=tmp_path, riscarica=True)
    assert len(chiamate) == 2


def test_istat_download_da_cache_e_riscarica(tmp_path, monkeypatch):
    import edh_istat as I
    n = {"n": 0}

    class R:
        def iter_content(self, chunk_size):
            yield b"zipdata"

    def finto(url, session=None, **k):
        n["n"] += 1
        return R()
    monkeypatch.setattr(I, "_get", finto)
    d = tmp_path / "R12.zip"
    I._download("http://x/R12.zip", d)
    I._download("http://x/R12.zip", d)
    assert n["n"] == 1
    CS.configura(riscarica=True)
    I._download("http://x/R12.zip", d)
    assert n["n"] == 2
    # servizio spento con riscarica forzata: si usa il file vecchio con avviso, non si perde il dato

    def giu(url, session=None, **k):
        raise OSError("giu")
    monkeypatch.setattr(I, "_get", giu)
    with pytest.warns(UserWarning):
        assert I._download("http://x/R12.zip", d) == d


def test_osm_guard_riscarica_ignora_la_cache(tmp_path):
    import geopandas as gpd
    import shapely.geometry as sg

    import edh_osm_guard as G
    zones = gpd.GeoDataFrame(geometry=[sg.box(12.40, 41.80, 12.41, 41.81)], crs=4326)
    n = {"n": 0}

    def orig(z, categories=None, margin_km=None, **kw):
        n["n"] += 1
        return gpd.GeoDataFrame({"categoria": ["x"], "osm_id": ["node/1"], "nome": ["N"], "geometry": [sg.Point(12.405, 41.805)]}, crs=4326)
    g = G.make_guarded(orig, cache_dir=str(tmp_path), default_categories=lambda: {"a": 1})
    g(zones)
    g(zones)
    assert n["n"] == 1
    CS.configura(riscarica=True)
    g(zones)
    assert n["n"] == 2
