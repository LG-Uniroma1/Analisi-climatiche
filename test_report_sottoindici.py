# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""edh_report_sottoindici: mappe, tabelle, pesi_rischio.json e sezione del report Word per il modello multi. Dati sintetici: nessuna rete, nessun dato EDH reale."""
import json
import warnings

import matplotlib
matplotlib.use("Agg")
import pandas as pd
import pytest
from docx import Document

import edh_climate as E
import edh_pipeline as P
import edh_report_layout as RL
import edh_report_sottoindici as RS
import edh_report_weights as RW
import edh_rischio_sottoindici as M
from test_report import _raw
from test_rischio_sottoindici import rischio_senza_modello, sint_res, sint_zone


@pytest.fixture(scope="module")
def ctx(tmp_path_factory):
    saved = matplotlib.rcParams.copy()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            r, n = sint_res()
            z = sint_zone()
            rh, rf = _raw(2008, 2013, 0.0, 1), _raw(2030, 2035, 3.0, 2)
            ih, if_ = E.compute_indicators(rh), E.compute_indicators(rf)
            clim = {"raw_h": rh, "raw_f": rf, "ind_h": ih, "ind_f": if_, "delta": if_.mean("year") - ih.mean("year"), "mask": None, "windows": ((2008, 2013), (2030, 2035))}
            multi = P.run_risk_multi(z, r, n, pesi_metodo="uguali", with_sensitivity=True, sens_n=20)
            legacy = rischio_senza_modello(multi)
            d = tmp_path_factory.mktemp("repsi")
            out_m = {"zones": z, "climate": clim, "risk": multi}
            out_l = {"zones": z, "climate": clim, "risk": legacy}
            pm = RL.build_report(out_m, d / "m" / "report.docx", location="Test", per_variable=False, basemap=False)
            pl = RL.build_report(out_l, d / "l" / "report.docx", location="Test", per_variable=False, basemap=False)
            pl2 = RL.build_report(out_l, d / "l2" / "report.docx", location="Test", per_variable=False, basemap=False, sottoindici=False)
    finally:
        matplotlib.rcParams.update(saved)
        import matplotlib.pyplot as plt
        plt.close("all")
    return dict(multi=multi, legacy=legacy, pm=pm, pl=pl, pl2=pl2, dir=d)


def _heads(p):
    return [x.text for x in Document(p).paragraphs if x.style.name.startswith("Heading")]


def _testo(p):
    d = Document(p)
    return "\n".join(x.text for x in d.paragraphs)


def test_report_legacy_invariato(ctx):
    assert _heads(ctx["pl"]) == _heads(ctx["pl2"])
    assert not any("sotto-indice" in h for h in _heads(ctx["pl"]))
    assert len(Document(ctx["pl"]).tables) == len(Document(ctx["pl2"]).tables)


def test_report_multi_ha_la_sezione_dopo_il_rischio(ctx):
    h = _heads(ctx["pm"])
    i = next(k for k, x in enumerate(h) if "Criticità per l'adattamento" in x)
    j = next(k for k, x in enumerate(h) if "Rischio per sotto-indice" in x)
    assert j > i and any(x.startswith(f"{h[j].split('.')[0]}.1 Pesi") for x in h) and any("Mappe per zona" in x for x in h)
    assert len(Document(ctx["pm"]).tables) > len(Document(ctx["pl"]).tables) + 3
    assert len(Document(ctx["pm"]).inline_shapes) > len(Document(ctx["pl"]).inline_shapes) + 10


def test_report_dichiara_pesi_metodo_esclusi_e_non_validati(ctx):
    t = _testo(ctx["pm"])
    for frase in ("solo il caldo", "NON entrano nel rischio complessivo", "non validate", "Doppio conteggio", "bande disgiunte", "Metodo di pesatura: uguali", "non vuol dire zero strutture",
                  "ospedale 1,0", "scuola 1,0", "Capacita e occupazione"):
        assert frase in t, frase
    tab = "\n".join(c.text for tb in Document(ctx["pm"]).tables for r in tb.rows for c in r.cells)
    assert "tropical_nights" in tab and "wind_max" in tab and "Preimpostato" in tab and "R caldo" in tab


def test_pesi_dict_e_json(ctx, tmp_path):
    g = ctx["multi"]["risk"]
    d = RS.pesi_dict(g)
    assert d["modello"] == "multi" and d["pesi_H_caldo"]["caldo_diurno"] == {"configurato": 0.5, "usato": pytest.approx(0.5)}
    assert d["pesi_metodo"]["metodo"] == "uguali" and d["pesi_metodo"]["applicato"] and len(d["pesi_metodo"]["confronto"]) > 10
    assert d["category_weights"] == {"ospedale": 1.0, "scuola": 1.0, "struttura_anziani": 1.0}                  # uguali: categorie tutte 1
    assert d["sottoindici"]["vento"]["indicatori"]["wind_max"]["stato"] == "usato"
    assert d["rischio_complessivo"].startswith("solo caldo")
    p = RS.salva_pesi(tmp_path / "pesi_rischio.json", g)
    j = json.loads(p.read_text(encoding="utf-8"))            # JSON valido senza NaN
    assert j["modello"] == "multi" and j["metodo_combinazione"] == "geometric"
    with pytest.raises(ValueError):
        RS.salva_pesi(tmp_path / "x.json", ctx["legacy"]["risk"])
    assert RS.pesi_dict(ctx["legacy"]["risk"]) == {}


