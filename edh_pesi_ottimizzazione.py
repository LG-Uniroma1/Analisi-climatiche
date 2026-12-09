"""Metodi per scegliere o calibrare i pesi del modello multi-sotto-indice (edh_rischio_sottoindici), selezionabili dal notebook con PESI_METODO.

Metodi:
- "preimpostati": i pesi della configurazione (impostazione proposta dal proprietario, 8/12/2026). Nessun cambiamento.
- "uguali": pesi uguali dentro ogni gruppo (indicatori di un sotto-indice, sotto-indici del caldo, componenti di E, componenti di V, categorie di funzioni sensibili).
- "entropia": pesi di entropia (Shannon) sulle zone: w_j = d_j / somma(d), d_j = 1 - e_j, e_j = -(1/ln n) somma_i p_ij ln p_ij, p_ij = x_ij / somma_i x_ij,
  con x = punteggi 0-1 normalizzati. Un indicatore uguale in tutte le zone ha d = 0 e peso 0: i pesi premiano la dispersione tra le zone, non l'importanza del fenomeno.
- "critic": CRITIC (Diakoulaki, Mavrotas e Papayannakis, 1995, Computers & Operations Research 22, 763-770, https://doi.org/10.1016/0305-0548(94)00059-H):
  C_j = s_j x somma_k (1 - r_jk), con s_j scarto tipo del punteggio e r_jk correlazione di Pearson; w_j = C_j / somma(C).
- "monte_carlo": estensione della sensibilita esistente (edh_risk_norm.sensitivity_abs). Perturba tutti i pesi con una lognormale (limitata a +-limite relativo ai preimpostati),
  riporta la stabilita del rango di R_futuro (correlazione di Spearman fra graduatorie) e PROPONE i pesi della estrazione con stabilita massima (media delle correlazioni di Spearman
  con le altre estrazioni), a parita la piu discriminante (scarto tipo di R). E una proposta entro limiti, non una taratura: tende alla "graduatoria mediana" e non misura la validita.

Entropia, CRITIC e Monte Carlo lavorano sulle zone: con meno di n_min_zone zone DISTINTE (righe diverse dei punteggi) il metodo non si applica, restano i pesi preimpostati e
si emette un avviso. Anche un gruppo senza variazione tra zone (per esempio tutti gli indicatori del clima di zone nella stessa cella) resta ai pesi preimpostati.
Le categorie di funzioni sensibili non si ottimizzano dai dati (resta il preimpostato). I pesi ottimizzati NON sostituiscono mai in silenzio i preimpostati: ottimizza() restituisce
la nuova configurazione e un rapporto con i due pesi affiancati; il notebook e il report li mostrano sempre insieme. Non provato su dati EDH reali.
"""
import copy
import warnings

import numpy as np
import pandas as pd

import edh_rischio_sottoindici as M

METODI_PESI = ("preimpostati", "uguali", "entropia", "critic", "monte_carlo", "lst_riferimento")
COLONNE_LST_RIF = ("sat_lst_giorno_c", "sat_lst_notte_c")   # riferimento osservato (LST estiva per zona, edh_sentinel); solo con il metodo opt-in lst_riferimento
N_MIN_ZONE = 5
LIMITE_MC = 0.5


# ---------------------------------------------------------------------------------------------------- gruppi di pesi
def _gruppi(cfg):
    """{nome gruppo: [percorsi]}; un percorso identifica un peso: ('H', sub), ('ind', sub, indicatore), ('ev', colonna), ('cat', categoria)."""
    g = {"H caldo": [("H", s) for s in M.CALDO]}
    for s in M.SOTTOINDICI:
        g[f"indicatori {s}"] = [("ind", s, k) for k in cfg["indicatori"][s]]
    for grp in ("E", "V"):
        g[f"componenti {grp}"] = [("ev", k) for k, v in cfg["ev"].items() if v["group"] == grp]
    g["categorie funzioni sensibili"] = [("cat", c) for c in cfg["category_weights"]]
    mo = cfg.get("mobilita")
    if mo and mo.get("attiva"):   # sotto-indice diagnostico opt-in: due gruppi, solo se attivo
        for gr in M.MOBILITA_GRUPPI:
            g[f"indicatori mobilita ({gr})"] = [("mob", k) for k, v in mo["indicatori"].items() if v["gruppo"] == gr]
    return g


