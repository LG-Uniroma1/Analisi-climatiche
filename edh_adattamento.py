# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Cornice «adattamento ai cambiamenti climatici» del report: radar ampliato delle criticità, tabella «Criticità e famiglie d'intervento»
e tabella «Pericoli dell'elenco UE: coperti / parzialmente / non coperti».

Il metodo non cambia: le criticità sono i punteggi gia calcolati dal rischio a sotto-indici (rischio = pericolo x esposizione x vulnerabilita,
schema IPCC). Qui si leggono soltanto le colonne gia presenti nel risultato del rischio, senza ricalcolarle:
- sotto-indici di pericolo SI_<nome>_storico / SI_<nome>_futuro (0-1 entro i range; oltre 1 = oltre il range);
- componenti normalizzate di esposizione e vulnerabilita Z_<componente> (0-1, gia orientate: 1 = piu critico, per il verde 1 = meno verde);
- sotto-indice diagnostico SI_mobilita (0-1, 1 = piu esposto o meno capace di muoversi);
- anomalia della temperatura superficiale da satellite (sat_suhi_giorno_k, sat_suhi_notte_k, in K rispetto alla media d'area): descrittiva,
  qui normalizzata con una SCALA FISSA DICHIARATA (SUHI_SCALA_K: 0 K -> 0, +3 K o piu -> 1, valori negativi -> 0; si usa il maggiore tra diurno e notturno).
Gli assi senza dato restano n.d. (mai zero): nel radar non hanno punto e l'etichetta riporta «n.d.».

Famiglie d'intervento: indicazioni ORIENTATIVE di screening, non progettuali. I codici delle azioni sono quelli del PNACC, Allegato IV
«Database delle azioni» (foglio LISTA_MISURE, colonna «ID 13/07»), letti l'11/12/2026 dal file ufficiale del MASE
(https://www.mase.gov.it/portale/documents/d/guest/pnacc_iv_allegato_database-azioni-xlsx): titolo, settore e tipo (soft, green, grey) sono riportati in AZIONI_PNACC
cosi come compaiono nel database. Dove il database non ha un'azione specifica (per esempio materiali ad alta riflettanza o protezione dal vento in ambito urbano)
la tabella lo dichiara e rimanda solo ad azioni generali.

Pericoli UE: elenco della sezione II dell'Appendice A (criteri generici DNSH per l'adattamento) del regolamento delegato (UE) 2021/2139, letto dal documento
https://ec.europa.eu/sustainable-finance-taxonomy/assets/documents/TCE%20Appendix%20A.pdf (11/12/2026); i nomi originali in inglese sono in PERICOLI_UE.
"""
from pathlib import Path

import numpy as np
import pandas as pd

TITOLO_REPORT = "Report sull'adattamento climatico: analisi delle criticità e indirizzi per il progetto"
TITOLO_CRITICITA = "Criticità per l'adattamento"
SOTTOTITOLO_CRITICITA = ("Le criticità si calcolano con lo schema del rischio climatico dell'IPCC: rischio = pericolo × esposizione × vulnerabilità. "
                         "I punteggi servono a confrontare le zone e a orientare le scelte di adattamento; non sono misure assolute.")
TITOLO_SINTESI = "Criticità e indirizzi per l'adattamento: quadro iniziale"
URL_PNACC = "https://climadat.isprambiente.it/pnacc/"
URL_PNACC_AZIONI = "https://www.mase.gov.it/portale/documents/d/guest/pnacc_iv_allegato_database-azioni-xlsx"
URL_APPENDICE_A = "https://ec.europa.eu/sustainable-finance-taxonomy/assets/documents/TCE%20Appendix%20A.pdf"

SUHI_SCALA_K = (0.0, 3.0)          # scala fissa dichiarata: 0 K -> 0, +3 K -> 1 (anomalia rispetto alla media d'area; negativa -> 0)
MAX_ZONE_RADAR = 6                 # zone con un radar proprio (le prime per R futuro); in piu il radar d'area
PANNELLI_PER_FIGURA = 4            # 2 x 2 per figura: con 13 assi le etichette restano leggibili
N_EVIDENZA = 3                     # assi evidenziati: i 3 con valore futuro piu alto e i 3 con aumento maggiore

# chiave, etichetta breve (radar), nome completo (tabella), sorgente, colonne
ASSI = [
    dict(chiave="caldo_diurno", etichetta="Caldo\ndiurno", breve="Caldo diurno", nome="Caldo diurno e comfort termico", tipo="pericolo", col="SI_caldo_diurno"),
    dict(chiave="caldo_notturno", etichetta="Caldo\nnotturno", breve="Caldo notturno", nome="Caldo notturno e ondate di calore", tipo="pericolo", col="SI_caldo_notturno"),
    dict(chiave="precipitazioni", etichetta="Piogge\nintense", breve="Piogge intense", nome="Precipitazioni intense", tipo="pericolo", col="SI_precipitazioni"),
    dict(chiave="siccita", etichetta="Siccità\ne aridità", breve="Siccità e aridità", nome="Siccità e aridità", tipo="pericolo", col="SI_siccita"),
    dict(chiave="vento", etichetta="Vento", breve="Vento", nome="Vento", tipo="pericolo", col="SI_vento"),
    dict(chiave="incendi", etichetta="Incendi\n(FWI)", breve="Pericolo di incendio (FWI)", nome="Pericolo meteorologico di incendio (Fire Weather Index)", tipo="pericolo", col="SI_incendi"),
    dict(chiave="raffrescamento", etichetta="Fabbisogno di\nraffrescamento", breve="Fabbisogno di raffrescamento", nome="Fabbisogno di raffrescamento (gradi giorno CDD)", tipo="pericolo", col="SI_energia_raffrescamento"),
    dict(chiave="suhi", etichetta="Isola di calore\n(satellite)", breve="Isola di calore (satellite)", nome="Isola di calore da satellite (anomalia LST)", tipo="satellite", col=("sat_suhi_giorno_k", "sat_suhi_notte_k")),
    dict(chiave="impermeabilizzazione", etichetta="Suolo\nimpermeabile", breve="Suolo impermeabile", nome="Impermeabilizzazione del suolo", tipo="componente", col="Z_impermeabilizzazione_pct"),
    dict(chiave="verde", etichetta="Carenza\ndi verde", breve="Carenza di verde", nome="Carenza di verde (copertura arborea)", tipo="componente", col="Z_verde_pct"),
    dict(chiave="anziani", etichetta="Popolazione\nanziana", breve="Popolazione anziana", nome="Popolazione anziana", tipo="componente", col="Z_anziani_pct"),
    dict(chiave="funzioni_sensibili", etichetta="Funzioni\nsensibili", breve="Funzioni sensibili", nome="Funzioni sensibili (scuole, ospedali, strutture per anziani)", tipo="componente", col="Z_funzioni_sensibili"),
    dict(chiave="mobilita", etichetta="Accessibilità\ne mobilità", breve="Accessibilità e mobilità", nome="Accessibilità e mobilità", tipo="componente", col="SI_mobilita"),
]
CHIAVI = [a["chiave"] for a in ASSI]
PER_PERIODO = {a["chiave"] for a in ASSI if a["tipo"] == "pericolo"}       # solo i pericoli climatici cambiano tra storico e futuro

# Azioni del PNACC, Allegato IV (codice: settore, tipo di misura, titolo dell'azione), dal file ufficiale MASE letto l'11/12/2026.
AZIONI_PNACC = {
    "IU002": ("Insediamenti urbani", "soft", "Predisposizione sistemi di allerta accompagnati da costante miglioramento di modelli previsivi, con partecipazione attiva degli stakeholder"),
    "IU007": ("Insediamenti urbani", "green", "Interventi sperimentali di adattamento nelle aree periurbane e in ambiti di competenza sovralocale"),
    "IU008": ("Insediamenti urbani", "green", "Interventi sperimentali di adattamento nelle periferie e nei centri storici"),
    "IU009": ("Insediamenti urbani", "green", "Interventi sperimentali di adattamento nello spazio pubblico"),
    "IU010": ("Insediamenti urbani", "green", "Interventi sperimentali di adattamento a scala di edificio"),
    "IU014": ("Insediamenti urbani", "soft", "Programmare la spesa pubblica relativa alle opere di prevenzione dei rischi idraulico e geomorfologico"),
    "IU015": ("Insediamenti urbani", "green", "Interventi sperimentali e dimostrativi per la realizzazione di infrastrutture verdi urbane"),
    "ET010": ("Ecosistemi terrestri", "soft", "Adeguamento politiche forestali per la prevenzione e la lotta agli incendi bochivi"),
    "FO014": ("Foreste", "green", "Interventi per la realizzazione di infrastrutture di protezione contro gli incendi boschivi"),
    "FO016": ("Foreste", "soft", "Prevenzione e gestione dei rischi"),
    "FO032": ("Foreste", "soft", "Sistemi di monitoraggio e di comunicazione contro incendi boschivi e avversità fitopatologiche e parassitarie – attrezzature e apparecchiature"),
    "TU003": ("Turismo", "soft", "Sistemi di monitoraggio e allerta in caso di eventi estremi in ambito urbano"),
    "TU008": ("Turismo", "green", "Riforestazione delle aree urbane e la creazione di spazi verdi all’interno delle città"),
    "SA002": ("Salute", "soft", "Sviluppo di linee guida sull'uso di tecnologie e materiali resilienti per le amministrazioni locali"),
    "SA004": ("Salute", "soft", "Monitoraggio delle isole di calore"),
    "SA005": ("Salute", "soft", "Sviluppo di linee guida per le amministrazioni locali sulle isole di calore"),
    "SA007": ("Salute", "soft", "Sviluppo di linee guida sulla gestione del verde urbano per le amministrazioni locali"),
    "SA008": ("Salute", "soft", "Formazione degli operatori non-sanitari sui rischi clima-sensibili"),
    "EN001": ("Energia", "grey", "Interventi di adattamento degli edifici esistenti"),
    "RI010": ("Risorse idriche", "soft", "Piani di gestione della siccità"),
    "RI017": ("Risorse idriche", "soft", "Misure per la razionalizzazione dei consumi idrici"),
    "RI018": ("Risorse idriche", "soft", "Incentivi per prodotti a bassa intensità di uso dell’acqua e tecnologie per l’uso di acqua a scadente qualità (acqua grigia)"),
    "TR003": ("Trasporti", "soft", "Valutare la sinergia ed i co-benefici della mobilità sostenibile (mitigazione e adattamento)"),
    "TR009": ("Trasporti", "green", "Introdurre all'interno delle prescrizioni progettuali / linee guida le sistemazioni green ed ecosistemiche"),
    "TT009": ("Tutti i settori", "soft", "Sviluppo e aggiornamento di piani per la gestione delle emergenze"),
}

# Per asse: famiglie d'intervento tipiche (orientative) e codici del database PNACC; nota se il database non ha un'azione specifica.
INTERVENTI = {
    "caldo_diurno": (["ombreggiamento e verde urbano", "materiali ad alta riflettanza", "servizi e rifugi climatici per popolazioni sensibili"],
                     ["IU015", "IU009", "TU008", "SA005", "TU003"], "materiali ad alta riflettanza: nessuna azione specifica nel database; riferimento generale SA002"),
    "caldo_notturno": (["ventilazione naturale e raffrescamento passivo degli edifici", "verde urbano", "allerta e servizi per popolazioni sensibili"],
                       ["IU010", "EN001", "IU015", "TU003", "IU002"], ""),
    "precipitazioni": (["drenaggio urbano sostenibile e de-impermeabilizzazione", "spazi pubblici che raccolgono temporaneamente le acque meteoriche"],
                       ["IU008", "IU009", "IU015", "TR009", "IU014"], ""),
    "siccita": (["gestione della risorsa idrica (risparmio, riuso, acque grigie)", "verde resiliente con gestione efficiente dell'acqua"],
                ["RI017", "RI018", "RI010", "IU008"], ""),
    "vento": (["ventilazione e protezione dal vento", "materiali e tecnologie resilienti agli eventi estremi"],
              ["SA002", "TT009", "IU002"], "protezione dal vento in ambito urbano: nessuna azione specifica nel database; azioni generali"),
    "incendi": (["allerta e piani di emergenza per il pericolo di incendio", "fasce di protezione e gestione della vegetazione ai margini dell'abitato", "monitoraggio e comunicazione"],
                ["FO016", "FO014", "FO032", "ET010", "IU002", "TT009"],
                "azioni del database di ambito forestale e rurale (FO016: Piano Rischio Incendi; FO014: fasce verdi e viali tagliafuoco): nessuna azione specifica per l'interfaccia urbano-foresta nel database; IU002 e TT009 sono generali"),
    "raffrescamento": (["efficienza e raffrescamento passivo", "tetti e pareti verdi", "ombreggiamento degli edifici"],
                       ["EN001", "IU010"], "tetti e pareti verdi: rientrano negli interventi a scala di edificio (IU010), senza un codice dedicato"),
    "suhi": (["ombreggiamento e verde urbano", "materiali ad alta riflettanza", "monitoraggio delle isole di calore"],
             ["SA004", "SA005", "IU015", "TU008"], ""),
    "impermeabilizzazione": (["de-impermeabilizzazione e drenaggio urbano sostenibile", "pavimentazioni permeabili"],
                             ["IU008", "IU009", "TR009"], ""),
    "verde": (["ombreggiamento e verde urbano", "tetti e pareti verdi", "forestazione urbana"],
              ["TU008", "IU015", "IU007", "SA007"], ""),
    "anziani": (["servizi e rifugi climatici per popolazioni sensibili", "allerta per ondate di calore"],
                ["TU003", "IU002", "SA008", "TT009"], ""),
    "funzioni_sensibili": (["servizi e rifugi climatici", "verde e ombra nelle aree di scuole e ospedali", "edifici sensibili resilienti"],
                           ["SA007", "SA002", "TT009"], ""),
    "mobilita": (["mobilità attiva ombreggiata", "fermate e percorsi protetti dal caldo e dalla pioggia"],
                 ["TR003", "TR009", "SA002"], ""),
}

# Appendice A, sezione II (classificazione dei pericoli legati al clima): (tipo, gruppo, nome originale, nome italiano, copertura, indicatori del progetto o motivo)
COPERTO, PARZIALE, NON_COPERTO = "coperto", "parzialmente", "non coperto"
PERICOLI_UE = [
    ("Cronico", "Temperatura", "Changing temperature (air, freshwater, marine water)", "Variazione della temperatura (aria, acque dolci, acque marine)", PARZIALE,
     "solo aria: temperatura media, massime e minime, differenza futuro-storico; acque non trattate"),
    ("Cronico", "Temperatura", "Heat stress", "Stress da calore", COPERTO, "UTCI, WBGT, Heat Index, temperatura media radiante (sotto-indice caldo diurno)"),
    ("Cronico", "Temperatura", "Temperature variability", "Variabilità della temperatura", PARZIALE, "minimo e massimo tra gli anni dei periodi e variabilità interannua; nessun indice dedicato"),
    ("Cronico", "Temperatura", "Permafrost thawing", "Scioglimento del permafrost", NON_COPERTO, "non pertinente alla scala urbana e non calcolato"),
    ("Cronico", "Vento", "Changing wind patterns", "Variazione dei regimi di vento", PARZIALE, "vento medio e rosa dei venti storico e futuro"),
    ("Cronico", "Acqua", "Changing precipitation patterns and types (rain, hail, snow/ice)", "Variazione di regime e tipo delle precipitazioni (pioggia, grandine, neve/ghiaccio)", PARZIALE,
     "solo precipitazione totale e ciclo mensile; grandine e neve non distinte"),
    ("Cronico", "Acqua", "Precipitation or hydrological variability", "Variabilità delle precipitazioni o idrologica", PARZIALE, "variabilità delle precipitazioni tra gli anni; nessun dato idrologico"),
    ("Cronico", "Acqua", "Ocean acidification", "Acidificazione degli oceani", NON_COPERTO, "non calcolato"),
    ("Cronico", "Acqua", "Saline intrusion", "Intrusione salina", NON_COPERTO, "non calcolato"),
    ("Cronico", "Acqua", "Sea level rise", "Innalzamento del livello del mare", NON_COPERTO, "non calcolato"),
    ("Cronico", "Acqua", "Water stress", "Stress idrico", PARZIALE, "indice di aridità e bilancio idrico climatico (sotto-indice siccità e aridità); domanda e disponibilità d'acqua non trattate"),
    ("Cronico", "Massa solida", "Coastal erosion", "Erosione costiera", NON_COPERTO, "non calcolato"),
    ("Cronico", "Massa solida", "Soil degradation", "Degrado del suolo", NON_COPERTO, "non calcolato (l'impermeabilizzazione è usata solo come vulnerabilità)"),
    ("Cronico", "Massa solida", "Soil erosion", "Erosione del suolo", NON_COPERTO, "non calcolato"),
    ("Cronico", "Massa solida", "Solifluction", "Soliflusso", NON_COPERTO, "non calcolato"),
    ("Acuto", "Temperatura", "Heat wave", "Ondata di calore", COPERTO, "giorni di ondata di calore, EHF, notti tropicali, TN90p (sotto-indice caldo notturno)"),
    ("Acuto", "Temperatura", "Cold wave/frost", "Ondata di freddo/gelo", PARZIALE, "giorni di gelo e gradi giorno di riscaldamento, solo descrittivi, fuori dal rischio"),
    ("Acuto", "Temperatura", "Wildfire", "Incendio", PARZIALE,
     "solo il pericolo meteorologico: Fire Weather Index (giorni con FWI di almeno 21,3 e massimo stagionale, classi EFFIS/JRC; sotto-indice incendi, pericolo a parte); vegetazione e combustibile, ignizioni e storico degli incendi non trattati"),
    ("Acuto", "Vento", "Cyclone, hurricane, typhoon", "Ciclone, uragano, tifone", NON_COPERTO, "non calcolato"),
    ("Acuto", "Vento", "Storm (including blizzards, dust and sandstorms)", "Tempesta (comprese tormente di neve e tempeste di polvere e sabbia)", PARZIALE,
     "vento massimo (sotto-indice vento); raffiche, neve e polvere non trattate"),
    ("Acuto", "Vento", "Tornado", "Tornado", NON_COPERTO, "non calcolato"),
    ("Acuto", "Acqua", "Drought", "Siccità", PARZIALE, "siccità meteorologica: giorni secchi consecutivi, precipitazione totale, aridità (sotto-indice siccità e aridità); non idrologica né agricola"),
    ("Acuto", "Acqua", "Heavy precipitation (rain, hail, snow/ice)", "Precipitazioni intense (pioggia, grandine, neve/ghiaccio)", PARZIALE,
     "pioggia: Rx1day, Rx5day, giorni di pioggia intensa, R95pTOT (sotto-indice precipitazioni intense); grandine e neve non trattate"),
    ("Acuto", "Acqua", "Flood (coastal, fluvial, pluvial, ground water)", "Alluvione (costiera, fluviale, pluviale, da falda)", PARZIALE,
     "solo la componente pluviale in modo indiretto (piogge intense e impermeabilizzazione); alluvioni fluviali, costiere e da falda non coperte"),
    ("Acuto", "Acqua", "Glacial lake outburst", "Svuotamento improvviso di laghi glaciali", NON_COPERTO, "non calcolato"),
    ("Acuto", "Massa solida", "Avalanche", "Valanga", NON_COPERTO, "non calcolato"),
    ("Acuto", "Massa solida", "Landslide", "Frana", NON_COPERTO, "non calcolato (la pendenza del terreno è solo descrittiva)"),
    ("Acuto", "Massa solida", "Subsidence", "Subsidenza", NON_COPERTO, "non calcolato"),
]
COLORI_COPERTURA = {COPERTO: "C6E5C0", PARZIALE: "FFF2A8", NON_COPERTO: "E7E6E6"}


# ---------------------------------------------------------------------------------------------------- dati
def _num(s):
    return pd.to_numeric(pd.Series(s), errors="coerce").astype(float)


def punteggio_suhi(k):
    """Anomalia LST (K) -> punteggio 0-1 con la scala fissa SUHI_SCALA_K (negativo -> 0, oltre il massimo -> 1); NaN resta NaN."""
    lo, hi = SUHI_SCALA_K
    v = _num(k)
    return ((v - lo) / (hi - lo)).clip(lower=0.0, upper=1.0)


def _colonna_zone(risk, zones, sentinel, col):
    """Valori per zona (indice zone_id) di una colonna cercata nel rischio, poi nelle zone, poi nella tabella della Sentinel; None se assente."""
    zid = risk["zone_id"].astype(str).values
    if col in risk.columns:
        return pd.Series(_num(risk[col]).values, index=zid)
    if zones is not None and col in getattr(zones, "columns", []) and "zone_id" in zones.columns:
        return pd.Series(_num(zones[col]).values, index=zones["zone_id"].astype(str).values).reindex(zid)
    tab = (sentinel or {}).get("tab") if isinstance(sentinel, dict) else None
    if tab is not None and col in tab.columns:
        t = tab.copy()
        t.index = t.index.astype(str)
        return _num(t[col]).set_axis(t.index).reindex(zid)
    return None


def valori_assi(risk, zones=None, sentinel=None):
    """(storico, futuro): DataFrame zone x asse (colonne = CHIAVI) con i punteggi 0-1 gia calcolati; NaN dove il dato manca (mai zero sostitutivo).
    Gli assi non climatici sono uguali nei due periodi."""
    zid = risk["zone_id"].astype(str).values
    sto = pd.DataFrame(index=zid, columns=CHIAVI, dtype=float)
    fut = pd.DataFrame(index=zid, columns=CHIAVI, dtype=float)
    for a in ASSI:
        k, col = a["chiave"], a["col"]
        if a["tipo"] == "pericolo":
            for df, per in ((sto, "storico"), (fut, "futuro")):
                if f"{col}_{per}" in risk.columns:
                    df[k] = _num(risk[f"{col}_{per}"]).values
        elif a["tipo"] == "satellite":
            parti = [s for s in (_colonna_zone(risk, zones, sentinel, c) for c in col) if s is not None]
            if parti:
                v = pd.concat([punteggio_suhi(p).set_axis(p.index) for p in parti], axis=1).max(axis=1, skipna=True)
                sto[k] = fut[k] = v.reindex(zid).values
        else:
            s = _colonna_zone(risk, zones, sentinel, col)
            if s is not None:
                sto[k] = fut[k] = s.reindex(zid).values
    return sto.astype(float), fut.astype(float)


def pesi_area(risk):
    """Pesi per zona proporzionali all'area (proiezione UTM stimata); pesi uguali se la geometria manca o non e misurabile."""
    zid = risk["zone_id"].astype(str).values
    try:
        g = risk.geometry
        a = g.to_crs(g.estimate_utm_crs()).area.values if g.crs is not None else g.area.values
        a = np.asarray(a, dtype=float)
        if np.isfinite(a).all() and a.sum() > 0:
            return pd.Series(a / a.sum(), index=zid)
    except Exception:
        pass
    return pd.Series(np.full(len(zid), 1.0 / max(1, len(zid))), index=zid)


def valori_area(sto, fut, pesi):
    """Valori d'area per asse: media pesata per area delle zone con dato (le zone n.d. sono escluse e i pesi rinormalizzati); n.d. se nessuna zona ha il dato.
    L'isola di calore da satellite e un'anomalia rispetto alla media d'area: a scala d'area vale zero per costruzione e resta n.d."""
    out = {}
    for nome, df in (("storico", sto), ("futuro", fut)):
        r = {}
        for k in df.columns:
            v = df[k]
            m = v.notna()
            if k == "suhi" or not m.any():
                r[k] = np.nan
                continue
            w = pesi.reindex(v.index).fillna(0.0)[m]
            r[k] = float((v[m] * w).sum() / w.sum()) if w.sum() > 0 else float(v[m].mean())
        out[nome] = pd.Series(r)
    return out["storico"], out["futuro"]


def ordine_zone(risk):
    """Zone ordinate per R futuro decrescente (se presente), altrimenti nell'ordine del risultato."""
    if "R_futuro" in risk.columns:
        r = risk.assign(_r=_num(risk["R_futuro"]).values).sort_values("_r", ascending=False, na_position="last")
        return r["zone_id"].astype(str).tolist()
    return risk["zone_id"].astype(str).tolist()


def evidenze(sto_a, fut_a, n=N_EVIDENZA):
    """Assi da evidenziare: dict asse -> lista di motivi («futuro tra i più alti», «aumento tra i maggiori»). Solo assi con dato e valori > 0."""
    out = {}
    f = fut_a.dropna()
    for k in f[f > 0].sort_values(ascending=False).index[:n]:
        out.setdefault(k, []).append("valore futuro tra i più alti")
    d = (fut_a - sto_a)[[k for k in fut_a.index if k in PER_PERIODO]].dropna()
    for k in d[d > 0.005].sort_values(ascending=False).index[:n]:
        out.setdefault(k, []).append("aumento tra i maggiori")
    return out


def _fmt(x, nd=2):
    return "n.d." if x is None or not np.isfinite(x) else f"{x:.{nd}f}".replace(".", ",")


def _fmt_d(x, nd=2):
    if x is None or not np.isfinite(x):
        return "n.d."
    return ("0,00" if abs(x) < 0.005 else f"{x:+.{nd}f}".replace(".", ","))


def tabella_interventi(sto_a, fut_a):
    """DataFrame «Criticità e famiglie d'intervento»: una riga per asse con valore d'area storico e futuro, variazione, evidenza,
    famiglie d'intervento orientative e codici PNACC (Allegato IV)."""
    ev = evidenze(sto_a, fut_a)
    righe = []
    for a in ASSI:
        k = a["chiave"]
        fam, codici, nota = INTERVENTI[k]
        s, f = sto_a.get(k, np.nan), fut_a.get(k, np.nan)
        righe.append({"Criticità": a["nome"],
                      "Storico": _fmt(s if k in PER_PERIODO else f),          # componenti costanti: lo storico è uguale al futuro
                      "Futuro": _fmt(f),
                      "Variazione": _fmt_d(f - s) if k in PER_PERIODO else "costante",
                      "Evidenza": "; ".join(ev.get(k, [])),
                      "Famiglie d'intervento (orientative)": "; ".join(fam),
                      "Azioni PNACC (Allegato IV)": ", ".join(codici) + (f" ({nota})" if nota else ""),
                      "_chiave": k})
    return pd.DataFrame(righe)


def tabella_pericoli_ue():
    """DataFrame dell'elenco dei pericoli della sezione II dell'Appendice A con la copertura del progetto."""
    return pd.DataFrame([{"Tipo": t, "Gruppo": g, "Pericolo (Appendice A)": f"{it} ({en})", "Copertura": c, "Indicatori del progetto o motivo": m}
                         for t, g, en, it, c, m in PERICOLI_UE])


def conteggio_copertura():
    t = tabella_pericoli_ue()["Copertura"].value_counts()
    return {c: int(t.get(c, 0)) for c in (COPERTO, PARZIALE, NON_COPERTO)}


# ---------------------------------------------------------------------------------------------------- radar
def pannelli(risk, sto, fut, sto_a, fut_a, max_zone=MAX_ZONE_RADAR):
    """Elenco di (titolo, storico Series, futuro Series): radar d'area (se le zone sono piu di una) e una zona per pannello fino a max_zone,
    nell'ordine di R futuro decrescente."""
    zone = ordine_zone(risk)
    out = []
    if len(zone) > 1:
        out.append(("Area di studio (media pesata per area)", sto_a.reindex(CHIAVI), fut_a.reindex(CHIAVI)))
    for z in zone[:max_zone]:
        out.append((f"Zona {z}", sto.loc[z, CHIAVI], fut.loc[z, CHIAVI]))
    return out


GRIGIO_ND = "#4D4D4D"          # etichette degli assi n.d.: grigio scuro (contrasto circa 8,5:1 su bianco, oltre il 4,5:1 WCAG AA)
DISTANZA_ETICHETTE_PT = 9      # distanza radiale delle etichette dal bordo del radar
MARGINE_ETICHETTE_PT = 2.0     # spazio minimo tra due etichette (controllo automatico)


def _etichetta_radar(ax, ang, testo, nd, ylim, distanza=DISTANZA_ETICHETTE_PT):
    """Etichetta di un asse del radar fuori dal bordo, allineata secondo l'angolo (a destra dell'asse: ha='left'; a sinistra: 'right';
    in alto o in basso: 'center'); «n.d.» su una riga propria in grigio scuro. Ritorna il testo (Annotation)."""
    import edh_figure as F
    vis = ax.get_theta_direction() * ang + ax.get_theta_offset()      # angolo sullo schermo (0 = destra, antiorario)
    cx, cy = np.cos(vis), np.sin(vis)
    ha = "left" if cx > 0.15 else ("right" if cx < -0.15 else "center")
    va = "bottom" if cy > 0.85 else ("top" if cy < -0.85 else "center")   # solo gli assi vicini alla verticale crescono in alto o in basso
    t = ax.annotate(testo + ("\nn.d." if nd else ""), (ang, ylim), xytext=(distanza * cx, distanza * cy), textcoords="offset points",
                    ha=ha, va=va, multialignment=ha if ha != "center" else "center", fontsize=F.FS["tick"],
                    color=GRIGIO_ND if nd else "#222222", linespacing=1.05, annotation_clip=False)
    t._edh_nd = nd
    return t


def controlla_etichette(fig, etichette=None, margine_pt=MARGINE_ETICHETTE_PT):
    """Controllo automatico delle etichette del radar: coppie di testi della figura (etichette, titoli, legenda esclusa) più vicine di
    margine_pt punti, più i problemi di edh_figure.controlla_testi (sovrapposizioni, testi fuori dalla figura). Lista vuota se nessuno."""
    import edh_figure as F
    prob = list(F.controlla_testi(fig))
    fig.canvas.draw()
    ren = fig.canvas.get_renderer()
    m = margine_pt * fig.dpi / 72.0
    tt = [t for t in (etichette if etichette is not None else []) if t.get_text()]
    for ax in fig.axes:
        tt += [ax.title] if ax.title.get_text() else []
    tt += [t for ax in fig.axes for t in ax.texts if t not in tt]
    bb = [(t, t.get_window_extent(ren)) for t in tt]
    for i, (t, b) in enumerate(bb):
        for t2, b2 in bb[i + 1:]:
            if b.x0 - m < b2.x1 and b2.x0 - m < b.x1 and b.y0 - m < b2.y1 and b2.y0 - m < b.y1:
                prob.append(f"troppo vicini: «{t.get_text()[:30]}» e «{t2.get_text()[:30]}»")
    return prob


def figure_radar(pann, dpi=150):
    """Figure radar (2 x 2 pannelli per figura, larghezza utile A4). Assi 0-1 (cerchio tratteggiato a 1; oltre 1 se un pericolo supera il range):
    storico in blu e futuro in arancio sovrapposti; gli assi senza dato non hanno punto (linea interrotta) e l'etichetta riporta «n.d.».
    Ritorna la lista di (fig, titoli)."""
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.lines import Line2D
    import edh_figure as F
    if not pann:
        return []
    n_assi = len(CHIAVI)
    ang = np.linspace(0, 2 * np.pi, n_assi, endpoint=False)
    ang_c = np.r_[ang, ang[:1]]
    vals = np.concatenate([np.r_[s.values, f.values] for _, s, f in pann]).astype(float)
    vmax = max(1.0, float(np.nanmax(vals)) if np.isfinite(vals).any() else 1.0)
    vmax = float(np.ceil(vmax * 4 - 1e-9) / 4)
    gruppi = [pann[i:i + PANNELLI_PER_FIGURA] for i in range(0, len(pann), PANNELLI_PER_FIGURA)]
    nota = F.a_capo("Punteggi 0-1 già calcolati (1 = più critico; cerchio tratteggiato = 1). Gli assi non climatici sono uguali nei due periodi. "
                    "Isola di calore: anomalia LST su scala fissa 0-3 K. n.d. = dato non disponibile (nessun punto, mai zero).", F.LARGHEZZA_UTILE_CM - 0.4, F.FS["nota"])
    risultati = []
    for gi, gr in enumerate(gruppi):
        ncol = 2 if len(gr) > 1 else 1
        nrig = int(np.ceil(len(gr) / ncol))
        h_nota = 0.45 * (nota.count("\n") + 1) + 1.0
        alt = min(nrig * 8.0 + h_nota + 0.4, F.ALTEZZA_MAX_CM)   # 8 cm per riga: etichette (fino a 3 righe), titolo e sottotitolo
        fig = Figure(figsize=(F.LARGHEZZA_UTILE_CM * F.CM, alt * F.CM), dpi=dpi)
        FigureCanvasAgg(fig)
        corpo = (alt - h_nota) / alt
        etichette = []
        for i, (tit, s, f) in enumerate(gr):
            r_, c_ = divmod(i, ncol)
            w, h = 1 / ncol, corpo / nrig
            lato = min(w * F.LARGHEZZA_UTILE_CM - 4.6, 3.9, h * alt - 4.0)
            x0 = c_ * w + (w - lato / F.LARGHEZZA_UTILE_CM) / 2
            y0 = (h_nota / alt) + (nrig - r_ - 1) * h + 1.5 / alt   # spazio per le etichette in basso (fino a 3 righe) sopra la legenda
            ax = fig.add_axes([x0, y0, lato / F.LARGHEZZA_UTILE_CM, lato / alt], projection="polar")
            ax.set_theta_offset(np.pi / 2 - (np.pi / n_assi if n_assi % 2 == 0 else 0.0))   # n pari: asse iniziale ruotato di mezzo passo, nessuna etichetta centrata in alto o in basso; n dispari (13 assi): un asse in alto (etichetta corta), in basso nessuno
            ax.set_theta_direction(-1)
            ylim = vmax * 1.08
            ax.set_ylim(0, ylim)                 # il cerchio tratteggiato a 1 resta distinto dal bordo
            ax.set_xticks(ang)
            ax.set_xticklabels([])
            ax.set_yticks([0.5, 1.0] + ([vmax] if vmax > 1.0 else []))
            ax.set_yticklabels([])
            ax.grid(True, linewidth=0.4, color="#999999")
            ax.plot(np.linspace(0, 2 * np.pi, 121), np.ones(121), linestyle="--", linewidth=1.0, color="#B03030", zorder=5)
            sv, fv = s.astype(float).values, f.astype(float).values
            for k, (a_, a) in enumerate(zip(ang, ASSI)):
                nd = not np.isfinite(fv[k]) and not np.isfinite(sv[k])
                etichette.append(_etichetta_radar(ax, a_, a["etichetta"], nd, ylim))
            for v, col, lw, ms in ((fv, "#D9822B", 2.4, 3.4), (sv, "#3B5F9E", 1.0, 2.0)):   # futuro sotto, storico sopra e piu sottile: sugli assi costanti si vedono entrambi
                vv = np.r_[v, v[:1]]
                ax.plot(ang_c, vv, color=col, linewidth=lw, marker="o", markersize=ms)
                if np.isfinite(v).all():
                    ax.fill(ang_c, vv, color=col, alpha=0.12)
            princ, _, sotto = tit.partition(" (")       # «Area di studio (media pesata per area)» -> titolo breve + sottotitolo piccolo
            ax.set_title(princ, fontsize=F.FS["pannello"], pad=59 if sotto else 46)   # sopra le etichette degli assi in alto (fino a 3 righe)
            if sotto:
                ax.annotate(sotto.rstrip(")"), (0.5, 1.0), xycoords="axes fraction", xytext=(0, 44), textcoords="offset points",
                            ha="center", va="bottom", fontsize=F.FS["nota"], color=GRIGIO_ND, annotation_clip=False)
        handles = [Line2D([0], [0], color="#3B5F9E", linewidth=1.0), Line2D([0], [0], color="#D9822B", linewidth=2.4), Line2D([0], [0], color="#B03030", linestyle="--", linewidth=1.0)]
        fig.legend(handles, ["Storico", "Futuro", "Punteggio 1 (limite alto del range)"], loc="lower center", bbox_to_anchor=(0.5, (h_nota - 0.8) / alt), ncol=3,
                   fontsize=F.FS["legenda"], frameon=False)
        fig.text(0.5, 0.15 / alt, nota, ha="center", va="bottom", fontsize=F.FS["nota"])
        problemi = controlla_etichette(fig, etichette)
        fig._edh_meta = dict(problemi_etichette=len(problemi), tipo="radar_adattamento", titolo="Criticità per l'adattamento: storico e futuro", assi=[a["breve"] for a in ASSI],
                             pannelli=[t for t, _, _ in gr], vmax=vmax, pagina=gi + 1, pagine=len(gruppi))
        risultati.append((fig, [t for t, _, _ in gr]))
    return risultati


# ---------------------------------------------------------------------------------------------------- documento
def paragrafi_sintesi(ha_rischio=True):
    """Paragrafi d'apertura della sintesi esecutiva nell'ottica dell'adattamento (testo fisso)."""
    import edh_bibliografia as B
    N = B.numerazione([])
    c = lambda *k: "[" + ", ".join(N[x] for x in k) + "]"
    s = [f"Il report raccoglie gli elementi per l'adattamento ai cambiamenti climatici dell'area: quali pericoli climatici crescono, dove si concentrano popolazione e funzioni sensibili, "
         f"quali caratteri del luogo (suolo impermeabile, poco verde, popolazione anziana) aumentano la vulnerabilità e quali famiglie di interventi rispondono a queste criticità. "
         f"Segue il percorso dell'Appendice A della Tassonomia UE {c('n_tass_del', 'n_tass_app')}: esame dei pericoli (tabella dei pericoli dell'elenco UE), "
         f"valutazione del rischio e della vulnerabilità (criticità per zona) e prima valutazione delle soluzioni di adattamento (famiglie d'intervento). "
         f"Le famiglie d'intervento rimandano alla banca dati delle azioni del PNACC {c('n_pnacc', 'n_pnacc_az')}."]
    if not ha_rischio:
        s.append("In questa elaborazione le criticità per zona non sono calcolate: restano gli indicatori di pericolo e la tabella dei pericoli dell'elenco UE.")
    return s


def sintesi_esecutiva(risk=None, zones=None, sentinel=None):
    """Paragrafi della sintesi esecutiva nell'ottica dell'adattamento: cornice (PNACC, Appendice A) e, con il rischio, gli assi d'area con valore futuro
    piu alto e con aumento maggiore e le famiglie d'intervento corrispondenti (regole fisse sui valori, nessun modello linguistico)."""
    import edh_bibliografia as B
    N = B.numerazione([])
    c = lambda *k: "[" + ", ".join(N[x] for x in k) + "]"
    out = [f"Il report è orientato all'adattamento ai cambiamenti climatici: individua le criticità dell'area e indica famiglie di interventi da approfondire nel progetto, "
           f"secondo il PNACC {c('n_pnacc')} e i passi dell'Appendice A della Tassonomia UE {c('n_tass_del', 'n_tass_app')}. Il rischio (pericolo × esposizione × vulnerabilità) è lo strumento di calcolo."]
    if risk is None or len(risk) == 0:
        out.append("Criticità per zona non calcolate in questa elaborazione: restano gli indicatori di pericolo e la tabella dei pericoli dell'elenco UE.")
        return out
    sto, fut = valori_assi(risk, zones, sentinel)
    sa, fa = valori_area(sto, fut, pesi_area(risk))
    nomi = {a["chiave"]: a["breve"] for a in ASSI}
    f = fa.dropna()
    top = f[f > 0].sort_values(ascending=False).index[:N_EVIDENZA]
    d = (fa - sa)[[k for k in fa.index if k in PER_PERIODO]].dropna()
    cr = d[d > 0.005].sort_values(ascending=False).index[:N_EVIDENZA]
    if len(top):
        out.append("Criticità d'area con valore futuro più alto: " + ", ".join(f"{nomi[k].lower()} ({_fmt(fa[k])})" for k in top) + "."
                   + (" Aumenti maggiori tra storico e futuro: " + ", ".join(f"{nomi[k].lower()} ({_fmt_d(d[k])})" for k in cr) + "." if len(cr) else ""))
        fam = []
        for k in list(top) + [k for k in cr if k not in top]:
            for x in INTERVENTI[k][0]:
                if x not in fam:
                    fam.append(x)
        out.append("Famiglie d'intervento da approfondire (indicazioni orientative di screening, non progettuali): " + "; ".join(fam[:6]) + ". Dettaglio e codici PNACC nella tabella «Criticità e famiglie d'intervento».")
    cc = conteggio_copertura()
    out.append(f"Pericoli dell'elenco UE: {cc[COPERTO]} coperti, {cc[PARZIALE]} parzialmente coperti, {cc[NON_COPERTO]} non coperti su {sum(cc.values())} (alluvioni fluviali e costiere, frane, innalzamento del mare, incendi e altri vanno valutati a parte).")
    return out


def _cella(cell, testo, sfondo=None, size=7, bold=False):
    import edh_report_riepilogo as RP
    from docx.shared import Pt, RGBColor
    import edh_report as R
    cell.text = ""
    r = cell.paragraphs[0].add_run(testo)
    r.font.size = Pt(size)
    r.bold = bold
    if sfondo:
        R._shade(cell, sfondo)
    r.font.color.rgb = RGBColor.from_string(RP.colore_testo(sfondo) if sfondo else "000000")


def _tabella(doc, df, larghezze, intestazione="DDE6F0", colore_riga=None, size=7):
    from docx.shared import Cm
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    import edh_report as R
    import edh_report_riepilogo as RP
    cols = [c for c in df.columns if not str(c).startswith("_")]
    t = doc.add_table(rows=1, cols=len(cols))
    t.style = "Table Grid"
    RP._imbottitura(t)
    for j, c in enumerate(cols):
        _cella(t.rows[0].cells[j], str(c), intestazione, size=size, bold=True)
    for _, r in df.iterrows():
        cells = t.add_row().cells
        sf = colore_riga(r) if colore_riga else None
        for j, c in enumerate(cols):
            _cella(cells[j], str(r[c]), sf if isinstance(sf, str) else (sf or {}).get(c), size=size, bold=bool(c == cols[0] and r.get("Evidenza")))
            if j > 0 and R._NUMERICO.match(str(r[c])):     # numeri (e «n.d.») a destra come in edh_report._table; testi a sinistra
                cells[j].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
    t.autofit = False                      # larghezze rispettate anche da LibreOffice (come edh_report._table)
    for j, w in enumerate(larghezze):
        t.columns[j].width = Cm(w)
    for row in t.rows:
        for j, w in enumerate(larghezze):
            row.cells[j].width = Cm(w)
    return t


def add_section(doc, risk=None, zones=None, png_dir=None, dpi=150, state=None, sentinel=None):
    """Aggiunge «Criticità e indirizzi per l'adattamento: quadro iniziale» (titolo non numerato, dopo la valutazione riassuntiva): testo, radar ampliato,
    tabella «Criticità e famiglie d'intervento» e tabella dei pericoli dell'elenco UE. Senza rischio restano testo e tabella dei pericoli.
    Ritorna un dict con le tabelle e i percorsi dei PNG (per i test)."""
    from docx.shared import Pt
    import edh_figure as F
    import edh_report_riepilogo as RP
    import edh_report as R
    ha = risk is not None and len(risk) > 0
    doc.add_heading(TITOLO_SINTESI, 1)
    for s in paragrafi_sintesi(ha):
        doc.add_paragraph(s).runs[0].font.size = Pt(9.5)
    out = {"png": [], "interventi": None, "pericoli": tabella_pericoli_ue()}
    if ha:
        sto, fut = valori_assi(risk, zones, sentinel)
        sto_a, fut_a = valori_area(sto, fut, pesi_area(risk))
        out.update(storico=sto, futuro=fut, storico_area=sto_a, futuro_area=fut_a)
        pann = pannelli(risk, sto, fut, sto_a, fut_a)
        RP._titoletto(doc, "Radar delle criticità: storico e futuro")
        base = Path(png_dir) if png_dir else Path(RP.doc_tmp())
        base.mkdir(parents=True, exist_ok=True)
        for i, (fig, tit) in enumerate(figure_radar(pann, dpi=dpi)):
            p_ = F.salva(fig, base / f"radar_adattamento_{i + 1}.png", dpi, fig._edh_meta)
            out["png"].append(p_)
            F.inserisci(doc, p_)
            if state is not None:
                R._caption(doc, state, "Radar delle criticità per l'adattamento (storico e futuro): " + "; ".join(tit) + ".")
        nd = [a["breve"] for a in ASSI if not np.isfinite(fut_a.get(a["chiave"], np.nan)) and a["chiave"] != "suhi"]
        RP._nota(doc, (f"Zone con radar proprio: le prime {min(MAX_ZONE_RADAR, len(risk))} per rischio futuro su {len(risk)}. " if len(risk) > MAX_ZONE_RADAR else "")
                 + "Valori d'area: media pesata per area delle zone con dato. L'isola di calore da satellite è un'anomalia rispetto alla media d'area: compare solo per zona. "
                 + (f"Assi senza dato in questa elaborazione: {', '.join(nd)}." if nd else "Tutti gli assi hanno almeno un dato."))
        tab = tabella_interventi(sto_a, fut_a)
        out["interventi"] = tab
        RP._titoletto(doc, "Criticità e famiglie d'intervento (valori d'area)")
        _tabella(doc, tab, [3.0, 1.1, 1.1, 1.55, 1.85, 4.2, 3.8], colore_riga=lambda r: "FCE4D6" if r["Evidenza"] else None)
        RP._nota(doc, "Indicazioni orientative di screening, non progettuali: le famiglie d'intervento vanno verificate sul sito e con il progetto. "
                      "In evidenza gli assi con valore futuro più alto o con aumento maggiore. «costante»: componente uguale nei due periodi (storico = futuro). "
                      f"Codici: banca dati delle azioni del PNACC, Allegato IV ({URL_PNACC_AZIONI}); dove il database non ha un'azione specifica la tabella lo dichiara.")
    RP._titoletto(doc, "Pericoli dell'elenco UE: coperti / parzialmente / non coperti")
    cc = conteggio_copertura()
    _tabella(doc, out["pericoli"], [1.3, 1.6, 4.6, 1.8, 7.3], colore_riga=lambda r: {"Copertura": COLORI_COPERTURA[r["Copertura"]]}, size=6.5)
    RP._nota(doc, f"Elenco dei pericoli della sezione II dell'Appendice A (criteri generici DNSH per l'adattamento, regolamento delegato (UE) 2021/2139; {URL_APPENDICE_A}). "
                  f"Il progetto ne copre {cc[COPERTO]}, parzialmente {cc[PARZIALE]}, non ne copre {cc[NON_COPERTO]} su {sum(cc.values())}: "
                  "i pericoli non coperti vanno valutati con studi specifici (per esempio piani di gestione del rischio di alluvioni e frane, studi costieri e sugli incendi).")
    doc.add_page_break()
    return out


def aggiungi(doc, risk=None, zones=None, png_dir=None, dpi=150, state=None, sentinel=None):
    """Come add_section, ma un errore non interrompe il report: lo dichiara in un paragrafo e avvisa."""
    import warnings
    try:
        return add_section(doc, risk, zones, png_dir=png_dir, dpi=dpi, state=state, sentinel=sentinel)
    except Exception as e:
        warnings.warn(f"quadro dell'adattamento non generato: {e}")
        doc.add_paragraph(f"Quadro iniziale dell'adattamento non generato ({type(e).__name__}: {e}).")
        return None


def aggiorna_manifest(outdir, titolo, report_path=None):
    """Aggiunge al manifest (pipeline_manifest.json, se esiste) la chiave «report» con titolo e cornice; le altre chiavi restano invariate.
    Ritorna True se il manifest e stato aggiornato."""
    import json
    if not outdir:
        return False
    p = Path(outdir) / "pipeline_manifest.json"
    if not p.exists():
        return False
    try:
        man = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return False
    man["report"] = {"titolo": titolo, "cornice": "adattamento ai cambiamenti climatici (PNACC; Appendice A del regolamento delegato (UE) 2021/2139)",
                     "metodo": "rischio = pericolo x esposizione x vulnerabilita (schema IPCC)", "file": Path(report_path).name if report_path else None}
    import edh_metadata as MD
    MD.write_json_atomic(p, man)
    return True
