# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Scelta automatica della release di Overture Maps Places: catalogo STAC simulato, elenco S3 simulato, cache, ripiego e release fissa. Nessuna rete."""
import json
import os
import time

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import box

import edh_overture as OV
import edh_report_sections as RS

LON, LAT = 12.49, 41.89


def _stac(releases, latest=None, senza_places=()):
    """Finto catalogo: dict url -> testo. Le release in senza_places non hanno il figlio places."""
    pagine = {OV.STAC_URL: json.dumps({"type": "Catalog", "latest": latest or releases[-1],
                                       "links": [{"rel": "root", "href": OV.STAC_URL}] +
                                                [{"rel": "child", "href": OV.STAC_RELEASE_URL.format(release=r)} for r in releases]})}
    for r in releases:
        temi = ["addresses", "base", "buildings"] + ([] if r in senza_places else ["places"])
        pagine[OV.STAC_RELEASE_URL.format(release=r)] = json.dumps(
            {"links": [{"rel": "child", "href": f"https://stac.overturemaps.org/{r}/{t}/catalog.json"} for t in temi]})
    return pagine


class Rete:
    """Gancio get(url): risponde dal dizionario, conta le richieste, solleva OSError per gli indirizzi mancanti."""
    def __init__(self, pagine):
        self.pagine, self.richieste = dict(pagine), []

    def __call__(self, url):
        self.richieste.append(url)
        if url not in self.pagine:
            raise OSError(f"rete non disponibile: {url}")
        return self.pagine[url]


def _xml(prefissi, token=None):
    return ("<ListBucketResult>" + f"<IsTruncated>{'true' if token else 'false'}</IsTruncated>" + (f"<NextContinuationToken>{token}</NextContinuationToken>" if token else "")
            + "".join(f"<CommonPrefixes><Prefix>{p}</Prefix></CommonPrefixes>" for p in prefissi) + "</ListBucketResult>")


def _s3(releases, senza_places=(), pagine_release=1):
    url = OV.S3_HTTP + "?list-type=2&prefix={}&delimiter=/"
    p = {}
    elenco = [f"release/{r}/" for r in releases]
    if pagine_release == 2:        # elenco spezzato in due pagine
        p[url.format("release/")] = _xml(elenco[:1], token="T1")
        p[url.format("release/") + "&continuation-token=T1"] = _xml(elenco[1:])
    else:
        p[url.format("release/")] = _xml(elenco)
    for r in releases:
        temi = ["addresses", "base"] + ([] if r in senza_places else ["places"])
        p[url.format(f"release/{r}/")] = _xml([f"release/{r}/theme={t}/" for t in temi])
    return p


def _zones():
    return gpd.GeoDataFrame({"zone_id": ["A"]}, geometry=[box(LON - 0.005, LAT - 0.005, LON + 0.005, LAT + 0.005)], crs=4326)


def _df():
    return pd.DataFrame([dict(id="1", nome="Scuola A", basic_category="place_of_learning", cat_primaria="private_school",
                              gerarchia=["education", "school", "private_school"], confidence=0.9, operating_status="open", dataset="meta", lon=LON, lat=LAT)])


def test_stac_sceglie_la_piu_recente_con_places():
    r = OV.scopri_release(Rete(_stac(["2026-09-23.0", "2026-09-23.1", "2026-10-21.0", "2026-11-18.0"])))
    assert r["release"] == "2026-11-18.0" and r["metodo"] == "stac" and r["avvisi"] == []
    assert r["disponibili"] == ["2026-11-18.0", "2026-10-21.0", "2026-09-23.1", "2026-09-23.0"]   # progressivo .1 dopo .0


def test_stac_salta_la_release_senza_il_tema_places():
    r = OV.scopri_release(Rete(_stac(["2026-10-21.0", "2026-11-18.0", "2026-12-16.0"], senza_places=("2026-12-16.0",))))
    assert r["release"] == "2026-11-18.0"
    assert r["disponibili"][0] == "2026-12-16.0"       # resta nell'elenco: esiste, ma non ha places


def test_stac_progressivo_dopo_la_data():
    r = OV.scopri_release(Rete(_stac(["2026-09-23.0", "2026-09-23.1"])))
    assert r["release"] == "2026-09-23.1"


