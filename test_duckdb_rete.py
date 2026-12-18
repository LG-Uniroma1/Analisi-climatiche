# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Test della protezione delle letture DuckDB su rete (edh_duckdb_rete) e del suo uso in Overture e GBA LoD1: lettori e connessioni finti che si bloccano,
sollevano errori di rete o errori di query; nessuna rete reale. Un test usa DuckDB vero in memoria per provare che con.interrupt() ferma una query lunga."""
import datetime as dt
import json
import sys
import threading
import time
import types

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import box

import edh_config as CFG
import edh_duckdb_rete as DR
import edh_overture as OV
import edh_report_sections as RS
import edh_sensibili as SS

OGGI = dt.date(2026, 11, 29)
LON, LAT = 12.49, 41.89


class IOException(Exception):       # stesso nome della classe di DuckDB: la classificazione guarda il nome, non serve duckdb
    pass


class ParserException(Exception):
    pass


class FinaCon:
    """Connessione finta: execute(sql) restituisce un oggetto con .df(); il comportamento e deciso da `piano` (una funzione chiamata a ogni execute)."""
    aperte = []

    def __init__(self, piano):
        self.piano, self.interrotta, self.chiusa, self.fermo = piano, threading.Event(), False, threading.Event()
        FinaCon.aperte.append(self)

    def execute(self, sql):
        self.piano(self)
        return types.SimpleNamespace(df=lambda: pd.DataFrame({"a": [1]}))

    def interrupt(self):
        self.interrotta.set()

    def close(self):
        self.chiusa = True


@pytest.fixture(autouse=True)
def _pulito():
    FinaCon.aperte = []
    yield
    for c in FinaCon.aperte:
        c.fermo.set()


def _usa(*piani):
    """Fabbrica di connessioni: la k-esima connessione usa il k-esimo piano (l'ultimo vale per le successive)."""
    n = [0]

    def f(t):
        p = piani[min(n[0], len(piani) - 1)]
        n[0] += 1
        return FinaCon(p)
    return f


def _ok(con):
    return None


def _rete(con):
    raise ConnectionError("Could not establish connection")


def _blocca_interrompibile(con):
    con.interrotta.wait(5)
    raise type("InterruptException", (Exception,), {})("INTERRUPT Error: Interrupted!")


def _blocca_per_sempre(con):
    con.fermo.wait(30)


# ------------------------------------------------------------------ classificazione
@pytest.mark.parametrize("ex,tipo", [
    (ConnectionError("x"), "rete"), (TimeoutError("x"), "rete"), (DR.TimeoutRete("x"), "rete"), (IOException("IO Error: Could not establish connection to server"), "rete"),
    (IOException("HTTP Error: HTTP GET error on 'https://x' (HTTP 503)"), "rete"), (IOException("IO Error: Connection reset by peer"), "rete"),
    (IOException("IO Error: No files found that match the pattern 's3://overturemaps-us-west-2/release/2020-01-01.0/theme=places/type=place/*'"), "query"),
    (IOException("HTTP GET error (HTTP 404)"), "query"), (IOException("HTTP error: Forbidden (HTTP 403)"), "query"),
    (ParserException("syntax error"), "query"), (ValueError("x"), "query"), (KeyError("x"), "query"), (FileNotFoundError("x"), "query"),
    (type("InterruptException", (Exception,), {})("Interrupted"), "rete"),
])
def test_classifica(ex, tipo):
    assert DR.classifica(ex)[0] == tipo


# ------------------------------------------------------------------ impostazioni httpfs (nomi e unita)
def test_impostazioni_http_in_secondi_con_nomi_di_duckdb():
    s = DR.impostazioni_http(120)
    assert set(s) == {"http_timeout", "http_retries", "http_retry_wait_ms", "http_retry_backoff"}
    assert s["http_timeout"] == 40 and s["http_timeout"] < 600          # SECONDI: prima GBA dava 120000
    assert DR.impostazioni_http(3600)["http_timeout"] == 60 and DR.impostazioni_http(5)["http_timeout"] == 5


def test_connetti_imposta_httpfs_e_regione(monkeypatch):
    sql = []

    class C:
        def execute(self, q):
            sql.append(q)
    finto = types.ModuleType("duckdb")
    finto.connect = lambda: C()
    monkeypatch.setitem(sys.modules, "duckdb", finto)
    DR.connetti(180, regione="us-west-2")
    assert sql[:2] == ["INSTALL httpfs", "LOAD httpfs"]
    assert "SET http_timeout=60" in sql and "SET http_retries=3" in sql and "SET http_retry_wait_ms=1000" in sql and "SET http_retry_backoff=2.0" in sql
    assert "SET s3_region='us-west-2'" in sql


# ------------------------------------------------------------------ watchdog
def test_watchdog_interrompe_chiude_e_solleva_timeout():
    t0 = time.monotonic()
    with pytest.raises(DR.ErroreRete, match="timeout di 0.3 s"):
        DR.esegui_sql("select 1", timeout_s=0.3, tentativi=1, connessione=_usa(_blocca_interrompibile), grazia_s=3, stampa=False)
    assert time.monotonic() - t0 < 3
    c = FinaCon.aperte[0]
    assert c.interrotta.is_set() and c.chiusa


def test_watchdog_abbandona_la_lettura_che_non_risponde_all_interruzione():
    t0 = time.monotonic()
    with pytest.raises(DR.ErroreRete):
        DR.esegui_sql("select 1", timeout_s=0.2, tentativi=1, connessione=_usa(_blocca_per_sempre), grazia_s=0.2, stampa=False)
    assert time.monotonic() - t0 < 3                      # il chiamante riprende, anche se il thread resta bloccato
    c = FinaCon.aperte[0]
    assert c.interrotta.is_set()
    for _ in range(50):
        if c.chiusa:
            break
        time.sleep(0.02)
    assert c.chiusa                                       # chiusura in un altro thread, senza attendere


def test_interrupt_reale_di_duckdb_ferma_una_query_lunga():
    duckdb = pytest.importorskip("duckdb")
    t0 = time.monotonic()
    with pytest.raises(DR.ErroreRete, match="timeout"):
        DR.esegui_sql("select count(*) from range(1000000000000) t(a), range(1000000) u(b)", timeout_s=0.5, tentativi=1, grazia_s=20,
                      connessione=lambda t: duckdb.connect(), stampa=False)
    assert time.monotonic() - t0 < 15
    df = DR.esegui_sql("select 41 + 1 as x", connessione=lambda t: duckdb.connect(), stampa=False)
    assert int(df["x"][0]) == 42


# ------------------------------------------------------------------ nuovi tentativi
def test_riprova_errori_di_rete_con_attese_crescenti_e_connessione_nuova(capsys):
    attese = []
    df = DR.esegui_sql("select 1", timeout_s=180, tentativi=3, attesa_s=(10, 30, 60), sleep=attese.append, connessione=_usa(_rete, _rete, _ok))
    assert len(df) == 1 and attese == [10, 30]
    assert len(FinaCon.aperte) == 3 and len({id(c) for c in FinaCon.aperte}) == 3 and all(c.chiusa for c in FinaCon.aperte)     # connessione nuova per tentativo, tutte chiuse
    out = capsys.readouterr().out
    assert "Overture: tentativo 2 di 3 dopo errore di rete" in out and "Overture: tentativo 3 di 3 dopo errore di rete" in out and "attesa 30 s" in out


def test_messaggio_dopo_timeout():
    msg = []
    with pytest.raises(DR.ErroreRete):
        DR.esegui_protetto(lambda ctx: time.sleep(5), timeout_s=0.1, tentativi=2, attesa_s=(0,), grazia_s=0.1, sleep=lambda s: None)
    # lo stesso con la stampa catturata
    import contextlib
    import io
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), pytest.raises(DR.ErroreRete):
        DR.esegui_protetto(lambda ctx: time.sleep(5), timeout_s=0.1, tentativi=2, attesa_s=(7,), grazia_s=0.1, sleep=msg.append)
    assert "Overture: tentativo 2 di 2 dopo timeout di 0.1 s (attesa 7 s)" in buf.getvalue() and msg == [7]


