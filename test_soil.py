# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
import io
import numpy as np
import geopandas as gpd
import pytest
from PIL import Image
from shapely.geometry import box

import edh_soil as SO

PERM, VIA, REV, ROT = (245, 122, 122, 255), (255, 190, 232, 255), (255, 211, 127, 255), (211, 227, 242, 255)


class R:
    def __init__(self, status=200, content=b""):
        self.status_code, self.content = status, content


def png(arr):
    b = io.BytesIO()
    Image.fromarray(arr.astype("uint8"), "RGBA").save(b, format="PNG")
    return b.getvalue()


class S:
    def __init__(self, fn):
        self.fn, self.calls = fn, []

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append((url, params))
        return self.fn(url, params)


def _zones():
    return gpd.GeoDataFrame({"zone_id": ["Z1"]}, geometry=[box(0, 0, 100, 100)], crs=SO.SERVICE_CRS)


def _img(w, h):
    a = np.zeros((h, w, 4), dtype="uint8")
    a[: h // 2, : w // 2] = PERM
    a[: h // 2, w // 2:] = VIA
    a[h // 2:, : w // 2] = REV
    a[h // 2, :: 2] = ROT
    return a


def test_classify_rgba():
    a = np.zeros((1, 5, 4), dtype="uint8")
    a[0, 0], a[0, 1], a[0, 2], a[0, 3], a[0, 4] = PERM, VIA, REV, ROT, (1, 2, 3, 255)
    assert classify_list(a) == [1, 2, 3, 5, 255]
    assert SO.classify_rgba(np.zeros((1, 1, 4), dtype="uint8"))[0, 0] == 0


def classify_list(a):
    return SO.classify_rgba(a)[0].tolist()


def test_fetch_codes_e_zonal_quote(tmp_path):
    zones = _zones()
    s = S(lambda u, p: R(content=png(_img(*[int(v) for v in p["size"].split(",")]))))
    soil = SO.fetch_soil_codes(zones, res=10, margin_km=0, session=s, cache_dir=tmp_path)
    assert soil["codes"].shape == (10, 10)
    p = s.calls[0][1]
    assert p["bboxSR"] == SO.SERVICE_CRS and p["layers"] == "show:1" and p["format"] == "png32"
    t = SO.zonal_soil(zones, soil)
    r = t.iloc[0]
    assert r["pixel"] == 100
    assert r["consumo_permanente_pct"] == pytest.approx(50.0) and r["consumo_viabilita_pct"] == pytest.approx(25.0)
    assert r["consumo_reversibile_pct"] == pytest.approx(22.0) and r["consumo_totale_pct"] == pytest.approx(72.0)
    SO.fetch_soil_codes(zones, res=10, margin_km=0, session=s, cache_dir=tmp_path)
    assert len(s.calls) == 1


def test_tiling_compone_riquadri():
    zones = _zones()
    s = S(lambda u, p: R(content=png(np.tile(np.array(PERM, dtype="uint8"), (int(p["size"].split(",")[1]), int(p["size"].split(",")[0]), 1)))))
    soil = SO.fetch_soil_codes(zones, res=10, margin_km=0, session=s, max_tile_px=4)
    assert len(s.calls) == 9 and (soil["codes"] == 1).all()


def test_errori_servizio_e_area_troppo_grande():
    with pytest.raises(RuntimeError, match="503"):
        SO.fetch_soil_codes(_zones(), session=S(lambda u, p: R(status=503)), retries=1, pause=0)
    with pytest.raises(RuntimeError, match="non immagine"):
        SO.fetch_soil_codes(_zones(), session=S(lambda u, p: R(content=b'{"error":1}')), retries=1, pause=0)
    with pytest.raises(ValueError, match="milioni di pixel"):
        SO.fetch_soil_codes(_zones(), max_total_px=10)


def test_colori_sconosciuti_avviso():
    zones = _zones()
    s = S(lambda u, p: R(content=png(np.tile(np.array((1, 2, 3, 255), dtype="uint8"), (10, 10, 1)))))
    with pytest.warns(UserWarning, match="legenda"):
        SO.fetch_soil_codes(zones, res=10, margin_km=0, session=s)


def test_fetch_soil_non_solleva():
    out = SO.fetch_soil(_zones(), session=S(lambda u, p: R(status=502)), retries=1, pause=0)
    assert out["table"] is None and out["status"]["stato"] == "errore"


def test_attach_to_table_non_sovrascrive():
    import pandas as pd
    soil = pd.DataFrame({"zone_id": ["Z1"], "consumo_permanente_pct": [40.0], "consumo_viabilita_pct": [10.0],
                         "consumo_reversibile_pct": [5.0], "consumo_totale_pct": [45.0]})
    out = SO.attach_to_table(pd.DataFrame({"zone_id": ["Z1"]}), soil)
    assert out["impermeabilizzazione_pct"].iloc[0] == 40.0 and "proxy" in out.attrs["impermeabilizzazione_fonte"]
    keep = SO.attach_to_table(pd.DataFrame({"zone_id": ["Z1"], "impermeabilizzazione_pct": [77.0]}), soil)
    assert keep["impermeabilizzazione_pct"].iloc[0] == 77.0
