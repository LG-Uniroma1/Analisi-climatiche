# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Impaginazione delle figure del report su A4 verticale: dimensioni, legende fuori dalla mappa, sfondo Esri con attribuzione, metadati e controllo dei testi.

Regole (richiesta del 09/12/2026):
- pagina A4 verticale (21 x 29,7 cm), margini 2,2 cm a sinistra e a destra e 2,5 cm in alto e in basso: area utile 16,6 x 24,7 cm (imposta_a4, area_utile_cm);
- ogni figura del report nasce gia alla larghezza utile (16,6 cm) e si inserisce a quella larghezza senza deformarla (inserisci): i corpi dei caratteri
  impostati nella figura sono quelli stampati (minimo FONT_MIN_PT = 8 pt); l'altezza non supera ALTEZZA_MAX_CM (figura e didascalia stanno in una pagina);
- mappe: estensione = riquadro dell'area (zone, celle, strati) con margine, allargata solo nella direzione corta fino a un rapporto altezza/larghezza
  tra ASPETTO[0] e ASPETTO[1] (in metri, con cos(lat)): nessuno stiramento, la mappa riempie il riquadro; pannelli affiancati tutti della stessa misura;
- legenda in una fascia dedicata sotto la mappa (barra continua per le grandezze numeriche, classi solo presenti per le variabili di classe, simboli per i punti):
  non copre mai zone ne celle; attribuzione dello sfondo Esri in una fascia di piede, a capo se lunga;
- numeri con la virgola decimale (etichette italiane), assi in gradi con N/E;
- ogni PNG porta nei metadati (chiave «edh_figura», JSON) tipo, indicatore, titolo, unita, scala (vmin, vmax), statistiche dei valori disegnati
  (minimo, mediana, media, massimo: le stesse delle tabelle del report), classi presenti e in legenda, misura in cm e corpo minimo dei testi (leggi_meta);
- nomi di zona con spazi al posto dei trattini bassi; etichette delle zone spostate con linea guida se si sovrappongono; scala dei colori con numeri tondi (scala_tonda);
- barra di scala grafica (km/m) e nord in un angolo libero di ogni pannello di mappa (edh_scala_grafica, aggiunti da Impaginazione.chiudi; metadati «scala_grafica»);
- controlla_testi(fig) restituisce le sovrapposizioni tra testi distinti (e tra testi e legende) e i testi fuori dalla figura, misurati con il renderer.
Non provato con dati EDH reali ne in Word (solo LibreOffice): le misure sono quelle di python-docx e matplotlib.
"""
import json
import textwrap
import warnings
from pathlib import Path

import numpy as np

A4_CM = (21.0, 29.7)
MARGINI_CM = {"sinistro": 2.2, "destro": 2.2, "alto": 2.5, "basso": 2.5}
LARGHEZZA_UTILE_CM = A4_CM[0] - MARGINI_CM["sinistro"] - MARGINI_CM["destro"]
ALTEZZA_UTILE_CM = A4_CM[1] - MARGINI_CM["alto"] - MARGINI_CM["basso"]
ALTEZZA_MAX_CM = round(ALTEZZA_UTILE_CM * 0.80, 2)       # figura + didascalia (2 righe) in una pagina
ALTEZZA_GRAFICO_CM = 7.5                                  # grafici a piena larghezza: stessa altezza per tutti
ASPETTO = (0.62, 1.0)                                     # rapporto altezza/larghezza della mappa (metri)
FONT_MIN_PT = 8.0
FS = {"titolo": 10.0, "pannello": 9.0, "etichetta": 9.0, "tick": 8.0, "legenda": 8.0, "nota": 8.0, "zona": 8.0}
CM = 1 / 2.54
EM_CARATTERE = 0.62                                       # larghezza media di un carattere (frazione del corpo) per DejaVu Sans, con margine
CHIAVE_META = "edh_figura"
ESRI = "Esri.WorldImagery"
NOTA_SENZA_SFONDO = "Sfondo cartografico non disponibile (rete o contextily assenti)"     # stessa frase di edh_export.NOTA_SENZA_SFONDO
NOMI_SFONDO = {"Esri.WorldImagery": "Esri World Imagery (satellite)", "Esri.WorldStreetMap": "Esri World Street Map"}


# ---------------------------------------------------------------- pagina e inserimento nel documento
def imposta_a4(doc):
    """A4 verticale e margini MARGINI_CM su tutte le sezioni del documento python-docx. Ritorna (larghezza, altezza) utili in cm."""
    from docx.enum.section import WD_ORIENT
    from docx.shared import Cm
    for s in doc.sections:
        s.orientation = WD_ORIENT.PORTRAIT
        s.page_width, s.page_height = Cm(A4_CM[0]), Cm(A4_CM[1])
        s.left_margin, s.right_margin = Cm(MARGINI_CM["sinistro"]), Cm(MARGINI_CM["destro"])
        s.top_margin, s.bottom_margin = Cm(MARGINI_CM["alto"]), Cm(MARGINI_CM["basso"])
    return area_utile_cm(doc)


def area_utile_cm(doc):
    """(larghezza, altezza) utili in cm lette dai margini dell'ultima sezione del documento."""
    s = doc.sections[-1]
    w = (s.page_width - s.left_margin - s.right_margin) / 360000.0
    h = (s.page_height - s.top_margin - s.bottom_margin) / 360000.0
    return float(w), float(h)


def misura_png(path):
    """(larghezza_px, altezza_px, dpi) di un PNG (dpi 72 se non dichiarato)."""
    from PIL import Image
    with Image.open(path) as im:
        w, h = im.size
        dpi = (im.info.get("dpi") or (72, 72))[0] or 72
    return w, h, float(dpi)


def inserisci(doc, path, larghezza_cm=None, max_altezza_cm=None):
    """Inserisce l'immagine centrata alla larghezza utile (o larghezza_cm se minore) mantenendo il rapporto dei lati; se l'altezza supera
    max_altezza_cm (predefinito: 80% dell'altezza utile) riduce la larghezza. Ritorna (larghezza, altezza) in cm."""
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Cm
    wu, hu = area_utile_cm(doc)
    w = min(float(larghezza_cm), wu) if larghezza_cm else wu
    hmax = float(max_altezza_cm) if max_altezza_cm else hu * 0.80
    pw, ph, _ = misura_png(path)
    h = w * ph / pw
    if h > hmax:
        w, h = hmax * pw / ph, hmax
    doc.add_picture(str(path), width=Cm(w))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    return w, h


