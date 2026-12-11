# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Nomi in italiano al posto di sigle e codici nei grafici e nel report (Word): 'Temperatura media' al posto di 'tmean', 'temperatura a bulbo umido e globo' al posto di 'WBGT'.

Come funziona: apply() installa tre ganci, senza modificare gli altri moduli.
1. Grafici: prima di salvare o mostrare una figura matplotlib (print_figure) ne sostituisce titoli, etichette degli assi, legende, barre dei colori, annotazioni e le etichette
   fisse degli assi (per esempio le barre orizzontali con i nomi). Le mappe HTML (edh_climate.make_map e make_risk_map) hanno il titolo sostituito.
2. Report: edh_report.build_report, finito il documento, lo rilegge e sostituisce il testo di paragrafi, tabelle, intestazioni e pie di pagina (non toccando i codici di campo di Word,
   come indice e numeri di pagina); edh_report.label e edh_labels.indicator_label / var_label restituiscono gia i nomi in chiaro.
3. CMCC: le funzioni pubbliche di edh_cmcc sono avvolte in modo che le figure create al loro interno siano marcate e NON modificate.
Cosa sostituisce: i codici degli indicatori (tmean, TXx, HDD, rx1day, h_utci_ge32...), le sigle tecniche (WBGT, UTCI, Tmr, Tmax, Tmin, SSP3-7.0, UTC, GBA, LoD1, TMY, GIS, EDH),
alcune intestazioni (Dev. std., Min, Max, Var. %, R storico, R futuro) e le colonne del rischio (R_storico, R_futuro, dR, zone_id). Le lettere H, E, V tra parentesi sono tolte dopo
pericolo, esposizione e vulnerabilita.
Cosa NON sostituisce: nomi propri di enti, dati e prodotti (ISTAT, ISPRA, SNPA, Overture, Earth Data Hub, DestinE, Heat Index, Humidex, ERA5) e nomi di formato (PNG, CSV, GeoJSON, HTML).
Una sigla non nell'elenco resta com'e: residui() elenca quelle viste nei grafici, scan_docx(percorso) quelle presenti nel report; si aggiungono a TERMS o a EXACT.
Le immagini PNG gia salvate prima di apply() non vengono rigenerate: rieseguire le sezioni che le producono. Non provato con il notebook completo e con dati EDH reali.
"""
import functools
import inspect
import re
import sys
from collections import Counter

import matplotlib.figure as mfig
import matplotlib.text as mtext
import matplotlib.ticker as mticker
from matplotlib.backend_bases import FigureCanvasBase

try:
    import edh_labels as EL
    _ORIG_IND = EL.indicator_label
    _ORIG_VAR = EL.var_label
except ImportError:
    EL = _ORIG_IND = _ORIG_VAR = None

TERMS = {
    "SSP3-7.0": "scenario di emissioni elevate", "WBGT": "temperatura a bulbo umido e globo", "UTCI": "indice universale di clima termico",
    "Tmr": "temperatura media radiante", "TMY": "anno meteorologico tipico", "Tmax": "temperatura massima", "Tmin": "temperatura minima",
    "TXx": "temperatura massima assoluta", "TNx": "temperatura minima più alta", "TNn": "temperatura minima assoluta",
    "HDD": "gradi-giorno di riscaldamento", "CDD": "gradi-giorno di raffrescamento", "GBA": "Global Building Atlas", "LoD1": "livello di dettaglio 1",
    "UTC": "tempo universale coordinato", "GIS": "sistema informativo geografico", "EDH": "Earth Data Hub",
    "R_storico": "Rischio storico", "R_futuro": "Rischio futuro", "dR": "Variazione del rischio", "zone_id": "zona",
    "classe_storico": "classe di rischio storica", "classe_futuro": "classe di rischio futura",
    "ombra_pct": "percentuale di ombra", "pop_tot": "popolazione totale", "pop_65p": "popolazione di 65 anni e più",
}
EXACT = {"Min": "Minimo", "Max": "Massimo", "Dev. std.": "Deviazione standard", "Var. %": "Variazione percentuale", "n.d.": "non disponibile",
         "R storico": "Rischio storico", "R futuro": "Rischio futuro", "Intervallo 5-95% (pesi)": "Intervallo dal 5° al 95° percentile (pesi)"}
_PAREN = re.compile(" *[(](?:TXx|TNx|TNn|Tmr|WBGT|UTCI|HDD|CDD)[)]")
_SPECIAL = ((re.compile(" *[(](?:H|E|V)[)]"), ""), (re.compile("(?<![A-Za-z])E/V(?![A-Za-z])"), "esposizione e vulnerabilità"),
            (re.compile("(?<![0-9])5-95 pct[.]"), "dal 5° al 95° percentile"))
_DYN = re.compile("(?<![A-Za-z0-9_])(?:h_[a-z0-9_]+_ge[0-9]+(?:[.][0-9]+)?|utci_h_[a-z_]+)(?![A-Za-z0-9_])")
_RESIDUAL = re.compile(r"(?<![A-Za-z0-9_])(?:[A-Z][A-Za-z]*[A-Z][A-Za-z0-9]*|[a-z0-9]+_[a-z0-9_]+)(?![A-Za-z0-9_])")
ALLOWED = {"ISTAT", "ISPRA", "SNPA", "PNG", "CSV", "GeoJSON", "CMCC", "HTML", "DestinE", "OpenStreetMap", "ERA5", "IFS", "NEMO", "DOCX", "WGS84", "EPSG", "Humidex",
           "Esri", "NASA", "ESRI", "UTM", "DuckDB", "Overture", "Colab", "GitHub", "Excel", "Word", "Earth", "Data", "Hub", "Heat", "Index", "Nominatim", "Overpass", "ETCCDI"}
_NUMERIC_FMT = (mticker.ScalarFormatter, mticker.NullFormatter, mticker.LogFormatter, mticker.PercentFormatter, mticker.EngFormatter)
RESIDUI = Counter()
_ORIG = {}
_SKIP = [0]
_CACHE = {}


def _rules(s, start=True):
    s = _PAREN.sub("", s)
    for rx, rep in _SPECIAL:
        s = rx.sub(rep, s)
    return _term_re().sub(lambda m: _cap(TERMS[m.group(0)], m.string[:m.start()], start), s) if TERMS else s


def _term_re():
    if "term" not in _CACHE or _CACHE["term"][0] != len(TERMS):
        toks = sorted(TERMS, key=len, reverse=True)
        _CACHE["term"] = (len(TERMS), re.compile(r"(?<![A-Za-z0-9_])(?:" + "|".join(re.escape(t) for t in toks) + r")(?![A-Za-z0-9_])"))
    return _CACHE["term"][1]


def _key_labels():
    d = {}
    if EL is not None:
        for k, v in EL.BASE.items():
            d[k] = _rules(v, False)
        for k, v in EL.HOURLY.items():
            d[k] = _rules(v, False)
        for k, v in EL.INDEX.items():
            d.setdefault(k, _rules(v, False))
    return d


def _key_re():
    n = len(EL.BASE) + len(EL.HOURLY) + len(EL.INDEX) if EL is not None else 0
    if "key" not in _CACHE or _CACHE["key"][0] != n:
        labels = _key_labels()
        rx = re.compile(r"(?<![A-Za-z0-9_])(?:" + "|".join(re.escape(k) for k in sorted(labels, key=len, reverse=True)) + r")(?![A-Za-z0-9_])") if labels else None
        _CACHE["key"] = (n, rx, labels)
    return _CACHE["key"][1], _CACHE["key"][2]


def _cap(rep, pre, start):
    if rep and ((start and pre.strip() == "") or re.search("[.!?] +$", pre)):
        return rep[0].upper() + rep[1:]
    return rep


_SINGOLARE = re.compile(r"(?<![\d,.])1 (zone|strutture|comuni|celle|anni|punti|sezioni|edifici|richieste|aree)\b")
_SING = {"zone": "zona", "strutture": "struttura", "comuni": "comune", "celle": "cella", "anni": "anno", "punti": "punto", "sezioni": "sezione", "edifici": "edificio",
         "richieste": "richiesta", "aree": "area"}


def singolare(s):
    """«1 zone» -> «1 zona» (e gli altri nomi contati nel report): una sola unita al singolare."""
    return _SINGOLARE.sub(lambda m: "1 " + _SING[m.group(1)], s) if isinstance(s, str) else s


def plain(s, start=True):
    """Testo con sigle e codici sostituiti dai nomi in italiano (idempotente). start: il testo inizia una frase (maiuscola iniziale se la sostituzione e all'inizio)."""
    if not isinstance(s, str) or not s:
        return s
    t = s.strip()
    if t in EXACT:
        return s.replace(t, EXACT[t])
    out = singolare(_rules(s, start))
    rx, labels = _key_re()

    def sub_dyn(m):
        lab = _rules(_ORIG_IND(m.group(0)), False) if _ORIG_IND is not None else m.group(0)
        return m.group(0) if _gia_espanso(m, lab) else _cap(lab, m.string[:m.start()], start)

    def sub_key(m):
        lab = labels[m.group(0)]
        return m.group(0) if _gia_espanso(m, lab) else _cap(lab, m.string[:m.start()], start)

    if EL is not None:
        out = _DYN.sub(sub_dyn, out)
        if rx is not None:
            out = rx.sub(sub_key, out)
    return out


def _gia_espanso(m, lab):
    """True se la sigla trovata e gia dentro il proprio nome esteso (es. «... nei giorni piovosi (SDII)»): sostituirla di nuovo annidrebbe il
    nome a ogni passaggio (plain non sarebbe idempotente e i testi delle figure crescerebbero a ogni salvataggio)."""
    k = lab.find(m.group(0))
    if k < 0:
        return False
    a = m.start() - k
    pezzo = m.string[a:a + len(lab)].replace("\n", " ") if a >= 0 else ""      # anche se il nome e andato a capo nella figura
    return bool(pezzo) and pezzo[1:] == lab[1:] and pezzo[:1].lower() == lab[:1].lower()


def _note_residui(text):
    for tok in _RESIDUAL.findall(text or ""):
        if tok not in ALLOWED:
            RESIDUI[tok] += 1


def residui():
    """Sigle e codici rimasti nei grafici (conteggio): da aggiungere a TERMS o EXACT."""
    return dict(RESIDUI.most_common())


def humanize_figure(fig):
    """Sostituisce in place i testi della figura. Ritorna il numero di testi cambiati."""
    n = 0
    for t in fig.findobj(mtext.Text):
        s = t.get_text()
        if s and not getattr(t, "_plain_skip", False):        # testi marcati (attribuzioni dei fornitori di mappe) restano come sono
            new = plain(s)
            if new != s:
                t.set_text(new)
                n += 1
            _note_residui(new)
    for ax in fig.axes:
        for axis in (ax.xaxis, ax.yaxis):
            fmt = axis.get_major_formatter()
            if getattr(fmt, "_plain_fmt", False) or isinstance(fmt, _NUMERIC_FMT) or type(fmt).__module__ == "matplotlib.dates":
                continue
            wrapped = mticker.FuncFormatter(lambda x, pos=None, f=fmt: plain(f(x, pos)))
            wrapped._plain_fmt = True
            axis.set_major_formatter(wrapped)
            n += 1
    return n


def humanize_docx(path, out=None):
    """Sostituisce sigle e codici nel testo di un .docx (corpo, tabelle, intestazioni e pie di pagina); i codici di campo di Word non sono toccati. Ritorna il percorso salvato."""
    from docx import Document
    from docx.oxml.ns import qn
    doc = Document(str(path))
    roots = [doc.element.body]
    for sec in doc.sections:
        roots += [sec.header._element, sec.footer._element]
    for root in roots:
        for t in root.iter(qn("w:t")):
            s = t.text
            if not s:
                continue
            par = t.getparent().getparent()
            first = next(par.iter(qn("w:t")), None) is t if par is not None else True
            new = plain(s, start=first)
            if new != s:
                t.text = new
                if new != new.strip():
                    t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    doc.save(str(out or path))
    return out or path


def scan_docx(path):
    """Sigle e codici ancora presenti in un .docx (conteggio), esclusi nomi propri e di formato in ALLOWED."""
    from docx import Document
    from docx.oxml.ns import qn
    doc = Document(str(path))
    c = Counter()
    for t in doc.element.body.iter(qn("w:t")):
        for tok in _RESIDUAL.findall(t.text or ""):
            if tok not in ALLOWED:
                c[tok] += 1
    return dict(c.most_common())


def _wrap(mod, name, make):
    f = getattr(mod, name, None)
    if f is None or getattr(f, "_plain_wrapped", False):
        return False
    _ORIG[(mod.__name__, name)] = f
    g = make(f)
    g._plain_wrapped = True
    setattr(mod, name, g)
    for n, m in list(sys.modules.items()):
        if n.startswith("edh_") and m is not mod and m is not None:
            for a, v in list(vars(m).items()):
                if v is f:
                    setattr(m, a, g)
    return True


def _with_plain_out(f):
    @functools.wraps(f)
    def g(*a, **k):
        return plain(f(*a, **k))
    return g


def _with_plain_title(f):
    sig = inspect.signature(f)

    @functools.wraps(f)
    def g(*a, **k):
        b = sig.bind_partial(*a, **k)
        if isinstance(b.arguments.get("title"), str):
            b.arguments["title"] = plain(b.arguments["title"])
        return f(*b.args, **b.kwargs)
    return g


def _with_report_plain(f):
    @functools.wraps(f)
    def g(*a, **k):
        p = f(*a, **k)
        humanize_docx(p)
        return p
    return g


def _with_skip(f):
    @functools.wraps(f)
    def g(*a, **k):
        _SKIP[0] += 1
        try:
            return f(*a, **k)
        finally:
            _SKIP[0] -= 1
    return g


def apply(cmcc=True):
    """Installa i ganci (richiamabile piu volte). Ritorna l'elenco di cio che e stato installato."""
    done = []
    if "figure_init" not in _ORIG:
        _ORIG["figure_init"], _ORIG["print_figure"] = mfig.Figure.__init__, FigureCanvasBase.print_figure
        init, pf = _ORIG["figure_init"], _ORIG["print_figure"]

        def _init(self, *a, **k):
            init(self, *a, **k)
            if _SKIP[0] > 0:
                self._plain_skip = True

        def _pf(self, *a, **k):
            fig = self.figure
            if not getattr(fig, "_plain_skip", False):
                try:
                    humanize_figure(fig)
                except Exception:
                    pass
            return pf(self, *a, **k)

        mfig.Figure.__init__, FigureCanvasBase.print_figure = _init, _pf
        done.append("figure")
    if EL is not None:
        for nm in ("indicator_label", "var_label"):
            if _wrap(EL, nm, _with_plain_out):
                done.append(f"edh_labels.{nm}")
    try:
        import edh_report as R
        if _wrap(R, "label", _with_plain_out):
            done.append("edh_report.label")
        if _wrap(R, "build_report", _with_report_plain):
            done.append("edh_report.build_report")
    except ImportError:
        pass
    try:
        import edh_climate as E
        for nm in ("make_map", "make_risk_map"):
            if _wrap(E, nm, _with_plain_title):
                done.append(f"edh_climate.{nm}")
    except ImportError:
        pass
    if cmcc:
        try:
            import edh_cmcc as C
            for nm, f in list(vars(C).items()):
                if not nm.startswith("_") and inspect.isfunction(f) and f.__module__ == C.__name__ and _wrap(C, nm, _with_skip):
                    done.append(f"edh_cmcc.{nm}")
        except ImportError:
            pass
    return done


def restore():
    """Toglie i ganci e ripristina le funzioni originali."""
    if "figure_init" in _ORIG:
        mfig.Figure.__init__ = _ORIG.pop("figure_init")
        FigureCanvasBase.print_figure = _ORIG.pop("print_figure")
    for key in [k for k in _ORIG if isinstance(k, tuple)]:
        mod = sys.modules.get(key[0])
        f = _ORIG.pop(key)
        if mod is not None:
            cur = getattr(mod, key[1], None)
            setattr(mod, key[1], f)
            for n, m in list(sys.modules.items()):
                if n.startswith("edh_") and m is not None:
                    for a, v in list(vars(m).items()):
                        if v is cur and cur is not f:
                            setattr(m, a, f)
    return True
