# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Test della data di aggiornamento delle fonti ufficiali nel testo del report (edh_report_sections). Dati sintetici."""
import datetime as dt
import pandas as pd
import edh_facilities as F
import edh_report_sections as S


def test_stato_con_data_recente():
    v = {"stato": "ok", "n": 3, "dati_al": "2026-10-01", "eta_giorni": 59, "datata": False}
    assert S._stato_fonte("scuole_mim", v) == "scuole_mim = ok (3 strutture), dati al 01/10/2026"


def test_stato_con_fonte_datata_mostra_l_eta():
    v = {"stato": "ok", "n": 3, "dati_al": "2025-08-06", "eta_giorni": 480, "datata": True}
    t = S._stato_fonte("scuole_mim", v)
    assert t.startswith("scuole_mim = ok (3 strutture), dati al 06/08/2025") and "vecchi di 480 giorni" in t


def test_stato_senza_campo_resta_invariato():
    assert S._stato_fonte("x", {"stato": "ok", "n": 3}) == "x = ok (3 strutture)"
    assert S._stato_fonte("x", "errore") == "x = errore"


def test_stato_con_data_assente_la_dichiara():
    t = S._stato_fonte("x", {"stato": "vuoto", "n": 0, "dati_al": None})
    assert t == "x = vuoto (0 strutture), data di aggiornamento non indicata"


def test_fonte_in_errore_non_mostra_zero_strutture_e_riporta_la_data():
    t = S._stato_fonte("x", {"stato": "errore", "note": ["FileNotFoundError: manca"], "dati_al": "2025-08-06", "datata": False})
    assert "errore" in t and "0 strutture" not in t and t.endswith("dati al 06/08/2025")


def test_dal_caricamento_al_testo_del_report(tmp_path):
    p = tmp_path / "s.csv"
    pd.DataFrame({"lat": [41.9], "lon": [12.5]}).to_csv(p, index=False)
    _, st = F.load_official([dict(path=str(p), categoria="scuola", nome="scuole_mim", dati_al="2025-08-06")], oggi=dt.date(2026, 11, 29))
    prov = {"sens": {"presente": True, "report": {"ufficiale": 1, "OSM": 0, "OSM_duplicati_scartati": 0}, "stato": st}}
    righe = " ".join(S.sens_lines(prov))
    assert "scuole_mim = ok (1 strutture), dati al 06/08/2025" in righe and "vecchi di 480 giorni" in righe
