# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Tabella unica dei pesi del modello di rischio: la stessa tabella nel notebook (sezione «Pesi» della cella di configurazione) e nel report.

Ogni voce riporta il peso impostato, il nome del parametro del notebook, il totale del gruppo e la quota normalizzata (peso / somma dei pesi del gruppo; per esempio
in E: 0,5 / 1,05 = 47,6 %). La tabella si ricava dalla sola configurazione del modello (edh_rischio_sottoindici.da_namespace del notebook oppure risk.attrs['config_preimpostata']
del report): per questo notebook e report coincidono. Le quote sono nominali: nel calcolo un indicatore senza dati e escluso e i pesi restanti sono rinormalizzati
(la tabella «usati» del report, edh_rischio_sottoindici.tabella_pesi, lo dichiara voce per voce). Non cambia nessun risultato del modello; i pesi sono scelte non validate.
"""
import pandas as pd

import edh_rischio_sottoindici as RM
import edh_sentinel_analisi as SN
import edh_erba_acqua as EA

COLONNE = ["Gruppo", "Voce", "Parametro", "Peso", "Totale gruppo", "Quota normalizzata", "Nota"]

ETICHETTE_EV = {
    "densita_ab_km2": ("Densità di popolazione", "PESO_E_DENSITA"),
    "funzioni_sensibili": ("Funzioni sensibili (ospedali, scuole, strutture per anziani)", "PESO_E_FUNZIONI_SENSIBILI"),
    "anziani_pct": ("Anziani (65 anni e oltre)", "PESO_V_ANZIANI"),
    "impermeabilizzazione_pct": ("Impermeabilizzazione", "PESO_V_IMPERMEABILIZZAZIONE"),
    "verde_pct": ("Copertura arborea (verde)", "PESO_V_VERDE"),
}
PARAMETRI_CAT = {"ospedale": "PESO_CAT_OSPEDALE", "scuola": "PESO_CAT_SCUOLA", "struttura_anziani": "PESO_CAT_STRUTTURA_ANZIANI"}
ETICHETTE_CAT = {"ospedale": "Ospedali", "scuola": "Scuole", "struttura_anziani": "Strutture per anziani"}
PARAMETRI_SI = {"caldo_diurno": "PESO_SI_CALDO_DIURNO", "caldo_notturno": "PESO_SI_CALDO_NOTTURNO"}


def _it(x, cifre=None):
    """Numero in formato italiano: 0,5; con cifre fisse se indicate."""
    s = f"{x:.{cifre}f}" if cifre is not None else f"{x:.6g}"
    return s.replace(".", ",")


def _etichetta(k):
    try:
        import edh_labels as LB
        return LB.indicator_label(k)
    except Exception:
        return k


def _gruppo(righe, gruppo, voci, nota_tot=""):
    """Aggiunge al gruppo le voci (voce, parametro, peso, peso_effettivo, nota); la quota usa i pesi effettivi."""
    tot = sum(v[3] for v in voci)
    for voce, par, peso, eff, nota in voci:
        righe.append({"Gruppo": gruppo, "Voce": voce, "Parametro": par, "Peso": float(peso), "Totale gruppo": float(tot),
                      "Quota normalizzata": (float(eff) / tot) if tot > 0 else 0.0, "Nota": nota})


def tabella_pesi_modello(cfg, pesi_metodo="preimpostati"):
    """DataFrame con tutti i pesi del modello (colonne COLONNE). cfg: configurazione del modello (edh_rischio_sottoindici.config_predefinita / da_namespace);
    pesi_metodo: valore di PESI_METODO, riportato nell'ultima riga. Le quote sommano 100 % dentro ogni gruppo (tranne le voci di peso 0, a 0 %)."""
    righe = []
    mo = cfg.get("mobilita") or {}
    attiva = bool(mo.get("attiva"))
    sn = dict(SN.parametri_modello(), **(cfg.get("sentinel") or {}))
    # H: sotto-indici del caldo nel rischio complessivo
    voci = [(RM.SOTTOINDICI[s][0], PARAMETRI_SI[s], w, w, "") for s, w in cfg["pesi_H_caldo"].items()]
    _gruppo(righe, "H · Rischio complessivo del caldo (sotto-indici)", voci)
    # H: indicatori interni di ciascun sotto-indice
    nomi_si = {**{k: v[0] for k, v in RM.SOTTOINDICI.items()}, **{k: v[0] for k, v in RM.INFO.items()}}
    ruolo = {**{k: v[1] for k, v in RM.SOTTOINDICI.items()}, **{k: v[1] for k, v in RM.INFO.items()}}
    for s, d in cfg["indicatori"].items():
        nota = {"caldo": "", "pericolo": "pericolo a parte, non nel rischio complessivo", "info": "solo informativo"}[ruolo[s]]
        voci = [(_etichetta(k), f'PESI_INDICATORI["{k}"]', v["peso"], v["peso"], nota) for k, v in d.items()]
        _gruppo(righe, f"H · {nomi_si[s]} (indicatori)", voci)
    # E
    ev = cfg["ev"]
    voci = [(ETICHETTE_EV[k][0], ETICHETTE_EV[k][1], v["weight"], v["weight"], "") for k, v in ev.items() if v["group"] == "E"]
    pe = float(mo.get("peso_in_E", RM.MOBILITA_PESO_E_PREDEFINITO))
    voci.append(("Accessibilità e mobilità: strade e sosta", "MOBILITA_PESO_E", pe, pe if attiva else 0.0,
                 "" if attiva else "esclusa: MOBILITA_NEL_RISCHIO = False"))
    _gruppo(righe, "E · Esposizione", voci)
    # V
    voci = [(ETICHETTE_EV[k][0], ETICHETTE_EV[k][1], v["weight"], v["weight"], "") for k, v in ev.items() if v["group"] == "V"]
    pv = float(mo.get("peso_in_V", RM.MOBILITA_PESO_V_PREDEFINITO))
    voci.append(("Accessibilità e mobilità: trasporto pubblico, ricarica, taxi (capacità)", "MOBILITA_PESO_V", pv, pv if attiva else 0.0,
                 "" if attiva else "esclusa: MOBILITA_NEL_RISCHIO = False"))
    nv = float(sn["peso_ndvi_in_V"])
    voci.append(("Verde da NDVI (Sentinel-2)", "NDVI_PESO_IN_V", nv, nv, "solo se l'NDVI è disponibile; 0 = solo descrittivo"))
    _gruppo(righe, "V · Vulnerabilità", voci)
    # funzioni sensibili per categoria
    voci = [(ETICHETTE_CAT[c], PARAMETRI_CAT[c], w, w, "peso per punto") for c, w in cfg["category_weights"].items()]
    _gruppo(righe, "Funzioni sensibili (peso per categoria)", voci)
    # mobilità: pesi interni
    for g, titolo in (("esposizione", "Mobilità · esposizione (indicatori)"), ("capacita", "Mobilità · capacità (indicatori)")):
        voci = [(_etichetta(k), f'PESI_MOBILITA["{k}"]', v["peso"], v["peso"], "solo contesto: già in V" if k in RM.MOBILITA_SOLO_CONTESTO else "")
                for k, v in mo.get("indicatori", {}).items() if v["gruppo"] == g]
        if voci:
            _gruppo(righe, titolo, voci)
    # suolo e verde (descrittivo)
    ns_ = float(sn["peso_ndvi_suolo_verde"])
    pe_ = float(dict(EA.parametri_modello(), **(cfg.get("erba") or {}))["peso_erba_suolo_verde"])
    voci = [(ETICHETTE_EV["impermeabilizzazione_pct"][0], "PESO_V_IMPERMEABILIZZAZIONE", ev["impermeabilizzazione_pct"]["weight"], ev["impermeabilizzazione_pct"]["weight"], "stesso peso di V"),
            (ETICHETTE_EV["verde_pct"][0], "PESO_V_VERDE", ev["verde_pct"]["weight"], ev["verde_pct"]["weight"], "stesso peso di V"),
            ("Verde da NDVI (Sentinel-2)", "NDVI_PESO_SUOLO_VERDE", ns_, ns_, "solo se l'NDVI è disponibile; si sovrappone alla copertura arborea"),
            ("Copertura erbacea (Copernicus HER)", "ERBA_PESO_SUOLO_VERDE", pe_, pe_, "solo se il dato è disponibile; metà della copertura arborea; si sovrappone all'NDVI")]
    _gruppo(righe, "Suolo e verde (sotto-indice descrittivo)", voci)
    t = pd.DataFrame(righe, columns=COLONNE)
    meta = pd.DataFrame([{"Gruppo": "Metodo", "Voce": "Metodo dei pesi", "Parametro": "PESI_METODO", "Peso": float("nan"), "Totale gruppo": float("nan"),
                          "Quota normalizzata": float("nan"), "Nota": str(pesi_metodo)}], columns=COLONNE)
    return pd.concat([t, meta], ignore_index=True)


def calcolo(riga):
    """Testo «peso / totale = quota %» di una riga (vuoto per la riga del metodo)."""
    if pd.isna(riga["Peso"]):
        return ""
    return f"{_it(riga['Peso'])} / {_it(riga['Totale gruppo'])} = {_it(100 * riga['Quota normalizzata'], 1)} %"


def tabella_testo(t):
    """Tabella per la visualizzazione (notebook e report): Gruppo, Voce, Parametro, Peso, Quota normalizzata («0,5 / 1,05 = 47,6 %»), Nota; numeri in formato italiano."""
    out = pd.DataFrame({
        "Gruppo": t["Gruppo"], "Voce": t["Voce"], "Parametro": t["Parametro"],
        "Peso": [("" if pd.isna(x) else _it(x)) for x in t["Peso"]],
        "Quota normalizzata": [calcolo(r) for _, r in t.iterrows()],
        "Nota": t["Nota"].fillna("")})
    return out


def tabella_da_namespace(ns):
    """Tabella dei pesi dalle variabili del notebook (PESO_*, PESI_*, MOBILITA_*, NDVI_*, PESI_METODO)."""
    return tabella_pesi_modello(RM.da_namespace(ns), ns.get("PESI_METODO", "preimpostati"))
