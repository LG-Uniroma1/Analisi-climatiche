"""Mappe dei dati di esposizione e vulnerabilita: sezioni ISTAT, ospedali, scuole, strutture per anziani, impermeabilizzazione, verde e consumo di suolo.

Gli strati vengono raccolti durante l'arricchimento delle zone (parametro `strati` di edh_sensibili.enrich_zones_complete e di edh_open_data.enrich_zones_open: dict riempito sul posto,
senza cambiare le zone arricchite). Qui si normalizzano (prepara_strati), si disegnano in una pagina HTML interattiva autonoma (spec_mappa/salva_mappe con edh_mappa_web; la folium di mappa_interattiva resta solo come alternativa) e in mappe PNG singole per tema
(png_tema/png_temi: esposizione_<tema>.png a larghezza utile di pagina, quelle che vanno nel report; png_esposizione a sei pannelli resta solo come panoramica opzionale),
e si prepara la sezione del report Word (add_section, richiamata da edh_report_layout.build_report con esposizione_png=...).

Scelte:
- i raster (HRL Imperviousness, copertura arborea, consumo di suolo ISPRA/SNPA) sono ricampionati con il vicino piu prossimo su una griglia lon/lat di al piu `max_px` pixel per lato, solo per la visualizzazione: nessun valore dei calcoli di rischio viene letto da qui;
- il consumo di suolo e un ripiego (proxy) dell'impermeabilizzazione, non e HRL Imperviousness: la mappa lo mostra come strato a parte; senza raster HRL
  la mappa d'impermeabilizzazione e quella del proxy per zona, titolo «Impermeabilizzazione: consumo di suolo ISPRA 2024 (proxy)», con la nota sulla fonte;
- ISTAT: densita = pop_tot / area della sezione (EPSG:3035, equivalente) in ab/km2; anziani_pct = 100 * pop_65p / pop_tot; sezioni senza popolazione restano senza valore;
- un conteggio zero di strutture non prova l'assenza di strutture (OpenStreetMap e incompleto, gli elenchi ufficiali coprono solo una parte).
Provato solo con dati sintetici (test_mappe_esposizione.py); non provato con ISTAT, Overture, Overpass, ISPRA, Copernicus o dati EDH reali ne in Colab.
Il PNG usa matplotlib.figure.Figure (nessun pyplot, nessuno stato globale).
"""
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd

CATEGORIE = {"ospedale": ("Ospedali", "#d62728"), "scuola": ("Scuole", "#1f77b4"), "struttura_anziani": ("Strutture per anziani", "#9467bd")}
CLASSI_SUOLO = {1: ("Consumo permanente", "#f57a7a"), 2: ("Consumo permanente (viabilita)", "#ffbee8"), 3: ("Consumo reversibile", "#ffd37f")}
LIMITI = ["Gli elenchi ufficiali possono coprire solo una parte delle strutture; OpenStreetMap è incompleto: un conteggio zero non prova l'assenza di strutture.",
          "Se le coordinate derivano dalla geocodifica degli indirizzi, la posizione è approssimata e può essere sbagliata.",
          "Le mappe rappresentano i dati usati nell'elaborazione, ricampionati per la visualizzazione: non sono una verifica indipendente dei dati."]
AVVERTENZA_ZERO = "Un conteggio pari a zero non prova l'assenza di strutture: OpenStreetMap e incompleto e gli elenchi ufficiali coprono solo una parte."


# ---------------------------------------------------------------- strati vettoriali
def sezioni_istat(census):
    """Sezioni ISTAT in EPSG:4326 con densita_ab_km2 e anziani_pct. None se mancano censimento, geometria o popolazione."""
    if census is None or not isinstance(census, gpd.GeoDataFrame) or len(census) == 0 or "pop_tot" not in census.columns:
        return None
    g = census.copy()
    pop = pd.to_numeric(g["pop_tot"], errors="coerce")
    area_km2 = g.to_crs(3035).geometry.area / 1e6
    g["densita_ab_km2"] = np.where((area_km2 > 0) & pop.notna(), pop / area_km2.where(area_km2 > 0), np.nan)
    if "pop_65p" in g.columns:
        old = pd.to_numeric(g["pop_65p"], errors="coerce")
        g["anziani_pct"] = np.where((pop > 0) & old.notna(), 100.0 * old / pop.where(pop > 0), np.nan)
    else:
        g["anziani_pct"] = np.nan
    cols = [c for c in ("pop_tot", "pop_65p", "densita_ab_km2", "anziani_pct") if c in g.columns]
    return gpd.GeoDataFrame(g[cols], geometry=g.geometry, crs=g.crs).to_crs(4326)


def punti_funzioni(ufficiali=None, osm=None, dedupe_m=50):
    """Punti delle funzioni sensibili (EPSG:4326): colonne categoria, nome, fonte_dato, geometry. Ufficiali (e Overture) piu OSM. None se vuoto.
    dedupe_m (default 50, come edh_pipeline.enrich_zones_socio): un punto OSM entro dedupe_m metri da un punto ufficiale della stessa categoria non e mostrato, con la stessa regola
    (edh_socio.osm_duplicati) con cui non e contato nelle zone: punti mostrati e punti contati coincidono. dedupe_m=None: nessuna deduplicazione (comportamento precedente)."""
    parti = []
    if ufficiali is not None and len(ufficiali):
        u = ufficiali.to_crs(4326) if ufficiali.crs is not None else ufficiali.set_crs(4326)
        d = pd.DataFrame({"categoria": u["categoria"].astype("string"),
                          "nome": u["nome"].astype("string") if "nome" in u.columns else pd.Series([pd.NA] * len(u), dtype="string"),
                          "fonte_dato": u["fonte_dato"].astype("string") if "fonte_dato" in u.columns else pd.Series(["ufficiale"] * len(u), dtype="string")})
        parti.append(gpd.GeoDataFrame(d, geometry=u.geometry.values, crs=4326))
    if osm is not None and len(osm):
        o = osm.to_crs(4326) if osm.crs is not None else osm.set_crs(4326)
        if dedupe_m and parti:
            import edh_socio as SO
            uf = pd.concat([p[["categoria", "geometry"]] for p in parti], ignore_index=True)
            uf = gpd.GeoDataFrame({"categoria": uf["categoria"].astype(object).values}, geometry=uf.geometry.values, crs=4326)
            oo = gpd.GeoDataFrame({"categoria": o["categoria"].astype(object).values}, geometry=o.geometry.values, crs=4326)
            o = o[~SO.osm_duplicati(oo, uf, dedupe_m)].reset_index(drop=True)
        d = pd.DataFrame({"categoria": o["categoria"].astype("string"),
                          "nome": o["nome"].astype("string") if "nome" in o.columns else pd.Series([pd.NA] * len(o), dtype="string"),
                          "fonte_dato": pd.Series(["OpenStreetMap"] * len(o), dtype="string")})
        parti.append(gpd.GeoDataFrame(d, geometry=o.geometry.values, crs=4326))
    if not parti:
        return None
    g = gpd.GeoDataFrame(pd.concat(parti, ignore_index=True), geometry="geometry", crs=4326)
    g = g[g.geometry.notna() & ~g.geometry.is_empty]
    return g.reset_index(drop=True) if len(g) else None


# ---------------------------------------------------------------- raster -> immagine lon/lat
def _estremi_4326(x, y, crs, t):
    xs = np.concatenate([np.linspace(x[0], x[-1], 25), np.full(25, x[0]), np.full(25, x[-1]), np.linspace(x[0], x[-1], 25)])
    ys = np.concatenate([np.full(25, y[0]), np.linspace(y[0], y[-1], 25), np.linspace(y[0], y[-1], 25), np.full(25, y[-1])])
    lon, lat = t.transform(xs, ys)
    return float(np.nanmin(lon)), float(np.nanmin(lat)), float(np.nanmax(lon)), float(np.nanmax(lat))


