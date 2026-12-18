# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Edifici con altezza da GlobalBuildingAtlas LoD1 (TUM) nella copia GeoParquet di Source Cooperative, per edh_shadow.compute_shade(buildings=...).

Cosa fa: la copia GeoParquet (Taylor Geospatial, https://source.coop/tge-labs/globalbuildingatlas-lod1) ha un file per riquadro 5x5 gradi ('e010_n45_e015_n40.parquet'),
poligoni in EPSG:4326, colonna 'height' in metri (-999 = senza altezza), colonna 'bbox' (xmin, ymin, xmax, ymax) e file ordinati nello spazio: DuckDB legge solo i gruppi di righe
che intersecano le zone con richieste HTTP a intervalli, senza scaricare il riquadro (pagine di Source Cooperative e di terzi lette il 29/11/2026; la dimensione dei file non e verificata). Il risultato e salvato in cache come GeoPackage.
Perche non usa edh_gba.fetch_height: i raster GBA.Height sono su mediaTUM dentro ZIP molto grandi e il server ha dato timeout in lettura (esecuzione reale del 29/11/2026).
Licenza: GBA.LoD1 e CC BY-NC 4.0 (uso non commerciale, scheda del dataset); la copia di Source Cooperative non dichiara una licenza propria nella pagina letta e include poligoni derivati da OpenStreetMap (ODbL):
va dichiarata anche l'attribuzione a OpenStreetMap e verificato l'uso previsto. Le altezze sono stime da satellite con errori anche di piani interi.
Cosa NON fa: non e stato provato sul server reale (i test usano file Parquet locali creati per la prova); non verifica la versione di DuckDB ne il tipo con cui legge la colonna geometrica
(si prova prima la lettura diretta dei byte WKB, poi ST_AsWKB con l'estensione spatial); nessuna verifica delle altezze contro misure indipendenti.
"""
import hashlib
from pathlib import Path

import geopandas as gpd
import pandas as pd
import shapely

import edh_duckdb_rete as DR
import edh_gba as G

URL_HTTPS = "https://data.source.coop/tge-labs/globalbuildingatlas-lod1/{tile}.parquet"
URL_S3 = "s3://us-west-2.opendata.source.coop/tge-labs/globalbuildingatlas-lod1/{tile}.parquet"
LOD1_INFO = dict(
    fonte="GlobalBuildingAtlas LoD1 (TUM), copia GeoParquet su Source Cooperative (Taylor Geospatial)",
    licenza="CC BY-NC 4.0 (GBA.LoD1, uso non commerciale); la copia include poligoni da OpenStreetMap (ODbL): citare anche OpenStreetMap contributors; verificare l'uso previsto",
    note="altezze stimate da immagini satellitari: errori possibili anche di piani interi; -999 = altezza assente",
)


def _sql_query(url, bbox, geom_expr):
    w, s, e, n = bbox
    u = str(url).replace("'", "''")
    return (f"SELECT height, {geom_expr} AS geometry FROM read_parquet('{u}') "
            f"WHERE bbox.xmin <= {e!r} AND bbox.xmax >= {w!r} AND bbox.ymin <= {n!r} AND bbox.ymax >= {s!r}")


def _rows_to_gdf(rows):
    if not rows:
        return gpd.GeoDataFrame({"height": []}, geometry=[], crs=4326)
    h = [float(r[0]) if r[0] is not None else float("nan") for r in rows]
    g = shapely.from_wkb([bytes(r[1]) for r in rows])
    return gpd.GeoDataFrame({"height": h}, geometry=g, crs=4326)


def _read_tile(con, url, bbox):
    """GeoDataFrame degli edifici del file che intersecano il rettangolo: prima i byte WKB cosi come sono, poi con ST_AsWKB (estensione spatial).
    Un errore di rete o un'interruzione (edh_duckdb_rete.classifica) e rilanciato com'e: non e un problema di tipo della colonna, quindi niente ripiego su spatial."""
    try:
        return _rows_to_gdf(con.execute(_sql_query(url, bbox, "geometry")).fetchall())
    except Exception as first:
        if DR.classifica(first)[0] == "rete":
            raise
        try:
            con.execute("INSTALL spatial")
            con.execute("LOAD spatial")
            return _rows_to_gdf(con.execute(_sql_query(url, bbox, "ST_AsWKB(geometry)")).fetchall())
        except Exception as second:
            if DR.classifica(second)[0] == "rete":
                raise
            raise RuntimeError(f"lettura non riuscita: {type(first).__name__}: {first} | con spatial: {type(second).__name__}: {second}")


class _Connessione:
    """Connessione DuckDB aperta al primo uso e rifatta dopo un errore di rete o un timeout (connessione nuova a ogni nuovo tentativo). `fissa`: connessione fornita dal chiamante (mai chiusa qui)."""

    def __init__(self, fissa=None, timeout_s=None):
        self.fissa, self.timeout_s, self.corrente = fissa, timeout_s, None

    def get(self):
        if self.fissa is not None:
            return self.fissa
        if self.corrente is None:
            self.corrente = _connect(self.timeout_s)
        return self.corrente

    def _chiudi_una(self, con):
        try:
            con.close()
        except Exception:
            pass

    def reset(self):
        """Chiude la connessione corrente senza attendere (potrebbe essere bloccata) e fa aprire una nuova al prossimo uso."""
        if self.corrente is not None:
            import threading
            threading.Thread(target=self._chiudi_una, args=(self.corrente,), daemon=True).start()
            self.corrente = None

    def chiudi(self):
        if self.corrente is not None:
            self._chiudi_una(self.corrente)
            self.corrente = None


def _read_tile_protetto(h, url, bbox, timeout_s=None):
    """_read_tile con la protezione comune (edh_duckdb_rete): watchdog (con.interrupt() oltre timeout_s), nuovi tentativi solo per errori di rete e connessione nuova a ogni tentativo."""
    def una(ctx):
        con = h.get()
        if callable(getattr(con, "interrupt", None)):
            ctx.su_interruzione(con.interrupt)
        return _read_tile(con, url, bbox)
    return DR.esegui_protetto(una, timeout_s=timeout_s, etichetta="GBA LoD1", prima_di_riprovare=h.reset)


def _connect(timeout_s=None):
    """Connessione DuckDB nuova con httpfs e le impostazioni di rete comuni (edh_duckdb_rete.impostazioni_http: http_timeout in SECONDI, http_retries,
    http_retry_wait_ms, http_retry_backoff). Fino al 18/12/2026 http_timeout era dato in millisecondi (120000 s di fatto: nessun timeout)."""
    import duckdb
    con = duckdb.connect()
    try:
        con.execute("INSTALL httpfs")
        con.execute("LOAD httpfs")
    except Exception:
        pass
    for k, v in DR.impostazioni_http(timeout_s).items():
        try:
            con.execute(f"SET {k}={v}")
        except Exception:
            pass
    try:
        con.execute("SET s3_region='us-west-2'")
    except Exception:
        pass
    # AC-11: DuckDB userebbe per impostazione predefinita fino all'80% della RAM della macchina, in concorrenza con il kernel Python. Limite prudente:
    # il 35% della RAM disponibile (tra 512 MB e 3 GB) e 2 thread. Se la query non ci sta, DuckDB da un errore chiaro invece di esaurire la RAM del kernel.
    try:
        import edh_memoria as MEM
        disp = MEM.ram_disponibile_mb()
        if disp:
            con.execute(f"SET memory_limit='{int(max(512, min(3072, 0.35 * disp)))}MB'")
        con.execute("SET threads=2")
    except Exception:
        pass
    return con


def fetch_buildings(zones, dest_dir="/content/dati_aperti", margin_m=250.0, url_templates=None, con=None, timeout_s=120):
    """(GeoDataFrame EPSG:4326 con 'height' e geometria, info) degli edifici attorno alle zone (margine margin_m), con cache in dest_dir/gba_lod1.
    url_templates: indirizzi con {tile} (predefiniti: HTTPS e S3 di Source Cooperative), provati in ordine per ogni riquadro. RuntimeError con i tentativi se nessuno risponde.
    info: fonte, licenza, note, riquadri, n_edifici, n_senza_altezza, cache."""
    bbox = G.padded_bbox(zones, margin_m)
    base = Path(dest_dir) / "gba_lod1"
    key = hashlib.sha1(("%.5f_%.5f_%.5f_%.5f" % bbox).encode()).hexdigest()[:12]
    cache = base / f"edifici_{key}.gpkg"
    info = dict(LOD1_INFO, bbox=tuple(round(v, 5) for v in bbox))
    if cache.exists():
        gdf = gpd.read_file(cache)
        info.update(cache=True, riquadri=None, n_edifici=int(len(gdf)), n_senza_altezza=int((~(gdf["height"] > 0)).sum()))
        return gdf, info
    templates = list(url_templates or (URL_HTTPS, URL_S3))
    h = _Connessione(con, timeout_s)
    try:
        return _scarica_riquadri(h, bbox, templates, base, cache, info, timeout_s)
    finally:
        h.chiudi()      # AC-11: la connessione DuckDB aperta qui non resta viva (memoria della sessione); quella fornita dal chiamante non si tocca


def _scarica_riquadri(h, bbox, templates, base, cache, info, timeout_s=None):
    tiles, parts, errori = G.tiles_for_bbox(*bbox), [], []
    for tile in tiles:
        ok = False
        for t in templates:
            url = t.format(tile=tile)
            try:
                parts.append(_read_tile_protetto(h, url, bbox, timeout_s))
                ok = True
                break
            except Exception as ex:
                errori.append(f"{url}: {ex}")
        if not ok:
            raise RuntimeError(f"Nessun indirizzo ha risposto per il riquadro {tile}: " + " | ".join(errori))
    gdf = gpd.GeoDataFrame(pd.concat(parts, ignore_index=True), geometry="geometry", crs=4326) if parts else _rows_to_gdf([])
    base.mkdir(parents=True, exist_ok=True)
    gdf.to_file(cache, driver="GPKG")
    info.update(cache=False, riquadri=tiles, n_edifici=int(len(gdf)), n_senza_altezza=int((~(gdf["height"] > 0)).sum()))
    return gdf, info
