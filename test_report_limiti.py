# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Test di edh_report_limiti: sezione «Limiti dell'approccio» con i numeri del rapporto di validazione (sintetico, bias imposto di +0,8 °C) o con il riferimento dichiarato."""
import json

import numpy as np
import pandas as pd
import pytest
import xarray as xr
from docx import Document

import edh_report_limiti as LIM
import edh_scala_pericolo as SP
import edh_validazione as V


def _ds(off, seed):
    idx = pd.date_range("2000-01-01", "2003-12-31")
    rng = np.random.default_rng(seed)
    t = 15 + 10 * np.sin(2 * np.pi * (idx.day_of_year - 110) / 365.25) + rng.normal(0, 2, len(idx)) + off
    d = {"tx": t + 5, "tn": t - 5, "tmedia": t, "rr": np.maximum(0, rng.normal(1, 3, len(idx)))}
    return xr.Dataset({k: (("time",), v) for k, v in d.items()}, coords={"time": idx})


@pytest.fixture(scope="module")
def rapporto():
    base = _ds(0.0, 1)
    mod = base + 0.8                                    # bias costante +0,8 °C su temperature (anche rr: irrilevante)
    mod["rr"] = base["rr"]
    return V.valida(mod, base, etichette={"area": "Roma (prova)"}, giornalieri=True)


def test_numeri_dal_rapporto(rapporto):
    n = LIM.numeri_validazione(rapporto)
    assert n["bias_tmedia"] == pytest.approx(0.8) and n["bias_tx"] == pytest.approx(0.8) and n["bias_tn"] == pytest.approx(0.8)
    assert n["area"] == "Roma (prova)" and n["n_siti"] == 1 and n["soglie_fisse"]
    assert any(v["differenza"] > 0 for v in n["soglie_fisse"].values())          # bias positivo: giorni sopra soglia sovrastimati


def test_testo_con_rapporto_ha_numeri_coerenti(rapporto):
    n = LIM.numeri_validazione(rapporto)
    t = LIM.testo_bias(n)
    assert "+0,80 °C sulla temperatura media" in t and "Roma (prova)" in t and "sovrastimati" in t
    k = max(n["soglie_fisse"], key=lambda i: abs(n["soglie_fisse"][i]["differenza"]))
    assert f"{n['soglie_fisse'][k]['modello']:.1f} giorni/anno contro {n['soglie_fisse'][k]['riferimento']:.1f}".replace(".", ",") in t
    assert "≥" in t and "degC" not in t


def test_senza_rapporto_dichiara_il_riferimento_non_rilevato():
    t = LIM.testo_bias(None)
    assert "+0,8 °C" in t and "non sono stati rilevati" in t and "proprietario" in t
    assert LIM.numeri_validazione(None) is None and LIM.numeri_validazione({"risultati": {}}) is None


def test_trova_rapporto_nelle_cartelle(tmp_path, rapporto):
    (tmp_path / "altro.json").write_text(json.dumps({"x": 1}), encoding="utf-8")
    (tmp_path / "rotto.json").write_text("{", encoding="utf-8")
    assert LIM.trova_rapporto([tmp_path, None, tmp_path / "manca"]) is None
    sub = tmp_path / "validazione"
    sub.mkdir()
    (sub / "rapporto.json").write_text(json.dumps(rapporto), encoding="utf-8")
    assert LIM.trova_rapporto([tmp_path])["contenuto_sha256"] == rapporto["contenuto_sha256"]


def test_limiti_coprono_i_temi_richiesti():
    t = " ".join(" ".join(f) for _, f in LIM.limiti_approccio())
    for parola in ("Screening", "5 km", "centroide", "Quantile Delta Mapping", "LST", "OpenStreetMap", "ISPRA", "Pesi preimpostati", "oltre la saturazione"):
        assert parola in t, parola
    with SP.usa(False):
        assert "troncata a 1" in " ".join(" ".join(f) for _, f in LIM.limiti_approccio())
    assert "tetto 3" in t and "1,44" in t


def test_documento_contiene_le_sezioni(rapporto):
    doc = Document()
    LIM.add_limiti_approccio(doc, LIM.numeri_validazione(rapporto))
    testo = "\n".join(p.text for p in doc.paragraphs)
    for titolo, _ in LIM.limiti_approccio():
        assert titolo in testo
    assert "+0,80 °C" in testo


def test_limiti_emissivita_superfici_non_urbane():
    testo = " ".join(f for _, fs in LIM.limiti_approccio() for f in fs)
    assert "Sobrino et al. 2004" in testo and "superfici non urbane" in testo and "0,97 e 0,99" in testo


