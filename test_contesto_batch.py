"""AC-08 (parte 3): contesto ai confini dei blocchi: seriale uguale a batch per Rx5day, EHF, percentili e sequenze; senza contesto i risultati sbagliano.
Dati sintetici. Nessuna rete."""
import warnings

import numpy as np
import pandas as pd
import pytest
import xarray as xr

import edh_contesto_batch as B
import edh_indici_nuovi as N

warnings.filterwarnings("ignore")
BASE = (2000, 2003)


@pytest.fixture(scope="module")
def dati():
    t = pd.date_range("2000-01-01", "2011-12-31")
    rng = np.random.default_rng(3)
    stagione = 5 * np.sin(2 * np.pi * (t.day_of_year - 100) / 365.25)
    tx = xr.DataArray(22 + stagione + rng.normal(0, 3, len(t)), dims="time", coords={"time": t})
    rr = xr.DataArray(np.where(rng.random(len(t)) < 0.3, rng.gamma(1.5, 6.0, len(t)), 0.0), dims="time", coords={"time": t})
    # eventi a cavallo d'anno: pioggia 28-31 dic 2005 + 1-2 gen 2006; caldo 28 dic 2006 - 6 gen 2007
    rr = rr.copy(data=np.where((t >= "2005-12-28") & (t <= "2006-01-02"), 40.0, rr.values))
    tx = tx.copy(data=np.where((t >= "2006-12-28") & (t <= "2007-01-06"), 45.0, tx.values))
    return tx, rr


def assert_uguali(a, b, anni_esclusi=()):
    a = a.sel(year=[y for y in a["year"].values if y not in anni_esclusi])
    b = b.sel(year=a["year"].values)
    xr.testing.assert_allclose(a, b)


def test_rx5day_continuo_a_mano_a_cavallo_d_anno(dati):
    _, rr = dati
    r = B.rx5day_continuo(rr)
    # 28 dic .. 2 gen = 6 giorni di 40 mm: la finestra migliore (5 giorni) vale 200 mm ed e attribuita all'anno dell'ultimo giorno (2005 o 2006)
    assert float(r.sel(year=2005)) >= 160.0 - 1e-9 and float(r.sel(year=2006)) == pytest.approx(200.0)
    assert bool(np.isnan(rr.rolling(time=5).sum().isel(time=slice(0, 4))).all())


def test_rx5day_seriale_uguale_a_blocchi_con_contesto_e_diverso_senza(dati):
    _, rr = dati
    seriale = B.rx5day_continuo(rr)
    blocchi = B.calcola_a_blocchi(B.rx5day_continuo, rr, 3, *B.MARGINI_GIORNI["rx5day"])
    assert_uguali(seriale, blocchi)
    senza = B.calcola_a_blocchi(B.rx5day_continuo, rr, 1, 0, 0)
    assert float(senza.sel(year=2006)) < float(seriale.sel(year=2006))        # senza contesto la finestra a cavallo si perde


def _ehf_annuale(tx, rif):
    d = N.dmt(tx, tx - 10.0, "stesso_giorno")
    rd = N.dmt(rif, rif - 10.0, "stesso_giorno")
    e = N.ehf(d, BASE, rd)["ehf"]
    return N.ehf_annuale(e, 1.0)


def test_ehf_seriale_uguale_a_blocchi_con_contesto(dati):
    tx, _ = dati
    seriale = _ehf_annuale(tx, tx)
    blocchi = B.calcola_a_blocchi(lambda x: _ehf_annuale(x, tx), tx, 2, *B.MARGINI_GIORNI["ehf"])
    for v in seriale.data_vars:
        assert_uguali(seriale[v], blocchi[v])
    senza = B.calcola_a_blocchi(lambda x: _ehf_annuale(x, tx), tx, 1, 0, 0)
    assert not np.allclose(seriale["EHF_giorni"].sel(year=2007).values, senza["EHF_giorni"].sel(year=2007).values) or \
        not np.allclose(seriale["EHF_max"].sel(year=2007).values, senza["EHF_max"].sel(year=2007).values, equal_nan=True)


def test_percentili_seriale_uguale_a_blocchi(dati):
    tx, _ = dati
    seriale = N.tx90p(tx, BASE)
    blocchi = B.calcola_a_blocchi(lambda x: N.tx90p(x, BASE, rif=tx), tx, 3, *B.MARGINI_GIORNI["percentili"])
    assert_uguali(seriale, blocchi)


def test_sequenze_continue_a_blocchi_con_margine_sufficiente(dati):
    tx, _ = dati
    f = lambda x: N.wsdi(x, BASE, rif=tx, attribuzione="inizio")
    seriale = f(tx)
    assert float(seriale.sel(year=2006)) >= 10.0                                  # l'evento 28 dic - 6 gen (10 giorni) e attribuito al 2006
    blocchi = B.calcola_a_blocchi(f, tx, 1, 5, 30)
    assert_uguali(seriale, blocchi)
    corto = B.calcola_a_blocchi(f, tx, 1, 5, 3)                                   # margine dopo troppo corto: l'evento viene troncato
    assert float(corto.sel(year=2006)) < float(seriale.sel(year=2006))


def test_attribuzione_giorni_somma_agli_stessi_giorni_totali(dati):
    tx, _ = dati
    a = N.wsdi(tx, BASE, attribuzione="inizio")
    b = N.wsdi(tx, BASE, attribuzione="giorni")
    assert float(a.sum()) == float(b.sum())                                        # stessi giorni, attribuiti ad anni diversi
    assert float(b.sel(year=2006)) >= 4.0 and float(b.sel(year=2007)) >= 6.0      # 28-31 dicembre 2006 e 1-6 gennaio 2007, piu eventuali altri giorni caldi


def test_fetta_con_contesto_e_errori(dati):
    tx, _ = dati
    f = B.fetta_con_contesto(tx, [2004, 2005], 30, 2)
    assert str(f["time"].values[0])[:10] == "2003-12-02" and str(f["time"].values[-1])[:10] == "2006-01-02"
    tutta = B.fetta_con_contesto(tx, [2000], 100, 0)
    assert str(tutta["time"].values[0])[:10] == "2000-01-01"                        # nessun contesto prima dell'inizio della serie
    with pytest.raises(ValueError):
        B.fetta_con_contesto(tx, [1990], 1, 1)
    assert B.blocchi_di_anni([2000, 2001, 2002, 2003, 2004], 2) == [[2000, 2001], [2002, 2003], [2004]]