def _get(cfg, p):
    return {"H": lambda: cfg["pesi_H_caldo"][p[1]], "ind": lambda: cfg["indicatori"][p[1]][p[2]]["peso"], "ev": lambda: cfg["ev"][p[1]]["weight"],
            "cat": lambda: cfg["category_weights"][p[1]], "mob": lambda: cfg["mobilita"]["indicatori"][p[1]]["peso"]}[p[0]]()


def _set(cfg, p, v):
    if p[0] == "H":
        cfg["pesi_H_caldo"][p[1]] = float(v)
    elif p[0] == "ind":
        cfg["indicatori"][p[1]][p[2]]["peso"] = float(v)
    elif p[0] == "ev":
        cfg["ev"][p[1]]["weight"] = float(v)
    elif p[0] == "mob":
        cfg["mobilita"]["indicatori"][p[1]]["peso"] = float(v)
    else:
        cfg["category_weights"][p[1]] = float(v)


def pesi_uguali(cfg):
    """Copia di cfg con pesi uguali (1/n) dentro ogni gruppo; le categorie valgono tutte 1."""
    c = copy.deepcopy(cfg)
    for nome, ps in _gruppi(c).items():
        for p in ps:
            _set(c, p, 1.0 if p[0] == "cat" else 1.0 / len(ps))
    return M.valida_config(c)


# ---------------------------------------------------------------------------------------------------- entropia e CRITIC
def pesi_entropia(X):
    """Pesi di entropia di una matrice zone x criteri con valori >= 0 (DataFrame). Ritorna Series (somma 1) oppure None se nessun criterio varia."""
    X = X.astype(float).clip(lower=0)
    n = len(X)
    if n < 2 or X.shape[1] == 0:
        return None
    k = 1.0 / np.log(n)
    d = {}
    for c in X.columns:
        tot = X[c].sum()
        if tot <= 0:
            d[c] = 0.0
            continue
        p = X[c] / tot
        e = -k * float((p[p > 0] * np.log(p[p > 0])).sum())
        d[c] = max(0.0, 1.0 - e)
    d = pd.Series(d)
    if d.sum() <= 1e-12:
        return None
    return d / d.sum()


def pesi_critic(X):
    """Pesi CRITIC di una matrice zone x criteri. Criteri costanti: scarto 0 e peso 0; correlazione non definita = 0. None se nessun criterio varia."""
    X = X.astype(float)
    if len(X) < 2 or X.shape[1] == 0:
        return None
    s = X.std(ddof=1).fillna(0.0)
    if X.shape[1] == 1:
        return pd.Series(1.0, index=X.columns) if s.iloc[0] > 1e-12 else None
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        r = X.corr().fillna(0.0)
    conflitto = (1.0 - r).sum(axis=0) - (1.0 - 1.0)   # la diagonale vale 1 - 1 = 0
    C = s * conflitto
    if C.sum() <= 1e-12:
        return None
    return C / C.sum()


