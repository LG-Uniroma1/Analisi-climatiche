# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Mappa per cella (edh_gridmap, sezione 7b): colora tutte le celle che intersecano l'area di studio, anche se il centro cella e fuori.

edh_gridmap.cell_stats azzera (NaN, quindi trasparente nella mappa) le celle fuori dalla maschera dell'estrazione, che tiene solo le celle il cui CENTRO cade dentro la geometria
(edh_climate.select_region). Con un'area piccola o con il buffer di un punto restano colorate poche celle, anche una sola, benche l'area ne intersechi altre.
Con apply() cell_stats usa invece l'INTERSEZIONE tra il poligono di ogni cella e la geometria dell'area (res['gdf'], cioe le zone o il buffer del punto, in qualunque CRS):
- celle che intersecano l'area in almeno un punto: colorate (nella mappa con opacita 0,65, cioe in trasparenza);
- celle che non la intersecano: NaN, totalmente trasparenti.
Un punto senza buffer colora la cella che lo contiene. Il confine in comune conta come intersezione (un'area che tocca soltanto il bordo di una cella la colora).
Senza res['gdf'], con geometrie vuote o se nessuna cella interseca, resta il comportamento originale (maschera dell'estrazione). Le statistiche per cella sono le stesse di prima; cambia solo quali celle sono visibili,
e quindi la scala comune dei colori (edh_gridscale) si calcola su tutte le celle visibili. Non cambia la media d'area della tabella di sintesi, che usa ancora la maschera dei centri.
cs['area_celle'] riporta il numero di celle visibili. Non provato in un browser reale ne con dati EDH reali. Chiamabile piu volte; restore() ripristina cell_stats.
"""
import numpy as np

import edh_gridmap as G

_state = {"orig": None}


def area_cell_mask(lat, lon, area):
    """Matrice booleana (len(lat) x len(lon)): True per le celle il cui poligono interseca la geometria di area (GeoDataFrame/GeoSeries, qualunque CRS).
    None se area manca o non ha geometrie valide."""
    if area is None or len(area) == 0:
        return None
    import shapely
    import edh_climate as E
    g = area.geometry if hasattr(area, "geometry") else area
    if getattr(g, "crs", None) is not None:
        g = g.to_crs(4326)
    g = g[~(g.isna() | g.is_empty)]
    if len(g) == 0:
        return None
    union = shapely.union_all(list(g.values))
    polys = np.empty(len(lat) * len(lon), dtype=object)
    polys[:] = list(E._cell_polys(np.asarray(lat), np.asarray(lon)))
    return np.asarray(shapely.intersects(polys, union)).reshape(len(lat), len(lon))


def _wrapped(res, *args, **kwargs):
    orig = _state["orig"]
    area = res.get("gdf") if hasattr(res, "get") else None
    if area is None:
        return orig(res, *args, **kwargs)
    cs = orig(dict(res, mask=None), *args, **kwargs)
    m = area_cell_mask(cs["lat"], cs["lon"], area)
    if m is None or not m.any():
        return orig(res, *args, **kwargs)
    for k in cs["data"]:
        for p in cs["data"][k]:
            for s in cs["data"][k][p]:
                cs["data"][k][p][s] = np.where(m, cs["data"][k][p][s], np.nan)
    cs["area_celle"] = int(m.sum())
    cs["map_selection_rule"] = "intersezione_qualsiasi_punto"   # regola di colorazione (contesto); non e la regola di aggregazione (v. edh_pesature)
    return cs


def apply():
    """Installa il gancio in edh_gridmap.cell_stats. Ritorna True se lo ha installato, False se era gia attivo."""
    if _state["orig"] is not None and G.cell_stats is _wrapped:
        return False
    _state["orig"] = G.cell_stats
    G.cell_stats = _wrapped
    return True


def restore():
    """Ripristina edh_gridmap.cell_stats originale."""
    if _state["orig"] is not None and G.cell_stats is _wrapped:
        G.cell_stats = _state["orig"]
    _state["orig"] = None