DPI_DOCX = 170                 # risoluzione massima delle immagini nel documento alla misura di stampa (comprimi_docx)
COLORI_DOCX = 256              # colori della tavolozza dei PNG nel documento (comprimi_docx)


def comprimi_png(blob, larghezza_px=None, colori=COLORI_DOCX):
    """PNG piu leggero per il documento: se larghezza_px e indicata e l'immagine e piu larga del 10 %, ridotta (Lanczos) a quella larghezza;
    poi tavolozza di `colori` colori (quantizzazione FASTOCTREE con diffusione dell'errore). I metadati testuali (CHIAVE_META) restano.
    Ritorna i nuovi byte, o i byte originali se non e un PNG o se il risultato non e piu piccolo."""
    import io
    from PIL import Image, PngImagePlugin
    try:
        im = Image.open(io.BytesIO(blob))
        if im.format != "PNG":
            return blob
        testi = {k: v for k, v in (getattr(im, "text", None) or {}).items() if isinstance(v, str)}
        im.load()
        if im.mode == "P":
            return blob
        if larghezza_px and im.width > 1.1 * larghezza_px:
            h = max(1, int(round(im.height * larghezza_px / im.width)))
            im = im.resize((int(larghezza_px), h), Image.LANCZOS)
        if im.mode in ("RGBA", "LA"):
            a = np.asarray(im.getchannel("A"))
            im = im.convert("RGB") if a.min() == 255 else im.convert("RGBA")
        elif im.mode != "RGB":
            im = im.convert("RGB")
        q = im.quantize(int(colori), method=Image.Quantize.FASTOCTREE)
        info = PngImagePlugin.PngInfo()
        for k, v in testi.items():
            info.add_text(k, v)
        buf = io.BytesIO()
        q.save(buf, format="PNG", optimize=True, pnginfo=info)
        out = buf.getvalue()
        return out if len(out) < len(blob) else blob
    except Exception:
        return blob


def comprimi_docx(doc, dpi=DPI_DOCX, colori=COLORI_DOCX):
    """Riduce i PNG gia inseriti nel documento (python-docx): larghezza in pixel al piu dpi alla misura di stampa dell'immagine e tavolozza di `colori` colori.
    Un'immagine usata piu volte si riduce alla misura maggiore. Ritorna dict(immagini, byte_prima, byte_dopo). Il testo e le tabelle non cambiano."""
    largh = {}
    for sh in doc.inline_shapes:
        try:
            rid = sh._inline.graphic.graphicData.pic.blipFill.blip.embed
            largh[rid] = max(largh.get(rid, 0), int(sh.width))
        except Exception:
            continue
    prima = dopo = n = 0
    for rid, rel in doc.part.rels.items():
        if "image" not in rel.reltype or rel.is_external:
            continue
        part = rel.target_part
        blob = part.blob
        px = int(round(largh[rid] / 914400 * dpi)) if rid in largh else None
        nuovo = comprimi_png(blob, px, colori)
        prima += len(blob); dopo += len(nuovo); n += 1
        if nuovo is not blob:
            part._blob = nuovo
    return dict(immagini=n, byte_prima=prima, byte_dopo=dopo)


# ---------------------------------------------------------------- numeri e testi
def fmt(x, nd=None):
    """Numero con la virgola decimale e decimali adatti alla grandezza (etichette di scala e assi)."""
    if x is None or not np.isfinite(x):
        return "n.d."
    a = abs(float(x))
    if nd is None:
        if a != 0 and (a >= 1e5 or a < 1e-3):
            return f"{x:.3g}".replace(".", ",")
        nd = 0 if a >= 100 else (1 if a >= 10 else 2)
    s = f"{x:,.{nd}f}".replace(",", " ").replace(".", ",")
    return "0" if s.strip("-0, ") == "" and nd == 0 else (s[1:] if s.startswith("-") and s.strip("-0, ") == "" else s)


def in_chiaro(testo):
    """Se edh_plain e attivo (notebook: PL.apply()), il testo gia con i nomi in chiaro che edh_plain scriverebbe al salvataggio: cosi a capo e
    misure si calcolano sul testo finale (edh_plain sostituisce sigle brevi con nomi lunghi e senza questo passo potrebbe far uscire o sovrapporre i testi)."""
    s = str(testo)
    try:
        import sys
        PL = sys.modules.get("edh_plain")
        if PL is not None and "print_figure" in PL._ORIG:
            return PL.plain(s)
    except Exception:
        pass
    return s


def a_capo(testo, larghezza_cm, fontsize=FS["legenda"], max_righe=None, chiaro=True):
    """Testo (in chiaro, vedi in_chiaro) spezzato in righe che stanno in larghezza_cm al corpo indicato (stima: EM_CARATTERE em per carattere)."""
    testo = in_chiaro(testo) if chiaro else str(testo)
    n = max(int(larghezza_cm / (fontsize * EM_CARATTERE * 2.54 / 72)), 8)
    righe = textwrap.wrap(str(testo), n, break_long_words=False) or [""]        # parole intere: mai «Impermeabilizzazi-one»
    if max_righe and len(righe) > max_righe:
        righe = righe[:max_righe]
        righe[-1] = righe[-1][: max(n - 1, 1)].rstrip() + "…"
    return "\n".join(righe)


def _decimali(passo):
    passo = abs(float(passo))
    return int(min(max(-np.floor(np.log10(passo)) if passo > 0 else 2, 0), 4))


def assi_in_gradi(ax, n_x=4, n_y=5):
    """Tick degli assi in gradi con virgola decimale (12,45° E; 41,85° N), al massimo n_x e n_y etichette, corpo FS['tick']."""
    from matplotlib.ticker import FuncFormatter, MaxNLocator
    ax.xaxis.set_major_locator(MaxNLocator(n_x, steps=[1, 2, 2.5, 5, 10]))
    ax.yaxis.set_major_locator(MaxNLocator(n_y, steps=[1, 2, 2.5, 5, 10]))

    def fx(axis, suf):
        def f(v, _pos):
            t = axis.get_majorticklocs()
            nd = _decimali(np.diff(t).min()) if len(t) > 1 else 2
            return f"{v:.{nd}f}".replace(".", ",") + suf
        return FuncFormatter(f)
    ax.xaxis.set_major_formatter(fx(ax.xaxis, "° E"))
    ax.yaxis.set_major_formatter(fx(ax.yaxis, "° N"))
    ax.tick_params(labelsize=FS["tick"], length=2.5, pad=2)


