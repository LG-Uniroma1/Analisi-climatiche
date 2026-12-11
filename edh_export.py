# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Salvataggio di mappe e grafici come immagini (PNG/SVG/PDF) e HTML interattivo.

Le mappe statiche usano matplotlib + geopandas (nessun browser necessario). Lo sfondo cartografico (contextily) e opzionale
e richiede internet: se manca o fallisce, la mappa viene salvata senza sfondo con un avviso. Lo sfondo predefinito e il satellite/ortofoto
"Esri.WorldImagery" (OpenStreetMap non e piu il predefinito: i suoi server possono bloccare le richieste senza identificazione).
Le mappe statiche sono impaginate per A4 da edh_figure (09/12/2026): larghezza utile, scala dei colori in una fascia sotto la mappa (non copre zone ne celle),
attribuzione dello sfondo nel piede; prima la scala era nel riquadro in alto a sinistra (edh_maplegend, che resta per le mappe folium e per edh_scale).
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


def salva_grafico(fig_or_ax, path, dpi=200, meta=None):
    """Salva un grafico alla sua misura (edh_figure.salva: niente ritaglio, metadati nei PNG)."""
    import edh_figure as F
    return F.salva(getattr(fig_or_ax, "figure", fig_or_ax), path, dpi, meta)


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


def _bounds_utente(gdf_user):
    try:
        return gdf_user.to_crs(4326).total_bounds if gdf_user is not None and len(gdf_user) else None
    except Exception:
        return None


def static_map(da, gdf_user=None, title="", cmap="YlOrRd", vmin=None, vmax=None, basemap=True,
               show_grid=True, path=None, dpi=200, figsize=None, label="", basemap_source=DEFAULT_BASEMAP, meta=None, nota=None):
    """Mappa statica di un campo 2D (latitude, longitude): celle del modello, griglia e zone utente, impaginata per A4 (edh_figure): larghezza utile 16,6 cm,
    estensione = celle + zone con margine (nessuno stiramento), scala dei colori in una fascia sotto la mappa (non copre i dati), attribuzione Esri nel piede.
    vmin/vmax: estremi della scala (predefiniti: minimo e massimo reali). Salva se path e indicato; i PNG portano i metadati edh_figure (scala e statistiche
    tra le celle, pesate cos lat come le tabelle del report). figsize e ignorato (compatibilita). Ritorna (fig, ax)."""
    import edh_figure as F
    g = E.grid_gdf(da)
    if len(g):
        lo_d, hi_d = float(g.value.min()), float(g.value.max())
        t_lo, t_hi, _ = F.scala_tonda(lo_d, hi_d)         # estremi tondi che includono minimo e massimo reali
        vmin = t_lo if vmin is None else float(vmin)
        vmax = t_hi if vmax is None else float(vmax)
    else:
        vmin, vmax = (0.0 if vmin is None else float(vmin)), (1.0 if vmax is None else float(vmax))
    if vmin == vmax:
        vmax = vmin + 1e-9
    est = F.estensione(g.total_bounds if len(g) else None, _bounds_utente(gdf_user)) if (len(g) or _bounds_utente(gdf_user) is not None) else F.estensione([12.0, 41.0, 13.0, 42.0])
    etichetta = label or title
    L = F.Impaginazione(est, 1, titolo=title, legende=[{"tipo": "continua", "etichetta": etichetta}], nota=nota, dpi=dpi)
    fig, ax = L.fig, L.ax
    if len(g):
        g.plot(column="value", ax=ax, cmap=cmap, vmin=vmin, vmax=vmax, alpha=0.7 if basemap else 1.0,
               edgecolor="black" if show_grid else "none", linewidth=0.3, legend=False, zorder=2)
    if gdf_user is not None and len(gdf_user):
        gu = gdf_user.to_crs(4326)
        pts = gu[gu.geom_type == "Point"]
        if len(pts) < len(gu):
            gu[gu.geom_type != "Point"].boundary.plot(ax=ax, color="blue", linewidth=1.6, zorder=3)
        if len(pts):
            pts.plot(ax=ax, color="blue", markersize=30, zorder=4)
    F.limiti(ax, est)
    ok = F.sfondo(ax, est, basemap, basemap_source)
    st = F.statistiche_griglia(da) if len(g) else dict(n=0, minimo=np.nan, mediana=np.nan, media=np.nan, massimo=np.nan)
    F.barra(L.legende[0], cmap, vmin, vmax, etichetta, dati=(st["minimo"], st["massimo"]))
    L.chiudi(ok, basemap_source)
    m = dict(tipo="mappa_continua", titolo=title, etichetta_legenda=etichetta, cmap=str(getattr(cmap, "name", cmap)), vmin=vmin, vmax=vmax, pannelli=1,
             dati_n=st["n"], dati_min=st["minimo"], dati_mediana=st["mediana"], dati_media=st["media"], dati_max=st["massimo"], statistiche="celle, cos lat",
             sfondo=basemap_source if basemap else None, sfondo_ok=ok)
    m.update(meta or {})
    fig._edh_meta = m
    if path is not None:
        F.salva(fig, path, dpi, m)
    return fig, ax


