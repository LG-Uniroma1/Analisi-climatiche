# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Sezione «Albedo da Sentinel-2» del report: albedo a onde corte per zona (media d'area dei pixel validi della composita estiva), confronto con l'albedo implicita del Climate DT e
effetto sulla Tmr, sull'UTCI e sulla WBGT al sole (prima/dopo). Ritorna senza scrivere nulla se ALBEDO_FONTE = modello (report invariato)."""
from pathlib import Path

import numpy as np
import pandas as pd

import edh_albedo as AL

NOME_FILE = "albedo_sentinel2.png"
TITOLO = "Albedo da Sentinel-2"
DIDASCALIA = "su sfondo satellitare Esri World Imagery; albedo a onde corte per zona (media dei pixel validi di Sentinel-2, composita estiva), bordo nero: zone"


def da_includere(alb):
    """True se la sezione va nel report: ALBEDO_FONTE = sentinel2 (usata o con ripiego dichiarato). Con fonte «modello» il report non cambia."""
    return bool(alb) and alb.get("stato") not in (None, "non_richiesto")


def _f(x, nd=2):
    return "n.d." if x is None or not np.isfinite(float(x)) else f"{float(x):.{nd}f}".replace(".", ",")


def mappa_png(alb, zones, path, dpi=150, basemap=True, basemap_source="Esri.WorldImagery"):
    """PNG dell'albedo di Sentinel-2 per zona (edh_export.static_risk_map). None se non ci sono zone con albedo."""
    import edh_export as X
    t = alb.get("tab")
    if t is None or zones is None:
        return None
    mp = dict(zip(t["zone_id"].astype(str), np.where(t["usata"], t["albedo_s2"], np.nan)))
    v = np.array([mp.get(str(z), np.nan) for z in zones["zone_id"]], dtype=float)
    if not np.isfinite(v).any():
        return None
    g = zones.to_crs(4326).copy()
    g["_v"] = v
    lo, hi = float(np.nanmin(v)), float(np.nanmax(v))
    if hi <= lo:
        hi = lo + 1e-9
    X.static_risk_map(g, "_v", title="Albedo (Sentinel-2)", cmap="YlOrBr", vmin=lo, vmax=hi, label="Albedo a onde corte (0-1, adimensionale)", basemap=basemap,
                      basemap_source=basemap_source, path=path, dpi=dpi, meta=dict(indicatore="albedo_s2", unita=""))
    return Path(path)


def tabella_albedo(alb):
    """Albedo per zona: Zona, Albedo S2, Albedo modello (cella), Differenza, Pixel validi (%), Uso (sentinel2 o modello). DataFrame di testo, o None."""
    t = AL.tabella_zone(alb)
    if t is None:
        return None
    righe = []
    for r in t.itertuples():
        righe.append([str(r.zone_id), _f(r.albedo_s2, 3), _f(getattr(r, "alpha_cella", np.nan), 3), _f(getattr(r, "d_alpha", np.nan), 3), _f(100 * r.frac_valida, 0),
                      "Sentinel-2" if r.usata else "modello"])
    return pd.DataFrame(righe, columns=["Zona", "Albedo Sentinel-2", "Albedo del modello", "Differenza", "Pixel validi [%]", "Albedo usata"])


def tabella_effetto(alb):
    """Tmr, UTCI e WBGT al sole nelle ore di riferimento con albedo del modello e di Sentinel-2, per zona (K o °C). None senza confronto."""
    e = alb.get("effetto")
    if e is None or not len(e):
        return None
    righe = []
    for r in e.itertuples():
        righe.append([str(r.zone_id), _f(r.tmr_modello, 1), _f(r.tmr_s2, 1), _f(r.d_tmr, 2), _f(r.utci_modello, 1), _f(r.utci_s2, 1), _f(r.d_utci, 2), _f(r.wbgt_modello, 1), _f(r.wbgt_s2, 1), _f(r.d_wbgt, 2)])
    return pd.DataFrame(righe, columns=["Zona", "Tmr modello", "Tmr S2", "Δ Tmr", "UTCI modello", "UTCI S2", "Δ UTCI", "WBGT modello", "WBGT S2", "Δ WBGT"])