def numeri_italiani(ax, assi="xy"):
    """Formatta con la virgola i tick numerici degli assi indicati (grafici)."""
    from matplotlib.ticker import FuncFormatter
    for a in assi:
        axis = ax.xaxis if a == "x" else ax.yaxis

        def f(v, _pos, axis=axis):
            t = axis.get_majorticklocs()
            nd = _decimali(np.diff(t).min()) if len(t) > 1 else 1
            return f"{v:.{nd}f}".replace(".", ",")
        axis.set_major_formatter(FuncFormatter(f))


# ---------------------------------------------------------------- estensione delle mappe
def estensione(*bounds, margine=0.06, aspetto=ASPETTO, lato_min_gradi=0.01):
    """Riquadro (EPSG:4326) che contiene tutti i bounds [minx, miny, maxx, maxy] con margine (frazione del lato maggiore) e rapporto
    altezza/larghezza metrico entro aspetto: si allarga solo il lato corto, attorno al centro. Ritorna dict(x0, x1, y0, y1, coslat, aspetto)."""
    b = np.array([np.asarray(x, dtype=float) for x in bounds if x is not None and len(x) == 4 and np.all(np.isfinite(np.asarray(x, dtype=float)))])
    if not len(b):
        raise ValueError("estensione: nessun riquadro valido")
    x0, y0, x1, y1 = b[:, 0].min(), b[:, 1].min(), b[:, 2].max(), b[:, 3].max()
    cl = max(float(np.cos(np.deg2rad((y0 + y1) / 2))), 0.05)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    w, h = max((x1 - x0) * cl, lato_min_gradi * cl), max(y1 - y0, lato_min_gradi * cl)
    pad = margine * max(w, h)
    w, h = w + 2 * pad, h + 2 * pad
    lo, hi = aspetto
    if h / w < lo:
        h = lo * w
    elif h / w > hi:
        w = h / hi
    return dict(x0=cx - w / cl / 2, x1=cx + w / cl / 2, y0=cy - h / 2, y1=cy + h / 2, coslat=cl, aspetto=h / w)


def limiti(ax, est):
    """Limiti e proporzione metrica dell'asse; toglie le etichette d'asse automatiche (geopandas: «Geodetic latitude [degree]»): i tick dicono gia ° N / ° E."""
    ax.set_xlim(est["x0"], est["x1"]); ax.set_ylim(est["y0"], est["y1"])
    ax.set_xlabel(""); ax.set_ylabel("")
    ax.set_aspect(1 / est["coslat"], adjustable="box")


# ---------------------------------------------------------------- impaginazione delle mappe (misure in cm)
_SX, _DX, _GAP = 1.75, 0.35, 0.35         # spazio per i tick di latitudine a sinistra, margine destro, distanza tra colonne
_TIT, _TITP, _TICKX = 0.75, 0.55, 0.60    # titolo, titolo di pannello, tick di longitudine sotto la mappa
_RIGA = 8.0 * 1.35 / 72 * 2.54           # una riga di testo a 8 pt con interlinea 1,1 (cm, con margine)


def _righe_etichetta(etichetta, larghezza_cm):
    return a_capo(etichetta, larghezza_cm, FS["legenda"]).count("\n") + 1 if etichetta else 0


def altezza_legenda_cm(tipo, etichetta="", larghezza_cm=LARGHEZZA_UTILE_CM, n_voci=0, nomi=()):
    """Altezza della fascia di legenda: barra (etichetta a capo + barra + numeri), classi o punti (righe di voci)."""
    if tipo in (None, "nessuna"):
        return 0.0
    if tipo == "continua":
        return _righe_etichetta(etichetta, larghezza_cm) * _RIGA + 0.30 + 0.45 + 0.15
    n_col = _colonne_voci(nomi, larghezza_cm) if nomi else max(1, min(n_voci, 3))
    righe = int(np.ceil(max(n_voci, 1) / n_col))
    return (_righe_etichetta(etichetta, larghezza_cm) * _RIGA if etichetta else 0) + righe * 0.50 + 0.25


def _colonne_voci(nomi, larghezza_cm):
    largo = max(len(in_chiaro(n)) for n in nomi) * FS["legenda"] * EM_CARATTERE * 2.54 / 72 + 0.9
    return int(max(1, min(len(nomi), np.floor(larghezza_cm / largo))))


