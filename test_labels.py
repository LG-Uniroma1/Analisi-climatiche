# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""edh_labels: nomi completi in italiano per le variabili della mappa 7b."""
import edh_labels as LB


def test_indicatori_di_base_con_nome_completo():
    assert LB.var_label("tmean") == "Temperatura media"
    assert LB.var_label("tropical_nights").startswith("Notti tropicali") and "20 °C" in LB.var_label("tropical_nights")
    assert "Precipitazione totale annua" == LB.var_label("prcptot")
    assert LB.var_label("wind_max").startswith("Velocità massima")


def test_ore_sopra_soglia_con_indice_condizione_e_soglia():
    assert LB.var_label("h_heat_index_ge32") == "Ore con Heat Index ≥ 32 °C"
    assert LB.var_label("h_wbgt_shade_ge28") == "Ore con WBGT all'ombra ≥ 28 °C"
    assert LB.var_label("h_utci_sun_ge38") == "Ore con UTCI al sole ≥ 38 °C"
    assert LB.var_label("h_t2m_c_ge30") == "Ore con temperatura dell'aria ≥ 30 °C"
    assert LB.var_label("h_tmr_ge60").startswith("Ore con temperatura media radiante")
    assert "Tmr da radiazione" in LB.var_label("h_utci_shade_tmr_ge32")


def test_classi_utci_variabili_orarie_e_chiavi_sconosciute():
    assert LB.var_label("utci_h_nessuno_stress") == "Ore in classe UTCI: nessuno stress"
    assert LB.var_label("t2m_c") == "Temperatura dell'aria a 2 m (valori orari)" and LB.var_label("pr_mm_h") == "Precipitazione oraria"
    assert LB.var_label("indicatore_nuovo") == "indicatore_nuovo", "nessun nome inventato per una chiave sconosciuta"
    assert LB.var_label("h_qualcosa_ge5") == "h_qualcosa_ge5"


def test_unita_leggibili():
    assert LB.unit_label("degC") == "°C" and LB.unit_label("m s-1") == "m/s" and LB.unit_label("ore/anno") == "ore/anno" and LB.unit_label("boh") == "boh"
