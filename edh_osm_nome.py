# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Ripiego «ricerca per nome su OpenStreetMap» per le strutture dell'elenco del Ministero della Salute che restano senza posizione (edh_salute).

Perché: nel run reale di Roma due strutture dell'elenco (CASA DI CURA VILLA DEL ROSARIO, I.D.I. FONDAZIONE LUIGI MARIA MONTI) non sono state trovate né dalla
geocodifica degli indirizzi né da Overture. Le strutture sanitarie OSM non sono nella cache della mobilità (che scarica strade, sosta, taxi, ricarica e TPL):
qui c'è una richiesta Overpass piccola e dedicata, nel riquadro delle zone con il margine unico MARGINE_RICERCA_KM:
    nwr["amenity"~"^(hospital|clinic)$"] e nwr["healthcare"~"^(hospital|clinic|centre)$"], out center tags.
La risposta passa dalla cache dei servizi (edh_cache_servizi, servizio «overpass», scadenza 30 giorni, RISCARICA), dagli specchi OVERPASS_MIRRORS provati in
ordine e dal limite d'area di edh_osm_guard (OSM_MAX_AREA_KM2): un riquadro piu grande si divide in tessere (edh_osm_tessere, dal 14/12/2026), non e piu rifiutato.

Regole di abbinamento (abbina):
- nome normalizzato (normalizza_nome): minuscole, senza accenti e punteggiatura, sigle puntate unite (I.D.I. -> idi), senza parole generiche
  (casa di cura, ospedale, policlinico, fondazione, s.p.a., srl, ...);
- somiglianza token_set_ratio (rapidfuzz se installato, altrimenti un equivalente con difflib) >= soglia (SOGLIA_NOME, 0-100), confrontando name,
  official_name, alt_name e short_name dell'elemento OSM; con una sola parola in comune si usa token_sort_ratio (più severo: token_set_ratio darebbe 100
  a ogni nome contenuto nell'altro, per esempio «Villa» o la sola sigla «IDI»);
- stesso comune: se l'elemento ha addr:city diverso dal comune della riga è scartato; senza addr:city resta valido (il riquadro è quello delle zone);
- CAP: se riga ed elemento hanno entrambi il CAP e sono diversi l'elemento è scartato;
- se la riga ha una posizione parziale dalla geocodifica (sola via), l'elemento deve stare entro DISTANZA_MAX_M da quella posizione;
- più candidati: si prende il migliore solo se distacca il secondo di almeno DISTACCO (punti di somiglianza); elementi entro RAGGIO_STESSO_LUOGO_M
  dal migliore sono lo stesso luogo (nodo e area della stessa struttura) e non contano come concorrenti; altrimenti la riga resta non abbinata (ambiguo);
