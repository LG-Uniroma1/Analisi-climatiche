# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Modello di rischio a sotto-indici (modello "multi"), l'unico del notebook (il modello a pericolo unico "legacy" e stato rimosso del tutto il 10/12/2026: compute_risk_abs, run_risk e funzioni collegate non esistono piu).

Struttura (docs/SOTTOINDICI_PROPOSTA.md, risposte del proprietario dell'8/12/2026):
- 10 sotto-indici: 1 caldo diurno e comfort, 2 caldo notturno e ondate, 3 precipitazioni intense, 4 siccita e aridita, 5 vento, 6 incendi (pericolo
  meteorologico, FWI; dal 13/12/2026), 7 popolazione, 8 servizi sensibili, 9 suolo e verde, 10 energia (solo informativa).
- RISCHIO COMPLESSIVO = solo caldo: H = 0,60 x sotto-indice 1 + 0,40 x sotto-indice 2 (pesi configurabili), poi R = H x E x V con lo stesso
  metodo (geometric | product | sum) del modello legacy (edh_climate.risk_index). E e V sono calcolati come nel legacy (edh_risk_norm.ev_scores).
- I pericoli diversi dal caldo (precipitazioni intense, siccita e aridita, vento, incendi) NON entrano nel rischio complessivo: ognuno ha il proprio H_sub
  (punteggio 0-1) e il proprio R_sub = H_sub x E x V (stesso metodo), pubblicati a parte. Lo stesso vale, per confronto, per i due sotto-indici del caldo.
- Energia (CDD/HDD, anche Eurostat) e sotto-indici descrittivi 6-8 (popolazione, servizi, suolo e verde): punteggi 0-1 solo informativi, fuori dal rischio.
- Indici agroclimatici (GDD, Winkler, Huglin, GSL, ET0 ...) e freddo (ID, TX10p, TN10p, CSDI, TXn): fuori dal modello, restano informativi nei grafici e nel report.

Ogni sotto-indice di pericolo e la media pesata dei punteggi 0-1 degli indicatori presenti. Il punteggio di un indicatore e ((x - lo) / (hi - lo)) limitato a [0, 1]
(range assoluto, indipendente dalle altre zone; lo > hi e ammesso: "valore basso = peggio", per esempio precipitazione totale, indice di aridita, bilancio idrico).
Indicatori mancanti (assenti dai dati o con peso 0) sono esclusi e i pesi rinormalizzati sugli indicatori presenti (con avviso e con l'elenco nel risultato);
un valore mancante in una zona esclude l'indicatore per quella zona. Percentili e classi: TN90p e percentuale di giorni sopra il 90 percentile del periodo di base
(10 per costruzione nel periodo di base): range (10, 60), cioe 0 = come il periodo di base, 1 = 60 % dei giorni. R95pTOT e un cumulato in mm (range segnaposto).
L'indice di aridita (UNEP, P/ET0) usa il valore continuo con range invertito (0,65 = limite umido = 0; 0,05 = limite iperarido = 1): i limiti delle classi UNEP (UNCCD 2024,
https://www.unccd.int/sites/default/files/2024-12/aridity_report.pdf) sono gli estremi del range, non punteggi per classe.

I range dei nuovi indici (ETCCDI, EHF, Lancet, aridita, R95pTOT, TN90p, WBGT/heat index massimi, Tmr al sole) sono SEGNAPOSTO non validati; quelli che esistevano nel modello
a pericolo unico (HAZARD_SUN_CFG e HAZARD_CFG, rimossi il 10/12/2026) sono ripresi tali e quali. Anche i pesi sono scelte non validate (impostazione proposta dal
proprietario, 8/12/2026). Non provato con dati EDH reali.

Funzioni sensibili: funzioni_sensibili = somma dei conteggi per categoria x category_weights (predefiniti ospedale 1,5, struttura_anziani 1,5, scuola 1,0), poi
normalizzazione relativa tra le zone come nel legacy; i conteggi separati sono le colonne n_ospedale, n_scuola, n_struttura_anziani (edh_socio.sensitive_counts) e
restano nella tabella del rischio. Senza le colonne per categoria si usa funzioni_sensibili gia calcolata (con avviso: category_weights non applicati).
"""
import copy
import math
import warnings

import numpy as np
import pandas as pd
import geopandas as gpd

import edh_climate as E
import edh_scala_pericolo as SP
import edh_risk_norm as N
import edh_risk_sun as S
import edh_sentinel_analisi as SN
import edh_erba_acqua as EA

METODI = ("geometric", "product", "sum")

# chiave -> (nome, ruolo): "caldo" = nel rischio complessivo; "pericolo" = rischio per pericolo a parte; "info" = solo informativo
SOTTOINDICI = {
    "caldo_diurno": ("Caldo diurno e comfort termico", "caldo"),
    "caldo_notturno": ("Caldo notturno e ondate di calore", "caldo"),
    "precipitazioni": ("Precipitazioni intense", "pericolo"),
    "siccita": ("Siccità e aridità", "pericolo"),
    "vento": ("Vento", "pericolo"),
    "incendi": ("Pericolo di incendio (FWI)", "pericolo"),
}
INFO = {
    "energia_raffrescamento": ("Energia: fabbisogno di raffrescamento (CDD)", "info"),
    "energia_riscaldamento": ("Energia: fabbisogno di riscaldamento (HDD)", "info"),
}
DESCRITTIVI = {   # sotto-indici 6-8: punteggio descrittivo 0-1 (non cambia E e V)
    "popolazione": "Popolazione (densità e anziani)",
    "servizi": "Servizi sensibili (ospedali, scuole, strutture per anziani)",
    "suolo_verde": "Suolo e verde (impermeabilizzazione, verde, ombra)",
}
PERICOLI_A_PARTE = tuple(k for k, v in SOTTOINDICI.items() if v[1] == "pericolo")
CALDO = tuple(k for k, v in SOTTOINDICI.items() if v[1] == "caldo")
CATEGORIE = ("ospedale", "scuola", "struttura_anziani")

# sotto-indice -> {indicatore: (peso, lo, hi)}; i pesi sono relativi (rinormalizzati sugli indicatori presenti)
INDICATORI_PREDEFINITI = {
    "caldo_diurno": {   # h_utci/h_wbgt: miscela sole/ombra con ombra_pct (edh_risk_sun.BLEND_PAIRS); range del vecchio modello a pericolo unico (rimosso)
        "h_utci_ge32": (0.25, 0, 900), "h_utci_ge38": (0.15, 0, 300), "h_wbgt_ge28": (0.20, 0, 400), "h_wbgt_ge31": (0.10, 0, 100),
        "h_heat_index_ge32": (0.10, 0, 600),            # range ripreso dal vecchio HAZARD_CFG (rimosso)
        "h_tmr_sun_ge55": (0.06, 0, 900), "h_tmr_sun_ge60": (0.04, 0, 600),   # SEGNAPOSTO: ore/anno con Tmr al sole >= 55 e >= 60 degC (soglie 55/60 dall'11/12/2026; stessa quota complessiva 0,10 del vecchio solo >= 60)
        "heat_index_max": (0.05, 30, 55),               # SEGNAPOSTO: degC
        "wbgt_shade_max": (0.05, 22, 34),               # SEGNAPOSTO: degC
    },
    "caldo_notturno": {
        "tropical_nights": (0.30, 0, 60), "heatwave_days": (0.25, 0, 40),   # range del legacy
        "EHF_giorni": (0.15, 0, 60), "lancet_giorni": (0.15, 0, 60),         # SEGNAPOSTO
        "TN90p": (0.15, 10, 60),                                              # SEGNAPOSTO: 10 % = periodo di base
    },
    "precipitazioni": {
        "rx1day": (0.30, 20, 150), "rx5day": (0.20, 40, 250), "heavy_rain_days": (0.25, 0, 10),   # range ripreso dal vecchio HAZARD_CFG (rimosso)
        "R95pTOT": (0.25, 0, 400),                                                                  # SEGNAPOSTO: mm
    },
    "siccita": {
        "cdd_dry": (0.32, 10, 120),                      # range ripreso dal vecchio HAZARD_CFG (rimosso)
        "prcptot_etccdi": (0.16, 1200, 300),             # basso = peggio; range di prcptot dal vecchio HAZARD_CFG
        "aridity_index": (0.20, 0.65, 0.05),             # basso = peggio; limiti UNEP umido / iperarido
        "cwb": (0.12, 0, -800),                          # SEGNAPOSTO: basso = peggio (mm)
        # SPEI a 12 mesi (edh_siccita, scelta di progetto del 13/12/2026, non validata). mesi_secchi = mesi per anno con SPEI12 <= -1 (siccita almeno moderata,
        # McKee et al. 1993; classi SPI/SPEI): nel periodo di base ne sono attesi 12 x 0,159 = circa 1,9 per costruzione, quindi lo = 2 vale «come il periodo di base»;
        # hi = 8 (due terzi dell'anno). min = minimo annuo di SPEI12: lo = -1 (inizio siccita moderata, 0), hi = -2 (siccita estrema, 1), basso = peggio.
        # Pesi 0,12 e 0,08 (quota complessiva 0,20 del sotto-indice; i quattro pesi storici sono scalati di 0,8 e restano nelle stesse proporzioni: senza SPEI il punteggio e identico a prima). Senza SPEI (periodo di base sotto 10 anni, NaN) gli indicatori sono esclusi.
        "SPEI12_mesi_secchi": (0.12, 2, 8), "SPEI12_min": (0.08, -1, -2),
    },
    "vento": {"wind_max": (1.0, 8, 30)},                 # range ripreso dal vecchio HAZARD_CFG (rimosso)
    # Incendi (pericolo meteorologico, edh_fwi, 13/12/2026): classi EFFIS/JRC del FWI (https://forest-fire.emergency.copernicus.eu/about-effis/technical-background/fire-danger-forecast):
    # moderato 11,2-21,3, alto 21,3-38, molto alto 38-50, estremo 50-70, molto estremo > 70. Range e pesi sono scelte di progetto non validate.
    # FWI_giorni_alto = giorni della stagione (1 mar - 31 ott) con FWI >= 21,3 (inizio della classe «alto»); hi = 90 giorni (circa i 92 di giugno-agosto).
    # FWI_max = massimo stagionale: lo = 11,2 (fine della classe «basso»), hi = 70 (inizio «molto estremo»). Pesi 0,6 (persistenza) e 0,4 (estremo di un solo giorno).
    "incendi": {"FWI_giorni_alto": (0.60, 0, 90), "FWI_max": (0.40, 11.2, 70)},
    "energia_raffrescamento": {"CDD": (0.5, 0, 700), "CDD_eurostat": (0.5, 0, 700)},       # SEGNAPOSTO (CDD: range del vecchio HAZARD_CFG)
    "energia_riscaldamento": {"HDD": (0.5, 0, 3000), "HDD_eurostat": (0.5, 0, 3000)},       # SEGNAPOSTO
}
PESI_H_CALDO = {"caldo_diurno": 0.60, "caldo_notturno": 0.40}
CATEGORY_WEIGHTS = {"ospedale": 1.5, "scuola": 1.0, "struttura_anziani": 1.5}
# Sotto-indice «accessibilita e mobilita» (docs/MOBILITA.md). 1 = piu vulnerabile/esposto. Range e pesi sono SEGNAPOSTO motivati ma non validati (revisione 09/12/2026).
# gruppo "esposizione": rete stradale e sosta densa aumentano l'esposizione al calore urbano (entrano in E con peso_in_E);
# gruppo "capacita": piu offerta di trasporto pubblico, ricarica e taxi = piu capacita di adattamento, cioe minore vulnerabilita (range invertito lo > hi; entra in V con peso_in_V).
# L'impermeabilizzazione e gia in V (EV_SPEC, peso 0,35): qui ha peso 0 (solo contesto) per non contarla due volte.
MOBILITA_GRUPPI = ("esposizione", "capacita")
MOBILITA_SOLO_CONTESTO = ("impermeabilizzazione_pct",)   # gia in V del modello: da sola non basta a dare un punteggio di mobilita
MOBILITA_PREDEFINITI = {   # colonna delle zone: (peso, lo, hi, gruppo, motivazione)
    "mob_strade_km_km2": (0.70, 5.0, 25.0, "esposizione", "rete carrabile densa = traffico e calore antropico; dato OSM completo nelle citta italiane, quindi peso principale del gruppo; 5 e 25 km/km2 sono segnaposto"),
    "mob_sosta_stalli_noti_km2": (0.30, 0.0, 5000.0, "esposizione", "sosta densa = superfici scure e auto ferme al sole; usa solo i posti noti da OSM (minimo noto, spesso incompleto), quindi peso minore; 5000 stalli/km2 e un segnaposto"),
    "impermeabilizzazione_pct": (0.0, 0.0, 100.0, "esposizione", "solo contesto: l'impermeabilizzazione e gia in V (peso 0,35), qui conterebbe due volte; un peso > 0 e possibile ma dichiarato come doppio conteggio"),
    "mob_tpl_cop500_pct": (0.40, 100.0, 0.0, "capacita", "quota dell'area entro 500 m da una fermata: indicatore principale di accesso al trasporto pubblico (meno dipendenza dall'auto, piu possibilita di raggiungere luoghi freschi o servizi)"),
    "mob_tpl_cop300_pct": (0.20, 100.0, 0.0, "capacita", "come sopra con soglia pedonale di 300 m (piu severa, utile per anziani); contenuta nella 500 m, per questo pesa la meta"),
    "mob_tpl_fermate_km2": (0.15, 20.0, 0.0, "capacita", "densita di fermate: 20 fermate/km2 e un segnaposto per una buona copertura urbana; in parte correlata alla copertura"),
    "mob_ricarica_n_km2": (0.10, 5.0, 0.0, "capacita", "colonnine per km2: legame indiretto con il calore (meno motori termici), peso basso; 5/km2 e un segnaposto"),
    "mob_taxi_n_km2": (0.05, 1.0, 0.0, "capacita", "posteggi taxi: alternativa marginale all'auto privata, pochi punti per zona; 1/km2 e un segnaposto"),
    "mob_tpl_partenze_ora": (0.10, 20.0, 0.0, "capacita", "partenze orarie: frequenza reale del servizio; esiste solo con un GTFS dell'utente, altrimenti la colonna manca e il peso si ridistribuisce sugli altri"),
}
MOBILITA_PESO_E_PREDEFINITO = 0.05   # quota del gruppo esposizione in E (densita e funzioni sensibili pesano 0,5 ciascuna): circa il 4,8 % di E; scelta di progetto del 10/12/2026 (prima 0,10)
MOBILITA_PESO_V_PREDEFINITO = 0.10   # quota del gruppo capacita in V (anziani 0,35, impermeabilizzazione 0,35, verde 0,30): circa il 9 % di V
MOBILITA_MOTIVAZIONE = ("Sotto-indice «accessibilita e mobilita»: piu offerta di trasporto pubblico, ricarica e taxi = minore vulnerabilita (maggiore capacita di adattamento); rete stradale "
                        "e sosta densa = maggiore esposizione al calore urbano. Con MOBILITA_NEL_RISCHIO attivo (predefinito del notebook) entra in E con MOBILITA_PESO_E (0,05) e in V "
                        "con MOBILITA_PESO_V (0,10); L'impermeabilizzazione resta solo in V (peso 0 nel gruppo esposizione: niente doppio conteggio). "
                        "Misura l'OFFERTA, non l'uso. Range e pesi sono segnaposto motivati, non validati.")

MOTIVAZIONE = (
    "Impostazione proposta dal proprietario (8/12/2026): UTCI e WBGT pesano di piu perche misurano lo stress termico sul corpo, gli altri indicatori del caldo diurno "
    "completano; nel rischio complessivo il caldo diurno pesa 0,60 e quello notturno e delle ondate 0,40; ospedali e strutture per anziani ospitano le persone piu fragili e "
    "pesano 1,5 per punto, le scuole 1,0. Sono scelte non validate: i pesi si cambiano dalla configurazione del notebook o si ricavano dai dati (edh_pesi_ottimizzazione).")


# ---------------------------------------------------------------------------------------------------- configurazione
def config_predefinita():
    """Copia della configurazione predefinita (modificabile): pesi dei sotto-indici del caldo, indicatori (peso, lo, hi), E/V, category_weights, metodo."""
    return {
        "versione": 1,
        "pesi_H_caldo": dict(PESI_H_CALDO),
        "indicatori": {s: {k: {"peso": float(v[0]), "lo": float(v[1]), "hi": float(v[2])} for k, v in d.items()} for s, d in INDICATORI_PREDEFINITI.items()},
        "ev": copy.deepcopy(N.EV_SPEC),
        "category_weights": dict(CATEGORY_WEIGHTS),
        "metodo": "geometric",
        "norm_relativa_degenere": "esclusa",   # componenti E/V con normalizzazione relativa tra zone (funzioni sensibili) con 1 zona o valori tutti uguali: «esclusa» (dichiarata) | «neutro» (0,5 dichiarato)
        "scala_pericolo": {"oltre": SP.PERICOLO_OLTRE_SATURAZIONE, "cap": SP.PERICOLO_CAP},   # punteggi di pericolo oltre 1 sopra il range (edh_scala_pericolo); E, V e mobilita restano in [0, 1]
        "mobilita": {"attiva": False, "peso_in_E": MOBILITA_PESO_E_PREDEFINITO, "peso_in_V": MOBILITA_PESO_V_PREDEFINITO,
                     "indicatori": {k: {"peso": float(v[0]), "lo": float(v[1]), "hi": float(v[2]), "gruppo": v[3]} for k, v in MOBILITA_PREDEFINITI.items()}},
    }


def _num(x, nome, minimo=None):
    if isinstance(x, bool) or not isinstance(x, (int, float, np.integer, np.floating)) or not math.isfinite(float(x)):
        raise ValueError(f"{nome}: non e un numero ({x!r})")
    if minimo is not None and x < minimo:
        raise ValueError(f"{nome}: valore negativo ({x:g})")
    return float(x)


def valida_config(cfg):
    """Controlla pesi (finiti, non negativi), range (hi != lo), metodo e category_weights. ValueError con messaggio chiaro. Ritorna cfg."""
    for s, w in cfg["pesi_H_caldo"].items():
        if s not in CALDO:
            raise ValueError(f"pesi_H_caldo: sotto-indice sconosciuto {s!r} (validi: {list(CALDO)})")
        _num(w, f"pesi_H_caldo[{s}]", 0)
    if sum(cfg["pesi_H_caldo"].values()) <= 0:
        raise ValueError("pesi_H_caldo: almeno un peso deve essere maggiore di zero")
    for s, d in cfg["indicatori"].items():
        if s not in INDICATORI_PREDEFINITI:
            raise ValueError(f"indicatori: sotto-indice sconosciuto {s!r}")
        for k, v in d.items():
            _num(v["peso"], f"peso di {k}", 0)
            if _num(v["lo"], f"lo di {k}") == _num(v["hi"], f"hi di {k}"):
                raise ValueError(f"range di {k}: lo e hi coincidono ({v['lo']:g})")
    for k, v in cfg["ev"].items():
        _num(v["weight"], f"peso E/V di {k}", 0)
        if v["norm"] == "absolute" and _num(v["lo"], f"lo di {k}") == _num(v["hi"], f"hi di {k}"):
            raise ValueError(f"range di {k}: lo e hi coincidono")
    for g in ("E", "V"):
        if sum(v["weight"] for v in cfg["ev"].values() if v["group"] == g) <= 0:
            raise ValueError(f"pesi {g}: almeno un peso deve essere maggiore di zero")
    for c, w in cfg["category_weights"].items():
        _num(w, f"category_weights[{c}]", 0)
    if sum(cfg["category_weights"].values()) <= 0:
        raise ValueError("category_weights: almeno un peso deve essere maggiore di zero")
    if cfg["metodo"] not in METODI:
        raise ValueError(f"metodo: {METODI}")
    if cfg.get("norm_relativa_degenere", "esclusa") not in N.DEGENERE:
        raise ValueError(f"norm_relativa_degenere: {' | '.join(N.DEGENERE)}")
    sp = cfg.get("scala_pericolo")
    if sp is not None:
        SP.valida(sp.get("oltre", SP.PERICOLO_OLTRE_SATURAZIONE), sp.get("cap", SP.PERICOLO_CAP))
    sn = cfg.get("sentinel")
    if sn is not None:
        for k in ("peso_ndvi_suolo_verde", "peso_ndvi_in_V"):
            if k in sn:
                _num(sn[k], f"sentinel.{k}", 0)
    ea = cfg.get("erba")
    if ea is not None and "peso_erba_suolo_verde" in ea:
        _num(ea["peso_erba_suolo_verde"], "erba.peso_erba_suolo_verde", 0)
    m = cfg.get("mobilita")
    if m is not None:
        if not isinstance(m.get("attiva"), bool):
            raise ValueError("mobilita.attiva: True o False")
        _num(m["peso_in_E"], "mobilita.peso_in_E", 0)
        _num(m["peso_in_V"], "mobilita.peso_in_V", 0)
        for k, v in m["indicatori"].items():
            _num(v["peso"], f"peso di {k}", 0)
            if _num(v["lo"], f"lo di {k}") == _num(v["hi"], f"hi di {k}"):
                raise ValueError(f"range di {k}: lo e hi coincidono ({v['lo']:g})")
            if v["gruppo"] not in MOBILITA_GRUPPI:
                raise ValueError(f"gruppo di {k}: {MOBILITA_GRUPPI}")
    return cfg


def indicatori_noti():
    """{indicatore: sotto-indice} (i nomi sono univoci tra sotto-indici)."""
    return {k: s for s, d in INDICATORI_PREDEFINITI.items() for k in d}


def applica_override(cfg, pesi_sottoindici=None, pesi_indicatori=None, range_indicatori=None, pesi_ev=None, category_weights=None, metodo=None,
                     mobilita_attiva=None, pesi_mobilita=None, range_mobilita=None, peso_mob_E=None, peso_mob_V=None):
    """Copia di cfg con modifiche: pesi_sottoindici {sotto-indice del caldo: peso}; pesi_indicatori {indicatore: peso}; range_indicatori {indicatore: (lo, hi)};
    pesi_ev {colonna: peso} (densita_ab_km2, funzioni_sensibili, anziani_pct, impermeabilizzazione_pct, verde_pct); category_weights {categoria: peso}.
    Chiave sconosciuta -> ValueError (nessuna modifica silenziosa)."""
    c = copy.deepcopy(cfg)
    noti = indicatori_noti()
    for s, w in (pesi_sottoindici or {}).items():
        if s not in CALDO:
            raise ValueError(f"pesi_sottoindici: {s!r} non e un sotto-indice del rischio complessivo (validi: {list(CALDO)})")
        c["pesi_H_caldo"][s] = w
    for k, w in (pesi_indicatori or {}).items():
        if k not in noti:
            raise ValueError(f"pesi_indicatori: indicatore sconosciuto {k!r}")
        c["indicatori"][noti[k]][k]["peso"] = w
    for k, r in (range_indicatori or {}).items():
        if k not in noti:
            raise ValueError(f"range_indicatori: indicatore sconosciuto {k!r}")
        if len(r) != 2:
            raise ValueError(f"range_indicatori[{k}]: servono (lo, hi)")
        c["indicatori"][noti[k]][k]["lo"], c["indicatori"][noti[k]][k]["hi"] = r
    for k, w in (pesi_ev or {}).items():
        if k not in c["ev"]:
            raise ValueError(f"pesi_ev: colonna sconosciuta {k!r} (valide: {list(c['ev'])})")
        c["ev"][k]["weight"] = w
    for k, w in (category_weights or {}).items():
        c["category_weights"][k] = w
    if metodo is not None:
        c["metodo"] = metodo
    mo = c.setdefault("mobilita", copy.deepcopy(config_predefinita()["mobilita"]))
    if mobilita_attiva is not None:
        mo["attiva"] = bool(mobilita_attiva)
    for k, w in (pesi_mobilita or {}).items():
        if k not in mo["indicatori"]:
            raise ValueError(f"pesi_mobilita: indicatore sconosciuto {k!r} (validi: {list(mo['indicatori'])})")
        mo["indicatori"][k]["peso"] = w
    for k, r in (range_mobilita or {}).items():
        if k not in mo["indicatori"]:
            raise ValueError(f"range_mobilita: indicatore sconosciuto {k!r}")
        if len(r) != 2:
            raise ValueError(f"range_mobilita[{k}]: servono (lo, hi)")
        mo["indicatori"][k]["lo"], mo["indicatori"][k]["hi"] = r
    if peso_mob_E is not None:
        mo["peso_in_E"] = peso_mob_E
    if peso_mob_V is not None:
        mo["peso_in_V"] = peso_mob_V
    return valida_config(c)


def da_namespace(ns):
    """Configurazione dalle variabili del notebook (come edh_weights.from_namespace). Variabili usate (tutte facoltative, se assenti vale il predefinito):
    PESO_SI_CALDO_DIURNO, PESO_SI_CALDO_NOTTURNO, PESO_E_DENSITA, PESO_E_FUNZIONI_SENSIBILI, PESO_V_ANZIANI, PESO_V_IMPERMEABILIZZAZIONE, PESO_V_VERDE,
    PESO_CAT_OSPEDALE, PESO_CAT_SCUOLA, PESO_CAT_STRUTTURA_ANZIANI, PESI_INDICATORI (dict), RANGE_INDICATORI (dict), RISK_METHOD, RANGE_FUNZIONI_SENSIBILI (lo, hi in funzioni pesate per km2), NORM_RELATIVA_DEGENERE (solo per compatibilita: nessuna componente predefinita e piu relativa),
    e per il sotto-indice di mobilita (MOBILITA_NEL_RISCHIO, nel notebook True per default): MOBILITA_NEL_RISCHIO (bool), PESI_MOBILITA (dict), RANGE_MOBILITA (dict), MOBILITA_PESO_E, MOBILITA_PESO_V."""
    g = lambda n, d: ns[n] if n in ns else d
    pi = {"caldo_diurno": g("PESO_SI_CALDO_DIURNO", None), "caldo_notturno": g("PESO_SI_CALDO_NOTTURNO", None)}
    ev = {"densita_ab_km2": g("PESO_E_DENSITA", None), "funzioni_sensibili": g("PESO_E_FUNZIONI_SENSIBILI", None), "anziani_pct": g("PESO_V_ANZIANI", None),
          "impermeabilizzazione_pct": g("PESO_V_IMPERMEABILIZZAZIONE", None), "verde_pct": g("PESO_V_VERDE", None)}
    cat = {"ospedale": g("PESO_CAT_OSPEDALE", None), "scuola": g("PESO_CAT_SCUOLA", None), "struttura_anziani": g("PESO_CAT_STRUTTURA_ANZIANI", None)}
    drop = lambda d: {k: v for k, v in d.items() if v is not None}
    cfg = applica_override(config_predefinita(), pesi_sottoindici=drop(pi), pesi_indicatori=g("PESI_INDICATORI", None) or None,
                           range_indicatori=g("RANGE_INDICATORI", None) or None, pesi_ev=drop(ev), category_weights=drop(cat),
                           metodo=g("RISK_METHOD", None), mobilita_attiva=g("MOBILITA_NEL_RISCHIO", None), pesi_mobilita=g("PESI_MOBILITA", None) or None,
                           range_mobilita=g("RANGE_MOBILITA", None) or None, peso_mob_E=g("MOBILITA_PESO_E", None), peso_mob_V=g("MOBILITA_PESO_V", None))
    if "RANGE_FUNZIONI_SENSIBILI" in ns:   # scala assoluta delle funzioni sensibili pesate per km2: (lo, hi), predefinito edh_risk_norm.RANGE_FUNZIONI_KM2
        r = ns["RANGE_FUNZIONI_SENSIBILI"]
        if not isinstance(r, (tuple, list)) or len(r) != 2:
            raise ValueError("RANGE_FUNZIONI_SENSIBILI: servono (lo, hi)")
        cfg["ev"]["funzioni_sensibili"]["lo"], cfg["ev"]["funzioni_sensibili"]["hi"] = _num(r[0], "lo di RANGE_FUNZIONI_SENSIBILI"), _num(r[1], "hi di RANGE_FUNZIONI_SENSIBILI")
        if cfg["ev"]["funzioni_sensibili"]["hi"] <= cfg["ev"]["funzioni_sensibili"]["lo"]:
            raise ValueError("RANGE_FUNZIONI_SENSIBILI: hi deve essere maggiore di lo")
        valida_config(cfg)
    if "NORM_RELATIVA_DEGENERE" in ns:   # componenti relative tra zone con una sola zona o valori uguali (predefinito: esclusa e dichiarata)
        cfg["norm_relativa_degenere"] = ns["NORM_RELATIVA_DEGENERE"]
        valida_config(cfg)
    if "PERICOLO_OLTRE_SATURAZIONE" in ns or "PERICOLO_CAP" in ns:   # parametri avanzati della scala del pericolo (predefiniti: True e 3,0)
        cfg["scala_pericolo"] = dict(zip(("oltre", "cap"), SP.valida(g("PERICOLO_OLTRE_SATURAZIONE", SP.PERICOLO_OLTRE_SATURAZIONE), g("PERICOLO_CAP", SP.PERICOLO_CAP))))
    nomi_sat = ("NDVI_PESO_SUOLO_VERDE", "NDVI_PESO_IN_V")
    if any(n in ns for n in nomi_sat):   # osservazioni satellitari (sezione 5e): blocco presente solo se il notebook lo imposta; altrimenti valgono i predefiniti
        cfg["sentinel"] = SN.parametri_modello(g("NDVI_PESO_SUOLO_VERDE", SN.PESO_NDVI_SUOLO_VERDE), g("NDVI_PESO_IN_V", SN.PESO_NDVI_IN_V))
        valida_config(cfg)
    if "ERBA_PESO_SUOLO_VERDE" in ns:   # copertura erbacea (sezione 5f): peso nel sotto-indice descrittivo «suolo e verde»
        cfg["erba"] = EA.parametri_modello(g("ERBA_PESO_SUOLO_VERDE", EA.ERBA_PESO_SUOLO_VERDE))
        valida_config(cfg)
    return cfg


# ---------------------------------------------------------------------------------------------------- punteggi
def norma(x, lo, hi):
    """Punteggio 0-1 con range assoluto (lo > hi ammesso: basso = peggio), saturato a 0 e 1."""
    return ((pd.Series(x, dtype=float) - lo) / (hi - lo)).clip(0, 1)


def media_pesata(Z, w):
    """Media pesata per riga dei punteggi di Z (DataFrame) con pesi w (Series); i NaN sono esclusi riga per riga. NaN se nessun valore valido."""
    w = pd.Series(w, dtype=float).reindex(Z.columns).fillna(0.0)
    valid = Z.notna()
    den = (valid * w).sum(axis=1)
    return (Z.fillna(0.0) * w).sum(axis=1) / den.where(den > 0)


MOTIVO_NULLO = "sempre nullo nell'area"   # indicatore con valore 0 in tutte le zone, nello storico e nel futuro (11/12/2026): non entra in H, pesi rinormalizzati
STATO_NULLO = "escluso: " + MOTIVO_NULLO


def indicatori_sempre_nulli(tabelle, indicatori):
    """Chiavi degli indicatori con peso > 0 che valgono 0 in tutte le zone (valori disponibili) sia nello storico sia nel futuro. Un valore diverso da zero in almeno una zona o un periodo,
    anche costante, NON e nullo: le scale sono assolute e, con una sola zona, ogni indicatore e costante tra le zone. Indicatori senza valori disponibili non sono nulli (restano «senza valori»)."""
    out = set()
    for k, v in indicatori.items():
        if v["peso"] <= 0:
            continue
        ok = True
        for sc in ("storico", "futuro"):
            t = tabelle.get(sc)
            if t is None or k not in t.columns:
                ok = False
                break
            x = pd.to_numeric(t[k], errors="coerce").dropna()
            if len(x) == 0 or not (x.abs() <= 1e-12).all():
                ok = False
                break
        if ok:
            out.add(k)
    return out


def stato_indicatore(info, k):
    """Stato di un indicatore in un sotto-indice: «usato», «escluso: sempre nullo nell'area» oppure «escluso (motivo)»."""
    if k in info["usati"]:
        return "usato"
    m = info["esclusi"].get(k, "n.d.")
    return STATO_NULLO if m == MOTIVO_NULLO else f"escluso ({m})"


def punteggio_sottoindice(tab, indicatori, pericolo=False, nulli=None):
    """tab: DataFrame zone x indicatori; indicatori: {nome: {peso, lo, hi}}. Ritorna (punteggio Series, Z DataFrame, usati {nome: peso normalizzato}, esclusi {nome: motivo}).
    pericolo=True: indicatori di pericolo, punteggio oltre 1 sopra il limite alto del range (edh_scala_pericolo, tetto PERICOLO_CAP) se la scala oltre la saturazione e attiva;
    pericolo=False (mobilita): punteggio sempre in [0, 1]. nulli: chiavi degli indicatori sempre nulli nell'area (indicatori_sempre_nulli): esclusi con motivo MOTIVO_NULLO, pesi rinormalizzati."""
    Z, w, esclusi = {}, {}, {}
    for k, v in indicatori.items():
        if v["peso"] <= 0:
            esclusi[k] = "peso 0"
        elif k not in tab.columns:
            esclusi[k] = "non disponibile"
        elif tab[k].notna().sum() == 0:
            esclusi[k] = "senza valori nelle zone"
        elif nulli and k in nulli:
            esclusi[k] = MOTIVO_NULLO
        else:
            Z[k] = SP.norma_pericolo(tab[k], v["lo"], v["hi"]) if pericolo else norma(tab[k], v["lo"], v["hi"])
            w[k] = v["peso"]
    if not Z:
        return pd.Series(np.nan, index=tab.index), pd.DataFrame(index=tab.index), {}, esclusi
    Z = pd.DataFrame(Z, index=tab.index)
    tot = sum(w.values())
    return media_pesata(Z, pd.Series(w)), Z, {k: v / tot for k, v in w.items()}, esclusi


AREA_MIN_KM2 = 0.1   # sotto questa area la densita per km2 e instabile (un solo punto basta a saturare): avviso, valore invariato


def area_zone_km2(zones_or_attrs, crs=None):
    """Area delle zone in km2 (geometrie proiettate in UTM). Serie indicizzata come l'ingresso; None se non ci sono geometrie. Se esiste la colonna area_km2 la usa."""
    d = zones_or_attrs
    if "area_km2" in getattr(d, "columns", ()):
        return pd.to_numeric(d["area_km2"], errors="coerce").astype(float)
    if not hasattr(d, "geometry") or getattr(d, "_geometry_column_name", None) not in getattr(d, "columns", ()):
        return None
    g = gpd.GeoSeries(d.geometry.values, index=d.index, crs=crs or getattr(d, "crs", None))
    if g.crs is None:
        return None
    return g.to_crs(g.estimate_utm_crs()).area / 1e6


def valore_funzioni(attrs, category_weights, avvisi=None):
    """funzioni_sensibili = somma(n_categoria x peso). Ritorna (Series, dict di provenienza). Senza colonne per categoria usa funzioni_sensibili gia presente."""
    avvisi = avvisi if avvisi is not None else []
    cols = {c: f"n_{c}" for c in category_weights if f"n_{c}" in attrs.columns}
    prov = {"conteggi_per_categoria": bool(cols), "pesi_categoria": {c: float(category_weights[c]) for c in cols}}
    if not cols:
        if "funzioni_sensibili" in attrs.columns:
            avvisi.append("conteggi per categoria assenti (n_ospedale, n_scuola, n_struttura_anziani): usata funzioni_sensibili gia calcolata, category_weights non applicati")
            return attrs["funzioni_sensibili"].astype(float), prov
        return pd.Series(np.nan, index=attrs.index), prov
    mancano = [c for c in category_weights if c not in cols and category_weights[c] > 0]
    if mancano:
        avvisi.append(f"conteggi assenti per le categorie {mancano}: non contate (non vuol dire zero strutture)")
    parti = pd.DataFrame({c: attrs[c].astype(float) * float(category_weights[k]) for k, c in cols.items()}, index=attrs.index)
    if parti.isna().any().any():
        avvisi.append("conteggi mancanti in alcune zone: un dato mancante non e zero strutture; la zona e senza valore se mancano tutte le categorie, "
                      "altrimenti il totale usa le categorie disponibili")
    return parti.sum(axis=1, min_count=1), prov


# ---------------------------------------------------------------------------------------------------- contesto (parte spaziale, costosa)
def _coppie_quota(res):
    """Dizionario della correzione di quota per coppia di res (res['correzione_quota']) se APPLICATA e con gli indicatori per coppia, altrimenti None."""
    c = res.get("correzione_quota") if isinstance(res, dict) else None
    if isinstance(c, dict) and c.get("applicata") and c.get("coppie") is not None and c.get("ind_h") is not None and c.get("ind_f") is not None:
        return c
    return None


def _tabelle_clima(zones, res, indici_nuovi, noti):
    """Tabelle zone x indicatore (storico, futuro) da res e dagli indici nuovi, con una sola sovrapposizione per sorgente.
    Con la correzione di quota per coppia (res['correzione_quota'] applicata, edh_quota_serie) gli indicatori disponibili per coppia (clima e, se calcolati,
    indici nuovi: ind_h_coppie e ind_f_coppie) sono i valori per zona della media pesata per area delle coppie zona-cella con serie corrette; gli altri restano
    quelli della cella del modello (sovrapposizione zone-griglia)."""
    import edh_quota_serie as QS
    parti = {"storico": [], "futuro": []}
    need_res = list(dict.fromkeys(S.needed_indicators({k: 1 for k in noti})))
    cq = _coppie_quota(res)
    for src in (res, indici_nuovi):
        if src is None:
            continue
        have = [k for k in need_res if k in src["ind_h"].data_vars and k in src["ind_f"].data_vars]
        if not have:
            continue
        ph = pf = None
        if cq is not None:
            ph, pf = (cq["ind_h"], cq["ind_f"]) if src is res else (src.get("ind_h_coppie"), src.get("ind_f_coppie"))
        in_c = [k for k in have if ph is not None and pf is not None and k in ph.data_vars and k in pf.data_vars]
        resto = [k for k in have if k not in in_c]
        t = {sc: None for sc in parti}
        if resto:
            t = E.prepare_hazard_tables(zones, src["ind_h"], src["ind_f"], res["windows"], resto)
        if in_c:
            hw, fw = res["windows"]
            tc = {"storico": QS.tabella_zone(ph, cq["coppie"], zones["zone_id"].tolist(), hw, in_c), "futuro": QS.tabella_zone(pf, cq["coppie"], zones["zone_id"].tolist(), fw, in_c)}
            t = {sc: (tc[sc] if t[sc] is None else pd.concat([t[sc], tc[sc]], axis=1)) for sc in parti}
            t = {sc: x[have] for sc, x in t.items()}
        for sc in parti:
            parti[sc].append(t[sc])
    out = {}
    for sc, lst in parti.items():
        if not lst:
            raise ValueError("Nessuno degli indicatori del modello e presente nei dati climatici")
        out[sc] = pd.concat(lst, axis=1)
    return out


def prepara_contesto(zones, res, indici_nuovi=None, shade_col="ombra_pct", shade_default=0.0, shade_override=None):
    """Parte costosa (sovrapposizione zone-griglia): tabelle zone x indicatore con miscela sole/ombra, ombra, attributi E/V. Non dipende dai pesi.
    Se res['correzione_quota'] e applicata (edh_quota_serie, metodo esatto per coppia zona-cella) i valori per zona sono quelli delle serie corrette per quota; il
    dettaglio e in ctx['correzione_quota'].
    Ritorna un dizionario da passare a valuta(). Se manca l'indicatore al sole di una chiave sole/ombra ma c'e quello all'ombra, usa l'ombra (dichiarato in 'sostituiti')."""
    noti = indicatori_noti()
    tabs = _tabelle_clima(zones, res, indici_nuovi, noti)
    corr = None
    cq = _coppie_quota(res)
    if cq is not None:
        corr = {"gradiente_k_km": cq["gradiente_k_km"], "metodo": cq["metodo"], "ordine_qdm": cq["ordine_qdm"], "origine_quota_cella": cq["origine_quota_cella"],
                "delta_k": {str(r.zone_id): (None if not np.isfinite(r.correzione_k) else float(r.correzione_k)) for r in cq["tabella"].itertuples()},
                "indici_nuovi_per_coppia": bool(indici_nuovi is not None and indici_nuovi.get("ind_h_coppie") is not None),
                "nota": ("coppie zona-cella con DT = 0 (nessuna correzione di quota): servono solo all'albedo di zona di Sentinel-2 nella radiazione riflessa" if cq.get("solo_albedo") else
                         "correzione di quota esatta per coppia zona-cella sulle serie orarie (t2m e d2m + DT) prima di tutti gli indicatori; soglie percentili ricalcolate"),
                "solo_albedo": bool(cq.get("solo_albedo"))}
    avvisi_ctx = []
    spei = [k for k in INDICATORI_PREDEFINITI["siccita"] if k.startswith("SPEI12_")]
    if indici_nuovi is not None:   # SPEI: periodo di riferimento sotto 10 anni = NaN, indicatori esclusi con avviso (13/12/2026)
        at = getattr(indici_nuovi.get("ind_h"), "attrs", {}) or {}
        vuoti = [k for k in spei if k in tabs["storico"].columns and not (tabs["storico"][k].notna().any() or tabs["futuro"][k].notna().any())]
        if vuoti:
            avvisi_ctx.append(f"SPEI a 12 mesi ({', '.join(vuoti)}): nessun valore (periodo di riferimento di {at.get('siccita_rif_anni', 'n.d.')} anni, minimo 10): indicatori esclusi dalla siccita, "
                              f"pesi rinormalizzati" + (f"; {at['siccita_avviso']}" if at.get("siccita_avviso") else ""))
        elif at.get("siccita_avviso") and any(k in tabs["storico"].columns for k in spei):
            avvisi_ctx.append(f"SPEI: {at['siccita_avviso']}")
    fwi = [k for k in INDICATORI_PREDEFINITI["incendi"] if k in tabs["storico"].columns]
    if corr is not None and fwi:   # il FWI e calcolato sulle serie orarie della cella (edh_fwi), non sulle serie corrette per quota per coppia
        corr["indicatori_senza_correzione"] = fwi
        avvisi_ctx.append(f"incendi ({', '.join(fwi)}): con la correzione di quota il FWI non e disponibile per coppia zona-cella; si usa il valore della cella del modello, "
                          f"senza correzione di quota (stessa quota della cella: in zone molto piu alte o basse il pericolo e sovra- o sottostimato)")
    s = S._shade_fraction(zones, shade_col, shade_default, shade_override)
    tabs, _ = S.blend_tables(tabs, s, list(S.BLEND_PAIRS))
    sostituiti = {}
    for k, (sole, ombra) in S.BLEND_PAIRS.items():
        for sc, t in tabs.items():
            if k not in t.columns and ombra in t.columns:
                t[k] = t[ombra]
                sostituiti[k] = f"solo all'ombra ({ombra}): indicatore al sole non disponibile"
    attrs_z = zones.set_index("zone_id")
    return {"tabelle": tabs, "ombra": s, "attrs": attrs_z, "crs": zones.crs, "sostituiti": sostituiti, "area_km2": area_zone_km2(attrs_z, zones.crs),
            "windows": res["windows"], "indici_nuovi": indici_nuovi is not None, "correzione_quota": corr, "avvisi_contesto": avvisi_ctx}


def punteggi_mobilita(attrs, cfg, avvisi=None):
    """Sotto-indice «accessibilita e mobilita» (diagnostico). Ritorna dict: tab (SI_mobilita, SI_mobilita_esposizione, SI_mobilita_capacita; 1 = piu esposto o meno capace),
    usati/esclusi per gruppo, Z (punteggi degli indicatori usati). Un gruppo con solo l'impermeabilizzazione (gia in V) o senza dati non ha punteggio (NaN, mai 0)."""
    avvisi = avvisi if avvisi is not None else []
    mo = cfg["mobilita"]
    idx = attrs.index
    tab = pd.DataFrame(index=idx)
    usati, esclusi, Zs = {}, {}, {}
    for g in MOBILITA_GRUPPI:
        ind = {k: v for k, v in mo["indicatori"].items() if v["gruppo"] == g}
        sco, Z, us, ex = punteggio_sottoindice(attrs, ind)
        if us and all(k in MOBILITA_SOLO_CONTESTO for k in us):
            avvisi.append(f"sotto-indice mobilita ({g}): solo {sorted(us)} disponibile, senza indicatori di mobilita: punteggio non calcolato")
            ex = dict(ex, **{k: "da solo non basta" for k in us})
            sco, Z, us = pd.Series(np.nan, index=idx), pd.DataFrame(index=idx), {}
        if not us:
            avvisi.append(f"sotto-indice mobilita ({g}): nessun indicatore disponibile (estrai i dati della sezione 5d): punteggio non calcolato")
        usati[g], esclusi[g], Zs[g] = us, ex, Z
        tab[f"SI_mobilita_{g}"] = sco.reindex(idx)
    tutti = {k: mo["indicatori"][k]["peso"] for g in MOBILITA_GRUPPI for k in usati[g]}
    Zall = pd.concat([Zs[g] for g in MOBILITA_GRUPPI], axis=1) if tutti else pd.DataFrame(index=idx)
    # sintesi: media dei due gruppi con peso uguale (i pesi degli indicatori valgono dentro il gruppo); un gruppo senza punteggio e escluso, mai zero
    tab["SI_mobilita"] = tab[[f"SI_mobilita_{g}" for g in MOBILITA_GRUPPI]].mean(axis=1, skipna=True) if tutti else np.nan
    return {"tab": tab, "usati": usati, "esclusi": esclusi, "Z": Zall, "Zg": Zs}


# ---------------------------------------------------------------------------------------------------- valutazione (veloce)
def valuta(ctx, cfg=None, method=None, ridotto=False):
    """Come _valuta, con la scala del pericolo della configurazione (cfg['scala_pericolo']; predefinito: oltre la saturazione con tetto 3,0) valida durante il calcolo."""
    sp = (cfg or {}).get("scala_pericolo") or {}
    with SP.usa(sp.get("oltre", SP.PERICOLO_OLTRE_SATURAZIONE), sp.get("cap", SP.PERICOLO_CAP)):
        return _valuta(ctx, cfg, method, ridotto)


def _valuta(ctx, cfg=None, method=None, ridotto=False):
    """Calcola tutti i punteggi per la configurazione cfg (veloce, nessuna sovrapposizione spaziale). Ritorna un dict:
    'tab' (DataFrame per zona con E, V, H_*, R_*, SI_*, R_<sotto-indice>_*, Z_*), 'info' (usati/esclusi/pesi per sotto-indice), 'avvisi', 'ev_prov', 'ev_spec',
    'Zind' ({(sotto-indice, periodo): punteggi degli indicatori usati}). ridotto=True calcola solo il rischio complessivo del caldo (per Monte Carlo e ottimizzazione)."""
    cfg = valida_config(copy.deepcopy(cfg) if cfg is not None else config_predefinita())
    method = method or cfg["metodo"]
    if method not in METODI:
        raise ValueError(f"method: {METODI}")
    avvisi, info, si = list(ctx.get("avvisi_contesto") or []), {}, {}
    idx = ctx["attrs"].index
    Zi = {}
    for sub in (list(CALDO) if ridotto else list(SOTTOINDICI) + list(INFO)):
        nulli = indicatori_sempre_nulli(ctx["tabelle"], cfg["indicatori"][sub])
        for sc in ("storico", "futuro"):
            sco, Z, usati, esclusi = punteggio_sottoindice(ctx["tabelle"][sc], cfg["indicatori"][sub], pericolo=sub in SOTTOINDICI, nulli=nulli)
            si[(sub, sc)] = sco.reindex(idx)
            Zi[(sub, sc)] = Z
            if sc == "futuro":
                info[sub] = {"usati": usati, "esclusi": esclusi}
        nul = sorted(k for k, m in info[sub]["esclusi"].items() if m == MOTIVO_NULLO)
        altri = {k: m for k, m in info[sub]["esclusi"].items() if m != MOTIVO_NULLO}
        if nul:
            avvisi.append(f"sotto-indice {sub}: indicatori {MOTIVO_NULLO} (valore 0 in tutte le zone, storico e futuro), esclusi da H e pesi rinormalizzati: {', '.join(nul)}")
        if not info[sub]["usati"]:
            avvisi.append(f"sotto-indice {sub}: " + ("tutti gli indicatori disponibili sono sempre nulli nell'area (e gli altri non disponibili): H del sotto-indice n.d., non zero"
                                                    if nul else "nessun indicatore disponibile, punteggio non calcolato"))
        elif altri:
            avvisi.append(f"sotto-indice {sub}: indicatori esclusi, pesi rinormalizzati: {altri}")
    for k, m in ctx["sostituiti"].items():
        avvisi.append(f"{k}: {m}")
    if not ridotto:   # indicatori con valori oltre il limite alto del range (quota di zone con punteggio > 1)
        import edh_labels as LB
        piatto = {k: v for sub in SOTTOINDICI for k, v in cfg["indicatori"][sub].items() if v["peso"] > 0}
        avvisi += SP.avvisi_periodi(ctx["tabelle"], piatto, etichetta=LB.indicator_label)
    # H del caldo
    attive = {s: w for s, w in cfg["pesi_H_caldo"].items() if w > 0 and info[s]["usati"]}
    assenti = [s for s, w in cfg["pesi_H_caldo"].items() if w > 0 and not info[s]["usati"]]
    if assenti:
        avvisi.append(f"H del caldo: sotto-indici senza dati {assenti}, esclusi e pesi rinormalizzati")
    if not attive:
        nul_c = [k for sub in CALDO for k, m in info[sub]["esclusi"].items() if m == MOTIVO_NULLO]
        raise ValueError("Nessun sotto-indice del caldo calcolabile: controlla gli indicatori disponibili" +
                         (f" (indicatori {MOTIVO_NULLO}, esclusi da H: {', '.join(nul_c)}; H n.d., non zero)" if nul_c else ""))
    tab = pd.DataFrame(index=idx)
    for sc in ("storico", "futuro"):
        tab[f"H_{sc}"] = media_pesata(pd.DataFrame({s: si[(s, sc)] for s in attive}), pd.Series(attive))
    sn = dict(SN.parametri_modello(), **(cfg.get("sentinel") or {}))
    # E e V (come il legacy), con funzioni sensibili da conteggi per categoria
    attrs = ctx["attrs"].copy()
    if "verde_pct" not in attrs.columns and "tree_canopy_pct" in attrs.columns:   # alias retrocompatibile: verde_pct e la copertura arborea (chioma), non il verde urbano in senso lato
        attrs["verde_pct"] = attrs["tree_canopy_pct"]
    fs, prov_cat = valore_funzioni(attrs, cfg["category_weights"], avvisi)
    fs_km2 = None
    if fs.notna().any():
        area = ctx.get("area_km2")
        area = area_zone_km2(attrs, ctx.get("crs")) if area is None else area.reindex(attrs.index)
        if area is None or not area.notna().any():
            avvisi.append("funzioni sensibili: area delle zone non disponibile (geometrie senza CRS o colonna area_km2 assente): densita per km2 non calcolabile, componente esclusa da E")
        else:
            area = area.where(area > 0)
            fs_km2 = (fs / area).rename("funzioni_sensibili")
            piccole = area[area < AREA_MIN_KM2]
            if len(piccole):
                avvisi.append(f"funzioni sensibili per km2: {len(piccole)} zone con area sotto {AREA_MIN_KM2:g} km2 ({', '.join(map(str, list(piccole.index)[:5]))}): "
                              f"un solo punto basta a saturare il punteggio (valori non modificati)")
            attrs["funzioni_sensibili"] = fs_km2
    if fs_km2 is None and "funzioni_sensibili" in attrs.columns:
        attrs = attrs.drop(columns="funzioni_sensibili")   # il conteggio grezzo non e confrontabile con la scala per km2
    ev_spec = cfg["ev"]
    degenere = cfg.get("norm_relativa_degenere", "esclusa")
    if sn["peso_ndvi_in_V"] > 0 and "sat_verde_ndvi_pct" in attrs.columns and attrs["sat_verde_ndvi_pct"].notna().any():   # opt-in: verde da NDVI anche in V (predefinito 0)
        ev_spec = copy.deepcopy(ev_spec)
        ev_spec["sat_verde_ndvi_pct"] = dict(group="V", weight=float(sn["peso_ndvi_in_V"]), direction=-1, norm="absolute", lo=0.0, hi=100.0,
                                             note="verde da NDVI estivo Sentinel-2 (opt-in)")
    mob = None
    mo = cfg.get("mobilita") or {}
    if mo.get("attiva"):
        mob = punteggi_mobilita(attrs, cfg, avvisi)
        ev_spec = copy.deepcopy(ev_spec)         # parte da ev_spec (con l'eventuale verde NDVI in V), non da cfg["ev"]
        for g, gr, peso, nota in (("esposizione", "E", mo["peso_in_E"], "esposizione da rete stradale e sosta"),
                                  ("capacita", "V", mo["peso_in_V"], "bassa capacita di accesso a trasporto pubblico, ricarica e taxi")):
            col = f"SI_mobilita_{g}"
            if peso > 0 and mob["tab"][col].notna().any():
                attrs[col] = mob["tab"][col]
                ev_spec[col] = dict(group=gr, weight=float(peso), direction=1, norm="absolute", lo=0.0, hi=1.0, note=nota + " (diagnostico, opt-in)")
            elif peso > 0:
                avvisi.append(f"sotto-indice mobilita: peso in {gr} > 0 ma {col} non calcolabile: non entra in {gr}")
        if mo["peso_in_E"] > 0 and mob["usati"]["esposizione"].get("impermeabilizzazione_pct"):
            avvisi.append("sotto-indice mobilita in E: l'impermeabilizzazione e gia in V (doppio conteggio): azzerane il peso in PESI_MOBILITA se non lo vuoi")
    with warnings.catch_warnings(record=True) as wl:
        warnings.simplefilter("always")
        ev, prov = N.ev_scores(attrs, ev_spec, diagnostics=not ridotto, degenere=degenere)
    avvisi += [str(w.message) for w in wl]
    tab["E"], tab["V"], tab["E_n"], tab["V_n"] = ev["E"], ev["V"], ev["E_n"], ev["V_n"]
    for sc in ("storico", "futuro"):
        tab[f"R_{sc}"] = E.risk_index(tab[f"H_{sc}"], tab["E"], tab["V"], method)
        tab[f"classe_{sc}"] = SP.classifica(tab[f"R_{sc}"])
    tab["dR"] = tab["R_futuro"] - tab["R_storico"]
    for sub in CALDO:
        for sc in ("storico", "futuro"):
            tab[f"SI_{sub}_{sc}"] = si[(sub, sc)]
    Z = {}
    if mob is not None:
        for c in mob["tab"].columns:
            tab[c] = mob["tab"][c]
    for k, v in ev_spec.items():
        if k in attrs.columns:
            Z[k] = N.norm_component(attrs[k], v, degenere)[0].reindex(idx)
            tab[f"Z_{k}"] = Z[k]
    if ridotto:
        return {"tab": tab, "info": info, "avvisi": avvisi, "ev_prov": prov, "ev_spec": ev_spec, "cfg": cfg, "metodo": method, "attive": attive, "Zind": Zi,
                "prov_categorie": prov_cat, "attrs_ev": attrs, "ev_diag": ev.attrs.get("ev_diag"), "mobilita": mob}
    for sub in SOTTOINDICI:
        for sc in ("storico", "futuro"):
            tab[f"SI_{sub}_{sc}"] = si[(sub, sc)]
            tab[f"R_{sub}_{sc}"] = E.risk_index(si[(sub, sc)], tab["E"], tab["V"], method)
    for sub in INFO:
        for sc in ("storico", "futuro"):
            tab[f"SI_{sub}_{sc}"] = si[(sub, sc)]
    # componenti di E e V e sotto-indici descrittivi (non cambiano E e V)
    pop = [k for k in ("densita_ab_km2", "anziani_pct") if k in Z]
    tab["SI_popolazione"] = media_pesata(pd.DataFrame({k: Z[k] for k in pop}), pd.Series(1.0, index=pop)) if pop else np.nan   # pesi uguali (descrittivo)
    tab["SI_servizi"] = Z.get("funzioni_sensibili", pd.Series(np.nan, index=idx))
    if "funzioni_sensibili" in Z and tab["SI_servizi"].isna().any() and attrs["funzioni_sensibili"].notna().any():
        avvisi.append("SI_servizi non calcolabile (n.d.) per alcune zone: funzioni sensibili o area della zona mancanti; nessun valore sostitutivo")
    sv = {k: cfg["ev"][k]["weight"] for k in ("impermeabilizzazione_pct", "verde_pct") if k in Z}
    if sn["peso_ndvi_suolo_verde"] > 0 and "sat_verde_ndvi_pct" in attrs.columns and attrs["sat_verde_ndvi_pct"].notna().any():   # descrittivo: affianca copertura arborea
        Z["sat_verde_ndvi_pct"] = Z.get("sat_verde_ndvi_pct", N.norm_component(attrs["sat_verde_ndvi_pct"], dict(group="V", weight=1.0, direction=-1, norm="absolute", lo=0.0, hi=100.0))[0].reindex(idx))
        sv["sat_verde_ndvi_pct"] = float(sn["peso_ndvi_suolo_verde"])
    pe = float(dict(EA.parametri_modello(), **(cfg.get("erba") or {}))["peso_erba_suolo_verde"])
    if pe > 0 and "erba_pct" in attrs.columns and attrs["erba_pct"].notna().any():   # descrittivo: prati, con peso minore della copertura arborea (edh_erba_acqua.MOTIVAZIONE_PESO)
        Z["erba_pct"] = Z.get("erba_pct", N.norm_component(attrs["erba_pct"], dict(group="V", weight=1.0, direction=-1, norm="absolute", lo=0.0, hi=100.0))[0].reindex(idx))
        sv["erba_pct"] = pe
    if sv:
        tab["SI_suolo_verde"] = media_pesata(pd.DataFrame({k: Z[k] for k in sv}), pd.Series(sv))
    else:
        tab["SI_suolo_verde"] = np.nan
    if "ombra_frac" not in tab:
        tab["ombra_frac"] = ctx["ombra"].reindex(idx).values
    tab["funzioni_sensibili_pesate"] = fs
    if fs_km2 is not None:
        tab["funzioni_sensibili_km2"] = fs_km2.reindex(idx)
    return {"tab": tab, "info": info, "avvisi": avvisi, "ev_prov": prov, "ev_spec": ev_spec, "cfg": cfg, "metodo": method, "prov_categorie": prov_cat,
            "attive": attive, "attrs_ev": attrs, "Zind": Zi, "ev_diag": ev.attrs.get("ev_diag"), "mobilita": mob}


def _hazard_cfg_piatto(info, cfg, attive):
    """Pesi effettivi nel pericolo del caldo: {indicatore: (peso_in_H, (lo, hi))}, compatibile con edh_report_weights."""
    tw = sum(attive.values())
    out = {}
    for sub, w in attive.items():
        for k, wi in info[sub]["usati"].items():
            v = cfg["indicatori"][sub][k]
            out[k] = (round(w / tw * wi, 6), (v["lo"], v["hi"]))
    return out


def _hazard_nulli(info, cfg):
    """Indicatori del caldo esclusi perche sempre nulli nell'area: {indicatore: (peso_inserito_in_H, (lo, hi), stato)}; il peso inserito e quello configurato prima dell'esclusione."""
    tw = sum(float(w) for w in cfg["pesi_H_caldo"].values() if float(w) > 0) or 1.0
    out = {}
    for sub in CALDO:
        if sub not in info:
            continue
        ind = cfg["indicatori"][sub]
        ti = sum(float(x["peso"]) for x in ind.values() if float(x["peso"]) > 0) or 1.0
        for k, m in info[sub]["esclusi"].items():
            if m == MOTIVO_NULLO:
                out[k] = (round(float(cfg["pesi_H_caldo"].get(sub, 0.0)) / tw * float(ind[k]["peso"]) / ti, 6), (ind[k]["lo"], ind[k]["hi"]), STATO_NULLO)
    return out


def calcola_rischio_multi(zones, res, indici_nuovi=None, config=None, method=None, shade_col="ombra_pct", shade_default=0.0, shade_override=None, ctx=None):
    """Rischio del modello multi per zona (GeoDataFrame con le colonne del legacy: E, V, E_n, V_n, H_*, R_*, classe_*, dR, ombra_frac; piu SI_<sotto-indice>_<periodo>,
    R_<sotto-indice>_<periodo>, Z_<colonna>, SI_popolazione/servizi/suolo_verde e i conteggi n_<categoria>). R complessivo = solo caldo (H x E x V).
    attrs: modello, config, sottoindici (usati/esclusi), hazard_cfg/hazard_used/hazard_missing (pesi effettivi nel caldo, compatibili col legacy), ev_spec, ev_provenance,
    method, tables, avvisi, motivazione, ctx. Con ctx (da prepara_contesto) salta la sovrapposizione spaziale."""
    C = ctx or prepara_contesto(zones, res, indici_nuovi, shade_col, shade_default, shade_override)
    v = valuta(C, config, method)
    tab = v["tab"]
    attrs = C["attrs"]
    n_cat = [c for c in attrs.columns if c.startswith("n_") and c not in ("n_ufficiale", "n_OSM")]
    out = tab.join(attrs[n_cat]) if n_cat else tab
    gdf = gpd.GeoDataFrame(attrs[["geometry"]].join(out).reset_index(), geometry="geometry", crs=C["crs"])
    gdf["hazard"] = "caldo_multi"
    cfg = v["cfg"]
    hz = _hazard_cfg_piatto(v["info"], cfg, v["attive"])
    perdute = [k for s in CALDO for k, m in v["info"][s]["esclusi"].items()]
    gdf.attrs["hazard_nulli"] = _hazard_nulli(v["info"], cfg)
    gdf.attrs.update(modello="multi", config=cfg, sottoindici=v["info"], hazard_cfg=hz, hazard_used={k: round(x[0], 4) for k, x in hz.items()},
                     hazard_missing=perdute, ev_spec=v["ev_spec"], ev_provenance=v["ev_prov"], method=v["metodo"], tables=C["tabelle"], correzione_quota=C.get("correzione_quota"),
                     avvisi=v["avvisi"], motivazione=MOTIVAZIONE, pesi_H_caldo_usati=v["attive"], ctx=C, attrs_ev=v["attrs_ev"], ev_diag=v.get("ev_diag"),
                     scala_pericolo=dict(cfg.get("scala_pericolo") or {"oltre": SP.PERICOLO_OLTRE_SATURAZIONE, "cap": SP.PERICOLO_CAP}))
    if v.get("mobilita") is not None:
        mb = v["mobilita"]
        mo = cfg["mobilita"]
        gdf.attrs["mobilita"] = {"attiva": True, "usati": mb["usati"], "esclusi": mb["esclusi"], "peso_in_E": mo["peso_in_E"], "peso_in_V": mo["peso_in_V"],
                                 "motivazione": MOBILITA_MOTIVAZIONE, "indicatori": {k: dict(x) for k, x in mo["indicatori"].items()},
                                 "entra_in_E": bool(mo["peso_in_E"] > 0 and "SI_mobilita_esposizione" in v["ev_spec"]),
                                 "entra_in_V": bool(mo["peso_in_V"] > 0 and "SI_mobilita_capacita" in v["ev_spec"])}
    for w in v["avvisi"]:
        warnings.warn(w)
    return gdf


# ---------------------------------------------------------------------------------------------------- tabelle
def tabella_pesi(risk):
    """Pesi del modello multi: livello, gruppo, voce, peso configurato, peso normalizzato usato, range, stato (usato / escluso e motivo)."""
    a = risk.attrs
    cfg = a["config"]
    righe = []
    cal = a.get("calibrazione")
    for s, w in cfg["pesi_H_caldo"].items():
        usato = a["pesi_H_caldo_usati"].get(s)
        righe.append(("Rischio complessivo (caldo)", "H", SOTTOINDICI[s][0], w, (usato / sum(a["pesi_H_caldo_usati"].values())) if usato else 0.0, "", "usato" if usato else "escluso"))
    for s in list(SOTTOINDICI) + list(INFO):
        info = a["sottoindici"][s]
        grp = {"caldo": "Nel rischio complessivo", "pericolo": "Rischio per pericolo (a parte)", "info": "Solo informativo"}[(SOTTOINDICI.get(s) or INFO[s])[1]]
        for k, v in cfg["indicatori"][s].items():
            stato = stato_indicatore(info, k)
            righe.append((f"{(SOTTOINDICI.get(s) or INFO[s])[0]} [{grp}]", s, k, v["peso"], info["usati"].get(k, 0.0), f"[{v['lo']:g}, {v['hi']:g}]", stato))
    for k, v in cfg["ev"].items():
        tot = sum(x["weight"] for x in cfg["ev"].values() if x["group"] == v["group"])
        righe.append((f"Esposizione/vulnerabilità ({v['group']})", v["group"], k, v["weight"], v["weight"] / tot if tot else 0.0,
                      f"[{v['lo']:g}, {v['hi']:g}]" if v["norm"] == "absolute" else "relativa tra zone", "usato" if k in risk.columns or f"Z_{k}" in risk.columns else "escluso (assente)"))
    mb = a.get("mobilita")
    if mb:
        for g, dest in (("esposizione", f"E (peso {mb['peso_in_E']:g})"), ("capacita", f"V, capacita inversa (peso {mb['peso_in_V']:g})")):
            ind = {k: v for k, v in mb["indicatori"].items() if v["gruppo"] == g}
            for k, v in ind.items():
                stato = "usato" if k in mb["usati"][g] else f"escluso ({mb['esclusi'][g].get(k, 'n.d.')})"
                righe.append((f"Accessibilita e mobilita, {g} [diagnostico; in {dest}]", "mobilita_" + g, k, v["peso"], mb["usati"][g].get(k, 0.0), f"[{v['lo']:g}, {v['hi']:g}]", stato))
    tc = sum(cfg["category_weights"].values())
    for c, w in cfg["category_weights"].items():
        righe.append(("Funzioni sensibili: peso per punto", "E", c, w, w / tc, "", "usato" if f"n_{c}" in risk.columns else "assente (conteggio non disponibile)"))
    t = pd.DataFrame(righe, columns=["Livello", "Gruppo", "Voce", "Peso configurato", "Peso normalizzato usato", "Range", "Stato"])
    if cal is not None:   # con la calibrazione dei range (opt-in) il range preimpostato e l'origine di quello in uso sono dichiarati accanto
        pre, ori = {}, {}
        for d_ in INDICATORI_PREDEFINITI.values():
            for k, (_, plo, phi) in d_.items():
                pre[k] = f"[{plo:g}, {phi:g}]"
                ori[k] = "calibrato (campione ampio)" if cal.get("applicata") and k in (cal.get("applicati") or {}) else ("impostato a mano" if k in (cal.get("range_utente") or {}) else "preimpostato")
        ind = t["Gruppo"].isin(list(INDICATORI_PREDEFINITI))
        t["Range preimpostato"] = [pre.get(v, "") if i else "" for v, i in zip(t["Voce"], ind)]
        t["Origine range"] = [ori.get(v, "") if i else "" for v, i in zip(t["Voce"], ind)]
    return t


def tabella_sottoindice(risk, sub, periodo="futuro"):
    """Tabella per zona di un sotto-indice di pericolo: punteggio, R_sub e punteggi degli indicatori usati (da risk.attrs['tables'])."""
    a = risk.attrs
    cfg = a["config"]["indicatori"][sub]
    t = a["tables"][periodo]
    cols = {}
    for k in a["sottoindici"][sub]["usati"]:
        with SP.usa(*SP.da_attrs(risk)):
            cols[k] = SP.norma_pericolo(t[k], cfg[k]["lo"], cfg[k]["hi"]).reindex(risk["zone_id"]).values
    d = pd.DataFrame(cols, index=risk["zone_id"])
    d.insert(0, "sotto-indice (0-1; oltre 1 = oltre il range)", risk[f"SI_{sub}_{periodo}"].values)
    if f"R_{sub}_{periodo}" in risk:
        d.insert(1, "R_sub = H_sub x E x V", risk[f"R_{sub}_{periodo}"].values)
    return d.rename_axis("zone_id")


def tabella_riepilogo(risk, periodo="futuro"):
    """Una riga per zona: H dei sotto-indici (caldo e pericoli a parte), E, V, H del caldo, R complessivo e R per pericolo."""
    c = {"zone_id": risk["zone_id"].values}
    for s in SOTTOINDICI:
        c[f"H {s}"] = risk[f"SI_{s}_{periodo}"].values
    c["E"], c["V"] = risk["E"].values, risk["V"].values
    c["H caldo"], c["R caldo (complessivo)"] = risk[f"H_{periodo}"].values, risk[f"R_{periodo}"].values
    for s in PERICOLI_A_PARTE:
        c[f"R {s}"] = risk[f"R_{s}_{periodo}"].values
    if "SI_mobilita" in risk.columns:
        c["SI mobilita (diagnostico)"] = risk["SI_mobilita"].values
    return pd.DataFrame(c).set_index("zone_id")
