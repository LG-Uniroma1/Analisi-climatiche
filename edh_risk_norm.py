"""Normalizzazione assoluta di esposizione e vulnerabilita e rischio per zona o punto (sole/ombra).

Ogni componente E/V ha la propria normalizzazione: 'absolute' (lo, hi fissi, indipendente dalle altre zone) oppure 'relative'
(minimo-massimo tra le zone, solo con almeno due zone distinte). I massimi 'segnaposto' sono configurabili e NON verificati:
vanno confermati con fonti ufficiali prima di usare i punteggi in assoluto. Usa i moduli edh_climate, edh_risk_sun, edh_windows_ranges.
"""
import warnings
import numpy as np
import pandas as pd
import geopandas as gpd
import edh_climate as E
import edh_scala_pericolo as SP
import edh_risk_sun as S
import edh_windows_ranges as WR

EV_SPEC = {
    "densita_ab_km2": dict(group="E", weight=0.5, direction=1, norm="absolute", lo=0.0, hi=10000.0, note="massimo segnaposto configurabile"),
    "funzioni_sensibili": dict(group="E", weight=0.5, direction=1, norm="relative", note="conteggio: relativo tra zone"),
    "anziani_pct": dict(group="V", weight=0.35, direction=1, norm="absolute", lo=0.0, hi=40.0, note="massimo segnaposto configurabile"),
    "impermeabilizzazione_pct": dict(group="V", weight=0.35, direction=1, norm="absolute", lo=0.0, hi=100.0, note="limite naturale"),
    "verde_pct": dict(group="V", weight=0.30, direction=-1, norm="absolute", lo=0.0, hi=100.0, note="limite naturale (copertura arborea)"),
}


def align_legacy_ev_cfg(cfg=None):
    """Allinea edh_climate.EV_CFG (usata dal rischio 'relativo' e da edh_risk_sun.compute_risk_sun) a EV_SPEC: la colonna 'popolazione'
    (un conteggio, che dipende dall'area della zona) e sostituita da 'densita_ab_km2', come nel rischio assoluto della pipeline.
    Modifica il dizionario sul posto e conserva ordine, gruppo, peso e direzione. Ritorna True se ha cambiato qualcosa."""
    cfg = E.EV_CFG if cfg is None else cfg
    if "popolazione" not in cfg or "densita_ab_km2" in cfg:
        return False
    items = [("densita_ab_km2" if k == "popolazione" else k, v) for k, v in cfg.items()]
    cfg.clear()
    cfg.update(items)
    return True


align_legacy_ev_cfg()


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


HAZARD_REASONS = {"non_richiesto": "indicatore previsto dalla configurazione predefinita ma non richiesto", "input_assente": "indicatore richiesto ma assente dai dati (o dalla coppia sole/ombra)",
                  "dominio_non_valido": "indicatore usato ma senza alcun valore valido nelle zone (H non calcolabile, mai zero)", "errore": "calcolo fallito (riservato: oggi l'errore interrompe il calcolo)"}


