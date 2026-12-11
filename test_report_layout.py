# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""edh_report_layout: inquadramento, ordine delle schede e grafici CMCC sotto le variabili inerenti. Moduli del report sostituiti da versioni minime: nessuna rete, nessun dato EDH."""
import sys
import types
from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import xarray as xr
from docx import Document
from shapely.geometry import Point, box

import edh_report_layout as RL


def _fake_modules(monkeypatch):
    R = types.ModuleType("edh_report")
    R.BS = chr(92)
    R.KEY = ("tmean",)
    R.fnum = lambda x, nd=1: "n.d." if x is None or not np.isfinite(x) else f"{x:,.{nd}f}".replace(",", " ").replace(".", ",")
    R.ud = lambda u: u or ""
    R.label = lambda v: str(v)

    def _shade(cell, color):
        pass

    def _field(par, code):
        par.add_run("[campo]")

    def _table(doc, df, widths=None, size=8, header_fill="DDEBF7"):
        t = doc.add_table(rows=1, cols=len(df.columns))
        for j, c in enumerate(df.columns):
            t.rows[0].cells[j].text = str(c)
        for _, row in df.iterrows():
            cells = t.add_row().cells
            for j, v in enumerate(row):
                cells[j].text = str(v)
        return t

    def _caption(doc, state, text):
        state["fig"] += 1
        doc.add_paragraph(f"Figura {state['fig']}. {text}")

    R._shade, R._field, R._table, R._caption = _shade, _field, _table, _caption
    R._have = lambda d, n: None
    R.indicator_table = lambda clim: pd.DataFrame({"unita": ["degC"], "h_mean": [1.0], "h_min": [0.0], "h_max": [2.0], "f_mean": [2.0], "f_min": [1.0], "f_max": [3.0], "delta": [1.0],
                                                  "delta_pct": [np.nan], "rumore": [False]}, index=["tmean"])
    R.highlights = lambda tab, risk=None: ["Frase di sintesi."]
    R.delta_map_png = lambda clim, v, path, zones=None, **kw: _png(Path(path))
    S = types.ModuleType("edh_report_sections")
    S.INVENTORY = [("Warming stripes (anomalia termica)", "Anomalia_T_", (".png",), "o", "w", "cmcc"), ("Radar Tmin-Tmax", "radar_T_", (".png",), "o", "w", "cmcc"), ("Rosa dei venti", "rosa_venti_", (".png",), "o", "w", "cmcc"),
                   ("Soglie mensili di temperatura", "soglie_temperatura_", (".png",), "o", "w", "cmcc"), ("Heat Index: massimi annui e trend", "heat_index_massimi", (".png",), "o", "w", "cmcc"),
                   ("Heat Index: giorni per classe", "heat_index_giorni", (".png",), "o", "w", "cmcc")]
    S.provenance = lambda zones: None
    S.add_assumptions = lambda doc, key, ctx=None: doc.add_paragraph(f"[assunzioni {key}]")
    S.is_composite = lambda v: str(v).startswith(("heat_index", "humidex", "apparent_t", "wbgt", "utci", "tmr", "h_"))
    S.add_appendices = lambda doc, n, *a, **k: n
    V = types.ModuleType("edh_report_vars")
    V.DESCR = {}

    def add_cards(doc, cards, state, number):
        for i, c in enumerate(cards, 1):
            doc.add_heading(f"{number}.{i} {c['label']}", 2)
            doc.add_paragraph(f"[scheda {c['var']}]")

    V.add_cards = add_cards
    V.variable_cards = lambda clim, zones, **k: CARDS
    X = types.ModuleType("edh_export")
    X._add_basemap = lambda ax, crs=4326, source="": False
    X.sfondo_con_nota = lambda ax, crs=4326, source="": False
    for nm, m in (("edh_report", R), ("edh_report_sections", S), ("edh_report_vars", V), ("edh_export", X)):
        monkeypatch.setitem(sys.modules, nm, m)
    return R


