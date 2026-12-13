# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Sezione «Albedo e emissività per classe di superficie» del report: tabella per classe con fonti e note (basso, centro, alto), valori che restano ipotesi, frazioni di classe per zona (ESA WorldCover),
confronto per zona tra le tre albedo (tabella, Sentinel-2, modello), sensibilità della Tmr alla banda basso-alto, emissività per classe (sezione informativa; dal 13/12/2026 entra anche nella LST con EMISSIVITA_CLASSI = tabella) e avvisi.
Nessuna sezione con ALBEDO_FONTE = modello (oggetto SUPERFICI assente: report invariato)."""
import numpy as np
import pandas as pd

import edh_superfici as SU

TITOLO = "Albedo e emissività per classe di superficie"


def da_includere(sup):
    """True se la sezione va nel report: l'oggetto SUPERFICI esiste (ALBEDO_FONTE = tabella o sentinel2). Con «modello» il report non cambia."""
    return bool(sup) and sup.get("tabella") is not None


def _f(x, nd=3):
    return "n.d." if x is None or not np.isfinite(float(x)) else f"{float(x):.{nd}f}".replace(".", ",")


def _pct(x, nd=0):
    return "n.d." if x is None or not np.isfinite(float(x)) else f"{100 * float(x):.{nd}f}".replace(".", ",")


def tabella_frazioni(sup):
    """Frazioni di classe per zona in % (Zona, una colonna per classe, non tabulata, dato WorldCover, tabella usata) e la f_imp della catena CLMS/ISPRA, se disponibile. None senza frazioni."""
    fr = (sup or {}).get("frazioni")
    if fr is None:
        return None
    con_f = "f_imp_catena" in fr.columns and fr["f_imp_catena"].notna().any()
    righe = []
    for r in fr.itertuples():
        riga = [str(r.zone_id)] + [_pct(getattr(r, f"f_{c}")) for c in SU.CLASSI] + [_pct(r.f_non_tabulata), _pct(r.frac_dato), "sì" if r.usata else "no"]
        if con_f:
            riga.append(_pct(r.f_imp_catena))
        righe.append(riga)
    col = ["Zona"] + [SU.NOMI[c] + " [%]" for c in SU.CLASSI] + ["Non tabulata [%]", "Con dato [%]", "Tabella usata"] + (["f_imp catena [%]"] if con_f else [])
    return pd.DataFrame(righe, columns=col)


def tabella_confronto(sup, alb):
    """Albedo di zona: Zona, tabella (centro e banda), Sentinel-2, modello, differenze, albedo usata nel modello. None senza tabella."""
    t = SU.confronto_albedo(sup, alb)
    if t is None:
        return None
    righe = []
    for r in t.itertuples():
        usata = {"sentinel2": "Sentinel-2", "tabella": "tabella", "modello": "modello"}.get(r.origine, "n.d." if not isinstance(r.origine, str) else r.origine)
        righe.append([str(r.zone_id), _f(r.alb_centro) if r.usata else "n.d.", (f"{_f(r.alb_basso)}-{_f(r.alb_alto)}" if r.usata else "n.d."), _f(r.alb_s2), _f(r.alb_modello), _f(r.d_tab_s2), _f(r.d_tab_modello), usata])
    return pd.DataFrame(righe, columns=["Zona", "Albedo tabella (centro)", "Banda tabella", "Albedo Sentinel-2", "Albedo del modello", "Tabella - Sentinel-2", "Tabella - modello", "Albedo usata"])


def tabella_banda_tmr(alb):
    """Tmr al sole (°C) con l'albedo basso, centro e alto della tabella per zona, ampiezza (K) e K per 0,1 di albedo. None se il confronto con la banda non è stato calcolato."""
    b = SU.effetto_banda(alb)
    if b is None:
        return None
    righe = []
    for r in b.itertuples():
        righe.append([str(r.zone_id), f"{_f(r.alpha_tab_basso)}-{_f(r.alpha_tab_alto)}", _f(r.tmr_tab_basso, 1), _f(r.tmr_tab_centro, 1), _f(r.tmr_tab_alto, 1), _f(r.ampiezza_k, 1), _f(r.k_per_0_1, 1), str(int(r.n_ore)) if hasattr(r, "n_ore") and np.isfinite(r.n_ore) else "n.d."])
    return pd.DataFrame(righe, columns=["Zona", "Banda albedo", "Tmr basso [°C]", "Tmr centro [°C]", "Tmr alto [°C]", "Ampiezza [K]", "K per 0,1 di albedo", "Ore"])


