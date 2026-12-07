"""Mappe dei dati di esposizione e vulnerabilita: sezioni ISTAT, ospedali, scuole, strutture per anziani, impermeabilizzazione, verde e consumo di suolo.

Gli strati vengono raccolti durante l'arricchimento delle zone (parametro `strati` di edh_sensibili.enrich_zones_complete e di edh_open_data.enrich_zones_open: dict riempito sul posto,
senza cambiare le zone arricchite). Qui si normalizzano (prepara_strati), si disegnano in una mappa interattiva folium (mappa_interattiva) e in un PNG statico (png_esposizione),
e si prepara la sezione del report Word (add_section, richiamata da edh_report_layout.build_report con esposizione_png=...).

Scelte:
- i raster (HRL Imperviousness, copertura arborea, consumo di suolo ISPRA/SNPA) sono ricampionati con il vicino piu prossimo su una griglia lon/lat di al piu `max_px` pixel per lato, solo per la visualizzazione: nessun valore dei calcoli di rischio viene letto da qui;
- il consumo di suolo e un ripiego (proxy) dell'impermeabilizzazione, non e HRL Imperviousness: la mappa lo mostra come strato a parte;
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
def sezioni_istat(census, id_cols=("pop_tot", "pop_65p")):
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


def punti_funzioni(ufficiali=None, osm=None):
    """Punti delle funzioni sensibili (EPSG:4326): colonne categoria, nome, fonte_dato, geometry. Ufficiali (e Overture) piu OSM. None se vuoto."""
    parti = []
    if ufficiali is not None and len(ufficiali):
        u = ufficiali.to_crs(4326) if ufficiali.crs is not None else ufficiali.set_crs(4326)
        d = pd.DataFrame({"categoria": u["categoria"].astype("string"),
                          "nome": u["nome"].astype("string") if "nome" in u.columns else pd.Series([pd.NA] * len(u), dtype="string"),
                          "fonte_dato": u["fonte_dato"].astype("string") if "fonte_dato" in u.columns else pd.Series(["ufficiale"] * len(u), dtype="string")})
        parti.append(gpd.GeoDataFrame(d, geometry=u.geometry.values, crs=4326))
    if osm is not None and len(osm):
        o = osm.to_crs(4326) if osm.crs is not None else osm.set_crs(4326)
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


def overlay_da(da, crs, nome, unita="%", vmin=0.0, vmax=100.0, cmap="viridis", max_px=700):
    """Overlay da un DataArray 2D (dims y, x) in `crs`. dict(nome, valori, bounds, unita, vmin, vmax, cmap)."""
    v, b = _ricampiona(da["x"].values, da["y"].values, da.values, crs, max_px)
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


# ---------------------------------------------------------------- raccolta strati
def prepara_strati(zones, strati=None, suolo=None, max_px=700):
    """Normalizza gli strati raccolti da enrich_zones_complete (dict `strati`) e il consumo di suolo (suolo = SOIL['soil']).
    Ritorna dict con chiavi: zone (4326), istat, funzioni, impermeabilizzazione, verde, suolo (None se mancano), errori (stringhe sugli strati non preparati). Non solleva eccezioni per strato."""
    strati = strati or {}
    err = []
    out = {"zone": zones.to_crs(4326) if zones is not None and len(zones) else None, "errori": err}

    def prova(chiave, f):
        try:
            out[chiave] = f()
        except Exception as ex:
            out[chiave] = None
            err.append(f"{chiave}: {type(ex).__name__}: {ex}")

    prova("istat", lambda: sezioni_istat(strati.get("istat")))
    prova("funzioni", lambda: punti_funzioni(strati.get("funzioni_ufficiali"), strati.get("osm")))
    for chiave, nome, cmap in (("impermeabilizzazione", "Impermeabilizzazione (%)", "magma_r"), ("verde", "Copertura arborea (%)", "Greens")):
        s = strati.get(chiave)
        prova(chiave, (lambda s=s, nome=nome, cmap=cmap: overlay_da(s[0], s[1], nome, "%", 0.0, 100.0, cmap, max_px)) if s is not None else (lambda: None))
    prova("suolo", (lambda: overlay_suolo(suolo, max_px)) if suolo is not None else (lambda: None))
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
    return {k: strati.get(k) is not None for k in ("istat", "funzioni", "impermeabilizzazione", "verde", "suolo")}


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
    m = folium.Map(location=[(s + n) / 2, (w + e) / 2], zoom_start=13, tiles=None, control_scale=True)
    folium.TileLayer("OpenStreetMap", name="Stradale (OSM)").add_to(m)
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


# ---------------------------------------------------------------- PNG statico
def png_esposizione(strati, path, dpi=150, titolo="Esposizione e vulnerabilita"):
    """PNG con sei pannelli: densita ISTAT, anziani ISTAT, funzioni sensibili, impermeabilizzazione, verde, consumo di suolo. Gli strati assenti mostrano 'dato non disponibile'.
    Ritorna il percorso. Usa Figure (nessun pyplot): non altera rcParams ne figure aperte."""
    import matplotlib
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
    bb = np.array(bb)
    w, s, e, n = float(bb[:, 0].min()), float(bb[:, 1].min()), float(bb[:, 2].max()), float(bb[:, 3].max())
    mx, my = max((e - w) * 0.08, 1e-4), max((n - s) * 0.08, 1e-4)
    fig = Figure(figsize=(15, 9.6), dpi=dpi)
    FigureCanvasAgg(fig)
    axs = fig.subplots(2, 3).ravel()
    fig.suptitle(titolo, fontsize=13)
    coslat = max(np.cos(np.radians((s + n) / 2)), 0.05)

    def base(ax, t):
        ax.set_xlim(w - mx, e + mx); ax.set_ylim(s - my, n + my)
        ax.set_aspect(1 / coslat)
        ax.set_title(t, fontsize=10)
        ax.tick_params(labelsize=7)
        ax.set_xlabel("Longitudine (°)", fontsize=7); ax.set_ylabel("Latitudine (°)", fontsize=7)
        if zone is not None and len(zone):
            zone.boundary.plot(ax=ax, color="#0057b8", linewidth=1.4)

    def assente(ax, t):
        base(ax, t)
        ax.text(0.5, 0.5, "dato non disponibile", transform=ax.transAxes, ha="center", va="center", fontsize=10, color="#666666")

    ist = strati.get("istat")
    for ax, col, t, cmap in ((axs[0], "densita_ab_km2", "Densita di popolazione (ab/km2), sezioni ISTAT", "YlOrRd"), (axs[1], "anziani_pct", "Anziani 65+ (%), sezioni ISTAT", "PuRd")):
        if ist is not None and len(ist) and pd.to_numeric(ist[col], errors="coerce").notna().any():
            ist.plot(ax=ax, column=col, cmap=cmap, legend=True, linewidth=0.2, edgecolor="#777777", missing_kwds={"color": "#dddddd"}, legend_kwds={"shrink": 0.7})
            base(ax, t)
        else:
            assente(ax, t)
    f = strati.get("funzioni")
    ax = axs[2]
    if f is not None and len(f):
        base(ax, "Funzioni sensibili")
        h = []
        for cat, (nome, col) in CATEGORIE.items():
            sub = f[f["categoria"] == cat]
            if len(sub):
                ax.scatter(sub.geometry.x, sub.geometry.y, s=26, c=col, edgecolors="#222222", linewidths=0.5, zorder=3)
            h.append(Line2D([0], [0], marker="o", linestyle="", markerfacecolor=col, markeredgecolor="#222222", label=f"{nome} ({len(sub)})"))
        ax.legend(handles=h, fontsize=7, loc="upper right", framealpha=0.85)
    else:
        assente(ax, "Funzioni sensibili")
    for ax, k, t in ((axs[3], "impermeabilizzazione", "Impermeabilizzazione (%)"), (axs[4], "verde", "Copertura arborea (%)")):
        ov = strati.get(k)
        if ov is None:
            assente(ax, t)
            continue
        ww, ss, ee, nn = ov["bounds"]
        im = ax.imshow(np.ma.masked_invalid(ov["valori"]), extent=(ww, ee, ss, nn), origin="upper", cmap=ov["cmap"], vmin=ov["vmin"], vmax=ov["vmax"], interpolation="nearest", aspect="auto")
        fig.colorbar(im, ax=ax, shrink=0.7)
        base(ax, t)
    ax, ov = axs[5], strati.get("suolo")
    if ov is None:
        assente(ax, "Consumo di suolo 2024 (proxy dell'impermeabilizzazione)")
    else:
        ww, ss, ee, nn = ov["bounds"]
        ax.imshow(rgba(ov, 255), extent=(ww, ee, ss, nn), origin="upper", interpolation="nearest", aspect="auto")
        base(ax, "Consumo di suolo 2024 (proxy dell'impermeabilizzazione)")
        ax.legend(handles=[Patch(color=c, label=nm) for nm, c in ov["classi"].values()], fontsize=7, loc="upper right", framealpha=0.85)
    fig.text(0.5, 0.005, AVVERTENZA_ZERO + " Bordo blu: zone di analisi.", ha="center", fontsize=8, color="#444444")
    fig.tight_layout(rect=(0, 0.02, 1, 0.96))
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(p, dpi=dpi)
    return p


def salva_mappe(strati, outdir, nome="esposizione", dpi=150, screenshot=True):
    """Scrive outdir/<nome>.html e outdir/<nome>.png. Ritorna dict(html, png, mappa, errori): un file che non si riesce a scrivere non blocca l'altro."""
    out = {"html": None, "png": None, "mappa": None, "errori": list(strati.get("errori", []))}
    od = Path(outdir)
    od.mkdir(parents=True, exist_ok=True)
    try:
        m = mappa_interattiva(strati)
        if screenshot:
            try:
                import edh_map_button as B
                B.add_screenshot_button(m, filename=nome)
            except Exception as ex:
                out["errori"].append(f"pulsante screenshot: {type(ex).__name__}: {ex}")
        m.save(str(od / f"{nome}.html"))
        out["mappa"] = m
        out["html"] = od / f"{nome}.html"
    except Exception as ex:
        out["errori"].append(f"mappa interattiva: {type(ex).__name__}: {ex}")
    try:
        out["png"] = png_esposizione(strati, od / f"{nome}.png", dpi=dpi)
    except Exception as ex:
        out["errori"].append(f"PNG: {type(ex).__name__}: {ex}")
    return out


