# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import Point, box

import edh_salute as S

XLSX = S.FILE_DEFAULT
ROMA = "058091"
skip_file = pytest.mark.skipif(not Path(XLSX).exists(), reason="file del Ministero assente in data/salute")
NAN = float("nan")


def _geo(q):
    return [{"lat": 41.9, "lon": 12.5}]


def _ov(rows):
    return gpd.GeoDataFrame({"nome": [r[0] for r in rows], "overture_id": [f"id{i}" for i in range(len(rows))]},
                            geometry=[Point(r[1], r[2]) for r in rows], crs=4326)


@skip_file
def test_load_roma():
    d = S.load_ricoveri(XLSX, ROMA)
    assert len(d) >= 80 and set(d["istat"]) == {ROMA}
    assert {"struttura", "presidio"} >= set(d["livello"])
    assert len(S.load_ricoveri(XLSX, [ROMA, "001272"])) > len(d)


def test_formato_inatteso(tmp_path):
    p = tmp_path / "x.xlsx"
    pd.DataFrame({"a": [1]}).to_excel(p, index=False)
    with pytest.raises(ValueError):
        S.load_ricoveri(p)


def test_nomi_e_indirizzi():
    assert S.normalizza_indirizzo("VIA  CIPRO ,2") == "VIA CIPRO, 2"
    assert S.somiglianza_nome("OSPEDALE SAN CARLO DI NANCY", "Ospedale San Carlo di Nancy") > 0.9
    assert S.somiglianza_nome("CASA DI CURA SANATRIX", "Studio dentistico Rossi") < 0.45
    assert S.somiglianza_nome("OSPEDALE PEDIATRICO BAMBINO GESU`", "Ospedale Pediatrico Bambino Gesù") == 1.0


def test_pulisci_indirizzo():
    assert S.pulisci_indirizzo("VIA G. G. PORRO 5") == "VIA PORRO 5"
    assert S.pulisci_indirizzo("VIA ALESSANDRO MAGNO, 382-388A") == "VIA ALESSANDRO MAGNO 382"
    assert S.pulisci_indirizzo("VIA ALESSANDRO MAGNO, 382-388A", civico=False) == "VIA ALESSANDRO MAGNO"
    assert S.pulisci_indirizzo("via.c.correnti 6") == "VIA CORRENTI 6"
    assert S.pulisci_indirizzo("VIA E. DE' OSSO', 6") == "VIA DE' OSSO' 6"
    assert S.pulisci_indirizzo("VIA DEI BUONVISI,50") == "VIA DEI BUONVISI 50"
    assert S.pulisci_indirizzo("VIA 4 NOVEMBRE 10") == "VIA 4 NOVEMBRE 10"
    assert S.nome_pulito("OSPEDALE BAMBINO GESU` S.P.A.") == "OSPEDALE BAMBINO GESU'"


def test_geocodifica_con_ripiego():
    def g(q):
        if q.startswith("VIA PORRO 5") or q.startswith("OSPEDALE ALFA") or q.startswith("VIA ROSSI,"):
            return [{"lat": 41.9, "lon": 12.5}]
        return []
    df = pd.DataFrame([{"nome": "A", "indirizzo": "VIA G. G. PORRO 5", "cap": "00100", "comune": "Roma"},
                       {"nome": "OSPEDALE ALFA", "indirizzo": "VIA INESISTENTE 1", "cap": "00100", "comune": "Roma"},
                       {"nome": "C", "indirizzo": "VIA ROSSI 7", "cap": "00100", "comune": "Roma"},
                       {"nome": "D", "indirizzo": "VIA NULLA 3", "cap": "00100", "comune": "Roma"}])
    out, info = S.geocodifica_con_ripiego(df, geocoder=g)
    assert list(out["geo_metodo"]) == ["indirizzo_pulito", "nome", "via", None]
    assert info["n_geocodificate"] == 3 and info["n_geocodifica_falliti"] == 1
    assert info["metodi_geocodifica"] == {"indirizzo_pulito": 1, "nome": 1, "via": 1}