def _card(var, kind="annuale"):
    return dict(var=var, kind=kind, label=f"Nome {var}", unit_d="", table=None, map_png=None, series_png=None)


CARDS = [_card("pr_mm_h", "oraria"), _card("t2m_c", "oraria"), _card("wind10", "oraria"), _card("rh", "oraria"),
         _card("prcptot"), _card("frost_days"), _card("tmean"), _card("tropical_nights"), _card("HDD"), _card("summer_days"),
         _card("wbgt_shade_max"), _card("humidex_max"), _card("heat_index_max"), _card("apparent_t_max")]


def _png(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(2, 1)); ax.plot([0, 1]); fig.savefig(path); plt.close(fig)
    return path


def _figures(tmp):
    g = tmp / "cmcc" / "Grafici"
    names = ["intensita_precipitazioni_SSP3-7.0_1990_2014_vs_2035_2049", "heat_index_giorni_superamento", "rosa_venti_SSP3-7.0_1990_2014_vs_2035_2049",
             "radar_T_SSP3-7.0_1990-2014_vs_2035-2049", "temperatura_apparente_massimi_trend", "soglie_temperatura_SSP3-7.0_1990-2014_vs_2035-2049",
             "Anomalia_T_SSP3-7.0_1990-2049", "precipitazioni_medie_mensili_SSP3-7.0_1990_2014_vs_2035_2049", "heat_index_massimi_annui_trend", "humidex_massimi_annui_trend",
             "grafico_sconosciuto"]
    figs = [_png(g / f"{n}.png") for n in names]
    t = tmp / "cmcc" / "Tabelle"; t.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"scenario": ["SSP3-7.0"] * 3, "indicatore": ["Giorni di gelo (Tmin < 0 °C)", "Giorni caldi (Tmax > 25 °C)", "Notti tropicali (Tmin > 20 °C)"],
                  "periodo_storico": ["1990-2014"] * 3, "periodo_futuro": ["2035-2049"] * 3, "valore_storico_medio_annuo": [3.0, 100.0, 5.0],
                  "valore_futuro_medio_annuo": [1.0, 120.0, 25.0], "differenza_assoluta_giorni_anno": [-2.0, 20.0, 20.0],
                  "differenza_percentuale": [-66.7, 20.0, 400.0]}).to_csv(t / "differenze_soglie_temperatura.csv", sep=";", decimal=",", index=False, encoding="utf-8-sig")
    pd.DataFrame({"scenario": ["SSP3-7.0"] * 4, "anno": [2000, 2010, 2040, 2045], "Cautela": [10, 20, 40, 60], "Pericolo": [0, 0, 5, 15]}).to_csv(
        t / "heat_index_serie_annuali.csv", sep=";", decimal=",", index=False, encoding="utf-8-sig")
    return figs


def _out(tmp, with_zones=True):
    zones = gpd.GeoDataFrame({"zone_id": ["Z1", "Z2"]}, geometry=[box(12.48, 41.88, 12.50, 41.90), box(12.51, 41.88, 12.52, 41.89)], crs=4326) if with_zones else None
    lat, lon = np.arange(41.85, 41.95, 0.05), np.arange(12.45, 12.60, 0.05)
    ds = xr.Dataset({"tmean": (("year", "latitude", "longitude"), np.ones((2, len(lat), len(lon))))}, coords={"year": [2000, 2001], "latitude": lat, "longitude": lon})
    return {"climate": {"windows": ((1990, 2014), (2035, 2049)), "ind_h": ds, "ind_f": ds}, "zones": zones, "outdir": str(tmp)}


def _headings_and_captions(path):
    d = Document(path)
    seq = []
    for p in d.paragraphs:
        if p.style.name.startswith("Heading") and p.style.name != "Title":
            seq.append(("H", p.text))
        elif p.text.startswith("Figura "):
            seq.append(("F", p.text))
    return d, seq