def test_dopo_tutti_i_tentativi_errore_rete_con_gli_esiti():
    attese = []
    reg = {}
    with pytest.raises(DR.ErroreRete, match="3 tentativi falliti") as ei:
        DR.esegui_sql("select 1", tentativi=3, attesa_s=(1, 2), sleep=attese.append, connessione=_usa(_rete), stampa=False, registro=reg)
    assert attese == [1, 2] and len(ei.value.esiti) == 3 and reg["tentativi_fatti"] == 3 and reg["tentativi_max"] == 3
    assert len(FinaCon.aperte) == 3


def test_attese_piu_corte_dei_tentativi_vale_l_ultima():
    attese = []
    with pytest.raises(DR.ErroreRete):
        DR.esegui_sql("select 1", tentativi=4, attesa_s=(1, 2), sleep=attese.append, connessione=_usa(_rete), stampa=False)
    assert attese == [1, 2, 2]


@pytest.mark.parametrize("err", [ParserException("syntax error"), ValueError("colonna assente"),
                                 IOException("IO Error: No files found that match the pattern 's3://x/release/2020-01-01.0/*'"), IOException("HTTP GET error (HTTP 404)")])
def test_errore_di_query_o_release_inesistente_non_si_ripete(err):
    def piano(con):
        raise err
    attese = []
    with pytest.raises(type(err)):
        DR.esegui_sql("select 1", tentativi=3, attesa_s=(5,), sleep=attese.append, connessione=_usa(piano), stampa=False)
    assert attese == [] and len(FinaCon.aperte) == 1 and FinaCon.aperte[0].chiusa


