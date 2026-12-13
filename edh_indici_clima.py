# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Indici climatici classici su xarray: variabili bioclimatiche BIO1-BIO19, indice di aridità di De Martonne, pluviofattore di Lang,
quoziente pluviotermico di Emberger (con le classi), precipitazione stagionale e regime pluviometrico, indici mensili (medie e totali
di temperatura e precipitazione, conteggi ETCCDI mensili) e bootstrap di Zhang et al. 2005 per gli indici a percentile nella base.

Ingressi come edh_indici_nuovi: DataArray giornalieri contigui con dimensione "time" (tx, tn in degC, rr in mm/giorno); altre dimensioni
conservate. Non modifica gli indicatori esistenti.

Fonti primarie (lette il 13/12/2026):
- BIO1-BIO19: O'Donnell M.S., Ignizio D.A. 2012, Bioclimatic predictors for supporting ecological applications in the conterminous
  United States, USGS Data Series 691, pp. 4-9, https://pubs.usgs.gov/ds/691/ds691.pdf (https://doi.org/10.3133/ds691); definizioni
  WorldClim/ANUCLIM: https://www.worldclim.org/data/bioclim.html.
  Tmedia mensile = (media mensile di Tmax + media mensile di Tmin)/2; trimestre = 3 mesi consecutivi; BIO4 = deviazione standard
  (di popolazione) delle 12 Tmedia mensili, qui in degC SENZA il fattore 100 di WorldClim (come O'Donnell e Ignizio); BIO15 = CV con
  denominatore 1 + media mensile (O'Donnell e Ignizio, per evitare la divisione per zero), in %.
- De Martonne 1926 (La Météorologie 2:449-458): I = P/(T + 10), P in mm/anno, T in degC; classi estese di Baltas 2007
  (https://pmc.ncbi.nlm.nih.gov/articles/PMC4681802/, https://link.springer.com/content/pdf/10.1007/s13201-018-0868-6.pdf).
- Lang 1920: R = P/T (pluviofattore), classi da 0-20 a > 160
  (https://jurnalalse.iuls.ro/the-influence-of-climatic-conditions-on-the-occurrence-of-large-forest-fires-a-case-study-of-stara-planina-nature-park-in-2007-and-2019/).
- Emberger 1930/1955: Q2 = 2000 P / (M^2 - m^2) con M, m in kelvin (M = massima media del mese più caldo, m = minima media del mese più
  freddo; https://www.encyclopedie-environnement.org/en/zoom/the-emberger-index/); classi per il solo Q2 (> 90 umido, 50-90 subumido,
  30-50 semiarido, < 30 arido; https://www.pik-potsdam.de/~lasch/Dokumente/climatic_indices.docx). Il climagramma completo di Emberger
  (Q2 contro m) NON è riprodotto: la variante invernale da m è solo testuale.
- Regime pluviometrico: sigla delle stagioni (I, P, E, A) in ordine decrescente di precipitazione (Rapetti e Vittorini,
  https://www.bsgi.it/index.php/bsgi/article/download/6474/5792; tipi: http://www.stsn.it/AttiA1989/piccini-pranzini/rapetti-vittorini.pdf,
  https://www.regione.piemonte.it/web/sites/default/files/media/documenti/2018-11/ib01.pdf).
- ETCCDI mensili (TXx, TNx, TXn, TNn, DTR, Rx1day, Rx5day, TX10p, TX90p, TN10p, TN90p): https://etccdi.pacificclimate.org/list_27_indices.shtml.
- Bootstrap: Zhang X., Hegerl G., Zwiers F.W., Kenyon J. 2005, J. Climate 18:1641-1651, https://doi.org/10.1175/JCLI3366.1.

Limiti dichiarati:
- Le finestre della pipeline sono brevi (anche meno di 30 anni) e il periodo di base è dinamico (edh_indici_nuovi.risolvi_base): le classi
  climatiche (De Martonne, Lang, Emberger, regime) sono calcolate sulla climatologia mensile della finestra, non su normali trentennali.
- Le classi sono assegnate alla climatologia della finestra (medie mensili sugli anni della finestra, poi indice e classe), mai come media
  delle classi annuali; gli indici annuali sono invece calcolati anno per anno e la loro media non coincide con l'indice della climatologia.
- Trimestri dell'anno j: possono attraversare il capodanno usando i mesi di gennaio-febbraio dell'anno j+1; nell'ultimo anno della serie si
  riavvolgono sullo stesso anno (O'Donnell e Ignizio 2012). A parità, vale il primo trimestre in ordine di calendario.
- Inverno meteorologico DJF con il dicembre dell'anno precedente: nel primo anno della serie P_inverno è NaN.
- Medie mensili con i giorni disponibili (nessuna soglia di completezza); un mese senza dati rende NaN gli indici che lo usano.
- Bootstrap solo per TX10p, TX90p, TN10p, TN90p (annuali e mensili) e solo quando la serie è anche quella delle soglie; WSDI, CSDI,
  R95pTOT, R99pTOT, EHF e Lancet restano senza bootstrap. Costo n(n-1) calcoli delle soglie per una base di n anni.
"""
import warnings

import numpy as np
import pandas as pd
import xarray as xr

STAGIONI = {"I": (12, 1, 2), "P": (3, 4, 5), "E": (6, 7, 8), "A": (9, 10, 11)}
NOMI_STAGIONI = {"I": "inverno", "P": "primavera", "E": "estate", "A": "autunno"}

DE_MARTONNE_CLASSI = ("arido", "semiarido", "mediterraneo", "semiumido", "umido", "molto umido", "estremamente umido")
DE_MARTONNE_LIMITI = (10.0, 20.0, 24.0, 28.0, 35.0, 55.0)   # 55 appartiene a «molto umido» (Baltas 2007: 35-55; > 55)
LANG_CLASSI = ("desertico (arido)", "semidesertico (arido)", "steppa e savana (semiarido)", "semiumido (foreste basse)",
               "umido (foreste alte)", "perumido")
LANG_LIMITI = (20.0, 40.0, 60.0, 100.0, 160.0)
EMBERGER_CLASSI = ("arido", "semiarido", "subumido", "umido")
EMBERGER_LIMITI = (30.0, 50.0, 90.0)
EMBERGER_INVERNO = ((-3.0, "inverno molto freddo"), (0.0, "inverno freddo"), (3.0, "inverno fresco"), (7.0, "inverno temperato"),
                    (10.0, "inverno caldo"), (np.inf, "inverno molto caldo"))
REGIME_TIPI = {"IAPE": "mediterraneo", "AIPE": "submediterraneo", "APIE": "sublitoraneo", "PAIE": "prealpino", "PAEI": "prealpino",
               "APEI": "subalpino", "AEPI": "subcontinentale", "EAPI": "continentale"}
REGIME_CLASSI = ("mediterraneo", "submediterraneo", "sublitoraneo", "prealpino", "subalpino", "subcontinentale", "continentale", "altro")
KELVIN = 273.15

FONTI = {
    "bioclima": ("https://pubs.usgs.gov/ds/691/ds691.pdf", "https://www.worldclim.org/data/bioclim.html"),
    "demartonne": ("https://documents1.worldbank.org/curated/en/773251467988925009/pdf/SWP3000Program00production0analysis.pdf",
                   "https://pmc.ncbi.nlm.nih.gov/articles/PMC4681802/"),
    "lang": ("https://jurnalalse.iuls.ro/the-influence-of-climatic-conditions-on-the-occurrence-of-large-forest-fires-a-case-study-of-stara-planina-nature-park-in-2007-and-2019/",
             "https://www.unccd.int/sites/default/files/2024-12/aridity_report.pdf"),
    "emberger": ("https://www.encyclopedie-environnement.org/en/zoom/the-emberger-index/", "https://www.pik-potsdam.de/~lasch/Dokumente/climatic_indices.docx"),
    "regime": ("https://www.bsgi.it/index.php/bsgi/article/download/6474/5792", "http://www.stsn.it/AttiA1989/piccini-pranzini/rapetti-vittorini.pdf"),
    "etccdi": ("https://etccdi.pacificclimate.org/list_27_indices.shtml",),
    "bootstrap": ("https://doi.org/10.1175/JCLI3366.1",),
}

# ---------------------------------------------------------------------------------------------------------------------------------
# Etichette (unità con la convenzione di edh_indici_nuovi)
# ---------------------------------------------------------------------------------------------------------------------------------
_BIO = {
    "BIO1": ("Temperatura media annua (media delle 12 temperature medie mensili)", "temperatura media annua", "degC",
             "Media delle 12 temperature medie mensili, con Tmedia mensile = (media di Tmax + media di Tmin)/2."),
    "BIO2": ("Escursione diurna media (media dei 12 mesi di massima − minima)", "escursione diurna media", "degC",
             "Media dei 12 valori mensili di (media di Tmax − media di Tmin)."),
    "BIO3": ("Isotermalità (100 × escursione diurna media / escursione termica annua)", "isotermalità", "%",
             "Rapporto tra escursione diurna media ed escursione termica annua, per 100."),
    "BIO4": ("Stagionalità della temperatura (deviazione standard delle temperature medie mensili)", "stagionalità della temperatura", "degC",
             "Deviazione standard di popolazione delle 12 temperature medie mensili, senza il fattore 100 di WorldClim."),
    "BIO5": ("Temperatura massima del mese più caldo (media mensile delle massime più alta)", "Tmax del mese più caldo", "degC",
             "Massimo delle 12 medie mensili della temperatura massima."),
    "BIO6": ("Temperatura minima del mese più freddo (media mensile delle minime più bassa)", "Tmin del mese più freddo", "degC",
             "Minimo delle 12 medie mensili della temperatura minima."),
    "BIO7": ("Escursione termica annua (massima del mese più caldo − minima del più freddo)", "escursione termica annua", "degC",
             "Differenza tra la temperatura massima del mese più caldo e la minima del mese più freddo."),
    "BIO8": ("Temperatura media del trimestre più piovoso", "temperatura del trimestre più piovoso", "degC",
             "Media delle temperature medie mensili dei 3 mesi consecutivi con la precipitazione più alta."),
    "BIO9": ("Temperatura media del trimestre più secco", "temperatura del trimestre più secco", "degC",
             "Media delle temperature medie mensili dei 3 mesi consecutivi con la precipitazione più bassa."),
    "BIO10": ("Temperatura media del trimestre più caldo", "temperatura del trimestre più caldo", "degC",
              "Media delle temperature medie mensili dei 3 mesi consecutivi più caldi."),
    "BIO11": ("Temperatura media del trimestre più freddo", "temperatura del trimestre più freddo", "degC",
              "Media delle temperature medie mensili dei 3 mesi consecutivi più freddi."),
    "BIO12": ("Precipitazione annua (somma delle 12 precipitazioni mensili)", "precipitazione annua", "mm",
              "Somma delle precipitazioni dei 12 mesi."),
    "BIO13": ("Precipitazione del mese più piovoso", "precipitazione del mese più piovoso", "mm",
              "Massimo delle 12 precipitazioni mensili."),
    "BIO14": ("Precipitazione del mese più secco", "precipitazione del mese più secco", "mm",
              "Minimo delle 12 precipitazioni mensili."),
    "BIO15": ("Stagionalità della precipitazione (coefficiente di variazione delle precipitazioni mensili)", "stagionalità della precipitazione", "%",
              "Deviazione standard delle 12 precipitazioni mensili divisa per (1 + precipitazione mensile media), per 100."),
    "BIO16": ("Precipitazione del trimestre più piovoso", "precipitazione del trimestre più piovoso", "mm",
              "Somma delle precipitazioni dei 3 mesi consecutivi più piovosi."),
    "BIO17": ("Precipitazione del trimestre più secco", "precipitazione del trimestre più secco", "mm",
              "Somma delle precipitazioni dei 3 mesi consecutivi più secchi."),
    "BIO18": ("Precipitazione del trimestre più caldo", "precipitazione del trimestre più caldo", "mm",
              "Somma delle precipitazioni dei 3 mesi consecutivi più caldi."),
    "BIO19": ("Precipitazione del trimestre più freddo", "precipitazione del trimestre più freddo", "mm",
              "Somma delle precipitazioni dei 3 mesi consecutivi più freddi."),
}
_ALTRI = {
    "demartonne": ("Indice di aridità di De Martonne (P/(T + 10))", "Indice di De Martonne", "mm/degC",
                   "Precipitazione annua divisa per la temperatura media annua più 10 °C (De Martonne 1926)."),
    "lang": ("Pluviofattore di Lang (P/T)", "Pluviofattore di Lang", "mm/degC",
             "Precipitazione annua divisa per la temperatura media annua (Lang 1920); non definito con temperatura media non positiva."),
    "emberger_q2": ("Quoziente pluviotermico di Emberger (Q2)", "Quoziente di Emberger (Q2)", "",
                    "2000 per la precipitazione annua diviso per (M² − m²), con M e m in kelvin: Tmax media del mese più caldo e Tmin media del mese più freddo."),
    "P_inverno": ("Precipitazione invernale (dicembre dell'anno precedente, gennaio e febbraio)", "precipitazione invernale", "mm",
                  "Somma delle precipitazioni di dicembre dell'anno precedente, gennaio e febbraio (inverno meteorologico)."),
    "P_primavera": ("Precipitazione primaverile (marzo-maggio)", "precipitazione primaverile", "mm",
                    "Somma delle precipitazioni di marzo, aprile e maggio."),
    "P_estate": ("Precipitazione estiva (giugno-agosto)", "precipitazione estiva", "mm",
                 "Somma delle precipitazioni di giugno, luglio e agosto."),
    "P_autunno": ("Precipitazione autunnale (settembre-novembre)", "precipitazione autunnale", "mm",
                  "Somma delle precipitazioni di settembre, ottobre e novembre."),
}
ETICHETTE = {k: (f"{k}: {v[0][0].lower()}{v[0][1:]}" if k.startswith("BIO") else v[0]) for k, v in {**_BIO, **_ALTRI}.items()}
NOMI_BREVI = {k: (f"{k}: {v[1]}" if k.startswith("BIO") else v[1][0].upper() + v[1][1:]) for k, v in {**_BIO, **_ALTRI}.items()}
UNITA = {k: v[2] for k, v in {**_BIO, **_ALTRI}.items()}
DESCRIZIONI = {k: v[3] for k, v in {**_BIO, **_ALTRI}.items()}
FAMIGLIA = {**{k: "bioclima" for k in _BIO}, "demartonne": "aridita_classica", "lang": "aridita_classica", "emberger_q2": "aridita_classica",
            "P_inverno": "stagioni", "P_primavera": "stagioni", "P_estate": "stagioni", "P_autunno": "stagioni"}
FAMIGLIE = ("bioclima", "aridita_classica", "stagioni")

# classi sulla climatologia di finestra (variabili derivate del report e della mappa 7b, non colonne dei dataset annuali)
CLASSI_DERIVATE = {
    "demartonne_class": ("Classe di aridità di De Martonne (sulla climatologia mensile della finestra)", DE_MARTONNE_CLASSI, "demartonne"),
    "lang_class": ("Classe del pluviofattore di Lang (sulla climatologia mensile della finestra)", LANG_CLASSI, "lang"),
    "emberger_class": ("Classe bioclimatica di Emberger per il solo Q2 (sulla climatologia mensile della finestra)", EMBERGER_CLASSI, "emberger_q2"),
    "regime_pluviometrico": ("Regime pluviometrico (stagioni in ordine decrescente di precipitazione, sulla climatologia della finestra)", REGIME_CLASSI, None),
}

# indici mensili (dimensioni year, month): dataset separati ind_h_mensili / ind_f_mensili
MENSILI = {
    "tm": ("Temperatura media mensile ((media di Tmax + media di Tmin)/2)", "degC"),
    "tx": ("Media mensile della temperatura massima", "degC"),
    "tn": ("Media mensile della temperatura minima", "degC"),
    "pr": ("Precipitazione totale mensile", "mm"),
    "TXx": ("Massimo mensile della temperatura massima (TXx)", "degC"),
    "TNx": ("Massimo mensile della temperatura minima (TNx)", "degC"),
    "TXn": ("Minimo mensile della temperatura massima (TXn)", "degC"),
    "TNn": ("Minimo mensile della temperatura minima (TNn)", "degC"),
    "DTR": ("Escursione termica giornaliera media del mese (DTR)", "degC"),
    "Rx1day": ("Precipitazione massima in 1 giorno nel mese (Rx1day)", "mm"),
    "Rx5day": ("Precipitazione massima in 5 giorni consecutivi nel mese (Rx5day)", "mm"),
    "TX10p": ("Giorni freddi del mese (% giorni con Tmax sotto il 10° percentile di calendario)", "%"),
    "TX90p": ("Giorni caldi del mese (% giorni con Tmax sopra il 90° percentile di calendario)", "%"),
    "TN10p": ("Notti fredde del mese (% giorni con Tmin sotto il 10° percentile di calendario)", "%"),
    "TN90p": ("Notti calde del mese (% giorni con Tmin sopra il 90° percentile di calendario)", "%"),
}
NOMI_MESI = ("gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre")
PERCENTILI = {"TX10p": ("tx", 0.1, "<"), "TX90p": ("tx", 0.9, ">"), "TN10p": ("tn", 0.1, "<"), "TN90p": ("tn", 0.9, ">")}


def _N():
    import edh_indici_nuovi as N   # import tardivo: edh_indici_nuovi importa questo modulo
    return N


# ---------------------------------------------------------------------------------------------------------------------------------
# Aggregazione mensile
# ---------------------------------------------------------------------------------------------------------------------------------
def _per_mese(x, metodo):
    """DataArray (year, month, ...) dall'aggregazione `metodo` ('mean', 'sum', 'max', 'min') dei giorni di ogni mese; mesi senza dati NaN.
    La somma richiede almeno un valore (min_count=1). Tutti gli anni della serie, mesi 1..12."""
    N = _N()
    anno, mese = N._componenti(x["time"])[:2]
    chiave = xr.DataArray(anno * 100 + mese, dims="time", coords={"time": x["time"]}, name="am")
    g = x.groupby(chiave)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)
        r = g.sum("time", min_count=1) if metodo == "sum" else getattr(g, metodo)("time")
    am = r["am"].values
    r = r.assign_coords(year=("am", am // 100), month=("am", am % 100)).set_index(am=["year", "month"]).unstack("am")
    anni = np.unique(anno)
    return r.reindex(year=anni, month=np.arange(1, 13))


def medie_mensili(tx, tn, rr=None):
    """Dataset (year, month): tx e tn = medie mensili di Tmax e Tmin, tm = (tx + tn)/2 (O'Donnell e Ignizio 2012), pr = totale mensile."""
    out = xr.Dataset({"tx": _per_mese(tx, "mean"), "tn": _per_mese(tn, "mean")})
    out["tm"] = (out["tx"] + out["tn"]) / 2
    if rr is not None:
        out["pr"] = _per_mese(rr, "sum")
    return out


# ---------------------------------------------------------------------------------------------------------------------------------
# BIO1-BIO19
# ---------------------------------------------------------------------------------------------------------------------------------
def _trimestri(a, prossimo):
    """Somme mobili su 3 mesi consecutivi: a e prossimo (anno successivo, o None) hanno l'asse dei mesi in ultima posizione.
    Trimestre k = mesi k, k+1, k+2 (k = 0..11); se manca l'anno successivo i mesi si riavvolgono sullo stesso anno."""
    seg = np.concatenate([a, (a if prossimo is None else prossimo)[..., :2]], axis=-1)
    return seg[..., 0:12] + seg[..., 1:13] + seg[..., 2:14]


def _scegli(chiave, valore, funzione):
    """Valore del trimestre dove `chiave` ha il massimo (funzione=np.argmax) o il minimo; NaN se un trimestre della chiave o del valore manca."""
    ok = np.isfinite(chiave).all(-1) & np.isfinite(valore).all(-1)
    k = funzione(np.where(np.isfinite(chiave), chiave, 0.0), axis=-1)
    v = np.take_along_axis(valore, k[..., None], axis=-1)[..., 0]
    return np.where(ok, v, np.nan)


def bioclim(mens):
    """Dataset annuale BIO1-BIO19 dal Dataset mensile (year, month) di medie_mensili (servono tx, tn, tm, pr).
    Ogni anno usa i suoi 12 mesi; i trimestri sono come in _trimestri. Un mese mancante rende NaN le variabili che lo usano."""
    m = mens.transpose("year", ..., "month")
    tx, tn, tm, pr = (m[v].values.astype(float) for v in ("tx", "tn", "tm", "pr"))
    dims = tuple(d for d in m["tm"].dims if d != "month")
    coords = {k: v for k, v in m.coords.items() if k != "month" and set(v.dims) <= set(dims)}
    ny = tm.shape[0]
    q_t = np.stack([_trimestri(tm[i], tm[i + 1] if i + 1 < ny else None) / 3.0 for i in range(ny)])
    q_p = np.stack([_trimestri(pr[i], pr[i + 1] if i + 1 < ny else None) for i in range(ny)])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)
        tutti = lambda a: np.isfinite(a).all(-1)
        b = {}
        b["BIO1"] = np.where(tutti(tm), tm.mean(-1), np.nan)
        b["BIO2"] = np.where(tutti(tx - tn), (tx - tn).mean(-1), np.nan)
        b["BIO5"] = np.where(tutti(tx), tx.max(-1), np.nan)
        b["BIO6"] = np.where(tutti(tn), tn.min(-1), np.nan)
        b["BIO7"] = b["BIO5"] - b["BIO6"]
        b["BIO3"] = np.where(b["BIO7"] > 0, 100.0 * b["BIO2"] / b["BIO7"], np.nan)
        b["BIO4"] = np.where(tutti(tm), tm.std(-1, ddof=0), np.nan)
        b["BIO8"] = _scegli(q_p, q_t, np.argmax)
        b["BIO9"] = _scegli(q_p, q_t, np.argmin)
        b["BIO10"] = _scegli(q_t, q_t, np.argmax)
        b["BIO11"] = _scegli(q_t, q_t, np.argmin)
        b["BIO12"] = np.where(tutti(pr), pr.sum(-1), np.nan)
        b["BIO13"] = np.where(tutti(pr), pr.max(-1), np.nan)
        b["BIO14"] = np.where(tutti(pr), pr.min(-1), np.nan)
        b["BIO15"] = np.where(tutti(pr), 100.0 * pr.std(-1, ddof=0) / (1.0 + b["BIO12"] / 12.0), np.nan)
        b["BIO16"] = _scegli(q_p, q_p, np.argmax)
        b["BIO17"] = _scegli(q_p, q_p, np.argmin)
        b["BIO18"] = _scegli(q_t, q_p, np.argmax)
        b["BIO19"] = _scegli(q_t, q_p, np.argmin)
    out = xr.Dataset({k: xr.DataArray(b[k], dims=dims, coords=coords) for k in _BIO})
    return out


def bioclim_climatologia(clim):
    """BIO1-BIO19 su una climatologia mensile (dimensione month, senza year; per esempio la media degli anni di una finestra):
    i trimestri si riavvolgono sull'anno climatologico (dicembre-gennaio-febbraio è un trimestre)."""
    return bioclim(clim.expand_dims(year=[0])).isel(year=0, drop=True)


# ---------------------------------------------------------------------------------------------------------------------------------
# Aridità classica e classi
# ---------------------------------------------------------------------------------------------------------------------------------
def _xa(v):
    return v if isinstance(v, xr.DataArray) else xr.DataArray(np.asarray(v, dtype=float))


def de_martonne(p, t):
    """I = P/(T + 10) (P in mm, T in degC); NaN se T <= -10 (indice non definito)."""
    p, t = _xa(p), _xa(t)
    return (p / (t + 10.0)).where(t > -10.0)


def lang(p, t):
    """R = P/T (P in mm, T in degC); NaN se T <= 0 (non definito per climi con temperatura media non positiva)."""
    p, t = _xa(p), _xa(t)
    return (p / t).where(t > 0.0)


def emberger(p, tmax_caldo, tmin_freddo):
    """Q2 = 2000 P / ((M + 273.15)^2 - (m + 273.15)^2); M, m in degC (BIO5 e BIO6). NaN se M <= m."""
    p, M, mm = _xa(p), _xa(tmax_caldo), _xa(tmin_freddo)
    return (2000.0 * p / ((M + KELVIN) ** 2 - (mm + KELVIN) ** 2)).where(M > mm)


def _classe(v, limiti, ultimo_incluso=False):
    a = _xa(v)
    lim = list(limiti)
    c = sum((a >= x).astype(float) for x in (lim[:-1] if ultimo_incluso else lim))
    if ultimo_incluso:
        c = c + (a > lim[-1]).astype(float)
    return c.where(a.notnull())


def classe_de_martonne(i):
    """0 arido (< 10), 1 semiarido (10-20), 2 mediterraneo (20-24), 3 semiumido (24-28), 4 umido (28-35), 5 molto umido (35-55, 55 compreso),
    6 estremamente umido (> 55). Limiti inferiori inclusi (Baltas 2007)."""
    return _classe(i, DE_MARTONNE_LIMITI, ultimo_incluso=True)


def classe_lang(r):
    """0 desertico (0-20), 1 semidesertico (20-40), 2 steppa e savana (40-60), 3 semiumido (60-100), 4 umido (100-160), 5 perumido (>= 160)."""
    return _classe(r, LANG_LIMITI)


def classe_emberger(q2):
    """0 arido (< 30), 1 semiarido (30-50), 2 subumido (50-90), 3 umido (>= 90): solo Q2, senza il climagramma."""
    return _classe(q2, EMBERGER_LIMITI)


def variante_invernale(m):
    """Variante termica invernale di Emberger dalla minima media del mese più freddo m (degC), come testo."""
    if m is None or not np.isfinite(m):
        return "non disponibile"
    for lim, nome in EMBERGER_INVERNO:
        if m < lim:
            return nome
    return EMBERGER_INVERNO[-1][1]


# ---------------------------------------------------------------------------------------------------------------------------------
# Stagioni e regime pluviometrico
# ---------------------------------------------------------------------------------------------------------------------------------
def precipitazione_stagionale(mens):
    """Dataset annuale P_inverno (D dell'anno precedente + G + F; NaN nel primo anno), P_primavera, P_estate, P_autunno dal mensile."""
    pr = mens["pr"]
    out = xr.Dataset()
    dic_prec = pr.sel(month=12).shift(year=1)
    out["P_inverno"] = dic_prec + pr.sel(month=1) + pr.sel(month=2)
    for k, nome in (("P", "P_primavera"), ("E", "P_estate"), ("A", "P_autunno")):
        mesi = list(STAGIONI[k])
        out[nome] = pr.sel(month=mesi).sum("month", min_count=3)
    return out.drop_vars("month", errors="ignore")


def sigla_regime(stagionali):
    """Sigla del regime da un dict {"I": P_inverno, "P": ..., "E": ..., "A": ...} (numeri): stagioni in ordine decrescente di precipitazione;
    a parità vale l'ordine I, P, E, A. None se una stagione manca."""
    v = [(k, stagionali[k]) for k in ("I", "P", "E", "A")]
    if any(x is None or not np.isfinite(x) for _, x in v):
        return None
    return "".join(k for k, _ in sorted(v, key=lambda t: -t[1]))


def tipo_regime(sigla):
    """Nome del regime: mediterraneo IAPE, submediterraneo AIPE, sublitoraneo APIE, prealpino PAIE/PAEI, subalpino APEI, subcontinentale AEPI,
    continentale EAPI; ogni altra sigla «altro»."""
    return None if sigla is None else REGIME_TIPI.get(sigla, "altro")


def codice_regime(sigla):
    t = tipo_regime(sigla)
    return np.nan if t is None else float(REGIME_CLASSI.index(t))


def stagionali_climatologia(clim_pr):
    """Totali stagionali da una precipitazione mensile climatologica (dimensione month): inverno = D + G + F dello stesso anno climatologico."""
    return {k: clim_pr.sel(month=list(m)).sum("month", min_count=3) for k, m in STAGIONI.items()}


# ---------------------------------------------------------------------------------------------------------------------------------
# Indici annuali e climatologia di finestra
# ---------------------------------------------------------------------------------------------------------------------------------
def indici_annuali(tx, tn, rr, famiglie=FAMIGLIE):
    """Dataset annuale (year) delle famiglie richieste ('bioclima', 'aridita_classica', 'stagioni'). Senza rr solo BIO1-BIO11 tranne BIO8 e BIO9."""
    mens = medie_mensili(tx, tn, rr)
    out = xr.Dataset()
    if rr is None:
        mens["pr"] = xr.full_like(mens["tm"], np.nan)
    b = bioclim(mens)
    if "bioclima" in famiglie:
        tenere = list(_BIO) if rr is not None else ["BIO1", "BIO2", "BIO3", "BIO4", "BIO5", "BIO6", "BIO7", "BIO10", "BIO11"]
        for k in tenere:
            out[k] = b[k]
    if rr is not None and "aridita_classica" in famiglie:
        out["demartonne"] = de_martonne(b["BIO12"], b["BIO1"])
        out["lang"] = lang(b["BIO12"], b["BIO1"])
        out["emberger_q2"] = emberger(b["BIO12"], b["BIO5"], b["BIO6"])
    if rr is not None and "stagioni" in famiglie:
        st = precipitazione_stagionale(mens)
        for k in st.data_vars:
            out[k] = st[k]
    return out


def climatologia(mens, anni=None):
    """Media degli anni (tutti o `anni`) del Dataset mensile: dimensione month senza year. Le medie ignorano gli anni mancanti di un mese."""
    m = mens if anni is None else mens.sel(year=[a for a in mens["year"].values if int(a) in set(int(x) for x in anni)])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)
        return m.mean("year")


def indici_climatologia(clim):
    """Dataset con BIO1-BIO19, demartonne, lang, emberger_q2, le classi (demartonne_class, lang_class, emberger_class) e il regime
    (regime_pluviometrico, codice in REGIME_CLASSI) calcolati sulla climatologia mensile `clim` (dimensione month; variabili tx, tn, tm, pr)."""
    b = bioclim_climatologia(clim)
    out = b.copy()
    out["demartonne"] = de_martonne(b["BIO12"], b["BIO1"])
    out["lang"] = lang(b["BIO12"], b["BIO1"])
    out["emberger_q2"] = emberger(b["BIO12"], b["BIO5"], b["BIO6"])
    out["demartonne_class"] = classe_de_martonne(out["demartonne"])
    out["lang_class"] = classe_lang(out["lang"])
    out["emberger_class"] = classe_emberger(out["emberger_q2"])
    st = stagionali_climatologia(clim["pr"])
    for k, nome in (("I", "P_inverno"), ("P", "P_primavera"), ("E", "P_estate"), ("A", "P_autunno")):
        out[nome] = st[k]
    pila = np.stack([np.asarray(st[k].values, dtype=float) for k in ("I", "P", "E", "A")], axis=-1)
    cod = np.apply_along_axis(lambda v: codice_regime(sigla_regime(dict(zip("IPEA", v)))), -1, pila.reshape(-1, 4)).reshape(pila.shape[:-1])
    out["regime_pluviometrico"] = xr.DataArray(cod, dims=st["I"].dims, coords={k: v for k, v in st["I"].coords.items() if k != "month"})
    return out


# ---------------------------------------------------------------------------------------------------------------------------------
# Bootstrap di Zhang et al. 2005 e percentuali di superamento
# ---------------------------------------------------------------------------------------------------------------------------------
def frequenza_superamento(x, base, q, op, rif=None, bootstrap=False):
    """Frequenza giornaliera (0..1, NaN dove il dato o la soglia mancano) di superamento della soglia percentile q di calendario
    (finestra di 5 giorni, quantile di tipo 8, come edh_indici_nuovi.soglie_percentile) con op '>' o '<'.
    bootstrap=True (Zhang et al. 2005) e serie uguale a quella delle soglie (rif None o rif is x): per ogni anno j della base, frequenza
    media su i != j dell'indicatore rispetto alle soglie di una base in cui i valori dell'anno j sono sostituiti da quelli dell'anno i
    (allineati per giorno di calendario; un 29 febbraio senza corrispondente è NaN). Fuori dalla base, e se rif è un'altra serie,
    indicatore semplice. Con una base di un solo anno il bootstrap non è possibile e si usa l'indicatore semplice."""
    N = _N()
    N.controlla_giornaliero(x, "serie")
    r = x if rif is None else rif
    soglie = N.soglie_percentile(x, base, q, rif=r)
    thr = N.soglia_su_tempo(soglie, x["time"])
    ok = x.notnull() & thr.notnull()
    f = ((x > thr) if op == ">" else (x < thr)).astype(float).where(ok)
    if not bootstrap or not (rif is None or rif is x):
        return f
    anni_base = list(range(int(base[0]), int(base[1]) + 1))
    if len(anni_base) < 2:
        return f
    rb = N._sel_base(x, base)
    a, dims, coords = N._array(rb)
    a = a.astype(float)
    anno_b = N._componenti(rb["time"])[0]
    chiavi_b = N.giorno_calendario(rb["time"].values)
    pos = {y: np.where(anno_b == y)[0] for y in anni_base}
    mappa = {y: dict(zip(chiavi_b[pos[y]].tolist(), pos[y].tolist())) for y in anni_base}
    fv = f.transpose("time", ...).values.copy()
    anno_x = N._componenti(x["time"])[0]
    for j in anni_base:
        pj = pos[j]
        xj = a[pj]
        somma = np.zeros_like(xj)
        conta = np.zeros_like(xj)
        for i in anni_base:
            if i == j:
                continue
            sost = np.full_like(xj, np.nan)
            for n, k in enumerate(chiavi_b[pj].tolist()):
                s = mappa[i].get(k)
                if s is not None:
                    sost[n] = a[s]
            mod = a.copy()
            mod[pj] = sost
            rm = rb.transpose("time", ...).copy(data=mod)
            sj = N.soglie_percentile(rm, base, q).transpose("giorno_cal", ...).values[chiavi_b[pj] - 1]
            valido = np.isfinite(xj) & np.isfinite(sj)
            with np.errstate(invalid="ignore"):
                c = (xj > sj) if op == ">" else (xj < sj)
            somma += np.where(valido, c, 0.0)
            conta += valido
        with np.errstate(invalid="ignore", divide="ignore"):
            fj = np.where(conta > 0, somma / np.where(conta > 0, conta, 1), np.nan)
        fv[np.where(anno_x == j)[0]] = fj
    res = f.transpose("time", ...).copy(data=fv).transpose(*f.dims)
    res.attrs["bootstrap_zhang_2005"] = f"attivo sugli anni {base[0]}-{base[1]}"
    return res


def percentuale_annua(f):
    """Percentuale annua (year) dalla frequenza giornaliera: 100 x media dei giorni validi; NaN se l'anno non ha giorni validi."""
    N = _N()
    return N._per_anno(lambda a: 100.0 * a.mean("time", skipna=True), f)


def indice_percentile(nome, serie, base, rif=None, bootstrap=False):
    """TX10p, TX90p, TN10p o TN90p annuale (%), con bootstrap opzionale; `serie` = tx o tn secondo il nome."""
    _, q, op = PERCENTILI[nome]
    da = percentuale_annua(frequenza_superamento(serie, base, q, op, rif, bootstrap))
    stessa = rif is None or rif is serie
    da.attrs.update(long_name=nome, units="%", periodo_base=f"{base[0]}-{base[1]}",
                    bootstrap_zhang_2005=("attivo" if bootstrap and stessa else "non applicato (serie diversa da quella delle soglie)" if bootstrap else "non attivo"))
    return da


# ---------------------------------------------------------------------------------------------------------------------------------
# Indici mensili
# ---------------------------------------------------------------------------------------------------------------------------------
def indici_mensili(tx, tn, rr=None, base=None, rif=None, bootstrap=False):
    """Dataset (year, month): tm, tx, tn (medie mensili), pr (totale), TXx, TNx, TXn, TNn, DTR, Rx1day, Rx5day (somma di 5 giorni attribuita
    al mese del suo ultimo giorno, finestra continua tra mesi e anni) e, se base è dato, TX10p, TX90p, TN10p, TN90p mensili (% dei giorni validi
    del mese; bootstrap opzionale come frequenza_superamento). rif = dict con 'tx', 'tn' delle soglie (predefinito le stesse serie)."""
    rif = rif or {}
    out = medie_mensili(tx, tn, rr)
    out["TXx"] = _per_mese(tx, "max")
    out["TNx"] = _per_mese(tn, "max")
    out["TXn"] = _per_mese(tx, "min")
    out["TNn"] = _per_mese(tn, "min")
    out["DTR"] = _per_mese(tx - tn, "mean")
    if rr is not None:
        out["Rx1day"] = _per_mese(rr, "max")
        out["Rx5day"] = _per_mese(rr.rolling(time=5, min_periods=5).sum(), "max")
    if base is not None:
        for nome, (v, q, op) in PERCENTILI.items():
            s = tx if v == "tx" else tn
            f = frequenza_superamento(s, base, q, op, rif.get(v), bootstrap)
            out[nome] = 100.0 * _per_mese(f, "mean")
    for v in out.data_vars:
        out[v].attrs.update(long_name=MENSILI[v][0], units=MENSILI[v][1])
    stessa = all(rif.get(v) is None for v in ("tx", "tn"))
    out.attrs.update(modulo="edh_indici_clima", bootstrap_zhang_2005=("attivo" if bootstrap and stessa else "non attivo" if not bootstrap
                                                                     else "non applicato (serie diversa da quella delle soglie)"))
    if base is not None:
        out.attrs["periodo_base"] = f"{base[0]}-{base[1]}"
    return out


def nome_mensile(chiave):
    """Etichetta italiana di una chiave mensile «<variabile>_mese_<MM>» (per la mappa 7b) o None."""
    try:
        v, _, mm = chiave.rpartition("_mese_")
        return f"{MENSILI[v][0].split(' (')[0]}, {NOMI_MESI[int(mm) - 1]}" if v in MENSILI and 1 <= int(mm) <= 12 else None
    except (ValueError, KeyError):
        return None
