# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Copertura erbacea e corpi idrici per zona da Copernicus Land Monitoring Service (CLMS), via Copernicus Data Space (CDSE, Sentinel Hub BYOC).

Indicatori per zona (colonne delle zone):
- erba_pct: quota di superficie con copertura erbacea (prati permanenti e temporanei), da «Herbaceous Cover» HER a 10 m annuale (0 = non erbaceo, 1 = erbaceo);
  entra nel sotto-indice descrittivo «suolo e verde» con un peso minore della copertura arborea (ERBA_PESO_SUOLO_VERDE; motivazione in MOTIVAZIONE_PESO) e non nel rischio.
- acqua_pct: quota di superficie coperta da acqua, da «High Resolution Water Layer» (HRWL) a 10 m (classe WL: 1 = acqua permanente, 2 = temporanea, 253 = mare; 205 = nuvola/ombra: non valido);
- acqua_dist_media_m e acqua_dist_min_m: distanza media e minima dei pixel della zona dal corpo idrico piu vicino, entro il raggio RAGGIO_ACQUA_M (le distanze oltre il raggio non sono
  conosciute: la media tronca a RAGGIO_ACQUA_M i pixel piu lontani, la minima e n.d. se nessun pixel della zona ha acqua entro il raggio);
- acqua_entro_raggio_pct: quota di superficie della zona entro RAGGIO_ACQUA_M da un corpo idrico.
I corpi idrici sono indicatori DESCRITTIVI: non entrano nel rischio (nessun peso).

Nessun doppio conteggio con l'NDVI: erba_pct (mappa di classe, 0/1) e verde da NDVI (sat_verde_ndvi_pct, continuo) misurano in parte la stessa cosa (vegetazione verde). In «suolo e verde»
i tre termini di verde sono pesati insieme (copertura arborea, erba e NDVI); l'erba e l'NDVI sono entrambi pesati, quindi si sovrappongono sui prati: per questo ERBA_PESO_SUOLO_VERDE e
NDVI_PESO_SUOLO_VERDE sono parametri separati e il report dichiara la sovrapposizione (docs/ERBA_ACQUA.md). Il sotto-indice resta descrittivo.