def test_ordine_schede_e_abbinamento_grafici():
    ind = RL.order_cards([_card(v) for v in ("prcptot", "frost_days", "tmean", "HDD", "zzz", "summer_days")], "ind")
    assert [c["var"] for c in ind] == ["tmean", "summer_days", "frost_days", "HDD", "prcptot", "zzz"]
    comp = RL.order_cards([_card(v) for v in ("wbgt_shade_max", "humidex_max", "heat_index_max", "apparent_t_max", "h_utci_ge32")], "comp")
    assert [c["var"] for c in comp] == ["heat_index_max", "humidex_max", "apparent_t_max", "wbgt_shade_max", "h_utci_ge32"]
    by, rest = RL.match_figures([Path(n) for n in ("rosa_venti_x.png", "radar_T_x.png", "Anomalia_T_x.png", "heat_index_giorni_superamento.png", "boh.png", "radar_T_x.svg")])
    assert list(by["t2m_c"]) == [Path("radar_T_x.png"), Path("Anomalia_T_x.png")] and by["wind10"] == [Path("rosa_venti_x.png")] and rest == [Path("boh.png")]
    assert RL.card_anchor(_card("tropical_nights")) == "soglie" and RL.card_anchor(_card("h_heat_index_ge32")) == "heat_index" and RL.card_anchor(_card("t2m_c", "oraria")) == "t2m_c"


def test_didascalie_e_tabelle_dati(tmp_path, monkeypatch):
    _fake_modules(monkeypatch)
    figs = _figures(tmp_path)
    cap = RL.figure_caption(next(f for f in figs if f.name.startswith("radar_T_")))
    assert cap.startswith("Radar Tmin-Tmax: SSP3-7.0 1990-2014 contro 2035-2049") and cap.endswith("(rappresentazione CMCC).")
    assert RL.figure_caption(next(f for f in figs if f.name.startswith("heat_index_massimi"))) == "Heat Index: massimi annui e trend (rappresentazione CMCC)."
    csv = RL.find_csv(figs, "heat_index_serie_annuali.csv")
    t = RL.class_table(csv, ((1990, 2014), (2035, 2049)))
    r = t[t["classe"] == "Cautela"].iloc[0]
    assert r["storico"] == 15 and r["futuro"] == 50 and r["differenza"] == 35
    assert len(RL.threshold_table(RL.find_csv(figs, "differenze_soglie_temperatura.csv"))) == 3 and RL.find_csv(figs, "non_esiste.csv") is None


def test_mappa_inquadramento_punto_e_zone(tmp_path, monkeypatch):
    _fake_modules(monkeypatch)
    out = _out(tmp_path)
    p, ok = RL.frame_map(out["zones"], out["climate"], tmp_path / "d.png")
    q, _ = RL.frame_map(out["zones"], out["climate"], tmp_path / "w.png", wide=True)
    pt = gpd.GeoDataFrame({"zone_id": ["P"]}, geometry=[Point(12.49, 41.89)], crs=4326)
    r, _ = RL.frame_map(pt, None, tmp_path / "p.png")
    assert ok is False and all(x.exists() and x.stat().st_size > 2000 for x in (p, q, r))
    zt = RL.zone_table(out["zones"])
    assert list(zt["Zona"]) == ["Z1", "Z2"] and 3.5 < zt["area"].iloc[0] < 4.5 and abs(zt["lat"].iloc[0] - 41.89) < 0.01
    assert np.isnan(RL.zone_table(pt)["area"].iloc[0])


