"""Sezione «Osservazioni satellitari» del report e mappe per zona su sfondo satellitare Esri (indicatori di edh_sentinel_analisi).

Ogni indicatore disponibile ha una mappa per zona (sfondo Esri World Imagery con attribuzione, o la nota se lo sfondo manca) e i valori d'area tra le zone
(zone con dato, minimo, mediana, media, massimo). Un indicatore senza dati e dichiarato n.d. (non disponibile) e non produce mappa.
"""
from pathlib import Path

import numpy as np
import pandas as pd

import edh_sentinel_analisi as SN

CMAP = {"sat_ndvi_estivo": "YlGn", "sat_verde_ndvi_pct": "YlGn", "sat_lst_giorno_c": "YlOrRd", "sat_lst_notte_c": "YlOrRd", "sat_suhi_giorno_k": "RdBu_r", "sat_suhi_notte_k": "RdBu_r"}
ANOMALIE = ("sat_suhi_giorno_k", "sat_suhi_notte_k")
NOME_FILE = {c: f"sentinel_{c[4:]}.png" for c in SN.COLONNE}
DIDASCALIA = "su sfondo satellitare Esri World Imagery; valore per zona, bordo nero: zone"


def _f(x, nd=2):
    return "n.d." if x is None or not np.isfinite(float(x)) else f"{float(x):.{nd}f}".replace(".", ",")


def _nd(col):
    return 3 if col == "sat_ndvi_estivo" else (2 if col in ANOMALIE else 1)


def mappa_png(zones, col, path, dpi=150, basemap=True, basemap_source="Esri.WorldImagery"):
    """PNG di un indicatore per zona (poligoni colorati, scala in alto a sinistra) su sfondo satellitare Esri. Le anomalie usano una scala divergente simmetrica attorno a zero.
    Ritorna il percorso, o None se la colonna manca o non ha valori."""
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    import edh_export as X
    import edh_maplegend as ML
    if col not in zones.columns:
        return None
    v = pd.to_numeric(zones[col], errors="coerce")
    if not v.notna().any():
        return None
    g = zones.to_crs(4326).copy()
    g["_v"] = v.values
    lo, hi = float(v.min()), float(v.max())
    if col in ANOMALIE:
        m = max(abs(lo), abs(hi), 1e-9)
        lo, hi = -m, m
    elif col == "sat_verde_ndvi_pct":
        lo, hi = 0.0, 100.0
    if hi <= lo:
        hi = lo + 1e-9
    titolo = SN.ETICHETTE[col]
    unita = SN.UNITA.get(col, "")
    fig = Figure(figsize=(7, 6), dpi=dpi)
    FigureCanvasAgg(fig)
    ax = fig.subplots()
    g[g["_v"].notna()].plot(column="_v", ax=ax, cmap=CMAP[col], vmin=lo, vmax=hi, edgecolor="black", linewidth=0.8, alpha=0.75 if basemap else 1.0, legend=False)
    nd = g[g["_v"].isna()]
    if len(nd):
        nd.boundary.plot(ax=ax, color="#888888", linewidth=0.8, linestyle="--")   # zone senza dato: solo il contorno (n.d., non zero)
    for _, r in g.iterrows():
        c = r.geometry.representative_point()
        ax.annotate(str(r["zone_id"]) if "zone_id" in g.columns else "", (c.x, c.y), ha="center", fontsize=7, color="black",
                    bbox=dict(facecolor="white", alpha=0.6, edgecolor="none", pad=0.8))
    b = g.total_bounds
    ax.set_xlim(b[0], b[2]); ax.set_ylim(b[1], b[3] + 0.34 * (b[3] - b[1]))   # fascia in alto per la legenda: non copre nessuna zona
    ax.set_xlabel("Longitudine"); ax.set_ylabel("Latitudine"); ax.set_title(titolo, fontsize=10)
    if basemap:
        X.sfondo_con_nota(ax, 4326, basemap_source)
    ax.set_aspect(1 / max(float(np.cos(np.deg2rad((b[1] + b[3]) / 2))), 0.05))
    ML.add_inset_colorbar(ax, ML.scalar_mappable(CMAP[col], lo, hi), label=titolo + (f" [{unita}]" if unita else ""))
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(p, dpi=dpi, bbox_inches="tight")
    return p


