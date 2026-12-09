"""Test di edh_pesi_ottimizzazione: casi sintetici con valori attesi calcolati a mano (entropia, CRITIC, pesi uguali), fallback sotto il minimo di zone distinte,
Monte Carlo riproducibile e limitato, pesi mai cambiati in silenzio (preimpostati sempre accanto). Nessun dato EDH reale."""
import copy
import warnings

import pandas as pd
import pytest

import edh_rischio_sottoindici as M
import edh_pesi_ottimizzazione as OP
from test_rischio_sottoindici import sint_res, sint_zone


@pytest.fixture(scope="module")
def ctx():
    r, n = sint_res()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return M.prepara_contesto(sint_zone(), r, n)


def test_entropia_a_mano():
    # A = (1, 3): p = (1/4, 3/4), e = -(0,25 ln 0,25 + 0,75 ln 0,75) / ln 2 = 0,81128, d = 0,18872
    # C = (1, 7): p = (1/8, 7/8), e = 0,54356, d = 0,45644; B = (2, 2): e = 1, d = 0
    X = pd.DataFrame({"A": [1.0, 3.0], "B": [2.0, 2.0], "C": [1.0, 7.0]})
    w = OP.pesi_entropia(X)
    assert w["B"] == pytest.approx(0.0, abs=1e-12)
    assert w["A"] == pytest.approx(0.18872 / (0.18872 + 0.45644), abs=1e-3) and w["C"] == pytest.approx(0.45644 / (0.18872 + 0.45644), abs=1e-3)
    assert w.sum() == pytest.approx(1.0)
    assert OP.pesi_entropia(pd.DataFrame({"A": [2.0, 2.0], "B": [5.0, 5.0]})) is None          # nessuna variazione


def test_entropia_criterio_concentrato_pesa_di_piu():
    X = pd.DataFrame({"conc": [1.0, 0.0, 0.0, 0.0], "unif": [1.0, 1.0, 1.0, 1.0]})
    w = OP.pesi_entropia(X)
    assert w["conc"] == pytest.approx(1.0) and w["unif"] == pytest.approx(0.0, abs=1e-12)     # e(conc) = 0, e(unif) = 1


def test_critic_a_mano():
    # A = (0; 0,5; 1): scarto 0,5; B = (0,5; 0,25; 0): scarto 0,25; correlazione -1 (conflitto 2 per ciascuno)
    # C_A = 0,5 x 2 = 1, C_B = 0,25 x 2 = 0,5: pesi 2/3 e 1/3
    X = pd.DataFrame({"A": [0.0, 0.5, 1.0], "B": [0.5, 0.25, 0.0]})
    w = OP.pesi_critic(X)
    assert w["A"] == pytest.approx(2 / 3) and w["B"] == pytest.approx(1 / 3)
    # correlazione +1: nessun conflitto, nessun peso calcolabile
    assert OP.pesi_critic(pd.DataFrame({"A": [0.0, 0.5, 1.0], "B": [0.0, 0.25, 0.5]})) is None
    # un solo criterio con variazione
    assert OP.pesi_critic(pd.DataFrame({"A": [0.0, 1.0]}))["A"] == 1.0


def test_pesi_uguali_a_mano():
    c = OP.pesi_uguali(M.config_predefinita())
    assert c["pesi_H_caldo"] == {"caldo_diurno": 0.5, "caldo_notturno": 0.5}
    assert {v["peso"] for v in c["indicatori"]["caldo_notturno"].values()} == {0.2}
    assert c["indicatori"]["vento"]["wind_max"]["peso"] == 1.0
    assert {v["weight"] for k, v in c["ev"].items() if v["group"] == "E"} == {0.5} and c["ev"]["verde_pct"]["weight"] == pytest.approx(1 / 3)
    assert set(c["category_weights"].values()) == {1.0}


def test_preimpostati_non_cambiano_e_la_config_non_si_modifica(ctx):
    cfg = M.config_predefinita()
    copia = copy.deepcopy(cfg)
    nuova, rap = OP.ottimizza(ctx, cfg, "preimpostati")
    assert nuova == cfg == copia and rap["applicato"] is False and rap["metodo"] == "preimpostati"
    assert (rap["confronto"]["Differenza"] == 0).all()
    for m in ("uguali", "entropia", "critic"):
        OP.ottimizza(ctx, cfg, m)
        assert cfg == copia                                                                   # nessuna modifica in loco


