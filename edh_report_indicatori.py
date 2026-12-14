# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Sezione di report per indicatori descrittivi per zona di un modulo (edh_erba_acqua, edh_terreno): per ogni indicatore descrizione in linguaggio chiaro, tabella dei valori d'area
(zone con dato, minimo, mediana, media, massimo), grafico a barre per zona, mappa per zona su sfondo satellitare Esri con scala sotto la mappa (edh_figure) e didascalia coerente con la tabella.

Un modulo `mod` deve avere COLONNE, ETICHETTE, UNITA, CMAP, NOME_FILE, DESCRIZIONI, LIMITI e sintesi_valori(zones). Un indicatore senza dati e dichiarato n.d. (nessun zero sostitutivo).
"""
from pathlib import Path

import numpy as np
import pandas as pd

DIDASCALIA = "su sfondo satellitare Esri World Imagery; valore per zona, bordo nero: zone"


def _f(x, nd=1):
    return "n.d." if x is None or not np.isfinite(float(x)) else f"{float(x):.{nd}f}".replace(".", ",")


def _nd(mod, col):
    return int(getattr(mod, "DECIMALI", {}).get(col, 2))


def _etichetta_unita(mod, col):
    u = mod.UNITA.get(col, "")
    return mod.ETICHETTE[col] + (f" [{u}]" if u else "")


def intervallo(mod, col, valori):
    """(vmin, vmax) della scala dei colori: 0-100 per le quote percentuali, altrimenti estremi tondi (1, 2, 2,5, 5 per 10^k) che includono minimo e massimo dei dati."""
    if mod.UNITA.get(col) == "%":
        return 0.0, 100.0
    import edh_figure as F
    lo, hi = float(np.nanmin(valori)), float(np.nanmax(valori))
    if not hi > lo:
        return lo, lo + 1e-9
    lo, hi, _ = F.scala_tonda(lo, hi)                   # estremi tondi che includono minimo e massimo reali
    return lo, hi


def mappa_png(mod, zones, col, path, dpi=150, basemap=True, basemap_source="Esri.WorldImagery"):
    """PNG per zona di un indicatore (edh_export.static_risk_map, A4, scala sotto la mappa). Ritorna il percorso, o None se la colonna manca o non ha valori."""
    import edh_export as X
    if col not in zones.columns:
        return None
    v = pd.to_numeric(zones[col], errors="coerce")
    if not v.notna().any():
        return None
    g = zones.to_crs(4326).copy()
    g["_v"] = v.values
    lo, hi = intervallo(mod, col, v.values)
    unita = mod.UNITA.get(col, "")
    X.static_risk_map(g, "_v", title=mod.ETICHETTE[col], cmap=mod.CMAP[col], vmin=lo, vmax=hi, label=mod.ETICHETTE[col] + (f" ({unita})" if unita else ""),
                      basemap=basemap, basemap_source=basemap_source, path=path, dpi=dpi, meta=dict(indicatore=col, unita=unita))
    return Path(path)


def grafico_barre(mod, zones, col, path, dpi=150, max_zone=40):
    """Barre del valore per zona (piena larghezza utile, stile edh_figure; senza pyplot, quindi senza toccare rcParams). Ritorna il percorso o None se non ci sono valori.
    Con piu di max_zone zone si mostrano le prime max_zone per valore decrescente e il titolo lo dichiara."""
    import edh_figure as F
    if col not in zones.columns:
        return None
    v = pd.to_numeric(zones[col], errors="coerce")
    if not v.notna().any():
        return None
    nomi = zones["zone_id"].astype(str).values if "zone_id" in zones.columns else np.array([str(i) for i in zones.index])
    d = pd.DataFrame({"z": nomi, "v": v.values}).dropna()
    titolo = f"{mod.ETICHETTE[col]} per zona"
    if len(d) > max_zone:
        d = d.sort_values("v", ascending=False).head(max_zone)
        titolo += f" (prime {max_zone} zone per valore)"
    fig, ax = F.figura_grafico(dpi=dpi)
    ax.bar(range(len(d)), d["v"].values, color="tab:green" if col.startswith("erba") else "tab:blue")
    ax.set_xticks(range(len(d)))
    ax.set_xticklabels([F.nome_zona(z) for z in d["z"].values], rotation=90 if len(d) > 8 else 0, fontsize=F.FS["tick"])
    u = mod.UNITA.get(col, "")
    ax.set_ylabel(mod.ETICHETTE[col] + (f" ({u})" if u else ""))
    ax.set_xlabel("Zona")
    ax.grid(axis="y", alpha=0.3)
    ax.set_axisbelow(True)
    ax.set_title(titolo)
    F.stile_grafico(ax, assi_numerici="y")
    F.salva(fig, path, dpi, dict(tipo="grafico", indicatore=col, titolo=titolo, unita=u))
    return Path(path)


def tabella_indicatore(mod, zones, col):
    """Voce, Zone, Min, Mediana, Media, Max (n.d. escluso dalle statistiche)."""
    v = pd.to_numeric(zones[col], errors="coerce").dropna()
    nd = _nd(mod, col)
    st = (v.min(), v.median(), v.mean(), v.max()) if len(v) else (np.nan,) * 4
    return pd.DataFrame([[_etichetta_unita(mod, col), str(int(len(v))), *(_f(x, nd) for x in st)]], columns=["Voce", "Zone", "Min", "Mediana", "Media", "Max"])


def tabella_zone(mod, zones, colonne):
    import edh_figure as F
    z = zones["zone_id"].astype(str).tolist() if "zone_id" in zones.columns else [str(i) for i in zones.index]
    d = {"Zona": [F.nome_zona(x) for x in z]}
    for c in colonne:
        d[_etichetta_unita(mod, c)] = [_f(x, _nd(mod, c)) for x in pd.to_numeric(zones[c], errors="coerce")]
    return pd.DataFrame(d)


def testo_meta(meta, nome="Gli indicatori"):
    """Frasi su stato, anni, fonti e avvisi (nessuna credenziale)."""
    meta = meta or {}
    f = []
    st = meta.get("stato")
    if st == "non_eseguito":
        f.append(f"{nome} non sono stati ottenuti in questa esecuzione: valori n.d. (non disponibili, non zero).")
    elif st == "parziale":
        f.append(f"{nome} sono parziali: una parte dei dati non è stata ottenuta (n.d., non zero).")
    for k, nm in (("erba", "Copertura erbacea"), ("acqua", "Corpi idrici"), ("terreno", "Terreno")):
        m = meta.get(k)
        if isinstance(m, dict):
            if m.get("anno"):
                f.append(f"{nm}: anno {m['anno']} ({m.get('dettaglio_anno') or m.get('origine_anno', '')}).")
            elif m.get("fonte_dati"):
                f.append(f"{nm}: {m['fonte_dati']}.")
    if meta.get("raggio_m"):
        f.append(f"Raggio di ricerca del corpo idrico: {int(meta['raggio_m'])} m (margine di ricerca {_f(meta.get('margine_km'), 1)} km).")
    if meta.get("fonti"):
        f.append("Fonti: " + "; ".join(dict.fromkeys(meta["fonti"])) + ".")
    f += list(meta.get("avvisi") or [])
    return list(dict.fromkeys(f))


def add_section(doc, state, n, mod, risultato, zones, titolo, intro, png_dir=None, basemap=True, basemap_source="Esri.WorldImagery", dpi=150, colonne=None, note=(), extra=None, raster=None):
    """Sezione del report Word. risultato: dict con 'meta' (come edh_erba_acqua.esegui). colonne: sottoinsieme di mod.COLONNE (predefinito tutte). extra: funzione(doc, numero) che aggiunge una sottosezione dopo i valori per zona."""
    import edh_descrizioni as DD
    import edh_figure as F
    import edh_report as R
    from docx.shared import Pt
    import edh_report_raster as RR
    ras = RR.raccogli(dict(raster or {}), (risultato or {}).get("strati"))   # quota, pendenza, erba e acqua alla risoluzione nativa (stessi strati della 7c)
    colonne = tuple(colonne or mod.COLONNE)
    meta = (risultato or {}).get("meta", {})
    doc.add_heading(f"{n}. {titolo}", 1)
    doc.add_paragraph(intro)
    for fr in testo_meta(meta, nome=titolo):
        doc.add_paragraph(fr).runs[0].font.size = Pt(9)
    disp = [c for c in colonne if c in zones.columns and pd.to_numeric(zones[c], errors="coerce").notna().any()]
    sv = mod.sintesi_valori(zones, colonne)
    if len(sv):
        doc.add_paragraph("Valori d'area tra le zone (n.d. escluso dalle statistiche):").runs[0].font.size = Pt(9)
        t = sv.copy()
        t["Zone con dato"] = t["Zone con dato"].astype(int).astype(str)
        for c in ("Min", "Mediana", "Media", "Max"):
            t[c] = t[c].map(lambda x: _f(x, 2))
        R._table(doc, t, widths=[7, 1.8, 2, 2, 2, 2], size=8)
    k = 0
    for col in colonne:
        k += 1
        doc.add_heading(f"{n}.{k} {mod.ETICHETTE[col]}", 2)
        DD.aggiungi(doc, col)
        if col not in disp:
            doc.add_paragraph("Indicatore non disponibile in questa elaborazione (n.d.): nessuna mappa e nessun valore, nessuno zero sostitutivo.").runs[0].font.size = Pt(9)
            continue
        R._table(doc, tabella_indicatore(mod, zones, col), widths=[7, 1.5, 2, 2, 2, 2], size=8)
        base = Path(png_dir or ".")
        try:
            pg = grafico_barre(mod, zones, col, base / mod.NOME_FILE[col].replace(".png", "_barre.png"), dpi=dpi)
        except Exception as ex:
            pg = None
            doc.add_paragraph(f"Grafico non prodotto ({type(ex).__name__}: {ex}).").runs[0].font.size = Pt(9)
        if pg is not None:
            F.inserisci(doc, pg)
            R._caption(doc, state, f"{mod.ETICHETTE[col]}: valore per zona (valori della tabella sopra: zone con dato, minimo, mediana, media e massimo)" + F.testo_valori(pg) + ".")
        try:   # raster alla risoluzione nativa (strati del risultato o `raster`) se l'indicatore viene da un raster, altrimenti mappa per zona
            RR.mappa_o_ripiego(doc, state, RR.chiave(col), ras, zones, base / ("raster_" + mod.NOME_FILE[col]),
                               lambda: mappa_png(mod, zones, col, base / mod.NOME_FILE[col], dpi=dpi, basemap=basemap, basemap_source=basemap_source),
                               f"{mod.ETICHETTE[col]} {DIDASCALIA}", meta=meta, dpi=dpi, basemap=basemap, basemap_source=basemap_source)
        except Exception as ex:
            doc.add_paragraph(f"Mappa non prodotta ({type(ex).__name__}: {ex}).").runs[0].font.size = Pt(9)
    if disp:
        doc.add_heading(f"{n}.{k + 1} Valori per zona", 2)
        R._table(doc, tabella_zone(mod, zones, disp), size=7)
    if extra is not None:                       # sottosezione facoltativa (es. correzione di quota), numerata dopo i valori per zona
        extra(doc, f"{n}.{k + 2}")
    for fr in tuple(note) + tuple(mod.LIMITI):
        doc.add_paragraph(fr).runs[0].font.size = Pt(9)
    return n
