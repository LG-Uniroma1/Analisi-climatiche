# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Report integrato in formato Word (.docx). Ordine dei contenuti: sintesi, area e metodo, dati di base (variabili orarie), indicatori derivati,
indici composti di comfort e stress termico e, per ultima, l'analisi del rischio; seguono le appendici (copertura, formule, riferimenti, limiti,
output grafici e dati, edh_report_sections.py). Ogni sezione dichiara le proprie assunzioni.
Riusa le immagini gia prodotte dall'elaborazione (cartella images_dir di export_images e PNG CMCC passati in figures) senza rigenerarle;
genera solo quelle mancanti. Testi generati con regole fisse sui dati (nessun modello linguistico). Variazioni % non riportate per indicatori in degC o %.
Una variazione minore della deviazione standard interannua storica e segnalata come 'entro la variabilita interannua'.
Risultati non validati con dati Earth Data Hub reali; scenario unico, nessuna stima di incertezza tra modelli.
"""
from datetime import datetime
from pathlib import Path
import re
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt
import edh_climate as E
import edh_excel as X
import edh_maplegend as ML
import edh_figure as F
import edh_nd as ND

BS = chr(92)  # backslash per i codici di campo di Word
KEY = ("tmean", "TXx", "TNn", "summer_days", "hot_days", "very_hot_days", "tropical_nights", "frost_days", "heatwave_days", "HDD", "CDD", "prcptot", "rx1day")
HIGHLIGHT = ("tropical_nights", "very_hot_days", "heatwave_days", "TXx", "tmean", "frost_days", "prcptot", "rx1day")
LABELS = {"tmean": "Temperatura media", "TXx": "Massima assoluta giornaliera (TXx)", "TNn": "Minima assoluta giornaliera (TNn)", "summer_days": "Giorni estivi (Tmax > 25 °C)",
          "hot_days": "Giorni caldi (Tmax > 30 °C)", "very_hot_days": "Giorni molto caldi (Tmax > 35 °C)", "tropical_nights": "Notti tropicali (Tmin > 20 °C)",
          "frost_days": "Giorni di gelo (Tmin < 0 °C)", "heatwave_days": "Giorni in ondata di calore", "HDD": "Gradi-giorno di riscaldamento", "CDD": "Gradi-giorno di raffrescamento",
          "HDD_eurostat": "Gradi-giorno di riscaldamento (Eurostat)", "CDD_eurostat": "Gradi-giorno di raffrescamento (Eurostat)",
          "prcptot": "Precipitazione totale annua", "prcptot_etccdi": "Precipitazione annua nei giorni piovosi (ETCCDI)", "rx1day": "Massima precipitazione giornaliera", "rx5day": "Massima precipitazione su 5 giorni"}


def label(v):
    """Nome italiano di un indicatore: nomi brevi del report, altrimenti il nome completo di edh_labels (mai l'identificativo tecnico se esiste un'etichetta)."""
    if v in LABELS:
        return LABELS[v]
    import edh_labels as LB
    return LB.indicator_label(v)


def ud(u):
    return {"degC": "°C", "degC giorno": "°C giorno", "degC2": "°C²"}.get(u, u or "")


def pct_txt(x):
    return ND.testo_pct(x)


def fnum(x, nd=1):
    return "n.d." if x is None or not np.isfinite(x) else f"{x:,.{nd}f}".replace(",", " ").replace(".", ",")


def area_years(ind, window, mask=None):
    sel = ind.sel(year=slice(*window))
    am = E.area_mean(sel, mask) if "latitude" in sel.dims else sel
    if "site" in am.dims:
        am = am.isel(site=0)
    return pd.DataFrame({v: am[v].values.astype(float) for v in am.data_vars if am[v].dims == ("year",)}, index=sel["year"].values)


def indicator_table(clim):
    """Per ogni indicatore: statistiche tra gli anni (min, max, mediana, media, dev. std.) storico e futuro, differenza, % e segnalazione di rumore."""
    (h0, h1), (f0, f1) = clim["windows"]
    mask = clim.get("mask")
    yh, yf = area_years(clim["ind_h"], (h0, h1), mask), area_years(clim["ind_f"], (f0, f1), mask)
    rows = []
    for v in yh.columns:
        if v not in yf.columns:
            continue
        a, b, u = yh[v], yf[v], X.indicator_unit(v)
        d = float(b.mean() - a.mean())
        pct = 100 * d / a.mean() if u not in X.NO_PCT_UNITS and abs(a.mean()) > 1e-12 else np.nan
        sd = float(a.std()) if len(a) > 1 else np.nan
        rows.append(dict(indicatore=v, unita=u, h_min=float(a.min()), h_max=float(a.max()), h_med=float(a.median()), h_mean=float(a.mean()), h_std=sd,
                         f_min=float(b.min()), f_max=float(b.max()), f_med=float(b.median()), f_mean=float(b.mean()), f_std=float(b.std()) if len(b) > 1 else np.nan,
                         delta=d, delta_pct=pct, rumore=bool(np.isfinite(sd) and abs(d) < sd)))
    return pd.DataFrame(rows).set_index("indicatore")


def highlights(tab, risk=None, windows=None):
    """Elenco di frasi (italiano) generate con regole fisse dai valori."""
    out = []
    for v in HIGHLIGHT:
        if v not in tab.index:
            continue
        r = tab.loc[v]
        if abs(r.h_mean) < 0.05 and abs(r.f_mean) < 0.05:
            continue
        s = f"{label(v)}: {fnum(r.h_mean)} → {fnum(r.f_mean)} {ud(r['unita'])} (variazione {r.delta:+.1f}".replace(".", ",")
        nd = ND.testo_var_pct(r.delta_pct, r.h_mean, r["unita"])
        if nd in (ND.ND_STORICO_ZERO, ND.ND_BASE_PICCOLA):
            s += f"; variazione percentuale {nd})"
        elif np.isfinite(r.delta_pct):
            s += f", {pct_txt(r.delta_pct)})"
        else:
            s += ")"
        if r.rumore:
            s += ". Variazione entro la variabilità interannua storica: da interpretare con cautela"
        out.append(s + ".")
    if risk is not None and len(risk) and "R_futuro" in risk:
        top = risk.sort_values("R_futuro", ascending=False).iloc[0]
        out.append(f"Zona con criticità futura più alta (indice di rischio): {top['zone_id']} (indice {fnum(top['R_futuro'], 2)}, classe {top.get('classe_futuro', 'n.d.')}).")
        if "dR" in risk:
            g = risk.sort_values("dR", ascending=False).iloc[0]
            out.append((f"Maggiore aumento della criticità (rischio): zona {g['zone_id']} ({g['dR']:+.2f})").replace(".", ",") + ".")
        if {"classe_storico", "classe_futuro"} <= set(risk.columns):
            ch = risk[risk["classe_storico"].astype(str) != risk["classe_futuro"].astype(str)]
            out.append(f"Zone che cambiano classe di criticità (rischio): {len(ch)} su {len(risk)}.")
    else:
        out.append("Criticità per l'adattamento (analisi di rischio) non incluse: non calcolate in questa elaborazione (vedi la sezione Criticità per l'adattamento).")
    out.append("I risultati derivano da un solo modello e scenario (SSP3-7.0) e non sono stati validati con dati Earth Data Hub reali.")
    return out


def _shade(cell, color):
    tcPr = cell._tc.get_or_add_tcPr(); shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), color); tcPr.append(shd)


def _field(par, code):
    run = par.add_run()
    for t, txt in (("begin", None), (None, code), ("separate", None), ("text", "Aggiorna il campo (F9) per vedere l'indice"), ("end", None)):
        if t in ("begin", "separate", "end"):
            el = OxmlElement("w:fldChar"); el.set(qn("w:fldCharType"), t); run._r.append(el)
        elif t is None:
            el = OxmlElement("w:instrText"); el.set(qn("xml:space"), "preserve"); el.text = txt; run._r.append(el)
        else:
            el = OxmlElement("w:t"); el.text = txt; run._r.append(el)


_NUMERICO = re.compile(r"^\s*[-+−]?\s*\d|^\s*(n\.d\.|non disponibile|-)\s*$")


def collassa_una_zona(df):
    """Tabelle «Min, Mediana, Media, Max» con una sola zona (nessuna differenza tra le statistiche): una colonna «Valore» e niente colonna del numero di zone.
    Restituisce (tabella, True) se ha collassato, altrimenti (df, False)."""
    stat = ["Min", "Mediana", "Media", "Max"]
    if not set(stat) <= set(df.columns) or not len(df) or "Periodo" in df.columns:   # le tabelle delle schede (Periodo, Dev. std.) hanno un'altra struttura
        return df, False
    if not all(df[a].astype(str).eq(df["Max"].astype(str)).all() for a in ("Min", "Mediana", "Media")):
        return df, False
    nz = [c for c in ("Zone", "Zone con dato") if c in df.columns]
    if nz and not all(str(v).strip() in ("0", "1") for c in nz for v in df[c]):
        return df, False
    out = df.drop(columns=stat + nz).copy()
    out["Valore"] = df["Max"].values
    return out, True


def _table(doc, df, widths=None, size=8, header_fill="DDEBF7"):
    df, _c = collassa_una_zona(df)
    if _c:
        widths = None
        ult = doc.paragraphs[-1] if doc.paragraphs else None
        if ult is not None and ult.runs and ult.text.startswith("Valori d'area tra le zone"):
            ult.runs[0].text = "Valore della zona (una sola zona: nessuna differenza tra minimo, mediana, media e massimo)" + (" (n.d. escluso)" if "n.d." in ult.text else "") + ":"
            for r_ in ult.runs[1:]:
                r_.text = ""
    t = doc.add_table(rows=1, cols=len(df.columns)); t.style = "Table Grid"
    for j, c in enumerate(df.columns):
        cell = t.rows[0].cells[j]; cell.text = ""; r = cell.paragraphs[0].add_run(str(c)); r.bold = True; r.font.size = Pt(size); _shade(cell, header_fill)
    for _, row in df.iterrows():
        cells = t.add_row().cells
        for j, v in enumerate(row):
            cells[j].text = ""; r = cells[j].paragraphs[0].add_run(str(v)); r.font.size = Pt(size)
            if j > 0 and _NUMERICO.match(str(v)):   # allineamento a destra solo per i valori numerici; i testi restano a sinistra
                cells[j].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
    if widths:
        t.autofit = False                      # larghezze rispettate anche da LibreOffice (griglia di colonne) e non ridistribuite in parti uguali
        for j, w in enumerate(widths[:len(t.columns)]):
            t.columns[j].width = Cm(w)
        for row in t.rows:
            for j, w in enumerate(widths[:len(row.cells)]):
                row.cells[j].width = Cm(w)
    return t


def _caption(doc, state, text):
    state["fig"] += 1
    p = doc.add_paragraph(); r = p.add_run(f"Figura {state['fig']}. {text}"); r.italic = True; r.font.size = Pt(9); p.alignment = WD_ALIGN_PARAGRAPH.CENTER


def delta_map_png(clim, var, path, zones=None, basemap=True, basemap_source="Esri.WorldImagery", dpi=150):
    """Mappa statica di riserva della variazione futuro - storico per cella (usata solo se manca il PNG dell'elaborazione), con la maschera dell'area se presente
    (come le tabelle delle schede). Impaginata per A4 da edh_export.mappa_differenza: scala divergente simmetrica se i valori hanno segno misto, sequenziale
    sul minimo e massimo reali se di un solo segno, in una fascia sotto la mappa; sfondo satellitare Esri con attribuzione nel piede (basemap=True);
    senza rete la mappa si salva con la nota «Sfondo cartografico non disponibile»."""
    import edh_export as IX
    (h0, h1), (f0, f1) = clim["windows"]
    d = (clim["ind_f"].sel(year=slice(f0, f1)).mean("year") - clim["ind_h"].sel(year=slice(h0, h1)).mean("year"))[var].transpose("latitude", "longitude")
    if clim.get("mask") is not None:
        d = d.where(clim["mask"] > 0.5)
    fig, _ = IX.mappa_differenza(d, zones, label(var), ud(X.indicator_unit(var)), path=path, basemap=basemap, basemap_source=basemap_source, dpi=dpi, var=var)
    plt.close(fig)
    return Path(path)


def _have(images_dir, name):
    p = Path(images_dir) / name if images_dir else None
    return p if p is not None and p.exists() and p.stat().st_size > 0 else None


def _add_figs(doc, state, figs, stems):
    n = 0
    for f in [f for f in figs if f.name.startswith(stems)]:
        F.inserisci(doc, f)
        _caption(doc, state, f.stem.replace("_", " ")); n += 1
    return n


def build_report(out, path, location="Area di studio", figures=None, title="Report sull'adattamento climatico: analisi delle criticità e indirizzi per il progetto", template=None,
                 map_vars=("tmean", "tropical_nights"), key_indicators=KEY, author=None, images_dir=None, reuse=True,
                 per_variable=True, variables=None, screens=None, basemap=True, basemap_source="Esri.WorldImagery", png_dir=None, png_dpi=170, validazione=None):
    """Crea il report .docx da out di run_pipeline.
    figures: PNG gia prodotti (es. edh_cmcc.run_cmcc), inseriti senza rigenerarli. images_dir: cartella 'immagini' di edh_export.export_images
    (delta_<var>.png, serie_<var>.png, rischio_*.png): riusata se reuse=True; default = <cartella del report>/immagini.
    screens: {variabile: percorso di uno screenshot GIS} che sostituisce la mappa. Le immagini mancanti sono generate in png_dir
    con sfondo basemap_source (default satellite Esri; serve internet). per_variable/variables: schede per variabile.
    Ordine: dati di base, indicatori, indici composti, rischio, appendici (edh_report_sections.add_appendices); assunzioni dichiarate in ogni sezione.
    La provenienza di ombra_pct e delle funzioni sensibili e letta da out['zones'].attrs (edh_report_sections.provenance): senza metadati il report lo dichiara."""
    import edh_report_sections as S
    clim, zones, risk = out["climate"], out.get("zones"), (out.get("risk") or {}).get("risk") if out.get("risk") else None
    sens = (out.get("risk") or {}).get("sensitivity") if out.get("risk") else None
    (h0, h1), (f0, f1) = clim["windows"]
    images_dir = Path(images_dir) if images_dir else Path(path).parent / "immagini"
    png_dir = Path(png_dir) if png_dir else Path(path).parent / "report_png"
    tab = indicator_table(clim)
    has_risk = risk is not None and len(risk) > 0
    ctx = dict(h0=h0, h1=h1, f0=f0, f1=f1, risk=has_risk, prov=S.provenance(zones), qdm=bool(out.get("qdm")))
    import edh_report_methods as _MM
    _MM.imposta_anni(h0, h1, f0, f1)   # i testi fissi riportano gli anni reali delle finestre
    doc = Document(template) if template else Document()
    st = doc.styles["Normal"]; st.font.name = "Calibri"; st.font.size = Pt(10.5)
    sec = doc.sections[0]; F.imposta_a4(doc)
    fp = sec.footer.paragraphs[0]; fp.alignment = WD_ALIGN_PARAGRAPH.CENTER; fp.add_run("Pagina "); _field(fp, "PAGE")
    state = {"fig": 0}
    import edh_report_stato as ST
    import edh_report_limiti as LIM; ctx["validazione"] = state["validazione"] = LIM.prepara(validazione, [images_dir, png_dir, Path(out.get("outdir")) if out.get("outdir") else None, Path(path).parent], ctx.get("qdm"))   # rapporto di validazione ERA5: avvisi nelle schede e numeri nei limiti
    tmp = Path(path).parent / "report_figure"; tmp.mkdir(parents=True, exist_ok=True)
    cards, V = None, None
    if per_variable:
        import edh_report_vars as V
        cards = V.variable_cards(clim, zones, variables=variables, outdir=png_dir, images_dir=images_dir, reuse=reuse,
                                 basemap=basemap, basemap_source=basemap_source, screens=screens, dpi=png_dpi)
    figs = [Path(f) for f in (figures or []) if str(f).lower().endswith(".png")]

    doc.add_heading(title, 0)
    doc.add_paragraph(f"{location}").runs[0].font.size = Pt(14)
    meta = pd.DataFrame([("Periodo storico", f"{h0}-{h1}"), ("Periodo futuro", f"{f0}-{f1}"), ("Scenario", "SSP3-7.0"), ("Dati", "Earth Data Hub / DestinE Climate DT"),
                         ("Data", datetime.now().strftime("%d/%m/%Y")), ("Autore", author or "")], columns=["Voce", "Valore"])
    _table(doc, meta, widths=[4, 10], size=9)
    box = doc.add_table(rows=1, cols=1); box.style = "Table Grid"; c = box.rows[0].cells[0]; _shade(c, "FFF2CC")
    c.text = ST.riquadro_copertina(state["validazione"])
    c.paragraphs[0].runs[0].font.size = Pt(9)
    import edh_licenza as LI; LI.applica(doc)   # colophon, piede di pagina e autore del file: © titolare, CC BY 4.0 per testo e figure, EUPL-1.2 per il software
    doc.add_paragraph(); _field(doc.add_paragraph(), " ".join(["TOC", BS + "o", '"1-2"', BS + "h", BS + "z", BS + "u"])); doc.add_page_break()
    import edh_report_normativa as RN; RN.add_premessa(doc)   # premessa normativa non numerata (rimandi [N#] e [D#] alla bibliografia)
    import edh_report_riepilogo as RP; RP.aggiungi(doc, risk if has_risk else None, zones, png_dir=tmp, dpi=min(int(png_dpi), 150), state=state, radar=False)   # valutazione riassuntiva dopo la premessa (il radar e quello ampliato dell'adattamento)
    import edh_adattamento as AD; AD.aggiungi(doc, risk if has_risk else None, zones, png_dir=tmp, dpi=min(int(png_dpi), 150), state=state)   # radar delle criticità, famiglie d'intervento PNACC, pericoli dell'Appendice A

    n = 1
    doc.add_heading(f"{n}. Sintesi esecutiva", 1)
    for _s in AD.sintesi_esecutiva(risk if has_risk else None, zones, None):
        doc.add_paragraph(_s)
    S.add_assumptions(doc, "sintesi", ctx)
    ST.aggiungi_avvertenza_sintesi(doc, state["validazione"])
    for s in highlights(tab, risk):
        doc.add_paragraph(s, style="List Bullet")

    n += 1
    doc.add_heading(f"{n}. Area, dati e metodo", 1); S.add_assumptions(doc, "area", ctx)
    doc.add_paragraph(f"Le variabili orarie del modello climatico (temperatura, umidità, vento, precipitazione) sono estratte sulla griglia che copre l'area di studio. "
                      f"Gli indicatori annuali sono calcolati per ogni anno e riassunti con minimo, massimo, mediana e media tra gli anni dei periodi {h0}-{h1} e {f0}-{f1}. "
                      "Le serie d'area usano la media pesata con il coseno della latitudine. La differenza è futuro meno storico. I contenuti seguono l'ordine: dati di base, indicatori, indici composti, rischio; formule e riferimenti sono nelle appendici.")
    if zones is not None:
        doc.add_paragraph(f"Zone analizzate: {len(zones)}.")
    for v in [v for v in map_vars if v in tab.index and "latitude" in clim["ind_h"].dims]:
        p = (screens or {}).get(v) or (_have(images_dir, f"delta_{v}.png") if reuse else None) or delta_map_png(clim, v, tmp / f"mappa_{v}.png", zones, basemap=basemap, basemap_source=basemap_source)
        F.inserisci(doc, p)
        _caption(doc, state, f"Variazione futuro - storico di {label(v)} per cella della griglia climatica (contorni blu: zone)" + F.testo_valori(p) + ".")

    n += 1
    doc.add_heading(f"{n}. Dati di base: variabili orarie del modello", 1); S.add_assumptions(doc, "base", ctx)
    doc.add_paragraph("Variabili da cui derivano tutti gli indicatori: temperatura a 2 m, umidità relativa, vento a 10 m e precipitazione, con ciclo mensile, e grafici climatologici (radar giornaliero, anomalie, rosa dei venti, precipitazioni).")
    if cards is not None:
        V.add_cards(doc, [c for c in cards if c["kind"] == "oraria"], state, n)
    else:
        doc.add_paragraph("Schede per variabile non incluse (per_variable=False): statistiche orarie nel file Excel.")
    _add_figs(doc, state, figs, S.BASE_FIGS)

    n += 1
    doc.add_heading(f"{n}. Indicatori derivati dai dati di base", 1); S.add_assumptions(doc, "indicatori", ctx)
    ks = [k for k in key_indicators if k in tab.index]
    if ks:
        t1 = pd.DataFrame([{"Indicatore": label(k), "Unità": ud(tab.loc[k, "unita"]),
                            f"Storico {h0}-{h1}: media (min-max)": f"{fnum(tab.loc[k, 'h_mean'])} ({fnum(tab.loc[k, 'h_min'])}-{fnum(tab.loc[k, 'h_max'])})",
                            f"Futuro {f0}-{f1}: media (min-max)": f"{fnum(tab.loc[k, 'f_mean'])} ({fnum(tab.loc[k, 'f_min'])}-{fnum(tab.loc[k, 'f_max'])})",
                            "Differenza": f"{tab.loc[k, 'delta']:+.1f}".replace(".", ","), "Var. %": ND.cella_report(tab.loc[k, "delta_pct"], tab.loc[k, "h_mean"], tab.loc[k, "unita"], fnum),
                            "Nota": "entro variabilità" if tab.loc[k, "rumore"] else ""} for k in ks])
        _table(doc, t1, widths=[4.2, 1.6, 3.4, 3.4, 1.5, 1.2, 2.2], size=8)
        doc.add_paragraph("Min, max e media sono calcolati tra gli anni di ciascun periodo sulla media d'area. L'elenco completo è nelle appendici (output in forma di dati)."
                          + (" " + ND.NOTA_BREVE if ND.serve_nota(tab.loc[ks]) else "")).runs[0].font.size = Pt(9)
    if cards is not None:
        V.add_cards(doc, [c for c in cards if c["kind"] == "annuale" and not S.is_composite(c["var"])], state, n)
    _add_figs(doc, state, figs, S.IND_FIGS)

    n += 1
    doc.add_heading(f"{n}. Indici composti di comfort e stress termico", 1); S.add_assumptions(doc, "composti", ctx)
    comp = tab[[S.is_composite(v) for v in tab.index]]
    doc.add_paragraph("Indici calcolati combinando più variabili di base (temperatura, umidità, vento, radiazione): Heat Index, Humidex, temperatura apparente, WBGT, UTCI, temperatura media radiante e indicatori combinati sole/ombra.")
    if len(comp):
        t3 = pd.DataFrame([{"Indicatore": label(v), "Unità": ud(r["unita"]), "Storico media": fnum(r.h_mean, 2), "Futuro media": fnum(r.f_mean, 2),
                            "Differenza": f"{r.delta:+.2f}".replace(".", ","), "Nota": "entro variabilità" if r.rumore else ""} for v, r in comp.iterrows()])
        _table(doc, t3, widths=[5.5, 1.8, 2.4, 2.4, 2.0, 2.4], size=8)
    else:
        doc.add_paragraph("Nessun indice composto presente in questa elaborazione.")
    if cards is not None:
        V.add_cards(doc, [c for c in cards if c["kind"] == "annuale" and S.is_composite(c["var"])], state, n)
    _add_figs(doc, state, figs, S.COMP_FIGS)

    n += 1
    doc.add_heading(f"{n}. {AD.TITOLO_CRITICITA}", 1)
    doc.add_paragraph(AD.SOTTOTITOLO_CRITICITA).runs[0].italic = True
    S.add_assumptions(doc, "rischio", ctx)
    if has_risk:
        doc.add_paragraph("Il rischio combina pericolo climatico (H), esposizione (E) e vulnerabilità (V) con media geometrica; i punteggi servono a confrontare le zone, non sono misure assolute: pesi, intervalli e attributi sono ipotesi da verificare. La formula è nelle appendici; la tabella completa con le componenti è nell'appendice sugli output in forma di dati.")
        import edh_descrizioni as DD
        DD.aggiungi_elenco(doc, ["H", "E", "V", "R", "Z_densita_ab_km2", "Z_funzioni_sensibili", "Z_anziani_pct", "Z_impermeabilizzazione_pct", "Z_verde_pct"], "Che cosa misurano i punteggi (valori alti = più pericolo, esposizione o vulnerabilità):")
        r = risk.sort_values("R_futuro", ascending=False)
        t2 = pd.DataFrame({"Zona": r["zone_id"], "R storico": r["R_storico"].map(lambda x: fnum(x, 2)), "R futuro": r["R_futuro"].map(lambda x: fnum(x, 2)),
                           "Variazione": r["dR"].map(lambda x: f"{x:+.2f}".replace(".", ",")), "Classe futura": r["classe_futuro"].astype(str)})
        if sens is not None and "R_p5" in sens.columns:
            s2 = sens.reindex(r["zone_id"].values)
            t2["Intervallo 5-95% (pesi)"] = [f"{fnum(a, 2)}-{fnum(b, 2)}" for a, b in zip(s2["R_p5"], s2["R_p95"])]
        _table(doc, t2.head(15), size=8)
        if len(t2) > 15:
            doc.add_paragraph(f"Prime 15 zone su {len(t2)}; elenco completo nell'appendice sugli output in forma di dati e nel file Excel.").runs[0].font.size = Pt(9)
        for nm, cap in (("rischio_R_storico.png", "Mappa del rischio storico per zona"), ("rischio_R_futuro.png", "Mappa del rischio futuro per zona"), ("rischio_dR.png", "Variazione del rischio per zona"), ("classifica_rischio.png", "Classifica del rischio")):
            p = _have(images_dir, nm) if reuse else None
            if p is not None:
                F.inserisci(doc, p)
                _caption(doc, state, f"{cap} (immagine riusata dall'elaborazione" + F.testo_valori(p, "; ") + ").")
    else:
        doc.add_paragraph("Analisi di rischio non inclusa: in questa elaborazione non è stata calcolata (zone senza le colonne di esposizione e vulnerabilità E/V, oppure rischio a sotto-indici non eseguito). "
                          "Per includerla: arricchire le zone (edh_socio.py, enrich_zones_socio), eseguire il rischio a sotto-indici (sezione 6d, run_risk_multi) e rigenerare il report. "
                          "Gli indicatori di pericolo climatico (sezioni precedenti) sono comunque completi.")

    n = S.add_appendices(doc, n, tab, cards, risk, sens, out.get("outdir"), path, images_dir, png_dir, figures, ctx)

    n += 1
    doc.add_heading(f"{n}. Allegati", 1)
    doc.add_paragraph(f"Generato il {datetime.now().strftime('%d/%m/%Y %H:%M')}. File collegati: dati_climatici.xlsx (statistiche), mappa_statistiche_per_cella.html (selettore per cella), cartelle immagini, cmcc e report_png (PNG).")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    import edh_report_layout as _RL
    import edh_toc as _TOC; _TOC.popola_indice(doc)
    _RL.finalizza_tabelle(doc)
    doc.save(path)
    try:
        import edh_adattamento as AD; AD.aggiorna_manifest(out.get("outdir"), title, path)   # titolo e cornice del report nel manifest (chiave «report»; il resto invariato)
    except Exception:
        pass
    return Path(path)