def test_uguali_applicato_e_dichiarato(ctx):
    nuova, rap = OP.ottimizza(ctx, M.config_predefinita(), "uguali")
    assert rap["applicato"] and nuova["pesi_H_caldo"]["caldo_diurno"] == 0.5
    assert rap["confronto"]["Differenza"].abs().max() > 0                                    # preimpostato e metodo affiancati nel confronto
    assert {"Peso preimpostato (normalizzato)", "Peso del metodo (normalizzato)"} <= set(rap["confronto"].columns)


@pytest.mark.parametrize("metodo", ["entropia", "critic", "monte_carlo"])
def test_meno_zone_distinte_ricade_sui_preimpostati(metodo):
    r, n = sint_res()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        c3 = M.prepara_contesto(sint_zone(3), r, n)
        cfg = M.config_predefinita()
        nuova, rap = OP.ottimizza(c3, cfg, metodo, n=5)
    assert nuova == cfg and rap["applicato"] is False and rap["n_zone_distinte"] == 3
    assert any("zone distinte" in a and "preimpostati" in a for a in rap["avvisi"])


def test_entropia_e_critic_applicati_con_6_zone(ctx):
    cfg = M.config_predefinita()
    for metodo in ("entropia", "critic"):
        nuova, rap = OP.ottimizza(ctx, cfg, metodo)
        assert rap["applicato"] and rap["n_zone_distinte"] == 6 and nuova != cfg
        pe = [v["peso"] for v in nuova["indicatori"]["caldo_notturno"].values()]
        assert sum(pe) == pytest.approx(1.0)                                                  # i pesi del gruppo sommano a 1
        assert nuova["category_weights"] == cfg["category_weights"]                           # le categorie non si ottimizzano dai dati
        assert rap["confronto"]["Differenza"].abs().max() > 0
        M.valida_config(nuova)


def test_monte_carlo_riproducibile_e_limitato(ctx):
    cfg = M.config_predefinita()
    a = OP.monte_carlo(ctx, cfg, n=12, spread=0.4, seed=7, limite=0.5)
    b = OP.monte_carlo(ctx, cfg, n=12, spread=0.4, seed=7, limite=0.5)
    c = OP.monte_carlo(ctx, cfg, n=12, spread=0.4, seed=8, limite=0.5)
    assert a["sens"].equals(b["sens"]) and a["configs"][3] == b["configs"][3] and a["configs"][3] != c["configs"][3]
    assert list(a["sens"].columns) == ["R_media", "R_p5", "R_p95", "rank_mediano"] and len(a["sens"]) == 6
    assert (a["sens"]["R_p5"] <= a["sens"]["R_p95"]).all()
    for cf in a["configs"][1:]:
        for ps in OP._gruppi(cfg).values():
            for p in ps:
                w0, w1 = OP._get(cfg, p), OP._get(cf, p)
                if w0 > 0:
                    assert 0.5 * w0 - 1e-12 <= w1 <= 1.5 * w0 + 1e-12                          # entro +-50 %
    assert a["configs"][0] == cfg and -1.0 <= a["stabilita"]["spearman_medio_proposta"] <= 1.0
    assert a["stabilita"]["seed"] == 7 and a["stabilita"]["n"] == 12
    with pytest.raises(ValueError):
        OP.monte_carlo(ctx, cfg, n=2, limite=1.5)


def test_monte_carlo_senza_limite_e_come_sensitivity_abs(ctx):
    d = OP.monte_carlo(ctx, M.config_predefinita(), n=10, seed=1)             # limite None: lognormale non limitata
    assert d["stabilita"]["limite"] is None and len(d["sens"]) == 6


def test_monte_carlo_proposta_dichiarata(ctx):
    cfg = M.config_predefinita()
    nuova, rap = OP.ottimizza(ctx, cfg, "monte_carlo", n=10, seed=3)
    assert rap["applicato"] and rap["stabilita"]["n"] == 10 and "sens" in rap and any("nessuna validazione" in x for x in rap["note"])
    assert rap["confronto"]["Differenza"].abs().max() > 0


def test_metodo_sconosciuto(ctx):
    with pytest.raises(ValueError, match="PESI_METODO"):
        OP.ottimizza(ctx, M.config_predefinita(), "casuale")