def test_parametri_letti_al_momento_della_chiamata(monkeypatch):
    monkeypatch.setitem(DR.CONFIG, "tentativi", 2)
    monkeypatch.setitem(DR.CONFIG, "attesa_s", (4.0,))
    attese = []
    with pytest.raises(DR.ErroreRete):
        DR.esegui_sql("select 1", sleep=attese.append, connessione=_usa(_rete), stampa=False)
    assert attese == [4.0] and len(FinaCon.aperte) == 2
    DR.configura(timeout_s=77, tentativi=5, attesa_s=[1, 2])
    c = DR.configurazione()
    assert c["timeout_s"] == 77.0 and c["tentativi"] == 5 and c["attesa_s"] == (1.0, 2.0)
    monkeypatch.undo()


def test_config_5b_porta_i_valori_nei_moduli(monkeypatch):
    monkeypatch.setitem(DR.CONFIG, "timeout_s", 180.0)
    monkeypatch.setitem(DR.CONFIG, "tentativi", 3)
    monkeypatch.setitem(DR.CONFIG, "attesa_s", (10.0, 30.0, 60.0))
    monkeypatch.setitem(OV.CONFIG, "max_area_km2", 1500.0)
    ns = {"OVERTURE_TIMEOUT_S": 90, "OVERTURE_TENTATIVI": 2, "OVERTURE_ATTESA_S": (5, 15), "OVERTURE_MAX_AREA_KM2": 800}
    CFG.deriva(ns, "5b")
    assert DR.CONFIG["timeout_s"] == 90.0 and DR.CONFIG["tentativi"] == 2 and DR.CONFIG["attesa_s"] == (5.0, 15.0) and OV.CONFIG["max_area_km2"] == 800.0
    pred = {p[0]: p[1] for p in CFG.SEZIONI["5b"]["parametri"]}
    assert (pred["OVERTURE_TIMEOUT_S"], pred["OVERTURE_TENTATIVI"], pred["OVERTURE_ATTESA_S"]) == (180, 3, (10, 30, 60))


@pytest.mark.parametrize("nome,valore", [("OVERTURE_TIMEOUT_S", 1), ("OVERTURE_TIMEOUT_S", "180"), ("OVERTURE_TENTATIVI", 0), ("OVERTURE_TENTATIVI", 9),
                                         ("OVERTURE_ATTESA_S", []), ("OVERTURE_ATTESA_S", (10, -1)), ("OVERTURE_ATTESA_S", "10"), ("OVERTURE_MAX_AREA_KM2", 10)])
def test_validazione_5b(nome, valore):
    ns = {p[0]: p[1] for p in CFG.SEZIONI["5b"]["parametri"]}
    ns["USER_AGENT"] = "x (a@b.it)"
    ns[nome] = valore
    assert any(nome in e for e in CFG.controlla(ns, "5b"))


# ------------------------------------------------------------------ Overture: stato, ripiego, tessere
def _zones():
    return gpd.GeoDataFrame({"zone_id": ["A"]}, geometry=[box(LON - 0.005, LAT - 0.005, LON + 0.005, LAT + 0.005)], crs=4326)


def _df(id_="1"):
    return pd.DataFrame([dict(id=id_, nome="Scuola Primaria Rossi", basic_category="elementary_school", cat_primaria="elementary_school",
                              gerarchia=["education", "place_of_learning", "school", "elementary_school"], confidence=0.9, operating_status="open", dataset="meta", lon=LON, lat=LAT)])