def test_report_completo_ordine_logico(tmp_path, monkeypatch):
    _fake_modules(monkeypatch)
    figs = _figures(tmp_path)
    path = RL.build_report(_out(tmp_path), tmp_path / "rep" / "r.docx", location="Roma", figures=figs, images_dir=tmp_path / "i", png_dir=tmp_path / "p")
    d, seq = _headings_and_captions(path)
    heads = [t for k, t in seq if k == "H"]
    assert heads[0] == "Premessa: quadro normativo e finalità del documento"    # non numerata: la numerazione delle sezioni non cambia
    assert heads[1] == "Criticità e indirizzi per l'adattamento: quadro iniziale"    # non numerata (edh_adattamento): senza rischio solo testo e pericoli UE
    assert heads[2] == "1. Inquadramento dell'area" and heads[3] == "2. Sintesi esecutiva"
    first = seq.index(("H", "1. Inquadramento dell'area"))
    assert seq[first + 1][0] == "F" and "Inquadramento" in seq[first + 1][1] and "Contesto territoriale" in seq[first + 2][1]

    def caps_between(s, e):
        i = next(i for i, x in enumerate(seq) if x[1].startswith(s))
        j = next(j for j, x in enumerate(seq) if j > i and x[1].startswith(e))
        return [t.split(". ", 1)[1] for k, t in seq[i + 1:j] if k == "F"]

    assert [t for k, t in seq if k == "H" and t.startswith("4.")] == ["4. Dati di base: variabili orarie del modello", "4.1 Nome t2m_c", "4.2 Nome rh", "4.3 Nome wind10", "4.4 Nome pr_mm_h"]
    t2m = caps_between("4.1 Nome t2m_c", "4.2 Nome rh")
    assert len(t2m) == 2 and t2m[0].startswith("Radar") and t2m[1].startswith("Warming stripes")
    assert caps_between("4.2 Nome rh", "4.3 Nome wind10") == []
    assert len(caps_between("4.3 Nome wind10", "4.4 Nome pr_mm_h")) == 1 and caps_between("4.3 Nome wind10", "4.4 Nome pr_mm_h")[0].startswith("Rosa dei venti")
    pr = [c for k, t in seq if k == "F" for c in [t.split(". ", 1)[1]] if "precipitazioni" in c.lower() or "intensita" in c.lower()]
    assert len(pr) == 2
    ind = [t for k, t in seq if k == "H" and t.startswith("5.")]
    assert ind[1:] == ["5.1 Nome tmean", "5.2 Nome summer_days", "5.3 Nome tropical_nights", "5.4 Nome frost_days", "5.5 Nome HDD", "5.6 Nome prcptot"]
    soglie = caps_between("5.4 Nome frost_days", "5.5 Nome HDD")
    assert len(soglie) == 1 and soglie[0].startswith("Soglie mensili di temperatura")
    comp = [t for k, t in seq if k == "H" and t.startswith("6.")]
    assert comp[1:] == ["6.1 Nome heat_index_max", "6.2 Nome humidex_max", "6.3 Nome apparent_t_max", "6.4 Nome wbgt_shade_max"]
    assert [c.split(":")[0] for c in caps_between("6.1 Nome heat_index_max", "6.2 Nome humidex_max")] == ["Heat Index", "Heat Index"]
    assert len(caps_between("6.2 Nome humidex_max", "6.3 Nome apparent_t_max")) == 0 or "humidex" in caps_between("6.2 Nome humidex_max", "6.3 Nome apparent_t_max")[0].lower()
    assert any("Altri grafici" in p.text for p in d.paragraphs)
    heads_tbl = [c.text for t in d.tables for c in t.rows[0].cells]
    assert any(h.startswith("Storico 1990-2014 (giorni/anno)") for h in heads_tbl) and any(h.startswith("Storico 1990-2014 (giorni/anno)") and True for h in heads_tbl)
    assert "Differenza (giorni/anno)" in heads_tbl and any(h == "Classe" for h in heads_tbl) and any(h.startswith("Futuro 2035-2049") for h in heads_tbl)
    nums = [int(t.split(".")[0].split()[1]) for k, t in seq if k == "F"]
    assert nums == list(range(1, len(nums) + 1))


def test_report_senza_zone_senza_schede_e_screenshot(tmp_path, monkeypatch):
    _fake_modules(monkeypatch)
    figs = _figures(tmp_path)
    p1 = RL.build_report(_out(tmp_path, with_zones=False), tmp_path / "a" / "r.docx", figures=figs, per_variable=False)
    d1 = Document(p1)
    assert any("zone non disponibili" in p.text for p in d1.paragraphs) and sum("Figura" in p.text for p in d1.paragraphs) >= 9
    shot = _png(tmp_path / "gis.png")
    p2 = RL.build_report(_out(tmp_path), tmp_path / "b" / "r.docx", frame_png=shot, figures=[])
    caps = [p.text for p in Document(p2).paragraphs if p.text.startswith("Figura")]
    assert "schermata del sistema informativo geografico" in caps[0] and "Contesto territoriale" in caps[1]


