# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Schede per variabile del report: per ogni indicatore annuale e variabile oraria dell'area produce tabella (min, max, mediana, media, dev. std.),
mappa e grafico di andamento. Riusa senza rigenerarli i PNG gia prodotti da edh_export.export_images (delta_<var>.png, serie_<var>.png in images_dir)
e accetta screenshot GIS forniti dall'utente (screens={var: percorso}). Cio che manca viene generato con le stesse funzioni dell'elaborazione
(edh_export.static_map con sfondo, per esempio satellitare "Esri.WorldImagery", ed E.plot_annual). Le variabili orarie non hanno un grafico
preesistente: ciclo mensile generato qui. Lo sfondo (contextily) richiede internet; se manca, mappa senza sfondo. Non provato con dati EDH reali.
"""
import re
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt
import edh_climate as E
import edh_raw as RAW
import edh_excel as X
import edh_export as IX
import edh_report as R
import edh_figure as F
import edh_nd as ND
import edh_descrizioni as DD
from edh_indici_nuovi import DESCRIZIONI as _DESCR_NUOVI, NOMI_BREVI as _NOMI_NUOVI

HOURLY = {"t2m_c": "Temperatura oraria", "rh": "Umidità relativa", "wind10": "Velocità del vento a 10 m", "pr_mm_h": "Precipitazione oraria"}
RAIN = ("prcptot", "prcptot_etccdi", "rx1day", "rx5day", "pr_mm_h", "wet_days", "heavy_rain_days", "cdd_dry",
        "R10mm", "SDII", "CWD", "R95pTOT", "R99pTOT")
MESI = ["Gen", "Feb", "Mar", "Apr", "Mag", "Giu", "Lug", "Ago", "Set", "Ott", "Nov", "Dic"]
DESCR = {"tmean": "Media annua della temperatura a 2 m.", "TXx": "Valore massimo annuo della temperatura massima giornaliera.", "TNn": "Valore minimo annuo della temperatura minima giornaliera.",
         "summer_days": "Giorni all'anno con temperatura massima superiore a 25 °C.", "hot_days": "Giorni all'anno con temperatura massima superiore a 30 °C.",
         "very_hot_days": "Giorni all'anno con temperatura massima superiore a 35 °C.", "tropical_nights": "Notti all'anno con temperatura minima superiore a 20 °C.",
         "frost_days": "Giorni all'anno con temperatura minima inferiore a 0 °C.", "heatwave_days": "Giorni all'anno inclusi in ondate di calore.",
         "HDD": "Gradi-giorno di riscaldamento (base 18 °C).", "CDD": "Gradi-giorno di raffrescamento (base 24 °C).", "prcptot": "Precipitazione totale annua (tutti i giorni).",
         "HDD_eurostat": "Gradi-giorno di riscaldamento secondo Eurostat: somma di (18 °C − Tmedia) nei soli giorni con Tmedia ≤ 15 °C.",
         "CDD_eurostat": "Gradi-giorno di raffrescamento secondo Eurostat: somma di (Tmedia − 21 °C) nei soli giorni con Tmedia ≥ 24 °C.",
         "prcptot_etccdi": "Precipitazione totale annua dei soli giorni con almeno 1 mm (PRCPTOT ETCCDI).",
         "rx1day": "Massima precipitazione giornaliera dell'anno.", "rx5day": "Massima precipitazione cumulata su 5 giorni nell'anno.",
         "t2m_c": "Serie oraria della temperatura a 2 m (media d'area).", "rh": "Serie oraria dell'umidità relativa (media d'area).",
         "wind10": "Serie oraria della velocità del vento a 10 m (media d'area).", "pr_mm_h": "Serie oraria dell'intensità di precipitazione (media d'area)."}
DESCR.update(_DESCR_NUOVI)   # nuovi indici giornalieri (edh_indici_nuovi, Fase C)
DESCR.update({"aridity_class": "Classe UNEP di aridità (iperarido, arido, semiarido, subumido secco, umido) calcolata sul rapporto P/ET0 delle medie di finestra di ogni cella."})
for _k, _v in _NOMI_NUOVI.items():
    R.LABELS.setdefault(_k, _v)   # nomi brevi nelle schede e nei grafici; non tocca gli indicatori esistenti


def _slug(v):
    return re.sub(r"[^A-Za-z0-9_.-]", "_", v)


def _m(da, mask):
    return da.where(mask > 0.5) if mask is not None else da


def _existing(images_dir, name):
    if images_dir is None:
        return None
    p = Path(images_dir) / name
    return p if p.exists() and p.stat().st_size > 0 else None


def _annual(clim, v):
    mask, res = clim.get("mask"), {}
    for k, key, w in (("h", "ind_h", clim["windows"][0]), ("f", "ind_f", clim["windows"][1])):
        ds = clim[key]; da = _m(ds[v], mask)
        am = E.area_mean(ds[[v]], mask)[v]
        if "site" in am.dims:
            am = am.isel(site=0)
        sp = "latitude" in da.dims
        res[k] = dict(x=ds["year"].values, mean=am.values.astype(float), window=w,
                      map=da.sel(year=slice(*w)).mean("year").transpose("latitude", "longitude") if sp else None)
        res[k]["series"] = pd.Series(res[k]["mean"], index=res[k]["x"]).loc[w[0]:w[1]]
        if sp:   # 5° e 95° percentile tra le celle di ogni anno (pesati cos lat): fascia dei piccoli multipli degli andamenti
            res[k]["p05"], res[k]["p95"] = percentili_annui(da)
    return res


def percentili_annui(da, q=(0.05, 0.95)):
    """Per ogni anno di `da` (year, latitude, longitude; NaN fuori maschera) i quantili q tra le celle, pesati con cos(latitudine) come le tabelle tra le celle.
    Ritorna una tupla di array (uno per quantile, lunghi quanto gli anni); NaN negli anni senza celle valide."""
    import edh_pesature as P
    a = da.transpose("year", "latitude", "longitude")
    v = np.asarray(a.values, dtype=float)
    w = np.broadcast_to(np.cos(np.deg2rad(a["latitude"].values))[:, None], v.shape[1:])
    return tuple(np.array([P.quantile_pesato(v[i], w, qq) for i in range(v.shape[0])]) for qq in q)


def _hourly(clim, v):
    mask, res = clim.get("mask"), {}
    for k, key, w in (("h", "raw_h", clim["windows"][0]), ("f", "raw_f", clim["windows"][1])):
        da = _m(RAW.serie_variabile(clim[key], v, w), mask)    # Dataset in RAM: sel(finestra) + derive come prima; RawAnnuale: un anno alla volta, solo la variabile v
        am = E.area_mean(da.to_dataset(name=v), mask)[v]
        mon = da.groupby("time.month").mean("time")
        res[k] = dict(x=np.arange(1, 13), mean=am.groupby("time.month").mean().values.astype(float), window=w,
                      lo=mon.min(("latitude", "longitude")).values, hi=mon.max(("latitude", "longitude")).values,
                      map=da.mean("time").transpose("latitude", "longitude"), series=pd.Series(am.values.astype(float)))
    return res


def _make_map(c, path, zones, basemap, basemap_source, dpi):
    """Mappa futuro - storico per cella (stessa mappa mascherata della riga «Differenza» della tabella tra le celle): edh_export.mappa_differenza."""
    dl = (c["d"]["f"]["map"] - c["d"]["h"]["map"]).rename(c["var"])
    fig, _ = IX.mappa_differenza(dl, zones, c["label"], c["unit_d"], path=path, basemap=basemap, basemap_source=basemap_source, dpi=dpi,
                                 pioggia=c["var"] in RAIN, var=c["var"])
    plt.close(fig)


def _make_month_plot(c, path, dpi):
    """Ciclo mensile storico e futuro (media d'area e fascia min-max tra le celle): figura A4 a piena larghezza, legenda sotto l'asse."""
    import edh_figure as F
    fig, ax = F.figura_grafico(dpi=dpi)
    for k, col, nm in (("h", "tab:blue", "storico"), ("f", "tab:red", "futuro")):
        d = c["d"][k]
        ax.fill_between(d["x"], d["lo"], d["hi"], color=col, alpha=0.15, label=f"{nm}: min-max tra celle")
        ax.plot(d["x"], d["mean"], color=col, marker="o", ms=3, label=f"{nm}: media d'area")
    ax.set_xticks(range(1, 13)); ax.set_xticklabels(MESI); ax.set_xlabel("Mese (media del periodo)")
    ax.set_ylabel(f"{c['label']} ({c['unit_d']})" if c["unit_d"] else c["label"]); ax.grid(alpha=0.3); ax.legend()
    ax.set_title(f"{c['label']}: ciclo mensile")
    F.stile_grafico(ax, assi_numerici="y")
    F.salva(fig, path, dpi, dict(tipo="grafico", indicatore=c["var"], titolo=f"{c['label']}: ciclo mensile", unita=c["unit_d"]))


def _riusabile(p, valori, nome=None):
    """Il PNG delta_<var>.png dell'elaborazione si riusa solo se mostra gli stessi valori della riga «Differenza» della tabella tra le celle
    (stessa maschera e stessa scala ridisegnata): metadati edh_figure con lo stesso numero di celle e minimo, mediana, media e massimo uguali
    (tolleranza 0,5% dell'intervallo min-max) e titolo che inizia con il nome dell'indicatore usato nella scheda."""
    import edh_figure as F
    if p is None:
        return None
    try:
        m = F.leggi_meta(p)
    except Exception:
        m = None
    if not m or valori is None or m.get("dati_min") is None:
        return None
    if nome and not str(m.get("titolo", "")).startswith(str(nome)):
        return None                    # titolo della mappa diverso dal nome dell'indicatore nella scheda: si rigenera con lo stesso nome
    r = valori[valori["Periodo"] == "Differenza"].iloc[0]
    rif = [r["Min"], r["Mediana"], r["Media"], r["Max"]]
    got = [m.get("dati_min"), m.get("dati_mediana"), m.get("dati_media"), m.get("dati_max")]
    if "Celle" in r.index and m.get("dati_n") is not None and int(m["dati_n"]) != int(r["Celle"]):
        return None                    # stessa scala ma celle diverse (per esempio PNG senza la maschera dell'area): si rigenera
    tol = 0.005 * abs(float(r["Max"]) - float(r["Min"])) + 1e-9 * max(abs(float(r["Max"])), 1.0)
    return p if all(g is not None and np.isfinite(a) and abs(float(g) - float(a)) <= tol for a, g in zip(rif, got)) else None


ETICHETTA_VARIAZIONE = "Variazione delle statistiche (futuro − storico)"
NOTA_VARIAZIONE = ("La riga «Variazione delle statistiche» è la differenza tra statistiche omologhe (per esempio massimo futuro meno massimo storico, mediana futura meno mediana storica): "
                   "non descrive una serie di differenze, quindi il suo minimo può risultare maggiore del suo massimo. Per la distribuzione delle differenze tra le celle si veda la riga «Differenza» della tabella tra le celle.")


def nota_variazione(doc, pt=8):
    """Nota esplicativa sotto la tabella delle statistiche temporali (Storico, Futuro, Variazione delle statistiche)."""
    p = doc.add_paragraph(NOTA_VARIAZIONE)
    p.runs[0].font.size = Pt(pt)
    return p


def valori_celle(mh, mf):
    """Valori rappresentativi tra le celle: DataFrame (Periodo, Celle, Min, P5, Mediana, Media, P95, Max) per storico, futuro e differenza futuro - storico.
    P5 e P95 (5° e 95° percentile), mediana e media sono pesati con cos(latitudine) (edh_report_indici_nuovi.statistiche_spaziali). None se manca la griglia."""
    if mh is None or mf is None:
        return None
    import edh_report_indici_nuovi as RN
    import edh_pesature as P
    rows = []
    for nome, m in (("Storico", mh), ("Futuro", mf), ("Differenza", mf - mh)):
        s = RN.statistiche_spaziali(m)
        mm = m.transpose("latitude", "longitude")
        v, w = mm.values.astype(float), RN._pesi(mm)
        rows.append([nome, s["n"], s["minimo"], P.quantile_pesato(v, w, 0.05), s["mediana"], s["media"], P.quantile_pesato(v, w, 0.95), s["massimo"]])
    return pd.DataFrame(rows, columns=["Periodo", "Celle", "Min", "P5", "Mediana", "Media", "P95", "Max"])


def _card(clim, v, kind, zones, outdir, images_dir, reuse, basemap, basemap_source, screens, dpi):
    d = _annual(clim, v) if kind == "annuale" else _hourly(clim, v)
    unit = X.indicator_unit(v) if kind == "annuale" else X.HOURLY_UNITS.get(v, "")
    c = dict(var=v, kind=kind, label=HOURLY.get(v) or R.label(v), unit=unit, unit_d=R.ud(unit), d=d)
    sh, sf = d["h"]["series"], d["f"]["series"]
    stats = (pd.Series.min, pd.Series.max, pd.Series.median, pd.Series.mean, pd.Series.std)
    rows = [[f"Storico {d['h']['window'][0]}-{d['h']['window'][1]}"] + [s(sh) for s in stats], [f"Futuro {d['f']['window'][0]}-{d['f']['window'][1]}"] + [s(sf) for s in stats]]
    rows.append([ETICHETTA_VARIAZIONE] + [rows[1][i] - rows[0][i] for i in range(1, 5)] + [np.nan])
    c["table"] = pd.DataFrame(rows, columns=["Periodo", "Min", "Max", "Mediana", "Media", "Dev. std."])
    c["valori"] = valori_celle(d["h"]["map"], d["f"]["map"])      # min, mediana, media e massimo tra le celle (None senza griglia)
    dm = float(sf.mean() - sh.mean()); pct = 100 * dm / sh.mean() if unit not in X.NO_PCT_UNITS and abs(sh.mean()) > 1e-12 else np.nan
    _nd_pct = ND.testo_var_pct(pct, float(sh.mean()), unit)
    t = f"Media d'area {R.fnum(sh.mean())} → {R.fnum(sf.mean())} {c['unit_d']} (variazione {dm:+.1f}".replace(".", ",") + (f"; variazione percentuale {_nd_pct})" if _nd_pct in (ND.ND_STORICO_ZERO, ND.ND_BASE_PICCOLA) else (f", {R.pct_txt(pct)})" if np.isfinite(pct) else ")"))
    dl = (d["f"]["map"] - d["h"]["map"]).values if d["h"]["map"] is not None else None
    con_valori = dl is not None and bool(np.isfinite(dl).any())   # mappa tutta NaN (indice non definito nell'area): niente mappa né intervallo
    if con_valori:
        t += f". Tra le celle la variazione va da {R.fnum(np.nanmin(dl))} a {R.fnum(np.nanmax(dl))}"
    elif dl is not None:
        t += ". Indice non definito in nessuna cella (valori mancanti)"
    if kind == "annuale" and np.isfinite(sh.std()) and abs(dm) < sh.std():
        t += ". Variazione entro la variabilità interannua storica: da interpretare con cautela"
    c["text"] = t + "."
    c["map_png"] = c["series_png"] = None; c["map_src"] = c["series_src"] = ""
    out = Path(outdir) if outdir is not None else None
    if screens and v in screens and Path(screens[v]).exists():
        c["map_png"], c["map_src"] = Path(screens[v]), "screenshot GIS fornito"
    elif reuse and kind == "annuale" and _riusabile(_existing(images_dir, f"delta_{v}.png"), c["valori"], c["label"]):
        c["map_png"], c["map_src"] = _existing(images_dir, f"delta_{v}.png"), "riusata dall'elaborazione"
    elif out is not None and con_valori:
        out.mkdir(parents=True, exist_ok=True); c["map_png"], c["map_src"] = out / f"delta_{_slug(v)}.png", "generata"
        _make_map(c, c["map_png"], zones, basemap, basemap_source, dpi)
    if reuse and kind == "annuale" and _existing(images_dir, f"serie_{v}.png"):
        c["series_png"], c["series_src"] = _existing(images_dir, f"serie_{v}.png"), "riusato dall'elaborazione"
    elif out is not None:
        out.mkdir(parents=True, exist_ok=True)
        if kind == "annuale":
            ax = E.plot_annual(clim["ind_h"], clim["ind_f"], v, unit=c["unit_d"], mask=clim.get("mask"))
            c["series_png"] = IX.salva_grafico(ax, out / f"serie_{_slug(v)}.png", dpi, dict(tipo="grafico", indicatore=v, unita=c["unit_d"])); plt.close(ax.figure)
        else:
            c["series_png"] = out / f"ciclo_mensile_{_slug(v)}.png"; _make_month_plot(c, c["series_png"], dpi)
        c["series_src"] = "generato"
    return c


def variable_cards(clim, zones=None, variables=None, outdir="report_png", images_dir=None, reuse=True, basemap=True,
                   basemap_source="Esri.WorldImagery", screens=None, dpi=170, include_hourly=True):
    """Lista di schede (dict) con tabella, testo e PNG (mappa e andamento) per ogni variabile dell'area. images_dir: cartella 'immagini' di export_images."""
    ind_h, ind_f = clim["ind_h"], clim["ind_f"]
    ann = [v for v in ind_h.data_vars if "year" in ind_h[v].dims and v in ind_f.data_vars]
    ann = [v for v in R.KEY if v in ann] + sorted(v for v in ann if v not in R.KEY)
    hrs = list(HOURLY) if include_hourly and clim.get("raw_h") is not None and clim.get("raw_f") is not None else []
    cards = []
    for v, kind in [(v, "annuale") for v in ann] + [(v, "oraria") for v in hrs]:
        if variables is not None and v not in variables:
            continue
        cards.append(_card(clim, v, kind, zones, outdir, images_dir, reuse, basemap, basemap_source, screens, dpi))
    return cards


LEGENDA_CELLE = "Valori tra le celle dell'area (media di finestra di ogni cella; P5 e P95: 5° e 95° percentile; percentili, mediana e media pesati con cos lat):"


def add_cards(doc, cards, state, number, con_figure=True, livello=2, mappe_celle=None):
    """Aggiunge al documento le schede: sottosezioni numerate, descrizione, lettura, tabella, mappa e grafico.
    con_figure=False: scheda senza mappa e grafico (appendice del report compatto, dove stanno nei piccoli multipli); livello: livello del titolo.
    mappe_celle: cartella dei PNG dell'appendice compatta (solo con con_figure=False; le mappe per cella del gruppo le inserisce edh_report_compatto.appendice_schede);
    in questo caso NOTA_VARIAZIONE e LEGENDA_CELLE non si ripetono in ogni scheda (stanno nell'introduzione dell'appendice)."""
    for i, c in enumerate(cards, 1):
        doc.add_heading(f"{number}.{i} {c['label']}", livello)
        DD.aggiungi(doc, c["var"])
        import edh_report_limiti as LIM
        LIM.aggiungi_avviso(doc, state, c["var"])
        p = doc.add_paragraph(DESCR.get(c["var"], "Indicatore calcolato dalle variabili del modello.") + f" Unità: {c['unit_d'] or 'adimensionale'}."); p.runs[0].italic = True
        doc.add_paragraph(c["text"])
        tb = c["table"].copy()
        for col in tb.columns[1:]:
            tb[col] = tb[col].map(lambda x: "-" if not np.isfinite(x) else R.fnum(x, 2))
        R._table(doc, tb, widths=[4, 2.4, 2.4, 2.4, 2.4, 2.4], size=8)
        if mappe_celle is None:     # nell'appendice compatta la nota e la legenda della tabella tra le celle sono una volta sola, nell'introduzione
            nota_variazione(doc)
        if c.get("valori") is not None and len(c["valori"]):
            doc.add_paragraph(LEGENDA_CELLE if mappe_celle is None else "Valori tra le celle dell'area:").runs[0].font.size = Pt(9)
            vt = c["valori"].copy()
            vt["Celle"] = vt["Celle"].astype(int).astype(str)
            num = [col for col in ("Min", "P5", "Mediana", "Media", "P95", "Max") if col in vt.columns]
            for col in num:
                vt[col] = vt[col].map(lambda x: "-" if not np.isfinite(x) else R.fnum(x, 2))
            R._table(doc, vt, widths=[3.4, 1.4] + [11.8 / len(num)] * len(num), size=8)
        if not con_figure:          # appendice compatta: le mappe per cella del gruppo sono all'inizio del gruppo (edh_report_compatto.inserisci_mappe_gruppo)
            continue
        if c["map_png"] is not None:
            F.inserisci(doc, c["map_png"])
            R._caption(doc, state, f"{c['label']}: mappa futuro - storico per cella ({c['map_src']}); contorni blu: zone" + F.testo_valori(c["map_png"], "; ") + ".")
        if c["series_png"] is not None:
            F.inserisci(doc, c["series_png"])
            R._caption(doc, state, f"{c['label']}: " + ("andamento annuo" if c["kind"] == "annuale" else "ciclo mensile") + f" ({c['series_src']}).")
