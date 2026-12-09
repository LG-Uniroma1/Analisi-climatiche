"""Salvataggio di mappe e grafici come immagini (PNG/SVG/PDF) e HTML interattivo.

Le mappe statiche usano matplotlib + geopandas (nessun browser necessario). Lo sfondo cartografico (contextily) e opzionale
e richiede internet: se manca o fallisce, la mappa viene salvata senza sfondo con un avviso. Lo sfondo predefinito e il satellite/ortofoto
"Esri.WorldImagery" (OpenStreetMap non e piu il predefinito: i suoi server possono bloccare le richieste senza identificazione).
La scala di colore e in alto a sinistra su un riquadro bianco semitrasparente, con minimo, valore centrale e massimo (edh_maplegend).
"""
import gc
import warnings
from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt
import edh_climate as E
import edh_maplegend as ML
import edh_labels as LB
from edh_excel import indicator_unit

DEFAULT_BASEMAP = "Esri.WorldImagery"


def save_figure(fig_or_ax, path, dpi=200):
    """Salva una Figure o un Axes matplotlib. Il formato segue l'estensione (.png, .svg, .pdf, .jpg)."""
    fig = getattr(fig_or_ax, "figure", fig_or_ax)
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(p, dpi=dpi, bbox_inches="tight")
    return p


def save_map_html(m, path):
    """Salva una mappa folium (make_map, make_risk_map) come HTML interattivo (stile edh_maplegend: legenda in alto a sinistra, senza livello OSM)."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    ML.style_map(m)
    m.save(str(p))
    return p


def _libera(fig):
    """Chiude la figura e raccoglie i rifiuti: nessuna figura resta registrata in pyplot (AC-11)."""
    plt.close(fig)
    gc.collect()


_BASEMAP_CACHE = {}          # (sorgente, estensione) -> (immagine, estensione): UNA sola richiesta di tessere per area e sorgente (AC-11)
_BASEMAP_CACHE_MAX = 3
_BASEMAP_STATS = {"richieste": 0, "riusi": 0}


def basemap_cache_clear():
    """Svuota la cache in memoria dello sfondo cartografico (liberare RAM dopo le immagini)."""
    _BASEMAP_CACHE.clear()


def _basemap_image(cx, provider, source, x0, x1, y0, y1):
    """(immagine, estensione) dello sfondo in EPSG:4326 per l'area: scaricata una volta sola e riusata dalle mappe con la stessa estensione e sorgente."""
    key = (source, round(float(x0), 5), round(float(x1), 5), round(float(y0), 5), round(float(y1), 5))
    hit = _BASEMAP_CACHE.get(key)
    if hit is not None:
        _BASEMAP_STATS["riusi"] += 1
        return hit
    _BASEMAP_STATS["richieste"] += 1
    img, ext = cx.bounds2img(x0, y0, x1, y1, ll=True, source=provider)
    img, ext = cx.warp_tiles(img, ext, "EPSG:4326")
    while len(_BASEMAP_CACHE) >= _BASEMAP_CACHE_MAX:
        _BASEMAP_CACHE.pop(next(iter(_BASEMAP_CACHE)))
    _BASEMAP_CACHE[key] = (img, ext)
    return img, ext


def _add_basemap(ax, crs=4326, source=DEFAULT_BASEMAP):
    try:
        import contextily as cx
        provider = cx.providers
        for part in source.split("."):
            provider = provider[part]
        if crs != 4326:
            cx.add_basemap(ax, crs=crs, source=provider, attribution_size=6)
            return True
        x0, x1 = ax.get_xlim()
        y0, y1 = ax.get_ylim()
        img, ext = _basemap_image(cx, provider, source, x0, x1, y0, y1)
        ax.imshow(img, extent=ext, interpolation="bilinear", zorder=0)
        ax.set_xlim(x0, x1)
        ax.set_ylim(y0, y1)
        cx.add_attribution(ax, text=getattr(provider, "attribution", None) or provider.get("attribution", ""), font_size=6)
        return True
    except Exception as ex:
        warnings.warn(f"Sfondo cartografico non disponibile ({ex}): mappa salvata senza sfondo.")
        return False


NOTA_SENZA_SFONDO = "Sfondo cartografico non disponibile (rete o contextily assenti)"


