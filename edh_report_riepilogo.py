# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Valutazione riassuntiva all'inizio del report (dopo la premessa normativa): tabella semaforo zona x sotto-indice, testo generato dai dati e radar storico-futuro per zona.

Tutto e calcolato dai dati del rischio (GeoDataFrame con H, E, V, R, sotto-indici e attrs): nessuna frase e fissa tranne le definizioni; ogni numero del testo e riprodotto
nelle tabelle (riepilogo() ritorna sia le tabelle sia le frasi, cosi i test confrontano i numeri).

Semaforo (soglie dichiarate nel report):
- soglie ASSOLUTE sui punteggi 0-1 dei sotto-indici di pericolo, di H, di R e di E e V quando tutte le componenti hanno normalizzazione assoluta: verde fino a 0,4 (classi molto basso e basso),
  giallo fino a 0,6 (medio), rosso fino a 1 (alto, molto alto); oltre 1 (pericolo oltre il range) alto (oltre il range), severo, estremo, critico (edh_scala_pericolo);
- soglie RELATIVE all'area per E e V quando almeno una componente e relativa (min-max tra zone, solo per specifiche esplicite: le funzioni sensibili sono assolute dall'11/12/2026): terzili dei valori tra le zone (basso terzile verde, medio giallo,
  alto rosso); con meno di 3 zone o valori tutti uguali la cella non e colorata (n.d.).