def test_apply_e_restore(monkeypatch, tmp_path):
    R = _fake_modules(monkeypatch)
    R.build_report = original = lambda *a, **k: None
    RL.apply(); RL.apply()
    assert R.build_report is RL.build_report
    RL.restore()
    assert R.build_report is original


def test_tabelle_con_intestazione_ripetuta_e_righe_divisibili(tmp_path, monkeypatch):
    """Ogni tabella con piu di una riga ripete la prima riga su ogni pagina, le righe si possono dividere e nessuna cella lega la tabella al blocco seguente."""
    from docx import Document as D
    from docx.oxml.ns import qn
    _fake_modules(monkeypatch)
    path = RL.build_report(_out(tmp_path), tmp_path / "rep" / "r.docx", location="Roma", figures=_figures(tmp_path), images_dir=tmp_path / "i", png_dir=tmp_path / "p")
    d = D(str(path))
    multi = [t for t in d.tables if len(t.rows) > 1]
    assert multi
    for t in multi:
        assert t.rows[0]._tr.trPr.find(qn("w:tblHeader")) is not None
        for i, row in enumerate(t.rows):
            assert row._tr.trPr is None or row._tr.trPr.find(qn("w:cantSplit")) is None
            assert i == 0 or row._tr.trPr is None or row._tr.trPr.find(qn("w:tblHeader")) is None
            assert not any(p.paragraph_format.keep_with_next for c in row.cells for p in c.paragraphs)


def test_impaginazione_immagine_legata_alla_didascalia_e_spazi(tmp_path):
    import matplotlib.pyplot as _plt
    from docx.shared import Cm, Pt
    png = tmp_path / "f.png"
    fig, ax = _plt.subplots(figsize=(2, 1)); ax.plot([0, 1]); fig.savefig(png); _plt.close(fig)
    doc = Document()
    doc.add_paragraph("Introduzione alla tabella:")
    t = doc.add_table(rows=2, cols=2)
    doc.add_paragraph("Testo subito dopo la tabella.")
    doc.add_picture(str(png), width=Cm(4))
    cap = doc.add_paragraph("Figura 7. Didascalia di prova.")
    n_fig, n_tab = RL.finalizza_impaginazione(doc)
    assert (n_fig, n_tab) == (1, 1)
    par = doc.paragraphs
    assert par[0].paragraph_format.keep_with_next is True            # introduzione legata alla tabella
    assert par[1].paragraph_format.space_before >= Pt(6)             # spazio dopo la tabella
    assert par[2].paragraph_format.keep_with_next is True            # immagine legata alla didascalia
    assert par[2].paragraph_format.space_before >= Pt(8)
    assert cap.paragraph_format.keep_together is True and cap.paragraph_format.space_after >= Pt(8)


def test_tabella_allinea_a_destra_solo_i_numeri_e_rispetta_le_larghezze():
    import edh_report as R
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    doc = Document()
    df = pd.DataFrame({"Voce": ["Densità di popolazione"], "Testo": ["storico"], "Valore": ["−1,25"], "Mancante": ["n.d."]})
    t = R._table(doc, df, widths=[4.0, 3.0, 2.0, 2.0], size=8)
    al = [c.paragraphs[0].alignment for c in t.rows[1].cells]
    assert al[1] != WD_ALIGN_PARAGRAPH.RIGHT and al[2] == WD_ALIGN_PARAGRAPH.RIGHT and al[3] == WD_ALIGN_PARAGRAPH.RIGHT
    assert [round(c.width.cm, 1) for c in t.columns] == [4.0, 3.0, 2.0, 2.0]
