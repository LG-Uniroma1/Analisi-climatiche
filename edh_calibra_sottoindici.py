# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Calibrazione dei range degli indicatori del modello multi (sotto-indici), indicatore per indicatore e solo dove e coerente.

Scopo dell'applicazione: screening del rischio climatico urbano e demaniale. Il rischio complessivo e il caldo (sotto-indici caldo diurno e caldo notturno);
precipitazioni intense, siccita, vento e incendi (FWI) sono rischi a parte (edh_rischio_sottoindici). I range preimpostati (INDICATORI_PREDEFINITI) sono segnaposto non validati:
con il futuro oltre il massimo il punteggio si satura a 1 e la variazione climatica scompare. Qui i range si ricavano dai quantili di un campione ampio di celle
terrestri, STORICO E FUTURO INSIEME (dichiarato nei metadati), ma solo per gli indicatori per cui un campione locale ha senso. La decisione per ogni indicatore
(calibrabile, parziale, non calibrabile) e in SPEC e nel documento docs/CALIBRAZIONE_SOTTOINDICI.md con le fonti.

Regole (criteri guida del proprietario, verificati e in parte corretti):
- calibrabile: conteggio, ore o giorni sopra una soglia fissa fisicamente ancorata (UTCI, WBGT, indice di calore, notti tropicali, giorni di ondata, rx1day, rx5day,
  giorni di pioggia intensa, giorni asciutti consecutivi): range = [0, q95] per i conteggi (zero giorni = nessun pericolo; il limite basso a quantile 5% darebbe punteggio 0
  a valori che esprimono gia un pericolo), [q05, q95] per le grandezze continue (rx1day, rx5day, cdd_dry).
- parziale: EHF_giorni e lancet_giorni (soglia = percentile di base della cella: il punteggio misura lo scostamento dal clima locale), h_tmr_sun_ge55 e h_tmr_sun_ge60 (soglie di progetto non ufficiali),
  wind_max (il limite alto non scende sotto la soglia fisica di burrasca, 17,2 m/s, forza 8 Beaufort: il quantile locale di un massimo orario a 10 m e molto piu basso del danno).
