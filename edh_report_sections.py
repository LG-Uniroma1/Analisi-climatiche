# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Struttura del report: ordine dai dati di base agli indici composti e infine al rischio, assunzioni dichiarate per ogni sezione,
inventario dei grafici e appendici (copertura, formule, riferimenti, limiti, output grafici e dati). Testi fissi, nessun modello linguistico.
Le assunzioni descrivono come lavorano i moduli del repository (edh_climate, edh_cmcc, edh_export, edh_radiation, edh_risk_*); non sono validate con dati Earth Data Hub reali.
La provenienza di ombra_pct (edh_shadow) e delle funzioni sensibili (edh_facilities, edh_open_data, edh_sensibili) e letta dagli attrs delle zone (provenance): senza metadati il report lo dichiara.
Le strutture da Overture Maps (chiavi 'overture*' di funzioni_sensibili_stato) arrivano a edh_socio come 'ufficiali': il report le separa, perche Overture non e un elenco ufficiale.
"""
import re
from pathlib import Path
import pandas as pd
from docx.shared import Pt
import edh_report_methods as M
import edh_bibliografia as B
import edh_scala_pericolo as SP
import edh_report_limiti as LIM

COMPOSITE = ("heat_index", "h_heat_index", "humidex", "twb", "apparent_t", "wbgt", "h_wbgt", "utci", "h_utci", "utci_h_", "tmr", "h_tmr")
BASE_FIGS = ("radar_T_", "Anomalia_T_", "rosa_venti_", "precipitazioni_medie_", "intensita_precipitazioni_")
IND_FIGS = ("soglie_temperatura_",)
COMP_FIGS = ("heat_index_", "humidex_", "temperatura_apparente")
M.DATA.update({"heat_index_serie_annuali.csv": "Giorni all'anno per classe di Heat Index (CSV italiano, separatore ;)", "humidex_serie_annuali.csv": "Giorni all'anno per classe di Humidex (CSV italiano, separatore ;)",
               "differenze_soglie_temperatura.csv": "Differenze storico-futuro dei giorni di gelo, caldi (> 25 °C) e notti tropicali"})
MESI_IT = {1: "gennaio", 2: "febbraio", 3: "marzo", 4: "aprile", 5: "maggio", 6: "giugno", 7: "luglio", 8: "agosto", 9: "settembre", 10: "ottobre", 11: "novembre", 12: "dicembre"}
SHADE_LIMITS = ["Terreno piano (nessun modello del terreno), edifici come blocchi con tetto piatto, nessuna vegetazione: alberi e rilievi non sono considerati.",
                "Ombra calcolata su spazio aperto, non su facciate e tetti; posizioni del sole rappresentative (giorno 15 dei mesi indicati), non una serie oraria per anno.",
                "Le altezze degli edifici sono stime con errori anche di piani interi; ombra_pct_lo e ombra_pct_hi (altezze −20% e +20%) mostrano la sensibilità alle altezze, non un intervallo di confidenza.",
                "ombra_pct non è stata verificata con misure indipendenti; il valore dipende dalla risoluzione della griglia e dal margine di edifici considerato.",
                "Senza edifici nell'area ombra_pct vale 0: assenza di dati, non un'ombra misurata."]
SENS_LIMITS = ["Gli elenchi ufficiali possono coprire solo una parte delle strutture; OpenStreetMap è incompleto: un conteggio zero non prova l'assenza di strutture.",
               "Se le coordinate derivano dalla geocodifica degli indirizzi, la posizione è approssimata e può essere sbagliata.",
               "Il conteggio non distingue la dimensione o la capienza delle strutture; nel rischio è normalizzato tra le zone (min-max)."]
SENS_OV_LIMITS = ["Overture Maps Places non è un elenco ufficiale: aggrega fonti di più fornitori con licenze diverse; la categoria è dedotta dalla tassonomia e può includere luoghi non pertinenti o non più attivi.",
                  "Le scuole classificate genericamente (school) sono tenute solo se il nome contiene una parola da scuola: possono mancare scuole con nome atipico e restare luoghi con nome ambiguo.",
                  "Le strutture per anziani provengono solo da Overture (e OpenStreetMap, se attivo): nessun elenco ufficiale è stato usato per confrontarle."]
SENS_MIN_LIMIT = "Gli ospedali provengono dall'elenco del Ministero della Salute (strutture di ricovero), con Overture usato solo per correggere la posizione: ambulatori, studi medici e pronto soccorso senza ricovero non sono inclusi."
# (grafico, prefisso, estensioni, origine, sezione, tipo)
INVENTORY = [
    ("Mappa futuro - storico per cella", "delta_", (".png",), "edh_export.export_images", "Schede per variabile", "cards"),
    ("Andamento annuo storico e futuro", "serie_", (".png",), "edh_export.export_images", "Schede per variabile", "cards"),
    ("Ciclo mensile delle variabili orarie", "ciclo_mensile_", (".png",), "edh_report_vars (generato nel report)", "Dati di base", "report"),
    ("Radar Tmin-Tmax", "radar_T_", (".png", ".svg"), "edh_cmcc.plot_radar", "Dati di base", "cmcc"),
    ("Warming stripes (anomalia termica)", "Anomalia_T_", (".png", ".svg"), "edh_cmcc.plot_stripes", "Dati di base", "cmcc"),
    ("Rosa dei venti", "rosa_venti_", (".png", ".svg"), "edh_cmcc.plot_wind_rose", "Dati di base", "cmcc"),
    ("Precipitazioni mensili", "precipitazioni_medie_", (".png", ".svg"), "edh_cmcc.plot_precip_monthly", "Dati di base", "cmcc"),
    ("Istogramma di intensità di precipitazione", "intensita_precipitazioni_", (".png", ".svg"), "edh_cmcc.plot_intensity", "Dati di base", "cmcc"),
    ("Soglie mensili di temperatura", "soglie_temperatura_", (".png", ".svg"), "edh_cmcc.plot_thresholds", "Indicatori", "cmcc"),
    ("Heat Index: massimi annui e trend", "heat_index_massimi", (".png", ".svg"), "edh_cmcc.plot_annual_max", "Indici composti", "cmcc"),
    ("Heat Index: giorni per classe", "heat_index_giorni", (".png", ".svg"), "edh_cmcc.plot_class_bars", "Indici composti", "cmcc"),
    ("Humidex: massimi annui e trend", "humidex_massimi", (".png", ".svg"), "edh_cmcc.plot_annual_max", "Indici composti", "cmcc"),
    ("Humidex: giorni per classe", "humidex_giorni", (".png", ".svg"), "edh_cmcc.plot_class_bars", "Indici composti", "cmcc"),
    ("Temperatura apparente: massimi e trend", "temperatura_apparente", (".png", ".svg"), "edh_cmcc.plot_apparent", "Indici composti", "cmcc"),
    ("Mappa del rischio storico", "rischio_R_storico", (".png",), "edh_export.export_images", "Rischio", "risk"),
    ("Mappa del rischio futuro", "rischio_R_futuro", (".png",), "edh_export.export_images", "Rischio", "risk"),
    ("Variazione del rischio", "rischio_dR", (".png",), "edh_export.export_images", "Rischio", "risk"),
    ("Classifica del rischio", "classifica_rischio", (".png",), "edh_export.export_images", "Rischio", "risk"),
    ("Mappe interattive delta", "delta_", (".html",), "edh_export.export_images", "File collegato", "linked"),
    ("Mappa interattiva del rischio", "rischio_futuro", (".html",), "edh_export.export_images", "File collegato", "linked"),
    ("Mappa con selettore per cella", "mappa_statistiche_per_cella", (".html",), "edh_gridmap.save_stat_map", "File collegato", "linked"),
]


def is_composite(v):
    return str(v).startswith(COMPOSITE)


# ---------------------------------------------------------------- provenienza di ombra_pct e funzioni sensibili
def provenance(zones):
    """Provenienza dei dati opzionali di rischio, letta dalle zone: ombra_pct (zones.attrs['ombreggiamento'] da edh_shadow.attach_to_zones),
    funzioni sensibili (attrs 'sensitive_report' da enrich_zones_socio e, se registrato, 'funzioni_sensibili_stato'). None se zones manca."""
    if zones is None:
        return None
    at = getattr(zones, "attrs", None) or {}
    sh = at.get("ombreggiamento")
    has = "ombra_pct" in zones.columns
    stato = ("edifici" if isinstance(sh, dict) and sh else "utente") if has else "assente"
    rng = None
    if stato == "edifici" and {"ombra_pct_lo", "ombra_pct_hi"} <= set(zones.columns):
        lo, hi = pd.to_numeric(zones["ombra_pct_lo"], errors="coerce"), pd.to_numeric(zones["ombra_pct_hi"], errors="coerce")
        if lo.notna().any() and hi.notna().any():
            rng = (float(lo.min()), float(hi.max()))
    imp = at.get("impermeabilizzazione_stato")
    return {"ombra": {"stato": stato, "info": dict(sh) if stato == "edifici" else {}, "range": rng},
            "imperm": dict(imp) if isinstance(imp, dict) and imp.get("stato") else None,
            "verde": dict(at["copertura_arborea_stato"]) if isinstance(at.get("copertura_arborea_stato"), dict) and at["copertura_arborea_stato"].get("stato") else None,
            "margine_km": float(at["margine_ricerca_km"]) if isinstance(at.get("margine_ricerca_km"), (int, float)) and not isinstance(at.get("margine_ricerca_km"), bool) else None,
            "sezioni": at["sezioni_istat"] if isinstance(at.get("sezioni_istat"), dict) and at["sezioni_istat"].get("fittizie") else None,
            "pun": dict(at["mobilita_pun"]) if isinstance(at.get("mobilita_pun"), dict) and at["mobilita_pun"].get("testo") else None,
            "sens": {"presente": "funzioni_sensibili" in zones.columns, "report": at.get("sensitive_report"), "stato": at.get("funzioni_sensibili_stato"),
                     "osm_tessere": at.get("osm_tessere") if isinstance(at.get("osm_tessere"), dict) else None}}


def _nc(lic):
    return bool(re.search(r"(?<![A-Za-z])NC(?![A-Za-z])|non commercial", str(lic or ""), re.I))


def shade_lines(prov):
    o = prov["ombra"]
    if o["stato"] == "assente":
        return ["Ombreggiamento: nessuna colonna ombra_pct nelle zone; il rischio usa il valore predefinito (shade_default, 0% di ombra salvo diversa impostazione): gli indicatori combinati sole/ombra coincidono con quelli al sole."]
    if o["stato"] == "utente":
        return ["Ombreggiamento: ombra_pct è presente nelle zone ma senza metadati di origine (valori forniti dall'utente o origine non registrata): metodo e fonte non sono dichiarabili in questo report."]
    i = o["info"]
    mesi = ", ".join(MESI_IT.get(m, str(m)) for m in i.get("mesi", [])) or "n.d."
    ore = i.get("ore_solari") or []
    ore_txt = f"{min(ore):g}-{max(ore):g}" if ore else "n.d."
    out = [f"Ombreggiamento: ombra_pct è calcolata dagli edifici (edh_shadow) come quota media di spazio aperto in ombra, al giorno {i.get('giorno', 15)} di {mesi}, ore solari {ore_txt}, "
           f"{i.get('n_posizioni_sole', 'n.d.')} posizioni del sole (elevazione almeno {i.get('min_elev_deg', float('nan')):g}°), griglia di {i.get('risoluzione_m', float('nan')):g} m."]
    lic = i.get("licenza_altezze", "non dichiarata")
    t = f"Altezze degli edifici: {i.get('fonte_altezze', 'non dichiarata')}; licenza: {lic}."
    if _nc(lic):
        t += " La licenza esclude l'uso commerciale: verificare che sia compatibile con l'uso di questo report."
    out.append(t)
    if i.get("terreno_usato"):
        out.append(f"Terreno: altezza dell'ostacolo = quota del terreno + altezza dell'edificio ({i.get('fonte_terreno') or 'modello digitale del terreno'}), quindi le ombre dei rilievi sono incluse entro 300 m; "
                   "i dettagli del terreno più fini della risoluzione del modello mancano.")
    out.append(("Ipotesi: edifici a tetto piatto, " if i.get("terreno_usato") else "Ipotesi: terreno piano, edifici a tetto piatto, ") + "nessuna vegetazione, ombra solo su spazio aperto; ombra_pct non è stata verificata con misure indipendenti.")
    n = i.get("n_edifici")
    out.append((f"Edifici usati: {n}" if n is not None else "Altezze da raster") + (f"; scartati per altezza mancante o nulla: {i['n_senza_altezza']}" if i.get("n_senza_altezza") else "") + ".")
    if i.get("height_factor", 1.0) != 1.0:
        out.append(f"Altezze moltiplicate per {i['height_factor']:g} (fattore indicato dall'utente).")
    if o["range"] is not None:
        out.append(f"Sensibilità alle altezze (−20% e +20%): ombra_pct tra {o['range'][0]:.0f}% e {o['range'][1]:.0f}% considerando tutte le zone.")
    return out


def _data_fonte(v):
    """Data di aggiornamento di una fonte ufficiale: ', dati al GG/MM/AAAA' (con l'eta se la fonte e datata); ', data di aggiornamento non indicata' se lo stato
    ha il campo dati_al vuoto; nessun testo per gli stati registrati senza il campo (versioni precedenti)."""
    if not isinstance(v, dict) or "dati_al" not in v:
        return ""
    d = v.get("dati_al")
    if not d:
        return ", data di aggiornamento non indicata"
    s = str(d)
    txt = f"{s[8:10]}/{s[5:7]}/{s[:4]}" if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s) else s
    out = f", dati al {txt}"
    if v.get("datata"):
        out += f" (vecchi di {v.get('eta_giorni')} giorni: verificare se esiste un aggiornamento)"
    return out


def _stato_fonte(nome, v):
    """Testo per una fonte ufficiale: ok e vuoto con il conteggio, errore con la nota (nessun conteggio: la fonte non e stata letta); in coda la data di aggiornamento."""
    if not isinstance(v, dict):
        return f"{nome} = {v}"
    if v.get("stato") == "errore":
        nota = "; ".join(str(x) for x in (v.get("note") or []))[:150]
        return f"{nome} = errore" + (f" ({nota})" if nota else "") + _data_fonte(v)
    return f"{nome} = {v.get('stato', '?')} ({v.get('n', 0)} strutture)" + _data_fonte(v)


def _overture_n(st):
    """Strutture Overture registrate nello stato per fonte (chiavi che iniziano per 'overture' con stato ok): zero se assenti o in errore."""
    if not isinstance(st, dict):
        return 0
    return sum(int(v.get("n", 0) or 0) for k, v in st.items() if str(k).startswith("overture") and isinstance(v, dict) and v.get("stato") == "ok")


def overture_release_lines(st):
    """Riga sulla release di Overture Maps Places usata (come e stata scelta e con quale metodo), con gli avvisi della scoperta o della release fissa.
    Lista vuota se lo stato non ha una voce Overture con il campo release (versioni precedenti)."""
    if not isinstance(st, dict):
        return []
    v = next((x for k, x in st.items() if str(k).startswith("overture") and isinstance(x, dict) and x.get("release")), None)
    if v is None:
        return []
    modo = {"auto": "ultima release scoperta all'esecuzione (OVERTURE_RELEASE = auto)", "fissa": "release fissa scelta dall'utente (OVERTURE_RELEASE)",
            "predefinita": "release predefinita di ripiego, perché la scoperta dell'ultima non è riuscita"}.get(v.get("release_modo"), "release")
    met = {"stac": "catalogo STAC di Overture", "s3": "elenco dei prefissi del bucket S3"}.get(v.get("release_metodo"))
    out = [f"Overture Maps Places, release {v['release']}: {modo}" + (f" (scoperta con il {met})" if met and v.get("release_modo") == "auto" else "") + "."]
    avv = [str(a) for a in (v.get("release_avvisi") or [])]
    if avv:
        out.append("Avvisi sulla release di Overture: " + "; ".join(avv) + ".")
    return out


def overture_rete_lines(st):
    """Righe sulla rete di Overture (edh_duckdb_rete): Overture non raggiungibile dopo i tentativi (stato errore, con il motivo e i ripieghi usati), oppure risposta dopo nuovi
    tentativi, oppure query divisa in tessere. Lista vuota se non c'e nulla da dichiarare (una sola richiesta riuscita al primo tentativo)."""
    if not isinstance(st, dict):
        return []
    v = next((x for k, x in st.items() if str(k).startswith("overture") and isinstance(x, dict) and (x.get("rete") or x.get("errore_rete"))), None)
    out = []
    if v is None:
        return out
    r = v.get("rete") or {}
    if v.get("stato") == "errore":
        ts = r.get("timeout_s")
        dett = (f"{r.get('tentativi_totali', '?')} tentativi (tempo massimo {ts:g} s ciascuno), ultimo errore: {r.get('ultimo_errore') or 'non indicato'}. " if isinstance(ts, (int, float)) else "")
        out.append("Overture Maps Places NON raggiungibile: " + dett + "Stato Overture = errore; le strutture mancano da Overture e si usano i ripieghi: scuole e strutture per anziani da OpenStreetMap "
                   "(se USE_OSM e attivo), ospedali dall'elenco del Ministero con OpenStreetMap per nome. I conteggi possono essere sottostimati; un conteggio nullo non prova l'assenza di strutture.")
    elif r.get("richieste_con_riprova"):
        out.append(f"Overture ha risposto dopo nuovi tentativi: {r.get('tentativi_totali')} tentativi per {r.get('richieste_rete')} richieste di rete (tempo massimo {r.get('timeout_s'):g} s ciascuno; ultimo errore: {r.get('ultimo_errore')}).")
    t = v.get("tessere")
    if isinstance(t, dict) and t.get("suddivisa"):
        out.append(f"Overture: rettangolo di {t.get('rettangolo_km2')} km2 interrogato in {t.get('n_tessere')} tessere ({t.get('da_cache')} da cache, {t.get('da_rete')} da rete; {t.get('duplicati_scartati', 0)} duplicati tra tessere scartati).")
    return out


def _split_ufficiali(rep, st):
    """(strutture da elenchi ufficiali, strutture Overture) dal registro di merge_sensitive: Overture entra come 'ufficiale' e va separata."""
    tot = int(rep.get("ufficiale", 0))
    ov = min(_overture_n(st), tot)
    return tot - ov, ov


def osm_tessere_lines(t, ambito="OpenStreetMap"):
    """Frasi sul riquadro OpenStreetMap suddiviso in tessere (edh_osm_tessere): tessere interrogate, da cache e da rete, mancanti (esito parziale). Lista vuota se il riquadro non e stato suddiviso."""
    if not isinstance(t, dict) or not t.get("suddivisa"):
        return []
    mc = t.get("tessere_mancanti") or []
    out = [f"{ambito}: riquadro di {t.get('rettangolo_km2')} km2 oltre il limite di {t.get('max_area_km2'):g} km2 per richiesta, interrogato a tessere di circa {t.get('lato_km')} km: "
           f"{t.get('tessere_interrogate')} tessere su {t.get('tessere_vicine')} vicine alle zone ({t.get('tessere_nel_riquadro')} nel riquadro), {t.get('tessere_da_cache')} da cache, "
           f"{t.get('tessere_da_rete')} da rete, {t.get('elementi')} elementi senza duplicati ({t.get('elementi_duplicati_scartati', 0)} duplicati tra tessere scartati)."]
    if mc:
        out.append(f"Esito PARZIALE: {len(mc)} tessere mancanti (" + "; ".join(f"{m.get('idx')}: {m.get('motivo')}" for m in mc[:5]) + (" ..." if len(mc) > 5 else "")
                   + "). I conteggi di strutture OpenStreetMap nelle aree mancanti sono sottostimati; un conteggio nullo non prova l'assenza di strutture.")
    return out


def ospedali_localizzazione_lines(st):
    """Righe sulla localizzazione degli ospedali del Ministero (edh_salute): metodi usati, strutture trovate per nome su OpenStreetMap
    («da verificare») e strutture non localizzate, elencate per nome. Lista vuota se lo stato non c'e."""
    o = (st or {}).get("ospedali_ministero") if isinstance(st, dict) else None
    if not isinstance(o, dict):
        return []
    out = []
    met = o.get("metodi_localizzazione") or {}
    if met:
        nomi = {"manuale": "coordinate manuali", "indirizzo": "indirizzo", "nominatim_nome": "nome su Nominatim", "overture": "Overture", "osm_nome": "nome su OpenStreetMap"}
        out.append("Ospedali del Ministero, metodo di localizzazione: " + ", ".join(f"{nomi.get(k, k)} {v}" for k, v in met.items()) + ".")
    osm = o.get("localizzate_per_nome_osm") or []
    if osm:
        out.append("Da verificare (posizione trovata per nome su OpenStreetMap, stile diverso nelle mappe): "
                   + "; ".join(f"{d.get('nome')} → «{d.get('osm_nome')}» (somiglianza {d.get('sim')})" for d in osm) + ".")
    nl = o.get("non_localizzate") or []
    if nl:
        out.append(f"Strutture dell'elenco non localizzate ({len(nl)}), escluse dai conteggi: " + "; ".join(str(x) for x in nl) + ".")
    r = o.get("osm_per_nome") or {}
    if r.get("stato") == "errore":
        out.append("Ricerca per nome su OpenStreetMap non riuscita: " + "; ".join(str(x) for x in r.get("note") or [])[:200] + ".")
    out.extend(osm_tessere_lines((r.get("overpass") or {}).get("tessere"), "Ricerca per nome su OpenStreetMap"))
    return out


def sens_lines(prov):
    s = prov["sens"]
    if not s["presente"]:
        return ["Funzioni sensibili: colonna assente; l'esposizione usa solo le componenti disponibili (densità di popolazione) e non include scuole, ospedali e strutture per anziani."]
    rep, st = s["report"], s["stato"]
    ov = 0
    if isinstance(rep, dict) and rep:
        uff, ov = _split_ufficiali(rep, st)
        da_ov = f", {ov} da Overture Maps Places (non è un elenco ufficiale: più fornitori, licenze per fornitore)" if ov else ""
        out = [f"Funzioni sensibili: {uff} strutture da elenchi ufficiali{da_ov}, {int(rep.get('OSM', 0))} da OpenStreetMap (ripiego, licenza ODbL), "
               f"{int(rep.get('OSM_duplicati_scartati', 0))} punti OSM scartati perché duplicati di strutture ufficiali."]
    else:
        out = ["Funzioni sensibili: presenti nelle zone ma senza registro delle fonti (sensitive_report assente)."]
    if isinstance(st, dict) and st:
        out.append(("Stato per fonte: " if ov else "Stato per fonte ufficiale: ") + "; ".join(_stato_fonte(k, v) for k, v in st.items()) + ".")
    else:
        out.append("Stato per fonte ufficiale non registrato (zones.attrs['funzioni_sensibili_stato']).")
    out.extend(overture_release_lines(st))
    out.extend(overture_rete_lines(st))
    out.extend(osm_tessere_lines(s.get("osm_tessere")))
    out.extend(ospedali_localizzazione_lines(st))
    out.append("Un conteggio pari a zero non prova l'assenza di strutture: gli elenchi ufficiali possono coprire solo una parte (per esempio, le scuole paritarie non risultano nell'elenco MIM delle scuole statali) e OSM è incompleto.")
    return out


def _shade_status(prov):
    o = prov["ombra"]
    if o["stato"] == "edifici":
        i = o["info"]
        return f"calcolato dagli edifici (fonte: {i.get('fonte_altezze', 'non dichiarata')}; licenza: {i.get('licenza_altezze', 'non dichiarata')})"
    return "presente, origine non registrata" if o["stato"] == "utente" else "assente: 0% di ombra (tutto al sole)"


def _imperm_status(prov):
    """Stato dell'impermeabilizzazione (zones.attrs['impermeabilizzazione_stato']): copernicus, ispra (ripiego) o file indicato. None se non registrato."""
    i = (prov or {}).get("imperm")
    if not i:
        return None
    st = i.get("stato")
    if st == "copernicus":
        return f"stato copernicus: Copernicus HRL Imperviousness Density 2024 a {i.get('risoluzione') or 'n.d.'}, scaricata con l'API CLMS (media dei pixel validi 0-100 per zona)"
    if st == "file":
        return f"raster indicato dall'utente ({i.get('fonte') or 'origine non registrata'}), media dei pixel validi 0-100 per zona"
    d = str(i.get("dettaglio") or "").strip()
    return "stato ispra (ripiego): consumo di suolo permanente 2024 SNPA/ISPRA come proxy, non HRL Imperviousness" + (f"; motivo: {d}" if d else "")


def _verde_status(prov):
    """Stato della copertura arborea (zones.attrs['copertura_arborea_stato'], da edh_autodata.registra_stato_verde): anno usato e come e stato scelto. None se non registrato."""
    v = (prov or {}).get("verde")
    if not v:
        return None
    if v.get("stato") != "ok":
        return "non disponibile" + (f" ({v['dettaglio']})" if v.get("dettaglio") else "")
    orig = {"catalogo": "ultimo anno disponibile nel catalogo Copernicus Data Space", "utente": "anno indicato dall'utente",
            "ripiego": "catalogo non raggiungibile: ripiego all'anno precedente a quello corrente"}.get(v.get("anno_origine"), "origine dell'anno non registrata")
    t = f"Copernicus HRL Tree Cover Density 10 m, anno {v.get('anno', 'n.d.')} ({orig})"
    if v.get("anno_richiesto") not in (None, v.get("anno")):
        t += f"; anno {v['anno_richiesto']} senza pixel validi, usato il {v.get('anno')}"
    return t


def _margine_status(prov):
    """Margine unico di ricerca dei dati (zones.attrs['margine_ricerca_km'], da MARGINE_RICERCA_KM). None se non registrato."""
    k = (prov or {}).get("margine_km")
    if k is None:
        return None
    return (f"{format(k, 'g').replace('.', ',')} km attorno alle zone, uguale per funzioni sensibili, mobilità e punti di interesse, raster (HRL, TCD, consumo di suolo), CLMS e ISTAT; "
            "Sentinel-2 senza margine (statistiche dentro le zone); i raggi di accessibilità 300/500 m, il margine dell'ombra e il campione di calibrazione sono separati")


def _sezioni_status(prov):
    """Sezioni ISTAT fittizie (senza dimora 88888xx, zone in contestazione 999999x): escluse o mantenute, con residenti, e anomalie non escluse. None se non registrato."""
    i = (prov or {}).get("sezioni")
    if not i:
        return None
    fi, an = i["fittizie"], i["anomalie"]
    n0 = lambda x: f"{x:,.0f}".replace(",", " ")
    if fi["n_sezioni"]:
        t = (f"{fi['n_sezioni']} sezioni fittizie " + ("escluse" if i["modo"] == "escludi" else "mantenute (SEZIONI_FITTIZIE = mantieni)") + f" da popolazione, densità e quota di anziani, {n0(fi['residenti'])} residenti"
             + (f" ({str(fi['quota_residenti_area_%']).replace('.', ',')} % dell'area)" if fi.get("quota_residenti_area_%") is not None else ""))
    else:
        t = "nessuna sezione fittizia nell'area"
    extra = []
    if an["densita_alta"]["n"]:
        extra.append(f"{an['densita_alta']['n']} con densità > {n0(an['soglia_densita_ab_km2'])} ab/km² (non escluse)")
    if an["residenti_senza_edifici_o_abitazioni"]["n"]:
        extra.append(f"{an['residenti_senza_edifici_o_abitazioni']['n']} con residenti e zero edifici o abitazioni (non escluse)")
    return t + ("; anomalie: " + "; ".join(extra) if extra else "")


def sezioni_lines(prov, max_righe=5):
    """Righe di testo per la sezione «Dati di esposizione e vulnerabilita» sulle sezioni ISTAT fittizie e sulle anomalie (edh_istat.testo_sezioni). Lista vuota se non registrato."""
    i = (prov or {}).get("sezioni")
    if not i:
        return []
    import edh_istat as IS
    return [r.strip() for r in IS.testo_sezioni(i, max_righe=max_righe)]


def _pun_status(prov):
    """Stato della raccolta PUN (zones.attrs['mobilita_pun'], da edh_mobilita.registra_stato): «PUN parziale: N comuni su M», «PUN non disponibile» o completo. None se non registrato."""
    p = (prov or {}).get("pun")
    if not p:
        return None
    t = str(p["testo"])
    if p.get("interrotto"):
        t += f"; raccolta interrotta: {p['interrotto']}"
    if p.get("stato") in ("parziale", "non disponibile"):
        t += "; per le zone senza tutti i comuni la ricarica usa OpenStreetMap"
    return t


def _sens_status(prov):
    s = prov["sens"]
    if not s["presente"]:
        return "non disponibili"
    rep = s["report"]
    if not (isinstance(rep, dict) and rep):
        return "presenti, fonte non registrata"
    uff, ov = _split_ufficiali(rep, s["stato"])
    if ov:
        return f"{uff} da elenchi ufficiali + {ov} da Overture Maps + {int(rep.get('OSM', 0))} da OpenStreetMap"
    return f"{int(rep.get('ufficiale', 0))} da elenchi ufficiali + {int(rep.get('OSM', 0))} da OpenStreetMap"


def add_provenance_coverage(doc, ctx):
    """Tabella di provenienza di ombreggiamento e funzioni sensibili (dopo la tabella di copertura)."""
    prov = (ctx or {}).get("prov")
    if not prov:
        return
    import edh_report as R
    doc.add_paragraph("Provenienza dei dati opzionali del rischio:").runs[0].font.size = Pt(9)
    R._table(doc, pd.DataFrame([("Ombreggiamento (ombra_pct)", _shade_status(prov)), ("Funzioni sensibili", _sens_status(prov))]
                                + ([("Impermeabilizzazione", _imperm_status(prov))] if _imperm_status(prov) else [])
                                + ([("Copertura arborea (TCD)", _verde_status(prov))] if _verde_status(prov) else [])
                                + ([("Sezioni di censimento ISTAT", _sezioni_status(prov))] if _sezioni_status(prov) else [])
                                + ([("Punti di ricarica (PUN)", _pun_status(prov))] if _pun_status(prov) else [])
                                + ([("Margine di ricerca dei dati", _margine_status(prov))] if _margine_status(prov) else []), columns=["Voce", "Esito"]), widths=[6, 10], size=9)


SEZIONI_LIMITS = [
    "Le sezioni fittizie ISTAT collocano le persone senza dimora iscritte in anagrafe (88888xx, COD_TIPO_S 100) e i residenti delle zone in contestazione (999999x) in poligoni convenzionali, spesso piccoli e in un parco vicino al Comune: la popolazione c'è ma non risiede lì, quindi la loro densità (anche milioni di ab/km²) è un artefatto. Con SEZIONI_FITTIZIE = escludi (predefinito) non entrano in popolazione, densità e quota di anziani: la popolazione dell'area è sottostimata del numero di persone escluse, dichiarato sopra (fonte: ISTAT, Nota informativa sezioni di censimento 2021 e metadati COD_TIPO_S).",
    "Il controllo di plausibilità (densità > 100 000 ab/km², residenti con zero edifici o abitazioni) segnala le sezioni sospette senza escluderle: la soglia è una scelta del progetto e non una definizione ISTAT.",
    "Le sezioni escluse non compaiono nelle mappe di esposizione; con più zone il conteggio per zona è ripartito per area."]

IMPERM_LIMITS_COPERNICUS = [
    "HRL Imperviousness Density è una stima da satellite del grado di impermeabilizzazione (0-100 % per pixel), non una misura in situ: i pixel 254 (non classificabili) e 255 (fuori area) sono esclusi dalla media; una zona con meno dell'80 % di pixel validi non ha valore.",
    "Descrive la copertura impermeabile, non l'inerzia termica né l'albedo delle superfici: non sostituisce un modello di bilancio energetico."]
IMPERM_LIMITS_ISPRA = [
    "Il consumo di suolo permanente ISPRA/SNPA 2024 è un ripiego (proxy): misura la copertura artificiale, non la percentuale di impermeabilizzazione di Copernicus HRL Imperviousness Density; i valori non sono confrontabili con quelli ottenuti da Copernicus."]


def add_provenance_limits(doc, ctx):
    prov = (ctx or {}).get("prov")
    if not prov:
        return
    blocks = []
    if prov["ombra"]["stato"] == "edifici":
        blocks.append(("Ombreggiamento da edifici (edh_shadow)", SHADE_LIMITS))
    ist = (prov.get("imperm") or {}).get("stato")
    if ist == "copernicus":
        blocks.append(("Impermeabilizzazione (Copernicus HRL Imperviousness Density 2024)", IMPERM_LIMITS_COPERNICUS))
    elif ist == "ispra":
        blocks.append(("Impermeabilizzazione (ripiego ISPRA)", IMPERM_LIMITS_ISPRA))
    if prov.get("sezioni"):
        blocks.append(("Sezioni di censimento ISTAT (popolazione e densità)", SEZIONI_LIMITS))
    if prov["sens"]["presente"]:
        st = prov["sens"]["stato"]
        if _overture_n(st):
            extra = SENS_OV_LIMITS + ([SENS_MIN_LIMIT] if isinstance(st, dict) and "ospedali_ministero" in st else [])
            blocks.append(("Funzioni sensibili (elenchi ufficiali, Overture Maps e OpenStreetMap)", SENS_LIMITS + extra))
        else:
            blocks.append(("Funzioni sensibili (elenchi ufficiali e OpenStreetMap)", SENS_LIMITS))
    for name, items in blocks:
        p = doc.add_paragraph(); r = p.add_run(name); r.bold = True
        for s in items:
            doc.add_paragraph(s, style="List Bullet")


def assumptions(key, ctx):
    h0, h1, f0, f1 = ctx.get("h0", "?"), ctx.get("h1", "?"), ctx.get("f0", "?"), ctx.get("f1", "?")
    try:
        _nh, _nf = int(h1) - int(h0) + 1, int(f1) - int(f0) + 1      # anni reali di ciascuna finestra (non 20 fissi)
    except (TypeError, ValueError):
        _nh = _nf = "?"
    A = {
        "sintesi": ["Le frasi sono generate con regole fisse sui valori (nessun modello linguistico); gli indicatori citati sono un sottoinsieme scelto dal progetto.",
                    "Una variazione minore della deviazione standard interannua storica è segnalata come entro la variabilità: non è un test statistico.",
                    "Ordine del report: dati di base, indicatori derivati, indici composti, rischio; poi appendici di metodo."],
        "area": [f"Finestre di analisi: storico {h0}-{h1} e futuro {f0}-{f1}, scenario unico SSP3-7.0 (copertura dati: historical 1990-2014, SSP3-7.0 2015-2049).",
                 "Estrazione sul rettangolo di celle che copre le zone, con griglia del modello di circa 5 km; coordinate EPSG:4326.",
                 "Medie d'area pesate con il coseno della latitudine sulle celle della maschera.",
                 "Tempo in UTC con convenzione di fine intervallo assunta (ogni valore riferito all'ora che termina all'istante indicato), non verificata sui dati.",
                 "Differenza = futuro meno storico; variazione % solo per grandezze in rapporto (non per °C o %)."],
        "base": ["Variabili orarie istantanee del modello (temperatura a 2 m, temperatura di rugiada, componenti del vento a 10 m, precipitazione come flusso): nessuna correzione del bias.",
                 "Conversioni: kelvin in °C; precipitazione in mm/h = flusso × 3600 (unità del flusso non verificata sui dati).",
                 "Ciclo mensile: media del periodo per mese, sulla media d'area; fascia min-max tra celle.",
                 "Radar: media per giorno del calendario di Tmin e Tmax giornaliere su {NH} anni (storico) e {NF} anni (futuro); il 29 febbraio è interpolato tra 28 febbraio e 1 marzo.",
                 "Warming stripes: anomalia = (media annua − media degli anni dal 11° in poi della serie) / (3 × deviazione standard dei primi 10 anni): non è un periodo di riferimento climatologico standard.",
                 "Rosa dei venti: direzione di provenienza, 16 settori, velocità in km/h (m/s × 3,6); le 4 classi di velocità sono derivate dalla mediana dei dati e quindi cambiano da un'area all'altra.",
                 "Precipitazione mensile = somma mensile mediata sugli anni; intensità = somme orarie in classi logaritmiche da 0,01 mm/h, massimo escluso oltre ±3 σ.",
                 "Le serie continue 1990-2049 uniscono historical e SSP3-7.0 senza raccordo: possibile discontinuità al passaggio 2014/2015."],
        "indicatori": ["Giorno = giorno UTC; Tmax e Tmin giornaliere da 24 valori orari istantanei (sottostima degli estremi, bias non quantificato).",
                       "Soglie fisse: giorni estivi > 25 °C, caldi > 30 °C, molto caldi > 35 °C, notti tropicali Tmin > 20 °C, gelo Tmin < 0 °C.",
                       "Gradi-giorno, due definizioni: del progetto, HDD = Σ max(0, 18 °C − Tmedia) e CDD = Σ max(0, Tmedia − 24 °C) su tutti i giorni; di Eurostat, HDD Eurostat = Σ (18 °C − Tmedia) nei soli giorni con Tmedia ≤ 15 °C e CDD Eurostat = Σ (Tmedia − 21 °C) nei soli giorni con Tmedia ≥ 24 °C. Tmedia = media dei 24 valori orari del giorno UTC (Eurostat non specifica il calcolo).",
                       "Nel grafico delle soglie mensili 'giorni caldi' indica Tmax > 25 °C (come nel notebook CMCC), diversa dall'indicatore «Giorni caldi (Tmax > 30 °C)».",
                       "Ondata di calore (definizione del progetto): almeno 3 giorni consecutivi con Tmax > 35 °C; le sequenze non attraversano il 31 dicembre. Non coincide con le definizioni del Lancet Countdown, dell'Excess Heat Factor (EHF) né con il WSDI ETCCDI (indici basati su percentili).",
                       "Precipitazione annua, due definizioni: la precipitazione totale annua (progetto) somma tutti i giorni; la precipitazione annua nei giorni piovosi (ETCCDI PRCPTOT) somma solo i giorni con almeno 1 mm. Estremi di temperatura e precipitazione annuali (ETCCDI: mensili).",
                       f"Statistiche min, max, mediana, media e deviazione standard tra gli anni di ciascuna finestra (storico {h0}-{h1}: {_nh} anni; futuro {f0}-{f1}: {_nf} anni)."],
        "composti": ["Indici calcolati ora per ora da temperatura, umidità, vento a 10 m e, dove indicato, radiazione; poi riassunti in ore o giorni all'anno sopra soglia.",
                     "All'ombra senza radiazione si assume Tmr = temperatura dell'aria; con il sole la Tmr deriva dalla radiazione (persona in piedi, assorbimento 0,7, emissività 0,97).",
                     "L'ombra è un fattore di vista del cielo uniforme (svf = 0,5) con riflessa e radiazione lunga non ridotte; negli indicatori combinati la quota di ombra s è unica per zona.",
                     "Il vento a 10 m sostituisce quello a quota ridotta (apparente) o all'altezza del globo (WBGT): effetto fino a circa 1,3 K su WBGT negli esempi calcolati.",
                     "Bulbo umido naturale del WBGT sostituito dal bulbo umido psicrometrico di Stull; UTCI con pythermalcomfort e limit_inputs=False (ore fuori dominio non segnalate).",
                     "Soglie di convenzione del progetto: Heat Index 32 e 39 °C, WBGT 28 e 31 °C, UTCI 32/38/46 °C, Tmr 55 e 60 °C.",
                     "Classi dei grafici: Heat Index 26,7/32,2/40,6 °C (80/90/105 °F, scala del grafico NOAA consultato) e Humidex 30/40/45/54 come nel notebook CMCC originale; la scala NWS riportata oggi da fonti secondarie usa 80/90/103/125 °F (27/32/39/52 °C) e il grafico non ha la classe oltre 130 °F.",
                     "Radiazione dal dataset standard (circa 0,35-0,44°) interpolata alla griglia; offset temporale della geometria solare +30 min per i flussi del Climate DT (flusso medio dell'ora che inizia al timestamp), da una verifica su Roma, 1-5 luglio 2010, non su un anno intero; per ogni anno almeno il 99% di dati validi, altrimenti errore.",
                     "Trend dei grafici: regressione lineare dei massimi annui 1990-2049 senza test di significatività."],
        "rischio": ["Il rischio è un indice di screening relativo (0-1 entro i range; oltre 1 se il pericolo supera il limite alto del range), non una probabilità né un danno atteso.",
                    "R = media geometrica con esponenti uguali (1/3) di pericolo H, esposizione E e vulnerabilità V, ciascuno con minimo 0,02; dR = R futuro − R storico.",
                    "H = media pesata (pesi normalizzati) di indicatori normalizzati con intervalli fissi [lo, hi]; pesi e intervalli predefiniti sono segnaposto non calibrati su dati reali; gli indicatori mancanti sono esclusi con avviso.",
                    "E e V = media pesata delle componenti disponibili: densità (0-10000 ab/km²), funzioni sensibili (min-max tra zone), anziani (0-40%), impermeabilizzazione (0-100%), verde (0-100%, inversa); i massimi sono segnaposto e le componenti sono costanti nel tempo, quindi dR riflette solo la variazione del pericolo.",
                    "Classi di rischio: cinque intervalli di ampiezza 0,2 fino a 1 (molto basso, basso, medio, alto, molto alto); oltre 1 (solo se il pericolo supera il range) alto (oltre il range) fino a 1,25, severo fino a 1,5, estremo fino a 2, critico oltre 2.",
                    SP.descrizione(),
                    "Sensibilità: Monte Carlo (500 estrazioni, σ = 0,4 lognormale) sui pesi di H e delle componenti E/V; riporta 5° e 95° percentile di R futuro; non copre intervalli, soglie e dati climatici."] if ctx.get("risk") else
                   ["Sezione non calcolata in questa elaborazione: nessuna assunzione di rischio applicata. Le assunzioni sul pericolo sono nelle sezioni degli indicatori e degli indici composti."],
        "copertura": ["Controllo automatico: confronta gli indicatori presenti nei dati calcolati (storico e futuro) con le schede create e verifica la presenza del rischio."],
        "formule": ["Testi fissi coerenti con il codice (ultima verifica formula-codice 09/12/2026, docs/FORMULE.md); compaiono solo i gruppi relativi agli indicatori e alle sezioni presenti. Ogni formula ha in coda l'etichetta del riferimento [n] (elenco Letteratura nei Riferimenti), «[scelta di progetto]» se è una scelta del progetto senza fonte, «[definizione elementare]» per media, somma o conteggio."],
        "riferimenti": ["Tre elenchi: letteratura e documenti tecnici [n], normativa europea e nazionale [N1...], fonti dei dati e licenze [D1...]. Ogni voce è stata verificata il 09/12/2026 (DOI o pagina ufficiale), con le eccezioni dichiarate in coda all'elenco; metodo per voce in docs/BIBLIOGRAFIA.md."],
        "limiti": ["Limiti comuni e per gruppo di indicatori, testi fissi allineati a indicatori/VERIFICA_E_LIMITI.md, più i limiti dell'approccio di screening (edh_report_limiti): i numeri del bias del modello vengono dal rapporto di validazione ERA5 se presente nelle cartelle di output."],
        "output": ["Inventario ottenuto scansionando le cartelle di output al momento della generazione: ciò che non è stato prodotto non compare."],
    }
    out = list(A[key])
    prov = ctx.get("prov")
    if prov and key == "composti":
        out += shade_lines(prov)
    elif prov and key == "rischio" and ctx.get("risk"):
        out += shade_lines(prov) + sens_lines(prov)
    return out


def add_assumptions(doc, key, ctx=None):
    import edh_report as R
    t = doc.add_table(rows=1, cols=1); t.style = "Table Grid"; c = t.rows[0].cells[0]; R._shade(c, "EDEDED"); c.text = ""
    r = c.paragraphs[0].add_run("Assunzioni di questa sezione"); r.bold = True; r.font.size = Pt(9)
    for s in assumptions(key, ctx or {}):
        q = c.add_paragraph("• " + M.sost_anni(s)); q.runs[0].font.size = Pt(8.5)
    doc.add_paragraph()


def _status(kind, png, in_figs, risk_present, has_cards):
    if kind == "cmcc":
        return "NON TROVATO (sezione 10 eseguita?)" if not png else ("nel report" if in_figs else "trovato ma non passato al report (figures)")
    if kind == "cards":
        return "nel report (riusata)" if png else ("generata dal report" if has_cards else "schede non incluse")
    if kind == "risk":
        return "rischio non calcolato" if not risk_present else ("nel report" if png else "NON TROVATO")
    if kind == "report":
        return "generato nel report" if has_cards else "schede non incluse"
    return "file collegato" if png else "non generato"


def add_graphic_inventory(doc, dirs, figures, risk_present, has_cards):
    files = M._scan(dirs, (".png", ".svg", ".html")) + [Path(f) for f in (figures or []) if Path(f).exists()]
    figs = {Path(f).name for f in (figures or [])}
    rows = []
    for label, pre, exts, origin, where, kind in INVENTORY:
        sel = [f for f in files if f.name.startswith(pre) and f.suffix.lower() in exts]
        png = [f for f in sel if f.suffix.lower() in (".png", ".html")]
        svg = [f for f in sel if f.suffix.lower() == ".svg"]
        in_figs = any(f.name in figs for f in png)
        rows.append((label, origin, where, str(len(png)), str(len(svg)), _status(kind, bool(png), in_figs, risk_present, has_cards)))
    import edh_report as R
    R._table(doc, pd.DataFrame(rows, columns=["Grafico", "Origine", "Sezione", "PNG/HTML", "SVG", "Esito"]), widths=[4.6, 4.2, 2.6, 1.4, 1.0, 3.2], size=7)
    doc.add_paragraph("Le mappe interattive (HTML) non sono incorporabili nel documento Word: restano file collegati. I PNG CMCC sono a 300 dpi con SVG modificabile.").runs[0].font.size = Pt(9)


def add_appendices(doc, n, tab, cards, risk, sens, outdir, report_path, images_dir, png_dir, figures, ctx=None, cards_extra=None):
    """Copertura, formule, riferimenti, limiti, output grafici e dati; ogni sezione con le sue assunzioni. Restituisce l'ultimo numero usato."""
    ctx = ctx or {}
    names = list(tab.index) + [c["var"] for c in (cards or []) if c["kind"] == "oraria"] + [c["var"] for c in (cards_extra or [])]
    has_risk = risk is not None and len(risk)
    multi = bool(has_risk) and (getattr(risk, "attrs", None) or {}).get("modello") == "multi"
    groups = [g for g in M.GROUPS if (not g.get("multi") or multi) and (not g.get("ctx_key") or ctx.get(g["ctx_key"])) and (g["always"] or g.get("ctx_key") or (g["risk"] and has_risk) or (not g["risk"] and M._present(g, names)))]
    order = []
    for g in groups:
        for r in g["refs"]:
            if r not in order:
                order.append(r)
    num = B.numerazione(order)
    dirs = [images_dir, png_dir, Path(outdir) if outdir else None, Path(report_path).parent]
    n += 1; doc.add_heading(f"{n}. Copertura del report", 1); add_assumptions(doc, "copertura", ctx)
    doc.add_paragraph("Verifica automatica di cosa contiene questo report rispetto ai risultati dell'elaborazione."); M.coverage(doc, tab, cards, risk, cards_extra); add_provenance_coverage(doc, ctx)
    n += 1; doc.add_heading(f"{n}. Formule e metodi di calcolo", 1); add_assumptions(doc, "formule", ctx)
    doc.add_paragraph("T = temperatura a 2 m, Td = temperatura di rugiada, RH = umidità relativa, v10 = velocità del vento a 10 m, h = ora, d = giorno UTC.")
    M.add_formulas(doc, groups, names, num, n)
    n += 1; doc.add_heading(f"{n}. Riferimenti", 1); add_assumptions(doc, "riferimenti", ctx); M.add_references(doc, order, num)
    n += 1; doc.add_heading(f"{n}. Limiti dell'approccio", 1); add_assumptions(doc, "limiti", ctx); M.add_limits(doc, groups, risk, ctx.get("validazione")); LIM.add_limiti_approccio(doc, None, ctx.get("validazione") or LIM.prepara(None, dirs, ctx.get("qdm"))); add_provenance_limits(doc, ctx)
    n += 1; doc.add_heading(f"{n}. Output grafici", 1); add_assumptions(doc, "output", ctx); add_graphic_inventory(doc, dirs, figures, bool(has_risk), cards is not None)
    n += 1; doc.add_heading(f"{n}. Output in forma di dati", 1); M.add_data_outputs(doc, dirs, tab, risk, sens)
    return n
