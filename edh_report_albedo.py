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


def titolo(alb):
    """Titolo della sezione: «Albedo da Sentinel-2», oppure «Albedo del suolo (tabella per classe)» con ALBEDO_FONTE = tabella."""
    return "Albedo del suolo (tabella per classe)" if (alb or {}).get("fonte") == "tabella" else TITOLO


def _uso(alb, zone_id, usata_s2):
    o = (alb.get("origine") or {}).get(str(zone_id))
    if o:
        return {"sentinel2": "Sentinel-2", "tabella": "tabella per classe", "modello": "modello"}.get(o, o)
    return "Sentinel-2" if usata_s2 else "modello"


def tabella_albedo(alb):
    """Albedo per zona: Zona, Albedo S2, Albedo modello (cella), Differenza, Pixel validi (%), Uso (sentinel2, tabella per classe o modello). DataFrame di testo, o None.
    Con ALBEDO_FONTE = tabella (nessun dato di Sentinel-2) le colonne di Sentinel-2 sono «n.d.»."""
    t = AL.tabella_zone(alb)
    if t is None:
        orig = alb.get("origine") if alb else None
        if not orig:
            return None
        mod = {}
        e = alb.get("effetto")
        if e is not None and len(e) and "alpha_cella" in e.columns:
            mod = dict(zip(e["zone_id"].astype(str), e["alpha_cella"]))
        righe = [[str(z), "n.d.", _f(mod.get(str(z), np.nan), 3), "n.d.", "n.d.", _uso(alb, z, False)] for z in orig]
        return pd.DataFrame(righe, columns=["Zona", "Albedo Sentinel-2", "Albedo del modello", "Differenza", "Pixel validi [%]", "Albedo usata"])
    righe = []
    for r in t.itertuples():
        righe.append([str(r.zone_id), _f(r.albedo_s2, 3), _f(getattr(r, "alpha_cella", np.nan), 3), _f(getattr(r, "d_alpha", np.nan), 3), _f(100 * r.frac_valida, 0), _uso(alb, r.zone_id, r.usata)])
    return pd.DataFrame(righe, columns=["Zona", "Albedo Sentinel-2", "Albedo del modello", "Differenza", "Pixel validi [%]", "Albedo usata"])


def tabella_effetto(alb):
    """Tmr, UTCI e WBGT al sole nelle ore di riferimento con albedo del modello e con quella usata (Sentinel-2 o tabella per classe), per zona (K o °C). None senza confronto."""
    e = alb.get("effetto")
    if e is None or not len(e):
        return None
    righe = []
    for r in e.itertuples():
        righe.append([str(r.zone_id), _f(r.tmr_modello, 1), _f(r.tmr_s2, 1), _f(r.d_tmr, 2), _f(r.utci_modello, 1), _f(r.utci_s2, 1), _f(r.d_utci, 2), _f(r.wbgt_modello, 1), _f(r.wbgt_s2, 1), _f(r.d_wbgt, 2)])
    n = "S2" if (alb.get("fonte") != "tabella" and not any(v == "tabella" for v in (alb.get("origine") or {}).values())) else "usata"
    return pd.DataFrame(righe, columns=["Zona", "Tmr modello", f"Tmr {n}", "Δ Tmr", "UTCI modello", f"UTCI {n}", "Δ UTCI", "WBGT modello", f"WBGT {n}", "Δ WBGT"])


LIMITI = (
    "Limiti dell'albedo da Sentinel-2. I coefficienti di Bonafoni e Sekertekin (2020) sono validati dagli autori su sei stazioni SURFRAD e su un'area urbana di Perugia con un RMSE di circa 0,02, "
    "con superficie lambertiana e cielo sereno: il valore e un'albedo di cielo sereno all'ora delle riprese (tarda mattinata), non una media di giornata, e non tiene conto dell'angolo solare ne dell'ombra di edifici e alberi. "
    "Il sensore vede dall'alto: l'albedo dei tetti pesa piu di quella delle strade e delle facciate, e la media di zona e una media d'area, non una media pesata sulla superficie che irradia la persona. "
    "La composita e la mediana per pixel delle osservazioni valide (maschera SCL) dell'ultima estate conclusa: se e piu recente o piu fresca del periodo storico, il confronto con il modello (periodo storico, cella di circa 5 km) e indicativo. "
    "La WBGT con il metodo di Liljegren (predefinito) usa questa stessa albedo di zona come albedo del suolo nella radiazione riflessa del globo nero e dello stoppino (WBGT_ALBEDO_SUOLO = True, predefinito dal 14/12/2026), al posto del valore fisso 0,45 di Liljegren et al. (2008); senza albedo di zona resta 0,45, e con WBGT_ALBEDO_SUOLO = False la WBGT e identica a quella delle versioni precedenti (differenza nulla). L'albedo del globo (0,05) e quella dello stoppino (0,4) non cambiano. La differenza d_wbgt e quindi ora diversa da zero. "
    "L'albedo di Sentinel-2 entra negli indicatori per coppia zona-cella: con la correzione di quota applicata (QUOTA_CORREGGI_T) le coppie hanno anche la temperatura corretta, altrimenti hanno DT = 0 (temperature della cella) e cambia solo la radiazione riflessa. Serve la radiazione (WITH_RADIATION).")