def _ricampiona(x, y, valori, crs, max_px=700):
    """Vicino piu prossimo di una griglia regolare (coordinate x, y in `crs`, passo regolare con segno) su una griglia lon/lat. Ritorna (valori float HxW con NaN, (w, s, e, n))."""
    from pyproj import Transformer
    x, y, v = np.asarray(x, float), np.asarray(y, float), np.asarray(valori, float)
    if v.ndim != 2 or v.shape != (len(y), len(x)) or len(x) < 1 or len(y) < 1:
        raise ValueError("Raster 2D con coordinate x, y coerenti richiesto")
    dx = (x[1] - x[0]) if len(x) > 1 else 1.0
    dy = (y[1] - y[0]) if len(y) > 1 else 1.0
    t_dir = Transformer.from_crs(crs, 4326, always_xy=True)
    t_inv = Transformer.from_crs(4326, crs, always_xy=True)
    w, s, e, n = _estremi_4326(x, y, crs, t_dir)
    coslat = max(np.cos(np.radians((s + n) / 2)), 0.05)
    larg, alt = (e - w) * coslat, (n - s)
    if larg <= 0 or alt <= 0:
        raise ValueError("Estensione del raster nulla")
    nx = int(np.clip(round(max_px * min(1.0, larg / alt)), 1, max_px))
    ny = int(np.clip(round(max_px * min(1.0, alt / larg)), 1, max_px))
    lon = w + (np.arange(nx) + 0.5) * (e - w) / nx
    lat = n - (np.arange(ny) + 0.5) * (n - s) / ny
    LON, LAT = np.meshgrid(lon, lat)
    X, Y = t_inv.transform(LON, LAT)
    i = np.rint((X - x[0]) / dx).astype(np.int64)
    j = np.rint((Y - y[0]) / dy).astype(np.int64)
    ok = (i >= 0) & (i < len(x)) & (j >= 0) & (j < len(y)) & np.isfinite(X) & np.isfinite(Y)
    out = np.full((ny, nx), np.nan)
    out[ok] = v[j[ok], i[ok]]
    return out, (w, s, e, n)


def overlay_da(da, crs, nome, unita="%", vmin=0.0, vmax=100.0, cmap="viridis", max_px=700, valid_range=None):
    """Overlay da un DataArray 2D (dims y, x) in `crs`. dict(nome, valori, bounds, unita, vmin, vmax, cmap).
    valid_range=(lo, hi): i valori fuori intervallo (per esempio i codici HRL 254 e 255) diventano NaN, cioe trasparenti, invece di essere dipinti come il massimo."""
    vals = np.asarray(da.values, dtype=float)
    if valid_range is not None:
        vals = np.where((vals >= valid_range[0]) & (vals <= valid_range[1]), vals, np.nan)
    v, b = _ricampiona(da["x"].values, da["y"].values, vals, crs, max_px)
    return {"nome": nome, "valori": v, "bounds": b, "unita": unita, "vmin": vmin, "vmax": vmax, "cmap": cmap}


def overlay_suolo(soil, max_px=700):
    """Overlay del consumo di suolo da edh_soil.fetch_soil(...)['soil'] (dict codes, x0, y_top, res, crs). Solo le classi 1, 2, 3 (consumo); le altre sono trasparenti."""
    codes = np.asarray(soil["codes"])
    h, w = codes.shape
    res = float(soil["res"])
    x = soil["x0"] + (np.arange(w) + 0.5) * res
    y = soil["y_top"] - (np.arange(h) + 0.5) * res
    v = np.where(np.isin(codes, list(CLASSI_SUOLO)), codes, 0).astype(float)
    v[v == 0] = np.nan
    r, b = _ricampiona(x, y, v, soil["crs"], max_px)
    return {"nome": "Consumo di suolo 2024 (SNPA/ISPRA)", "valori": r, "bounds": b, "unita": "classe", "classi": CLASSI_SUOLO}


def rgba(ov, alpha=170):
    """Array RGBA uint8 (HxWx4) dell'overlay; i NaN sono trasparenti."""
    import matplotlib
    import matplotlib.colors as mc
    v = ov["valori"]
    out = np.zeros(v.shape + (4,), dtype=np.uint8)
    ok = np.isfinite(v)
    if "classi" in ov:
        for k, (_, col) in ov["classi"].items():
            m = ok & (v == k)
            out[m, :3] = (np.array(mc.to_rgb(col)) * 255).round().astype(np.uint8)
            out[m, 3] = alpha
        return out
    vmin, vmax = ov["vmin"], ov["vmax"]
    norm = np.clip((v[ok] - vmin) / (vmax - vmin if vmax > vmin else 1.0), 0, 1)
    out[ok, :3] = (matplotlib.colormaps[ov["cmap"]](norm)[:, :3] * 255).round().astype(np.uint8)
    out[ok, 3] = alpha
    return out


# ---------------------------------------------------------------- impermeabilizzazione vera e ripiego
CODICI_HRL_NON_VALIDI = (254, 255)   # HRL Imperviousness Density: 254 = non classificabile (nuvole, ombre, neve), 255 = fuori area; 0 = non impermeabile, 1-100 = % di impermeabilizzazione
TITOLO_PROXY = "Impermeabilizzazione: consumo di suolo ISPRA 2024 (proxy)"
FONTE_PROXY = "consumo di suolo permanente 2024 (SNPA/ISPRA), non HRL Imperviousness"


def carica_impermeabilizzazione(src, zones, crs=None, nodata_codes=CODICI_HRL_NON_VALIDI):
    """Apre il raster di impermeabilizzazione indicato dall'utente (GeoTIFF, per esempio Copernicus HRL Imperviousness Density, oppure DataArray 2D con crs)
    e lo ritaglia attorno alle zone. I codici in nodata_codes (predefinito 254 e 255 di HRL) diventano NaN. Ritorna (DataArray, crs); solleva se il file non si legge."""
    import edh_open_data as O
    return O.load_raster(src, zones, crs=crs, nodata_codes=nodata_codes)


def stato_impermeabilizzazione(zones, strati=None):
    """Da dove viene l'impermeabilizzazione mostrata e usata. `strati` = dict di prepara_strati (o quello grezzo di enrich_zones_complete).
    Ritorna dict(stato, testo, origine) con stato in: 'raster' (colonna calcolata dal raster indicato), 'proxy' (colonna = consumo di suolo permanente, nessun raster),
    'proxy_con_raster_visualizzato' (le zone usano il proxy ma nelle mappe c'e il raster), 'non_dichiarata' (colonna presente senza fonte dichiarata), 'assente'."""
    strati = strati or {}
    attrs = getattr(zones, "attrs", None) or {}
    fonti = attrs.get("fonti_dati_aperti") if isinstance(attrs.get("fonti_dati_aperti"), dict) else {}
    ha_colonna = zones is not None and "impermeabilizzazione_pct" in getattr(zones, "columns", [])
    ha_raster = strati.get("impermeabilizzazione") is not None
    proxy = str(attrs.get("impermeabilizzazione_fonte") or "").startswith("proxy")
    origine = strati.get("impermeabilizzazione_origine")
    if proxy and ha_raster:
        st = "proxy_con_raster_visualizzato"
        t = ("Le zone usano come impermeabilizzazione il ripiego " + FONTE_PROXY + ", perche il raster non era stato indicato quando sono state arricchite; "
             "nelle mappe il raster e mostrato, ma non entra nei calcoli. Per usarlo indicare il file in IMPERVIOUS_TIF_PATH e rieseguire le sezioni 5 e 5b.")
    elif proxy:
        st = "proxy"
        t = (TITOLO_PROXY + ". Non e un errore: il raster Copernicus HRL Imperviousness Density non e stato indicato (IMPERVIOUS_TIF_PATH vuoto), "
             "quindi per ogni zona si usa come impermeabilizzazione la quota di " + FONTE_PROXY + ". "
             "Per l'indicatore vero indicare il GeoTIFF HRL in IMPERVIOUS_TIF_PATH e rieseguire le sezioni 5 e 5b.")
    elif ha_raster or (ha_colonna and fonti.get("impermeabilizzazione")):
        st = "raster"
        t = ("Impermeabilizzazione dal raster indicato (Copernicus HRL Imperviousness Density, se e il file previsto): media dei pixel validi 0-100 per zona; "
             "i codici 254 (non classificabile) e 255 (fuori area) sono esclusi. Il consumo di suolo e mostrato a parte e non entra nel calcolo.")
    elif ha_colonna:
        st = "non_dichiarata"
        t = "La colonna impermeabilizzazione_pct e presente ma la sua fonte non e dichiarata nelle zone."
    else:
        st = "assente"
        t = "Impermeabilizzazione non disponibile per queste zone."
    return {"stato": st, "testo": t, "origine": origine}


