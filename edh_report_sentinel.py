# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Sezione «Osservazioni satellitari» del report e mappe per zona su sfondo satellitare Esri (indicatori di edh_sentinel_analisi).

Ogni indicatore disponibile ha una mappa per zona (sfondo Esri World Imagery con attribuzione, o la nota se lo sfondo manca) e i valori d'area tra le zone
(zone con dato, minimo, mediana, media, massimo). Un indicatore senza dati e dichiarato n.d. (non disponibile) e non produce mappa.
"""
from pathlib import Path

import numpy as np
import pandas as pd

import edh_sentinel_analisi as SN

CMAP = {"sat_ndvi_estivo": "YlGn", "sat_verde_ndvi_pct": "YlGn", "sat_lst_giorno_c": "YlOrRd", "sat_lst_notte_c": "YlOrRd", "sat_suhi_giorno_k": "RdBu_r", "sat_suhi_notte_k": "RdBu_r"}
ANOMALIE = ("sat_suhi_giorno_k", "sat_suhi_notte_k")
NOME_FILE = {c: f"sentinel_{c[4:]}.png" for c in SN.COLONNE}
DIDASCALIA = "su sfondo satellitare Esri World Imagery; valore per zona, bordo nero: zone"


def _f(x, nd=2):
    return "n.d." if x is None or not np.isfinite(float(x)) else f"{float(x):.{nd}f}".replace(".", ",")


def _nd(col):
    return 3 if col == "sat_ndvi_estivo" else (2 if col in ANOMALIE else 1)


def mappa_png(zones, col, path, dpi=150, basemap=True, basemap_source="Esri.WorldImagery"):
    """PNG di un indicatore per zona (poligoni colorati, scala sotto la mappa: edh_export.static_risk_map impaginata A4) su sfondo satellitare Esri. Le anomalie usano una scala divergente simmetrica attorno a zero.
    Ritorna il percorso, o None se la colonna manca o non ha valori."""
    import edh_export as X
    if col not in zones.columns:
        return None
    v = pd.to_numeric(zones[col], errors="coerce")
    if not v.notna().any():
        return None
    g = zones.to_crs(4326).copy()
    g["_v"] = v.values
    lo, hi = float(v.min()), float(v.max())
    if col in ANOMALIE:
        m = max(abs(lo), abs(hi), 1e-9)
        lo, hi = -m, m
    elif col == "sat_verde_ndvi_pct":
        lo, hi = 0.0, 100.0
    if hi <= lo:
        hi = lo + 1e-9
    titolo = SN.ETICHETTE[col]
    unita = SN.UNITA.get(col, "")
    fig, _ = X.static_risk_map(g, "_v", title=titolo, cmap=CMAP[col], vmin=lo, vmax=hi, label=titolo + (f" ({unita})" if unita else ""), basemap=basemap,
                               basemap_source=basemap_source, path=path, dpi=dpi, meta=dict(indicatore=col, unita=unita))   # A4, scala sotto la mappa (edh_figure)
    return Path(path)


def tabella_indicatore(zones, col):
    """Tabella dei valori d'area di un indicatore: Voce, Zone, Min, Mediana, Media, Max (n.d. escluso dalle statistiche)."""
    v = pd.to_numeric(zones[col], errors="coerce").dropna()
    nd = _nd(col)
    st = (v.min(), v.median(), v.mean(), v.max()) if len(v) else (np.nan,) * 4
    return pd.DataFrame([[SN.ETICHETTE[col] + (f" [{SN.UNITA[col]}]" if SN.UNITA.get(col) else ""), str(int(len(v))), *(_f(x, nd) for x in st)]],
                        columns=["Voce", "Zone", "Min", "Mediana", "Media", "Max"])