- un elemento OSM serve una sola riga.
Le posizioni trovate così sono «da verificare» (metodo di localizzazione osm_nome): report e mappe le distinguono.
Cosa NON fa: non controlla il confine comunale (il servizio ISTAT non dà la geometria dei comuni: vale addr:city se presente); non corregge strutture già
localizzate da indirizzo completo o da Overture. Non provato con il servizio Overpass reale: test con risposte simulate.
"""
import difflib
import math
import re
import unicodedata

import pandas as pd

import edh_cache_servizi as CS
import edh_margini as MG

SOGLIA_NOME = 85.0            # somiglianza minima (0-100)
DISTANZA_MAX_M = 500.0        # distanza massima dalla posizione parziale (sola via)
DISTACCO = 5.0                # il migliore deve superare il secondo di almeno questi punti
RAGGIO_STESSO_LUOGO_M = 150.0  # candidati entro questo raggio dal migliore = stesso luogo
TIMEOUT_S = 60
FONTE = "OpenStreetMap contributors (ODbL), via Overpass API: ricerca per nome delle strutture sanitarie"
GENERICHE_FRASI = ("casa di cura", "casa cura", "s p a", "s r l")
GENERICHE = {"ospedale", "ospedali", "policlinico", "fondazione", "spa", "srl", "clinica", "presidio", "ospedaliero", "ospedaliera", "azienda",
             "struttura", "polo", "irccs", "di", "del", "della", "dello", "dell", "dei", "degli", "delle", "e", "ed", "il", "la", "lo", "le", "i", "gli", "l", "d"}
TAG_NOMI = ("name", "official_name", "alt_name", "short_name", "name:it")

try:                                         # facoltativo: se manca si usa difflib
    from rapidfuzz import fuzz as _fuzz
except Exception:                            # pragma: no cover - dipende dall'ambiente
    _fuzz = None


def _ascii(s):
    return unicodedata.normalize("NFKD", "" if s is None or (isinstance(s, float) and s != s) else str(s)).encode("ascii", "ignore").decode().lower()


def normalizza_nome(nome):
    """Nome per il confronto: minuscole, senza accenti, sigle puntate unite (I.D.I. -> idi, S.p.A. -> spa), senza punteggiatura né parole generiche."""
    s = _ascii(nome).replace("`", "'").replace("\u2019", "'")
    s = re.sub(r"\b(?:[a-z]\.\s?){2,}", lambda m: re.sub(r"[.\s]", "", m.group(0)) + " ", s)   # sigle puntate
    s = re.sub(r"[^a-z0-9]+", " ", s)
    s = f" {s} "
    for f in GENERICHE_FRASI:
        s = s.replace(f" {f} ", " ")
    return " ".join(t for t in s.split() if t not in GENERICHE)


def _token_set_ratio_difflib(a, b):
    """Equivalente di rapidfuzz token_set_ratio con difflib (0-100)."""
    ta, tb = set(a.split()), set(b.split())
    if not ta or not tb:
        return 0.0
    inter = " ".join(sorted(ta & tb))
    ra = " ".join(sorted(ta - tb))
    rb = " ".join(sorted(tb - ta))
    s1 = (inter + " " + ra).strip()
    s2 = (inter + " " + rb).strip()
    r = lambda x, y: 100.0 * difflib.SequenceMatcher(None, x, y).ratio()
    cand = [r(s1, s2)]
    if inter:
        cand += [r(inter, s1), r(inter, s2)]
    return max(cand)


def somiglianza(a, b):
    """Somiglianza 0-100 tra due nomi già normalizzati o grezzi (token_set_ratio)."""
    na, nb = normalizza_nome(a), normalizza_nome(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 100.0
    if len(set(na.split()) & set(nb.split())) < 2:
        # una sola parola in comune: token_set_ratio darebbe 100 a ogni nome contenuto nell'altro («Villa» in «Villa del Rosario»,
        # «IDI» in «IDI Luigi Maria Monti»); si usa il confronto delle parole ordinate (token_sort_ratio), più severo
        if _fuzz is not None:
            return float(_fuzz.token_sort_ratio(na, nb))
        return 100.0 * difflib.SequenceMatcher(None, " ".join(sorted(na.split())), " ".join(sorted(nb.split()))).ratio()
    if _fuzz is not None:
        return float(_fuzz.token_set_ratio(na, nb))
    return _token_set_ratio_difflib(na, nb)


def motore():
    return "rapidfuzz.token_set_ratio" if _fuzz is not None else "difflib (equivalente di token_set_ratio)"


def distanza_m(lat1, lon1, lat2, lon2):
    p = math.pi / 180
    a = math.sin((lat2 - lat1) * p / 2) ** 2 + math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lon2 - lon1) * p / 2) ** 2
    return 12742000 * math.asin(math.sqrt(a))


# ---------------------------------------------------------------- Overpass
def query(bbox_swne, timeout=TIMEOUT_S):
    s, w, n, e = (round(float(v), 6) for v in bbox_swne)
    b = f"({s},{w},{n},{e})"
    return (f"[out:json][timeout:{int(timeout)}];("
            f'nwr["amenity"~"^(hospital|clinic)$"]{b};'
            f'nwr["healthcare"~"^(hospital|clinic|centre)$"]{b};'
            ");out center tags;")


def parse(data):
    """DataFrame osm_id, nomi (lista), nome, lat, lon, citta, cap, via dagli elementi Overpass (nodi: lat/lon; vie e relazioni: center)."""
    righe, visti = [], set()
    for el in (data or {}).get("elements", []):
        key = (el.get("type"), el.get("id"))
        if key in visti:
            continue
        lat = el.get("lat", (el.get("center") or {}).get("lat"))
        lon = el.get("lon", (el.get("center") or {}).get("lon"))
        tags = el.get("tags") or {}
        nomi = [tags[k] for k in TAG_NOMI if tags.get(k)]
        if lat is None or lon is None or not nomi:
            continue
        visti.add(key)
        righe.append(dict(osm_id=f"{key[0]}/{key[1]}", nomi=nomi, nome=nomi[0], lat=float(lat), lon=float(lon),
                          citta=tags.get("addr:city"), cap=tags.get("addr:postcode"), via=tags.get("addr:street")))
    return pd.DataFrame(righe, columns=["osm_id", "nomi", "nome", "lat", "lon", "citta", "cap", "via"])


def scarica(zones, margin_km=None, cache_dir=None, urls=None, session=None, timeout=TIMEOUT_S, retries=2, pause=5.0, max_area_km2=None,
            riscarica=None, user_agent=None, max_tessere=None, pausa_tessere=None, sleep=None):
    """(DataFrame delle strutture sanitarie OSM con nome, info). Riquadro delle zone con il margine unico; cache «overpass» di edh_cache_servizi;
    specchi provati in ordine (urls; None = edh_open_data.OVERPASS_URLS). Un riquadro oltre max_area_km2 (None = OSM_MAX_AREA_KM2 impostato da edh_osm_guard.apply)
    non e piu rifiutato: si divide in tessere (edh_osm_tessere: solo quelle che toccano le zone, al massimo max_tessere, pausa tra le richieste, cache per tessera,
    deduplica per id OSM, tessera fallita = esito parziale in info['tessere'])."""
    import time
    import edh_osm_guard as G
    import edh_osm_tessere as OT
    import edh_open_data as O
    bbox = MG.bbox_swne(zones, margin_km)
    area = G.bbox_area_km2(*bbox)
    lim = G.CONFIG["max_area_km2"] if max_area_km2 is None else float(max_area_km2)
    mt = G.CONFIG["max_tessere"] if max_tessere is None else int(max_tessere)
    if pausa_tessere is None:
        pausa_tessere = G.CONFIG["pausa_s"]
    urls = tuple(urls) if urls else tuple(O.OVERPASS_URLS)

    def _una(bb):
        """(DataFrame, risposta, da_rete, url) per un riquadro: cache oppure rete."""
        q = query(bb, timeout)
        usato = {}

        def _rete():
            import requests
            s = session
            if s is None:
                s = requests.Session()
                if user_agent:
                    s.headers["User-Agent"] = user_agent
            last = None
            for tentativo in range(max(1, int(retries))):
                for url in urls:
                    try:
                        r = s.post(url, data={"data": q}, timeout=timeout + 30)
                    except Exception as ex:
                        last = f"{type(ex).__name__}: {ex}"
                        continue
                    if r.status_code == 200:
                        try:
                            d = r.json()
                        except ValueError as ex:
                            last = f"risposta non JSON: {ex}"
                            continue
                        usato["url"] = url
                        return d
                    last = f"HTTP {r.status_code} da {url}"
                    if r.status_code not in (429, 502, 503, 504):
                        raise RuntimeError(f"Overpass ha risposto {r.status_code} ({url})")
                if tentativo + 1 < retries:
                    time.sleep(pause * (tentativo + 1))
            raise RuntimeError(f"Overpass non raggiungibile ({len(urls)} specchi, {retries} tentativi): {last}")

        data = CS.ottieni_json("overpass", CS.chiave("sanita_per_nome", [round(float(v), 5) for v in bb]), _rete, cache_dir=cache_dir,
                               riscarica=riscarica, url=urls[0])
        return parse(data), data, "url" in usato, usato.get("url")

    if area <= lim:
        df, data, da_rete, url = _una(bbox)
        info = dict(riquadro_swne=[round(float(v), 5) for v in bbox], riquadro_km2=round(area, 1), n_elementi=int(len(df)),
                    url=url, da_cache=not da_rete, osm_base=((data or {}).get("osm3s") or {}).get("timestamp_osm_base"), tessere=None)
        return df, info

    p = OT.piano(zones, bbox, MG.risolvi(margin_km), lim, mt)
    print(f"Ricerca per nome su OpenStreetMap: riquadro di {area:.0f} km2 (> {lim:.0f} km2). " + OT.avviso_iniziale(p, 0, pausa_tessere,
                                                                                                               "Tessere"), flush=True)
    parti, basi, urls_usati = [], [], []

    def _tessera(bb):
        df, data, da_rete, url = _una(bb)
        parti.append(df)
        b = ((data or {}).get("osm3s") or {}).get("timestamp_osm_base")
        if b:
            basi.append(b)
        if url:
            urls_usati.append(url)
        return len(df), da_rete

    _, riep = OT.esegui(p, _tessera, pausa=pausa_tessere, sleep=sleep or time.sleep)
    cols = ["osm_id", "nomi", "nome", "lat", "lon", "citta", "cap", "via"]
    piene = [d for d in parti if len(d)]
    df = pd.concat(piene, ignore_index=True).drop_duplicates(subset="osm_id", keep="first").reset_index(drop=True) if piene else pd.DataFrame(columns=cols)
    riep["rettangolo_km2"] = round(area, 1)
    riep["elementi"] = int(len(df))
    riep["elementi_duplicati_scartati"] = int(sum(len(d) for d in parti) - len(df))
    info = dict(riquadro_swne=[round(float(v), 5) for v in bbox], riquadro_km2=round(area, 1), n_elementi=int(len(df)), url=(urls_usati[-1] if urls_usati else None),
                da_cache=riep["tessere_da_rete"] == 0 and riep["tessere_ottenute"] > 0, osm_base=(max(basi) if basi else None), tessere=riep)
    if riep["tessere_ottenute"] == 0:
        raise RuntimeError("Overpass: nessuna tessera ottenuta (" + "; ".join(m["motivo"] for m in riep["tessere_mancanti"][:3]) + ")")
    return df, info


# ---------------------------------------------------------------- abbinamento
def _stesso_comune(a, b):
    na, nb = _ascii(a).strip(), _ascii(b).strip()
    return (not na) or (not nb) or re.sub(r"[^a-z]", "", na) == re.sub(r"[^a-z]", "", nb)


def _cap(x):
    s = re.sub(r"\D", "", _ascii(x))
    return s if len(s) == 5 else ""


def abbina_riga(nome, comune, cap, lat_rif, lon_rif, osm, soglia=SOGLIA_NOME, distanza_max_m=DISTANZA_MAX_M, distacco=DISTACCO, usati=(),
                raggio_stesso_m=RAGGIO_STESSO_LUOGO_M):
    """Esito per una riga: dict(esito, osm_id, osm_nome, sim, dist_m, lat, lon, motivo). esito: abbinato, ambiguo, lontano, comune_diverso, non_trovato."""
    vuoto = dict(osm_id=None, osm_nome=None, sim=None, dist_m=None, lat=None, lon=None)
    if osm is None or not len(osm):
        return dict(vuoto, esito="non_trovato", motivo="nessuna struttura OSM con nome nel riquadro")
    rif = lat_rif is not None and lon_rif is not None and not pd.isna(lat_rif) and not pd.isna(lon_rif)
    cap_r = _cap(cap)
    simili, scarti = [], {"comune_diverso": 0, "lontano": 0, "cap_diverso": 0, "usato": 0}
    for r in osm.itertuples(index=False):
        sim = max(somiglianza(nome, n) for n in r.nomi)
        if sim < soglia:
            continue
        d = distanza_m(float(lat_rif), float(lon_rif), r.lat, r.lon) if rif else None
        if not _stesso_comune(comune, r.citta):
            scarti["comune_diverso"] += 1
            continue
        if cap_r and _cap(r.cap) and _cap(r.cap) != cap_r:
            scarti["cap_diverso"] += 1
            continue
        if rif and d > distanza_max_m:
            scarti["lontano"] += 1
            continue
        if r.osm_id in usati:
            scarti["usato"] += 1
            continue
        simili.append((sim, r, d))
    if not simili:
        if scarti["comune_diverso"]:
            return dict(vuoto, esito="comune_diverso", motivo=f"{scarti['comune_diverso']} candidati con nome simile in un altro comune (addr:city)")
        if scarti["lontano"]:
            return dict(vuoto, esito="lontano", motivo=f"{scarti['lontano']} candidati con nome simile oltre {distanza_max_m:.0f} m dalla posizione della via")
        if scarti["cap_diverso"]:
            return dict(vuoto, esito="comune_diverso", motivo=f"{scarti['cap_diverso']} candidati con nome simile e CAP diverso")
        if scarti["usato"]:
            return dict(vuoto, esito="ambiguo", motivo="candidato già abbinato a un'altra riga dell'elenco")
        return dict(vuoto, esito="non_trovato", motivo=f"nessun nome OSM con somiglianza >= {soglia:.0f}")
    simili.sort(key=lambda x: (-x[0], x[2] if x[2] is not None else 0.0))
    best = simili[0]
    concorrenti = [c for c in simili[1:] if distanza_m(best[1].lat, best[1].lon, c[1].lat, c[1].lon) > raggio_stesso_m]
    if concorrenti and best[0] - concorrenti[0][0] < max(float(distacco), 1e-9):   # pari merito: sempre ambiguo
        return dict(vuoto, esito="ambiguo", motivo=f"{1 + len(concorrenti)} candidati distinti con somiglianza vicina "
                                                  f"({best[0]:.0f} e {concorrenti[0][0]:.0f}: distacco < {distacco:.0f})")
    sim, r, d = best
    return dict(esito="abbinato", osm_id=r.osm_id, osm_nome=r.nome, sim=round(float(sim), 1), dist_m=(None if d is None else round(d)),
                lat=r.lat, lon=r.lon, motivo=("entro " + f"{distanza_max_m:.0f} m dalla via" if rif else "solo per nome (nessuna posizione di riferimento)"))


def abbina(righe, osm, soglia=SOGLIA_NOME, distanza_max_m=DISTANZA_MAX_M, distacco=DISTACCO):
    """righe: DataFrame con nome, comune, cap e (facoltative) lat_rif, lon_rif. Ritorna DataFrame (stesso indice) con le colonne di abbina_riga.
    Un elemento OSM serve una sola riga (la prima nell'ordine)."""
    out, usati = [], set()
    for idx, r in righe.iterrows():
        e = abbina_riga(r.get("nome"), r.get("comune"), r.get("cap"), r.get("lat_rif"), r.get("lon_rif"), osm, soglia, distanza_max_m, distacco, usati)
        if e["esito"] == "abbinato":
            usati.add(e["osm_id"])
        out.append(pd.Series(e, name=idx))
    cols = ["esito", "osm_id", "osm_nome", "sim", "dist_m", "lat", "lon", "motivo"]
    return pd.DataFrame(out, columns=cols) if out else pd.DataFrame(columns=cols)