def test_senza_stac_si_usa_l_elenco_s3_con_due_pagine():
    rete = Rete(_s3(["2026-10-21.0", "2026-11-18.0"], pagine_release=2))
    r = OV.scopri_release(rete)
    assert r["release"] == "2026-11-18.0" and r["metodo"] == "s3"
    assert len(r["avvisi"]) == 1 and "stac" in r["avvisi"][0]
    assert any("continuation-token=T1" in u for u in rete.richieste)


def test_s3_salta_la_release_senza_places():
    r = OV.scopri_release(Rete(_s3(["2026-10-21.0", "2026-11-18.0"], senza_places=("2026-11-18.0",))))
    assert r["release"] == "2026-10-21.0"


def test_nessun_metodo_solleva():
    with pytest.raises(RuntimeError) as e:
        OV.scopri_release(Rete({}))
    assert "stac" in str(e.value) and "s3" in str(e.value)


def test_risolvi_auto_usa_la_cache_per_sette_giorni(tmp_path):
    rete = Rete(_stac(["2026-10-21.0", "2026-11-18.0"]))
    a = OV.risolvi_release("auto", rete, tmp_path)
    n = len(rete.richieste)
    b = OV.risolvi_release("auto", rete, tmp_path)
    assert a["release"] == b["release"] == "2026-11-18.0" and a["modo"] == "auto" and not a["da_cache"] and b["da_cache"]
    assert len(rete.richieste) == n                                     # niente rete con la cache fresca
    assert OV.CS.scadenza("overture_release") == 7
    f = tmp_path / "servizi" / "overture_release" / "overture_release_ultima.json"
    vecchio = time.time() - 8 * 86400
    os.utime(f, (vecchio, vecchio))
    nuova = Rete(_stac(["2026-11-18.0", "2026-12-16.0"]))               # nel frattempo e uscita una release
    c = OV.risolvi_release("auto", nuova, tmp_path)
    assert c["release"] == "2026-12-16.0" and not c["da_cache"]
    d = OV.risolvi_release("auto", Rete({}), tmp_path, riscarica=True)   # riscarica: la cache e ignorata (e la rete e giu: ripiego)
    assert d["modo"] == "predefinita"


def test_scoperta_fallita_ripiega_sul_predefinito_con_avviso(tmp_path):
    r = OV.risolvi_release("auto", Rete({}), tmp_path)
    assert r["release"] == OV.RELEASE_DEFAULT and r["modo"] == "predefinita" and r["metodo"] is None
    assert len(r["avvisi"]) == 1 and OV.RELEASE_DEFAULT in r["avvisi"][0] and "non determinabile" in r["avvisi"][0]
    assert not (tmp_path / "servizi" / "overture_release").exists() or not list((tmp_path / "servizi" / "overture_release").glob("*.json"))   # il fallimento non va in cache


@pytest.mark.parametrize("valore", [None, "", "auto", "AUTO", " Auto "])
def test_valori_equivalenti_ad_auto(valore):
    assert OV.risolvi_release(valore, Rete(_stac(["2026-11-18.0"])))["richiesta"] == "auto"


def test_release_fissa_presente_senza_avvisi():
    r = OV.risolvi_release("2026-10-21.0", Rete(_stac(["2026-10-21.0", "2026-11-18.0"])))
    assert r["release"] == "2026-10-21.0" and r["modo"] == "fissa" and r["avvisi"] == []


def test_release_fissa_rimossa_avviso_chiaro_e_non_sostituita():
    r = OV.risolvi_release("2026-05-20.0", Rete(_stac(["2026-10-21.0", "2026-11-18.0"])))
    assert r["release"] == "2026-05-20.0" and r["modo"] == "fissa"                 # non si cambia in silenzio la release scelta
    a = " ".join(r["avvisi"])
    assert "2026-05-20.0 non e tra quelle disponibili" in a and "rimuove le release vecchie" in a and "2026-11-18.0" in a and "auto" in a


def test_release_fissa_appena_pubblicata_rilegge_la_cache_una_volta(tmp_path):
    OV.risolvi_release("auto", Rete(_stac(["2026-11-18.0"])), tmp_path)
    nuova = Rete(_stac(["2026-11-18.0", "2026-12-16.0"]))
    r = OV.risolvi_release("2026-12-16.0", nuova, tmp_path)
    assert r["avvisi"] == [] and not r["da_cache"] and len(nuova.richieste) > 0