# ---------------------------------------------------------------- tabella e sezione del report
def tabella_esposizione(zones):
    """Tabella per zona con le colonne di esposizione e vulnerabilita presenti (testi gia formattati in italiano). DataFrame vuoto se non c'e nessuna colonna."""
    import edh_report as R
    mappa = (("popolazione", "Popolazione", 0), ("densita_ab_km2", "Densita (ab/km2)", 0), ("anziani_pct", "Anziani 65+ (%)", 1),
             ("impermeabilizzazione_pct", "Impermeab. (%)", 1), ("verde_pct", "Verde (%)", 1), ("funzioni_sensibili", "Funzioni sensibili (n)", 0))
    cols = [(c, t, nd) for c, t, nd in mappa if c in zones.columns]
    if not cols:
        return pd.DataFrame()
    d = {"Zona": zones["zone_id"].astype(str).values if "zone_id" in zones.columns else [str(i) for i in zones.index]}
    for c, t, nd in cols:
        x = pd.to_numeric(zones[c], errors="coerce")
        d[t] = [R.fnum(float(v), nd) if pd.notna(v) else "n.d." for v in x]
    return pd.DataFrame(d)


def add_section(doc, state, number, zones, png_paths, strati=None, max_rows=20):
    """Aggiunge al documento la sezione «Dati di esposizione e vulnerabilita» (titolo, fonti, tabella, PNG, limiti). png_paths: elenco di PNG (anche vuoto).
    strati: dict di prepara_strati per la tabella dei conteggi (facoltativo). Ritorna il numero della sezione."""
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
    t = tabella_esposizione(zones) if zones is not None else pd.DataFrame()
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
        RL._picture(doc, p, 16)
        R._caption(doc, state, "Dati di esposizione e vulnerabilità: sezioni ISTAT, funzioni sensibili, impermeabilizzazione, copertura arborea e consumo di suolo (bordo blu: zone di analisi).")
    if not png:
        doc.add_paragraph("Mappe non incluse: nessun PNG di esposizione disponibile in questa elaborazione.")
    for ln in LIMITI:
        doc.add_paragraph(ln, style="List Bullet")
    doc.add_paragraph("Il consumo di suolo (SNPA/ISPRA) è un ripiego dell'impermeabilizzazione, non l'indicatore HRL Imperviousness; la mappa interattiva (file HTML collegato) permette di accendere e spegnere gli strati.").runs[0].font.size = Pt(9)
    return number