LIMITI = (
    "Limiti dell'albedo da Sentinel-2. I coefficienti di Bonafoni e Sekertekin (2020) sono validati dagli autori su sei stazioni SURFRAD e su un'area urbana di Perugia con un RMSE di circa 0,02, "
    "con superficie lambertiana e cielo sereno: il valore e un'albedo di cielo sereno all'ora delle riprese (tarda mattinata), non una media di giornata, e non tiene conto dell'angolo solare ne dell'ombra di edifici e alberi. "
    "Il sensore vede dall'alto: l'albedo dei tetti pesa piu di quella delle strade e delle facciate, e la media di zona e una media d'area, non una media pesata sulla superficie che irradia la persona. "
    "La composita e la mediana per pixel delle osservazioni valide (maschera SCL) dell'ultima estate conclusa: se e piu recente o piu fresca del periodo storico, il confronto con il modello (periodo storico, cella di circa 5 km) e indicativo. "
    "La WBGT con il metodo di Liljegren (predefinito) non usa l'albedo del suolo (usa un valore proprio per il globo nero): la sua differenza e nulla, cambia solo con WBGT_METODO = approssimato. "
    "L'albedo di Sentinel-2 entra negli indicatori per coppia zona-cella: con la correzione di quota applicata (QUOTA_CORREGGI_T) le coppie hanno anche la temperatura corretta, altrimenti hanno DT = 0 (temperature della cella) e cambia solo la radiazione riflessa. Serve la radiazione (WITH_RADIATION).")


def add_section(doc, state, n, alb, zones, png_dir=None, basemap=True, basemap_source="Esri.WorldImagery", dpi=150):
    """Sezione «Albedo da Sentinel-2» (chiamata da edh_report_layout.build_report con albedo=...). Ritorna n."""
    import edh_report as R
    from docx.shared import Pt
    doc.add_heading(f"{n}. {TITOLO}", 1)
    for riga in AL.testo_albedo(alb):
        doc.add_paragraph(riga)
    doc.add_paragraph(f"Metodo: albedo a onde corte = {' + '.join(f'{AL.COEFF[b]:.4f} {b}'.replace('.', ',') for b in AL.COEFF)} (riflettanze di superficie Sentinel-2 L2A; nessun termine noto). "
                      f"Fonte dei coefficienti: {AL.RIFERIMENTO}.").runs[0].font.size = Pt(9)
    ta = tabella_albedo(alb)
    if ta is not None:
        doc.add_heading(f"{n}.1 Albedo per zona", 2)
        R._table(doc, ta, widths=[2.6, 2.6, 2.6, 2.2, 2.4, 2.6], size=8)
        pm = None
        try:
            pm = mappa_png(alb, zones, Path(png_dir or ".") / NOME_FILE, dpi=dpi, basemap=basemap, basemap_source=basemap_source)
        except Exception as ex:
            doc.add_paragraph(f"Mappa non prodotta ({type(ex).__name__}: {ex}).").runs[0].font.size = Pt(9)
        if pm is not None:
            import edh_figure as F
            F.inserisci(doc, pm)
            R._caption(doc, state, f"Albedo (Sentinel-2) {DIDASCALIA}" + F.testo_valori(pm) + ".")
    te = tabella_effetto(alb)
    doc.add_heading(f"{n}.2 Effetto su Tmr, UTCI e WBGT al sole", 2)
    if te is not None:
        e = alb["effetto"]
        doc.add_paragraph(f"Ore estive di riferimento del primo anno storico ({e.attrs.get('anno', 'n.d.')}) con radiazione globale di almeno {e.attrs.get('ghi_min', AL.GHI_RIF_MIN):g} W/m2, "
                          f"stessi dati con l'albedo del modello (radiazione riflessa implicita della cella) e con quella di Sentinel-2 (albedo di zona per radiazione globale). Valori medi in °C; differenze in K.").runs[0].font.size = Pt(9)
        R._table(doc, te, size=7)
    else:
        doc.add_paragraph(alb.get("motivo_effetto") or "Confronto prima/dopo non calcolato in questa elaborazione.").runs[0].font.size = Pt(9)
    doc.add_paragraph(LIMITI).runs[0].font.size = Pt(9)
    return n