class Impaginazione:
    """Figura con n pannelli di mappa della stessa misura in n_col colonne; per ogni pannello: titolo (facoltativo), mappa, tick, fascia di legenda;
    in fondo una fascia di piede per l'attribuzione dello sfondo e le note. Attributi: fig, assi, legende (assi delle fasce), piede (y in cm), larghezza_cm, altezza_cm."""

    def __init__(self, est, n=1, n_col=1, titolo=None, titoli=None, legende=None, nota=None, larghezza_cm=LARGHEZZA_UTILE_CM,
                 max_altezza_cm=ALTEZZA_MAX_CM, dpi=150, righe_piede=None, comune=None, sorgente=ESRI, scala=True, crs=4326):
        from matplotlib.figure import Figure
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        self.est, self.n, self.n_col = est, int(n), int(n_col)
        self.scala, self.crs = bool(scala), crs
        self.n_righe = int(np.ceil(self.n / self.n_col))
        self.titolo, self.titoli = titolo, list(titoli or [])
        leg = list(legende) if isinstance(legende, (list, tuple)) else [legende] * self.n
        self.legende_spec = [l if isinstance(l, dict) else ({"tipo": l} if l else {"tipo": None}) for l in leg]
        self.nota = nota
        W = float(larghezza_cm)
        cella = W / self.n_col
        mw = cella - _SX - _DX
        righe_tit = [max((a_capo(t, cella - 0.2, FS["pannello"]).count("\n") + 1) if t else 0 for t in self.titoli[r * self.n_col:(r + 1) * self.n_col]) if self.titoli else 0
                     for r in range(self.n_righe)]
        alt_leg = []
        for r in range(self.n_righe):
            hs = [altezza_legenda_cm(s.get("tipo"), s.get("etichetta", ""), mw, len(s.get("nomi", ())), s.get("nomi", ()))
                  for s in self.legende_spec[r * self.n_col:(r + 1) * self.n_col]]
            alt_leg.append(max(hs) if hs else 0.0)
        tit = (a_capo(titolo, W, FS["titolo"]).count("\n") + 1) * 0.5 + 0.25 if titolo else 0.15
        if righe_piede is None:            # righe dell'attribuzione (o della nota senza sfondo) come le scrivera chiudi(), a capo nella stessa larghezza
            righe_piede = max(_n_righe(self._testo_sfondo(True, sorgente), W), _n_righe(self._testo_sfondo(False, sorgente), W))
        piede = (righe_piede + (_n_righe(nota, W, chiaro=True) if nota else 0)) * _RIGA * 1.15 + 0.2
        self.comune_spec = comune
        h_com = (altezza_legenda_cm(comune.get("tipo"), comune.get("etichetta", ""), W - 1.0, len(comune.get("nomi", ())), comune.get("nomi", ())) + 0.1) if comune else 0.0
        piede += h_com
        fisso = tit + piede + sum(rt * 0.45 + (0.15 if rt else 0) for rt in righe_tit) + sum(_TICKX + l + 0.25 for l in alt_leg)
        mh = mw * est["aspetto"]
        lw = mw                                                   # le fasce di legenda restano larghe quanto la cella anche se la mappa si riduce
        if fisso + self.n_righe * mh > max_altezza_cm:            # troppo alta: si riducono le mappe (stessa proporzione), la larghezza resta quella utile
            mh = max((max_altezza_cm - fisso) / self.n_righe, 2.0)
            mw = mh / est["aspetto"]
        H = fisso + self.n_righe * mh
        self.larghezza_cm, self.altezza_cm, self.mappa_cm = W, H, (mw, mh)
        self.fig = Figure(figsize=(W * CM, H * CM), dpi=dpi)
        FigureCanvasAgg(self.fig)
        self.fig.patch.set_facecolor("white")
        fx, fy = (lambda x: x / W), (lambda y: 1 - y / H)            # y in cm dall'alto
        if titolo:
            self.fig.text(0.5, fy(0.15), a_capo(titolo, W, FS["titolo"]), ha="center", va="top", fontsize=FS["titolo"], fontweight="bold")
        self.assi, self.legende = [], []
        y = tit
        for r in range(self.n_righe):
            yt = y
            y += righe_tit[r] * 0.45 + (0.15 if righe_tit[r] else 0)
            for c in range(self.n_col):
                k = r * self.n_col + c
                if k >= self.n:
                    break
                x0 = c * cella + _SX + (cella - _SX - _DX - mw) / 2
                ax = self.fig.add_axes([fx(x0), fy(y + mh), mw / W, mh / H])
                ax._edh_mappa = True
                if self.titoli and k < len(self.titoli) and self.titoli[k]:
                    self.fig.text(fx(c * cella + cella / 2), fy(yt), a_capo(self.titoli[k], cella - 0.2, FS["pannello"]), ha="center", va="top", fontsize=FS["pannello"])
                spec = self.legende_spec[k]
                lax = None
                if spec.get("tipo"):
                    hl = alt_leg[r]
                    lx = c * cella + _SX
                    lax = self.fig.add_axes([fx(lx), fy(y + mh + _TICKX + hl), lw / W, hl / H])
                    lax.set_axis_off()
                self.assi.append(ax); self.legende.append(lax)
            y += mh + _TICKX + alt_leg[r] + 0.25
        self.legenda_comune = None
        if comune:
            self.legenda_comune = self.fig.add_axes([fx(0.5), fy(y + h_com - 0.1), (W - 1.0) / W, (h_com - 0.1) / H])
            self.legenda_comune.set_axis_off()
            y += h_com
        self.piede = y
        for ax in self.assi:
            limiti(ax, est)
            assi_in_gradi(ax, n_x=4 if mw > 9 else 3, n_y=5 if mh > 8 else 4)

    @property
    def ax(self):
        return self.assi[0]

    def cm_y(self, y):
        return 1 - y / self.altezza_cm

    @staticmethod
    def _testo_sfondo(sfondo_ok, sorgente=ESRI):
        return f"Sfondo: {NOMI_SFONDO.get(sorgente, sorgente)}. " + attribuzione(sorgente) if sfondo_ok else NOTA_SENZA_SFONDO + "."

    def chiudi(self, sfondo_ok=None, sorgente=ESRI):
        """Scrive il piede: attribuzione dello sfondo (o la nota senza sfondo) e la nota facoltativa, a capo nella larghezza della figura;
        poi la barra di scala grafica e il nord in ogni pannello di mappa (edh_scala_grafica, nell'angolo libero: dopo etichette e piede)."""
        righe = [self._testo_sfondo(sfondo_ok, sorgente)] if sfondo_ok in (True, False) else []
        if self.nota:
            righe.append(self.nota)
        if righe:
            # l'attribuzione si riporta come la da il fornitore (edh_plain non la traduce: «GIS User Community» e un nome); le note si in chiaro
            testo = "\n".join(a_capo(t, self.larghezza_cm - 0.6, FS["nota"], chiaro=(i > 0 or sfondo_ok not in (True, False))) for i, t in enumerate(righe))
            tx = self.fig.text(0.5 / self.larghezza_cm, self.cm_y(self.piede + 0.05), testo, ha="left", va="top", fontsize=FS["nota"], color="#333333", linespacing=1.15)
            tx._plain_skip = True
        if self.scala:
            import edh_scala_grafica as SG
            for ax in self.assi:
                SG.aggiungi(ax, self.crs)
        return self.fig


def _n_righe(testo, larghezza_cm, chiaro=False):
    """Righe del testo di piede come lo scrive Impaginazione.chiudi (corpo FS['nota'], larghezza della figura meno 0,6 cm)."""
    return a_capo(testo, larghezza_cm - 0.6, FS["nota"], chiaro=chiaro).count("\n") + 1


def attribuzione(sorgente=ESRI):
    """Testo di attribuzione della sorgente contextily (Esri: «Tiles (C) Esri — Source: ...»); stringa di riserva se contextily manca."""
    try:
        import contextily as cx
        p = cx.providers
        for part in sorgente.split("."):
            p = p[part]
        return str(getattr(p, "attribution", None) or p.get("attribution", "")) or sorgente
    except Exception:
        return "Tiles © Esri — Source: Esri, Maxar, Earthstar Geographics, and the GIS User Community" if sorgente.startswith("Esri") else sorgente


def sfondo(ax, est, basemap=True, sorgente=ESRI):
    """Sfondo sotto i livelli (edh_export._add_basemap, una sola richiesta per area): l'attribuzione scritta da contextily dentro la mappa e tolta
    (va nel piede della figura con Impaginazione.chiudi). Ritorna True/False (scaricato o no) o None se basemap=False."""
    if not basemap:
        return None
    import edh_export as X
    prima, img_prima = list(ax.texts), list(ax.images)
    ok = bool(X._add_basemap(ax, 4326, sorgente))
    for t in list(ax.texts):
        if t not in prima:
            t.remove()
    limiti(ax, est)
    for im in ax.images:
        if not any(im is x for x in img_prima):
            im.set_zorder(0)      # solo lo sfondo scaricato va sotto; i raster gia disegnati (copertura arborea, consumo di suolo) restano sopra
    return ok


