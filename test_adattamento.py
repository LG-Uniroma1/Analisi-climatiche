# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""edh_adattamento: radar delle criticità con assi n.d., tabella delle famiglie d'intervento PNACC, tabella dei pericoli dell'Appendice A,
titolo predefinito del report e aggiornamento del manifest. Dati sintetici: nessuna rete, nessun dato EDH reale."""
import inspect
import json
import warnings

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest
from docx import Document

import edh_adattamento as AD
import edh_report as R
import edh_bibliografia as B
import edh_pipeline as P
from test_rischio_sottoindici import sint_res, sint_zone


@pytest.fixture(scope="module")
def ctx():
    saved = matplotlib.rcParams.copy()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            r, n = sint_res()
            z = sint_zone()
            multi = P.run_risk_multi(z, r, n, pesi_metodo="uguali", with_sensitivity=False)
    finally:
        matplotlib.rcParams.update(saved)
        plt.close("all")
    return dict(risk=multi["risk"], zones=z)


def _sezione(risk, zones=None, png_dir=None, sentinel=None):
    saved = matplotlib.rcParams.copy()
    try:
        doc = Document()
        out = AD.add_section(doc, risk, zones, png_dir=png_dir, dpi=60, sentinel=sentinel)
    finally:
        matplotlib.rcParams.update(saved)
        plt.close("all")
    return doc, out


def test_titolo_predefinito_nei_builder_e_nel_notebook():
    import edh_report as R
    import edh_report_layout as RL
    t = "Report sull'adattamento climatico: analisi delle criticità e indirizzi per il progetto"
    assert AD.TITOLO_REPORT == t
    for f in (R.build_report, RL.build_report):
        assert inspect.signature(f).parameters["title"].default == t
    nb = json.load(open("pipeline_unica_edh.ipynb", encoding="utf-8"))
    src = "".join("".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code")
    assert f'REPORT_TITLE = "{t}"' in src


def test_assi_letti_dalle_colonne_e_nd_senza_zero(ctx):
    risk = ctx["risk"].copy()
    sto, fut = AD.valori_assi(risk, ctx["zones"])
    assert list(sto.columns) == AD.CHIAVI and len(sto) == len(risk)
    zid = risk["zone_id"].astype(str).values
    np.testing.assert_allclose(fut["caldo_diurno"].values, risk["SI_caldo_diurno_futuro"].astype(float).values)
    np.testing.assert_allclose(sto["caldo_diurno"].values, risk["SI_caldo_diurno_storico"].astype(float).values)
    if "Z_anziani_pct" in risk.columns:
        np.testing.assert_allclose(sto["anziani"].values, fut["anziani"].values)
    # senza dati satellitari l'isola di calore e n.d. (NaN), non zero
    assert sto["suhi"].isna().all() and fut["suhi"].isna().all()
    # una colonna mancante resta n.d.
    sto2, fut2 = AD.valori_assi(risk.drop(columns=[c for c in risk.columns if c.startswith("SI_vento")]))
    assert fut2["vento"].isna().all()
    assert (sto2.index == zid).all()


def test_scala_fissa_suhi_e_lettura_da_zone_o_sentinel(ctx):
    v = AD.punteggio_suhi([-1.0, 0.0, 1.5, 3.0, 5.0, np.nan]).values
    np.testing.assert_allclose(v[:5], [0.0, 0.0, 0.5, 1.0, 1.0])
    assert np.isnan(v[5])
    risk = ctx["risk"]
    zid = risk["zone_id"].astype(str).tolist()
    tab = pd.DataFrame({"sat_suhi_giorno_k": np.linspace(-1, 2.4, len(zid)), "sat_suhi_notte_k": np.nan}, index=zid)
    tab.iloc[0, 1] = 3.0
    sto, fut = AD.valori_assi(risk, None, {"tab": tab})
    att = np.maximum(np.clip(np.linspace(-1, 2.4, len(zid)) / 3, 0, 1), np.r_[1.0, np.full(len(zid) - 1, -np.inf)])
    np.testing.assert_allclose(fut["suhi"].values, att)
    # a scala d'area la SUHI resta n.d. (anomalia rispetto alla media d'area)
    sa, fa = AD.valori_area(sto, fut, AD.pesi_area(risk))
    assert np.isnan(fa["suhi"]) and np.isfinite(fa["caldo_diurno"])


def test_media_d_area_esclude_le_zone_nd():
    sto = pd.DataFrame({k: [0.2, np.nan] for k in AD.CHIAVI}, index=["a", "b"])
    sto["vento"] = [np.nan, np.nan]
    p = pd.Series([0.25, 0.75], index=["a", "b"])
    sa, fa = AD.valori_area(sto, sto, p)
    assert sa["caldo_diurno"] == pytest.approx(0.2) and np.isnan(sa["vento"])


def test_radar_con_assi_nd(ctx, tmp_path):
    saved = matplotlib.rcParams.copy()
    try:
        risk = ctx["risk"].drop(columns=[c for c in ctx["risk"].columns if c.startswith("SI_vento")])
        sto, fut = AD.valori_assi(risk)
        sa, fa = AD.valori_area(sto, fut, AD.pesi_area(risk))
        pann = AD.pannelli(risk, sto, fut, sa, fa)
        assert pann[0][0].startswith("Area di studio") and len(pann) == 1 + min(AD.MAX_ZONE_RADAR, len(risk))
        figs = AD.figure_radar(pann, dpi=60)
        assert len(figs) == int(np.ceil(len(pann) / AD.PANNELLI_PER_FIGURA))
        fig = figs[0][0]
        testi = [t.get_text() for ax in fig.axes for t in ax.texts]
        nd = [t for t in testi if "n.d." in t]
        assert any(t.startswith("Vento") for t in nd) and any(t.startswith("Isola") for t in nd)
        assert not any(t.startswith("Caldo") for t in nd)
        assert all(t.endswith("\nn.d.") for t in nd)                   # «n.d.» su una riga propria
        # nessun punto disegnato a zero per gli assi n.d.: i dati restano NaN nelle linee
        ax = [a for a in fig.axes if a.name == "polar"][0]
        k = AD.CHIAVI.index("vento")
        linee = [l for l in ax.get_lines() if l.get_marker() == "o"]
        assert linee and all(np.isnan(np.asarray(l.get_ydata(), dtype=float)[k]) for l in linee)
        assert fig._edh_meta["tipo"] == "radar_adattamento"
        import edh_figure as F
        for i, (f_, _) in enumerate(figs):
            m = F.leggi_meta(F.salva(f_, tmp_path / f"r{i}.png", 60, f_._edh_meta))
            assert m["problemi_testo"] == 0 and m["font_min_pt"] >= F.FONT_MIN_PT, m.get("problemi")
    finally:
        matplotlib.rcParams.update(saved)
        plt.close("all")


def test_tabella_interventi_codici_verificati_ed_evidenze(ctx):
    sto, fut = AD.valori_assi(ctx["risk"])
    sa, fa = AD.valori_area(sto, fut, AD.pesi_area(ctx["risk"]))
    t = AD.tabella_interventi(sa, fa)
    assert len(t) == len(AD.ASSI) and t["_chiave"].tolist() == AD.CHIAVI
    for k, (fam, codici, _) in AD.INTERVENTI.items():
        assert fam and codici and all(c in AD.AZIONI_PNACC for c in codici), k
    for c, (sett, tipo, tit) in AD.AZIONI_PNACC.items():
        assert tipo in ("soft", "green", "grey") and len(c) == 5 and tit
    ev = AD.evidenze(sa, fa)
    assert 1 <= sum("valore futuro tra i più alti" in m for m in ev.values()) <= AD.N_EVIDENZA
    riga = t.set_index("_chiave").loc["suhi"]
    assert riga["Futuro"] == "n.d." and riga["Variazione"] == "costante"
    for k in AD.CHIAVI:
        if k not in AD.PER_PERIODO:
            r_ = t.set_index("_chiave").loc[k]
            assert r_["Storico"] == r_["Futuro"] and r_["Variazione"] == "costante", k
    assert all(t.set_index("_chiave").loc[k, "Variazione"] != "costante" for k in AD.PER_PERIODO)


def test_tabella_pericoli_ue_completa():
    t = AD.tabella_pericoli_ue()
    assert len(t) == 28 and set(t["Copertura"]) == {AD.COPERTO, AD.PARZIALE, AD.NON_COPERTO}
    en = [p[2] for p in AD.PERICOLI_UE]
    for x in ("Heat stress", "Heat wave", "Sea level rise", "Landslide", "Wildfire", "Avalanche", "Subsidence", "Coastal erosion",
              "Flood (coastal, fluvial, pluvial, ground water)", "Drought", "Heavy precipitation (rain, hail, snow/ice)", "Permafrost thawing"):
        assert x in en, x
    st = dict(zip(en, t["Copertura"]))
    assert st["Heat stress"] == st["Heat wave"] == AD.COPERTO
    assert st["Sea level rise"] == st["Landslide"] == AD.NON_COPERTO
    assert st["Wildfire"] == AD.PARZIALE and "FWI" in dict(zip(en, t["Indicatori del progetto o motivo"]))["Wildfire"]   # dal 13/12/2026: solo il pericolo meteorologico (FWI)
    assert st["Flood (coastal, fluvial, pluvial, ground water)"] == AD.PARZIALE
    assert {p[0] for p in AD.PERICOLI_UE} == {"Cronico", "Acuto"} and {p[1] for p in AD.PERICOLI_UE} == {"Temperatura", "Vento", "Acqua", "Massa solida"}


def test_asse_incendi_e_radar_a_13_assi(ctx, tmp_path):
    assert len(AD.ASSI) == 13 and "incendi" in AD.CHIAVI and AD.CHIAVI.index("incendi") == AD.CHIAVI.index("vento") + 1
    a = next(x for x in AD.ASSI if x["chiave"] == "incendi")
    assert a["tipo"] == "pericolo" and a["col"] == "SI_incendi" and "incendi" in AD.PER_PERIODO
    fam, codici, nota = AD.INTERVENTI["incendi"]
    assert fam and {"FO016", "FO014", "IU002"} <= set(codici) and all(c in AD.AZIONI_PNACC for c in codici) and "interfaccia urbano-foresta" in nota
    assert AD.AZIONI_PNACC["FO016"][2] == "Prevenzione e gestione dei rischi"
    risk = ctx["risk"]
    sto, fut = AD.valori_assi(risk, ctx["zones"])
    assert "SI_incendi_futuro" in risk.columns and fut["incendi"].notna().all()       # letto dalla colonna del rischio, come gli altri pericoli
    assert fut["incendi"].tolist() == pytest.approx(risk["SI_incendi_futuro"].tolist())
    senza = risk.drop(columns=[c for c in risk.columns if c.startswith("SI_incendi")])
    s2, f2 = AD.valori_assi(senza)
    assert f2["incendi"].isna().all()                                                  # senza FWI l'asse e n.d., mai zero
    saved = matplotlib.rcParams.copy()
    try:
        sa, fa = AD.valori_area(sto, fut, AD.pesi_area(risk))
        pann = AD.pannelli(risk, sto, fut, sa, fa)
        figs = AD.figure_radar(pann, dpi=60)
        assert all(f._edh_meta["problemi_etichette"] == 0 for f, _ in figs)           # 13 assi: nessuna etichetta sovrapposta
        assert "Pericolo di incendio (FWI)" in figs[0][0]._edh_meta["assi"]
    finally:
        matplotlib.rcParams.update(saved)
    t = AD.tabella_interventi(*AD.valori_area(sto, fut, AD.pesi_area(risk)))
    assert "Pericolo meteorologico di incendio (Fire Weather Index)" in t["Criticità"].tolist()


def test_sezione_nel_documento(ctx, tmp_path):
    doc, out = _sezione(ctx["risk"], ctx["zones"], png_dir=tmp_path)
    h = [p.text for p in doc.paragraphs if p.style.name == "Heading 1"]
    assert h == [AD.TITOLO_SINTESI]
    testo = "\n".join(p.text for p in doc.paragraphs)
    for s in ("Radar delle criticità", "Criticità e famiglie d'intervento", "Pericoli dell'elenco UE: coperti / parzialmente / non coperti", "orientative di screening, non progettuali"):
        assert s in testo, s
    assert out["png"] and all(p.exists() for p in out["png"])
    intest = [[c.text for c in t.rows[0].cells] for t in doc.tables]
    assert ["Criticità", "Storico", "Futuro", "Variazione", "Evidenza", "Famiglie d'intervento (orientative)", "Azioni PNACC (Allegato IV)"] in intest
    assert any(r[0] == "Tipo" and r[3] == "Copertura" for r in intest)
    tp = [t for t in doc.tables if t.rows[0].cells[0].text == "Tipo"][0]
    assert len(tp.rows) == 1 + 28
    from docx.enum.text import WD_ALIGN_PARAGRAPH as AL
    ti = [t for t in doc.tables if t.rows[0].cells[0].text == "Criticità"][0]
    for row in ti.rows[1:]:
        for j in (1, 2, 3):
            c = row.cells[j]
            num = bool(R._NUMERICO.match(c.text))   # stessa regola di edh_report._table (anche «n.d.»)
            assert (c.paragraphs[0].alignment == AL.RIGHT) == num, c.text
        assert row.cells[5].paragraphs[0].alignment != AL.RIGHT


def test_sezione_senza_rischio_solo_pericoli():
    doc, out = _sezione(None)
    testo = "\n".join(p.text for p in doc.paragraphs)
    assert "Pericoli dell'elenco UE" in testo and "Radar delle criticità" not in testo and out["interventi"] is None


def test_riferimenti_nel_registro_e_citati():
    import edh_report_normativa as RN
    for k in ("n_pnacc", "n_pnacc_az", "n_tass_del", "n_tass_app"):
        assert k in B.REG and B.REG[k]["sez"] == "N"
    assert B.REG["n_pnacc_az"]["url"] == AD.URL_PNACC_AZIONI and B.REG["n_tass_app"]["url"] == AD.URL_APPENDICE_A
    assert "434" in B.REG["n_pnacc"]["titolo"] and "21 dicembre 2023" in B.REG["n_pnacc"]["titolo"]
    N = B.numerazione([])
    testo = " ".join(t for _, t in RN.paragrafi())
    for k in ("n_pnacc", "n_pnacc_az", "n_tass_app"):
        assert f"{N[k]}" in testo
    assert all(f"{N[k]}" in " ".join(AD.paragrafi_sintesi()) for k in ("n_pnacc", "n_pnacc_az", "n_tass_del", "n_tass_app"))


def test_manifest_aggiornato_senza_perdere_chiavi(tmp_path):
    (tmp_path / "pipeline_manifest.json").write_text(json.dumps({"schema_version": 3, "risk_status": "computed"}), encoding="utf-8")
    assert AD.aggiorna_manifest(tmp_path, AD.TITOLO_REPORT, tmp_path / "report.docx")
    m = json.loads((tmp_path / "pipeline_manifest.json").read_text(encoding="utf-8"))
    assert m["schema_version"] == 3 and m["risk_status"] == "computed"
    assert m["report"]["titolo"] == AD.TITOLO_REPORT and m["report"]["file"] == "report.docx"
    assert not AD.aggiorna_manifest(tmp_path / "manca", AD.TITOLO_REPORT)


def test_sintesi_esecutiva_con_e_senza_rischio(ctx):
    s = AD.sintesi_esecutiva(ctx["risk"], ctx["zones"])
    assert "adattamento" in s[0] and "PNACC" in s[0]
    assert any(x.startswith("Criticità d'area con valore futuro più alto:") for x in s)
    assert any("orientative di screening, non progettuali" in x for x in s)
    assert any(x.startswith("Pericoli dell'elenco UE:") for x in s)
    s0 = AD.sintesi_esecutiva(None)
    assert len(s0) == 2 and "non calcolate" in s0[1]


def _contrasto(c1, c2="#FFFFFF"):
    from matplotlib.colors import to_rgb
    def lum(c):
        v = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in to_rgb(c)]
        return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
    a, b = sorted((lum(c1), lum(c2)), reverse=True)
    return (a + 0.05) / (b + 0.05)


@pytest.mark.parametrize("n_zone,nd", [(1, ("mobilita",)), (3, ("suhi", "mobilita")), (7, ("mobilita", "vento", "suhi"))])
def test_radar_etichette_senza_collisioni(n_zone, nd, tmp_path):
    """Etichette del radar: nessuna coppia più vicina di MARGINE_ETICHETTE_PT, niente fuori dalla figura, allineamento secondo l'angolo,
    titolo breve con sottotitolo, grigio n.d. con contrasto >= 4,5:1."""
    import edh_figure as F
    saved = matplotlib.rcParams.copy()
    try:
        rng = np.random.default_rng(n_zone)
        def ser():
            v = pd.Series(rng.uniform(0.1, 1.0, len(AD.CHIAVI)), index=AD.CHIAVI)
            v[list(nd)] = np.nan
            return v
        pann = ([("Area di studio (media pesata per area)", ser(), ser())] if n_zone > 1 else []) + [(f"Zona Z{i}", ser(), ser()) for i in range(min(n_zone, AD.MAX_ZONE_RADAR))]
        for dpi in (60, 150):
            for fig, _ in AD.figure_radar(pann, dpi=dpi):
                assert AD.controlla_etichette(fig) == [] and fig._edh_meta["problemi_etichette"] == 0
                for ax in [a for a in fig.axes if a.name == "polar"]:
                    assert "\n" not in ax.title.get_text() and len(ax.title.get_text()) <= 16
                    et = [t for t in ax.texts if getattr(t, "_edh_nd", None) is not None]
                    assert len(et) == len(AD.ASSI)
                    for t in et:
                        x = t.xy[0]                               # angolo dell'asse (coordinate dati del punto annotato)
                        vis = ax.get_theta_direction() * x + ax.get_theta_offset()
                        atteso = "left" if np.cos(vis) > 0.15 else ("right" if np.cos(vis) < -0.15 else "center")
                        assert t.get_ha() == atteso
                        assert max(len(r) for r in t.get_text().split("\n")) <= 15
                        if t._edh_nd:
                            assert _contrasto(t.get_color()) >= 4.5
                m = F.leggi_meta(F.salva(fig, tmp_path / "r.png", dpi, fig._edh_meta))
                assert m["problemi_testo"] == 0
    finally:
        matplotlib.rcParams.update(saved)
        plt.close("all")
