import edh_climate as E
import edh_contract as C
import edh_risk_norm as N
import edh_socio as SO


def test_ev_cfg_allineata_a_ev_spec():
    assert set(E.EV_CFG) == set(N.EV_SPEC)
    assert set(SO.EV_CFG_FULL) == set(N.EV_SPEC)


def test_allineamento_conserva_ordine_gruppo_peso_direzione_ed_e_idempotente():
    cfg = {"popolazione": ("E", 0.5, 1), "verde_pct": ("V", 0.3, -1)}
    assert N.align_legacy_ev_cfg(cfg) is True
    assert cfg == {"densita_ab_km2": ("E", 0.5, 1), "verde_pct": ("V", 0.3, -1)}
    assert list(cfg) == ["densita_ab_km2", "verde_pct"]
    assert N.align_legacy_ev_cfg(cfg) is False


def test_contratto_senza_avviso_sulle_colonne_ev():
    msgs = C.verify_against_modules({"E": E, "N": N})
    assert not [m for m in msgs if "Colonne E/V" in m["messaggio"]]