def scala_tonda(lo, hi, n=5):
    """(lo2, hi2, ticks): estremi della scala dei colori arrotondati per includere il minimo e il massimo reali, con passi «belli» (1, 2, 2,5, 5 per 10^k,
    MaxNLocator), al piu n numeri. Se i dati non hanno intervallo (lo = hi) ritorna (lo, hi, [lo])."""
    from matplotlib.ticker import MaxNLocator
    lo, hi = float(lo), float(hi)
    if not (np.isfinite(lo) and np.isfinite(hi)) or not hi > lo:
        return lo, hi, [lo]
    t = np.round(np.asarray(MaxNLocator(nbins=max(int(n) - 1, 1), steps=[1, 2, 2.5, 5, 10]).tick_values(lo, hi), dtype=float), 10)
    t = t + 0.0                                                    # niente «-0»
    return float(t[0]), float(t[-1]), [float(x) for x in t]


def nome_zona(nome):
    """Nome di zona per la lettura: i trattini bassi dei codici (Roma_Colosseo) diventano spazi."""
    return " ".join(str(nome).replace("_", " ").split())


# ---------------------------------------------------------------- legende
def barra(lax, cmap, vmin, vmax, etichetta="", dati=None, valore_unico=None, ticks=None, marca=None):
    """Barra di colore orizzontale nella fascia lax: etichetta sopra (a capo), cinque numeri sotto (virgola decimale).
    dati=(minimo, massimo) dei valori disegnati: se coincidono si mostra un solo numero. ticks: elenco esplicito dei numeri (predefinito: cinque equidistanti);
    marca: valore su cui tracciare una linea verticale (es. 1 = limite alto del range nella scala del pericolo). Ritorna la colorbar."""
    from matplotlib.cm import ScalarMappable
    from matplotlib.colors import Normalize
    fig = lax.figure
    pos = lax.get_position()
    Wcm, Hcm = fig.get_figwidth() / CM, fig.get_figheight() / CM
    wcm, hcm = pos.width * Wcm, pos.height * Hcm
    righe = _righe_etichetta(etichetta, wcm)
    top = pos.y1 - (righe * _RIGA + 0.05) / Hcm
    cax = fig.add_axes([pos.x0 + 0.02 * pos.width, top - 0.30 / Hcm, 0.96 * pos.width, 0.30 / Hcm])
    if etichetta:
        fig.text(pos.x0, pos.y1, a_capo(etichetta, wcm, FS["legenda"]), ha="left", va="top", fontsize=FS["legenda"], linespacing=1.1)
    vmin, vmax = float(vmin), float(vmax)
    if not vmax > vmin:
        vmax = vmin + max(abs(vmin) * 0.01, 1e-6)
    sm = ScalarMappable(norm=Normalize(vmin=vmin, vmax=vmax), cmap=cmap)
    sm.set_array([])
    cb = fig.colorbar(sm, cax=cax, orientation="horizontal")
    ticks_espliciti = ticks is not None
    if ticks is not None:
        ticks = [float(t) for t in ticks]
    elif dati is not None and np.isfinite(dati[0]) and np.isfinite(dati[1]) and abs(dati[1] - dati[0]) <= 1e-12 * max(1.0, abs(dati[0])):
        ticks = [float(dati[0])]
    else:
        n = 5 if wcm >= 9 else 3
        _, _, tt = scala_tonda(vmin, vmax, n)                     # numeri «belli» dentro la scala (con estremi tondi coincidono con gli estremi)
        ticks = [t for t in tt if vmin - 1e-9 * (vmax - vmin) <= t <= vmax + 1e-9 * (vmax - vmin)]
        if len(ticks) < 2:
            ticks = list(np.linspace(vmin, vmax, n))
    nd = None
    if len(ticks) > 1:
        nd = min(max(_decimali((vmax - vmin) / (len(ticks) - 1)) + (1 if (vmax - vmin) / (len(ticks) - 1) < 10 else 0), 0), 4)
        lab = [fmt(t, nd) for t in ticks]
        while len(set(lab)) < len(lab) and nd < 6:
            nd += 1
            lab = [fmt(t, nd) for t in ticks]
    else:
        lab = [fmt(ticks[0])]
    if ticks_espliciti:
        lab = [fmt(t, 2 if abs(t * 4 - round(t * 4)) < 1e-9 and abs(t * 2 - round(t * 2)) > 1e-9 else (1 if abs(t - round(t)) > 1e-9 else 0)) for t in ticks]
    cb.set_ticks(ticks)
    cb.set_ticklabels(lab)
    if marca is not None and vmin < marca < vmax:
        cb.ax.axvline(marca, color="black", linewidth=1.2)
    cb.ax.tick_params(labelsize=FS["legenda"], length=2, pad=1.5)
    cb.outline.set_linewidth(0.5)
    return cb


def voci(lax, handles, etichetta=None):
    """Legenda a voci (classi o simboli) nella fascia lax, su piu colonne, senza cornice."""
    if not handles:
        return None
    fig = lax.figure
    pos = lax.get_position()
    wcm = pos.width * fig.get_figwidth() / CM
    for h in handles:
        h.set_label(in_chiaro(h.get_label()))
    n_col = _colonne_voci([h.get_label() for h in handles], wcm)
    leg = lax.legend(handles=handles, loc="upper left", ncol=n_col, fontsize=FS["legenda"], frameon=False, borderaxespad=0.0, handlelength=1.4,
                     columnspacing=1.2, title=a_capo(etichetta, wcm, FS["legenda"]) if etichetta else None, title_fontsize=FS["legenda"], alignment="left")
    return leg


def scala_differenza(valori, pioggia=False):
    """(cmap, vmin, vmax) per una mappa di differenza futuro - storico: valori di segno misto -> scala divergente simmetrica attorno a zero;
    tutti dello stesso segno -> scala sequenziale dal minimo al massimo reali (cosi i colori distinguono le celle e la scala non mostra un segno assente)."""
    v = np.asarray(valori, dtype=float)
    v = v[np.isfinite(v)]
    if not len(v):
        return ("BrBG" if pioggia else "RdBu_r"), -1.0, 1.0
    lo, hi = float(v.min()), float(v.max())
    if lo < 0 < hi:
        m = max(abs(lo), abs(hi))
        return ("BrBG" if pioggia else "RdBu_r"), -m, m
    if hi <= lo:                      # campo costante: intervallo minimo attorno al valore, senza cambiare segno (0 resta il minimo)
        d = max(abs(lo) * 0.01, 1e-6)
        lo, hi = (lo - d if lo - d >= 0 or lo < 0 else 0.0), (hi + d if hi + d <= 0 or hi > 0 else 0.0)
        if hi <= lo:
            hi = lo + d
    if lo >= 0:
        return ("Greens" if pioggia else "Reds"), lo, hi
    return ("YlOrBr_r" if pioggia else "Blues_r"), lo, hi