def test_fetch_reader_che_si_blocca_poi_risponde(capsys, monkeypatch):
    monkeypatch.setitem(DR.CONFIG, "grazia_s", 0.1)
    n = [0]
    sbloccato = threading.Event()

    def reader(sql):
        n[0] += 1
        if n[0] == 1:
            sbloccato.wait(10)           # primo tentativo: bloccato
        return _df()
    try:
        g, st = OV.fetch_places(_zones(), reader=reader, oggi=OGGI, timeout_s=0.3, tentativi=3, attesa_s=(0,), sleep=lambda s: None)
    finally:
        sbloccato.set()
    assert st["stato"] == "ok" and n[0] == 2 and len(g) == 1
    assert st["rete"]["tentativi_totali"] == 2 and st["rete"]["richieste_con_riprova"] == 1 and any("nuovi tentativi" in x for x in st["note"])
    assert "Overture: tentativo 2 di 3 dopo timeout di 0.3 s" in capsys.readouterr().out


def test_fetch_tutti_i_tentativi_falliti_stato_errore_e_ripiego(monkeypatch):
    monkeypatch.setitem(DR.CONFIG, "grazia_s", 0.1)
    sbloccato = threading.Event()

    def reader(sql):
        sbloccato.wait(10)
    try:
        g, st = OV.fetch_places(_zones(), reader=reader, oggi=OGGI, timeout_s=0.2, tentativi=2, attesa_s=(0,), sleep=lambda s: None)
    finally:
        sbloccato.set()
    assert g is None and st["stato"] == "errore" and st["errore_rete"] is True
    assert any("2 tentativi falliti" in x and "timeout di 0.2 s" in x for x in st["note"]) and any("fonti di ripiego" in x for x in st["note"])
    assert st["rete"]["tentativi_totali"] == 2 and st["rete"]["ultimo_errore"] == "timeout di 0.2 s"


def test_fetch_errori_di_rete_poi_ok_e_errore_di_query_senza_ripetizioni():
    n = [0]

    def reader(sql):
        n[0] += 1
        if n[0] < 3:
            raise IOException("IO Error: Could not establish connection to server")
        return _df()
    g, st = OV.fetch_places(_zones(), reader=reader, oggi=OGGI, tentativi=3, sleep=lambda s: None)
    assert st["stato"] == "ok" and n[0] == 3 and st["rete"]["tentativi_totali"] == 3

    for err in (ParserException("syntax error"), IOException("IO Error: No files found that match the pattern 's3://x'")):
        n[0] = 0

        def reader2(sql, err=err):
            n[0] += 1
            raise err
        g, st = OV.fetch_places(_zones(), reader=reader2, oggi=OGGI, tentativi=3, sleep=lambda s: None)
        assert g is None and st["stato"] == "errore" and n[0] == 1 and "errore_rete" not in st and st["rete"]["tentativi_totali"] == 1


def test_fetch_con_il_lettore_duckdb_usa_connessioni_nuove(monkeypatch):
    fab = _usa(_rete, _ok)
    monkeypatch.setattr(DR, "connetti", lambda t, regione=None: fab(t))
    # la connessione finta restituisce sempre il DataFrame di FinaCon (colonna 'a'): basta a provare il percorso senza reader fornito
    df = OV.duckdb_reader("select 1", tentativi=2, attesa_s=(0,), sleep=lambda s: None, stampa=False)
    assert len(df) == 1 and len(FinaCon.aperte) == 2 and all(c.chiusa for c in FinaCon.aperte)


def _zone_grandi():
    return gpd.GeoDataFrame({"zone_id": ["G"]}, geometry=[box(12.0, 41.5, 12.6, 42.1)], crs=4326)


def test_area_piccola_una_sola_richiesta_con_la_stessa_query():
    z = _zones()
    bbox = OV.zones_bbox(z)
    assert OV.tessere_bbox(z, bbox) is None
    n = []
    OV.fetch_places(z, reader=lambda sql: n.append(sql) or _df(), oggi=OGGI)
    assert len(n) == 1 and n[0] == OV.build_query(bbox, OV.RELEASE_DEFAULT)


