# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Impaginazione «compatta» del report Word (parametro REPORT_LAYOUT del notebook: «compatto» o «completo»).

Completo: ogni indicatore ha la sua scheda nel corpo del report (descrizione, tabelle, mappa e grafico): con tanti indicatori il documento supera le 250 pagine.
Compatto: nel corpo, per ogni famiglia di indicatori, una tabella riassuntiva (storico, futuro, differenza, variazione percentuale) e piccoli multipli (mappe della
differenza futuro - storico e andamenti annui, nove riquadri per figura, scala propria per riquadro); le schede complete (descrizione, tabelle tra gli anni e tra le celle,
avvisi) stanno nell'appendice «Schede degli indicatori», senza ripetere mappa e grafico. Mappe e grafici a piena pagina restano nella cartella immagini e si ottengono
con REPORT_LAYOUT = «completo». I numeri sono gli stessi nei due modi: cambia solo la disposizione.

Provato con dati sintetici (test_report_compatto.py); non con dati EDH reali.
"""
import textwrap

import matplotlib
import numpy as np
import pandas as pd
from docx.shared import Pt

LAYOUT = ("compatto", "completo")
PER_FIGURA = 9
COLONNE = 3
ALTEZZA_RIGA_CM = 4.6
PREDEFINITO = "completo"          # argomento di build_report; il notebook passa REPORT_LAYOUT (predefinito «compatto»)


def normalizza(layout):
    """Valida il parametro: None -> predefinito; stringa non valida -> ValueError."""
    if layout is None:
        return PREDEFINITO
    l = str(layout).strip().lower()
    if l not in LAYOUT:
        raise ValueError(f"REPORT_LAYOUT deve essere uno tra {LAYOUT} (ricevuto {layout!r})")
    return l


def famiglia(v):
    """Famiglia tematica di un indicatore annuale di base (per le tabelle del report compatto)."""
    import edh_report_vars as V
    if v in V.RAIN:
        return "Precipitazione"
    if v in ("HDD", "CDD", "HDD_eurostat", "CDD_eurostat"):
        return "Gradi-giorno ed energia"
    if v == "wind_max":
        return "Vento"
    return "Temperatura e caldo"


def raggruppa(cards, chiave=famiglia, ordine=None):
    """[(nome, [schede])] nell'ordine delle famiglie (prima occorrenza) conservando l'ordine delle schede."""
    gruppi = {}
    for c in cards:
        gruppi.setdefault(chiave(c["var"]), []).append(c)
    nomi = list(ordine) if ordine else list(gruppi)
    return [(n, gruppi[n]) for n in nomi if n in gruppi] + [(n, g) for n, g in gruppi.items() if n not in nomi]


def _fmt(x):
    if x is None or not np.isfinite(x):
        return ""
    return f"{x:.3g}".replace(".", ",")


def _titolo(c, larghezza_cm):
    import edh_figure as F
    unit = c.get("unit_d")
    return F.a_capo(f"{c['label']}" + (f" ({unit})" if unit else ""), larghezza_cm, F.FS["tick"])


def _griglia(n):
    nc = min(COLONNE, n)
    return -(-n // nc), nc


def _figura(n, altezza_riga=ALTEZZA_RIGA_CM):
    import edh_figure as F
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    nr, nc = _griglia(n)
    fig = Figure(figsize=(F.LARGHEZZA_UTILE_CM * F.CM, nr * altezza_riga * F.CM), dpi=150, layout="constrained")
    FigureCanvasAgg(fig)
    fig.get_layout_engine().set(h_pad=0.03, w_pad=0.03)
    return fig, fig.subplots(nr, nc, squeeze=False)


def _nascondi_vuoti(assi, n):
    for ax in assi.ravel()[n:]:
        ax.set_axis_off()


def _differenza(c):
    d = c.get("d")
    if not d or d["h"].get("map") is None or d["f"].get("map") is None:
        return None
    dl = (d["f"]["map"] - d["h"]["map"])
    return dl if bool(np.isfinite(dl.values).any()) else None


def con_mappa(c):
    return _differenza(c) is not None


def multipli_mappe(cards, path, dpi=150):
    """Figura di piccoli multipli: mappa della differenza futuro - storico per cella di ogni scheda con griglia (scala propria, divergente centrata su zero;
    senza sfondo ne contorni delle zone). Ritorna il percorso, o None se nessuna scheda ha la griglia."""
    import edh_figure as F
    import edh_report_vars as V
    from matplotlib.ticker import FuncFormatter, MaxNLocator
    cs = [(c, _differenza(c)) for c in cards if con_mappa(c)]
    if not cs:
        return None
    fig, assi = _figura(len(cs))
    wp = F.LARGHEZZA_UTILE_CM / assi.shape[1] - 0.4
    for ax, (c, dl) in zip(assi.ravel(), cs):
        v = np.asarray(dl.values, dtype=float)
        m = float(np.nanmax(np.abs(v)))
        m = m if m > 0 else 1e-9
        lat, lon = dl["latitude"].values, dl["longitude"].values
        im = ax.pcolormesh(lon, lat, v, cmap="BrBG" if c["var"] in V.RAIN else "RdBu_r", vmin=-m, vmax=m, shading="nearest")
        ax.set_title(_titolo(c, wp), fontsize=F.FS["tick"])
        ax.set_xticks([]); ax.set_yticks([])
        ax.set_aspect("auto")
        cb = fig.colorbar(im, ax=ax, orientation="horizontal", pad=0.04, shrink=0.95, aspect=16)
        cb.locator = MaxNLocator(3)
        cb.formatter = FuncFormatter(lambda x, _p: _fmt(x))
        cb.update_ticks()
        cb.ax.tick_params(labelsize=F.FS["tick"])
    _nascondi_vuoti(assi, len(cs))
    F.salva(fig, path, dpi, dict(tipo="piccoli_multipli", sottotipo="mappe_differenza", indicatori=[c["var"] for c, _ in cs]))
    return path


def multipli_serie(cards, path, dpi=150):
    """Figura di piccoli multipli: andamento annuo (indicatori annuali) o ciclo mensile (variabili orarie) di ogni scheda, storico e futuro, scala propria. None se non ci sono schede."""
    import edh_figure as F
    from matplotlib.ticker import FuncFormatter, MaxNLocator
    cs = [c for c in cards if c.get("d")]
    if not cs:
        return None
    fig, assi = _figura(len(cs), 3.6)
    wp = F.LARGHEZZA_UTILE_CM / assi.shape[1] - 0.4
    for ax, c in zip(assi.ravel(), cs):
        for k, col in (("h", "tab:blue"), ("f", "tab:red")):
            d = c["d"][k]
            ax.plot(d["x"], d["mean"], color=col, lw=1.2)
        ax.set_title(_titolo(c, wp), fontsize=F.FS["tick"])
        ax.tick_params(labelsize=F.FS["tick"])
        ax.xaxis.set_major_locator(MaxNLocator(3, integer=True)); ax.yaxis.set_major_locator(MaxNLocator(3))
        ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _p: _fmt(x)))
        ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _p: f"{x:.0f}"))
        ax.grid(alpha=0.3)
    _nascondi_vuoti(assi, len(cs))
    F.salva(fig, path, dpi, dict(tipo="piccoli_multipli", sottotipo="serie", indicatori=[c["var"] for c in cs]))
    return path


def _a_pezzi(lista, n=PER_FIGURA):
    return [lista[i:i + n] for i in range(0, len(lista), n)]


def figure_famiglia(doc, state, cards, png_dir, prefisso, nome=""):
    """Inserisce nel documento i piccoli multipli (mappe e andamenti) delle schede, nove per figura, con didascalia. Ritorna il numero di figure inserite."""
    import edh_figure as F
    import edh_report as R
    from pathlib import Path
    png_dir = Path(png_dir)
    n = 0
    for i, blocco in enumerate(_a_pezzi(cards), 1):
        parte = f" ({i} di {-(-len(cards) // PER_FIGURA)})" if len(cards) > PER_FIGURA else ""
        elenco = ", ".join(c["label"] for c in blocco)
        for sotto, fn, cap in (("mappe", multipli_mappe, "variazione futuro - storico per cella della griglia climatica (senza sfondo né contorni; scala propria e centrata su zero per ogni riquadro)"),
                               ("serie", multipli_serie, "valore annuo medio d'area, storico (blu) e futuro (rosso); scala propria per ogni riquadro")):
            p = fn(blocco, png_dir / f"multipli_{prefisso}_{sotto}_{i}.png")
            if p is None:
                continue
            F.inserisci(doc, p)
            R._caption(doc, state, f"{nome + ': ' if nome else ''}{cap}{parte}. Riquadri: {elenco}.")
            n += 1
    return n


def _riga(c, tab, h0, h1, f0, f1):
    import edh_report as R
    import edh_nd as ND
    v = c if isinstance(c, str) else c["var"]
    r = tab.loc[v]
    return {"Indicatore": R.label(v), "Unità": R.ud(r["unita"]), f"Storico {h0}-{h1}": R.fnum(r["h_mean"], 2), f"Futuro {f0}-{f1}": R.fnum(r["f_mean"], 2),
            "Differenza": f"{r['delta']:+.2f}".replace(".", ","), "Var. %": ND.cella_report(r["delta_pct"], r["h_mean"], r["unita"], R.fnum),
            "Nota": "entro variabilità" if r["rumore"] else ""}


def tabella_riassuntiva(doc, tab, nomi, windows):
    """Tabella di tutti gli indicatori indicati: unità, media storica e futura, differenza, variazione percentuale (n.d. su basi piccole) e nota di variabilità."""
    import edh_report as R
    (h0, h1), (f0, f1) = windows
    nomi = [v for v in nomi if v in tab.index]
    if not nomi:
        return None
    t = pd.DataFrame([_riga(v, tab, h0, h1, f0, f1) for v in nomi])
    R._table(doc, t, widths=[5.0, 1.8, 2.3, 2.3, 1.9, 1.5, 2.2], size=8)
    return t


def sezione_annuali(doc, state, cards, tab, windows, png_dir, prefisso, titolo_n, livello_famiglie=2):
    """Corpo compatto di una sezione di indicatori annuali: per ogni famiglia sottosezione, tabella riassuntiva e piccoli multipli. titolo_n: numero della sezione."""
    for k, (nome, cs) in enumerate(raggruppa(cards), 1):
        doc.add_heading(f"{titolo_n}.{k} {nome}", livello_famiglie)
        tabella_riassuntiva(doc, tab, [c["var"] for c in cs], windows)
        figure_famiglia(doc, state, cs, png_dir, f"{prefisso}{k}", nome)


def tabella_orarie(doc, cards):
    """Tabella delle variabili orarie: media d'area storica e futura e variazione (riga «Media» della scheda)."""
    import edh_report as R
    righe = []
    for c in cards:
        t = c["table"]
        h, f = float(t.iloc[0]["Media"]), float(t.iloc[1]["Media"])
        righe.append({"Variabile": c["label"], "Unità": c.get("unit_d") or "", "Storico media": R.fnum(h, 2), "Futuro media": R.fnum(f, 2), "Differenza": f"{f - h:+.2f}".replace(".", ",")})
    if righe:
        R._table(doc, pd.DataFrame(righe), widths=[6.0, 2.0, 2.8, 2.8, 2.6], size=8)
    return righe