def test_confronto_esiti():
    uff = pd.DataFrame([{"nome": "CASA DI CURA QUISISANA", "lat": 41.9, "lon": 12.5, "tipo": "t"},
                        {"nome": "OSPEDALE CRISTO RE", "lat": 41.8, "lon": 12.4, "tipo": "t"},
                        {"nome": "CASA DI CURA SANATRIX", "lat": NAN, "lon": NAN, "tipo": "t"}])
    ov = _ov([("Clinica Quisisana", 12.5, 41.9005), ("Studio medico Bianchi", 12.4, 41.8)])
    e, non = S.confronta_overture(uff, ov)
    assert list(e["status"]) == ["confermato", "solo_geocodifica", "non_localizzato"]
    assert e["overture_id"].iloc[0] == "id0" and pd.isna(e["overture_nome"].iloc[1]) and non == 1   # pandas 3: il valore mancante e nan, non None
    assert e["lat_finale"].iloc[1] == 41.8 and not e["duplicato_ministero"].any()
    e2, non2 = S.confronta_overture(uff, None)
    assert list(e2["status"]) == ["solo_geocodifica", "solo_geocodifica", "non_localizzato"] and non2 == 0


def test_confermato_per_nome():
    uff = pd.DataFrame([{"nome": "OSPEDALE PEDIATRICO BAMBINO GESU", "lat": NAN, "lon": NAN, "tipo": "t"}])
    ov = _ov([("Ospedale Pediatrico Bambino Gesù", 12.46, 41.89), ("Fisiogroup Roma", 12.5, 41.9)])
    e, non = S.confronta_overture(uff, ov)
    assert e["status"].iloc[0] == "confermato_per_nome" and e["lat_finale"].iloc[0] == 41.89 and non == 1


def test_da_verificare_richiede_nome_in_parte_simile():
    uff = pd.DataFrame([{"nome": "Clinica Specialistica Assunzione Gemelli", "lat": 41.9, "lon": 12.5, "tipo": "t"},
                        {"nome": "AURELIA HOSPITAL", "lat": 41.8, "lon": 12.4, "tipo": "t"}])
    ov = _ov([("Casa di Cura Assunzione di Maria Santissima", 12.5, 41.9 + 21 / 111195),
              ("Nursing Home Villa Luisa", 12.4, 41.8 + 15 / 111195)])
    e, _ = S.confronta_overture(uff, ov)
    assert list(e["status"]) == ["da_verificare", "solo_geocodifica"]
    assert e["overture_nome"].iloc[0].startswith("Casa di Cura Assunzione") and pd.isna(e["overture_nome"].iloc[1])   # pandas 3: nan, non None
    assert e["lat_finale"].iloc[0] == 41.9


def test_nome_identico_entro_un_km():
    uff = pd.DataFrame([{"nome": "OSPEDALE SAN CARLO DI NANCY", "lat": 41.9, "lon": 12.5, "tipo": "t"}])
    lat_ov = 41.9 + 469 / 111195
    ov = _ov([("Nursing Home Villa Luisa", 12.5, 41.9 + 15 / 111195), ("Ospedale San Carlo Di Nancy", 12.5, lat_ov)])
    e, non = S.confronta_overture(uff, ov)
    assert e["status"].iloc[0] == "confermato" and e["overture_nome"].iloc[0] == "Ospedale San Carlo Di Nancy"
    assert e["lat_finale"].iloc[0] == lat_ov and non == 1
    lontano = _ov([("Ospedale San Carlo Di Nancy", 12.5, 41.9 + 1500 / 111195)])
    assert S.confronta_overture(uff, lontano)[0]["status"].iloc[0] == "solo_geocodifica"


