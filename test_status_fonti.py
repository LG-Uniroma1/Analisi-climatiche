# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Lo stato per fonte delle funzioni sensibili ufficiali arriva negli attrs delle zone. Dati sintetici."""
import geopandas as gpd
import pandas as pd
from shapely.geometry import box

import edh_facilities as FA


def _zones():
    return gpd.GeoDataFrame({"zone_id": ["A"]}, geometry=[box(12.4, 41.8, 12.6, 41.95)], crs=4326)


def _csv(tmp_path, nome, lat, lon):
    p = tmp_path / nome
    pd.DataFrame({"lat": [lat], "lon": [lon], "nome": ["X"]}).to_csv(p, index=False)
    return str(p)


def test_load_official_salva_lo_stato_negli_attrs(tmp_path):
    src = [dict(nome="s", path=_csv(tmp_path, "s.csv", 41.89, 12.49), categoria="scuola", name_col="nome")]
    g, st = FA.load_official(src, zones=_zones())
    assert g is not None and g.attrs["stato_fonti"] == st
    assert st["s"]["stato"] == "ok" and st["s"]["n"] == 1


def test_fonte_in_errore_non_blocca_le_altre(tmp_path):
    src = [dict(nome="manca", path=str(tmp_path / "non_esiste.csv"), categoria="scuola"),
           dict(nome="s", path=_csv(tmp_path, "s.csv", 41.89, 12.49), categoria="scuola")]
    g, st = FA.load_official(src, zones=_zones())
    assert g is not None and len(g) == 1
    assert st["manca"]["stato"] == "errore" and st["s"]["stato"] == "ok"
    assert g.attrs["stato_fonti"]["manca"]["stato"] == "errore"


def test_nessun_punto_nell_area_restituisce_none_e_stato_vuoto(tmp_path):
    src = [dict(nome="lontano", path=_csv(tmp_path, "l.csv", 45.0, 9.0), categoria="scuola")]
    g, st = FA.load_official(src, zones=_zones())
    assert g is None and st["lontano"]["stato"] == "vuoto" and st["lontano"]["n"] == 0


def test_enrich_zones_open_porta_lo_stato_nelle_zone(monkeypatch):
    import edh_open_data as O
    import edh_pipeline as P
    monkeypatch.setattr(P, "enrich_zones_socio", lambda zones, census, *a, **k: zones.copy())
    ufficiale = gpd.GeoDataFrame({"categoria": ["scuola"]}, geometry=gpd.points_from_xy([12.5], [41.9]), crs=4326)
    ufficiale.attrs["stato_fonti"] = {"s": {"stato": "ok", "n": 1}}
    census = gpd.GeoDataFrame({"pop_tot": [1.0], "pop_65p": [0.0]}, geometry=[box(12.4, 41.8, 12.6, 41.95)], crs=4326)
    out = O.enrich_zones_open(_zones(), census, use_osm=False, sensitive_official=ufficiale)
    assert out.attrs["funzioni_sensibili_stato"]["s"]["n"] == 1
    out2 = O.enrich_zones_open(_zones(), census, use_osm=False)
    assert "funzioni_sensibili_stato" not in out2.attrs