Dati: stessa catena delle altre collezioni CLMS (edh_autodata.fetch_cdse_raster): Process API, margine MARGINE_RICERCA_KM, cache in <cache>/cdse e ricerca di un raster contenitore, nessun secondo
download; anno «auto» = ultimo anno con dati nel catalogo CDSE (edh_autodata.ultimo_anno_collezione), come per la copertura arborea. Senza credenziali si usa solo un file gia in cache; se manca
l'indicatore e n.d. (mai zero). Provato solo con raster sintetici e risposte simulate; servizio CDSE e dati reali non provati qui.
"""
import re
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

import edh_autodata as AD
import edh_margini as MG

HER_COLLECTION = "e2d6c154-b874-454e-9bb1-43d04b45a92d"   # clms_vlcc_herbaceous-cover_europe_10m_yearly_v1
HER_BANDA = "HER"
HER_ANNO_MIN = 2017
ANNI_RIPIEGO_HER = 3       # anni precedenti provati se l'anno richiesto non ha pixel validi (come tcd_anni_ripiego); HER e disponibile fino al 2024 (STAC CDSE, verificato il 11/12/2026)
# High Resolution Water Layer: ID BYOC della documentazione CDSE della variante LAEA (clms_wsi_high-resolution-water-layer_europe_laea_10m_3yearly_v1). L'ID della variante UTM
# (clms_wsi_high-resolution-water-layer_europe_utm_10m_3yearly_v1) non e stato trovato: impostare HRWL_COLLECTION con quello giusto se si vuole la variante UTM.
HRWL_COLLECTION = "3495bd52-5971-4da9-99a9-5c5f17c82fba"
HRWL_BANDA = "WL"
HRWL_ANNI = (2024, 2021)                               # edizioni (anni di riferimento) documentate; STAC CDSE pubblico senza elementi per questa collezione: non verificabile senza credenziali
FINESTRA_AMPIA_DA = "2016-09-01"                       # inizio del periodo di osservazione dell'edizione 2021 (documentazione CDSE)
HRWL_ANNO_MIN = 2021                                    # prima edizione: riferimento 2021 (poi 2024; aggiornamento ogni tre anni)
WL_ASCIUTTO, WL_PERMANENTE, WL_TEMPORANEA, WL_NUVOLA, WL_MARE = 0, 1, 2, 205, 253

RAGGIO_ACQUA_M = 500.0     # raggio entro cui si cerca il corpo idrico piu vicino: scelta di progetto (come il raggio di accessibilita massimo); non e una soglia di letteratura
ACQUA_TEMPORANEA = False   # le acque temporanee (WL = 2) non contano come acqua: in estate possono essere asciutte
ACQUA_MARE = True          # il mare (WL = 253) conta come corpo idrico (zone costiere)
ERBA_PESO_SUOLO_VERDE = 0.15   # meta del peso della copertura arborea (PESO_V_VERDE = 0,30) nel sotto-indice descrittivo «suolo e verde»
MIN_VALIDI = 0.8           # quota minima di pixel validi in una zona per calcolare il valore (come edh_socio.raster_zonal_mean)

COLONNE = ("erba_pct", "acqua_pct", "acqua_dist_media_m", "acqua_dist_min_m", "acqua_entro_raggio_pct")
ERBA = ("erba_pct",)
ACQUA = ("acqua_pct", "acqua_dist_media_m", "acqua_dist_min_m", "acqua_entro_raggio_pct")
ETICHETTE = {
    "erba_pct": "Copertura erbacea",
    "acqua_pct": "Acqua (quota di superficie)",
    "acqua_dist_media_m": "Distanza media dal corpo idrico più vicino",
    "acqua_dist_min_m": "Distanza minima dal corpo idrico più vicino",
    "acqua_entro_raggio_pct": "Superficie entro il raggio da un corpo idrico",
}
UNITA = {"erba_pct": "%", "acqua_pct": "%", "acqua_dist_media_m": "m", "acqua_dist_min_m": "m", "acqua_entro_raggio_pct": "%"}
CMAP = {"erba_pct": "YlGn", "acqua_pct": "Blues", "acqua_dist_media_m": "Blues_r", "acqua_dist_min_m": "Blues_r", "acqua_entro_raggio_pct": "Blues"}
NOME_FILE = {"erba_pct": "erba_copertura.png", "acqua_pct": "acqua_quota.png", "acqua_dist_media_m": "acqua_distanza_media.png",
             "acqua_dist_min_m": "acqua_distanza_minima.png", "acqua_entro_raggio_pct": "acqua_entro_raggio.png"}
DESCRIZIONI = {
    "erba_pct": "Quota della superficie della zona coperta da erba (prati e vegetazione erbacea, permanenti e temporanei) nell'anno indicato, da Copernicus Herbaceous Cover a 10 m.",
    "acqua_pct": "Quota della superficie della zona coperta da acqua (fiumi, laghi, canali, mare; senza acque temporanee) da Copernicus High Resolution Water Layer a 10 m.",
    "acqua_dist_media_m": "Distanza media dei punti della zona dal corpo idrico più vicino; i punti più lontani del raggio contano come il raggio, perciò il valore non supera il raggio.",
    "acqua_dist_min_m": "Distanza minima tra la zona e il corpo idrico più vicino (0 se l'acqua è dentro la zona); n.d. se non c'è acqua entro il raggio.",
    "acqua_entro_raggio_pct": "Quota della superficie della zona che dista dal corpo idrico più vicino meno del raggio dichiarato.",
}
FONTI = {
    "erba": "Copernicus Land Monitoring Service, Herbaceous Cover 10 m annuale (clms_vlcc_herbaceous-cover_europe_10m_yearly_v1) via Copernicus Data Space",
    "acqua": "Copernicus Land Monitoring Service, High Resolution Water Layer 10 m, ogni tre anni (clms_wsi_high-resolution-water-layer_europe_*_10m_3yearly_v1) via Copernicus Data Space",
}
INTRO_REPORT = ("Copertura erbacea (Copernicus Herbaceous Cover, 10 m, annuale) e corpi idrici (Copernicus High Resolution Water Layer, 10 m) per zona, con la distanza dal corpo idrico più vicino entro un raggio dichiarato. "
                "La copertura erbacea entra nel sotto-indice descrittivo «suolo e verde» con peso minore di quello della copertura arborea e non cambia E, V e il rischio complessivo; i corpi idrici sono solo descrittivi "
                "e non entrano nel rischio. Sono osservazioni del presente, non proiezioni. Quote per zona e distanze sono elaborazioni dei dati originali: This publication has been prepared using European Union's Copernicus Land Monitoring Service information.")
MOTIVAZIONE_PESO = (
    "L'erba pesa la metà della copertura arborea (0,15 contro 0,30) nel sotto-indice descrittivo «suolo e verde». Motivo: le revisioni della letteratura trovano un raffrescamento "
    "dell'aria nei siti verdi (in media circa 1 °C in meno di giorno in un parco rispetto all'edificato, Bowler et al. 2010) con parchi con alberi più freschi, e per i prati un raffrescamento "
    "della superficie (fino a 24 °C in meno di asfalto o calcestruzzo, contro 19 °C per l'ombra degli alberi) ma un effetto trascurabile sulla temperatura dell'aria e del globo, "
    "mentre l'ombra degli alberi la riduce di 5-7 °C (Armson et al. 2012): per il comfort delle persone gli alberi contano di più. Il rapporto 1:2 è una scelta di progetto motivata, non calibrata: "
    "si cambia con ERBA_PESO_SUOLO_VERDE.")
LIMITI = (
    "La copertura erbacea di Copernicus è una mappa di classe (0/1) a 10 m: distingue l'erba da altri usi ma non lo stato idrico (un prato secco in estate conta come erba) né la qualità del verde.",
    "La quota di erba e quella di NDVI (verde da NDVI) misurano in parte la stessa vegetazione: nel sotto-indice «suolo e verde» si sovrappongono sui prati; per questo hanno pesi separati e il sotto-indice è solo descrittivo.",
    "La quota di acqua e le distanze sono descrittive: l'effetto raffrescante dei corpi idrici dipende da vento, forma dell'area urbana e dimensione dell'acqua (Völker et al. 2013) e non è stimato qui.",
    "La distanza è misurata tra centri di pixel di 10 m, in linea d'aria, entro il raggio dichiarato: oltre il raggio l'acqua non è cercata; i pixel con nuvola o ombra (WL = 205) sono esclusi dalla quota ma non contano come acqua per la distanza.",
    "High Resolution Water Layer è aggiornato ogni tre anni: l'acqua di un anno intermedio può essere cambiata; i corpi idrici piccoli (inferiori a un pixel) e coperti da vegetazione possono mancare.",
)


def nome_colonna(col):
    return ETICHETTE.get(col)


def unita_colonna(col):
    return UNITA.get(col, "")


def parametri_modello(peso_erba_suolo_verde=ERBA_PESO_SUOLO_VERDE):
    return {"peso_erba_suolo_verde": float(peso_erba_suolo_verde)}


# ---------------------------------------------------------------- calcolo per zona
def _trasformazione(da):
    from rasterio.transform import from_origin
    xs, ys = np.asarray(da["x"].values, float), np.asarray(da["y"].values, float)
    dx = float(xs[1] - xs[0]) if len(xs) > 1 else 10.0
    dy = float(ys[0] - ys[1]) if len(ys) > 1 else 10.0
    if dy < 0:
        raise ValueError("Raster con y crescente non supportato (atteso dall'alto verso il basso)")
    return from_origin(float(xs[0]) - dx / 2.0, float(ys[0]) + dy / 2.0, dx, dy), abs(dx)


def etichette_zone(da, zones, crs):
    """Array interi (stessa forma del raster): 1..n = zona i-esima (ordine di `zones`), 0 = fuori. Una zona senza pixel riceve il pixel del centroide (con avviso)."""
    from rasterio import features
    z = zones.to_crs(crs)
    tr, _ = _trasformazione(da)
    shapes = [(g, i + 1) for i, g in enumerate(z.geometry) if g is not None and not g.is_empty]
    lab = features.rasterize(shapes, out_shape=(da.sizes["y"], da.sizes["x"]), transform=tr, fill=0, dtype="int32", all_touched=False)
    presenti = set(np.unique(lab).tolist())
    xs, ys = da["x"].values, da["y"].values
    for i, g in enumerate(z.geometry):
        if g is None or g.is_empty or (i + 1) in presenti:
            continue
        c = g.centroid
        j, k = int(np.abs(ys - c.y).argmin()), int(np.abs(xs - c.x).argmin())
        if lab[j, k] == 0:
            lab[j, k] = i + 1
        warnings.warn(f"Zona {i} piu piccola di un pixel: usato il pixel del centroide")
    return lab


def _quota(lab, n, valido, positivo):
    """Quota % di `positivo` tra i pixel validi di ogni zona (NaN se i validi sono meno di MIN_VALIDI dei pixel della zona)."""
    tot = np.bincount(lab.ravel(), minlength=n + 1)[1:]
    val = np.bincount(lab[valido].ravel(), minlength=n + 1)[1:]
    pos = np.bincount(lab[valido & positivo].ravel(), minlength=n + 1)[1:]
    with np.errstate(divide="ignore", invalid="ignore"):
        q = np.where((tot > 0) & (val >= MIN_VALIDI * tot) & (val > 0), 100.0 * pos / val, np.nan)
    return q


def erba_per_zona(her, zones, crs=None):
    """Quota % di erba per zona dal raster HER (DataArray 0/1, NaN = nodata). Ritorna Series indicizzata come zones.index."""
    crs = crs or her.attrs.get("crs")
    lab = etichette_zone(her, zones, crs)
    v = np.asarray(her.values, float)
    ok = np.isfinite(v) & ((v == 0) | (v == 1))
    return pd.Series(_quota(lab, len(zones), ok, v == 1), index=zones.index, name="erba_pct")


def maschera_acqua(wl, temporanea=ACQUA_TEMPORANEA, mare=ACQUA_MARE):
    """(valido, acqua): pixel validi (WL 0, 1, 2 e mare 253; 205 = nuvola/ombra e NaN esclusi) e pixel d'acqua."""
    v = np.asarray(wl.values if hasattr(wl, "values") else wl, float)
    valido = np.isfinite(v) & np.isin(v, [WL_ASCIUTTO, WL_PERMANENTE, WL_TEMPORANEA, WL_MARE])
    classi = [WL_PERMANENTE] + ([WL_TEMPORANEA] if temporanea else []) + ([WL_MARE] if mare else [])
    return valido, np.isin(v, classi)


