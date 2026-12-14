# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Sezione «Limiti dell'approccio» del report: limiti generali del metodo (screening, risoluzione, bias del modello, LST, OSM, proxy ISPRA, pesi, scala oltre la saturazione),
con i numeri del rapporto di validazione modello-ERA5 (edh_validazione) se presente nelle cartelle di output, altrimenti con i valori di riferimento dichiarati come tali.

Il testo e fisso salvo i numeri; nessuna cifra e inventata: senza rapporto compare solo il riferimento a Roma comunicato dal proprietario, marcato come non rilevato in questa elaborazione."""
import json
from pathlib import Path

import numpy as np

import edh_scala_pericolo as SP

# Riferimento comunicato dal proprietario (validazione Climate DT historical contro ERA5 su Roma): usato SOLO se nelle cartelle non c'e un rapporto di validazione.
RIFERIMENTO_ROMA = {"bias_tmedia_c": 0.8, "origine": "validazione su Roma comunicata dal proprietario del progetto (rapporto non presente in questa elaborazione)"}


# Soglie dichiarate degli avvisi (scelte di progetto, non soglie di legge): scarto relativo dei giorni sopra soglia fissa e correlazione della stagionalita della pioggia
SOGLIA_BIAS_PCT = 25.0
SOGLIA_CORR_STAGIONALITA = 0.5
MIN_GIORNI_RIFERIMENTO = 1.0     # sotto 1 giorno/anno in ERA5 la percentuale e instabile: non si calcola ne si giudica

# Indici a soglia assoluta del report -> conteggio equivalente del rapporto di validazione (variabile, condizione). Le soglie del rapporto sono «>=», quelle del report «>»:
# per variabili continue la differenza e trascurabile, ed e dichiarata nell'avviso.
INDICI_ASSOLUTI = {"summer_days": ("tx", ">= 25"), "hot_days": ("tx", ">= 30"), "very_hot_days": ("tx", ">= 35"), "tropical_nights": ("tn", ">= 20"),
                   "frost_days": ("tn", "< 0"), "ID": ("tx", "< 0"), "wet_days": ("rr", ">= 1")}
_NOME_VAR = {"tx": "Tmax", "tn": "Tmin", "tmedia": "Tmedia"}


def _f(x, nd=1):
    return f"{x:+.{nd}f}".replace(".", ",")


def trova_rapporto(dirs):
    """Primo file *.json delle cartelle (anche annidate, al massimo 200 file esaminati) con schema edh_validazione/1: dict del rapporto, oppure None."""
    visti = 0
    for d in dirs:
        if d is None or not Path(d).exists():
            continue
        for p in sorted(Path(d).rglob("*.json")):
            visti += 1
            if visti > 200:
                return None
            try:
                if p.stat().st_size > 20e6:
                    continue
                with open(p, encoding="utf-8") as fh:
                    rep = json.load(fh)
            except (OSError, ValueError):
                continue
            if isinstance(rep, dict) and rep.get("schema") == "edh_validazione/1" and isinstance(rep.get("risultati"), dict):
                return rep
    return None


def numeri_validazione(rep):
    """Numeri del rapporto di validazione per i limiti: bias medio della temperatura media (media tra i siti), bias di Tmax e Tmin, differenza dei giorni sopra soglia fissa
    (modello meno riferimento, giorni/anno) per gli indici presenti, area e finestra. None se il rapporto non contiene la temperatura media."""
    if not rep:
        return None
    bias = {"tmedia": [], "tx": [], "tn": []}
    soglie, corr, var_int, anni_siti = {}, [], {k: [] for k in ("tmedia", "tx", "tn")}, []
    for sito, r in rep["risultati"].items():
        c = ((((r.get("variabili") or {}).get("rr") or {}).get("stagionalita")) or {}).get("correlazione_climatologie")
        if c is not None and np.isfinite(c):
            corr.append(float(c))
        for v in r.get("variabilita_interannuale") or []:
            if v.get("valutabile") and v.get("rapporto") is not None and np.isfinite(v["rapporto"]) and v.get("variabile") in var_int:
                var_int[v["variabile"]].append(float(v["rapporto"]))
                anni_siti.append(int(v.get("anni_modello") or 0))
        for k in bias:
            b = (((r.get("variabili") or {}).get(k) or {}).get("distribuzione") or {}).get("bias_medio")
            if b is not None and np.isfinite(b):
                bias[k].append(float(b))
        for e in (r.get("frequenze") or {}).get("soglie_fisse") or []:
            d = e.get("differenza")
            if d is not None and np.isfinite(d):
                soglie.setdefault((e.get("indice"), e.get("variabile"), e.get("condizione")), []).append((float(e["giorni_anno_modello"]), float(e["giorni_anno_riferimento"]), float(d)))
    if not bias["tmedia"]:
        return None
    out = {"bias_" + k: float(np.mean(v)) for k, v in bias.items() if v}
    ind = {}
    for (nome, var, cond), v in soglie.items():
        m = np.mean(np.array(v), axis=0)
        pct = float(100 * m[2] / m[1]) if m[1] >= MIN_GIORNI_RIFERIMENTO else None
        ind[nome] = {"modello": float(m[0]), "riferimento": float(m[1]), "differenza": float(m[2]), "variabile": var, "condizione": cond, "bias_pct": pct}
    out["soglie_fisse"] = ind
    out["corr_stagionalita_pr"] = float(np.mean(corr)) if corr else None
    out["variabilita_rapporto"] = {k: float(np.mean(v)) for k, v in var_int.items() if v}
    et = rep.get("etichette") or {}
    out["area"] = et.get("area") or None
    out["finestra"] = et.get("finestra_validata") or None
    out["modello"] = et.get("modello") or None
    out["riferimento"] = et.get("riferimento") or None
    out["n_siti"] = len(rep["risultati"])
    cc = rep.get("confronto_celle")
    if isinstance(cc, dict) and cc.get("per_cella"):
        out["celle"] = {"n_modello": int(cc.get("n_celle_modello") or 0), "n_era5": int(cc.get("n_celle_era5") or 0), "avvisi": list(cc.get("avvisi") or []),
                        "per_cella": {r["indicatore"]: {"modello": r.get("model_celle"), "era5": r.get("era5_celle"), "differenza": r.get("bias_celle")} for r in cc["per_cella"] if r.get("site") == "area"},
                        "serie_area": {r["indicatore"]: {"modello": r.get("model_serie"), "era5": r.get("era5_serie"), "differenza": r.get("bias_serie")} for r in (cc.get("serie_area") or []) if r.get("site") == "area"}}
    out["anni"] = et.get("anni_validati") or (int(min(anni_siti)) if anni_siti else None)
    if not out["finestra"]:
        ini = [str(((x.get("area") or {}).get("inizio") or ""))[:4] for x in (rep.get("ingressi") or {}).values() if isinstance(x, dict)]
        fin = [str(((x.get("area") or {}).get("fine") or ""))[:4] for x in (rep.get("ingressi") or {}).values() if isinstance(x, dict)]
        if ini and fin and ini[0].isdigit() and fin[0].isdigit():
            out["finestra"] = f"{ini[0]}-{fin[0]}"
    return out


def testo_bias(num=None):
    """Frase sul bias del modello rispetto a ERA5, con i numeri del rapporto di validazione (num) o, senza rapporto, con il riferimento su Roma dichiarato come tale."""
    if num:
        parti = [f"{_f(num['bias_tmedia'], 2)} °C sulla temperatura media giornaliera"]
        if "bias_tx" in num:
            parti.append(f"{_f(num['bias_tx'], 2)} °C su Tmax")
        if "bias_tn" in num:
            parti.append(f"{_f(num['bias_tn'], 2)} °C su Tmin")
        t = f"Nel rapporto di validazione di questa elaborazione ({num.get('modello') or 'modello'} contro {num.get('riferimento') or 'riferimento'}" \
            + (f", finestra {num['finestra']}" if num.get("finestra") else "") + (f", area: {num['area']}" if num.get("area") else "") + f") il bias medio è " + ", ".join(parti) + "."
        sf = {k: v for k, v in (num.get("soglie_fisse") or {}).items() if abs(v["differenza"]) > 0}
        if sf:
            k = max(sf, key=lambda i: abs(sf[i]["differenza"]))
            v = sf[k]
            segno = "sovrastimati" if v["differenza"] > 0 else "sottostimati"
            t += f" I conteggi sopra soglia fissa risultano {segno} rispetto al riferimento: per «{str(k).replace('>=', '≥').replace('degC', '°C')}» {_f(v['modello'], 1).lstrip('+')} giorni/anno contro {_f(v['riferimento'], 1).lstrip('+')} ({_f(v['differenza'], 1)} giorni/anno)."
        else:
            t += " Nessuna differenza sui conteggi sopra soglia fissa nel rapporto."
        return t
    r = RIFERIMENTO_ROMA
    return (f"Nel confronto con ERA5 su Roma il modello ha un bias medio di circa {_f(r['bias_tmedia_c'], 1)} °C sulla temperatura media e le soglie fisse risultano sovrastimate "
            f"({r['origine']}): i numeri non sono stati rilevati qui. Per i valori della propria area esegui la validazione ERA5 (sezione dedicata del notebook).")


def carica_rapporto(origine):
    """Rapporto di validazione da un dict, da un file .json o da una cartella (primo rapporto trovato); None se non valido."""
    if isinstance(origine, dict):
        return origine if origine.get("schema") == "edh_validazione/1" and isinstance(origine.get("risultati"), dict) else None
    p = Path(str(origine)).expanduser()
    if p.is_dir():
        return trova_rapporto([p])
    if p.is_file():
        try:
            with open(p, encoding="utf-8") as fh:
                rep = json.load(fh)
        except (OSError, ValueError):
            return None
        return carica_rapporto(rep) if isinstance(rep, dict) else None
    return None


def prepara(validazione=None, dirs=(), qdm=False):
    """Contesto della validazione per il report. validazione: None (cerca nelle cartelle di output), dict del rapporto o percorso di un rapporto JSON/cartella (parametro avanzato).
    Ritorna un dict con rep, num (numeri, None se manca o non contiene la temperatura media), origine, errore, qdm e gli avvisi gia calcolati; senza rapporto non contiene alcun giudizio."""
    errore = None
    if validazione is None or (isinstance(validazione, str) and not validazione.strip()):
        rep, origine = trova_rapporto(list(dirs)), "cartelle di output"
    else:
        rep = carica_rapporto(validazione)
        origine = "percorso indicato" if not isinstance(validazione, dict) else "rapporto passato"
        if rep is None:
            errore = f"il percorso o il rapporto indicato non contiene un rapporto di validazione valido (schema edh_validazione/1): non e stato usato nessun altro rapporto"
    num = numeri_validazione(rep) if rep else None
    v = {"rep": rep, "num": num, "origine": origine if num else None, "errore": errore, "qdm": bool(qdm)}
    v["avvisi"] = {k: t for k in INDICI_ASSOLUTI if (t := avviso_indice(v, k))}
    v["avviso_precipitazioni"] = avviso_precipitazioni(v)
    return v


def _periodo(num):
    return num.get("finestra") or "periodo validato"


def avviso_indice(v, chiave):
    """Avviso per un indice a soglia assoluta quando lo scarto relativo modello-ERA5 dei giorni sopra soglia supera SOGLIA_BIAS_PCT; None se non c'e rapporto, il conteggio non e nel rapporto,
    il riferimento ha meno di MIN_GIORNI_RIFERIMENTO giorni/anno o lo scarto e entro la soglia."""
    num = (v or {}).get("num")
    if not num or chiave not in INDICI_ASSOLUTI:
        return None
    var, cond = INDICI_ASSOLUTI[chiave]
    e = next((x for x in (num.get("soglie_fisse") or {}).values() if x.get("variabile") == var and x.get("condizione") == cond), None)
    if not e or e.get("bias_pct") is None or abs(e["bias_pct"]) <= SOGLIA_BIAS_PCT:
        return None
    rif = num.get("riferimento") or "ERA5"
    cond_txt = cond.replace(">=", "≥")
    grandezza = {"tx": "Tmax", "tn": "Tmin", "rr": "precipitazione"}[var]
    unita = " mm" if var == "rr" else " °C"
    cosa = f"giorni con {grandezza} {cond_txt}{unita}"
    t = (f"Attenzione, confronto con {rif}: {cosa}: {e['bias_pct']:+.0f} % rispetto a {rif} nel periodo {_periodo(num)} ({e['modello']:.1f} contro {e['riferimento']:.1f} giorni/anno".replace(".", ",") + f"; avviso oltre ±{SOGLIA_BIAS_PCT:g} %"
         + ("; la soglia del rapporto è «≥», quella dell'indice «>»" if ">=" in cond else "") + "). ")
    t += _frase_celle(num, chiave)
    t += ("La correzione QDM è attiva in questa elaborazione: lo scarto indicato è quello del modello prima della correzione." if v.get("qdm") else
          "Considerare la correzione QDM o leggere la variazione futuro-storico, più robusta del valore assoluto.")
    return t


def _frase_celle(num, chiave):
    """Frase sul conteggio per cella (la grandezza usata dagli indicatori del rischio) quando il rapporto contiene il confronto per celle; vuota altrimenti."""
    c = (num or {}).get("celle")
    r = ((c or {}).get("per_cella") or {}).get(chiave)
    if not c or not r or r.get("modello") is None or r.get("era5") is None:
        return ""
    mo, er, di = (f"{r[k]:.1f}".replace(".", ",") for k in ("modello", "era5", "differenza"))
    di = f"{r['differenza']:+.1f}".replace(".", ",")
    return (f"Il conteggio del rapporto è sulla serie ridotta a media d'area ({c['n_modello']} celle del modello, {c['n_era5']} di ERA5); per cella, la grandezza usata dal rischio, "
            f"il modello ha {mo} contro {er} giorni/anno di ERA5 (differenza {di}). ")


def avviso_precipitazioni(v):
    """Avviso sul sotto-indice precipitazioni quando la correlazione della stagionalita modello-ERA5 e sotto SOGLIA_CORR_STAGIONALITA; None altrimenti o senza rapporto."""
    num = (v or {}).get("num")
    c = (num or {}).get("corr_stagionalita_pr")
    if c is None or c >= SOGLIA_CORR_STAGIONALITA:
        return None
    rif = num.get("riferimento") or "ERA5"
    return (f"Attenzione, confronto con {rif}: la correlazione tra la stagionalità mensile della precipitazione del modello e quella di {rif} è {c:.2f}".replace(".", ",")
            + f" (avviso sotto {SOGLIA_CORR_STAGIONALITA:g}".replace(".", ",") + f", periodo {_periodo(num)}): il modello non riproduce la distribuzione delle piogge nell'anno e il sotto-indice precipitazioni "
            "(e gli indicatori di pioggia) va letto con cautela; preferire la variazione futuro-storico" + (" (la correzione QDM è attiva)." if v.get("qdm") else ", oppure valutare la correzione QDM."))


def testo_validazione(v):
    """Frasi sui numeri del rapporto di validazione per i limiti (area e anni validati, bias, variabilita interannuale, stagionalita della pioggia, QDM) oppure la dichiarazione
    che il rapporto manca (nessun giudizio)."""
    num = (v or {}).get("num")
    if not num:
        t = ("Nessun rapporto di validazione ERA5 disponibile in questa elaborazione" + (f" ({v['errore']})" if v and v.get("errore") else " (non trovato nelle cartelle di output né indicato con VALIDAZIONE_PERCORSO)")
             + ": le schede non riportano alcun confronto con ERA5 e non si dà alcun giudizio sul bias dell'area.")
        return [t, "La correzione QDM " + ("risulta attiva." if v and v.get("qdm") else "non è attiva.")]
    out = []
    ctx = []
    if num.get("area"):
        ctx.append(f"area validata: {num['area']}")
    if num.get("finestra"):
        ctx.append(f"periodo validato: {num['finestra']}" + (f" ({num['anni']} anni)" if num.get("anni") else ""))
    if v.get("origine"):
        ctx.append(f"rapporto letto da: {v['origine']}")
    if ctx:
        out.append("Rapporto di validazione ERA5: " + "; ".join(ctx) + ".")
    vr = num.get("variabilita_rapporto") or {}
    if vr:
        out.append("Rapporto tra deviazione standard interannuale del modello e di ERA5 (1 = stessa variabilità): " + ", ".join(f"{_NOME_VAR[k]} {vr[k]:.2f}".replace(".", ",") for k in ("tx", "tn", "tmedia") if k in vr)
                   + ". Con pochi anni validati questo rapporto è poco stabile.")
    else:
        out.append("Rapporto di variabilità interannuale non valutabile nel rapporto (anni insufficienti).")
    c = num.get("corr_stagionalita_pr")
    out.append("Correlazione della stagionalità mensile della precipitazione tra modello e ERA5: " + (f"{c:.2f}".replace(".", ",") + (f" (sotto {SOGLIA_CORR_STAGIONALITA:g}: avviso sul sotto-indice precipitazioni)".replace(".", ",") + "." if c < SOGLIA_CORR_STAGIONALITA else ".") if c is not None else "non presente nel rapporto."))
    cl = num.get("celle")
    if cl:
        out.append(f"Celle nel confronto con ERA5: {cl['n_modello']} del modello contro {cl['n_era5']} di ERA5. I conteggi sopra soglia del rapporto (giorni estivi, giorni con Tmax ≥ 30 °C, notti tropicali, giorni di gelo) "
                   "sono calcolati sulla serie ridotta a media d'area, che smorza gli estremi; gli indicatori del rischio usano invece il conteggio cella per cella, per cui i due valori non sono confrontabili tra loro e la differenza è in parte effetto di risoluzione, non solo bias. "
                   "Nessuna correzione di quota è applicata al confronto.")
        righe = []
        for k, nome in (("summer_days", "giorni estivi (Tmax > 25 °C)"), ("hot_days", "giorni con Tmax > 30 °C"), ("tropical_nights", "notti tropicali (Tmin > 20 °C)"), ("frost_days", "giorni di gelo (Tmin < 0 °C)")):
            a, b = cl["per_cella"].get(k), cl["serie_area"].get(k)
            if a and b and None not in (a["modello"], a["era5"], b["modello"], b["era5"]):
                righe.append(f"{nome}: per cella {a['modello']:.1f} contro {a['era5']:.1f} giorni/anno (modello contro ERA5), sulla serie d'area {b['modello']:.1f} contro {b['era5']:.1f}".replace(".", ","))
        if righe:
            out.append("Conteggi nei due modi (media dei conteggi per cella; conteggio sulla serie d'area), giorni/anno: " + "; ".join(righe) + ".")
        for a in cl.get("avvisi") or []:
            if a.startswith("Avviso:"):
                out.append(a)
    n = len(v.get("avvisi") or {})
    out.append(f"Avvisi nelle schede degli indici a soglia assoluta: {n} (scarto relativo dei giorni sopra soglia oltre ±{SOGLIA_BIAS_PCT:g} %, con riferimento di almeno {MIN_GIORNI_RIFERIMENTO:g} giorno/anno).")
    out.append("La correzione QDM " + ("risulta attiva in questa elaborazione: i numeri del rapporto sono quelli del modello prima della correzione." if v.get("qdm") else "non è attiva: le soglie fisse restano influenzate dal bias."))
    return out


def aggiungi_avviso(doc, state, chiave):
    """Aggiunge sotto la descrizione di una scheda l'avviso sul bias vs ERA5 (se il rapporto c'e e lo scarto supera la soglia); restituisce il paragrafo o None."""
    t = ((state or {}).get("validazione") or {}).get("avvisi", {}).get(chiave) if isinstance(state, dict) else None
    if not t:
        return None
    from docx.shared import Pt, RGBColor
    p = doc.add_paragraph()
    r = p.add_run(t)
    r.font.size = Pt(9)
    r.font.color.rgb = RGBColor(0x9C, 0x3B, 0x00)
    p.paragraph_format.space_after = Pt(3)
    return p


def limiti_approccio(num=None, validazione=None):
    """Elenco di (titolo, [frasi]) dei limiti dell'approccio, da aggiungere ai limiti comuni. num: numeri del rapporto di validazione; validazione: contesto di prepara()
    (con QDM, avvisi e dichiarazione di rapporto mancante; se indicato, num e preso da li); senza di esso il comportamento e quello di prima."""
    if validazione is not None and num is None:
        num = validazione.get("num")
    oltre, cap = SP.stato()
    scala = (f"Scala del pericolo oltre la saturazione attiva: un indicatore oltre il limite alto del range ha punteggio oltre 1 (tetto {cap:g}, scelta di progetto), quindi H e R possono superare 1 "
             f"(R fino a {cap ** (1 / 3):.2f}".replace(".", ",") + " con il metodo geometrico); le classi «alto (oltre il range)», «severo», «estremo», «critico» sono scelte di progetto, non soglie di legge; un range troppo basso "
             "gonfia il pericolo (il report avvisa quando succede)." if oltre else
             "Scala del pericolo troncata a 1 (PERICOLO_OLTRE_SATURAZIONE = False): oltre il limite alto del range i punteggi non distinguono più i valori, e un clima più caldo del range scelto non aumenta H.")
    return [
        ("Natura dell'indice", [
            "Screening comparativo tra zone e tra periodi: non è una valutazione del rischio con valore regolatorio, né una probabilità, un danno atteso o una stima di impatto sanitario.",
            "Pesi preimpostati, range di normalizzazione e metodo di combinazione sono scelte non validate; l'ordine delle zone dipende da queste scelte (vedi sensibilità e pesi alternativi).",
            scala]),
        ("Risoluzione e rappresentatività", [
            "Il modello ha celle di circa 5 km: una zona più piccola di una cella riceve il valore della cella che la contiene (per un punto, la cella del centroide); le differenze interne alla cella (edifici, verde, acqua, quota) non sono rappresentate dal clima.",
            "Le differenze tra zone vicine possono quindi dipendere solo da esposizione e vulnerabilità (E, V): il pericolo climatico può essere identico per più zone."]),
        ("Bias del modello", [
            testo_bias(num)] + (testo_validazione(validazione) if validazione is not None else []) + [
            "Le soglie fisse (UTCI, WBGT, giorni caldi, notti tropicali) sono sensibili al bias: un bias positivo sposta ore e giorni sopra soglia. Le differenze futuro-storico sono più robuste dei valori assoluti.",
            ("La correzione del bias con Quantile Delta Mapping (QDM) è opzionale e disattivata di default; in questa elaborazione è ATTIVA; non è provata su dati EDH reali nell'ambiente di sviluppo." if (validazione or {}).get("qdm") else
             "La correzione del bias con Quantile Delta Mapping (QDM) è opzionale e disattivata di default; non è provata su dati EDH reali nell'ambiente di sviluppo.")]),
        ("Dati satellitari e di contesto", [
            "La temperatura della superficie (LST) non è la temperatura dell'aria: il passaggio satellitare è a una sola ora, il cielo coperto riduce le osservazioni e l'emissività è stimata da NDVI; la LST e l'anomalia SUHI sono solo descrittive e non entrano nel calcolo del rischio.",
            "Le soglie NDVI (0,2 e 0,5) e le emissività (0,97 e 0,99) usate per l'emissività della LST (Sobrino et al. 2004) sono definite per superfici non urbane: su tessuto urbano, tetti e asfalto l'emissività è approssimata e la LST assoluta ne risente.",
            "OpenStreetMap è incompleto e disomogeneo: servizi sensibili, edifici e rete stradale possono mancare; un conteggio zero non prova l'assenza di strutture.",
            "Il consumo di suolo ISPRA, usato come impermeabilizzazione di ripiego, è un proxy: misura la copertura artificiale, non l'impermeabilità effettiva né l'inerzia termica degli edifici; anche HRL Imperviousness Density è una stima da satellite (la sezione «Provenienza» dichiara quale delle due fonti è stata usata)."]),
    ]


def add_limiti_approccio(doc, num=None, validazione=None):
    """Aggiunge al documento i limiti dell'approccio (sottotitoli in grassetto, elenchi puntati)."""
    doc.add_paragraph("Limiti dell'approccio di screening:")
    for titolo, frasi in limiti_approccio(num, validazione):
        p = doc.add_paragraph()
        p.add_run(titolo).bold = True
        for s in frasi:
            doc.add_paragraph(s, style="List Bullet")
