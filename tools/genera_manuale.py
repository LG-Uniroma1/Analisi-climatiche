#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Genera il manuale del software in Word: docs/MANUALE_SOFTWARE.docx.

Uso:  python3 tools/genera_manuale.py [--out FILE] [--pdf FILE] [--png DIR] [--senza-rendering]

Passi: (1) il testo dei capitoli (tools/manuale_capitoli.py) produce un Markdown con formule LaTeX; tabelle dei parametri, pesi, range,
soglie, moduli, test, formule del report e bibliografia sono lette dal codice (edh_config, edh_rischio_sottoindici, edh_risk_norm,
edh_climate, edh_report_methods, edh_bibliografia), quindi non divergono dai valori in uso; (2) pandoc converte il Markdown in .docx con
equazioni Word native (OMML); (3) python-docx impagina: copertina, stili, intestazione e piè di pagina con la licenza, indice, intestazioni
di tabella ripetute, numeri allineati a destra, virgola decimale nelle formule; (4) se LibreOffice (soffice) è disponibile, un primo
rendering in PDF fornisce i numeri di pagina dell'indice, poi il documento si rigenera con l'indice completo. Senza LibreOffice l'indice
ha i titoli senza numeri di pagina (Word li aggiorna all'apertura: campo TOC con aggiornamento automatico).

Requisiti: pandoc >= 2.11, python-docx, matplotlib, Pillow; facoltativi soffice e pdftotext/pdftoppm per indice e immagini di controllo.
"""
import argparse
import copy
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from docx import Document                       # noqa: E402
from docx.enum.section import WD_SECTION        # noqa: E402,F401
from docx.enum.table import WD_TABLE_ALIGNMENT  # noqa: E402
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK  # noqa: E402
from docx.oxml import OxmlElement               # noqa: E402
from docx.oxml.ns import qn                     # noqa: E402
from docx.shared import Cm, Pt, RGBColor        # noqa: E402

import manuale_capitoli as MC                   # noqa: E402

USCITA = ROOT / "docs" / "MANUALE_SOFTWARE.docx"
ACCENTO = RGBColor(0x1F, 0x4E, 0x79)          # blu scuro: unico colore d'accento
GRIGIO = RGBColor(0x59, 0x59, 0x59)
FONT = "Calibri"
FONT_MONO = "Courier New"
LICENZA_PIEDE = "© 2026 Luca Gugliermetti — testo e figure CC BY 4.0; software EUPL-1.2"
M_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"
NUM_RE = re.compile(r"^[−\-+]?\s?\d[\d.,  ]*(\s?(%|°C|°|K|m|km|km²|h|mm|MB|GB|s|min|W/m²|m/s))?$")


# ---------------------------------------------------------------------------------------------------- conversione
def pandoc_disponibile():
    return shutil.which("pandoc") is not None


def markdown_in_docx(md, out, risorse):
    """Markdown (pandoc) -> .docx con equazioni OMML."""
    src = Path(out).with_suffix(".md")
    src.write_text(md, encoding="utf-8")
    cmd = ["pandoc", str(src), "-f", "markdown+pipe_tables+tex_math_dollars+tex_math_single_backslash+implicit_figures-smart", "-t", "docx",
           "--resource-path", str(risorse), "-o", str(out)]
    subprocess.run(cmd, check=True)
    return out


# ---------------------------------------------------------------------------------------------------- utilità xml
def _el(tag, **attr):
    e = OxmlElement(tag)
    for k, v in attr.items():
        e.set(qn(k), str(v))
    return e


def _campo(par, istruzione, testo=""):
    """Campo semplice (PAGE, NUMPAGES) in un paragrafo."""
    r = par.add_run()
    r._r.append(_el("w:fldChar", **{"w:fldCharType": "begin"}))
    r2 = par.add_run()
    t = _el("w:instrText", **{"xml:space": "preserve"})
    t.text = f" {istruzione} "
    r2._r.append(t)
    r3 = par.add_run()
    r3._r.append(_el("w:fldChar", **{"w:fldCharType": "separate"}))
    r4 = par.add_run(testo or "1")
    r5 = par.add_run()
    r5._r.append(_el("w:fldChar", **{"w:fldCharType": "end"}))
    return [r, r2, r3, r4, r5]


def _stile(doc, nome, size=None, bold=None, color=None, font=None, before=None, after=None, keep_next=None, italic=None, line=None):
    try:
        s = doc.styles[nome]
    except KeyError:
        return None
    if font:
        s.font.name = font
        rpr = s.element.get_or_add_rPr()
        rf = rpr.find(qn("w:rFonts"))
        if rf is None:
            rf = _el("w:rFonts")
            rpr.append(rf)
        for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
            rf.set(qn(a), font)
        for a in ("w:asciiTheme", "w:hAnsiTheme", "w:cstheme", "w:eastAsiaTheme"):
            if rf.get(qn(a)) is not None:
                del rf.attrib[qn(a)]
    if size:
        s.font.size = Pt(size)
    if bold is not None:
        s.font.bold = bold
    if italic is not None:
        s.font.italic = italic
    if color is not None:
        s.font.color.rgb = color
    if not hasattr(s, "paragraph_format"):
        return s
    pf = s.paragraph_format
    if before is not None:
        pf.space_before = Pt(before)
    if after is not None:
        pf.space_after = Pt(after)
    if keep_next is not None:
        pf.keep_with_next = keep_next
    if line is not None:
        pf.line_spacing = line
    return s


def imposta_stili(doc):
    _stile(doc, "Normal", size=10.5, font=FONT, after=4, line=1.12)
    for n in ("Body Text", "First Paragraph", "Compact"):
        _stile(doc, n, size=10.5, font=FONT, before=0, after=5, line=1.12)
    _stile(doc, "Compact", after=2)
    _stile(doc, "Title", size=26, bold=True, color=ACCENTO, font=FONT)
    _stile(doc, "Heading 1", size=17, bold=True, color=ACCENTO, font=FONT, before=0, after=10, keep_next=True)
    _stile(doc, "Heading 2", size=13, bold=True, color=ACCENTO, font=FONT, before=14, after=5, keep_next=True)
    _stile(doc, "Heading 3", size=11, bold=True, color=RGBColor(0x26, 0x26, 0x26), font=FONT, before=10, after=3, keep_next=True)
    for n in ("Heading 1", "Heading 2", "Heading 3"):
        s = doc.styles[n]
        s.font.italic = False
    _stile(doc, "Image Caption", size=9, italic=False, color=GRIGIO, font=FONT, before=2, after=10)
    _stile(doc, "Table Caption", size=9.5, bold=True, italic=False, color=RGBColor(0x26, 0x26, 0x26), font=FONT, before=8, after=3, keep_next=True)
    _stile(doc, "Captioned Figure", keep_next=True)
    _stile(doc, "Verbatim Char", size=9, font=FONT_MONO)
    _stile(doc, "Source Code", size=9, font=FONT_MONO)
    _stile(doc, "Block Text", size=10, font=FONT, before=4, after=6)
    s = doc.styles["Heading 1"]
    s.paragraph_format.page_break_before = True
    # lingua italiana per sillabazione e correzione
    rpr = doc.styles["Normal"].element.get_or_add_rPr()
    lang = rpr.find(qn("w:lang"))
    if lang is None:
        lang = _el("w:lang")
        rpr.append(lang)
    lang.set(qn("w:val"), "it-IT")
    lang.set(qn("w:eastAsia"), "it-IT")
    # collegamenti in blu d'accento
    try:
        h = doc.styles["Hyperlink"]
        h.font.color.rgb = ACCENTO
    except KeyError:
        pass
    # stile tabella: nessun bordo di serie (li impone formatta_tabelle)


def pagina(doc):
    for s in doc.sections:
        s.page_height, s.page_width = Cm(29.7), Cm(21.0)
        s.top_margin = s.bottom_margin = Cm(2.2)
        s.left_margin = s.right_margin = Cm(2.2)
        s.header_distance = s.footer_distance = Cm(1.0)


def intestazioni(doc):
    """Intestazione con il titolo, piè di pagina con la licenza e il numero di pagina; copertina con il solo piè di pagina della licenza."""
    s = doc.sections[0]
    s.different_first_page_header_footer = True
    h = s.header.paragraphs[0]
    h.text = ""
    r = h.add_run("Analisi-climatiche — Manuale del software")
    r.font.size, r.font.color.rgb = Pt(8.5), GRIGIO
    h.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    f = s.footer.paragraphs[0]
    f.text = ""
    r = f.add_run(LICENZA_PIEDE + "    |    Pagina ")
    r.font.size, r.font.color.rgb = Pt(8.5), GRIGIO
    for x in _campo(f, "PAGE"):
        x.font.size, x.font.color.rgb = Pt(8.5), GRIGIO
    r = f.add_run(" di ")
    r.font.size, r.font.color.rgb = Pt(8.5), GRIGIO
    for x in _campo(f, "NUMPAGES"):
        x.font.size, x.font.color.rgb = Pt(8.5), GRIGIO
    f.alignment = WD_ALIGN_PARAGRAPH.CENTER
    ff = s.first_page_footer.paragraphs[0]
    ff.text = ""
    r = ff.add_run(LICENZA_PIEDE)
    r.font.size, r.font.color.rgb = Pt(8.5), GRIGIO
    ff.alignment = WD_ALIGN_PARAGRAPH.CENTER


# ---------------------------------------------------------------------------------------------------- tabelle
def _bordi(tbl):
    tblPr = tbl._tbl.tblPr
    for vecchio in tblPr.findall(qn("w:tblBorders")):
        tblPr.remove(vecchio)
    b = _el("w:tblBorders")
    for lato in ("top", "left", "bottom", "right", "insideH", "insideV"):
        b.append(_el(f"w:{lato}", **{"w:val": "single", "w:sz": "4", "w:space": "0", "w:color": "A6A6A6"}))
    tblPr.append(b)
    mar = _el("w:tblCellMar")
    for lato, v in (("top", 30), ("bottom", 30), ("left", 70), ("right", 70)):
        mar.append(_el(f"w:{lato}", **{"w:w": str(v), "w:type": "dxa"}))
    for vecchio in tblPr.findall(qn("w:tblCellMar")):
        tblPr.remove(vecchio)
    tblPr.append(mar)


def _ombra(cella, colore):
    tcPr = cella._tc.get_or_add_tcPr()
    for v in tcPr.findall(qn("w:shd")):
        tcPr.remove(v)
    tcPr.append(_el("w:shd", **{"w:val": "clear", "w:color": "auto", "w:fill": colore}))


def formatta_tabelle(doc):
    for tbl in doc.tables:
        _bordi(tbl)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        tblPr = tbl._tbl.tblPr
        w = tblPr.find(qn("w:tblW"))
        if w is None:
            w = _el("w:tblW")
            tblPr.append(w)
        w.set(qn("w:type"), "pct")
        w.set(qn("w:w"), "5000")
        lay = tblPr.find(qn("w:tblLayout"))
        if lay is None:
            tblPr.append(_el("w:tblLayout", **{"w:type": "fixed"}))
        righe = list(tbl.rows)
        ncol = max(len(r.cells) for r in righe)
        destra = set()
        for j in range(ncol):
            valori = [r.cells[j].text.strip() for r in righe[1:] if j < len(r.cells) and r.cells[j].text.strip()]
            if valori and sum(bool(NUM_RE.match(v)) for v in valori) >= 0.8 * len(valori):
                destra.add(j)
        for i, row in enumerate(righe):
            trPr = row._tr.get_or_add_trPr()
            trPr.append(_el("w:cantSplit"))
            if i == 0:
                trPr.append(_el("w:tblHeader"))
            for j, cell in enumerate(row.cells):
                if i == 0:
                    _ombra(cell, "DCE6F1")
                for p in cell.paragraphs:
                    p.paragraph_format.space_before = Pt(1)
                    p.paragraph_format.space_after = Pt(1)
                    p.paragraph_format.line_spacing = 1.0
                    for r in p.runs:
                        r.font.size = Pt(8 if r.style is not None and r.style.name == "Verbatim Char" else 8.5)
                        if i == 0:
                            r.font.bold = True
                    if j in destra:
                        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        # spazio fra la tabella e il paragrafo che segue
        succ = tbl._tbl.getnext()
        if succ is not None and succ.tag == qn("w:p"):
            ppr = succ.get_or_add_pPr()
            sp = ppr.find(qn("w:spacing"))
            if sp is None:
                sp = _el("w:spacing")
                ppr.append(sp)
            sp.set(qn("w:before"), "160")
        # la riga d'intestazione resta con la prima riga di dati
        if len(tbl.rows) > 1:
            for p in tbl.rows[0].cells[0].paragraphs:
                p.paragraph_format.keep_with_next = True


def virgola_decimale(doc):
    """Nelle equazioni pandoc produce «0.09» come un solo numero: lo scrive con la virgola decimale italiana."""
    for t in doc.element.body.iter(f"{{{M_NS}}}t"):
        if t.text and re.fullmatch(r"\d+\.\d+", t.text):
            t.text = t.text.replace(".", ",")


def allineamenti(doc):
    """Nelle matrici di equazioni (m:eqArr) pandoc scrive i segni di allineamento «&»: Word li usa, LibreOffice li mostra come testo.
    Si tolgono: ogni riga resta centrata e il documento si legge uguale nei due programmi."""
    for arr in doc.element.body.iter(f"{{{M_NS}}}eqArr"):
        for t in arr.iter(f"{{{M_NS}}}t"):
            if t.text and "&" in t.text:
                t.text = t.text.replace("&", "")


def figure(doc):
    """Immagini: paragrafo centrato e legato alla didascalia; didascalie centrate."""
    for p in doc.paragraphs:
        if p.style.name in ("Captioned Figure", "Figure") or p._p.xpath(".//pic:pic"):
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.keep_with_next = True
        if p.style.name == "Image Caption":
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER


def note_riquadro(doc):
    """Paragrafi «Attenzione», «Provato», «Esempio»: riquadro con bordo a sinistra (stile Block Text di pandoc per le citazioni >)."""
    for p in doc.paragraphs:
        if p.style.name == "Block Text":
            pPr = p._p.get_or_add_pPr()
            bdr = _el("w:pBdr")
            bdr.append(_el("w:left", **{"w:val": "single", "w:sz": "18", "w:space": "8", "w:color": "1F4E79"}))
            pPr.append(bdr)
            pPr.append(_el("w:shd", **{"w:val": "clear", "w:color": "auto", "w:fill": "F2F6FA"}))
            p.paragraph_format.left_indent = Cm(0.3)


# ---------------------------------------------------------------------------------------------------- copertina e indice
def titoli(doc, livelli=("Heading 1", "Heading 2")):
    return [(p.style.name, p.text.strip()) for p in doc.paragraphs if p.style.name in livelli and p.text.strip()]


def _par_prima(doc, rif):
    p = OxmlElement("w:p")
    rif.addprevious(p)
    from docx.text.paragraph import Paragraph
    return Paragraph(p, doc._body)


def copertina_e_indice(doc, pagine=None, info=None):
    """Inserisce prima del primo titolo la copertina e l'indice (campo TOC con le voci già scritte e, se noti, i numeri di pagina)."""
    corpo = doc.element.body
    primo = corpo[0]
    info = info or {}
    voci = titoli(doc)

    def par(testo="", size=11, bold=False, color=None, align=None, before=0, after=6, italic=False):
        p = _par_prima(doc, primo)
        if testo:
            r = p.add_run(testo)
            r.font.size, r.font.bold, r.font.italic = Pt(size), bold, italic
            if color is not None:
                r.font.color.rgb = color
        p.paragraph_format.space_before, p.paragraph_format.space_after = Pt(before), Pt(after)
        if align is not None:
            p.alignment = align
        return p

    par("", after=0, before=90)
    par("Analisi-climatiche", 30, True, ACCENTO, before=0, after=4)
    par("Manuale del software", 20, False, ACCENTO, after=18)
    par("Elementi per l'adattamento ai cambiamenti climatici a scala di zona: screening delle criticità da caldo urbano con i dati climatici "
        "di Earth Data Hub (Destination Earth, Climate DT), dati ISTAT, funzioni sensibili, mobilità, osservazioni satellitari, terreno e "
        "radiazione solare, con riferimenti al PNACC e all'Appendice A della Tassonomia UE e report Word.", 12, after=30)
    righe = [("Versione del codice", info.get("versione", "")), ("Data del manuale", info.get("data", "")),
             ("Titolare", "Luca Gugliermetti"), ("Repository", "LG-Uniroma1/Analisi-climatiche (privato)"),
             ("Licenze", "testo e figure CC BY 4.0; software EUPL-1.2")]
    for k, v in righe:
        p = par("", after=2)
        r = p.add_run(f"{k}: ")
        r.font.bold, r.font.size = True, Pt(10.5)
        r = p.add_run(v)
        r.font.size = Pt(10.5)
    par("", after=40)
    p = par("Questo manuale si rigenera dal codice con «python3 tools/genera_manuale.py»: tabelle dei parametri, pesi, range, soglie, "
            "formule del report e bibliografia sono lette dai moduli in uso.", 9.5, color=GRIGIO, after=0)
    pb = par("", after=0)
    pb.add_run().add_break(WD_BREAK.PAGE)

    h = par("Indice", 17, True, ACCENTO, after=10)
    h.paragraph_format.keep_with_next = True
    # campo TOC: inizio nel primo paragrafo, voci già scritte, fine nell'ultimo
    paragrafi = []
    for stile, testo in voci:
        p = par("", after=0)
        nome_toc = "TOC 1" if stile == "Heading 1" else "TOC 2"
        if _ha_stile(doc, nome_toc):
            p.style = doc.styles[nome_toc]
        pf = p.paragraph_format
        livello1 = stile == "Heading 1"
        pf.left_indent = Cm(0 if livello1 else 0.6)
        pf.space_before = Pt(5 if livello1 else 0)
        pf.space_after = Pt(1)
        pf.tab_stops.add_tab_stop(Cm(16.6), alignment=2, leader=1)   # destra, puntini
        paragrafi.append((p, testo, livello1))
    for i, (p, testo, livello1) in enumerate(paragrafi):
        if i == 0:
            r = p.add_run()
            r._r.append(_el("w:fldChar", **{"w:fldCharType": "begin", "w:dirty": "true"}))
            r = p.add_run()
            t = _el("w:instrText", **{"xml:space": "preserve"})
            t.text = ' TOC \\o "1-2" \\h \\z \\u '
            r._r.append(t)
            r = p.add_run()
            r._r.append(_el("w:fldChar", **{"w:fldCharType": "separate"}))
        r = p.add_run(testo)
        r.font.size = Pt(10.5 if livello1 else 10)
        r.font.bold = livello1
        num = (pagine or {}).get(testo, "00")
        r = p.add_run("\t" + str(num))
        r.font.size = Pt(10.5 if livello1 else 10)
        r.font.bold = livello1
        if i == len(paragrafi) - 1:
            r = p.add_run()
            r._r.append(_el("w:fldChar", **{"w:fldCharType": "end"}))
    # il primo capitolo inizia su pagina nuova grazie a page_break_before di Heading 1


def _ha_stile(doc, nome):
    try:
        doc.styles[nome]
        return True
    except KeyError:
        return False


def aggiorna_campi_all_apertura(doc):
    st = doc.settings.element
    for v in st.findall(qn("w:updateFields")):
        st.remove(v)
    st.append(_el("w:updateFields", **{"w:val": "true"}))


def proprieta(doc, info):
    cp = doc.core_properties
    cp.title = "Analisi-climatiche — Manuale del software"
    cp.author = "Luca Gugliermetti"
    cp.subject = "Manuale del software: introduzione, configurazione, formule, modello di rischio, output, limiti e riferimenti"
    cp.keywords = "adattamento climatico, rischio da caldo, Earth Data Hub, Climate DT, UTCI, WBGT, PNACC, screening"
    cp.comments = LICENZA_PIEDE
    cp.language = "it-IT"
    cp.revision = 1


def impagina(grezzo, out, pagine=None, info=None):
    doc = Document(str(grezzo))
    imposta_stili(doc)
    pagina(doc)
    formatta_tabelle(doc)
    virgola_decimale(doc)
    allineamenti(doc)
    figure(doc)
    note_riquadro(doc)
    copertina_e_indice(doc, pagine, info)
    intestazioni(doc)
    aggiorna_campi_all_apertura(doc)
    proprieta(doc, info or {})
    doc.save(str(out))
    return out


# ---------------------------------------------------------------------------------------------------- rendering
def soffice():
    return shutil.which("soffice") or shutil.which("libreoffice")


def in_pdf(docx, cartella):
    exe = soffice()
    if not exe:
        return None
    subprocess.run([exe, "--headless", "--convert-to", "pdf", "--outdir", str(cartella), str(docx)],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=600)
    pdf = Path(cartella) / (Path(docx).stem + ".pdf")
    return pdf if pdf.exists() else None


def _norm(s):
    return re.sub(r"\s+", " ", s.replace("\u00ad", "")).strip().lower()


def pagine_dei_titoli(pdf, voci):
    """Numero di pagina di ogni titolo, cercato riga per riga nel testo del PDF dopo le pagine dell'indice."""
    if not shutil.which("pdftotext"):
        return {}
    testo = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], check=True, capture_output=True, text=True).stdout
    pagine = testo.split("\f")
    righe = [[_norm(r) for r in p.splitlines() if r.strip()] for p in pagine]
    # salta copertina e indice: il primo titolo compare due volte (indice e testo), si parte dall'ultima pagina dell'indice
    # le righe dell'indice finiscono con il numero di pagina (o il segnaposto 00): il testo inizia alla prima occorrenza senza numero
    inizio = 0
    primo = _norm(voci[0][1])[:40] if voci else ""
    for i, rr in enumerate(righe):
        if any(r.startswith(primo) and not re.search(r"\d+$", r) for r in rr):
            inizio = i
            break
    out, k = {}, inizio
    for _, t in voci:
        chiave = _norm(t)[:45]
        for j in range(k, len(righe)):
            if any(r.startswith(chiave) for r in righe[j]):
                out[t] = j + 1
                k = j
                break
    return out


