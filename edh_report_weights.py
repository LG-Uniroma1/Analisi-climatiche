# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Pesi del rischio nel report e nel manifest: appendice con pesi e intervalli usati, assunzioni del rischio coerenti con i pesi scelti, voce nel manifest.

Il report (edh_report_sections, edh_report_layout) descrive il rischio con testi fissi: pesi e intervalli 'predefiniti', 'Monte Carlo (500 estrazioni, sigma 0,4)'. Con i pesi configurabili (edh_weights)
quei testi possono non corrispondere piu a quanto calcolato. apply(out, sens_n, sens_spread) installa due ganci, senza modificare gli altri moduli:
1. edh_report_sections.assumptions('rischio'): aggiunge l'elenco dei pesi usati (dichiarati scelte del valutatore, non validate), sostituisce il testo sul metodo di combinazione se non e la media
   geometrica e il testo sull'analisi di sensibilita con il numero di estrazioni e lo scarto effettivi;
2. edh_report_sections.add_appendices: dopo le appendici esistenti aggiunge la sezione 'Pesi e intervalli del rischio' (tabella con peso inserito, peso usato dopo la normalizzazione, intervallo o
   normalizzazione; indicatori esclusi; metodo; sensibilita).
I pesi si leggono da risk.attrs (hazard_cfg, hazard_used, hazard_missing, ev_spec, method), quindi sono quelli realmente usati dal calcolo. add_to_manifest scrive gli stessi dati in pipeline_manifest.json.
Provato con documenti Word veri ma con le appendici del report simulate, non con il report completo ne con dati EDH reali. apply() va chiamata prima di costruire il report; edh_plain lavora sul file finito, quindi l'ordine rispetto a edh_plain.apply() non conta.
"""
import inspect
import json
from pathlib import Path

import edh_metadata as MD
import edh_report_sections as S
from edh_metadata import NOTE, weights_dict   # la serializzazione dei pesi vive in edh_metadata (nessuna dipendenza dal report)

TITLE = "Pesi e intervalli del rischio"
METHOD_TEXT = {"geometric": "media geometrica con esponenti uguali (1/3), ciascun fattore con minimo 0,02",
               "product": "prodotto H x E x V", "sum": "media aritmetica (H + E + V) / 3"}
_state = {"risk": None, "sens_n": None, "sens_spread": None, "orig_assumptions": None, "orig_appendices": None}


def _num(x, nd=3):
    return f"{float(x):.{nd}f}".replace(".", ",")


def add_to_manifest(outdir, risk, sens_n=None, sens_spread=None, name="pipeline_manifest.json", sens=None, sens_seed=None, aggiorna_stato=True):
    """Aggiunge la voce 'pesi_rischio' a pipeline_manifest.json (lo crea se manca; le altre voci restano). Ritorna il percorso.
    Il manifest di run_pipeline e scritto prima del rischio (risk_status 'not_requested'): qui, dato che il rischio c'e, risk_status passa a 'computed', 'sensibilita'
    riflette l'analisi Monte Carlo (calcolata solo se `sens` e indicata) e 'artifacts' elenca anche i file scritti dopo (rischio, pesi, report)."""
    p = Path(outdir) / name
    data = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    data["pesi_rischio"] = weights_dict(risk, sens_n, sens_spread)
    if aggiorna_stato:
        data["risk_status"] = "computed"
        calcolata = sens is not None
        data["sensibilita"] = {"calcolata": calcolata, "n": sens_n if calcolata else None, "spread": sens_spread if calcolata else None, "seed": sens_seed if calcolata else None}
        files = {f.name for f in Path(outdir).iterdir() if f.is_file() and f.name != name and not f.name.endswith(".tmp")} if Path(outdir).is_dir() else set()
        data["artifacts"] = sorted(set(data.get("artifacts") or []) | files)
    return MD.write_json_atomic(p, data)


def _rows(d):
    rows = []
    for k, v in d["pericolo"].items():
        rows.append(("Pericolo (H)", k, _num(v["peso_inserito"]), _num(v["peso_usato"]), f"{v['intervallo'][0]:g}-{v['intervallo'][1]:g}"))
    for k, v in d["esposizione_vulnerabilita"].items():
        rows.append(("Esposizione (E)" if v["gruppo"] == "E" else "Vulnerabilita (V)", k, _num(v["peso_inserito"]), _num(v["peso_usato"]), v["normalizzazione"]))
    return rows


def _default_ranges_differ(risk):
    try:
        import edh_rischio_sottoindici as RM
        base = {k: (v[0], (v[1], v[2])) for d in RM.INDICATORI_PREDEFINITI.values() for k, v in d.items()}
    except Exception:
        return None
    hz = (getattr(risk, "attrs", None) or {}).get("hazard_cfg") or {}
    return any(k in base and tuple(map(float, base[k][1])) != tuple(map(float, v[1])) for k, v in hz.items())