def raggio_effettivo(raggio_m=RAGGIO_ACQUA_M, margin_km=None):
    """Il raggio in metri, ridotto al margine di ricerca: oltre il margine il raster non contiene l'acqua e la distanza non sarebbe esatta. Ritorna (raggio, avviso o None)."""
    r = float(raggio_m)
    if not np.isfinite(r) or r <= 0:
        raise ValueError(f"RAGGIO_ACQUA_M: numero positivo in metri (ricevuto {raggio_m!r})")
    m = MG.metri(margin_km)
    if r > m:
        return m, f"raggio dall'acqua ridotto da {r:g} m al margine di ricerca ({m:g} m): oltre il margine il raster non contiene i corpi idrici"
    return r, None


def acqua_per_zona(wl, zones, crs=None, raggio_m=RAGGIO_ACQUA_M, temporanea=ACQUA_TEMPORANEA, mare=ACQUA_MARE, margin_km=None):
    """Quota d'acqua e distanze dal corpo idrico per zona. Ritorna (DataFrame con ACQUA e indice di zones, avvisi). Distanze in linea d'aria tra centri di pixel (distanza euclidea esatta)."""
    from scipy.ndimage import distance_transform_edt
    crs = crs or wl.attrs.get("crs")
    lab = etichette_zone(wl, zones, crs)
    n = len(zones)
    raggio, av = raggio_effettivo(raggio_m, margin_km)
    avvisi = [av] if av else []
    valido, acqua = maschera_acqua(wl, temporanea, mare)
    out = pd.DataFrame(np.nan, index=zones.index, columns=list(ACQUA))
    out["acqua_pct"] = _quota(lab, n, valido, acqua)
    if not acqua.any():
        avvisi.append("nessun pixel d'acqua nell'area di ricerca: distanze n.d. (acqua oltre il margine di ricerca o assente)")
        return out, avvisi
    _, res = _trasformazione(wl)
    d = distance_transform_edt(~acqua, sampling=res)
    entro = d <= raggio
    dm = np.minimum(d, raggio)
    tot = np.bincount(lab.ravel(), minlength=n + 1)[1:]
    con = np.bincount(lab[entro].ravel(), minlength=n + 1)[1:]
    somma = np.bincount(lab.ravel(), weights=dm.ravel(), minlength=n + 1)[1:]
    minimo = np.full(n + 1, np.inf)
    np.minimum.at(minimo, lab.ravel(), d.ravel())
    minimo = minimo[1:]
    with np.errstate(divide="ignore", invalid="ignore"):
        any_acqua = con > 0
        out["acqua_dist_media_m"] = np.where(any_acqua & (tot > 0), somma / tot, np.nan)
        out["acqua_dist_min_m"] = np.where(any_acqua, minimo, np.nan)
        out["acqua_entro_raggio_pct"] = np.where(tot > 0, 100.0 * con / tot, np.nan)
    return out, avvisi


