# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""edh_report_riepilogo: valutazione riassuntiva (testo, semaforo, parametri critici, radar). Dati sintetici: nessuna rete, nessun dato EDH reale."""
import re
import warnings

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest
from docx import Document

import edh_figure as F
import edh_pipeline as P
import edh_report_riepilogo as RR
import edh_scala_pericolo as SP
from test_rischio_sottoindici import rischio_senza_modello, sint_res, sint_zone


@pytest.fixture(scope="module")
def ctx():
    saved = matplotlib.rcParams.copy()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            r, n = sint_res()
            z = sint_zone()
            multi = P.run_risk_multi(z, r, n, pesi_metodo="uguali", with_sensitivity=False)
            legacy = rischio_senza_modello(multi)
    finally:
        matplotlib.rcParams.update(saved)
        plt.close("all")
    return dict(multi=multi, legacy=legacy, zones=z)


def _doc(risk, zones=None, png_dir=None):
    saved = matplotlib.rcParams.copy()
    try:
        from docx import Document as D
        doc = D()
        out = RR.add_section(doc, risk, zones, png_dir=png_dir, dpi=60)
    finally:
        matplotlib.rcParams.update(saved)
        plt.close("all")
    return doc, out


def test_livelli_assoluti_e_oltre_il_range():
    assert RR.livello_assoluto(0.0) == "verde" and RR.livello_assoluto(0.4) == "verde" and RR.livello_assoluto(0.41) == "giallo"
    assert RR.livello_assoluto(0.6) == "giallo" and RR.livello_assoluto(0.61) == "rosso" and RR.livello_assoluto(1.0) == "rosso"
    assert RR.livello_assoluto(1.1) == "alto oltre il range" and RR.livello_assoluto(1.3) == "severo"
    assert RR.livello_assoluto(1.7) == "estremo" and RR.livello_assoluto(2.4) == "critico" and RR.livello_assoluto(float("nan")) == "n.d."


def test_livelli_relativi_terzili():
    v = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0, 6.0])
    t = RR.tagli_relativi(v)
    lv = [RR.livello_relativo(x, t) for x in v]
    assert lv[0] == "verde" and lv[-1] == "rosso" and lv.count("verde") == 2 and lv.count("giallo") == 2 and lv.count("rosso") == 2


def test_riepilogo_multi_tabella_testo_e_critici(ctx):
    d = RR.riepilogo(ctx["multi"]["risk"], ctx["zones"])
    cols, val, liv = d["colonne"], d["valori"], d["livelli"]
    assert len(val) == 6 and list(val.index) == list(liv.index)
    # il livello di ogni cella e quello atteso dal valore (assoluto) o dai terzili (relativo)
    for c in cols:
        for z in val.index:
            v = val.loc[z, c["chiave"]]
            atteso = RR.livello_relativo(v, d["tagli"][c["chiave"]]) if c["modo"] == "relativa" else RR.livello_assoluto(v)
            assert liv.loc[z, c["chiave"]] == atteso
    # dall'11/12/2026 le funzioni sensibili hanno scala assoluta: nessuna colonna e relativa per le specifiche predefinite
    assert any(c["modo"] == "assoluta" for c in cols) and not any(c["modo"] == "relativa" for c in cols)
    # i tre parametri critici sono i tre punteggi piu alti della zona, in ordine decrescente
    cr = d["critici"]
    assert cr.shape == (6, 3)
    for z in cr.index:
        pun = [x[1] for x in cr.loc[z] if x is not None]
        assert len(pun) == 3 and pun == sorted(pun, reverse=True)
    assert d["testo"] and all(re.search(r"\d", s) for s in d["testo"])


def test_testo_coerente_con_i_dati(ctx):
    risk = ctx["multi"]["risk"]
    d = RR.riepilogo(risk, ctx["zones"])
    testo = " ".join(d["testo"])
    Rf = pd.to_numeric(risk["R_futuro"]).values
    Rs = pd.to_numeric(risk["R_storico"]).values
    assert f"Zone analizzate: {len(risk)}" in testo
    assert RR.n2(float(np.mean(Rf))) in testo and RR.n2(float(np.mean(Rs))) in testo
    top = risk.assign(Rf=Rf).sort_values("Rf", ascending=False, kind="stable").iloc[0]
    assert f"{top['zone_id']} ({RR.n2(float(top['Rf']))}" in testo
    # il verbo dipende dal segno della variazione media
    dm = float(np.mean(Rf - Rs))
    assert ("in aumento" if dm > 0.005 else "in calo" if dm < -0.005 else "invariato") in testo
    assert d["ordine"][0] == top["zone_id"]