LIMITI_TABELLA = (
    "Limiti dell'albedo dalla tabella per classe di superficie. I valori per classe sono ipotesi con una banda larga (la variabilità dentro una classe è maggiore di quella tra le classi); WorldCover ha una sola classe di costruito e "
    "un'accuratezza globale del 65,9 % (utente) e del 73,2 % (produttore) su di essa (rapporto di validazione v2.0, citato nella sezione dedicata), quindi l'errore di classificazione si somma all'ipotesi di tabella. L'albedo di zona è una media d'area delle classi, "
    "non una media pesata sulla superficie che irradia la persona. La WBGT con il metodo di Liljegren (predefinito) usa la stessa albedo di zona come albedo del suolo della radiazione riflessa (WBGT_ALBEDO_SUOLO = True, predefinito dal 14/12/2026) al posto del valore fisso 0,45 di Liljegren et al. (2008); senza albedo di zona resta 0,45 e con WBGT_ALBEDO_SUOLO = False i risultati sono identici a quelli precedenti. "
    "L'albedo entra negli indicatori per coppia zona-cella: con la correzione di quota applicata (QUOTA_CORREGGI_T) le coppie hanno anche la temperatura corretta, altrimenti hanno DT = 0. Serve la radiazione (WITH_RADIATION).")


def _metodo_s2(doc, Pt):
    doc.add_paragraph(f"Metodo: albedo a onde corte = {' + '.join(f'{AL.COEFF[b]:.4f} {b}'.replace('.', ',') for b in AL.COEFF)} (riflettanze di superficie Sentinel-2 L2A; nessun termine noto). "
                      f"Fonte dei coefficienti: {AL.RIFERIMENTO}.").runs[0].font.size = Pt(9)


def add_section(doc, state, n, alb, zones, png_dir=None, basemap=True, basemap_source="Esri.WorldImagery", dpi=150, raster=None, esito_raster=None):
    """Sezione «Albedo da Sentinel-2» (chiamata da edh_report_layout.build_report con albedo=...). raster: dict di edh_report_raster.raccogli (albedo a 10 m al posto
    della mappa per zona); esito_raster: risultato di edh_sentinel_raster.prepara (motivo del ripiego). Ritorna n."""
    import edh_report as R
    from docx.shared import Pt
    doc.add_heading(f"{n}. {titolo(alb)}", 1)
    for riga in AL.testo_albedo(alb):
        doc.add_paragraph(riga)
    if alb.get("fonte") == "tabella":
        doc.add_paragraph("Metodo: albedo di zona = Σ f_c · α_c dalle frazioni di classe WorldCover e dai valori centrali della tabella per classe di superficie (sezione «Albedo e emissività per classe di superficie»); "
                          "radiazione riflessa R_rifl = α_zona · GHI come con Sentinel-2.").runs[0].font.size = Pt(9)
    else:
        _metodo_s2(doc, Pt)
    ta = tabella_albedo(alb)
    if ta is not None:
        doc.add_heading(f"{n}.1 Albedo per zona", 2)
        R._table(doc, ta, widths=[2.6, 2.6, 2.6, 2.2, 2.4, 2.6], size=8)
        import edh_report_raster as RR
        try:   # raster Sentinel-2 a 10 m se in memoria (ALBEDO_FONTE = sentinel2), altrimenti mappa per zona con il motivo
            RR.mappa_o_ripiego(doc, state, "albedo" if alb.get("fonte") != "tabella" else None, raster, zones, Path(png_dir or ".") / ("raster_" + NOME_FILE),
                               lambda: mappa_png(alb, zones, Path(png_dir or ".") / NOME_FILE, dpi=dpi, basemap=basemap, basemap_source=basemap_source),
                               f"Albedo (Sentinel-2) {DIDASCALIA}", esito_sentinel=esito_raster, dpi=dpi, basemap=basemap, basemap_source=basemap_source)
        except Exception as ex:
            doc.add_paragraph(f"Mappa non prodotta ({type(ex).__name__}: {ex}).").runs[0].font.size = Pt(9)
    te = tabella_effetto(alb)
    doc.add_heading(f"{n}.2 Effetto su Tmr, UTCI e WBGT al sole", 2)
    if te is not None:
        e = alb["effetto"]
        doc.add_paragraph(f"Ore estive di riferimento del primo anno storico ({e.attrs.get('anno', 'n.d.')}) con radiazione globale di almeno {e.attrs.get('ghi_min', AL.GHI_RIF_MIN):g} W/m2, "
                          f"stessi dati con l'albedo del modello (radiazione riflessa implicita della cella) e con quella di Sentinel-2 (albedo di zona per radiazione globale). Valori medi in °C; differenze in K.").runs[0].font.size = Pt(9)
        R._table(doc, te, size=7)
    else:
        doc.add_paragraph(alb.get("motivo_effetto") or "Confronto prima/dopo non calcolato in questa elaborazione.").runs[0].font.size = Pt(9)
    doc.add_paragraph(LIMITI_TABELLA if alb.get("fonte") == "tabella" else LIMITI).runs[0].font.size = Pt(9)
    return n