def test_pesi_effettivi_nel_rischio_sono_quelli_registrati(ctx):
    """I pesi usati dal rischio (attrs) sono quelli della configurazione ottimizzata registrata nel rapporto, non i preimpostati."""
    import edh_pipeline as P
    r, n = sint_res()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        o = P.run_risk_multi(sint_zone(), r, n, pesi_metodo="uguali")
    g = o["risk"]
    assert g.attrs["config"]["pesi_H_caldo"] == {"caldo_diurno": 0.5, "caldo_notturno": 0.5}
    assert o["config_preimpostata"]["pesi_H_caldo"] == {"caldo_diurno": 0.6, "caldo_notturno": 0.4}
    assert g.attrs["pesi_metodo"]["applicato"] and o["risk_preimpostati"] is not None
    assert o["risk_preimpostati"].attrs["config"]["pesi_H_caldo"]["caldo_diurno"] == 0.6
    h = 0.5 * g["SI_caldo_diurno_futuro"] + 0.5 * g["SI_caldo_notturno_futuro"]
    assert g["H_futuro"].tolist() == pytest.approx(h.tolist())
    assert g["R_futuro"].tolist() != o["risk_preimpostati"]["R_futuro"].tolist()


# ---------------------------------------------------------------------------------------------------- metodo opt-in: LST come riferimento
@pytest.fixture(scope="module")
def ctx_lst():
    import edh_sentinel_analisi as SN
    z = sint_zone()
    ids = z["zone_id"].astype(str).tolist()
    t = pd.DataFrame({"ndvi_estivo": [0.5, 0.3, 0.6, 0.35, 0.2, 0.4], "lst_giorno_c": [36.0, 41.0, 35.0, 44.0, 40.0, 46.0], "lst_notte_c": [20.0, 22.0, 19.0, 23.0, 21.0, 22.5]}, index=pd.Index(ids, name="zone_id"))
    r, n = sint_res()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return M.prepara_contesto(SN.aggiungi_a_zone(z, t), r, n)


def test_lst_riferimento_applicato_o_non_peggiora_e_dichiarato(ctx_lst):
    cfg = M.config_predefinita()
    copia = copy.deepcopy(cfg)
    nuova, rap = OP.ottimizza(ctx_lst, cfg, "lst_riferimento", n=60)
    assert cfg == copia and rap["metodo"] == "lst_riferimento" and rap["lst"]["colonna"] == "sat_lst_giorno_c" and rap["lst"]["n_zone"] == 6
    assert rap["lst"]["rho_proposta"] >= rap["lst"]["rho_preimpostati"] - 1e-12                       # il baseline e sempre il confronto
    assert (nuova != cfg) == rap["applicato"] and M.valida_config(nuova)
    assert any("circolarit" in x for x in rap["note"]) and any("Spearman" in x for x in rap["note"])
    assert {"Peso preimpostato (normalizzato)", "Peso del metodo (normalizzato)"} <= set(rap["confronto"].columns)
    n2, r2 = OP.ottimizza(ctx_lst, cfg, "lst_riferimento", n=60)
    assert n2 == nuova and r2["lst"] == rap["lst"]                                                        # riproducibile (seme)


def test_lst_riferimento_rispetta_il_limite_dei_pesi(ctx_lst):
    cfg = M.config_predefinita()
    nuova, rap = OP.ottimizza(ctx_lst, cfg, "lst_riferimento", n=40, limite=0.25)
    c = rap["confronto"]
    rel = (c["Peso del metodo (normalizzato)"] / c["Peso preimpostato (normalizzato)"] - 1).abs()
    assert rap["lst"]["limite"] == 0.25 and rel.max() < 1.0                                               # nessuno stravolgimento dei pesi


def test_lst_riferimento_senza_lst_resta_sui_preimpostati(ctx):
    cfg = M.config_predefinita()
    nuova, rap = OP.ottimizza(ctx, cfg, "lst_riferimento", n=10)
    assert nuova == cfg and rap["applicato"] is False and "lst" not in rap
    assert any("LST" in a and "preimpostati" in a for a in rap["avvisi"])


def test_lst_riferimento_nella_lista_dei_metodi():
    assert "lst_riferimento" in OP.METODI_PESI
    with pytest.raises(ValueError):
        OP.ottimizza(None, M.config_predefinita(), "inventato")