def calcola(her=None, wl=None, zones=None, crs_her=None, crs_wl=None, raggio_m=RAGGIO_ACQUA_M, temporanea=ACQUA_TEMPORANEA, mare=ACQUA_MARE, margin_km=None):
    """Tabella COLONNE per zona (indice = zone_id se presente) dai raster HER e WL gia in memoria (anche uno solo). Ritorna (tab, avvisi)."""
    avvisi = []
    idx = zones["zone_id"].astype(str).values if "zone_id" in zones.columns else zones.index.astype(str).values
    tab = pd.DataFrame(np.nan, index=range(len(zones)), columns=list(COLONNE))
    z = zones.reset_index(drop=True)
    if her is not None:
        tab["erba_pct"] = erba_per_zona(her, z, crs_her).values
    if wl is not None:
        a, av = acqua_per_zona(wl, z, crs_wl, raggio_m, temporanea, mare, margin_km)
        for c in ACQUA:
            tab[c] = a[c].values
        avvisi += av
    tab.index = pd.Index(idx, name="zone_id")
    return tab, avvisi


def aggiungi_a_zone(zones, tab, meta=None):
    """Copia delle zone con le colonne COLONNE (per zone_id; NaN = n.d.). Le colonne senza valori non sono aggiunte. attrs['erba_acqua_stato'] = meta."""
    z = zones.copy()
    z.attrs = dict(getattr(zones, "attrs", {}) or {})
    chiave = z["zone_id"].astype(str) if "zone_id" in z.columns else pd.Series(z.index.astype(str), index=z.index)
    for c in COLONNE:
        if c in tab.columns and pd.to_numeric(tab[c], errors="coerce").notna().any():
            z[c] = chiave.map(pd.to_numeric(tab[c], errors="coerce")).values
    if meta:
        z.attrs["erba_acqua_stato"] = dict(meta)
    return z