def tabella_emissivita_zone(sup):
    """Emissività per classe di zona (centro e banda), informativa, accanto all'emissività media dei pixel Landsat della LST (catena CLMS/ISPRA/WorldCover; con EMISSIVITA_CLASSI = tabella anche la parte non costruita per classe). None senza frazioni."""
    fr = (sup or {}).get("frazioni")
    if fr is None:
        return None
    con_l = "eps_lst_catena" in fr.columns and fr["eps_lst_catena"].notna().any()
    righe = []
    for r in fr.itertuples():
        riga = [str(r.zone_id), _f(r.eps_centro) if r.usata else "n.d.", (f"{_f(r.eps_basso)}-{_f(r.eps_alto)}" if r.usata else "n.d.")]
        if con_l:
            riga.append(_f(r.eps_lst_catena))
        righe.append(riga)
    return pd.DataFrame(righe, columns=["Zona", "Emissività per classe (centro)", "Banda"] + (["Emissività della LST (catena)"] if con_l else []))


LIMITI = (
    "Limiti della tabella per classe. I valori di albedo ed emissività sono ipotesi tratte dalla letteratura (LCZ, rapporto LBL, MODIS), con una banda larga: la variabilità dentro una classe di materiali è maggiore di quella tra le classi, "
    "e la banda basso-alto mette tutte le classi al minimo (o al massimo) nello stesso tempo, quindi è un inviluppo prudente e non un intervallo statistico. WorldCover 2021 ha una sola classe di costruito, con accuratezza globale dell'utente del 65,9 % "
    "e del produttore del 73,2 % (rapporto di validazione v2.0, tabella globale; https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/docs/WorldCover_PVR_V2.0.pdf), e non distingue tetti chiari e scuri, strade e piazzali; non scompone il costruito con la frazione impermeabile della catena CLMS/ISPRA (due prodotti con definizioni diverse; la f_imp è "
    "solo riportata come controllo). Le frazioni di classe sono contate sui pixel con il centro nella zona. Nella LST l'emissività per classe entra solo con EMISSIVITA_CLASSI = tabella, sulla parte non costruita dei pixel Landsat (sezione «Emissività del costruito»); il costruito resta a 0,964. "
    "Per la Tmr non si usa da sola, perché senza una temperatura superficiale coerente (a più alta albedo, una superficie più fredda) l'effetto sarebbe incoerente. "
    "Non provata con dati reali di una zona in questo ambiente, salvo la lettura di tasselli WorldCover reali su Roma.")