# ---------------------------------------------------------------- raccolta strati
def prepara_strati(zones, strati=None, suolo=None, max_px=700, impermeabilizzazione_tif=None, crs_impermeabilizzazione=None):
    """Normalizza gli strati raccolti da enrich_zones_complete (dict `strati`) e il consumo di suolo (suolo = SOIL['soil']).
    Ritorna dict con chiavi: zone (4326), istat, funzioni, impermeabilizzazione, verde, suolo (None se mancano), errori (stringhe sugli strati non preparati),
    impermeabilizzazione_stato (dict di stato_impermeabilizzazione). Non solleva eccezioni per strato.
    impermeabilizzazione_tif: percorso del raster di impermeabilizzazione (o DataArray con crs_impermeabilizzazione), usato solo per le mappe se lo strato manca in `strati`;
    se non si legge, l'errore va in `errori` e le mappe ripiegano sul consumo di suolo. I valori fuori 0-100 (254, 255) non sono mai dipinti."""
    strati = dict(strati or {})
    err = []
    out = {"zone": zones.to_crs(4326) if zones is not None and len(zones) else None, "errori": err}
    if strati.get("impermeabilizzazione") is None and impermeabilizzazione_tif is not None and zones is not None and len(zones):
        try:
            strati["impermeabilizzazione"] = carica_impermeabilizzazione(impermeabilizzazione_tif, zones, crs=crs_impermeabilizzazione)
            strati["impermeabilizzazione_origine"] = "DataArray" if not isinstance(impermeabilizzazione_tif, (str, Path)) else str(impermeabilizzazione_tif)
        except Exception as ex:
            err.append(f"impermeabilizzazione (raster indicato): {type(ex).__name__}: {ex}; mappe e report ripiegano sul consumo di suolo")
    stato = stato_impermeabilizzazione(zones, strati)
    out["impermeabilizzazione_stato"] = stato
    raster_usato = stato["stato"] == "raster"

    def prova(chiave, f):
        try:
            out[chiave] = f()
        except Exception as ex:
            out[chiave] = None
            err.append(f"{chiave}: {type(ex).__name__}: {ex}")

    prova("istat", lambda: sezioni_istat(strati.get("istat")))
    prova("funzioni", lambda: punti_funzioni(strati.get("funzioni_ufficiali"), strati.get("osm"), strati.get("dedupe_m", 50)))
    mob = strati.get("mobilita")   # punti di mobilita (edh_mobilita.strati_mappa): solo per la mappa interattiva 7c, gruppo «Mobilita»
    if mob is not None and len(mob):
        out["mobilita"] = None
        prova("mobilita", lambda: mob.to_crs(4326))
    nome_imp = "Impermeabilizzazione (%) - raster indicato" + ("" if raster_usato else ", non usato nei calcoli delle zone")
    for chiave, nome, cmap, vr in (("impermeabilizzazione", nome_imp, "magma_r", (0, 100)), ("verde", "Copertura arborea (%)", "Greens", None)):
        s = strati.get(chiave)
        prova(chiave, (lambda s=s, nome=nome, cmap=cmap, vr=vr: overlay_da(s[0], s[1], nome, "%", 0.0, 100.0, cmap, max_px, valid_range=vr)) if s is not None else (lambda: None))
    prova("suolo", (lambda: overlay_suolo(suolo, max_px)) if suolo is not None else (lambda: None))
    if out.get("suolo") is not None and stato["stato"] in ("proxy", "proxy_con_raster_visualizzato"):
        out["suolo"]["nome"] += " - usato come ripiego dell'impermeabilizzazione"
    return out


def conteggi(strati):
    """Conteggio dei punti per categoria e fonte: DataFrame Categoria, Fonte, N (vuoto se non ci sono punti)."""
    f = strati.get("funzioni")
    if f is None or len(f) == 0:
        return pd.DataFrame(columns=["Categoria", "Fonte", "N"])
    d = f.assign(fonte_dato=f["fonte_dato"].fillna("n.d.").astype(str)).groupby(["categoria", "fonte_dato"]).size().reset_index(name="N")
    d["categoria"] = d["categoria"].map(lambda c: CATEGORIE.get(c, (c, ""))[0])
    return d.rename(columns={"categoria": "Categoria", "fonte_dato": "Fonte"})


def disponibilita(strati):
    """Dict strato -> True se presente (per le didascalie e i messaggi)."""
    return {k: strati.get(k) is not None for k in ("istat", "funzioni", "impermeabilizzazione", "verde", "suolo") + (("mobilita",) if "mobilita" in strati else ())}


# ---------------------------------------------------------------- mappa interattiva
def mappa_interattiva(strati, titolo="Esposizione e vulnerabilita", opacita=0.65):
    """Mappa folium con: zone, sezioni ISTAT (densita e anziani), punti per categoria, impermeabilizzazione, verde, consumo di suolo. Ritorna folium.Map.
    Gli strati assenti sono saltati. Servono almeno le zone o un altro strato per centrare la mappa (altrimenti ValueError)."""
    import folium
    import matplotlib
    import matplotlib.colors as mc
    from branca.colormap import LinearColormap
    zone = strati.get("zone")
    bb = []
    for k in ("zone", "istat", "funzioni"):
        g = strati.get(k)
        if g is not None and len(g):
            bb.append(g.total_bounds)
    for k in ("impermeabilizzazione", "verde", "suolo"):
        if strati.get(k) is not None:
            w, s, e, n = strati[k]["bounds"]
            bb.append([w, s, e, n])
    if not bb:
        raise ValueError("Nessuno strato da mostrare")
    bb = np.array(bb)
    w, s, e, n = float(bb[:, 0].min()), float(bb[:, 1].min()), float(bb[:, 2].max()), float(bb[:, 3].max())
    m = folium.Map(location=[(s + n) / 2, (w + e) / 2], zoom_start=13, tiles=None)
    import edh_scala_grafica as SG
    SG.scala_folium(m)                     # scala metrica in basso a sinistra, senza miglia
    folium.TileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
                     attr="Esri World Street Map", name="Stradale (Esri World Street Map)").add_to(m)
    folium.TileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
                     attr="Esri World Imagery", name="Satellite / ortofoto (Esri)").add_to(m)

    def coropleta(g, col, nome, cmap, show, caption):
        v = pd.to_numeric(g[col], errors="coerce")
        if not v.notna().any():
            return
        lo, hi = float(v.min()), float(v.max())
        if hi <= lo:
            hi = lo + 1e-9
        cm = LinearColormap([mc.to_hex(matplotlib.colormaps[cmap](x)) for x in np.linspace(0, 1, 9)], vmin=lo, vmax=hi, caption=caption)
        dd = g[[col, "pop_tot", "geometry"]].copy().rename(columns={col: "v"})
        dd["v"] = pd.to_numeric(dd["v"], errors="coerce")
        dd["etichetta"] = dd["v"].map(lambda x: "n.d." if pd.isna(x) else f"{x:,.1f}".replace(",", " ").replace(".", ","))
        dd["pop"] = dd["pop_tot"].map(lambda x: "n.d." if pd.isna(x) else f"{x:,.0f}".replace(",", " "))
        folium.GeoJson(dd[["v", "etichetta", "pop", "geometry"]].to_json(), name=nome, show=show,
                       style_function=lambda f, cm=cm: dict(fillColor=(cm(f["properties"]["v"]) if f["properties"].get("v") is not None else "#cccccc"),
                                                            color="#555555", weight=0.3, fillOpacity=opacita),
                       tooltip=folium.GeoJsonTooltip(["pop", "etichetta"], aliases=["Popolazione sezione", caption])).add_to(m)
        cm.add_to(m)

    ist = strati.get("istat")
    if ist is not None and len(ist):
        coropleta(ist, "densita_ab_km2", "ISTAT: densita di popolazione", "YlOrRd", True, "Densita (ab/km2)")
        coropleta(ist, "anziani_pct", "ISTAT: anziani 65+ (%)", "PuRd", False, "Anziani 65+ (%)")
    for k in ("impermeabilizzazione", "verde", "suolo"):
        ov = strati.get(k)
        if ov is not None:
            ww, ss, ee, nn = ov["bounds"]
            folium.raster_layers.ImageOverlay(image=rgba(ov), bounds=[[ss, ww], [nn, ee]], name=ov["nome"], opacity=0.8, show=False, interactive=False).add_to(m)
    f = strati.get("funzioni")
    if f is not None and len(f):
        for cat, (nome, col) in CATEGORIE.items():
            sub = f[f["categoria"] == cat]
            if not len(sub):
                continue
            fg = folium.FeatureGroup(name=f"{nome} ({len(sub)})", show=True)
            for nm, fonte, geom in zip(sub["nome"], sub["fonte_dato"], sub.geometry):
                testo = f"{nome[:-1] if nome.endswith('e') else nome}: {'senza nome' if pd.isna(nm) else nm} (fonte: {'n.d.' if pd.isna(fonte) else fonte})"
                folium.CircleMarker([geom.y, geom.x], radius=5, color="#222222", weight=1, fill=True, fill_color=col, fill_opacity=0.9, tooltip=testo).add_to(fg)
            fg.add_to(m)
    if zone is not None and len(zone):
        cols = [c for c in ("zone_id", "popolazione", "densita_ab_km2", "anziani_pct", "impermeabilizzazione_pct", "verde_pct", "funzioni_sensibili") if c in zone.columns]
        z = zone[cols + ["geometry"]].copy()
        for c in cols[1:]:
            z[c] = pd.to_numeric(z[c], errors="coerce").round(1)
        folium.GeoJson(z.to_json(), name="Zone di analisi", show=True,
                       style_function=lambda ft: dict(fillOpacity=0, color="#0057b8", weight=3),
                       tooltip=folium.GeoJsonTooltip(cols)).add_to(m)
    folium.LayerControl(collapsed=False).add_to(m)
    m.fit_bounds([[s, w], [n, e]])
    m.get_root().html.add_child(folium.Element(f"<div style='position:fixed;bottom:8px;left:8px;z-index:9999;background:rgba(255,255,255,.85);padding:4px 8px;font-size:11px'>{titolo}. {AVVERTENZA_ZERO}</div>"))
    return m


