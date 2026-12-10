# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Copertura del report: ogni indicatore ha una scheda con mappa su sfondo satellitare Esri e valori rappresentativi (min, mediana, media, max).

Il test confronta l'elenco degli indicatori calcolati (clima base e orari, Eurostat/ETCCDI, indici aggiuntivi, classi UNEP e Winkler, sotto-indici e rischio,
mobilita) con le schede del documento Word generato e FALLISCE se per un indicatore definito manca la mappa o la tabella dei valori. Dati sintetici.
Lo sfondo non si scarica: edh_export._add_basemap e sostituita da un registratore che ricorda la sorgente richiesta (deve essere sempre Esri.WorldImagery).
Provato solo con dati sintetici; con la rete le tessere Esri sono scaricate (cache in memoria per area), senza rete le mappe restano e riportano la nota.
"""
import re
import inspect
import warnings
from pathlib import Path

import geopandas as gpd
import matplotlib
import numpy as np
import xarray as xr
import pandas as pd
import pytest
from docx import Document
from docx.oxml.ns import qn

matplotlib.use("Agg")

import edh_climate as E
import edh_export as X
import edh_indici_nuovi as IN
import edh_labels as LB
import edh_mappe_esposizione as ME
import edh_mobilita as MOB
import edh_pipeline as P
import edh_report as R
import edh_report_indici_nuovi as RN
import edh_report_layout as RL
import edh_report_sottoindici as RS
import edh_report_vars as V
import edh_sentinel_analisi as SN
import edh_erba_acqua as EA
import edh_terreno as TR
from test_mobilita import nodo
from test_report import _raw
from test_rischio_sottoindici import sint_res, sint_zone

ESRI = "Esri.WorldImagery"


# ---------------------------------------------------------------- dati sintetici
def _mobilita(zones):
    c = zones.geometry.centroid
    el = []
    for i, (x, y) in enumerate(zip(c.x, c.y)):
        el.append(nodo(100 + i, {"highway": "bus_stop"}, (x, y)))
        if i % 2 == 0:
            el.append(nodo(200 + i, {"amenity": "taxi"}, (x + 0.002, y)))
        if i % 3 == 0:
            el.append(nodo(300 + i, {"amenity": "charging_station", "capacity": "2"}, (x, y + 0.002)))
    punti = MOB.parse_punti(el)
    tab = MOB.indicatori_zone(zones, punti=punti)
    return {"tab": tab, "strati": MOB.strati_mappa(punti), "meta": {"avvisi": [], "fonti": [MOB.FONTE_OSM]}, "punti": punti, "strade": None, "pun": None}


def _sentinel(zones):
    """Osservazioni satellitari sintetiche: NDVI e LST diurna disponibili, LST notturna assente (indicatore n.d. nel report)."""
    n = len(zones)
    t = pd.DataFrame({"ndvi_estivo": np.linspace(0.6, 0.25, n), "lst_giorno_c": np.linspace(34, 45, n), "lst_notte_c": np.nan}, index=pd.Index(zones["zone_id"].astype(str), name="zone_id"))
    for c in ("ndvi_giorni", "ndvi_anni", "lst_giorno_giorni", "lst_giorno_anni", "lst_notte_giorni", "lst_notte_anni"):
        t[c] = 4.0
    return {"tab": t, "serie": {}, "meta": {"stato": "ok", "avvisi": [], "fonti": ["Copernicus Sentinel-2 L2A"], "anni": [2024, 2025],
                                            "quota": {"richieste_esecuzione": 9, "pu_stimate_esecuzione": 12.5, "limiti": {"pu_mese": 10000, "richieste_mese": 10000}}}}


def _erba_acqua(zones):
    """Copertura erbacea e corpi idrici sintetici: tutti gli indicatori tranne la distanza minima (nessuna zona con acqua entro il raggio: n.d. nel report)."""
    n = len(zones)
    t = pd.DataFrame({"erba_pct": np.linspace(5, 40, n), "acqua_pct": np.linspace(0, 12, n), "acqua_dist_media_m": np.linspace(480, 120, n),
                      "acqua_dist_min_m": np.nan, "acqua_entro_raggio_pct": np.linspace(0, 80, n)}, index=pd.Index(zones["zone_id"].astype(str), name="zone_id"))
    return {"tab": t, "strati": {}, "meta": {"stato": "completo", "avvisi": [], "fonti": [EA.FONTI["erba"], EA.FONTI["acqua"]], "raggio_m": 500.0, "margine_km": 1.0,
                                             "erba": {"anno": 2024, "origine_anno": "catalogo", "dettaglio_anno": "ultimo anno nel catalogo CDSE"},
                                             "acqua": {"anno": 2024, "origine_anno": "catalogo", "dettaglio_anno": "ultimo anno nel catalogo CDSE"}}}


def _terreno(zones):
    """Terreno sintetico: quota, pendenza ed esposizione per zona; la quota esposta a sud è assente (n.d.) per verificare il ripiego senza figure."""
    n = len(zones)
    t = pd.DataFrame({"quota_media_m": np.linspace(20, 480, n), "pendenza_media_deg": np.linspace(0.5, 14, n), "esposizione_sud_pct": np.nan},
                     index=pd.Index(zones["zone_id"].astype(str), name="zone_id"))
    return {"tab": t, "strati": {}, "meta": {"stato": "completo", "avvisi": [], "fonti": [TR.FONTI["ingv"]], "margine_km": 1.0,
                                             "terreno": {"sorgente": "ingv", "risoluzione_m": 10.0, "origine": "cache", "fonte": TR.FONTI["ingv"], "fonte_dati": "TINITALY 1.1 (INGV, 10 m)"}}}


def _correzione(zones):
    """Esito sintetico della correzione di quota (quota di cella di prova): applicata, con la tabella per zona."""
    import edh_quota_serie as QS
    n = len(zones)
    qz, qc = np.linspace(20, 480, n), np.full(n, 150.0)
    tt = pd.DataFrame({"zone_id": zones["zone_id"].astype(str).values, "quota_zona_m": qz, "quota_cella_m": qc, "differenza_m": qz - qc,
                       "correzione_k": TR.correzione_temperatura_k(qz, qc).values, "n_celle": 4, "stato": "applicata"})
    return {"attiva": True, "applicata": True, "tabella": tt, "gradiente_k_km": 6.5, "ordine_qdm": QS.ordine_con_qdm(), "limiti": list(QS.LIMITI),
            "messaggio": "Correzione di quota APPLICATA (6,5 K/km): prova con quota di cella sintetica."}


@pytest.fixture(scope="module")
def ctx(tmp_path_factory):
    saved = matplotlib.rcParams.copy()
    mp = pytest.MonkeyPatch()
    chiamate = []

    def _spia(ax, crs=4326, source=X.DEFAULT_BASEMAP):
        chiamate.append(source)
        return True
    mp.setattr(X, "_add_basemap", _spia)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            r, n = sint_res()
            z = sint_zone()
            rh, rf = _raw(2008, 2013, 0.0, 1), _raw(2030, 2035, 3.0, 2)
            ih, if_ = E.compute_indicators(rh), E.compute_indicators(rf)
            clim = {"raw_h": rh, "raw_f": rf, "ind_h": ih, "ind_f": if_, "delta": if_.mean("year") - ih.mean("year"), "mask": None, "windows": ((2008, 2013), (2030, 2035))}
            res = IN.indici_nuovi_da_clim(clim, lancet_min_giorni=3)
            multi = P.run_risk_multi(z, r, n, pesi_metodo="uguali", with_sensitivity=True, sens_n=20)
            mob = _mobilita(z)
            sat = _sentinel(z)
            ea = _erba_acqua(z)
            te = _terreno(z)
            d = tmp_path_factory.mktemp("copertura")
            out = {"zones": TR.aggiungi_a_zone(EA.aggiungi_a_zone(SN.aggiungi_a_zone(z, sat["tab"]), ea["tab"]), te["tab"]), "climate": clim, "risk": multi}
            png = d / "png"
            p = RL.build_report(out, d / "report.docx", location="Test", basemap=True, basemap_source=ESRI, png_dir=png, png_dpi=50,
                                indici_nuovi=res, mobilita=mob, sentinel=sat, erba_acqua=ea, terreno=te, correzione_quota=_correzione(z), sottoindici="auto")
    finally:
        mp.undo()
        matplotlib.rcParams.update(saved)
        import matplotlib.pyplot as plt
        plt.close("all")
    return dict(out=out, res=res, multi=multi, mob=mob, sat=sat, ea=ea, doc=Document(p), png=png, chiamate=chiamate, dir=d)


# ---------------------------------------------------------------- lettura del documento
def _sezioni(doc):
    """[(titolo senza numero, livello, n. immagini, [intestazioni di tabella], testo)] in ordine di documento."""
    out, cur = [], None
    for el in doc.element.body.iterchildren():
        if el.tag == qn("w:p"):
            stile = el.find(qn("w:pPr") + "/" + qn("w:pStyle"))
            sid = stile.get(qn("w:val")) if stile is not None else ""
            testo = "".join(t.text or "" for t in el.iter(qn("w:t")))
            if sid.startswith("Heading") and sid[7:].strip().isdigit():
                tit = testo.split(" ", 1)[1] if testo.split(" ", 1)[0].replace(".", "").isdigit() and " " in testo else testo
                cur = {"titolo": tit, "livello": int(sid[7:]), "img": 0, "tabelle": [], "testo": []}
                out.append(cur)
            elif cur is not None:
                cur["img"] += len(list(el.iter(qn("a:blip"))))
                cur["testo"].append(testo)
        elif el.tag == qn("w:tbl") and cur is not None:
            righe = el.findall(qn("w:tr"))
            if righe:
                cur["tabelle"].append([("".join(t.text or "" for t in c.iter(qn("w:t")))).strip() for c in righe[0].findall(qn("w:tc"))])
    return out


def _trova(sezioni, etichetta, livello=2):
    c = [s for s in sezioni if s["livello"] >= livello and s["titolo"] == etichetta]
    assert c, f"nessuna scheda con titolo «{etichetta}» nel report"
    return c[0]


def _valori_ok(s):
    """Una tabella tra celle: Celle, Mediana, Media e (Min e Max oppure, per le percentuali su percentile, il 1° e 3° quartile)."""
    for h in s["tabelle"]:
        if "Celle" in h and "Mediana" in h and "Media" in h and ({"Min", "Max"} <= set(h) or {"1° quartile", "3° quartile"} <= set(h)):
            return True
    return False


def _definito(clim, v):
    (h0, h1), (f0, f1) = clim["windows"]
    d = clim["ind_f"][v].sel(year=slice(f0, f1)).mean("year") - clim["ind_h"][v].sel(year=slice(h0, h1)).mean("year")
    return bool(np.isfinite(d.values).any())


# ---------------------------------------------------------------- elenchi attesi
def _attesi(ctx):
    clim, res = ctx["out"]["climate"], ctx["res"]
    base = [v for v in clim["ind_h"].data_vars if "year" in clim["ind_h"][v].dims and "latitude" in clim["ind_h"][v].dims and v in clim["ind_f"].data_vars]
    orari = list(V.HOURLY)
    nuovi = [v for v in RN.ORDINE if v in res["ind_h"].data_vars and RN.TIPO.get(v) not in (None, "classe")]
    classi = [v for v, ok in (("winkler_class", "GDD_winkler" in res["ind_h"].data_vars), ("aridity_class", {"cwb", "aridity_index"} & set(res["ind_h"].data_vars))) if ok]
    return base, orari, nuovi, classi


def test_l_elenco_atteso_non_e_vuoto(ctx):
    base, orari, nuovi, classi = _attesi(ctx)
    assert len(base) >= 20 and len(orari) == 4 and len(nuovi) >= 20 and classi == ["winkler_class", "aridity_class"]
    assert {"HDD_eurostat", "CDD_eurostat", "prcptot_etccdi"} <= set(base) and {"TX90p", "EHF_max", "lancet_giorni"} <= set(nuovi)


def test_ogni_indicatore_base_e_orario_ha_mappa_e_valori(ctx):
    sez = _sezioni(ctx["doc"])
    base, orari, nuovi, _ = _attesi(ctx)
    mancanti = []
    for v in [v for v in base if v not in nuovi] + orari:
        s = _trova(sez, V.HOURLY.get(v) or R.label(v))
        if v in base and not _definito(ctx["out"]["climate"], v):
            assert any("non definito" in t for t in s["testo"]), v
            continue
        if s["img"] < 1:
            mancanti.append(f"{v}: mappa")
        if not _valori_ok(s):
            mancanti.append(f"{v}: valori tra celle")
    assert not mancanti, mancanti


def test_ogni_indice_aggiuntivo_ha_mappa_e_valori(ctx):
    sez = _sezioni(ctx["doc"])
    _, _, nuovi, classi = _attesi(ctx)
    mancanti = []
    for v in nuovi:
        s = _trova(sez, R.label(v))
        if not _definito(RN.clim_nuovi(ctx["out"]["climate"], ctx["res"]), v):
            assert any("non definito" in t for t in s["testo"]), v
            continue
        if s["img"] < 1:
            mancanti.append(f"{v}: mappa")
        if not _valori_ok(s):
            mancanti.append(f"{v}: valori tra celle")
    for v in classi:
        s = _trova(sez, IN.NOMI_BREVI.get(v) or LB.indicator_label(v))
        if s["img"] < 1:
            mancanti.append(f"{v}: mappa")
        if not _valori_ok(s):
            mancanti.append(f"{v}: valori tra celle")
    assert not mancanti, mancanti


def test_rischio_e_sottoindici_con_mappe_e_valori_d_area(ctx):
    sez, doc = _sezioni(ctx["doc"]), ctx["doc"]
    ris = _trova(sez, "Rischio per zona: analisi finale", 1)
    assert ris["img"] >= 3 and any("Mediana" in h and "Media" in h and "Min" in h and "Max" in h for h in ris["tabelle"])      # R storico, futuro e variazione
    si = next(s for s in sez if s["livello"] == 1 and s["titolo"].startswith("Rischio per sotto-indice"))
    attese = RS.colonne_mappa(ctx["multi"]["risk"])
    assert len(attese) >= 10
    testo = "\n".join(p.text for p in doc.paragraphs)
    for col, titolo, nome in attese:
        assert (ctx["png"] / "sottoindici" / nome).exists() and (ctx["png"] / "sottoindici" / nome).stat().st_size > 1000, nome
        assert re.search(re.escape(titolo) + r"(, valori mostrati tra [^.]*)?\.", testo), titolo      # didascalia: titolo + valori della mappa
    # valori d'area (min, mediana, media, max tra le zone) per ogni periodo
    cont = [s for s in sez if s["livello"] == 2 and "Tabella per zona" in s["titolo"]]
    assert len(cont) == 2 and si["img"] == 0
    sintesi = [h for s in sez for h in s["tabelle"] if h[:2] == ["Voce", "Zone"] and "Mediana" in h and "Min" in h and "Max" in h]
    assert len(sintesi) >= 3          # sotto-indici: storico e futuro; rischio


def test_mobilita_mappa_poi_e_valori_di_sintesi(ctx):
    sez = _sezioni(ctx["doc"])
    m = next(s for s in sez if s["livello"] == 1 and "Accessibilita e mobilita" in s["titolo"])
    n_cat = int(ctx["mob"]["strati"]["categoria"].nunique())
    assert m["img"] == 1 + n_cat                                  # panoramica combinata + una mappa per categoria con punti
    assert any(h[:2] == ["Indicatore", "Zone con dato"] and "Mediana" in h and "Max" in h for h in m["tabelle"])       # conteggi, distanze, coperture
    assert any(h[:2] == ["Categoria", "Punti"] for h in m["tabelle"])                                                       # conteggi per categoria
    celle = " ".join(c.text for t in ctx["doc"].tables for row in t.rows for c in row.cells)
    assert "Distanza del centro della zona" in celle and "Fermate" in celle                                                # distanze e conteggi
    assert (ctx["png"] / "mobilita_poi.png").stat().st_size > 1000
    testo = "\n".join(p.text for p in ctx["doc"].paragraphs)
    assert "Punti di mobilita per categoria su sfondo satellitare Esri World Imagery" in testo


def test_ogni_categoria_di_mobilita_ha_mappa_o_riga_di_testo(ctx):
    # ogni categoria di edh_mobilita.CATEGORIE: con punti una mappa singola (poi_<categoria>.png, didascalia), senza punti una riga di testo
    sez = _sezioni(ctx["doc"])
    m = next(s for s in sez if s["livello"] == 1 and "Accessibilita e mobilita" in s["titolo"])
    presenti = set(ctx["mob"]["strati"]["categoria"])
    for cat, (nome, _c) in MOB.CATEGORIE.items():
        if cat in presenti:
            assert (ctx["png"] / f"poi_{cat}.png").stat().st_size > 1000, cat
            assert any(t.startswith("Figura") and f". {nome}: " in t for t in m["testo"]), cat
        else:
            assert not (ctx["png"] / f"poi_{cat}.png").exists(), cat
            assert any(t.startswith(f"{nome}: nessun punto disponibile") and "non prova l'assenza" in t for t in m["testo"]), cat


def test_osservazioni_satellitari_con_mappa_esri_e_valori_d_area(ctx):
    """Ogni indicatore satellitare disponibile ha mappa (PNG nella sezione) e tabella Voce/Zone/Min/Mediana/Media/Max; quello senza dati e dichiarato n.d.
    Per indicatori a livello di zona la colonna del conteggio si chiama «Zone» invece di «Celle»."""
    sez = _sezioni(ctx["doc"])
    zz = ctx["out"]["zones"]
    disp = SN.disponibili(zz)
    assert {"sat_ndvi_estivo", "sat_verde_ndvi_pct", "sat_lst_giorno_c", "sat_suhi_giorno_k"} <= set(disp) and not {"sat_lst_notte_c", "sat_suhi_notte_k"} & set(disp)
    assert any(s["livello"] == 1 and "Osservazioni satellitari" in s["titolo"] for s in sez)
    mancanti = []
    for col in SN.COLONNE:
        s = _trova(sez, SN.ETICHETTE[col])
        if col in disp:
            if s["img"] < 1:
                mancanti.append(f"{col}: mappa")
            if not any(h[:2] == ["Voce", "Zone"] and {"Min", "Mediana", "Media", "Max"} <= set(h) for h in s["tabelle"]):
                mancanti.append(f"{col}: valori d'area")
            assert (ctx["png"] / f"sentinel_{col[4:]}.png").stat().st_size > 1000, col
        else:
            assert s["img"] == 0 and any("n.d." in t for t in s["testo"]), col
            assert not (ctx["png"] / f"sentinel_{col[4:]}.png").exists()
    assert not mancanti, mancanti
    testo = "\n".join(p.text for p in ctx["doc"].paragraphs)
    assert "Esri World Imagery" in testo and "9" in testo and "Processing Unit stimate" in testo
    for tok in ("TOKEN", "secret", "CLIENT_SECRET"):
        assert tok not in testo


def test_terreno_con_tabella_grafico_mappa_esri_e_didascalie_coerenti(ctx):
    """Quota e pendenza: descrizione, tabella dei valori d'area, grafico e mappa su Esri; la quota esposta a sud senza dati è n.d. senza figure e senza zero sostitutivo."""
    sez = _sezioni(ctx["doc"])
    zz = ctx["out"]["zones"]
    assert any(s["livello"] == 1 and s["titolo"] == "Quota, pendenza ed esposizione" for s in sez)
    assert set(TR.disponibili(zz)) == {"quota_media_m", "pendenza_media_deg"}
    for col in TR.COLONNE:
        s = _trova(sez, TR.ETICHETTE[col])
        base = TR.NOME_FILE[col]
        if col in TR.disponibili(zz):
            assert s["img"] >= 2, col
            assert any(h[:2] == ["Voce", "Zone"] and {"Min", "Mediana", "Media", "Max"} <= set(h) for h in s["tabelle"]), col
            assert (ctx["png"] / base).stat().st_size > 1000 and (ctx["png"] / base.replace(".png", "_barre.png")).stat().st_size > 1000, col
            assert any(t.startswith("Figura") and f". {TR.ETICHETTE[col]} su sfondo satellitare Esri World Imagery" in t for t in s["testo"]), col
        else:
            assert s["img"] == 0 and any("n.d." in t for t in s["testo"]), col
            assert not (ctx["png"] / base).exists()
    testo = " ".join(p.text for p in ctx["doc"].paragraphs)
    assert "Terreno: TINITALY 1.1" in testo and "Sky View Factor" in testo and "5 gradi" in testo


