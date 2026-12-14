# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Struttura del report: inquadramento iniziale, schede in ordine logico, grafici CMCC sotto la variabile a cui si riferiscono e dati inerenti subito dopo.

Il build_report originale (edh_report) accodava i grafici CMCC in blocco a fine sezione, nell'ordine della lista ricevuta, lontani dalle schede; le schede seguivano l'ordine del dizionario e il report
non aveva un inquadramento. Qui: (1) sezione 1 con la schermata GIS fornita (screens['inquadramento'] o frame_png) oppure una mappa generata (sfondo satellitare Esri, zone, celle del modello, scala,
nord), una mappa di contesto e la tabella delle zone; senza internet la mappa e senza sfondo (dichiarato nella didascalia). (2) Schede per gruppo (temperatura, soglie, ondate di calore, gradi-giorno,
umidita e vento, precipitazione; indici composti per famiglia). (3) Radar e warming stripes sotto la temperatura oraria, rosa dei venti sotto il vento, precipitazioni mensili e intensita sotto la
precipitazione, soglie mensili dopo le schede dei giorni di soglia (con tabella delle differenze), grafici di Heat Index, Humidex e temperatura apparente dopo la rispettiva famiglia (con tabella dei
giorni per classe nei due periodi). Grafici senza scheda vanno a fine sezione; PNG non riconosciuti in 'Altri grafici'. I grafici CMCC non sono modificati.
apply() sostituisce edh_report.build_report (stessi argomenti piu frame_png): chiamarla PRIMA di edh_plain.apply(). Provato con moduli del report sostituiti da versioni minime, non con dati EDH reali.
Non conosce grafici CMCC con nomi diversi da quelli di edh_cmcc; la mappa generata non e una schermata GIS vera (per quella: frame_png).
"""
import re
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt
import edh_nd as ND

IND_ORDER = ("tmean", "TXx", "TNx", "TNn", "summer_days", "hot_days", "very_hot_days", "tropical_nights", "frost_days", "heatwave_events", "heatwave_days",
             "heatwave_maxlen", "HDD", "CDD", "HDD_eurostat", "CDD_eurostat", "rh_mean", "wind_mean", "wind_max", "prcptot", "prcptot_etccdi", "rx1day", "rx5day", "wet_days", "heavy_rain_days", "cdd_dry")
BASE_ORDER = ("t2m_c", "rh", "wind10", "pr_mm_h")
COMP_ORDER = ("heat_index", "humidex", "apparent_t", "wbgt", "utci", "tmr")
THRESH_VARS = ("summer_days", "hot_days", "very_hot_days", "tropical_nights", "frost_days")
FIG_RULES = (("radar_T_", "t2m_c"), ("Anomalia_T_", "t2m_c"), ("rosa_venti_", "wind10"), ("precipitazioni_medie_", "pr_mm_h"), ("intensita_precipitazioni_", "pr_mm_h"),
             ("soglie_temperatura_", "soglie"), ("heat_index_", "heat_index"), ("humidex_", "humidex"), ("temperatura_apparente", "apparent_t"))
SECTION_OF = {"t2m_c": "base", "wind10": "base", "pr_mm_h": "base", "soglie": "ind", "heat_index": "comp", "humidex": "comp", "apparent_t": "comp"}
CSV_OF = {"soglie": "differenze_soglie_temperatura.csv", "heat_index": "heat_index_serie_annuali.csv", "humidex": "humidex_serie_annuali.csv"}
WIDE_FIGS = ("radar_T_", "rosa_venti")
_ORIG = {}


# ---------------------------------------------------------------- ordine e abbinamento (funzioni pure)
def family(var):
    """Famiglia di un indice composto ('heat_index', 'humidex', 'apparent_t', 'wbgt', 'utci', 'tmr') oppure None."""
    v = str(var)
    if v.startswith("h_"):
        v = v[2:]
    return next((f for f in COMP_ORDER if v.startswith(f)), None)


def card_anchor(card):
    """Ancora di una scheda: la variabile oraria, 'soglie' per i giorni di soglia, la famiglia per gli indici composti, altrimenti None."""
    v = card["var"]
    if card.get("kind") == "oraria":
        return v
    if v in THRESH_VARS:
        return "soglie"
    return family(v)


def order_cards(cards, section):
    """Schede in ordine logico. section: 'base' (temperatura, umidita, vento, precipitazione), 'ind' (per gruppo), 'comp' (per famiglia, poi nome)."""
    cards = list(cards)
    if section == "base":
        rank = {v: i for i, v in enumerate(BASE_ORDER)}
        return sorted(cards, key=lambda c: (rank.get(c["var"], len(rank)), str(c["var"])))
    if section == "ind":
        rank = {v: i for i, v in enumerate(IND_ORDER)}
        return sorted(cards, key=lambda c: (rank.get(c["var"], len(rank)), str(c["var"])))
    if section == "comp":
        rank = {f: i for i, f in enumerate(COMP_ORDER)}
        return sorted(cards, key=lambda c: (rank.get(family(c["var"]), len(rank)), str(c["var"])))
    return cards


def match_figures(figs):
    """({ancora: [percorsi in ordine]}, [percorsi non riconosciuti]). Solo PNG."""
    by, rest = {}, []
    for f in sorted((Path(x) for x in (figs or []) if str(x).lower().endswith(".png")), key=lambda p: p.name):
        k = next((i for i, (pre, _) in enumerate(FIG_RULES) if f.name.startswith(pre)), None)
        if k is None:
            rest.append(f)
        else:
            by.setdefault((k, FIG_RULES[k][1]), []).append(f)
    out = {}
    for (k, anchor), lst in sorted(by.items()):
        out.setdefault(anchor, []).extend(lst)
    return out, rest


def figure_caption(path):
    """Didascalia italiana: nome del grafico dall'inventario del report, con periodo e scenario se ricavabili dal nome del file."""
    name = Path(path).stem
    label, pre = None, ""
    try:
        import edh_report_sections as S
        for lab, prefix, exts, origin, where, kind in S.INVENTORY:
            if kind == "cmcc" and name.startswith(prefix) and len(prefix) > len(pre):
                label, pre = lab, prefix
    except ImportError:
        pass
    if label is None:
        return name.replace("_", " ") + " (rappresentazione CMCC)"
    rest = name[len(pre):].strip("_")
    detail = rest.replace("_vs_", " contro ").replace("_", " ") if re.search("[0-9]", rest) else ""
    return f"{label}" + (f": {detail}" if detail else "") + " (rappresentazione CMCC)."


def find_csv(paths, name):
    for p in paths or []:
        for d in (Path(p).parent.parent / "Tabelle", Path(p).parent):
            if (d / name).exists():
                return d / name
    return None


def class_table(csv_path, windows):
    """Giorni medi all'anno per classe nei due periodi, dal CSV italiano di edh_cmcc (colonne scenario, anno, classi). DataFrame numerico o None."""
    try:
        d = pd.read_csv(csv_path, sep=";", decimal=",", encoding="utf-8-sig")
        (h0, h1), (f0, f1) = windows
        classes = [c for c in d.columns if c not in ("scenario", "anno")]
        rows = []
        for sc, g in d.groupby("scenario"):
            for c in classes:
                a = pd.to_numeric(g.loc[g["anno"].between(h0, h1), c], errors="coerce").mean()
                b = pd.to_numeric(g.loc[g["anno"].between(f0, f1), c], errors="coerce").mean()
                rows.append(dict(scenario=sc, classe=c, storico=a, futuro=b, differenza=b - a))
        return pd.DataFrame(rows) if rows else None
    except Exception:
        return None


