# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Le funzioni del rischio a pericolo unico (legacy) sono state rimosse il 10/12/2026: restano solo le primitive usate dal modello a sotto-indici."""
import edh_climate as E
import edh_pipeline as P
import edh_risk_norm as N
import edh_risk_sun as S
import edh_socio as SO
import edh_weights as W


def test_funzioni_legacy_non_esistono_piu():
    rimossi = {
        E: ["HAZARD_CFG", "EV_CFG", "_hazard_score", "_group_score", "_norm_zone", "_score", "sensitivity"],
        N: ["compute_risk_abs", "shade_scenarios_abs", "sensitivity_abs", "align_legacy_ev_cfg", "HAZARD_REASONS"],
        S: ["HAZARD_SUN_CFG", "compute_risk_sun", "shade_scenarios", "sensitivity_sun"],
        P: ["run_risk"],
        SO: ["EV_CFG_FULL", "ev_cfg_for"],
        W: ["build_all", "build_hazard_cfg", "HAZARD_VARS", "from_namespace", "weights_used", "save_json", "recompute_sensitivity"],
    }
    presenti = [f"{m.__name__}.{n}" for m, nomi in rimossi.items() for n in nomi if hasattr(m, n)]
    assert not presenti


def test_primitive_usate_dal_modello_a_sotto_indici_restano():
    for m, nomi in {E: ["risk_index", "prepare_hazard_tables", "hazard_to_zones", "save_risk", "plot_risk_ranking", "make_risk_map", "RISK_CLASSES"],
                    N: ["EV_SPEC", "ev_scores", "norm_component", "ev_diagnostics", "make_windows", "attach_density"],
                    S: ["BLEND_PAIRS", "needed_indicators", "blend_tables", "_shade_fraction", "compute_sun_indicators", "merge_sun"],
                    P: ["run_risk_multi", "run_pipeline"], W: ["build_ev", "build_ev_spec", "weights_table", "check_method"]}.items():
        assert all(hasattr(m, n) for n in nomi), (m.__name__, [n for n in nomi if not hasattr(m, n)])


def test_run_pipeline_senza_argomenti_di_rischio():
    import inspect
    pars = set(inspect.signature(P.run_pipeline).parameters)
    assert not pars & {"hazard", "hazard_cfg", "ev_spec", "method", "with_sensitivity", "sens_n", "sens_spread", "sens_seed", "compute_risk_flag"}
