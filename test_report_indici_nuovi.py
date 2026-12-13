# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""edh_report_indici_nuovi: sezione del report per gli indici aggiuntivi. Dati sintetici: nessuna rete, nessun dato EDH reale."""
import warnings

import numpy as np
import pytest
import xarray as xr
import matplotlib
matplotlib.use("Agg")
from docx import Document

import edh_indici_nuovi as IN
import edh_report as R
import edh_report_indici_nuovi as RN
import edh_report_layout as RL
import edh_report_methods as M
import edh_report_vars as V
from test_report import _raw


def _clim_ds(vals_h, vals_f, lat=(0.0, 60.0), var="x"):
    """clim sintetico minimo: una variabile (year, latitude, longitude) con 2 anni per finestra, una colonna di longitudine."""
    def ds(vals, y0):
        a = np.array(vals, dtype=float).reshape(len(lat), 1)
        arr = np.stack([a, a])
        return xr.Dataset({var: (("year", "latitude", "longitude"), arr)}, coords={"year": [y0, y0 + 1], "latitude": list(lat), "longitude": [12.0]})
    return ds(vals_h, 2000), ds(vals_f, 2030)


# ---------------------------------------------------------------------------------------------------------------
# Statistiche pesate
# ---------------------------------------------------------------------------------------------------------------
def test_quantile_pesato_valori_a_mano():
    assert RN.quantile_pesato([1, 2, 3], [1, 1, 2], 0.5) == pytest.approx(2 + 0.125 / 0.375)
    v = np.array([3.0, 1.0, 7.0, 5.0, 9.0])
    assert RN.quantile_pesato(v, np.ones(5), 0.5) == pytest.approx(np.median(v))   # pesi uguali: mediana semplice
    assert RN.quantile_pesato([4.0], [0.3], 0.9) == pytest.approx(4.0)
    assert RN.quantile_pesato([1, np.nan, 3], [1, 1, 1], 0.5) == pytest.approx(2.0)   # NaN ignorati
    assert np.isnan(RN.quantile_pesato([np.nan], [1], 0.5)) and np.isnan(RN.quantile_pesato([], [], 0.5))
    assert RN.quantile_pesato([1, 2], [0, 1], 0.5) == pytest.approx(2.0)   # peso nullo ignorato
    assert RN.quantile_pesato([1, 2, 3, 4], [1, 1, 1, 1], 0) == 1 and RN.quantile_pesato([1, 2, 3, 4], [1, 1, 1, 1], 1) == 4


def test_statistiche_spaziali_pesate_cos_lat():
    mp = xr.DataArray([[1.0, 3.0], [5.0, 7.0]], dims=("latitude", "longitude"), coords={"latitude": [0.0, 60.0], "longitude": [12.0, 12.1]})
    st = RN.statistiche_spaziali(mp)
    assert st["n"] == 4 and st["minimo"] == 1 and st["massimo"] == 7
    assert st["media"] == pytest.approx((1 + 3 + 0.5 * 5 + 0.5 * 7) / 3)   # pesi 1 e cos(60) = 0,5
    assert st["p25"] <= st["mediana"] <= st["p75"]
    mp2 = mp.copy(); mp2[0, 0] = np.nan
    st2 = RN.statistiche_spaziali(mp2)
    assert st2["n"] == 3 and st2["minimo"] == 3
    vuota = RN.statistiche_spaziali(mp * np.nan)
    assert vuota["n"] == 0 and np.isnan(vuota["media"]) and np.isnan(vuota["mediana"])


def test_mappa_finestra_maschera_e_punti():
    h, f = _clim_ds([1, 2], [3, 4])
    mask = xr.DataArray([[1.0], [0.0]], dims=("latitude", "longitude"), coords=h.coords.to_dataset()[["latitude", "longitude"]].coords)
    mp = RN.mappa_finestra(h, "x", (2000, 2001), mask)
    assert float(mp.sel(latitude=0.0, longitude=12.0)) == 1 and np.isnan(float(mp.sel(latitude=60.0, longitude=12.0)))
    pt = xr.Dataset({"x": (("site", "year"), [[1.0, 2.0]])}, coords={"site": [0], "year": [2000, 2001]})
    assert RN.mappa_finestra(pt, "x", (2000, 2001)) is None
    assert RN.mappa_finestra(h, "assente", (2000, 2001)) is None