def _matrice(v, cfg, nome, ps):
    """Matrice zone x criteri (periodi storico e futuro impilati) dei punteggi 0-1 di un gruppo, e nomi dei percorsi usati."""
    tab, Zind = v["tab"], v["Zind"]
    cols = {}
    if nome == "H caldo":
        for p in ps:
            if p[1] in v["attive"]:
                cols[p] = pd.concat([tab[f"SI_{p[1]}_storico"], tab[f"SI_{p[1]}_futuro"]], ignore_index=True)
    elif nome.startswith("indicatori "):
        sub = nome.split(" ", 1)[1]
        if sub not in v["info"] or not v["info"][sub]["usati"]:
            return pd.DataFrame(), []
        Zs, Zf = Zind[(sub, "storico")], Zind[(sub, "futuro")]
        for p in ps:
            if p[2] in Zs.columns:
                cols[p] = pd.concat([Zs[p[2]], Zf[p[2]]], ignore_index=True)
    elif nome.startswith("indicatori mobilita"):   # punteggi statici (stessi in storico e futuro), impilati due volte come i componenti E e V
        Zm = (v.get("mobilita") or {}).get("Z")
        for p in ps:
            if Zm is not None and p[1] in Zm.columns:
                cols[p] = pd.concat([Zm[p[1]]] * 2, ignore_index=True)
    elif nome.startswith("componenti "):
        for p in ps:
            if f"Z_{p[1]}" in tab.columns:
                cols[p] = pd.concat([tab[f"Z_{p[1]}"]] * 2, ignore_index=True)
    if not cols:
        return pd.DataFrame(), []
    ps_u = list(cols)
    # i metodi di pesatura restano in [0,1]: l'eccesso oltre il range (scala del pericolo oltre la saturazione) non entra nei pesi
    return pd.DataFrame({i: cols[p].astype(float).clip(upper=1.0) for i, p in enumerate(ps_u)}), ps_u


def _distinte(X, n_zone):
    """Numero di zone distinte (righe diverse) nella meta 'futuro' della matrice impilata."""
    if X.empty:
        return 0
    f = X.iloc[n_zone:] if len(X) >= 2 * n_zone else X
    return len(f.dropna().round(9).drop_duplicates())


def confronto_pesi(cfg_pre, cfg_opt):
    """DataFrame gruppo, voce, preimpostato (normalizzato nel gruppo), ottimizzato (normalizzato nel gruppo), differenza. Mostra SEMPRE i due pesi affiancati."""
    righe = []
    for nome, ps in _gruppi(cfg_pre).items():
        a = np.array([_get(cfg_pre, p) for p in ps], dtype=float)
        b = np.array([_get(cfg_opt, p) for p in ps], dtype=float)
        na = a / a.sum() if a.sum() > 0 else a
        nb = b / b.sum() if b.sum() > 0 else b
        for p, x, y in zip(ps, na, nb):
            righe.append((nome, p[-1] if p[0] != "H" else p[1], float(x), float(y), float(y - x)))
    return pd.DataFrame(righe, columns=["Gruppo", "Voce", "Peso preimpostato (normalizzato)", "Peso del metodo (normalizzato)", "Differenza"])


# ---------------------------------------------------------------------------------------------------- Monte Carlo
def _perturba(cfg, rng, spread, limite):
    c = copy.deepcopy(cfg)
    for ps in _gruppi(c).values():
        for p in ps:
            w0 = _get(c, p)
            if w0 > 0:
                f = float(rng.lognormal(0.0, spread)) if limite is None else float(np.clip(rng.lognormal(0.0, spread), 1.0 - limite, 1.0 + limite))
                _set(c, p, w0 * f)
    return c


def _spearman_medio(RK):
    """Media delle correlazioni di Spearman di ogni colonna (estrazione) con le altre. RK: DataFrame zone x estrazioni di ranghi."""
    if RK.shape[0] < 3 or RK.shape[1] < 2:
        return pd.Series(np.nan, index=RK.columns)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        C = np.corrcoef(RK.values.T)
    C = np.nan_to_num(C, nan=0.0)
    n = C.shape[0]
    return pd.Series((C.sum(axis=1) - 1.0) / (n - 1), index=RK.columns)


