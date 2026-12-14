# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Suddivisione in tessere delle richieste a OpenStreetMap (Overpass) per le aree grandi. Nessuna rete: solo geometria e un esecutore generico.

Prima (fino al 14/12/2026) un rettangolo (zone piu margine) oltre OSM_MAX_AREA_KM2 fermava la pipeline con un errore. Ora:
- un rettangolo entro il limite e una sola richiesta, come prima (stessa chiave di cache);
- oltre il limite si divide in tessere di una griglia FISSA (ancorata a 0 gradi, passo = min(LATO_TESSERA_KM, radice di OSM_MAX_AREA_KM2) in gradi, uguale in latitudine e
  longitudine: area di una tessera <= OSM_MAX_AREA_KM2 e lato <= 15 km, circa 170 km2 a 41 gradi di latitudine); la griglia fissa fa riusare la cache di una tessera anche quando
  cambiano area o zone;
- si interrogano solo le tessere che toccano le zone allargate del margine di ricerca (zone sparse: non l'intero rettangolo); una tessera alla volta, con pausa tra le richieste
  di rete (nessuna pausa dopo una risposta da cache);
- il numero di tessere e limitato da OSM_MAX_TESSERE (40 di norma): oltre il tetto si interrogano le tessere con piu superficie di zona e le altre sono dichiarate mancanti
  con un messaggio e la stima del tempo (non si interrompe la pipeline);
- una tessera che fallisce non ferma le altre: finisce in `tessere_mancanti` e l'esito e `parziale`.
Il risultato di ogni tessera e unito dal chiamante, eliminando i duplicati per id OSM (un elemento puo stare in piu tessere: il confine e condiviso)."""
import math
import time

LATO_TESSERA_KM = 15.0          # lato massimo di una tessera (km)
MAX_TESSERE = 40                # tetto di tessere interrogate per richiesta
PAUSA_S = 2.0                   # pausa tra due richieste di rete (s)
SECONDI_PER_RICHIESTA = 20.0    # stima prudente del tempo di una richiesta Overpass di una tessera (s), pausa esclusa
KM_PER_GRADO = 111.32


def passo_gradi(max_area_km2, lato_km=LATO_TESSERA_KM):
    """Passo della griglia fissa in gradi: lato = min(lato_km, radice di max_area_km2); area di una tessera <= max_area_km2."""
    lato = min(float(lato_km), math.sqrt(max(float(max_area_km2), 1.0)))
    return lato / KM_PER_GRADO


def indici_tessere(bbox_swne, passo):
    """Tessere (i, j) della griglia fissa che coprono il rettangolo (sud, ovest, nord, est)."""
    s, w, n, e = (float(v) for v in bbox_swne)
    i0, i1 = int(math.floor(s / passo + 1e-9)), int(math.floor(n / passo - 1e-9))
    j0, j1 = int(math.floor(w / passo + 1e-9)), int(math.floor(e / passo - 1e-9))
    return [(i, j) for i in range(i0, max(i0, i1) + 1) for j in range(j0, max(j0, j1) + 1)]


def bbox_tessera(ij, passo):
    """(sud, ovest, nord, est) della tessera (i, j)."""
    i, j = ij
    return (round(i * passo, 6), round(j * passo, 6), round((i + 1) * passo, 6), round((j + 1) * passo, 6))


def area_km2(bbox_swne):
    s, w, n, e = bbox_swne
    return abs(n - s) * KM_PER_GRADO * abs(e - w) * KM_PER_GRADO * math.cos(math.radians((s + n) / 2.0))


def stima_secondi(n_rete, pausa=PAUSA_S, secondi_richiesta=SECONDI_PER_RICHIESTA):
    return float(n_rete) * (float(secondi_richiesta) + float(pausa))


def _minuti(s):
    return f"{s / 60.0:.0f} min" if s >= 90 else f"{s:.0f} s"


def _zone_allargate(zones, margin_km):
    """Poligono delle zone allargato del margine (EPSG:4326), o None se non calcolabile."""
    try:
        import edh_margini as MG
        z = zones.to_crs(zones.estimate_utm_crs())
        u = z.geometry.buffer(MG.metri(margin_km)).union_all()
        import geopandas as gpd
        return gpd.GeoSeries([u], crs=z.crs).to_crs(4326).iloc[0]
    except Exception:
        return None


def piano(zones, bbox_swne, margin_km, max_area_km2, max_tessere=MAX_TESSERE, lato_km=LATO_TESSERA_KM):
    """Piano delle tessere per un rettangolo oltre il limite. Ritorna un dict:
    passo_gradi, lato_km, max_area_km2, max_tessere, tessere_nel_riquadro (tutte), tessere_vicine (quelle che toccano le zone allargate), tessere (le interrogate: al massimo
    max_tessere, quelle con piu superficie di zona), tessere_oltre_tetto, ognuna {idx, bbox_swne}; avvisi (testi)."""
    from shapely.geometry import box
    passo = passo_gradi(max_area_km2, lato_km)
    tutte = indici_tessere(bbox_swne, passo)
    zona = _zone_allargate(zones, margin_km)
    sovrapp = {}
    for ij in tutte:
        b = bbox_tessera(ij, passo)
        if zona is None:
            sovrapp[ij] = 1.0
            continue
        sovrapp[ij] = float(zona.intersection(box(b[1], b[0], b[3], b[2])).area) if zona.intersects(box(b[1], b[0], b[3], b[2])) else 0.0
    vicine = [ij for ij in tutte if sovrapp[ij] > 0.0] or list(tutte)
    oltre = []
    scelte = list(vicine)
    if len(vicine) > int(max_tessere):
        ordine = sorted(vicine, key=lambda ij: (-sovrapp[ij], ij))
        scelte = sorted(ordine[:int(max_tessere)])
        oltre = sorted(ordine[int(max_tessere):])
    voce = lambda ij: {"idx": [int(ij[0]), int(ij[1])], "bbox_swne": list(bbox_tessera(ij, passo))}
    p = {"passo_gradi": round(passo, 6), "lato_km": round(min(float(lato_km), math.sqrt(float(max_area_km2))), 2), "max_area_km2": float(max_area_km2),
         "max_tessere": int(max_tessere), "tessere_nel_riquadro": len(tutte), "tessere_vicine": len(vicine),
         "tessere": [voce(ij) for ij in scelte], "tessere_oltre_tetto": [voce(ij) for ij in oltre], "avvisi": []}
    if oltre:
        p["avvisi"].append(f"L'area richiede {len(vicine)} tessere OpenStreetMap, oltre il tetto di {int(max_tessere)} (OSM_MAX_TESSERE): si interrogano le {len(scelte)} "
                           f"con piu superficie di zona, le altre {len(oltre)} mancano e i conteggi OpenStreetMap vi sono sottostimati. Alza OSM_MAX_TESSERE (stima circa "
                           f"{_minuti(stima_secondi(len(vicine)))} per {len(vicine)} tessere) o riduci l'area.")
    return p


def esegui(p, scarica_tessera, pausa=PAUSA_S, sleep=time.sleep, stampa=True):
    """Interroga le tessere del piano una alla volta. scarica_tessera(bbox_swne) -> (risultato, da_rete: bool); un'eccezione marca la tessera come mancante e si prosegue.
    Pausa tra le richieste di rete (non dopo una risposta da cache e non dopo l'ultima tessera). Ritorna (risultati, riepilogo): risultati = [(idx, risultato)] delle tessere
    ottenute; riepilogo (JSON): suddivisa, tessere_*, tessere_mancanti [{idx, bbox_swne, motivo}], parziale, stima_s, avvisi."""
    risultati, mancanti = [], []
    n_rete = n_cache = 0
    tess = p["tessere"]
    for k, t in enumerate(tess):
        try:
            ris, da_rete = scarica_tessera(tuple(t["bbox_swne"]))
        except Exception as ex:
            mancanti.append({"idx": t["idx"], "bbox_swne": t["bbox_swne"], "motivo": f"{type(ex).__name__}: {ex}"[:300]})
            da_rete = True       # un tentativo fallito ha comunque contattato il servizio: pausa prima della successiva
            ris = None
        else:
            risultati.append((tuple(t["idx"]), ris))
            if da_rete:
                n_rete += 1
            else:
                n_cache += 1
        if da_rete and k + 1 < len(tess):
            sleep(float(pausa))
    for t in p["tessere_oltre_tetto"]:
        mancanti.append({"idx": t["idx"], "bbox_swne": t["bbox_swne"], "motivo": f"oltre il tetto di {p['max_tessere']} tessere (OSM_MAX_TESSERE)"})
    avvisi = list(p["avvisi"])
    falliti = [m for m in mancanti if not m["motivo"].startswith("oltre il tetto")]
    if falliti:
        avvisi.append(f"{len(falliti)} tessere OpenStreetMap su {len(tess)} non ottenute ({falliti[0]['motivo']}): esito parziale, i conteggi OpenStreetMap delle aree mancanti sono sottostimati.")
    riep = {"suddivisa": True, "passo_gradi": p["passo_gradi"], "lato_km": p["lato_km"], "max_area_km2": p["max_area_km2"], "max_tessere": p["max_tessere"],
            "tessere_nel_riquadro": p["tessere_nel_riquadro"], "tessere_vicine": p["tessere_vicine"], "tessere_interrogate": len(tess),
            "tessere_da_rete": n_rete, "tessere_da_cache": n_cache, "tessere_ottenute": n_rete + n_cache, "tessere_mancanti": mancanti,
            "parziale": bool(mancanti), "stima_s": round(stima_secondi(max(len(tess) - n_cache, 0), pausa)), "avvisi": avvisi}
    if stampa:
        print(f"OpenStreetMap a tessere: {len(tess)} interrogate (di {p['tessere_vicine']} vicine alle zone, {p['tessere_nel_riquadro']} nel riquadro), "
              f"da cache {n_cache}, da rete {n_rete}, mancanti {len(mancanti)}", flush=True)
    return risultati, riep


def avviso_iniziale(p, in_cache=0, pausa=PAUSA_S, ambito="OpenStreetMap"):
    """Testo di avvio: tessere, passo e stima del tempo per le tessere non in cache."""
    n = len(p["tessere"])
    da_fare = max(n - int(in_cache), 0)
    return (f"{ambito}: riquadro oltre {p['max_area_km2']:.0f} km2, suddiviso in tessere di circa {p['lato_km']:g} km; {n} da interrogare "
            f"({p['tessere_vicine']} toccano le zone, {p['tessere_nel_riquadro']} nel riquadro), {in_cache} gia in cache; tempo stimato "
            f"{_minuti(stima_secondi(da_fare, pausa))} (circa {SECONDI_PER_RICHIESTA:.0f} s a richiesta piu {pausa:g} s di pausa).")
