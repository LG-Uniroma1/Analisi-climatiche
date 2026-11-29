"""Ospedali e case di cura dall'elenco UFFICIALE del Ministero della Salute, confrontati con Overture Maps Places.

Cosa fa: legge "Strutture di ricovero pubbliche e private attive al 01-10-2026" (data/salute/, scaricato a mano: il sito blocca i download automatici),
tiene le righe dei comuni indicati (codice ISTAT a 6 cifre) e i presidi interni con indirizzo proprio, geocodifica gli indirizzi con edh_facilities.geocode_rows
(solo le righe dei comuni, tetto max_rows) e, se l'indirizzo non si trova, riprova con l'indirizzo ripulito, con la sola via e con il nome della struttura.
Poi confronta ogni struttura con i luoghi Overture della categoria ospedale (vicinanza e somiglianza del nome).
Esiti: confermato (posizione Overture), confermato_per_nome (struttura non localizzata ma con nome molto simile a un luogo Overture: posizione Overture),
da_verificare (luogo Overture entro 150 m con nome diverso: posizione geocodificata, candidato nello stato), solo_geocodifica (posizione approssimata dichiarata),
non_localizzato (esclusa dal risultato ma elencata per nome nello stato).
I luoghi Overture senza corrispondenza NON entrano nel risultato (n_overture_non_abbinati): l'elenco ufficiale decide cosa e un ospedale.
Restituisce (GeoDataFrame categoria/nome/fonte_dato EPSG:4326 oppure None, stato) come le altre fonti di edh_facilities.
Cosa NON fa: non scarica il file; non copre ambulatori, studi medici o pronto soccorso senza ricovero (non sono nell'elenco); non e collegato a enrich_zones_open.
Non verificato: le soglie (400 m, somiglianza 0,45; per nome 0,75; da verificare 150 m) sono ipotesi calibrate solo sul Colosseo; la geocodifica per sola via o per nome puo cadere in un punto sbagliato;
la licenza dell'elenco (IODL 2.0 secondo il portale open data) va controllata sul portale.
"""
import difflib
import math
import re
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd

import edh_facilities as FA

FILE_DEFAULT = Path(__file__).resolve().parent / "data" / "salute" / "Strutture_di_ricovero_attive-al-01-10-2026.xlsx"
DATI_AL = "2026-10-01"
FONTE = "Ministero della Salute, strutture di ricovero attive al 01-10-2026"
COLONNE = {"Codice struttura": "codice", "Denominazione struttura": "nome", "Indirizzo": "indirizzo", "CAP": "cap", "Comune": "comune",
           "Codice Comune": "istat", "Sigla provincia": "prov", "Descrizione tipo struttura": "tipo"}
COLONNE_INT = {"Denominazione struttura interna": "nome", "Indirizzo struttura interna": "indirizzo", "CAP struttura interna": "cap",
               "Comune struttura interna": "comune", "Codice Comune struttura interna": "istat", "Sigla provincia struttura interna": "prov"}
STOP = {"di", "del", "della", "dei", "delle", "e", "ed", "il", "la", "lo", "le", "i", "da", "a", "in", "ospedale", "ospedali", "casa", "cura", "clinica",
        "presidio", "struttura", "polo", "istituto", "s", "san", "santa", "santo", "sant", "fbf", "spa", "srl"}
ESITI = ("confermato", "confermato_per_nome", "da_verificare", "solo_geocodifica", "non_localizzato")


def _s(x):
    return "" if pd.isna(x) else re.sub(r"\s+", " ", str(x)).strip()


def load_ricoveri(path=FILE_DEFAULT, istat=None):
    """DataFrame con una riga per struttura e una per ogni presidio interno con indirizzo proprio (livello). istat: codice o lista di codici a 6 cifre."""
    d = pd.read_excel(path, sheet_name=0, header=1, dtype=str)
    if "Codice struttura" not in d.columns:
        raise ValueError(f"Formato inatteso: colonna 'Codice struttura' assente. Colonne: {list(d.columns)[:12]}")
    righe = []
    for _, r in d.iterrows():
        base = {v: _s(r.get(k)) for k, v in COLONNE.items()}
        base["livello"] = "struttura"
        righe.append(base)
        sub = {v: _s(r.get(k)) for k, v in COLONNE_INT.items()}
        if sub["nome"] and sub["indirizzo"]:
            sub.update(codice=base["codice"], tipo=base["tipo"], livello="presidio")
            righe.append(sub)
    out = pd.DataFrame(righe)
    out["istat"] = out["istat"].str.zfill(6)
    out = out.drop_duplicates(["codice", "nome", "indirizzo", "livello"])
    if istat is not None:
        cod = {str(c).zfill(6) for c in ([istat] if isinstance(istat, (str, int)) else istat)}
        out = out[out["istat"].isin(cod)]
    return out.reset_index(drop=True)


def normalizza_indirizzo(ind):
    return re.sub(r"\s*,\s*", ", ", _s(ind).upper())


