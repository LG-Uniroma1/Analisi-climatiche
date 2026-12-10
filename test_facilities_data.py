# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Test della data di aggiornamento delle fonti ufficiali (edh_facilities): dati sintetici, nessun file ufficiale reale."""
import datetime as dt
import pandas as pd
import pytest
import edh_facilities as F

OGGI = dt.date(2026, 11, 29)


def _csv(tmp_path):
    p = tmp_path / "scuole.csv"
    pd.DataFrame({"lat": [41.90, 41.91], "lon": [12.50, 12.51], "nome": ["A", "B"]}).to_csv(p, index=False)
    return str(p)


def test_parse_dati_al_formati():
    assert F.parse_dati_al("2025-08-06") == dt.date(2025, 8, 6)
    assert F.parse_dati_al("06/08/2025") == dt.date(2025, 8, 6)
    assert F.parse_dati_al(dt.datetime(2025, 8, 6, 10, 0)) == dt.date(2025, 8, 6)
    assert F.parse_dati_al(None) is None and F.parse_dati_al("  ") is None
    with pytest.raises(ValueError):
        F.parse_dati_al("agosto 2025")


def test_freshness_eta_e_datata():
    f = F.freshness("2025-08-06", OGGI)
    assert f["eta_giorni"] == 480 and f["datata"] is True and f["dati_al"] == "2025-08-06"
    assert any("480" in n for n in f["note"])
    g = F.freshness("2025-08-06", OGGI, max_eta_giorni=600)
    assert g["datata"] is False and g["note"] == []


def test_freshness_senza_data_e_data_futura():
    assert F.freshness(None, OGGI) == {"dati_al": None, "eta_giorni": None, "datata": None, "note": []}
    f = F.freshness("2027-01-01", OGGI)
    assert f["eta_giorni"] < 0 and f["datata"] is False and any("controllare" in n for n in f["note"])


def test_load_official_registra_la_data(tmp_path):
    gdf, st = F.load_official([dict(path=_csv(tmp_path), categoria="scuola", nome="scuole_mim", dati_al="06/08/2025", name_col="nome")], oggi=OGGI)
    s = st["scuole_mim"]
    assert s["stato"] == "ok" and s["n"] == 2
    assert s["dati_al"] == "2025-08-06" and s["eta_giorni"] == 480 and s["datata"] is True
    assert any("vecchi" in n for n in s["note"])
    assert gdf.attrs["stato_fonti"]["scuole_mim"]["dati_al"] == "2025-08-06"


def test_fonte_recente_non_e_datata(tmp_path):
    _, st = F.load_official([dict(path=_csv(tmp_path), categoria="scuola", nome="s", dati_al="2026-10-01")], oggi=OGGI)
    assert st["s"]["datata"] is False and st["s"]["note"] == []


def test_senza_data_nessuna_nota_nuova(tmp_path):
    _, st = F.load_official([dict(path=_csv(tmp_path), categoria="scuola", nome="s")], oggi=OGGI)
    assert st["s"]["stato"] == "ok" and st["s"]["dati_al"] is None and st["s"]["note"] == []


def test_data_non_valida_non_blocca_la_lettura(tmp_path):
    _, st = F.load_official([dict(path=_csv(tmp_path), categoria="scuola", nome="s", dati_al="boh")], oggi=OGGI)
    assert st["s"]["stato"] == "ok" and st["s"]["n"] == 2 and st["s"]["dati_al"] is None
    assert any("non valida" in n for n in st["s"]["note"])


def test_catalogo_mim_ha_la_data_verificata():
    c = F.CATALOGO["scuole_mim"]
    assert c["dati_al"] == "2025-08-06" and c["anno_scolastico"] == "2024/25" and c["verificato_il"] == "2026-11-29"
    assert F.parse_dati_al(c["dati_al"]) is not None


def test_catalogo_ricovero_salute_coerente_con_edh_salute():
    import edh_salute as SA
    c = F.CATALOGO["ricovero_salute"]
    assert c["dati_al"] == SA.DATI_AL == "2026-10-01" and c["verificato_il"] == "2026-12-07"
    assert F.parse_dati_al(c["dati_al"]) == dt.date(2026, 10, 1)
    fr = F.freshness(c["dati_al"], dt.date(2026, 12, 7))
    assert fr["eta_giorni"] == 67 and fr["datata"] is False and fr["note"] == []
    # ogni voce del catalogo con dati_al deve avere una data leggibile
    assert all(F.parse_dati_al(v["dati_al"]) is not None for v in F.CATALOGO.values() if "dati_al" in v)
