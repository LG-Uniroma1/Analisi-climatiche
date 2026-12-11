# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Report con una sola zona: frasi al singolare, nessun intervallo «da X a X», nessuna tabella min=mediana=media=max, nessuna classifica a una barra."""
import pandas as pd
from docx import Document

import edh_figure as F
import edh_plain as PL
import edh_report as R
import edh_report_riepilogo as RR
from test_report_riepilogo import ctx  # noqa: F401  (fixture condivisa)


def test_singolare_dei_nomi_contati():
    assert PL.singolare("Area di studio - 1 zone; in 1 zone su 1") == "Area di studio - 1 zona; in 1 zona su 1"
    assert PL.singolare("11 zone, 1,5 zone, 21 anni, 1 anni") == "11 zone, 1,5 zone, 21 anni, 1 anno"
    assert PL.plain("1 strutture e 1 comuni") == "1 struttura e 1 comune"


def test_didascalia_con_un_solo_valore():
    m = dict(statistiche="zone", dati_min=0.84, dati_max=0.84, dati_mediana=0.84, dati_media=0.84)
    t = F.testo_valori(m)
    assert "valore mostrato della zona: 0,84" in t and "da 0,84 a 0,84" not in t
    m2 = dict(statistiche="zone", dati_min=0.5, dati_max=0.9, dati_mediana=0.7, dati_media=0.7)
    assert "da 0,50 a 0,90" in F.testo_valori(m2)


def test_tabella_min_media_max_con_una_zona_diventa_un_valore():
    d = Document()
    d.add_paragraph("Valori d'area tra le zone (n.d. escluso dalle statistiche):")
    R._table(d, pd.DataFrame({"Voce": ["x"], "Zone con dato": ["1"], "Min": ["1,00"], "Mediana": ["1,00"], "Media": ["1,00"], "Max": ["1,00"]}))
    assert [c.text for c in d.tables[0].rows[0].cells] == ["Voce", "Valore"] and d.tables[0].rows[1].cells[1].text == "1,00"
    assert d.paragraphs[-1].text.startswith("Valore della zona")
    d2 = Document()
    R._table(d2, pd.DataFrame({"Voce": ["x"], "Zone": ["6"], "Min": ["1,00"], "Mediana": ["2,00"], "Media": ["2,00"], "Max": ["3,00"]}))
    assert len(d2.tables[0].columns) == 6                  # con piu zone la tabella resta com'e


def test_riepilogo_con_una_zona_senza_intervalli_e_classifiche(ctx):  # noqa: F811
    risk = ctx["multi"]["risk"].iloc[:1].copy()
    t = " ".join(RR.testo_riepilogo(risk, None))
    assert "Zona analizzata: " in t and "tra le zone" not in t and "Zone più esposte" not in t and "Maggiore variazione di R" not in t
