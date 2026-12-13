# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Nomi completi in italiano per gli indicatori annuali e le variabili orarie (mappa 7b, tabelle per cella): 'Temperatura media' al posto di 'tmean'.

I nomi e le soglie seguono edh_climate.THR (giorni estivi > 25 degC, caldi > 30, molto caldi > 35, notti tropicali Tmin > 20, gelo Tmin < 0, ondata di calore: almeno 3 giorni con Tmax > 35,
giorno piovoso >= 1 mm, pioggia intensa >= 20 mm, gradi-giorno base 18 e 24 degC) e le convenzioni del progetto per gli indici 'h_<indice>_ge<soglia>' (ore all'anno sopra soglia).
Le soglie scritte nei nomi sono quelle predefinite: se THR viene cambiato i nomi vanno aggiornati. HDD_eurostat, CDD_eurostat e prcptot_etccdi
seguono le definizioni ufficiali fisse (edh_climate.EUROSTAT_DD, ETCCDI_WET_DAY), non THR. Una chiave sconosciuta resta com'e (nessun nome inventato).
Non verificato: i nomi degli indicatori con il sole prodotti da edh_risk_sun (h_utci_sun_*, h_wbgt_sun_*, h_tmr_*) sono ricavati dallo schema dei nomi, non dall'elenco reale.
"""
import re

from edh_indici_nuovi import ETICHETTE as _ETICHETTE_NUOVI

BASE = {
    "tmean": "Temperatura media", "TXx": "Temperatura massima assoluta (massimo annuo di Tmax)", "TNx": "Temperatura minima più alta (massimo annuo di Tmin)",
    "TNn": "Temperatura minima assoluta (minimo annuo di Tmin)", "summer_days": "Giorni estivi (Tmax > 25 °C)", "hot_days": "Giorni caldi (Tmax > 30 °C)",
    "very_hot_days": "Giorni molto caldi (Tmax > 35 °C)", "tropical_nights": "Notti tropicali (Tmin > 20 °C)", "frost_days": "Giorni di gelo (Tmin < 0 °C)",
    "HDD": "Gradi-giorno di riscaldamento (base 18 °C)", "CDD": "Gradi-giorno di raffrescamento (base 24 °C)",
    "HDD_eurostat": "Gradi-giorno di riscaldamento, definizione Eurostat (18 °C − Tmedia nei giorni con Tmedia ≤ 15 °C)",
    "CDD_eurostat": "Gradi-giorno di raffrescamento, definizione Eurostat (Tmedia − 21 °C nei giorni con Tmedia ≥ 24 °C)",
    "heatwave_events": "Ondate di calore: numero di eventi (Tmax > 35 °C per almeno 3 giorni)", "heatwave_days": "Giorni in ondata di calore",
    "heatwave_maxlen": "Durata massima delle ondate di calore", "rh_mean": "Umidità relativa media", "wind_mean": "Velocità media del vento a 10 m",
    "wind_max": "Velocità massima oraria del vento a 10 m", "prcptot": "Precipitazione totale annua",
    "prcptot_etccdi": "Precipitazione annua nei giorni piovosi (almeno 1 mm, definizione ETCCDI)", "rx1day": "Precipitazione massima in 1 giorno",
    "rx5day": "Precipitazione massima in 5 giorni consecutivi", "wet_days": "Giorni piovosi (almeno 1 mm)", "heavy_rain_days": "Giorni di pioggia intensa (almeno 20 mm)",
    "cdd_dry": "Periodo secco massimo (giorni consecutivi con meno di 1 mm)", "heat_index_max": "Heat Index massimo", "wbgt_shade_max": "WBGT massimo all'ombra",
}
BASE.update(_ETICHETTE_NUOVI)   # nuovi indici giornalieri (edh_indici_nuovi, Fase C)
# variabili derivate per le mappe e il report (non sono colonne dei dataset annuali): classi calcolate sulla media di finestra, mai media di classi
CLASSI_DERIVATE = {"aridity_class": "Classe UNEP di aridità (sul rapporto P/ET0 delle medie di finestra)"}
BASE.update(CLASSI_DERIVATE)
# indici bioclimatici e mensili (sviluppo_indici): classi e regime sulla climatologia mensile della finestra
import edh_indici_clima as _CL   # noqa: E402
CLASSI_DERIVATE.update({k: v[0] for k, v in _CL.CLASSI_DERIVATE.items()})
BASE.update(CLASSI_DERIVATE)
HOURLY = {"t2m_c": "Temperatura dell'aria a 2 m (valori orari)", "rh": "Umidità relativa (valori orari)", "wind10": "Velocità del vento a 10 m (valori orari)",
          "pr_mm_h": "Precipitazione oraria"}
INDEX = {"t2m_c": "temperatura dell'aria", "heat_index": "Heat Index", "humidex": "Humidex", "wbgt": "WBGT", "utci": "UTCI", "tmr": "temperatura media radiante (Tmr)",
         "apparent_t": "temperatura apparente"}
COND = {"shade": "all'ombra", "sun": "al sole", "shade_tmr": "all'ombra (Tmr da radiazione)", "sun_tmr": "al sole (Tmr da radiazione)"}
UNITS = {"degC": "°C", "degC giorno": "°C giorno", "m s-1": "m/s", "mm h-1": "mm/h", "mm": "mm", "%": "%", "giorni/anno": "giorni/anno", "giorni": "giorni", "notti/anno": "notti/anno", "ore/anno": "ore/anno", "deg": "°",
         "degC2": "°C²", "mm/giorno": "mm/giorno", "eventi/anno": "eventi/anno"}
UNITS["mm/degC"] = "mm/°C"   # indici bioclimatici e mensili (sviluppo_indici): De Martonne e Lang
UNITS["mesi/anno"] = "mesi/anno"   # SPI, SPEI e FWI (sviluppo_fasi_bc)
_ZONA = {"zone_id": "Zona", "popolazione": "Popolazione", "densita_ab_km2": "Densità di popolazione", "anziani_pct": "Popolazione anziana",
         "funzioni_sensibili": "Funzioni sensibili", "ombra_pct": "Spazio aperto in ombra", "verde_pct": "Copertura arborea", "impermeabilizzazione_pct": "Impermeabilizzazione",
         "R_storico": "Rischio, periodo storico", "R_futuro": "Rischio, periodo futuro", "dR": "Variazione del rischio (futuro − storico)",
         "classe_storico": "Classe di rischio, periodo storico", "classe_futuro": "Classe di rischio, periodo futuro"}
_HOURS = re.compile(r"h_(.+)_ge([0-9]+(?:[.][0-9]+)?)")
_MAX = re.compile(r"(.+)_max")


MODULI_ZONA = ("edh_erba_acqua", "edh_terreno")   # indicatori per zona con ETICHETTE e UNITA propri (copertura erbacea, corpi idrici, terreno)


def _extra(key):
    """(etichetta, unita) di un indicatore per zona dei moduli in MODULI_ZONA, oppure None."""
    import importlib
    for nome in MODULI_ZONA:
        try:
            m = importlib.import_module(nome)
        except ImportError:
            continue
        if key in getattr(m, "ETICHETTE", {}):
            return m.ETICHETTE[key], getattr(m, "UNITA", {}).get(key, "")
    return None


def indicator_label(key):
    """Nome completo di un indicatore annuale; la chiave stessa se non e riconosciuta."""
    key = str(key)
    if key in BASE:
        return BASE[key]
    m = _HOURS.fullmatch(key)
    if m:
        body, thr = m.groups()
        for idx in sorted(INDEX, key=len, reverse=True):
            if body == idx or body.startswith(idx + "_"):
                rest = body[len(idx) + 1:]
                cond = COND.get(rest, rest.replace("_", " ")) if rest else ""
                return f"Ore con {INDEX[idx]}{(' ' + cond) if cond else ''} ≥ {thr.replace('.', ',')} °C"
    m = _MAX.fullmatch(key)
    if m:   # massimo annuo di un indice orario con il sole o la radiazione (utci_sun_max, wbgt_sun_max, tmr_sun_max, utci_shade_tmr_max)
        body = m.group(1)
        for idx in sorted(INDEX, key=len, reverse=True):
            if body == idx or body.startswith(idx + "_"):
                rest = body[len(idx) + 1:]
                cond = COND.get(rest, rest.replace("_", " ")) if rest else ""
                return f"Massimo annuo di {INDEX[idx]}{(' ' + cond) if cond else ''}"
    if key.startswith("utci_h_"):
        return "Ore in classe UTCI: " + key[len("utci_h_"):].replace("_", " ")
    if key.startswith("sat_"):   # osservazioni satellitari per zona (edh_sentinel_analisi.ETICHETTE)
        try:
            import edh_sentinel_analisi as _SN
            if _SN.nome_colonna(key):
                return _SN.nome_colonna(key)
        except ImportError:
            pass
    if key.startswith("mob_") or key in _ZONA:   # colonne delle zone: mobilita (edh_mobilita.ETICHETTE) e altre colonne note
        try:
            import edh_mobilita as _MB
            nome = _MB.nome_colonna(key)
            if nome:
                return nome
        except ImportError:
            pass
        if key in _ZONA:
            return _ZONA[key]
    extra = _extra(key)
    if extra:
        return extra[0]
    try:     # nuovi indici giornalieri (ETCCDI, EHF, Lancet, aridita, vite): nome breve italiano da edh_indici_nuovi
        import edh_indici_nuovi as _IN
        if key in _IN.NOMI_BREVI:
            return _IN.NOMI_BREVI[key]
    except ImportError:
        pass
    nome_mese = _CL.nome_mensile(str(key))   # indici bioclimatici e mensili (sviluppo_indici): tm_mese_07, pr_mese_01...
    if nome_mese:
        return nome_mese
    if key.startswith(("SI_", "R_", "Z_")):
        return nome_colonna_rischio(key)
    return key


_SOTTO = {"caldo_diurno": "caldo diurno e comfort termico", "caldo_notturno": "caldo notturno e ondate di calore", "precipitazioni": "precipitazioni intense",
          "siccita": "siccità e aridità", "vento": "vento", "incendi": "pericolo di incendio (FWI)", "energia_raffrescamento": "fabbisogno di raffrescamento", "energia_riscaldamento": "fabbisogno di riscaldamento",
          "popolazione": "popolazione", "servizi": "servizi sensibili", "suolo_verde": "suolo e verde", "multi": "multi-pericolo"}
_RISCHIO_COL = {"H_storico": "Pericolo H, storico", "H_futuro": "Pericolo H, futuro", "E": "Esposizione E", "V": "Vulnerabilità V", "E_n": "Componenti di E con dato",
                "V_n": "Componenti di V con dato", "R_storico": "Rischio, storico", "R_futuro": "Rischio, futuro", "R_p5": "Rischio, 5° percentile della sensibilità",
                "R_p95": "Rischio, 95° percentile della sensibilità", "n_ospedale": "Ospedali (n)", "n_scuola": "Scuole (n)", "n_struttura_anziani": "Strutture per anziani (n)",
                "ombra_frac": "Spazio aperto in ombra (frazione)", "caldo_multi": "Caldo, multi-pericolo", "funzioni_sensibili_pesate": "Funzioni sensibili (pesate)",
                "hazard": "Pericolo", "ospedale": "Ospedali", "scuola": "Scuole", "struttura_anziani": "Strutture per anziani"}


def nome_colonna_rischio(key):
    """Nome italiano di una colonna della tabella del rischio per zona (SI_*, R_*, Z_*, H, E, V, conteggi) o di una voce dei pesi; la chiave se non riconosciuta.
    Le colonne SI_/R_ con suffisso _storico o _futuro diventano «Sotto-indice caldo diurno e comfort termico, storico»."""
    k = str(key)
    if k in _RISCHIO_COL:
        return _RISCHIO_COL[k]
    if k in _SOTTO:
        return _SOTTO[k][0].upper() + _SOTTO[k][1:]
    for pre, lab in (("SI_", "Sotto-indice "), ("R_", "Rischio ")):
        if k.startswith(pre):
            body, per = k[len(pre):], ""
            for suf, txt in (("_storico", ", storico"), ("_futuro", ", futuro")):
                if body.endswith(suf):
                    body, per = body[:-len(suf)], txt
            if body in _SOTTO:
                return lab + _SOTTO[body] + per
    if k.startswith("Z_") and k[2:] in _ZONA:
        return "Punteggio: " + _ZONA[k[2:]][0].lower() + _ZONA[k[2:]][1:]
    if k in _ZONA:
        return _ZONA[k]
    if k.startswith("indicatori ") and k[11:] in _SOTTO:
        return "Indicatori: " + _SOTTO[k[11:]]
    if k.startswith("componenti "):
        return "Componenti di " + k[11:]
    if k.startswith("categorie "):
        return "Categorie di funzioni sensibili"
    return k


def indicator_tech(key):
    """Identificativo tecnico (p.es. 'h_utci_shade_ge32') da usare SOLO come nota secondaria nelle schede di metodo e nel foglio dei codici."""
    return str(key)


def indicator_label_unit(key, unit=""):
    """Nome italiano con l'unita tra parentesi quadre: 'Giorni caldi (Tmax > 30 °C) [giorni/anno]'."""
    if not unit and str(key).startswith("sat_"):
        try:
            import edh_sentinel_analisi as _SN
            unit = _SN.unita_colonna(str(key))
        except ImportError:
            pass
    if not unit and str(key).startswith("mob_"):
        try:
            import edh_mobilita as _MB
            unit = _MB.unita_colonna(str(key))
        except ImportError:
            pass
    if not unit and _extra(str(key)):
        unit = _extra(str(key))[1]
    u = unit_label(unit) if unit else ""
    return indicator_label(key) + (f" [{u}]" if u else "")


def var_label(key):
    """Nome completo di una variabile della mappa (indicatore annuale o variabile oraria)."""
    return HOURLY.get(str(key)) or indicator_label(key)


def unit_label(unit):
    """Unita leggibile ('°C' al posto di 'degC'); le unita sconosciute restano com'e."""
    return UNITS.get(unit, unit)