def statistiche_griglia(da):
    """Statistiche tra le celle (pesi cos lat) di una mappa 2D: le stesse delle tabelle «Valori tra le celle» (edh_report_indici_nuovi.statistiche_spaziali)."""
    import edh_report_indici_nuovi as RN
    s = RN.statistiche_spaziali(da)
    return dict(n=s["n"], minimo=s["minimo"], mediana=s["mediana"], media=s["media"], massimo=s["massimo"])


def statistiche_zone(valori):
    """Statistiche tra le zone (non pesate, n.d. esclusi): le stesse delle tabelle «Valori d'area tra le zone»."""
    import pandas as pd
    v = pd.to_numeric(pd.Series(np.asarray(valori, dtype=float)), errors="coerce").dropna()
    if not len(v):
        return dict(n=0, minimo=np.nan, mediana=np.nan, media=np.nan, massimo=np.nan)
    return dict(n=int(len(v)), minimo=float(v.min()), mediana=float(v.median()), media=float(v.mean()), massimo=float(v.max()))


# ---------------------------------------------------------------- etichette delle zone senza sovrapposizioni
def etichette_zone(ax, gdf, colonna="zone_id", max_n=60, **kw):
    """Scrive il nome di ogni zona (trattini bassi mostrati come spazi) nel suo punto rappresentativo (8 pt, riquadro bianco). Se due etichette si sovrappongono,
    o una esce dalla mappa o copre un testo gia presente (scala, titoli), la si sposta nel posto libero piu vicino (sopra, sotto, a lato, a distanze crescenti)
    e la si collega al punto della zona con una linea guida sottile; si toglie solo se non c'e posto. Ritorna il numero di etichette scritte.
    Le etichette sono testi dell'asse: controlla_testi le verifica come ogni altro testo."""
    if gdf is None or not len(gdf) or colonna not in gdf.columns:
        return 0
    g = gdf.to_crs(4326)
    if len(g) > max_n:
        return 0
    st = dict(ha="center", va="center", fontsize=FS["zona"], color="black", zorder=12, bbox=dict(facecolor="white", alpha=0.75, edgecolor="none", pad=1.0))
    st.update(kw)
    ren = ax.figure.canvas.get_renderer()
    box_ax = ax.get_window_extent(ren)
    fermi = []                                           # riquadri (pixel) gia occupati: testi presenti sulla mappa e etichette scritte
    for t in ax.texts:
        if t.get_visible() and str(t.get_text()).strip():
            fermi.append(t.get_window_extent(ren))
    pts = [(nome_zona(r[colonna]), r.geometry.representative_point()) for _, r in g.iterrows()]
    n_ok = 0
    inv = ax.transData.inverted()
    for nome, p in pts:
        t = ax.text(p.x, p.y, nome, **st)
        b = t.get_window_extent(ren)
        w, h = b.width, b.height
        cx, cy = (b.x0 + b.x1) / 2, (b.y0 + b.y1) / 2     # centro desiderato (pixel); ax.text con ha/va center: coincide con il punto
        px, py = ax.transData.transform((p.x, p.y))

        def libero(bb):
            return (bb.x0 >= box_ax.x0 and bb.x1 <= box_ax.x1 and bb.y0 >= box_ax.y0 and bb.y1 <= box_ax.y1
                    and not any(_interseca(bb, o, 1.0) for o in fermi))
        if libero(b):
            fermi.append(b)
            n_ok += 1
            continue
        scelto = None
        passo = h * 1.15
        for k in range(1, 9):                            # distanze crescenti; per ogni distanza prima sopra e sotto, poi i lati e le diagonali
            r = k * passo
            for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (-1, 1), (1, -1), (-1, -1)):
                ox = dx * (w / 2 + 3 + (k - 1) * passo * 0.5) if dx else 0.0
                oy = dy * (r + h * 0.15)
                bb = type(b).from_extents(px + ox - w / 2, py + oy - h / 2, px + ox + w / 2, py + oy + h / 2)
                if libero(bb):
                    scelto = (px + ox, py + oy, bb)
                    break
            if scelto:
                break
        if scelto is None:
            t.remove()
            continue
        nx, ny, bb = scelto
        x_d, y_d = inv.transform((nx - (cx - px), ny - (cy - py)))     # punto di ancoraggio del testo (va/ha diversi dal centro)
        t.set_position((x_d, y_d))
        # linea guida dal punto della zona al bordo piu vicino dell'etichetta
        ex = min(max(px, bb.x0), bb.x1)
        ey = min(max(py, bb.y0), bb.y1)
        (lx0, ly0), (lx1, ly1) = inv.transform((px, py)), inv.transform((ex, ey))
        ln, = ax.plot([lx0, lx1], [ly0, ly1], color="black", linewidth=0.7, zorder=11, solid_capstyle="round", scalex=False, scaley=False)
        ax.plot([lx0], [ly0], marker="o", markersize=2.5, color="black", markeredgecolor="white", markeredgewidth=0.4, zorder=11, linestyle="none", scalex=False, scaley=False)
        fermi.append(bb)
        n_ok += 1
    return n_ok


# ---------------------------------------------------------------- grafici
def figura_grafico(altezza_cm=ALTEZZA_GRAFICO_CM, larghezza_cm=LARGHEZZA_UTILE_CM, dpi=150):
    """Figure (senza pyplot) a piena larghezza utile con layout vincolato: ritorna (fig, ax)."""
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    fig = Figure(figsize=(larghezza_cm * CM, altezza_cm * CM), dpi=dpi, layout="constrained")
    FigureCanvasAgg(fig)
    fig.get_layout_engine().set(h_pad=0.04, w_pad=0.04)
    return fig, fig.add_subplot()


def colonne_legenda(etichette, larghezza_cm, fontsize=FS["legenda"], max_col=4):
    """Numero di colonne della legenda sotto il grafico perché le voci (testo in chiaro, simbolo e spazi) stiano nella larghezza disponibile."""
    if not etichette:
        return 1
    em = fontsize / 72 * 2.54
    lw = [len(in_chiaro(str(t))) * 0.6 * em + 3.0 * em for t in etichette]
    for n in range(min(max_col, len(lw)), 0, -1):
        righe = [lw[i::n] for i in range(n)]
        if sum(max(c) for c in righe if c) <= larghezza_cm - 0.6:
            return n
    return 1


