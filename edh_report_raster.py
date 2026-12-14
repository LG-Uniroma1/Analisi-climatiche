# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Mappe statiche del report Word alla risoluzione nativa dei raster gia in memoria (nessun download di dati).

Le sezioni del report con indicatori da raster (osservazioni satellitari, albedo, quota costruita, copertura erbacea e corpi idrici, quota e pendenza)
mostravano una mappa per zona: ogni zona colorata con la media dei suoi pixel. Con una sola zona l'intera area aveva un solo colore. Qui la mappa
disegna il raster (stesso ritaglio della mappa interattiva 7b: riquadro delle zone piu un margine, edh_raster_nativo.campiona) con:
- contorno blu delle zone, tick in gradi, barra di scala grafica e nord (edh_figure.Impaginazione);
- scala dei colori in unita fisiche: estremi fissi dove la grandezza li ha (NDVI 0-0,9, percentuali 0-100), altrimenti estremi tondi
  attorno al 2° e 98° percentile dei pixel dell'area (dichiarati in didascalia);
- didascalia con fonte, risoluzione nativa, risoluzione mostrata (se sottocampionata per la pagina), periodo del dato e margine.
Il valore di zona resta nelle tabelle della sezione. Se il raster non c'e (sezione non eseguita, raster saltato per il tetto delle Processing Unit,
credenziali assenti, nessun pixel valido) la sezione ripiega sulla mappa per zona con una nota esplicita e il motivo (motivo_assente).

Provato con dati sintetici (test_report_raster.py); non con raster reali in Colab.
"""
from pathlib import Path

import numpy as np

import edh_raster_nativo as RN

PX_MAX_PAGINA = 1_500_000          # pixel massimi disegnati in una mappa di pagina (16,6 cm a 150 dpi sono circa 980 x 980 px): oltre, media a blocchi dichiarata
NOTA_ZONA = "il valore di zona (media dei pixel validi dentro la zona) e nella tabella"
SCALA_FISSA = {"albedo": (0.0, 0.5)}   # estremi fissi in piu rispetto a STRATI (albedo a onde corte delle superfici urbane: 0,05-0,40)

# colonna di zona -> chiave del raster (dalle definizioni di edh_raster_nativo.STRATI)
CHIAVE_DA_COLONNA = {v[6]: k for k, v in RN.STRATI.items()}
PERIODO = {"ndvi": "composita mediana giugno-agosto {anno}", "albedo": "composita mediana giugno-agosto {anno}",
           "lst_giorno": "composita mediana giugno-agosto {anno}", "lst_notte": "composita mediana giugno-agosto {anno}",
           "lst_giorno_anomalia": "composita mediana giugno-agosto {anno}", "lst_notte_anomalia": "composita mediana giugno-agosto {anno}",
           "f_costruito": "anno della fonte nel manifest dell'emissivita"}
INDICATORE_SR = {"ndvi": "ndvi", "albedo": "ndvi", "lst_giorno": "lst_giorno", "lst_notte": "lst_notte",
                 "lst_giorno_anomalia": "lst_giorno", "lst_notte_anomalia": "lst_notte", "f_costruito": "lst_giorno"}   # richiesta di edh_sentinel_raster che porta lo strato
SEZIONE = {"quota": "5b2 (terreno)", "pendenza": "5b2 (terreno)", "erba": "5f (erba e acqua)", "acqua": "5f (erba e acqua)",
           "ndvi": "5e con SENTINEL_RASTER = True", "lst_giorno": "5e con SENTINEL_RASTER = True", "lst_notte": "5e con SENTINEL_RASTER = True",
           "lst_giorno_anomalia": "5e con SENTINEL_RASTER = True", "lst_notte_anomalia": "5e con SENTINEL_RASTER = True",
           "albedo": "5e con ALBEDO_FONTE = sentinel2", "f_costruito": "5e con la LST diurna e la correzione dell'emissivita"}


def _n(x, nd=0):
    return f"{x:.{nd}f}".replace(".", ",")


def raccogli(strati=None, extra=None):
    """Dizionario chiave -> (DataArray, crs) dai raster gia in memoria: STRATI_MAPPA (quota, pendenza, erba, acqua) e RASTER_SENTINEL (ndvi, albedo, lst, f_costruito).
    Le anomalie LST usano lo stesso raster della LST (lo scarto dalla media nelle zone e calcolato al disegno). Voci None o non in STRATI ignorate."""
    out = {}
    for sorgente in (strati or {}, extra or {}):
        for k, s in dict(sorgente).items():
            if k in RN.STRATI and s is not None and isinstance(s, (tuple, list)) and len(s) == 2 and s[0] is not None:
                out[k] = (s[0], s[1])
    for a, b in RN.ANOMALIE.items():
        if b in out and a not in out:
            out[a] = out[b]
    return out


def chiave(colonna):
    """Chiave del raster che corrisponde a una colonna di zona (es. 'sat_lst_giorno_c' -> 'lst_giorno'); None se la colonna non viene da un raster."""
    return CHIAVE_DA_COLONNA.get(colonna)


def motivo_assente(k, esito_sentinel=None):
    """Motivo, in italiano, per cui il raster `k` non e disponibile: esito di edh_sentinel_raster.prepara se c'e (tetto PU, credenziali, nuvole), altrimenti la sezione da eseguire."""
    ind = INDICATORE_SR.get(k)
    for e in ((esito_sentinel or {}).get("esiti") or []):
        if ind and e.get("indicatore") == ind and e.get("stato") not in ("rete", "cache"):
            return f"raster {e.get('etichetta') or ind} {e.get('anno', '')} saltato: {e.get('motivo') or e.get('stato')}".replace("  ", " ")
    return f"raster non in memoria in questa sessione (serve la sezione {SEZIONE.get(k, 'che lo prepara')})"


