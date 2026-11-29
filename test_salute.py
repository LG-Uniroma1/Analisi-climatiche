from pathlib import Path

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import Point, box

import edh_salute as S

XLSX = S.FILE_DEFAULT
ROMA = "058091"
skip_file = pytest.mark.skipif(not Path(XLSX).exists(), reason="file del Ministero assente in data/salute")


def _geo(q):
    return [{"lat": 41.9, "lon": 12.5}]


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
                        {"nome": "CASA DI CURA SANATRIX", "lat": float("nan"), "lon": float("nan"), "tipo": "t"}])
    ov = gpd.GeoDataFrame({"nome": ["Clinica Quisisana", "Studio medico Bianchi"], "overture_id": ["a", "b"]},
                          geometry=[Point(12.5, 41.9005), Point(12.4, 41.8)], crs=4326)
    e, non = S.confronta_overture(uff, ov)
    assert list(e["status"]) == ["confermato", "da_verificare", "non_localizzato"]
    assert e["overture_id"].iloc[0] == "a" and e["overture_nome"].iloc[1] == "Studio medico Bianchi" and non == 0
    assert e["lat_finale"].iloc[1] == 41.8
    e2, non2 = S.confronta_overture(uff, None)
    assert list(e2["status"]) == ["solo_geocodifica", "solo_geocodifica", "non_localizzato"] and non2 == 0


def test_confermato_per_nome():
    uff = pd.DataFrame([{"nome": "OSPEDALE PEDIATRICO BAMBINO GESU", "lat": float("nan"), "lon": float("nan"), "tipo": "t"}])
    ov = gpd.GeoDataFrame({"nome": ["Ospedale Pediatrico Bambino Gesù", "Fisiogroup Roma"], "overture_id": ["o1", "o2"]},
                          geometry=[Point(12.46, 41.89), Point(12.5, 41.9)], crs=4326)
    e, non = S.confronta_overture(uff, ov)
    assert e["status"].iloc[0] == "confermato_per_nome" and e["lat_finale"].iloc[0] == 41.89 and non == 1


@skip_file
def test_ospedali_ufficiali_roma():
    gdf, st = S.ospedali_ufficiali(ROMA, geocoder=_geo, oggi="2026-11-29")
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
