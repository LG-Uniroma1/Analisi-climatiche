"""Struttura del report: ordine dai dati di base agli indici composti e infine al rischio, assunzioni dichiarate per ogni sezione,
inventario dei grafici e appendici (copertura, formule, riferimenti, limiti, output grafici e dati). Testi fissi, nessun modello linguistico.
Le assunzioni descrivono come lavorano i moduli del repository (edh_climate, edh_cmcc, edh_export, edh_radiation, edh_risk_*); non sono validate con dati Earth Data Hub reali.
"""
from pathlib import Path
import pandas as pd
from docx.shared import Pt
import edh_report_methods as M

COMPOSITE = ("heat_index", "h_heat_index", "humidex", "twb", "apparent_t", "wbgt", "h_wbgt", "utci", "h_utci", "utci_h_", "tmr", "h_tmr")
BASE_FIGS = ("radar_T_", "Anomalia_T_", "rosa_venti_", "precipitazioni_medie_", "intensita_precipitazioni_")
IND_FIGS = ("soglie_temperatura_",)
COMP_FIGS = ("heat_index_", "humidex_", "temperatura_apparente")
M.DATA.update({"heat_index_serie_annuali.csv": "Giorni all'anno per classe di Heat Index (CSV italiano, separatore ;)", "humidex_serie_annuali.csv": "Giorni all'anno per classe di Humidex (CSV italiano, separatore ;)",
               "differenze_soglie_temperatura.csv": "Differenze storico-futuro dei giorni di gelo, caldi (> 25 °C) e notti tropicali"})
NOT_RUN = ("plot_monthly_comparison", "plot_hour_month_heatmap", "plot_duration_curve", "plot_windrose", "plot_delta_bars")
# (grafico, prefisso, estensioni, origine, sezione, tipo)
INVENTORY = [
    ("Mappa futuro - storico per cella", "delta_", (".png",), "edh_export.export_images", "Schede per variabile", "cards"),
    ("Andamento annuo storico e futuro", "serie_", (".png",), "edh_export.export_images (E.plot_annual)", "Schede per variabile", "cards"),
    ("Ciclo mensile delle variabili orarie", "ciclo_mensile_", (".png",), "edh_report_vars (generato nel report)", "Dati di base", "report"),
    ("Radar Tmin-Tmax", "radar_T_", (".png", ".svg"), "edh_cmcc.plot_radar", "Dati di base", "cmcc"),
    ("Warming stripes (anomalia termica)", "Anomalia_T_", (".png", ".svg"), "edh_cmcc.plot_stripes", "Dati di base", "cmcc"),
    ("Rosa dei venti", "rosa_venti_", (".png", ".svg"), "edh_cmcc.plot_wind_rose", "Dati di base", "cmcc"),
    ("Precipitazioni mensili", "precipitazioni_medie_", (".png", ".svg"), "edh_cmcc.plot_precip_monthly", "Dati di base", "cmcc"),
    ("Istogramma di intensità di precipitazione", "intensita_precipitazioni_", (".png", ".svg"), "edh_cmcc.plot_intensity", "Dati di base", "cmcc"),
    ("Soglie mensili di temperatura", "soglie_temperatura_", (".png", ".svg"), "edh_cmcc.plot_thresholds", "Indicatori", "cmcc"),
    ("Heat Index: massimi annui e trend", "heat_index_massimi", (".png", ".svg"), "edh_cmcc.plot_annual_max", "Indici composti", "cmcc"),
    ("Heat Index: giorni per classe", "heat_index_giorni", (".png", ".svg"), "edh_cmcc.plot_class_bars", "Indici composti", "cmcc"),
    ("Humidex: massimi annui e trend", "humidex_massimi", (".png", ".svg"), "edh_cmcc.plot_annual_max", "Indici composti", "cmcc"),
    ("Humidex: giorni per classe", "humidex_giorni", (".png", ".svg"), "edh_cmcc.plot_class_bars", "Indici composti", "cmcc"),
    ("Temperatura apparente: massimi e trend", "temperatura_apparente", (".png", ".svg"), "edh_cmcc.plot_apparent", "Indici composti", "cmcc"),
    ("Mappa del rischio storico", "rischio_R_storico", (".png",), "edh_export.export_images (static_risk_map)", "Rischio", "risk"),
    ("Mappa del rischio futuro", "rischio_R_futuro", (".png",), "edh_export.export_images (static_risk_map)", "Rischio", "risk"),
    ("Variazione del rischio", "rischio_dR", (".png",), "edh_export.export_images (static_risk_map)", "Rischio", "risk"),
    ("Classifica del rischio", "classifica_rischio", (".png",), "edh_export.export_images (E.plot_risk_ranking)", "Rischio", "risk"),
    ("Mappe interattive delta", "delta_", (".html",), "edh_export.export_images (html=True)", "File collegato", "linked"),
    ("Mappa interattiva del rischio", "rischio_futuro", (".html",), "edh_export.export_images (html=True)", "File collegato", "linked"),
    ("Mappa con selettore per cella", "mappa_statistiche_per_cella", (".html",), "edh_gridmap.save_stat_map", "File collegato", "linked"),
]