def stile_grafico(ax, titolo=None, xlabel=None, ylabel=None, legenda_sotto=True, ncol=None, assi_numerici="y"):
    """Corpi minimi, titolo ed etichette a capo, numeri con la virgola, legenda sotto l'asse (fuori dall'area dei dati)."""
    fig = ax.figure
    wcm = fig.get_figwidth() / CM
    larg_tit = wcm - 2.6               # il titolo e centrato sull'asse, piu stretto della figura (etichetta e tick a sinistra)
    if titolo is not None:
        ax.set_title(a_capo(titolo, larg_tit, FS["titolo"]), fontsize=FS["titolo"])
    else:
        ax.set_title(a_capo(ax.get_title(), larg_tit, FS["titolo"]), fontsize=FS["titolo"])
    if xlabel is not None:
        ax.set_xlabel(xlabel)
    if ylabel is not None:
        ax.set_ylabel(ylabel)
    ax.xaxis.label.set_fontsize(FS["etichetta"]); ax.yaxis.label.set_fontsize(FS["etichetta"])
    ax.set_ylabel(a_capo(ax.get_ylabel(), fig.get_figheight() / CM - 1.6, FS["etichetta"]))
    ax.tick_params(labelsize=FS["tick"])
    if assi_numerici:
        numeri_italiani(ax, assi_numerici)
    leg = ax.get_legend()
    if leg is not None:
        h, l = ax.get_legend_handles_labels()
        leg.remove()
        if legenda_sotto and h:
            fig.legend(h, l, loc="outside lower center", ncol=ncol or colonne_legenda(l, wcm), fontsize=FS["legenda"], frameon=False)
        elif h:
            ax.legend(h, l, fontsize=FS["legenda"])
    _etichetta_y_nell_asse(ax)
    return ax


def _etichetta_y_nell_asse(ax):
    """L'etichetta verticale e centrata sull'asse: se e piu lunga dell'altezza dell'asse (calcolata dopo il layout) esce dalla figura;
    la si rimanda a capo sull'altezza reale dell'asse."""
    lab = ax.get_ylabel()
    if not lab:
        return
    fig = ax.figure
    for k in range(3):
        fig.canvas.draw()
        ren = fig.canvas.get_renderer()
        h_ax = ax.get_window_extent(ren).height
        h_lab = ax.yaxis.label.get_window_extent(ren).height          # estensione verticale a schermo (l'etichetta e ruotata di 90°)
        if h_lab <= h_ax * 0.98:
            return
        cm_ax = h_ax / fig.dpi * 2.54
        ax.set_ylabel(a_capo(lab.replace("\n", " "), cm_ax * 0.85 * (0.9 ** k), ax.yaxis.label.get_fontsize()))


# ---------------------------------------------------------------- metadati e salvataggio
def _pulito(x):
    if isinstance(x, dict):
        return {str(k): _pulito(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_pulito(v) for v in x]
    if isinstance(x, (np.floating, float)):
        return float(x) if np.isfinite(x) else None
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, Path):
        return str(x)
    return x


def dirada_tick(fig, max_passi=4):
    """Toglie un tick ogni due (sullo stesso asse) finche le etichette dei tick si sovrappongono: pannelli stretti o assi con molte etichette.
    Lavora sulle posizioni dei tick visibili; non tocca assi senza tick. Disegna la figura."""
    from matplotlib.ticker import FixedLocator
    fig.canvas.draw()
    for ax in fig.axes:
        if not ax.axison:
            continue
        for axis in (ax.xaxis, ax.yaxis):
            for _ in range(max_passi):
                ren = fig.canvas.get_renderer()
                tl = _tick_visibili(axis)
                bb = [t.get_window_extent(ren) for t in tl if str(t.get_text()).strip()]
                if len(bb) < 3 or not any(_interseca(a, b) for a, b in zip(bb, bb[1:])):
                    break
                locs = [t.get_loc() for t in axis.get_major_ticks() if t.get_loc() is not None]
                lo, hi = sorted(axis.get_view_interval())
                locs = [x for x in locs if lo - 1e-9 * (hi - lo) <= x <= hi + 1e-9 * (hi - lo)]
                axis.set_major_locator(FixedLocator(locs[::2]))
                fig.canvas.draw()
    return fig


