# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Albedo a onde corte (banda larga) misurata da Sentinel-2 L2A al posto dell'albedo implicita della cella del Climate DT (ALBEDO_FONTE = sentinel2 | modello).

Metodo: combinazione lineare delle riflettanze di superficie B02, B03, B04, B08, B11, B12 (tutte a 10 m o ricampionate a 10 m) con i coefficienti di Bonafoni e Sekertekin (2020),
ricavati per Sentinel-2 con la stessa idea di Liang (2001) e verificati su sei stazioni SURFRAD e in area urbana a Perugia (RMSE circa 0,02):

    albedo = 0,2266 B02 + 0,1236 B03 + 0,1573 B04 + 0,3417 B08 + 0,1170 B11 + 0,0338 B12        (nessun termine noto; somma dei pesi = 1)

Fonte: Bonafoni S., Sekertekin A., «Albedo Retrieval From Sentinel-2 by New Narrow-to-Broadband Conversion Coefficients», IEEE Geoscience and Remote Sensing Letters 17(9), 1618-1622,
2020, DOI 10.1109/LGRS.2020.2967085. Il testo originale non e liberamente consultabile da qui: i sei coefficienti sono stati riletti da due fonti secondarie indipendenti che li riportano
integralmente (equazione 2 di Cheng et al. 2025, ESSD 17, 2147, https://doi.org/10.5194/essd-17-2147-2025, e la tabella dei pesi della tesi di Lund University
https://lup.lub.lu.se/luur/download?func=downloadFile&recordOId=9140905&fileOId=9140907) e coincidono. Non sono i coefficienti di Liu et al. (+0,2688 B02 ... -0,0049), che sono un'altra serie.
Condizioni di validita dichiarate dagli autori: superficie lambertiana e cielo sereno; e un'albedo di cielo sereno alle ore delle riprese di Sentinel-2 (tarda mattinata), non una media di giornata.

Uso nel modello (edh_risk_sun, edh_radiation): la radiazione riflessa dal suolo nella Tmr, che con il Climate DT e refl = SW giu - SW netta (albedo implicita della cella, circa 5 km),
diventa refl = albedo_zona x SW giu, dove albedo_zona e la media d'area dei pixel validi dentro la zona (centri dei pixel nel poligono) della composita estiva (mediana per pixel dell'ultima estate, maschera SCL).
Dove la zona non ha abbastanza pixel validi (meno di MIN_FRAC_VALIDA) resta l'albedo del modello, dichiarata. Con ALBEDO_FONTE = modello nulla cambia.
La WBGT di Liljegren (metodo predefinito) usa la stessa albedo di zona come albedo del suolo della radiazione riflessa (globo e stoppino) se WBGT_ALBEDO_SUOLO = True (predefinito dal 14/12/2026);
senza albedo di zona (o con WBGT_ALBEDO_SUOLO = False) resta il valore fisso 0,45 di Liljegren et al. (2008). Con WBGT_METODO = approssimato la WBGT parte dalla Tmr e ne segue l'albedo.
"""
import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

FONTI = ("sentinel2", "tabella", "modello")   # tabella = albedo di zona dalla tabella per classe di superficie (edh_superfici); sentinel2 la usa come ripiego prima del modello
COEFF = {"B02": 0.2266, "B03": 0.1236, "B04": 0.1573, "B08": 0.3417, "B11": 0.1170, "B12": 0.0338}   # Bonafoni e Sekertekin 2020, Sentinel-2 L2A
DOI = "10.1109/LGRS.2020.2967085"
RIFERIMENTO = "Bonafoni S., Sekertekin A. (2020), IEEE Geoscience and Remote Sensing Letters 17(9), 1618-1622, DOI 10.1109/LGRS.2020.2967085"
FONTI_COEFF_SECONDARIE = ("https://doi.org/10.5194/essd-17-2147-2025",
                          "https://lup.lub.lu.se/luur/download?func=downloadFile&recordOId=9140905&fileOId=9140907")
MIN_FRAC_VALIDA = 0.5      # frazione minima di pixel validi dentro la zona per usare l'albedo di Sentinel-2 (altrimenti resta quella del modello)
ALBEDO_MIN, ALBEDO_MAX = 0.0, 1.0   # intervallo fisico valido
GHI_RIF_MIN = 600.0        # W m-2: ore di riferimento per il confronto prima/dopo (sole alto, cielo poco coperto)
MESI_RIF = (6, 7, 8)
ALBEDO_PREDEFINITA_MODELLO = 0.2   # edh_radiation.mean_radiant_temperature: refl = 0,2 x GHI se il modello non fornisce la radiazione riflessa
RMSE_PUBBLICATO = 0.02     # RMSE dichiarato dagli autori (SURFRAD e Perugia): incertezza minima, non incertezza della zona


# ---------------------------------------------------------------- formula
def albedo_da_bande(b02, b03, b04, b08, b11, b12):
    """Albedo a banda larga da riflettanze (0-1) di B02, B03, B04, B08, B11, B12 (scalari o array numpy)."""
    c = COEFF
    return c["B02"] * np.asarray(b02, dtype=float) + c["B03"] * np.asarray(b03, dtype=float) + c["B04"] * np.asarray(b04, dtype=float) \
        + c["B08"] * np.asarray(b08, dtype=float) + c["B11"] * np.asarray(b11, dtype=float) + c["B12"] * np.asarray(b12, dtype=float)


def controlla_fonte(valore):
    if valore not in FONTI:
        raise ValueError(f"ALBEDO_FONTE: {valore!r} non valido (scegliere {' oppure '.join(FONTI)})")
    return valore


# ---------------------------------------------------------------- media per zona
def media_zone(da, crs, zones, min_frac_valida=MIN_FRAC_VALIDA):
    """Albedo media per zona dai pixel validi del raster (DataArray 2D y, x; valori 0-1, NaN senza dato): media dei pixel con il centro dentro la zona.
    Se la zona e piu piccola di un pixel (nessun centro dentro) si usa il pixel piu vicino al punto interno della zona (metodo «pixel piu vicino»).
    Ritorna DataFrame (zone_id, albedo_s2, dev_std, n_pixel, n_validi, frac_valida, usata, metodo); usata = False se frac_valida < min_frac_valida o nessun pixel valido (albedo_s2 resta
    calcolata se esiste, ma non entra nel modello)."""
    import shapely
    z = zones.to_crs(crs) if crs is not None else zones
    xs, ys = np.asarray(da["x"].values, float), np.asarray(da["y"].values, float)
    v = np.asarray(da.values, float)
    v = np.where((v >= ALBEDO_MIN) & (v <= ALBEDO_MAX), v, np.nan)
    righe = []
    for zid, geom in zip(z["zone_id"].astype(str), z.geometry):
        x0, y0, x1, y1 = geom.bounds
        ix = np.where((xs >= x0) & (xs <= x1))[0]
        iy = np.where((ys >= y0) & (ys <= y1))[0]
        n_tot, vals, metodo = 0, np.array([]), "centri dei pixel"
        if len(ix) and len(iy):
            XX, YY = np.meshgrid(xs[ix], ys[iy])
            m = shapely.contains_xy(geom, XX, YY)
            n_tot = int(m.sum())
            vals = v[np.ix_(iy, ix)][m]
        if n_tot == 0 and len(xs) and len(ys):
            p = geom.representative_point()
            j, i = int(np.argmin(np.abs(ys - p.y))), int(np.argmin(np.abs(xs - p.x)))
            n_tot, vals, metodo = 1, np.array([v[j, i]]), "pixel piu vicino (zona piu piccola di un pixel)"
        ok = vals[np.isfinite(vals)]
        frac = float(len(ok) / n_tot) if n_tot else 0.0
        righe.append(dict(zone_id=zid, albedo_s2=float(ok.mean()) if len(ok) else np.nan, dev_std=float(ok.std()) if len(ok) > 1 else np.nan, n_pixel=int(n_tot), n_validi=int(len(ok)),
                          frac_valida=frac, usata=bool(len(ok) and frac >= min_frac_valida), metodo=metodo))
    return pd.DataFrame(righe)


def prepara_zone(ris_raster, zones, fonte="sentinel2", anno=None, esito=None, min_frac_valida=MIN_FRAC_VALIDA, motivo_assente=None):
    """Oggetto ALBEDO del notebook (sezione 5e) dal risultato di edh_sentinel_raster.prepara (ris_raster['extra']['albedo'] = (DataArray, crs)).
    Ritorna dict: fonte (richiesta), fonte_usata (sentinel2, tabella, misto oppure modello), stato (ok | parziale | modello | non_richiesto), motivo, anno, tab (DataFrame per zona), zona (dict zone_id -> albedo da usare,
    solo zone usate), n_zone, n_zone_usate, raster ((DataArray, crs) o None), coefficienti, riferimento. Mai eccezioni: il fallback e dichiarato."""
    out = dict(fonte=fonte, fonte_usata="modello", stato="modello", motivo="", anno=anno, tab=None, zona={}, n_zone=int(len(zones)) if zones is not None else 0, n_zone_usate=0, raster=None,
               coefficienti=dict(COEFF), riferimento=RIFERIMENTO, esito=esito)
    try:
        controlla_fonte(fonte)
    except ValueError as ex:
        out["motivo"] = str(ex)
        return out
    if fonte == "modello":
        out.update(stato="non_richiesto", motivo="ALBEDO_FONTE = modello: albedo implicita del Climate DT (comportamento precedente)")
        return out
    if fonte == "tabella":
        out.update(motivo="ALBEDO_FONTE = tabella: nessun dato di Sentinel-2 richiesto; l'albedo di zona viene dalla tabella per classe di superficie (edh_superfici.componi_albedo), altrimenti resta il modello")
        return out
    extra = (ris_raster or {}).get("extra") or {}
    if motivo_assente and "albedo" not in extra:
        out["motivo"] = f"{motivo_assente}: resta l'albedo del modello"
        return out
    if "albedo" not in extra:
        mot = [a for a in (ris_raster or {}).get("avvisi", []) if "NDVI" in a or "lbedo" in a]
        out["motivo"] = ("; ".join(mot) if mot else "raster di albedo non disponibile (credenziali Copernicus Data Space, quota di Processing Unit o nessun pixel valido)") + ": resta l'albedo del modello"
        return out
    da, crs = extra["albedo"]
    tab = media_zone(da, crs, zones, min_frac_valida)
    out.update(tab=tab, raster=(da, crs), anno=(ris_raster or {}).get("anno", anno))
    usate = tab[tab["usata"]]
    out["zona"] = {str(r.zone_id): float(r.albedo_s2) for r in usate.itertuples()}
    out["n_zone_usate"] = int(len(usate))
    if len(usate) == len(tab) and len(tab):
        out.update(fonte_usata="sentinel2", stato="ok")
    elif len(usate):
        out.update(fonte_usata="sentinel2", stato="parziale", motivo=f"{len(tab) - len(usate)} zone con meno del {100 * min_frac_valida:.0f} % di pixel validi: per quelle resta l'albedo del modello")
    else:
        out.update(stato="modello", motivo="nessuna zona ha abbastanza pixel validi: resta l'albedo del modello")
    return out


# ---------------------------------------------------------------- applicazione ai campi radiativi
def applica_albedo(f, coppie, albedo_zona):
    """Copia di f (Dataset con dimensione `coppia`, da edh_quota_serie.seleziona_coppie) con refl = albedo_zona x ghi per le coppie la cui zona ha un'albedo; le altre mantengono refl
    del modello (o 0,2 x ghi se il modello non ha la radiazione riflessa). Senza albedo (dizionario vuoto) ritorna f invariato."""
    if not albedo_zona:
        return f
    import xarray as xr
    import edh_quota_serie as QS
    ids = QS.ids_zona(coppie)
    a = np.array([albedo_zona.get(str(i), np.nan) for i in ids], dtype=float)
    if not np.isfinite(a).any():
        return f
    alb = xr.DataArray(a, dims="coppia", coords={"coppia": f["coppia"].values})
    vecchia = f["refl"] if "refl" in f else ALBEDO_PREDEFINITA_MODELLO * f["ghi"]
    out = f.copy()
    out["refl"] = xr.where(np.isfinite(alb), alb * f["ghi"], vecchia).transpose(*f["ghi"].dims)
    out["alb_zona"] = alb   # albedo di zona (NaN senza albedo): la WBGT di Liljegren la usa come albedo del suolo (WBGT_ALBEDO_SUOLO), altrimenti 0,45
    return out


def albedo_implicita(f, ghi_min=GHI_RIF_MIN):
    """Albedo implicita del modello per coppia: mediana di refl/ghi nelle ore con ghi >= ghi_min (DataArray su `coppia`) e flag: True se il modello fornisce refl, False se si usa il predefinito 0,2."""
    import xarray as xr
    if "refl" not in f:
        return xr.full_like(f["ghi"].isel(time=0, drop=True), ALBEDO_PREDEFINITA_MODELLO).astype(float), False
    r = (f["refl"] / f["ghi"]).where(f["ghi"] >= ghi_min)
    return r.median("time", skipna=True), True


# ---------------------------------------------------------------- effetto sulla Tmr, UTCI e WBGT al sole
def effetto_zone(g, f, coppie, albedo_zona, offset_min, with_utci=True, svf_shade=0.5, ghi_min=GHI_RIF_MIN, mesi=MESI_RIF):
    """Confronto prima/dopo per zona nelle ore estive di sole alto (mesi e ghi >= ghi_min) di UN anno di dati (g: estrazione fine dell'anno; f: radiation_fields su quella griglia):
    stesse ore, stessi dati, con refl del modello e con refl = albedo_zona x ghi. Ritorna DataFrame per zona (zone_id, n_ore, alpha_cella, alpha_s2, tmr_modello, tmr_s2, utci_*, wbgt_*, differenze)
    oppure None se nessuna zona ha albedo o nessuna ora di riferimento. UTCI solo con with_utci. La WBGT di Liljegren usa l'albedo di zona come albedo del suolo se WBGT_ALBEDO_SUOLO e acceso (wbgt_modello = 0,45 fisso, wbgt_s2 = albedo di zona: d_wbgt diverso da zero); se spento d_wbgt e esattamente nullo."""
    import edh_climate as E
    import edh_quota_serie as QS
    import edh_radiation as R
    ids = QS.ids_zona(coppie)
    a = np.array([albedo_zona.get(str(i), np.nan) for i in ids], dtype=float)
    if not np.isfinite(a).any() or len(coppie) == 0:
        return None
    f = f.reindex(time=g["time"]) if "time" in f.dims else f
    fp_all = QS.seleziona_coppie(f, coppie)
    t = pd.DatetimeIndex(g["time"].values)
    ghi_max = np.asarray(fp_all["ghi"].max("coppia").values, dtype=float)
    ok = np.isin(t.month, list(mesi)) & (np.nan_to_num(ghi_max, nan=0.0) >= ghi_min)
    idx = np.where(ok)[0]
    if len(idx) == 0:
        return None
    gp = QS.serie_coppie(g.isel(time=idx), coppie)
    fp = fp_all.isel(time=idx)
    fp2 = applica_albedo(fp, coppie, albedo_zona)
    base = E.compute_bio(E.derive(gp))
    d0 = R.add_sun_indices(base, fp, offset_min, with_utci, svf_shade)
    d1 = R.add_sun_indices(base, fp2, offset_min, with_utci, svf_shade)
    alfa_c, da_modello = albedo_implicita(fp, ghi_min)
    ore = (fp["ghi"] >= ghi_min)
    import edh_wbgt_liljegren as WL
    metodo = WL.metodo_corrente()

    def m(d, v):
        return np.asarray(d[v].where(ore).mean("time", skipna=True).values, dtype=float) if v in d else np.full(len(coppie), np.nan)

    df = pd.DataFrame(dict(zone_id=ids, alpha_cella=np.asarray(alfa_c.values, float), alpha_s2=a, n_ore=np.asarray(ore.sum("time").values, dtype=int),
                           tmr_modello=m(d0, "tmr_sun"), tmr_s2=m(d1, "tmr_sun"), utci_modello=m(d0, "utci_sun"), utci_s2=m(d1, "utci_sun"),
                           wbgt_modello=m(d0, "wbgt_sun"), wbgt_s2=m(d1, "wbgt_sun")))
    df = df[np.isfinite(df["alpha_s2"])]
    tab = df.groupby("zone_id", sort=False).mean(numeric_only=True).reset_index()
    tab["n_ore"] = df.groupby("zone_id", sort=False)["n_ore"].min().values.astype(int)
    for k in ("tmr", "utci", "wbgt"):
        tab[f"d_{k}"] = tab[f"{k}_s2"] - tab[f"{k}_modello"]
    tab["d_alpha"] = tab["alpha_s2"] - tab["alpha_cella"]
    tab.attrs.update(modello_refl=bool(da_modello), wbgt_metodo=metodo, wbgt_albedo_suolo=bool(WL.albedo_suolo_attiva()), ghi_min=float(ghi_min), mesi=list(mesi), n_coppie=int(len(coppie)), con_utci=bool(with_utci))
    return tab


def aggiungi_banda(tab, g, f, coppie, banda, offset_min, svf_shade=0.5, ghi_min=GHI_RIF_MIN, mesi=MESI_RIF):
    """Aggiunge a `tab` (effetto_zone) la sensibilità della Tmr alla banda basso-alto della tabella per classe: per ognuno tra basso, centro e alto di `banda` (dict nome -> dict zone_id -> albedo) rifà il calcolo
    con refl = albedo x GHI (stesse ore, stessi dati, SENZA UTCI: solo Tmr e WBGT approssimata, per contenere il costo) e riporta le colonne alpha_tab_<nome> e tmr_tab_<nome> (media sulle ore di riferimento).
    Le zone senza tabella restano NaN. Ritorna tab (modificata sul posto)."""
    if tab is None or not banda:
        return tab
    ids = tab["zone_id"].astype(str)
    for nome in ("basso", "centro", "alto"):
        d = banda.get(nome)
        if not d:
            continue
        t = effetto_zone(g, f, coppie, d, offset_min, with_utci=False, svf_shade=svf_shade, ghi_min=ghi_min, mesi=mesi)
        if t is None:
            continue
        tid = t["zone_id"].astype(str)
        tab[f"alpha_tab_{nome}"] = ids.map(dict(zip(tid, t["alpha_s2"]))).to_numpy(float)
        tab[f"tmr_tab_{nome}"] = ids.map(dict(zip(tid, t["tmr_s2"]))).to_numpy(float)
    tab.attrs["banda_tabella"] = True
    return tab


# ---------------------------------------------------------------- testo, tabelle, manifest
def _f(x, nd=3):
    return "n.d." if x is None or not np.isfinite(float(x)) else f"{float(x):.{nd}f}".replace(".", ",")


def testo_albedo(alb, max_righe=8):
    """Righe di testo per il notebook e il report: fonte, anno, zone con albedo di Sentinel-2, confronto con il modello."""
    if not alb:
        return []
    if alb.get("stato") == "non_richiesto":
        return ["Albedo: ALBEDO_FONTE = modello (albedo implicita del Climate DT); nessun dato di Sentinel-2 richiesto."]
    righe = []
    orig = alb.get("origine") or {}
    n_s2 = sum(1 for v in orig.values() if v == "sentinel2") if orig else (alb["n_zone_usate"] if alb.get("fonte_usata") == "sentinel2" else 0)
    n_tab = sum(1 for v in orig.values() if v == "tabella")
    if alb.get("fonte") == "tabella" and n_tab:
        righe.append(f"Albedo: ALBEDO_FONTE = tabella: albedo di zona dalla tabella per classe di superficie (frazioni WorldCover, valore centrale; banda basso-alto nel report), {n_tab} zone su {alb['n_zone']}"
                     + ("; per le altre resta l'albedo del modello." if n_tab < alb["n_zone"] else "."))
    elif n_s2:
        righe.append(f"Albedo: Sentinel-2 L2A, composita estiva {alb.get('anno')} (mediana per pixel, maschera SCL), coefficienti di Bonafoni e Sekertekin 2020; media d'area dei pixel validi di ogni zona. "
                     f"Zone con albedo di Sentinel-2: {n_s2} su {alb['n_zone']}.")
        if n_tab:
            righe.append(f"Ripiego dichiarato: {n_tab} zone senza Sentinel-2 usano l'albedo della tabella per classe di superficie (valore centrale)" + (f"; {sum(1 for v in orig.values() if v == 'modello')} restano sul modello." if "modello" in orig.values() else "."))
    else:
        righe.append(f"Albedo: resta quella del modello (Climate DT). Motivo: {alb.get('motivo') or 'non indicato'}.")
    if n_s2 and alb.get("motivo") and not n_tab:
        righe.append(alb["motivo"] + ".")
    tab = alb.get("effetto")
    if tab is not None and len(tab):
        t = tab
        righe.append(f"Confronto nelle ore estive con sole alto (GHI >= {t.attrs.get('ghi_min', GHI_RIF_MIN):g} W/m2, un anno): albedo di Sentinel-2 {_f(t['alpha_s2'].mean())} contro "
                     f"{_f(t['alpha_cella'].mean())} del modello (media tra le zone); Tmr al sole {_f(t['d_tmr'].mean(), 2)} K in media (da {_f(t['d_tmr'].min(), 2)} a {_f(t['d_tmr'].max(), 2)})"
                     + (f"; UTCI {_f(t['d_utci'].mean(), 2)} K" if t["d_utci"].notna().any() else "") + f"; WBGT {_f(t['d_wbgt'].mean(), 2)} K"
                     + (" (metodo di Liljegren: albedo del suolo di zona al posto di 0,45)" if t.attrs.get("wbgt_metodo") == "liljegren" and t.attrs.get("wbgt_albedo_suolo") else " (metodo di Liljegren con albedo del suolo fissa a 0,45: differenza nulla per costruzione, WBGT_ALBEDO_SUOLO = False)" if t.attrs.get("wbgt_metodo") == "liljegren" else "") + ".")
    elif alb.get("fonte_usata") in ("sentinel2", "tabella", "misto"):
        righe.append(alb.get("motivo_effetto") or "Confronto prima/dopo su Tmr, UTCI e WBGT non calcolato (serve la radiazione e le coppie zona-cella).")
    return righe[:max_righe]


def tabella_zone(alb):
    """DataFrame per il report e il manifest: una riga per zona con albedo di Sentinel-2, pixel validi, albedo del modello e effetto (se calcolato). None senza dati."""
    if not alb or alb.get("tab") is None:
        return None
    t = alb["tab"][["zone_id", "albedo_s2", "dev_std", "n_pixel", "n_validi", "frac_valida", "usata"]].copy()
    e = alb.get("effetto")
    if e is not None and len(e):
        t = t.merge(e[["zone_id", "alpha_cella", "d_alpha", "n_ore", "tmr_modello", "tmr_s2", "d_tmr", "utci_modello", "utci_s2", "d_utci", "wbgt_modello", "wbgt_s2", "d_wbgt"]], on="zone_id", how="left")
    return t


def info_json(alb):
    """Riepilogo serializzabile (senza raster) per il manifest: fonte richiesta e usata, stato, anno, coefficienti, riferimento, zone e media/minimo/massimo, effetto medio."""
    if not alb:
        return None
    out = {k: alb.get(k) for k in ("fonte", "fonte_usata", "stato", "motivo", "anno", "n_zone", "n_zone_usate", "riferimento")}
    out["coefficienti"] = dict(alb.get("coefficienti") or COEFF)
    if alb.get("origine"):
        out["origine"] = dict(alb["origine"])
        out["albedo_usata"] = {k: round(float(v), 5) for k, v in (alb.get("zona") or {}).items()}
    if alb.get("banda"):
        out["banda_tabella"] = {n: {k: round(float(v), 5) for k, v in d.items()} for n, d in alb["banda"].items()}
    out["fonti_coefficienti"] = list(FONTI_COEFF_SECONDARIE)
    t = tabella_zone(alb)
    if t is not None:
        out["zone"] = json.loads(t.to_json(orient="records", double_precision=5))
        v = t["albedo_s2"].dropna()
        if len(v):
            out["albedo_s2"] = dict(media=round(float(v.mean()), 4), minimo=round(float(v.min()), 4), massimo=round(float(v.max()), 4))
    e = alb.get("effetto")
    if e is not None and len(e):
        out["effetto"] = dict(ghi_min=e.attrs.get("ghi_min"), mesi=e.attrs.get("mesi"), wbgt_metodo=e.attrs.get("wbgt_metodo"),
                              wbgt_albedo_suolo=e.attrs.get("wbgt_albedo_suolo"), wbgt_albedo_suolo_riferimento=0.45,
                              d_tmr_medio_k=round(float(e["d_tmr"].mean()), 3), d_utci_medio_k=(round(float(e["d_utci"].mean()), 3) if e["d_utci"].notna().any() else None),
                              d_wbgt_medio_k=round(float(e["d_wbgt"].mean()), 3), d_alpha_medio=round(float(e["d_alpha"].mean()), 4))
    return out


def aggiungi_al_manifest(outdir, alb, name="pipeline_manifest.json"):
    """Aggiunge a pipeline_manifest.json la voce 'albedo' (info_json); le altre voci restano. Ritorna il percorso, oppure None se non c'e niente da scrivere."""
    info = info_json(alb)
    if not info or not outdir:
        return None
    import edh_metadata as MD
    p = Path(outdir) / name
    data = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    data["albedo"] = MD.sanitize(info)
    return MD.write_json_atomic(p, data)


def metti_effetto(alb, effetto, motivo=None):
    """Registra nell'oggetto ALBEDO il confronto prima/dopo (DataFrame di effetto_zone, oppure None con il motivo). Ritorna alb."""
    if alb is None:
        return None
    alb["effetto"] = effetto
    if effetto is None:
        alb["motivo_effetto"] = motivo
    return alb


def avviso_fallback(alb):
    """Testo di avviso se ALBEDO_FONTE = sentinel2 ma si e ripiegato (del tutto o in parte) sul modello; None altrimenti."""
    if not alb or alb.get("fonte") not in ("sentinel2", "tabella"):
        return None
    if alb.get("stato") == "modello":
        return f"ALBEDO_FONTE = {alb.get('fonte')} non applicata, resta l'albedo del modello: {alb.get('motivo')}"
    if alb.get("stato") == "parziale":
        return alb.get("motivo")
    return None


def strati_zone(alb, zones):
    """Strato per zona «Albedo (Sentinel-2)» per la mappa 7b (stesso formato di edh_sentinel_analisi.strati_zone, chiave albedo_s2): una lista con un elemento, vuota senza albedo di zone."""
    if not alb or alb.get("tab") is None or zones is None or len(zones) == 0:
        return []
    import matplotlib
    import matplotlib.pyplot as plt
    mp = dict(zip(alb["tab"]["zone_id"].astype(str), np.where(alb["tab"]["usata"], alb["tab"]["albedo_s2"], np.nan)))
    v = np.array([mp.get(str(z), np.nan) for z in zones["zone_id"]], dtype=float)
    if not np.isfinite(v).any():
        return []
    lo, hi = float(np.nanmin(v)), float(np.nanmax(v))
    if hi <= lo:
        hi = lo + 1e-9
    pal = [matplotlib.colors.to_hex(plt.get_cmap("YlOrBr")(x)) for x in np.linspace(0, 1, 9)]
    return [{"key": "albedo_s2", "label": "Albedo (Sentinel-2)", "unit": "", "values": [float(x) if np.isfinite(x) else None for x in v], "lo": lo, "hi": hi, "pal": pal, "nd": 3}]