# ---------------------------------------------------------------------------------------------------------------
# Tipi, tabella spaziale, classi
# ---------------------------------------------------------------------------------------------------------------
def test_tipi_coprono_tutti_gli_indici_annuali():
    annuali = {v for v in IN.ETICHETTE if v in IN.UNITA}
    import edh_indici_clima as CL   # indici bioclimatici e mensili (sviluppo_indici): 28 + 19 BIO + 7 indici di aridità e stagionali + 4 classi di finestra (regime compreso); SPI, SPEI e FWI: + 24
    derivate = {"aridity_class"} | set(CL.CLASSI_DERIVATE)
    assert set(RN.ORDINE) == set(RN.TIPO) and set(RN.ORDINE) - derivate <= annuali and len(RN.ORDINE) == len(set(RN.ORDINE)) == 28 + 19 + 7 + 4 + 24
    assert set(RN.TIPO.values()) <= set(RN.STATISTICHE_PER_TIPO)
    assert all(v in IN.NOMI_BREVI for v in RN.ORDINE if v not in RN.DERIVATE) and all(R.label(v) == IN.NOMI_BREVI[v] for v in RN.ORDINE if v not in RN.DERIVATE)
    assert R.label("aridity_class").startswith("Classe UNEP")
    # percentili: nessun minimo e massimo; conteggi, continui ed estremi: min, mediana, media e max
    assert RN.STATISTICHE_PER_TIPO["percentile"][0] == ("p25", "mediana", "media", "p75")
    assert RN.STATISTICHE_PER_TIPO["conteggio"][0] == ("minimo", "mediana", "media", "massimo")


def _res_sintetico(nomi_valori, lat=(0.0, 60.0)):
    """res come indici_nuovi_da_clim con variabili costanti nel tempo: nomi_valori = {var: (valori_storico, valori_futuro)} per cella."""
    dh, df = {}, {}
    for v, (a, b) in nomi_valori.items():
        for d, vals, y0 in ((dh, a, 2000), (df, b, 2030)):
            x = np.array(vals, dtype=float).reshape(len(lat), 1)
            d[v] = (("year", "latitude", "longitude"), np.stack([x, x]))
    mk = lambda d, y0: xr.Dataset(d, coords={"year": [y0, y0 + 1], "latitude": list(lat), "longitude": [12.0]})
    return dict(ind_h=mk(dh, 2000), ind_f=mk(df, 2030), base=dict(base=(2000, 2001), n_anni=2, origine="automatico", storico=(2000, 2001), avviso="base corta"))


def _clim_sint():
    return dict(windows=((2000, 2001), (2030, 2031)), mask=None)


def test_tabella_spaziale_statistiche_per_tipo():
    res = _res_sintetico({"R10mm": ([10, 20], [12, 26]), "TX90p": ([10, 12], [30, 34]), "TXn": ([2, 4], [3, 5]), "winkler_class": ([1, 5], [2, 5])})
    t = RN.tabella_spaziale(_clim_sint(), res)
    assert set(t["indice"]) == {"R10mm", "TX90p", "TXn"}   # le classi hanno tabella propria
    r = t[(t.indice == "R10mm") & (t.periodo == "storico")].iloc[0]
    assert (r.minimo, r.massimo, r.n_celle) == (10, 20, 2) and r.media == pytest.approx((10 + 0.5 * 20) / 1.5)
    p = t[(t.indice == "TX90p") & (t.periodo == "futuro")].iloc[0]
    assert np.isnan(p.minimo) and np.isnan(p.massimo) and p.media == pytest.approx((30 + 0.5 * 34) / 1.5) and p.p25 <= p.mediana <= p.p75
    d = t[(t.indice == "R10mm") & (t.periodo == "differenza")].iloc[0]
    assert d.minimo == 2 and d.massimo == 6   # differenza per cella futuro - storico
    assert (t.groupby("indice").size() == 3).all()
    assert RN.tabella_spaziale(_clim_sint(), res, variabili=["TXn"]).shape[0] == 3