def pulisci_indirizzo(ind, civico=True):
    """Indirizzo ripulito per la geocodifica: senza punti, iniziali isolate (G. G.) e intervalli di civici ('382-388A' diventa '382'); civico=False toglie il numero."""
    s = _s(ind).upper().replace("`", "'").replace("’", "'").replace(".", " ")
    m = re.match(r"^(.*?)[,\s]+(\d+)[A-Z]?(?:\s*[-/].*)?$", s.strip())
    via, num = (m.group(1), m.group(2)) if m else (s, "")
    via = " ".join(t for t in via.replace(",", " ").split() if not (len(t.strip("'")) == 1 and t.strip("'").isalpha()))
    return f"{via} {num}".strip() if (civico and num) else via


def nome_pulito(nome):
    s = _s(nome).replace("`", "'").replace("’", "'")
    return re.sub(r"\b(S\.?P\.?A\.?|S\.?R\.?L\.?)\b\.?", "", s, flags=re.I).strip(" -,")


def geocodifica_con_ripiego(df, user_agent=None, cache_dir=None, geocoder=None, max_rows=200):
    """Geocodifica con quattro tentativi in ordine: indirizzo con CAP, indirizzo ripulito, sola via, nome della struttura. Aggiunge lat, lon e geo_metodo.
    Ritorna (df, info) con n_geocodificate, n_geocodifica_falliti e metodi (conteggio per metodo)."""
    out = df.copy().reset_index(drop=True)
    out["indirizzo_geo"] = [f"{normalizza_indirizzo(a)}, {c}" for a, c in zip(out["indirizzo"], out["cap"])]
    out["ind_pulito"] = [pulisci_indirizzo(a) for a in out["indirizzo"]]
    out["ind_via"] = [pulisci_indirizzo(a, civico=False) for a in out["indirizzo"]]
    out["nome_geo"] = [nome_pulito(n) for n in out["nome"]]
    out["lat"], out["lon"], out["geo_metodo"] = np.nan, np.nan, None
    for colonna, metodo in (("indirizzo_geo", "indirizzo"), ("ind_pulito", "indirizzo_pulito"), ("ind_via", "via"), ("nome_geo", "nome")):
        resto = out[out["lat"].isna()]
        if resto.empty:
            break
        g, _ = FA.geocode_rows(resto, colonna, "comune", user_agent, cache_dir, geocoder, max_rows)
        trovati = g["lat"].notna().values
        idx = resto.index[trovati]
        out.loc[idx, "lat"], out.loc[idx, "lon"], out.loc[idx, "geo_metodo"] = g["lat"].values[trovati], g["lon"].values[trovati], metodo
    n_ok = int(out["lat"].notna().sum())
    metodi = {k: int(v) for k, v in out["geo_metodo"].value_counts().items()}
    return out, {"n_geocodificate": n_ok, "n_geocodifica_falliti": int(len(out) - n_ok), "metodi_geocodifica": metodi}


def _tokens(nome):
    return [t for t in re.findall(r"[a-z0-9]+", _s(nome).lower()) if t not in STOP and len(t) > 1]


def somiglianza_nome(a, b):
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return 0.0
    jac = len(set(ta) & set(tb)) / len(set(ta) | set(tb))
    return max(jac, difflib.SequenceMatcher(None, " ".join(ta), " ".join(tb)).ratio())


def distanza_m(lat1, lon1, lat2, lon2):
    p = math.pi / 180
    a = math.sin((lat2 - lat1) * p / 2) ** 2 + math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lon2 - lon1) * p / 2) ** 2
    return 12742000 * math.asin(math.sqrt(a))


def confronta_overture(ufficiale, overture, max_dist_m=400.0, min_sim=0.45, name_only_sim=0.75, review_m=150.0):
    """ufficiale: DataFrame con nome, lat, lon (NaN se non localizzato). overture: GeoDataFrame EPSG:4326 con nome (e overture_id) o None.
    Ritorna (ufficiale con status, lat_finale, lon_finale, overture_id, overture_nome, dist_m, sim; numero di luoghi Overture non abbinati).
    Ogni luogo Overture e usato al massimo una volta (anche come candidato da verificare)."""
    ov = overture.reset_index(drop=True) if overture is not None else None
    n_ov = len(ov) if ov is not None else 0
    usati, esiti = set(), []
    for _, r in ufficiale.iterrows():
        e = {"status": "non_localizzato", "lat_finale": np.nan, "lon_finale": np.nan, "overture_id": None, "overture_nome": None, "dist_m": np.nan, "sim": np.nan}
        localizzato = pd.notna(r.get("lat")) and pd.notna(r.get("lon"))
        if localizzato:
            e.update(status="solo_geocodifica", lat_finale=float(r["lat"]), lon_finale=float(r["lon"]))
        best, vicino = None, None
        for i in range(n_ov):
            if i in usati:
                continue
            g = ov.geometry.iloc[i]
            sim = somiglianza_nome(r["nome"], ov["nome"].iloc[i])
            if localizzato:
                dm = distanza_m(float(r["lat"]), float(r["lon"]), g.y, g.x)
                if dm <= max_dist_m and sim >= min_sim and (best is None or (sim, -dm) > (best[0], -best[1])):
                    best = (sim, dm, i, "confermato")
                if dm <= review_m and (vicino is None or dm < vicino[1]):
                    vicino = (sim, dm, i, "da_verificare")
            elif sim >= name_only_sim and (best is None or sim > best[0]):
                best = (sim, np.nan, i, "confermato_per_nome")
        pick = best or vicino
        if pick:
            sim, dm, i, stato = pick
            usati.add(i)
            g = ov.geometry.iloc[i]
            e.update(status=stato, sim=round(sim, 2), dist_m=(round(dm) if dm == dm else np.nan), overture_nome=str(ov["nome"].iloc[i]),
                     overture_id=str(ov["overture_id"].iloc[i]) if "overture_id" in ov.columns else None)
            if stato != "da_verificare":
                e.update(lat_finale=g.y, lon_finale=g.x)
        esiti.append(e)
    out = pd.concat([ufficiale.reset_index(drop=True), pd.DataFrame(esiti)], axis=1)
    return out, int(n_ov - len(usati))