def static_risk_map(risk_gdf, column="R_futuro", title="Rischio", cmap="YlOrRd", basemap=True, path=None, dpi=200,
                    figsize=None, annotate=True, basemap_source=DEFAULT_BASEMAP, scale_labels=None, vmin=0.0, vmax=1.0, label=None, meta=None, nota=None, scala_pericolo=False):
    """Mappa statica delle zone colorate per una colonna (predefinito: indice di rischio su scala 0-1), con etichette zone_id senza sovrapposizioni,
    impaginata per A4 come static_map (scala sotto la mappa, attribuzione nel piede, estensione = zone con margine).
    vmin/vmax: estremi della scala; None = minimo e massimo reali. scale_labels=(a, b): la colonna e stata salvata come (x - a)/(b - a) su 0..1 (vecchio formato di dR):
    i valori sono riportati su a..b prima di disegnare. scala_pericolo=True (pericolo H, sotto-indici di pericolo, rischio R): con valori oltre 1 la scala arriva al massimo osservato
    (a passi di 0,25, al piu 2,5), con le etichette 0, 0,5, 1 (limite alto del range, linea nera), 1,25, 1,5, 2...; senza valori oltre 1 resta 0-1. Zone senza valore: solo contorno. Statistiche nei metadati: tra le zone, non pesate (come le tabelle «Valori d'area»)."""
    import edh_figure as F
    g = risk_gdf.to_crs(4326).copy()
    vals = pd_numeric(g[column]) if column in g.columns else np.full(len(g), np.nan)
    if scale_labels is not None:
        a, b = scale_labels
        vals = a + vals * (b - a)
        vmin, vmax = (a if vmin == 0.0 else vmin), (b if vmax == 1.0 else vmax)
    g["_v"] = vals
    fin = np.isfinite(vals)
    ticks, marca = None, None
    if scala_pericolo and vmin == 0.0 and vmax == 1.0 and fin.any():
        import edh_scala_pericolo as SP
        vmax = SP.vmax_scala(vals[fin])
        ticks, marca = SP.ticks_scala(vmax), (1.0 if vmax > 1.0 else None)
        if vmax > 1.0 and label:
            label = label.replace("(0-1, adimensionale)", "(0-1 nel range; oltre 1 = oltre il range, adimensionale)").replace("0-1, adimensionale", "0-1 nel range; oltre 1 = oltre il range, adimensionale")
    if fin.any() and (vmin is None or vmax is None):
        t_lo, t_hi, _ = F.scala_tonda(float(np.nanmin(vals)), float(np.nanmax(vals)))     # estremi tondi che includono minimo e massimo reali
        vmin, vmax = (t_lo if vmin is None else vmin), (t_hi if vmax is None else vmax)
    if vmin is None:
        vmin = 0.0
    if vmax is None:
        vmax = 1.0
    vmin, vmax = float(vmin), float(vmax)
    if vmin == vmax:
        vmax = vmin + 1e-9
    est = F.estensione(g.total_bounds)
    etichetta = label or title
    L = F.Impaginazione(est, 1, titolo=title, legende=[{"tipo": "continua", "etichetta": etichetta}], nota=nota, dpi=dpi)
    fig, ax = L.fig, L.ax
    if fin.any():
        g[fin].plot(column="_v", ax=ax, cmap=cmap, vmin=vmin, vmax=vmax, edgecolor="black", linewidth=0.8, alpha=0.75 if basemap else 1.0, legend=False, zorder=2)
    if (~fin).any():
        g[~fin].boundary.plot(ax=ax, color="black", linewidth=0.8, linestyle="--", zorder=2)
    F.limiti(ax, est)
    ok = F.sfondo(ax, est, basemap, basemap_source)
    if annotate and "zone_id" in g.columns:
        F.etichette_zone(ax, g)
    st = F.statistiche_zone(vals)
    F.barra(L.legende[0], cmap, vmin, vmax, etichetta, dati=(st["minimo"], st["massimo"]), ticks=ticks, marca=marca)
    L.chiudi(ok, basemap_source)
    m = dict(tipo="mappa_continua", titolo=title, etichetta_legenda=etichetta, colonna=column, cmap=str(getattr(cmap, "name", cmap)), vmin=vmin, vmax=vmax, pannelli=1,
             dati_n=st["n"], dati_min=st["minimo"], dati_mediana=st["mediana"], dati_media=st["media"], dati_max=st["massimo"], statistiche="zone, non pesate",
             sfondo=basemap_source if basemap else None, sfondo_ok=ok)
    m.update(meta or {})
    fig._edh_meta = m
    if path is not None:
        F.salva(fig, path, dpi, m)
    return fig, ax