def test_tabella_spaziale_esporta_senza_celle_vuote():
    res = _res_sintetico({"R10mm": ([10, 20], [12, 26]), "TXn": ([2, 4], [3, 5])})
    t = RN.tabella_spaziale(_clim_sint(), res)
    e = RN.tabella_spaziale_esporta(t)
    assert "p25" not in e.columns and "p75" not in e.columns          # non mostrate per nessun indice: colonne non esportate
    assert not e.isna().any().any()
    assert (e["minimo"] == "non applicabile").any() or e["minimo"].map(lambda v: isinstance(v, float)).all()
    assert t["p25"].isna().all()                                       # la tabella numerica resta invariata
    assert RN.tabella_spaziale_esporta(t.iloc[0:0]).empty


def test_tabella_spaziale_esporta_con_quartili_e_non_applicabile():
    res = _res_sintetico({"R10mm": ([10, 20], [12, 26]), "TX90p": ([10, 12], [30, 34])})
    e = RN.tabella_spaziale_esporta(RN.tabella_spaziale(_clim_sint(), res))
    assert {"p25", "p75"} <= set(e.columns) and not e.isna().any().any()
    r = e[(e.indice == "TX90p") & (e.periodo == "futuro")].iloc[0]
    assert r.minimo == "non applicabile" and r.massimo == "non applicabile" and isinstance(r.p25, float)
    q = e[(e.indice == "R10mm") & (e.periodo == "storico")].iloc[0]
    assert q.p25 == "non applicabile" and isinstance(q.minimo, float)


def test_tabella_spaziale_vuota_senza_griglia():
    pt = lambda y0: xr.Dataset({"TX90p": (("site", "year"), [[1.0, 2.0]])}, coords={"site": [0], "year": [y0, y0 + 1]})
    t = RN.tabella_spaziale(_clim_sint(), dict(ind_h=pt(2000), ind_f=pt(2030)))
    assert t.empty and "indice" in t.columns


def test_classe_winkler_sulla_media_non_media_di_classi():
    res = _res_sintetico({"GDD_winkler": ([1000, 2300], [2300, 2300])})
    d = {x["var"]: x for x in RN.tabella_classi(_clim_sint(), res)}["winkler_class"]
    # media d'area storico = (1000 + 0,5 * 2300)/1,5 = 1433 -> regione II (indice 1); la media dei codici di classe (I = 0, V = 4) darebbe la III
    assert d["classe_media_h"] == 1 and d["classe_media_f"] == 4
    t = d["tabella"]
    assert t.loc[0, "Area storico (%)"] == pytest.approx(100 / 1.5) and t.loc[4, "Area storico (%)"] == pytest.approx(50 / 1.5)
    assert t["Area storico (%)"].sum() == pytest.approx(100) and t["Area futuro (%)"].tolist() == [0, 0, 0, 0, 100]
    assert "Regione II" in d["nomi"][1] and "1389" in d["nomi"][1]


