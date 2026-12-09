"""Indicatori per zona da osservazioni satellitari (edh_sentinel), usi nel modello e diagnostica.

Colonne delle zone (prefisso sat_), tutte descrittive e osservate nel presente (non sono proiezioni):
- sat_ndvi_estivo: NDVI medio zonale di giugno-agosto (Sentinel-2 L2A), mediana tra anni;
- sat_verde_ndvi_pct: frazione di vegetazione Pv = ((NDVI-0,2)/(0,8-0,2))^2 in %, limitata a 0-100 (Carlson & Ripley 1997);
- sat_lst_giorno_c / sat_lst_notte_c: temperatura superficiale (LST) estiva diurna (Landsat 8-9) e notturna (Sentinel-3 SLSTR), in gradi Celsius;
- sat_suhi_giorno_k / sat_suhi_notte_k: anomalia della LST di una zona rispetto alla media d'area (media pesata per area delle zone), in kelvin.

LST non e la temperatura dell'aria. Il rischio cambia solo se si attivano il modulatore del pericolo (LST_MODULA_PERICOLO, predefinito spento), il peso del verde
da NDVI in V (predefinito 0) o il metodo dei pesi di riferimento LST (opt-in). SI_suolo_verde (descrittivo) usa anche il verde da NDVI, se presente.
"""
import math

import numpy as np
import pandas as pd
import edh_scala_pericolo as SP

N_MIN_ZONE = 5
PESO_MODULATORE = 0.10          # variazione massima relativa di H (+-10 %) per SUHI pari o oltre la scala: ipotesi dichiarata, non calibrata
SCALA_SUHI_K = 3.0              # kelvin di anomalia diurna a cui il modulatore raggiunge il massimo (ipotesi dichiarata)
PESO_NDVI_SUOLO_VERDE = 0.30    # peso del verde da NDVI nel sotto-indice descrittivo «suolo e verde» (come verde_pct)
PESO_NDVI_IN_V = 0.0            # peso del verde da NDVI nella vulnerabilita V (0 = solo descrittivo)

COLONNE = ("sat_ndvi_estivo", "sat_verde_ndvi_pct", "sat_lst_giorno_c", "sat_lst_notte_c", "sat_suhi_giorno_k", "sat_suhi_notte_k")
ETICHETTE = {
    "sat_ndvi_estivo": "NDVI estivo (giugno-agosto, Sentinel-2)",
    "sat_verde_ndvi_pct": "Verde da NDVI (frazione di vegetazione)",
    "sat_lst_giorno_c": "Temperatura superficiale diurna estiva (Landsat 8-9)",
    "sat_lst_notte_c": "Temperatura superficiale notturna estiva (Sentinel-3)",
    "sat_suhi_giorno_k": "Anomalia diurna della temperatura superficiale rispetto alla media d'area",
    "sat_suhi_notte_k": "Anomalia notturna della temperatura superficiale rispetto alla media d'area",
}
UNITA = {"sat_ndvi_estivo": "", "sat_verde_ndvi_pct": "%", "sat_lst_giorno_c": "°C", "sat_lst_notte_c": "°C", "sat_suhi_giorno_k": "K", "sat_suhi_notte_k": "K"}
DESCRIZIONI = {
    "sat_ndvi_estivo": "Mediana tra gli anni della mediana, nei giorni sereni di giugno-agosto, della media zonale dell'NDVI (indice di vegetazione) da Sentinel-2 L2A, 10 m.",
    "sat_verde_ndvi_pct": "Quota di superficie coperta da vegetazione stimata dall'NDVI: 0 % sotto NDVI 0,2, 100 % sopra 0,8, quadratica in mezzo (Carlson & Ripley 1997).",
    "sat_lst_giorno_c": "Temperatura della superficie al passaggio diurno di Landsat 8-9 (circa 10:00-10:30 locali): superficie, non aria; valore top-of-atmosphere senza correzione atmosferica.",
    "sat_lst_notte_c": "Temperatura della superficie al passaggio notturno di Sentinel-3 SLSTR (risoluzione 1 km): superficie, non aria; le zone piccole condividono i pixel.",
    "sat_suhi_giorno_k": "Differenza tra la temperatura superficiale diurna della zona e la media (pesata per area) delle zone: positiva = zona piu calda della media d'area.",
    "sat_suhi_notte_k": "Differenza tra la temperatura superficiale notturna della zona e la media (pesata per area) delle zone: positiva = zona piu calda della media d'area.",
}
FONTE_COLONNA = {"sat_ndvi_estivo": "ndvi", "sat_verde_ndvi_pct": "ndvi", "sat_lst_giorno_c": "lst_giorno", "sat_suhi_giorno_k": "lst_giorno",
                 "sat_lst_notte_c": "lst_notte", "sat_suhi_notte_k": "lst_notte"}
