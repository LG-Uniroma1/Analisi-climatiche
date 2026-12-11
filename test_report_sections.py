# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Test sintetici di edh_report_sections: classificazione, assunzioni, stato dei grafici, provenienza di ombra_pct e funzioni sensibili. Nessun dato EDH reale."""
import geopandas as gpd
from docx import Document
from shapely.geometry import box

import edh_report_sections as S

CTX = {"risk": True, "h0": 1995, "h1": 2014, "f0": 2030, "f1": 2049}
INFO = dict(metodo="m", mesi=[6, 7, 8], ore_solari=list(range(10, 19)), giorno=15, n_posizioni_sole=27, risoluzione_m=5.0, min_elev_deg=10.0,
            height_factor=1.0, fonte_altezze="GlobalBuildingAtlas (TUM)", licenza_altezze="CC BY-NC 4.0", n_edifici=120, n_senza_altezza=3)


def _zones(shade=None, lohi=False, sens=None, sens_report=None, sens_status=None):
    z = gpd.GeoDataFrame({"zone_id": ["A", "B"]}, geometry=[box(12.4, 41.8, 12.45, 41.85), box(12.45, 41.8, 12.5, 41.85)], crs=4326)
    if shade is not None:
        z["ombra_pct"] = [20.0, 35.0]
    if lohi:
        z["ombra_pct_lo"], z["ombra_pct_hi"] = [14.0, 28.0], [26.0, 43.0]
    if sens:
        z["funzioni_sensibili"] = [1.0, 0.0]
    if shade:
        z.attrs["ombreggiamento"] = shade
    if sens_report is not None:
        z.attrs["sensitive_report"] = sens_report
    if sens_status is not None:
        z.attrs["funzioni_sensibili_stato"] = sens_status
    return z


def _alltext(doc):
    parts = [p.text for p in doc.paragraphs]
    for t in doc.tables:
        for row in t.rows:
            for c in row.cells:
                parts += [p.text for p in c.paragraphs]
    return "\n".join(parts)


def test_is_composite():
    for v in ("humidex", "heat_index_max", "h_utci_sun_ge32", "wbgt_sun", "h_tmr_sun_ge55", "h_tmr_sun_ge60", "apparent_t", "twb"):
        assert S.is_composite(v)
    for v in ("tmean", "TXx", "heatwave_days", "prcptot", "summer_days", "HDD"):
        assert not S.is_composite(v)


def test_assumptions_for_every_section():
    for k in ("sintesi", "area", "base", "indicatori", "composti", "rischio", "copertura", "formule", "riferimenti", "limiti", "output"):
        assert S.assumptions(k, CTX)
    assert "non calcolata" in S.assumptions("rischio", {"risk": False})[0]
    assert any("1995-2014" in s for s in S.assumptions("area", {"h0": 1995, "h1": 2014, "f0": 2030, "f1": 2049}))


def test_status_values():
    assert "NON TROVATO" in S._status("cmcc", False, False, True, True)
    assert S._status("cmcc", True, True, True, True) == "nel report"
    assert "non passato" in S._status("cmcc", True, False, True, True)
    assert S._status("risk", False, False, False, True) == "rischio non calcolato"
    assert S._status("risk", False, False, True, True) == "NON TROVATO"


def test_provenance_tre_stati_dell_ombra():
    assert S.provenance(None) is None
    assert S.provenance(_zones())["ombra"]["stato"] == "assente"
    z_utente = _zones(shade={"x": 1})
    z_utente.attrs.clear()
    assert S.provenance(z_utente)["ombra"]["stato"] == "utente"
    p = S.provenance(_zones(shade=INFO, lohi=True))
    assert p["ombra"]["stato"] == "edifici" and p["ombra"]["range"] == (14.0, 43.0) and p["ombra"]["info"]["n_edifici"] == 120