def test_classe_aridita_rapporto_delle_medie():
    res = _res_sintetico({"et0_hargreaves": ([1000, 500], [1000, 500]), "cwb": ([-900, 500], [-900, 500]), "aridity_index": ([0.1, 2.0], [0.1, 2.0])})
    d = {x["var"]: x for x in RN.tabella_classi(_clim_sint(), res)}["aridity_index"]
    # celle: AI = 0,1 (arido) e 2,0 (umido); area: (somma cwb pesata + somma ET0 pesata)/somma ET0 pesata = 0,48 -> semiarido; la media dei rapporti darebbe 0,73 (umido)
    assert d["valore_medio_h"] == pytest.approx(0.48, abs=0.01) and d["classe_media_h"] == 2
    assert d["tabella"].loc[1, "Area storico (%)"] == pytest.approx(100 / 1.5) and d["tabella"].loc[4, "Area storico (%)"] == pytest.approx(50 / 1.5)
    assert d["nomi"][2].startswith("Semiarido")
    lung = RN.tabella_classi_lunga(_clim_sint(), res)
    assert set(lung["indice"]) == {"aridity_index"} and len(lung) == 5 and lung["classe_media_storico"].iloc[0].startswith("Semiarido")


def test_clim_nuovi_non_modifica_il_clim_originale():
    clim = dict(windows=((2000, 2001), (2030, 2031)), mask=None, ind_h="H", ind_f="F", raw_h="rh")
    res = dict(ind_h="NH", ind_f="NF")
    cn = RN.clim_nuovi(clim, res)
    assert cn["ind_h"] == "NH" and cn["ind_f"] == "NF" and cn["raw_h"] == "rh" and clim["ind_h"] == "H" and clim["ind_f"] == "F"


def test_risultato_dict_auto_e_errore(monkeypatch):
    res = dict(ind_h=1, ind_f=2)
    assert RN.risultato({}, res) is res
    visti = {}
    monkeypatch.setattr(IN, "indici_nuovi_da_clim", lambda clim, **kw: visti.update(kw) or "calcolato")
    assert RN.risultato({"x": 1}, "auto", lancet_min_giorni=3) == "calcolato" and visti == {"lancet_min_giorni": 3}
    assert RN.risultato({}, True) == "calcolato"
    with pytest.raises(ValueError):
        RN.risultato({}, "boh")


def test_metodo_copre_tutti_gli_indici():
    assert RN.aggiungi_gruppi_metodo_ok()
    for g in M.GROUPS:
        assert all(r in M.REFS for r in g["refs"]), g["name"]
    # i tre indici Eurostat/ETCCDI già presenti negli indicatori hanno formule e riferimenti
    for v in ("HDD_eurostat", "CDD_eurostat", "prcptot_etccdi"):
        assert any(v in g["exact"] for g in M.GROUPS)


# ---------------------------------------------------------------------------------------------------------------
# Report completo su dati sintetici
# ---------------------------------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def ctx(tmp_path_factory):
    import geopandas as gpd
    from shapely.geometry import box
    import edh_climate as E
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        rh, rf = _raw(2008, 2013, 0.0, 1), _raw(2030, 2035, 3.0, 2)
        ih, if_ = E.compute_indicators(rh), E.compute_indicators(rf)
        zones = gpd.GeoDataFrame({"zone_id": ["Z1", "Z2"]}, geometry=[box(12.38, 41.78, 12.45, 41.84), box(12.45, 41.84, 12.52, 41.88)], crs=4326)
        clim = {"raw_h": rh, "raw_f": rf, "ind_h": ih, "ind_f": if_, "delta": if_.mean("year") - ih.mean("year"), "mask": None, "windows": ((2008, 2013), (2030, 2035))}
        out = {"zones": zones, "climate": clim}
        res = IN.indici_nuovi_da_clim(clim, lancet_min_giorni=3)
        base_dir = tmp_path_factory.mktemp("rep")
        p0 = RL.build_report(out, base_dir / "base" / "report.docx", location="Test", per_variable=False, basemap=False)
        p1 = RL.build_report(out, base_dir / "nuovi" / "report.docx", location="Test", basemap=False, indici_nuovi=res)
    return dict(out=out, res=res, p0=p0, p1=p1, dir=base_dir)


def _heads(p):
    return [x.text for x in Document(p).paragraphs if x.style.name.startswith("Heading")]