def tabella_zone(zones, colonne):
    z = zones["zone_id"].astype(str).tolist() if "zone_id" in zones.columns else [str(i) for i in zones.index]
    d = {"Zona": z}
    for c in colonne:
        d[SN.ETICHETTE[c].split(" (")[0] + (f" [{SN.UNITA[c]}]" if SN.UNITA.get(c) else "")] = [_f(x, _nd(c)) for x in pd.to_numeric(zones[c], errors="coerce")]
    return pd.DataFrame(d)


def testo_meta(meta):
    """Frasi su stato, anni, quota e fonti (nessuna credenziale)."""
    meta = meta or {}
    f = []
    st = meta.get("stato")
    if st == "non_eseguito":
        f.append("Le osservazioni satellitari non sono state ottenute in questa esecuzione: gli indicatori sono n.d. (non disponibili, non zero).")
    elif st == "parziale":
        f.append("Le osservazioni satellitari sono parziali: alcune richieste non sono riuscite o sono state saltate per rispettare le quote.")
    if meta.get("anni"):
        f.append("Estati considerate (giugno-agosto): " + ", ".join(str(a) for a in meta["anni"]) + ".")
    q = meta.get("quota")
    if q:
        f.append(f"Richieste a Copernicus Data Space in questa esecuzione: {q['richieste_esecuzione']}; Processing Unit stimate: {q['pu_stimate_esecuzione']:g} "
                 f"(quota mensile utenti generali: {q['limiti']['pu_mese']} PU e {q['limiti']['richieste_mese']} richieste). Le serie gia in cache non producono richieste.")
    if q and q.get("pu_lette_esecuzione") is not None:
        f.append(f"PU lette dall'intestazione delle risposte: {q['pu_lette_esecuzione']:g}; PU contate contro il tetto di {q['limiti']['pu_max_esecuzione']:g} "
                 f"(per ogni richiesta eseguita il piu alto tra stima e lettura): {q.get('pu_conteggiate_tetto', 0):g}; fattore adattivo sulle stime delle richieste successive: {q.get('fattore_pu', 1):g}.")
    f += frasi_richieste(meta)
    if meta.get("fonti"):
        f.append("Fonti: " + "; ".join(dict.fromkeys(meta["fonti"])) + ".")
    f += list(meta.get("avvisi") or [])
    return list(dict.fromkeys(f))


_ETICHETTA_IND = {"ndvi": "NDVI", "lst_giorno": "LST diurna", "lst_notte": "LST notturna"}


def frasi_richieste(meta):
    """Richiesti e ottenuti per indicatore e passo effettivo (10 m restano 10 m; 20 o 30 m solo se la stima supera il tetto di PU, dopo LST e albedo)."""
    meta = meta or {}
    f = []
    c = meta.get("conteggi") or {}
    passi = meta.get("passi_m") or {}
    for chiave, n in c.items():
        tipo, ind = chiave.split(":", 1)
        passo = passi.get(ind) if tipo == "serie" else (meta.get("passi_raster_m") or {}).get(ind)
        et = _ETICHETTA_IND.get(ind, ind) + (" (raster)" if tipo == "raster" else " (serie per zona)")
        f.append(f"{et}: richieste {n['richieste']}, ottenute {n['ottenute']} ({n['da_rete']} dalla rete, {n['da_cache']} dalla cache), saltate {n['saltate']}, non riuscite {n['non_riuscite']}"
                 + (f", passo {passo:g} m" if passo else "") + ".")
    if passi.get("ndvi") and passi["ndvi"] > 10.0 + 1e-9:
        f.append(f"Passo dell'NDVI: {passi['ndvi']:g} m invece di 10 m perche la stima a 10 m supera il tetto di PU dell'esecuzione; il passo cresce (10, 20, 30 m) solo per stare nel budget, dopo le serie "
                 "economiche (LST, albedo). Con un passo piu grosso la media di zona usa pixel piu grandi: e un'altra misura, non un arrotondamento.")
    return f