_MOTIVI = {"valore_mancante": "valore mancante", "colonna_assente": "colonna assente", "normalizzazione_non_calcolabile": "normalizzazione relativa non calcolabile (meno di 2 zone distinte o valori uguali)",
           "neutro_dichiarato": "normalizzazione relativa non calcolabile: usato il punteggio neutro 0,5",
           "peso_zero": "peso zero", "fuori_range": "fuori dal range (saturato)"}


def _righe_pesi_effettivi(risk):
    """Frasi sui pesi effettivi per zona: dichiarano le componenti escluse e non presentano il riparto teorico come applicato."""
    eff = MD.pesi_effettivi_riepilogo(risk)
    if not eff:
        return []
    righe = ["I pesi della colonna «Peso configurato normalizzato» sono il riparto teorico del gruppo; in ogni zona il peso applicato e il peso effettivo, rinormalizzato sulle componenti valide "
             "della zona (la somma del gruppo e 1). I pesi effettivi per zona sono in pesi_effettivi_zone.csv."]
    for k, v in eff.items():
        if v["zone_escluse"]:
            motivi = ", ".join(f"{_MOTIVI.get(s, s)}: {n}" for s, n in v["stati"].items() if s not in ("ok", "fuori_range", "peso_zero"))
            righe.append(f"Componente {k}: esclusa in {v['zone_escluse']} zone su {v['zone']} ({motivi}); il suo peso passa alle altre componenti del gruppo (peso effettivo medio {_num(v['peso_effettivo_medio'])}).")
        elif v["stati"].get("neutro_dichiarato"):
            righe.append(f"Componente {k}: normalizzazione relativa tra zone non calcolabile in {v['stati']['neutro_dichiarato']} zone su {v['zone']} (una sola zona o valori tutti uguali): "
                         f"usato il punteggio neutro 0,5, che non dice nulla sulla posizione della zona e avvicina il gruppo a 0,5.")
        elif v["peso_configurato"] == 0:
            righe.append(f"Componente {k}: peso configurato zero, non contribuisce.")
    return righe


def _tabella_pesi_effettivi(doc, risk, max_righe=30):
    """Tabella dei pesi effettivi solo per le righe in cui una componente e esclusa o ha peso zero (le altre sono nel CSV)."""
    from docx.shared import Pt
    t = MD.ev_diag_table(risk)
    if t is None:
        return
    t = t[t["stato"].isin(["valore_mancante", "colonna_assente", "normalizzazione_non_calcolabile", "neutro_dichiarato", "peso_zero"])]
    if t.empty:
        return
    tab = doc.add_table(rows=1, cols=5)
    tab.style = "Table Grid"
    for c, h in zip(tab.rows[0].cells, ("Zona", "Componente", "Peso configurato", "Peso effettivo", "Stato")):
        c.text = ""
        r = c.paragraphs[0].add_run(h); r.bold = True; r.font.size = Pt(8)
    for _, r in t.head(max_righe).iterrows():
        for c, v in zip(tab.add_row().cells, (r["zone_id"], r["componente"], _num(r["peso_configurato"]), _num(r["peso_effettivo"]), _MOTIVI.get(r["stato"], r["stato"]))):
            c.text = ""
            c.paragraphs[0].add_run(str(v)).font.size = Pt(8)
    if len(t) > max_righe:
        doc.add_paragraph(f"Mostrate {max_righe} righe su {len(t)}; l'elenco completo e in pesi_effettivi_zone.csv.")


