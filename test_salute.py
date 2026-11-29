from pathlib import Path

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import Point, box

import edh_salute as S

XLSX = S.FILE_DEFAULT
ROMA = "058091"
pytestmark = pytest.mark.skipif(not Path(XLSX).exists(), reason="file del Ministero assente in data/salute")


def _geo(q):
    return [{"lat": 41.9, "lon": 12.5}]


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


def test_confronto_esiti():
    uff = pd.DataFrame([{"nome": "CASA DI CURA QUISISANA", "lat": 41.9, "lon": 12.5, "tipo": "t"},
                        {"nome": "OSPEDALE CRISTO RE", "lat": 41.8, "lon": 12.4, "tipo": "t"},
                        {"nome": "CASA DI CURA SANATRIX", "lat": float("nan"), "lon": float("nan"), "tipo": "t"}])
    ov = gpd.GeoDataFrame({"nome": ["Clinica Quisisana", "Studio medico Bianchi"], "overture_id": ["a", "b"]},
                          geometry=[Point(12.5, 41.9005), Point(12.4, 41.8)], crs=4326)
    e, non = S.confronta_overture(uff, ov)
    assert list(e["status"]) == ["confermato", "solo_geocodifica", "non_localizzato"]
    assert e["overture_id"].iloc[0] == "a" and non == 1
    e2, non2 = S.confronta_overture(uff, None)
    assert list(e2["status"]) == ["solo_geocodifica", "solo_geocodifica", "non_localizzato"] and non2 == 0


def test_ospedali_ufficiali_roma():
    gdf, st = S.ospedali_ufficiali(ROMA, geocoder=_geo, oggi="2026-11-29")
    assert st["stato"] == "ok" and st["dati_al"] == "2026-10-01" and st["eta_giorni"] == 59 and st["datata"] is False
    assert gdf.crs.to_epsg() == 4326 and set(gdf["categoria"]) == {"ospedale"}
    assert st["confronto_overture"]["solo_geocodifica"] == len(gdf)
    assert any("non eseguito" in n for n in st["note"])


def test_overture_conferma_e_zone():
    ov = gpd.GeoDataFrame({"categoria": ["ospedale", "scuola"], "nome": ["Ospedale Oftalmico", "Scuola X"], "overture_id": ["o1", "s1"]},
                          geometry=[Point(12.5, 41.9), Point(12.5, 41.9)], crs=4326)
    zone = gpd.GeoDataFrame({"zone_id": [1]}, geometry=[box(12.49, 41.89, 12.51, 41.91)], crs=4326)
    gdf, st = S.ospedali_ufficiali(ROMA, zones=zone, overture=ov, geocoder=_geo)
    assert st["confronto_overture"]["confermato"] == 1
    assert st["n_overture_non_abbinati"] == 0
    assert "confermato" in set(gdf["esito_confronto"])


def test_comune_senza_strutture_e_errore():
    gdf, st = S.ospedali_ufficiali("999999", geocoder=_geo)
    assert gdf is None and st["stato"] == "vuoto"
    gdf, st = S.ospedali_ufficiali(ROMA, path="/non/esiste.xlsx")
    assert gdf is None and st["stato"] == "errore" and st["note"]


def test_tetto_geocodifica():
    gdf, st = S.ospedali_ufficiali(ROMA, geocoder=_geo, max_rows=5)
    assert gdf is None and st["stato"] == "errore"