def monte_carlo(ctx, cfg, method=None, n=500, spread=0.4, seed=0, limite=None):
    """Sensibilita Monte Carlo sui pesi di tutto il modello del caldo (sotto-indici, indicatori, E/V, categorie): lognormale di scarto spread, limitata a +-limite se indicato
    (limite=None: non limitata, come edh_risk_norm.sensitivity_abs).
    Ritorna dict: 'sens' (DataFrame R_media, R_p5, R_p95, rank_mediano per zona, come edh_risk_norm.sensitivity_abs), 'stabilita' (dict), 'configs' (lista), 'R' (zone x estrazioni),
    'proposta' (cfg con stabilita massima). Il baseline e la prima colonna."""
    if limite is not None and not 0 < limite < 1:
        raise ValueError("limite: tra 0 e 1 (esclusi)")
    rng = np.random.default_rng(seed)
    base = M.valuta(ctx, cfg, method, ridotto=True)
    method = base["metodo"]
    cfgs = [M.valida_config(copy.deepcopy(cfg))] + [_perturba(cfg, rng, spread, limite) for _ in range(int(n))]
    R = [base["tab"]["R_futuro"]]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for c in cfgs[1:]:
            R.append(M.valuta(ctx, c, method, ridotto=True)["tab"]["R_futuro"])
    R = pd.concat(R, axis=1, ignore_index=True)
    RK = R.rank(ascending=False)
    s_all = _spearman_medio(RK)
    sens = pd.DataFrame({"R_media": R.iloc[:, 1:].mean(axis=1), "R_p5": R.iloc[:, 1:].quantile(0.05, axis=1),
                         "R_p95": R.iloc[:, 1:].quantile(0.95, axis=1), "rank_mediano": RK.iloc[:, 1:].median(axis=1)}).round(3)
    disc = R.std(axis=0)
    stab = {"n": int(n), "spread": float(spread), "limite": None if limite is None else float(limite), "seed": int(seed),
            "spearman_medio_preimpostati": float(s_all.iloc[0]) if np.isfinite(s_all.iloc[0]) else None,
            "spearman_medio_estrazioni": float(s_all.iloc[1:].mean()) if np.isfinite(s_all.iloc[1:].mean()) else None,
            "discriminazione_preimpostati": float(disc.iloc[0]), "n_zone": int(len(R))}
    j = int(np.argmax((s_all.iloc[1:].fillna(-1).round(12) * 1e6 + disc.iloc[1:] * 1e-3).values)) + 1 if int(n) > 0 else 0
    stab.update(spearman_medio_proposta=float(s_all.iloc[j]) if np.isfinite(s_all.iloc[j]) else None, discriminazione_proposta=float(disc.iloc[j]), indice_proposta=j)
    # frequenza con cui ogni zona e la piu a rischio
    top = RK.idxmin(axis=0) if len(RK) else pd.Series(dtype=object)
    stab["zona_piu_a_rischio_frequenza"] = {str(k): float(v) for k, v in top.iloc[1:].value_counts(normalize=True).items()}
    return {"sens": sens, "stabilita": stab, "configs": cfgs, "R": R, "proposta": cfgs[j]}