def compute_risk_abs(zones, res, hazard="caldo_sole", hazard_cfg=None, ev_spec=None, method="geometric",
                     shade_col="ombra_pct", shade_default=0.0, shade_override=None):
    """Rischio = H x E x V con H dagli indicatori al sole/ombra (range assoluti del hazard_cfg) ed E/V con normalizzazione per componente.
    Se hazard_cfg manca usa i range segnaposto di edh_risk_sun (con avviso). zones deve avere zone_id e gli attributi E/V."""
    if hazard_cfg is None:
        warnings.warn("hazard_cfg assente: usati i range segnaposto di edh_risk_sun.HAZARD_SUN_CFG")
        hazard_cfg = S.HAZARD_SUN_CFG
    hz = hazard_cfg[hazard] if hazard in hazard_cfg else hazard_cfg
    tables = E.prepare_hazard_tables(zones, res["ind_h"], res["ind_f"], res["windows"], S.needed_indicators(hz))
    s = S._shade_fraction(zones, shade_col, shade_default, shade_override)
    tables, used = S.blend_tables(tables, s, list(hz))
    present = [k for k in hz if k in used and all(k in t.columns for t in tables.values())]
    missing = [k for k in hz if k not in present]
    if not present:
        raise ValueError(f"Nessun indicatore disponibile. Mancanti: {missing}")
    if missing:
        warnings.warn(f"Indicatori non disponibili, esclusi e pesi rinormalizzati: {missing}")
    hz_p = {k: hz[k] for k in present}
    tw = sum(v[0] for v in hz_p.values())
    attrs = zones.set_index("zone_id")
    ev, prov = ev_scores(attrs, ev_spec)
    out = ev.copy()
    for sc in ("storico", "futuro"):
        out[f"H_{sc}"] = E._hazard_score(tables[sc], hz_p).reindex(out.index)
        out[f"R_{sc}"] = E.risk_index(out[f"H_{sc}"], out["E"], out["V"], method)
        out[f"classe_{sc}"] = SP.classifica(out[f"R_{sc}"])
    out["dR"] = out["R_futuro"] - out["R_storico"]
    out["hazard"] = hazard
    out["ombra_frac"] = s.reindex(out.index).values
    res_gdf = gpd.GeoDataFrame(attrs[["geometry"]].join(out).reset_index(), geometry="geometry", crs=zones.crs)
    req = {k: {"peso": float(v[0]), "intervallo": [float(v[1][0]), float(v[1][1])]} for k, v in hz.items()}
    eff = {k: {"peso_inserito": float(v[0]), "peso_effettivo": float(v[0]) / tw, "intervallo": [float(v[1][0]), float(v[1][1])]} for k, v in hz_p.items()}
    quality = {}
    for k in present:
        for sc, t in tables.items():
            nn = int(t[k].isna().sum())
            if nn:
                quality.setdefault(k, {})[sc] = {"zone_senza_valore": nn, "zone": int(len(t)), "stato": "dominio_non_valido" if nn == len(t) else "valori_mancanti"}
    res_gdf.attrs.update(tables=tables, hazard_used={k: round(v[0] / tw, 4) for k, v in hz_p.items()},
                         hazard_requested=req, hazard_effective=eff, hazard_used_exact={k: float(v[0]) / tw for k, v in hz_p.items()},
                         hazard_missing_detail={k: {"motivo": "input_assente", **req[k]} for k in missing},
                         hazard_not_requested=sorted(set(S.HAZARD_SUN_CFG.get(hazard, {})) - set(hz)) if hazard in S.HAZARD_SUN_CFG else [],
                         hazard_quality=quality,
                         hazard_missing=missing, ev_provenance=prov, ev_spec=ev_spec or EV_SPEC, hazard_cfg=hz_p, method=method,
                         ev_diag=ev.attrs.get("ev_diag"), scala_pericolo=dict(zip(("oltre", "cap"), SP.stato())),
                         avvisi_oltre=SP.avvisi_periodi(tables, hz_p, etichetta=__import__("edh_labels").indicator_label, unita="zone"))
    return res_gdf


def shade_scenarios_abs(zones, res, fractions=(0.0, 0.5, 1.0), **kw):
    """R_futuro per zona con ombreggiamento uniforme."""
    cols = {f"R_futuro_ombra{int(round(f * 100))}": compute_risk_abs(zones, res, shade_override=f, **kw).set_index("zone_id")["R_futuro"] for f in fractions}
    return pd.DataFrame(cols)


def sensitivity_abs(zones, risk, n=500, spread=0.4, seed=0):
    """Monte Carlo sui pesi di pericolo e di E/V (lognormali) a normalizzazioni fisse: R_futuro per zona (media, p5, p95) e rango mediano."""
    rng = np.random.default_rng(seed)
    tables, hz, spec = risk.attrs["tables"], risk.attrs["hazard_cfg"], risk.attrs["ev_spec"]
    attrs, method = zones.set_index("zone_id"), risk.attrs["method"]
    R, RK = [], []
    for _ in range(n):
        hz_p = {k: (v[0] * rng.lognormal(0, spread), v[1]) for k, v in hz.items()}
        sp = {k: {**v, "weight": v["weight"] * rng.lognormal(0, spread)} for k, v in spec.items()}
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            ev, _ = ev_scores(attrs, sp, diagnostics=False)
        with SP.usa(*SP.da_attrs(risk)):   # stessa scala del pericolo con cui e stato calcolato il rischio
            h = E._hazard_score(tables["futuro"], hz_p).reindex(ev.index)
        r = E.risk_index(h, ev["E"], ev["V"], method)
        R.append(r); RK.append(r.rank(ascending=False))
    R, RK = pd.concat(R, axis=1), pd.concat(RK, axis=1)
    return pd.DataFrame({"R_media": R.mean(axis=1), "R_p5": R.quantile(0.05, axis=1), "R_p95": R.quantile(0.95, axis=1),
                         "rank_mediano": RK.median(axis=1)}).round(3)