def test_testo_non_inventa_mobilita_ne_sentinel(ctx):
    testo = " ".join(RR.testo_riepilogo(ctx["multi"]["risk"], None))
    assert "Mobilità" not in testo and "satellitar" not in testo
    z = ctx["zones"].copy()
    z["sat_lst_giorno_c"] = np.linspace(38.0, 44.0, len(z))
    z["sat_ndvi_estivo"] = np.linspace(0.6, 0.2, len(z))
    t2 = " ".join(RR.testo_riepilogo(ctx["multi"]["risk"], z))
    assert "Osservazioni satellitari" in t2 and "41,0 °C" in t2 and "44,0 °C in Z6" in t2 and "38,0 °C in Z1" in t2 and "non è la temperatura dell'aria" in t2


def test_oltre_la_saturazione_nel_testo_e_nel_semaforo(ctx):
    risk = ctx["multi"]["risk"].copy()
    c = [x for x in RR.tabella_semaforo(risk)[0] if x["tipo"] == "pericolo"][0]
    risk[c["futuro"]] = [0.5, 0.9, 1.1, 1.3, 1.7, 2.4]
    cols, val, liv, _ = RR.tabella_semaforo(risk)
    assert list(liv[c["chiave"]]) == ["giallo", "rosso", "alto oltre il range", "severo", "estremo", "critico"]
    t = " ".join(RR.testo_riepilogo(risk, None))
    assert "4 zone su 6 oltre il limite alto" in t and "massimo 2,40 in Z6" in t


def test_sezione_nel_documento_numeri_come_tabelle(ctx, tmp_path):
    doc, d = _doc(ctx["multi"]["risk"], ctx["zones"], png_dir=tmp_path)
    heads = [p.text for p in doc.paragraphs if p.style.name == "Heading 1"]
    assert heads == ["Valutazione riassuntiva"]
    celle = [[c.text for c in row.cells] for row in doc.tables[0].rows]
    assert celle[0][0] == "Zona" and len(celle) == 1 + 6
    cols, val = d["colonne"], d["valori"]
    for riga in celle[1:]:
        for j, c in enumerate(cols):
            assert riga[j + 1].startswith(RR.n2(val.loc[riga[0], c["chiave"]]))
    # i testi del report sono gli stessi del riepilogo
    par = [p.text for p in doc.paragraphs]
    assert all(s in par for s in d["testo"])
    assert (tmp_path / "radar_sotto_indici_1.png").exists()
    # la tabella dei parametri critici coincide con i dati
    t2 = [[c.text for c in row.cells] for row in doc.tables[1].rows]
    z0 = t2[1][0]
    assert t2[1][1].startswith(d["critici"].loc[z0, 1][0])


def test_riepilogo_legacy(ctx):
    doc, d = _doc(ctx["legacy"]["risk"], ctx["zones"])
    assert d["testo"] and len(doc.tables) >= 1
    assert any(p.text == "Valutazione riassuntiva" for p in doc.paragraphs)


def test_radar_figure_senza_sovrapposizioni(ctx, tmp_path):
    saved = matplotlib.rcParams.copy()
    try:
        figs = RR.figure_radar(ctx["multi"]["risk"], dpi=60)
        assert figs
        for fig, pz in figs:
            assert F.controlla_testi(fig) == []
            assert F.font_min(fig) >= 8
            assert fig.get_figwidth() / F.CM == pytest.approx(16.6, abs=0.05)
            assert 1 <= len(pz) <= RR.MAX_ZONE_RADAR
        paths = RR.figure_radar(ctx["multi"]["risk"], path=str(tmp_path / "r{i}.png"), dpi=60)
        assert paths and all(__import__("pathlib").Path(p).exists() for p in paths)
    finally:
        matplotlib.rcParams.update(saved)
        plt.close("all")