def test_report_senza_indici_nuovi_invariato(ctx):
    h0, txt0 = _heads(ctx["p0"]), "\n".join(x.text for x in Document(ctx["p0"]).paragraphs)
    assert not any("aggiuntivi" in h for h in h0)
    # climate e risultati esistenti non cambiano
    assert "TX90p" not in ctx["out"]["climate"]["ind_h"].data_vars and "TX90p" not in txt0


def test_report_con_indici_nuovi_sezione_e_schede(ctx):
    h1 = _heads(ctx["p1"])
    i = next(k for k, h in enumerate(h1) if "Indici climatici aggiuntivi" in h)
    assert h1[i].startswith("7.") or h1[i][0].isdigit()
    for t in ("Periodo di base e parametri", "Sintesi dei valori", "Come leggere le statistiche", "Temperatura (ETCCDI)", "Precipitazione (ETCCDI)", "Ondate di calore: EHF",
              "Ondate di calore: Lancet Countdown", "Evapotraspirazione e aridità", "Accumulo termico stagionale (Winkler e Huglin)"):
        assert any(t in h for h in h1), t
    schede = [h for h in h1 if any(v in h for v in ("TX90p", "Lancet:", "Regione Winkler", "Indice di Huglin", "ET0 di Hargreaves", "EHF:"))]
    assert len(schede) >= 8
    # la sezione sta dopo gli indici composti e prima del rischio
    ic = next(k for k, h in enumerate(h1) if "Indici composti" in h); ir = next(k for k, h in enumerate(h1) if "Criticità per l'adattamento" in h)
    assert ic < i < ir
    # numerazione: i titoli di primo livello numerati restano consecutivi (1, 2, 3, ...)
    num = [int(x.text.split(".")[0]) for x in Document(ctx["p1"]).paragraphs if x.style.name == "Heading 1" and x.text.split(".")[0].isdigit()]
    assert num == list(range(1, len(num) + 1)) and len(num) >= 14
    # sezioni di metodo: gruppi degli indici aggiuntivi
    for t in ("Indici ETCCDI aggiuntivi: temperatura", "Ondate di calore: EHF", "Accumulo termico stagionale: gradi-giorno di Winkler e indice di Huglin", "Statistiche spaziali degli indici aggiuntivi"):
        assert any(t in h for h in h1), t


def test_report_con_indici_nuovi_contenuti(ctx):
    d = Document(ctx["p1"])
    testo = "\n".join(x.text for x in d.paragraphs)
    celle = " ".join(c.text for t in d.tables for r in t.rows for c in r.cells)
    assert "Periodo di base dei percentili" in celle and "2008-2013" in celle and "3 giorni consecutivi" in celle   # durata Lancet dichiarata
    assert "meno dei 30 raccomandati" in celle or "meno dei 30 raccomandati" in testo                           # avviso base corta
    assert "Regione" in celle and "Iperarido" in celle
    assert "Indici aggiuntivi (edh_indici_nuovi)" in celle                                                       # riga nella copertura
    assert "Hargreaves" in testo and "Nairn" in testo and "Lancet Countdown" in testo
    assert "mai la media di classi" in testo or "non si media tra classi" in testo
    # mappe: almeno una per indice con valori
    assert len(d.inline_shapes) > len(Document(ctx["p0"]).inline_shapes)