def test_pesi_dict_con_indicatori_esclusi():
    r, _ = sint_res()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        g = M.calcola_rischio_multi(sint_zone(), r, None)
    d = RS.pesi_dict(g)
    ind = d["sottoindici"]["caldo_notturno"]["indicatori"]
    assert ind["EHF_giorni"]["stato"] == "escluso (non disponibile)" and ind["EHF_giorni"]["usato"] == 0.0
    assert ind["tropical_nights"]["usato"] == pytest.approx(0.3 / 0.55)


def test_weights_dict_multi_e_manifest(ctx, tmp_path):
    g = ctx["multi"]["risk"]
    w = RW.weights_dict(g)
    assert w["modello"] == "multi" and w["multi"]["modello"] == "multi" and "tropical_nights" in w["pericolo"]
    json.dumps(w, allow_nan=False)
    assert "modello" not in RW.weights_dict(ctx["legacy"]["risk"])
    RW.add_to_manifest(tmp_path, g)
    m = json.loads((tmp_path / "pipeline_manifest.json").read_text(encoding="utf-8"))
    assert any("multi" in json.dumps(v) for v in m.values())


def test_mappe_e_tabelle(ctx, tmp_path):
    import matplotlib.pyplot as plt
    saved = matplotlib.rcParams.copy()
    try:
        files = RS.mappe(ctx["multi"]["risk"], tmp_path / "m", dpi=60)
    finally:
        matplotlib.rcParams.update(saved)
        plt.close("all")
    cols = {f["colonna"] for f in files}
    assert {"E", "V", "SI_caldo_diurno_futuro", "SI_caldo_notturno_storico", "R_futuro", "R_precipitazioni_futuro", "R_siccita_storico", "R_vento_futuro", "SI_servizi"} <= cols
    assert all(f["file"].exists() and f["file"].stat().st_size > 0 for f in files)
    assert not any(c.startswith("R_energia") for c in cols)
    ts = RS.tabelle(ctx["multi"]["risk"], tmp_path / "t")
    nomi = {p.name for p in ts}
    assert {"sottoindici_riepilogo_storico.csv", "sottoindici_riepilogo_futuro.csv", "sottoindici_pesi.csv", "sottoindici_vento_futuro.csv", "sottoindici_pesi_confronto.csv"} <= nomi
    r = pd.read_csv(tmp_path / "t" / "sottoindici_riepilogo_futuro.csv")
    assert r.shape[0] == 6 and "R vento" in r.columns


def test_notebook_e_opzioni_di_default():
    nb = json.load(open("pipeline_unica_edh.ipynb", encoding="utf-8"))
    src = "\n".join("".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code")
    assert "MODELLO_RISCHIO" not in src and "PESI_METODO" in src and "PESO_CAT_OSPEDALE" in src


def test_metodi_e_riferimenti_nel_report_multi(ctx):
    tm, tl = _testo(ctx["pm"]), _testo(ctx["pl"])
    assert "Rischio a sotto-indici (modello multi)" in tm and "Diakoulaki" in tm and "doi.org/10.1016/0305-0548(94)00059-H" in tm
    assert "Rischio a sotto-indici (modello multi)" not in tl and "Diakoulaki" not in tl           # il report legacy resta invariato


def test_sezione_compatta_mappe_per_zona_in_piccoli_multipli(ctx, tmp_path):
    """Report compatto: le mappe per zona dei sotto-indici sono piccoli multipli (nove per figura), non una mappa per pagina; stessi titoli."""
    import edh_figure as F
    saved = matplotlib.rcParams.copy()
    try:
        risk = ctx["multi"]["risk"]
        files = RS.mappe(risk, tmp_path / "si", basemap=False, dpi=40)
        doc_c, doc_p = Document(), Document()
        RS.add_section(doc_c, {"fig": 0}, 15, risk, files, compatto_png=tmp_path)
        RS.add_section(doc_p, {"fig": 0}, 15, risk, files)
    finally:
        matplotlib.rcParams.update(saved)
    n = len(files)
    assert len(doc_p.inline_shapes) == n and len(doc_c.inline_shapes) == -(-n // 9)
    cap = [p.text for p in doc_c.paragraphs if p.text.startswith("Figura")]
    assert all("Punteggi per zona" in c for c in cap) and all(f["titolo"] in " ".join(cap) for f in files)
    for p in sorted(tmp_path.glob("sottoindici_multipli*.png")):
        m = F.leggi_meta(p)
        assert m["sottotipo"] == "mappe_zone" and m["problemi_testo"] == 0 and m["problemi_scala"] == 0 and m["font_min_pt"] >= 8.0