def threshold_table(csv_path):
    """Differenze dei giorni di soglia dal CSV di edh_cmcc, con intestazioni in italiano. DataFrame numerico o None."""
    try:
        d = pd.read_csv(csv_path, sep=";", decimal=",", encoding="utf-8-sig")
        return d[["scenario", "indicatore", "periodo_storico", "periodo_futuro", "valore_storico_medio_annuo", "valore_futuro_medio_annuo",
                  "differenza_assoluta_giorni_anno", "differenza_percentuale"]]
    except Exception:
        return None


def zone_table(zones):
    """Zone con superficie (km2) e centro (gradi), nome da zone_id o name."""
    import geopandas as gpd
    zu = zones.to_crs(zones.estimate_utm_crs())
    c = gpd.GeoSeries(zu.geometry.centroid, crs=zu.crs).to_crs(4326)
    col = next((k for k in ("zone_id", "name", "nome") if k in zones.columns), None)
    names = [str(x) for x in (zones[col] if col else zones.index)]
    area = [float(a) / 1e6 if g.geom_type not in ("Point", "MultiPoint") else np.nan for a, g in zip(zu.geometry.area, zu.geometry)]
    return pd.DataFrame({"Zona": names, "area": area, "lat": [p.y for p in c], "lon": [p.x for p in c]})


# ---------------------------------------------------------------- mappa di inquadramento
def frame_map(zones, clim, path, wide=False, basemap=True, basemap_source="Esri.WorldImagery", dpi=170, title=""):
    """Mappa PNG di inquadramento: sfondo satellitare, zone (contorno giallo, punti a stella), celle del modello (riquadri bianchi), barra di scala e nord (edh_scala_grafica, da Impaginazione.chiudi).
    wide=True: contesto piu ampio con il riquadro dell'inquadramento in rosso. Impaginata per A4 da edh_figure: larghezza utile, estensione = zone con margine
    (nessuno stiramento), legenda dei simboli sotto la mappa, attribuzione Esri nel piede. Ritorna (percorso, sfondo_ok)."""
    import geopandas as gpd
    import shapely
    import matplotlib.patheffects as pe
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch, Rectangle
    import edh_figure as F
    z = zones.to_crs(4326)
    utm = z.estimate_utm_crs()
    minx, miny, maxx, maxy = z.to_crs(utm).total_bounds
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
    half_d = max(max(maxx - minx, maxy - miny) / 2 * 1.25, 1000.0)
    half = max(half_d * 6, 8000.0) if wide else half_d

    def bounds(h):
        return gpd.GeoSeries([shapely.box(cx - h, cy - h, cx + h, cy + h)], crs=utm).to_crs(4326).total_bounds

    bd = bounds(half_d)
    est = F.estensione(bounds(half) if wide else z.total_bounds, margine=0.0 if wide else 0.10, lato_min_gradi=0.02)
    handles = []
    polys, pts = z[~z.geom_type.isin(["Point", "MultiPoint"])], z[z.geom_type.isin(["Point", "MultiPoint"])]
    if len(polys):
        handles.append(Patch(facecolor="#ffd400", edgecolor="#ffd400", alpha=0.6, label="Zone di studio"))
    if len(pts):
        handles.append(Line2D([0], [0], marker="*", color="none", markerfacecolor="#ffd400", markeredgecolor="black", markersize=12, label="Punto di interesse"))
    cells = None
    try:
        import xarray as xr
        import edh_climate as E
        ds = clim["ind_h"]
        v = next(k for k in ds.data_vars if "latitude" in ds[k].dims and "longitude" in ds[k].dims)
        da = ds[v]
        for d in [d for d in da.dims if d not in ("latitude", "longitude")]:
            da = da.isel({d: 0})
        cells = E.grid_gdf(xr.ones_like(da))
        if len(cells) > 4000:
            cells = None
        else:
            handles.append(Patch(facecolor="#9a9a9a", edgecolor="white", linewidth=1.2, label="Celle del modello climatico (contorno bianco)"))
    except Exception:
        cells = None
    if wide:
        handles.append(Line2D([0], [0], color="red", lw=2, label="Riquadro dell'inquadramento di dettaglio"))
    L = F.Impaginazione(est, 1, titolo=title or None, legende=[{"tipo": "voci", "nomi": [h.get_label() for h in handles]}] if handles else None, dpi=dpi)
    fig, ax = L.fig, L.ax
    if cells is not None:
        cells.boundary.plot(ax=ax, color="white", linewidth=0.4 if wide else 0.9, alpha=0.75, zorder=2)
    if len(polys):
        polys.plot(ax=ax, facecolor="#ffd400", edgecolor="none", alpha=0.20, zorder=3)
        polys.boundary.plot(ax=ax, color="#ffd400", linewidth=2.2, zorder=3)
    if len(pts):
        pts.plot(ax=ax, marker="*", color="#ffd400", edgecolor="black", markersize=220, zorder=5)
    if wide:
        ax.add_patch(Rectangle((bd[0], bd[1]), bd[2] - bd[0], bd[3] - bd[1], fill=False, edgecolor="red", linewidth=2.0, zorder=6))
    F.limiti(ax, est)
    ok = F.sfondo(ax, est, basemap, basemap_source)
    if not wide and len(z) <= 12:
        col = next((k for k in ("zone_id", "name", "nome") if k in z.columns), None)
        zz = z.assign(_et=z[col].astype(str) if col else [str(i + 1) for i in range(len(z))])
        F.etichette_zone(ax, zz, "_et", color="white", fontweight="bold", fontsize=9, bbox=None, va="bottom" if len(pts) else "center",
                         path_effects=[pe.withStroke(linewidth=2.5, foreground="black")])
    if handles:
        F.voci(L.legende[0], handles)
    L.chiudi(ok if basemap else None, basemap_source)
    meta = dict(tipo="mappa_inquadramento", titolo=title, legenda="voci", voci=[h.get_label() for h in handles], pannelli=1, sfondo=basemap_source if basemap else None, sfondo_ok=ok)
    F.salva(fig, path, dpi, meta)
    plt.close(fig)
    return Path(path), bool(ok)


