# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Harness di validazione del modello contro un riferimento (ERA5) per distribuzioni, stagionalita, quantili, frequenze e durata degli eventi (AC-10).

Principio: un modello climatico libero non e una previsione meteorologica sincronizzata. Qui NON si calcola nessun RMSE ne altra differenza giorno per giorno
tra modello e riferimento (METRICHE_NON_USATE): si confrontano le due serie come campioni di una distribuzione, anche di periodi o lunghezze diversi.
ERA5 e una rianalisi, non una verita osservativa: ogni rapporto lo ricorda.

Ingressi: campi orari ridotti (era5_compare.reduce_fields: t2m_c, rh, wind10, pr_mm_h; media d'area o per sito) oppure serie giornaliere gia pronte (tx, tn, tmedia, rr).
I campi orari diventano giornalieri su giorni UTC con tutte le 24 ore valide (altrimenti il giorno e NaN, mai riempito); le sequenze si spezzano sui NaN.
Sezioni del rapporto, per ogni sito e variabile:
- distribuzione: media, deviazione standard, distanza di Kolmogorov-Smirnov, distanza di Wasserstein (nell'unita della variabile), errore sui quantili.
  Il valore p del test KS NON e riportato: i giorni consecutivi sono correlati e il p sarebbe ingannevole.
- quantili: bias del modello ai quantili QUANTILI (tipo 8); per la precipitazione sui soli giorni umidi (rr >= 1 mm).
- stagionalita: climatologia mensile (precipitazione: totale mensile medio), bias mensile, correlazione tra le due climatologie, rapporto delle ampiezze stagionali.
- frequenze: giorni per anno sopra o sotto soglie fisse (SU25, TR20, FD, ID, giorni umidi, R10mm, R20mm secondo ETCCDI) e frequenza con cui il modello supera il
  90 e il 10 percentile del riferimento (attesa 10%).
- eventi: numero per anno e durata (media, 90 percentile, massimo) di ondate di caldo e di freddo (sopra il 90 e sotto il 10 percentile del riferimento) e di
  periodi secchi (rr < 1 mm) e umidi; distanza KS tra le durate.
- variabilita interannuale: deviazione standard delle medie annue (precipitazione: dei totali annui), rapporto modello/riferimento, con almeno 8 anni completi.
Le soglie di accettazione NON sono fissate dal codice: senza `tolleranze` il rapporto non da alcun giudizio (esiti vuoti). Con `tolleranze` ogni soglia indicata
produce un esito 'entro' o 'fuori'; i valori sono scelte di chi usa l'harness, non norme.
Riproducibilita: stesso ingresso e stessi parametri danno lo stesso contenuto (contenuto_sha256); il rapporto registra impronta degli ingressi, parametri e versioni.
archivia() scrive JSON e Markdown con le impronte. Provato solo con dati sintetici: nessun dato ERA5 o EDH reale, nessuna rete.
"""
import hashlib
import json
import platform

import numpy as np
import pandas as pd
import xarray as xr
from scipy import stats

import edh_metadata as MD
import edh_qualita_dati as Q

VERSIONE_HARNESS = "1"
QUANTILI = (0.01, 0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95, 0.99)
GIORNO_UMIDO_MM = 1.0
MIN_ANNI_VARIABILITA = 8
MIN_EVENTI_KS = 5
FREQUENZE = (   # (variabile, operatore, soglia, nome) - definizioni ETCCDI dove indicato: https://etccdi.pacificclimate.org/list_27_indices.shtml
    ("tx", ">=", 25.0, "SU25: giorni con Tmax >= 25 degC"), ("tx", ">=", 30.0, "giorni con Tmax >= 30 degC"), ("tx", ">=", 35.0, "giorni con Tmax >= 35 degC"),
    ("tn", ">=", 20.0, "TR20: notti tropicali (Tmin >= 20 degC; ETCCDI definisce TR20 con Tmin > 20)"), ("tn", "<", 0.0, "FD: giorni di gelo (Tmin < 0 degC)"),
    ("tx", "<", 0.0, "ID: giorni di ghiaccio (Tmax < 0 degC)"), ("rr", ">=", 1.0, "giorni umidi (rr >= 1 mm)"),
    ("rr", ">=", 10.0, "R10mm: giorni con rr >= 10 mm"), ("rr", ">=", 20.0, "R20mm: giorni con rr >= 20 mm"))
METRICHE_NON_USATE = ("RMSE giornaliero sincronizzato", "errore assoluto medio giorno per giorno", "correlazione giornaliera modello-riferimento",
                      "valore p del test KS (giorni consecutivi correlati)")
AVVERTENZE = ("Il modello climatico e una simulazione libera: non riproduce il tempo meteorologico osservato giorno per giorno, quindi nessuna metrica qui e sincronizzata.",
              "ERA5 e una rianalisi, non una verita osservativa: scarti dal riferimento includono i suoi errori (in particolare per precipitazione, vento e aree complesse).",
              "Le soglie di accettazione non sono definite dal codice; le tolleranze, se indicate, sono scelte di chi usa l'harness.",
              "Media d'area (se usata) pesata cos(lat): i conteggi sopra soglia sono fatti sulla serie ridotta a media d'area, non cella per cella, e su aree piccole il campo ridotto mescola celle diverse.")
NOMI_VAR = {"tx": "Temperatura massima giornaliera [degC]", "tn": "Temperatura minima giornaliera [degC]", "tmedia": "Temperatura media giornaliera [degC]",
            "rr": "Precipitazione giornaliera [mm]", "rh": "Umidita relativa media giornaliera [%]", "wind10": "Vento a 10 m medio giornaliero [m/s]"}


# ----------------------------------------------------------------------------------------------------------------------
# Ingressi
# ----------------------------------------------------------------------------------------------------------------------
def giornalieri_da_campi(campi, min_ore=24):
    """Dataset giornaliero (giorni UTC) da campi orari ridotti: tx, tn, tmedia da t2m_c; rr = somma di pr_mm_h; rh, wind10 = medie. Un giorno con meno di
    `min_ore` ore valide e NaN: nessun riempimento; la precipitazione (somma) e NaN se manca anche una sola ora. Le variabili assenti sono omesse."""
    out = {}
    def giorno(x, f):
        x, _ = Q.senza_duplicati(x)
        ok = x.notnull().resample(time="1D").sum() >= min_ore
        r = getattr(x.resample(time="1D"), f)(skipna=(f != "sum"))   # max, min, media sulle ore valide (almeno min_ore); la somma richiede tutte le ore
        return r.where(ok)
    if "t2m_c" in campi:
        out["tx"], out["tn"], out["tmedia"] = (giorno(campi["t2m_c"], f).rename(n) for f, n in (("max", "tx"), ("min", "tn"), ("mean", "tmedia")))
    if "pr_mm_h" in campi:
        out["rr"] = giorno(campi["pr_mm_h"], "sum").rename("rr")
    if "rh" in campi:
        out["rh"] = giorno(campi["rh"], "mean").rename("rh")
    if "wind10" in campi:
        out["wind10"] = giorno(campi["wind10"], "mean").rename("wind10")
    return xr.Dataset(out)


def _siti(ds):
    """dict {nome_sito: Dataset giornaliero 1D}; 'area' se non c'e la dimensione site."""
    extra = {d for v in ds.data_vars for d in ds[v].dims} - {"time", "site"}
    if extra:
        raise ValueError(f"dimensioni non ridotte: {sorted(extra)}; ridurre a media d'area o a sito (era5_compare.reduce_fields)")
    if "site" in ds.dims:
        return {str(s): ds.sel(site=s, drop=True) for s in ds["site"].values}
    return {"area": ds}


def _impronta_dataset(ds):
    h = hashlib.sha256()
    for v in sorted(ds.data_vars):
        a = ds[v]
        h.update(v.encode()); h.update(str(a.dims).encode())
        h.update(np.ascontiguousarray(np.nan_to_num(a.values.astype("float64"), nan=-9.99e99)).tobytes())
    h.update(np.asarray(ds["time"].values.astype("datetime64[s]") if ds["time"].dtype.kind == "M" else ds["time"].astype(str).values).astype(str).tobytes())
    return h.hexdigest()


def _descrivi_ingresso(ds):
    t = ds["time"]
    cal = "standard"
    if t.dtype.kind == "O":
        cal = getattr(t.values[0], "calendar", "cftime")
    r = {"sha256": _impronta_dataset(ds), "inizio": str(t.values[0])[:10], "fine": str(t.values[-1])[:10], "n_giorni": int(t.size), "calendario": cal, "variabili": {}}
    for v in sorted(ds.data_vars):
        a = ds[v].values.astype(float)
        r["variabili"][v] = {"n_validi": int(np.isfinite(a).sum()), "n_mancanti": int((~np.isfinite(a)).sum())}
    return r


def _controlla(ds, etichetta):
    q = {k: ds[k] for k in ds.data_vars if k in Q.INTERVALLI_UNITA}
    try:
        Q.controlla_unita(q)
    except ValueError as e:
        raise ValueError(f"{etichetta}: {e}")


# ----------------------------------------------------------------------------------------------------------------------
# Metriche (su array numpy 1D e vettori anno/mese)
# ----------------------------------------------------------------------------------------------------------------------
def _fin(x):
    x = np.asarray(x, dtype=float)
    return x[np.isfinite(x)]


def quantili(x, q=QUANTILI):
    x = _fin(x)
    return np.quantile(x, q, method="median_unbiased") if x.size else np.full(len(q), np.nan)


def distribuzione(xm, xo, umido=False):
    """Confronto tra distribuzioni: KS (solo statistica), Wasserstein, momenti. umido=True: solo giorni con valore >= GIORNO_UMIDO_MM."""
    a, b = _fin(xm), _fin(xo)
    if umido:
        a, b = a[a >= GIORNO_UMIDO_MM], b[b >= GIORNO_UMIDO_MM]
    r = {"n_modello": int(a.size), "n_riferimento": int(b.size)}
    if a.size < 2 or b.size < 2:
        return dict(r, media_modello=np.nan, media_riferimento=np.nan, bias_medio=np.nan, std_modello=np.nan, std_riferimento=np.nan,
                    ks=np.nan, wasserstein=np.nan, wasserstein_su_std=np.nan)
    sd = float(b.std(ddof=1))
    w = float(stats.wasserstein_distance(a, b))
    return dict(r, media_modello=float(a.mean()), media_riferimento=float(b.mean()), bias_medio=float(a.mean() - b.mean()), std_modello=float(a.std(ddof=1)),
                std_riferimento=sd, ks=float(stats.ks_2samp(a, b).statistic), wasserstein=w, wasserstein_su_std=w / sd if sd > 0 else np.nan)


def tabella_quantili(xm, xo, umido=False):
    a, b = _fin(xm), _fin(xo)
    if umido:
        a, b = a[a >= GIORNO_UMIDO_MM], b[b >= GIORNO_UMIDO_MM]
    qm, qo = quantili(a), quantili(b)
    righe = [{"q": q, "modello": float(m), "riferimento": float(o), "bias": float(m - o)} for q, m, o in zip(QUANTILI, qm, qo)]
    err = np.abs(qm - qo)
    return {"righe": righe, "errore_assoluto_medio": float(np.nanmean(err)) if np.isfinite(err).any() else np.nan,
            "errore_assoluto_max": float(np.nanmax(err)) if np.isfinite(err).any() else np.nan}


def _climatologia_mensile(x, mesi, anni, somma):
    """Valore per mese 1..12: media dei giorni (somma=False) oppure totale mensile medio sugli anni (somma=True). NaN se il mese non ha dati."""
    out = np.full(12, np.nan)
    for m in range(1, 13):
        s = np.isfinite(x) & (mesi == m)
        if not s.any():
            continue
        if somma:
            tot = pd.Series(x[s]).groupby(anni[s]).sum()
            out[m - 1] = float(tot.mean())
        else:
            out[m - 1] = float(x[s].mean())
    return out


def stagionalita(xm, tm, xo, to, somma=False):
    """Climatologia mensile di modello e riferimento: valori, bias, correlazione tra le due climatologie, rapporto delle ampiezze stagionali (max - min)."""
    cm = _climatologia_mensile(np.asarray(xm, float), tm["mese"], tm["anno"], somma)
    co = _climatologia_mensile(np.asarray(xo, float), to["mese"], to["anno"], somma)
    ok = np.isfinite(cm) & np.isfinite(co)
    am, ao = (np.nanmax(c) - np.nanmin(c) if np.isfinite(c).any() else np.nan for c in (cm, co))
    return {"mesi": list(range(1, 13)), "modello": cm.tolist(), "riferimento": co.tolist(), "bias": (cm - co).tolist(),
            "correlazione_climatologie": float(np.corrcoef(cm[ok], co[ok])[0, 1]) if ok.sum() >= 3 and np.std(cm[ok]) > 0 and np.std(co[ok]) > 0 else np.nan,
            "rapporto_ampiezze": float(am / ao) if ao and np.isfinite(ao) and ao > 0 else np.nan,
            "mese_massimo_modello": int(np.nanargmax(cm)) + 1 if np.isfinite(cm).any() else None,
            "mese_massimo_riferimento": int(np.nanargmax(co)) + 1 if np.isfinite(co).any() else None, "bias_assoluto_medio": float(np.nanmean(np.abs(cm - co))) if ok.any() else np.nan}


def _giorni_per_anno(mask, valid, anni):
    """Media annua del numero di giorni con mask vera, sugli anni con almeno l'80% dei giorni validi (altrimenti l'anno e escluso)."""
    s = pd.DataFrame({"m": mask & valid, "v": valid, "a": anni}).groupby("a").agg(m=("m", "sum"), v=("v", "sum"), n=("v", "size"))
    s = s[s["v"] >= 0.8 * s["n"]]
    return (float(s["m"].mean()) if len(s) else np.nan), int(len(s))


def _op(x, op, s):
    return {">=": x >= s, ">": x > s, "<": x < s, "<=": x <= s}[op]


def frequenze(dm, tm, do, to):
    """Giorni per anno per soglia fissa (FREQUENZE) e frequenza con cui il modello supera il 90 e il 10 percentile del riferimento (tx, tn, rr umidi)."""
    righe = []
    for var, op, s, nome in FREQUENZE:
        if var not in dm or var not in do:
            continue
        a, b = np.asarray(dm[var], float), np.asarray(do[var], float)
        fm, nm = _giorni_per_anno(_op(a, op, s), np.isfinite(a), tm["anno"])
        fo, no = _giorni_per_anno(_op(b, op, s), np.isfinite(b), to["anno"])
        righe.append({"indice": nome, "variabile": var, "condizione": f"{op} {s:g}", "giorni_anno_modello": fm, "giorni_anno_riferimento": fo,
                      "differenza": fm - fo, "anni_modello": nm, "anni_riferimento": no})
    rel = []
    for var in ("tx", "tn", "tmedia", "rr"):
        if var not in dm or var not in do:
            continue
        a, b = np.asarray(dm[var], float), np.asarray(do[var], float)
        ref = b[np.isfinite(b)]
        if var == "rr":
            ref = ref[ref >= GIORNO_UMIDO_MM]
            a = np.where(a >= GIORNO_UMIDO_MM, a, np.nan)
        if ref.size < 20 or not np.isfinite(a).any():
            continue
        for p, op in ((90, ">"), (10, "<")):
            if var == "rr" and p == 10:
                continue
            thr = float(np.quantile(ref, p / 100, method="median_unbiased"))
            v = a[np.isfinite(a)]
            rel.append({"variabile": var, "percentile_riferimento": p, "soglia": thr, "frequenza_modello": float(np.mean(_op(v, op, thr))),
                        "frequenza_attesa": (1 - p / 100) if op == ">" else p / 100, "solo_giorni_umidi": var == "rr"})
    return {"soglie_fisse": righe, "percentili_del_riferimento": rel}


def lunghezze_sequenze(mask, valid):
    """Lunghezze delle sequenze consecutive di giorni con mask vera. I giorni non validi (NaN) interrompono la sequenza e non contano come evento."""
    m = np.asarray(mask, bool) & np.asarray(valid, bool)
    if not m.any():
        return np.array([], dtype=int)
    d = np.diff(np.concatenate([[0], m.astype(int), [0]]))
    return (np.where(d == -1)[0] - np.where(d == 1)[0]).astype(int)


def _riassunto_eventi(L, n_anni):
    if len(L) == 0:
        return {"n_eventi": 0, "eventi_anno": 0.0 if n_anni else np.nan, "durata_media": np.nan, "durata_p90": np.nan, "durata_max": np.nan}
    return {"n_eventi": int(len(L)), "eventi_anno": float(len(L) / n_anni) if n_anni else np.nan, "durata_media": float(L.mean()),
            "durata_p90": float(np.quantile(L, 0.9, method="median_unbiased")), "durata_max": int(L.max())}


def eventi(dm, tm, do, to):
    """Durata degli eventi: caldo (tx > p90 del riferimento), freddo (tn < p10 del riferimento), periodi secchi (rr < 1 mm) e umidi (rr >= 1 mm)."""
    defs = []
    for var, p, op, nome in (("tx", 90, ">", "ondate di caldo: Tmax sopra il 90 percentile del riferimento"), ("tn", 10, "<", "ondate di freddo: Tmin sotto il 10 percentile del riferimento")):
        if var in dm and var in do and np.isfinite(do[var]).sum() >= 20:
            defs.append((var, nome, op, float(np.quantile(_fin(do[var]), p / 100, method="median_unbiased"))))
    if "rr" in dm and "rr" in do:
        defs += [("rr", "periodi secchi: rr < 1 mm", "<", GIORNO_UMIDO_MM), ("rr", "periodi umidi: rr >= 1 mm", ">=", GIORNO_UMIDO_MM)]
    out = []
    for var, nome, op, thr in defs:
        a, b = np.asarray(dm[var], float), np.asarray(do[var], float)
        va, vb = np.isfinite(a), np.isfinite(b)
        La, Lb = lunghezze_sequenze(_op(a, op, thr), va), lunghezze_sequenze(_op(b, op, thr), vb)
        na, nb = len(np.unique(tm["anno"][va])), len(np.unique(to["anno"][vb]))
        rm, ro = _riassunto_eventi(La, na), _riassunto_eventi(Lb, nb)
        ks = float(stats.ks_2samp(La, Lb).statistic) if len(La) >= MIN_EVENTI_KS and len(Lb) >= MIN_EVENTI_KS else np.nan
        rapp = rm["durata_media"] / ro["durata_media"] if np.isfinite(rm["durata_media"]) and np.isfinite(ro["durata_media"]) and ro["durata_media"] > 0 else np.nan
        out.append({"evento": nome, "variabile": var, "condizione": f"{op} {thr:g}", "modello": rm, "riferimento": ro, "ks_durate": ks, "rapporto_durata_media": float(rapp)})
    return out


def variabilita_interannuale(dm, tm, do, to):
    """Deviazione standard delle medie annue (rr: totali annui) di modello e riferimento, solo anni con almeno il 95% dei giorni validi; almeno MIN_ANNI_VARIABILITA anni."""
    out = []
    for var in ("tmedia", "tx", "tn", "rr"):
        if var not in dm or var not in do:
            continue
        def annue(x, t):
            x = np.asarray(x, float)
            d = pd.DataFrame({"x": x, "a": t["anno"]}).groupby("a")["x"].agg(["count", "size", "sum", "mean"])
            d = d[d["count"] >= 0.95 * d["size"]]
            return (d["sum"] if var == "rr" else d["mean"]).to_numpy(), len(d)
        a, na = annue(dm[var], tm); b, nb = annue(do[var], to)
        ok = na >= MIN_ANNI_VARIABILITA and nb >= MIN_ANNI_VARIABILITA
        sa, sb = (float(np.std(a, ddof=1)) if na > 1 else np.nan), (float(np.std(b, ddof=1)) if nb > 1 else np.nan)
        out.append({"variabile": var, "anni_modello": na, "anni_riferimento": nb, "valutabile": bool(ok), "std_modello": sa if ok else np.nan,
                    "std_riferimento": sb if ok else np.nan, "rapporto": sa / sb if ok and sb > 0 else np.nan})
    return out


def _tempi(ds):
    return {"anno": ds["time"].dt.year.values.astype(int), "mese": ds["time"].dt.month.values.astype(int)}


def valida_sito(dm, do):
    """dict dei risultati di un sito: dm, do Dataset giornalieri 1D con le stesse variabili (almeno una in comune)."""
    tm, to = _tempi(dm), _tempi(do)
    comuni = [v for v in NOMI_VAR if v in dm.data_vars and v in do.data_vars]
    if not comuni:
        raise ValueError("nessuna variabile in comune tra modello e riferimento")
    am = {v: dm[v].values.astype(float) for v in comuni}
    ao = {v: do[v].values.astype(float) for v in comuni}
    res = {"variabili": {}}
    for v in comuni:
        umido = v == "rr"
        res["variabili"][v] = {"nome": NOMI_VAR[v], "distribuzione": distribuzione(am[v], ao[v], umido=umido), "quantili": tabella_quantili(am[v], ao[v], umido=umido),
                               "stagionalita": stagionalita(am[v], tm, ao[v], to, somma=umido)}
        if umido:
            res["variabili"][v]["frequenza_giorni_umidi"] = {"modello": float(np.mean(am[v][np.isfinite(am[v])] >= GIORNO_UMIDO_MM)) if np.isfinite(am[v]).any() else np.nan,
                                                             "riferimento": float(np.mean(ao[v][np.isfinite(ao[v])] >= GIORNO_UMIDO_MM)) if np.isfinite(ao[v]).any() else np.nan}
    res["frequenze"] = frequenze(am, tm, ao, to)
    res["eventi"] = eventi(am, tm, ao, to)
    res["variabilita_interannuale"] = variabilita_interannuale(am, tm, ao, to)
    return res


# ----------------------------------------------------------------------------------------------------------------------
# Tolleranze (facoltative)
# ----------------------------------------------------------------------------------------------------------------------
CHIAVI_TOLLERANZA = {   # nome: descrizione (la soglia e il massimo accettato del valore assoluto)
    "bias_medio": "|bias della media| nell'unita della variabile (per variabile: dict {var: valore})",
    "errore_quantili_medio": "errore assoluto medio sui quantili nell'unita della variabile (dict per variabile)",
    "ks": "distanza KS massima (numero, vale per ogni variabile)",
    "correlazione_climatologie_min": "correlazione minima tra climatologie mensili (numero)",
    "rapporto_durata_media": "scarto massimo |rapporto - 1| della durata media degli eventi (numero)",
}


def esiti(risultati, tolleranze):
    """Lista di esiti ('entro' o 'fuori' o 'non valutabile') per ogni tolleranza fornita; vuota senza tolleranze. Chiavi sconosciute: ValueError."""
    if not tolleranze:
        return []
    ignote = set(tolleranze) - set(CHIAVI_TOLLERANZA)
    if ignote:
        raise ValueError(f"tolleranze sconosciute: {sorted(ignote)}; ammesse {sorted(CHIAVI_TOLLERANZA)}")
    out = []
    def pochi(valore, ok, **kw):
        out.append(dict(kw, valore=None if valore is None or not np.isfinite(valore) else float(valore), esito="non valutabile" if valore is None or not np.isfinite(valore) else ("entro" if ok(valore) else "fuori")))
    for sito, r in risultati.items():
        for v, d in r["variabili"].items():
            for chiave, getter in (("bias_medio", lambda d: abs(d["distribuzione"]["bias_medio"])), ("errore_quantili_medio", lambda d: d["quantili"]["errore_assoluto_medio"])):
                lim = (tolleranze.get(chiave) or {}).get(v)
                if lim is not None:
                    pochi(getter(d), lambda x, l=lim: x <= l, sito=sito, variabile=v, criterio=chiave, soglia=lim)
            if "ks" in tolleranze:
                pochi(d["distribuzione"]["ks"], lambda x: x <= tolleranze["ks"], sito=sito, variabile=v, criterio="ks", soglia=tolleranze["ks"])
            if "correlazione_climatologie_min" in tolleranze:
                pochi(d["stagionalita"]["correlazione_climatologie"], lambda x: x >= tolleranze["correlazione_climatologie_min"], sito=sito, variabile=v,
                      criterio="correlazione_climatologie_min", soglia=tolleranze["correlazione_climatologie_min"])
        if "rapporto_durata_media" in tolleranze:
            for e in r["eventi"]:
                pochi(abs(e["rapporto_durata_media"] - 1) if np.isfinite(e["rapporto_durata_media"]) else np.nan, lambda x: x <= tolleranze["rapporto_durata_media"],
                      sito=sito, variabile=e["variabile"], criterio="rapporto_durata_media: " + e["evento"], soglia=tolleranze["rapporto_durata_media"])
    return out


# ----------------------------------------------------------------------------------------------------------------------
# Rapporto
# ----------------------------------------------------------------------------------------------------------------------
def _software():
    import scipy
    return {"python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__, "xarray": xr.__version__, "scipy": scipy.__version__,
            "edh_validazione": VERSIONE_HARNESS}


def _celle_per_rapporto(celle):
    """Dict serializzabile (n celle, due tabelle come record, frasi) da era5_compare.confronto_celle; None se manca."""
    if not celle:
        return None
    rec = lambda d: [] if d is None else [{k: (None if (isinstance(v, float) and not np.isfinite(v)) else (v.item() if hasattr(v, "item") else v)) for k, v in r.items()} for r in d.to_dict("records")]
    return {"n_celle_modello": int(celle["n_celle_modello"]), "n_celle_era5": int(celle["n_celle_era5"]), "per_cella": rec(celle.get("per_cella")),
            "serie_area": rec(celle.get("serie_area")), "avvisi": list(celle.get("avvisi") or [])}


def valida(modello, riferimento, etichette=None, tolleranze=None, giornalieri=False, celle=None):
    """Rapporto di validazione (dict serializzabile) di modello contro riferimento.
    modello, riferimento: Dataset di campi orari ridotti (t2m_c, rh, wind10, pr_mm_h; giornalieri=False) oppure di serie giornaliere gia pronte (tx, tn, tmedia, rr; giornalieri=True).
    etichette: dict con modello, riferimento, area, note (testo libero registrato nel rapporto). tolleranze: vedi CHIAVI_TOLLERANZA (facoltative)."""
    dm = modello if giornalieri else giornalieri_da_campi(modello)
    do = riferimento if giornalieri else giornalieri_da_campi(riferimento)
    sm, so = _siti(dm), _siti(do)
    if set(sm) != set(so):
        raise ValueError(f"siti diversi tra modello {sorted(sm)} e riferimento {sorted(so)}")
    for s in sm:
        _controlla(sm[s], f"modello/{s}"); _controlla(so[s], f"riferimento/{s}")
    ingressi = {"modello": {s: _descrivi_ingresso(sm[s]) for s in sm}, "riferimento": {s: _descrivi_ingresso(so[s]) for s in so}}
    parametri = {"quantili": list(QUANTILI), "giorno_umido_mm": GIORNO_UMIDO_MM, "min_anni_variabilita": MIN_ANNI_VARIABILITA, "min_eventi_ks": MIN_EVENTI_KS,
                 "frequenze": [list(f) for f in FREQUENZE], "ore_minime_per_giorno": None if giornalieri else 24, "tolleranze": tolleranze or {}, "metodo_quantile": "median_unbiased (tipo 8)"}
    risultati = {s: valida_sito(sm[s], so[s]) for s in sm}
    c = _celle_per_rapporto(celle)
    corpo = MD.sanitize({"ingressi": ingressi, "parametri": parametri, "risultati": risultati, **({"confronto_celle": c} if c else {})})
    h = hashlib.sha256(json.dumps(corpo, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    rep = {"schema": "edh_validazione/1", "etichette": dict(etichette or {}), "contenuto_sha256": h, "software": _software(), "avvertenze": list(AVVERTENZE) + (list(c["avvisi"]) if c else []),
           "metriche_non_usate": list(METRICHE_NON_USATE), "esiti": MD.sanitize(esiti(risultati, tolleranze)), **corpo}
    rep["giudizio"] = "nessuna tolleranza indicata: il rapporto non da alcun giudizio" if not tolleranze else "esiti per le sole tolleranze indicate"
    return rep


def valida_da_confronto(confronto, etichette=None, tolleranze=None, area=None):
    """Rapporto da un risultato di era5_compare.run_era5_comparison / edh_pipeline.run_era5_validation: usa fields_m (modello) e fields_o (ERA5)."""
    for k in ("fields_m", "fields_o"):
        if k not in confronto:
            raise ValueError(f"il confronto non contiene '{k}': serve il risultato di run_era5_validation")
    et = {"modello": "Climate DT historical (IFS-NEMO)", "riferimento": "ERA5 (rianalisi)"}
    et.update(etichette or {})
    if area is not None and not str(et.get("area") or "").strip():
        et["area"] = area if isinstance(area, str) else descrivi_area(area)
    if not str(et.get("area") or "").strip():
        et["area"] = confronto.get("area_descrizione")      # scritta da era5_compare con le coordinate dell'area d'analisi
    av = confronto.get("anni_validazione")      # Blocco 1: anni effettivamente validati (ERA5_ANNI_MAX), dichiarati nel rapporto
    if av:
        et["finestra_validata"] = f"{av['finestra_validata'][0]}-{av['finestra_validata'][1]}"
        et["anni_validati"] = av["anni_validati"]
        et["note"] = (str(et.get("note") or "").rstrip(". ") + ". " if et.get("note") else "") + av["testo"]
    return valida(confronto["fields_m"], confronto["fields_o"], et, tolleranze, celle=confronto.get("confronto_celle"))


def descrivi_area(gdf=None, nome=None):
    """Descrizione leggibile dell'area di studio per il rapporto: nome (se noto), numero di zone o punti e rettangolo WGS84 (ovest, sud, est, nord).
    gdf: GeoDataFrame delle zone o dell'area d'analisi (qualsiasi CRS; se manca il CRS si assume gia in gradi). Senza dati ritorna None."""
    parti = [str(nome).strip()] if nome is not None and str(nome).strip() else []
    if gdf is not None and len(gdf):
        g = gdf if getattr(gdf, "crs", None) is None else gdf.to_crs(4326)
        w, s_, e, n = (float(x) for x in g.total_bounds)
        tipo = "punto" if set(g.geom_type) <= {"Point"} and len(g) == 1 else ("punti" if set(g.geom_type) <= {"Point", "MultiPoint"} else "zone")
        parti.append(f"{len(g)} {tipo}; rettangolo WGS84 (ovest, sud, est, nord): {w:.5f}, {s_:.5f}, {e:.5f}, {n:.5f}")
    return " - ".join(parti) if parti else None


def _f(x, n=3):
    return "-" if x is None or (isinstance(x, float) and not np.isfinite(x)) else (f"{x:.{n}f}" if isinstance(x, float) else str(x))


INDICATORI_CELLE = (("tmean", "temperatura media annua [degC]"), ("summer_days", "giorni estivi (Tmax > 25 degC)"), ("hot_days", "giorni con Tmax > 30 degC"),
                    ("very_hot_days", "giorni con Tmax > 35 degC"), ("tropical_nights", "notti tropicali (Tmin > 20 degC)"), ("frost_days", "giorni di gelo (Tmin < 0 degC)"))


def _righe_celle(c):
    """Sezione Markdown con i conteggi sopra soglia nei due modi (media dei conteggi per cella; conteggio sulla serie d'area) e il numero di celle. Vuota se il confronto per celle manca."""
    if not c:
        return []
    L = ["", "## Indici a soglia: per cella e su serie d'area", "",
         f"Celle nella media d'area: modello {c['n_celle_modello']}, ERA5 {c['n_celle_era5']}. Soglie dell'indice (`>`), le stesse per le due colonne; giorni per anno, media del periodo validato. "
         "«Per cella» e la media dei conteggi calcolati cella per cella (la grandezza usata dal rischio); «serie d'area» conta le soglie sulla serie ridotta a una sola media d'area (cos(lat)), "
         "stesso supporto spaziale della cella ERA5. Nessuna correzione di quota.", "",
         "| indicatore | modello per cella | ERA5 per cella | differenza per cella | modello serie d'area | ERA5 serie d'area | differenza serie d'area |", "|---|---|---|---|---|---|---|"]
    ps = {(r["site"], r["indicatore"]): r for r in c.get("serie_area") or []}
    nomi = dict(INDICATORI_CELLE)
    for r in c.get("per_cella") or []:
        if r["indicatore"] not in nomi:
            continue
        q = ps.get((r["site"], r["indicatore"])) or {}
        sito = "" if r["site"] == "area" else f" [{r['site']}]"
        L.append(f"| {nomi[r['indicatore']]}{sito} | {_f(r.get('model_celle'), 1)} | {_f(r.get('era5_celle'), 1)} | {_f(r.get('bias_celle'), 1)} | "
                 f"{_f(q.get('model_serie'), 1)} | {_f(q.get('era5_serie'), 1)} | {_f(q.get('bias_serie'), 1)} |")
    L += [""] + [f"- {a}" for a in c.get("avvisi") or []]
    return L


def rapporto_markdown(rep):
    """Rapporto Markdown leggibile dal rapporto dict (nessun calcolo nuovo)."""
    L = ["# Rapporto di validazione modello contro riferimento", ""]
    et = rep.get("etichette", {})
    L += [f"- Modello: {et.get('modello', '-')}", f"- Riferimento: {et.get('riferimento', '-')}", f"- Area: {et.get('area') or 'non indicata (nessun nome ne coordinate forniti)'}", f"- Note: {et.get('note', '-')}",
          f"- Impronta del contenuto (SHA-256): `{rep['contenuto_sha256']}`", "- Versioni: " + ", ".join(f"{k} {v}" for k, v in rep["software"].items()),
          f"- Giudizio: {rep['giudizio']}", "", "## Avvertenze", ""] + [f"- {a}" for a in rep["avvertenze"]]
    L += ["", "Metriche volutamente non usate: " + "; ".join(rep["metriche_non_usate"]) + ".", "", "## Ingressi", "", "| ruolo | sito | inizio | fine | giorni | calendario | SHA-256 |", "|---|---|---|---|---|---|---|"]
    for ruolo in ("modello", "riferimento"):
        for s, d in rep["ingressi"][ruolo].items():
            L.append(f"| {ruolo} | {s} | {d['inizio']} | {d['fine']} | {d['n_giorni']} | {d['calendario']} | `{d['sha256'][:16]}` |")
    for sito, r in rep["risultati"].items():
        L += ["", f"## Sito: {sito}", "", "### Distribuzioni e quantili", "", "| variabile | media modello | media rif. | bias | KS | Wasserstein | err. medio quantili | err. max quantili |", "|---|---|---|---|---|---|---|---|"]
        for v, d in r["variabili"].items():
            a, q = d["distribuzione"], d["quantili"]
            L.append(f"| {d['nome']} | {_f(a['media_modello'])} | {_f(a['media_riferimento'])} | {_f(a['bias_medio'])} | {_f(a['ks'])} | {_f(a['wasserstein'])} | {_f(q['errore_assoluto_medio'])} | {_f(q['errore_assoluto_max'])} |")
        L += ["", "Per la precipitazione distribuzione e quantili sono sui soli giorni umidi (rr >= 1 mm).", "", "### Stagionalita", "", "| variabile | correlazione climatologie | rapporto ampiezze | bias mensile assoluto medio | mese del massimo (modello/rif.) |", "|---|---|---|---|---|"]
        for v, d in r["variabili"].items():
            s = d["stagionalita"]
            L.append(f"| {d['nome']} | {_f(s['correlazione_climatologie'])} | {_f(s['rapporto_ampiezze'])} | {_f(s['bias_assoluto_medio'])} | {s['mese_massimo_modello']} / {s['mese_massimo_riferimento']} |")
        L += ["", "### Frequenze (giorni per anno)", "", "| indice | modello | riferimento | differenza |", "|---|---|---|---|"]
        for f in r["frequenze"]["soglie_fisse"]:
            L.append(f"| {f['indice']} | {_f(f['giorni_anno_modello'], 1)} | {_f(f['giorni_anno_riferimento'], 1)} | {_f(f['differenza'], 1)} |")
        L += ["", "Frequenza con cui il modello supera i percentili del riferimento:", "", "| variabile | percentile | soglia | frequenza modello | attesa |", "|---|---|---|---|---|"]
        for f in r["frequenze"]["percentili_del_riferimento"]:
            L.append(f"| {f['variabile']}{' (giorni umidi)' if f['solo_giorni_umidi'] else ''} | {f['percentile_riferimento']} | {_f(f['soglia'], 2)} | {_f(f['frequenza_modello'])} | {_f(f['frequenza_attesa'])} |")
        L += ["", "### Durata degli eventi", "", "| evento | eventi/anno modello | eventi/anno rif. | durata media modello | durata media rif. | p90 modello | p90 rif. | max modello | max rif. | KS durate |", "|---|---|---|---|---|---|---|---|---|---|"]
        for e in r["eventi"]:
            m, o = e["modello"], e["riferimento"]
            L.append(f"| {e['evento']} | {_f(m['eventi_anno'], 2)} | {_f(o['eventi_anno'], 2)} | {_f(m['durata_media'], 2)} | {_f(o['durata_media'], 2)} | {_f(m['durata_p90'], 1)} | {_f(o['durata_p90'], 1)} | {_f(m['durata_max'], 0)} | {_f(o['durata_max'], 0)} | {_f(e['ks_durate'])} |")
        L += ["", "### Variabilita interannuale", "", "| variabile | anni modello | anni rif. | std modello | std rif. | rapporto |", "|---|---|---|---|---|---|"]
        for d in r["variabilita_interannuale"]:
            L.append(f"| {d['variabile']} | {d['anni_modello']} | {d['anni_riferimento']} | {_f(d['std_modello'])} | {_f(d['std_riferimento'])} | {_f(d['rapporto'])} |" if d["valutabile"]
                     else f"| {d['variabile']} | {d['anni_modello']} | {d['anni_riferimento']} | non valutabile (meno di {MIN_ANNI_VARIABILITA} anni completi) | | |")
    L += _righe_celle(rep.get("confronto_celle"))
    if rep["esiti"]:
        L += ["", "## Esiti rispetto alle tolleranze indicate", "", "| sito | variabile | criterio | soglia | valore | esito |", "|---|---|---|---|---|---|"]
        L += [f"| {e['sito']} | {e['variabile']} | {e['criterio']} | {e['soglia']} | {_f(e['valore'])} | {e['esito']} |" for e in rep["esiti"]]
    return "\n".join(L) + "\n"


def archivia(rep, cartella, nome="validazione"):
    """Scrive `<nome>.json` e `<nome>.md` nella cartella (creata se manca) e ritorna dict(json, md, sha256_json, sha256_md). Il JSON si puo rileggere e il suo
    contenuto_sha256 ricalcolare con ricalcola_impronta()."""
    import os
    os.makedirs(cartella, exist_ok=True)
    pj, pm = os.path.join(cartella, nome + ".json"), os.path.join(cartella, nome + ".md")
    MD.write_json_atomic(pj, rep)
    with open(pm, "w", encoding="utf-8") as f:
        f.write(rapporto_markdown(rep))
    sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
    return {"json": pj, "md": pm, "sha256_json": sha(pj), "sha256_md": sha(pm), "contenuto_sha256": rep["contenuto_sha256"]}


def ricalcola_impronta(rep):
    """Ricalcola contenuto_sha256 da ingressi, parametri e risultati di un rapporto (anche riletto da JSON): True se coincide con quello registrato."""
    corpo = MD.sanitize({"ingressi": rep["ingressi"], "parametri": rep["parametri"], "risultati": rep["risultati"], **({"confronto_celle": rep["confronto_celle"]} if rep.get("confronto_celle") else {})})
    return hashlib.sha256(json.dumps(corpo, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest() == rep["contenuto_sha256"]