def disponibili(zones, colonne=COLONNE):
    return [c for c in colonne if c in zones.columns and pd.to_numeric(zones[c], errors="coerce").notna().any()]


def sintesi_valori(zones, colonne=COLONNE):
    """Tabella dei valori d'area: Indicatore, Zone con dato, Min, Mediana, Media, Max."""
    righe = []
    for c in disponibili(zones, colonne):
        v = pd.to_numeric(zones[c], errors="coerce").dropna()
        righe.append({"Indicatore": ETICHETTE[c] + (f" [{UNITA[c]}]" if UNITA[c] else ""), "Zone con dato": int(len(v)), "Min": float(v.min()), "Mediana": float(v.median()),
                      "Media": float(v.mean()), "Max": float(v.max())})
    return pd.DataFrame(righe, columns=["Indicatore", "Zone con dato", "Min", "Mediana", "Media", "Max"])


# ---------------------------------------------------------------- strati per le mappe
def strato_erba(her, crs):
    """(DataArray in %, crs) per le mappe: 100 dove c'e erba, 0 altrove, NaN = nodata."""
    v = np.asarray(her.values, float)
    return her.copy(data=np.where(np.isfinite(v) & ((v == 0) | (v == 1)), v * 100.0, np.nan)), crs


def strato_acqua(wl, crs, temporanea=ACQUA_TEMPORANEA, mare=ACQUA_MARE):
    """(DataArray 100 dove c'e acqua, NaN altrove: lo sfondo resta trasparente, crs)."""
    _, acqua = maschera_acqua(wl, temporanea, mare)
    return wl.copy(data=np.where(acqua, 100.0, np.nan)), crs


def strati_zone(zones, colonne=COLONNE):
    """Strati per zona della mappa 7b (edh_gridmap.save_stat_map(..., zone_layers=...)); stesso formato di edh_sentinel_analisi.strati_zone."""
    import matplotlib
    import matplotlib.pyplot as plt
    out = []
    for c in disponibili(zones, colonne):
        v = pd.to_numeric(zones[c], errors="coerce")
        lo, hi = (0.0, 100.0) if UNITA[c] == "%" else (0.0, max(float(v.max()), 1.0))
        pal = [matplotlib.colors.to_hex(plt.get_cmap(CMAP[c])(x)) for x in np.linspace(0, 1, 9)]
        out.append({"key": c, "label": ETICHETTE[c], "unit": UNITA[c], "values": [float(x) if np.isfinite(x) else None for x in v.values], "lo": lo, "hi": hi, "pal": pal,
                    "nd": 1})
    return out


