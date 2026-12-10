# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Normalizzazione assoluta di esposizione e vulnerabilita (E/V) per zona o punto.

Ogni componente E/V ha la propria normalizzazione: 'absolute' (lo, hi fissi, indipendente dalle altre zone) oppure 'relative'
(minimo-massimo tra le zone, solo con almeno due zone distinte). I massimi 'segnaposto' sono configurabili e NON verificati:
vanno confermati con fonti ufficiali prima di usare i punteggi in assoluto. Il calcolo del rischio e in edh_rischio_sottoindici (che usa ev_scores);
le funzioni del vecchio rischio a pericolo unico (compute_risk_abs, shade_scenarios_abs, sensitivity_abs) sono state rimosse il 10/12/2026.
"""
import warnings
import numpy as np
import pandas as pd
import edh_windows_ranges as WR

EV_SPEC = {
    "densita_ab_km2": dict(group="E", weight=0.5, direction=1, norm="absolute", lo=0.0, hi=10000.0, note="massimo segnaposto configurabile"),
    "funzioni_sensibili": dict(group="E", weight=0.5, direction=1, norm="relative", note="conteggio: relativo tra zone"),
    "anziani_pct": dict(group="V", weight=0.35, direction=1, norm="absolute", lo=0.0, hi=40.0, note="massimo segnaposto configurabile"),
    "impermeabilizzazione_pct": dict(group="V", weight=0.35, direction=1, norm="absolute", lo=0.0, hi=100.0, note="limite naturale"),
    "verde_pct": dict(group="V", weight=0.30, direction=-1, norm="absolute", lo=0.0, hi=100.0, note="limite naturale (copertura arborea)"),
}


def make_windows(hist, fut, today=None, **kw):
    """Finestre (anno iniziale, anno finale) storica e futura validate come anni interi: ritorna (windows, dettagli)."""
    h = WR.validate_window("historical", hist[0], hist[1], today=today, **kw)
    f = WR.validate_window("SSP3-7.0", fut[0], fut[1], today=today, **kw)
    return ((int(hist[0]), int(hist[1])), (int(fut[0]), int(fut[1]))), {"historical": h, "future": f}


def attach_density(table, demography, id_col="zone_id"):
    """Aggiunge densita_ab_km2 (da zone_demography) alla tabella delle zone."""
    t = table.copy()
    t["densita_ab_km2"] = t[id_col].map(demography["densita_ab_km2"])
    t.attrs.update(table.attrs)
    return t


def norm_component(s, spec):
    """Punteggio 0-1 di una colonna. Ritorna (serie, info). Relativa con meno di 2 zone o valori uguali -> NaN (esclusa)."""
    s = pd.Series(s, dtype=float)
    if spec["norm"] == "absolute":
        lo, hi = float(spec["lo"]), float(spec["hi"])
        if hi <= lo:
            raise ValueError(f"Range assoluto non valido: {(lo, hi)}")
        z = ((s - lo) / (hi - lo)).clip(0, 1)
        info = {"norma": f"assoluta [{lo:g}, {hi:g}]", "fuori_range": int(((s < lo) | (s > hi)).sum())}
    elif spec["norm"] == "relative":
        v = s.dropna()
        if len(v) < 2 or v.max() - v.min() <= 1e-12:
            z = s * np.nan
            info = {"norma": "relativa: non calcolabile (meno di 2 zone distinte)", "fuori_range": 0}
        else:
            z = (s - v.min()) / (v.max() - v.min())
            info = {"norma": "relativa (minimo-massimo tra le zone)", "fuori_range": 0}
    else:
        raise ValueError("norm: absolute | relative")
    return (z if spec["direction"] > 0 else 1 - z), info


QUALITY_OK = "ok"


def ev_diagnostics(attrs, ev_spec=None, Z=None):
    """Tracciabilita di E e V per zona e componente, senza cambiare i valori: dizionario di Series con indice (zone_id, componente).

    component_scores: punteggio 0-1 della componente (NaN se esclusa). valid_mask: la componente entra nel calcolo di quella zona.
    configured_weights: peso configurato (grezzo). effective_weights: peso realmente applicato nella zona (rinormalizzato sulle componenti valide del gruppo:
    la somma di un gruppo con componenti valide e 1, 0 se escluse). quality_flags: ok | colonna_assente | valore_mancante | normalizzazione_non_calcolabile |
    peso_zero | fuori_range (saturato a 0/1, ma usato). Un gruppo senza componenti valide in una zona ha somma dei pesi effettivi 0 (gruppo_somma_pesi).
    Z: punteggi gia calcolati (colonne = componenti presenti), altrimenti calcolati qui. I valori E e V restano quelli di ev_scores."""
    spec = ev_spec or EV_SPEC
    idx = attrs.index
    cols = {k: v for k, v in spec.items() if k in attrs.columns}
    if Z is None:
        Z = pd.DataFrame({k: norm_component(attrs[k], v)[0] for k, v in cols.items()}, index=idx)
    den = {}
    for g in ("E", "V"):
        ks = [k for k, v in cols.items() if v["group"] == g]
        w = pd.Series({k: float(cols[k]["weight"]) for k in ks}, dtype=float)
        den[g] = (Z[ks].notna() * w).sum(axis=1) if ks else pd.Series(0.0, index=idx)
    parts = []
    for k, v in spec.items():
        g, wk = v["group"], float(v["weight"])
        if k not in cols:
            sc = pd.Series(np.nan, index=idx)
            flag = pd.Series("colonna_assente", index=idx)
        else:
            sc = Z[k].astype(float)
            raw = pd.to_numeric(attrs[k], errors="coerce")
            flag = pd.Series(QUALITY_OK, index=idx)
            if v["norm"] == "absolute":
                flag[(raw < float(v["lo"])) | (raw > float(v["hi"]))] = "fuori_range"
            if wk == 0.0:
                flag[sc.notna()] = "peso_zero"
            flag[raw.notna() & sc.isna()] = "normalizzazione_non_calcolabile"
            flag[raw.isna()] = "valore_mancante"
        ok = sc.notna()
        eff = (wk / den[g]).where(ok & (den[g] > 0), 0.0)
        parts.append(pd.DataFrame({"zone_id": idx, "componente": k, "gruppo": g, "score": sc.values, "valido": ok.values, "peso_configurato": wk, "peso_effettivo": eff.values, "flag": flag.values}))
    df = pd.concat(parts).set_index(["zone_id", "componente"])
    somma = df.groupby(["zone_id", "gruppo"])["peso_effettivo"].sum().unstack("gruppo")
    return {"component_scores": df["score"], "valid_mask": df["valido"], "configured_weights": df["peso_configurato"], "effective_weights": df["peso_effettivo"],
            "quality_flags": df["flag"], "gruppo": df["gruppo"], "gruppo_somma_pesi": somma}


def ev_scores(attrs, ev_spec=None, diagnostics=True):
    """E e V per zona come media pesata dei punteggi disponibili. Componenti NaN sono escluse zona per zona (E_n/V_n = componenti usate).
    Errore se una zona non ha nessuna componente per E o per V. Con diagnostics=True (predefinito) la tracciabilita per zona e componente
    (component_scores, valid_mask, configured_weights, effective_weights, quality_flags: vedi ev_diagnostics) e in out.attrs['ev_diag']; i valori non cambiano."""
    spec = ev_spec or EV_SPEC
    cols = {k: v for k, v in spec.items() if k in attrs.columns}
    absent = sorted(set(spec) - set(cols))
    if absent:
        warnings.warn(f"Colonne assenti, escluse da E/V: {absent}")
    z, prov = {}, {}
    for k, v in cols.items():
        z[k], prov[k] = norm_component(attrs[k], v)
    Z = pd.DataFrame(z, index=attrs.index)
    out = pd.DataFrame(index=attrs.index)
    for g in ("E", "V"):
        ks = [k for k, v in cols.items() if v["group"] == g]
        if not ks:
            raise ValueError(f"Nessuna colonna disponibile per la componente {g}")
        w = pd.Series({k: cols[k]["weight"] for k in ks}, dtype=float)
        valid = Z[ks].notna()
        den = (valid * w).sum(axis=1)
        out[g] = (Z[ks].fillna(0) * w).sum(axis=1) / den.where(den > 0)
        out[f"{g}_n"] = valid.sum(axis=1)
        bad = out.index[out[g].isna()]
        if len(bad):
            raise ValueError(f"Componente {g} non calcolabile per {list(bad)}: con una sola zona servono componenti con normalizzazione assoluta")
    for k, v in cols.items():
        if prov[k]["fuori_range"]:
            warnings.warn(f"{k}: {prov[k]['fuori_range']} valori fuori dal range assoluto (saturati a 0/1)")
    if diagnostics:
        out.attrs["ev_diag"] = ev_diagnostics(attrs, spec, Z)
    return out, prov