def _correzione_quota(doc, num, corr, qdm=None):
    """Sottosezione «Correzione di quota»: stato (attiva, applicata o saltata con il motivo) e, se applicata, tabella per zona (quota della zona, quota media
    della cella del clima, differenza, correzione in K, numero di celle, stato), nota di metodo, ordine con la QDM e limiti. corr: dizionario di edh_quota_serie.prepara."""
    import edh_report as R
    import edh_quota_serie as QS
    from docx.shared import Pt
    doc.add_heading(f"{num} Correzione di quota (temperatura e punto di rugiada)", 2)
    doc.add_paragraph(corr.get("messaggio") or "Correzione di quota: nessuna informazione.")
    if corr.get("applicata") and corr.get("tabella") is not None and not corr.get("solo_albedo"):
        g = f"{corr['gradiente_k_km']:g}".replace(".", ",")
        p = doc.add_paragraph(f"Correzione per zona (media pesata per area delle coppie zona-cella; DT = −{g} K/km × (quota zona − quota cella in km)). Colonna «Differenza»: quota zona meno quota cella, negativa se la zona è più bassa della cella e positiva se è più alta. Colonna «Correzione»: DT sommata alla temperatura della cella, positiva (zona più calda) se la zona è più bassa della cella e negativa (più fredda) se è più alta:")
        p.runs[0].font.size = Pt(9)
        p.paragraph_format.keep_with_next = True
        R._table(doc, QS.tabella_correzione_report(corr["tabella"]), widths=[2.8, 1.9, 1.9, 1.9, 2.0, 1.3, 3.6], size=8)
        doc.add_paragraph("Metodo. Per ogni coppia (zona, cella del modello che interseca la zona) si somma DT alle serie orarie di temperatura e di punto di rugiada della cella "
                          "(umidità relativa circa costante); poi si calcolano, per ogni coppia, tutti gli indicatori (gradi, giorni e ore sopra soglia, UTCI, WBGT, heat index, "
                          "indici nuovi con soglie percentili ricalcolate sulla serie corretta) e la zona aggrega le coppie con i pesi d'area degli indicatori del clima. "
                          "La quota della cella è quella reale del dataset (mai assunta). Le mappe e l'Excel per cella restano i valori della cella del modello.").runs[0].font.size = Pt(9)
        doc.add_paragraph("Ordine con la QDM. " + (QS.ordine_con_qdm(bool(qdm), corr.get("origine_quota_cella")) if qdm is not None else (corr.get("ordine_qdm") or QS.ordine_con_qdm()))).runs[0].font.size = Pt(9)
        doc.add_paragraph("Limiti. " + " ".join(corr.get("limiti") or QS.LIMITI)).runs[0].font.size = Pt(9)


# ---------------------------------------------------------------- costruzione del documento
def _box(doc, R, items):
    t = doc.add_table(rows=1, cols=1); t.style = "Table Grid"; c = t.rows[0].cells[0]; R._shade(c, "EDEDED"); c.text = ""
    r = c.paragraphs[0].add_run("Assunzioni di questa sezione"); r.bold = True; r.font.size = Pt(9)
    for s in items:
        q = c.add_paragraph("• " + s); q.runs[0].font.size = Pt(8.5)
    doc.add_paragraph()


def _picture(doc, path, width_cm=None):
    """Immagine centrata a larghezza utile della pagina (edh_figure.inserisci: rapporto dei lati mantenuto, altezza entro l'80% dell'area utile).
    width_cm: ignorato se maggiore della larghezza utile (compatibilita con le chiamate precedenti, che usavano 11-16 cm)."""
    import edh_figure as F
    return F.inserisci(doc, path)


def add_framing(doc, state, number, zones, clim, tmp, location, screens=None, frame_png=None, basemap=True, basemap_source="Esri.WorldImagery", dpi=170):
    import edh_report as R
    doc.add_heading(f"{number}. Inquadramento dell'area", 1)
    shot = (screens or {}).get("inquadramento") or frame_png
    shot = Path(shot) if shot and Path(shot).exists() else None
    _box(doc, R, ["Le mappe mostrano le zone analizzate e le celle della griglia del modello climatico (circa 5 km): i valori climatici sono medie su cella, non misure puntuali.",
                  "Mappa generata con sfondo satellitare Esri; richiede internet: senza connessione compare senza sfondo." if shot is None else
                  "La prima immagine è la schermata del sistema informativo geografico fornita; la seconda è generata con sfondo satellitare Esri.",
                  "Superfici e centri calcolati nel sistema di coordinate metrico (UTM) adatto all'area."])
    if zones is None or len(zones) == 0:
        doc.add_paragraph(f"{location}: zone non disponibili, inquadramento cartografico non generato.")
        return
    zt = zone_table(zones)
    tot = float(np.nansum(zt["area"].values))
    kind = "punto di interesse" if (zones.geom_type.isin(["Point", "MultiPoint"]).all()) else "zone"
    doc.add_paragraph(f"{location}: {len(zones)} {'punto di interesse' if kind == 'punto di interesse' and len(zones) == 1 else kind}"
                      + (f", superficie complessiva {R.fnum(tot, 2)} km²" if tot > 0 else "")
                      + f", centro a {R.fnum(float(zt['lat'].mean()), 4)}° di latitudine e {R.fnum(float(zt['lon'].mean()), 4)}° di longitudine.")
    tmp = Path(tmp); tmp.mkdir(parents=True, exist_ok=True)
    ok_d = ok_w = None
    if shot is not None:
        _picture(doc, shot, 15)
        R._caption(doc, state, f"Inquadramento dell'area di studio: schermata del sistema informativo geografico ({location}).")
    else:
        p, ok_d = frame_map(zones, clim, tmp / "inquadramento_dettaglio.png", False, basemap, basemap_source, dpi, f"{location}: inquadramento")
        _picture(doc, p, 15)
        R._caption(doc, state, f"Inquadramento dell'area di studio ({location}): contorno giallo = zone, riquadri bianchi = celle del modello climatico"
                   + ("" if ok_d else "; sfondo cartografico non disponibile") + ".")
    p, ok_w = frame_map(zones, clim, tmp / "inquadramento_contesto.png", True, basemap, basemap_source, dpi, f"{location}: contesto territoriale")
    _picture(doc, p, 15)
    R._caption(doc, state, "Contesto territoriale dell'area di studio: il riquadro rosso indica l'inquadramento di dettaglio" + ("" if ok_w else "; sfondo cartografico non disponibile") + ".")
    t = zt.head(15)
    tab = pd.DataFrame({"Zona": t["Zona"], "Superficie (km²)": t["area"].map(lambda x: "-" if not np.isfinite(x) else R.fnum(x, 3)),
                        "Latitudine del centro": t["lat"].map(lambda x: R.fnum(x, 4)), "Longitudine del centro": t["lon"].map(lambda x: R.fnum(x, 4))})
    R._table(doc, tab, widths=[4.5, 3.5, 4, 4], size=8)
    if len(zt) > 15:
        doc.add_paragraph(f"Prime 15 zone su {len(zt)}.").runs[0].font.size = Pt(9)


def _add_extras(doc, state, anchor, paths, windows):
    import edh_report as R
    for p in paths:
        _picture(doc, p, 13 if p.name.startswith(WIDE_FIGS) else 15)
        R._caption(doc, state, figure_caption(p))
    csv = find_csv(paths, CSV_OF[anchor]) if anchor in CSV_OF and paths else None
    if csv is None:
        return
    if anchor == "soglie":
        d = threshold_table(csv)
        if d is not None and len(d):
            multi = d["scenario"].nunique() > 1
            h, f = str(d["periodo_storico"].iloc[0]), str(d["periodo_futuro"].iloc[0])
            tab = pd.DataFrame({**({"Scenario": d["scenario"]} if multi else {}), "Indicatore": d["indicatore"],
                                f"Storico {h} (giorni/anno)": d["valore_storico_medio_annuo"].map(lambda x: R.fnum(x, 1)),
                                f"Futuro {f} (giorni/anno)": d["valore_futuro_medio_annuo"].map(lambda x: R.fnum(x, 1)),
                                "Differenza (giorni/anno)": d["differenza_assoluta_giorni_anno"].map(lambda x: R.fnum(x, 1)),
                                "Variazione percentuale": d["differenza_percentuale"].map(lambda x: R.fnum(x, 0))})
            doc.add_paragraph("Dati del grafico: giorni medi all'anno sopra o sotto soglia nei due periodi.").runs[0].font.size = Pt(9)
            R._table(doc, tab, size=8)
    else:
        d = class_table(csv, windows)
        if d is not None and len(d):
            (h0, h1), (f0, f1) = windows
            multi = d["scenario"].nunique() > 1
            tab = pd.DataFrame({**({"Scenario": d["scenario"]} if multi else {}), "Classe": d["classe"],
                                f"Storico {h0}-{h1} (giorni/anno)": d["storico"].map(lambda x: R.fnum(x, 1)),
                                f"Futuro {f0}-{f1} (giorni/anno)": d["futuro"].map(lambda x: R.fnum(x, 1)),
                                "Differenza (giorni/anno)": d["differenza"].map(lambda x: R.fnum(x, 1))})
            doc.add_paragraph("Dati del grafico: giorni medi all'anno per classe nei due periodi (massimo giornaliero dell'indice nella classe).").runs[0].font.size = Pt(9)
            R._table(doc, tab, size=8)