# ---------------------------------------------------------------- dati: CDSE con cache
def anni_in_cache(cache_dir, collezione, banda):
    """Anni dei raster gia in cache (cache_dir/cdse) per la collezione e banda (anche con finestra temporale ampia), in ordine decrescente."""
    if cache_dir is None:
        return []
    pref = re.sub(r"[^A-Za-z0-9_.-]", "_", f"{collezione}_{banda}")
    anni = set()
    for p in (Path(cache_dir) / "cdse").glob(pref + "*.nc"):
        m = re.match(r"(?:f\d{8})?_(\d{4})_", p.name[len(pref):])
        if m:
            anni.add(int(m.group(1)))
    return sorted(anni, reverse=True)


class _SenzaRete:
    """Sessione che non esce in rete: con cache presente il raster si legge, altrimenti l'errore e chiaro e senza richieste."""
    def post(self, *a, **k):
        raise ConnectionError("nessuna credenziale CDSE: richiesta non eseguita")


def _anno(zones, collezione, banda, anno, anno_min, token, margin_km, cache_dir, session, sleep):
    """(anno, origine, dettaglio): anno intero indicato, oppure «auto»: ultimo anno del catalogo CDSE (con token) o, senza token, l'ultimo anno in cache."""
    if str(anno).strip().lower() not in ("auto", "", "none"):
        return int(anno), "indicato", f"anno indicato: {int(anno)}"
    if token:
        r = AD.ultimo_anno_collezione(zones, collezione, token, session=session, margin_km=margin_km, anno_min=anno_min, sleep=sleep)
        return int(r["anno"]), r["origine"], r["dettaglio"]
    in_cache = [a for a in anni_in_cache(cache_dir, collezione, banda) if a >= anno_min]
    if in_cache:
        return in_cache[0], "cache", f"senza credenziali: ultimo anno presente in cache ({in_cache[0]})"
    return max(int(anno_min), __import__("datetime").date.today().year - 1), "ripiego", "senza credenziali e senza cache: nessun dato"


def _tentativi(anno, anno_min, anni_riferimento, anni_ripiego):
    """Elenco ordinato di (anno, finestra_da) da provare partendo da anno. Prodotti annuali (anni_riferimento None): anno, poi al massimo anni_ripiego anni precedenti (>= anno_min),
    solo con la finestra standard (1 gennaio - 31 dicembre). Prodotti multi-annuali (anni_riferimento = anni di edizione, es. HRWL 2024 e 2021): per ogni edizione <= anno prima la finestra
    standard, poi la finestra ampia dal 1 settembre 2016 (la data del prodotto nel catalogo BYOC non e documentata)."""
    if anni_riferimento:
        out = []
        for y in sorted((y for y in anni_riferimento if y <= anno and y >= anno_min), reverse=True):
            out += [(y, None), (y, FINESTRA_AMPIA_DA)]
        return out or [(anno, None)]
    return [(y, None) for y in range(anno, max(int(anno_min), anno - int(anni_ripiego)) - 1, -1)]


def _scarica(zones, collezione, banda, anno, anno_min, valid_max, token, margin_km, cache_dir, session, quota, sleep, anno_auto=True, anni_riferimento=None, anni_ripiego=ANNI_RIPIEGO_HER):
    a, origine, dettaglio = _anno(zones, collezione, banda, anno, anno_min, token, margin_km, cache_dir, session, sleep)
    sess = session if token else _SenzaRete()
    ultimo = None
    prove = []
    for y, fin in _tentativi(a, anno_min, anni_riferimento, anni_ripiego):
        try:
            da, crs = AD.fetch_cdse_raster(zones, collezione, banda, y, token, res=10.0, margin_km=margin_km, valid_max=valid_max, session=sess, cache_dir=cache_dir, quota=quota,
                                           anno_min=anno_min, sleep=(sleep if token else (lambda s: None)), finestra_da=fin)
        except (RuntimeError, ConnectionError) as ex:
            if token and "Nessun pixel valido" not in str(ex):
                raise
            ultimo = ex
            prove.append(f"{y}{' (finestra dal ' + fin + ')' if fin else ''}")
            continue
        da.attrs["crs"] = crs
        info = {"anno": y, "origine_anno": origine, "dettaglio_anno": dettaglio}
        if prove:
            info["dettaglio_anno"] = f"{dettaglio}; senza pixel validi per: {', '.join(prove)}; usato {y}{' con finestra temporale dal ' + fin if fin else ''}"
        if fin:
            info["finestra_da"] = fin
        return da, crs, info
    if not token:
        raise ultimo                                  # senza credenziali e senza cache: stesso messaggio di prima
    raise RuntimeError(f"{ultimo}; provati: {', '.join(prove)}")


