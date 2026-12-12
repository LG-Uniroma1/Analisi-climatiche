# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Sezione «Emissività del costruito (WorldCover)» del report: quota costruita per zona (ESA WorldCover 2021, classe 50), emissività usata e effetto sulla LST diurna di zona
(composita dell'ultima estate e valore pluriennale, prima e dopo), con i limiti. Nessuna sezione se EMISSIVITA_COSTRUITO = sobrino (report invariato)."""
from pathlib import Path

import numpy as np
import pandas as pd

import edh_emissivita as EM

NOME_FILE = "quota_costruita_worldcover.png"
TITOLO = "Emissività del costruito (WorldCover)"
DIDASCALIA = "su sfondo satellitare Esri World Imagery; quota di pixel ESA WorldCover 2021 di classe «Built-up» dentro i pixel Landsat di 30 m, media per zona; bordo nero: zone"


def da_includere(em):
    """True se la sezione va nel report: EMISSIVITA_COSTRUITO = worldcover (usata o con ripiego dichiarato). Con «sobrino» il report non cambia."""
    return bool(em) and em.get("stato") not in (None, "non_richiesto")


def _f(x, nd=2):
    return "n.d." if x is None or not np.isfinite(float(x)) else f"{float(x):.{nd}f}".replace(".", ",")


def mappa_png(em, zones, path, dpi=150, basemap=True, basemap_source="Esri.WorldImagery"):
    """PNG della quota costruita per zona (edh_export.static_risk_map). None se nessuna zona ha dato."""
    import edh_export as X
    t = em.get("tab")
    if t is None or zones is None:
        return None
    mp = dict(zip(t["zone_id"].astype(str), np.where(t["usata"], 100.0 * t["f_imp"], np.nan)))
    v = np.array([mp.get(str(z), np.nan) for z in zones["zone_id"]], dtype=float)
    if not np.isfinite(v).any():
        return None
    g = zones.to_crs(4326).copy()
    g["_v"] = v
    X.static_risk_map(g, "_v", title="Quota costruita (WorldCover)", cmap="Greys", vmin=0.0, vmax=100.0, label="Quota costruita [%]", basemap=basemap, basemap_source=basemap_source,
                      path=path, dpi=dpi, meta=dict(indicatore="f_imp_pct", unita="%"))
    return Path(path)


def tabella_zone(em):
    """Per zona: quota costruita, emissività di Sobrino e nuova (medie sui pixel con LST), LST della composita estiva prima e dopo, differenza con l'intervallo 0,956-0,972, e LST pluriennale prima e dopo."""
    t = em.get("tab")
    if t is None:
        return None
    righe = []
    for r in t.itertuples():
        righe.append([str(r.zone_id), _f(100 * r.f_imp, 0), _f(r.eps_sobrino, 3), _f(r.eps_nuova, 3), _f(r.lst_sobrino_c, 1), _f(r.lst_nuova_c, 1), _f(r.delta_k, 2),
                      f"{_f(r.delta_k_eps_alta, 2)} / {_f(r.delta_k_eps_bassa, 2)}", _f(getattr(r, "lst_pluriennale_sobrino_c", np.nan), 1), _f(getattr(r, "lst_pluriennale_nuova_c", np.nan), 1),
                      "WorldCover" if r.usata else "Sobrino"])
    return pd.DataFrame(righe, columns=["Zona", "Costruito [%]", "ε Sobrino", "ε nuova", "LST estate prima [°C]", "LST estate dopo [°C]", "Δ LST [K]", "Δ a ε 0,972 / 0,956 [K]",
                                        "LST pluriennale prima [°C]", "LST pluriennale dopo [°C]", "Emissività usata"])


LIMITI = (
    "Limiti. Il valore 0,964 (0,956-0,972) è l'emissività media della classe «urbano» in banda 10 di Landsat 8-9 (ASTER e MODIS): è un valore di classe, non di materiale (tetti, asfalto e calcestruzzo hanno emissività diverse) "
    "né della città in esame; un'incertezza di 0,008 su ε vale circa 0,6 K (a 320 K) sulla LST dove il pixel è interamente costruito. ESA WorldCover è del 2021 (v200) e l'accuratezza globale della mappa è del 76,7 %: errori di classificazione "
    "della classe Built-up e trasformazioni successive al 2021 non sono corretti. La quota costruita è calcolata sui 3 x 3 sotto-pixel di 10 m di ogni pixel di 30 m (vicino più prossimo dalla griglia in gradi), non sulla geometria "
    "reale degli edifici; dove meno della metà dei sotto-pixel ha dato resta l'emissività di Sobrino. La correzione della LST di zona (mediana pluriennale della Statistics API) usa la differenza media pixel per pixel della composita "
    "dell'ultima estate: la Statistics API non vede la quota costruita, quindi non è un ricalcolo pluriennale; la differenza dipende poco dalla temperatura. La LST notturna Sentinel-3 SLSTR (1 km) è invariata: prodotto ufficiale L2 con "
    "emissività propria, non ricalcolabile da qui, con pixel quasi sempre misto. La LST e la SUHI sono descrittive e non entrano nel rischio; la temperatura media radiante (Tmr) non cambia."
)


def add_section(doc, state, n, em, zones, png_dir=None, basemap=True, basemap_source="Esri.WorldImagery", dpi=150):
    """Sezione «Emissività del costruito (WorldCover)» (chiamata da edh_report_layout.build_report con emissivita=...). Ritorna n."""
    import edh_report as R
    from docx.shared import Pt
    doc.add_heading(f"{n}. {TITOLO}", 1)
    for riga in EM.testo_emissivita(em):
        doc.add_paragraph(riga)
    doc.add_paragraph(f"Metodo: eps = f x {_f(em['eps_costruito'], 3)} + (1 - f) x eps di Sobrino; 1/LST_nuova = 1/LST + (lambda/rho) ln(eps/eps di Sobrino) (stessa temperatura di brillanza). "
                      f"Dato: {EM.CITAZIONE}, licenza {EM.LICENZA}. Valore 0,964: " + " ; ".join(em.get("fonti") or EM.FONTI_EPS) + ".").runs[0].font.size = Pt(9)
    tz = tabella_zone(em)
    if tz is not None:
        doc.add_heading(f"{n}.1 Quota costruita e LST per zona", 2)
        doc.add_paragraph("Medie sui pixel Landsat con LST valida dentro la zona; «LST estate» è la composita dell'ultima estate (stessi pixel prima e dopo), «LST pluriennale» è il valore di zona della Statistics API prima e dopo "
                          "la correzione (somma della differenza della composita).").runs[0].font.size = Pt(9)
        R._table(doc, tz, size=7)
        pm = None
        try:
            pm = mappa_png(em, zones, Path(png_dir or ".") / NOME_FILE, dpi=dpi, basemap=basemap, basemap_source=basemap_source)
        except Exception as ex:
            doc.add_paragraph(f"Mappa non prodotta ({type(ex).__name__}: {ex}).").runs[0].font.size = Pt(9)
        if pm is not None:
            import edh_figure as F
            F.inserisci(doc, pm)
            R._caption(doc, state, f"Quota costruita (WorldCover) {DIDASCALIA}" + F.testo_valori(pm) + ".")
    doc.add_paragraph(LIMITI).runs[0].font.size = Pt(9)
    return n
