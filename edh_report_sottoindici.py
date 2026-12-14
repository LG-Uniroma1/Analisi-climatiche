# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Mappe, tabelle e sezione del report Word per il modello multi-sotto-indice (edh_rischio_sottoindici).

Funzioni:
- mappe(risk, outdir): PNG per zona di ogni sotto-indice di pericolo (H), di E, di V, di R complessivo (solo caldo) e di R per pericolo (precipitazioni, siccita, vento, incendi), periodo storico e futuro;
- tabelle(risk, outdir): CSV con riepilogo per zona, tabelle per sotto-indice e pesi;
- pesi_dict(risk): pesi, metodo, indicatori usati ed esclusi, serializzabile in JSON (usato dal manifest, da pesi_rischio.json e dall'appendice);
- salva_pesi(path, risk): pesi_rischio.json del modello multi;
- add_section(doc, state, n, risk, files, sens): sezione «Rischio per sotto-indice» (edh_report_layout.build_report la richiama se il rischio e del modello multi).
Il report dichiara che pesi e range sono scelte non validate, che il rischio complessivo e solo caldo e che i rischi per pericolo (precipitazioni, siccita, vento, incendi) non entrano nel complessivo.
Provato solo con dati sintetici.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

import edh_rischio_sottoindici as M
import edh_labels as LB

NOTA_NON_VALIDATI = ("Pesi e range sono scelte del valutatore, non validate con dati reali: l'impostazione di partenza e quella proposta dal proprietario (8/12/2026); "
                     "i range dei nuovi indici sono segnaposto. I punteggi servono a confrontare le zone, non sono probabilita di danno ne misure assolute.")
NOTA_DOPPIO = ("Doppio conteggio: le ore >= 38 sono comprese nelle ore >= 32 (stessa grandezza a soglie annidate), UTCI e WBGT sono correlati, heat index e WBGT massimi si sovrappongono alle soglie; "
               "l'ombra modifica H (miscela sole/ombra) e non entra in V. Alternativa non implementata: bande disgiunte (32-38 e >= 38) o un indicatore per meccanismo; "
               "va decisa dopo un'analisi di correlazione sui dati reali.")


def colonne_mappa(risk, periodi=("storico", "futuro")):
    """[(colonna, titolo, file)] delle mappe del modello multi (solo colonne presenti)."""
    c = [("E", "Esposizione E", "sottoindici_E.png"), ("V", "Vulnerabilita V", "sottoindici_V.png")]
    for p in periodi:
        for s, (nome, _) in M.SOTTOINDICI.items():
            c.append((f"SI_{s}_{p}", f"H {nome} ({p})", f"sottoindici_H_{s}_{p}.png"))
        c.append((f"R_{p}", f"R complessivo, solo caldo ({p})", f"sottoindici_R_caldo_{p}.png"))
        for s in M.PERICOLI_A_PARTE:
            c.append((f"R_{s}_{p}", f"R {M.SOTTOINDICI[s][0].lower()} = H x E x V ({p})", f"sottoindici_R_{s}_{p}.png"))
    for col, extra in (("SI_popolazione", "Popolazione (descrittivo)"), ("SI_servizi", "Servizi sensibili (descrittivo)"), ("SI_suolo_verde", "Suolo e verde (descrittivo)")):
        c.append((col, extra, f"sottoindici_{col[3:]}.png"))
    return [x for x in c if x[0] in risk.columns and risk[x[0]].notna().any()]


def sintesi_zone(tab, colonne=None):
    """Valori rappresentativi tra le zone: DataFrame (Voce, Zone, Min, Mediana, Media, Max) per le colonne numeriche indicate (o tutte tranne zone_id).
    I valori mancanti non entrano nelle statistiche."""
    rows = []
    for c in (colonne or [c for c in tab.columns if c != "zone_id"]):
        v = pd.to_numeric(tab[c], errors="coerce").dropna()
        st = (v.min(), v.median(), v.mean(), v.max()) if len(v) else (np.nan,) * 4
        rows.append([str(c), int(len(v)), *(float(x) for x in st)])
    return pd.DataFrame(rows, columns=["Voce", "Zone", "Min", "Mediana", "Media", "Max"])


def tabella_sintesi_testo(tab, colonne=None, nd=2):
    """sintesi_zone con numeri in formato italiano (stringhe), pronta per la tabella del report."""
    s = sintesi_zone(tab, colonne)
    s["Zone"] = s["Zone"].astype(str)
    for c in ("Min", "Mediana", "Media", "Max"):
        s[c] = s[c].map(lambda x: _f(x, nd))
    return s


def mappe(risk, outdir, basemap=True, dpi=150, periodi=("storico", "futuro"), basemap_source="Esri.WorldImagery"):
    """PNG per zona (scala 0-1) di H per sotto-indice, E, V, R e R per pericolo. Ritorna [{'colonna', 'titolo', 'file'}]. Usa edh_export.static_risk_map (sfondo Esri satellite per predefinito, con nota se non scaricabile)."""
    import matplotlib.pyplot as plt
    import edh_export as X
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    res = []
    for col, titolo, nome in colonne_mappa(risk, periodi):
        fig, _ = X.static_risk_map(risk, column=col, title=titolo, basemap=basemap, path=out / nome, dpi=dpi, basemap_source=basemap_source,
                                   label=f"Punteggio {titolo} (0-1, adimensionale)", meta=dict(indicatore=col, unita=""),
                                   scala_pericolo=col.startswith(("SI_caldo", "SI_precip", "SI_sicc", "SI_vento", "SI_incend", "R_")))
        plt.close(fig)
        res.append({"colonna": col, "titolo": titolo, "file": out / nome})
    return res


def _range_cal(cal, s, k):
    """Campi extra di un indicatore nel JSON dei pesi, solo con la calibrazione dei range: range preimpostato e origine di quello in uso. Senza calibrazione: nessun campo."""
    if cal is None:
        return {}
    _, lo, hi = M.INDICATORI_PREDEFINITI[s][k]
    ori = "calibrato" if cal.get("applicata") and k in (cal.get("applicati") or {}) else ("impostato_a_mano" if k in (cal.get("range_utente") or {}) else "preimpostato")
    d = {"range_preimpostato": [float(lo), float(hi)], "origine_range": ori}
    if k in (cal.get("applicati") or {}):
        d["range_calibrato"] = [float(x) for x in cal["applicati"][k]]
    return d


def pesi_dict(risk):
    """Pesi del modello multi realmente usati: serializzabile in JSON. Vuoto se il rischio non e del modello multi."""
    a = getattr(risk, "attrs", None) or {}
    if a.get("modello") != "multi":
        return {}
    cfg = a["config"]
    d = {"modello": "multi", "metodo_combinazione": a.get("method"), "rischio_complessivo": "solo caldo (H caldo x E x V)",
         "nota": NOTA_NON_VALIDATI, "doppio_conteggio": NOTA_DOPPIO, "motivazione_preimpostati": a.get("motivazione"),
         "pesi_H_caldo": {k: {"configurato": float(v), "usato": float(a["pesi_H_caldo_usati"].get(k, 0.0) / sum(a["pesi_H_caldo_usati"].values())) if a["pesi_H_caldo_usati"] else 0.0}
                          for k, v in cfg["pesi_H_caldo"].items()},
         "sottoindici": {}, "esposizione_vulnerabilita": {k: {"gruppo": v["group"], "peso": float(v["weight"]), "norm": v["norm"], "lo": v.get("lo"), "hi": v.get("hi"), "direzione": v["direction"]}
                         for k, v in cfg["ev"].items()},
         "category_weights": {k: float(v) for k, v in cfg["category_weights"].items()},
         "conteggi_per_categoria": [c for c in risk.columns if c.startswith("n_") and c not in ("n_ufficiale", "n_OSM")],
         "avvisi": list(a.get("avvisi") or [])}
    for s, info in a["sottoindici"].items():
        d["sottoindici"][s] = {"nome": (M.SOTTOINDICI.get(s) or M.INFO[s])[0], "ruolo": (M.SOTTOINDICI.get(s) or M.INFO[s])[1],
                               "indicatori": {k: {"configurato": float(v["peso"]), "usato": float(info["usati"].get(k, 0.0)), "range": [float(v["lo"]), float(v["hi"])],
                                                  "stato": M.stato_indicatore(info, k), "sempre_nullo": info["esclusi"].get(k) == M.MOTIVO_NULLO,
                                                  **_range_cal(a.get("calibrazione"), s, k)}
                                              for k, v in cfg["indicatori"][s].items()}}
    mb = a.get("mobilita")
    if mb:
        d["mobilita"] = {"diagnostico": True, "motivazione": mb["motivazione"], "peso_in_E": float(mb["peso_in_E"]), "peso_in_V": float(mb["peso_in_V"]),
                         "entra_in_E": bool(mb["entra_in_E"]), "entra_in_V": bool(mb["entra_in_V"]),
                         "indicatori": {k: {"gruppo": v["gruppo"], "configurato": float(v["peso"]), "range": [float(v["lo"]), float(v["hi"])],
                                            "usato": float(mb["usati"][v["gruppo"]].get(k, 0.0))} for k, v in mb["indicatori"].items()}}
    if a.get("calibrazione") is not None:
        import edh_calibra_sottoindici as CS
        d["calibrazione"] = CS.a_dict(a["calibrazione"])
    pm = a.get("pesi_metodo")
    if pm:
        d["pesi_metodo"] = {k: pm.get(k) for k in ("metodo", "applicato", "avvisi", "note", "n_zone_distinte", "stabilita")}
        d["pesi_metodo"]["confronto"] = pm["confronto"].round(6).to_dict("records") if isinstance(pm.get("confronto"), pd.DataFrame) else pm.get("confronto")
    return d


def salva_pesi(path, risk, extra=None):
    """Scrive pesi_rischio.json del modello multi (pesi usati, metodo, confronto fra preimpostati e metodo scelto)."""
    d = pesi_dict(risk)
    if not d:
        raise ValueError("il rischio non e del modello multi")
    if extra:
        d["extra"] = extra
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, indent=2, ensure_ascii=False, default=str, allow_nan=False), encoding="utf-8")
    return p


