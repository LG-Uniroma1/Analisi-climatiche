# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""AC-10: test differenziali degli indici di edh_indici_nuovi contro xclim (implementazione indipendente), versione fissata.

Eseguito SOLO se xclim e installato nella versione XCLIM_VERSIONE_PROVATA (pip install xclim==1.0.1); altrimenti saltato con il motivo, e il salto NON conta come verifica.
Si usa il calendario noleap (365 giorni) per i confronti esatti: xclim indicizza i percentili per giorno dell'anno (dayofyear) e negli anni bisestili il giorno dell'anno
si sposta dopo il 28 febbraio, mentre edh_indici_nuovi usa il giorno di calendario (mese e giorno) con il 29 febbraio a parte: due politiche diverse, entrambe dichiarate.
Con noleap le due coincidono e le soglie sono uguali a precisione di macchina. Nessun dato reale: serie sintetiche con seme fissato.
"""
import warnings

import numpy as np
import pytest
import xarray as xr

xclim = pytest.importorskip("xclim", reason="xclim non installato: differenziale non eseguito (pip install xclim==1.0.1)")
XCLIM_VERSIONE_PROVATA = "1.0.1"
if xclim.__version__ != XCLIM_VERSIONE_PROVATA:
    pytest.skip(f"xclim {xclim.__version__} installato, provata solo {XCLIM_VERSIONE_PROVATA}: pip install xclim=={XCLIM_VERSIONE_PROVATA}", allow_module_level=True)

import xclim.compute as C                                   # noqa: E402
from xclim.core.calendar import percentile_doy              # noqa: E402

import edh_indici_nuovi as N                                # noqa: E402

BASE = (1981, 2010)
BS = slice("1981-01-01", "2010-12-31")


@pytest.fixture(scope="module")
def serie():
    warnings.simplefilter("ignore")
    rng = np.random.default_rng(7)
    t = xr.date_range("1981-01-01", "2020-12-31", freq="D", calendar="noleap", use_cftime=True)
    doy, yr = np.asarray(t.dayofyear), np.asarray(t.year)
    base = 14 + 11 * np.sin(2 * np.pi * (doy - 110) / 365)
    tn = base - 4 + rng.normal(0, 3, len(t))
    tx = base + 5 + rng.normal(0, 3, len(t)) + 0.02 * (yr - 1981)
    rr = np.where(rng.random(len(t)) < 0.3, rng.gamma(0.8, 6, len(t)), 0.0)
    mk = lambda v, n, u: xr.DataArray(v, coords={"time": t}, dims="time", name=n, attrs={"units": u})
    return dict(TX=mk(tx, "tx", "degC"), TN=mk(tn, "tn", "degC"), TG=mk((tx + tn) / 2, "tg", "degC"), RR=mk(rr, "rr", "mm/day"))


def _per(x, q):
    return percentile_doy(x.sel(time=BS), window=5, per=q).sel(percentiles=q)


@pytest.mark.parametrize("var,q", [("TX", 90), ("TX", 10), ("TN", 90), ("TN", 10)])
def test_soglie_percentile_uguali_a_percentile_doy(serie, var, q):
    ours = N.soglie_percentile(serie[var], BASE, q / 100).values
    ref = _per(serie[var], q).values
    assert np.isnan(ours[59])                        # 29 febbraio: assente nel calendario noleap
    np.testing.assert_allclose(np.delete(ours, 59), ref, rtol=0, atol=1e-9)


def test_percentili_tx_tn_conteggi_e_sequenze(serie):
    TX, TN = serie["TX"], serie["TN"]
    for nome, f, x, q, xf in (("TX90p", N.tx90p, TX, 90, C.tx90p), ("TX10p", N.tx10p, TX, 10, C.tx10p), ("TN90p", N.tn90p, TN, 90, C.tn90p), ("TN10p", N.tn10p, TN, 10, C.tn10p)):
        giorni = xf(x, _per(x, q), freq="YS").values
        np.testing.assert_allclose(f(x, BASE).values * 365 / 100, giorni, atol=1e-9, err_msg=nome)      # i nostri indici sono in % dei giorni
    np.testing.assert_array_equal(N.wsdi(TX, BASE).values, C.warm_spell_duration_index(TX, _per(TX, 90), window=6, freq="YS").values)
    np.testing.assert_array_equal(N.csdi(TN, BASE).values, C.cold_spell_duration_index(TN, _per(TN, 10), window=6, freq="YS").values)


def test_indici_senza_percentili(serie):
    TX, TN, RR, TG = serie["TX"], serie["TN"], serie["RR"], serie["TG"]
    np.testing.assert_allclose(N.txn(TX).values, C.tx_min(TX, freq="YS").values)
    np.testing.assert_allclose(N.id_giorni(TX).values, C.ice_days(TX, freq="YS").values)
    np.testing.assert_allclose(N.dtr(TX, TN).values, C.daily_temperature_range(TN, TX, freq="YS").values, atol=1e-9)
    np.testing.assert_allclose(N.r10mm(RR).values, C.wetdays(RR, thresh="10 mm/day", freq="YS").values)
    np.testing.assert_allclose(N.sdii(RR).values, C.daily_pr_intensity(RR, thresh="1 mm/day", freq="YS").values, atol=1e-9)
    np.testing.assert_allclose(N.cwd(RR).values, C.maximum_consecutive_wet_days(RR, thresh="1 mm/day", freq="YS").values)
    np.testing.assert_allclose(N.gsl(TG).values, C.growing_season_length(TG, thresh="5 degC", window=6, mid_date="07-01", freq="YS").values)


def test_r95ptot_e_huglin(serie):
    RR, TX, TG = serie["RR"], serie["TX"], serie["TG"]
    umidi = RR.sel(time=BS).where(RR.sel(time=BS) >= 1).values
    p95 = np.quantile(umidi[np.isfinite(umidi)], 0.95, method="median_unbiased")
    frac = C.fraction_over_precip_thresh(RR, xr.DataArray(p95, attrs={"units": "mm/day"}), thresh="1 mm/day", freq="YS").values
    totale_umido = RR.where(RR >= 1).groupby("time.year").sum().values
    np.testing.assert_allclose(N.r95ptot(RR, BASE).values, frac * totale_umido, rtol=1e-9)
    lat = xr.DataArray(45.0, attrs={"units": "degrees_north"})
    np.testing.assert_allclose(N.huglin(TX, serie["TN"], 45.0).values, C.huglin_index(TG, TX, lat=lat, freq="YS").values, rtol=1e-9)


def test_et0_hargreaves_vicino_a_xclim_ma_non_identico(serie):
    lat = xr.DataArray(45.0, attrs={"units": "degrees_north"})
    ref = C.potential_evapotranspiration(tasmin=serie["TN"], tasmax=serie["TX"], lat=lat, method="HG85") * 86400.0     # kg m-2 s-1 -> mm/giorno
    a = N.et0_hargreaves(serie["TX"], serie["TN"], 45.0).groupby("time.year").sum().values
    b = ref.groupby("time.year").sum().values
    scarto = np.abs(a / b - 1)
    assert scarto.max() < 0.01 and scarto.min() > 0     # circa 0,6% sistematico (costanti diverse): dichiarato, non nascosto


def test_calendario_standard_soglie_vicine_ma_con_politica_del_29_febbraio_diversa():
    rng = np.random.default_rng(3)
    t = xr.date_range("1981-01-01", "2020-12-31", freq="D")
    doy = np.asarray(t.dayofyear)
    tx = 20 + 10 * np.sin(2 * np.pi * (doy - 110) / 365.25) + rng.normal(0, 3, len(t))
    TX = xr.DataArray(tx, coords={"time": t}, dims="time", name="tx", attrs={"units": "degC"})
    ours = N.soglie_percentile(TX, BASE, 0.9).values
    ref = percentile_doy(TX.sel(time=BS), window=5, per=90).sel(percentiles=90).values
    assert ours.shape == (366,) and ref.shape == (366,)
    assert np.abs(ours - ref).max() < 1.5            # solo una scala dell'accordo; non e un criterio di accettazione
    assert np.abs(ours - ref).max() > 1e-6           # le due politiche NON coincidono con il calendario standard


# indici bioclimatici e mensili (sviluppo_indici): bootstrap di Zhang et al. 2005 contro xclim (tx90p/tn10p..., bootstrap=True)
@pytest.mark.parametrize("nome,var,q,xf", [("TX90p", "TX", 90, "tx90p"), ("TX10p", "TX", 10, "tx10p"), ("TN90p", "TN", 90, "tn90p"), ("TN10p", "TN", 10, "tn10p")])
def test_bootstrap_zhang_uguale_a_xclim(serie, nome, var, q, xf):
    """Base corta di 5 anni (1981-1985), serie 1981-1990: negli anni della base il bootstrap cambia il risultato, fuori no."""
    import edh_indici_clima as CL
    x = serie[var].sel(time=slice("1981-01-01", "1990-12-31"))
    per = percentile_doy(x.sel(time=slice("1981-01-01", "1985-12-31")), window=5, per=q).sel(percentiles=q)
    ref = getattr(C, xf)(x, per, freq="YS", bootstrap=True).values
    ours = CL.indice_percentile(nome, x, (1981, 1985), bootstrap=True).values * 365 / 100
    np.testing.assert_allclose(ours, ref, atol=1e-9, err_msg=nome)
    senza = getattr(C, xf)(x, per, freq="YS").values
    assert not np.allclose(ref[:5], senza[:5]) and np.allclose(ref[5:], senza[5:])