def pd_numeric(s):
    import pandas as pd
    return pd.to_numeric(pd.Series(s), errors="coerce").to_numpy(dtype=float)


TITOLI_RISCHIO = {"R_storico": ("Rischio storico per zona", "Indice di rischio R, periodo storico (0-1, adimensionale)"),
                  "R_futuro": ("Rischio futuro per zona", "Indice di rischio R, periodo futuro (0-1, adimensionale)"),
                  "dR": ("Variazione del rischio per zona (futuro - storico)", "Variazione dell'indice di rischio dR = R futuro - R storico (adimensionale)")}


def mappa_rischio(rg, col, path, basemap=True, basemap_source=DEFAULT_BASEMAP, dpi=150, title=None):
    """Mappa di R_storico, R_futuro (scala 0-1) o dR (valori reali: scala divergente se di segno misto, sequenziale se di un solo segno), titoli in italiano."""
    import edh_figure as F
    tit, lab = TITOLI_RISCHIO[col]
    if col == "dR":
        cmap, a, b = F.scala_differenza(pd_numeric(rg[col]))
        return static_risk_map(rg, col, title=title or tit, cmap=cmap, vmin=a, vmax=b, label=lab, basemap=basemap, basemap_source=basemap_source, path=path, dpi=dpi,
                               meta=dict(indicatore=col, unita=""))
    return static_risk_map(rg, col, title=title or tit, label=lab, basemap=basemap, basemap_source=basemap_source, path=path, dpi=dpi, meta=dict(indicatore=col, unita=""),
                           scala_pericolo=True)


def mappa_differenza(da, zones, nome, unita, path=None, basemap=True, basemap_source=DEFAULT_BASEMAP, dpi=150, pioggia=False, var=None, title=None):
    """Mappa futuro - storico per cella: scala divergente simmetrica se i valori hanno segno misto, sequenziale sul minimo e massimo reali se di un solo segno."""
    import edh_figure as F
    cmap, a, b = F.scala_differenza(da.values, pioggia)
    lab = f"Differenza futuro - storico: {nome}" + (f" ({unita})" if unita else " (adimensionale)")
    return static_map(da, zones, title=title or f"{nome}: futuro - storico", cmap=cmap, vmin=a, vmax=b, basemap=basemap, path=path, dpi=dpi, label=lab,
                      basemap_source=basemap_source, meta=dict(indicatore=var, unita=unita, grandezza="differenza"))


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
            fig, _ = mappa_differenza(delta[v], zones, nome, un, path=p, basemap=basemap, basemap_source=basemap_source, dpi=dpi, var=v,
                                      pioggia=v in ("prcptot", "prcptot_etccdi", "rx1day", "rx5day", "wet_days", "heavy_rain_days", "R10mm", "SDII", "CWD", "R95pTOT", "R99pTOT"))
            _libera(fig); created.append(p)
            if html:
                f = _try_html(lambda: E.make_map(delta[v], zones, title=nome, cmap="RdBu_r"), outdir / f"delta_{v}.html")
                if f:
                    created.append(f)
        for v in names[:n_series]:
            if v in clim["ind_h"].data_vars and v in clim["ind_f"].data_vars:
                ax = E.plot_annual(clim["ind_h"], clim["ind_f"], v, unit=LB.unit_label(indicator_unit(v)), mask=clim.get("mask"))
                p = salva_grafico(ax, outdir / f"serie_{v}.{fmt}", dpi, dict(tipo="grafico", indicatore=v))
                _libera(ax.figure); created.append(p)
    risk = out.get("risk")
    if risk is not None and risk.get("risk") is not None:
        rg, sens = risk["risk"], risk.get("sensitivity")
        for col in ("R_storico", "R_futuro", "dR"):
            if col in rg.columns:
                p = outdir / f"rischio_{col}.{fmt}"
                fig, _ = mappa_rischio(rg, col, p, basemap=basemap, basemap_source=basemap_source, dpi=dpi)
                _libera(fig); created.append(p)
        if len(rg) >= 2:   # con una sola zona la classifica sarebbe una barra: non si produce
            ax = E.plot_risk_ranking(rg, sens=sens)
            p = salva_grafico(ax, outdir / f"classifica_rischio.{fmt}", dpi, dict(tipo="grafico", indicatore="classifica_rischio"))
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

