# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""edh_gba: nomi dei riquadri, ZIP remoto a intervalli e selezione dei GeoTIFF con un server simulato (nessuna rete, nessun dato TUM)."""
import io
import zipfile

import geopandas as gpd
import pytest
from shapely.geometry import box

import edh_gba as G


def _zip_bytes():
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_STORED) as z:
        for nome in ("12.4_42.0_12.6_41.8_sr_ss.tif", "12.6_42.0_12.8_41.8_sr_ss.tif", "13.0_42.0_13.2_41.8_sr_ss.tif", "readme.txt"):
            z.writestr("Height/" + nome, (nome * 500).encode())
    return b.getvalue()


class Risposta:
    def __init__(self, status, content=b"", headers=None):
        self.status_code, self.content, self.headers = status, content, headers or {}

    def close(self):
        pass


class Server:
    """Simula un server con richieste a intervalli; urls_ok = indirizzi che rispondono, gli altri 404."""

    def __init__(self, data, urls_ok, a_intervalli=True):
        self.data, self.urls_ok, self.a_intervalli, self.richieste = data, urls_ok, a_intervalli, []

    def get(self, url, headers=None, auth=None, timeout=None, stream=False, allow_redirects=True):
        self.richieste.append((url, (headers or {}).get("Range"), auth))
        if url not in self.urls_ok:
            return Risposta(404)
        rng = (headers or {}).get("Range")
        if not rng or not self.a_intervalli:
            return Risposta(200, self.data)
        a, b = (int(x) for x in rng.split("=")[1].split("-"))
        return Risposta(206, self.data[a: b + 1], {"Content-Range": f"bytes {a}-{min(b, len(self.data) - 1)}/{len(self.data)}"})


def _zones():
    return gpd.GeoDataFrame({"zone_id": ["A"]}, geometry=[box(12.48, 41.88, 12.50, 41.90)], crs=4326)


def test_nomi_dei_riquadri():
    assert G.tile_name(10, 45) == "e010_n45_e015_n40"
    assert G.tile_name(0, 10) == "e000_n10_e005_n05" and G.tile_name(5, 0) == "e005_n00_e010_s05" and G.tile_name(-5, 45) == "w005_n45_e000_n40"
    assert G.tiles_for_bbox(12.4, 41.8, 12.6, 41.95) == ["e010_n45_e015_n40"]
    assert G.tiles_for_bbox(4.9, 41.8, 5.1, 41.95) == ["e000_n45_e005_n40", "e005_n45_e010_n40"]
    with pytest.raises(ValueError):
        G.tiles_for_bbox(1, 1, 0, 2)


def test_continente_e_nomi_dei_geotiff():
    assert G.guess_continent(12.5, 41.9) == "europe"
    with pytest.raises(ValueError, match="continent"):
        G.guess_continent(100.0, 10.0)
    assert G.parse_member("Height/12.4_42.0_12.6_41.8_sr_ss.tif") == (12.4, 41.8, 12.6, 42.0)
    assert G.parse_member("0.0_9.2_0.2_9.0_sr_ss.tif") == (0.0, 9.0, 0.2, 9.2)
    assert G.parse_member("readme.txt") is None


def test_file_remoto_a_intervalli_legge_come_un_file():
    data = _zip_bytes()
    f = G.HttpRangeFile("u", len(data), session=Server(data, {"u"}), block=1000, max_blocks=2)
    assert f.read(10) == data[:10] and f.tell() == 10
    f.seek(-30, 2)
    assert f.read() == data[-30:]
    f.seek(1500)
    assert f.read(2600) == data[1500:4100] and len(f._cache) <= 2


def test_zip_remoto_seleziona_ed_estrae_solo_i_riquadri_necessari(tmp_path):
    data = _zip_bytes()
    url = G.URL_SHARE.format(share=G.SHARE, continent="europe", tile="e010_n45_e015_n40")
    srv = Server(data, {url})
    zf, u, size = G.open_remote_zip("e010_n45_e015_n40", "europe", session=srv)
    assert u == url and size == len(data)
    infos = G.select_members(zf, (12.45, 41.85, 12.55, 41.95))
    assert [i.filename for i in infos] == ["Height/12.4_42.0_12.6_41.8_sr_ss.tif"]
    p = G.extract_members(zf, infos, tmp_path)
    assert p[0].name == "12.4_42.0_12.6_41.8_sr_ss.tif" and p[0].read_bytes() == (p[0].name * 500).encode()
    assert len(G.select_members(zf, (12.5, 41.85, 12.7, 41.95))) == 2


