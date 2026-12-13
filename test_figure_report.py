# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Coerenza delle figure del report Word generato su dati sintetici (tools/report_sintetico.py, come il notebook: edh_plain ed edh_scale attivi).

Per ogni figura matplotlib salvata durante la generazione (export_images + build_report) un gancio su Figure.savefig misura i riquadri dei testi
(get_window_extent con il renderer) e registra testi distinti sovrapposti o fuori dalla figura: il test FALLISCE se ce ne sono.
Per ogni immagine del docx: metadati edh_figure presenti, pagina A4, larghezza entro l'area utile letta dai margini del docx, proporzioni del PNG
mantenute, corpo minimo stampato >= 8 pt. Per le mappe numeriche: la scala dei colori contiene i valori mostrati, la didascalia riporta gli stessi
min/mediana/media/max e, se la scheda ha una tabella di valori d'area, una riga della tabella coincide (stesso numero di celle o zone); titolo e
unita della legenda corrispondono all'indicatore. Per le mappe a classi (UNEP, Winkler): legenda con le sole classi presenti, uguali a quelle con
area > 0 nella tabella. Ogni mappa ha in ogni pannello la barra di scala grafica (edh_scala_grafica): lunghezza tonda 1-2-5 x 10^n vicina a 1/5 della
larghezza, uguale entro il 2 % alla distanza geodetica (pyproj.Geod) tra i suoi estremi, riquadro dentro la mappa che non copre testi ne legende. Lo sfondo non si scarica (immagine uniforme al posto delle tessere Esri): si verifica la sorgente Esri e l'attribuzione.
Provato solo in sandbox con dati sintetici; con dati EDH reali e in Colab non provato.
"""
import re
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.figure as mfig
import matplotlib.pyplot as plt
import numpy as np
import pytest
from docx import Document
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph

import edh_figure as F
import edh_scala_grafica as SG

sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))
import report_sintetico as RS  # noqa: E402

EMU_CM = 360000
SINONIMI = {"Minimo": "Min", "Massimo": "Max"}             # intestazioni dopo edh_plain (attivo come nel notebook)


@pytest.fixture(scope="module")
def rep(tmp_path_factory):
    out = tmp_path_factory.mktemp("figure_report")
    rc = matplotlib.rcParams.copy()
    orig_savefig = mfig.Figure.savefig
    salvate = []

    def gancio(self, fname, *a, **k):
        try:
            PL = sys.modules.get("edh_plain")
            if PL is not None and "print_figure" in PL._ORIG and not getattr(self, "_plain_skip", False):
                PL.humanize_figure(self)       # i testi come risultano nel PNG
            prob = F.controlla_testi(self)
            tt = [t.get_text() for t, _ in F.testi(self)[0]]
            mappe = sum(bool(getattr(a, "_edh_mappa", False)) for a in self.axes)
            scala = SG.controlla(self) if mappe else None
        except Exception as ex:                # noqa: BLE001 - il problema di misura e esso stesso un errore da segnalare
            prob, tt, mappe, scala = [f"misura non riuscita: {ex}"], [], 0, None
        salvate.append(dict(path=str(fname), problemi=prob, testi=tt, mappe=mappe, scala=scala))
        return orig_savefig(self, fname, *a, **k)

    ripristina_sfondo = RS.sfondo_simulato()
    togli_ganci = RS.ganci_notebook()
    mfig.Figure.savefig = gancio
    try:
        p, _, _ = RS.genera(out, dpi=60, basemap=True, esporta=True)
    finally:
        mfig.Figure.savefig = orig_savefig
        togli_ganci()
        ripristina_sfondo()
        matplotlib.rcParams.update(rc)
        plt.close("all")
    doc = Document(str(p))
    return dict(doc=doc, salvate=salvate, figure=_figure(doc), out=out)


def _figure(doc):
    """[(sezione, meta, cx, cy, px, didascalia, tabelle della sezione)] in ordine di documento."""
    items, head, tabelle = [], None, {}
    for el in doc.element.body.iterchildren():
        if el.tag == qn("w:p"):
            p = Paragraph(el, doc)
            if p.style.name.startswith("Heading"):
                head = p.text
                continue
            blips = list(el.iter(qn("a:blip")))
            for bl in blips:
                blob = doc.part.related_parts[bl.get(qn("r:embed"))].blob
                ext = el.find(".//" + qn("wp:extent"))
                from PIL import Image
                import io
                with Image.open(io.BytesIO(blob)) as im:
                    px = im.size
                items.append(dict(sezione=head, meta=F.leggi_meta(blob), cx=int(ext.get("cx")), cy=int(ext.get("cy")), px=px, didascalia=""))
            if not blips and items and not items[-1]["didascalia"] and p.text.startswith("Figura "):
                items[-1]["didascalia"] = p.text
        elif el.tag == qn("w:tbl"):
            tabelle.setdefault(head, []).append(Table(el, doc))
    for it in items:
        it["tabelle"] = tabelle.get(it["sezione"], [])
        if it["sezione"] and "Mappe per zona" in it["sezione"]:     # mappe raccolte in una sottosezione (12.4): anche le tabelle delle sottosezioni sorelle
            capo = it["sezione"].split(" ")[0].split(".")[0] + "."
            it["tabelle"] = it["tabelle"] + [t for h, ts in tabelle.items() if h and h.startswith(capo) and h != it["sezione"] for t in ts]
    return items


def _num(s):
    s = s.strip().replace("\u2212", "-").replace(" ", "").replace("\u00a0", "").replace("+", "")
    try:
        return float(s.replace(",", "."))
    except ValueError:
        return None


def _decimali(s):
    s = s.strip()
    return len(s.split(",")[1]) if "," in s else 0


def _righe_valori(tabelle):
    """Righe delle tabelle di valori d'area con almeno Mediana e Media (e Min/Max o quartili, secondo il tipo di indice):
    [(etichetta, n, {colonna: (valore, decimali)})]."""
    out = []
    for t in tabelle:
        hdr = [SINONIMI.get(c.text.strip(), c.text.strip()) for c in t.rows[0].cells]
        if not {"Mediana", "Media"} <= set(hdr) or not ({"Min", "Max"} <= set(hdr) or {"1° quartile", "3° quartile"} <= set(hdr)):
            continue
        for r in t.rows[1:]:
            cel = [c.text for c in r.cells]
            v = {k: (_num(cel[hdr.index(k)]), _decimali(cel[hdr.index(k)])) for k in ("Min", "Mediana", "Media", "Max", "1° quartile", "3° quartile") if k in hdr}
            n = next((_num(cel[hdr.index(k)]) for k in ("Celle", "Zone") if k in hdr), None)
            out.append((cel[0].strip(), n, v))
    return out


def _coincide(meta, v):
    """Stessi valori (al numero di decimali della tabella); i quartili, se presenti al posto di Min/Max, devono stare tra minimo e massimo."""
    for k, mk in (("Min", "dati_min"), ("Mediana", "dati_mediana"), ("Media", "dati_media"), ("Max", "dati_max")):
        if k not in v:
            continue
        x, nd = v[k]
        if x is None or meta.get(mk) is None or abs(float(meta[mk]) - x) > 0.5 * 10 ** (-nd) + 1e-9:
            return False
    for k in ("1° quartile", "3° quartile"):
        if k in v:
            x, nd = v[k]
            tol = 0.5 * 10 ** (-nd) + 1e-9
            if x is None or not (meta["dati_min"] - tol <= x <= meta["dati_max"] + tol):
                return False
    return True


# ---------------------------------------------------------------------------------------------------------------- testi
def test_nessun_testo_sovrapposto_o_fuori_figura(rep):
    assert len(rep["salvate"]) >= 150
    errati = [(s["path"], s["problemi"][:3]) for s in rep["salvate"] if s["problemi"]]
    assert not errati, errati


def test_ogni_immagine_ha_metadati_e_nessun_problema_di_testo(rep):
    figs = rep["figure"]
    assert len(figs) >= 150
    senza = [f["sezione"] for f in figs if not f["meta"]]
    assert not senza, senza
    assert all(f["meta"]["problemi_testo"] == 0 for f in figs)


# ---------------------------------------------------------------------------------------------------------------- pagina e proporzioni
def test_pagina_a4_e_immagini_a_larghezza_utile_senza_deformare(rep):
    doc = rep["doc"]
    for s in doc.sections:
        assert abs(s.page_width.cm - 21.0) < 0.02 and abs(s.page_height.cm - 29.7) < 0.02
    lw, lh = F.area_utile_cm(doc)
    for f in rep["figure"]:
        w, h = f["cx"] / EMU_CM, f["cy"] / EMU_CM
        assert w <= lw + 0.01 and h <= lh, (f["sezione"], w, h)
        assert abs(h / w - f["px"][1] / f["px"][0]) < 0.01, f["sezione"]                       # proporzioni del PNG mantenute
        assert abs(w - lw) < 0.05 or h >= F.ALTEZZA_MAX_CM - 0.05, (f["sezione"], w)             # piena larghezza utile
        stampa = f["meta"]["font_min_pt"] * w / f["meta"]["larghezza_cm"]
        assert stampa >= F.FONT_MIN_PT - 0.05, (f["sezione"], stampa)                            # corpo minimo alla stampa
        if f["meta"]["tipo"].startswith("mappa"):
            r = f["meta"]["altezza_cm"] / f["meta"]["larghezza_cm"]
            assert 0.45 <= r <= lh / lw + 0.01, (f["sezione"], r)


def test_grafici_di_altezza_uniforme(rep):
    alt = {round(f["meta"]["altezza_cm"], 2) for f in rep["figure"]
           if f["meta"]["tipo"] == "grafico" and ("serie annuale" in f["didascalia"] or "andamento annuo" in f["didascalia"] or "ciclo mensile" in f["didascalia"])}
    assert alt == {F.ALTEZZA_GRAFICO_CM}, alt


# ---------------------------------------------------------------------------------------------------------------- mappe numeriche
def _mappe_continue(rep):
    return [f for f in rep["figure"] if f["meta"]["tipo"] == "mappa_continua"]


def test_scala_dei_colori_contiene_i_valori(rep):
    mc = _mappe_continue(rep)
    assert len(mc) >= 90
    for f in mc:
        m = f["meta"]
        eps = 1e-9 * max(1.0, abs(m["vmax"]), abs(m["vmin"]))
        assert m["vmin"] < m["vmax"], f["sezione"]
        assert m["vmin"] - eps <= m["dati_min"] <= m["dati_mediana"] <= m["dati_max"] + eps, f["sezione"]
        assert m["dati_min"] <= m["dati_media"] + eps and m["dati_media"] <= m["dati_max"] + eps
        assert m["dati_max"] <= m["vmax"] + eps, f["sezione"]
        if m.get("grandezza") == "differenza" and m["dati_min"] >= 0:
            assert m["vmin"] >= 0, f["sezione"]                       # variazioni tutte positive: la scala non inventa valori negativi


def test_didascalia_con_i_valori_della_mappa(rep):
    for f in _mappe_continue(rep):
        attesa = F.testo_valori(f["meta"], "")
        assert attesa and attesa in f["didascalia"], (f["sezione"], f["didascalia"][:160])


def test_tabella_della_scheda_coerente_con_la_mappa(rep):
    verificate = 0
    for f in _mappe_continue(rep):
        righe = _righe_valori(f["tabelle"])
        if not righe:
            assert (f["sezione"] or "").startswith("3."), f["sezione"]       # solo le mappe di sintesi della sezione 3 non hanno una tabella propria
            continue
        m = f["meta"]
        if m.get("grandezza") == "differenza":
            righe = [r for r in righe if r[0] == "Differenza" and r[1] is not None]
            assert righe, f["sezione"]
        ok = [r for r in righe if _coincide(m, r[2]) and (r[1] is None or int(r[1]) == int(m["dati_n"]))]
        assert ok, (f["sezione"], m.get("titolo"), [m[k] for k in ("dati_n", "dati_min", "dati_mediana", "dati_media", "dati_max")], righe[:4])
        verificate += 1
    assert verificate >= 60, verificate


def test_titolo_e_unita_della_legenda_corrispondono_all_indicatore(rep):
    import edh_report as R
    import edh_export as X
    import edh_labels as LB
    import edh_plain as PL
    n = 0
    titoli = [pp.text for pp in rep["doc"].paragraphs if pp.style.name == "Heading 1"]
    n_rischio = next(int(t.split(".")[0]) for t in titoli if "Criticità per l'adattamento" in t)    # la numerazione dipende dalle sezioni opzionali presenti
    for f in _mappe_continue(rep):
        m = f["meta"]
        if m.get("grandezza") == "differenza" and m.get("indicatore"):
            v = m["indicatore"]
            nomi = {R.label(v), PL.plain(R.label(v)), LB.indicator_label(v), PL.plain(LB.indicator_label(v))}
            sez = re.sub(r"^[\d.]+\s+", "", f["sezione"] or "")
            # titolo della mappa = titolo della scheda (schede per indicatore) oppure nome dell'indicatore (mappe di sintesi della sezione 3)
            assert m["titolo"].startswith(sez) or any(m["titolo"].startswith(nm) for nm in nomi), (sez, v, m["titolo"])
            u = m.get("unita") or ""
            if u:
                assert m["etichetta_legenda"].endswith(f"({u})"), (v, m["etichetta_legenda"], u)
                assert u == R.ud(X.indicator_unit(v)) or not X.indicator_unit(v), (v, u)
            assert "futuro - storico" in m["titolo"] and "futuro - storico" in m["etichetta_legenda"]
            n += 1
        elif str(m.get("colonna", "")).startswith(("R_", "dR")) and (f["sezione"] or "").startswith(f"{n_rischio}."):
            per = {"R_storico": "storico", "R_futuro": "futuro", "dR": "Variazione"}[m["colonna"]]
            assert per in m["titolo"] and "rischio" in m["etichetta_legenda"].lower(), m
            if per != "Variazione":
                assert "(0-1, adimensionale)" in m["etichetta_legenda"] and (m["vmin"], m["vmax"]) == (0, 1), m
        elif (f["sezione"] or "").startswith(f"{n_rischio + 1}."):                  # sotto-indici: punteggi 0-1
            assert m["etichetta_legenda"] == f"Punteggio {m['titolo']} (0-1, adimensionale)", m
    assert n >= 60


# ---------------------------------------------------------------------------------------------------------------- mappe a classi
def test_mappe_a_classi_legenda_solo_classi_presenti(rep):
    mcl = [f for f in rep["figure"] if f["meta"]["tipo"] == "mappa_classi"]
    assert {f["meta"]["indicatore"] for f in mcl} == {"aridity_index", "winkler_class",
                                                      "demartonne_class", "lang_class", "emberger_class", "regime_pluviometrico"}   # indici bioclimatici e mensili (sviluppo_indici)
    for f in mcl:
        m = f["meta"]
        assert m["legenda"] == "classi" and m["classi_legenda"] == m["classi_presenti"]
        assert set(m["classi_presenti"]) <= set(m["classi_tutte"])
        tab = next(t for t in f["tabelle"] if [c.text for c in t.rows[0].cells][0] == "Classe")
        con_area = [r.cells[0].text for r in tab.rows[1:] if any((_num(c.text) or 0) > 0 for c in r.cells[1:])]
        assert m["classi_presenti"] == con_area, (m["classi_presenti"], con_area)
        per = [[r.cells[0].text for r in tab.rows[1:] if (_num(r.cells[i].text) or 0) > 0] for i in (1, 2)]
        assert m["classi_per_pannello"] == per
        assert "classi presenti: " + ", ".join(m["classi_presenti"]) in f["didascalia"]


# ---------------------------------------------------------------------------------------------------------------- sfondo
def test_sfondo_esri_con_attribuzione(rep):
    mappe = [s for s in rep["salvate"] if any("Esri" in t for t in s["testi"])]
    tutte = [f for f in rep["figure"] if f["meta"]["tipo"].startswith("mappa")]
    for f in tutte:
        assert f["meta"].get("sfondo") in (F.ESRI, None) or "Esri" in str(f["meta"].get("sfondo")), f["meta"].get("sfondo")
    con_sfondo = [f for f in tutte if f["meta"].get("sfondo_ok")]
    assert len(con_sfondo) >= len(tutte) - 2
    for s in mappe:
        att = [t for t in s["testi"] if "Esri" in t]
        assert any("Tiles (C) Esri" in t or "Esri World Imagery" in t for t in att), att
        assert not any("sistema informativo geografico" in t for t in att), att        # attribuzione non tradotta da edh_plain
    nomi_png = {Path(s["path"]).name for s in mappe}
    assert len(nomi_png) >= len({Path(s["path"]).name for s in rep["salvate"] if Path(s["path"]).name.startswith(("delta_", "rischio_", "sentinel_", "classi_"))})


def test_etichette_italiane(rep):
    vietate = ("Geodetic", "latitude [", "longitude [", "R_storico", "R_futuro", "Longitude", "Latitude")
    for s in rep["salvate"]:
        for t in s["testi"]:
            assert not any(v in t for v in vietate), (s["path"], t)


# ---------------------------------------------------------------------------------------------------------------- barra di scala grafica
def _metri(et):
    v, u = et.split(" ")
    return float(v.replace(",", ".")) * (1000.0 if u == "km" else 1.0)


def test_ogni_mappa_ha_la_barra_di_scala_in_ogni_pannello(rep):
    mappe = [f for f in rep["figure"] if f["meta"]["tipo"].startswith("mappa")]
    assert len(mappe) >= 100
    tipi = {f["meta"]["tipo"] for f in mappe}
    assert {"mappa_continua", "mappa_classi", "mappa_inquadramento"} <= tipi, tipi
    for f in mappe:
        m = f["meta"]
        assert m.get("pannelli_mappa", 0) >= 1 and len(m.get("scala_grafica") or []) == m["pannelli_mappa"], (f["sezione"], m.get("titolo"))
        assert m["problemi_scala"] == 0, (f["sezione"], m.get("titolo"))
    salvate = [s for s in rep["salvate"] if s["mappe"]]
    assert len(salvate) >= len(mappe)                                     # anche i PNG di export_images (immagini/) e quelli non inseriti
    errati = [(s["path"], s["scala"][:3]) for s in salvate if s["scala"]]
    assert not errati, errati


def test_lunghezza_della_barra_uguale_alla_distanza_geodetica(rep):
    from pyproj import Geod
    g = Geod(ellps="WGS84")
    n = 0
    for f in rep["figure"]:
        for s in f["meta"].get("scala_grafica") or []:
            L = s["lunghezza_m"]
            d = g.inv(s["lon0"], s["lat"], s["lon1"], s["lat"])[2]
            assert abs(d - L) <= 0.02 * L, (f["sezione"], s)
            assert _metri(s["etichetta"]) == L and s["etichetta"].endswith((" m", " km"))
            e = 10 ** np.floor(np.log10(L) + 1e-9)
            assert any(abs(L - p * e) < 1e-6 * L for p in (1, 2, 5)), L
            assert 0.12 <= L / s["larghezza_mappa_m"] <= 0.32, (f["sezione"], L, s["larghezza_mappa_m"])
            r, a = s["riquadro_px"], s["mappa_px"]
            assert a[0] - 0.5 <= r[0] < r[2] <= a[2] + 0.5 and a[1] - 0.5 <= r[1] < r[3] <= a[3] + 0.5, (f["sezione"], r, a)
            n += 1
    assert n >= 100


def test_ogni_categoria_di_punti_ha_mappa_singola_o_riga_di_testo(rep):
    # funzioni sensibili (scuole, ospedali, strutture per anziani) e categorie di mobilita: con punti una mappa singola a larghezza utile
    # (tipo mappa_punti_categoria, sfondo, barra di scala, conteggi per zona e totale in legenda, fonte e nota sullo zero nel piede), senza punti una riga di testo
    import edh_mappe_esposizione as ME
    import edh_mobilita as MOB
    testi = [p.text for p in rep["doc"].paragraphs]
    per_cat = {f["meta"].get("categoria"): f for f in rep["figure"] if f["meta"] and f["meta"].get("tipo") == "mappa_punti_categoria"}
    attese = list(ME.CATEGORIE.items()) + list(MOB.CATEGORIE.items())
    for cat, (nome, _c) in attese:
        if cat in per_cat:
            m = per_cat[cat]["meta"]
            assert m["punti_totale"] >= 1 and m["etichetta_legenda"].startswith("Totale: ") and m["sfondo_ok"] and m["scala_grafica"], cat
            assert "non prova l'assenza" in m["fonte"] and ("ODbL" in m["fonte"] or "elenchi ufficiali" in m["fonte"]), cat
            assert per_cat[cat]["didascalia"].split(". ", 1)[1].startswith(nome + ": "), cat
        else:
            assert any(t.startswith(f"{nome}: nessun punto disponibile") for t in testi), cat
    assert {"scuola", "ospedale", "struttura_anziani", "tpl_bus", "taxi", "ricarica_osm"} <= set(per_cat)          # i dati sintetici hanno queste categorie


def test_erba_acqua_una_mappa_e_un_grafico_per_indicatore_con_legenda_e_didascalia_coerenti(rep):
    """Sezione «Copertura erbacea e corpi idrici»: per ogni indicatore una mappa su Esri (titolo e unità della legenda = etichetta e unità dell'indicatore) e un grafico a barre
    per zona; i valori della mappa coincidono con la riga della tabella dei valori d'area."""
    import edh_erba_acqua as EA
    nomi = {EA.ETICHETTE[c] for c in EA.COLONNE}
    fig = [f for f in rep["figure"] if re.sub(r"^[\d.]+\s+", "", f["sezione"] or "") in nomi]
    mappe = [f for f in fig if f["meta"].get("tipo") != "grafico"]
    grafici = [f for f in fig if f["meta"].get("tipo") == "grafico"]
    assert {f["meta"]["indicatore"] for f in mappe} == set(EA.COLONNE) and {f["meta"]["indicatore"] for f in grafici} == set(EA.COLONNE)
    for f in mappe:
        m, col = f["meta"], f["meta"]["indicatore"]
        assert m["titolo"] == EA.ETICHETTE[col] and m["etichetta_legenda"] == f"{EA.ETICHETTE[col]} ({EA.UNITA[col]})", m
        righe = [r for r in _righe_valori(f["tabelle"]) if r[0].startswith(EA.ETICHETTE[col])]
        assert righe and _coincide(m, righe[0][2]), (col, righe, m.get("dati_min"))
        assert f["didascalia"].startswith("Figura") and "su sfondo satellitare Esri World Imagery" in f["didascalia"]
    for f in grafici:
        assert f["meta"]["titolo"].startswith(EA.ETICHETTE[f["meta"]["indicatore"]]) and "per zona" in f["meta"]["titolo"]


def test_terreno_una_mappa_e_un_grafico_per_indicatore_con_dati_e_nessuna_figura_senza(rep):
    """Sezione «Quota, pendenza ed esposizione»: mappa su Esri (titolo e unità della legenda = etichetta e unità) e grafico per ogni indicatore con valori; i valori coincidono con la tabella."""
    import edh_terreno as TR
    nomi = {TR.ETICHETTE[c] for c in TR.COLONNE}
    fig = [f for f in rep["figure"] if re.sub(r"^[\d.]+\s+", "", f["sezione"] or "") in nomi]
    mappe = [f for f in fig if f["meta"].get("tipo") != "grafico"]
    grafici = [f for f in fig if f["meta"].get("tipo") == "grafico"]
    attesi = set(TR.COLONNE)
    assert {f["meta"]["indicatore"] for f in mappe} == attesi and {f["meta"]["indicatore"] for f in grafici} == attesi
    for f in mappe:
        m, col = f["meta"], f["meta"]["indicatore"]
        assert m["titolo"] == TR.ETICHETTE[col] and m["etichetta_legenda"] == f"{TR.ETICHETTE[col]} ({TR.UNITA[col]})", m
        righe = [r for r in _righe_valori(f["tabelle"]) if r[0].startswith(TR.ETICHETTE[col])]
        assert righe and _coincide(m, righe[0][2]), (col, righe, m.get("dati_min"))
        assert f["didascalia"].startswith("Figura") and "su sfondo satellitare Esri World Imagery" in f["didascalia"]
