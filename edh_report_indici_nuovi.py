# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Sezione del report Word per gli indici aggiuntivi di edh_indici_nuovi (ETCCDI, EHF, Lancet, evapotraspirazione e aridità, accumulo termico stagionale).

Non cambia gli indicatori esistenti: il report senza `indici_nuovi` resta identico. Gli indici si collegano al flusso del report in due modi:
- `edh_report_layout.build_report(out, path, indici_nuovi=dict)` con il risultato di `edh_indici_nuovi.indici_nuovi_da_clim(out["climate"])` (cella 6c del notebook);
- `indici_nuovi="auto"`: il report richiama `indici_nuovi_da_clim` (parametri in `indici_nuovi_kw`). Il dizionario `out["climate"]` non viene modificato.

Statistiche spaziali (tra celle, sulla media di finestra di ciascuna cella, maschera dei centri come la media d'area, pesi cos(latitudine)):
la tabella 'statistica sensata per indice' è in STATISTICHE_PER_TIPO e in docs/PIANO_MAPPE_E_INDICI.md. Mediana e quantili sono pesati con cos(lat):
celle ordinate per valore, posizione p_c = (somma cumulata dei pesi - peso/2)/somma dei pesi, interpolazione lineare (con pesi uguali la mediana coincide con quella semplice
di numpy; i quartili possono differire leggermente da numpy 'linear'). Le classi (Winkler, UNEP) non si mediano: classe della media e frequenza delle classi tra celle.
Nessun dato EDH reale è stato usato per verificare queste funzioni (solo serie sintetiche).
"""
from pathlib import Path
import numpy as np
import pandas as pd
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt

import edh_indici_nuovi as IN
import edh_indici_clima as CL   # indici bioclimatici e mensili (sviluppo_indici)
import edh_pesature as P

GRUPPI = [
    ("Temperatura (ETCCDI)", ["ID", "GSL", "TXn", "TX10p", "TN10p", "TX90p", "TN90p", "WSDI", "CSDI", "DTR"]),
    ("Precipitazione (ETCCDI)", ["R10mm", "SDII", "CWD", "R95pTOT", "R99pTOT"]),
    ("Ondate di calore: EHF", ["EHF_max", "EHF_giorni", "EHF_severi", "EHF_estremi"]),
    ("Ondate di calore: Lancet Countdown", ["lancet_giorni", "lancet_eventi"]),
    ("Evapotraspirazione e aridità", ["et0_hargreaves", "aridity_index", "cwb", "aridity_class"]),
    ("Accumulo termico stagionale (Winkler e Huglin)", ["GDD_winkler", "winkler_class", "huglin"]),
    # indici bioclimatici e mensili (sviluppo_indici)
    ("Variabili bioclimatiche (BIO1-BIO19)", [f"BIO{i}" for i in range(1, 20)]),
    ("Aridità classica: De Martonne, Lang, Emberger", ["demartonne", "demartonne_class", "lang", "lang_class", "emberger_q2", "emberger_class"]),
    ("Precipitazione stagionale e regime pluviometrico", ["P_inverno", "P_primavera", "P_estate", "P_autunno", "regime_pluviometrico"]),
    # SPI, SPEI e FWI (sviluppo_fasi_bc)
    ("Siccità: SPI", [f"SPI{n}_{s}" for n in (1, 3, 6, 12) for s in ("min", "mesi_secchi")]),
    ("Siccità: SPEI", [f"SPEI{n}_{s}" for n in (1, 3, 6, 12) for s in ("min", "mesi_secchi")]),
    ("Pericolo di incendio: FWI canadese", ["FFMC_max", "DMC_max", "DC_max", "ISI_max", "BUI_max", "FWI_max", "FWI_giorni_alto", "FWI_giorni_molto_alto"]),
]
ORDINE = [v for _, vs in GRUPPI for v in vs]
DERIVATE = {"aridity_class"}      # variabili calcolate dal report (classe sulla media), non presenti nei dataset annuali
DERIVATE |= set(CL.CLASSI_DERIVATE)   # indici bioclimatici e mensili (sviluppo_indici): classi sulla climatologia mensile della finestra

TIPO = {}
for _v in ("ID", "GSL", "WSDI", "CSDI", "R10mm", "CWD", "EHF_giorni", "EHF_severi", "EHF_estremi", "lancet_giorni", "lancet_eventi"):
    TIPO[_v] = "conteggio"
for _v in ("TX10p", "TN10p", "TX90p", "TN90p", "R95pTOT", "R99pTOT"):
    TIPO[_v] = "percentile"
for _v in ("TXn", "EHF_max"):
    TIPO[_v] = "estremo"
for _v in ("DTR", "SDII", "et0_hargreaves", "aridity_index", "cwb", "GDD_winkler", "huglin"):
    TIPO[_v] = "continuo"
for _v in ORDINE:   # SPI, SPEI e FWI (sviluppo_fasi_bc)
    if _v.startswith(("SPI", "SPEI")) or _v.endswith("_max") and _v.split("_")[0] in ("FFMC", "DMC", "DC", "ISI", "BUI", "FWI") or _v.startswith("FWI_giorni"):
        TIPO[_v] = "conteggio" if (_v.endswith("mesi_secchi") or _v.startswith("FWI_giorni")) else "estremo"
TIPO["winkler_class"] = "classe"
TIPO["aridity_class"] = "classe"      # variabile derivata: classe UNEP sul rapporto delle medie di finestra (non e una colonna del dataset annuale)
# indici bioclimatici e mensili (sviluppo_indici)
for _v in CL.ETICHETTE:
    TIPO[_v] = "estremo" if _v in ("BIO5", "BIO6", "BIO13", "BIO14") else "continuo"
for _v in CL.CLASSI_DERIVATE:
    TIPO[_v] = "classe"

COLORI_CLASSI = {"winkler_class": ["#2b83ba", "#abdda4", "#ffffbf", "#fdae61", "#d7191c"],      # fresco -> caldo
                 "aridity_class": ["#8c510a", "#d8b365", "#f6e8c3", "#80cdc1", "#01665e"]}       # iperarido -> umido
# indici bioclimatici e mensili (sviluppo_indici): da arido a umido; regime con colori qualitativi
COLORI_CLASSI.update({"demartonne_class": ["#8c510a", "#d8b365", "#f6e8c3", "#c7eae5", "#80cdc1", "#35978f", "#01665e"],
                      "lang_class": ["#8c510a", "#d8b365", "#f6e8c3", "#80cdc1", "#35978f", "#01665e"],
                      "emberger_class": ["#d8b365", "#f6e8c3", "#80cdc1", "#01665e"],
                      "regime_pluviometrico": ["#e41a1c", "#ff7f00", "#ffff33", "#4daf4a", "#377eb8", "#984ea3", "#a65628", "#999999"]})

# tipo -> (statistiche mostrate, motivo, statistiche non mostrate)
STATISTICHE_PER_TIPO = {
    "conteggio": (("minimo", "mediana", "media", "massimo"),
                  "Giorni, durate ed eventi: minimo, mediana, media e massimo tra celle descrivono la dispersione spaziale (cella con meno e con più giorni).",
                  "nessuna"),
    "continuo": (("minimo", "mediana", "media", "massimo"),
                 "Grandezze continue (DTR, SDII, ET0, aridità, bilancio idrico, gradi-giorno): minimo, mediana, media e massimo tra celle.",
                 "nessuna"),
    "estremo": (("minimo", "mediana", "media", "massimo"),
                "Estremi annui (TXn, EHF_max): il massimo tra celle è la cella più critica, non un picco d'area; la media è la media dei valori di cella, non l'estremo dell'area.",
                "nessuna (massimo e minimo letti come celle estreme)"),
    "percentile": (("p25", "mediana", "media", "p75"),
                   "Percentuali e quantità su percentile (TX10p, TN10p, TX90p, TN90p, R95pTOT, R99pTOT): ha senso la media d'area; mediana e quartili descrivono la dispersione; minimo e massimo non sono mostrati perché non sono un picco assoluto.",
                   "minimo e massimo"),
    "classe": ((),
               "Classi (regione Winkler, classi UNEP di aridità, De Martonne, Lang, Emberger, regime pluviometrico): classe calcolata sulla media (di cella e d'area) e frequenza delle classi tra celle; mai la media di classi.",
               "media, mediana, minimo e massimo dei codici di classe"),
}
NOMI_STAT = {"minimo": "Min", "p25": "1° quartile", "mediana": "Mediana", "media": "Media", "p75": "3° quartile", "massimo": "Max"}

ROMANI = ("I", "II", "III", "IV", "V")


# ----------------------------------------------------------------------------------------------------------------------
# Statistiche pesate
# ----------------------------------------------------------------------------------------------------------------------
quantile_pesato = P.quantile_pesato   # definizione unica in edh_pesature (stessa regola di prima)


def _pesi(mappa):
    return np.broadcast_to(np.cos(np.deg2rad(mappa["latitude"].values))[:, None], mappa.shape)


def statistiche_spaziali(mappa, pesi=None):
    """Statistiche tra celle di una mappa 2D (latitude, longitude; NaN fuori maschera): n, minimo, p25, mediana, media (pesata), p75, massimo.
    Senza pesi: cos(latitudine) sulle celle valide (comportamento originale). Con pesi (DataArray di edh_pesature.pesi): pesatura scelta, e le celle con peso 0 non contano."""
    if pesi is not None:
        st = P.statistiche_pesate(mappa, pesi)
        st["n"] = st.pop("n_celle"); st.pop("peso_totale")
        return st
    v = mappa.transpose("latitude", "longitude").values.astype(float); w = _pesi(mappa.transpose("latitude", "longitude"))
    ok = np.isfinite(v)
    if not ok.any():
        return dict(n=0, minimo=np.nan, p25=np.nan, mediana=np.nan, media=np.nan, p75=np.nan, massimo=np.nan)
    return dict(n=int(ok.sum()), minimo=float(v[ok].min()), p25=quantile_pesato(v, w, 0.25), mediana=quantile_pesato(v, w, 0.5),
                media=float(np.sum(v[ok] * w[ok]) / np.sum(w[ok])), p75=quantile_pesato(v, w, 0.75), massimo=float(v[ok].max()))


def _maschera(da, mask):
    return da.where(mask > 0.5) if mask is not None else da


def mappa_finestra(ds, v, finestra, mask=None):
    """Media di finestra per cella (latitude, longitude) con maschera dei centri; None se i dati non hanno griglia (estrazione a punti)."""
    if v not in ds.data_vars or "latitude" not in ds[v].dims or "longitude" not in ds[v].dims:
        return None
    da = _maschera(ds[v], mask).sel(year=slice(*finestra)).mean("year")
    return da.transpose("latitude", "longitude")


def clim_nuovi(clim, res):
    """Copia (superficiale) di clim con ind_h e ind_f sostituiti dagli indici aggiuntivi: clim originale e risultati esistenti restano invariati."""
    c = dict(clim); c["ind_h"], c["ind_f"] = res["ind_h"], res["ind_f"]
    return c


def risultato(clim, indici_nuovi, **kw):
    """dict di indici_nuovi_da_clim: lo restituisce, oppure lo calcola se indici_nuovi è True o 'auto'."""
    if isinstance(indici_nuovi, dict):
        return indici_nuovi
    if indici_nuovi is True or indici_nuovi == "auto":
        return IN.indici_nuovi_da_clim(clim, **kw)
    raise ValueError("indici_nuovi: dizionario di indici_nuovi_da_clim, True oppure 'auto'")


def _vars(res):
    return [v for v in ORDINE if v in res["ind_h"].data_vars and v in res["ind_f"].data_vars]


def _ha_griglia(res):
    return any("latitude" in res["ind_h"][v].dims for v in _vars(res))


# ----------------------------------------------------------------------------------------------------------------------
# Tabelle
# ----------------------------------------------------------------------------------------------------------------------
def _mappe(clim, res, v, usa_maschera=True):
    (hw, fw), m = clim["windows"], (clim.get("mask") if usa_maschera else None)
    mh, mf = mappa_finestra(res["ind_h"], v, hw, m), mappa_finestra(res["ind_f"], v, fw, m)
    return mh, mf


def tabella_spaziale(clim, res, variabili=None, pesi=None):
    """Statistiche tra celle per indice e periodo (storico, futuro, differenza per cella futuro - storico); righe in formato lungo.
    Le statistiche non sensate per il tipo di indice sono lasciate vuote (NaN). Gli indici di classe sono in tabella_classi. Vuota senza griglia.
    pesi: DataArray di edh_pesature.pesi (area, popolazione o celle contate); senza pesi cos(lat) sulla maschera dei centri come prima.
    Con pesi la maschera dei centri non e applicata: la selezione e il peso (0 per le celle senza intersezione)."""
    cols = ["indice", "nome", "unita", "tipo", "periodo", "n_celle", "minimo", "p25", "mediana", "media", "p75", "massimo", "statistiche_mostrate"]
    rows = []
    for v in (variabili or _vars(res)):
        tipo = TIPO.get(v)
        if tipo is None or tipo == "classe":
            continue
        mh, mf = _mappe(clim, res, v, usa_maschera=pesi is None)
        if mh is None or mf is None:
            continue
        mostrate = STATISTICHE_PER_TIPO[tipo][0]
        for per, mp in (("storico", mh), ("futuro", mf), ("differenza", mf - mh)):
            st = statistiche_spaziali(mp, pesi)
            r = dict(indice=v, nome=IN.NOMI_BREVI.get(v, v), unita=IN.UNITA.get(v, ""), tipo=tipo, periodo=per, n_celle=st["n"],
                     statistiche_mostrate=", ".join(mostrate))
            for k in ("minimo", "p25", "mediana", "media", "p75", "massimo"):
                r[k] = st[k] if k in mostrate else np.nan
            rows.append(r)
    return pd.DataFrame(rows, columns=cols)


NON_APPLICABILE = "non applicabile"
_STAT = ("minimo", "p25", "mediana", "media", "p75", "massimo")


def tabella_spaziale_esporta(sp):
    """Copia di tabella_spaziale per CSV e notebook, senza celle vuote: una statistica non sensata per il tipo di indice (colonna statistiche_mostrate) diventa
    «non applicabile»; una colonna che non e applicabile in nessuna riga (di solito p25 e p75) non e esportata; una statistica mostrata ma non calcolabile (celle senza
    valori) diventa «n.d.». I numeri restano numeri; la tabella numerica di tabella_spaziale non cambia."""
    out = sp.copy()
    if not len(out):
        return out
    for k in _STAT:
        if k not in out.columns:
            continue
        mostrata = out["statistiche_mostrate"].map(lambda m, k=k: k in [x.strip() for x in str(m).split(",")])
        col = pd.Series([v if ok and np.isfinite(v) else ("n.d." if ok else NON_APPLICABILE) for v, ok in zip(out[k], mostrata)], index=out.index, dtype=object)
        if (col == NON_APPLICABILE).all():
            out = out.drop(columns=k)
        else:
            out[k] = col
    return out


def _nome_regione(i):
    lim = IN.WINKLER_LIMITI
    if i == 0:
        return f"Regione I (fino a {lim[0]:.0f} °C giorno)"
    if i == 4:
        return f"Regione V (oltre {lim[3]:.0f} °C giorno)"
    return f"Regione {ROMANI[i]} ({lim[i - 1]:.0f}-{lim[i]:.0f} °C giorno)"


def _nome_unep(i):
    lim = (0.0,) + IN.UNEP_LIMITI
    nome = IN.CLASSI_ARIDITA[i]
    if i == 0:
        return f"{nome.capitalize()} (P/ET0 sotto {lim[1]:.2f})".replace(".", ",")
    if i == 4:
        return f"{nome.capitalize()} (P/ET0 da {lim[4]:.2f})".replace(".", ",")
    return f"{nome.capitalize()} (P/ET0 {lim[i]:.2f}-{lim[i + 1]:.2f})".replace(".", ",")


def _media_pesata(mp):
    st = statistiche_spaziali(mp)
    return st["media"]


def _frequenze(classi, n_classi):
    """% di area (celle pesate con cos lat) per classe 0..n-1 da una mappa di classi."""
    v = classi.transpose("latitude", "longitude").values.astype(float); w = _pesi(classi.transpose("latitude", "longitude"))
    ok = np.isfinite(v)
    if not ok.any():
        return [np.nan] * n_classi
    return [float(100 * w[ok & (v == k)].sum() / w[ok].sum()) for k in range(n_classi)]


def _ai_finestra(ds, finestra, mask):
    """Indice di aridità sulla media di finestra: (media cwb + media ET0)/media ET0 = P/ET0 con rapporto delle medie (non media dei rapporti annui)."""
    if "cwb" in ds.data_vars and "et0_hargreaves" in ds.data_vars:
        c, e = mappa_finestra(ds, "cwb", finestra, mask), mappa_finestra(ds, "et0_hargreaves", finestra, mask)
        if c is None or e is None:
            return None
        return ((c + e) / e.where(e > 0))
    return mappa_finestra(ds, "aridity_index", finestra, mask)


def tabella_classi(clim, res):
    """Classi su media di finestra per cella: lista di dict(var, titolo, nomi, classe_media_h/f, mappa_h/f, tabella) per la regione Winkler e per le classi UNEP.
    tabella: classe, % area storico, % area futuro (celle pesate con cos lat). classe_media = classe della media d'area, non media di classi."""
    (hw, fw), m = clim["windows"], clim.get("mask")
    out = []
    ind = res["ind_h"]
    if "GDD_winkler" in ind.data_vars:
        gh, gf = mappa_finestra(res["ind_h"], "GDD_winkler", hw, m), mappa_finestra(res["ind_f"], "GDD_winkler", fw, m)
        if gh is not None and gf is not None:
            out.append(_dict_classi("winkler_class", "Regione Winkler", [_nome_regione(i) for i in range(5)],
                                    gh, gf, lambda x: IN.classe_winkler(x) - 1, _media_pesata(gh), _media_pesata(gf)))
    if "cwb" in ind.data_vars or "aridity_index" in ind.data_vars:
        ah, af = _ai_finestra(res["ind_h"], hw, m), _ai_finestra(res["ind_f"], fw, m)
        if ah is not None and af is not None:
            out.append(_dict_classi("aridity_index", "Classe UNEP di aridità", [_nome_unep(i) for i in range(5)], ah, af, IN.classe_aridita, _ai_area(res["ind_h"], hw, m), _ai_area(res["ind_f"], fw, m)))
    out += classi_climatiche(clim, res)   # indici bioclimatici e mensili (sviluppo_indici)
    return out


# indici bioclimatici e mensili (sviluppo_indici) ------------------------------------------------------------------------
NOMI_CLASSI_CL = {"demartonne_class": "Classe di De Martonne", "lang_class": "Classe di Lang", "emberger_class": "Classe di Emberger (Q2)",
                  "regime_pluviometrico": "Regime pluviometrico"}
LEGENDA_CL = {"demartonne_class": "Classe di De Martonne (P/(T + 10), mm/°C)", "lang_class": "Classe di Lang (P/T, mm/°C)",
              "emberger_class": "Classe di Emberger (Q2)", "regime_pluviometrico": "Regime pluviometrico (stagioni per pioggia decrescente)"}
VALORE_CL = {"demartonne_class": "indice di De Martonne", "lang_class": "pluviofattore di Lang", "emberger_class": "quoziente Q2 di Emberger"}


def _nomi_con_limiti(nomi, limiti, unita=""):
    u = f" {unita}" if unita else ""
    out = []
    for i, n in enumerate(nomi):
        if i == 0:
            out.append(f"{n.capitalize()} (sotto {limiti[0]:g}{u})")
        elif i == len(nomi) - 1:
            out.append(f"{n.capitalize()} (da {limiti[-1]:g}{u})")
        else:
            out.append(f"{n.capitalize()} ({limiti[i - 1]:g}-{limiti[i]:g}{u})")
    return out


def nomi_classi_cl(var):
    """Nomi delle classi con i limiti (De Martonne, Lang, Emberger) o con le sigle (regime)."""
    if var == "demartonne_class":
        n = _nomi_con_limiti(CL.DE_MARTONNE_CLASSI, CL.DE_MARTONNE_LIMITI)
        n[-2], n[-1] = "Molto umido (35-55, 55 compreso)", "Estremamente umido (oltre 55)"
        return n
    if var == "lang_class":
        return _nomi_con_limiti(CL.LANG_CLASSI, CL.LANG_LIMITI)
    if var == "emberger_class":
        return _nomi_con_limiti(CL.EMBERGER_CLASSI, CL.EMBERGER_LIMITI)
    sig = {t: "/".join(k for k, v in CL.REGIME_TIPI.items() if v == t) for t in CL.REGIME_CLASSI[:-1]}
    return [f"{t.capitalize()} ({sig[t]})" for t in CL.REGIME_CLASSI[:-1]] + ["Altro (altre sigle)"]


def _clima_finestra(mens, finestra, mask):
    """Climatologia mensile (month, latitude, longitude) degli anni della finestra, con la maschera dei centri; None senza griglia."""
    if mens is None or "latitude" not in mens.dims or "longitude" not in mens.dims:
        return None
    cl = CL.climatologia(mens, range(finestra[0], finestra[1] + 1))
    return cl.where(mask > 0.5) if mask is not None else cl


def _clima_area(cl):
    """Media d'area (pesi cos lat sulle celle valide) di ogni mese e variabile della climatologia: Dataset con la sola dimensione month."""
    w = np.cos(np.deg2rad(cl["latitude"]))
    out = {}
    for v in ("tx", "tn", "tm", "pr"):
        if v in cl.data_vars:
            x = cl[v]
            ww = w.where(x.notnull()) if hasattr(w, "where") else w
            out[v] = (x * ww).sum(("latitude", "longitude")) / ww.where(x.notnull()).sum(("latitude", "longitude"))
    import xarray as xr
    return xr.Dataset(out)


def climatologie(clim, res):
    """(climatologia storico, futuro, area storico, area futuro) da ind_h_mensili / ind_f_mensili, o None se mancano o senza griglia."""
    mh, mf = res.get("ind_h_mensili"), res.get("ind_f_mensili")
    if mh is None or mf is None or "pr" not in mh.data_vars:
        return None
    (hw, fw), m = clim["windows"], clim.get("mask")
    ch, cf = _clima_finestra(mh, hw, m), _clima_finestra(mf, fw, m)
    if ch is None or cf is None:
        return None
    return ch, cf, _clima_area(ch), _clima_area(cf)


def classi_climatiche(clim, res):
    """Classi di De Martonne, Lang, Emberger (solo Q2) e regime pluviometrico sulla climatologia mensile della finestra di ogni cella (mai media di classi)
    e della media d'area della climatologia (classe d'area). Vuoto senza ind_h_mensili / ind_f_mensili con griglia."""
    cc = climatologie(clim, res)
    if cc is None:
        return []
    ch, cf, ah, af = cc
    ih, if_ = CL.indici_climatologia(ch), CL.indici_climatologia(cf)
    iah, iaf = CL.indici_climatologia(ah), CL.indici_climatologia(af)
    out = []
    for var, (_, _, base) in CL.CLASSI_DERIVATE.items():
        nomi = nomi_classi_cl(var)
        if base is not None:
            f = {"demartonne_class": CL.classe_de_martonne, "lang_class": CL.classe_lang, "emberger_class": CL.classe_emberger}[var]
            d = _dict_classi(var, NOMI_CLASSI_CL[var], nomi, ih[base].transpose("latitude", "longitude"), if_[base].transpose("latitude", "longitude"), f,
                             float(iah[base]), float(iaf[base]))
            d["valore_nome"] = VALORE_CL[var]
        else:
            d = _dict_classi(var, NOMI_CLASSI_CL[var], nomi, ih[var].transpose("latitude", "longitude"), if_[var].transpose("latitude", "longitude"),
                             lambda x: x, float(iah[var]), float(iaf[var]))
            d["valori"] = None
            st = {k: float(iah[n]) for k, n in (("I", "P_inverno"), ("P", "P_primavera"), ("E", "P_estate"), ("A", "P_autunno"))}
            sf = {k: float(iaf[n]) for k, n in (("I", "P_inverno"), ("P", "P_primavera"), ("E", "P_estate"), ("A", "P_autunno"))}
            d.update(sigla_h=CL.sigla_regime(st), sigla_f=CL.sigla_regime(sf), stagioni_h=st, stagioni_f=sf)
        d["titolo_legenda"] = LEGENDA_CL[var]
        if var == "emberger_class":
            d["variante_h"], d["variante_f"] = CL.variante_invernale(float(iah["BIO6"])), CL.variante_invernale(float(iaf["BIO6"]))
        out.append(d)
    return out


def _dict_classi(var, titolo, nomi, vh, vf, f_classe, area_h, area_f):
    """vh/vf: mappe del valore su cui si classifica; area_h/area_f: valore d'area (media pesata, o rapporto delle medie per l'aridità)."""
    ch, cf = f_classe(vh), f_classe(vf)
    kh = int(np.asarray(f_classe(xr_scalar(area_h))).item()) if np.isfinite(area_h) else None
    kf = int(np.asarray(f_classe(xr_scalar(area_f))).item()) if np.isfinite(area_f) else None
    tab = pd.DataFrame({"Classe": nomi, "Area storico (%)": _frequenze(ch, len(nomi)), "Area futuro (%)": _frequenze(cf, len(nomi))})
    return dict(var=var, titolo=titolo, nomi=nomi, classe_media_h=kh, classe_media_f=kf, valore_medio_h=area_h, valore_medio_f=area_f,
                mappa_h=ch, mappa_f=cf, tabella=tab, valori=_valori_classi(vh, vf, area_h, area_f))


def _valori_classi(vh, vf, area_h, area_f):
    """Valori del campo sottostante alla classe (GDD o P/ET0) tra le celle: Periodo, Celle, Min, Mediana, Media, Max (la media e quella d'area usata per la classe)."""
    rows = []
    for nome, m, a in (("Storico", vh, area_h), ("Futuro", vf, area_f)):
        s = statistiche_spaziali(m)
        rows.append([nome, s["n"], s["minimo"], s["mediana"], a if np.isfinite(a) else s["media"], s["massimo"]])
    return pd.DataFrame(rows, columns=["Periodo", "Celle", "Min", "Mediana", "Media", "Max"])


def xr_scalar(x):
    import xarray as xr
    return xr.DataArray(float(x))


def _ai_area(ds, finestra, mask):
    """Aridità d'area = (media d'area cwb + media d'area ET0)/media d'area ET0 (rapporto delle medie)."""
    if "cwb" in ds.data_vars and "et0_hargreaves" in ds.data_vars:
        c, e = _media_pesata(mappa_finestra(ds, "cwb", finestra, mask)), _media_pesata(mappa_finestra(ds, "et0_hargreaves", finestra, mask))
        return (c + e) / e if np.isfinite(e) and e > 0 else float("nan")
    return _media_pesata(mappa_finestra(ds, "aridity_index", finestra, mask))


def tabella_classi_lunga(clim, res):
    """Formato lungo per CSV: indice, classe, % area storico e futuro, più la classe della media d'area."""
    rows = []
    for d in tabella_classi(clim, res):
        for i, nome in enumerate(d["nomi"]):
            rows.append(dict(indice=d["var"], classe=nome, area_storico_pct=d["tabella"]["Area storico (%)"][i], area_futuro_pct=d["tabella"]["Area futuro (%)"][i],
                             classe_media_storico=d["nomi"][d["classe_media_h"]] if d["classe_media_h"] is not None else "",
                             classe_media_futuro=d["nomi"][d["classe_media_f"]] if d["classe_media_f"] is not None else ""))
    return pd.DataFrame(rows, columns=["indice", "classe", "area_storico_pct", "area_futuro_pct", "classe_media_storico", "classe_media_futuro"])


# ----------------------------------------------------------------------------------------------------------------------
# Schede
# ----------------------------------------------------------------------------------------------------------------------
def _gruppo_di(v):
    for nome, vs in GRUPPI:
        if v in vs:
            return nome
    return ""


def _mappa_classi_png(path, d, zones, dpi=150, colori=None, basemap=True, basemap_source="Esri.WorldImagery"):
    """Mappa a classi per cella, storico e futuro affiancati (stessa misura), impaginata per A4 da edh_figure: legenda a classi comune sotto le mappe con le SOLE
    classi presenti in almeno un periodo (le stesse con area > 0 nella tabella delle frequenze), estensione = celle + zone con margine, attribuzione Esri nel piede.
    I metadati del PNG elencano le classi presenti e quelle in legenda."""
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch
    import edh_figure as F
    cmap = ListedColormap(colori or COLORI_CLASSI["winkler_class"])

    def bordi(x):
        if len(x) > 1:
            m = (x[1:] + x[:-1]) / 2
            return np.concatenate([[x[0] - (m[0] - x[0])], m, [x[-1] + (x[-1] - m[-1])]])
        return np.array([x[0] - 0.022, x[0] + 0.022])

    mappe = [d[k].transpose("latitude", "longitude") for k in ("mappa_h", "mappa_f")]
    bx, by = bordi(mappe[0]["longitude"].values), bordi(mappe[0]["latitude"].values)
    zb = None
    if zones is not None and len(zones):
        try:
            zb = zones.to_crs(4326).total_bounds
        except Exception:
            zb = None
    est = F.estensione([min(bx[0], bx[-1]), min(by[0], by[-1]), max(bx[0], bx[-1]), max(by[0], by[-1])], zb)
    presenti_k = sorted({int(x) for m in mappe for x in np.unique(m.values[np.isfinite(m.values)])})
    per_pannello = [[d["nomi"][int(x)] for x in np.unique(m.values[np.isfinite(m.values)])] for m in mappe]
    nomi = [d["nomi"][k] for k in presenti_k]
    titolo_leg = d.get("titolo_legenda") or ("Regione Winkler (GDD aprile-ottobre, °C giorno)" if "Regione" in d["nomi"][0] else "Classe UNEP di aridità (P/ET0)")
    L = F.Impaginazione(est, 2, 2, titolo=d.get("titolo"), titoli=["Storico", "Futuro"], legende=None, dpi=dpi,
                        comune={"tipo": "voci", "nomi": nomi, "etichetta": titolo_leg})
    ok = None
    for ax, da in zip(L.assi, mappe):
        ax.pcolormesh(bx, by, np.ma.masked_invalid(da.values), cmap=cmap, vmin=-0.5, vmax=cmap.N - 0.5, alpha=0.7 if basemap else 1.0, edgecolors="black", linewidth=0.3, zorder=2)
        if zones is not None:
            try:
                zones.to_crs(4326).boundary.plot(ax=ax, color="#1f4e9c", linewidth=0.9, zorder=3)
            except Exception:
                pass
        F.limiti(ax, est)
        r = F.sfondo(ax, est, basemap, basemap_source)
        ok = r if ok is None else (ok and r)
    F.voci(L.legenda_comune, [Patch(facecolor=cmap(k), edgecolor="black", linewidth=0.4, label=d["nomi"][k]) for k in presenti_k], titolo_leg)
    L.chiudi(ok, basemap_source)
    meta = dict(tipo="mappa_classi", indicatore=d["var"], titolo=d.get("titolo"), etichetta_legenda=titolo_leg, legenda="classi", pannelli=2,
                classi_presenti=nomi, classi_legenda=nomi, classi_per_pannello=per_pannello, classi_tutte=list(d["nomi"]),
                sfondo=basemap_source if basemap else None, sfondo_ok=ok)
    F.salva(L.fig, path, dpi, meta)
    return Path(path)


def schede(clim, res, zones=None, outdir="report_png", basemap=True, basemap_source="Esri.WorldImagery", dpi=170):
    """Schede (dict come edh_report_vars.variable_cards) per ogni indice aggiuntivo, nell'ordine delle famiglie.
    Aggiunge: nuovo=True, gruppo, tipo, spaziale (statistiche tra celle: DataFrame), classi (dict o None). Gli indici di classe hanno scheda propria."""
    import edh_report_vars as V
    cn = clim_nuovi(clim, res)
    vs = [v for v in _vars(res) if TIPO.get(v) != "classe"]
    cards = {c["var"]: c for c in V.variable_cards(cn, zones, variables=vs, outdir=outdir, images_dir=None, reuse=False, basemap=basemap,
                                                     basemap_source=basemap_source, dpi=dpi, include_hourly=False)}
    sp = tabella_spaziale(clim, res)
    cl = {d["var"]: d for d in tabella_classi(clim, res)}
    out = []
    for v in ORDINE:
        if v == "winkler_class":
            if v in _vars(res) and "winkler_class" in cl:
                out.append(_scheda_classe(clim, res, cl["winkler_class"], v, zones, outdir, dpi, basemap, basemap_source))
            continue
        if v == "aridity_class":      # scheda propria come la regione Winkler: mappa a classi, tabella delle frequenze, classe sulla media
            if "aridity_index" in cl:
                out.append(_scheda_classe(clim, res, cl["aridity_index"], v, zones, outdir, dpi, basemap, basemap_source))
            continue
        if v in CL.CLASSI_DERIVATE:   # indici bioclimatici e mensili (sviluppo_indici): classi sulla climatologia mensile della finestra
            if v in cl:
                out.append(_scheda_classe(clim, res, cl[v], v, zones, outdir, dpi, basemap, basemap_source))
            continue
        c = cards.get(v)
        if c is None:
            continue
        c.update(nuovo=True, gruppo=_gruppo_di(v), tipo=TIPO.get(v, "continuo"), spaziale=sp[sp["indice"] == v].reset_index(drop=True),
                 classi=cl.get(v))
        out.append(c)
    return out


def _scheda_classe(clim, res, d, v, zones, outdir, dpi, basemap=True, basemap_source="Esri.WorldImagery"):
    (hw, fw) = clim["windows"]
    png = _mappa_classi_png(Path(outdir) / f"classi_{v.replace('_class', '').replace('aridity', 'unep')}.png", d, zones, dpi=min(dpi, 150), colori=COLORI_CLASSI.get(v), basemap=basemap, basemap_source=basemap_source)
    kh, kf = d["classe_media_h"], d["classe_media_f"]
    nh, nf = (d["nomi"][kh].split(" (")[0] if kh is not None else "-"), (d["nomi"][kf].split(" (")[0] if kf is not None else "-")
    if v in CL.CLASSI_DERIVATE:   # indici bioclimatici e mensili (sviluppo_indici)
        txt = _testo_classe_cl(d, v, hw, fw, nh, nf)
    elif v == "winkler_class":
        txt = (f"Regione Winkler calcolata sul GDD medio di finestra di ogni cella ({hw[0]}-{hw[1]} e {fw[0]}-{fw[1]}); sulla media d'area: {nh} (storico) e {nf} (futuro), "
               f"GDD medio d'area {_f(d['valore_medio_h'])} → {_f(d['valore_medio_f'])} °C giorno. La classe è di cella o d'area: non si media tra classi.")
    else:
        txt = (f"Classe UNEP di aridità calcolata sul rapporto P/ET0 delle medie di finestra di ogni cella ({hw[0]}-{hw[1]} e {fw[0]}-{fw[1]}); sulla media d'area: {nh} (storico) e {nf} (futuro), "
               f"P/ET0 d'area {_f(d['valore_medio_h'], 2)} → {_f(d['valore_medio_f'], 2)}. La classe è di cella o d'area: non si media tra classi. "
               f"La classificazione UNEP è definita su medie di 30 anni: qui si usano finestre di {hw[1] - hw[0] + 1} e {fw[1] - fw[0] + 1} anni, quindi è indicativa.")
    import edh_labels as LB
    return dict(var=v, kind="annuale", label=IN.NOMI_BREVI.get(v) or NOMI_CLASSI_CL.get(v) or LB.indicator_label(v), unit=IN.UNITA.get(v, ""), unit_d="", d=None, table=d["tabella"], text=txt,
                map_png=png, series_png=None, map_src="generata", series_src="", nuovo=True, gruppo=_gruppo_di(v), tipo="classe",
                spaziale=pd.DataFrame(), classi=d, valori=d["valori"])


def _testo_classe_cl(d, v, hw, fw, nh, nf):
    """Testo della scheda di una classe climatica (indici bioclimatici e mensili, sviluppo_indici)."""
    fin = (f"sulla climatologia mensile di ogni cella ({hw[0]}-{hw[1]} e {fw[0]}-{fw[1]}): medie dei mesi sugli anni della finestra, poi indice e classe; "
           f"sulla climatologia media d'area: {nh} (storico) e {nf} (futuro). La classe è di cella o d'area: non si media tra classi. ")
    lim = (f"Le classificazioni sono nate su normali di 30 anni: con finestre di {hw[1] - hw[0] + 1} e {fw[1] - fw[0] + 1} anni sono indicative.")
    if v == "regime_pluviometrico":
        sig = lambda x: x or "-"
        return (f"Regime pluviometrico {fin}Sigla d'area {sig(d.get('sigla_h'))} (storico) e {sig(d.get('sigla_f'))} (futuro): stagioni in ordine decrescente di "
                f"precipitazione (I inverno con dicembre, P primavera, E estate, A autunno); a parità vale l'ordine I, P, E, A. {lim}")
    testo = f"{NOMI_CLASSI_CL[v]} {fin}Valore d'area {_f(d['valore_medio_h'], 1)} → {_f(d['valore_medio_f'], 1)}. "
    if v == "emberger_class":
        testo += (f"Classi del solo Q2 (tabella PIK); il climagramma completo di Emberger non è riprodotto. Variante invernale dalla minima del mese più freddo: "
                  f"{d.get('variante_h', '-')} (storico), {d.get('variante_f', '-')} (futuro). ")
    return testo + lim


def tabella_mensile(clim, res):
    """Climatologia mensile media d'area (pesi cos lat): mese, Tmedia e P storico, futuro e differenza. None se mancano gli indici mensili."""
    cc = climatologie(clim, res)
    if cc is None:
        return None
    _, _, ah, af = cc
    rows = []
    for i, mese in enumerate(CL.NOMI_MESI):
        r = {"Mese": mese}
        for v, nome in (("tm", "Tmedia (°C)"), ("pr", "P (mm)")):
            h, f = float(ah[v].isel(month=i)), float(af[v].isel(month=i))
            r[f"{nome} storico"], r[f"{nome} futuro"], r[f"{nome} differenza"] = h, f, f - h
        rows.append(r)
    return pd.DataFrame(rows)


def climogramma_png(path, tab, finestre, variabile="pr", dpi=150):
    """Grafico mensile d'area, storico e futuro: precipitazione (barre, variabile='pr') o temperatura media (linee, variabile='tm')."""
    import edh_figure as F
    (h0, h1), (f0, f1) = finestre
    x = np.arange(12)
    fig, ax = F.figura_grafico(dpi=dpi)
    if variabile == "pr":
        col, titolo, ylab = "P (mm)", "Precipitazione mensile media d'area", "Precipitazione (mm)"
        ax.bar(x - 0.2, tab[f"{col} storico"], 0.4, color="#9ecae1", label=f"Storico {h0}-{h1}")
        ax.bar(x + 0.2, tab[f"{col} futuro"], 0.4, color="#3182bd", label=f"Futuro {f0}-{f1}")
    else:
        col, titolo, ylab = "Tmedia (°C)", "Temperatura media mensile media d'area", "Temperatura (°C)"
        ax.plot(x, tab[f"{col} storico"], color="#fdae61", marker="o", label=f"Storico {h0}-{h1}")
        ax.plot(x, tab[f"{col} futuro"], color="#d7191c", marker="o", label=f"Futuro {f0}-{f1}")
    ax.set_xticks(x, [m[:3] for m in CL.NOMI_MESI])
    ax.legend()
    F.stile_grafico(ax, titolo=titolo, ylabel=ylab, assi_numerici="y")
    F.salva(fig, path, dpi, dict(tipo="grafico", indicatore="clima_mensile_" + variabile, titolo=titolo, unita="mm" if variabile == "pr" else "°C"))
    return Path(path)


def _sezione_mensile(doc, state, numero, clim, res, png_dir):
    """Sottosezione «Clima mensile»: tabella della climatologia d'area e climogramma (indici bioclimatici e mensili, sviluppo_indici)."""
    import edh_report as R
    tab = tabella_mensile(clim, res)
    if tab is None:
        return False
    doc.add_heading(f"{numero} Clima mensile (medie e totali mensili)", 2)
    doc.add_paragraph("Media d'area (pesi cos lat) delle medie mensili sugli anni di ciascuna finestra: temperatura media = (media di Tmax + media di Tmin)/2, "
                      "precipitazione = totale del mese. Gli indici mensili ETCCDI (TXx, TNx, TXn, TNn, DTR, Rx1day, Rx5day, TX10p, TX90p, TN10p, TN90p) sono nel foglio "
                      "Excel «Indici_mensili».").runs[0].font.size = Pt(9)
    t = tab.copy()
    for c in t.columns[1:]:
        t[c] = t[c].map(lambda x: _f(x, 1))
    R._table(doc, t, widths=[2.2] + [1.9] * 6, size=7.5)
    import tempfile
    import edh_figure as F
    cartella = Path(png_dir) if png_dir else Path(tempfile.mkdtemp(prefix="edh_mensile_"))
    for v, testo in (("tm", "temperatura media mensile"), ("pr", "precipitazione mensile")):
        png = climogramma_png(cartella / f"clima_mensile_{v}.png", tab, clim["windows"], v)
        F.inserisci(doc, png)
        R._caption(doc, state, f"Clima mensile d'area: {testo}, storico e futuro.")
    return True


def _f(x, k=1):
    import edh_report as R
    return R.fnum(x, k) if np.isfinite(x) else "-"


# ----------------------------------------------------------------------------------------------------------------------
# Documento
# ----------------------------------------------------------------------------------------------------------------------
def _tab_spaziale_scheda(c):
    sp = c.get("spaziale")
    if sp is None or not len(sp):
        return None
    mostrate = STATISTICHE_PER_TIPO[c["tipo"]][0]
    t = pd.DataFrame({"Periodo": sp["periodo"].map({"storico": "Storico", "futuro": "Futuro", "differenza": "Differenza"}), "Celle": sp["n_celle"].astype(int).astype(str)})
    for k in mostrate:
        t[NOMI_STAT[k]] = sp[k].map(lambda x: _f(x, 2))
    return t


def _tabella_testo(doc, df, widths=None, size=8):
    """Come edh_report._table ma con le colonne di testo allineate a sinistra."""
    import edh_report as R
    t = R._table(doc, df, widths=widths, size=size)
    for row in t.rows:
        for c in row.cells[1:]:
            c.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.LEFT
    return t


def _scheda_doc(doc, c, state, numero, con_figure=True):
    import edh_report as R
    import edh_report_vars as V
    doc.add_heading(f"{numero} {c['label']}", 3)
    import edh_descrizioni as DD
    DD.aggiungi(doc, c["var"])
    import edh_report_limiti as LIM
    LIM.aggiungi_avviso(doc, state, c["var"])
    p = doc.add_paragraph(V.DESCR.get(c["var"], "Indice calcolato dalle variabili giornaliere del modello.") + f" Unità: {c['unit_d'] or 'adimensionale'}.")
    if p.runs:
        p.runs[0].italic = True
    doc.add_paragraph(c["text"])
    if c["tipo"] == "classe":
        t = c["table"].copy()
        for col in t.columns[1:]:
            t[col] = t[col].map(lambda x: _f(x, 0))
        R._table(doc, t, widths=[8, 3, 3], size=8)
        if c.get("valori") is not None and len(c["valori"]):
            vn = (c.get("classi") or {}).get("valore_nome")
            doc.add_paragraph(f"Valore su cui si classifica ({vn}), tra le celle; la media è quella d'area usata per la classe:" if vn else
                              "Valore su cui si classifica (GDD per Winkler, P/ET0 per UNEP), tra le celle; la media è quella d'area usata per la classe:").runs[0].font.size = Pt(9)
            vt = c["valori"].copy()
            vt["Celle"] = vt["Celle"].astype(int).astype(str)
            for col in ("Min", "Mediana", "Media", "Max"):
                vt[col] = vt[col].map(lambda x: _f(x, 2))
            R._table(doc, vt, widths=[3.5, 1.8, 2.4, 2.4, 2.4, 2.4], size=8)
    else:
        tb = c["table"].copy()
        for col in tb.columns[1:]:
            tb[col] = tb[col].map(lambda x: "-" if not np.isfinite(x) else R.fnum(x, 2))
        doc.add_paragraph("Tra gli anni di ciascuna finestra (media d'area):").runs[0].font.size = Pt(9)
        R._table(doc, tb, widths=[4, 2.4, 2.4, 2.4, 2.4, 2.4], size=8)
        V.nota_variazione(doc)
        ts = _tab_spaziale_scheda(c)
        if ts is not None:
            d = doc.add_paragraph("Tra le celle (media di finestra di ogni cella; mediana e quartili pesati con cos lat). " + STATISTICHE_PER_TIPO[c["tipo"]][1]); d.runs[0].font.size = Pt(9)
            R._table(doc, ts, widths=[3.5, 1.8, 2.4, 2.4, 2.4, 2.4], size=8)
        elif c.get("spaziale") is not None:
            doc.add_paragraph("Statistiche tra celle non prodotte: estrazione a punti, senza griglia.").runs[0].font.size = Pt(9)
        cl = c.get("classi")
        if cl is not None:
            kh, kf = cl["classe_media_h"], cl["classe_media_f"]
            import edh_report_methods as _M
            _nh, _nf = _M.anni_finestre()
            doc.add_paragraph(f"Classe UNEP sul rapporto delle medie di finestra: area {cl['nomi'][kh].split(' (')[0] if kh is not None else '-'} (storico), {cl['nomi'][kf].split(' (')[0] if kf is not None else '-'} (futuro). "
                              f"Frequenza delle classi tra le celle (% di area, pesi cos lat); finestre di {_nh} e {_nf} anni, non 30: classificazione indicativa.").runs[0].font.size = Pt(9)
            t = cl["tabella"].copy()
            for col in t.columns[1:]:
                t[col] = t[col].map(lambda x: _f(x, 0))
            R._table(doc, t, widths=[8, 3, 3], size=8)
    if not con_figure and c["tipo"] != "classe":
        return      # appendice del report compatto: la mappa e il grafico stanno nei piccoli multipli (gli indici di classe conservano la mappa a classi)
    if c["map_png"] is not None:
        import edh_figure as F
        F.inserisci(doc, c["map_png"])
        R._caption(doc, state, f"{c['label']}: " + ("classe per cella, storico e futuro" if c["tipo"] == "classe" else "mappa futuro - storico per cella") + f" ({c['map_src']}); contorni blu: zone"
                   + F.testo_valori(c["map_png"], "; ") + ".")
    if c["series_png"] is not None:
        import edh_figure as F
        F.inserisci(doc, c["series_png"])
        R._caption(doc, state, f"{c['label']}: andamento annuo ({c['series_src']}).")


def add_section(doc, state, n, clim, res, cards, location=None, compatto=False, png_dir=None):
    """Aggiunge la sezione «Indici climatici aggiuntivi» (numero n). cards: risultato di schede()."""
    import edh_report as R
    (h0, h1), (f0, f1) = clim["windows"]
    b, ind = res.get("base") or {}, res["ind_h"]
    doc.add_heading(f"{n}. Indici climatici aggiuntivi (ETCCDI, EHF, Lancet, aridità, accumulo termico, bioclima, regime)", 1)
    doc.add_paragraph("Indici calcolati da serie giornaliere (massimo, minimo e media giornalieri di temperatura, precipitazione giornaliera) con edh_indici_nuovi. "
                      "Si aggiungono agli indicatori delle sezioni precedenti senza modificarli e non entrano nei pesi del rischio. "
                      "Per ogni indice: serie annua storica e futura, tabelle tra gli anni e tra le celle, mappa della differenza futuro - storico (dove esiste la griglia).")
    doc.add_heading(f"{n}.1 Periodo di base e parametri", 2)
    base = b.get("base") or ind.attrs.get("periodo_base")
    pb = [("Periodo di base dei percentili", f"{base[0]}-{base[1]}" if base else "-"), ("Anni del periodo di base", str(b.get("n_anni", ind.attrs.get("periodo_base_anni", "-")))),
          ("Origine del periodo di base", str(b.get("origine", ind.attrs.get("periodo_base_origine", "-")))),
          ("Durata minima di un'ondata Lancet", f"{ind.attrs.get('lancet_min_giorni', b.get('lancet_min_giorni', '-'))} giorni consecutivi"),
          ("Finestre di confronto", f"storico {h0}-{h1} e futuro {f0}-{f1}"),
          ("Soglie di calendario", "finestra centrata di 5 giorni, quantile di tipo 8; 10°, 90°, 95° percentile"),
          ("Aggregazione spaziale", "media d'area e statistiche tra celle con pesi cos(latitudine), celle della maschera dei centri")]
    rg = res.get("regole_spaziali") or P.regole_predefinite(res)
    pb += [("Regola di selezione delle celle (mappa)", str(rg['map_selection_rule']['descrizione'])),
           ("Regola di aggregazione (distinta dalla selezione delle celle)", str(rg['aggregation_rule']['descrizione']))]
    _tabella_testo(doc, pd.DataFrame(pb, columns=["Voce", "Valore"]), widths=[6, 10], size=9)
    tp = res.get("tabella_pesature")
    if tp is not None and len(tp):
        doc.add_paragraph("Tre pesature distinte della stessa statistica tra celle: area (km2 dell'intersezione cella-zona), popolazione (abitanti ripartiti sulle celle) e celle contate "
                          "(peso 1). Rispondono a domande diverse e non si sostituiscono.").runs[0].font.size = Pt(9)
        _tabella_testo(doc, tp[[c for c in ("pesatura", "n_celle", "media", "mediana", "aggregation_rule", "nota") if c in tp.columns]].round(3).astype(str), widths=[2.5, 2, 2.5, 2.5, 4, 4], size=8)
    avv = b.get("avviso") or ind.attrs.get("periodo_base_avviso")
    if avv:
        box = doc.add_table(rows=1, cols=1); box.style = "Table Grid"; cel = box.rows[0].cells[0]; R._shade(cel, "FFF2CC")
        cel.text = "Avviso sul periodo di base: " + str(avv) + "."; cel.paragraphs[0].runs[0].font.size = Pt(9)
    doc.add_paragraph("Il periodo di base è il periodo sul quale sono calcolati i percentili (TX10p, TN10p, TX90p, TN90p, WSDI, CSDI, R95pTOT, R99pTOT, EHF, Lancet). "
                      "La durata minima dell'ondata Lancet è un parametro: 2 giorni nei rapporti 2022-2025, 3 giorni nel 2026. Cambiarla cambia i giorni e il numero di eventi di ondata Lancet.").runs[0].font.size = Pt(9)

    cn = clim_nuovi(clim, res)
    tab = R.indicator_table(cn)
    vs = [v for v in _vars(res) if v in tab.index and TIPO.get(v) != "classe"]
    doc.add_heading(f"{n}.2 Sintesi dei valori", 2)
    t1 = pd.DataFrame([{"Indice": IN.NOMI_BREVI.get(v, v), "Unità": R.ud(tab.loc[v, "unita"]),
                        f"Storico {h0}-{h1}": R.fnum(tab.loc[v, "h_mean"], 2), f"Futuro {f0}-{f1}": R.fnum(tab.loc[v, "f_mean"], 2),
                        "Differenza": f"{tab.loc[v, 'delta']:+.2f}".replace(".", ","), "Nota": "entro variabilità" if tab.loc[v, "rumore"] else ""} for v in vs])
    R._table(doc, t1, widths=[5.5, 2.2, 2.4, 2.4, 2.0, 2.4], size=8)
    doc.add_paragraph("Media d'area (pesata cos lat) delle medie tra anni di ciascuna finestra. Gli indici di classe sono nelle schede dedicate.").runs[0].font.size = Pt(9)

    doc.add_heading(f"{n}.3 Come leggere le statistiche", 2)
    doc.add_paragraph("Tra gli anni: minimo, massimo, mediana, media e deviazione standard della media d'area sugli anni della finestra (variabilità temporale). "
                      "Tra le celle: minimo, mediana, media e massimo (o quartili) dei valori che ogni cella ha come media di finestra (dispersione spaziale). "
                      "Le due statistiche rispondono a domande diverse; le statistiche per cella della mappa interattiva sono invece temporali e non pesate. "
                      "Mediana e quartili tra celle sono pesati con cos(lat); le classi non si mediano.")
    ts = pd.DataFrame([(k, ", ".join(NOMI_STAT[s] for s in v[0]) if v[0] else "classe e frequenza", v[2]) for k, v in STATISTICHE_PER_TIPO.items()],
                      columns=["Tipo di indice", "Statistiche tra celle mostrate", "Non mostrate"])
    _tabella_testo(doc, ts, widths=[3, 7, 6], size=8)
    for k, v in STATISTICHE_PER_TIPO.items():
        doc.add_paragraph(f"{k.capitalize()}: {v[1]}").runs[0].font.size = Pt(9)
    if not _ha_griglia(res):
        doc.add_paragraph("Estrazione a punti: senza griglia le statistiche tra celle e le mappe non sono prodotte.")

    k = 3
    for nome, lista in GRUPPI:
        cg = [c for c in cards if c.get("gruppo") == nome]
        if not cg:
            continue
        k += 1
        doc.add_heading(f"{n}.{k} {nome}", 2)
        if compatto:
            # report compatto: piccoli multipli degli indici continui; le schede (e la mappa a classi degli indici di classe) sono nell'appendice
            import edh_report_compatto as CP
            cont = [c for c in cg if c.get("tipo") != "classe"]
            CP.tabella_distribuzione(doc, cont)
            CP.figure_famiglia(doc, state, cont, png_dir or ".", f"nuovi{k}", nome)
            if len(cont) < len(cg):
                doc.add_paragraph("Gli indici di classe (" + ", ".join(c["label"] for c in cg if c.get("tipo") == "classe") + ") hanno la scheda con mappa a classi nell'appendice.").runs[0].font.size = Pt(9)
            continue
        for i, c in enumerate(cg, 1):
            _scheda_doc(doc, c, state, f"{n}.{k}.{i}")
    if _sezione_mensile(doc, state, f"{n}.{k + 1}", clim, res, png_dir):   # indici bioclimatici e mensili (sviluppo_indici)
        k += 1
    return n


def aggiungi_gruppi_metodo_ok():
    """Controllo: ogni indice ha un gruppo di formule in edh_report_methods (usato dai test)."""
    import edh_report_methods as M
    return all(any(v in g["exact"] for g in M.GROUPS) for v in ORDINE if v not in DERIVATE)