def test_radar_molte_zone_limitate_e_scala_oltre_1(ctx):
    risk = pd.concat([ctx["multi"]["risk"]] * 4, ignore_index=True)
    risk["zone_id"] = [f"Z{i + 1}" for i in range(len(risk))]
    c = [x for x in RR.tabella_semaforo(risk)[0] if x["tipo"] == "pericolo"][0]
    risk[c["futuro"]] = np.linspace(0.3, 2.2, len(risk))
    saved = matplotlib.rcParams.copy()
    try:
        figs = RR.figure_radar(risk, dpi=60)
        assert len(figs) == RR.MAX_FIGURE_RADAR and sum(len(p) for _, p in figs) == RR.MAX_ZONE_RADAR * RR.MAX_FIGURE_RADAR
        for fig, _ in figs:
            assert F.controlla_testi(fig) == []
    finally:
        matplotlib.rcParams.update(saved)
        plt.close("all")


def test_aggiungi_non_interrompe_e_senza_zone_nessuna_sezione(ctx):
    from docx import Document as D
    doc = D()
    assert RR.aggiungi(doc, None) is None and RR.aggiungi(doc, ctx["multi"]["risk"].iloc[0:0]) is None
    assert not any(p.style.name.startswith("Heading") for p in doc.paragraphs)
    rotto = ctx["multi"]["risk"].drop(columns=["zone_id"])     # tabella priva di zone_id: errore dichiarato nel documento, il report prosegue
    doc2 = D()
    with pytest.warns(UserWarning):
        out = RR.aggiungi(doc2, rotto)
    assert out is None and any("non generata" in p.text for p in doc2.paragraphs)


def test_meno_di_tre_assi_nessun_radar(ctx):
    risk = ctx["legacy"]["risk"]
    assi = RR.dati_radar(risk)[0]
    assert len(assi) >= 3 or RR.figure_radar(risk, dpi=60) == []


def test_semaforo_e_classi_del_testo_usano_le_stesse_soglie():
    """Il semaforo (verde/giallo/rosso e oltre 1) e le classi del testo (molto basso ... critico) hanno gli stessi limiti, dichiarati nella legenda."""
    import edh_scala_pericolo as SP
    corr = {"molto basso": "verde", "basso": "verde", "medio": "giallo", "alto": "rosso", "molto alto": "rosso",
            "alto (oltre il range)": "alto oltre il range", "severo": "severo", "estremo": "estremo", "critico": "critico"}
    for v in np.r_[np.linspace(0, 2.6, 261), [0.4, 0.6, 1.0, 1.25, 1.5, 2.0]]:
        assert RR.livello_assoluto(float(v)) == corr[str(SP.classifica([float(v)]).iloc[0])], v
    t = " ".join(RR.legenda_soglie())
    assert "verde fino a 0,4" in t and "giallo fino a 0,6" in t and "verde = molto basso e basso (fino a 0,4)" in t and "rosso = alto e molto alto (fino a 1)" in t


def test_contrasto_testo_celle_wcag():
    for k, c in RR.COLORI.items():
        assert RR.contrasto(RR.colore_testo(c), c) >= RR.CONTRASTO_MINIMO, k
    assert RR.contrasto(RR.COLORE_INTESTAZIONE, "000000") >= RR.CONTRASTO_MINIMO


def test_celle_con_colore_testo_esplicito_e_titoli_uniti_alla_tabella(ctx):
    from docx import Document as D
    doc = D()
    RR.add_section(doc, ctx["multi"]["risk"], None)
    for t in doc.tables[:2]:
        for row in t.rows[1:]:
            for c in row.cells[1:]:
                for r in [x for x in c.paragraphs[0].runs if x.text]:
                    assert r.font.color is not None and r.font.color.rgb is not None
        assert t._tbl.tblPr.find("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}tblCellMar") is not None
    tit = [p for p in doc.paragraphs if p.text.startswith(("Semaforo per zona", "Tre parametri", "Sotto-indici per zona"))]
    assert len(tit) == 3 and all(p.paragraph_format.keep_with_next and p.paragraph_format.space_before for p in tit)


def test_radar_nomi_brevi_e_limite_visibile(ctx):
    saved = matplotlib.rcParams.copy()
    try:
        fig, _ = RR.figure_radar(ctx["multi"]["risk"], dpi=60)[0]
        ax = fig.axes[0]
        etichette = [t.get_text().replace("\n", " ") for t in ax.texts]
        assert etichette and not any(e.isdigit() for e in etichette) and "Caldo diurno" in etichette
        assert ax.get_ylim()[1] > 1.0                      # il cerchio al valore 1 sta dentro l'asse: la linea tratteggiata si vede
        assert any(l.get_linestyle() == "--" for l in ax.lines)
        assert F.controlla_testi(fig) == []
    finally:
        matplotlib.rcParams.update(saved)
        plt.close("all")