def lst_riferimento(ctx, cfg, method=None, n=500, spread=0.4, seed=0, limite=LIMITE_MC, colonne=COLONNE_LST_RIF):
    """Pesi opt-in con la temperatura superficiale (LST) come riferimento osservato: tra n estrazioni dei pesi (stessa perturbazione limitata del Monte Carlo) sceglie quella il cui
    R storico ha la correlazione di Spearman piu alta con la LST estiva di zona (diurna se disponibile, altrimenti notturna). Il baseline (pesi preimpostati) e sempre il confronto: se
    nessuna estrazione fa meglio, restano i preimpostati. Ritorna dict (proposta, colonna, rho_preimpostati, rho_proposta, n_zone, n, seed, limite) oppure None se la LST manca.
    Limite dichiarato: e una taratura verso un proxy (LST non e rischio ne temperatura dell'aria) e verde e impermeabilizzazione influenzano sia i pesi sia la LST: rischio di circolarita."""
    from scipy.stats import spearmanr
    attrs = ctx["attrs"]
    col = next((c for c in colonne if c in attrs.columns and pd.to_numeric(attrs[c], errors="coerce").nunique() > 1), None)
    if col is None:
        return None
    ref = pd.to_numeric(attrs[col], errors="coerce")
    rng = np.random.default_rng(seed)
    base = M.valuta(ctx, cfg, method, ridotto=True)
    method = base["metodo"]

    def rho(R):
        d = pd.DataFrame({"r": R, "l": ref}).dropna()
        if len(d) < 3 or d["r"].nunique() < 2:
            return float("nan")
        return float(spearmanr(d["r"], d["l"])[0])
    r0 = rho(base["tab"]["R_storico"])
    best, rb = M.valida_config(copy.deepcopy(cfg)), r0
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for _ in range(int(n)):
            c = _perturba(cfg, rng, spread, limite)
            r = rho(M.valuta(ctx, c, method, ridotto=True)["tab"]["R_storico"])
            if np.isfinite(r) and (not np.isfinite(rb) or r > rb + 1e-12):
                best, rb = c, r
    return {"proposta": best, "colonna": col, "rho_preimpostati": r0 if np.isfinite(r0) else None, "rho_proposta": rb if np.isfinite(rb) else None,
            "n_zone": int(pd.DataFrame({"r": base["tab"]["R_storico"], "l": ref}).dropna().shape[0]), "n": int(n), "seed": int(seed), "limite": float(limite), "spread": float(spread)}