def tabella_richieste(meta, max_righe=60):
    """DataFrame con una riga per richiesta (indicatore, zona, anno, passo, stima, PU lette, stato, motivo); oltre `max_righe` le richieste riuscite sono aggregate
    per indicatore e stato e restano per esteso quelle saltate o non riuscite (l'elenco completo e nel manifest). None se non ci sono richieste."""
    r = list((meta or {}).get("richieste") or [])
    if not r:
        return None

    def riga(v):
        return [_ETICHETTA_IND.get(v["indicatore"], v["indicatore"]) + (" raster" if v.get("tipo") == "raster" else ""), str(v.get("zona", "")), str(v.get("anno", "")),
                "n.d." if not v.get("passo_m") else f"{v['passo_m']:g}", "n.d." if v.get("pu_stimate") is None else f"{v['pu_stimate']:.1f}",
                "n.d." if v.get("pu_lette") is None else f"{v['pu_lette']:.1f}", str(v.get("stato", "")), str(v.get("motivo") or "")[:140]]
    col = ["Indicatore", "Zona", "Anno", "Passo [m]", "Stima [PU]", "Lette [PU]", "Stato", "Motivo"]
    if len(r) <= max_righe:
        return pd.DataFrame([riga(v) for v in r], columns=col)
    righe = [riga(v) for v in r if v.get("stato") not in ("rete", "cache")][:max_righe]
    agg = {}
    for v in r:
        if v.get("stato") in ("rete", "cache"):
            k = (v["indicatore"], v.get("tipo"), v.get("passo_m"), v["stato"])
            a = agg.setdefault(k, [0, 0.0, 0.0, 0])
            a[0] += 1
            a[1] += v.get("pu_stimate") or 0.0
            if v.get("pu_lette") is not None:
                a[2] += v["pu_lette"]
                a[3] += 1
    for (ind, tipo, passo, st), (n, pe, pl, nl) in agg.items():
        righe.append([_ETICHETTA_IND.get(ind, ind) + (" raster" if tipo == "raster" else ""), f"{n} richieste", "tutti", "n.d." if not passo else f"{passo:g}", f"{pe:.1f}",
                      (f"{pl:.1f}" if nl else "n.d."), st, "somma delle richieste riuscite; elenco completo nel manifest"])
    return pd.DataFrame(righe, columns=col)


