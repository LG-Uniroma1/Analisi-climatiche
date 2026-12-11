# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""edh_pesi_modello: tabella unica dei pesi del modello con quote normalizzate. La stessa tabella e nella configurazione del notebook e nel report. Dati finti, nessuna rete."""
import copy

import pandas as pd
import pytest
from docx import Document

import edh_config as CFG
import edh_pesi_modello as PW
import edh_rischio_sottoindici as RM
from test_report_sottoindici import ctx  # noqa: F401  (fixture: report sintetico con il modello multi)


def _ns(**mod):
    ns = {"SHADE_SOURCE": "gba", "AOI_MODE": "coordinate"}
    CFG.completa(ns)
    ns.update(mod)
    return ns


def _riga(t, parametro):
    t = PW.tabella_testo(t) if t["Quota normalizzata"].map(lambda x: not isinstance(x, str)).any() else t
    r = t[t["Parametro"] == parametro]
    assert len(r) >= 1, parametro
    return r.iloc[0]


def test_quote_di_E_V_H_e_servizi_con_i_valori_predefiniti():
    t = PW.tabella_da_namespace(_ns())
    assert _riga(t, "PESO_E_DENSITA")["Quota normalizzata"] == "0,5 / 1,05 = 47,6 %"
    assert _riga(t, "PESO_E_FUNZIONI_SENSIBILI")["Quota normalizzata"] == "0,5 / 1,05 = 47,6 %"
    assert _riga(t, "MOBILITA_PESO_E")["Quota normalizzata"] == "0,05 / 1,05 = 4,8 %"
    assert _riga(t, "PESO_V_ANZIANI")["Quota normalizzata"] == "0,35 / 1,1 = 31,8 %"
    assert _riga(t, "MOBILITA_PESO_V")["Quota normalizzata"] == "0,1 / 1,1 = 9,1 %"
    assert _riga(t, "PESO_SI_CALDO_DIURNO")["Quota normalizzata"] == "0,6 / 1 = 60,0 %"
    assert _riga(t, "PESO_SI_CALDO_NOTTURNO")["Quota normalizzata"] == "0,4 / 1 = 40,0 %"
    assert _riga(t, "PESO_CAT_OSPEDALE")["Quota normalizzata"] == "1,5 / 4 = 37,5 %"
    assert _riga(t, "PESO_CAT_SCUOLA")["Quota normalizzata"] == "1 / 4 = 25,0 %"
    assert _riga(t, "PESO_CAT_STRUTTURA_ANZIANI")["Quota normalizzata"] == "1,5 / 4 = 37,5 %"
    assert _riga(t, "PESI_METODO")["Peso"] in ("preimpostati", "") or "preimpostati" in " ".join(map(str, _riga(t, "PESI_METODO")))


def test_le_quote_di_ogni_gruppo_sommano_100():
    t = PW.tabella_da_namespace(_ns())
    for gruppo, sub in t.groupby("Gruppo", sort=False):
        q = [float(x.split("=")[1].replace("%", "").replace(",", ".")) for x in sub["Quota normalizzata"] if "=" in str(x)]
        if q:
            assert sum(q) == pytest.approx(100.0, abs=0.35), gruppo


def test_mobilita_fuori_dal_rischio_esclude_le_voci_di_mobilita_da_E_e_V():
    t = PW.tabella_da_namespace(_ns(MOBILITA_NEL_RISCHIO=False))
    assert _riga(t, "MOBILITA_PESO_E")["Quota normalizzata"].endswith("= 0,0 %") and "esclusa" in str(_riga(t, "MOBILITA_PESO_E")["Nota"])
    assert _riga(t, "PESO_E_DENSITA")["Quota normalizzata"] == "0,5 / 1 = 50,0 %"
    assert _riga(t, "PESO_V_ANZIANI")["Quota normalizzata"] == "0,35 / 1 = 35,0 %"


def test_cambiando_un_peso_cambia_la_quota():
    t = PW.tabella_da_namespace(_ns(PESO_E_DENSITA=1.0))
    assert _riga(t, "PESO_E_DENSITA")["Quota normalizzata"] == "1 / 1,55 = 64,5 %"


def test_tabella_da_namespace_coincide_con_quella_da_config_del_modello():
    ns = _ns(PESO_V_VERDE=0.5, PESO_CAT_SCUOLA=2.0)
    cfg = RM.da_namespace(ns)
    a = PW.tabella_da_namespace(ns)
    b = PW.tabella_pesi_modello(cfg, ns["PESI_METODO"])
    pd.testing.assert_frame_equal(a.reset_index(drop=True), b.reset_index(drop=True))


def test_report_elenca_la_stessa_tabella_della_configurazione(ctx):  # noqa: F811
    risk = ctx["multi"]["risk"] if isinstance(ctx["multi"], dict) else ctx["multi"]
    cfg = risk.attrs["config_preimpostata"]
    atteso = PW.tabella_testo(PW.tabella_pesi_modello(cfg, risk.attrs["pesi_metodo"].get("metodo", "preimpostati")))
    righe = ["\t".join(c.text for c in r.cells) for tb in Document(ctx["pm"]).tables for r in tb.rows]
    celle = {c.text for tb in Document(ctx["pm"]).tables for r in tb.rows for c in r.cells}
    for _, r in atteso.iterrows():
        assert str(r["Voce"]) in celle, r["Voce"]
        assert str(r["Parametro"]) not in celle, r["Parametro"]   # i nomi grezzi dei parametri restano solo nel notebook e in Excel (11/12/2026)
        if str(r["Quota normalizzata"]).strip():
            assert str(r["Quota normalizzata"]) in celle, r["Quota normalizzata"]
    assert righe


def test_applica_pesi_mostra_la_tabella_con_le_quote(capsys):
    ns = _ns()
    CFG.applica(ns, "pesi")
    out = capsys.readouterr().out
    assert "Pesi del modello" in out and "47,6 %" in out and "PESO_E_DENSITA" in out


def test_ogni_parametro_dei_pesi_e_nella_tabella_o_dichiarato_fuori():
    t = PW.tabella_da_namespace(_ns())
    presenti = set(t["Parametro"])
    for n in CFG.nomi("pesi"):
        if n in ("PESI_INDICATORI", "PESI_MOBILITA"):
            assert any(str(p).startswith(n + "[") for p in presenti), n
        else:
            assert n in presenti, n