LIMITI = (
    "La temperatura superficiale (LST) non e la temperatura dell'aria: misura il calore emesso dalla superficie (tetti, asfalto, suolo, chiome) al momento del passaggio del satellite.",
    "Gli indicatori sono osservati nel presente (estati degli anni scelti): non sono proiezioni climatiche.",
    "La LST diurna Landsat e una temperatura di brillanza corretta per l'emissivita (metodo single-channel con emissivita da NDVI), senza correzione atmosferica: i valori assoluti "
    "possono risultare di diversi kelvin piu freddi del reale; l'anomalia rispetto alla media d'area e piu robusta del valore assoluto. Il passaggio e intorno alle 10:30 locali, non al massimo giornaliero.",
    "L'emissivita da NDVI (Sobrino et al. 2004: soglie 0,2 e 0,5, emissivita 0,97 e 0,99) e definita per superfici non urbane: su tessuto urbano, tetti e asfalto e un'approssimazione.",
    "La LST notturna Sentinel-3 ha risoluzione di 1 km: le zone piu piccole condividono gli stessi pixel e i valori sono meno distinti tra zone vicine.",
    "Il valore di zona e la mediana delle medie zonali giornaliere nei giorni sereni (non una mediana per pixel), poi la mediana tra gli anni; il numero di giorni utili puo essere basso.",
)


def nome_colonna(col):
    return ETICHETTE.get(col)


def unita_colonna(col):
    return UNITA.get(col, "")


def _area(zones):
    return pd.Series(zones.to_crs(zones.to_crs(4326).estimate_utm_crs()).area.values, index=zones["zone_id"].astype(str).values)


def anomalia(valori, area=None):
    """Anomalia = valore - media d'area. La media e pesata per area se `area` e dato (Series con lo stesso indice); i mancanti non entrano. NaN dove manca il valore."""
    v = pd.to_numeric(valori, errors="coerce")
    ok = v.notna()
    if not ok.any():
        return v * np.nan
    if area is not None:
        w = pd.to_numeric(area, errors="coerce").reindex(v.index).where(ok)
        if w.notna().any() and float(w.sum()) > 0:
            return v - float((v * w).sum() / w.sum())
    return v - float(v[ok].mean())


def tabella_zone(tab, zones=None):
    """Da edh_sentinel.esegui()['tab'] alle colonne sat_* (indice zone_id). zones serve per pesare per area la media d'area; senza zone media semplice."""
    t = tab.copy()
    t.index = t.index.astype(str)
    out = pd.DataFrame(index=t.index)
    out["sat_ndvi_estivo"] = t.get("ndvi_estivo")
    out["sat_verde_ndvi_pct"] = verde_da_ndvi(out["sat_ndvi_estivo"])
    out["sat_lst_giorno_c"] = t.get("lst_giorno_c")
    out["sat_lst_notte_c"] = t.get("lst_notte_c")
    area = _area(zones).reindex(out.index) if zones is not None and "zone_id" in zones.columns else None
    out["sat_suhi_giorno_k"] = anomalia(out["sat_lst_giorno_c"], area)
    out["sat_suhi_notte_k"] = anomalia(out["sat_lst_notte_c"], area)
    for c in ("ndvi_giorni", "ndvi_anni", "lst_giorno_giorni", "lst_giorno_anni", "lst_notte_giorni", "lst_notte_anni"):
        if c in t.columns:
            out["sat_" + c] = t[c]
    return out.astype(float)


def verde_da_ndvi(ndvi):
    import edh_sentinel as S
    return pd.Series(S.verde_da_ndvi(pd.to_numeric(ndvi, errors="coerce").values), index=ndvi.index if hasattr(ndvi, "index") else None)


def aggiungi_a_zone(zones, tab, risultato=None):
    """Copia delle zone con le colonne sat_* (join su zone_id). `tab` e la tabella di edh_sentinel.esegui() o gia quella di tabella_zone()."""
    t = tab if any(c.startswith("sat_") for c in tab.columns) else tabella_zone(tab, zones)
    z = zones.copy()
    ids = z["zone_id"].astype(str)
    for c in t.columns:
        z[c] = ids.map(t[c]).values
    return z