def add_section(doc, state, n, sentinel, zones, png_dir=None, basemap=True, basemap_source="Esri.WorldImagery", dpi=150, risk=None, raster=None, esito_raster=None):
    """Sezione «Osservazioni satellitari» del report Word (richiamata da edh_report_layout.build_report con sentinel=...). sentinel: risultato di edh_sentinel.esegui (o dict con 'meta').
    raster: dict chiave -> (DataArray, crs) (edh_report_raster.raccogli): NDVI e LST alla risoluzione nativa al posto della mappa per zona; esito_raster: risultato di
    edh_sentinel_raster.prepara (anno e motivi dei raster saltati, per la didascalia del ripiego)."""
    import edh_report as R
    from docx.shared import Cm, Pt
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    z = zones if any(c in zones.columns for c in SN.COLONNE) else SN.aggiungi_a_zone(zones, sentinel["tab"])
    meta = (sentinel or {}).get("meta", {})
    doc.add_heading(f"{n}. Osservazioni satellitari: vegetazione e temperatura superficiale", 1)
    doc.add_paragraph("NDVI estivo da Sentinel-2 e temperatura superficiale (LST) estiva da Landsat 8-9 (giorno) e Sentinel-3 SLSTR (notte), calcolati per zona da Copernicus Data Space. "
                      "Sono osservazioni del presente (non proiezioni) e descrivono la superficie, non l'aria. La temperatura superficiale non entra nel rischio (LST e anomalia SUHI sono solo descrittive); il verde da NDVI entra in V solo se si imposta un peso "
                      "maggiore di zero (predefinito 0).")
    for fr in testo_meta(meta):
        doc.add_paragraph(fr).runs[0].font.size = Pt(9)
    tr = tabella_richieste(meta)
    if tr is not None:
        doc.add_paragraph("Richieste a Copernicus Data Space (una riga per richiesta; n.d. = nessuna stima o lettura):").runs[0].font.size = Pt(9)
        R._table(doc, tr, widths=[2.4, 1.6, 1.1, 1.3, 1.5, 1.5, 1.5, 6], size=7)
    disp = SN.disponibili(z)
    sv = SN.sintesi_valori(z)
    if len(sv):
        doc.add_paragraph("Valori d'area tra le zone (n.d. escluso dalle statistiche):").runs[0].font.size = Pt(9)
        t = sv.copy()
        t["Zone con dato"] = t["Zone con dato"].astype(int).astype(str)
        for c in ("Min", "Mediana", "Media", "Max"):
            t[c] = t[c].map(lambda x: _f(x, 2))
        R._table(doc, t, widths=[7, 1.8, 2, 2, 2, 2], size=8)
    k = 0
    for col in SN.COLONNE:
        k += 1
        doc.add_heading(f"{n}.{k} {SN.ETICHETTE[col]}", 2)
        import edh_descrizioni as DD
        DD.aggiungi(doc, col)
        doc.add_paragraph(SN.DESCRIZIONI[col])
        if col not in disp:
            doc.add_paragraph("Indicatore non disponibile in questa elaborazione (n.d.): nessuna mappa e nessun valore, nessuno zero sostitutivo.").runs[0].font.size = Pt(9)
            continue
        R._table(doc, tabella_indicatore(z, col), widths=[7, 1.5, 2, 2, 2, 2], size=8)
        if png_dir is not None or zones is not None:
            import edh_report_raster as RR
            try:
                RR.mappa_o_ripiego(doc, state, RR.chiave(col), raster, z, Path(png_dir or ".") / ("raster_" + NOME_FILE[col]),
                                   lambda: mappa_png(z, col, Path(png_dir or ".") / NOME_FILE[col], dpi=dpi, basemap=basemap, basemap_source=basemap_source),
                                   f"{SN.ETICHETTE[col]} {DIDASCALIA}", esito_sentinel=esito_raster, dpi=dpi, basemap=basemap, basemap_source=basemap_source)
            except Exception as ex:
                doc.add_paragraph(f"Mappa non prodotta ({type(ex).__name__}: {ex}).").runs[0].font.size = Pt(9)
    if disp:
        doc.add_heading(f"{n}.{k + 1} Valori per zona", 2)
        R._table(doc, tabella_zone(z, disp), size=7)
        zc = z
        if risk is not None:
            si = [c for c in risk.columns if str(c).startswith("SI_") and not str(c).startswith("SI_mobilita")]
            if si and "zone_id" in risk.columns and "zone_id" in z.columns:
                zc = pd.DataFrame(z.drop(columns="geometry")).merge(pd.DataFrame(risk[["zone_id"] + si]).drop_duplicates("zone_id"), on="zone_id", how="left", suffixes=("", "_r"))
        cor = SN.correlazioni(zc, lst=[c for c in ("sat_lst_giorno_c", "sat_lst_notte_c") if c in disp])
        if len(cor):
            doc.add_heading(f"{n}.{k + 2} Correlazione tra temperatura superficiale e altri indicatori", 2)
            doc.add_paragraph("Correlazione di Spearman tra le zone: e un controllo diagnostico, non una prova di causalita. Le zone non sono campioni indipendenti, "
                              "quindi i p-value sono indicativi; con meno di cinque zone la correlazione non e calcolabile e lo si dichiara.").runs[0].font.size = Pt(9)
            fr = SN.frase_non_calcolabili(cor)
            if fr:
                doc.add_paragraph(fr).runs[0].font.size = Pt(9)
            else:
                R._table(doc, SN.tabella_correlazioni_testo(cor), widths=[5.6, 5.6, 1.1, 2.5, 1.8], size=7)
    for fr in SN.LIMITI:
        doc.add_paragraph(fr).runs[0].font.size = Pt(9)
    return n