def esegui(zones, cache_dir=None, token=None, anno_erba="auto", anno_acqua="auto", raggio_m=RAGGIO_ACQUA_M, temporanea=ACQUA_TEMPORANEA, mare=ACQUA_MARE, margin_km=None,
           her_collection=HER_COLLECTION, hrwl_collection=HRWL_COLLECTION, session=None, quota=None, sleep=None):
    """Scarica (o legge dalla cache) HER e HRWL sulle zone e calcola COLONNE. Non solleva eccezioni di rete: un indicatore non ottenuto e n.d. e il motivo e in meta['avvisi'].
    Ritorna dict(tab, meta, strati, zones): meta = dict(stato 'completo' | 'parziale' | 'non_eseguito', erba/acqua = dict(anno, origine_anno, dettaglio_anno, fonte), raggio_m,
    parametri, avvisi, fonti, quota); strati = {'erba': (DataArray %, crs), 'acqua': (DataArray, crs)} per le mappe."""
    import time
    sleep = sleep or time.sleep
    margin_km = MG.risolvi(margin_km)
    avvisi, strati, meta = [], {}, {"erba": None, "acqua": None, "raggio_m": float(raggio_m), "margine_km": margin_km, "acqua_temporanea": bool(temporanea), "acqua_mare": bool(mare)}
    rast = {}
    for chiave, coll, banda, anno, amin, vmax in (("erba", her_collection, HER_BANDA, anno_erba, HER_ANNO_MIN, 1), ("acqua", hrwl_collection, HRWL_BANDA, anno_acqua, HRWL_ANNO_MIN, 253)):
        try:
            da, crs, info = _scarica(zones, coll, banda, anno, amin, vmax, token, margin_km, cache_dir, session, quota, sleep,
                                     anni_riferimento=(HRWL_ANNI if chiave == "acqua" else None))
            rast[chiave] = (da, crs)
            meta[chiave] = dict(info, fonte=FONTI[chiave], collezione=coll)
        except Exception as ex:
            motivo = str(ex)[:200]
            if not token:
                motivo = "mancano le credenziali CDSE e il raster non e in cache" if "credenziale" in motivo or isinstance(ex, (ConnectionError, RuntimeError)) else motivo
            avvisi.append(f"{'copertura erbacea' if chiave == 'erba' else 'corpi idrici'} non ottenuti ({type(ex).__name__}: {motivo}): indicatori n.d., nessuno zero sostitutivo")
    tab, av = calcola(rast["erba"][0] if "erba" in rast else None, rast["acqua"][0] if "acqua" in rast else None, zones,
                      rast["erba"][1] if "erba" in rast else None, rast["acqua"][1] if "acqua" in rast else None, raggio_m, temporanea, mare, margin_km)
    avvisi += av
    if "erba" in rast:
        strati["erba"] = strato_erba(*rast["erba"])
    if "acqua" in rast:
        strati["acqua"] = strato_acqua(*rast["acqua"], temporanea=temporanea, mare=mare)
    meta["stato"] = "completo" if len(rast) == 2 else ("parziale" if rast else "non_eseguito")
    meta["avvisi"] = avvisi
    meta["fonti"] = [FONTI[k] for k in ("erba", "acqua") if k in rast]
    meta["quota"] = quota.riepilogo() if quota is not None and hasattr(quota, "riepilogo") else None
    meta["parametri"] = dict(RAGGIO_ACQUA_M=float(raggio_m), ACQUA_TEMPORANEA=bool(temporanea), ACQUA_MARE=bool(mare))
    return {"tab": tab, "meta": meta, "strati": strati, "zones": aggiungi_a_zone(zones, tab, meta)}