def salva(fig, path, dpi=150, meta=None):
    """Salva la figura alla sua misura (niente bbox «tight»: la misura e quella di pagina). Nei PNG scrive i metadati CHIAVE_META (JSON):
    meta + larghezza/altezza in cm, corpo minimo dei testi e numero di sovrapposizioni trovate. Ritorna il percorso."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        import sys
        PL = sys.modules.get("edh_plain")
        if PL is not None and "print_figure" in PL._ORIG and not getattr(fig, "_plain_skip", False):
            PL.humanize_figure(fig)            # come farebbe edh_plain al salvataggio: i controlli sotto misurano i testi finali
    except Exception:
        pass
    dirada_tick(fig)
    m = dict(meta or {})
    m.update(larghezza_cm=round(fig.get_figwidth() / CM, 3), altezza_cm=round(fig.get_figheight() / CM, 3), font_min_pt=font_min(fig),
             problemi_testo=len(controlla_testi(fig)))
    n_mappe = sum(bool(getattr(ax, "_edh_mappa", False)) for ax in fig.axes)
    if n_mappe:
        m["pannelli_mappa"] = n_mappe
    if any(getattr(ax, "_edh_scala_grafica", None) for ax in fig.axes):
        import edh_scala_grafica as SG
        m["scala_grafica"] = SG.informazioni(fig)
        m["problemi_scala"] = len(SG.controlla(fig))
    kw = {"metadata": {CHIAVE_META: json.dumps(_pulito(m), ensure_ascii=False)}} if p.suffix.lower() == ".png" else {}
    fig.savefig(p, dpi=dpi, **kw)
    return p


def leggi_meta(path_o_bytes):
    """Metadati CHIAVE_META di un PNG (percorso o bytes); None se assenti."""
    import io
    from PIL import Image
    src = io.BytesIO(path_o_bytes) if isinstance(path_o_bytes, (bytes, bytearray)) else path_o_bytes
    with Image.open(src) as im:
        t = (getattr(im, "text", None) or im.info or {}).get(CHIAVE_META)
    return json.loads(t) if t else None


# ---------------------------------------------------------------- controllo dei testi
def _interseca(a, b, tol=0.5):
    return (min(a.x1, b.x1) - max(a.x0, b.x0)) > tol and (min(a.y1, b.y1) - max(a.y0, b.y0)) > tol


def _tick_visibili(axis):
    lo, hi = sorted(axis.get_view_interval())
    eps = (hi - lo) * 1e-9
    out = []
    for t in list(axis.get_major_ticks()) + list(axis.get_minor_ticks()):
        loc = t.get_loc()
        if loc is None or not (lo - eps <= loc <= hi + eps) or not t.get_visible():
            continue
        out += [l for l in (t.label1, t.label2) if l.get_visible()]
    return out


def _testi_asse(ax):
    out = [ax.title, getattr(ax, "_left_title", None), getattr(ax, "_right_title", None)]
    if ax.axison:
        out += [ax.xaxis.label, ax.yaxis.label, ax.xaxis.get_offset_text(), ax.yaxis.get_offset_text()]
        for axis in (ax.xaxis, ax.yaxis):
            if axis.get_visible():
                out += _tick_visibili(axis)
    out += list(ax.texts)
    leg = ax.get_legend()
    return [t for t in out if t is not None], leg


def _visibile(t):
    if not t.get_visible() or (t.axes is not None and not t.axes.get_visible()):
        return False
    return bool(str(t.get_text()).strip())


def testi(fig):
    """[(Text, gruppo)] visibili e non vuoti della figura; gruppo identifica la legenda di appartenenza (None per i testi liberi)."""
    res, legende = [], []
    assi = []
    stack = list(fig.axes)
    while stack:
        a = stack.pop(0)
        if a in assi:
            continue
        assi.append(a)
        stack += list(getattr(a, "child_axes", []))
    for ax in assi:
        if not ax.get_visible():
            continue
        tt, leg = _testi_asse(ax)
        res += [(t, None) for t in tt]
        if leg is not None and leg.get_visible():
            legende.append(leg)
    legende += [l for l in fig.legends if l.get_visible()]
    for leg in legende:
        res += [(t, id(leg)) for t in list(leg.get_texts()) + [leg.get_title()]]
    res += [(t, None) for t in fig.texts]
    if getattr(fig, "_suptitle", None) is not None:
        res.append((fig._suptitle, None))
    visti, out = set(), []
    for t, g in res:
        if id(t) in visti or not _visibile(t):
            continue
        visti.add(id(t)); out.append((t, g))
    return out, legende


def font_min(fig):
    """Corpo minimo (pt, alla misura della figura) dei testi visibili."""
    tt, _ = testi(fig)
    return float(min((t.get_fontsize() for t, _ in tt), default=FS["tick"]))


def controlla_testi(fig, tol_px=0.5, fuori=True):
    """Elenco dei problemi di testo della figura (vuoto se nessuno): testi distinti che si sovrappongono, testi che si sovrappongono a una legenda
    di cui non fanno parte, testi (o legende) che escono dalla figura. Misure con il renderer Agg dopo il disegno."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    if not isinstance(fig.canvas, FigureCanvasAgg):
        FigureCanvasAgg(fig)
    fig.canvas.draw()
    ren = fig.canvas.get_renderer()
    tt, legende = testi(fig)
    boxes = []
    for t, g in tt:
        try:
            b = t.get_window_extent(ren)
        except Exception:
            continue
        if b.width <= 0 or b.height <= 0:
            continue
        boxes.append((t, g, b))
    prob = []
    fb = fig.bbox
    for i, (t, g, b) in enumerate(boxes):
        if fuori and (b.x0 < fb.x0 - tol_px or b.y0 < fb.y0 - tol_px or b.x1 > fb.x1 + tol_px or b.y1 > fb.y1 + tol_px):
            prob.append(f"fuori dalla figura: «{t.get_text()[:40]}»")
        for t2, g2, b2 in boxes[i + 1:]:
            if g is not None and g == g2:
                continue
            if _interseca(b, b2, tol_px):
                prob.append(f"sovrapposti: «{t.get_text()[:40]}» e «{t2.get_text()[:40]}»")
    for leg in legende:
        lb = leg.get_window_extent(ren)
        if fuori and (lb.x0 < fb.x0 - tol_px or lb.y0 < fb.y0 - tol_px or lb.x1 > fb.x1 + tol_px or lb.y1 > fb.y1 + tol_px):
            prob.append("legenda fuori dalla figura")
        for t, g, b in boxes:
            if g != id(leg) and _interseca(lb, b, tol_px):
                prob.append(f"testo sotto la legenda: «{t.get_text()[:40]}»")
    return prob


# ---------------------------------------------------------------- didascalie
def _n2(x):
    return "n.d." if x is None or not np.isfinite(x) else f"{x:,.2f}".replace(",", " ").replace(".", ",")


def testo_valori(path_o_meta, prefisso=", "):
    """Frammento di didascalia con i valori disegnati letti dai metadati della figura: «, valori mostrati da A a B (mediana M, media X)», con due decimali
    come le tabelle del report; per le mappe a classi le classi presenti. Stringa vuota se la figura non ha metadati."""
    m = path_o_meta if isinstance(path_o_meta, dict) else (leggi_meta(path_o_meta) if path_o_meta and Path(path_o_meta).exists() else None)
    if not m:
        return ""
    if m.get("tipo") == "mappa_classi":
        cl = m.get("classi_presenti") or []
        return f"{prefisso}classi presenti: " + ", ".join(cl) if cl else ""
    if m.get("dati_min") is None:
        cl = m.get("classi_presenti")
        return f"{prefisso}classi presenti: " + ", ".join(cl) if cl else ""
    st = str(m.get("statistiche", ""))
    dove = ("tra le zone" if st.startswith("zone") else "tra le sezioni di censimento" if st.startswith("sezioni")
            else "tra i pixel" if st.startswith("pixel") else "tra le celle")
    if _n2(m["dati_min"]) == _n2(m["dati_max"]):   # una sola zona (o valori tutti uguali): niente «da X a X», un solo valore
        sing = {"tra le zone": "della zona", "tra le sezioni di censimento": "di tutte le sezioni", "tra i pixel": "uniforme", "tra le celle": "uniforme"}[dove]
        return f"{prefisso}valore mostrato {sing}: {_n2(m['dati_min'])}"
    return (f"{prefisso}valori mostrati {dove} da {_n2(m['dati_min'])} a {_n2(m['dati_max'])} (mediana {_n2(m.get('dati_mediana'))}, media {_n2(m.get('dati_media'))})")