def test_schede_ordine_flag_e_tre_indici_eurostat_etccdi(ctx):
    cards = RN.schede(ctx["out"]["climate"], ctx["res"], ctx["out"]["zones"], outdir=ctx["dir"] / "png_s", basemap=False, dpi=60)
    vs = [c["var"] for c in cards]
    assert vs == [v for v in RN.ORDINE if v in vs] and len(vs) == 28 + 19 + 7 + 4 + 24 and "aridity_class" in vs   # + indici bioclimatici e mensili (sviluppo_indici), SPI, SPEI e FWI
    assert all(c["nuovo"] and c["tipo"] == RN.TIPO[c["var"]] and c["gruppo"] for c in cards)
    by = {c["var"]: c for c in cards}
    assert by["TX90p"]["label"] == IN.NOMI_BREVI["TX90p"] and by["winkler_class"]["tipo"] == "classe" and by["winkler_class"]["map_png"].exists()
    assert by["aridity_index"]["classi"] is not None and by["TX90p"]["classi"] is None
    # scheda propria della classe UNEP, come la regione Winkler: mappa a classi, tabella delle frequenze, classe sulla media
    u = by["aridity_class"]
    assert u["tipo"] == "classe" and u["map_png"].exists() and u["map_png"].name == "classi_unep.png" and u["label"].startswith("Classe UNEP")
    assert list(u["table"].columns)[0] and u["table"]["Area storico (%)"].sum() == pytest.approx(100) and u["table"]["Area futuro (%)"].sum() == pytest.approx(100)
    assert "non si media tra classi" in u["text"] and u["classi"]["classe_media_h"] == by["aridity_index"]["classi"]["classe_media_h"]
    assert not by["TX90p"]["spaziale"].empty and by["TX90p"]["map_png"].exists() and by["TX90p"]["series_png"].exists()
    # SDII non definito (nessun giorno con almeno 1 mm nei dati sintetici): niente mappa e nessun errore
    assert by["SDII"]["map_png"] is None and "non definito" in by["SDII"]["text"]
    # i tre indici Eurostat/ETCCDI già in indicators_year: scheda con mappa e serie nel flusso esistente
    ex = V.variable_cards(ctx["out"]["climate"], ctx["out"]["zones"], variables=["HDD_eurostat", "CDD_eurostat", "prcptot_etccdi"], outdir=ctx["dir"] / "png_e", basemap=False, dpi=60, include_hourly=False)
    assert {c["var"] for c in ex} == {"HDD_eurostat", "CDD_eurostat", "prcptot_etccdi"}
    assert all(c["map_png"] is not None and c["series_png"] is not None and np.isfinite(c["table"]["Media"]).all() for c in ex)
    heads = _heads(ctx["p1"])
    for etichetta in ("Gradi-giorno di riscaldamento (Eurostat)", "Gradi-giorno di raffrescamento (Eurostat)", "Precipitazione annua nei giorni piovosi (ETCCDI)"):
        assert any(etichetta in h for h in heads), etichetta


def test_schede_non_modificano_clim(ctx):
    clim = ctx["out"]["climate"]
    antes = set(clim["ind_h"].data_vars)
    RN.schede(clim, ctx["res"], None, outdir=ctx["dir"] / "png_n", basemap=False, dpi=50)
    assert set(clim["ind_h"].data_vars) == antes and "TX90p" not in clim["ind_h"]


def test_build_report_auto_passa_i_parametri(ctx, monkeypatch, tmp_path):
    piccolo = dict(ctx["res"]); keep = ["TX90p", "GDD_winkler", "winkler_class", "lancet_giorni", "et0_hargreaves", "cwb", "aridity_index"]
    piccolo["ind_h"], piccolo["ind_f"] = ctx["res"]["ind_h"][keep], ctx["res"]["ind_f"][keep]
    visti = {}
    monkeypatch.setattr(IN, "indici_nuovi_da_clim", lambda clim, **kw: visti.update(kw) or piccolo)
    p = RL.build_report(ctx["out"], tmp_path / "r.docx", location="Test", per_variable=False, basemap=False, indici_nuovi="auto", indici_nuovi_kw=dict(lancet_min_giorni=3, base_inizio=2008))
    assert visti == dict(lancet_min_giorni=3, base_inizio=2008)
    assert any("Indici climatici aggiuntivi" in h for h in _heads(p))
    p2 = RL.build_report(ctx["out"], tmp_path / "r2.docx", location="Test", per_variable=False, basemap=False, indici_nuovi=False)
    assert not any("aggiuntivi" in h for h in _heads(p2))