def test_release_fissa_con_elenco_non_raggiungibile_e_non_verificata():
    r = OV.risolvi_release("2026-10-21.0", Rete({}))
    assert r["release"] == "2026-10-21.0" and r["disponibili"] is None and "non e stata verificata" in r["avvisi"][0]


def test_release_fissa_con_formato_errato():
    with pytest.raises(ValueError):
        OV.risolvi_release("2026-11-18", Rete({}))
    g, st = OV.fetch_places(_zones(), release="ieri", reader=lambda sql: _df())
    assert g is None and st["stato"] == "errore" and "release non valida" in " ".join(st["note"])


def test_fetch_places_auto_usa_la_release_scoperta_nella_query_e_nello_stato():
    sql = []

    def lettore(q):
        sql.append(q)
        return _df()
    g, st = OV.fetch_places(_zones(), reader=lettore, release_get=Rete(_stac(["2026-10-21.0", "2026-12-16.0"])))
    assert st["stato"] == "ok" and len(g) == 1
    assert "release/2026-12-16.0/theme=places" in sql[0]
    assert st["release"] == "2026-12-16.0" and st["release_modo"] == "auto" and st["release_metodo"] == "stac" and st["dati_al"] == "2026-12-16"
    assert st["fonte"] == "Overture Maps Places 2026-12-16.0" and g["fonte_dato"].str.contains("2026-12-16.0").all()
    assert st["release_avvisi"] == []


def test_fetch_places_scoperta_fallita_usa_il_predefinito_e_lo_dice():
    g, st = OV.fetch_places(_zones(), reader=lambda q: _df(), release_get=Rete({}))
    assert st["stato"] == "ok" and st["release"] == OV.RELEASE_DEFAULT and st["release_modo"] == "predefinita"
    assert any("non determinabile" in n for n in st["note"]) and st["release_avvisi"]


def test_fetch_places_senza_gancio_non_usa_la_rete_nei_test():
    """conftest sostituisce http_get: la scoperta fallisce subito e si usa il predefinito (nessuna richiesta reale)."""
    g, st = OV.fetch_places(_zones(), reader=lambda q: _df())
    assert st["release"] == OV.RELEASE_DEFAULT and st["release_modo"] == "predefinita"


def test_fetch_places_release_fissa_rimossa_errore_con_suggerimento():
    def lettore(q):
        raise OSError("HTTP 404: il percorso non esiste")
    g, st = OV.fetch_places(_zones(), release="2026-05-20.0", reader=lettore, release_get=Rete(_stac(["2026-11-18.0"])))
    assert g is None and st["stato"] == "errore" and st["release"] == "2026-05-20.0"
    t = " ".join(st["note"])
    assert "non e tra quelle disponibili" in t and "OVERTURE_RELEASE" in t and "404" in t


def test_cache_della_query_resta_valida_per_la_release_fissa_rimossa(tmp_path):
    """Una release fissa rimossa dal bucket ma gia in cache non richiede il bucket: l'avviso resta, i dati ci sono."""
    chiamate = []

    def lettore(q):
        chiamate.append(q)
        return _df()
    OV.fetch_places(_zones(), release="2026-05-20.0", reader=lettore, release_get=Rete(_stac(["2026-05-20.0"])), cache_dir=tmp_path)
    f = tmp_path / "servizi" / "overture_release" / "overture_release_ultima.json"
    vecchio = time.time() - 8 * 86400
    os.utime(f, (vecchio, vecchio))                                                 # elenco delle release scaduto: nuova scoperta, la release non c'e piu
    g, st = OV.fetch_places(_zones(), release="2026-05-20.0", reader=lettore, release_get=Rete(_stac(["2026-11-18.0"])), cache_dir=tmp_path, riscarica=None)
    assert len(chiamate) == 1 and st["stato"] == "ok" and any("non e tra quelle disponibili" in n for n in st["note"])


def test_funzioni_sensibili_passa_la_release_e_la_registra_per_fonte():
    import edh_sensibili as SS
    rete = Rete(_stac(["2026-10-21.0", "2026-11-18.0"]))
    off, stato, _ = SS.funzioni_sensibili(_zones(), None, overture_reader=lambda q: _df(), overture_release="2026-10-21.0", overture_release_get=rete)
    v = stato["overture_scuole"]
    assert v["release"] == "2026-10-21.0" and v["release_modo"] == "fissa" and v["release_richiesta"] == "2026-10-21.0" and v["release_avvisi"] == []
    off, stato, _ = SS.funzioni_sensibili(_zones(), None, overture_reader=lambda q: _df(), overture_release_get=rete)
    assert stato["overture_scuole"]["release"] == "2026-11-18.0" and stato["overture_scuole"]["release_modo"] == "auto"