def in_png(pdf, cartella, dpi=60):
    if not shutil.which("pdftoppm"):
        return []
    Path(cartella).mkdir(parents=True, exist_ok=True)
    subprocess.run(["pdftoppm", "-r", str(dpi), "-png", str(pdf), str(Path(cartella) / "pagina")], check=True)
    return sorted(Path(cartella).glob("pagina-*.png"))


# ---------------------------------------------------------------------------------------------------- principale
def genera(out=USCITA, pdf=None, png=None, rendering=True, log=print):
    if not pandoc_disponibile():
        raise RuntimeError("pandoc non trovato: installarlo (https://pandoc.org) per generare il manuale")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        figdir = td / "figure"
        figdir.mkdir()
        md, info = MC.documento(figdir)
        grezzo = markdown_in_docx(md, td / "grezzo.docx", figdir)
        doc = Document(str(grezzo))
        voci = titoli(doc)
        impagina(grezzo, out, None, info)
        pagine = {}
        pdf_tmp = None
        if rendering and soffice():
            pdf_tmp = in_pdf(out, td)
            if pdf_tmp:
                pagine = pagine_dei_titoli(pdf_tmp, voci)
                impagina(grezzo, out, pagine, info)
                pdf_tmp = in_pdf(out, td)
        if pdf and pdf_tmp:
            Path(pdf).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(pdf_tmp, pdf)
        immagini = in_png(pdf_tmp, png) if (png and pdf_tmp) else []
        n_pag = None
        if pdf_tmp and shutil.which("pdfinfo"):
            m = re.search(r"Pages:\s+(\d+)", subprocess.run(["pdfinfo", str(pdf_tmp)], capture_output=True, text=True).stdout)
            n_pag = int(m.group(1)) if m else None
        log(f"Manuale scritto in {out} ({out.stat().st_size / 1e6:.1f} MB); titoli {len(voci)}; pagine {n_pag or 'n.d.'}; "
            f"numeri di pagina nell'indice: {len(pagine)}/{len(voci)}")
        return dict(out=out, voci=voci, pagine=pagine, n_pagine=n_pag, png=immagini)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=str(USCITA))
    ap.add_argument("--pdf", default=None, help="salva anche il PDF di controllo")
    ap.add_argument("--png", default=None, help="cartella per le immagini PNG di ogni pagina (controllo visivo)")
    ap.add_argument("--senza-rendering", action="store_true", help="non usa LibreOffice: indice senza numeri di pagina")
    a = ap.parse_args(argv)
    genera(a.out, a.pdf, a.png, rendering=not a.senza_rendering)


if __name__ == "__main__":
    main()