def test_secondo_indirizzo_e_errori_con_i_tentativi():
    data = _zip_bytes()
    dav = G.URL_WEBDAV.format(share=G.SHARE, continent="europe", tile="t")
    srv = Server(data, {dav})
    zf, u, _ = G.open_remote_zip("t", "europe", session=srv)
    assert u == dav and any(r[2] == (G.SHARE, "") for r in srv.richieste)
    with pytest.raises(RuntimeError, match="Nessun indirizzo TUM"):
        G.open_remote_zip("t", "europe", session=Server(data, set()))
    with pytest.raises(RuntimeError, match="intervalli"):
        G.open_remote_zip("t", "europe", session=Server(data, {dav}, a_intervalli=False))


def test_fetch_height_tetto_di_volume_e_senza_riquadri(tmp_path, monkeypatch):
    data = _zip_bytes()
    url = G.URL_SHARE.format(share=G.SHARE, continent="europe", tile="e010_n45_e015_n40")
    srv = Server(data, {url})
    with pytest.raises(ValueError, match="max_gb"):
        G.fetch_height(_zones(), dest_dir=tmp_path, session=srv, max_gb=0.000001)
    vuoto = io.BytesIO()
    with zipfile.ZipFile(vuoto, "w") as z:
        z.writestr("20.0_42.0_20.2_41.8_sr_ss.tif", b"x")
    with pytest.raises(RuntimeError, match="interseca"):
        G.fetch_height(_zones(), dest_dir=tmp_path, session=Server(vuoto.getvalue(), {url}))


def test_fetch_height_usa_cache_e_unisce_i_riquadri(tmp_path, monkeypatch):
    data = _zip_bytes()
    url = G.URL_SHARE.format(share=G.SHARE, continent="europe", tile="e010_n45_e015_n40")
    srv = Server(data, {url})
    chiamate = []

    def finto_clip(paths, bbox, out_path):
        chiamate.append([p.name for p in paths])
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(b"tif")
        return out_path
    monkeypatch.setattr(G, "clip_mosaic", finto_clip)
    path, info = G.fetch_height(_zones(), dest_dir=tmp_path, session=srv)
    assert chiamate == [["12.4_42.0_12.6_41.8_sr_ss.tif"]] and info["cache"] is False and info["riquadri"] == ["e010_n45_e015_n40"] and info["n_membri"] == 1
    assert "CC BY-NC" in info["licenza"] and "GlobalBuildingAtlas" in info["fonte"]
    assert not list((tmp_path / "gba_height").glob("tmp_*"))
    n_richieste = len(srv.richieste)
    path2, info2 = G.fetch_height(_zones(), dest_dir=tmp_path, session=srv)
    assert path2 == path and info2["cache"] is True and len(srv.richieste) == n_richieste


def test_unione_e_ritaglio_con_rasterio(tmp_path):
    rasterio = pytest.importorskip("rasterio")
    import numpy as np
    from rasterio.transform import from_origin
    paths = []
    for k, lon0 in enumerate((12.4, 12.6)):
        p = tmp_path / f"{lon0}_42.0_{round(lon0 + 0.2, 1)}_41.8_sr_ss.tif"
        arr = np.full((200, 200), 10.0 * (k + 1), dtype="float32")
        with rasterio.open(p, "w", driver="GTiff", height=200, width=200, count=1, dtype="float32", crs="EPSG:4326",
                           transform=from_origin(lon0, 42.0, 0.001, 0.001)) as d:
            d.write(arr, 1)
        paths.append(p)
    out = G.clip_mosaic(paths, (12.55, 41.9, 12.65, 41.95), tmp_path / "clip.tif")
    with rasterio.open(out) as r:
        v = r.read(1)
    assert set(np.unique(v)) == {10.0, 20.0} and r.crs.to_epsg() == 4326