# ---------------------------------------------------------------- mappa HTML autonoma (Leaflet puro, vedi edh_mappa_web)
def _it(x, nd=1):
    return "n.d." if x is None or not np.isfinite(x) else f"{x:,.{nd}f}".replace(",", " ").replace(".", ",")


def _distanze_dalle_zone(punti, zone):
    """Distanza in metri di ogni punto dall'unione delle zone (0 se dentro), in un sistema metrico locale (UTM stimato). None se non calcolabile."""
    try:
        if zone is None or len(zone) == 0 or punti is None or len(punti) == 0:
            return [None] * (0 if punti is None else len(punti))
        crs = zone.estimate_utm_crs()
        u = zone.to_crs(crs).geometry.union_all()
        return list(punti.to_crs(crs).geometry.distance(u).values)
    except Exception:
        return [None] * len(punti)


def spec_mappa(strati, opacita=0.65, semplifica_m=2.0):
    """Descrizione (dict) della mappa HTML di edh_mappa_web.pagina: stesse informazioni di mappa_interattiva, ma compatte.
    Ritorna anche le chiavi `bounds` e `n_sezioni`. ValueError se non c'e nessuno strato."""
    import matplotlib
    import matplotlib.colors as mc
    import edh_mappa_web as W
    zone = strati.get("zone")
    bb = []
    for k in ("zone", "istat", "funzioni", "mobilita"):
        g = strati.get(k)
        if g is not None and len(g):
            bb.append(g.total_bounds)
    for k in ("impermeabilizzazione", "verde", "suolo"):
        if strati.get(k) is not None:
            w, s, e, n = strati[k]["bounds"]
            bb.append([w, s, e, n])
    if not bb:
        raise ValueError("Nessuno strato da mostrare")
    bb = np.array(bb)
    w, s, e, n = float(bb[:, 0].min()), float(bb[:, 1].min()), float(bb[:, 2].max()), float(bb[:, 3].max())
    spec = {"bounds": [[s, w], [n, e]], "coropleti": [], "raster": [], "categorie": []}

    def colori(cmap):
        return [mc.to_hex(matplotlib.colormaps[cmap](x)) for x in np.linspace(0, 1, 9)]

    ist = strati.get("istat")
    if ist is not None and len(ist):
        spec["n_sezioni"] = int(len(ist))
        for col, nome, cmap, show, caption in (("densita_ab_km2", "ISTAT: densita di popolazione", "YlOrRd", True, "Densita (ab/km2)"),
                                               ("anziani_pct", "ISTAT: anziani 65+ (%)", "PuRd", False, "Anziani 65+ (%)")):
            v = pd.to_numeric(ist[col], errors="coerce")
            if not v.notna().any():
                continue
            lo, hi = float(v.min()), float(v.max())
            d = ist[["pop_tot", "geometry"]].copy()
            d["v"] = v.values
            d["etichetta"] = d["v"].map(lambda x: _it(x))
            d["pop"] = d["pop_tot"].map(lambda x: "n.d." if pd.isna(x) else f"{x:,.0f}".replace(",", " "))
            spec["coropleti"].append({"id": col, "nome": nome, "caption": caption, "colori": colori(cmap), "vmin": lo, "vmax": max(hi, lo + 1e-9),
                                      "vmin_txt": _it(lo), "vmax_txt": _it(hi), "show": show,
                                      "geojson": W.geojson_compatto(d, ("v", "etichetta", "pop"), semplifica_m=semplifica_m)})
    for k in ("impermeabilizzazione", "verde", "suolo"):
        ov = strati.get(k)
        if ov is None:
            continue
        ww, ss, ee, nn = ov["bounds"]
        if "classi" in ov:
            leg = {"tipo": "classi", "classi": [[nm, col] for _, (nm, col) in ov["classi"].items()]}
        else:
            leg = {"tipo": "gradiente", "colori": colori(ov["cmap"]), "vmin_txt": _it(ov["vmin"], 0), "vmax_txt": _it(ov["vmax"], 0)}
        spec["raster"].append({"id": k, "nome": ov["nome"], "url": W.png_data_uri(rgba(ov)), "bounds": [[ss, ww], [nn, ee]], "legenda": leg, "show": False})
    f = strati.get("funzioni")
    if f is not None and len(f):
        dist = _distanze_dalle_zone(f, zone)
        f = f.assign(_d=dist)
        for cat, (nome, col) in CATEGORIE.items():
            sub = f[f["categoria"] == cat]
            if not len(sub):
                continue
            righe = [(g.y, g.x, nm, fonte, fonte, d) for g, nm, fonte, d in zip(sub.geometry, sub["nome"], sub["fonte_dato"], sub["_d"])]
            spec["categorie"].append(W.categoria_punti(cat, nome, col, righe, gruppo="Funzioni sensibili"))
    mob = strati.get("mobilita")
    if mob is not None and len(mob):
        import edh_mobilita as MOB
        dm = mob.assign(_d=_distanze_dalle_zone(mob, zone))
        for cat, (nome, col) in MOB.CATEGORIE.items():
            sub = dm[dm["categoria"] == cat]
            if len(sub):
                righe = [(g.y, g.x, nm, tp, fonte, d) for g, nm, tp, fonte, d in zip(sub.geometry, sub["nome"], sub["tipo"], sub["fonte"], sub["_d"])]
                spec["categorie"].append(W.categoria_punti("mob_" + cat, nome, col, righe, gruppo="Mobilità"))
    if zone is not None and len(zone):
        cols = [c for c in ("zone_id", "popolazione", "densita_ab_km2", "anziani_pct", "impermeabilizzazione_pct", "verde_pct", "funzioni_sensibili") if c in zone.columns]
        z = zone[cols + ["geometry"]].copy()
        for c in cols[1:]:
            z[c] = pd.to_numeric(z[c], errors="coerce").round(1)
        spec["zone"] = {"geojson": W.geojson_compatto(z, cols, semplifica_m=0.5), "colonne": [{"k": c, "etichetta": c} for c in cols]}
    return spec