def add_section(doc, state, n, sup, alb, zones=None):
    """Sezione «Albedo e emissività per classe di superficie» (chiamata da edh_report_layout.build_report con superfici=...). Ritorna n."""
    import edh_report as R
    from docx.shared import Pt
    doc.add_heading(f"{n}. {TITOLO}", 1)
    for riga in SU.testo_superfici(sup, alb, max_righe=12):
        doc.add_paragraph(riga)
    ti = sup.get("info_tabella") or {}
    doc.add_paragraph("La tabella dà, per sei classi di superficie rilevanti in Italia (raggruppate dalle 11 di ESA WorldCover 2021 v200), albedo a onde corte ed emissività con tre valori: basso, centro e alto. Gli estremi derivano da fonti lette; "
                      "il centro è una scelta di progetto dichiarata. L'albedo di zona è α = Σ f_c α_c / Σ f_c sulle classi tabulate, con le frazioni f_c dal ritaglio WorldCover della zona; la banda è l'inviluppo basso-alto.").runs[0].font.size = Pt(9)
    if ti.get("origine") == "file":
        doc.add_paragraph(f"Tabella dell'utente: file {ti.get('percorso')} (SHA-256 {ti.get('sha256')}); classi sostituite: {', '.join(ti.get('classi_sostituite') or [])}. Le altre classi restano quelle predefinite. "
                          "I valori del file non sono verificati qui.").runs[0].font.size = Pt(9)
    v, s = SU.tabella_classi_testo(sup)
    if v is not None:
        doc.add_heading(f"{n}.1 Valori per classe", 2)
        R._table(doc, v, size=8)
        doc.add_heading(f"{n}.2 Fonti, note e stato di verifica", 2)
        R._table(doc, s, widths=[2.0, 2.6, 4.6, 2.6, 4.6, 3.4], size=6.5)
        doc.add_paragraph("Valori che restano ipotesi o scelte di progetto: " + " ".join(f"({i + 1}) {x}" for i, x in enumerate(SU.ipotesi_non_verificate(sup.get("tabella"))))).runs[0].font.size = Pt(9)
        doc.add_paragraph("Fonti: " + "; ".join(f"{t} ({u})" for t, u in SU.FONTI.values()) + f". Letture del {SU.DATA_LETTURA_FONTI}.").runs[0].font.size = Pt(8)
    tf = tabella_frazioni(sup)
    if tf is not None:
        doc.add_heading(f"{n}.3 Frazioni di classe per zona", 2)
        fc = sup["fonte_classi"]
        doc.add_paragraph(f"Dal ritaglio {fc['nome']} ({'già in cache, nessun nuovo download' if fc.get('da_cache') else 'scaricato una volta e salvato in cache'}); frazione = pixel della classe / pixel con dato dentro la zona. "
                          f"Una zona usa la tabella se almeno il {100 * SU.MIN_FRAC_VALIDA:.0f} % dei suoi pixel è di una classe tabulata.").runs[0].font.size = Pt(9)
        R._table(doc, tf, size=7)
    tc = tabella_confronto(sup, alb)
    if tc is not None:
        doc.add_heading(f"{n}.4 Confronto delle tre albedo di zona", 2)
        doc.add_paragraph("Albedo della tabella (centro e banda), di Sentinel-2 (media d'area di una composita estiva, albedo di cielo sereno alla tarda mattinata) e implicita del modello (radiazione riflessa della cella, circa 5 km, nelle ore estive con sole alto); "
                          "senza Sentinel-2 o senza il confronto con il modello la colonna è «n.d.».").runs[0].font.size = Pt(9)
        R._table(doc, tc, size=7)
    tb = tabella_banda_tmr(alb)
    doc.add_heading(f"{n}.5 Sensibilità della Tmr alla banda basso-alto", 2)
    if tb is not None:
        e = alb["effetto"]
        doc.add_paragraph(f"Ore estive di riferimento del primo anno storico ({e.attrs.get('anno', 'n.d.')}) con radiazione globale di almeno {e.attrs.get('ghi_min', 600):g} W/m2; stessi dati, con la radiazione riflessa R_rifl = α · GHI "
                          "per l'albedo basso, centrale e alto della tabella. Valori medi in °C; l'ampiezza è la differenza tra albedo alto e basso (a più alta albedo, più radiazione riflessa e Tmr più alta).").runs[0].font.size = Pt(9)
        R._table(doc, tb, size=7)
    else:
        doc.add_paragraph(((alb or {}).get("motivo_effetto") or "Sensibilità della Tmr alla banda non calcolata in questa elaborazione (serve la radiazione, WITH_RADIATION, e le coppie zona-cella).")).runs[0].font.size = Pt(9)
    te = tabella_emissivita_zone(sup)
    if te is not None:
        doc.add_heading(f"{n}.6 Emissività per classe", 2)
        doc.add_paragraph("Emissività di zona = Σ f_c ε_c / Σ f_c (banda 31 di MODIS, 10,78-11,28 µm). Per la Tmr non entra (non si usa l'emissività del suolo da sola). "
                          + ("Nella LST la parte non costruita dei pixel usa l'emissività per classe (EMISSIVITA_CLASSI = tabella, stessi valori); il costruito resta a 0,964. " if sup.get("eps_classi_attiva") else "La LST non la usa in questa elaborazione (EMISSIVITA_CLASSI = nessuna o ritaglio non disponibile): resta Sobrino sulla parte non costruita, 0,964 sul costruito. ")
                          + "L'ultima colonna è l'emissività media dei pixel della LST Landsat, non confrontabile direttamente perché ha un'altra definizione di classe e un'altra scala (pixel di 30 m contro zone intere).").runs[0].font.size = Pt(9)
        R._table(doc, te, size=8)
    avvisi = [a for a in (sup.get("avvisi") or [])]
    if avvisi:
        doc.add_heading(f"{n}.7 Avvisi", 2)
        for a in avvisi:
            doc.add_paragraph(a, style="List Bullet")
    doc.add_paragraph(LIMITI).runs[0].font.size = Pt(9)
    return n