def is_composite(v):
    return str(v).startswith(COMPOSITE)


def assumptions(key, ctx):
    h0, h1, f0, f1 = ctx.get("h0", "?"), ctx.get("h1", "?"), ctx.get("f0", "?"), ctx.get("f1", "?")
    A = {
        "sintesi": ["Le frasi sono generate con regole fisse sui valori (nessun modello linguistico); gli indicatori citati sono un sottoinsieme scelto dal progetto.",
                    "Una variazione minore della deviazione standard interannua storica è segnalata come entro la variabilità: non è un test statistico.",
                    "Ordine del report: dati di base, indicatori derivati, indici composti, rischio; poi appendici di metodo."],
        "area": [f"Finestre di analisi: storico {h0}-{h1} e futuro {f0}-{f1}, scenario unico SSP3-7.0 (copertura dati: historical 1990-2014, SSP3-7.0 2015-2049).",
                 "Estrazione sul rettangolo di celle che copre le zone (extraction_bbox), con griglia del modello di circa 5 km; coordinate EPSG:4326.",
                 "Medie d'area pesate con il coseno della latitudine sulle celle della maschera.",
                 "Tempo in UTC con convenzione di fine intervallo assunta (STAMP='end'), non verificata sui dati.",
                 "Differenza = futuro meno storico; variazione % solo per grandezze in rapporto (non per °C o %)."],
        "base": ["Variabili orarie istantanee del modello (temperatura a 2 m, temperatura di rugiada, componenti del vento a 10 m, precipitazione come flusso): nessuna correzione del bias.",
                 "Conversioni: kelvin in °C; precipitazione in mm/h = flusso × 3600 (unità del flusso non verificata sui dati).",
                 "Ciclo mensile: media del periodo per mese, sulla media d'area; fascia min-max tra celle.",
                 "Radar: media per giorno del calendario di Tmin e Tmax giornaliere su 20 anni; il 29 febbraio è interpolato tra 28 febbraio e 1 marzo.",
                 "Warming stripes: anomalia = (media annua − media degli anni dal 11° in poi della serie) / (3 × deviazione standard dei primi 10 anni): non è un periodo di riferimento climatologico standard.",
                 "Rosa dei venti: direzione di provenienza, 16 settori, velocità in km/h (m/s × 3,6); le 4 classi di velocità sono derivate dalla mediana dei dati e quindi cambiano da un'area all'altra.",
                 "Precipitazione mensile = somma mensile mediata sugli anni; intensità = somme orarie in classi logaritmiche da 0,01 mm/h, massimo escluso oltre ±3 σ.",
                 "Le serie continue 1990-2049 uniscono historical e SSP3-7.0 senza raccordo: possibile discontinuità al passaggio 2014/2015."],
        "indicatori": ["Giorno = giorno UTC; Tmax e Tmin giornaliere da 24 valori orari istantanei (sottostima degli estremi, bias non quantificato).",
                       "Soglie fisse: giorni estivi > 25 °C, caldi > 30 °C, molto caldi > 35 °C, notti tropicali Tmin > 20 °C, gelo Tmin < 0 °C; HDD base 18 °C e CDD base 24 °C.",
                       "Nel grafico delle soglie mensili 'giorni caldi' indica Tmax > 25 °C (come nel notebook CMCC), diversa dall'indicatore hot_days (> 30 °C).",
                       "Ondata di calore: almeno 3 giorni consecutivi con Tmax > 35 °C; le sequenze non attraversano il 31 dicembre.",
                       "prcptot somma tutti i giorni (ETCCDI: solo giorni ≥ 1 mm); estremi di temperatura e precipitazione annuali (ETCCDI: mensili).",
                       f"Statistiche min, max, mediana, media e deviazione standard tra i 20 anni di ciascuna finestra ({h0}-{h1}, {f0}-{f1})."],
        "composti": ["Indici calcolati ora per ora da temperatura, umidità, vento a 10 m e, dove indicato, radiazione; poi riassunti in ore o giorni all'anno sopra soglia.",
                     "All'ombra senza radiazione si assume Tmr = temperatura dell'aria; con il sole la Tmr deriva dalla radiazione (persona in piedi, assorbimento 0,7, emissività 0,97).",
                     "L'ombra è un fattore di vista del cielo uniforme (svf = 0,5) con riflessa e radiazione lunga non ridotte; negli indicatori combinati la quota di ombra s è unica per zona.",
                     "Il vento a 10 m sostituisce quello a quota ridotta (apparente) o all'altezza del globo (WBGT): effetto fino a circa 1,3 K su WBGT negli esempi calcolati.",
                     "Bulbo umido naturale del WBGT sostituito dal bulbo umido psicrometrico di Stull; UTCI con pythermalcomfort e limit_inputs=False (ore fuori dominio non segnalate).",
                     "Soglie di convenzione del progetto: Heat Index 32 e 39 °C, WBGT 28 e 31 °C, UTCI 32/38/46 °C, Tmr 60 e 70 °C.",
                     "Classi dei grafici: Heat Index 26,7/32,2/40,6 °C (80/90/105 °F, scala del grafico NOAA consultato) e Humidex 30/40/45/54 come nel notebook CMCC originale; la scala NWS riportata oggi da fonti secondarie usa 80/90/103/125 °F (27/32/39/52 °C) e il grafico non ha la classe oltre 130 °F.",
                     "Radiazione dal dataset standard (circa 0,35-0,44°) interpolata alla griglia; offset temporale −30 min assunto; per ogni anno almeno il 99% di dati validi, altrimenti errore.",
                     "Trend dei grafici: regressione lineare dei massimi annui 1990-2049 senza test di significatività."],
        "rischio": ["Il rischio è un indice di screening relativo (0-1), non una probabilità né un danno atteso.",
                    "R = media geometrica con esponenti uguali (1/3) di pericolo H, esposizione E e vulnerabilità V, ciascuno con minimo 0,02; dR = R futuro − R storico.",
                    "H = media pesata (pesi normalizzati) di indicatori normalizzati con intervalli fissi [lo, hi]; pesi e intervalli predefiniti sono segnaposto non calibrati su dati reali; gli indicatori mancanti sono esclusi con avviso.",
                    "E e V = media pesata delle componenti disponibili: densità (0-10000 ab/km²), funzioni sensibili (min-max tra zone), anziani (0-40%), impermeabilizzazione (0-100%), verde (0-100%, inversa); i massimi sono segnaposto e le componenti sono costanti nel tempo, quindi dR riflette solo la variazione del pericolo.",
                    "Classi di rischio: cinque intervalli di ampiezza 0,2 (molto basso, basso, medio, alto, molto alto).",
                    "Sensibilità: Monte Carlo (500 estrazioni, σ = 0,4 lognormale) sui pesi di H e delle componenti E/V; riporta 5° e 95° percentile di R futuro; non copre intervalli, soglie e dati climatici."] if ctx.get("risk") else
                   ["Sezione non calcolata in questa elaborazione: nessuna assunzione di rischio applicata. Le assunzioni sul pericolo sono nelle sezioni degli indicatori e degli indici composti."],
        "copertura": ["Controllo automatico: confronta gli indicatori presenti in ind_h/ind_f con le schede create e verifica la presenza del rischio."],
        "formule": ["Testi fissi coerenti con le schede degli indicatori e con il codice (verifica del 28/11/2026, docs/VERIFICHE_E_CANDIDATI.md); compaiono solo i gruppi relativi agli indicatori presenti."],
        "riferimenti": ["Fonti citate nelle schede; ISO 7243 e il polinomio UTCI non sono stati riletti sul testo originale; per Thorsson et al. (2007) e ISO 7726 si veda docs/VERIFICHE_E_CANDIDATI.md."],
        "limiti": ["Limiti comuni e per gruppo di indicatori, testi fissi allineati a indicatori/VERIFICA_E_LIMITI.md."],
        "output": ["Inventario ottenuto scansionando le cartelle di output al momento della generazione: ciò che non è stato prodotto non compare."],
    }
    return A[key]