def mappa_html(strati, path, titolo="Esposizione e vulnerabilita", nome_png="esposizione"):
    """Scrive la pagina HTML autonoma (path) e ritorna il percorso. Include selettore sfondo, punti per categoria con filtri, legenda come livello e pulsante PNG."""
    import edh_mappa_web as W
    return W.salva_pagina(spec_mappa(strati), path, titolo=titolo, nome_png=nome_png, avvertenza=AVVERTENZA_ZERO)


# ---------------------------------------------------------------- PNG statico
def png_esposizione(strati, path, dpi=150, titolo="Esposizione e vulnerabilita", basemap=True, basemap_source="Esri.WorldImagery"):
    """PNG con sei pannelli: densita ISTAT, anziani ISTAT, funzioni sensibili, impermeabilizzazione, verde, consumo di suolo. Gli strati assenti mostrano 'dato non disponibile'.
    Ritorna il percorso. Usa Figure (nessun pyplot): non altera rcParams ne figure aperte.
    basemap=True (predefinito): sfondo satellitare Esri World Imagery con attribuzione sotto i livelli (resi semitrasparenti); se il download fallisce
    il PNG si salva comunque con la nota «Sfondo cartografico non disponibile» in ogni pannello."""
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.patches import Patch
    from matplotlib.lines import Line2D
    zone = strati.get("zone")
    bb = [g.total_bounds for g in (strati.get("zone"), strati.get("istat")) if g is not None and len(g)]
    for k in ("impermeabilizzazione", "verde", "suolo"):
        if strati.get(k) is not None:
            bb.append(np.array(strati[k]["bounds"]))
    if zone is not None and len(zone):
        bb = [zone.total_bounds]
    if not bb:
        f = strati.get("funzioni")
        if f is not None and len(f):
            bb = [f.total_bounds]
    if not bb:
        raise ValueError("Nessuno strato da disegnare")
    import edh_figure as F
    est = F.estensione(*bb, margine=0.08)
    alfa = 0.7 if basemap else 1.0
    ist = strati.get("istat")
    f = strati.get("funzioni")
    stato_imp = (strati.get("impermeabilizzazione_stato") or {}).get("stato")
    t_imp = "Impermeabilizzazione (%), raster indicato" + (", non usato nei calcoli" if stato_imp == "proxy_con_raster_visualizzato" else "")
    t_suolo = ("Consumo di suolo 2024 (proxy dell'impermeabilizzazione)" if stato_imp in ("proxy", "proxy_con_raster_visualizzato", None)
               else "Consumo di suolo 2024 (SNPA/ISPRA), non usato come impermeabilizzazione")
    pannelli = []          # (titolo, tipo, dati)
    for col, t, cmap, lab in (("densita_ab_km2", "Densita di popolazione, sezioni ISTAT", "YlOrRd", "Densita di popolazione (ab/km²)"),
                              ("anziani_pct", "Anziani 65+, sezioni ISTAT", "PuRd", "Anziani 65+ (% dei residenti)")):
        v = pd.to_numeric(ist[col], errors="coerce") if ist is not None and len(ist) and col in ist.columns else None
        if v is not None and v.notna().any():
            pannelli.append((t, "continua", dict(col=col, cmap=cmap, etichetta=lab, vmin=float(v.min()), vmax=float(v.max()), dati=v)))
        else:
            pannelli.append((t, None, dict(testo="dato non disponibile")))
    if f is not None and len(f):
        voci_f = [(nome, col, f[f["categoria"] == cat]) for cat, (nome, col) in CATEGORIE.items()]
        pannelli.append(("Funzioni sensibili", "voci", dict(voci=voci_f, nomi=[f"{nome} ({len(sub)})" for nome, _, sub in voci_f])))
    else:
        pannelli.append(("Funzioni sensibili", None, dict(testo="dato non disponibile")))
    for k, t, lab in (("impermeabilizzazione", t_imp, "Impermeabilizzazione del suolo (%)"), ("verde", "Copertura arborea (%)", "Copertura arborea (%)")):
        ov = strati.get(k)
        if ov is None:
            if k == "impermeabilizzazione":
                d_proxy = spec_tema(strati, "impermeabilizzazione")
                if d_proxy is not None and d_proxy["tipo"] == "coropleta":     # senza raster: mappa del proxy per zona invece del pannello vuoto
                    pannelli.append((d_proxy["titolo"], "continua", dict(gdf=d_proxy["gdf"], col=d_proxy["col"], cmap=d_proxy["cmap"], etichetta=d_proxy["etichetta"],
                                                                         vmin=d_proxy["vmin"], vmax=d_proxy["vmax"], dati=d_proxy["dati"])))
                else:
                    pannelli.append(("Impermeabilizzazione (%)", None, dict(testo="dato non disponibile")))
            else:
                pannelli.append((t, None, dict(testo="dato non disponibile")))
        else:
            pannelli.append((t, "continua", dict(raster=ov, cmap=ov["cmap"], etichetta=lab, vmin=float(ov["vmin"]), vmax=float(ov["vmax"]))))
    ov = strati.get("suolo")
    if ov is None:
        pannelli.append((t_suolo, None, dict(testo="dato non disponibile")))
    else:
        pannelli.append((t_suolo, "voci", dict(raster_rgba=ov, nomi=[nm for nm, _ in ov["classi"].values()])))
    legende = [({"tipo": tp, "etichetta": d.get("etichetta", ""), "nomi": d.get("nomi", ())} if tp else None) for _, tp, d in pannelli]
    L = F.Impaginazione(est, 6, 2, titolo=titolo, titoli=[t for t, _, _ in pannelli], legende=legende, dpi=dpi,
                        nota=AVVERTENZA_ZERO + " Bordo blu: zone di analisi.")
    fig = L.fig
    ok_tutti = None
    meta_p = []
    for ax, lax, (t, tp, d) in zip(L.assi, L.legende, pannelli):
        if "col" in d:
            d.get("gdf", ist).plot(ax=ax, column=d["col"], cmap=d["cmap"], vmin=d["vmin"], vmax=d["vmax"], legend=False, alpha=alfa, linewidth=0.2, edgecolor="#777777",
                     missing_kwds={"color": "#dddddd"}, zorder=2)
        elif "raster" in d:
            r = d["raster"]
            ww, ss, ee, nn = r["bounds"]
            ax.imshow(np.ma.masked_invalid(r["valori"]), extent=(ww, ee, ss, nn), origin="upper", cmap=r["cmap"], vmin=r["vmin"], vmax=r["vmax"],
                      interpolation="nearest", aspect="auto", alpha=alfa, zorder=2)
        elif "raster_rgba" in d:
            r = d["raster_rgba"]
            ww, ss, ee, nn = r["bounds"]
            ax.imshow(rgba(r, 255), extent=(ww, ee, ss, nn), origin="upper", interpolation="nearest", aspect="auto", alpha=alfa, zorder=2)
        elif "voci" in d:
            for nome, col, sub in d["voci"]:
                if len(sub):
                    ax.scatter(sub.geometry.x, sub.geometry.y, s=20, c=col, edgecolors="#222222" if not basemap else "white", linewidths=0.5, zorder=4)
        if zone is not None and len(zone):
            zone.boundary.plot(ax=ax, color="#0057b8", linewidth=1.2, zorder=3)
        F.limiti(ax, est)
        ok = F.sfondo(ax, est, basemap, basemap_source)
        ok_tutti = ok if ok_tutti is None else (ok_tutti and ok)
        if "testo" in d:
            ax.text(0.5, 0.5, d["testo"], transform=ax.transAxes, ha="center", va="center", fontsize=F.FS["legenda"], color="#444444",
                    bbox=dict(facecolor="white", alpha=0.8, edgecolor="none", pad=3), zorder=30)
        if tp == "continua":
            dati = d.get("dati")
            F.barra(lax, d["cmap"], d["vmin"], d["vmax"], d["etichetta"], dati=(float(dati.min()), float(dati.max())) if dati is not None else None)
            meta_p.append(dict(titolo=t, legenda="continua", etichetta_legenda=d["etichetta"], vmin=d["vmin"], vmax=d["vmax"]))
        elif tp == "voci" and "voci" in d:
            F.voci(lax, [Line2D([0], [0], marker="o", linestyle="", markerfacecolor=col, markeredgecolor="#222222", label=f"{nome} ({len(sub)})") for nome, col, sub in d["voci"]])
            meta_p.append(dict(titolo=t, legenda="punti", voci=d["nomi"]))
        elif tp == "voci":
            F.voci(lax, [Patch(color=c, label=nm) for nm, c in d["raster_rgba"]["classi"].values()])
            meta_p.append(dict(titolo=t, legenda="classi", classi_legenda=d["nomi"]))
        else:
            meta_p.append(dict(titolo=t, legenda=None))
    L.chiudi(ok_tutti, basemap_source)
    F.salva(fig, path, dpi, dict(tipo="mappa_pannelli", titolo=titolo, pannelli=6, dettaglio_pannelli=meta_p, sfondo=basemap_source if basemap else None, sfondo_ok=ok_tutti))
    return Path(path)