def tabelle(risk, outdir):
    """CSV: sottoindici_riepilogo_<periodo>.csv, sottoindici_<sotto-indice>_<periodo>.csv, sottoindici_pesi.csv, sottoindici_pesi_confronto.csv. Ritorna i percorsi."""
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    files = []
    for p in ("storico", "futuro"):
        f = out / f"sottoindici_riepilogo_{p}.csv"
        M.tabella_riepilogo(risk, p).round(4).to_csv(f)
        files.append(f)
        for s in list(M.SOTTOINDICI):
            if risk[f"SI_{s}_{p}"].notna().any():
                f = out / f"sottoindici_{s}_{p}.csv"
                M.tabella_sottoindice(risk, s, p).round(4).to_csv(f)
                files.append(f)
    f = out / "sottoindici_pesi.csv"
    M.tabella_pesi(risk).to_csv(f, index=False)
    files.append(f)
    cal = risk.attrs.get("calibrazione")
    if cal is not None:
        f = out / "sottoindici_calibrazione_range.csv"
        cal["tabella"].to_csv(f, index=False)
        files.append(f)
    pm = (risk.attrs.get("pesi_metodo") or {}).get("confronto")
    if isinstance(pm, pd.DataFrame):
        f = out / "sottoindici_pesi_confronto.csv"
        pm.to_csv(f, index=False)
        files.append(f)
    return files