def test_manifest_annota_la_release(tmp_path):
    z = _zones()
    assert OV.aggiungi_al_manifest(tmp_path, z) is None                            # senza stato non scrive
    st = OV.fetch_places(z, reader=lambda q: _df(), release_get=Rete(_stac(["2026-11-18.0"])))[1]
    z.attrs["funzioni_sensibili_stato"] = {"overture_scuole": {"stato": "ok", "n": 1, **{k: v for k, v in st.items() if k.startswith("release") and k not in ("release_disponibili",)}},
                                           "ospedali_ministero": {"stato": "ok", "n": 3}}
    (tmp_path / "pipeline_manifest.json").write_text(json.dumps({"altro": 1}), encoding="utf-8")
    assert OV.aggiungi_al_manifest(tmp_path, z) is not None
    m = json.loads((tmp_path / "pipeline_manifest.json").read_text(encoding="utf-8"))
    assert m["altro"] == 1 and m["overture"]["release"] == "2026-11-18.0" and m["overture"]["release_modo"] == "auto" and m["overture"]["release_metodo"] == "stac"
    assert m["overture"]["tema"] == "places" and m["overture"]["fonti"] == ["overture_scuole"]


def test_report_dichiara_release_modo_e_avvisi():
    base = {"stato": "ok", "n": 5, "dati_al": "2026-11-18", "release": "2026-11-18.0"}
    r = RS.overture_release_lines({"overture_scuole": dict(base, release_modo="auto", release_metodo="stac", release_avvisi=[])})
    assert len(r) == 1 and "release 2026-11-18.0" in r[0] and "ultima release scoperta all'esecuzione" in r[0] and "catalogo STAC" in r[0]
    r = RS.overture_release_lines({"overture_scuole": dict(base, release_modo="predefinita", release_avvisi=["non determinabile"])})
    assert "ripiego" in r[0] and r[1].startswith("Avvisi sulla release di Overture: non determinabile")
    r = RS.overture_release_lines({"overture_scuole": dict(base, release_modo="fissa", release_avvisi=["la release fissa X non e tra quelle disponibili"])})
    assert "fissa" in r[0] and "non e tra quelle disponibili" in r[1]
    assert RS.overture_release_lines({"overture_scuole": {"stato": "ok", "n": 5}}) == [] and RS.overture_release_lines(None) == []


def test_report_sens_lines_include_la_release():
    prov = {"ombra": {"stato": "assente", "info": {}, "range": None},
            "sens": {"presente": True, "report": {"ufficiale": 10, "OSM": 0},
                     "stato": {"overture_scuole": {"stato": "ok", "n": 5, "dati_al": "2026-11-18", "release": "2026-11-18.0", "release_modo": "auto", "release_metodo": "stac", "release_avvisi": []}}}}
    assert any("Overture Maps Places, release 2026-11-18.0" in x for x in RS.sens_lines(prov))


def test_parametro_del_notebook_validato():
    import edh_config as CFG
    ns = {k: v for k, v, *_ in CFG.SEZIONI["5b"]["parametri"]} if isinstance(CFG.SEZIONI, dict) else None
    assert ns is not None and ns["OVERTURE_RELEASE"] == "auto"
    for ok in ("auto", "2026-11-18.0", "2026-09-23.1"):
        assert not [e for e in CFG.controlla(dict(ns, OVERTURE_RELEASE=ok, USE_OSM=False), "5b") if "OVERTURE_RELEASE" in e]
    for male in ("ultima", "2026-11-18", 5, None):
        assert [e for e in CFG.controlla(dict(ns, OVERTURE_RELEASE=male, USE_OSM=False), "5b") if "OVERTURE_RELEASE" in e]


def test_notebook_passa_la_release_e_la_scrive_nel_manifest():
    nb = json.loads(open("pipeline_unica_edh.ipynb", encoding="utf-8").read())
    codice = "\n".join("".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code")
    assert "overture_release=OVERTURE_RELEASE" in codice and "OV.aggiungi_al_manifest(OUTDIR, zones)" in codice
    assert 'OVERTURE_RELEASE = "auto"' in codice
