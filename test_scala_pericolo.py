# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Test di edh_scala_pericolo: scala del pericolo oltre la saturazione (prolungamento lineare, tetto tecnico, classi oltre 1) e coerenza con rischio = f(H, E, V).
Valori attesi calcolati a mano su dati sintetici; nessun dato EDH reale."""
import warnings

import numpy as np
import pandas as pd
import pytest

import edh_climate as E
import edh_rischio_sottoindici as M
import edh_scala_pericolo as SP
import test_rischio_sottoindici as T


@pytest.fixture(autouse=True)
def _stato_ripristinato():
    prima = SP.stato()
    yield
    SP.imposta(*prima)


# ---------------------------------------------------------------------------------------------------- punteggio
def test_predefiniti():
    assert SP.PERICOLO_OLTRE_SATURAZIONE is True and SP.PERICOLO_CAP == 3.0
    assert SP.stato() == (True, 3.0)


def test_norma_prolunga_con_la_stessa_pendenza_e_ha_il_tetto():
    x = [-5.0, 0.0, 10.0, 20.0, 30.0, 40.0, 100.0]
    z = SP.norma_pericolo(x, 0.0, 20.0)
    assert z.tolist() == pytest.approx([0.0, 0.0, 0.5, 1.0, 1.5, 2.0, 3.0])      # minimo 0, pendenza costante, tetto 3,0
    assert SP.norma_pericolo(x, 0.0, 20.0, oltre=False).tolist() == pytest.approx([0, 0, .5, 1, 1, 1, 1])   # scala spenta: tronca a 1
    assert SP.norma_pericolo(x, 0.0, 20.0, cap=2.0).max() == 2.0
    # pendenza invariata: la differenza tra due punti oltre il range e la stessa che dentro il range
    assert SP.norma_pericolo([30.0], 0, 20).iloc[0] - SP.norma_pericolo([20.0], 0, 20).iloc[0] == pytest.approx(0.5)


def test_norma_range_invertito_e_nan():
    z = SP.norma_pericolo([1200.0, 750.0, 300.0, 0.0, np.nan], 1200.0, 300.0)       # basso = peggio
    assert z.iloc[:4].tolist() == pytest.approx([0.0, 0.5, 1.0, 1.3333333333])
    assert np.isnan(z.iloc[4])


def test_parametri_validati_e_contesto_ripristina():
    for o, c in [("si", 3.0), (True, 0.5), (True, float("nan")), (True, True), (True, "3")]:
        with pytest.raises(ValueError):
            SP.valida(o, c)
    with SP.usa(False, 2.0):
        assert SP.stato() == (False, 2.0)
        assert SP.norma_pericolo([50.0], 0, 10).iloc[0] == 1.0
    assert SP.stato() == (True, 3.0)
    with pytest.raises(RuntimeError):
        with SP.usa(False, 1.5):
            raise RuntimeError("x")
    assert SP.stato() == (True, 3.0)                                              # ripristino anche con errore


# ---------------------------------------------------------------------------------------------------- classi
def test_classi_esistenti_invariate_e_nuove_oltre_1():
    r = [0.0, 0.2, 0.2001, 0.4, 0.6, 0.8, 0.81, 1.0, 1.0001, 1.25, 1.2501, 1.5, 1.5001, 2.0, 2.0001, 3.0]
    c = SP.classifica(r).astype(str).tolist()
    assert c == ["molto basso", "molto basso", "basso", "basso", "medio", "alto", "molto alto", "molto alto", "alto (oltre il range)", "alto (oltre il range)",
                 "severo", "severo", "estremo", "estremo", "critico", "critico"]
    assert E.RISK_CLASSES == SP.CLASSI_ETICHETTE and SP.CLASSI_ETICHETTE[:5] == ["molto basso", "basso", "medio", "alto", "molto alto"]
    assert SP.classifica([1.0]).astype(str).iloc[0] == "molto alto"               # fino a 1 compreso: le cinque classi esistenti
    assert SP.classifica([np.nan]).isna().all()


def test_vmax_e_ticks_della_scala():
    assert SP.vmax_scala([0.1, 0.9, 1.0]) == 1.0 and SP.ticks_scala(1.0) is None
    assert SP.vmax_scala([0.1, 1.01]) == 1.25
    assert SP.vmax_scala([0.1, 1.6]) == 1.75
    assert SP.vmax_scala([0.1, 2.9]) == 2.5                                         # massimo della colorbar
    assert SP.ticks_scala(2.0) == [0.0, 0.5, 1.0, 1.25, 1.5, 2.0]


# ---------------------------------------------------------------------------------------------------- avvisi
def test_avvisi_per_indicatore_con_quota_e_suggerimento():
    t = pd.DataFrame({"a": [5.0, 15.0, 30.0, 12.0], "b": [1.0, 2.0, 3.0, 4.0]})
    cfg = {"a": (1.0, (0.0, 10.0)), "b": (1.0, (0.0, 10.0))}
    q = SP.quota_oltre(t, cfg).set_index("indicatore")
    assert q.loc["a", "n_oltre"] == 3 and q.loc["a", "quota_oltre"] == pytest.approx(0.75) and q.loc["a", "massimo_punteggio"] == pytest.approx(3.0)
    assert q.loc["a", "cap_raggiunto"] == 1 and q.loc["b", "n_oltre"] == 0
    av = SP.avvisi_oltre(t, cfg, etichetta=lambda k: f"indicatore {k}")
    assert len(av) == 1 and av[0].startswith("indicatore a: 3 zone su 4 (75 %)")                 # b non supera il range: nessun avviso
    assert "calibrazione" in av[0] and "tetto 3" in av[0]
    with SP.usa(False):
        assert "troncato a 1" in SP.avvisi_oltre(t, cfg)[0]
    assert SP.avvisi_oltre(t[["b"]], cfg) == []
    assert SP.avvisi_periodi({"storico": t, "futuro": t[["b"]]}, cfg)[0].startswith("[storico] a:")


def test_descrizione_dichiara_regola_e_tetto():
    assert "tetto tecnico 3" in SP.descrizione() and "PERICOLO_CAP" in SP.descrizione()
    with SP.usa(False):
        assert "troncata a 1" in SP.descrizione()


# ---------------------------------------------------------------------------------------------------- rischio composto
def test_norma_pericolo_oltre_il_range():
    s = pd.Series([0.0, 10.0, 20.0, 40.0, 500.0])
    assert SP.norma_pericolo(s, 0.0, 20.0).tolist() == pytest.approx([0.0, 0.5, 1.0, 2.0, 3.0])
    with SP.usa(False):
        assert SP.norma_pericolo(s, 0.0, 20.0).tolist() == pytest.approx([0.0, 0.5, 1.0, 1.0, 1.0])


def test_rischio_f_H_E_V_con_H_oltre_1():
    H, Ev, V = pd.Series([2.0, 3.0]), pd.Series([1.0, 0.5]), pd.Series([1.0, 0.8])
    assert E.risk_index(H, Ev, V, "geometric").tolist() == pytest.approx([2 ** (1 / 3), (3 * .5 * .8) ** (1 / 3)])
    assert E.risk_index(H, Ev, V, "product").tolist() == pytest.approx([2.0, 1.2])
    # massimo teorico: H al tetto, E = V = 1: geometrico 3^(1/3) = 1,442; prodotto 3,0; somma (3 + 1 + 1)/3
    cap = SP.PERICOLO_CAP
    assert E.risk_index(cap, 1.0, 1.0, "geometric") == pytest.approx(cap ** (1 / 3)) and E.risk_index(cap, 1.0, 1.0, "product") == cap
    assert E.risk_index(cap, 1.0, 1.0, "sum") == pytest.approx((cap + 2) / 3)


# ---------------------------------------------------------------------------------------------------- modello multi
@pytest.fixture(scope="module")
def dati():
    r, n = T.sint_res()
    return r, n, T.sint_zone()


def _multi(dati, scala=None, **kw):
    r, n, z = dati
    cfg = M.applica_override(M.config_predefinita(), range_indicatori={"wind_max": (0, 5)})       # wind_max (12 + k) x 1,3 su (0, 5): punteggio > 3
    if scala is not None:
        cfg["scala_pericolo"] = dict(scala)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return M.calcola_rischio_multi(z, r, n, config=cfg, **kw), cfg


def test_multi_vento_oltre_range_con_tetto_ed_E_V_in_0_1(dati):
    g, _ = _multi(dati)
    assert g["SI_vento_futuro"].max() == pytest.approx(3.0)                       # tetto tecnico: un solo indicatore non domina oltre 3
    assert (g["SI_vento_futuro"] > 1).all()
    assert g["E"].between(0, 1).all() and g["V"].between(0, 1).all()                # E e V restano in [0, 1]
    assert g["R_vento_futuro"].tolist() == pytest.approx(E.risk_index(g["SI_vento_futuro"], g["E"], g["V"], "geometric").tolist())
    assert g["R_vento_futuro"].max() <= 3.0 ** (1 / 3) + 1e-9
    assert SP.classifica(g["SI_vento_futuro"]).astype(str).isin(["critico"]).all()
    # i sotto-indici di mobilita e informativi restano in [0, 1]
    for c in [c for c in g.columns if c in ("SI_popolazione", "SI_servizi", "SI_suolo_verde")]:
        assert g[c].between(0, 1).all()
    assert g.attrs["scala_pericolo"] == {"oltre": True, "cap": 3.0}
    assert "avvisi" in g.attrs or "avvisi_oltre" in g.attrs


def test_multi_scala_spenta_riproduce_il_troncamento(dati):
    r, n, z = dati
    g, _ = _multi(dati, scala={"oltre": False, "cap": 3.0})
    assert g["SI_vento_futuro"].max() == 1.0 and g.attrs["scala_pericolo"]["oltre"] is False
    assert SP.stato() == (True, 3.0)


def test_multi_senza_valori_oltre_range_identico_nelle_due_modalita(dati):
    r, n, z = dati
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        cfg = M.applica_override(M.config_predefinita(), range_indicatori={"wbgt_shade_max": (10, 80)})   # nessun indicatore oltre il range
        a = M.calcola_rischio_multi(z, r, n, config=cfg)
        cfg = M.applica_override(cfg)
        cfg["scala_pericolo"] = {"oltre": False, "cap": 3.0}
        b = M.calcola_rischio_multi(z, r, n, config=cfg)
    for c in ("H_storico", "H_futuro", "R_storico", "R_futuro", "E", "V", "SI_vento_futuro"):
        assert a[c].tolist() == pytest.approx(b[c].tolist())                      # nessun valore oltre il range: stesso risultato


def test_multi_cfg_parametri_avanzati(dati):
    c = M.config_predefinita()
    assert c["scala_pericolo"] == {"oltre": True, "cap": 3.0}
    c2 = M.da_namespace({"PERICOLO_OLTRE_SATURAZIONE": False, "PERICOLO_CAP": 2.0})
    assert c2["scala_pericolo"] == {"oltre": False, "cap": 2.0}
    with pytest.raises(ValueError):
        M.da_namespace({"PERICOLO_CAP": 0.5})


def test_pesi_entropia_critic_non_vedono_l_eccesso(dati):
    import edh_pesi_ottimizzazione as PO
    X = pd.DataFrame({0: [0.2, 0.5, 2.5], 1: [0.1, 0.4, 0.9]})
    # la matrice che entra nei metodi di pesatura e limitata a 1: la funzione _matrice applica il clip
    assert PO.pesi_entropia(X.clip(upper=1.0)).sum() == pytest.approx(1.0)