# ---------------------------------------------------------------------------------------------------- punto 5: integrazione del rapporto di validazione (avvisi nelle schede)
def _ds_lungo(off=0.0, seed=1, ampiezza=1.0, rumore=2.0, fase_pioggia=0.0, forza_pioggia=0.8, anni=12):
    idx = pd.date_range("2003-01-01", f"{2002 + anni}-12-31")
    rng = np.random.default_rng(seed)
    g = idx.day_of_year.to_numpy()
    t = 15 + ampiezza * 10 * np.sin(2 * np.pi * (g - 110) / 365.25) + rng.normal(0, rumore, len(idx)) + off
    stag = 1 + forza_pioggia * np.cos(2 * np.pi * (g - 15 - fase_pioggia) / 365.25)
    rr = np.maximum(0, rng.normal(1, 3, len(idx))) * stag
    d = {"tx": t + 5, "tn": t - 5, "tmedia": t, "rr": rr}
    return xr.Dataset({k: (("time",), v) for k, v in d.items()}, coords={"time": idx})


@pytest.fixture(scope="module")
def rapporto_roma():
    """Tipo Roma: bias caldo uniforme di +0,8 °C, stagionalita della pioggia uguale."""
    rif = _ds_lungo(0.0, 1)
    mod = rif + 0.8
    mod["rr"] = rif["rr"]
    return V.valida(mod, rif, etichette={"area": "Roma (prova)", "riferimento": "ERA5", "finestra_validata": "2005-2014", "anni_validati": 10}, giornalieri=True)


@pytest.fixture(scope="module")
def rapporto_milano():
    """Tipo Milano: media giusta, code sbagliate (variabilita doppia), stagionalita della pioggia sfasata di 6 mesi."""
    rif = _ds_lungo(0.0, 1)
    mod = _ds_lungo(0.0, 2, rumore=4.5)
    mod["rr"] = _ds_lungo(0.0, 3, fase_pioggia=182.6, forza_pioggia=0.8)["rr"]
    return V.valida(mod, rif, etichette={"area": "Milano (prova)", "riferimento": "ERA5", "finestra_validata": "2005-2014", "anni_validati": 10}, giornalieri=True)


def test_tipo_roma_avvisi_sulle_soglie_assolute(rapporto_roma):
    v = LIM.prepara(rapporto_roma, [], qdm=False)
    n = v["num"]
    assert n["bias_tmedia"] == pytest.approx(0.8) and n["anni"] == 10 and n["finestra"] == "2005-2014"
    assert n["corr_stagionalita_pr"] == pytest.approx(1.0) and v["avviso_precipitazioni"] is None
    e = next(x for x in n["soglie_fisse"].values() if x["variabile"] == "tx" and x["condizione"] == ">= 30")
    pct = 100 * (e["modello"] - e["riferimento"]) / e["riferimento"]
    assert e["bias_pct"] == pytest.approx(pct) and pct > LIM.SOGLIA_BIAS_PCT
    t = v["avvisi"]["hot_days"]
    assert f"{pct:+.0f} %" in t and "ERA5" in t and "2005-2014" in t and f"{e['modello']:.1f} contro {e['riferimento']:.1f}".replace(".", ",") in t and "QDM" in t and "25" in t
    assert "attiva" not in t
    for k, a in v["avvisi"].items():                    # ogni avviso corrisponde a uno scarto oltre la soglia dichiarata
        var, cond = LIM.INDICI_ASSOLUTI[k]
        x = next(y for y in n["soglie_fisse"].values() if y["variabile"] == var and y["condizione"] == cond)
        assert abs(x["bias_pct"]) > LIM.SOGLIA_BIAS_PCT


def test_tipo_roma_riferimento_sotto_un_giorno_non_giudicato(rapporto_roma):
    n = LIM.numeri_validazione(rapporto_roma)
    for x in n["soglie_fisse"].values():
        if x["riferimento"] < LIM.MIN_GIORNI_RIFERIMENTO:
            assert x["bias_pct"] is None
    v = LIM.prepara(rapporto_roma, [])
    assert LIM.avviso_indice(v, "very_hot_days") is None or n["soglie_fisse"]["giorni con Tmax >= 35 degC"]["riferimento"] >= 1


def test_tipo_milano_media_ok_code_sbagliate_stagionalita_pioggia(rapporto_milano):
    v = LIM.prepara(rapporto_milano, [], qdm=False)
    n = v["num"]
    assert abs(n["bias_tmedia"]) < 0.2
    assert n["variabilita_rapporto"] and all(r > 1.0 for k, r in n["variabilita_rapporto"].items() if k in ("tx", "tn", "tmedia"))
    assert n["corr_stagionalita_pr"] < LIM.SOGLIA_CORR_STAGIONALITA
    t = v["avviso_precipitazioni"]
    assert t and f"{n['corr_stagionalita_pr']:.2f}".replace(".", ",") in t and "sotto-indice precipitazioni" in t and "0,5" in t
    txt = " ".join(LIM.testo_validazione(v))
    assert "Milano (prova)" in txt and "2005-2014 (10 anni)" in txt and "Rapporto tra deviazione standard" in txt and "non è attiva" in txt
    assert "avviso sul sotto-indice precipitazioni" in txt