def test_riuso_e_duplicati():
    gesu = {"nome": "OSPEDALE PEDIATRICO BAMBINO GESU`", "lat": 41.9, "lon": 12.5, "tipo": "t"}
    uff = pd.DataFrame([gesu, dict(gesu)])
    e, non = S.confronta_overture(uff, _ov([("Ospedale Pediatrico Bambino Gesù", 12.5, 41.9 + 80 / 111195)]))
    assert list(e["status"]) == ["confermato", "confermato"] and list(e["duplicato_ministero"]) == [True, True] and non == 0
    e2, _ = S.confronta_overture(uff, _ov([("Ospedale Pediatrico Bambino Gesù", 12.5, 41.9 + 80 / 111195),
                                            ("Ospedale Pediatrico Bambino Gesù", 12.5, 41.9 + 120 / 111195)]))
    assert e2["overture_id"].nunique() == 2 and not e2["duplicato_ministero"].any()
    sim_bassa = pd.DataFrame([{"nome": "CASA DI CURA ALFA", "lat": 41.9, "lon": 12.5, "tipo": "t"}] * 2)
    e3, _ = S.confronta_overture(sim_bassa, _ov([("Clinica Alfa Beta", 12.5, 41.9)]))
    assert e3["status"].iloc[0] == "confermato" and e3["status"].iloc[1] == "solo_geocodifica"


def test_geo_sospette():
    def riga(c, ind, dlat=0.0):
        return {"codice": c, "indirizzo": ind, "lat": 41.9 + dlat, "lon": 12.5}
    lontano = {"codice": "3", "indirizzo": "VIA ROMA 1", "lat": 41.5, "lon": 12.0}
    f = S.flag_geo_sospette(pd.DataFrame([riga("1", "VIA AURELIA 275"), riga("2", "VIA AURELIA 860", 10 / 111195), lontano]))
    assert list(f) == [True, True, False]
    vicini = S.flag_geo_sospette(pd.DataFrame([riga("1", "VIA AURELIA 275"), riga("2", "VIA AURELIA 277", 10 / 111195)]))
    assert not vicini.any()
    stesso_indirizzo = S.flag_geo_sospette(pd.DataFrame([riga("1", "VIA AURELIA 275"), riga("2", "VIA AURELIA 275")]))
    assert not stesso_indirizzo.any()
    via_diversa = S.flag_geo_sospette(pd.DataFrame([riga("1", "VIA AURELIA 275"), riga("2", "VIA CIPRO 4", 10 / 111195)]))
    assert via_diversa.all()
    stesso_codice = S.flag_geo_sospette(pd.DataFrame([riga("1", "VIA X 5"), riga("1", "VIA Y 9")]))
    assert not stesso_codice.any()


