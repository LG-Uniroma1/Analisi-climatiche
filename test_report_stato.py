# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Test di edh_report_stato: testi di stato condizionali all'esito reale (rapporto ERA5, QDM) e avvertenza sul bias; sezione quota senza QDM e legenda dei segni."""
import numpy as np
import pandas as pd
import pytest
from docx import Document

import edh_quota_serie as QS
import edh_report_limiti as LIM
import edh_report_stato as ST
import edh_validazione as V
from test_report_limiti import _ds_lungo


@pytest.fixture(scope="module")
def rapporto():
    rif = _ds_lungo(0.0, 1)
    mod = rif + 0.8
    mod["rr"] = rif["rr"]
    return V.valida(mod, rif, etichette={"area": "Roma (prova)", "riferimento": "ERA5", "finestra_validata": "2005-2014", "anni_validati": 10}, giornalieri=True)


def test_copertina_senza_rapporto_non_dice_dati_reali_ne_non_validati_in_modo_fisso():
    t = ST.riquadro_copertina(LIM.prepara(None, [], qdm=False))
    assert "nessun rapporto di validazione ERA5" in t and "non ancora validati con dati Earth Data Hub reali" not in t and "QDM non è attiva" in t


def test_copertina_con_rapporto_cita_periodo_bias_e_qdm(rapporto):
    t = ST.riquadro_copertina(LIM.prepara(rapporto, [], qdm=False))
    assert "2005-2014" in t and "Roma (prova)" in t and "+0,80 °C" in t and "non sono corretti per il bias" in t and "non ancora validati" not in t
    t2 = ST.riquadro_copertina(LIM.prepara(rapporto, [], qdm=True))
    assert "QDM è attiva" in t2 and "non sono corretti" not in t2


def test_limite_dati_dipende_dal_rapporto(rapporto):
    assert "Nessun rapporto" in ST.limite_dati(LIM.prepara(None, [], qdm=False))
    t = ST.limite_dati(LIM.prepara(rapporto, [], qdm=False))
    assert "2005-2014" in t and "non validati" not in t


def test_avvertenza_bias_con_qdm_spenta_cita_scarti_e_variabilita(rapporto):
    v = LIM.prepara(rapporto, [], qdm=False)
    t = ST.avvertenza_bias(v)
    assert t.startswith("Avvertenza") and "non è attiva" in t and "contro" in t and "giorni/anno" in t and "%" in t and "differenze futuro-storico" in t
    assert ST.avvertenza_bias(LIM.prepara(rapporto, [], qdm=True)) is None


def test_avvertenza_bias_senza_rapporto_lo_dichiara():
    t = ST.avvertenza_bias(LIM.prepara(None, [], qdm=False))
    assert "non c'è un rapporto di validazione" in t and "non è quantificato" in t


def test_avvertenza_bias_variabilita_alta():
    v = {"qdm": False, "num": {"riferimento": "ERA5", "finestra": "1990-2014", "bias_tmedia": 1.0, "soglie_fisse": {}, "variabilita_rapporto": {"tx": 1.33, "tn": 1.53}}}
    t = ST.avvertenza_bias(v)
    assert "1,33-1,53 volte" in t


def test_aggiungi_avvertenza_nel_documento(rapporto):
    doc = Document()
    p = ST.aggiungi_avvertenza_sintesi(doc, LIM.prepara(rapporto, [], qdm=False))
    assert p is not None and doc.paragraphs[-1].text.startswith("Avvertenza")
    assert ST.aggiungi_avvertenza_sintesi(Document(), LIM.prepara(rapporto, [], qdm=True)) is None


def test_ordine_quota_senza_qdm_non_dice_orografia_era5_come_fatto():
    t = QS.ordine_con_qdm(False, "orografia del dataset (orog, m)")
    assert "non è attiva" in t and "orog" in t and "non l'orografia ERA5" in t
    assert "dopo la correzione QDM" in QS.ordine_con_qdm(True)


def test_sezione_quota_legenda_dei_segni_e_ordine_senza_qdm():
    import edh_report_layout as RL
    tab = pd.DataFrame({"zone_id": ["P01"], "quota_zona_m": [20.0], "quota_cella_m": [35.4], "differenza_m": [-15.4], "correzione_k": [0.10], "n_celle": [1], "stato": ["applicata"]})
    corr = {"attiva": True, "applicata": True, "tabella": tab, "gradiente_k_km": 6.5, "origine_quota_cella": "orografia del dataset (orog, m)", "messaggio": "ok", "limiti": list(QS.LIMITI)}
    d = Document()
    RL._correzione_quota(d, "9.9", corr, qdm=False)
    t = "\n".join(p.text for p in d.paragraphs)
    assert "valori negativi = zona più alta" not in t
    assert "negativa se la zona è più bassa" in t and "positiva (zona più calda) se la zona è più bassa" in t
    assert "non è attiva" in t and "NON corretti per la quota" in t
    d2 = Document()
    RL._correzione_quota(d2, "9.9", corr, qdm=True)
    assert "dopo la correzione QDM" in "\n".join(p.text for p in d2.paragraphs)