def sfondo_con_nota(ax, crs=4326, source=DEFAULT_BASEMAP):
    """Aggiunge lo sfondo (Esri satellite per predefinito, con attribuzione) all'asse; se il download fallisce scrive la nota
    NOTA_SENZA_SFONDO nella mappa (cosi chi legge sa che manca) e ritorna False. Da chiamare dopo aver fissato i limiti dell'asse."""
    ok = _add_basemap(ax, crs, source)
    if not ok:
        ax.text(0.99, 0.01, NOTA_SENZA_SFONDO, transform=ax.transAxes, ha="right", va="bottom", fontsize=6, color="#555555",
                bbox=dict(facecolor="white", alpha=0.7, edgecolor="none", pad=1.5), zorder=30)
    return ok


def static_map(da, gdf_user=None, title="", cmap="YlOrRd", vmin=None, vmax=None, basemap=True,
               show_grid=True, path=None, dpi=200, figsize=(7, 6), label="", basemap_source=DEFAULT_BASEMAP):
    """Mappa statica di un campo 2D (latitude, longitude) con celle del modello, griglia e zone utente. Salva se path e indicato.
    La scala di colore e in alto a sinistra su riquadro bianco semitrasparente."""
    g = E.grid_gdf(da)
    fig, ax = plt.subplots(figsize=figsize)
    vmin = float(g.value.min()) if vmin is None else vmin
    vmax = float(g.value.max()) if vmax is None else vmax
    if vmin == vmax:
        vmax = vmin + 1e-9
    g.plot(column="value", ax=ax, cmap=cmap, vmin=vmin, vmax=vmax, alpha=0.7 if basemap else 1.0,
           edgecolor="black" if show_grid else "none", linewidth=0.3, legend=False)
    if gdf_user is not None:
        gdf_user.to_crs(4326).boundary.plot(ax=ax, color="blue", linewidth=2)
        pts = gdf_user[gdf_user.geom_type == "Point"]
        if len(pts):
            pts.plot(ax=ax, color="blue", markersize=40)
    b = g.total_bounds
    ax.set_xlim(b[0], b[2]); ax.set_ylim(b[1], b[3])
    ax.set_xlabel("Longitudine"); ax.set_ylabel("Latitudine"); ax.set_title(title)
    if basemap:
        sfondo_con_nota(ax, 4326, basemap_source)
    ax.set_aspect(1 / np.cos(np.deg2rad((b[1] + b[3]) / 2)))
    ML.add_inset_colorbar(ax, ML.scalar_mappable(cmap, vmin, vmax), label=label or title)
    if path is not None:
        save_figure(fig, path, dpi)
    return fig, ax


def static_risk_map(risk_gdf, column="R_futuro", title="Rischio", cmap="YlOrRd", basemap=True, path=None, dpi=200,
                    figsize=(7, 6), annotate=True, basemap_source=DEFAULT_BASEMAP, scale_labels=None):
    """Mappa statica delle zone colorate per indice di rischio [0-1], con etichette zone_id e scala in alto a sinistra.
    scale_labels=(a, b): valori mostrati sulla scala al posto di 0..1 (per dR salvato come (dR+1)/2: (-1, 1))."""
    g = risk_gdf.to_crs(4326)
    fig, ax = plt.subplots(figsize=figsize)
    g.plot(column=column, ax=ax, cmap=cmap, vmin=0, vmax=1, edgecolor="black", linewidth=0.8,
           alpha=0.75 if basemap else 1.0, legend=False)
    if annotate and "zone_id" in g.columns:
        for _, r in g.iterrows():
            c = r.geometry.representative_point()
            ax.annotate(str(r["zone_id"]), (c.x, c.y), ha="center", fontsize=7)
    b = g.total_bounds
    ax.set_xlim(b[0], b[2]); ax.set_ylim(b[1], b[3])
    ax.set_xlabel("Longitudine"); ax.set_ylabel("Latitudine"); ax.set_title(title)
    if basemap:
        sfondo_con_nota(ax, 4326, basemap_source)
    ax.set_aspect(1 / np.cos(np.deg2rad((b[1] + b[3]) / 2)))
    ML.add_inset_colorbar(ax, ML.scalar_mappable(cmap, 0, 1), label=title, value_range=scale_labels)
    if path is not None:
        save_figure(fig, path, dpi)
    return fig, ax