def ospedali_ufficiali(istat, zones=None, overture=None, path=FILE_DEFAULT, geocoder=None, user_agent=None, cache_dir=None,
                       max_rows=200, margin_km=2.0, max_dist_m=400.0, min_sim=0.45, oggi=None):
    """(GeoDataFrame categoria=ospedale oppure None, stato). overture: GeoDataFrame di edh_overture.fetch_places (si usano solo le righe con categoria ospedale)."""
    st = {"stato": "errore", "fonte": FONTE, "categoria": "ospedale", "note": []}
    try:
        fr = FA.freshness(DATI_AL, oggi)
        st.update({k: fr[k] for k in ("dati_al", "eta_giorni", "datata")})
        st["note"].extend(fr["note"])
        uff = load_ricoveri(path, istat)
        st["n_righe_comuni"] = int(len(uff))
        if len(uff) == 0:
            st["stato"] = "vuoto"
            st["n"] = 0
            st["note"].append("nessuna struttura di ricovero nei comuni indicati: non prova l'assenza (l'elenco non include ambulatori e studi)")
            return None, st
        uff, g = geocodifica_con_ripiego(uff, user_agent, cache_dir, geocoder, max_rows)
        st.update(g)
        ov = None
        if overture is not None and len(overture):
            ov = overture[overture["categoria"] == "ospedale"] if "categoria" in overture.columns else overture
        esito, n_non = confronta_overture(uff, ov, max_dist_m, min_sim)
        vc = esito["status"].value_counts().to_dict()
        st["confronto_overture"] = {k: int(vc.get(k, 0)) for k in ESITI}
        st["n_overture_non_abbinati"] = int(n_non)
        st["non_localizzate"] = sorted(set(esito.loc[esito["status"] == "non_localizzato", "nome"]))
        dv = esito[esito["status"] == "da_verificare"]
        st["da_verificare"] = [{"nome": a, "candidato_overture": b, "dist_m": c} for a, b, c in zip(dv["nome"], dv["overture_nome"], dv["dist_m"])]
        if overture is None:
            st["note"].append("confronto con Overture non eseguito: posizioni solo da geocodifica (approssimate)")
        if st["non_localizzate"]:
            st["note"].append(f"{len(st['non_localizzate'])} strutture non localizzate (geocodifica fallita) escluse dal risultato: vedi non_localizzate")
        if st["confronto_overture"]["da_verificare"]:
            st["note"].append("luoghi Overture vicini con nome diverso: controllare a mano (da_verificare)")
        if st.get("metodi_geocodifica", {}).get("via") or st.get("metodi_geocodifica", {}).get("nome"):
            st["note"].append("alcune posizioni sono state trovate con la sola via o con il nome: possono essere sbagliate (geo_metodo)")
        ok = esito[esito["status"] != "non_localizzato"]
        conf = ok["status"].isin(["confermato", "confermato_per_nome"]).values
        fonte = np.where(conf, f"{FONTE} + Overture Maps (posizione)", f"{FONTE} (coordinate da geocodifica, approssimate)")
        pts = gpd.GeoDataFrame({"categoria": "ospedale", "nome": ok["nome"].values, "fonte_dato": fonte, "tipo_struttura": ok["tipo"].values,
                                "esito_confronto": ok["status"].values, "overture_id": ok["overture_id"].values,
                                "geo_metodo": ok["geo_metodo"].values},
                               geometry=gpd.points_from_xy(ok["lon_finale"].astype(float).values, ok["lat_finale"].astype(float).values), crs=4326)
        if zones is not None:
            pts = FA.clip_to_zones(pts, zones, margin_km)
        st["n"] = int(len(pts))
        st["stato"] = "ok" if len(pts) else "vuoto"
        if not len(pts):
            st["note"].append("nessuna struttura nell'area: non prova l'assenza")
        return (pts if len(pts) else None), st
    except Exception as ex:
        st["note"].append(f"{type(ex).__name__}: {ex}")
        return None, st
