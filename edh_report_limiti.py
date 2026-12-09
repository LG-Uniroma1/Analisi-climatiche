"""Sezione «Limiti dell'approccio» del report: limiti generali del metodo (screening, risoluzione, bias del modello, LST, OSM, proxy ISPRA, pesi, scala oltre la saturazione),
con i numeri del rapporto di validazione modello-ERA5 (edh_validazione) se presente nelle cartelle di output, altrimenti con i valori di riferimento dichiarati come tali.

Il testo e fisso salvo i numeri; nessuna cifra e inventata: senza rapporto compare solo il riferimento a Roma comunicato dal proprietario, marcato come non rilevato in questa elaborazione."""
import json
from pathlib import Path

import numpy as np

import edh_scala_pericolo as SP

# Riferimento comunicato dal proprietario (validazione Climate DT historical contro ERA5 su Roma): usato SOLO se nelle cartelle non c'e un rapporto di validazione.
RIFERIMENTO_ROMA = {"bias_tmedia_c": 0.8, "origine": "validazione su Roma comunicata dal proprietario del progetto (rapporto non presente in questa elaborazione)"}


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
    soglie = {}
    for sito, r in rep["risultati"].items():
        for k in bias:
            b = (((r.get("variabili") or {}).get(k) or {}).get("distribuzione") or {}).get("bias_medio")
            if b is not None and np.isfinite(b):
                bias[k].append(float(b))
        for e in (r.get("frequenze") or {}).get("soglie_fisse") or []:
            d = e.get("differenza")
            if d is not None and np.isfinite(d):
                soglie.setdefault((e.get("indice"), e.get("giorni_anno_riferimento")), []).append((float(e["giorni_anno_modello"]), float(e["giorni_anno_riferimento"]), float(d)))
    if not bias["tmedia"]:
        return None
    out = {"bias_" + k: float(np.mean(v)) for k, v in bias.items() if v}
    ind = {}
    for (nome, _), v in soglie.items():
        m = np.mean(np.array(v), axis=0)
        ind[nome] = {"modello": float(m[0]), "riferimento": float(m[1]), "differenza": float(m[2])}
    out["soglie_fisse"] = ind
    et = rep.get("etichette") or {}
    out["area"] = et.get("area") or None
    out["finestra"] = et.get("finestra_validata") or None
    out["modello"] = et.get("modello") or None
    out["riferimento"] = et.get("riferimento") or None
    out["n_siti"] = len(rep["risultati"])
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
            t += f" I conteggi sopra soglia fissa risultano {segno} rispetto al riferimento: per «{k}» {v['modello']:.1f} giorni/anno contro {v['riferimento']:.1f} ({_f(v['differenza'], 1)} giorni/anno)."
        else:
            t += " Nessuna differenza sui conteggi sopra soglia fissa nel rapporto."
        return t
    r = RIFERIMENTO_ROMA
    return (f"Nel confronto con ERA5 su Roma il modello ha un bias medio di circa {_f(r['bias_tmedia_c'], 1)} °C sulla temperatura media e le soglie fisse risultano sovrastimate "
            f"({r['origine']}): i numeri non sono stati rilevati qui. Per i valori della propria area esegui la validazione ERA5 (sezione dedicata del notebook).")


def limiti_approccio(num=None):
    """Elenco di (titolo, [frasi]) dei limiti dell'approccio, da aggiungere ai limiti comuni."""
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
            testo_bias(num),
            "Le soglie fisse (UTCI, WBGT, giorni caldi, notti tropicali) sono sensibili al bias: un bias positivo sposta ore e giorni sopra soglia. Le differenze futuro-storico sono più robuste dei valori assoluti.",
            "La correzione del bias con Quantile Delta Mapping (QDM) è opzionale e disattivata di default; non è provata su dati EDH reali nell'ambiente di sviluppo."]),
        ("Dati satellitari e di contesto", [
            "La temperatura della superficie (LST) non è la temperatura dell'aria: il passaggio satellitare è a una sola ora, il cielo coperto riduce le osservazioni e l'emissività è stimata da NDVI; il modulatore del pericolo da LST è spento di default.",
            "Le soglie NDVI (0,2 e 0,5) e le emissività (0,97 e 0,99) usate per l'emissività della LST (Sobrino et al. 2004) sono definite per superfici non urbane: su tessuto urbano, tetti e asfalto l'emissività è approssimata e la LST assoluta ne risente.",
            "OpenStreetMap è incompleto e disomogeneo: servizi sensibili, edifici e rete stradale possono mancare; un conteggio zero non prova l'assenza di strutture.",
            "Impermeabilizzazione e consumo di suolo da ISPRA sono proxy: misurano la copertura artificiale, non l'impermeabilità effettiva né l'inerzia termica degli edifici."]),
    ]


def add_limiti_approccio(doc, num=None):
    """Aggiunge al documento i limiti dell'approccio (sottotitoli in grassetto, elenchi puntati)."""
    doc.add_paragraph("Limiti dell'approccio di screening:")
    for titolo, frasi in limiti_approccio(num):
        p = doc.add_paragraph()
        p.add_run(titolo).bold = True
        for s in frasi:
            doc.add_paragraph(s, style="List Bullet")