# ---------------------------------------------------------------- mappe singole per tema (una per pagina, larghezza utile)
TEMI = ("densita", "anziani", "funzioni_sensibili", "impermeabilizzazione", "verde", "consumo_suolo")
NOTA_PROXY = ("Fonte: consumo di suolo permanente 2024 (SNPA/ISPRA), quota per zona; e un ripiego (proxy) dell'impermeabilizzazione, non il dato "
              "Copernicus HRL Imperviousness Density. Con il GeoTIFF HRL indicato in IMPERVIOUS_TIF_PATH la mappa e i calcoli usano il raster.")


def _estensione_strati(strati):
    import edh_figure as F
    zone = strati.get("zone")
    if zone is not None and len(zone):
        return F.estensione(zone.total_bounds, margine=0.08)
    bb = [g.total_bounds for g in (strati.get("istat"), strati.get("funzioni")) if g is not None and len(g)]
    bb += [np.array(strati[k]["bounds"]) for k in ("impermeabilizzazione", "verde", "suolo") if strati.get(k) is not None]
    if not bb:
        raise ValueError("Nessuno strato da disegnare")
    return F.estensione(*bb, margine=0.08)


def _stat_pixel(valori):
    v = np.asarray(valori, dtype=float)
    v = v[np.isfinite(v)]
    if not len(v):
        return dict(n=0, minimo=np.nan, mediana=np.nan, media=np.nan, massimo=np.nan)
    return dict(n=int(v.size), minimo=float(v.min()), mediana=float(np.median(v)), media=float(v.mean()), massimo=float(v.max()))


def spec_tema(strati, tema):
    """Cosa disegnare per un tema (vedi TEMI). Ritorna dict(titolo, tipo, ...) oppure None se il dato manca (la mappa si salta con una nota).
    tipo: 'coropleta' (gdf, col, cmap, vmin, vmax, etichetta, statistiche), 'raster' (overlay), 'punti' (voci), 'classi' (overlay del consumo di suolo)."""
    ist, zone = strati.get("istat"), strati.get("zone")
    stato = (strati.get("impermeabilizzazione_stato") or {}).get("stato")

    def coropleta(g, col, titolo, cmap, etichetta, statistiche, vmin=None, vmax=None, nota=None):
        if g is None or not len(g) or col not in g.columns:
            return None
        v = pd.to_numeric(g[col], errors="coerce")
        if not v.notna().any():
            return None
        return dict(titolo=titolo, tipo="coropleta", gdf=g, col=col, cmap=cmap, etichetta=etichetta, statistiche=statistiche, dati=v,
                    vmin=float(v.min()) if vmin is None else vmin, vmax=float(v.max()) if vmax is None else vmax, nota=nota)

    if tema in ("densita", "anziani"):
        col, cmap, lab = (("densita_ab_km2", "YlOrRd", "Densita di popolazione (ab/km²)") if tema == "densita" else ("anziani_pct", "PuRd", "Anziani 65+ (% dei residenti)"))
        t = "Densita di popolazione" if tema == "densita" else "Anziani 65+"
        return (coropleta(ist, col, f"{t}, sezioni di censimento ISTAT", cmap, lab, "sezioni")
                or coropleta(zone, col, f"{t}, valori per zona", cmap, lab, "zone"))
    if tema == "funzioni_sensibili":
        f = strati.get("funzioni")
        if f is None or not len(f):
            return None
        voci = [(nome, col, f[f["categoria"] == cat]) for cat, (nome, col) in CATEGORIE.items()]
        return dict(titolo="Funzioni sensibili (scuole, ospedali, strutture per anziani)", tipo="punti", voci=voci, nota=AVVERTENZA_ZERO)
    if tema == "impermeabilizzazione":
        ov = strati.get("impermeabilizzazione")
        if ov is not None and stato != "proxy":
            t = "Impermeabilizzazione (%): raster indicato (Copernicus HRL Imperviousness Density)"
            if stato == "proxy_con_raster_visualizzato":
                t += ", non usato nei calcoli delle zone"
            return dict(titolo=t, tipo="raster", overlay=ov, etichetta="Impermeabilizzazione del suolo (%)", statistiche="pixel",
                        nota="Codici HRL 254 e 255 esclusi (trasparenti).")
        if stato in ("proxy", "proxy_con_raster_visualizzato", None) or str((getattr(zone, "attrs", None) or {}).get("impermeabilizzazione_fonte") or "").startswith("proxy"):
            return coropleta(zone, "impermeabilizzazione_pct", TITOLO_PROXY, "magma_r", "Consumo di suolo permanente per zona (% della superficie)", "zone", 0.0, 100.0, NOTA_PROXY)
        return coropleta(zone, "impermeabilizzazione_pct", "Impermeabilizzazione (%), valori per zona", "magma_r", "Impermeabilizzazione del suolo (%)", "zone", 0.0, 100.0)
    if tema == "verde":
        ov = strati.get("verde")
        if ov is not None:
            return dict(titolo="Copertura arborea (%)", tipo="raster", overlay=ov, etichetta="Copertura arborea (%)", statistiche="pixel")
        return coropleta(zone, "verde_pct", "Copertura arborea (%), valori per zona", "Greens", "Copertura arborea (%)", "zone", 0.0, 100.0)
    if tema == "consumo_suolo":
        ov = strati.get("suolo")
        if ov is None:
            return None
        t = ("Consumo di suolo 2024 (SNPA/ISPRA), usato come proxy dell'impermeabilizzazione" if stato in ("proxy", "proxy_con_raster_visualizzato", None)
             else "Consumo di suolo 2024 (SNPA/ISPRA), non usato come impermeabilizzazione")
        return dict(titolo=t, tipo="classi", overlay=ov)
    raise ValueError(f"Tema sconosciuto: {tema} (validi: {', '.join(TEMI)})")


