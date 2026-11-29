"""Ospedali e case di cura dall'elenco UFFICIALE del Ministero della Salute, confrontati con Overture Maps Places.

Cosa fa: legge "Strutture di ricovero pubbliche e private attive al 01-10-2026" (data/salute/, scaricato a mano: il sito blocca i download automatici),
tiene le righe dei comuni indicati (codice ISTAT a 6 cifre) e i presidi interni con indirizzo proprio, geocodifica gli indirizzi con edh_facilities.geocode_rows
(solo le righe dei comuni, tetto max_rows), e confronta ogni struttura con i luoghi Overture della categoria ospedale (vicinanza e somiglianza del nome).
Esito per struttura: confermato (posizione Overture adottata), solo_geocodifica (posizione approssimata dichiarata), non_localizzato (scartata e contata).
I luoghi Overture senza corrispondenza NON entrano nel risultato (nello stato: n_overture_non_abbinati): l'elenco ufficiale decide cosa e un ospedale.
Restituisce (GeoDataFrame categoria/nome/fonte_dato EPSG:4326 oppure None, stato) come le altre fonti di edh_facilities.
Cosa NON fa: non scarica il file; non copre ambulatori, studi medici o pronto soccorso senza ricovero (non sono nell'elenco); non e collegato a enrich_zones_open.
Non verificato: soglie di distanza (400 m) e di somiglianza del nome (0,45) sono ipotesi da calibrare su dati reali; la licenza dell'elenco (IODL 2.0 secondo il portale open data) va controllata sul portale.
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


def confronta_overture(ufficiale, overture, max_dist_m=400.0, min_sim=0.45):
    """ufficiale: DataFrame con nome, lat, lon (NaN se non localizzato). overture: GeoDataFrame EPSG:4326 con nome (e overture_id) o None.
    Ritorna (ufficiale con status, lat_finale, lon_finale, overture_id, dist_m, sim; numero di luoghi Overture non abbinati)."""
    ov = overture.reset_index(drop=True) if overture is not None else None
    usati, esiti = set(), []
    for _, r in ufficiale.iterrows():
        e = {"status": "non_localizzato", "lat_finale": np.nan, "lon_finale": np.nan, "overture_id": None, "dist_m": np.nan, "sim": np.nan}
        if pd.notna(r.get("lat")) and pd.notna(r.get("lon")):
            e.update(status="solo_geocodifica", lat_finale=float(r["lat"]), lon_finale=float(r["lon"]))
            best = None
            for i in (range(len(ov)) if ov is not None else []):
                if i in usati:
                    continue
                g = ov.geometry.iloc[i]
                dm = distanza_m(float(r["lat"]), float(r["lon"]), g.y, g.x)
                if dm > max_dist_m:
                    continue
                sim = somiglianza_nome(r["nome"], ov["nome"].iloc[i])
                if sim >= min_sim and (best is None or (sim, -dm) > (best[0], -best[1])):
                    best = (sim, dm, i)
            if best:
                sim, dm, i = best
                usati.add(i)
                g = ov.geometry.iloc[i]
                e.update(status="confermato", lat_finale=g.y, lon_finale=g.x, dist_m=round(dm),
                         sim=round(sim, 2), overture_id=str(ov["overture_id"].iloc[i]) if "overture_id" in ov.columns else None)
        esiti.append(e)
    out = pd.concat([ufficiale.reset_index(drop=True), pd.DataFrame(esiti)], axis=1)
    return out, int((len(ov) if ov is not None else 0) - len(usati))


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
        uff["indirizzo_geo"] = [f"{normalizza_indirizzo(a)}, {c}" for a, c in zip(uff["indirizzo"], uff["cap"])]
        uff, g = FA.geocode_rows(uff, "indirizzo_geo", "comune", user_agent, cache_dir, geocoder, max_rows)
        st.update(g)
        ov = None
        if overture is not None and len(overture):
            ov = overture[overture["categoria"] == "ospedale"] if "categoria" in overture.columns else overture
        esito, n_non = confronta_overture(uff, ov, max_dist_m, min_sim)
        vc = esito["status"].value_counts().to_dict()
        st["confronto_overture"] = {k: int(vc.get(k, 0)) for k in ("confermato", "solo_geocodifica", "non_localizzato")}
        st["n_overture_non_abbinati"] = int(n_non)
        if overture is None:
            st["note"].append("confronto con Overture non eseguito: posizioni solo da geocodifica (approssimate)")
        ok = esito[esito["status"] != "non_localizzato"]
        if st["confronto_overture"]["non_localizzato"]:
            st["note"].append(f"{st['confronto_overture']['non_localizzato']} strutture non localizzate (geocodifica fallita) escluse dal risultato")
        fonte = np.where(ok["status"] == "confermato", f"{FONTE} + Overture Maps (posizione)", f"{FONTE} (coordinate da geocodifica, approssimate)")
        pts = gpd.GeoDataFrame({"categoria": "ospedale", "nome": ok["nome"].values, "fonte_dato": fonte, "tipo_struttura": ok["tipo"].values,
                                "esito_confronto": ok["status"].values, "overture_id": ok["overture_id"].values},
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