def _try_html(build, path):
    try:
        return save_map_html(build(), path)
    except ImportError as ex:
        warnings.warn(f"HTML non creato (modulo mancante: {ex})")
        return None


def export_images(out, outdir, indicators=None, fmt="png", dpi=200, basemap=True, html=True, max_indicators=12,
                  basemap_source=DEFAULT_BASEMAP, n_series=3):
    """Salva immagini (e HTML) dai risultati di run_pipeline: mappe delta (futuro - storico), mappe di rischio,
    classifica del rischio e serie annuali. max_indicators e n_series: None = tutti. basemap_source: es. "Esri.WorldImagery" (satellite).
    Ritorna l'elenco dei file creati."""
    outdir = Path(outdir) / "immagini"
    outdir.mkdir(parents=True, exist_ok=True)
    if dpi is not None and dpi > 150 and (max_indicators is None or max_indicators > 12) and not indicators:
        warnings.warn(f"export_images con dpi={dpi} e {'tutti gli' if max_indicators is None else max_indicators} indicatori: ogni mappa con sfondo occupa temporaneamente "
                      "oltre 100 MB di RAM e molto tempo. Con poca RAM riduci dpi (es. 120) o max_indicators (es. 12).")
    clim, zones = out["climate"], out.get("zones")
    created = []
    delta = clim.get("delta")
    if delta is not None and "latitude" in delta.dims:
        names = list(indicators) if indicators else list(delta.data_vars)[:max_indicators]
        for v in names:
            if v not in delta.data_vars:
                warnings.warn(f"Indicatore '{v}' non presente: saltato")
                continue
            p = outdir / f"delta_{v}.{fmt}"
            nome, un = LB.indicator_label(v), LB.unit_label(indicator_unit(v))
            fig, _ = static_map(delta[v], zones, title=f"{nome}: futuro - storico", cmap="RdBu_r",
                                vmin=-float(np.nanmax(np.abs(delta[v].values))) or None,
                                vmax=float(np.nanmax(np.abs(delta[v].values))) or None,
                                basemap=basemap, path=p, dpi=dpi, label=f"{nome} [{un}]" if un else nome, basemap_source=basemap_source)
            _libera(fig); created.append(p)
            if html:
                f = _try_html(lambda: E.make_map(delta[v], zones, title=nome, cmap="RdBu_r"), outdir / f"delta_{v}.html")
                if f:
                    created.append(f)
        for v in names[:n_series]:
            if v in clim["ind_h"].data_vars and v in clim["ind_f"].data_vars:
                ax = E.plot_annual(clim["ind_h"], clim["ind_f"], v, unit=LB.unit_label(indicator_unit(v)), mask=clim.get("mask"))
                p = save_figure(ax, outdir / f"serie_{v}.{fmt}", dpi)
                _libera(ax.figure); created.append(p)
    risk = out.get("risk")
    if risk is not None and risk.get("risk") is not None:
        rg, sens = risk["risk"], risk.get("sensitivity")
        for col in ("R_storico", "R_futuro", "dR"):
            if col in rg.columns:
                p = outdir / f"rischio_{col}.{fmt}"
                lo = rg.copy()
                if col == "dR":
                    lo[col] = (lo[col] + 1) / 2
                fig, _ = static_risk_map(lo, col, title=f"Rischio ({col}" + (": variazione futuro - storico)" if col == "dR" else ")"),
                                         basemap=basemap, path=p, dpi=dpi, basemap_source=basemap_source,
                                         scale_labels=(-1, 1) if col == "dR" else None)
                _libera(fig); created.append(p)
        ax = E.plot_risk_ranking(rg, sens=sens)
        p = save_figure(ax, outdir / f"classifica_rischio.{fmt}", dpi)
        _libera(ax.figure); created.append(p)
        if html:
            f = _try_html(lambda: E.make_risk_map(rg, column="R_futuro", title="Rischio futuro"), outdir / "rischio_futuro.html")
            if f:
                created.append(f)
    plt.close("all")          # nessuna figura trattenuta; sfondo in memoria rilasciato (le immagini sono su disco, si restituiscono solo i percorsi)
    basemap_cache_clear()
    try:
        import edh_memoria as MEM
        MEM.rilascia()
    except Exception:
        gc.collect()
    return created