def periodo(k, esito_sentinel=None, meta=None):
    """Periodo del dato per la didascalia: anno della composita estiva (raster Sentinel) o anno dichiarato nel meta del modulo (erba, acqua, terreno)."""
    anno = (esito_sentinel or {}).get("anno")
    if k in PERIODO and "{anno}" in PERIODO[k]:
        return PERIODO[k].format(anno=anno) if anno else "composita mediana giugno-agosto dell'ultimo anno concluso"
    if k in PERIODO:
        return PERIODO[k]
    m = (meta or {}).get({"erba": "erba", "acqua": "acqua"}.get(k, "terreno")) if meta else None
    if isinstance(m, dict) and m.get("anno"):
        return f"anno {m['anno']}"
    return {"quota": "modello digitale del terreno TINITALY 1.1 (rilievo statico)", "pendenza": "da TINITALY 1.1 (rilievo statico)"}.get(k, "anno della fonte")


def scala(k, valori):
    """(lo, hi, descrizione) della scala dei colori in unita fisiche: estremi fissi se la grandezza li ha, simmetrica sul 98° percentile del modulo per le anomalie,
    altrimenti estremi tondi (edh_figure.scala_tonda) attorno al 2° e 98° percentile dei pixel."""
    import edh_figure as F
    lo, hi = SCALA_FISSA.get(k, RN.STRATI[k][3])
    f = np.asarray(valori, float)
    f = f[np.isfinite(f)]
    if lo == "simm":
        m = float(np.percentile(np.abs(f), 98)) if f.size else 1.0
        _, m2, _ = F.scala_tonda(0.0, max(m, 1e-9))
        return -m2, m2, "scala simmetrica attorno a zero sul 98° percentile del modulo"
    if lo is not None and hi is not None:
        return float(lo), float(hi), "scala fissa"
    p2 = float(np.percentile(f, 2)) if f.size else 0.0
    p98 = float(np.percentile(f, 98)) if f.size else 1.0
    a, b, _ = F.scala_tonda(p2 if lo is None else float(lo), p98 if hi is None else float(hi))
    if not b > a:
        b = a + 1e-9
    return a, b, "estremi tondi sul 2° e 98° percentile dei pixel"