def tabella_indicatore(zones, col):
    """Tabella dei valori d'area di un indicatore: Voce, Zone, Min, Mediana, Media, Max (n.d. escluso dalle statistiche)."""
    v = pd.to_numeric(zones[col], errors="coerce").dropna()
    nd = _nd(col)
    st = (v.min(), v.median(), v.mean(), v.max()) if len(v) else (np.nan,) * 4
    return pd.DataFrame([[SN.ETICHETTE[col] + (f" [{SN.UNITA[col]}]" if SN.UNITA.get(col) else ""), str(int(len(v))), *(_f(x, nd) for x in st)]],
                        columns=["Voce", "Zone", "Min", "Mediana", "Media", "Max"])


def tabella_zone(zones, colonne):
    z = zones["zone_id"].astype(str).tolist() if "zone_id" in zones.columns else [str(i) for i in zones.index]
    d = {"Zona": z}
    for c in colonne:
        d[SN.ETICHETTE[c].split(" (")[0] + (f" [{SN.UNITA[c]}]" if SN.UNITA.get(c) else "")] = [_f(x, _nd(c)) for x in pd.to_numeric(zones[c], errors="coerce")]
    return pd.DataFrame(d)


def testo_meta(meta):
    """Frasi su stato, anni, quota e fonti (nessuna credenziale)."""
    meta = meta or {}
    f = []
    st = meta.get("stato")
    if st == "non_eseguito":
        f.append("Le osservazioni satellitari non sono state ottenute in questa esecuzione: gli indicatori sono n.d. (non disponibili, non zero).")
    elif st == "parziale":
        f.append("Le osservazioni satellitari sono parziali: alcune richieste non sono riuscite o sono state saltate per rispettare le quote.")
    if meta.get("anni"):
        f.append("Estati considerate (giugno-agosto): " + ", ".join(str(a) for a in meta["anni"]) + ".")
    q = meta.get("quota")
    if q:
        f.append(f"Richieste a Copernicus Data Space in questa esecuzione: {q['richieste_esecuzione']}; Processing Unit stimate: {q['pu_stimate_esecuzione']:g} "
                 f"(quota mensile utenti generali: {q['limiti']['pu_mese']} PU e {q['limiti']['richieste_mese']} richieste). Le serie gia in cache non producono richieste.")
    if meta.get("fonti"):
        f.append("Fonti: " + "; ".join(dict.fromkeys(meta["fonti"])) + ".")
    f += list(meta.get("avvisi") or [])
    return list(dict.fromkeys(f))