def _renumber_last_heading(doc, text):
    for p in reversed(doc.paragraphs):
        if p.style.name == "Heading 2":
            p.text = text
            return


def section_cards(doc, state, cards, number, section, placement, windows, V):
    """Schede della sezione in ordine logico, con i grafici CMCC e i dati inerenti dopo l'ultima scheda della loro variabile. placement: {ancora: [percorsi]} (modificato: gli usati sono tolti)."""
    mine = {a: placement[a] for a in list(placement) if SECTION_OF.get(a) == section}
    if cards is None:
        for a in list(mine):
            _add_extras(doc, state, a, placement.pop(a), windows)
        return
    ordered = order_cards(cards, section)
    last = {}
    for i, c in enumerate(ordered):
        last[card_anchor(c)] = i
    for i, c in enumerate(ordered, 1):
        V.add_cards(doc, [c], state, number)
        _renumber_last_heading(doc, f"{number}.{i} {c['label']}")
        a = card_anchor(c)
        if a in mine and last.get(a) == i - 1 and a in placement:
            _add_extras(doc, state, a, placement.pop(a), windows)
    for a in [a for a in mine if a in placement]:
        _add_extras(doc, state, a, placement.pop(a), windows)


def finalizza_impaginazione(doc):
    """Impaginazione di figure e tabelle: l'immagine resta legata alla didascalia (keep with next sull'immagine, didascalia non divisa), spazio prima\
    dell'immagine e dopo la didascalia, spazio sopra il paragrafo che segue una tabella, e il breve paragrafo che introduce una tabella resta\
    con la tabella. Agisce solo su paragrafi del corpo del documento (non su quelli dentro le celle). Ritorna (figure, tabelle) toccate."""
    import re
    from docx.shared import Pt
    from docx.text.paragraph import Paragraph
    from docx.oxml.ns import qn
    corpo = list(doc.element.body.iterchildren())
    n_fig = n_tab = 0
    for i, el in enumerate(corpo):
        if el.tag == qn("w:p"):
            par = Paragraph(el, doc)
            pf = par.paragraph_format
            testo = par.text.strip()
            prec = corpo[i - 1] if i else None
            succ = corpo[i + 1] if i + 1 < len(corpo) else None
            if el.findall(".//" + qn("w:drawing")):
                pf.keep_with_next = True
                if pf.space_before is None or pf.space_before < Pt(8):
                    pf.space_before = Pt(8)
                n_fig += 1
            elif re.match(r"Figura \d+\.", testo):
                pf.keep_together = True
                if pf.space_after is None or pf.space_after < Pt(8):
                    pf.space_after = Pt(8)
            elif prec is not None and prec.tag == qn("w:tbl") and testo:
                if pf.space_before is None or pf.space_before < Pt(6):
                    pf.space_before = Pt(6)
            if succ is not None and succ.tag == qn("w:tbl") and testo and len(testo) < 300 and not el.findall(".//" + qn("w:drawing")):
                pf.keep_with_next = True
        elif el.tag == qn("w:tbl"):
            n_tab += 1
            succ = corpo[i + 1] if i + 1 < len(corpo) else None
            if succ is not None and succ.tag == qn("w:p") and succ.findall(".//" + qn("w:drawing")):
                pass   # lo spazio sopra l'immagine e gia impostato
    return n_fig, n_tab


def _qn_p():
    from docx.oxml.ns import qn as _qn
    return _qn("w:p")


def finalizza_tabelle(doc):
    """Tabelle lunghe su piu pagine: prima riga ripetuta come intestazione (w:tblHeader), righe divisibili tra pagine (nessun w:cantSplit) e nessun keep-with-next nelle celle
    (che legherebbe l'intera tabella al blocco seguente e la sposterebbe tutta a pagina nuova). Si applica a tutte le tabelle con piu di una riga; ritorna il numero di tabelle."""
    from docx.oxml import OxmlElement as _Oxml
    from docx.oxml.ns import qn as _qn
    n = 0
    from docx.shared import Pt as _Pt
    from docx.text.paragraph import Paragraph as _Par
    for t in doc.tables:
        sib = t._tbl.getnext()      # il paragrafo (o la figura) che segue una tabella non la tocca: almeno 8 pt di spazio prima
        if sib is not None and sib.tag == _qn_p():
            pf = _Par(sib, doc._body).paragraph_format
            if pf.space_before is None or pf.space_before < _Pt(8):
                pf.space_before = _Pt(8)
        if len(t.rows) < 2:
            continue
        n += 1
        for i, row in enumerate(t.rows):
            trpr = row._tr.get_or_add_trPr()
            for e in trpr.findall(_qn("w:cantSplit")):
                trpr.remove(e)
            for e in trpr.findall(_qn("w:tblHeader")):
                trpr.remove(e)
            if i == 0:
                trpr.append(_Oxml("w:tblHeader"))
            for c in row.cells:
                for p in c.paragraphs:
                    if p.paragraph_format.keep_with_next:
                        p.paragraph_format.keep_with_next = None
                    if p.paragraph_format.keep_together:
                        p.paragraph_format.keep_together = None
    finalizza_impaginazione(doc)
    return n