# ---------------------------------------------------------------------------------------------------- sezione del report
def _f(x, nd=2):
    return "n.d." if x is None or not np.isfinite(float(x)) else f"{float(x):.{nd}f}".replace(".", ",")


def avvisi_normalizzazione(risk):
    """Avvisi del calcolo su componenti relative tra zone non calcolabili (una sola zona o valori uguali): da riportare nel report, nessuna esclusione silenziosa."""
    av = (getattr(risk, "attrs", None) or {}).get("avvisi") or []
    return [str(a) for a in av if "normalizzazione relativa tra zone non calcolabile" in str(a) or str(a).startswith("SI_servizi non calcolabile")]


def add_section(doc, state, n, risk, files=None, sens=None, compatto_png=None):
    """Aggiunge la sezione n «Rischio per sotto-indice» (files: risultato di mappe(), facoltativo).
    compatto_png: cartella dei PNG del report compatto: le mappe per zona diventano piccoli multipli (nove per pagina, edh_report_compatto.multipli_zone)
    invece di una mappa per pagina; stessi valori e stessa scala 0-1."""
    import edh_report as R
    from docx.shared import Cm, Pt
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    d = pesi_dict(risk)
    doc.add_heading(f"{n}. Rischio per sotto-indice (modello multi)", 1)
    doc.add_paragraph("Il rischio complessivo R = H x E x V considera solo il caldo: H e la media pesata del sotto-indice «caldo diurno e comfort termico» e del sotto-indice "
                      "«caldo notturno e ondate di calore»; E e V sono calcolati come nel modello standard. Precipitazioni intense, siccita e aridita, vento e pericolo di incendio (FWI) hanno ciascuno il proprio H "
                      "e il proprio R = H x E x V (stesso metodo di combinazione), pubblicati qui a parte: NON entrano nel rischio complessivo. Energia (CDD/HDD) e sotto-indici di "
                      "popolazione, servizi e suolo e verde sono descrittivi.")
    p = doc.add_paragraph(NOTA_NON_VALIDATI); p.runs[0].font.size = Pt(9)
    for a in avvisi_normalizzazione(risk):
        doc.add_paragraph("Avviso: " + a).runs[0].font.size = Pt(9)
    import edh_descrizioni as DD
    ch = ["H", "E", "V", "R"] + ["SI_" + k for k in ("caldo_diurno", "caldo_notturno", "precipitazioni", "siccita", "vento", "incendi", "energia_raffrescamento", "energia_riscaldamento", "popolazione", "servizi", "suolo_verde")]
    ch += [c for c in ("SI_mobilita",) if c in risk.columns or d.get("mobilita")]
    DD.aggiungi_elenco(doc, ch, "Come leggere i punteggi (valori alti = più pericolo, esposizione o vulnerabilità; 0 = limite basso del range, 1 = limite alto):")
    ap = (state.get("validazione") or {}).get("avviso_precipitazioni") if isinstance(state, dict) else None
    if ap:
        pa = doc.add_paragraph(ap); pa.runs[0].font.size = Pt(9)
    doc.add_heading(f"{n}.1 Pesi, metodo e indicatori", 2)
    pm = d.get("pesi_metodo") or {}
    doc.add_paragraph(f"Metodo di pesatura: {pm.get('metodo', 'preimpostati')}" + (" (applicato)" if pm.get("applicato") else " (pesi preimpostati)") + f". Combinazione di H, E e V: {d['metodo_combinazione']}.")
    for note in (pm.get("note") or []) + (pm.get("avvisi") or []):
        doc.add_paragraph(str(note)).runs[0].font.size = Pt(9)
    if len(risk) == 1:
        doc.add_paragraph("Una sola zona: tutte le componenti di E e V hanno una scala assoluta (range fissi, indipendenti dalle altre zone), quindi E e V sono calcolati per intero. "
                          "Classifiche e confronti tra zone non hanno senso: il rischio è un valore assoluto della zona, letto rispetto al range dei punteggi.").runs[0].font.size = Pt(9)
    cfg_pesi = risk.attrs.get("config_preimpostata") or risk.attrs.get("config")
    if cfg_pesi:   # stessa tabella della sezione «Pesi» del notebook (edh_pesi_modello): pesi impostati e quota normalizzata dentro il gruppo
        import edh_pesi_modello as PW
        doc.add_paragraph("Pesi impostati e quota normalizzata (peso / somma dei pesi del gruppo; stessa tabella della sezione «Pesi» del notebook). I pesi sono scelte non validate; "
                          "i nomi dei parametri per modificarli sono nella sezione «Pesi» del notebook e nel foglio Pesi del file Excel.").runs[0].font.size = Pt(9)
        tp = PW.tabella_testo(PW.tabella_pesi_modello(cfg_pesi, pm.get("metodo", "preimpostati"))).drop(columns=["Parametro"])   # nomi grezzi dei parametri solo nel notebook e in Excel
        R._table(doc, tp, widths=[2.6, 5.4, 1.2, 3.0, 4.4], size=7)
        doc.add_paragraph("Pesi usati nel calcolo (un indicatore senza dati è escluso e i pesi del gruppo sono rinormalizzati):").runs[0].font.size = Pt(9)
    t = M.tabella_pesi(risk)
    t = t[~t["Gruppo"].isin(["energia_raffrescamento", "energia_riscaldamento"])].copy()
    tt = pd.DataFrame({"Gruppo": t["Gruppo"], "Voce": t["Voce"], "Peso configurato": t["Peso configurato"].map(lambda x: _f(x, 3)),
                       "Peso usato": t["Peso normalizzato usato"].map(lambda x: _f(x, 3)), "Range": t["Range"], "Stato": t["Stato"]})
    R._table(doc, tt, widths=[3.2, 4.0, 2.2, 2.0, 2.6, 3.0], size=7)
    conf = pm.get("confronto")
    if conf:
        conf = pd.DataFrame(conf)
        if pm.get("metodo") not in (None, "preimpostati"):
            doc.add_paragraph("Pesi del metodo scelto accanto ai preimpostati (normalizzati dentro il gruppo):").runs[0].font.size = Pt(9)
            R._table(doc, pd.DataFrame({"Gruppo": conf["Gruppo"].map(LB.nome_colonna_rischio), "Voce": conf["Voce"].map(LB.nome_colonna_rischio), "Preimpostato": conf.iloc[:, 2].map(lambda x: _f(x, 3)),
                                        "Metodo": conf.iloc[:, 3].map(lambda x: _f(x, 3)), "Differenza": conf["Differenza"].map(lambda x: f"{x:+.3f}".replace(".", ","))}),
                     widths=[4.5, 4.5, 2.5, 2.5, 2.5], size=7)
    cal = d.get("calibrazione")
    if cal:
        c = cal["campione"]
        doc.add_paragraph(("Range calibrati (APPLICATI al rischio di questo report)" if cal["applicata"] else "Range calibrati (NON applicati: il rischio usa i range preimpostati)")
                          + f": quantili {cal['parametri']['quantili'][0]:g} e {cal['parametri']['quantili'][1]:g} di un campione di {c['n_celle']} celle terrestri, storico e futuro insieme "
                          f"({c['anni_storico']} + {c['anni_futuro']} anni); conteggi con limite basso a zero. Non sono soglie validate.").runs[0].font.size = Pt(9)
        tc = pd.DataFrame(cal["indicatori"])
        tc = tc[tc["esito"] != "no"]
        rg = lambda lo, hi: "n.d." if lo is None or hi is None else f"[{lo:g}, {hi:g}]"
        R._table(doc, pd.DataFrame({"Indicatore": tc["indicatore"], "Esito": tc["esito"], "Preimpostato": [rg(a, b) for a, b in zip(tc["lo_preimpostato"], tc["hi_preimpostato"])],
                                    "Calibrato": [rg(a, b) for a, b in zip(tc["lo_calibrato"], tc["hi_calibrato"])],
                                    "Sat. futuro pre": tc["sat_futuro_hi_preimpostato"].map(lambda x: _f(None if x is None else 100 * x, 0) + " %"),
                                    "Sat. futuro cal": tc["sat_futuro_hi"].map(lambda x: _f(None if x is None else 100 * x, 0) + " %"),
                                    "Ripiego": tc["ripiego"].fillna("")}), widths=[3.0, 2.0, 2.2, 2.2, 1.8, 1.8, 4.0], size=7)
        for w in cal["avvisi"]:
            doc.add_paragraph(str(w)).runs[0].font.size = Pt(9)
    esclusi = [(s, k, v["stato"]) for s, x in d["sottoindici"].items() for k, v in x["indicatori"].items() if v["stato"] != "usato"]
    if esclusi:
        doc.add_paragraph("Indicatori esclusi (pesi rinormalizzati sugli altri): " + "; ".join(f"{k} ({s}: {st})" for s, k, st in esclusi) + ".")
    for w in d["avvisi"]:
        doc.add_paragraph(str(w)).runs[0].font.size = Pt(9)
    fsr = ((risk.attrs.get("config") or {}).get("ev") or {}).get("funzioni_sensibili") or {}
    rng = f"[{_f(fsr.get('lo', 0.0), 1)}, {_f(fsr.get('hi', 16.5), 1)}]" if fsr.get("norm", "absolute") == "absolute" else "relativa tra le zone"
    doc.add_paragraph("Funzioni sensibili: conteggio per categoria ({}) per il peso della categoria ({}), diviso per l'area della zona in km2; punteggio con scala assoluta {} funzioni pesate per km2 "
                      "(0 = nessuna, 1 = saturazione; il limite alto è il 95° percentile delle celle di 1 km2 dei centri di Roma, Milano e Napoli, scelta empirica di progetto non validata: docs/FORMULE.md), "
                      "quindi non dipende dalle altre zone. Capacita e occupazione delle strutture non sono note e non sono state stimate; un conteggio mancante non vuol dire zero strutture.".format(
                          ", ".join(d["conteggi_per_categoria"]) or "assenti", ", ".join(f"{k} {_f(v, 1)}" for k, v in d["category_weights"].items()), rng))
    p = doc.add_paragraph(NOTA_DOPPIO); p.runs[0].font.size = Pt(9)
    if d.get("mobilita"):
        mb = d["mobilita"]
        doc.add_paragraph(mb["motivazione"] + (" In questa elaborazione entra in E." if mb["entra_in_E"] else " In questa elaborazione NON entra in E.")
                          + (" Entra in V (capacita inversa)." if mb["entra_in_V"] else " NON entra in V.")).runs[0].font.size = Pt(9)

    for k, per in enumerate(("storico", "futuro"), 2):
        doc.add_heading(f"{n}.{k} Tabella per zona, periodo {per}", 2)
        r = M.tabella_riepilogo(risk, per).reset_index()
        cols = {"zone_id": "Zona", "H caldo_diurno": "H diurno", "H caldo_notturno": "H notturno", "H precipitazioni": "H precip.", "H siccita": "H siccita", "H vento": "H vento", "H incendi": "H incendi",
                "E": "E", "V": "V", "H caldo": "H caldo", "R caldo (complessivo)": "R caldo", "R precipitazioni": "R precip.", "R siccita": "R siccita", "R vento": "R vento", "R incendi": "R incendi"}
        tab = pd.DataFrame({v: (r[c] if c == "zone_id" else r[c].map(_f)) for c, v in cols.items()})
        R._table(doc, tab.head(15), size=7)
        if len(tab) > 15:
            doc.add_paragraph(f"Prime 15 zone su {len(tab)}; elenco completo in sottoindici_riepilogo_{per}.csv.").runs[0].font.size = Pt(9)
        doc.add_paragraph(f"Valori d'area tra le zone, periodo {per} (minimo, mediana, media e massimo dei punteggi 0-1):").runs[0].font.size = Pt(9)
        num = pd.DataFrame({v: r[c] for c, v in cols.items() if c != "zone_id"})           # statistiche sui valori numerici (tab contiene testo «0,22»: dava solo n.d.)
        R._table(doc, tabella_sintesi_testo(num), widths=[4.5, 1.6, 2.4, 2.4, 2.4, 2.4], size=8)
    if files:
        doc.add_heading(f"{n}.4 Mappe per zona", 2)
        descr = [(c, t) for c, t, _ in colonne_mappa(risk) if t.endswith("(descrittivo)")]
        if descr:                  # le mappe descrittive (costanti nel tempo) non sono nelle tabelle per periodo: valori d'area qui, come nelle didascalie
            doc.add_paragraph("Valori d'area tra le zone dei sotto-indici descrittivi (costanti nel tempo, punteggi 0-1):").runs[0].font.size = Pt(9)
            nd_ = pd.DataFrame({t: pd.to_numeric(risk[c], errors="coerce").to_numpy() for c, t in descr})
            R._table(doc, tabella_sintesi_testo(nd_), widths=[4.5, 1.6, 2.4, 2.4, 2.4, 2.4], size=8)
        figure = None
        if compatto_png is not None:
            try:
                import edh_report_compatto as CP
                figure = CP.multipli_zone(risk, [(f["colonna"], f["titolo"]) for f in files], Path(compatto_png) / "sottoindici_multipli.png")
            except Exception as ex:    # ripiego: una mappa per pagina
                doc.add_paragraph(f"Piccoli multipli non prodotti ({type(ex).__name__}: {ex}): mappe singole.").runs[0].font.size = Pt(9)
                figure = None
        import edh_figure as F
        if figure:
            for p_, blocco in figure:
                F.inserisci(doc, p_)
                R._caption(doc, state, "Punteggi per zona (0-1, adimensionali; scala fissa 0-1, estesa al massimo se superato): " + "; ".join(t for _, t in blocco)
                           + f". Contorno grigio scuro: {len(risk)} zone; nord in alto, barra della scala in ogni riquadro; valori numerici nelle tabelle per zona sopra.")
        else:
            for f in files:
                if Path(f["file"]).exists():
                    F.inserisci(doc, f["file"])
                    R._caption(doc, state, f"{f['titolo']}" + F.testo_valori(f["file"]) + ".")
    return n