def test_qdm_attiva_e_dichiarata(rapporto_roma, rapporto_milano):
    v = LIM.prepara(rapporto_roma, [], qdm=True)
    assert "La correzione QDM è attiva" in v["avvisi"]["hot_days"] and "Considerare la correzione QDM" not in v["avvisi"]["hot_days"]
    assert "risulta attiva" in " ".join(LIM.testo_validazione(v))
    assert "ATTIVA" in " ".join(" ".join(f) for _, f in LIM.limiti_approccio(None, v))
    vm = LIM.prepara(rapporto_milano, [], qdm=True)
    assert "la correzione QDM è attiva" in vm["avviso_precipitazioni"]
    assert "ATTIVA" not in " ".join(" ".join(f) for _, f in LIM.limiti_approccio(None, LIM.prepara(rapporto_roma, [], qdm=False)))


def test_senza_rapporto_nessun_giudizio_e_dichiarazione(tmp_path):
    v = LIM.prepara(None, [tmp_path])
    assert v["num"] is None and v["avvisi"] == {} and v["avviso_precipitazioni"] is None
    t = " ".join(LIM.testo_validazione(v))
    assert "Nessun rapporto di validazione ERA5 disponibile" in t and "alcun giudizio" in t and "non è attiva" in t
    doc = Document()
    assert LIM.aggiungi_avviso(doc, {"validazione": v}, "hot_days") is None and LIM.aggiungi_avviso(doc, {}, "hot_days") is None and not doc.paragraphs
    assert "validazione.json" not in t


def test_percorso_avanzato_file_cartella_e_errore(tmp_path, rapporto_roma):
    p = tmp_path / "rapporto" / "validazione.json"
    p.parent.mkdir()
    p.write_text(json.dumps(rapporto_roma), encoding="utf-8")
    assert LIM.prepara(str(p), [])["origine"] == "percorso indicato" and LIM.prepara(str(p.parent), [])["num"]["area"] == "Roma (prova)"
    assert LIM.prepara("", [p.parent])["origine"] == "cartelle di output"          # vuoto = cerca nelle cartelle
    errato = LIM.prepara(str(tmp_path / "manca.json"), [p.parent])                    # percorso indicato ma non valido: nessun ripiego silenzioso
    assert errato["num"] is None and errato["errore"] and "nessun altro rapporto" in errato["errore"] and errato["avvisi"] == {}
    assert errato["errore"] in " ".join(LIM.testo_validazione(errato))
    assert LIM.prepara({"x": 1}, [])["errore"]


def test_avviso_nella_scheda_sotto_la_descrizione(rapporto_roma):
    v = LIM.prepara(rapporto_roma, [])
    doc = Document()
    doc.add_heading("1.1 Giorni caldi", 2)
    p = LIM.aggiungi_avviso(doc, {"validazione": v}, "hot_days")
    assert p is not None and p.text == v["avvisi"]["hot_days"] and doc.paragraphs[-1].text == p.text
    assert LIM.aggiungi_avviso(doc, {"validazione": v}, "tmean") is None            # indice senza soglia assoluta: nessun avviso


def test_il_report_integra_avvisi_e_limiti_senza_toccare_il_resto(tmp_path, rapporto_roma):
    import edh_descrizioni as DD
    import edh_report_vars as RV
    v = LIM.prepara(rapporto_roma, [], qdm=False)
    doc = Document()
    card = {"var": "hot_days", "label": "Giorni caldi", "unit_d": "giorni", "text": "x", "table": pd.DataFrame({"Zona": ["a"], "S": [1.0], "F": [2.0], "D": [1.0], "P": [1.0], "Q": [1.0]}),
            "valori": None, "map_png": None, "series_png": None, "kind": "annuale"}
    RV.add_cards(doc, [card], {"validazione": v, "fig": 0}, 5)
    testo = [p.text for p in doc.paragraphs]
    assert testo[0].startswith("5.1") and testo[1] == DD.descrizione("hot_days") and testo[2] == v["avvisi"]["hot_days"]
    doc2 = Document()
    LIM.add_limiti_approccio(doc2, None, v)
    t2 = "\n".join(p.text for p in doc2.paragraphs)
    assert "Roma (prova)" in t2 and "2005-2014 (10 anni)" in t2 and "+0,80 °C" in t2 and "Correlazione della stagionalità" in t2


def test_unita_ehf_con_apice_nel_report():
    import edh_report as R
    assert R.ud("degC2") == "°C²"