def passo_pagina(da, crs, bbox, px_max=PX_MAX_PAGINA):
    """Passo (m) da usare in pagina: il nativo se i pixel del riquadro non superano px_max, altrimenti il passo che li porta a px_max (media a blocchi)."""
    nat = RN.risoluzione_nativa_m(da, crs)
    w, s, e, n = bbox
    cl = max(np.cos(np.radians(0.5 * (s + n))), 0.05)
    npx = ((e - w) * RN.M_PER_GRADO * cl / nat) * ((n - s) * RN.M_PER_GRADO / nat)
    return nat if npx <= px_max else nat * float(np.sqrt(npx / px_max))


def mappa_png(k, da, crs, zones, path, dpi=150, margine_m=RN.MARGINE_M, basemap=False, basemap_source="Esri.WorldImagery", px_max=PX_MAX_PAGINA, titolo=None):
    """PNG A4 del raster `k` ritagliato sulle zone piu il margine, alla risoluzione nativa (o sottocampionato se supera px_max pixel).
    Ritorna dict(path, res_nativa_m, res_mostrata_m, sottocampionato, lo, hi, scala, pixel, stat) o solleva ValueError se nel riquadro non ci sono pixel validi."""
    import edh_figure as F
    nome, un, cmap, _lohi, vr, dd, _zkey, fonte = RN.STRATI[k]
    z4 = zones.to_crs(4326)
    bbox = RN.riquadro_area(z4, margine_m)
    if k in RN.ANOMALIE:
        mz = RN.media_nelle_zone(da, zones, crs)
        if not np.isfinite(mz):
            raise ValueError("nessun pixel valido dentro le zone: anomalia non calcolabile")
        da = da.copy(data=np.asarray(da.values, float) - mz)
    passo = passo_pagina(da, crs, bbox, px_max)
    v, b, passo, nat = RN.campiona(da, crs, bbox, passo_m=passo, valid_range=vr)
    if not np.isfinite(v).any():
        raise ValueError("nessun pixel valido nel riquadro dell'area")
    lo, hi, desc = scala(k, v)
    w, s, e, n = b
    est = F.estensione([w, s, e, n], z4.total_bounds, margine=0.0)
    etichetta = nome + (f" ({un})" if un else " (adimensionale)")
    L = F.Impaginazione(est, 1, titolo=titolo or nome, legende=[{"tipo": "continua", "etichetta": etichetta}], dpi=dpi, sorgente=basemap_source)
    ax = L.ax
    ax.imshow(np.ma.masked_invalid(v), extent=(w, e, s, n), origin="upper", cmap=cmap, vmin=lo, vmax=hi, interpolation="nearest", aspect="auto",
              alpha=0.85 if basemap else 1.0, zorder=2)
    z4.boundary.plot(ax=ax, color="#0057b8", linewidth=1.3, zorder=3)
    F.limiti(ax, est)
    ok = F.sfondo(ax, est, basemap, basemap_source)
    st = stat_pixel(v)
    F.barra(L.legende[0], cmap, lo, hi, etichetta, dati=(st["minimo"], st["massimo"]))
    L.chiudi(ok, basemap_source)
    sotto = bool(passo > nat * 1.05)
    m = dict(tipo="mappa_raster", strato=k, titolo=nome, etichetta_legenda=etichetta, cmap=cmap, vmin=lo, vmax=hi, scala=desc, statistiche="pixel",
             dati_n=st["n"], dati_min=st["minimo"], dati_mediana=st["mediana"], dati_media=st["media"], dati_max=st["massimo"],
             res_nativa_m=nat, res_mostrata_m=passo, sottocampionato=sotto, pixel=[int(v.shape[1]), int(v.shape[0])], margine_m=float(margine_m),
             fonte=fonte, sfondo=basemap_source if basemap else None, sfondo_ok=ok)
    F.salva(L.fig, path, dpi, m)
    m["path"] = Path(path)
    return m