def test_sezione_senza_griglia_estrazione_a_punti(tmp_path):
    from docx import Document as D
    pt = lambda y0, k: xr.Dataset({v: (("site", "year"), [[k, k + 1.0]]) for v in ("TX90p", "GDD_winkler", "winkler_class")}, coords={"site": [0], "year": [y0, y0 + 1]})
    res = dict(ind_h=pt(2000, 10.0), ind_f=pt(2030, 20.0), base=dict(base=(2000, 2001), n_anni=2, origine="automatico", storico=(2000, 2001), avviso=""))
    clim = dict(windows=((2000, 2001), (2030, 2031)), mask=None, ind_h=pt(2000, 0.0), ind_f=pt(2030, 0.0))
    cards = RN.schede(clim, res, None, outdir=tmp_path / "png", basemap=False, dpi=50)
    assert [c["var"] for c in cards] == ["TX90p", "GDD_winkler"]   # senza griglia nessuna scheda di classe
    assert cards[0]["map_png"] is None and cards[0]["spaziale"].empty
    doc = D(); RN.add_section(doc, {"fig": 0}, 3, clim, res, cards)
    txt = "\n".join(p.text for p in doc.paragraphs)
    assert "senza griglia" in txt and "non prodotte" in txt


# ---------------------------------------------------------------------------------------------------------------
# Notebook e allineamento con le statistiche per cella esistenti
# ---------------------------------------------------------------------------------------------------------------
def _celle():
    import json
    from pathlib import Path
    nb = json.loads((Path(__file__).parent / "pipeline_unica_edh.ipynb").read_text(encoding="utf-8"))
    return {c["id"]: "".join(c["source"]) for c in nb["cells"]}


def test_notebook_collega_la_sezione_al_report():
    c = _celle()
    assert "indici_nuovi=(globals().get(\"indici_nuovi\") if INDICI_NEL_REPORT else None)" in c["c241e1b60"]
    assert c["c6c000002"].lstrip().split("\n", 1)[1].startswith("indici_nuovi = None")   # senza 6c il report non cambia
    assert "test_report_indici_nuovi.py" in c["c27a88c15"]
    assert "indici_nuovi_statistiche_spaziali.csv" in c["c6c000002"] and "INDICI_NEL_REPORT" in c["c6c000001"]


def test_cell_stats_esistente_e_statistiche_spaziali_hanno_gli_stessi_nomi(ctx):
    import edh_gridmap as G
    # stessi nomi di statistica: minimo, mediana, media, massimo (per cella tra gli anni nel selettore; tra celle nel report)
    assert set(G.STATS) == {"minimo", "massimo", "mediana", "media"} and set(G.STATS) <= set(RN.NOMI_STAT)
    clim = ctx["out"]["climate"]
    cs = G.cell_stats(RN.clim_nuovi(clim, ctx["res"]), include_hourly=False)   # il selettore per cella può includere gli indici aggiuntivi
    assert "TX90p" in cs["data"] and cs["data"]["TX90p"]["storico"]["media"].shape == (len(cs["lat"]), len(cs["lon"]))
    # la media per cella tra gli anni, mediata tra celle con cos(lat), coincide con la media d'area della tabella spaziale (stesso criterio di pesi e maschera)
    mp = xr.DataArray(cs["data"]["TX90p"]["storico"]["media"], dims=("latitude", "longitude"), coords={"latitude": cs["lat"], "longitude": cs["lon"]})
    t = RN.tabella_spaziale(clim, ctx["res"], variabili=["TX90p"])
    assert RN.statistiche_spaziali(mp)["media"] == pytest.approx(float(t[t.periodo == "storico"]["media"].iloc[0]))


# ---------------------------------------------------------------------------------------------------------------
# indici bioclimatici e mensili (sviluppo_indici): report, Excel e mappa 7b sugli stessi dati sintetici
# ---------------------------------------------------------------------------------------------------------------
def test_indici_bioclimatici_nel_report_e_nei_metodi(ctx):
    h1 = _heads(ctx["p1"])
    for t in ("Variabili bioclimatiche (BIO1-BIO19)", "Aridità classica: De Martonne, Lang, Emberger", "Precipitazione stagionale e regime pluviometrico",
              "Clima mensile (medie e totali mensili)", "Indici mensili"):
        assert any(t in h for h in h1), t
    txt = "\n".join(x.text for x in Document(ctx["p1"]).paragraphs)
    assert "Regime pluviometrico" in txt and "Clima mensile d'area: precipitazione mensile" in txt