def add_assumptions(doc, key, ctx=None):
    import edh_report as R
    t = doc.add_table(rows=1, cols=1); t.style = "Table Grid"; c = t.rows[0].cells[0]; R._shade(c, "EDEDED"); c.text = ""
    r = c.paragraphs[0].add_run("Assunzioni di questa sezione"); r.bold = True; r.font.size = Pt(9)
    for s in assumptions(key, ctx or {}):
        q = c.add_paragraph("• " + s); q.runs[0].font.size = Pt(8.5)
    doc.add_paragraph()


def _status(kind, png, in_figs, risk_present, has_cards):
    if kind == "cmcc":
        return "NON TROVATO (sezione 10 eseguita?)" if not png else ("nel report" if in_figs else "trovato ma non passato al report (figures)")
    if kind == "cards":
        return "nel report (riusata)" if png else ("generata dal report" if has_cards else "schede non incluse")
    if kind == "risk":
        return "rischio non calcolato" if not risk_present else ("nel report" if png else "NON TROVATO")
    if kind == "report":
        return "generato nel report" if has_cards else "schede non incluse"
    return "file collegato" if png else "non generato"


def add_graphic_inventory(doc, dirs, figures, risk_present, has_cards):
    files = M._scan(dirs, (".png", ".svg", ".html")) + [Path(f) for f in (figures or []) if Path(f).exists()]
    figs = {Path(f).name for f in (figures or [])}
    rows = []
    for label, pre, exts, origin, where, kind in INVENTORY:
        sel = [f for f in files if f.name.startswith(pre) and f.suffix.lower() in exts]
        png = [f for f in sel if f.suffix.lower() in (".png", ".html")]
        svg = [f for f in sel if f.suffix.lower() == ".svg"]
        in_figs = any(f.name in figs for f in png)
        rows.append((label, origin, where, str(len(png)), str(len(svg)), _status(kind, bool(png), in_figs, risk_present, has_cards)))
    import edh_report as R
    R._table(doc, pd.DataFrame(rows, columns=["Grafico", "Origine", "Sezione", "PNG/HTML", "SVG", "Esito"]), widths=[4.6, 4.2, 2.6, 1.4, 1.0, 3.2], size=7)
    doc.add_paragraph("Funzioni grafiche disponibili in edh_climate ma non eseguite dal notebook: " + ", ".join(NOT_RUN) + ". Non verificate in dettaglio.").runs[0].font.size = Pt(9)
    doc.add_paragraph("Le mappe interattive (HTML) non sono incorporabili nel documento Word: restano file collegati. I PNG CMCC sono a 300 dpi con SVG modificabile.").runs[0].font.size = Pt(9)