- non calibrabile: indici a percentile con base propria (TN90p, R95pTOT: range con significato per costruzione), SPEI a 12 mesi e FWI (scale standardizzate o a classi ufficiali, e fuori dal campione della 6b: la 6b non calcola ne la famiglia siccita ne il FWI orario, 13/12/2026), aridita UNEP (classi a limiti normativi), bilancio idrico,
  precipitazione totale (la scarsita idrica e assoluta), massimi annui con scala fisiologica (indice di calore, WBGT all'ombra), energia (solo informativa, fuori dal rischio).
- range degenere (quantili uguali), troppo stretto rispetto al segnaposto (meno di ampiezza_min_frac della sua ampiezza), campione troppo piccolo (celle o righe):
  si ripiega sul range preimpostato con avviso, senza errore.
- il campione usa solo celle di terra: maschera di run_climate (land_only=True) intersecata con lsm > 0,5 (maschera_terra, origine dichiarata in meta); avvisa se l'altitudine del campione e eterogenea (soglia_quota_m) o se le zone stanno
  fuori dall'intervallo di quota del campione.
- mai in silenzio: calibra_sottoindici() non cambia nulla; applica() restituisce una copia della configurazione (opt-in) e dichiara i range di partenza; un range
  impostato a mano dall'utente (diverso dal preimpostato) non viene sostituito.
Strumento di supporto, non una soglia validata: i range dipendono dal campione (raggio, anni, scenario, modello). Provato solo con dati sintetici.
"""
import copy

import numpy as np
import pandas as pd

import edh_risk_sun as S
import edh_rischio_sottoindici as RM

ESITI = ("calibrabile", "parziale", "no")
FONTI = {
    "utci": "https://link.springer.com/article/10.1007/s00484-011-0454-1/tables/3",          # Broede et al. 2012, classi UTCI (32, 38, 46)
    "indice_calore": "https://www.weather.gov/ama/heatindex",                                   # NWS, classi dell'indice di calore
    "wbgt": "https://obis.osha.gov/dts/osta/otm/otm_iii/otm_iii_4.html",                        # OSHA Technical Manual: valori limite ACGIH (TLV) del WBGT; NIOSH 2016 ha limiti simili
    "etccdi": "https://etccdi.pacificclimate.org/list_27_indices.shtml",
    "beaufort": "https://weather.metoffice.gov.uk/guides/coast-and-sea/beaufort-scale",
    "unep": "https://www.unccd.int/sites/default/files/2024-12/aridity_report.pdf",
    "lapse": "https://aty.sdsu.edu/explain/thermal/std_atm.html",
    "lancet": "https://data.lancetcountdown.org/data-explorer/1.1.1-heatwave-exposure",
    "effis": "https://forest-fire.emergency.copernicus.eu/about-effis/technical-background/fire-danger-forecast",   # classi di pericolo del FWI (11,2, 21,3, 38, 50, 70)
    "mckee": "https://climate.colostate.edu/pdfs/relationshipofdroughtfrequency.pdf",                              # McKee et al. 1993: classi SPI (-1, -1,5, -2)
}
QUOTA_GRADIENTE_K_KM = 6.5          # gradiente verticale standard della troposfera (ICAO/ISA)


def _s(sotto, esito, tipo, motivo, fonte=None, hi_min=None, zero=True):
    return {"sotto_indice": sotto, "esito": esito, "tipo": tipo, "motivo": motivo, "fonte": fonte, "hi_min": hi_min, "ancora_zero": bool(zero and tipo == "conteggio")}


_ORE = "ore/anno sopra una soglia fissa: "
SPEC = {
    # ------------------------------------------------------------------ caldo diurno e comfort
    "h_utci_ge32": _s("caldo_diurno", "calibrabile", "conteggio", _ORE + "UTCI >= 32 degC (caldo forte, classi di Broede et al. 2012). Il campione pooled sole e ombra copre la miscela di zona.", FONTI["utci"]),
    "h_utci_ge38": _s("caldo_diurno", "calibrabile", "conteggio", _ORE + "UTCI >= 38 degC (caldo molto forte). In climi temperati e quasi sempre zero: se il campione e degenere si ripiega sul segnaposto.", FONTI["utci"]),
    "h_wbgt_ge28": _s("caldo_diurno", "calibrabile", "conteggio", _ORE + "WBGT >= 28 degC (valore limite ACGIH per lavoro moderato continuo; il limite NIOSH per lo stesso carico e 27,8 degC).", FONTI["wbgt"]),
    "h_wbgt_ge31": _s("caldo_diurno", "calibrabile", "conteggio", _ORE + "WBGT >= 31 degC (valore limite ACGIH per lavoro leggero continuo; NIOSH 30 degC).", FONTI["wbgt"]),
    "h_heat_index_ge32": _s("caldo_diurno", "calibrabile", "conteggio", _ORE + "indice di calore >= 32 degC (inizio della classe di cautela estrema NWS, 90 F).", FONTI["indice_calore"]),
    "h_tmr_sun_ge55": _s("caldo_diurno", "parziale", "conteggio", _ORE + "Tmr al sole >= 55 degC. La grandezza e fisica ma la soglia (55 e 60 degC, decisione del proprietario dell'11/12/2026, che sostituisce 60 e 70) e una scelta di progetto senza fonte ufficiale: calibrare il range non la rende validata.", None),
    "h_tmr_sun_ge60": _s("caldo_diurno", "parziale", "conteggio", _ORE + "Tmr al sole >= 60 degC. La grandezza e fisica ma la soglia (55 e 60 degC, decisione del proprietario dell'11/12/2026) e una scelta di progetto senza fonte ufficiale: calibrare il range non la rende validata.", None),
    "heat_index_max": _s("caldo_diurno", "no", "continuo", "Massimo annuo dell'indice di calore: scala fisiologica con classi NWS (pericolo >= 103 F = 39,4 degC, pericolo estremo >= 125 F = 51,7 degC); un quantile locale ne sposterebbe il significato.", FONTI["indice_calore"]),
    "wbgt_shade_max": _s("caldo_diurno", "no", "continuo", "Massimo annuo del WBGT all'ombra: scala fisiologica con limiti NIOSH/ACGIH (da circa 23 a 33 degC secondo il carico di lavoro e l'acclimatazione); un campione locale la distorce.", FONTI["wbgt"]),
    # ------------------------------------------------------------------ caldo notturno e ondate
    "tropical_nights": _s("caldo_notturno", "calibrabile", "conteggio", "Notti con Tmin > 20 degC (ETCCDI TR): soglia fissa.", FONTI["etccdi"]),
    "heatwave_days": _s("caldo_notturno", "calibrabile", "conteggio", "Giorni in sequenze di almeno 3 giorni con Tmax > 35 degC (soglia fissa del progetto, edh_climate.THR). Zero-inflato nei climi temperati: ripiego se degenere.", None),
    "EHF_giorni": _s("caldo_notturno", "parziale", "conteggio", "Giorni in ondata secondo l'EHF: la soglia e il 95 percentile della temperatura media giornaliera della base, calcolato per cella. Il conteggio e ben definito ma nel periodo di base e quasi costante per costruzione: il range calibrato misura lo scostamento dal clima locale, non il pericolo assoluto.", FONTI["lancet"]),
    "lancet_giorni": _s("caldo_notturno", "parziale", "conteggio", "Giorni di ondata Lancet Countdown (Tmin e Tmax sopra il 95 percentile della base, per cella): stessa avvertenza dell'EHF.", FONTI["lancet"]),
    "TN90p": _s("caldo_notturno", "no", "continuo", "Percentuale di giorni sopra il 90 percentile della base: il range (10 %, 60 %) ha significato per costruzione (10 % = periodo di base); un campione locale lo renderebbe relativo al campione.", FONTI["etccdi"]),
    # ------------------------------------------------------------------ precipitazioni intense
    "rx1day": _s("precipitazioni", "calibrabile", "continuo", "Massimo annuo della precipitazione giornaliera (ETCCDI Rx1day): grandezza fisica senza soglia di base. Coda pesante: quantile 95 % del campione.", FONTI["etccdi"]),
    "rx5day": _s("precipitazioni", "calibrabile", "continuo", "Massimo annuo della precipitazione su 5 giorni consecutivi (ETCCDI Rx5day).", FONTI["etccdi"]),
    "heavy_rain_days": _s("precipitazioni", "calibrabile", "conteggio", "Giorni con precipitazione >= 20 mm (ETCCDI R20mm): soglia fissa.", FONTI["etccdi"]),
    "R95pTOT": _s("precipitazioni", "no", "continuo", "Cumulato sopra il 95 percentile dei giorni piovosi della base: il valore dipende dalla base locale; il range (0, 400 mm) resta un segnaposto.", FONTI["etccdi"]),
    # ------------------------------------------------------------------ siccita e aridita
    "cdd_dry": _s("siccita", "calibrabile", "continuo", "Massimo annuo dei giorni asciutti consecutivi (ETCCDI CDD, RR < 1 mm).", FONTI["etccdi"]),
    "prcptot_etccdi": _s("siccita", "no", "continuo", "Precipitazione annua: la scarsita idrica e un fatto assoluto (disponibilita e domanda), non relativo a un campione locale; range invertito (basso = peggio).", FONTI["etccdi"]),
    "aridity_index": _s("siccita", "no", "continuo", "Indice di aridita UNEP (P/ET0): le classi hanno limiti normativi (0,65 umido, 0,05 iperarido), gli estremi del range sono quei limiti.", FONTI["unep"]),
    "cwb": _s("siccita", "no", "continuo", "Bilancio idrico climatico (P - ET0, mm): grandezza fisica con zero come discriminante fra surplus e deficit; un campione locale lo sposterebbe.", None),
    "SPEI12_mesi_secchi": _s("siccita", "no", "conteggio", "Mesi per anno con SPEI a 12 mesi <= -1 (siccita almeno moderata, McKee et al. 1993): lo SPEI e standardizzato sul periodo di base, quindi il range ha significato per costruzione (circa 1,9 mesi attesi nel periodo di base); non e calcolato nel campione della 6b (famiglia siccita fuori da 6b) e un quantile locale ne cancellerebbe il significato.", FONTI["mckee"], zero=False),
    "SPEI12_min": _s("siccita", "no", "continuo", "Minimo annuo dello SPEI a 12 mesi: scala standardizzata con classi fisse (-1 moderata, -1,5 severa, -2 estrema, McKee et al. 1993); un campione locale la sposterebbe. Non e calcolato nel campione della 6b.", FONTI["mckee"]),
    # ------------------------------------------------------------------ vento
    "wind_max": _s("vento", "parziale", "continuo", "Massimo annuo del vento orario a 10 m: il danno dipende dalla velocita assoluta (burrasca, forza 8 Beaufort, 17,2-20,7 m/s). Il quantile 95 % locale e molto piu basso: il limite alto non scende sotto 17,2 m/s (scelta di progetto da confermare).", FONTI["beaufort"], hi_min=17.2),
    # ------------------------------------------------------------------ incendi (FWI, 13/12/2026)
    "FWI_giorni_alto": _s("incendi", "no", "conteggio", "Giorni della stagione (1 marzo - 31 ottobre) con FWI >= 21,3 (inizio della classe «alto» EFFIS/JRC): soglia fissa ufficiale, ma il FWI richiede dati orari e non e calcolato nel campione della 6b (costo e nessuna base di calibrazione); range di progetto (0-90 giorni) non validato.", FONTI["effis"], zero=False),
    "FWI_max": _s("incendi", "no", "continuo", "Massimo stagionale del FWI: scala con classi fisse EFFIS/JRC (11,2, 21,3, 38, 50, 70); gli estremi del range (11,2 e 70) sono limiti di classe, un quantile locale ne cambierebbe il significato. Non e calcolato nel campione della 6b.", FONTI["effis"]),
    # ------------------------------------------------------------------ energia (solo informativa, fuori dal rischio)
    "CDD": _s("energia_raffrescamento", "no", "conteggio", "Gradi-giorno di raffrescamento: indice energetico informativo, fuori dal rischio.", None),
    "CDD_eurostat": _s("energia_raffrescamento", "no", "conteggio", "Gradi-giorno di raffrescamento Eurostat: definizione ufficiale, informativo.", None),
    "HDD": _s("energia_riscaldamento", "no", "conteggio", "Gradi-giorno di riscaldamento: informativo, fuori dal rischio.", None),
    "HDD_eurostat": _s("energia_riscaldamento", "no", "conteggio", "Gradi-giorno di riscaldamento Eurostat: definizione ufficiale, informativo.", None),
}


def spec_completa():
    """Controllo di coerenza: ogni indicatore di INDICATORI_PREDEFINITI ha una voce in SPEC e viceversa. Ritorna l'elenco dei problemi (vuoto = coerente)."""
    noti = RM.indicatori_noti()
    prob = [f"manca in SPEC: {k}" for k in noti if k not in SPEC] + [f"in SPEC ma non nel modello: {k}" for k in SPEC if k not in noti]
    prob += [f"{k}: sotto-indice {v['sotto_indice']} diverso da {noti[k]}" for k, v in SPEC.items() if k in noti and noti[k] != v["sotto_indice"]]
    prob += [f"{k}: esito {v['esito']!r} non valido" for k, v in SPEC.items() if v["esito"] not in ESITI]
    prob += [f"{k}: calibrabile con range invertito" for k, v in SPEC.items() if k in noti and v["esito"] != "no"
             and RM.INDICATORI_PREDEFINITI[noti[k]][k][1] > RM.INDICATORI_PREDEFINITI[noti[k]][k][2]]
    return prob


def tabella_decisioni():
    """DataFrame con la decisione per ogni indicatore (indicatore, sotto-indice, esito, tipo, range preimpostato, motivo, fonte)."""
    righe = []
    for k, v in SPEC.items():
        _, lo, hi = RM.INDICATORI_PREDEFINITI[v["sotto_indice"]][k]
        righe.append({"indicatore": k, "sotto_indice": v["sotto_indice"], "esito": v["esito"], "tipo": v["tipo"], "lo_preimpostato": lo, "hi_preimpostato": hi,
                      "motivo": v["motivo"], "fonte": v["fonte"] or ""})
    return pd.DataFrame(righe)


# ---------------------------------------------------------------------------------------------------- campione
def _statica(campione, nome):
    """Variabile statica 2D (orog, lsm) del campione: campione[nome] se presente, altrimenti dalle variabili statiche di raw_h (senza caricare i dati orari). None se non c'e."""
    try:
        if campione.get(nome) is not None:
            da = campione[nome]
        else:
            raw = campione.get("raw_h")
            if raw is None:
                return None
            import edh_raw as RAW
            if RAW.e_lazy(raw):
                st = raw._statiche()
                da = None if st is None or nome not in st else st[nome]
            else:
                da = raw[nome] if nome in raw else None
        if da is None:
            return None
        return da.isel(time=0, drop=True) if "time" in da.dims else da
    except Exception:
        return None


def _quota(campione):
    """Quota (orog, m) 2D del campione, oppure None."""
    return _statica(campione, "orog")


def maschera_terra(campione):
    """Maschera delle sole celle di terra del campione: la maschera di run_climate (land_only=True) intersecata con lsm > 0,5 (stessa soglia di edh_climate.select_region)
    quando la frazione terra e disponibile; se la maschera manca ma c'e lsm, usa lsm. Ritorna (maschera o None, origine: 'mask+lsm', 'mask', 'lsm' o 'assente').
    Una cella di mare falserebbe notti tropicali e UTCI (e i quantili 5-95 %) verso il basso: per questo la maschera e applicata a ogni indicatore."""
    m = campione.get("mask")
    lsm = _statica(campione, "lsm")
    terra = None
    if lsm is not None:
        try:
            terra = lsm > 0.5
        except Exception:
            terra = None
    if m is None and terra is None:
        return None, "assente"
    if m is None:
        return terra, "lsm"
    if terra is None:
        return m, "mask"
    try:
        return (m & terra), "mask+lsm"
    except Exception:
        return m, "mask"


def _vals(ds, col, maschera):
    """Valori finiti di ds[col] (anno x cella) nelle sole celle della maschera, come array 1D."""
    da = ds[col]
    if maschera is not None and "latitude" in da.dims:
        da = da.where(maschera)
    a = np.asarray(da.values, float).ravel()
    return a[np.isfinite(a)]


def _colonne(k):
    """Colonne del campione per l'indicatore k: le due versioni (sole, ombra) per le chiavi miscelate, altrimenti la colonna stessa."""
    return list(S.BLEND_PAIRS[k]) if k in S.BLEND_PAIRS else [k]


def _sorgenti(campione, nuovi):
    return [(campione["ind_h"], campione["ind_f"])] + ([(nuovi["ind_h"], nuovi["ind_f"])] if nuovi is not None else [])


def _pool(k, sorgenti, maschera, avvisi):
    """(storico, futuro, colonne usate) dell'indicatore k. Per le chiavi miscelate unisce sole e ombra; se ne manca una usa l'altra (avviso). Ritorna None se assente."""
    cols = _colonne(k)
    h, f, usate = [], [], []
    for c in cols:
        for dh, df in sorgenti:
            if c in dh.data_vars and c in df.data_vars:
                h.append(_vals(dh, c, maschera)); f.append(_vals(df, c, maschera)); usate.append(c)
                break
    if not usate:
        return None
    if len(usate) < len(cols):
        avvisi.append(f"{k}: nel campione c'e solo {usate} (manca {[c for c in cols if c not in usate]}): il range e calibrato sulla sola versione disponibile")
    return np.concatenate(h), np.concatenate(f), usate


def descrivi_campione(campione, zone_res=None, soglia_quota_m=500.0):
    """Metadati del campione: celle (totali, terrestri), anni, finestre, quota (q05, q95, scarto) e avvisi di eterogeneita. Non cambia nulla."""
    ih = campione["ind_h"]
    maschera, origine_maschera = maschera_terra(campione)
    meta, avvisi = {"mescola_storico_futuro": True, "anni_storico": int(ih.sizes.get("year", 0)), "anni_futuro": int(campione["ind_f"].sizes.get("year", 0)),
                    "finestre": [list(map(int, w)) for w in campione["windows"]] if campione.get("windows") is not None else None}, []
    if "latitude" not in ih.dims:
        raise ValueError("Il campione deve essere un'estrazione per AREA (griglia latitude/longitude), non per punti.")
    n_tot = int(ih.sizes["latitude"] * ih.sizes["longitude"])
    meta["n_celle_totali"] = n_tot
    meta["maschera_terra"] = origine_maschera
    if maschera is not None:
        meta["n_celle"] = int(np.asarray(maschera.values if hasattr(maschera, "values") else maschera).sum())
        if meta["n_celle"] < n_tot:
            meta["celle_escluse_mare_o_fuori_area"] = n_tot - meta["n_celle"]
    else:
        meta["n_celle"] = n_tot
        avvisi.append("campione senza maschera terra: tutte le celle sono usate, mare compreso (usa run_climate con land_only=True)")
    q = _quota(campione)
    meta["quota"] = None
    if q is not None:
        z = q.where(maschera) if maschera is not None else q
        v = np.asarray(z.values, float).ravel()
        v = v[np.isfinite(v)]
        if v.size:
            q05, q95 = float(np.quantile(v, 0.05)), float(np.quantile(v, 0.95))
            meta["quota"] = {"q05_m": round(q05, 1), "q95_m": round(q95, 1), "min_m": round(float(v.min()), 1), "max_m": round(float(v.max()), 1)}
            if q95 - q05 > soglia_quota_m:
                avvisi.append(f"campione con forte eterogeneita altimetrica: quota da {q05:.0f} a {q95:.0f} m (q05-q95, oltre {soglia_quota_m:.0f} m); a {QUOTA_GRADIENTE_K_KM} K/km "
                              f"({FONTI['lapse']}) sono circa {(q95 - q05) * QUOTA_GRADIENTE_K_KM / 1000:.1f} K di differenza: i range di caldo, UTCI e WBGT possono non valere per le zone")
            qz = _quota(zone_res) if zone_res is not None else None
            if qz is not None:
                mz = zone_res.get("mask")
                zz = np.asarray((qz.where(mz) if mz is not None else qz).values, float).ravel()
                zz = zz[np.isfinite(zz)]
                if zz.size and (zz.min() < q05 - 1e-6 or zz.max() > q95 + 1e-6):
                    avvisi.append(f"le celle delle zone hanno quota {zz.min():.0f}-{zz.max():.0f} m, fuori dall'intervallo del campione ({q05:.0f}-{q95:.0f} m)")
                meta["quota_zone"] = {"min_m": round(float(zz.min()), 1), "max_m": round(float(zz.max()), 1)} if zz.size else None
    else:
        avvisi.append("quota (orog) non disponibile nel campione: eterogeneita altimetrica non controllata")
    meta["avvisi"] = avvisi
    return meta, maschera


# ---------------------------------------------------------------------------------------------------- calibrazione
def _sat(x, lo, hi):
    """(quota <= lo, quota >= hi) di un array; NaN se vuoto."""
    if x.size == 0:
        return float("nan"), float("nan")
    return float((x <= lo).mean()), float((x >= hi).mean())


def calibra_sottoindici(campione, indici_nuovi=None, zone_res=None, quantili=(0.05, 0.95), includi_parziali=True, min_righe=30, min_celle=9,
                        ampiezza_min_frac=0.10, soglia_quota_m=500.0, sottoindici=None):
    """Range calibrati per i sotto-indici del modello multi. campione: dict di run_climate su un'area ampia (ind_h, ind_f, mask, windows, raw_h facoltativo per la quota);
    indici_nuovi: {'ind_h','ind_f'} dello stesso campione (edh_indici_nuovi.indici_nuovi_da_clim) per EHF e Lancet; zone_res: res dell'analisi sulle zone (controllo della quota).
    Non modifica nulla e non applica nulla. Ritorna dict(range {indicatore: (lo, hi)} dei soli calibrati e applicabili, tabella DataFrame (una riga per indicatore del modello:
    esito, range preimpostato e calibrato, quantili, righe, celle, saturazione storico/futuro con i due range, ripiego e motivo), campione, parametri, avvisi, dichiarazione)."""
    lo_q, hi_q = quantili
    if not 0 <= lo_q < hi_q <= 1:
        raise ValueError("Servono 0 <= lo_q < hi_q <= 1")
    meta, maschera = descrivi_campione(campione, zone_res, soglia_quota_m)
    avvisi = list(meta["avvisi"])
    sorgenti = _sorgenti(campione, indici_nuovi)
    piccolo = meta["n_celle"] < min_celle
    if piccolo:
        avvisi.append(f"campione di sole {meta['n_celle']} celle terrestri (minimo {min_celle}): nessun range calibrato, restano i preimpostati; aumenta CAL_BUFFER_KM")
    righe, rng = [], {}
    for k, v in SPEC.items():
        sub = v["sotto_indice"]
        if sottoindici is not None and sub not in sottoindici:
            continue
        _, lo_p, hi_p = RM.INDICATORI_PREDEFINITI[sub][k]
        r = {"indicatore": k, "sotto_indice": sub, "esito": v["esito"], "tipo": v["tipo"], "lo_preimpostato": lo_p, "hi_preimpostato": hi_p, "lo_calibrato": None, "hi_calibrato": None,
             "applicato": False, "q_lo": None, "q_hi": None, "n_righe": 0, "n_celle": meta["n_celle"], "colonne": "", "ripiego": "", "motivo": v["motivo"], "fonte": v["fonte"] or ""}
        for sat in ("sat_storico_lo", "sat_storico_hi", "sat_futuro_lo", "sat_futuro_hi", "sat_storico_hi_preimpostato", "sat_futuro_hi_preimpostato"):
            r[sat] = None
        righe.append(r)
        if v["esito"] == "no":
            r["ripiego"] = "non calibrabile: range preimpostato"
            continue
        if v["esito"] == "parziale" and not includi_parziali:
            r["ripiego"] = "indicatore parziale non incluso (includi_parziali=False)"
            continue
        pool = _pool(k, sorgenti, maschera, avvisi)
        if pool is None:
            r["ripiego"] = "indicatore assente dal campione (per EHF e Lancet serve indici_nuovi del campione)"
            continue
        h, f, usate = pool
        x = np.concatenate([h, f])
        r["colonne"] = "+".join(usate); r["n_righe"] = int(x.size)
        r["sat_storico_hi_preimpostato"], r["sat_futuro_hi_preimpostato"] = _sat(h, lo_p, hi_p)[1], _sat(f, lo_p, hi_p)[1]
        if piccolo:
            r["ripiego"] = f"campione troppo piccolo ({meta['n_celle']} celle)"
            continue
        if x.size < min_righe:
            r["ripiego"] = f"solo {x.size} valori (minimo {min_righe})"
            avvisi.append(f"{k}: {r['ripiego']}: resta il range preimpostato")
            continue
        qlo, qhi = float(np.quantile(x, lo_q)), float(np.quantile(x, hi_q))
        r["q_lo"], r["q_hi"] = qlo, qhi
        lo = 0.0 if v["ancora_zero"] else qlo
        hi = qhi
        if v["hi_min"] is not None and hi < v["hi_min"]:
            avvisi.append(f"{k}: quantile {hi_q:g} del campione {hi:.3g} sotto la soglia fisica {v['hi_min']:g}: limite alto portato a {v['hi_min']:g}")
            hi = float(v["hi_min"])
        if hi - lo <= 1e-12:
            r["ripiego"] = f"range degenere ({lo:g}, {hi:g}): indicatore costante o quasi sempre zero nel campione"
            avvisi.append(f"{k}: {r['ripiego']}: resta il range preimpostato")
            continue
        if hi - lo < ampiezza_min_frac * abs(hi_p - lo_p):
            r["ripiego"] = f"range troppo stretto ({lo:.3g}, {hi:.3g}): meno del {100 * ampiezza_min_frac:.0f}% dell'ampiezza preimpostata ({abs(hi_p - lo_p):g})"
            avvisi.append(f"{k}: {r['ripiego']}: resta il range preimpostato (campione poco variabile)")
            continue
        r["lo_calibrato"], r["hi_calibrato"], r["applicato"] = lo, hi, True
        rng[k] = (lo, hi)
        r["sat_storico_lo"], r["sat_storico_hi"] = _sat(h, lo, hi)
        r["sat_futuro_lo"], r["sat_futuro_hi"] = _sat(f, lo, hi)
        if v["esito"] == "parziale":
            avvisi.append(f"{k}: calibrazione parziale: {v['motivo']}")
        if r["sat_futuro_hi"] > 0.5:
            avvisi.append(f"{k}: nel futuro oltre meta delle righe ({100 * r['sat_futuro_hi']:.0f}%) e al limite alto del range calibrato: punteggio saturo")
    tab = pd.DataFrame(righe)
    return {"range": rng, "tabella": tab, "campione": meta, "avvisi": avvisi,
            "parametri": {"quantili": [lo_q, hi_q], "includi_parziali": bool(includi_parziali), "min_righe": int(min_righe), "min_celle": int(min_celle),
                          "ampiezza_min_frac": float(ampiezza_min_frac), "soglia_quota_m": float(soglia_quota_m), "ancoraggio_zero_conteggi": True},
            "dichiarazione": ("Range da quantili del campione di celle terrestri, storico e futuro INSIEME (un solo insieme di righe anno x cella); le chiavi sole/ombra usano entrambe le versioni. "
                              "Conteggi: limite basso 0, limite alto quantile alto; grandezze continue: quantili basso e alto. Strumento di supporto, non soglie validate.")}


def applica(cfg, cal):
    """Copia di cfg con i range calibrati (opt-in). Un range diverso dal preimpostato (impostato a mano dall'utente) non viene sostituito.
    Ritorna (cfg_calibrata, dettaglio {'applicati': {k: (lo, hi, lo_prima, hi_prima)}, 'utente': {k: (lo, hi)}})."""
    out = copy.deepcopy(cfg)
    noti = RM.indicatori_noti()
    applicati, utente = {}, {}
    for k, (lo, hi) in cal["range"].items():
        sub = noti[k]
        if k not in out["indicatori"][sub]:
            continue
        cur = out["indicatori"][sub][k]
        _, lo_p, hi_p = RM.INDICATORI_PREDEFINITI[sub][k]
        if (cur["lo"], cur["hi"]) != (float(lo_p), float(hi_p)):
            utente[k] = (cur["lo"], cur["hi"])
            continue
        applicati[k] = (lo, hi, cur["lo"], cur["hi"])
        cur["lo"], cur["hi"] = float(lo), float(hi)
    return RM.valida_config(out), {"applicati": applicati, "utente": utente}


def con_range_preimpostati(cfg):
    """Copia di cfg con i range riportati ai preimpostati per tutti gli indicatori noti (confronto con la calibrazione)."""
    out = copy.deepcopy(cfg)
    for sub, d in out["indicatori"].items():
        for k, v in d.items():
            _, lo, hi = RM.INDICATORI_PREDEFINITI[sub][k]
            v["lo"], v["hi"] = float(lo), float(hi)
    return out


def con_range_preimpostati_selettivi(cfg, ranges):
    """Copia di cfg con il range preimpostato solo per gli indicatori di `ranges` (quelli calibrati e applicati); gli altri restano come sono."""
    noti = RM.indicatori_noti()
    out = copy.deepcopy(cfg)
    for k in ranges:
        _, lo, hi = RM.INDICATORI_PREDEFINITI[noti[k]][k]
        out["indicatori"][noti[k]][k]["lo"], out["indicatori"][noti[k]][k]["hi"] = float(lo), float(hi)
    return out


def a_dict(info):
    """Versione serializzabile (JSON) di rischio.attrs['calibrazione'] o del risultato di calibra_sottoindici: dichiarazione, campione, parametri, righe e avvisi."""
    tab = info["tabella"].copy()
    tab = tab.astype(object).where(tab.notna(), None)
    d = {"applicata": bool(info.get("applicata", False)), "dichiarazione": info.get("dichiarazione"), "campione": info.get("campione"), "parametri": info.get("parametri"),
         "indicatori": tab.to_dict("records"), "avvisi": list(info.get("avvisi") or [])}
    for k in ("applicati", "range_prima", "range_utente"):
        if info.get(k):
            d[k] = {a: list(map(float, b)) for a, b in info[k].items()}
    return d