def stat_pixel(v):
    """n, minimo, mediana, media, massimo dei pixel validi (non pesati: pixel di area uguale nella proiezione del raster)."""
    f = np.asarray(v, float)
    f = f[np.isfinite(f)]
    if not f.size:
        return dict(n=0, minimo=np.nan, mediana=np.nan, media=np.nan, massimo=np.nan)
    return dict(n=int(f.size), minimo=float(f.min()), mediana=float(np.median(f)), media=float(f.mean()), massimo=float(f.max()))


def didascalia(m, esito_sentinel=None, meta=None):
    """Didascalia della mappa a raster: nome, fonte, risoluzione nativa (e mostrata), periodo, margine, scala, valori e rimando alla tabella."""
    import edh_figure as F
    k = m["strato"]
    r = f"risoluzione nativa {_n(m['res_nativa_m'])} m"
    if m.get("sottocampionato"):
        r += f", mostrata a {_n(m['res_mostrata_m'])} m (media a blocchi per la pagina)"
    an = " Anomalia = pixel meno la media dei pixel dentro le zone." if k in RN.ANOMALIE else ""
    return (f"{m['titolo']} alla risoluzione del dato ({r}; {periodo(k, esito_sentinel, meta)}). Fonte: {m['fonte']}. "
            f"Riquadro delle zone con margine di {_n(m.get('margine_m', RN.MARGINE_M))} m, contorno blu: zone; {m['scala']}.{an} "
            f"{NOTA_ZONA[0].upper() + NOTA_ZONA[1:]}" + F.testo_valori(m, "; ") + ".")


def nota_ripiego(k, esito_sentinel=None):
    """Frase della didascalia quando si ripiega sulla mappa per zona."""
    return f"Mappa per zona (un colore per zona = media dei pixel) al posto del raster alla risoluzione nativa: {motivo_assente(k, esito_sentinel)}."


def mappa_o_ripiego(doc, state, k, raster, zones, path, ripiego, didascalia_ripiego, esito_sentinel=None, meta=None, dpi=150, basemap=True,
                    basemap_source="Esri.WorldImagery", margine_m=RN.MARGINE_M):
    """Inserisce nel documento la mappa del raster `k` se e in `raster` (dict di raccogli), altrimenti la mappa per zona `ripiego()` (funzione che ritorna il PNG o None)
    con la nota del motivo. didascalia_ripiego: testo della didascalia della mappa per zona. Ritorna 'raster', 'zona' o None (nessuna mappa)."""
    import edh_figure as F
    import edh_report as R
    from docx.shared import Pt
    errore = None
    if k is not None and k in (raster or {}):
        da, crs = raster[k]
        try:
            m = mappa_png(k, da, crs, zones, path, dpi=dpi, margine_m=margine_m, basemap=basemap, basemap_source=basemap_source)
            F.inserisci(doc, m["path"])
            R._caption(doc, state, didascalia(m, esito_sentinel, meta))
            return "raster"
        except Exception as ex:   # raster illeggibile o vuoto nel riquadro: si ripiega sulla mappa per zona e lo si dichiara
            errore = f"raster presente ma non disegnato ({type(ex).__name__}: {ex})"
    pm = ripiego()
    if pm is None:
        return None
    F.inserisci(doc, pm)
    nota = ""
    if k is not None:
        nota = " " + (f"Mappa per zona (un colore per zona = media dei pixel) al posto del raster alla risoluzione nativa: {errore}." if errore else nota_ripiego(k, esito_sentinel))
    R._caption(doc, state, didascalia_ripiego + F.testo_valori(pm) + "." + nota)
    return "zona"