# ---------------------------------------------------------------------------------------------------- interfaccia
def ottimizza(ctx, cfg, metodo="preimpostati", method=None, n_min_zone=N_MIN_ZONE, n=500, spread=0.4, seed=0, limite=LIMITE_MC):
    """Applica il metodo di pesatura. Ritorna (cfg_nuova, rapporto): rapporto = {metodo, applicato, avvisi, confronto (DataFrame), n_zone_distinte, note, stabilita (solo monte_carlo)}.
    cfg non viene modificata. Con meno di n_min_zone zone distinte, o gruppo senza variazione, restano i pesi preimpostati (con avviso)."""
    if metodo not in METODI_PESI:
        raise ValueError(f"PESI_METODO: {METODI_PESI}")
    cfg = M.valida_config(copy.deepcopy(cfg))
    rap = {"metodo": metodo, "applicato": False, "avvisi": [], "n_zone_distinte": None, "note": [], "stabilita": None}
    nuova = copy.deepcopy(cfg)
    if metodo == "preimpostati":
        rap["note"].append("pesi preimpostati (impostazione proposta, non validata)")
        rap["confronto"] = confronto_pesi(cfg, nuova)
        return nuova, rap
    if metodo == "uguali":
        nuova = pesi_uguali(cfg)
        rap["applicato"] = True
        rap["note"].append("pesi uguali dentro ogni gruppo; categorie di funzioni sensibili tutte 1")
        rap["confronto"] = confronto_pesi(cfg, nuova)
        return nuova, rap
    v = M.valuta(ctx, cfg, method, ridotto=True)
    n_zone = len(v["tab"])
    # zone distinte: righe diverse della matrice complessiva (E, V e tutti i punteggi del caldo)
    chiavi = pd.concat([v["tab"][["E", "V"]]] + [v["tab"][[f"SI_{s}_futuro"]] for s in v["attive"]], axis=1).dropna().round(9)
    rap["n_zone_distinte"] = int(len(chiavi.drop_duplicates()))
    if rap["n_zone_distinte"] < n_min_zone:
        rap["avvisi"].append(f"{metodo}: solo {rap['n_zone_distinte']} zone distinte (minimo {n_min_zone}): metodo non applicato, restano i pesi preimpostati")
        rap["confronto"] = confronto_pesi(cfg, nuova)
        return nuova, rap
    if metodo == "monte_carlo":
        mc = monte_carlo(ctx, cfg, method, n=n, spread=spread, seed=seed, limite=limite if limite is not None else LIMITE_MC)
        nuova = mc["proposta"]
        rap.update(applicato=True, stabilita=mc["stabilita"], sens=mc["sens"])
        rap["note"].append(f"proposta = estrazione con stabilita del rango massima fra {n} (limite +-{limite:.0%}, scarto {spread:g}, seme {seed}); nessuna validazione")
        rap["confronto"] = confronto_pesi(cfg, nuova)
        return nuova, rap
    if metodo == "lst_riferimento":
        lr = lst_riferimento(ctx, cfg, method, n=n, spread=spread, seed=seed, limite=limite if limite is not None else LIMITE_MC)
        if lr is None:
            rap["avvisi"].append("lst_riferimento: LST di zona non disponibile (esegui la sezione 5e con RUN_SENTINEL = True): restano i pesi preimpostati")
        else:
            nuova = lr["proposta"]
            rap["applicato"] = bool(lr["rho_proposta"] is not None and lr["rho_preimpostati"] is not None and lr["rho_proposta"] > lr["rho_preimpostati"] + 1e-12)
            rap["lst"] = {k: v for k, v in lr.items() if k != "proposta"}
            rap["note"].append(f"pesi scelti tra {lr['n']} estrazioni (limite +-{lr['limite']:.0%}, seme {lr['seed']}) per la massima correlazione di Spearman tra R storico e {lr['colonna']}: "
                               f"rho {lr['rho_preimpostati'] if lr['rho_preimpostati'] is None else round(lr['rho_preimpostati'], 3)} con i preimpostati, "
                               f"{lr['rho_proposta'] if lr['rho_proposta'] is None else round(lr['rho_proposta'], 3)} con la proposta ({lr['n_zone']} zone)")
            rap["note"].append("riferimento osservato ma indiretto: la LST non e il rischio ne la temperatura dell'aria, e verde e impermeabilizzazione influenzano sia i pesi sia la LST (circolarita); nessuna validazione")
            if not rap["applicato"]:
                rap["note"].append("nessuna estrazione migliora la correlazione: restano i pesi preimpostati")
                nuova = copy.deepcopy(cfg)
        rap["confronto"] = confronto_pesi(cfg, nuova)
        return nuova, rap
    f = {"entropia": pesi_entropia, "critic": pesi_critic}[metodo]
    for nome, ps in _gruppi(cfg).items():
        if nome == "categorie funzioni sensibili":
            continue
        X, ps_u = _matrice(v, cfg, nome, ps)
        if len(ps_u) == 0:
            continue
        if len(ps_u) == 1:
            continue                                       # un solo criterio: peso 1, nessun cambiamento utile
        if _distinte(X, n_zone) < n_min_zone:
            rap["avvisi"].append(f"{metodo}: gruppo '{nome}' con meno di {n_min_zone} zone distinte, restano i pesi preimpostati")
            continue
        X = X.dropna()
        w = f(X)
        if w is None:
            rap["avvisi"].append(f"{metodo}: gruppo '{nome}' senza variazione tra le zone, restano i pesi preimpostati")
            continue
        for i, p in enumerate(ps_u):
            _set(nuova, p, float(w.iloc[i]))
        rap["applicato"] = True
    rap["note"].append({"entropia": "pesi di entropia di Shannon sui punteggi 0-1 delle zone (periodi storico e futuro impilati)",
                        "critic": "pesi CRITIC (Diakoulaki et al. 1995) sui punteggi 0-1 delle zone (periodi storico e futuro impilati)"}[metodo])
    rap["note"].append("categorie di funzioni sensibili e pesi non presenti nei dati: restano i preimpostati")
    M.valida_config(nuova)
    rap["confronto"] = confronto_pesi(cfg, nuova)
    return nuova, rap