def png_tema(strati, tema, path, dpi=150, basemap=True, basemap_source="Esri.WorldImagery"):
    """Mappa singola di un tema di esposizione a larghezza utile di pagina (stile edh_figure: sfondo, legenda sotto, attribuzione nel piede).
    I metadati PNG (edh_figure.leggi_meta) contengono tipo 'mappa_esposizione', tema, titolo, didascalia e i valori disegnati (dati_min/max/mediana/media,
    statistiche 'sezioni', 'zone' o 'pixel'; per i punti i conteggi; per il consumo di suolo le classi presenti). Ritorna il percorso, None se il dato manca."""
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    import edh_figure as F
    d = spec_tema(strati, tema)
    if d is None:
        return None
    est = _estensione_strati(strati)
    zone = strati.get("zone")
    alfa = 0.7 if basemap else 1.0
    meta = dict(tipo="mappa_esposizione", tema=tema, titolo=d["titolo"])
    if d["tipo"] in ("coropleta", "raster"):
        leg = {"tipo": "continua", "etichetta": d["etichetta"]}
    elif d["tipo"] == "punti":
        leg = {"tipo": "voci", "nomi": [f"{n} ({len(s)})" for n, _, s in d["voci"]]}
    else:
        leg = {"tipo": "voci", "nomi": [nm for nm, _ in d["overlay"]["classi"].values()]}
    nota = " ".join(x for x in (d.get("nota"), "Bordo blu: zone di analisi." if zone is not None and len(zone) else None) if x)
    L = F.Impaginazione(est, 1, 1, titolo=d["titolo"], legende=[leg], nota=nota or None, dpi=dpi, sorgente=basemap_source)
    ax, lax = L.ax, L.legende[0]
    if d["tipo"] == "coropleta":
        d["gdf"].plot(ax=ax, column=d["col"], cmap=d["cmap"], vmin=d["vmin"], vmax=d["vmax"], legend=False, alpha=alfa, linewidth=0.3, edgecolor="#555555",
                      missing_kwds={"color": "#dddddd"}, zorder=2)
        s = F.statistiche_zone(d["dati"])
    elif d["tipo"] == "raster":
        r = d["overlay"]
        ww, ss, ee, nn = r["bounds"]
        ax.imshow(np.ma.masked_invalid(r["valori"]), extent=(ww, ee, ss, nn), origin="upper", cmap=r["cmap"], vmin=r["vmin"], vmax=r["vmax"],
                  interpolation="nearest", aspect="auto", alpha=alfa, zorder=2)
        d.update(cmap=r["cmap"], vmin=float(r["vmin"]), vmax=float(r["vmax"]))
        s = _stat_pixel(r["valori"])
    elif d["tipo"] == "punti":
        for nome, col, sub in d["voci"]:
            if len(sub):
                ax.scatter(sub.geometry.x, sub.geometry.y, s=28, c=col, edgecolors="white" if basemap else "#222222", linewidths=0.6, zorder=4)
        meta["punti"] = {nome: int(len(sub)) for nome, _, sub in d["voci"]}
        s = None
    else:
        r = d["overlay"]
        ww, ss, ee, nn = r["bounds"]
        ax.imshow(rgba(r, 255), extent=(ww, ee, ss, nn), origin="upper", interpolation="nearest", aspect="auto", alpha=alfa, zorder=2)
        presenti = sorted({int(c) for c in np.unique(r["valori"][np.isfinite(r["valori"])])})
        meta["classi_presenti"] = [r["classi"][c][0] for c in presenti if c in r["classi"]]
        s = None
    if zone is not None and len(zone):
        zone.boundary.plot(ax=ax, color="#0057b8", linewidth=1.3, zorder=3)
    F.limiti(ax, est)
    ok = F.sfondo(ax, est, basemap, basemap_source)
    if d["tipo"] in ("coropleta", "raster"):
        F.barra(lax, d["cmap"], d["vmin"], d["vmax"], d["etichetta"], dati=(s["minimo"], s["massimo"]) if s and s["n"] else None)
        meta.update(legenda="continua", etichetta_legenda=d["etichetta"], vmin=d["vmin"], vmax=d["vmax"], statistiche=d["statistiche"],
                    dati_min=s["minimo"], dati_max=s["massimo"], dati_mediana=s["mediana"], dati_media=s["media"], n_valori=s["n"])
    elif d["tipo"] == "punti":
        F.voci(lax, [Line2D([0], [0], marker="o", linestyle="", markerfacecolor=col, markeredgecolor="#222222", label=f"{nome} ({len(sub)})") for nome, col, sub in d["voci"]])
        meta["legenda"] = "punti"
    else:
        F.voci(lax, [Patch(color=c, label=nm) for nm, c in d["overlay"]["classi"].values()])
        meta["legenda"] = "classi"
    L.chiudi(ok, basemap_source)
    meta.update(sfondo=basemap_source if basemap else None, sfondo_ok=ok, nota=d.get("nota"))
    meta["didascalia"] = d["titolo"] + F.testo_valori(meta) + "."
    F.salva(L.fig, path, dpi, meta)
    return Path(path)


def png_temi(strati, outdir, nome="esposizione", dpi=150, basemap=True, basemap_source="Esri.WorldImagery", temi=TEMI):
    """Una mappa singola per tema: outdir/<nome>_<tema>.png. Ritorna dict(png=[percorsi nell'ordine di TEMI], temi=[temi disegnati], note=[temi saltati e perche])."""
    od = Path(outdir)
    od.mkdir(parents=True, exist_ok=True)
    out = {"png": [], "temi": [], "note": []}
    for tema in temi:
        try:
            p = png_tema(strati, tema, od / f"{nome}_{tema}.png", dpi=dpi, basemap=basemap, basemap_source=basemap_source)
        except Exception as ex:
            out["note"].append(f"{tema}: mappa non prodotta ({type(ex).__name__}: {ex})")
            continue
        if p is None:
            out["note"].append(f"{tema}: dato non disponibile, mappa saltata")
        else:
            out["png"].append(p)
            out["temi"].append(tema)
    return out


def png_categorie(strati, outdir, prefisso="poi", dpi=150, basemap=True, basemap_source="Esri.WorldImagery"):
    """Una mappa singola per categoria di funzione sensibile (scuole, ospedali, strutture per anziani): outdir/<prefisso>_<categoria>.png (edh_mappe_punti).
    Ritorna [dict(categoria, nome, n, png, testo)] nell'ordine di CATEGORIE: senza punti png e None e testo e la riga che sostituisce la mappa.
    La mappa combinata (tema funzioni_sensibili) resta come panoramica."""
    import edh_mappe_punti as MP
    return MP.mappe_categorie((strati or {}).get("funzioni"), (strati or {}).get("zone"), CATEGORIE, outdir, prefisso=prefisso, gruppo="funzioni_sensibili",
                              dpi=dpi, basemap=basemap, basemap_source=basemap_source)


def salva_mappe(strati, outdir, nome="esposizione", dpi=150, screenshot=True, basemap=True, basemap_source="Esri.WorldImagery", panoramica=False):
    """Scrive outdir/<nome>.html (pagina Leaflet autonoma di edh_mappa_web, da mostrare con edh_mappa_web.mostra_html) e una mappa singola per tema,
    outdir/<nome>_<tema>.png (densita, anziani, funzioni_sensibili, impermeabilizzazione, verde, consumo_suolo; i temi senza dato sono saltati con una nota).
    panoramica=True scrive anche outdir/<nome>.png con i sei pannelli insieme (panoramica opzionale, non va nel report).
    Scrive anche una mappa per categoria di funzione sensibile, outdir/poi_<categoria>.png (png_categorie; le categorie senza punti sono in `poi` con la riga di testo).
    Ritorna dict(html, png_temi, temi, png, png_poi, poi, note, mappa, errori): `png` e la panoramica (None se non chiesta), `mappa` e sempre None.
    Un file che non si riesce a scrivere non blocca gli altri. screenshot=False toglie il pulsante PNG dalla pagina."""
    import edh_mappa_web as W
    out = {"html": None, "png": None, "png_temi": [], "temi": [], "png_poi": [], "poi": [], "note": [], "mappa": None, "errori": list(strati.get("errori", []))}
    od = Path(outdir)
    od.mkdir(parents=True, exist_ok=True)
    try:
        out["html"] = W.salva_pagina(spec_mappa(strati), od / f"{nome}.html", titolo="Esposizione e vulnerabilita", nome_png=nome, avvertenza=AVVERTENZA_ZERO, png=screenshot)
    except Exception as ex:
        out["errori"].append(f"mappa interattiva: {type(ex).__name__}: {ex}")
    try:
        t = png_temi(strati, od, nome=nome, dpi=dpi, basemap=basemap, basemap_source=basemap_source)
        out.update(png_temi=t["png"], temi=t["temi"], note=t["note"])
    except Exception as ex:
        out["errori"].append(f"PNG per tema: {type(ex).__name__}: {ex}")
    try:
        out["poi"] = png_categorie(strati, od, dpi=dpi, basemap=basemap, basemap_source=basemap_source)
        out["png_poi"] = [r["png"] for r in out["poi"] if r["png"] is not None]
    except Exception as ex:
        out["errori"].append(f"PNG per categoria: {type(ex).__name__}: {ex}")
    if panoramica:
        try:
            out["png"] = png_esposizione(strati, od / f"{nome}.png", dpi=dpi, basemap=basemap, basemap_source=basemap_source)
        except Exception as ex:
            out["errori"].append(f"PNG panoramica: {type(ex).__name__}: {ex}")
    return out