def add_section(doc, state, n, sentinel, zones, png_dir=None, basemap=True, basemap_source="Esri.WorldImagery", dpi=150, risk=None):
    """Sezione «Osservazioni satellitari» del report Word (richiamata da edh_report_layout.build_report con sentinel=...). sentinel: risultato di edh_sentinel.esegui (o dict con 'meta')."""
    import edh_report as R
    from docx.shared import Cm, Pt
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    z = zones if any(c in zones.columns for c in SN.COLONNE) else SN.aggiungi_a_zone(zones, sentinel["tab"])
    meta = (sentinel or {}).get("meta", {})
    doc.add_heading(f"{n}. Osservazioni satellitari: vegetazione e temperatura superficiale", 1)
    doc.add_paragraph("NDVI estivo da Sentinel-2 e temperatura superficiale (LST) estiva da Landsat 8-9 (giorno) e Sentinel-3 SLSTR (notte), calcolati per zona da Copernicus Data Space. "
                      "Sono osservazioni del presente (non proiezioni) e descrivono la superficie, non l'aria. Non cambiano il rischio, salvo le opzioni dichiarate in basso "
                      "(modulatore del pericolo, peso del verde da NDVI in V, metodo dei pesi di riferimento LST), tutte spente per impostazione predefinita.")
    for fr in testo_meta(meta):
        doc.add_paragraph(fr).runs[0].font.size = Pt(9)
    disp = SN.disponibili(z)
    sv = SN.sintesi_valori(z)
    if len(sv):
        doc.add_paragraph("Valori d'area tra le zone (n.d. escluso dalle statistiche):").runs[0].font.size = Pt(9)
        t = sv.copy()
        t["Zone con dato"] = t["Zone con dato"].astype(int).astype(str)
        for c in ("Min", "Mediana", "Media", "Max"):
            t[c] = t[c].map(lambda x: _f(x, 2))
        R._table(doc, t, widths=[7, 1.8, 2, 2, 2, 2], size=8)
    k = 0
    for col in SN.COLONNE:
        k += 1
        doc.add_heading(f"{n}.{k} {SN.ETICHETTE[col]}", 2)
        doc.add_paragraph(SN.DESCRIZIONI[col])
        if col not in disp:
            doc.add_paragraph("Indicatore non disponibile in questa elaborazione (n.d.): nessuna mappa e nessun valore, nessuno zero sostitutivo.").runs[0].font.size = Pt(9)
            continue
        R._table(doc, tabella_indicatore(z, col), widths=[7, 1.5, 2, 2, 2, 2], size=8)
        if png_dir is not None or zones is not None:
            try:
                pm = mappa_png(z, col, Path(png_dir or ".") / NOME_FILE[col], dpi=dpi, basemap=basemap, basemap_source=basemap_source)
            except Exception as ex:
                pm = None
                doc.add_paragraph(f"Mappa non prodotta ({type(ex).__name__}: {ex}).").runs[0].font.size = Pt(9)
            if pm is not None:
                doc.add_picture(str(pm), width=Cm(13)); doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
                R._caption(doc, state, f"{SN.ETICHETTE[col]} {DIDASCALIA}.")
    if disp:
        doc.add_heading(f"{n}.{k + 1} Valori per zona", 2)
        R._table(doc, tabella_zone(z, disp), size=7)
        zc = z
        if risk is not None:
            si = [c for c in risk.columns if str(c).startswith("SI_") and not str(c).startswith("SI_mobilita")]
            if si and "zone_id" in risk.columns and "zone_id" in z.columns:
                zc = pd.DataFrame(z.drop(columns="geometry")).merge(pd.DataFrame(risk[["zone_id"] + si]).drop_duplicates("zone_id"), on="zone_id", how="left", suffixes=("", "_r"))
        cor = SN.correlazioni(zc, lst=[c for c in ("sat_lst_giorno_c", "sat_lst_notte_c") if c in disp])
        if len(cor):
            doc.add_heading(f"{n}.{k + 2} Correlazione tra temperatura superficiale e altri indicatori", 2)
            doc.add_paragraph("Correlazione di Spearman tra le zone: e un controllo diagnostico, non una prova di causalita. Le zone non sono campioni indipendenti, "
                              "quindi i p-value sono indicativi; con meno di cinque zone il valore e n.d.").runs[0].font.size = Pt(9)
            R._table(doc, SN.tabella_correlazioni_testo(cor), widths=[5, 5, 1.2, 2.2, 1.5], size=7)
    for fr in SN.LIMITI:
        doc.add_paragraph(fr).runs[0].font.size = Pt(9)
    mod = getattr(risk, "attrs", {}).get("modulatore_lst") if risk is not None else None
    if mod and mod.get("applicato"):
        doc.add_paragraph(SN.TESTO_MODULATORE + f" Peso {mod['peso']:g}, scala {mod['scala_k']:g} K: modulatore ATTIVO in questa elaborazione.").runs[0].font.size = Pt(9)
    return n