def test_tessere_griglia_fissa_cache_per_tessera_e_ripresa(tmp_path):
    z = _zone_grandi()
    bbox = OV.zones_bbox(z)
    tess = OV.tessere_bbox(z, bbox)
    assert tess and len(tess) == 16 and all(abs((t[2] - t[0]) - 0.25) < 1e-9 for t in tess)
    chiamate, rotta = [], [True]

    def reader(sql):
        chiamate.append(sql)
        if len(chiamate) in (5, 6) and rotta[0]:          # la quinta tessera non risponde (ne ai 2 tentativi)
            raise ConnectionError("rete assente")
        return _df()
    g, st = OV.fetch_places(z, reader=reader, oggi=OGGI, cache_dir=str(tmp_path), tentativi=2, attesa_s=(0,), sleep=lambda s: None)
    assert st["stato"] == "errore" and st["errore_rete"] and len(chiamate) == 4 + 2
    chiamate.clear()
    rotta[0] = False
    g, st = OV.fetch_places(z, reader=reader, oggi=OGGI, cache_dir=str(tmp_path), tentativi=2, attesa_s=(0,), sleep=lambda s: None)
    assert st["stato"] == "ok" and len(chiamate) == 12            # riparte dalle tessere mancanti: le 4 gia scaricate sono in cache
    assert st["tessere"]["n_tessere"] == 16 and st["tessere"]["da_cache"] == 4 and st["tessere"]["da_rete"] == 12
    assert st["n_righe_bbox"] == 1 and st["tessere"]["duplicati_scartati"] == 15        # la stessa riga in ogni tessera: un solo id


# ------------------------------------------------------------------ pipeline, report e manifest
def test_pipeline_prosegue_con_i_ripieghi_e_dichiara_l_errore(monkeypatch, tmp_path):
    monkeypatch.setattr(SS.SA, "ospedali_ufficiali", lambda istat, **k: (None, {"stato": "errore", "note": []}))

    def rotto(sql):
        raise ConnectionError("rete assente")
    out, stato, osm = SS.funzioni_sensibili(_zones(), "058091", overture_reader=rotto, oggi=OGGI, ospedali_kwargs={})
    ov = stato["overture"]
    assert ov["stato"] == "errore" and ov["errore_rete"] is True and ov["rete"]["tentativi_totali"] == 3
    assert {"scuola", "struttura_anziani", "ospedale"} <= set(osm)          # OpenStreetMap resta il ripiego per tutte le categorie
    assert out is None
    righe = RS.overture_rete_lines(stato)
    assert righe and "NON raggiungibile" in righe[0] and "3 tentativi" in righe[0] and "OpenStreetMap" in righe[0]
    # manifest
    zone = _zones()
    zone.attrs["funzioni_sensibili_stato"] = stato
    p = OV.aggiungi_al_manifest(str(tmp_path), zone)
    m = json.loads(open(p, encoding="utf-8").read())["overture"]
    assert m["stato"] == "errore" and m["errore_rete"] is True and m["rete"]["tentativi_totali"] == 3 and m["note"]


def test_report_dichiara_la_risposta_dopo_nuovi_tentativi():
    n = [0]

    def reader(sql):
        n[0] += 1
        if n[0] == 1:
            raise ConnectionError("rete assente")
        return _df()
    g, st = OV.fetch_places(_zones(), reader=reader, oggi=OGGI, sleep=lambda s: None)
    righe = RS.overture_rete_lines({"overture_scuole": dict(st, categoria="scuola")})
    assert righe and "dopo nuovi tentativi" in righe[0] and "2 tentativi per 1 richieste" in righe[0]
    assert RS.overture_rete_lines({"overture_scuole": {"stato": "ok", "rete": {"richieste_con_riprova": 0}}}) == []


# ------------------------------------------------------------------ GBA LoD1
def test_gba_http_timeout_in_secondi_e_ripresa_dopo_errore_di_rete(monkeypatch, tmp_path):
    import edh_gba_lod1 as L
    sql = []

    class C:
        def execute(self, q):
            sql.append(q)

        def close(self):
            pass
    finto = types.ModuleType("duckdb")
    finto.connect = lambda: C()
    monkeypatch.setitem(sys.modules, "duckdb", finto)
    L._connect(120)
    assert "SET http_timeout=40" in sql and not any("120000" in q for q in sql)

    zone = gpd.GeoDataFrame({"zone_id": ["a"]}, geometry=[box(12.40, 41.80, 12.41, 41.81)], crs=4326)
    aperte, n = [], [0]

    def connect(timeout_s=None):
        c = FinaCon(_ok)
        aperte.append(c)
        return c
    monkeypatch.setattr(L, "_connect", connect)

    def leggi(c, url, bbox):
        n[0] += 1
        if n[0] <= 2:
            raise IOException("IO Error: Connection reset by peer")
        return L._rows_to_gdf([(5.0, bytes(box(12.405, 41.805, 12.406, 41.806).wkb))])
    monkeypatch.setattr(L, "_read_tile", leggi)
    gdf, info = L.fetch_buildings(zone, dest_dir=str(tmp_path), url_templates=["x/{tile}.parquet"])
    assert len(gdf) == 1 and n[0] == 3 and len(aperte) == 3 and all(c.chiusa for c in aperte)         # connessione nuova a ogni tentativo, tutte chiuse
