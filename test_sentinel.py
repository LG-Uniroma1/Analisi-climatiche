# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Test di edh_sentinel: evalscript, formule LST/NDVI, stima e registro delle PU, limitatore di richieste, client (401, 429, 403), lettura delle statistiche,
cache indipendente e ripiego senza credenziali. Solo risposte simulate: nessuna chiamata reale a Copernicus Data Space (credenziali assenti in sandbox)."""
import json
import math
from datetime import date

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import box

import edh_sentinel as S

OGGI = date(2025, 1, 10)


class _R:
    def __init__(self, status=200, payload=None, headers=None, text=""):
        self.status_code, self._p, self.headers, self.text = status, payload, headers or {}, text

    def json(self):
        if isinstance(self._p, Exception):
            raise self._p
        return self._p


class _Sess:
    def __init__(self, stat=None, token=None):
        self.stat, self.token, self.calls, self.n_token = stat, token, [], 0

    def post(self, url, **kw):
        self.calls.append((url, kw))
        if url == S.TOKEN_URL:
            self.n_token += 1
            return self.token(kw) if callable(self.token) else (self.token or _R(200, {"access_token": "TOKEN-SEGRETO-1"}))
        return self.stat(url, kw) if callable(self.stat) else self.stat

    def stat_calls(self):
        return [c for c in self.calls if c[0] != S.TOKEN_URL]


def _giorno(data, media, n=100, nd=10, uscita="ndvi"):
    return {"interval": {"from": f"{data}T00:00:00Z", "to": f"{data}T23:59:59Z"},
            "outputs": {uscita: {"bands": {"B0": {"stats": {"min": 0, "max": 1, "mean": media, "stDev": 0.1, "sampleCount": n, "noDataCount": nd}}}}}}


def _zones(n=3):
    return gpd.GeoDataFrame({"zone_id": [f"Z{i + 1}" for i in range(n)]}, geometry=[box(12.40 + 0.01 * i, 41.80, 12.405 + 0.01 * i, 41.805) for i in range(n)], crs=4326)


def _risposta_per_tipo(tipo, kw):
    """Valori diversi per indicatore e per zona (dalla longitudine del primo vertice)."""
    g = kw["json"]["input"]["bounds"]["geometry"]
    k = float(g["coordinates"][0][0][0]) % 1000 / 1000.0      # 0..1, diverso tra le zone
    t = kw["json"]["input"]["data"][0]["type"]
    if t == S.TIPO_S2:
        return _R(200, {"data": [_giorno("2024-06-10", 0.4 + 0.1 * k), _giorno("2024-07-05", 0.5 + 0.1 * k), _giorno("2024-08-01", 0.6 + 0.1 * k)]})
    if t == S.TIPO_LANDSAT:
        return _R(200, {"data": [_giorno("2024-07-12", 310.0 + 5 * k, uscita="lst")]})
    return _R(200, {"data": [_giorno("2024-07-12", 292.0 + 3 * k, uscita="lst"), _giorno("2024-07-13", 293.0 + 3 * k, uscita="lst")]})


# ---------------------------------------------------------------- evalscript e formule
def test_evalscript_ndvi_usa_bande_scl_e_datamask():
    e = S.evalscript_ndvi()
    for tok in ("B04", "B08", "SCL", "dataMask", "VALIDE = [2,4,5,7]"):
        assert tok in e
    assert "(s.B08 - s.B04) / den" in e and e.startswith("//VERSION=3")
    assert "VALIDE = [4]" in S.evalscript_ndvi((4,))


def test_evalscript_lst_landsat_e_slstr():
    e = S.evalscript_lst_landsat()
    for tok in ("B10", "BQA", "decodeL8C2Qa", "cloudShadow", "dataMask", "Math.log(e)"):
        assert tok in e
    s = S.evalscript_lst_slstr()
    for tok in ("BAYES", "CONFIDENCE", "16384", "8192", "1024", "223", "323"):
        assert tok in s


def test_emissivita_regole_e_continuita():
    # Sobrino et al. 2004: NDVIs = 0,2, NDVIv = 0,5, εs = 0,97, εv = 0,99, F = 0,55
    assert (S.NDVI_SUOLO, S.NDVI_VEG, S.EMISS_SUOLO, S.EMISS_VEG, S.FATTORE_F) == (0.2, 0.5, 0.97, 0.99, 0.55)
    assert S.emissivita(0.1) == S.EMISS_SUOLO and S.emissivita(0.9) == S.EMISS_VEG and S.emissivita(0.5, acqua=True) == S.EMISS_ACQUA
    # valori a mano: NDVI 0,15 -> suolo 0,970; 0,4 -> Pv = (0,2/0,3)^2 = 0,4444: 0,99*0,4444 + 0,97*0,5556 + 0,03*0,5556*0,55*0,99 = 0,98796 -> 0,988; 0,7 -> 0,990
    assert round(S.emissivita(0.15), 3) == 0.970 and round(S.emissivita(0.4), 3) == 0.988 and round(S.emissivita(0.7), 3) == 0.990
    assert S.emissivita(0.4) == pytest.approx(0.987964, abs=1e-6)
    # continuita ai due estremi: a NDVIs la miscela vale εs + dε (con Pv = 0 dε = (1 - εs) F εv), a NDVIv vale εv
    assert S.emissivita(0.2) == pytest.approx(0.97 + 0.03 * 0.55 * 0.99)
    assert S.emissivita(0.5) == pytest.approx(0.99)
    # equivalente all'eq. 13 dell'articolo (ε = 0,004 Pv + 0,986) a meno di 0,0004
    for ndvi in np.linspace(0.2, 0.5, 13):
        pv = ((ndvi - 0.2) / 0.3) ** 2
        assert abs(S.emissivita(float(ndvi)) - (0.004 * pv + 0.986)) < 4e-4


def test_evalscript_lst_usa_formula_sobrino_e_soglie():
    e = S.evalscript_lst_landsat()
    assert "NDVIs = 0.2" in e and "NDVIv = 0.5" in e and "ES = 0.97" in e and "EV = 0.99" in e and "F = 0.55" in e and "EW = 0.991" in e
    assert "(1 - ES) * (1 - pv) * F * EV" in e and "C = " not in e
    e2 = S.evalscript_lst_landsat(0.11, 0.83)
    assert "NDVIs = 0.11" in e2 and "NDVIv = 0.83" in e2
    with pytest.raises(ValueError):
        S.evalscript_lst_landsat(0.6, 0.5)


def test_soglie_ndvi_da_istogramma_percentili():
    v = np.linspace(0.0, 1.0, 101)
    assert S.soglie_ndvi_da_istogramma(v) == pytest.approx((0.05, 0.95))
    assert S.soglie_ndvi_da_istogramma(np.r_[v, np.nan]) == pytest.approx((0.05, 0.95))
    assert S.soglie_ndvi_da_istogramma([0.3, 0.4]) is None and S.soglie_ndvi_da_istogramma([0.3] * 10) is None
    assert S.PERCENTILI_SOGLIE_NDVI == (5.0, 95.0)
    # le soglie cambiano l'emissivita: con NDVIv = 0,83 un NDVI di 0,7 non e piu vegetazione piena
    assert S.emissivita(0.7, ndvis=0.11, ndviv=0.83) < S.EMISS_VEG


def test_lst_da_bt_valori_noti():
    assert S.lst_da_bt(300.0, 1.0) == pytest.approx(300.0)            # emissivita 1: nessuna correzione
    atteso = 300.0 / (1 + (S.LAMBDA_M * 300.0 / S.RHO_MK) * math.log(0.97))   # BT in kelvin (Artis e Carnahan 1982)
    assert S.lst_da_bt(300.0, 0.97) == pytest.approx(atteso) and S.lst_da_bt(300.0, 0.97) > 300.0   # emissivita < 1: la LST e piu alta della BT
    assert 1.5 < S.lst_da_bt(300.0, 0.97) - 300.0 < 2.5            # correzione di circa 2 K: la forma in Celsius darebbe circa 0,02 K
    assert "var bt = s.B10;" in S.evalscript_lst_landsat() and "273.15" in S.evalscript_lst_landsat()   # stessa regola nell'evalscript, solo il filtro in gradi
    assert S.lst_da_bt(310.0, 0.97) > S.lst_da_bt(300.0, 0.97)


def test_verde_da_ndvi_percentuale():
    v = S.verde_da_ndvi([0.0, 0.2, 0.5, 0.8, 0.95, np.nan])
    assert v[0] == 0 and v[1] == 0 and v[2] == pytest.approx(25.0) and v[3] == 100 and v[4] == 100 and np.isnan(v[5])


# ---------------------------------------------------------------- PU e quota
def test_stima_pu_come_da_documentazione():
    assert S.stima_pu(512, 512, 3, statistica=True) == pytest.approx(1.0)
    assert S.stima_pu(512, 512, 3, n_campioni=40, statistica=True) == pytest.approx(40.0)
    assert S.stima_pu(512, 512, 4, statistica=True) == pytest.approx(4 / 3)
    assert S.stima_pu(1, 1, 1, statistica=True) == pytest.approx(0.01 * 1 / 3) or S.stima_pu(1, 1, 1, statistica=True) >= 0.01   # minimo 0,01
    assert S.stima_pu(1, 1, 1, statistica=False, float32=False) >= 0.005


def test_quota_persistente_mensile_e_tetto(tmp_path):
    q = S.Quota(cache_dir=tmp_path, pu_max=10, oggi=date(2026, 12, 9))
    assert q.puo_spendere(5)[0] and not q.puo_spendere(11)[0]
    q.registra(6.0)
    ok, motivo = q.puo_spendere(5)
    assert not ok and "tetto" in motivo
    q2 = S.Quota(cache_dir=tmp_path, pu_max=10, oggi=date(2026, 12, 20))       # nuova esecuzione stesso mese: contatore mensile ripreso
    assert q2.mensile["richieste"] == 1 and q2.mensile["pu_stimate"] == 6.0 and q2.run["richieste"] == 0
    assert (tmp_path / "servizi" / "cdse" / "quota_2026-12.json").exists()
    q3 = S.Quota(cache_dir=tmp_path, pu_max=10, oggi=date(2027, 1, 2))          # mese nuovo: contatore a zero
    assert q3.mensile["richieste"] == 0
    r = q2.riepilogo()
    assert r["limiti"]["pu_mese"] == 10000 and r["limiti"]["richieste_minuto"] == 300 and r["richieste_mese_registrate"] == 1


def test_quota_mensile_90_percento(tmp_path):
    q = S.Quota(cache_dir=tmp_path, pu_max=1e9, oggi=date(2026, 12, 9))
    q.registra(8990.0)
    assert q.puo_spendere(5)[0] and not q.puo_spendere(20)[0]
    q.mensile["pu_stimate"], q.mensile["richieste"] = 0.0, 9000.0
    ok, motivo = q.puo_spendere(1)
    assert not ok and "richieste" in motivo


def test_quota_preferisce_pu_lette_se_maggiori(tmp_path):
    q = S.Quota(cache_dir=tmp_path, pu_max=100)
    q.registra(1.0, pu_lette=3.5)
    assert q.pu_spese_mese() == 3.5 and q.riepilogo()["pu_lette_esecuzione"] == 3.5 and q.riepilogo()["pu_stimate_esecuzione"] == 1.0


def test_limitatore_richieste_al_minuto_con_orologio_finto():
    t = {"v": 0.0}
    attese = []

    def sleep(s):
        attese.append(s)
        t["v"] += s
    q = S.Quota(cache_dir=None, clock=lambda: t["v"], sleep=sleep)
    for _ in range(S.RICHIESTE_MINUTO_USATE):
        q.attendi()
    assert attese == []                                  # sotto il tetto: nessuna attesa
    q.attendi()
    assert attese and sum(attese) >= 59.9               # la 251a richiesta aspetta che la finestra di 60 s si liberi
    assert S.RICHIESTE_MINUTO_USATE < S.QUOTA_RICHIESTE_MINUTO


# ---------------------------------------------------------------- client
def _cliente(stat, **kw):
    sess = _Sess(stat=stat)
    return S.Cliente("id", "segreto-client", session=sess, quota=S.Quota(cache_dir=None, sleep=lambda s: None), sleep=lambda s: None, **kw), sess


def test_cliente_401_rinnova_il_token_una_volta():
    ris = [_R(401), _R(200, {"data": []})]
    c, sess = _cliente(lambda u, kw: ris.pop(0))
    r = c.post(S.STATISTICAL_URL, {}, 1.0)
    assert r.status_code == 200 and sess.n_token == 2
    assert c.quota.run["richieste"] == 2 and c.quota.run["pu_stimate"] == 1.0   # PU solo sulla risposta riuscita


def test_cliente_429_usa_retry_after_poi_riesce():
    attese = []
    ris = [_R(429, headers={"Retry-After": "12"}), _R(200, {"data": []}, headers={"x-processingunits-spent": "0.75"})]
    c, sess = _cliente(lambda u, kw: ris.pop(0))
    c.sleep = attese.append
    c.post(S.STATISTICAL_URL, {}, 2.0)
    assert attese == [12.0] and c.quota.run["pu_lette"] == 0.75 and c.quota.run["pu_stimate"] == 2.0


def test_cliente_429_persistente_errore_senza_segreti():
    c, sess = _cliente(_R(429), max_retry=2)
    with pytest.raises(S.ErroreCDSE) as ex:
        c.post(S.STATISTICAL_URL, {}, 1.0)
    assert "3 tentativi" in str(ex.value) and len(sess.stat_calls()) == 3
    assert "segreto-client" not in str(ex.value) and "TOKEN-SEGRETO" not in str(ex.value)


def test_cliente_403_errore_immediato_e_pulito():
    c, sess = _cliente(_R(403, text="Forbidden Bearer TOKEN-SEGRETO-1 client_secret=segreto-client"))
    with pytest.raises(S.ErroreCDSE, match="403") as ex:
        c.post(S.STATISTICAL_URL, {}, 1.0)
    assert len(sess.stat_calls()) == 1 and "segreto-client" not in str(ex.value) and "TOKEN-SEGRETO-1" not in str(ex.value)


def test_cliente_senza_credenziali_e_token_rifiutato_una_sola_richiesta():
    c = S.Cliente(None, None, session=_Sess(), quota=S.Quota(cache_dir=None))
    with pytest.raises(S.ErroreCDSE, match="credenziali"):
        c.token()
    sess = _Sess(token=_R(401))
    c2 = S.Cliente("a", "b", session=sess, quota=S.Quota(cache_dir=None))
    for _ in range(3):
        with pytest.raises(S.ErroreCDSE, match="rifiutata"):
            c2.token()
    assert sess.n_token == 1                                          # l'errore di autenticazione e memorizzato


# ---------------------------------------------------------------- richiesta e lettura
def test_richiesta_statistica_struttura():
    geom = {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}
    p = S.richiesta_statistica(geom, 32633, S.TIPO_S2, "//VERSION=3", 2024, 10, filtro={"mosaickingOrder": "leastCC"})
    assert p["input"]["bounds"]["properties"]["crs"].endswith("/EPSG/0/32633") and p["input"]["bounds"]["geometry"] == geom
    assert p["input"]["data"][0] == {"type": "sentinel-2-l2a", "dataFilter": {"mosaickingOrder": "leastCC"}}
    ag = p["aggregation"]
    assert ag["aggregationInterval"] == {"of": "P1D"} and ag["timeRange"] == {"from": "2024-06-01T00:00:00Z", "to": "2024-09-01T00:00:00Z"}
    assert ag["resx"] == 10.0 and ag["evalscript"] == "//VERSION=3"


def test_leggi_statistiche_nodata_e_nan():
    risp = {"data": [_giorno("2024-06-10", 0.5, n=100, nd=20), _giorno("2024-06-11", "NaN"), _giorno("2024-06-12", 0.7, n=100, nd=100),
                     _giorno("2024-06-13", 0.6, n=0, nd=0), {"interval": {"from": "2024-06-14T00:00:00Z"}, "outputs": {}}]}
    g = S.leggi_statistiche(risp, "ndvi")
    assert len(g) == 1 and g[0]["data"] == "2024-06-10" and g[0]["media"] == 0.5 and g[0]["validi"] == pytest.approx(0.8)
    assert S.leggi_statistiche({}, "ndvi") == [] and S.leggi_statistiche(None, "ndvi") == []


def test_valore_anno_mediana_e_soglie():
    g = [{"media": 1.0, "validi": 0.9}, {"media": 5.0, "validi": 0.9}, {"media": 100.0, "validi": 0.2}, {"media": 3.0, "validi": 0.6}]
    v, n = S.valore_anno(g)
    assert v == 3.0 and n == 3                                       # il giorno con 20 % di pixel validi e scartato
    v, n = S.valore_anno(g, min_giorni=4)
    assert math.isnan(v) and n == 3
    assert math.isnan(S.valore_anno([])[0])


def test_anni_predefiniti_estate_conclusa():
    assert S.anni_predefiniti(date(2026, 12, 9)) == [2024, 2025, 2026]
    assert S.anni_predefiniti(date(2026, 7, 1)) == [2023, 2024, 2025]
    assert S.anni_predefiniti(date(2026, 12, 9), n=1) == [2026]


# ---------------------------------------------------------------- esegui
def test_esegui_senza_credenziali_ripiego_dichiarato(tmp_path, monkeypatch):
    monkeypatch.delenv("CDSE_CLIENT_ID", raising=False)
    monkeypatch.delenv("CDSE_CLIENT_SECRET", raising=False)
    sess = _Sess(stat=_R(500))
    out = S.esegui(_zones(), anni=[2024], cache_dir=tmp_path, session=sess, oggi=OGGI, stampa=False)
    assert out["meta"]["stato"] == "non_eseguito" and "credenziali" in out["meta"]["motivo"] and sess.calls == []
    assert out["tab"].shape[0] == 3 and out["tab"].isna().all().all()                  # mai zero
    assert any("n.d." in a for a in out["meta"]["avvisi"])


def test_esegui_con_sessione_finta_tab_serie_quota_e_recorder(tmp_path):
    sess = _Sess(stat=lambda u, kw: _risposta_per_tipo(None, kw))

    class Rec:
        def __init__(self):
            self.note = {}

        def nota(self, k, v):
            self.note[k] = v
    rec = Rec()
    out = S.esegui(_zones(), anni=[2024], cache_dir=tmp_path, client_id="id", client_secret="sec", session=sess, oggi=OGGI, pu_max=5000, recorder=rec, stampa=False)
    tab, meta = out["tab"], out["meta"]
    assert meta["stato"] == "ok" and list(tab.index) == ["Z1", "Z2", "Z3"]
    assert tab["ndvi_estivo"].between(0.4, 0.7).all() and tab["ndvi_giorni"].eq(3).all() and tab["ndvi_anni"].eq(1).all()
    assert tab["lst_giorno_c"].between(36, 43).all()                                    # 310-315 K in gradi Celsius
    assert tab["lst_notte_c"].between(18, 23).all() and tab["lst_notte_giorni"].eq(2).all()
    assert meta["richieste_rete"] == 9 and meta["richieste_da_cache"] == 0 and meta["quota"]["richieste_esecuzione"] == 9 and meta["quota"]["pu_stimate_esecuzione"] > 0
    assert len(meta["fonti"]) == 3 and ("ndvi", "Z1", 2024) in out["serie"]
    assert rec.note["sentinel"]["stato"] == "ok" and rec.note["sentinel"]["da_rete"] == 9
    # tipo, filtro e geometria dei corpi inviati
    tipi = {c[1]["json"]["input"]["data"][0]["type"]: c[1]["json"]["input"]["data"][0]["dataFilter"] for c in sess.stat_calls()}
    assert tipi[S.TIPO_S2] == {"mosaickingOrder": "leastCC"} and tipi[S.TIPO_SLSTR] == {"orbitDirection": "ASCENDING"} and S.TIPO_LANDSAT in tipi
    assert all(c[0] == S.STATISTICAL_URL and c[1]["headers"]["Authorization"] == "Bearer TOKEN-SEGRETO-1" for c in sess.stat_calls())
    # nulla di segreto nei risultati salvati o nelle note
    blob = json.dumps(meta, default=str) + json.dumps(rec.note, default=str)
    assert "TOKEN-SEGRETO" not in blob and '"sec"' not in blob


def test_esegui_seconda_chiamata_dalla_cache_senza_rete(tmp_path):
    sess = _Sess(stat=lambda u, kw: _risposta_per_tipo(None, kw))
    a = S.esegui(_zones(), anni=[2024], cache_dir=tmp_path, client_id="id", client_secret="s", session=sess, oggi=OGGI, stampa=False)
    n = len(sess.calls)
    sess2 = _Sess(stat=_R(500))
    b = S.esegui(_zones(), anni=[2024], cache_dir=tmp_path, client_id="id", client_secret="s", session=sess2, oggi=OGGI, riscarica=False, stampa=False)
    assert sess2.calls == [] and b["meta"]["richieste_rete"] == 0 and b["meta"]["richieste_da_cache"] == 9 and n > 0
    pd.testing.assert_frame_equal(a["tab"], b["tab"])
    # anche senza credenziali la cache basta
    c = S.esegui(_zones(), anni=[2024], cache_dir=tmp_path, client_id=None, client_secret=None, session=sess2, oggi=OGGI, stampa=False)
    assert c["meta"]["stato"] == "ok" or (c["meta"]["stato"] != "non_eseguito")
    assert c["tab"]["ndvi_estivo"].notna().all()


def test_esegui_riscarica_true_richiede_di_nuovo(tmp_path):
    sess = _Sess(stat=lambda u, kw: _risposta_per_tipo(None, kw))
    S.esegui(_zones(1), anni=[2024], indicatori=["ndvi"], cache_dir=tmp_path, client_id="i", client_secret="s", session=sess, oggi=OGGI, stampa=False)
    n = len(sess.stat_calls())
    S.esegui(_zones(1), anni=[2024], indicatori=["ndvi"], cache_dir=tmp_path, client_id="i", client_secret="s", session=sess, oggi=OGGI, riscarica=True, stampa=False)
    assert len(sess.stat_calls()) == 2 * n


def test_esegui_soglie_ndvi_da_istogramma_e_cache_separata(tmp_path):
    zs = _zones(6)
    sess = _Sess(stat=lambda u, kw: _risposta_per_tipo(None, kw))
    S.esegui(zs, anni=[2024], cache_dir=tmp_path, client_id="i", client_secret="s", session=sess, oggi=OGGI, stampa=False)
    n0 = len(sess.stat_calls())
    # opzione spenta: ripetendo non ci sono richieste (cache); il valore predefinito resta 0,2 / 0,5
    assert all("NDVIs = 0.2," in c[1]["json"]["aggregation"]["evalscript"] for c in sess.stat_calls() if "B10" in c[1]["json"]["aggregation"]["evalscript"])
    sess_b = _Sess(stat=lambda u, kw: _risposta_per_tipo(None, kw))
    S.esegui(zs, anni=[2024], cache_dir=tmp_path, client_id="i", client_secret="s", session=sess_b, oggi=OGGI, stampa=False)
    assert sess_b.stat_calls() == []
    # opzione accesa: la LST diurna viene richiesta di nuovo con le soglie dai percentili (cache separata), NDVI e LST notturna restano in cache
    sess_c = _Sess(stat=lambda u, kw: _risposta_per_tipo(None, kw))
    out = S.esegui(zs, anni=[2024], cache_dir=tmp_path, client_id="i", client_secret="s", session=sess_c, oggi=OGGI, stampa=False, soglie_ndvi_istogramma=True)
    chiamate = sess_c.stat_calls()
    assert len(chiamate) == 6 and n0 == 18
    assert all("B10" in c[1]["json"]["aggregation"]["evalscript"] and "NDVIs = 0.2," not in c[1]["json"]["aggregation"]["evalscript"] for c in chiamate)
    assert any("SOGLIE_NDVI_DA_ISTOGRAMMA: NDVIs" in a for a in out["meta"]["avvisi"])
    # senza NDVI nella stessa esecuzione: soglie predefinite con avviso
    sess_d = _Sess(stat=lambda u, kw: _risposta_per_tipo(None, kw))
    out2 = S.esegui(zs, anni=[2024], indicatori=["lst_giorno"], cache_dir=tmp_path / "d", client_id="i", client_secret="s", session=sess_d, oggi=OGGI, stampa=False, soglie_ndvi_istogramma=True)
    assert any("soglie predefinite 0,2 e 0,5" in a for a in out2["meta"]["avvisi"])


def test_esegui_anni_fuori_disponibilita_ignorati(tmp_path):
    sess = _Sess(stat=lambda u, kw: _risposta_per_tipo(None, kw))
    out = S.esegui(_zones(1), anni=[2019, 2024], indicatori=["lst_giorno"], cache_dir=tmp_path, client_id="i", client_secret="s", session=sess, oggi=OGGI, stampa=False)
    assert len(sess.stat_calls()) == 1 and any("2019" in a and "ignorato" in a for a in out["meta"]["avvisi"])
    out = S.esegui(_zones(1), anni=[2019], indicatori=["lst_giorno"], cache_dir=tmp_path, client_id="i", client_secret="s", session=sess, oggi=OGGI, stampa=False)
    assert out["meta"]["stato"] == "non_eseguito" and out["tab"].isna().all().all()


def test_esegui_quota_esaurita_parziale(tmp_path):
    sess = _Sess(stat=lambda u, kw: _risposta_per_tipo(None, kw))
    out = S.esegui(_zones(3), anni=[2024], indicatori=["ndvi"], cache_dir=tmp_path, client_id="i", client_secret="s", session=sess, oggi=OGGI, pu_max=0.03, stampa=False)
    # ogni richiesta NDVI costa piu di 0,01 PU: il tetto blocca le richieste
    n = len(sess.stat_calls())
    assert n < 3 and out["meta"]["stato"] in ("parziale", "non_eseguito") and any("quote" in a or "tetto" in a for a in out["meta"]["avvisi"])
    assert out["tab"]["ndvi_estivo"].notna().sum() == n


def test_esegui_errore_http_non_solleva_e_dichiara(tmp_path):
    sess = _Sess(stat=_R(403, text="no"))
    out = S.esegui(_zones(1), anni=[2024], indicatori=["ndvi"], cache_dir=tmp_path, client_id="i", client_secret="s", session=sess, oggi=OGGI, stampa=False)
    assert out["meta"]["stato"] == "non_eseguito" and out["tab"].isna().all().all()


def test_esegui_risposta_non_json_non_solleva(tmp_path):
    sess = _Sess(stat=_R(200, ValueError("html")))
    out = S.esegui(_zones(1), anni=[2024], indicatori=["ndvi"], cache_dir=tmp_path, client_id="i", client_secret="s", session=sess, oggi=OGGI, stampa=False)
    assert out["meta"]["stato"] == "non_eseguito"


def test_nota_performance_senza_segreti():
    n = S.nota_performance({"stato": "ok", "quota": {"richieste_esecuzione": 3}, "richieste_rete": 3, "anni": [2024], "indicatori": ["ndvi"]})
    assert n["richieste_esecuzione"] == 3 and n["da_rete"] == 3 and n["anni"] == [2024]
    assert S.nota_performance(None)["stato"] is None
