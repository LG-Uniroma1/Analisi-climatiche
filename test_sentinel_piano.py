# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Test del piano di PU e dei passi Sentinel (edh_sentinel_piano), del tetto su max(stima, lette) con fattore adattivo, dell'elenco delle richieste e della voce del manifest.
Solo risposte simulate: nessuna chiamata a Copernicus Data Space (credenziali assenti in sandbox). Che le PU reali coincidano con le stime non e provato qui."""
import json
from datetime import date

import geopandas as gpd
import pytest
from shapely.geometry import box

import edh_sentinel as S
import edh_sentinel_piano as SP
import edh_sentinel_raster as SR

OGGI = date(2025, 1, 10)
ANNI = [2022, 2023, 2024]


class _R:
    def __init__(self, payload, headers=None):
        self.status_code, self._p, self.headers, self.text = 200, payload, headers or {}, ""

    def json(self):
        return self._p


def _giorno(data, media, uscita):
    return {"interval": {"from": f"{data}T00:00:00Z", "to": f"{data}T23:59:59Z"},
            "outputs": {uscita: {"bands": {"B0": {"stats": {"min": 0, "max": 1, "mean": media, "stDev": 0.1, "sampleCount": 100, "noDataCount": 10}}}}}}


class _Sess:
    def __init__(self, pu_header=None):
        self.calls, self.pu_header = [], pu_header

    def post(self, url, **kw):
        self.calls.append((url, kw))
        if url == S.TOKEN_URL:
            return _R({"access_token": "TOKEN-SEGRETO-1"})
        t = kw["json"]["input"]["data"][0]["type"]
        if t == S.TIPO_S2:
            d = [_giorno("2024-06-10", 0.4, "ndvi"), _giorno("2024-07-05", 0.5, "ndvi"), _giorno("2024-08-01", 0.6, "ndvi")]
        elif t == S.TIPO_LANDSAT:
            d = [_giorno("2024-07-12", 310.0, "lst")]
        else:
            d = [_giorno("2024-07-12", 292.0, "lst"), _giorno("2024-07-13", 293.0, "lst")]
        h = {} if self.pu_header is None else {"x-processingunits-spent": str(self.pu_header(kw["json"]))}
        return _R({"data": d}, h)

    def stat(self):
        return [c for c in self.calls if c[0] == S.STATISTICAL_URL]


def _piccola():
    return gpd.GeoDataFrame({"zone_id": ["A", "B"]}, geometry=[box(12.40, 41.80, 12.405, 41.805), box(12.405, 41.80, 12.41, 41.805)], crs=4326)


def _grande():
    """Una zona di circa 16,6 x 22,2 km: l'NDVI a 10 m costa circa 560 PU all'anno."""
    return gpd.GeoDataFrame({"zone_id": ["G"]}, geometry=[box(12.0, 41.5, 12.2, 41.7)], crs=4326)


def _cli(tmp_path, pu_max=1000.0, sess=None):
    sess = sess or _Sess()
    return S.nuovo_cliente(cache_dir=str(tmp_path), pu_max=pu_max, oggi=OGGI, client_id="id-di-prova", client_secret="SEGRETO-DI-PROVA", session=sess), sess


# ---------------------------------------------------------------- bande e quota
def test_lst_giorno_statistica_legge_cinque_bande_come_il_raster():
    assert S.BANDE_INPUT["lst_giorno"] == 5 and SR.BANDE["lst_giorno"] == 5
    for tok in ("B03", "B04", "B05", "B10", "BQA"):
        assert tok in S.evalscript_lst_landsat()
    p5 = S.stima_pu(500, 500, 5, 14, statistica=True)
    p4 = S.stima_pu(500, 500, 4, 14, statistica=True)
    assert p5 == pytest.approx(p4 * 5 / 4)


def test_tetto_su_max_stima_lette_e_fattore_adattivo():
    q = S.Quota(cache_dir=None, pu_max=100.0, oggi=OGGI)
    assert q.fattore() == 1.0 and q.pu_effettive() == 0.0
    q.registra(10.0, 15.0)   # lette piu alte della stima: contano le lette
    q.registra(10.0, 5.0)    # lette piu basse: conta la stima (prudenza)
    q.registra(10.0)         # nessuna lettura: conta la stima
    assert q.pu_effettive() == pytest.approx(35.0)
    assert q.fattore() == pytest.approx(20.0 / 20.0)   # lette 20 su stimate 20 (con lettura): mai sotto 1
    q2 = S.Quota(cache_dir=None, pu_max=100.0, oggi=OGGI)
    q2.registra(10.0, 20.0)
    assert q2.fattore() == pytest.approx(2.0)
    ok, motivo = q2.puo_spendere(40.0)   # 20 gia contate + 40 * 2 = 100 <= 100
    assert ok
    ok, motivo = q2.puo_spendere(41.0)   # 20 + 82 > 100
    assert not ok and "tetto di 100 PU" in motivo and "fattore 2.00" in motivo
    ok, _m = q2.puo_spendere(30.0, riserva=30.0)   # 20 + 60 + 30 > 100
    assert not ok
    r = q2.riepilogo()
    assert r["fattore_pu"] == 2.0 and r["pu_conteggiate_tetto"] == 20.0 and r["pu_lette_esecuzione"] == 20.0


def test_le_risposte_non_riuscite_non_contano_pu_nel_tetto():
    q = S.Quota(cache_dir=None, pu_max=100.0, oggi=OGGI)
    q.registra(0.0)
    assert q.run["richieste"] == 1 and q.pu_effettive() == 0.0 and q.fattore() == 1.0


# ---------------------------------------------------------------- passi
def test_area_che_sta_nel_budget_resta_a_10_m(tmp_path):
    cli, _s = _cli(tmp_path)
    p = SP.pianifica(_piccola(), anni=ANNI, cliente=cli, cache_dir=str(tmp_path), oggi=OGGI)
    assert p["passi_serie"] == {"ndvi": 10.0, "lst_giorno": 30.0, "lst_notte": 100.0}
    assert all(v["esito"] == "nel_budget" and v["passo_m"] == v["passo_base_m"] and not v["motivo"] for v in p["voci"])
    assert S.avvisi_passo(p) == []


def test_area_grande_il_passo_cresce_al_minimo_necessario(tmp_path):
    z = _grande()
    cli, _s = _cli(tmp_path, pu_max=1000.0)
    epsg, geoms = S._geometrie_utm(z)
    c = {s: 3 * S._pu_richiesta("ndvi", geoms[0][1], s) for s in S.PASSI_NDVI_M}
    assert c[10.0] > 1000.0 > c[20.0]      # premessa dell'area di prova
    p = SP.pianifica(z, anni=ANNI, cliente=cli, cache_dir=str(tmp_path), oggi=OGGI)
    assert p["passi_serie"]["ndvi"] == 20.0 and p["passi_serie"]["lst_giorno"] == 30.0 and p["passi_serie"]["lst_notte"] == 100.0
    v = [x for x in p["voci"] if x["indicatore"] == "ndvi"][0]
    assert v["esito"] == "nel_budget" and "20 m invece di 10 m" in v["motivo"] and v["motivo"] in S.avvisi_passo(p)
    # tetto piu basso: 30 m
    cli2, _s2 = _cli(tmp_path / "b", pu_max=300.0)
    p2 = SP.pianifica(z, anni=ANNI, cliente=cli2, cache_dir=str(tmp_path / "b"), oggi=OGGI)
    assert c[20.0] > 300.0 - sum(p2["pu_serie"][i] for i in ("lst_giorno", "lst_notte")) and p2["passi_serie"]["ndvi"] == 30.0
    # nemmeno 30 m: pianificato a 30 m e dichiarato oltre il budget
    cli3, _s3 = _cli(tmp_path / "c", pu_max=50.0)
    p3 = SP.pianifica(z, anni=ANNI, cliente=cli3, cache_dir=str(tmp_path / "c"), oggi=OGGI)
    v3 = [x for x in p3["voci"] if x["indicatore"] == "ndvi"][0]
    assert p3["passi_serie"]["ndvi"] == 30.0 and v3["esito"] == "oltre_budget" and "saltate e dichiarate" in v3["motivo"]


def test_priorita_prima_lst_e_albedo_poi_ndvi(tmp_path):
    cli, _s = _cli(tmp_path, pu_max=700.0)
    p = SP.pianifica(_grande(), anni=ANNI, cliente=cli, cache_dir=str(tmp_path), oggi=OGGI, raster_indicatori=["lst_giorno", "lst_notte"], con_albedo=True, margine_m=200.0)
    ordine = [(v["tipo"], v["indicatore"]) for v in p["voci"]]
    assert ordine == [("serie", "lst_notte"), ("serie", "lst_giorno"), ("raster", "lst_notte"), ("raster", "lst_giorno"), ("raster", "ndvi"), ("serie", "ndvi")]
    assert [v["priorita"] for v in p["voci"]] == [1, 2, 3, 4, 5, 6]
    alb = [v for v in p["voci"] if v["tipo"] == "raster" and v["indicatore"] == "ndvi"][0]
    assert alb.get("albedo") is True and p["passi_raster"]["ndvi"] == alb["passo_richiesto_m"]
    assert alb["passo_richiesto_m"] >= 20.0      # a 10 m l'albedo (7 bande) da sola supera il tetto
    assert p["riserva_raster_pu"] == pytest.approx(409.5, abs=1.0)      # LST e albedo (raster) riservati prima dell'NDVI per zona
    assert p["passi_serie"]["ndvi"] == 30.0 and p["passi_raster"]["ndvi"] == 20.0     # all'NDVI per zona restano solo le PU avanzate: il passo cresce di piu
    assert S.riepilogo_passi(p)[4].startswith("Albedo Sentinel-2")
    tot = sum(v["pu_con_fattore"] for v in p["voci"] if v["esito"] == "nel_budget")
    assert tot <= 700.0 + 1e-6


def test_cache_azzera_il_costo_e_il_passo_in_cache_basta(tmp_path):
    z = _grande()
    cli, sess = _cli(tmp_path)
    p = SP.pianifica(z, anni=ANNI, cliente=cli, cache_dir=str(tmp_path), oggi=OGGI, indicatori=["ndvi"])
    ris = S.esegui(z, anni=ANNI, indicatori=["ndvi"], cache_dir=str(tmp_path), cliente=cli, oggi=OGGI, stampa=False, piano=p)
    assert len(sess.stat()) == 3 and ris["meta"]["passi_m"]["ndvi"] == 20.0
    cli2, sess2 = _cli(tmp_path)
    p2 = SP.pianifica(z, anni=ANNI, cliente=cli2, cache_dir=str(tmp_path), oggi=OGGI, indicatori=["ndvi"])
    v = p2["voci"][0]
    assert p2["passi_serie"]["ndvi"] == 20.0 and v["pu_stimate"] == 0.0 and v["richieste_cache"] == 3 and v["richieste_rete"] == 0
    r2 = S.esegui(z, anni=ANNI, indicatori=["ndvi"], cache_dir=str(tmp_path), cliente=cli2, oggi=OGGI, stampa=False, piano=p2)
    assert r2["meta"]["richieste_da_cache"] == 3 and sess2.stat() == []


# ---------------------------------------------------------------- esegui con il piano, elenco delle richieste, manifest
def test_esegui_usa_il_passo_del_piano_e_riporta_le_richieste(tmp_path):
    z = _grande()
    sess = _Sess(pu_header=lambda p: 12.5)
    cli, _s = _cli(tmp_path, sess=sess)
    ris = S.esegui(z, anni=ANNI, indicatori=["ndvi", "lst_giorno", "lst_notte"], cache_dir=str(tmp_path), cliente=cli, oggi=OGGI, stampa=False)
    m = ris["meta"]
    nd = [c for c in sess.stat() if c[1]["json"]["input"]["data"][0]["type"] == S.TIPO_S2]
    assert len(nd) == 3 and all(c[1]["json"]["aggregation"]["resx"] == 20.0 for c in nd)
    lg = [c for c in sess.stat() if c[1]["json"]["input"]["data"][0]["type"] == S.TIPO_LANDSAT]
    assert all(c[1]["json"]["aggregation"]["resx"] == 30.0 for c in lg)
    assert m["passi_m"] == {"ndvi": 20.0, "lst_giorno": 30.0, "lst_notte": 100.0} and m["parametri"]["risoluzione_m"]["ndvi"] == 20.0 and m["parametri"]["risoluzione_base_m"]["ndvi"] == 10.0
    assert any("20 m invece di 10 m" in a for a in m["avvisi"])
    r = m["richieste"]
    assert len(r) == 9 and {v["stato"] for v in r} == {"rete"}
    for v in r:
        assert set(v) >= {"tipo", "indicatore", "zona", "anno", "passo_m", "pu_stimate", "pu_lette", "stato", "motivo"} and v["zona"] == "G" and v["pu_lette"] == 12.5 and v["pu_stimate"] > 0
    assert m["conteggi"]["serie:ndvi"] == {"richieste": 3, "ottenute": 3, "da_rete": 3, "da_cache": 0, "saltate": 0, "non_riuscite": 0, "vuote": 0}
    assert m["quota"]["pu_lette_esecuzione"] == pytest.approx(9 * 12.5)
    assert "TOKEN" not in json.dumps(m, default=str) and "SEGRETO" not in json.dumps(m, default=str)


def test_esegui_tetto_con_fattore_adattivo_salta_le_successive_e_le_dichiara(tmp_path):
    z = _piccola()
    # ogni richiesta costa 10 volte la stima: dopo la prima il fattore e 10 e le successive non entrano piu nel tetto
    sess = _Sess(pu_header=lambda p: 50.0)
    cli, _s = _cli(tmp_path, pu_max=120.0, sess=sess)
    ris = S.esegui(z, anni=ANNI, indicatori=["lst_notte"], cache_dir=str(tmp_path), cliente=cli, oggi=OGGI, stampa=False)
    r = ris["meta"]["richieste"]
    ott = [v for v in r if v["stato"] == "rete"]
    sal = [v for v in r if v["stato"] == "saltata"]
    assert len(ott) == 2 and len(sal) == 4 and all("tetto di 120 PU" in v["motivo"] and v["pu_lette"] is None and v["pu_stimate"] > 0 for v in sal)
    assert ris["meta"]["stato"] == "parziale" and ris["meta"]["conteggi"]["serie:lst_notte"]["saltate"] == 4 and ris["meta"]["conteggi"]["serie:lst_notte"]["ottenute"] == 2
    assert cli.quota.pu_effettive() == pytest.approx(100.0)


def test_cache_per_passo_un_passo_diverso_e_un_altra_richiesta(tmp_path):
    z = _grande()
    epsg, geoms = S._geometrie_utm(z)
    assert S.chiave_serie("ndvi", epsg, geoms[0][1], 2024, risoluzione=10.0) == S.chiave_serie("ndvi", epsg, geoms[0][1], 2024)   # il passo base non cambia la chiave storica
    assert S.chiave_serie("ndvi", epsg, geoms[0][1], 2024, risoluzione=20.0) != S.chiave_serie("ndvi", epsg, geoms[0][1], 2024)
    cli, sess = _cli(tmp_path)
    g, da_cache = S.serie_zona(cli, "ndvi", "G", geoms[0][1], epsg, 2024, cache_dir=str(tmp_path), oggi=OGGI, risoluzione=20.0)
    assert not da_cache and S.serie_in_cache("ndvi", epsg, geoms[0][1], 2024, str(tmp_path), None, oggi=OGGI, risoluzione=20.0)
    assert not S.serie_in_cache("ndvi", epsg, geoms[0][1], 2024, str(tmp_path), None, oggi=OGGI, risoluzione=10.0)


def test_manifest_distingue_richiesti_e_ottenuti(tmp_path):
    z = _grande()
    cli, _s = _cli(tmp_path, pu_max=1000.0)
    ris = S.esegui(z, anni=ANNI, indicatori=["ndvi"], cache_dir=str(tmp_path), cliente=cli, oggi=OGGI, stampa=False)
    S.aggiorna_meta(ris["meta"], cli)
    out = tmp_path / "out"
    out.mkdir()
    (out / "pipeline_manifest.json").write_text(json.dumps({"altro": 1}), encoding="utf-8")
    p = S.aggiungi_al_manifest(str(out), ris["meta"])
    d = json.loads((out / "pipeline_manifest.json").read_text(encoding="utf-8"))
    assert p is not None and d["altro"] == 1
    s = d["sentinel"]
    assert s["passi_serie_m"]["ndvi"] == 20.0 and s["richiesti_e_ottenuti"]["serie:ndvi"]["richieste"] == 3 and s["richiesti_e_ottenuti"]["serie:ndvi"]["ottenute"] == 3
    assert len(s["richieste"]) == 3 and s["pu"]["tetto"] == 1000.0 and s["pu"]["conteggiate_nel_tetto"] > 0 and s["piano"]["voci"]
    assert S.aggiungi_al_manifest(str(out), None) is None
    assert "SEGRETO" not in json.dumps(d)


def test_riepilogo_passi_testo(tmp_path):
    cli, _s = _cli(tmp_path)
    p = SP.pianifica(_grande(), anni=ANNI, cliente=cli, cache_dir=str(tmp_path), oggi=OGGI)
    righe = S.riepilogo_passi(p)
    assert len(righe) == 3 and any("passo 20 m (base 10 m)" in r for r in righe) and any("passo 30 m" in r for r in righe)