def test_terreno_correzione_di_quota_con_tabella_per_zona_nel_report(ctx):
    """Sottosezione della correzione di quota: messaggio e tabella per zona con quota zona, quota cella, differenza e correzione in K."""
    sez = _sezioni(ctx["doc"])
    s = _trova(sez, "Correzione di quota (temperatura e punto di rugiada)")
    assert s["livello"] == 2 and any("APPLICATA" in t for t in s["testo"])
    h = [t for t in s["tabelle"] if t[:1] == ["Zona"]]
    assert h and h[0] == ["Zona", "Quota zona (m)", "Quota cella (m)", "Differenza (m)", "Correzione (K)", "Celle", "Stato"]
    testo = " ".join(s["testo"])
    assert "punto di rugiada" in testo and "dopo la QDM" in testo.replace("DOPO", "dopo") or "QDM" in testo
    assert "inversioni" in testo


def test_erba_e_acqua_con_tabella_grafico_mappa_esri_e_didascalie_coerenti(ctx):
    """Per ogni indicatore: descrizione, tabella Voce/Zone/Min/Mediana/Media/Max, grafico a barre per zona e mappa su Esri (PNG separati); distanza minima senza dati: n.d. senza figure."""
    import re
    sez = _sezioni(ctx["doc"])
    zz = ctx["out"]["zones"]
    disp = EA.disponibili(zz)
    assert set(disp) == set(EA.COLONNE) - {"acqua_dist_min_m"}
    assert any(s["livello"] == 1 and s["titolo"] == "Copertura erbacea e corpi idrici" for s in sez)
    mancanti = []
    for col in EA.COLONNE:
        s = _trova(sez, EA.ETICHETTE[col])
        base = EA.NOME_FILE[col]
        if col in disp:
            if s["img"] < 2:
                mancanti.append(f"{col}: grafico e mappa")
            if not any(h[:2] == ["Voce", "Zone"] and {"Min", "Mediana", "Media", "Max"} <= set(h) for h in s["tabelle"]):
                mancanti.append(f"{col}: valori d'area")
            assert (ctx["png"] / base).stat().st_size > 1000 and (ctx["png"] / base.replace(".png", "_barre.png")).stat().st_size > 1000, col
            assert any(t.startswith("Figura") and f". {EA.ETICHETTE[col]} su sfondo satellitare Esri World Imagery" in t for t in s["testo"]), col
        else:
            assert s["img"] == 0 and any("n.d." in t for t in s["testo"]), col
            assert not (ctx["png"] / base).exists()
    assert not mancanti, mancanti
    testo = "\n".join(p.text for p in ctx["doc"].paragraphs)
    assert "Bowler" in testo and "Völker" in testo and "scelta di progetto" in testo and "non entrano nel rischio" in testo.replace("\n", " ")
    # la didascalia della mappa riporta gli stessi valori (minimo e massimo) della tabella, con due decimali
    v = pd.to_numeric(zz["erba_pct"], errors="coerce")
    didascalie = [p.text for p in ctx["doc"].paragraphs if p.text.startswith("Figura") and "Copertura erbacea su sfondo" in p.text]
    assert didascalie and f"{v.min():.2f}".replace(".", ",") in didascalie[0] and f"{v.max():.2f}".replace(".", ",") in didascalie[0]