def sintesi_valori(zones, colonne=COLONNE):
    """DataFrame (Indicatore, Zone con dato, Min, Mediana, Media, Max) tra le zone; i mancanti (n.d.) non entrano e non valgono zero."""
    rows = []
    for c in colonne:
        if c not in zones.columns:
            continue
        v = pd.to_numeric(zones[c], errors="coerce").dropna()
        st = (v.min(), v.median(), v.mean(), v.max()) if len(v) else (np.nan,) * 4
        rows.append([ETICHETTE[c], int(len(v)), *(float(x) for x in st)])
    return pd.DataFrame(rows, columns=["Indicatore", "Zone con dato", "Min", "Mediana", "Media", "Max"])


def disponibili(zones, colonne=COLONNE):
    return [c for c in colonne if c in zones.columns and pd.to_numeric(zones[c], errors="coerce").notna().any()]


# ---------------------------------------------------------------- uso nel modello
def parametri_modello(modula_pericolo=False, peso_modulatore=PESO_MODULATORE, scala_k=SCALA_SUHI_K, peso_ndvi_suolo_verde=PESO_NDVI_SUOLO_VERDE, peso_ndvi_in_v=PESO_NDVI_IN_V):
    """Blocco cfg['sentinel'] di edh_rischio_sottoindici (tutti i valori sono ipotesi dichiarate, non calibrate)."""
    return {"modula_pericolo": bool(modula_pericolo), "peso_modulatore": float(peso_modulatore), "scala_suhi_k": float(scala_k),
            "peso_ndvi_suolo_verde": float(peso_ndvi_suolo_verde), "peso_ndvi_in_V": float(peso_ndvi_in_v)}


def modula_H(H, suhi, peso=PESO_MODULATORE, scala_k=SCALA_SUHI_K):
    """H' = clip(H * (1 + peso * clip(SUHI / scala, -1, 1)), 0, massimo), massimo = 1 (scala troncata) o il tetto PERICOLO_CAP (scala oltre la saturazione). Zone senza SUHI restano invariate (mai azzerate). Il fattore e 1 con peso 0 o SUHI 0."""
    h = pd.to_numeric(H, errors="coerce")
    s = pd.to_numeric(suhi, errors="coerce").reindex(h.index)
    f = 1.0 + float(peso) * (s / float(scala_k)).clip(-1.0, 1.0)
    oltre, cap = SP.stato()
    return (h * f.fillna(1.0)).clip(0.0, cap if oltre else 1.0)


def modula_rischio_legacy(risk, zones, peso=PESO_MODULATORE, scala_k=SCALA_SUHI_K, method="geometric", colonna="sat_suhi_giorno_k"):
    """Applica il modulatore al risultato del modello legacy (colonne H_storico, H_futuro, E, V): ricalcola R, classi e dR. Ritorna (copia, dichiarazione).
    Se le zone non hanno SUHI diurna, ritorna il rischio invariato e la dichiarazione dice che non e stato applicato."""
    import edh_climate as E
    if colonna not in zones.columns or zones[colonna].notna().sum() == 0:
        return risk, {"applicato": False, "motivo": f"{colonna} non disponibile"}
    r = risk.copy()
    suhi = pd.Series(zones[colonna].values, index=zones["zone_id"].astype(str).values)
    k = r["zone_id"].astype(str).values
    s = pd.Series(suhi.reindex(k).values, index=r.index)
    prima = {sc: r[f"H_{sc}"].copy() for sc in ("storico", "futuro")}
    for sc in ("storico", "futuro"):
        r[f"H_{sc}"] = modula_H(r[f"H_{sc}"], s, peso, scala_k)
        r[f"R_{sc}"] = E.risk_index(r[f"H_{sc}"], r["E"], r["V"], method)
        r[f"classe_{sc}"] = SP.classifica(r[f"R_{sc}"])
    r["dR"] = r["R_futuro"] - r["R_storico"]
    r.attrs.update(risk.attrs)
    dich = {"applicato": True, "peso": float(peso), "scala_k": float(scala_k), "colonna": colonna,
            "H_storico_media_prima": float(prima["storico"].mean()), "H_storico_media_dopo": float(r["H_storico"].mean())}
    r.attrs["modulatore_lst"] = dich
    return r, dich


