# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Albedo del suolo nella WBGT di Liljegren (WBGT_ALBEDO_SUOLO, parametro alb_suolo): valore fisso 0,45 senza albedo di zona, albedo di zona con l'interruttore acceso,
risultati identici a prima con l'interruttore spento, coerenza con la radiazione riflessa di Tmr e UTCI (refl = albedo x GHI).

Costanti di Liljegren et al. (2008): albedo del suolo 0,45, del globo 0,05, dello stoppino 0,4 (https://doi.org/10.1080/15459620802310770).
Solo dati sintetici: nessuna rete, nessun dato EDH reale.
"""
import numpy as np
import pandas as pd
import pytest
import xarray as xr

import edh_albedo as AL
import edh_config as CFG
import edh_radiation as R
import edh_wbgt_liljegren as WL


@pytest.fixture(autouse=True)
def _stato():
    m, a = WL.metodo_corrente(), WL.albedo_suolo_attiva()
    yield
    WL.imposta_metodo(m)
    WL.imposta_albedo_suolo(a)


CASO = dict(t_c=32.0, rh_pct=40.0, v10=2.0, pressione_hpa=1013.25, sw=800.0, dirh=560.0, cosz=0.8)


def test_costanti_di_liljegren_distinte():
    assert WL.ALB_SUOLO == 0.45 and WL.ALB_GLOBO == 0.05 and WL.ALB_STOPPINO == 0.4 and WL.EMIS_SUOLO == 0.999


def test_predefinito_acceso_e_validazione_dell_interruttore():
    assert CFG.predefiniti()["WBGT_ALBEDO_SUOLO"] is True and WL.albedo_suolo_attiva() is True
    for v in (1, "True", None):
        with pytest.raises(ValueError):
            WL.imposta_albedo_suolo(v)
    WL.imposta_albedo_suolo(False)
    assert WL.albedo_suolo_attiva() is False


def test_alb_suolo_predefinito_identico_a_prima_none_nan_e_045():
    base = WL.wbgt_np(**CASO)
    assert WL.wbgt_np(**CASO, alb_suolo=None) == base and WL.wbgt_np(**CASO, alb_suolo=0.45) == base and WL.wbgt_np(**CASO, alb_suolo=np.nan) == base
    ta = np.array([305.0, 300.0]); args = (ta, 0.4, 1013.0, 1.5, 700.0, 0.6, 0.7)
    np.testing.assert_array_equal(WL.temperatura_globo(*args), WL.temperatura_globo(*args, alb_suolo=0.45))
    np.testing.assert_array_equal(WL.bulbo_umido_naturale(*args), WL.bulbo_umido_naturale(*args, alb_suolo=0.45))


def test_albedo_minore_riduce_la_wbgt_al_sole_come_calcolato_in_precedenza():
    # caso di riferimento (pressione 1013,25 hPa): T 32, UR 40, v10 2, GHI 800, diretta 560, cos z 0,8; con 0,45 il valore e quello di prima del 14/12/2026
    w45, w20, w123 = (float(WL.wbgt_np(**CASO, alb_suolo=a)) for a in (0.45, 0.20, 0.123))
    assert w45 == pytest.approx(29.68, abs=0.01) and w20 == pytest.approx(28.53, abs=0.01) and w123 == pytest.approx(28.17, abs=0.01)
    assert w123 < w20 < w45
    assert float(WL.wbgt_np(**CASO, alb_suolo=0.0)) < w123


def test_senza_sole_l_albedo_non_conta_e_albedo_globo_e_stoppino_restano_distinti():
    senza = dict(CASO, sw=0.0, dirh=0.0, cosz=0.0)
    assert WL.wbgt_np(**senza, con_sole=False, alb_suolo=0.1) == WL.wbgt_np(**senza, con_sole=False)
    # la radiazione riflessa e proporzionale a alb_suolo x GHI: con GHI nullo l'albedo non cambia nulla anche con il sole acceso
    zero = dict(CASO, sw=0.0, dirh=0.0)
    assert WL.wbgt_np(**zero, alb_suolo=0.9) == pytest.approx(WL.wbgt_np(**zero, alb_suolo=0.0), abs=1e-9)


def test_termine_riflesso_coerente_con_tmr_refl_uguale_albedo_per_ghi():
    # globo: il termine solare e (1 - ALB_GLOBO) * GHI/(2 sigma eps) * (fascio + 1 + alb): la parte riflessa e alb x GHI, la stessa di refl in Tmr/UTCI
    ta, args = np.array([305.0]), (0.4, 1013.0, 1.5, 700.0, 0.6, 0.7)
    t0, t1, t2 = (float(WL.temperatura_globo(ta, *args, alb_suolo=a)[0]) for a in (0.0, 0.2, 0.4))
    assert t2 - t1 == pytest.approx(t1 - t0, rel=0.05) and t1 > t0       # crescita quasi lineare nel termine riflesso
    # campo radiativo: refl = albedo x GHI come in applica_albedo (Tmr, UTCI) e alb_zona usata dalla WBGT sono lo stesso numero
    f = _campi(coppie=2)
    out = AL.applica_albedo(f, _coppie(2), {"A": 0.3})
    np.testing.assert_allclose((out["refl"] / f["ghi"]).isel(time=0).values[0], 0.3)
    assert np.isfinite(out["alb_zona"].values[0]) and out["alb_zona"].values[0] == 0.3 and np.isnan(out["alb_zona"].values[1])


def _coppie(n):
    import pandas as pd
    return pd.DataFrame({"zone_id": ["A", "B"][:n], "cella": [0, 1][:n]})


def _campi(coppie=2):
    t = pd.date_range("2020-07-01 06:00", periods=12, freq="h")
    g = np.clip(np.sin((np.arange(12) - 0.5) / 12 * np.pi), 0, None) * 900 + 20
    ghi = xr.DataArray(np.tile(g[:, None], (1, coppie)), dims=("time", "coppia"), coords={"time": t, "coppia": np.arange(coppie)})
    return xr.Dataset({"ghi": ghi, "refl": ghi * 0.2})


def test_wbgt_xr_con_albedo_per_coppia_e_nan_uguale_a_045():
    n = 3
    x = lambda v: xr.DataArray(np.full((n,), v), dims="coppia")
    base = WL.wbgt_xr(x(32.0), x(40.0), x(2.0), ghi=x(800.0), dirh=x(560.0), cosz=x(0.8))
    alb = xr.DataArray([0.45, np.nan, 0.2], dims="coppia")
    con = WL.wbgt_xr(x(32.0), x(40.0), x(2.0), ghi=x(800.0), dirh=x(560.0), cosz=x(0.8), alb_suolo=alb)
    np.testing.assert_allclose(con.values[:2], base.values[:2], rtol=1e-6)
    assert con.values[2] < base.values[2] - 0.5
    ombra = WL.wbgt_xr(x(32.0), x(40.0), x(2.0), alb_suolo=None)
    assert np.isfinite(ombra.values).all()


def _wbgt_sun(f, attivo):
    WL.imposta_albedo_suolo(attivo)
    n = f.sizes["coppia"]
    d = xr.Dataset({k: xr.DataArray(np.full((f.sizes["time"], n), v), dims=("time", "coppia"), coords=f["ghi"].coords) for k, v in (("t2m_c", 32.0), ("rh", 40.0), ("wind10", 2.0))})
    geo = {"dirh": f["ghi"] * 0.7, "cosz": xr.zeros_like(f["ghi"]) + 0.8}
    return R.wbgt_sun(d, f, geo)


def test_interruttore_spento_risultati_identici_a_prima_e_acceso_cambia_solo_le_zone_con_albedo():
    f = _campi()
    f2 = AL.applica_albedo(f, _coppie(2), {"A": 0.15})
    prima = _wbgt_sun(f, True)                       # senza alb_zona: 0,45 come prima del 14/12/2026
    spento = _wbgt_sun(f2, False)
    np.testing.assert_array_equal(spento.values, prima.values)   # interruttore spento: bit per bit uguale ai risultati precedenti
    acceso = _wbgt_sun(f2, True)
    sole = f["ghi"].values[:, 0] > 200
    assert (acceso.values[sole, 0] < prima.values[sole, 0] - 0.1).all()          # zona A con albedo 0,15: WBGT al sole piu bassa
    np.testing.assert_array_equal(acceso.values[:, 1], prima.values[:, 1])       # zona B senza albedo di zona: resta 0,45


def test_effetto_zone_d_wbgt_non_nullo_acceso_e_nullo_spento():
    import test_albedo as TA
    r, rad = TA._raw(2010), TA._rad(2010)
    import edh_quota_serie as QS
    import edh_risk_sun as S
    import geopandas as gpd
    from shapely.geometry import box
    zone = gpd.GeoDataFrame({"zone_id": ["A", "B"], "quota_media_m": [600.0, 20.0]}, geometry=[box(12.41, 41.80, 12.47, 41.84), box(12.46, 41.82, 12.52, 41.86)], crs=4326)
    c = QS.quote_coppie(QS.coppie_zona_cella(zone, TA.LAT, TA.LON), pd.Series({"A": 600.0, "B": 20.0}),
                        xr.DataArray(np.full((2, 3), 150.0), dims=("latitude", "longitude"), coords={"latitude": TA.LAT, "longitude": TA.LON}))
    WL.imposta_albedo_suolo(True)
    acceso, _ = S.effetto_albedo(r, rad, c, {"A": 0.40, "B": 0.10})
    assert (acceso["d_wbgt"] < 0).all() and acceso.attrs["wbgt_albedo_suolo"] is True
    WL.imposta_albedo_suolo(False)
    spento, _ = S.effetto_albedo(r, rad, c, {"A": 0.40, "B": 0.10})
    assert (spento["d_wbgt"] == 0).all() and spento.attrs["wbgt_albedo_suolo"] is False


def test_config_applica_imposta_l_interruttore_e_rifiuta_valori_non_booleani():
    ns = dict(CFG.predefiniti())
    ns["WBGT_ALBEDO_SUOLO"] = False
    CFG.applica(ns, "6")
    assert WL.albedo_suolo_attiva() is False
    ns["WBGT_ALBEDO_SUOLO"] = "si"
    with pytest.raises(Exception):
        CFG.applica(ns, "6")