def build_report(out, path, location="Area di studio", figures=None, title="Report sull'adattamento climatico: analisi delle criticità e indirizzi per il progetto", template=None,
                 map_vars=("tmean", "tropical_nights"), key_indicators=None, author=None, images_dir=None, reuse=True,
                 per_variable=True, variables=None, screens=None, basemap=True, basemap_source="Esri.WorldImagery", png_dir=None, png_dpi=170, frame_png=None, esposizione_png=None, esposizione_strati=None,
                 indici_nuovi=None, indici_nuovi_kw=None, sottoindici="auto", mobilita=None, sentinel=None, validazione=None, erba_acqua=None, terreno=None, correzione_quota=None, cams=None,
                 layout=None, albedo=None, emissivita=None, superfici=None, raster_strati=None, raster_sentinel=None, esito_raster=None, comprimi_immagini=True):
    """Come edh_report.build_report, con inquadramento iniziale e grafici CMCC sotto le variabili inerenti. frame_png: schermata GIS dell'area (facoltativa).
    esposizione_png: PNG (o elenco di PNG) di edh_mappe_esposizione; se indicato aggiunge la sezione «Dati di esposizione e vulnerabilità» prima del rischio (default None: report invariato).
    esposizione_strati: dict di edh_mappe_esposizione.prepara_strati per la tabella dei conteggi (facoltativo).
    validazione: None (cerca il rapporto di validazione ERA5 nelle cartelle di output), dict del rapporto o percorso di un rapporto JSON (o di una cartella): il report lo integra nei limiti e negli avvisi delle schede; senza rapporto non esprime alcun giudizio.
    sottoindici: "auto" (default: aggiunge la sezione «Rischio per sotto-indice» solo se il rischio e del modello multi, risk.attrs['modello']=='multi'; con il modello legacy il report resta invariato), True o False.
    mobilita: None (default: report invariato) o il risultato di edh_mobilita.esegui: aggiunge la sezione «Accessibilita e mobilita» (descrittiva, offerta e non domanda) prima del rischio.
    erba_acqua: None (default: report invariato) o il risultato di edh_erba_acqua.esegui: aggiunge la sezione «Copertura erbacea e corpi idrici» (quote, distanze dall'acqua, grafici e mappe per zona)
    terreno: None (default: report invariato) o il risultato di edh_terreno.esegui: aggiunge la sezione «Quota, pendenza ed esposizione» (descrittiva, quota media, pendenza media e quota esposta a sud e sud-ovest per zona, grafici e mappe).
    sentinel: None (default: report invariato) o il risultato di edh_sentinel.esegui: aggiunge la sezione «Osservazioni satellitari» (NDVI, LST, anomalie per zona, mappe su Esri e valori d'area) prima del rischio; le colonne sat_* delle zone hanno la precedenza.
    cams: None (default: report invariato) o il risultato di edh_cams.esegui come lo restituisce la pipeline (res['cams']): aggiunge la sezione «Radiazione solare CAMS» (fonte, curva kd(kt) contro Erbs, confronto climatologico con la radiazione del modello, effetto sulla Tmr, limiti e attribuzione) prima del rischio; con stato diverso da 'ok' la sezione e un paragrafo che dichiara il motivo.
    albedo: None (default: report invariato) o l'oggetto ALBEDO della sezione 5e (edh_albedo.prepara_zone, con metti_effetto): aggiunge la sezione «Albedo da Sentinel-2» (albedo per zona, confronto con l'albedo del modello, effetto su Tmr, UTCI e WBGT, limiti) dopo le osservazioni satellitari; con fonte «modello» il report non cambia.
    superfici: None (default: report invariato) o l'oggetto SUPERFICI della sezione 5e (edh_superfici.prepara, con ALBEDO componi_albedo): aggiunge la sezione «Albedo e emissività per classe di superficie» (tabella con fonti, frazioni di classe, confronto delle tre albedo, banda della Tmr, avvisi).
    emissivita: None (default: report invariato) o l'oggetto EMISSIVITA della sezione 5e (edh_emissivita.prepara): aggiunge la sezione «Emissività del costruito» (con la fonte e l'anno usati) (metodo, valori, quota costruita per zona, LST di zona prima e dopo, limiti) dopo la sezione dell'albedo; con EMISSIVITA_COSTRUITO = sobrino il report non cambia.
    layout: None o "completo" (default: ogni indicatore ha la scheda nel corpo del report) oppure "compatto" (nel corpo tabelle riassuntive per famiglia e piccoli multipli, schede in appendice;
    edh_report_compatto). Il notebook passa REPORT_LAYOUT (predefinito «compatto»).
    indici_nuovi: None (default: report invariato), dict di edh_indici_nuovi.indici_nuovi_da_clim oppure True/'auto' (calcolato qui con indici_nuovi_kw); aggiunge la sezione
    «Indici climatici aggiuntivi» dopo gli indici composti, con schede, statistiche tra celle e metodo in appendice. out['climate'] e gli indicatori esistenti non cambiano.
    raster_strati, raster_sentinel: raster gia in memoria (STRATI_MAPPA e RASTER_SENTINEL del notebook, chiave -> (DataArray, crs)): le sezioni satellitari, albedo,
    quota costruita, erba e acqua, terreno mostrano il raster alla risoluzione nativa (edh_report_raster) al posto della mappa per zona; senza raster la mappa per zona
    resta con la nota del motivo. esito_raster: risultato di edh_sentinel_raster.prepara (anno della composita e motivi dei raster saltati).
    comprimi_immagini: True (predefinito) riduce i PNG del documento a 256 colori e al piu 170 dpi alla larghezza di pagina (edh_figure.comprimi_docx); i numeri non cambiano."""
    import edh_report as R
    import edh_report_sections as S
    import edh_report_compatto as CP
    layout = CP.normalizza(layout)
    compat = layout == "compatto"
    clim, zones, risk = out["climate"], out.get("zones"), (out.get("risk") or {}).get("risk") if out.get("risk") else None
    sens = (out.get("risk") or {}).get("sensitivity") if out.get("risk") else None
    (h0, h1), (f0, f1) = clim["windows"]
    key_indicators = R.KEY if key_indicators is None else key_indicators
    images_dir = Path(images_dir) if images_dir else Path(path).parent / "immagini"
    png_dir = Path(png_dir) if png_dir else Path(path).parent / "report_png"
    tab = R.indicator_table(clim)
    has_risk = risk is not None and len(risk) > 0
    ctx = dict(h0=h0, h1=h1, f0=f0, f1=f1, risk=has_risk, prov=S.provenance(zones),
               sentinel=sentinel is not None and sentinel is not False, erba_acqua=erba_acqua is not None and erba_acqua is not False, terreno=terreno is not None and terreno is not False, mobilita=mobilita is not None and mobilita is not False, qdm=bool(out.get("qdm")), cams=bool(cams) and cams.get("stato") == "ok", albedo=bool(albedo) and albedo.get("stato") not in (None, "non_richiesto") and albedo.get("fonte") != "tabella", superfici=bool(superfici) and superfici.get("tabella") is not None, emissivita=bool(emissivita) and emissivita.get("stato") not in (None, "non_richiesto"))   # gruppi di formule opzionali
    import edh_report_methods as _MM
    _MM.imposta_anni(h0, h1, f0, f1)   # i testi fissi riportano gli anni reali delle finestre
    doc = Document(template) if template else Document()
    st = doc.styles["Normal"]; st.font.name = "Calibri"; st.font.size = Pt(10.5)
    sec = doc.sections[0]
    import edh_figure as F
    F.imposta_a4(doc)                     # A4 verticale (python-docx crea Letter): area utile 16,6 x 24,7 cm
    fp = sec.footer.paragraphs[0]; fp.alignment = WD_ALIGN_PARAGRAPH.CENTER; fp.add_run("Pagina "); R._field(fp, "PAGE")
    state = {"fig": 0, "zone_mappe": zones}
    import edh_report_raster as RR
    ras = RR.raccogli(raster_strati, raster_sentinel)
    import edh_report_stato as ST
    import edh_report_limiti as LIM; ctx["validazione"] = state["validazione"] = LIM.prepara(validazione, [images_dir, png_dir, Path(out.get("outdir")) if out.get("outdir") else None, Path(path).parent], ctx.get("qdm"))   # rapporto di validazione ERA5: avvisi nelle schede e numeri nei limiti
    tmp = Path(path).parent / "report_figure"; tmp.mkdir(parents=True, exist_ok=True)
    cards, V = None, None
    if per_variable:
        import edh_report_vars as V
        cards = V.variable_cards(clim, zones, variables=variables, outdir=png_dir, images_dir=images_dir, reuse=reuse,
                                 basemap=basemap, basemap_source=basemap_source, screens=screens, dpi=png_dpi)
    figs = [Path(f) for f in (figures or []) if str(f).lower().endswith(".png")]
    placement, others = match_figures(figs)
    windows = ((h0, h1), (f0, f1))

    doc.add_heading(title, 0)
    doc.add_paragraph(f"{location}").runs[0].font.size = Pt(14)
    meta = pd.DataFrame([("Periodo storico", f"{h0}-{h1}"), ("Periodo futuro", f"{f0}-{f1}"), ("Scenario", "SSP3-7.0"), ("Dati", "Earth Data Hub / DestinE Climate DT"),
                         ("Data", datetime.now().strftime("%d/%m/%Y")), ("Autore", author or "")], columns=["Voce", "Valore"])
    R._table(doc, meta, widths=[4, 10], size=9)
    box = doc.add_table(rows=1, cols=1); box.style = "Table Grid"; c = box.rows[0].cells[0]; R._shade(c, "FFF2CC")
    c.text = ST.riquadro_copertina(state["validazione"])
    c.paragraphs[0].runs[0].font.size = Pt(9)
    import edh_licenza as LI; LI.applica(doc)   # colophon, piede di pagina e autore del file: © titolare, CC BY 4.0 per testo e figure, EUPL-1.2 per il software
    doc.add_paragraph(); R._field(doc.add_paragraph(), " ".join(["TOC", R.BS + "o", '"1-2"', R.BS + "h", R.BS + "z", R.BS + "u"])); doc.add_page_break()
    import edh_report_normativa as RN; RN.add_premessa(doc)   # premessa normativa non numerata (rimandi [N#] e [D#] alla bibliografia)
    import edh_report_riepilogo as RP; RP.aggiungi(doc, risk if has_risk else None, zones, png_dir=png_dir, dpi=min(int(png_dpi), 150), state=state, radar=False)   # valutazione riassuntiva dopo la premessa (il radar e quello ampliato dell'adattamento)
    import edh_adattamento as AD; AD.aggiungi(doc, risk if has_risk else None, zones, png_dir=png_dir, dpi=min(int(png_dpi), 150), state=state, sentinel=sentinel)   # radar delle criticità, famiglie d'intervento PNACC, pericoli dell'Appendice A

    n = 1
    add_framing(doc, state, n, zones, clim, tmp, location, screens, frame_png, basemap, basemap_source, png_dpi)

    n += 1
    doc.add_heading(f"{n}. Sintesi esecutiva", 1)
    for _s in AD.sintesi_esecutiva(risk if has_risk else None, zones, sentinel):
        doc.add_paragraph(_s)
    S.add_assumptions(doc, "sintesi", ctx)
    ST.aggiungi_avvertenza_sintesi(doc, state["validazione"])
    for s in R.highlights(tab, risk):
        doc.add_paragraph(s, style="List Bullet")

    n += 1
    doc.add_heading(f"{n}. Area, dati e metodo", 1); S.add_assumptions(doc, "area", ctx)
    doc.add_paragraph(f"Le variabili orarie del modello climatico (temperatura, umidità, vento, precipitazione) sono estratte sulla griglia che copre l'area di studio. "
                      f"Gli indicatori annuali sono calcolati per ogni anno e riassunti con minimo, massimo, mediana e media tra gli anni dei periodi {h0}-{h1} e {f0}-{f1}. "
                      "Le serie d'area usano la media pesata con il coseno della latitudine. La differenza è futuro meno storico. I contenuti seguono l'ordine: dati di base, indicatori, indici composti, rischio; formule e riferimenti sono nelle appendici.")
    if zones is not None:
        doc.add_paragraph(f"Zone analizzate: {len(zones)}.")
    import edh_wbgt_liljegren as _WL
    doc.add_paragraph(("Impaginazione compatta: nel corpo tabelle riassuntive e piccoli multipli per famiglia di indicatori, schede complete nell'appendice «Schede degli indicatori». " if compat else
                       "Impaginazione completa: ogni indicatore ha la sua scheda nel corpo del report. ")
                      + "Metodo WBGT: " + ("bilancio di energia di globo e bulbo umido naturale (Liljegren et al. 2008); albedo del suolo: "
                         + ("albedo di zona (WBGT_ALBEDO_SUOLO = True), 0,45 senza albedo di zona." if _WL.albedo_suolo_attiva() else "fissa 0,45 (WBGT_ALBEDO_SUOLO = False).")
                         if _WL.metodo_corrente() == "liljegren" else "approssimato (bulbo umido psicrometrico di Stull; sottostima la WBGT al sole di circa 3-4 °C).")).runs[0].font.size = Pt(9)
    for v in [v for v in map_vars if v in tab.index and "latitude" in clim["ind_h"].dims]:
        p = (screens or {}).get(v) or (R._have(images_dir, f"delta_{v}.png") if reuse else None) or R.delta_map_png(clim, v, tmp / f"mappa_{v}.png", zones, basemap=basemap, basemap_source=basemap_source)
        _picture(doc, p, 11)
        import edh_figure as F
        R._caption(doc, state, f"Variazione futuro - storico di {R.label(v)} per cella della griglia climatica (contorni blu: zone)" + F.testo_valori(p) + ".")

    n += 1
    doc.add_heading(f"{n}. Dati di base: variabili orarie del modello", 1); S.add_assumptions(doc, "base", ctx)
    doc.add_paragraph("Variabili da cui derivano tutti gli indicatori: temperatura a 2 m, umidità relativa, vento a 10 m e precipitazione. Sotto ogni variabile: scheda con tabella, mappa e ciclo mensile, "
                      "poi i grafici climatologici della stessa variabile (radar e anomalia termica sotto la temperatura, rosa dei venti sotto il vento, precipitazioni mensili e intensità sotto la precipitazione).")
    if cards is not None and compat:
        base_cards = [c for c in cards if c["kind"] == "oraria"]
        CP.tabella_orarie(doc, base_cards)
        CP.tabella_distribuzione(doc, base_cards)
        CP.figure_famiglia(doc, state, base_cards, tmp, "base", "Variabili orarie")
        CP.nota_appendice(doc, "«Schede degli indicatori»")
        section_cards(doc, state, None, n, "base", placement, windows, V)       # grafici CMCC e dati inerenti, senza le schede
    elif cards is not None:
        section_cards(doc, state, [c for c in cards if c["kind"] == "oraria"], n, "base", placement, windows, V)
    else:
        doc.add_paragraph("Schede per variabile non incluse (per_variable=False): statistiche orarie nel file Excel.")
        section_cards(doc, state, None, n, "base", placement, windows, V)
    if others:
        doc.add_paragraph("Altri grafici forniti, non associati a una variabile del report:").runs[0].font.size = Pt(9)
        for p in others:
            _picture(doc, p, 15)
            R._caption(doc, state, figure_caption(p))

    n += 1
    doc.add_heading(f"{n}. Indicatori derivati dai dati di base", 1); S.add_assumptions(doc, "indicatori", ctx)
    ks = [k for k in key_indicators if k in tab.index]
    if ks and not compat:
        t1 = pd.DataFrame([{"Indicatore": R.label(k), "Unità": R.ud(tab.loc[k, "unita"]),
                            f"Storico {h0}-{h1}: media (min-max)": f"{R.fnum(tab.loc[k, 'h_mean'])} ({R.fnum(tab.loc[k, 'h_min'])}-{R.fnum(tab.loc[k, 'h_max'])})",
                            f"Futuro {f0}-{f1}: media (min-max)": f"{R.fnum(tab.loc[k, 'f_mean'])} ({R.fnum(tab.loc[k, 'f_min'])}-{R.fnum(tab.loc[k, 'f_max'])})",
                            "Differenza": f"{tab.loc[k, 'delta']:+.1f}".replace(".", ","), "Var. %": ND.cella_report(tab.loc[k, "delta_pct"], tab.loc[k, "h_mean"], tab.loc[k, "unita"], R.fnum),
                            "Nota": "entro variabilità" if tab.loc[k, "rumore"] else ""} for k in ks])
        R._table(doc, t1, widths=[4.2, 1.6, 3.4, 3.4, 1.5, 1.2, 2.2], size=8)
        doc.add_paragraph("Min, max e media sono calcolati tra gli anni di ciascun periodo sulla media d'area. L'elenco completo è nelle appendici (output in forma di dati)."
                          + (" " + ND.NOTA_BREVE if ND.serve_nota(tab.loc[ks]) else "")).runs[0].font.size = Pt(9)
    if cards is not None and compat:
        ind_cards = order_cards([c for c in cards if c["kind"] == "annuale" and not S.is_composite(c["var"])], "ind")
        CP.sezione_annuali(doc, state, ind_cards, tab, windows, tmp, "ind", n)
        doc.add_paragraph("Min, max e media sono calcolati tra gli anni di ciascun periodo sulla media d'area; le mappe sono per cella. " + (ND.NOTA_BREVE if ND.serve_nota(tab.loc[[c["var"] for c in ind_cards if c["var"] in tab.index]]) else "")).runs[0].font.size = Pt(9)
        CP.nota_appendice(doc, "«Schede degli indicatori»")
        section_cards(doc, state, None, n, "ind", placement, windows, V)
    elif cards is not None:
        section_cards(doc, state, [c for c in cards if c["kind"] == "annuale" and not S.is_composite(c["var"])], n, "ind", placement, windows, V)
    else:
        section_cards(doc, state, None, n, "ind", placement, windows, V)

    n += 1
    doc.add_heading(f"{n}. Indici composti di comfort e stress termico", 1); S.add_assumptions(doc, "composti", ctx)
    comp = tab[[S.is_composite(v) for v in tab.index]]
    doc.add_paragraph("Indici calcolati combinando più variabili di base (temperatura, umidità, vento, radiazione): Heat Index, Humidex, temperatura apparente, WBGT, UTCI, temperatura media radiante e indicatori combinati sole/ombra.")
    if len(comp):
        t3 = pd.DataFrame([{"Indicatore": R.label(v), "Unità": R.ud(r["unita"]), "Storico media": R.fnum(r.h_mean, 2), "Futuro media": R.fnum(r.f_mean, 2),
                            "Differenza": f"{r.delta:+.2f}".replace(".", ","), "Nota": "entro variabilità" if r.rumore else ""} for v, r in comp.iterrows()])
        R._table(doc, t3, widths=[5.5, 1.8, 2.4, 2.4, 2.0, 2.4], size=8)
    else:
        doc.add_paragraph("Nessun indice composto presente in questa elaborazione.")
    if cards is not None and compat:
        comp_cards = order_cards([c for c in cards if c["kind"] == "annuale" and S.is_composite(c["var"])], "comp")
        CP.tabella_distribuzione(doc, comp_cards)
        CP.figure_famiglia(doc, state, comp_cards, tmp, "comp", "Indici composti")
        CP.nota_appendice(doc, "«Schede degli indicatori»")
        section_cards(doc, state, None, n, "comp", placement, windows, V)
    elif cards is not None:
        section_cards(doc, state, [c for c in cards if c["kind"] == "annuale" and S.is_composite(c["var"])], n, "comp", placement, windows, V)
    else:
        section_cards(doc, state, None, n, "comp", placement, windows, V)

    cards_nuovi = []
    if indici_nuovi is not None and indici_nuovi is not False:
        import edh_report_indici_nuovi as RN
        res_nuovi = RN.risultato(clim, indici_nuovi, **(indici_nuovi_kw or {}))
        cards_nuovi = RN.schede(clim, res_nuovi, zones, outdir=png_dir, basemap=basemap, basemap_source=basemap_source, dpi=png_dpi)
        n += 1
        RN.add_section(doc, state, n, clim, res_nuovi, cards_nuovi, compatto=compat, png_dir=tmp)

    if esposizione_png:
        import edh_mappe_esposizione as ME
        n += 1
        ME.add_section(doc, state, n, zones, [esposizione_png] if isinstance(esposizione_png, (str, Path)) else list(esposizione_png), strati=esposizione_strati,
                       png_dir=png_dir, basemap=basemap, basemap_source=basemap_source, dpi=min(int(png_dpi), 150))

    if mobilita is not None and mobilita is not False:
        import edh_mobilita as MOB
        n += 1
        MOB.add_section(doc, state, n, mobilita, zones=zones, png_dir=png_dir, basemap=basemap, basemap_source=basemap_source, dpi=min(int(png_dpi), 150))

    if sentinel is not None and sentinel is not False:
        import edh_report_sentinel as RSE
        n += 1
        RSE.add_section(doc, state, n, sentinel, zones, png_dir=png_dir, basemap=basemap, basemap_source=basemap_source, dpi=min(int(png_dpi), 150), risk=risk if has_risk else None,
                        raster=ras, esito_raster=esito_raster)

    import edh_report_albedo as RAL
    if RAL.da_includere(albedo):
        n += 1
        RAL.add_section(doc, state, n, albedo, zones, png_dir=png_dir, basemap=basemap, basemap_source=basemap_source, dpi=min(int(png_dpi), 150), raster=ras, esito_raster=esito_raster)

    import edh_report_superfici as RSU
    if RSU.da_includere(superfici):
        n += 1
        RSU.add_section(doc, state, n, superfici, albedo, zones)

    import edh_report_emissivita as REM
    if REM.da_includere(emissivita):
        n += 1
        REM.add_section(doc, state, n, emissivita, zones, png_dir=png_dir, basemap=basemap, basemap_source=basemap_source, dpi=min(int(png_dpi), 150), raster=ras,
                        esito_raster=esito_raster)

    if cams is not None and cams is not False:
        import edh_report_cams as RCA
        n += 1
        RCA.add_section(doc, state, n, cams, png_dir=png_dir, dpi=min(int(png_dpi), 150))

    if erba_acqua is not None and erba_acqua is not False:
        import edh_erba_acqua as EA
        import edh_report_indicatori as RI
        n += 1
        RI.add_section(doc, state, n, EA, erba_acqua, zones, "Copertura erbacea e corpi idrici", EA.INTRO_REPORT, png_dir=png_dir, basemap=basemap, basemap_source=basemap_source,
                       dpi=min(int(png_dpi), 150), note=(EA.MOTIVAZIONE_PESO,), raster=ras)

    if terreno is not None and terreno is not False:
        import edh_terreno as TR
        import edh_report_indicatori as RI
        n += 1
        RI.add_section(doc, state, n, TR, terreno, zones, "Quota, pendenza ed esposizione", TR.INTRO_REPORT, png_dir=png_dir, basemap=basemap, basemap_source=basemap_source,
                       dpi=min(int(png_dpi), 150), extra=(lambda d, num: _correzione_quota(d, num, correzione_quota, bool(ctx.get("qdm")))) if correzione_quota else None, raster=ras)

    n += 1
    doc.add_heading(f"{n}. {AD.TITOLO_CRITICITA}", 1)
    doc.add_paragraph(AD.SOTTOTITOLO_CRITICITA).runs[0].italic = True
    S.add_assumptions(doc, "rischio", ctx)
    if has_risk:
        doc.add_paragraph("Il rischio combina pericolo climatico (H), esposizione (E) e vulnerabilità (V) con media geometrica; i punteggi servono a confrontare le zone, non sono misure assolute: pesi, intervalli e attributi sono ipotesi da verificare. La formula è nelle appendici; la tabella completa con le componenti è nell'appendice sugli output in forma di dati.")
        import edh_descrizioni as DD
        DD.aggiungi_elenco(doc, ["H", "E", "V", "R", "Z_densita_ab_km2", "Z_funzioni_sensibili", "Z_anziani_pct", "Z_impermeabilizzazione_pct", "Z_verde_pct"], "Che cosa misurano i punteggi (valori alti = più pericolo, esposizione o vulnerabilità):")
        r = risk.sort_values("R_futuro", ascending=False)
        t2 = pd.DataFrame({"Zona": r["zone_id"], "R storico": r["R_storico"].map(lambda x: R.fnum(x, 2)), "R futuro": r["R_futuro"].map(lambda x: R.fnum(x, 2)),
                           "Variazione": r["dR"].map(lambda x: f"{x:+.2f}".replace(".", ",")), "Classe futura": r["classe_futuro"].astype(str)})
        if sens is not None and "R_p5" in sens.columns:
            s2 = sens.reindex(r["zone_id"].values)
            t2["Intervallo 5-95% (pesi)"] = [f"{R.fnum(a, 2)}-{R.fnum(b, 2)}" for a, b in zip(s2["R_p5"], s2["R_p95"])]
        R._table(doc, t2.head(15), size=8)
        if len(t2) > 15:
            doc.add_paragraph(f"Prime 15 zone su {len(t2)}; elenco completo nell'appendice sugli output in forma di dati e nel file Excel.").runs[0].font.size = Pt(9)
        import edh_report_sottoindici as RS
        rs = pd.DataFrame({"R storico": risk["R_storico"], "R futuro": risk["R_futuro"], "Variazione (dR)": risk["dR"]})
        doc.add_paragraph("Valori d'area tra le zone (minimo, mediana, media e massimo del punteggio):").runs[0].font.size = Pt(9)
        R._table(doc, RS.tabella_sintesi_testo(rs), widths=[4.5, 1.6, 2.4, 2.4, 2.4, 2.4], size=8)
        for col, nm, cap in (("R_storico", "rischio_R_storico.png", "Mappa del rischio storico per zona"), ("R_futuro", "rischio_R_futuro.png", "Mappa del rischio futuro per zona"),
                             ("dR", "rischio_dR.png", "Variazione del rischio per zona"), (None, "classifica_rischio.png", "Classifica del rischio")):
            if col is None and len(risk) < 2:
                continue   # classifica a una barra: con una sola zona non ha senso
            p = R._have(images_dir, nm) if reuse else None
            riuso = p is not None
            if p is None and col is not None and col in risk.columns:      # mappa mancante: la si genera qui (sfondo Esri, nota se non scaricabile)
                import edh_export as X
                p = png_dir / "rischio" / nm
                fig, _ = X.mappa_rischio(risk, col, p, basemap=basemap, basemap_source=basemap_source, dpi=min(int(png_dpi), 150), title=cap)
                plt.close(fig)
            if p is not None:
                _picture(doc, p)
                import edh_figure as F
                R._caption(doc, state, f"{cap} (" + ("immagine riusata dall'elaborazione" if riuso else "generata per il report, sfondo Esri satellite") + F.testo_valori(p, "; ") + ").")
    else:
        doc.add_paragraph("Analisi di rischio non inclusa: in questa elaborazione non è stata calcolata (zone senza le colonne di esposizione e vulnerabilità E/V, oppure rischio a sotto-indici non eseguito). "
                          "Per includerla: arricchire le zone (edh_socio.py, enrich_zones_socio), eseguire il rischio a sotto-indici (sezione 6d, run_risk_multi) e rigenerare il report. "
                          "Gli indicatori di pericolo climatico (sezioni precedenti) sono comunque completi.")

    if has_risk and (sottoindici is True or (sottoindici == "auto" and (getattr(risk, "attrs", None) or {}).get("modello") == "multi")):
        import edh_report_sottoindici as RS
        n += 1
        files_si = RS.mappe(risk, Path(png_dir or images_dir or (Path(path).parent / "report_png")) / "sottoindici", basemap=basemap, basemap_source=basemap_source, dpi=min(int(png_dpi), 150))
        RS.add_section(doc, state, n, risk, files_si, sens, compatto_png=(tmp if compat else None))   # compatto: nove mappe per pagina

    if compat and cards is not None:
        n += 1
        CP.appendice_schede(doc, state, n, [("Dati di base: variabili orarie", order_cards([c for c in cards if c["kind"] == "oraria"], "base")),
                                            ("Indicatori derivati dai dati di base", order_cards([c for c in cards if c["kind"] == "annuale" and not S.is_composite(c["var"])], "ind")),
                                            ("Indici composti di comfort e stress termico", order_cards([c for c in cards if c["kind"] == "annuale" and S.is_composite(c["var"])], "comp"))], cards_nuovi,
                            png_dir=tmp)
    n = S.add_appendices(doc, n, tab, cards, risk, sens, out.get("outdir"), path, images_dir, png_dir, figures, ctx, **({"cards_extra": cards_nuovi} if cards_nuovi else {}))

    n += 1
    doc.add_heading(f"{n}. Allegati", 1)
    doc.add_paragraph(f"Generato il {datetime.now().strftime('%d/%m/%Y %H:%M')}. File collegati: dati_climatici.xlsx (statistiche), mappa_statistiche_per_cella.html (selettore per cella), cartelle immagini, cmcc e report_png (PNG).")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    import edh_toc as _TOC; _TOC.popola_indice(doc)   # sommario con i titoli gia scritti (il PDF da LibreOffice non aggiorna i campi)
    finalizza_tabelle(doc)
    if comprimi_immagini:
        import edh_figure as F
        F.comprimi_docx(doc)
    doc.save(path)
    try:
        import edh_adattamento as AD; AD.aggiorna_manifest(out.get("outdir"), title, path)   # titolo e cornice del report nel manifest (chiave «report»; il resto invariato)
    except Exception:
        pass
    try:
        import edh_plain as PL
        if "figure_init" in PL._ORIG:
            PL.humanize_docx(path)
    except ImportError:
        pass
    return Path(path)


def apply():
    """Sostituisce edh_report.build_report con questa versione (richiamabile piu volte)."""
    import edh_report as R
    _ORIG.setdefault("build_report", R.build_report)
    R.build_report = build_report
    return True


def restore():
    if "build_report" in _ORIG:
        import edh_report as R
        R.build_report = _ORIG.pop("build_report")
    return True
