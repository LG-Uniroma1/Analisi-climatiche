# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Celle di solo download del notebook: «6-1 Scarica i dati del modello» e «13-1 Scarica i dati ERA5».

Scaricano in cache SOLO quanto manca, con lo STESSO piano, le stesse variabili, la stessa area e gli stessi periodi che userebbero poi la sezione 6
(modello a griglia fine e radiazione a griglia standard, storico e futuro) e la sezione 13 (storico del modello e ERA5): riusano edh_cache.extract con
solo_scarico=True, cioe lo stesso piano (edh_cache.piano) e gli stessi download a blocchi (edh_cache._scarica_blocchi, in parallelo come PARALLELO_DOWNLOAD),
ma senza costruire viste, senza leggere i dati e senza calcolare nulla: la RAM resta quella dei soli blocchi in transito.
- Riavviabili: ogni file annuale e scritto in modo atomico (file temporaneo e rinomina), quindi una interruzione (Ctrl+C, runtime fermato) lascia in cache solo
  anni completi; alla ripartenza il piano salta quanto c'e gia e scarica il resto (anche le sole celle mancanti di un anno).
- Con CACHE_SU_DRIVE ogni file annuale e messo in coda per la copia su Drive appena scritto (edh_cache_drive.notifica): il download non aspetta la copia.
- Avanzamento a video (edh_avanzamento): anni completati su totali per blocco, MB, velocita media, tempo residuo dalla media degli anni gia completati, percentuale, totale.
Nessun risultato scientifico cambia: sono gli stessi file che la sezione 6 (o 13) avrebbe scaricato da sola; la sezione 6 con tutto in cache non fa alcun download.
"""
import os
import time

import edh_avanzamento as AV
import edh_cache as K
import edh_cache_drive as DRV
import edh_climate as E


def _verifica_cache_attiva():
    if E.extract is not K.extract:
        raise RuntimeError("La cache per anno non e attiva (edh_cache.apply() non e stato eseguito): esegui prima la cella 1b e la cella 2.")


def piano_modello(zones, hist_window, fut_window, pad_cells=1, with_radiation=False, cache_dir="/content/edh_cache", today=None, buffer_km=1.0, id_col="name"):
    """Piano del download della sezione 6 senza scaricare nulla. Ritorna dict(bbox, windows, blocchi, anni_da_scaricare); ogni blocco ha esperimento, modo,
    start, end, cache_dir, anni, anni_da_scaricare e (per la radiazione) la lista di variabili. Stessi passaggi di run_pipeline/run_climate."""
    import edh_contract as C
    import edh_pipeline as P
    import edh_radiation as R
    import edh_risk_norm as N
    zone = P.prepare_zones(zones, id_col=id_col, buffer_km=buffer_km)
    C.check_zones(zone)
    windows, info = N.make_windows(hist_window, fut_window, today=today)
    bbox = C.extraction_bbox(zone, pad_cells=pad_cells, res_deg=E.RES_DEG["timeseries"])
    radice = K.radice(cache_dir)
    blocchi = []
    for esp, (a0, a1) in zip(("historical", "SSP3-7.0"), windows):
        blocchi.append(dict(esperimento=esp, modo="auto", variabili=None, start=f"{a0}-01-01", end=f"{a1}-12-31", cache_dir=cache_dir, cartella_piano=radice, standard=False))
    if with_radiation:
        for esp, (a0, a1) in zip(("historical", "SSP3-7.0"), windows):
            blocchi.append(dict(esperimento=esp, modo="standard", variabili=list(R.STD_WANTED), start=f"{a0}-01-01", end=f"{a1}-12-31",
                                cache_dir=cache_dir, cartella_piano=radice, standard=True))
    for b in blocchi:
        p = K.piano(b["esperimento"], bbox, b["variabili"], b["start"], b["end"], b["modo"], b["cartella_piano"])
        b["anni"] = len(p["per_anno"])
        b["anni_da_scaricare"] = int(p["anni_da_scaricare"])
        b["griglia"] = p["griglia"]
    return dict(bbox=bbox, windows=windows, blocchi=blocchi, anni_da_scaricare=sum(b["anni_da_scaricare"] for b in blocchi), info=info)


def _chiudi_drive(cache_dir, stampa):
    try:
        DRV.dopo_download(K.radice(cache_dir), stampa)
    except Exception:
        pass


def _avanzamento(av, anni, interattivo, intervallo_s, out):
    return av if av is not None else AV.Avanzamento(anni_totali=anni, interattivo=interattivo, intervallo_s=intervallo_s, out=out)


def scarica_modello(zones, hist_window, fut_window, pad_cells=1, with_radiation=False, token=None, cache_dir="/content/edh_cache", stampa=True,
                    interattivo=None, intervallo_s=30.0, out=None, av=None, today=None, buffer_km=1.0, ds_hist=None, ds_fut=None, ds_std_hist=None, ds_std_fut=None,
                    parallelo=None):
    """Cella 6-1: scarica solo quanto manca per la sezione 6 (modello a griglia fine e, con with_radiation, radiazione a griglia standard; storico e futuro).
    Ritorna dict(anni, mb, secondi, blocchi, gia_in_cache). Con tutto in cache non scarica nulla e lo dice. Ctrl+C: quanto e scritto resta, si rilancia la cella."""
    _verifica_cache_attiva()
    t0 = time.monotonic()
    pm = piano_modello(zones, hist_window, fut_window, pad_cells, with_radiation, cache_dir, today=today, buffer_km=buffer_km)
    bbox = pm["bbox"]
    da_scaricare = pm["anni_da_scaricare"]
    if stampa:
        print("[scarico] piano: " + "; ".join(f"{b['esperimento']} {b['griglia']} {b['start'][:4]}-{b['end'][:4]}: {b['anni_da_scaricare']}/{b['anni']} anni da scaricare" for b in pm["blocchi"]), flush=True)
    av = _avanzamento(av, da_scaricare, interattivo, intervallo_s, out)
    ds_per = {("historical", False): ds_hist, ("SSP3-7.0", False): ds_fut, ("historical", True): ds_std_hist, ("SSP3-7.0", True): ds_std_fut}
    try:
        with K.con_avanzamento(av):
            for b in pm["blocchi"]:
                ds = ds_per[(b["esperimento"], b["standard"])]
                if b["standard"]:
                    import edh_radiation as R
                    R.extract_standard(b["esperimento"], bbox, b["start"], b["end"], token=token, cache_dir=cache_dir, ds=ds, land_only=False, solo_scarico=True)
                else:
                    E.extract(b["esperimento"], bbox, variables=None, start=b["start"], end=b["end"], mode="auto", token=token, cache_dir=cache_dir, ds=ds,
                              max_gb=3.0, land_only=False, solo_scarico=True, **({} if parallelo is None else {"parallelo": parallelo}))
    except BaseException as e:
        av.a_capo()
        _chiudi_drive(cache_dir, stampa)
        if stampa:
            print(f"[scarico] interrotto ({type(e).__name__}): i file annuali gia scritti restano in cache; rilancia la cella per riprendere da dove si era fermato.", flush=True)
        raise
    _chiudi_drive(cache_dir, stampa)
    r = av.riepilogo()
    if stampa:
        if r["anni"]:
            av.stampa_riepilogo()
        else:
            print("[scarico] niente da scaricare: il modello richiesto dalla sezione 6 e gia interamente in cache.", flush=True)
    return dict(anni=r["anni"], mb=r["mb"], secondi=round(time.monotonic() - t0, 1), blocchi=pm["blocchi"], gia_in_cache=(r["anni"] == 0))


def scarica_era5(zones, hist_window, fut_window, pad_cells=1, token=None, cache_dir="/content/edh_cache", anni_max=10, blocco_anni=None, workers=1,
                 completo=False, retain_raw=True, controllo=True, stampa=True, interattivo=None, intervallo_s=30.0, out=None, av=None, today=None,
                 ds_hist=None, ds_era5=None, ds_fut=None):
    """Cella 13-1: scarica solo quanto manca per la validazione ERA5 della sezione 13: storico del modello e ERA5 sugli ultimi `anni_max` anni della finestra storica
    (con completo=True: finestra storica intera, ERA5 e futuro del modello). Stessi passaggi di edh_pipeline.run_era5_validation e era5_compare.run_era5_validazione
    (finestra, apertura di ERA5 solo se serve, blocco automatico, controllo di RAM e disco prima di scaricare). Ritorna dict(anni, mb, secondi, finestra, gia_in_cache)."""
    import era5_compare as EC
    import edh_contract as C
    import edh_era5_memoria as EM
    import edh_risk_norm as N
    _verifica_cache_attiva()
    t0 = time.monotonic()
    C.check_zones(zones)
    windows, _info = N.make_windows(hist_window, fut_window, today=today)
    bbox = C.extraction_bbox(zones, pad_cells=pad_cells, res_deg=E.RES_DEG["timeseries"])
    if completo:
        finestra, dich = tuple(int(x) for x in windows[0]), {}
    else:
        finestra, dich = EM.finestra_ridotta(windows[0], anni_max)
    s0, s1 = f"{finestra[0]}-01-01", f"{finestra[1]}-12-31"
    radice = K.radice(cache_dir)
    p_mod = K.piano("historical", bbox, None, s0, s1, "auto", radice)
    p_era = K.piano("ERA5", bbox, EC.ERA5_VARS, s0, s1, "timeseries", radice)
    p_fut = K.piano("SSP3-7.0", bbox, None, f"{windows[1][0]}-01-01", f"{windows[1][1]}-12-31", "auto", radice) if completo else None
    totale = int(p_mod["anni_da_scaricare"]) + int(p_era["anni_da_scaricare"]) + (int(p_fut["anni_da_scaricare"]) if p_fut else 0)
    if stampa:
        print(f"[scarico ERA5] piano: finestra {finestra[0]}-{finestra[1]}; modello storico {p_mod['anni_da_scaricare']}/{len(p_mod['per_anno'])} anni da scaricare, "
              f"ERA5 {p_era['anni_da_scaricare']}/{len(p_era['per_anno'])}" + (f", modello futuro {p_fut['anni_da_scaricare']}/{len(p_fut['per_anno'])}" if p_fut else ""), flush=True)
    av = _avanzamento(av, totale, interattivo, intervallo_s, out)
    in_cache = ds_era5 is None and p_era["anni_da_scaricare"] == 0
    try:
        with K.con_avanzamento(av):
            lz = {} if retain_raw else dict(lazy=True)
            blocco = 1
            if not completo and not retain_raw:
                if ds_era5 is None and not in_cache:
                    ds_era5 = EC.open_era5(token, gdf=bbox)
                blocco = blocco_anni if blocco_anni else (1 if in_cache else EM.blocco_automatico(ds_era5, EC.ERA5_VARS))
                blocco = max(1, min(int(blocco), finestra[1] - finestra[0] + 1))
                if not in_cache and controllo:
                    sub, _ = E.select_region(ds_era5[[v for v in EC.ERA5_VARS if v in ds_era5.data_vars]], bbox)
                    EM.preflight(sub, [v for v in EC.ERA5_VARS if v in sub.data_vars], finestra, blocco, workers, cartella=EC._cartella_esistente(cache_dir), anni_max=anni_max)
            elif not completo and ds_era5 is None and not in_cache:
                ds_era5 = EC.open_era5(token, gdf=bbox)
            kw = dict(blocco_anni=blocco, workers=workers if not completo else None) if (lz and not completo) else {}
            E.extract("historical", bbox, start=s0, end=s1, cache_dir=cache_dir, token=token, ds=ds_hist, solo_scarico=True, **lz, **kw)
            if not in_cache or p_era["anni_da_scaricare"]:
                ds_e = ds_era5 if ds_era5 is not None else EC.ApriUnaVolta(lambda: EC.open_era5(token, gdf=bbox))
                E.extract("ERA5", bbox, variables=EC.ERA5_VARS, start=s0, end=s1, mode="timeseries", cache_dir=cache_dir, ds=ds_e, land_only=False,
                          solo_scarico=True, **lz, **kw)
            if completo:
                E.extract("SSP3-7.0", bbox, start=f"{windows[1][0]}-01-01", end=f"{windows[1][1]}-12-31", cache_dir=cache_dir, token=token, ds=ds_fut, solo_scarico=True, **lz)
    except BaseException as e:
        av.a_capo()
        _chiudi_drive(cache_dir, stampa)
        if stampa:
            print(f"[scarico ERA5] interrotto ({type(e).__name__}): i file annuali gia scritti restano in cache; rilancia la cella per riprendere.", flush=True)
        raise
    _chiudi_drive(cache_dir, stampa)
    r = av.riepilogo()
    if stampa:
        if r["anni"]:
            av.stampa_riepilogo()
        else:
            print("[scarico ERA5] niente da scaricare: modello storico ed ERA5 sono gia interamente in cache.", flush=True)
    return dict(anni=r["anni"], mb=r["mb"], secondi=round(time.monotonic() - t0, 1), finestra=finestra, dichiarazione=dich, gia_in_cache=(r["anni"] == 0))