def add_appendices(doc, n, tab, cards, risk, sens, outdir, report_path, images_dir, png_dir, figures, ctx=None):
    """Copertura, formule, riferimenti, limiti, output grafici e dati; ogni sezione con le sue assunzioni. Restituisce l'ultimo numero usato."""
    ctx = ctx or {}
    names = list(tab.index) + [c["var"] for c in (cards or []) if c["kind"] == "oraria"]
    has_risk = risk is not None and len(risk)
    groups = [g for g in M.GROUPS if g["always"] or (g["risk"] and has_risk) or (not g["risk"] and M._present(g, names))]
    order = []
    for g in groups:
        for r in g["refs"]:
            if r not in order:
                order.append(r)
    num = {r: i + 1 for i, r in enumerate(order)}
    dirs = [images_dir, png_dir, Path(outdir) if outdir else None, Path(report_path).parent]
    n += 1; doc.add_heading(f"{n}. Copertura del report", 1); add_assumptions(doc, "copertura", ctx)
    doc.add_paragraph("Verifica automatica di cosa contiene questo report rispetto ai risultati dell'elaborazione."); M.coverage(doc, tab, cards, risk)
    n += 1; doc.add_heading(f"{n}. Formule e metodi di calcolo", 1); add_assumptions(doc, "formule", ctx)
    doc.add_paragraph("T = temperatura a 2 m, Td = temperatura di rugiada, RH = umidità relativa, v10 = velocità del vento a 10 m, h = ora, d = giorno UTC.")
    M.add_formulas(doc, groups, names, num, n)
    n += 1; doc.add_heading(f"{n}. Riferimenti", 1); add_assumptions(doc, "riferimenti", ctx); M.add_references(doc, order)
    n += 1; doc.add_heading(f"{n}. Limiti dell'approccio", 1); add_assumptions(doc, "limiti", ctx); M.add_limits(doc, groups, risk)
    n += 1; doc.add_heading(f"{n}. Output grafici", 1); add_assumptions(doc, "output", ctx); add_graphic_inventory(doc, dirs, figures, bool(has_risk), cards is not None)
    n += 1; doc.add_heading(f"{n}. Output in forma di dati", 1); M.add_data_outputs(doc, dirs, tab, risk, sens)
    return n