def nota_appendice(doc, numero):
    p = doc.add_paragraph(f"Le schede complete (descrizione, avvisi, tabelle tra gli anni e tra le celle) sono nell'appendice, sezione {numero}. "
                          "Le mappe e i grafici a piena pagina di ogni indicatore sono nella cartella delle immagini; il report completo si ottiene con REPORT_LAYOUT = completo.")
    p.runs[0].font.size = Pt(9)
    return p


def appendice_schede(doc, state, n, gruppi, cards_nuovi=None):
    """Appendice «Schede degli indicatori»: per ogni gruppo [(titolo, schede)] le schede senza mappa e grafico (tabelle e testi come nel report completo).
    cards_nuovi: schede degli indici aggiuntivi (edh_report_indici_nuovi), anch'esse senza figure salvo gli indici di classe."""
    import edh_report_vars as V
    doc.add_heading(f"{n}. Schede degli indicatori", 1)
    doc.add_paragraph("Per ogni indicatore: che cosa misura, come leggerlo, tabella tra gli anni di ciascun periodo e valori tra le celle. Mappe e grafici sono nei piccoli multipli "
                      "delle sezioni precedenti e, a piena pagina, nella cartella delle immagini (o con REPORT_LAYOUT = completo).")
    k = 0
    for titolo, schede in gruppi:
        if not schede:
            continue
        k += 1
        doc.add_heading(f"{n}.{k} {titolo}", 2)
        V.add_cards(doc, schede, state, f"{n}.{k}", con_figure=False, livello=3)
    if cards_nuovi:
        import edh_report_indici_nuovi as RN
        k += 1
        doc.add_heading(f"{n}.{k} Indici climatici aggiuntivi", 2)
        j = 0
        for nome, _lista in RN.GRUPPI:
            cg = [c for c in cards_nuovi if c.get("gruppo") == nome]
            if not cg:
                continue
            j += 1
            doc.add_heading(f"{n}.{k}.{j} {nome}", 3)
            for i, c in enumerate(cg, 1):
                RN._scheda_doc(doc, c, state, f"{n}.{k}.{j}.{i}", con_figure=False)
    return n