def test_ogni_mappa_del_report_chiede_lo_sfondo_esri(ctx):
    # tutte le richieste di sfondo fatte durante la generazione del report sono Esri World Imagery; le mappe sono tante (base, indici, classi, rischio, sotto-indici, mobilita)
    assert set(ctx["chiamate"]) == {ESRI}
    base, orari, nuovi, classi = _attesi(ctx)
    n_attese = len([v for v in base if _definito(ctx["out"]["climate"], v)]) + len(classi) * 2 + len(RS.colonne_mappa(ctx["multi"]["risk"])) + 1 + 3 + len(SN.disponibili(ctx["out"]["zones"])) + len(EA.disponibili(ctx["out"]["zones"]))
    assert len(ctx["chiamate"]) >= n_attese


# ---------------------------------------------------------------- esposizione, predefiniti e fallback senza rete
def test_esposizione_png_con_sfondo_esri(tmp_path, monkeypatch):
    chiamate = []
    monkeypatch.setattr(X, "_add_basemap", lambda ax, crs=4326, source="": chiamate.append(source) or True)
    z = sint_zone()
    ist = gpd.GeoDataFrame({"densita_ab_km2": [1.0, 2.0], "anziani_pct": [10.0, 20.0], "pop_tot": [5, 6]}, geometry=list(z.geometry[:2]), crs=4326)
    st = {"zone": z, "istat": ist}
    p = ME.png_tema(st, "densita", tmp_path / "e.png", dpi=50)
    assert p.exists() and chiamate == [ESRI]                               # una mappa per tema, con lo sfondo
    chiamate.clear()
    ME.png_tema(st, "densita", tmp_path / "n.png", dpi=50, basemap=False)
    assert chiamate == []