I tre parametri piu critici di ogni zona sono i tre punteggi piu alti (periodo futuro) tra gli indicatori di pericolo e le componenti di E e V.
Soglie e colori sono scelte di progetto, non soglie di legge."""
import numpy as np
import pandas as pd

import edh_scala_pericolo as SP

SOGLIA_VERDE, SOGLIA_GIALLO = 0.4, 0.6          # fino a 0,4 verde (molto basso, basso), fino a 0,6 giallo (medio), fino a 1 rosso (alto, molto alto): limiti delle classi del modello
LIVELLI = ("verde", "giallo", "rosso", "alto oltre il range", "severo", "estremo", "critico")
LIVELLI_BREVI = {"verde": "verde", "giallo": "giallo", "rosso": "rosso", "alto oltre il range": "alto oltre", "severo": "severo", "estremo": "estremo", "critico": "critico", "n.d.": "n.d."}
COLORI = {"verde": "C6E5C0", "giallo": "FFF2A8", "rosso": "F4A6A0", "alto oltre il range": "E06666", "severo": "C0392B", "estremo": "8E1B1B", "critico": "3B0A0A", "n.d.": "E7E6E6"}
TESTO_BIANCO = ("estremo", "critico", "severo")      # solo sfondi scuri; il colore del testo e comunque scelto per contrasto WCAG (colore_testo)
COLORE_INTESTAZIONE = "DDE6F0"
CONTRASTO_MINIMO = 4.5                            # WCAG AA per testo normale
NOMI_BREVI = {"caldo_diurno": "Caldo diurno", "caldo_notturno": "Caldo notturno", "precipitazioni": "Precipitazioni", "siccita": "Siccità", "vento": "Vento", "incendi": "Incendi",
              "E": "Esposizione", "V": "Vulnerabilità", "H": "Pericolo"}
MAX_RIGHE_TABELLA = 40
MAX_ZONE_RADAR = 6                                # zone per figura radar (2 colonne x 3 righe)
COLONNE_RADAR = 2
MAX_FIGURE_RADAR = 2
NOMI_EV = {"densita_ab_km2": "Densità di popolazione", "funzioni_sensibili": "Funzioni sensibili", "anziani_pct": "Popolazione anziana",
           "impermeabilizzazione_pct": "Impermeabilizzazione", "verde_pct": "Scarsità di verde"}


def _luminanza(esa):
    c = [int(esa[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def contrasto(esa1, esa2):
    """Rapporto di contrasto WCAG tra due colori esadecimali (da 1 a 21)."""
    a, b = sorted((_luminanza(esa1), _luminanza(esa2)), reverse=True)
    return (a + 0.05) / (b + 0.05)


def colore_testo(sfondo):
    """Colore del testo (esadecimale) con il contrasto maggiore sullo sfondo: nero o bianco; sempre esplicito (il colore automatico del programma di
    videoscrittura puo diventare bianco su sfondi medi e lasciare testo poco leggibile)."""
    return "FFFFFF" if contrasto("FFFFFF", sfondo) > contrasto("000000", sfondo) else "000000"


def n2(x, nd=2):
    return "n.d." if x is None or not np.isfinite(x) else f"{x:.{nd}f}".replace(".", ",")


def livello_assoluto(v):
    """Livello del semaforo di un punteggio con soglie assolute."""
    if v is None or not np.isfinite(v):
        return "n.d."
    if v <= SOGLIA_VERDE:
        return "verde"
    if v <= SOGLIA_GIALLO:
        return "giallo"
    if v <= 1.0 + 1e-9:
        return "rosso"
    return {"alto (oltre il range)": "alto oltre il range"}.get(str(SP.classifica([v]).iloc[0]), str(SP.classifica([v]).iloc[0]))


def tagli_relativi(valori):
    """Terzili (t1, t2) dei valori tra le zone, oppure None se meno di 3 valori validi o tutti uguali (soglia relativa non definita)."""
    v = pd.to_numeric(pd.Series(valori), errors="coerce").dropna()
    if len(v) < 3 or float(v.max() - v.min()) < 1e-12:
        return None
    return tuple(float(x) for x in np.percentile(v, [100 / 3, 200 / 3]))


def livello_relativo(v, tagli):
    if v is None or not np.isfinite(v) or tagli is None:
        return "n.d."
    return "verde" if v <= tagli[0] else ("giallo" if v <= tagli[1] else "rosso")


def _ev_relativo(risk, gruppo):
    """True se almeno una componente del gruppo (E o V) con peso > 0 ha normalizzazione relativa (min-max tra zone)."""
    spec = (getattr(risk, "attrs", None) or {}).get("ev_spec") or {}
    return any(v.get("group") == gruppo and float(v.get("weight", 0)) > 0 and str(v.get("norm", "absolute")).lower() not in ("absolute", "assoluta", "abs")
               for v in spec.values())


def _colonne(risk):
    """Colonne del riepilogo: lista di dict(chiave, nome, storico, futuro, modo) con modo 'assoluta' o 'relativa'; solo quelle con almeno un valore."""
    a = getattr(risk, "attrs", None) or {}
    cols = []
    if a.get("modello") == "multi":
        import edh_rischio_sottoindici as M
        for s, info in (a.get("sottoindici") or {}).items():
            if s in M.SOTTOINDICI and info.get("usati") and f"SI_{s}_futuro" in risk.columns:
                cols.append(dict(chiave=s, nome=M.SOTTOINDICI[s][0], storico=f"SI_{s}_storico", futuro=f"SI_{s}_futuro", modo="assoluta", tipo="pericolo"))
    else:
        cols.append(dict(chiave="H", nome="Pericolo H", storico="H_storico", futuro="H_futuro", modo="assoluta", tipo="pericolo"))
    cols.append(dict(chiave="E", nome="Esposizione E", storico="E", futuro="E", modo="relativa" if _ev_relativo(risk, "E") else "assoluta", tipo="ev"))
    cols.append(dict(chiave="V", nome="Vulnerabilità V", storico="V", futuro="V", modo="relativa" if _ev_relativo(risk, "V") else "assoluta", tipo="ev"))
    cols.append(dict(chiave="R", nome="Rischio R" + (" (caldo)" if a.get("modello") == "multi" else ""), storico="R_storico", futuro="R_futuro", modo="assoluta", tipo="rischio"))
    return [c for c in cols if c["futuro"] in risk.columns and pd.to_numeric(risk[c["futuro"]], errors="coerce").notna().any()]


def punteggi_indicatori(risk):
    """DataFrame zone x parametro (periodo futuro) con i punteggi degli indicatori di pericolo usati e delle componenti di E e V, e dict parametro -> (nome, modo)."""
    a = getattr(risk, "attrs", None) or {}
    zid = risk["zone_id"].astype(str).values
    out, nomi = {}, {}
    import edh_labels as LB
    if a.get("modello") == "multi":
        import edh_rischio_sottoindici as M
        for s, info in (a.get("sottoindici") or {}).items():
            if s not in M.SOTTOINDICI or not info.get("usati"):
                continue
            t = M.tabella_sottoindice(risk, s, "futuro")
            for k in t.columns[2 if t.columns[1].startswith("R_sub") else 1:]:
                if k not in out:
                    out[k] = pd.Series(t[k].values, index=zid)
                    nomi[k] = (LB.indicator_label(k), "assoluta")
    else:
        cfg = a.get("hazard_cfg") or {}
        tab = (a.get("tables") or {}).get("futuro")
        if tab is not None:
            with SP.usa(*SP.da_attrs(risk)):
                for k, v in cfg.items():
                    if k in tab.columns:
                        out[k] = pd.Series(SP.norma_pericolo(tab[k], *v[1]).reindex(risk["zone_id"]).values, index=zid)
                        nomi[k] = (LB.indicator_label(k), "assoluta")
    spec = a.get("ev_spec") or {}
    for c in [c for c in risk.columns if str(c).startswith("Z_")]:
        k = c[2:]
        sp = spec.get(k) or {}
        if float(sp.get("weight", 1)) <= 0 or k not in NOMI_EV and k not in spec:
            continue
        out[c] = pd.Series(pd.to_numeric(risk[c], errors="coerce").values, index=zid)
        rel = str(sp.get("norm", "absolute")).lower() not in ("absolute", "assoluta", "abs")
        nomi[c] = (NOMI_EV.get(k) or LB.indicator_label(k), "relativa" if rel else "assoluta")
    return pd.DataFrame(out), nomi


def parametri_critici(risk, n=3):
    """DataFrame zone_id x (1, 2, 3) di tuple (nome, punteggio, livello): i n punteggi piu alti (futuro) per zona. Indicatori e componenti con soglia relativa sono colorati con i terzili tra le zone."""
    P, nomi = punteggi_indicatori(risk)
    righe = {}
    tagli = {k: tagli_relativi(P[k]) for k in P.columns if nomi[k][1] == "relativa"}
    for z, r in P.iterrows():
        v = r.dropna().sort_values(ascending=False, kind="stable")
        elenco = []
        for k, x in v.iloc[:n].items():
            lv = livello_relativo(x, tagli[k]) if nomi[k][1] == "relativa" else livello_assoluto(x)
            elenco.append((nomi[k][0] + (" (relativo)" if nomi[k][1] == "relativa" else ""), float(x), lv))
        righe[z] = elenco + [None] * (n - len(elenco))
    return pd.DataFrame.from_dict(righe, orient="index", columns=list(range(1, n + 1)))


def tabella_semaforo(risk):
    """Tabella dei valori (futuro) e dei livelli: ritorna (colonne, valori DataFrame zone x colonna, livelli DataFrame, tagli relativi)."""
    cols = _colonne(risk)
    zid = risk["zone_id"].astype(str).values
    val = pd.DataFrame({c["chiave"]: pd.to_numeric(risk[c["futuro"]], errors="coerce").values for c in cols}, index=zid)
    liv, tagli = pd.DataFrame(index=zid), {}
    for c in cols:
        if c["modo"] == "relativa":
            tagli[c["chiave"]] = tagli_relativi(val[c["chiave"]])
            liv[c["chiave"]] = [livello_relativo(v, tagli[c["chiave"]]) for v in val[c["chiave"]]]
        else:
            liv[c["chiave"]] = [livello_assoluto(v) for v in val[c["chiave"]]]
    return cols, val, liv, tagli


# ---------------------------------------------------------------------------------------------------- testo generato dai dati
def _classe(v):
    return str(SP.classifica([v]).iloc[0]) if np.isfinite(v) else "n.d."


def _segno(d, nd=2):
    return ("+" if d >= 0 else "−") + n2(abs(d), nd)


def _verbo(d, soglia=0.005):
    return "invariato" if abs(d) < soglia else ("in aumento" if d > 0 else "in calo")


def testo_riepilogo(risk, zones=None):
    """Elenco di frasi generate dai dati (nessuna frase senza numeri a supporto). zones: GeoDataFrame con le colonne sat_* e mob_* (facoltativo)."""
    a = getattr(risk, "attrs", None) or {}
    zid = risk["zone_id"].astype(str).values
    n = len(risk)
    fr = []
    Rf = pd.Series(pd.to_numeric(risk["R_futuro"], errors="coerce").values, index=zid) if "R_futuro" in risk.columns else None
    Rs = pd.Series(pd.to_numeric(risk["R_storico"], errors="coerce").values, index=zid) if "R_storico" in risk.columns else None
    if Rf is not None and Rf.notna().any():
        cl = SP.classifica(Rf).value_counts()
        cl = [f"{int(v)} {k}" for k, v in cl.items() if v > 0]
        una = int(n) == 1   # una sola zona: frasi al singolare, niente intervalli «da X a X», classifiche e confronti tra zone
        s = (f"Zona analizzata: {zid.iloc[0] if hasattr(zid, 'iloc') else list(zid)[0]}. Rischio R (indice di screening) nel periodo futuro {n2(Rf.mean())}" if una
             else f"Zone analizzate: {n}. Rischio R (indice di screening) medio nel periodo futuro {n2(Rf.mean())}")
        if Rs is not None and Rs.notna().any():
            d = float((Rf - Rs).mean())
            if una:
                s += f" contro {n2(Rs.mean())} nel periodo storico (variazione {_segno(d)}, {_verbo(d)})"
            else:
                s += f" contro {n2(Rs.mean())} nel periodo storico (variazione media {_segno(d)}, {_verbo(d)}; da {_segno(float((Rf - Rs).min()))} a {_segno(float((Rf - Rs).max()))} tra le zone)"
        s += ("; classe del periodo futuro: " if una else "; classi del periodo futuro: ") + ", ".join(cl) + "."
        fr.append(s)
        top = Rf.sort_values(ascending=False, kind="stable").head(3)
        if not una:
            fr.append("Zone più esposte nel periodo futuro (R più alto): " + "; ".join(f"{z} ({n2(v)}, {_classe(v)})" for z, v in top.items()) + ".")
        if Rs is not None and Rs.notna().any() and not una:
            dd = (Rf - Rs).dropna()
            z = dd.idxmax()
            fr.append(f"Maggiore variazione di R tra storico e futuro: zona {z} ({_segno(float(dd[z]))}, da {n2(Rs[z])} a {n2(Rf[z])}).")
    cols, val, liv, tagli = tabella_semaforo(risk)
    for c in cols:
        if c["tipo"] != "pericolo":
            continue
        f = pd.Series(pd.to_numeric(risk[c["futuro"]], errors="coerce").values, index=zid)
        s_ = pd.Series(pd.to_numeric(risk[c["storico"]], errors="coerce").values, index=zid) if c["storico"] in risk.columns else None
        if not f.notna().any():
            continue
        t = f"{c['nome']}: media {n2(f.mean())} nel futuro"
        if s_ is not None and s_.notna().any():
            t += f" contro {n2(s_.mean())} nello storico ({_segno(float((f - s_).mean()))})"
        n_oltre = int((f > 1.0 + 1e-9).sum())
        if n_oltre:
            t += (f"; la zona supera il limite alto del range (punteggio {n2(f.max())} > 1)" if int(f.notna().sum()) == 1
                  else f"; {n_oltre} zone su {int(f.notna().sum())} oltre il limite alto del range (punteggio > 1), massimo {n2(f.max())} in {f.idxmax()}")
        fr.append(t + ".")
    P, nomi = punteggi_indicatori(risk)
    haz = [k for k in P.columns if not str(k).startswith("Z_")]
    sup = []
    for k in haz:
        x = P[k].dropna()
        k_oltre = int((x > 1.0 + 1e-9).sum())
        if k_oltre:
            sup.append((k_oltre, nomi[k][0], int(len(x)), float(x.max())))
    if sup:
        sup.sort(key=lambda r: (-r[0], r[1]))
        fr.append("Indicatori di pericolo oltre il limite alto del range nel periodo futuro (punteggio > 1): " + "; ".join(f"{nome} in {k} zone su {tot} (massimo {n2(m)})" for k, nome, tot, m in sup[:5])
                  + (f"; altri {len(sup) - 5}" if len(sup) > 5 else "") + ". Se il range è stato scelto prima di vedere i dati, valuta la calibrazione (opzionale).")
    elif haz:
        fr.append("Nessun indicatore di pericolo supera il limite alto del range nel periodo futuro (punteggi tutti ≤ 1).")
    # mobilita
    if "SI_mobilita" in risk.columns and pd.to_numeric(risk["SI_mobilita"], errors="coerce").notna().any():
        m = pd.Series(pd.to_numeric(risk["SI_mobilita"], errors="coerce").values, index=zid).dropna()
        mb = a.get("mobilita") or {}
        dest = " e ".join(x for x, f_ in (("E", mb.get("entra_in_E")), ("V", mb.get("entra_in_V"))) if f_)
        fr.append(f"Mobilità (punteggio diagnostico 0-1, 1 = più esposto o meno capace): " + (f"valore {n2(m.mean())} nella zona {m.index[0]}; " if len(m) == 1 else f"media {n2(m.mean())}, massimo in {m.idxmax()} ({n2(m.max())}), minimo in {m.idxmin()} ({n2(m.min())}); ")
                  + (f"entra in {dest}." if dest else "non entra in E né in V in questa elaborazione."))
    # Sentinel
    if zones is not None and len(zones):
        import edh_sentinel_analisi as SN
        zz = zones.copy()
        zz["zone_id"] = zz["zone_id"].astype(str)
        zz = zz.set_index("zone_id")
        disp = SN.disponibili(zones)
        parti = []
        if "sat_lst_giorno_c" in disp:
            v = pd.to_numeric(zz["sat_lst_giorno_c"], errors="coerce").dropna()
            if len(v):
                parti.append(f"temperatura superficiale diurna estiva media {n2(v.mean(), 1)} °C (da {n2(v.min(), 1)} °C in {v.idxmin()} a {n2(v.max(), 1)} °C in {v.idxmax()})")
        if "sat_suhi_giorno_k" in disp:
            v = pd.to_numeric(zz["sat_suhi_giorno_k"], errors="coerce").dropna()
            if len(v):
                parti.append(f"anomalia diurna rispetto alla media d'area massima in {v.idxmax()} ({_segno(float(v.max()), 1)} K)")
        if "sat_ndvi_estivo" in disp:
            v = pd.to_numeric(zz["sat_ndvi_estivo"], errors="coerce").dropna()
            if len(v):
                parti.append(f"NDVI estivo medio {n2(v.mean())} (minimo {n2(v.min())} in {v.idxmin()})")
        if parti:
            fr.append("Osservazioni satellitari: " + "; ".join(parti) + ". La temperatura superficiale non è la temperatura dell'aria.")
    return fr


def riepilogo(risk, zones=None):
    """Tutti i dati della valutazione riassuntiva: colonne, valori, livelli, tagli relativi, parametri critici, frasi."""
    cols, val, liv, tagli = tabella_semaforo(risk)
    return {"colonne": cols, "valori": val, "livelli": liv, "tagli": tagli, "critici": parametri_critici(risk), "testo": testo_riepilogo(risk, zones),
            "ordine": list(pd.Series(val["R"] if "R" in val else val.iloc[:, -1]).sort_values(ascending=False, kind="stable").index)}


def legenda_soglie(tagli=None, colonne=None):
    """Frasi che dichiarano le soglie del semaforo (assolute e relative)."""
    s = [f"Soglie assolute sui punteggi (scala 0-1 dei range del modello): verde fino a {n2(SOGLIA_VERDE, 1)}, giallo fino a {n2(SOGLIA_GIALLO, 1)}, rosso fino a 1; oltre 1 (pericolo oltre il range): "
         "alto oltre il range fino a 1,25, severo fino a 1,5, estremo fino a 2, critico oltre 2. Soglie e colori sono scelte di progetto, non soglie di legge."]
    s.append(f"Corrispondenza con le classi del modello usate nel testo sopra (stessi limiti di R e dei sotto-indici): verde = molto basso e basso (fino a {n2(SOGLIA_VERDE, 1)}), \
giallo = medio (fino a {n2(SOGLIA_GIALLO, 1)}), rosso = alto e molto alto (fino a 1).")
    rel = [c for c in (colonne or []) if c["modo"] == "relativa"]
    if rel:
        txt = []
        for c in rel:
            tg = (tagli or {}).get(c["chiave"])
            txt.append(f"{c['nome']}: " + (f"verde fino a {n2(tg[0])}, giallo fino a {n2(tg[1])}, rosso oltre" if tg else "non definita (meno di 3 zone o valori uguali)"))
        s.append("Soglie relative all'area (terzili dei valori tra le zone dell'elaborazione, valide solo in questa area) dove il punteggio ha componenti con normalizzazione relativa: " + "; ".join(txt) + ".")
    s.append("Il valore mostrato è quello del periodo futuro; esposizione E e vulnerabilità V sono uguali nei due periodi.")
    return s


# ---------------------------------------------------------------------------------------------------- radar
def dati_radar(risk):
    """(assi, storico DataFrame zone x asse, futuro DataFrame, nomi) per il radar: sotto-indici di pericolo (o H nel modello legacy), E e V."""
    cols = [c for c in _colonne(risk) if c["tipo"] != "rischio"]
    zid = risk["zone_id"].astype(str).values
    sto = pd.DataFrame({c["chiave"]: pd.to_numeric(risk[c["storico"]], errors="coerce").values for c in cols}, index=zid)
    fut = pd.DataFrame({c["chiave"]: pd.to_numeric(risk[c["futuro"]], errors="coerce").values for c in cols}, index=zid)
    return [c["chiave"] for c in cols], sto, fut, {c["chiave"]: c["nome"] for c in cols}


def figure_radar(risk, path=None, dpi=150, ordine=None):
    """Radar per zona (storico contro futuro) in pagine da MAX_ZONE_RADAR zone (2 colonne), stile edh_figure, larghezza utile 16,6 cm. Ritorna la lista di (fig, [zone_id])
    e, se path e indicato (stringa con {i} oppure Path), salva i PNG e ritorna la lista dei percorsi. Zone ordinate per R futuro decrescente (le prime MAX_FIGURE_RADAR x MAX_ZONE_RADAR)."""
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.lines import Line2D
    import edh_figure as F
    assi, sto, fut, nomi = dati_radar(risk)
    if len(assi) < 3:
        return []
    zone = list(ordine) if ordine is not None else list(fut.index)
    zone = [z for z in zone if z in fut.index][:MAX_ZONE_RADAR * MAX_FIGURE_RADAR]
    vmax = max(1.25, float(np.nanmax(np.r_[sto.loc[zone].values.ravel(), fut.loc[zone].values.ravel()]))) if zone else 1.0
    vmax = float(np.ceil(vmax * 4 - 1e-9) / 4)
    ang = np.linspace(0, 2 * np.pi, len(assi), endpoint=False)
    ang_c = np.r_[ang, ang[:1]]
    pagine = [zone[i:i + MAX_ZONE_RADAR] for i in range(0, len(zone), MAX_ZONE_RADAR)]
    risultati = []
    brevi = [F.a_capo(NOMI_BREVI.get(k, nomi[k]), 2.0, F.FS["tick"], chiaro=False) for k in assi]
    leg_assi = "Il cerchio tratteggiato indica il limite alto del range (punteggio 1): oltre il cerchio il pericolo è oltre il range."
    for ip, pz in enumerate(pagine):
        ncol = min(COLONNE_RADAR, len(pz))
        nrig = int(np.ceil(len(pz) / ncol))
        testo = F.a_capo(leg_assi, F.LARGHEZZA_UTILE_CM - 0.4, F.FS["nota"])
        n_righe_nota = testo.count("\n") + 1
        h_nota = 0.45 * n_righe_nota + 0.9
        alt = nrig * 7.0 + h_nota + 0.6
        alt = min(alt, F.ALTEZZA_MAX_CM)
        fig = Figure(figsize=(F.LARGHEZZA_UTILE_CM * F.CM, alt * F.CM), dpi=dpi)
        FigureCanvasAgg(fig)
        corpo = (alt - h_nota) / alt
        for i, z in enumerate(pz):
            r_, c_ = divmod(i, ncol)
            w = 1 / ncol
            h = corpo / nrig
            lato = min(w * F.LARGHEZZA_UTILE_CM - 4.2, 4.4, h * alt - 2.3)             # asse quadrato (cm): spazio ai lati per i nomi degli assi e sopra per il titolo
            x0 = c_ * w + (w - lato / F.LARGHEZZA_UTILE_CM) / 2
            y0 = (h_nota / alt) + (nrig - r_ - 1) * h + 0.65 / alt
            ax = fig.add_axes([x0, y0, lato / F.LARGHEZZA_UTILE_CM, lato / alt], projection="polar")
            ax.set_theta_offset(np.pi / 2)
            ax.set_theta_direction(-1)
            ax.set_ylim(0, vmax)
            ax.set_xticks(ang)
            ax.set_xticklabels([])
            for a_, nome_ in zip(ang, brevi):             # nomi degli assi fuori dal cerchio, allineati dal lato dell'asse (mai sopra il cerchio)
                sx, cy = np.sin(a_), np.cos(a_)
                ax.text(a_, vmax * 1.13, nome_, fontsize=F.FS["tick"], ha="left" if sx > 0.3 else ("right" if sx < -0.3 else "center"),
                        va="bottom" if cy > 0.3 else ("top" if cy < -0.3 else "center"), clip_on=False, linespacing=1.0)
            ax.set_yticks([0.5, 1.0] + ([vmax] if vmax > 1.0 else []))
            ax.set_yticklabels([])
            ax.tick_params(pad=7)
            ax.grid(True, linewidth=0.4, color="#999999")
            ax.plot(np.linspace(0, 2 * np.pi, 121), np.ones(121), linestyle="--", linewidth=1.3, color="#B03030", zorder=5)
            for dfx, col, lab in ((sto, "#5B7DB1", "Storico"), (fut, "#D9822B", "Futuro")):
                v = dfx.loc[z, assi].astype(float).values
                v = np.where(np.isfinite(v), v, 0.0)
                vv = np.r_[v, v[:1]]
                ax.plot(ang_c, vv, color=col, linewidth=1.4, label=lab)
                ax.fill(ang_c, vv, color=col, alpha=0.18)
            ax.set_title(F.a_capo(str(z), 5.0, F.FS["pannello"], max_righe=1), fontsize=F.FS["pannello"], pad=30)
        handles = [Line2D([0], [0], color="#5B7DB1", linewidth=1.6), Line2D([0], [0], color="#D9822B", linewidth=1.6), Line2D([0], [0], color="#B03030", linestyle="--", linewidth=1.0)]
        fig.legend(handles, ["Storico", "Futuro", "Limite alto del range (1)"], loc="lower center", bbox_to_anchor=(0.5, (h_nota - 0.75) / alt), ncol=3, fontsize=F.FS["legenda"], frameon=False)
        fig.text(0.5, 0.2 / alt, testo, ha="center", va="bottom", fontsize=F.FS["nota"])
        meta = dict(tipo="radar_zone", titolo="Sotto-indici per zona, storico e futuro", assi=[nomi[k] for k in assi], zone=pz, vmax=vmax, pagina=ip + 1, pagine=len(pagine))
        fig._edh_meta = meta
        risultati.append((fig, pz))
    if path is None:
        return risultati
    out = []
    for i, (fig, pz) in enumerate(risultati):
        p = str(path).format(i=i + 1) if "{i}" in str(path) else (str(path) if len(risultati) == 1 else str(path).replace(".png", f"_{i + 1}.png"))
        out.append(F.salva(fig, p, dpi, fig._edh_meta))
    return out


# ---------------------------------------------------------------------------------------------------- documento
def _cella(cell, testo, livello=None, size=7, bold=False, intestazione=False):
    """Cella centrata; con livello sfondo del semaforo e testo nero o bianco a contrasto WCAG >= 4,5; intestazione: sfondo azzurro chiaro e testo nero."""
    from docx.shared import Pt, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    import edh_report as R
    cell.text = ""
    r = cell.paragraphs[0].add_run(testo)
    r.font.size = Pt(size)
    r.bold = bold
    cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
    sfondo = COLORI[livello] if livello else (COLORE_INTESTAZIONE if intestazione else None)
    if sfondo:
        R._shade(cell, sfondo)
    r.font.color.rgb = RGBColor.from_string(colore_testo(sfondo) if sfondo else "000000")


def _imbottitura(tabella, alto_basso=50, lati=70):
    """Margini interni delle celle (in ventesimi di punto: 50 = 2,5 pt sopra e sotto) perche il testo non tocchi i bordi."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    pr = tabella._tbl.tblPr
    for vecchio in pr.findall(qn("w:tblCellMar")):
        pr.remove(vecchio)
    mar = OxmlElement("w:tblCellMar")
    for lato, v in (("top", alto_basso), ("left", lati), ("bottom", alto_basso), ("right", lati)):
        e = OxmlElement(f"w:{lato}")
        e.set(qn("w:w"), str(v))
        e.set(qn("w:type"), "dxa")
        mar.append(e)
    pr.append(mar)


