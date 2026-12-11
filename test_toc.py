# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Test di edh_toc: il campo TOC contiene i titoli come risultato (visibile senza aggiornare i campi) e updateFields e attivo."""
import shutil
import subprocess

import pytest
from docx import Document
from docx.oxml.ns import qn

import edh_report as R
import edh_toc as T


def _doc():
    d = Document()
    d.add_heading("Titolo", 0)
    d.add_paragraph()
    R._field(d.add_paragraph(), " ".join(["TOC", R.BS + "o", '"1-2"', R.BS + "h", R.BS + "z", R.BS + "u"]))
    d.add_page_break()
    d.add_heading("1. Prima", 1)
    d.add_heading("1.1 Sotto", 2)
    d.add_heading("2. Seconda", 1)
    d.add_heading("2.1.1 Livello tre", 3)
    return d


def test_indice_con_titoli_e_campo_toc():
    d = _doc()
    n = T.popola_indice(d)
    assert n == 3
    testo = "\n".join(p.text for p in d.paragraphs)
    assert "Sommario" in testo and "Aggiorna il campo (F9)" not in testo
    for t in ("1. Prima", "1.1 Sotto", "2. Seconda"):
        assert testo.count(t) == 2                      # una volta nell'indice, una nel titolo
    assert "Livello tre" in testo and testo.count("Livello tre") == 1       # livello 3 non nell'indice
    tipi = [e.get(qn("w:fldCharType")) for e in d.element.body.iter(qn("w:fldChar"))]
    assert tipi == ["begin", "separate", "end"]
    assert any("TOC" in (i.text or "") for i in d.element.body.iter(qn("w:instrText")))


def test_update_fields_in_settings():
    d = _doc()
    T.popola_indice(d)
    assert d.settings.element.find(qn("w:updateFields")).get(qn("w:val")) == "true"
    T.imposta_aggiorna_campi(d, False)
    assert d.settings.element.find(qn("w:updateFields")) is None


def test_senza_campo_o_senza_titoli_non_cambia_il_corpo():
    d = Document()
    d.add_heading("1. Solo", 1)
    assert T.popola_indice(d) == 0
    d2 = Document()
    d2.add_paragraph("x")
    assert T.popola_indice(d2) == 0 and [p.text for p in d2.paragraphs] == ["x"]


def test_richiamabile_due_volte_non_duplica_il_campo():
    d = _doc()
    T.popola_indice(d)
    T.popola_indice(d)
    tipi = [e.get(qn("w:fldCharType")) for e in d.element.body.iter(qn("w:fldChar"))]
    assert tipi.count("begin") == 1 and tipi.count("end") == 1


@pytest.mark.skipif(shutil.which("soffice") is None, reason="LibreOffice non disponibile")
def test_pdf_di_libreoffice_mostra_i_titoli(tmp_path):
    d = _doc()
    T.popola_indice(d)
    p = tmp_path / "t.docx"
    d.save(str(p))
    r = subprocess.run(["soffice", "--headless", "--convert-to", "pdf", "--outdir", str(tmp_path), str(p)], capture_output=True, timeout=180)
    pdf = tmp_path / "t.pdf"
    if r.returncode != 0 or not pdf.exists():
        pytest.skip("conversione non riuscita in questo ambiente")
    out = subprocess.run(["pdftotext", str(pdf), "-"], capture_output=True, text=True).stdout
    assert "1.1 Sotto" in out and "Aggiorna il campo" not in out