def test_assunzioni_ombra_nei_tre_casi():
    for z, attesi in ((_zones(), ("nessuna colonna ombra_pct", "coincidono con quelli al sole", "0% di ombra")),
                      ((lambda g: (g.attrs.clear(), g)[1])(_zones(shade={"x": 1})), ("senza metadati di origine",)),
                      (_zones(shade=INFO, lohi=True), ("edh_shadow", "giugno, luglio, agosto", "10-18", "GlobalBuildingAtlas (TUM)", "CC BY-NC 4.0", "uso commerciale",
                                                      "non è stata verificata con misure indipendenti", "120", "tra 14% e 43%"))):
        txt = " ".join(S.assumptions("composti", {**CTX, "prov": S.provenance(z)}))
        for a in attesi:
            assert a in txt, a
        assert "svf = 0,5" in txt


def test_licenza_senza_nc_non_aggiunge_avviso():
    info = {**INFO, "licenza_altezze": "ODbL 1.0"}
    txt = " ".join(S.assumptions("composti", {**CTX, "prov": S.provenance(_zones(shade=info))}))
    assert "ODbL 1.0" in txt and "commerciale" not in txt


def test_assunzioni_funzioni_sensibili():
    stato = {"scuole_mim": {"stato": "ok", "n": 4}, "ricovero_salute": {"stato": "vuoto", "n": 0}}
    txt = " ".join(S.assumptions("rischio", {**CTX, "prov": S.provenance(_zones(sens=True, sens_report={"ufficiale": 4, "OSM": 2, "OSM_duplicati_scartati": 1}, sens_status=stato))}))
    for a in ("4 strutture da elenchi ufficiali", "2 da OpenStreetMap", "1 punti OSM scartati", "scuole_mim = ok (4 strutture)", "ricovero_salute = vuoto", "non prova l'assenza"):
        assert a in txt, a
    assert "senza registro delle fonti" in " ".join(S.assumptions("rischio", {**CTX, "prov": S.provenance(_zones(sens=True))}))
    assert "colonna assente" in " ".join(S.assumptions("rischio", {**CTX, "prov": S.provenance(_zones())}))
    assert "non registrato" in " ".join(S.assumptions("rischio", {**CTX, "prov": S.provenance(_zones(sens=True, sens_report={"ufficiale": 1, "OSM": 0}))}))


def test_fonte_in_errore_mostra_la_nota_e_non_un_conteggio_zero():
    stato = {"manca": {"stato": "errore", "note": ["FileNotFoundError: s.csv"]}, "s": {"stato": "ok", "n": 2}, "senza_nota": {"stato": "errore", "note": []}}
    txt = " ".join(S.assumptions("rischio", {**CTX, "prov": S.provenance(_zones(sens=True, sens_report={"ufficiale": 2, "OSM": 0}, sens_status=stato))}))
    assert "manca = errore (FileNotFoundError: s.csv)" in txt and "s = ok (2 strutture)" in txt and "senza_nota = errore." in txt
    assert "manca = errore (0" not in txt


def test_senza_prov_o_senza_rischio_le_assunzioni_non_cambiano():
    assert S.assumptions("composti", CTX) == S.assumptions("composti", {**CTX, "prov": None})
    p = S.provenance(_zones(shade=INFO))
    assert S.assumptions("rischio", {"risk": False, "prov": p}) == S.assumptions("rischio", {"risk": False})


def test_tabella_provenienza_e_limiti_nel_documento():
    ctx = {**CTX, "prov": S.provenance(_zones(shade=INFO, sens=True, sens_report={"ufficiale": 4, "OSM": 2}))}
    doc = Document()
    S.add_provenance_coverage(doc, ctx)
    S.add_provenance_limits(doc, ctx)
    txt = _alltext(doc)
    for a in ("Ombreggiamento (ombra_pct)", "calcolato dagli edifici", "4 da elenchi ufficiali + 2 da OpenStreetMap", "Ombreggiamento da edifici (edh_shadow)", "Funzioni sensibili (elenchi ufficiali e OpenStreetMap)", "Terreno piano"):
        assert a in txt, a
    vuoto = Document()
    S.add_provenance_coverage(vuoto, {}); S.add_provenance_limits(vuoto, {})
    assert not vuoto.tables and not [p for p in vuoto.paragraphs if p.text]
    solo_assente = Document()
    S.add_provenance_limits(solo_assente, {"prov": S.provenance(_zones())})
    assert "Terreno piano" not in _alltext(solo_assente)
