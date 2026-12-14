# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Piano delle Processing Unit (PU) e dei passi di risoluzione per le richieste Sentinel della sezione 5e (serie per zona e raster della 7b).

Decisione dell'utente (14/12/2026): la risoluzione dell'NDVI (e dell'albedo Sentinel-2, che viaggia con l'NDVI) resta 10 m. Si riduce solo se la stima supera il tetto di PU
dell'esecuzione: il passo cresce al minimo necessario a stare nel budget, 10, poi 20, poi 30 m. Una zona o un'area che sta nel budget resta a 10 m.

Ordine di priorita dichiarato (le PU si assegnano in questo ordine, il resto va all'NDVI):
  1. serie LST notturna (Sentinel-3), 2. serie LST diurna (Landsat), 3. raster LST (7b), 4. raster NDVI con albedo (7b: l'albedo e la parte economica della richiesta),
  5. serie NDVI per zona, 6. raster NDVI senza albedo.
Le LST restano al passo nativo (30 m Landsat, 100 m SLSTR nelle serie); solo l'NDVI cambia passo. Le richieste gia in cache non costano PU. Il costo e la stima della
documentazione di Copernicus (edh_sentinel.stima_pu), moltiplicata per il fattore adattivo della Quota (PU lette / stimate, mai sotto 1); non e la spesa reale, che si legge
dall'intestazione della risposta. Il piano non fa nessuna richiesta di rete.

Se neppure il passo di 30 m sta nel budget, l'NDVI e pianificato a 30 m e le richieste che non entrano sono saltate dal tetto e dichiarate (stato «saltata» con il motivo):
non c'e un risultato silenzioso. Il piano e nel meta di edh_sentinel.esegui, nel manifest (edh_sentinel.aggiungi_al_manifest) e nel report.
"""
from datetime import date

import edh_sentinel as S
import edh_sentinel_raster as R

ETICHETTE = {"ndvi": "NDVI Sentinel-2", "lst_giorno": "LST diurna Landsat 8-9", "lst_notte": "LST notturna Sentinel-3 SLSTR", "albedo": "Albedo Sentinel-2 (con l'NDVI)"}
PRIORITA = ("serie lst_notte", "serie lst_giorno", "raster lst_notte", "raster lst_giorno", "raster ndvi con albedo", "serie ndvi", "raster ndvi")


def _costo_serie(ind, geoms, epsg, anni_ok, passo, cache_dir, riscarica, scl_valide, oggi, soglie_note):
    """(PU da spendere, numero di richieste di rete, numero di serie in cache) per un indicatore e un passo."""
    tot, n_rete, n_cache = 0.0, 0, 0
    for _zid, geom, _a in geoms:
        pu = S._pu_richiesta(ind, geom, passo)
        for a in anni_ok:
            if soglie_note and S.serie_in_cache(ind, epsg, geom, a, cache_dir, riscarica, scl_valide, oggi, None, passo):
                n_cache += 1
            else:
                tot += pu
                n_rete += 1
    return tot, n_rete, n_cache


def _voce(tipo, ind, passo, base, pu, n_rete, n_cache, nel_budget, residuo, fattore, pu_a_base, res=None, pixel=None, etichetta=None):
    et = etichetta or ETICHETTE.get(ind, ind)
    v = {"priorita": None, "tipo": tipo, "indicatore": ind, "etichetta": et, "passo_m": float(res if res else passo), "passo_richiesto_m": float(passo), "passo_base_m": float(base),
         "pu_stimate": round(float(pu), 2), "pu_con_fattore": round(float(pu) * fattore, 2), "richieste_rete": int(n_rete), "richieste_cache": int(n_cache), "pixel": pixel,
         "esito": "nel_budget" if nel_budget else "oltre_budget", "motivo": ""}
    if passo > base * 1.001:
        v["motivo"] = (f"{et} ({'serie per zona' if tipo == 'serie' else 'raster'}): passo {passo:g} m invece di {base:g} m perche la stima a {base:g} m "
                       f"({pu_a_base * fattore:.0f} PU) supera le PU residue del tetto ({residuo:.0f}); passo minimo che sta nel budget")
    if not nel_budget:
        v["motivo"] = (f"{et} ({'serie per zona' if tipo == 'serie' else 'raster'}): neppure a {passo:g} m la stima ({pu * fattore:.0f} PU) sta nelle PU residue "
                       f"({residuo:.0f}); le richieste che non entrano nel tetto saranno saltate e dichiarate")
    return v


def pianifica(zones, anni=None, indicatori=S.INDICATORI_PREDEFINITI, cache_dir=None, riscarica=False, cliente=None, oggi=None, scl_valide=S.SCL_VALIDE, soglie_ndvi_istogramma=False,
              raster_indicatori=(), con_albedo=False, con_emissivita=False, margine_m=None, raster_anni=None, geometrie=None, pu_max=None):
    """Piano dei passi e delle PU. Ritorna dict:
      passi_serie: {indicatore: passo m} (NDVI 10, 20 o 30; LST invariate); passi_raster: {"ndvi": passo richiesto} per il raster NDVI (con albedo);
      voci: una per elemento del piano, in ordine di priorita (priorita, tipo, indicatore, passo_m, passo_base_m, pu_stimate, pu_con_fattore, richieste_rete, richieste_cache, esito, motivo);
      pu_serie: {indicatore: PU con fattore}; riserva_raster_pu: PU con fattore dei raster (LST, albedo) di priorita maggiore dell'NDVI per zona;
      pu_max, pu_residue_inizio, fattore, righe (testo per il notebook).
    Parametri come edh_sentinel.esegui (serie) e edh_sentinel_raster.prepara (raster_indicatori, con_albedo, con_emissivita, margine_m, raster_anni). cliente: fornisce la Quota condivisa
    (PU gia spese e fattore); senza cliente il budget e pu_max (predefinito PU_MAX_PREDEFINITO)."""
    oggi = oggi or date.today()
    anni = list(anni) if anni else S.anni_predefiniti(oggi)
    indicatori = [i for i in indicatori if i in S.INDICATORI_PREDEFINITI]
    quota = cliente.quota if cliente is not None else None
    tetto = float(pu_max) if pu_max is not None else (quota.pu_max if quota is not None else S.PU_MAX_PREDEFINITO)
    speso = quota.pu_effettive() if quota is not None else 0.0
    fattore = quota.fattore() if quota is not None else 1.0
    residuo = max(tetto - speso, 0.0)
    residuo_inizio = residuo
    epsg, geoms = geometrie if geometrie is not None else S._geometrie_utm(zones)
    voci, passi_serie, passi_raster, pu_serie = [], {}, {}, {}
    riserva_raster = 0.0
    margine_m = R.MARGINE_RASTER_M if margine_m is None else margine_m
    anno_r = R.anno_raster(raster_anni if raster_anni is not None else anni, oggi)
    r_ind = set(raster_indicatori or ())
    if con_albedo:
        r_ind.add("ndvi")
    if con_emissivita:
        r_ind.add("lst_giorno")

    def anni_ok(ind):
        return [a for a in sorted(anni, reverse=True) if a >= S.ANNO_MIN[ind] and a <= oggi.year]

    def blocco_serie(ind, passi):
        """Costi dell'indicatore a ciascuno dei passi: [(passo, PU, n_rete, n_cache)]. Con le soglie NDVI da istogramma la LST diurna non e valutabile in cache: costo pieno."""
        note = not (ind == "lst_giorno" and soglie_ndvi_istogramma)
        out = []
        for p in passi:
            pu, nr, nc = _costo_serie(ind, geoms, epsg, anni_ok(ind), p, cache_dir, riscarica, scl_valide, oggi, note)
            out.append((p, pu, nr, nc))
        return out

    def assegna(costi, base, steppable):
        nonlocal residuo
        sc = [(p, pu) for p, pu, _n, _c in costi]
        passo, ok = S.scegli_passo(sc, residuo, fattore) if steppable else (costi[0][0], costi[0][1] * fattore <= residuo + 1e-9)
        riga = next(c for c in costi if c[0] == passo)
        residuo = max(residuo - riga[1] * fattore, 0.0)
        return passo, ok, riga

    def aggiungi(v, ok=True):
        v["priorita"] = len(voci) + 1
        voci.append(v)

    # 1-2: serie LST (passo nativo)
    for ind in ("lst_notte", "lst_giorno"):
        if ind in indicatori:
            base = S.RISOLUZIONE_M[ind]
            costi = blocco_serie(ind, [base])
            res0 = residuo
            passo, ok, riga = assegna(costi, base, False)
            passi_serie[ind] = passo
            pu_serie[ind] = round(riga[1] * fattore, 3)
            aggiungi(_voce("serie", ind, passo, base, riga[1], riga[2], riga[3], ok, res0, fattore, riga[1]))
    # 3-4: raster LST e raster NDVI con albedo (se previsti)
    def raster_costi(ind, passi):
        out = []
        for p in passi:
            c = R.costo_raster(ind, zones, anno_r, margine_m, p, cache_dir, riscarica, None, oggi, con_albedo, con_emissivita)
            out.append((p, c["pu"], 1 if (c["applicabile"] and not c["in_cache"]) else 0, 1 if c["in_cache"] else 0, c))
        return out

    def blocco_raster(ind, steppable):
        nonlocal riserva_raster, residuo
        base = R.RISOLUZIONE_M[ind]
        passi = list(S.PASSI_NDVI_M) if steppable else [base]
        costi = raster_costi(ind, passi)
        res0 = residuo
        sc = [(p, pu, nr, nc) for p, pu, nr, nc, _c in costi]
        passo, ok, riga = assegna(sc, base, steppable)
        c = next(x[4] for x in costi if x[0] == passo)
        v = _voce("raster", ind, passo, base, riga[1], riga[2], riga[3], ok, res0, fattore, sc[0][1], res=c.get("res"), pixel=c.get("pixel"),
                  etichetta=ETICHETTE["albedo"] if (ind == "ndvi" and con_albedo) else None)
        if ind == "ndvi" and con_albedo:
            v["albedo"] = True
        if not c["applicabile"]:
            v["motivo"] = v["motivo"] or "nessuna richiesta: anno non disponibile o estate non conclusa"
        return passo, v, riga

    for ind in ("lst_notte", "lst_giorno"):
        if ind in r_ind:
            passo, v, riga = blocco_raster(ind, False)
            riserva_raster += riga[1] * fattore
            aggiungi(v)
    if "ndvi" in r_ind and con_albedo:
        passo, v, riga = blocco_raster("ndvi", True)
        passi_raster["ndvi"] = passo
        riserva_raster += riga[1] * fattore
        aggiungi(v)
    # 5: serie NDVI per zona
    if "ndvi" in indicatori:
        base = S.RISOLUZIONE_M["ndvi"]
        costi = blocco_serie("ndvi", list(S.PASSI_NDVI_M))
        res0 = residuo
        passo, ok, riga = assegna(costi, base, True)
        passi_serie["ndvi"] = passo
        pu_serie["ndvi"] = round(riga[1] * fattore, 3)
        aggiungi(_voce("serie", "ndvi", passo, base, riga[1], riga[2], riga[3], ok, res0, fattore, costi[0][1]))
    # 6: raster NDVI senza albedo
    if "ndvi" in r_ind and not con_albedo:
        passo, v, riga = blocco_raster("ndvi", True)
        passi_raster["ndvi"] = passo
        aggiungi(v)
    for ind in S.INDICATORI_PREDEFINITI:
        passi_serie.setdefault(ind, S.RISOLUZIONE_M[ind])
    piano = {"passi_serie": passi_serie, "passi_raster": passi_raster, "voci": voci, "pu_serie": pu_serie, "riserva_raster_pu": round(riserva_raster, 3), "pu_max": tetto,
             "pu_residue_inizio": round(residuo_inizio, 2), "pu_residue_fine_piano": round(residuo, 2), "fattore": round(fattore, 3), "priorita": list(PRIORITA)}
    piano["righe"] = S.riepilogo_passi(piano)
    return piano
