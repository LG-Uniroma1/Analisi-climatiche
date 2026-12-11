# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Registro unico degli indici di edh_indici_nuovi (AC-08): per ciascun indice id, versione della definizione, input e unita, frequenza minima,
calendari supportati, uso del periodo di base, finestra e metodo dei percentili, regola delle sequenze, tipo (per le regole di completezza), soglia di completezza,
margini per il calcolo a blocchi e fonti. Solo metadati: nessuna formula e nessun risultato dipendono da questo file.

Nome, descrizione e unita restano in edh_indici_nuovi (ETICHETTE, DESCRIZIONI, UNITA): il registro li richiama, non li duplica (scheda()).
test_registro_indici verifica che registro e dizionari coincidano; tabella_markdown() genera docs/REGISTRO_INDICI.md.
La versione di una definizione va incrementata quando cambia il risultato per gli stessi dati (v. note di versione in ogni voce).
"""
import edh_qualita_dati as Q

VERSIONE_REGISTRO = 1
CALENDARI = ("standard", "gregorian", "proleptic_gregorian", "noleap", "365_day", "360_day")
ETCCDI = "https://etccdi.pacificclimate.org/list_27_indices.shtml"
CLIMDEX = "https://rdrr.io/cran/climdex.pcic/src/R/climdex.r"
EHF_FONTE = "https://pmc.ncbi.nlm.nih.gov/articles/PMC4306859/"
LANCET = "https://data.lancetcountdown.org/data-explorer/1.1.1-heatwave-exposure"
FAO56 = "https://www.fao.org/4/x0490e/x0490e07.htm"
UNEP = "https://www.unccd.int/sites/default/files/2024-12/aridity_report.pdf"
OIV = "https://www.oiv.int/public/medias/400/viti-2012-1-en.pdf"
WINKLER = "https://pubs.nmsu.edu/_h/H338/"
SEQ_TAGLIO = "taglio al 31 dicembre (predefinito); attribuzione='inizio' o 'giorni' su serie continua (conta_sequenze_continue)"
NOTA_V1 = "v1: definizione del 2026-12-07; il 2026-12-08 anni senza dati danno NaN (non 0) e la finestra dei percentili non pesca fuori dalla base"

_BASE = dict(versione="1", frequenza_minima="giornaliera", calendari=CALENDARI, finestra_percentile=None, metodo_quantile=None, quantile=None,
             regola_sequenze=None, periodo_base=False, margine_batch=(0, 0), bootstrap="non applicabile", note=NOTA_V1)


def _v(id_, tipo, input_, unita_input, fonti, **kw):
    d = dict(_BASE)
    d.update(id=id_, tipo=tipo, input=tuple(input_), unita_input=unita_input, fonti=tuple(fonti), soglia_completezza=Q.SOGLIE_COMPLETEZZA[tipo])
    d.update(kw)
    return d


_P = dict(periodo_base=True, finestra_percentile=5, metodo_quantile="tipo 8 (median_unbiased), solo giorni della base", bootstrap="non implementato (Zhang et al. 2005)")
_TT = ("tx", "tn")
REGISTRO = {r["id"]: r for r in (
    _v("ID", "conteggio", ("tx",), "degC", (ETCCDI,)),
    _v("GSL", "sequenza", ("tmedia",), "degC", (ETCCDI, CLIMDEX), regola_sequenze="primo periodo di 6 giorni con Tmedia > 5 degC prima del 1 luglio / dopo il 1 luglio; solo emisfero Nord",
       note=NOTA_V1),
    _v("TXn", "estremo", ("tx",), "degC", (ETCCDI,)),
    _v("TX10p", "conteggio", ("tx",), "degC", (ETCCDI,), quantile=0.10, **_P),
    _v("TN10p", "conteggio", ("tn",), "degC", (ETCCDI,), quantile=0.10, **_P),
    _v("TX90p", "conteggio", ("tx",), "degC", (ETCCDI,), quantile=0.90, **_P),
    _v("TN90p", "conteggio", ("tn",), "degC", (ETCCDI,), quantile=0.90, **_P),
    _v("WSDI", "sequenza", ("tx",), "degC", (ETCCDI,), quantile=0.90, regola_sequenze="almeno 6 giorni consecutivi; " + SEQ_TAGLIO, margine_batch=None, **_P),
    _v("CSDI", "sequenza", ("tn",), "degC", (ETCCDI,), quantile=0.10, regola_sequenze="almeno 6 giorni consecutivi; " + SEQ_TAGLIO, margine_batch=None, **_P),
    _v("DTR", "media", _TT, "degC", (ETCCDI,)),
    _v("R10mm", "conteggio", ("rr",), "mm/giorno", (ETCCDI,)),
    _v("SDII", "media", ("rr",), "mm/giorno", (ETCCDI,)),
    _v("CWD", "sequenza", ("rr",), "mm/giorno", (ETCCDI,), regola_sequenze="massimo di giorni consecutivi con RR >= 1 mm; taglio al 31 dicembre", margine_batch=None),
    _v("R95pTOT", "somma", ("rr",), "mm/giorno", (ETCCDI,), quantile=0.95, periodo_base=True, metodo_quantile="tipo 8 sui giorni umidi (RR >= 1 mm) della base", bootstrap="non implementato"),
    _v("R99pTOT", "somma", ("rr",), "mm/giorno", (ETCCDI,), quantile=0.99, periodo_base=True, metodo_quantile="tipo 8 sui giorni umidi (RR >= 1 mm) della base", bootstrap="non implementato"),
    _v("EHF_max", "estremo", _TT, "degC", (EHF_FONTE,), periodo_base=True, quantile=0.95, metodo_quantile="tipo 8 su tutti i giorni della base (T95 della DMT)", margine_batch=(30, 2),
       note=NOTA_V1 + "; DMT = (Tmax del giorno + Tmin del giorno dopo)/2 (scelta non verificata)"),
    _v("EHF_giorni", "sequenza", _TT, "degC", (EHF_FONTE,), periodo_base=True, quantile=0.95, margine_batch=(30, 2), regola_sequenze="giorni coperti da un periodo di 3 giorni con EHF > 0",
       metodo_quantile="tipo 8 su tutti i giorni della base"),
    _v("EHF_severi", "sequenza", _TT, "degC", (EHF_FONTE,), periodo_base=True, quantile=0.95, margine_batch=(30, 2), regola_sequenze="periodi di 3 giorni con EHF >= EHF85 (85 percentile degli EHF positivi della base)",
       metodo_quantile="tipo 8"),
    _v("EHF_estremi", "sequenza", _TT, "degC", (EHF_FONTE,), periodo_base=True, quantile=0.95, margine_batch=(30, 2), regola_sequenze="periodi di 3 giorni con EHF >= 3 x EHF85", metodo_quantile="tipo 8"),
    _v("lancet_giorni", "sequenza", _TT, "degC", (LANCET,), periodo_base=True, quantile=0.95, metodo_quantile="tipo 8 su tutti i giorni della base (per_giorno_cal=False)",
       regola_sequenze="almeno 2 o 3 giorni consecutivi (2 nei rapporti 2022-2025, 3 nel 2026) con Tmin e Tmax sopra il 95 percentile; " + SEQ_TAGLIO, margine_batch=None),
    _v("lancet_eventi", "sequenza", _TT, "degC", (LANCET,), periodo_base=True, quantile=0.95, metodo_quantile="tipo 8 su tutti i giorni della base (per_giorno_cal=False)",
       regola_sequenze="numero di sequenze di almeno 2 o 3 giorni; " + SEQ_TAGLIO, margine_batch=None),
    _v("et0_hargreaves", "somma", ("tx", "tn", "latitude"), "degC", (FAO56,), note=NOTA_V1 + "; 360_day: giorno dell'anno riportato a 365 giorni (approssimazione)"),
    _v("aridity_index", "somma", ("rr", "tx", "tn", "latitude"), "mm/giorno", (UNEP, FAO56)),
    _v("cwb", "somma", ("rr", "tx", "tn", "latitude"), "mm/giorno", (FAO56,)),
    _v("GDD_winkler", "somma", _TT, "degC", (WINKLER,), regola_sequenze=None),
    _v("winkler_class", "somma", _TT, "degC", (WINKLER,)),
    _v("huglin", "somma", _TT, "degC", (OIV,), note=NOTA_V1 + "; solo emisfero Nord, NaN sopra 50 gradi"),
)}


def ids():
    return list(REGISTRO)


def voce(id_):
    if id_ not in REGISTRO:
        raise KeyError(f"indice non nel registro: {id_}")
    return dict(REGISTRO[id_])


def valida():
    """Controlli di coerenza interna: campi obbligatori, tipo noto, fonti non vuote, quantile in (0, 1), margini non negativi. Ritorna la lista dei problemi."""
    obbl = ("id", "versione", "tipo", "input", "unita_input", "frequenza_minima", "calendari", "periodo_base", "soglia_completezza", "fonti")
    p = []
    for k, r in REGISTRO.items():
        p += [f"{k}: manca {c}" for c in obbl if r.get(c) in (None, "", ())]
        if r["tipo"] not in Q.TIPI:
            p.append(f"{k}: tipo {r['tipo']}")
        if r["quantile"] is not None and not 0 < r["quantile"] < 1:
            p.append(f"{k}: quantile fuori da (0, 1)")
        if r["periodo_base"] and r["quantile"] is None:
            p.append(f"{k}: periodo_base senza quantile")
        m = r["margine_batch"]
        if m is not None and (len(m) != 2 or min(m) < 0):
            p.append(f"{k}: margine_batch non valido")
    return p


def scheda(id_):
    """Dati della scheda di un indice da una sola fonte: definizione dal registro, nome, descrizione e unita da edh_indici_nuovi."""
    import edh_indici_nuovi as N
    r = voce(id_)
    r.update(nome=N.ETICHETTE[id_], nome_breve=N.NOMI_BREVI[id_], descrizione=N.DESCRIZIONI[id_], unita_uscita=N.UNITA[id_])
    return r


def _cella(v):
    if v is None:
        return "serie continua (nessun margine fisso)"
    if isinstance(v, tuple) and len(v) == 2 and all(isinstance(x, int) for x in v):
        return f"{v[0]} prima, {v[1]} dopo"
    if isinstance(v, (tuple, list)):
        return ", ".join(str(x) for x in v)
    if isinstance(v, float):
        return f"{v:g}"
    return "" if v is None else str(v)


def tabella_markdown():
    """Documento Markdown del registro (docs/REGISTRO_INDICI.md): una riga per indice con i campi di definizione e le fonti."""
    campi = ("id", "versione", "tipo", "input", "unita_input", "frequenza_minima", "periodo_base", "quantile", "finestra_percentile", "metodo_quantile",
             "regola_sequenze", "soglia_completezza", "margine_batch", "bootstrap")
    righe = ["# Registro degli indici (edh_registro_indici)", "",
             "Generato da `edh_registro_indici.tabella_markdown()`: non modificare a mano. Nome, descrizione e unita di uscita sono in `edh_indici_nuovi` (ETICHETTE, DESCRIZIONI, UNITA).",
             f"Versione del registro: {VERSIONE_REGISTRO}. Calendari supportati da tutti gli indici: {', '.join(CALENDARI)} (nessuna conversione o interpolazione tra calendari).",
             "Soglia di completezza: frazione minima di ore presenti per il flag `ok`, per tipo di indice (edh_qualita_dati). Valori di progetto da confermare.", "",
             "| " + " | ".join(campi) + " | fonti |", "|" + "---|" * (len(campi) + 1)]
    for r in REGISTRO.values():
        righe.append("| " + " | ".join(_cella(r[c]).replace("|", "/") for c in campi) + " | " + " ; ".join(r["fonti"]) + " |")
    return "\n".join(righe) + "\n"
