# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Sommario (indice) del report: campo TOC di Word con risultato gia scritto (11/12/2026).

Il campo TOC creato con python-docx contiene solo il testo «Aggiorna il campo (F9) per vedere l'indice»: nel PDF convertito con LibreOffice (che non aggiorna i campi) l'indice
resta vuoto. Qui il campo TOC resta (Word lo aggiorna con i numeri di pagina) ma il suo risultato e l'elenco statico dei titoli di livello 1 e 2, senza numeri di pagina (non
calcolabili senza impaginare); in settings.xml si imposta updateFields, cosi Word, all'apertura, chiede di aggiornare i campi e sostituisce l'elenco con l'indice completo.
Il numero di pagina nel PDF si ottiene solo aggiornando il campo in Word o con un'impaginazione completa: senza di essa il PDF mostra l'elenco dei titoli.
"""
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt
from docx.text.paragraph import Paragraph

TITOLO = "Sommario"
NOTA = "Elenco dei titoli; i numeri di pagina compaiono aggiornando il campo (Word: tasto destro sull'indice, Aggiorna campo)."


def _fld(run, tipo):
    el = OxmlElement("w:fldChar")
    el.set(qn("w:fldCharType"), tipo)
    run._r.append(el)


def titoli(doc, livelli=(1, 2)):
    """Elenco di (livello, testo) dei titoli del corpo del documento con stile «Heading N» (o «Titolo N») per N nei livelli."""
    out = []
    for p in doc.paragraphs:
        nome = (p.style.name or "") if p.style is not None else ""
        for lv in livelli:
            if nome in (f"Heading {lv}", f"Titolo {lv}") and p.text.strip():
                out.append((lv, p.text.strip()))
    return out


def trova_campo_toc(doc):
    """Primo paragrafo del corpo con un campo TOC (istruzione che inizia con «TOC»), oppure None."""
    for p in doc.paragraphs:
        for it in p._p.iter(qn("w:instrText")):
            if (it.text or "").strip().upper().startswith("TOC"):
                return p
    return None


def _istruzione(par):
    for it in par._p.iter(qn("w:instrText")):
        if (it.text or "").strip().upper().startswith("TOC"):
            return it.text
    return 'TOC \\o "1-2" \\h \\z \\u'


def _azzera(par):
    """Sostituisce il campo (anche gia popolato: tutti i paragrafi fino al fldChar «end» e l'eventuale titolo «Sommario» che lo precede) con un paragrafo vuoto."""
    p = par._p
    prima = p.getprevious()
    if prima is not None and prima.tag == qn("w:p") and "".join(t.text or "" for t in prima.iter(qn("w:t"))) == TITOLO:
        prima.getparent().remove(prima)
    nuovo = OxmlElement("w:p")
    p.addprevious(nuovo)
    corrente = p
    while corrente is not None:
        succ = corrente.getnext()
        chiuso = any(e.get(qn("w:fldCharType")) == "end" for e in corrente.iter(qn("w:fldChar")))
        corrente.getparent().remove(corrente)
        if chiuso:
            break
        corrente = succ
    return Paragraph(nuovo, par._parent)


def imposta_aggiorna_campi(doc, valore=True):
    """w:updateFields in settings.xml: Word aggiorna i campi (indice, numeri di pagina) all'apertura, dopo conferma."""
    st = doc.settings.element
    for e in st.findall(qn("w:updateFields")):
        st.remove(e)
    if valore:
        el = OxmlElement("w:updateFields")
        el.set(qn("w:val"), "true")
        st.append(el)


def popola_indice(doc, livelli=(1, 2), aggiorna_campi=True):
    """Sostituisce il segnaposto del campo TOC con il campo TOC il cui risultato e l'elenco dei titoli (livelli indicati). Ritorna il numero di voci scritte
    (0 se non c'e il campo o non ci sono titoli: in quel caso il documento non cambia, tranne updateFields)."""
    if aggiorna_campi:
        imposta_aggiorna_campi(doc, True)
    campo = trova_campo_toc(doc)
    voci = [(lv, t) for lv, t in titoli(doc, livelli) if t != TITOLO]
    if campo is None or not voci:
        return 0
    istruzione = _istruzione(campo)
    campo = _azzera(campo)
    campo.add_run(TITOLO).bold = True
    campo.runs[0].font.size = Pt(14)
    campo.paragraph_format.keep_with_next = True
    prec = campo._p
    pars = []
    for _ in voci:
        el = OxmlElement("w:p")
        prec.addnext(el)
        prec = el
        pars.append(Paragraph(el, campo._parent))
    for i, (par, (lv, testo)) in enumerate(zip(pars, voci)):
        pf = par.paragraph_format
        pf.space_after = Pt(0 if lv > 1 else 1)
        pf.space_before = Pt(4 if lv == 1 else 0)
        pf.left_indent = Cm(0.0 if lv == 1 else 0.7)
        if i == 0:
            r0 = par.add_run()
            _fld(r0, "begin")
            r1 = par.add_run()
            it = OxmlElement("w:instrText")
            it.set(qn("xml:space"), "preserve")
            it.text = istruzione
            r1._r.append(it)
            r2 = par.add_run()
            _fld(r2, "separate")
        r = par.add_run(testo)
        r.font.size = Pt(10 if lv == 1 else 9)
        r.bold = lv == 1
        if i == len(pars) - 1:
            _fld(par.add_run(), "end")
    return len(voci)