def test_senza_rete_le_mappe_restano_con_la_nota(tmp_path, ctx):
    # conftest: contextily.bounds2img fallisce subito come senza rete; nessuna mappa si perde e l'avviso e visibile
    z = sint_zone()
    ist = gpd.GeoDataFrame({"densita_ab_km2": [1.0, 2.0], "anziani_pct": [10.0, 20.0], "pop_tot": [5, 6]}, geometry=list(z.geometry[:2]), crs=4326)
    with pytest.warns(UserWarning, match="Sfondo cartografico non disponibile"):
        pe = ME.png_tema({"zone": z, "istat": ist}, "densita", tmp_path / "e.png", dpi=50)
        pm = MOB.mappa_png(ctx["mob"], z, tmp_path / "m.png", dpi=50)
    assert pe.stat().st_size > 1000 and pm.stat().st_size > 1000
    assert "non disponibile" in X.NOTA_SENZA_SFONDO


def test_predefinito_sfondo_attivo_in_tutte_le_funzioni_di_mappa():
    for f in (X.static_map, X.static_risk_map, X.export_images, RS.mappe, RN.schede, V.variable_cards, R.delta_map_png, ME.png_tema, MOB.mappa_png, RN._mappa_classi_png):
        assert inspect.signature(f).parameters["basemap"].default is True, f.__name__
    for f in (X.static_map, X.static_risk_map, X.export_images, RS.mappe, RN.schede, V.variable_cards, R.delta_map_png, ME.png_tema, MOB.mappa_png):
        assert inspect.signature(f).parameters["basemap_source"].default == ESRI, f.__name__