def test_climatologia_mensile_e_regime_a_mano(ctx):
    """Pioggia costante 1e-5 kg m-2 s-1 = 0,864 mm al giorno: P mensile = 0,864 · giorni del mese; stagioni (climatologia 2008-2013, 2 febbraio bisestili su 6)
    inverno 0,864 · (31 + 31 + 28 + 2/6) < autunno 0,864 · 91 < primavera = estate 0,864 · 92: regime PEAI (parità P = E nell'ordine I, P, E, A)."""
    import edh_indici_clima as CL
    tab = RN.tabella_mensile(ctx["out"]["climate"], ctx["res"])
    assert list(tab["Mese"]) == list(CL.NOMI_MESI)
    assert tab["P (mm) storico"].iloc[0] == pytest.approx(0.864 * 31, rel=1e-4)
    assert tab["P (mm) storico"].iloc[1] == pytest.approx(0.864 * (28 + 2 / 6), rel=1e-4)
    assert tab["P (mm) differenza"].abs().max() < 0.864 * 1.01            # stessa pioggia: differenza solo dai febbraio bisestili (2032)
    d = next(x for x in RN.classi_climatiche(ctx["out"]["climate"], ctx["res"]) if x["var"] == "regime_pluviometrico")
    assert d["sigla_h"] == "PEAI"


def test_excel_con_fogli_degli_indici_aggiuntivi(ctx, tmp_path):
    import openpyxl
    import edh_excel as X
    p = X.export_excel(ctx["out"], tmp_path / "x.xlsx", include_hourly=False, indici_nuovi=ctx["res"])
    wb = openpyxl.load_workbook(p, read_only=True)
    for n in ("Indici_aggiuntivi", "Indici_mensili", "Clima_mensile", "Classi_climatiche"):
        assert n in wb.sheetnames, n
    import pandas as pd
    men = pd.read_excel(p, sheet_name="Indici_mensili")
    gen = men[(men["indicatore"] == "Precipitazione totale mensile") & (men["periodo"].str.startswith("storico")) & (men["mese"] == 1)]
    assert len(gen) == 6 and gen["valore"].to_numpy() == pytest.approx(0.864 * 31, rel=1e-4) and set(gen["unita"]) == {"mm"}
    ann = pd.read_excel(p, sheet_name="Indici_aggiuntivi")
    assert any(str(x).startswith("BIO12") for x in ann["indicatore"])
    p0 = X.export_excel(ctx["out"], tmp_path / "y.xlsx", include_hourly=False)
    assert "Indici_mensili" not in openpyxl.load_workbook(p0, read_only=True).sheetnames   # senza indici_nuovi: fogli di sempre


def test_mappa_7b_clima_mensile_e_classi(ctx):
    import edh_gridmap as G
    cs = G.cell_stats(ctx["out"]["climate"], include_hourly=False, indici_nuovi=ctx["res"])
    gruppi = {k: g for k, g, _ in cs["vars"]}
    assert gruppi["pr_mese_01"] == "Clima mensile: precipitazione" and gruppi["tm_mese_07"] == "Clima mensile: temperatura media"
    assert gruppi["BIO1"] == "Variabili bioclimatiche (BIO1-BIO19)" and gruppi["regime_pluviometrico"] == "Precipitazione stagionale e regime pluviometrico"
    assert np.nanmax(np.abs(np.asarray(cs["data"]["pr_mese_01"]["storico"]["media"], dtype=float) - 0.864 * 31)) < 1e-3
    assert np.all(np.isnan(np.asarray(cs["data"]["regime_pluviometrico"]["differenza"]["media"], dtype=float)))   # classe nominale: nessuna differenza