# ---------------------------------------------------------------- tabella e sezione del report
def tabella_esposizione(zones, con_consumo=False):
    """Tabella per zona con le colonne di esposizione e vulnerabilita presenti (testi gia formattati in italiano). DataFrame vuoto se non c'e nessuna colonna.
    con_consumo=True aggiunge la colonna del consumo di suolo permanente (se presente), da affiancare all'impermeabilizzazione vera."""
    import edh_report as R
    mappa = (("popolazione", "Popolazione", 0), ("densita_ab_km2", "Densita (ab/km2)", 0), ("anziani_pct", "Anziani 65+ (%)", 1),
             ("impermeabilizzazione_pct", "Impermeab. (%)", 1), *((("consumo_permanente_pct", "Consumo di suolo perm. (%)", 1),) if con_consumo else ()), ("verde_pct", "Verde (%)", 1), ("funzioni_sensibili", "Funzioni sensibili (n)", 0))
    cols = [(c, t, nd) for c, t, nd in mappa if c in zones.columns]
    if not cols:
        return pd.DataFrame()
    d = {"Zona": zones["zone_id"].astype(str).values if "zone_id" in zones.columns else [str(i) for i in zones.index]}
    for c, t, nd in cols:
        x = pd.to_numeric(zones[c], errors="coerce")
        d[t] = [R.fnum(float(v), nd) if pd.notna(v) else "n.d." for v in x]
    return pd.DataFrame(d)


def didascalia_png(path):
    """Didascalia di un PNG di esposizione dai suoi metadati: per le mappe singole titolo e valori d'area disegnati (edh_figure.testo_valori),
    per la panoramica a sei pannelli il testo d'insieme. Senza metadati: testo generico."""
    import edh_figure as F
    m = F.leggi_meta(path) if path is not None and Path(path).exists() else None
    m = m or {}
    if m.get("tipo") == "mappa_esposizione":
        t = m.get("titolo") or "Dati di esposizione e vulnerabilità"
        if m.get("punti"):
            t += "; punti mostrati: " + ", ".join(f"{k.lower()} {v}" for k, v in m["punti"].items())
        t += F.testo_valori(m)
        if m.get("tema") == "impermeabilizzazione" and str(m.get("titolo", "")).startswith(TITOLO_PROXY):
            t += "; fonte SNPA/ISPRA, ripiego in assenza del raster Copernicus HRL Imperviousness"
        return t + " (bordo blu: zone di analisi)."
    return "Dati di esposizione e vulnerabilità: sezioni ISTAT, funzioni sensibili, impermeabilizzazione, copertura arborea e consumo di suolo (bordo blu: zone di analisi)."


def add_section(doc, state, number, zones, png_paths, strati=None, max_rows=20, png_dir=None, basemap=True, basemap_source="Esri.WorldImagery", dpi=150):
    """Aggiunge al documento la sezione «Dati di esposizione e vulnerabilita» (titolo, fonti, tabella, PNG, limiti). png_paths: elenco di PNG (anche vuoto).
    strati: dict di prepara_strati per la tabella dei conteggi (facoltativo); con strati, dopo le mappe per tema (la combinata delle funzioni sensibili
    resta come panoramica) una mappa per categoria di funzione sensibile, poi_<categoria>.png in png_dir (o nella cartella del primo PNG), oppure una riga
    di testo se la categoria non ha punti. Ritorna il numero della sezione."""
    import edh_report as R
    import edh_report_layout as RL
    import edh_report_sections as S
    from docx.shared import Pt
    doc.add_heading(f"{number}. Dati di esposizione e vulnerabilità", 1)
    doc.add_paragraph("Questa sezione mostra gli strati di dati che alimentano le componenti di esposizione e vulnerabilità del rischio: popolazione e anziani per sezione di censimento ISTAT, "
                      "scuole, ospedali e strutture per anziani, impermeabilizzazione, copertura arborea e consumo di suolo. Le mappe servono a verificare la copertura dei dati, "
                      "non modificano i punteggi di rischio.")
    prov = S.provenance(zones)
    if prov is not None:
        for ln in S.sens_lines(prov):
            doc.add_paragraph(ln, style="List Bullet")
    fonti = (getattr(zones, "attrs", None) or {}).get("fonti_dati_aperti")
    if isinstance(fonti, dict) and fonti:
        voci = [f"{k}: {v}" for k, v in fonti.items() if k in ("demografia", "impermeabilizzazione", "verde") and v]
        if voci:
            doc.add_paragraph("Fonti dichiarate dall'elaborazione: " + "; ".join(voci) + ".")
    stato = (strati or {}).get("impermeabilizzazione_stato") or stato_impermeabilizzazione(zones, strati)
    doc.add_paragraph("Impermeabilizzazione: " + stato["testo"])
    t = tabella_esposizione(zones, con_consumo=(stato["stato"] == "raster")) if zones is not None else pd.DataFrame()
    if len(t):
        R._table(doc, t.head(max_rows), size=8)
        if len(t) > max_rows:
            doc.add_paragraph(f"Prime {max_rows} zone su {len(t)}; elenco completo nel file Excel.").runs[0].font.size = Pt(9)
    if strati is not None:
        c = conteggi(strati)
        if len(c):
            doc.add_paragraph("Punti rappresentati sulle mappe, per categoria e fonte:")
            R._table(doc, c.rename(columns={"N": "Punti"}), size=8)
    png = [Path(p) for p in (png_paths or []) if p is not None and Path(p).exists()]
    for p in png:
        RL._picture(doc, p)
        R._caption(doc, state, didascalia_png(p))
    if not png:
        doc.add_paragraph("Mappe non incluse: nessun PNG di esposizione disponibile in questa elaborazione.")
    if strati is not None:
        import edh_mappe_punti as MP
        cartella = Path(png_dir) if png_dir is not None else (png[0].parent if png else Path("."))
        try:
            esiti = png_categorie(strati, cartella, dpi=dpi, basemap=basemap, basemap_source=basemap_source)
            MP.aggiungi_al_report(doc, state, esiti, introduzione="Mappe per categoria di funzione sensibile (una mappa per categoria; conteggi per zona nella legenda):")
        except Exception as ex:
            doc.add_paragraph(f"Mappe per categoria non prodotte ({type(ex).__name__}: {ex}).").runs[0].font.size = Pt(9)
    for ln in LIMITI:
        doc.add_paragraph(ln, style="List Bullet")
    chiusa = ("Il consumo di suolo (SNPA/ISPRA) è mostrato a parte e non entra nel calcolo dell'impermeabilizzazione" if stato["stato"] == "raster"
              else "Il consumo di suolo (SNPA/ISPRA) è un ripiego dell'impermeabilizzazione, non l'indicatore HRL Imperviousness")
    doc.add_paragraph(chiusa + "; la mappa interattiva (file HTML collegato) permette di accendere e spegnere gli strati.").runs[0].font.size = Pt(9)
    return number