TESTO_MODULATORE = ("Modulatore del pericolo da temperatura superficiale (opt-in): H' = H x (1 + peso x SUHI/scala), con SUHI limitata a +-scala; ordina meglio le zone nella stessa cella "
                    "del modello climatico. I valori di peso e scala sono ipotesi non calibrate; la LST non e la temperatura dell'aria.")


# ---------------------------------------------------------------- diagnostica
def correlazioni(zones, lst=("sat_lst_giorno_c", "sat_lst_notte_c"), con=None, n_min=N_MIN_ZONE):
    """Correlazione di Spearman (rho, p, n) tra la LST di zona e verde, impermeabilizzazione, NDVI e sotto-indici (colonne SI_* e Z_* se presenti in `zones`).
    Con meno di n_min zone con dati la riga ha rho e p mancanti. Il campione e di zone (non indipendenti): i p-value sono indicativi, non test di ipotesi."""
    from scipy.stats import spearmanr
    di_base = ["verde_pct", "sat_verde_ndvi_pct", "sat_ndvi_estivo", "impermeabilizzazione_pct", "densita_ab_km2", "anziani_pct"]
    if con is None:
        con = [c for c in di_base if c in zones.columns] + [c for c in zones.columns if str(c).startswith("SI_") and not str(c).startswith("SI_mobilita")]
    righe = []
    for a in lst:
        if a not in zones.columns:
            continue
        for b in con:
            if b not in zones.columns or b == a:
                continue
            d = pd.DataFrame({"a": pd.to_numeric(zones[a], errors="coerce"), "b": pd.to_numeric(zones[b], errors="coerce")}).dropna()
            n = int(len(d))
            rho = p = float("nan")
            if n >= n_min and d["a"].nunique() > 1 and d["b"].nunique() > 1:
                rho, p = (float(x) for x in spearmanr(d["a"], d["b"]))
            righe.append({"LST": a, "Variabile": b, "Zone": n, "rho": rho, "p": p})
    return pd.DataFrame(righe, columns=["LST", "Variabile", "Zone", "rho", "p"])


def tabella_correlazioni_testo(df):
    """Tabella per il report: nomi italiani, rho e p con virgola decimale."""
    import edh_labels as LB

    def f(x, nd):
        return "n.d." if x is None or not math.isfinite(float(x)) else f"{float(x):.{nd}f}".replace(".", ",")
    nome = lambda k: ETICHETTE.get(k) or LB.indicator_label(k)
    return pd.DataFrame({"Temperatura superficiale": df["LST"].map(nome), "Confrontata con": df["Variabile"].map(nome), "Zone": df["Zone"].astype(int).astype(str),
                         "rho di Spearman": df["rho"].map(lambda x: f(x, 2)), "p": df["p"].map(lambda x: f(x, 3))})


# ---------------------------------------------------------------- strati per la mappa 7b
def strati_zone(zones, colonne=COLONNE):
    """Strati per zona della mappa interattiva 7b (edh_gridmap.save_stat_map(..., zone_layers=...)): etichetta italiana, unita, valori, scala (lo, hi) e tavolozza.
    Solo gli indicatori con almeno un valore; le anomalie hanno scala simmetrica attorno a zero. Vuoto se non ci sono dati."""
    import matplotlib
    import matplotlib.pyplot as plt
    cmap = {"sat_ndvi_estivo": "YlGn", "sat_verde_ndvi_pct": "YlGn", "sat_lst_giorno_c": "YlOrRd", "sat_lst_notte_c": "YlOrRd", "sat_suhi_giorno_k": "RdBu_r", "sat_suhi_notte_k": "RdBu_r"}
    out = []
    for c in disponibili(zones, colonne):
        v = pd.to_numeric(zones[c], errors="coerce")
        lo, hi = float(v.min()), float(v.max())
        if c.startswith("sat_suhi"):
            m = max(abs(lo), abs(hi), 1e-9)
            lo, hi = -m, m
        elif c == "sat_verde_ndvi_pct":
            lo, hi = 0.0, 100.0
        if hi <= lo:
            hi = lo + 1e-9
        pal = [matplotlib.colors.to_hex(plt.get_cmap(cmap[c])(x)) for x in np.linspace(0, 1, 9)]
        out.append({"key": c, "label": ETICHETTE[c], "unit": UNITA.get(c, ""), "values": [float(x) if np.isfinite(x) else None for x in v.values], "lo": lo, "hi": hi,
                    "pal": pal, "nd": 3 if c == "sat_ndvi_estivo" else (2 if c.startswith("sat_suhi") else 1)})
    return out
