# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Testi di stato del report generati dall'esito reale dell'elaborazione (11/12/2026).

Prima la copertina e i limiti dicevano sempre «non ancora validati con dati Earth Data Hub reali» e la sintesi non avvertiva del bias del modello. Qui i testi dipendono da cio che
l'elaborazione ha davvero: presenza del rapporto di validazione ERA5 (edh_report_limiti.prepara), stato della correzione QDM. Nessun giudizio senza rapporto; nessuna cifra inventata.

Il report non puo sapere da solo se i dati siano «reali»: la presenza del rapporto di validazione ERA5 (che confronta il modello con ERA5 sullo stesso periodo) e la prova che
la validazione e stata eseguita; senza rapporto il testo dice che la validazione non c'e e che unita e convenzioni temporali non sono state verificate da questo report.
"""
import edh_report_limiti as LIM


def _it(x, nd=1, segno=False):
    s = f"{x:+.{nd}f}" if segno else f"{x:.{nd}f}"
    return s.replace(".", ",")


def _num(v):
    return (v or {}).get("num")


def _qdm(v):
    return bool((v or {}).get("qdm"))


def riquadro_copertina(v):
    """Testo del riquadro «Stato di validazione» della copertina."""
    base = "Risultati calcolati su un solo modello e scenario: usare per confronto e screening, non come previsione puntuale."
    num = _num(v)
    if not num:
        return (
            "Stato di validazione: nessun rapporto di validazione ERA5 disponibile in questa elaborazione: il modello non è confrontato con ERA5 e i numeri assoluti non sono "
            "controllati rispetto a un riferimento; unità e convenzioni temporali dei dati non sono verificate da questo report. " + base + " La correzione QDM " + ("è attiva." if _qdm(v) else "non è attiva."))
    parti = []
    if num.get("finestra"):
        parti.append(f"periodo {num['finestra']}")
    if num.get("area"):
        parti.append(f"area {num['area']}")
    ctx = f" ({', '.join(parti)})" if parti else ""
    t = f"Stato di validazione: confronto modello-{num.get('riferimento') or 'ERA5'} eseguito{ctx}; bias medio {_it(num['bias_tmedia'], 2, True)} °C sulla temperatura media. "
    if _qdm(v):
        t += "La correzione QDM è attiva: i conteggi sopra soglia sono corretti per il bias. "
    else:
        t += "La correzione QDM non è attiva: i conteggi assoluti sopra soglia e la variabilità interannuale non sono corretti per il bias (vedi sintesi esecutiva e limiti). "
    return t + base


def limite_dati(v):
    """Ultimo limite comune (sostituisce «Risultati non validati con dati Earth Data Hub reali...»)."""
    num = _num(v)
    if not num:
        return ("Nessun rapporto di validazione ERA5 in questa elaborazione: il modello non è confrontato con un riferimento, e unità e convenzione temporale dei dati "
                "(UTC, fine intervallo) non sono verificate da questo report.")
    return (f"Validazione ERA5 eseguita su {num.get('finestra') or 'un periodo comune'}" + (f", area {num['area']}" if num.get("area") else "")
            + ": i risultati e i limiti numerici sono riportati nella sezione sui limiti dell'approccio; la convenzione temporale dei flussi radiativi è controllata nella sezione della radiazione.")


def _etichetta_soglia(chiave, e):
    import edh_labels as LB
    try:
        return LB.indicator_label(chiave)
    except Exception:
        return chiave


def avvertenza_bias(v, max_righe=3):
    """Avvertenza da mettere nella sintesi esecutiva: con QDM non attiva i conteggi assoluti non sono corretti per il bias. None con QDM attiva.
    Con il rapporto cita gli scarti piu grandi (oltre SOGLIA_BIAS_PCT) e il rapporto di variabilita interannuale; senza rapporto lo dichiara."""
    if _qdm(v):
        return None
    num = _num(v)
    if not num:
        return ("Avvertenza: la correzione QDM non è attiva e non c'è un rapporto di validazione ERA5: i conteggi assoluti sopra soglia (giorni caldi, notti tropicali, ore di stress termico) "
                "riflettono il bias del modello, che qui non è quantificato; leggere con prudenza i valori assoluti e preferire le differenze futuro-storico.")
    sf = num.get("soglie_fisse") or {}
    grandi = [(k, e) for k, e in sf.items() if e.get("bias_pct") is not None and abs(e["bias_pct"]) > LIM.SOGLIA_BIAS_PCT]
    grandi.sort(key=lambda kv: -abs(kv[1]["bias_pct"]))
    rif = num.get("riferimento") or "ERA5"
    t = f"Avvertenza: la correzione QDM non è attiva, quindi i conteggi assoluti sopra soglia non sono corretti per il bias del modello rispetto a {rif}"
    if num.get("finestra"):
        t += f" ({num['finestra']})"
    t += ". "
    if grandi:
        pezzi = []
        for k, e in grandi[:max_righe]:
            cond = str(e.get("condizione", "")).replace(">=", "≥")
            gr = {"tx": "Tmax", "tn": "Tmin", "rr": "precipitazione"}.get(e.get("variabile"), str(e.get("variabile")))
            pezzi.append(f"giorni con {gr} {cond}: {_it(e['modello'])} contro {_it(e['riferimento'])} giorni/anno ({_it(e['bias_pct'], 0, True)} %)")
        t += "Scarti maggiori: " + "; ".join(pezzi) + ". "
    vr = num.get("variabilita_rapporto") or {}
    if vr:
        lo, hi = min(vr.values()), max(vr.values())
        if hi > 1.2 or lo < 0.8:
            t += f"La variabilità interannuale del modello è {_it(lo, 2)}-{_it(hi, 2)} volte quella di {rif}: gonfia le code e le variazioni percentuali degli indicatori rari. "
    t += "Leggere con prudenza i valori assoluti e preferire le differenze futuro-storico."
    return t


def aggiungi_avvertenza_sintesi(doc, v):
    """Aggiunge il paragrafo di avvertenza (se serve) e lo restituisce; None se non serve."""
    t = avvertenza_bias(v)
    if not t:
        return None
    from docx.shared import Pt, RGBColor
    p = doc.add_paragraph()
    r = p.add_run(t)
    r.font.size = Pt(9.5)
    r.font.color.rgb = RGBColor(0x9C, 0x3B, 0x00)
    p.paragraph_format.space_after = Pt(6)
    return p