def test_xlsx_sintetico_pipeline(tmp_path):
    righe = [("1", "OSPEDALE SAN CARLO DI NANCY", "VIA AURELIA 275"), ("2", "AURELIA HOSPITAL", "VIA AURELIA 860"),
             ("3", "OSPEDALE PEDIATRICO BAMBINO GESU`", "PIAZZA S.ONOFRIO 4"), ("4", "OSPEDALE PEDIATRICO BAMBINO GESU`", "PIAZZA S.ONOFRIO 4")]
    d = pd.DataFrame({"Codice struttura": [r[0] for r in righe], "Denominazione struttura": [r[1] for r in righe], "Indirizzo": [r[2] for r in righe],
                      "CAP": "00100", "Comune": "Roma", "Codice Comune": ROMA, "Sigla provincia": "RM", "Descrizione tipo struttura": "t"})
    p = tmp_path / "r.xlsx"
    d.to_excel(p, index=False, startrow=1)

    def geo(q):
        if "275" in q or "860" in q:
            return [{"lat": 41.9 + (10 / 111195 if "860" in q else 0), "lon": 12.5}]
        return [{"lat": 41.8, "lon": 12.4}]
    ov = gpd.GeoDataFrame({"categoria": ["ospedale"] * 4, "nome": ["Ospedale San Carlo Di Nancy", "Nursing Home Villa Luisa", "Ospedale Pediatrico Bambino Gesù", "Studio"],
                           "overture_id": list("abcd")},
                          geometry=[Point(12.5, 41.9 + 469 / 111195), Point(12.5, 41.9), Point(12.4, 41.8 + 80 / 111195), Point(12.4, 41.8)], crs=4326)
    gdf, st = S.ospedali_ufficiali(ROMA, overture=ov, path=p, geocoder=geo, oggi="2026-11-29")
    assert st["stato"] == "ok" and st["n"] == 2 and st["n_duplicati_ministero"] == 2
    assert list(gdf["nome"]) == ["OSPEDALE SAN CARLO DI NANCY", "OSPEDALE PEDIATRICO BAMBINO GESU`"]
    assert list(gdf["esito_confronto"]) == ["confermato", "confermato"] and not gdf["geo_sospetta"].any()
    assert st["geo_sospette"] == ["AURELIA HOSPITAL"] and st["n_sospette_escluse"] == 1 and len(st["duplicati_scartati"]) == 1
    assert st["da_verificare"] == [] and st["n_overture_non_abbinati"] == 2
    g2, s2 = S.ospedali_ufficiali(ROMA, overture=ov, path=p, geocoder=geo, include_sospette=True, dedupe=False)
    assert s2["n"] == 4 and list(g2["geo_sospetta"]) == [False, True, False, False] and s2["n_sospette_escluse"] == 0
    assert "sospette" in g2["fonte_dato"].iloc[1]


@skip_file
def test_ospedali_ufficiali_roma():
    gdf, st = S.ospedali_ufficiali(ROMA, geocoder=_geo, include_sospette=True, oggi="2026-11-29")
    assert st["stato"] == "ok" and st["dati_al"] == "2026-10-01" and st["eta_giorni"] == 59 and st["datata"] is False
    assert gdf.crs.to_epsg() == 4326 and set(gdf["categoria"]) == {"ospedale"}
    assert st["confronto_overture"]["solo_geocodifica"] == len(gdf) and st["non_localizzate"] == []
    assert any("non eseguito" in n for n in st["note"])


@skip_file
def test_overture_conferma_e_zone():
    ov = gpd.GeoDataFrame({"categoria": ["ospedale", "scuola"], "nome": ["Ospedale Oftalmico", "Scuola X"], "overture_id": ["o1", "s1"]},
                          geometry=[Point(12.5, 41.9), Point(12.5, 41.9)], crs=4326)
    zone = gpd.GeoDataFrame({"zone_id": [1]}, geometry=[box(12.49, 41.89, 12.51, 41.91)], crs=4326)
    gdf, st = S.ospedali_ufficiali(ROMA, zones=zone, overture=ov, geocoder=_geo)
    assert st["confronto_overture"]["confermato"] + st["confronto_overture"]["da_verificare"] >= 1
    assert st["n_overture_non_abbinati"] == 0 and "esito_confronto" in gdf.columns


@skip_file
def test_non_localizzate_nello_stato():
    gdf, st = S.ospedali_ufficiali(ROMA, geocoder=lambda q: [], oggi="2026-11-29")
    assert gdf is None and st["stato"] == "vuoto"
    assert len(st["non_localizzate"]) > 50 and st["confronto_overture"]["non_localizzato"] == st["n_geocodifica_falliti"]


def test_comune_senza_strutture_e_errore():
    if Path(XLSX).exists():
        gdf, st = S.ospedali_ufficiali("999999", geocoder=_geo)
        assert gdf is None and st["stato"] == "vuoto"
    gdf, st = S.ospedali_ufficiali(ROMA, path="/non/esiste.xlsx")
    assert gdf is None and st["stato"] == "errore" and st["note"]


@skip_file
def test_tetto_geocodifica():
    gdf, st = S.ospedali_ufficiali(ROMA, geocoder=_geo, max_rows=5)
    assert gdf is None and st["stato"] == "errore"
