# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Una mappa singola a larghezza utile per ciascuna categoria di punti: funzioni sensibili (scuole, ospedali, strutture per anziani) e mobilita
(fermate del trasporto pubblico, taxi, colonnine e stalli di ricarica, parcheggi e stalli, punti PUN: edh_mobilita.CATEGORIE).

Stile edh_figure: A4, sfondo satellitare Esri con attribuzione nel piede, barra di scala e nord (edh_scala_grafica), zone di analisi con bordo blu,
legenda sotto la mappa con il totale dei punti mostrati, quelli dentro le zone e il conteggio per zona; nel piede la fonte (OpenStreetMap, licenza ODbL,
e/o elenchi ufficiali) e la nota «un conteggio zero non prova l'assenza». Una categoria senza punti non ha una mappa vuota: mappe_categorie ritorna
una riga di testo (testo_assente) che il report scrive al posto della figura. Le mappe combinate (esposizione_funzioni_sensibili.png, mobilita_poi.png)
restano come panoramica. Provato in sandbox con dati sintetici e sfondo Esri reale; non provato con dati OSM reali ne in Colab.
"""
from pathlib import Path

import numpy as np
import pandas as pd

BLU = "#0057b8"
MAX_ZONE_LEGENDA = 24
MARGINE_ZONE = 0.30   # margine attorno alle zone (frazione del lato maggiore): le mappe a punti non si allargano ai punti lontani
NOTA_ZERO = "Un conteggio zero non prova l'assenza: OpenStreetMap e incompleto e gli elenchi ufficiali coprono solo una parte."
ODBL = "OpenStreetMap (© contributori OpenStreetMap, licenza ODbL)"


def testo_fonte(valori):
    """Fonte dichiarata dai valori della colonna fonte dei punti: OpenStreetMap (ODbL) e/o gli elenchi ufficiali indicati."""
    v = [str(x) for x in pd.Series(list(valori)).dropna().astype(str).unique() if str(x).strip() and str(x).lower() not in ("nan", "n.d.", "none")]
    osm = [x for x in v if "osm" in x.lower() or "openstreetmap" in x.lower()]
    altri = [x for x in v if x not in osm]
    parti = ([ODBL] if osm else []) + (["elenchi ufficiali: " + ", ".join(altri)] if altri else [])
    return "Fonte: " + ("; ".join(parti) if parti else "non dichiarata") + "."


def conteggi_per_zona(punti, zone, colonna="zone_id"):
    """(DataFrame Zona, Punti per zona poligonale; punti dentro almeno una zona). Zone puntiformi: conteggio non calcolato (n.d.)."""
    if zone is None or not len(zone):
        return pd.DataFrame(columns=["Zona", "Punti"]), 0
    z = zone.to_crs(4326)
    ids = z[colonna].astype(str).values if colonna in z.columns else np.array([str(i + 1) for i in range(len(z))])
    pol = ~z.geom_type.isin(["Point", "MultiPoint"]).values
    n, dentro = [], np.zeros(len(punti), dtype=bool)
    for g, ok in zip(z.geometry.values, pol):
        if not ok or punti is None or not len(punti):
            n.append(np.nan if not ok else 0)
            continue
        m = punti.geometry.intersects(g).values
        dentro |= m
        n.append(int(m.sum()))
    return pd.DataFrame({"Zona": ids, "Punti": n}), int(dentro.sum())


def _n(x):
    return "n.d." if pd.isna(x) else str(int(x))


def n_punti(n):
    return f"{n} punto" if n == 1 else f"{n} punti"


def testo_assente(nome):
    return f"{nome}: nessun punto disponibile nell'area di studio, mappa non prodotta. {NOTA_ZERO}"


def png_categoria(punti, zone, nome, colore, path, fonte=None, nota=None, dpi=150, basemap=True, basemap_source="Esri.WorldImagery", tipo_meta="mappa_punti_categoria",
                  categoria=None, gruppo=None):
    """Mappa singola dei punti di una categoria (stile edh_figure). Ritorna il percorso, None se non ci sono punti."""
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    import edh_figure as F
    if punti is None or not len(punti):
        return None
    p = punti.to_crs(4326)
    z = zone.to_crs(4326) if zone is not None and len(zone) else None
    tot_punti = len(p)
    if z is not None:
        # mappa centrata sulle zone con un margine ampio; i punti piu lontani (per esempio tutto il comune) non allargano l'inquadratura e si contano a parte
        est = F.estensione(z.total_bounds, margine=MARGINE_ZONE)
        x0, x1, y0, y1 = est["x0"], est["x1"], est["y0"], est["y1"]
        p = p[(p.geometry.x >= x0) & (p.geometry.x <= x1) & (p.geometry.y >= y0) & (p.geometry.y <= y1)]
    else:
        est = F.estensione(p.total_bounds, margine=0.08)
    fuori = tot_punti - len(p)
    cz, dentro = conteggi_per_zona(p, z)
    titolo = f"{nome}: punti nell'area di studio"
    etichetta = (f"Totale: {n_punti(len(p))} nella mappa" + (f" ({n_punti(fuori)} fuori dall'inquadratura non disegnati)" if fuori else "")
                 + (f", {dentro} dentro le zone; punti per zona:" if z is not None else "."))
    dv = p["da_verificare"].fillna(False).astype(bool).values if "da_verificare" in p.columns else np.zeros(len(p), dtype=bool)
    voci = [Line2D([0], [0], marker="o", linestyle="", markerfacecolor=colore, markeredgecolor="#222222", label=nome)]
    if dv.any():          # posizioni trovate per nome su OpenStreetMap: anello senza riempimento, da verificare
        voci.append(Line2D([0], [0], marker="o", linestyle="", markerfacecolor="white", markeredgecolor=colore, markeredgewidth=1.6,
                           label=f"da verificare: posizione trovata per nome su OSM ({int(dv.sum())})"))
    if len(cz):
        mostra = cz.head(MAX_ZONE_LEGENDA)
        voci += [Patch(facecolor="none", edgecolor=BLU, linewidth=1.2, label=f"{r.Zona}: {_n(r.Punti)}") for r in mostra.itertuples()]
        if len(cz) > MAX_ZONE_LEGENDA:
            voci.append(Patch(facecolor="none", edgecolor="none", label=f"altre {len(cz) - MAX_ZONE_LEGENDA} zone: tabella nel report"))
    col_fonte = "fonte_dato" if "fonte_dato" in p.columns else ("fonte" if "fonte" in p.columns else None)
    fonte = fonte or testo_fonte(p[col_fonte] if col_fonte else [])
    nota_piede = " ".join(x for x in (fonte, nota, NOTA_ZERO, "Bordo blu: zone di analisi." if z is not None else None) if x)
    L = F.Impaginazione(est, 1, titolo=titolo, legende=[{"tipo": "voci", "nomi": [v.get_label() for v in voci], "etichetta": etichetta}], nota=nota_piede, dpi=dpi, sorgente=basemap_source)
    ax = L.ax
    if z is not None:
        z.boundary.plot(ax=ax, color=BLU, linewidth=1.4, zorder=4)
    ax.scatter(p.geometry.x[~dv], p.geometry.y[~dv], s=30, c=colore, edgecolors="white" if basemap else "#222222", linewidths=0.6, zorder=5)
    if dv.any():
        ax.scatter(p.geometry.x[dv], p.geometry.y[dv], s=42, facecolors="white", edgecolors=colore, linewidths=1.6, zorder=6)
    F.limiti(ax, est)
    ok = F.sfondo(ax, est, basemap, basemap_source)
    F.voci(L.legende[0], voci, etichetta=etichetta)
    L.chiudi(ok if basemap else None, basemap_source)
    meta = dict(tipo=tipo_meta, categoria=categoria, gruppo=gruppo, titolo=titolo, legenda="punti", voci=[v.get_label() for v in voci], etichetta_legenda=etichetta, pannelli=1,
                punti_totale=int(len(p)), punti_fuori_inquadratura=int(fuori), punti_nelle_zone=dentro, conteggi_zone={r.Zona: (None if pd.isna(r.Punti) else int(r.Punti)) for r in cz.itertuples()},
                fonte=nota_piede, sfondo=basemap_source if basemap else None, sfondo_ok=ok, punti_da_verificare=int(dv.sum()))
    meta["didascalia"] = (f"{nome}: {n_punti(len(p))} nella mappa" + (f" ({n_punti(fuori)} fuori inquadratura)" if fuori else "") + (f", {dentro} dentro le zone di analisi" if z is not None else "")
                          + " (sfondo satellitare Esri World Imagery; contorni blu: zone).")
    F.salva(L.fig, path, dpi, meta)
    import matplotlib.pyplot as plt
    plt.close(L.fig)
    return Path(path)


def mappe_categorie(punti, zone, categorie, outdir, prefisso="poi", colonna="categoria", gruppo=None, nota=None, dpi=150, basemap=True, basemap_source="Esri.WorldImagery"):
    """Una mappa per ogni categoria di `categorie` ({id: (nome, colore)}), nello stesso ordine: outdir/<prefisso>_<id>.png.
    Ritorna [dict(categoria, nome, n, png, testo)]: png None e testo = riga da scrivere al posto della mappa se la categoria non ha punti o la mappa fallisce."""
    od = Path(outdir)
    od.mkdir(parents=True, exist_ok=True)
    out = []
    for cat, (nome, col) in categorie.items():
        sub = punti[punti[colonna] == cat] if punti is not None and len(punti) and colonna in punti.columns else None
        n = 0 if sub is None else int(len(sub))
        r = dict(categoria=cat, nome=nome, n=n, png=None, testo=None)
        if n == 0:
            r["testo"] = testo_assente(nome)
        else:
            try:
                r["png"] = png_categoria(sub, zone, nome, col, od / f"{prefisso}_{cat}.png", nota=nota, dpi=dpi, basemap=basemap, basemap_source=basemap_source,
                                         categoria=cat, gruppo=gruppo)
            except Exception as ex:                       # una mappa che non si riesce a disegnare non blocca le altre ne il report
                r["testo"] = f"{nome}: mappa non prodotta ({type(ex).__name__}: {ex})."
        out.append(r)
    return out


def aggiungi_al_report(doc, state, esiti, introduzione=None):
    """Scrive nel report, per ogni categoria, la mappa con didascalia oppure la riga di testo. Ritorna il numero di mappe inserite."""
    import edh_figure as F
    import edh_report as R
    from docx.shared import Pt
    if introduzione:
        doc.add_paragraph(introduzione)
    n = 0
    for r in esiti:
        if r["png"] is not None:
            F.inserisci(doc, r["png"])
            m = F.leggi_meta(r["png"]) or {}
            R._caption(doc, state, m.get("didascalia") or r["nome"])
            n += 1
        else:
            doc.add_paragraph(r["testo"]).runs[0].font.size = Pt(9)
    return n