def add_weights_section(doc, n, risk, sens_n=None, sens_spread=None):
    """Aggiunge a un documento python-docx la sezione numerata n con la tabella dei pesi. Ritorna il numero usato."""
    from docx.shared import Pt
    d = weights_dict(risk, sens_n, sens_spread)
    doc.add_heading(f"{n}. {TITLE}", 1)
    doc.add_paragraph(NOTE)
    t = doc.add_table(rows=1, cols=5)
    t.style = "Table Grid"
    for c, h in zip(t.rows[0].cells, ("Gruppo", "Componente", "Peso inserito", "Peso configurato normalizzato (riparto teorico)", "Intervallo o normalizzazione")):
        c.text = ""
        r = c.paragraphs[0].add_run(h); r.bold = True; r.font.size = Pt(8)
    for row in _rows(d):
        cells = t.add_row().cells
        for c, v in zip(cells, row):
            c.text = ""
            c.paragraphs[0].add_run(str(v)).font.size = Pt(8)
    lines = [f"Combinazione di H, E e V: {METHOD_TEXT.get(d['metodo'], str(d['metodo']))}."]
    if d["pericolo_esclusi"]:
        lines.append("Indicatori del pericolo richiesti ma esclusi perche assenti dai dati (gli altri sono rinormalizzati; un indicatore mancante non vale zero): " + ", ".join(d["pericolo_esclusi"]) + ".")
    for w in (getattr(risk, "attrs", None) or {}).get("avvisi_oltre") or []:     # indicatori oltre il limite alto del range (scala del pericolo oltre la saturazione)
        lines.append("Avviso: " + str(w))
    diff = _default_ranges_differ(risk)
    if diff:
        lines.append("Gli intervalli del pericolo sono diversi da quelli predefiniti (calibrati nella sezione 6b o modificati).")
    if sens_n is not None and sens_spread is not None:
        lines.append(f"Analisi di sensibilita: {int(sens_n)} estrazioni, scarto lognormale {_num(sens_spread, 2)} sui pesi di H e delle componenti E e V; non copre intervalli, soglie e dati climatici.")
    lines += _righe_pesi_effettivi(risk)
    for s in lines:
        doc.add_paragraph(s)
    _tabella_pesi_effettivi(doc, risk)
    return n


def _fix_assumptions(items, risk, sens_n, sens_spread):
    d = weights_dict(risk, sens_n, sens_spread)
    out = []
    for s in items:
        if s.startswith("R = media geometrica") and d["metodo"] in METHOD_TEXT and d["metodo"] != "geometric":
            s = f"R = {METHOD_TEXT[d['metodo']]} di pericolo H, esposizione E e vulnerabilita V (la combinazione predefinita e la media geometrica); dR = R futuro − R storico."
        if s.startswith("Sensibilità: Monte Carlo") and sens_n is not None and sens_spread is not None:
            s = s.replace("500 estrazioni, σ = 0,4 lognormale", f"{int(sens_n)} estrazioni, σ = {_num(sens_spread, 2).rstrip('0').rstrip(',')} lognormale")
        out.append(s)
    out.append("Pesi di H, E e V usati in questa elaborazione: quelli indicati nella configurazione, elencati nell'appendice «" + TITLE + "»; sono scelte del valutatore e non sono validati "
               "(anche i valori predefiniti sono segnaposto).")
    return out


def _assumptions(key, ctx=None):
    out = _state["orig_assumptions"](key, ctx)
    risk = _state["risk"]
    if key == "rischio" and risk is not None and (ctx or {}).get("risk"):
        return _fix_assumptions(list(out), risk, _state["sens_n"], _state["sens_spread"])
    return out


def _add_appendices(*args, **kwargs):
    orig = _state["orig_appendices"]
    n = orig(*args, **kwargs)
    bound = inspect.signature(orig).bind(*args, **kwargs).arguments
    passato = bound.get("risk")                     # il rischio di QUESTO report: senza rischio nessuna sezione, anche se un report precedente ha lasciato lo stato
    risk = _state["risk"]
    if risk is None or len(risk) == 0 or passato is None or len(passato) == 0:
        return n
    return add_weights_section(bound["doc"], n + 1, risk, _state["sens_n"], _state["sens_spread"])


def apply(out, sens_n=None, sens_spread=None):
    """Registra il rischio di out['risk']['risk'] (quello che andra nel report) e installa i ganci in edh_report_sections. Ritorna True se ha installato i ganci, False se erano gia attivi.
    Se il rischio non c'e (out['risk'] vuoto) non installa nulla e toglie i ganci e lo stato di un report precedente (restore)."""
    r = (out.get("risk") or {}).get("risk") if out.get("risk") else None
    if r is None or len(r) == 0:
        restore()               # nessun rischio in questo report: i ganci e il rischio di un report precedente non devono restare attivi
        return False
    if (out["risk"] or {}).get("sensitivity") is None:   # per esempio rischio calibrato sostituito senza sensibilita: non dichiarare estrazioni e scarto
        sens_n = sens_spread = None
    _state.update(risk=r, sens_n=sens_n, sens_spread=sens_spread)
    if _state["orig_assumptions"] is not None and S.assumptions is _assumptions:
        return False
    _state["orig_assumptions"], _state["orig_appendices"] = S.assumptions, S.add_appendices
    S.assumptions, S.add_appendices = _assumptions, _add_appendices
    return True


def restore():
    """Toglie i ganci e dimentica il rischio registrato."""
    if _state["orig_assumptions"] is not None and S.assumptions is _assumptions:
        S.assumptions, S.add_appendices = _state["orig_assumptions"], _state["orig_appendices"]
    _state.update(risk=None, sens_n=None, sens_spread=None, orig_assumptions=None, orig_appendices=None)
