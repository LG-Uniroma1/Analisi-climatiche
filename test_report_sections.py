"""Test sintetici di edh_report_sections: classificazione, assunzioni, stato dei grafici. Nessun dato EDH reale."""
import edh_report_sections as S


def test_is_composite():
    for v in ("humidex", "heat_index_max", "h_utci_sun_ge32", "wbgt_sun", "h_tmr_sun_ge60", "apparent_t", "twb"):
        assert S.is_composite(v)
    for v in ("tmean", "TXx", "heatwave_days", "prcptot", "summer_days", "HDD"):
        assert not S.is_composite(v)


def test_assumptions_for_every_section():
    for k in ("sintesi", "area", "base", "indicatori", "composti", "rischio", "copertura", "formule", "riferimenti", "limiti", "output"):
        assert S.assumptions(k, {"risk": True, "h0": 1995, "h1": 2014, "f0": 2030, "f1": 2049})
    assert "non calcolata" in S.assumptions("rischio", {"risk": False})[0]
    assert any("1995-2014" in s for s in S.assumptions("area", {"h0": 1995, "h1": 2014, "f0": 2030, "f1": 2049}))


def test_status_values():
    assert "NON TROVATO" in S._status("cmcc", False, False, True, True)
    assert S._status("cmcc", True, True, True, True) == "nel report"
    assert "non passato" in S._status("cmcc", True, False, True, True)
    assert S._status("risk", False, False, False, True) == "rischio non calcolato"
    assert S._status("risk", False, False, True, True) == "NON TROVATO"
