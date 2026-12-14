# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Sezione «Emissività del costruito (fonte e anno)» del report: quota costruita per zona dalla fonte effettivamente usata (CLMS Imperviousness Density 2024, consumo di suolo ISPRA 2024 o ESA WorldCover 2021;
catena EMISSIVITA_COSTRUITO), emissività usata e effetto sulla LST diurna di zona (composita dell'ultima estate e valore pluriennale, prima e dopo), con i limiti della fonte usata e dell'emissività.
Nessuna sezione se EMISSIVITA_COSTRUITO = nessuno (report invariato)."""
from pathlib import Path

import numpy as np
import pandas as pd

import edh_emissivita as EM

NOME_FILE = "quota_costruita_emissivita.png"
TITOLO = "Emissività del costruito"
ETICHETTA_TABELLA = {"clms": "CLMS IMD", "ispra": "ISPRA", "worldcover": "WorldCover"}
DESCRIZIONE_QUOTA = {
    "clms": "media dei sotto-pixel di 10 m della densità di impermeabilizzazione Copernicus HRL (0-100 %, diviso 100) dentro i pixel Landsat di 30 m",
    "ispra": "quota di sotto-pixel di 10 m in consumo di suolo permanente (ISPRA/SNPA 2024) dentro i pixel Landsat di 30 m",
    "worldcover": "quota di pixel ESA WorldCover 2021 di classe «Built-up» dentro i pixel Landsat di 30 m",
}


def titolo(em):
    """Titolo della sezione con la fonte usata e l'anno, se c'è una correzione."""
    e = EM.etichetta_fonte(em)
    return f"{TITOLO} ({e})" if e else TITOLO


def didascalia(em):
    """Didascalia della mappa (la fonte effettiva e l'anno)."""
    d = DESCRIZIONE_QUOTA.get((em or {}).get("scelta_usata"), "quota costruita dentro i pixel Landsat di 30 m")
    return f"su sfondo satellitare Esri World Imagery; {d}, media per zona; bordo nero: zone"


DIDASCALIA = didascalia(None)


def da_includere(em):
    """True se la sezione va nel report: EMISSIVITA_COSTRUITO diverso da «nessuno» (fonte usata o ripiego dichiarato). Con «nessuno» (o «sobrino») il report non cambia."""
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
    X.static_risk_map(g, "_v", title=f"Quota costruita ({EM.etichetta_fonte(em) or 'emissività'})", cmap="Greys", vmin=0.0, vmax=100.0, label="Quota costruita [%]", basemap=basemap, basemap_source=basemap_source,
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
                      ETICHETTA_TABELLA.get(em.get("scelta_usata"), "Sobrino") if r.usata else "Sobrino"])
    return pd.DataFrame(righe, columns=["Zona", "Costruito [%]", "ε Sobrino", "ε nuova", "LST estate prima [°C]", "LST estate dopo [°C]", "Δ LST [K]", "Δ a ε 0,972 / 0,956 [K]",
                                        "LST pluriennale prima [°C]", "LST pluriennale dopo [°C]", "Emissività usata"])


def tabella_classi(em):
    """Per zona, effetto dell'emissività per classe (EMISSIVITA_CLASSI = tabella): ε di Sobrino, ε per classe della parte non costruita, quota di pixel con classe, Δ LST per il costruito e per le classi, intervallo della tabella. None se non attiva."""
    t = em.get("tab")
    if t is None or not EM.classi_attive(em) or "delta_k_classi" not in t.columns:
        return None
    righe = []
    for r in t.itertuples():
        righe.append([str(r.zone_id), _f(r.eps_sobrino, 3), _f(r.eps_classi, 3), _f(100 * r.frac_eps_classi, 0), _f(r.delta_k_solo_costruito, 2), _f(r.delta_k_classi, 2), _f(r.delta_k, 2),
                      f"{_f(r.delta_k_classi_eps_alta, 2)} / {_f(r.delta_k_classi_eps_bassa, 2)}"])
    return pd.DataFrame(righe, columns=["Zona", "ε Sobrino", "ε classi (non costruito)", "Pixel con classe [%]", "Δ costruito [K]", "Δ classi [K]", "Δ totale [K]", "Δ totale a ε alto / basso delle classi [K]"])


LIMITI_CLASSI = (
    "Emissività per classe. I valori della tabella sono quelli di MODIS banda 31 (10,78-11,28 µm; Snyder et al. 1998, tabella 1 nel rapporto di Wan 1997), non della banda 10 di Landsat (10,6-11,19 µm); le corrispondenze tra le classi MODIS (IGBP) e quelle di "
    "WorldCover per arbusti, prato e coltivo e suolo nudo sono ipotesi di progetto; ogni classe è un valore medio tra verde e secco senza conoscere la stagione e il coltivo nudo, la stoppia e il suolo bagnato possono uscire dall'intervallo; "
    "WorldCover è del 2021 e i sotto-pixel di 10 m sono assegnati ai pixel di 30 m con il vicino più prossimo; dove la parte non costruita ha meno del 10 % di sotto-pixel di classi tabulate resta Sobrino. "
    "Le quote costruite (catena delle fonti) e le classi (WorldCover) vengono da prodotti diversi: la parte non costruita è quella lasciata libera dalla fonte della quota costruita, con la composizione di classi di WorldCover tolto il suo costruito."
)

LIMITI_FONTE = {
    "clms": (
        "Quota costruita da Copernicus HRL Imperviousness Density 2024 (10 m; Sentinel-2 gennaio-dicembre 2024, rete neurale U-Net addestrata su prodotti di riferimento; edizione di maggio 2026): è una stima della densità di impermeabilizzazione "
        "(0-100 % del pixel di 10 m), non una classificazione degli edifici; l'impermeabilizzazione include strade e piazzali e non distingue i materiali; la validazione indipendente del prodotto 2024 è indicata come in sospeso sulla pagina "
        "del prodotto e l'accuratezza locale non è nota; il valore è uguale per tutte le estati. Densità 255 (fuori area) e valori oltre 100 non sono usati."),
    "ispra": (
        "Quota costruita dal consumo di suolo ISPRA/SNPA 2024 (10 m, solo Italia, distribuzione Arpa Piemonte): si conta come costruito il consumo PERMANENTE (edifici, strade pavimentate, ferrovia, aeroporti, porti, altre aree impermeabili o pavimentate, "
        "serre pavimentate, discariche) e non il consumo reversibile (terra battuta, cantieri, cave, fotovoltaico a terra), le rotonde e gli svincoli, i corpi idrici artificiali e le serre non pavimentate; la classe è letta dal colore del servizio "
        "cartografico (non dal dato vettoriale/raster originale), il valore è binario a 10 m (0 o 1 per sotto-pixel), la massicciata ferroviaria e le discariche contano come costruito e le rotonde no; il servizio non distingue il suolo non consumato "
        "dalle aree fuori dall'Italia e per questo un raster senza nessun pixel consumato è trattato come assente."),
    "worldcover": (
        "Quota costruita da ESA WorldCover 10 m 2021 v200 (classe «Built-up»): la mappa è del 2021 e l'accuratezza globale è del 76,7 %; errori di classificazione della classe Built-up e trasformazioni successive al 2021 non sono corretti; "
        "il valore è binario a 10 m (0 o 1 per sotto-pixel)."),
}
LIMITI_COMUNI = (
    "Limiti. Il valore 0,964 (0,956-0,972) è l'emissività media della classe «urbano» in banda 10 di Landsat 8-9 (ASTER e MODIS): è un valore di classe, non di materiale (tetti, asfalto e calcestruzzo hanno emissività diverse) "
    "né della città in esame; un'incertezza di 0,008 su ε vale circa 0,6 K (a 320 K) sulla LST dove il pixel è interamente costruito. {fonte} "
    "La quota costruita è calcolata sui 3 x 3 sotto-pixel di 10 m di ogni pixel di 30 m (vicino più prossimo), non sulla geometria "
    "reale degli edifici; dove meno della metà dei sotto-pixel ha dato resta l'emissività di Sobrino e le fonti non sono mescolate nello stesso pixel. La correzione della LST di zona (mediana pluriennale della Statistics API) usa la differenza media pixel per pixel della composita "
    "dell'ultima estate: la Statistics API non vede la quota costruita, quindi non è un ricalcolo pluriennale; la differenza dipende poco dalla temperatura. La LST notturna Sentinel-3 SLSTR (1 km) è invariata: prodotto ufficiale L2 con "
    "emissività propria, non ricalcolabile da qui, con pixel quasi sempre misto. La LST e la SUHI sono descrittive e non entrano nel rischio; la temperatura media radiante (Tmr) non cambia."
)
LIMITI = LIMITI_COMUNI.format(fonte=LIMITI_FONTE["worldcover"])   # testo con la fonte WorldCover (compatibilità)


def limiti(em):
    """Testo dei limiti con quelli della fonte effettivamente usata (senza correzione: tutte le fonti della catena, in ordine)."""
    u = (em or {}).get("scelta_usata")
    fonte = LIMITI_FONTE[u] if u in LIMITI_FONTE else " ".join(LIMITI_FONTE[k] for k in EM.CATENA)
    return LIMITI_COMUNI.format(fonte=fonte)


def add_section(doc, state, n, em, zones, png_dir=None, basemap=True, basemap_source="Esri.WorldImagery", dpi=150, raster=None, esito_raster=None):
    """Sezione «Emissività del costruito (fonte e anno)» (chiamata da edh_report_layout.build_report con emissivita=...). raster: dict di edh_report_raster.raccogli
    (quota costruita per pixel di 30 m al posto della mappa per zona); esito_raster: risultato di edh_sentinel_raster.prepara. Ritorna n."""
    import edh_report as R
    from docx.shared import Pt
    doc.add_heading(f"{n}. {titolo(em)}", 1)
    for riga in EM.testo_emissivita(em):
        doc.add_paragraph(riga)
    attive = EM.classi_attive(em)
    doc.add_paragraph(f"Metodo: eps = f x {_f(em['eps_costruito'], 3)} + (1 - f) x " + ("eps per classe (tabella, WorldCover)" if attive else "eps di Sobrino") + "; 1/LST_nuova = 1/LST + (lambda/rho) ln(eps/eps di Sobrino) (stessa temperatura di brillanza). "
                      f"Dato: {em.get('citazione') or 'nessuna fonte della quota costruita usata'}" + (f", licenza {em['licenza']}" if em.get("licenza") else "") + (f", anno {em['anno_fonte']}" if em.get("anno_fonte") else "") + ". Valore 0,964: " + " ; ".join(em.get("fonti") or EM.FONTI_EPS) + ".").runs[0].font.size = Pt(9)
    tz = tabella_zone(em)
    if tz is not None:
        doc.add_heading(f"{n}.1 Quota costruita e LST per zona", 2)
        doc.add_paragraph("Medie sui pixel Landsat con LST valida dentro la zona; «LST estate» è la composita dell'ultima estate (stessi pixel prima e dopo), «LST pluriennale» è il valore di zona della Statistics API prima e dopo "
                          "la correzione (somma della differenza della composita).").runs[0].font.size = Pt(9)
        R._table(doc, tz, size=7)
        import edh_report_raster as RR
        try:   # quota costruita per pixel Landsat di 30 m se in memoria (RASTER_SENTINEL["f_costruito"]), altrimenti mappa per zona con il motivo
            RR.mappa_o_ripiego(doc, state, "f_costruito", raster, zones, Path(png_dir or ".") / ("raster_" + NOME_FILE),
                               lambda: mappa_png(em, zones, Path(png_dir or ".") / NOME_FILE, dpi=dpi, basemap=basemap, basemap_source=basemap_source),
                               f"Quota costruita ({EM.etichetta_fonte(em) or 'emissività'}) {didascalia(em)}", esito_sentinel=esito_raster, dpi=dpi, basemap=basemap,
                               basemap_source=basemap_source)
        except Exception as ex:
            doc.add_paragraph(f"Mappa non prodotta ({type(ex).__name__}: {ex}).").runs[0].font.size = Pt(9)
    tc = tabella_classi(em)
    if tc is not None:
        doc.add_heading(f"{n}.2 Emissività per classe di superficie", 2)
        doc.add_paragraph("Medie sui pixel Landsat con quota costruita dentro la zona. «Δ costruito» è la differenza di LST dovuta solo al costruito (0,964 con Sobrino sul resto); «Δ classi» è quella dovuta all'emissività per classe sulla parte non costruita; "
                          "l'ultima colonna è il totale con le emissività alta e bassa della tabella per le classi (il costruito a 0,964).").runs[0].font.size = Pt(9)
        R._table(doc, tc, size=7)
    doc.add_paragraph(limiti(em)).runs[0].font.size = Pt(9)
    if em.get("classi") and em["classi"].get("stato") != "non_richiesta":
        doc.add_paragraph(LIMITI_CLASSI).runs[0].font.size = Pt(9)
    return n
