# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Il report separa le strutture Overture dagli elenchi ufficiali (merge_sensitive le conta tutte come 'ufficiali'). Dati sintetici, nessun documento Word."""
import edh_report_sections as S

ST = {"ospedali_ministero": {"stato": "ok", "n": 40, "dati_al": "2026-10-01", "datata": False, "eta_giorni": 59},
      "overture_scuole": {"stato": "ok", "n": 496, "dati_al": "2026-11-18", "datata": False},
      "overture_anziani": {"stato": "ok", "n": 59, "dati_al": "2026-11-18", "datata": False}}
REP = {"ufficiale": 595, "OSM": 12, "OSM_duplicati_scartati": 3}


def _prov(rep=REP, stato=ST):
    return {"ombra": {"stato": "assente", "info": {}, "range": None}, "sens": {"presente": True, "report": rep, "stato": stato}}


class _Run:
    bold = False


class _Par:
    def __init__(self, doc):
        self.doc = doc

    def add_run(self, t):
        self.doc.testi.append(t)
        return _Run()


class _Doc:
    def __init__(self):
        self.testi = []

    def add_paragraph(self, t="", style=None):
        self.testi.append(t)
        return _Par(self)


def test_overture_e_separata_dagli_elenchi_ufficiali():
    out = S.sens_lines(_prov())
    assert out[0].startswith("Funzioni sensibili: 40 strutture da elenchi ufficiali, 555 da Overture Maps Places (non è un elenco ufficiale")
    assert "12 da OpenStreetMap" in out[0] and "3 punti OSM scartati" in out[0]
    assert out[1].startswith("Stato per fonte: ") and "overture_scuole = ok (496 strutture), dati al 18/11/2026" in out[1] and "ospedali_ministero = ok (40 strutture), dati al 01/10/2026" in out[1]


def test_senza_overture_il_testo_resta_quello_di_prima():
    st = {"mim": {"stato": "ok", "n": 5}}
    out = S.sens_lines(_prov({"ufficiale": 5, "OSM": 2, "OSM_duplicati_scartati": 1}, st))
    assert out[0] == "Funzioni sensibili: 5 strutture da elenchi ufficiali, 2 da OpenStreetMap (ripiego, licenza ODbL), 1 punti OSM scartati perché duplicati di strutture ufficiali."
    assert out[1].startswith("Stato per fonte ufficiale: mim = ok (5 strutture)")


def test_overture_in_errore_non_e_contata():
    st = dict(ST, overture_scuole={"stato": "errore", "note": ["rete assente"]}, overture_anziani={"stato": "vuoto", "n": 0})
    assert S._overture_n(st) == 0
    assert "da Overture" not in S.sens_lines(_prov({"ufficiale": 40, "OSM": 0}, st))[0]
    assert S._overture_n(None) == 0 and S._overture_n({"overture": {"stato": "errore"}}) == 0


def test_sintesi_nella_tabella_di_provenienza():
    assert S._sens_status(_prov()) == "40 da elenchi ufficiali + 555 da Overture Maps + 12 da OpenStreetMap"
    assert S._sens_status(_prov({"ufficiale": 7, "OSM": 1}, {"mim": {"stato": "ok", "n": 7}})) == "7 da elenchi ufficiali + 1 da OpenStreetMap"


def test_overture_non_supera_il_totale_registrato():
    assert S._split_ufficiali({"ufficiale": 100}, {"overture_scuole": {"stato": "ok", "n": 496}}) == (0, 100)


def test_limiti_con_overture_e_ministero():
    d = _Doc()
    S.add_provenance_limits(d, {"prov": _prov()})
    t = " | ".join(d.testi)
    assert "Overture Maps e OpenStreetMap" in t and "non è un elenco ufficiale" in t and "elenco del Ministero della Salute" in t and "nome atipico" in t
    d2 = _Doc()
    S.add_provenance_limits(d2, {"prov": _prov({"ufficiale": 5, "OSM": 0}, {"mim": {"stato": "ok", "n": 5}})})
    t2 = " | ".join(d2.testi)
    assert "elenchi ufficiali e OpenStreetMap" in t2 and "Overture" not in t2
