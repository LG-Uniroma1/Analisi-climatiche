# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Zone da file senza colonna 'name': nessun KeyError, identificativo dalle colonne candidate o Z01, Z02, ..."""
import geopandas as gpd
from shapely.geometry import box

import edh_climate as E
import edh_pipeline as P


def _gpkg(tmp_path, attrs):
    g = gpd.GeoDataFrame(attrs, geometry=[box(12.48, 41.88, 12.49, 41.89), box(12.49, 41.88, 12.50, 41.89)], crs=4326).to_crs(32633)
    p = tmp_path / "zone.gpkg"
    g.to_file(p)
    return p


def test_senza_name_usa_nome_maiuscolo(tmp_path):
    z = P.prepare_zones(str(_gpkg(tmp_path, {"NOME": ["Quartiere A", "Quartiere B"]})), buffer_km=1)
    assert list(z["zone_id"]) == ["Quartiere A", "Quartiere B"]
    assert z.crs.to_epsg() == 4326


def test_senza_colonne_candidate_usa_numerazione(tmp_path):
    z = E.zones_from_file(_gpkg(tmp_path, {"superficie": [1.0, 2.0]}), id_col="name")
    assert list(z["zone_id"]) == ["Z01", "Z02"]


def test_candidata_non_univoca_scartata(tmp_path):
    z = E.zones_from_file(_gpkg(tmp_path, {"name": ["x", "x"], "codice": ["c1", "c2"]}), id_col="name")
    assert list(z["zone_id"]) == ["c1", "c2"]


def test_name_presente_invariato(tmp_path):
    z = E.zones_from_file(_gpkg(tmp_path, {"name": ["Z1", "Z2"]}), id_col="name")
    assert list(z["zone_id"]) == ["Z1", "Z2"]