def _titoletto(doc, testo):
    """Titoletto in grassetto: spazio sopra, unito alla tabella o figura che segue."""
    from docx.shared import Pt
    p = doc.add_paragraph(testo)
    p.runs[0].bold = True
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    return p


def _nota(doc, testo, pt=8):
    """Nota sotto una tabella: spazio sopra per staccarla dall'ultima riga."""
    from docx.shared import Pt
    p = doc.add_paragraph(testo)
    p.runs[0].font.size = Pt(pt)
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(3)
    return p


def add_section(doc, risk, zones=None, png_dir=None, dpi=150, state=None, radar=True):
    """Aggiunge «Valutazione riassuntiva» (titolo non numerato come la premessa normativa): testo, tabella semaforo, parametri critici e radar. Ritorna il dict di riepilogo()."""
    from docx.shared import Pt, Cm
    import edh_figure as F
    from pathlib import Path
    d = riepilogo(risk, zones)
    cols, val, liv = d["colonne"], d["valori"], d["livelli"]
    doc.add_heading("Valutazione riassuntiva", 1)
    p = doc.add_paragraph("Sintesi generata automaticamente dai risultati di questa elaborazione: ogni numero compare nelle tabelle seguenti. Indice di screening relativo, non un giudizio di rischio con valore regolatorio.")
    p.runs[0].font.size = Pt(9)
    for s in d["testo"]:
        doc.add_paragraph(s, style="List Bullet")
    _titoletto(doc, "Semaforo per zona e sotto-indice (periodo futuro)")
    ordine = d["ordine"][:MAX_RIGHE_TABELLA]
    t = doc.add_table(rows=1, cols=1 + len(cols))
    t.style = "Table Grid"
    _imbottitura(t)
    _cella(t.rows[0].cells[0], "Zona", size=7, bold=True, intestazione=True)
    for j, c in enumerate(cols):
        _cella(t.rows[0].cells[j + 1], c["nome"] + (" (rel.)" if c["modo"] == "relativa" else ""), size=7, bold=True, intestazione=True)
    for z in ordine:
        cells = t.add_row().cells
        _cella(cells[0], str(z), size=7)
        for j, c in enumerate(cols):
            lv = liv.loc[z, c["chiave"]]
            _cella(cells[j + 1], f"{n2(val.loc[z, c['chiave']])} {LIVELLI_BREVI[lv]}", lv, size=7)
    larg = (16.6 - 1.6) / max(1, len(cols))
    for row in t.rows:
        row.cells[0].width = Cm(1.6)
        for j in range(len(cols)):
            row.cells[j + 1].width = Cm(larg)
    if len(d["ordine"]) > len(ordine):
        _nota(doc, f"Mostrate {len(ordine)} zone su {len(d['ordine'])}, ordinate per R futuro decrescente.", 9)
    for s in legenda_soglie(d["tagli"], cols):
        _nota(doc, s)
    cr = d["critici"].reindex(ordine)
    _titoletto(doc, "Tre parametri più critici per zona (punteggio più alto, periodo futuro)")
    t2 = doc.add_table(rows=1, cols=4)
    t2.style = "Table Grid"
    _imbottitura(t2)
    for j, h in enumerate(("Zona", "1° parametro", "2° parametro", "3° parametro")):
        _cella(t2.rows[0].cells[j], h, size=7, bold=True, intestazione=True)
    for z in ordine:
        cells = t2.add_row().cells
        _cella(cells[0], str(z), size=7)
        for j in (1, 2, 3):
            x = cr.loc[z, j] if z in cr.index else None
            if x is None or (isinstance(x, float) and np.isnan(x)):
                _cella(cells[j], "-", size=7)
            else:
                _cella(cells[j], f"{x[0]}: {n2(x[1])}", x[2], size=7, bold=True)
    for row in t2.rows:
        row.cells[0].width = Cm(1.6)
        for j in (1, 2, 3):
            row.cells[j].width = Cm(5.0)
    figs = figure_radar(risk, ordine=d["ordine"], dpi=dpi) if radar else []   # radar=False: il report usa il radar ampliato di edh_adattamento
    if figs:
        _titoletto(doc, "Sotto-indici per zona: storico e futuro")
        for i, (fig, pz) in enumerate(figs):
            nome = f"radar_sotto_indici_{i + 1}.png"
            base = Path(png_dir) if png_dir else Path(doc_tmp())
            base.mkdir(parents=True, exist_ok=True)
            p_ = F.salva(fig, base / nome, dpi, fig._edh_meta)
            F.inserisci(doc, p_)
            if state is not None:
                import edh_report as R
                R._caption(doc, state, f"Radar dei sotto-indici (storico e futuro) per le zone {', '.join(pz)}; il cerchio tratteggiato è il limite alto del range (punteggio 1).")
    return d


def doc_tmp():
    import tempfile
    return tempfile.mkdtemp(prefix="radar_")


def aggiungi(doc, risk, zones=None, png_dir=None, dpi=150, state=None, radar=True):
    """Come add_section ma senza mai interrompere il report: in caso di errore scrive un paragrafo che lo dichiara e avvisa. Ritorna il dict di riepilogo o None."""
    if risk is None or len(risk) == 0:
        return None
    import warnings
    try:
        return add_section(doc, risk, zones, png_dir=png_dir, dpi=dpi, state=state, radar=radar)
    except Exception as e:      # il report non si ferma per la sintesi: l'errore e dichiarato nel documento
        warnings.warn(f"valutazione riassuntiva non generata: {e}")
        doc.add_paragraph(f"Valutazione riassuntiva non generata ({type(e).__name__}: {e}).")
        return None
