# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Report Word completo su dati sintetici (nessun dato EDH reale): tutte le sezioni con mappe e grafici.

Usato da test_figure_report.py (controlli di legende, proporzioni e sovrapposizioni) e a mano per produrre il PDF di prova:

    python tools/report_sintetico.py /tmp/rep            # sfondo Esri vero (serve la rete)
    python tools/report_sintetico.py /tmp/rep --no-rete  # sfondo simulato (immagine grigia con attribuzione)

Sezioni incluse: inquadramento, mappe di sintesi, schede per variabile (orarie e annuali, mappe e serie), indici aggiuntivi (classi UNEP e Winkler),
esposizione e vulnerabilita, accessibilita e mobilita, osservazioni satellitari, radiazione CAMS (curva kd(kt), confronto con il modello), rischio (modello a sotto-indici) e sotto-indici.
Prima del report si producono le immagini dell'elaborazione (edh_export.export_images), riusate dal report come nel notebook (sezioni 9 e 11).
"""
import sys
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import matplotlib
matplotlib.use("Agg")
import numpy as np
import pandas as pd


def dati():
    """(out, extra) sintetici: out come run_pipeline (clima, zone, rischio multi) ed extra con indici nuovi, mobilita, sentinel, esposizione."""
    import edh_climate as E
    import edh_indici_nuovi as IN
    import edh_mobilita as MOB
    import edh_pipeline as P
    import edh_sentinel_analisi as SN
    from test_mobilita import nodo
    from test_report import _raw
    from test_rischio_sottoindici import sint_res, sint_zone
    r, n = sint_res()
    z = sint_zone()
    rh, rf = _raw(2008, 2013, 0.0, 1), _raw(2030, 2035, 3.0, 2)
    ih, if_ = E.compute_indicators(rh), E.compute_indicators(rf)
    v0 = next(v for v in ih.data_vars if "latitude" in ih[v].dims and "longitude" in ih[v].dims)
    mask = (ih[v0].isel(year=0) * 0 + 1).astype(float).drop_vars("year", errors="ignore")
    mask[0, 0] = 0.0          # una cella fuori dall'area: le mappe e le tabelle delle schede devono escluderla allo stesso modo
    clim = {"raw_h": rh, "raw_f": rf, "ind_h": ih, "ind_f": if_, "delta": if_.mean("year") - ih.mean("year"), "mask": mask, "windows": ((2008, 2013), (2030, 2035))}
    res = IN.indici_nuovi_da_clim(clim, lancet_min_giorni=3)
    multi = P.run_risk_multi(z, r, n, pesi_metodo="uguali", with_sensitivity=True, sens_n=20)
    c = z.geometry.centroid
    el = []
    for i, (x, y) in enumerate(zip(c.x, c.y)):
        el.append(nodo(100 + i, {"highway": "bus_stop"}, (x, y)))
        if i % 2 == 0:
            el.append(nodo(200 + i, {"amenity": "taxi"}, (x + 0.002, y)))
        if i % 3 == 0:
            el.append(nodo(300 + i, {"amenity": "charging_station", "capacity": "2"}, (x, y + 0.002)))
    punti = MOB.parse_punti(el)
    mob = {"tab": MOB.indicatori_zone(z, punti=punti), "strati": MOB.strati_mappa(punti), "meta": {"avvisi": [], "fonti": [MOB.FONTE_OSM]},
           "punti": punti, "strade": None, "pun": None}
    t = pd.DataFrame({"ndvi_estivo": np.linspace(0.6, 0.25, len(z)), "lst_giorno_c": np.linspace(34, 45, len(z)), "lst_notte_c": np.linspace(19, 23, len(z))},
                     index=pd.Index(z["zone_id"].astype(str), name="zone_id"))
    for k in ("ndvi_giorni", "ndvi_anni", "lst_giorno_giorni", "lst_giorno_anni", "lst_notte_giorni", "lst_notte_anni"):
        t[k] = 4.0
    sat = {"tab": t, "serie": {}, "meta": {"stato": "ok", "avvisi": [], "fonti": ["Copernicus Sentinel-2 L2A"], "anni": [2024, 2025],
                                         "quota": {"richieste_esecuzione": 9, "pu_stimate_esecuzione": 12.5, "limiti": {"pu_mese": 10000, "richieste_mese": 10000}}}}
    import edh_erba_acqua as EA
    n = len(z)
    te = pd.DataFrame({"erba_pct": np.linspace(5, 40, n), "acqua_pct": np.linspace(0, 12, n), "acqua_dist_media_m": np.linspace(480, 120, n),
                       "acqua_dist_min_m": np.linspace(300, 0, n), "acqua_entro_raggio_pct": np.linspace(0, 80, n)}, index=pd.Index(z["zone_id"].astype(str), name="zone_id"))
    ea = {"tab": te, "strati": {}, "meta": {"stato": "completo", "avvisi": [], "fonti": [EA.FONTI["erba"], EA.FONTI["acqua"]], "raggio_m": 500.0, "margine_km": 1.0,
                                             "erba": {"anno": 2024, "origine_anno": "catalogo", "dettaglio_anno": "ultimo anno nel catalogo CDSE"},
                                             "acqua": {"anno": 2024, "origine_anno": "catalogo", "dettaglio_anno": "ultimo anno nel catalogo CDSE"}}}
    import edh_terreno as TR
    tt = pd.DataFrame({"quota_media_m": np.linspace(20, 480, n), "pendenza_media_deg": np.linspace(0.5, 14, n), "esposizione_sud_pct": np.linspace(2, 60, n)}, index=te.index)
    ter = {"tab": tt, "strati": {}, "meta": {"stato": "completo", "avvisi": [], "fonti": [TR.FONTI["ingv"]], "margine_km": 1.0,
                                             "terreno": {"sorgente": "ingv", "risoluzione_m": 10.0, "origine": "cache", "fonte": TR.FONTI["ingv"], "fonte_dati": "TINITALY 1.1 (INGV, 10 m)"}}}
    zz = TR.aggiungi_a_zone(EA.aggiungi_a_zone(SN.aggiungi_a_zone(z, sat["tab"]), te), tt)
    out = {"zones": zz, "climate": clim, "risk": multi}
    qc = np.linspace(120, 180, n)                      # quota di cella SINTETICA (dati di prova): serve solo a mostrare la tabella della correzione di quota
    import edh_quota_serie as QS
    zid = z["zone_id"].astype(str).values
    tc = pd.DataFrame({"zone_id": zid, "quota_zona_m": tt["quota_media_m"].values, "quota_cella_m": qc})
    tc["differenza_m"] = tc["quota_zona_m"] - tc["quota_cella_m"]
    tc["correzione_k"] = TR.correzione_temperatura_k(tc["quota_zona_m"].values, tc["quota_cella_m"].values).values
    tc["n_celle"] = 4
    tc["stato"] = "applicata"
    corr = {"attiva": True, "applicata": True, "tabella": tc, "gradiente_k_km": 6.5, "origine_quota_cella": "orografia del dataset (orog, m)", "ordine_qdm": QS.ordine_con_qdm(), "limiti": list(QS.LIMITI),
            "messaggio": "Correzione di quota APPLICATA (6,5 K/km, quota della cella da: orografia del dataset (orog, m); DATI SINTETICI DI PROVA), metodo esatto per coppia zona-cella: a ogni coppia si somma "
                         "−6,5 K/km × (quota zona − quota cella) alle serie orarie di temperatura e di punto di rugiada prima di tutti gli indicatori."}
    from test_report_cams import cams_sintetico
    return out, {"cams": cams_sintetico(), "indici_nuovi": res, "mobilita": mob, "sentinel": sat, "erba_acqua": ea, "terreno": ter, "correzione_quota": corr}


def _esposizione(zones, outdir, basemap=True, dpi=150):
    import edh_mappe_esposizione as ME
    from test_mappe_esposizione import _strati
    st = ME.prepara_strati(zones, _strati(), max_px=120)
    return ME.png_temi(st, outdir, nome="esposizione", dpi=dpi, basemap=basemap)["png"], st     # una mappa per tema, come la sezione 7c del notebook


def sfondo_simulato(monkeypatch=None):
    """Sostituisce lo scarico delle tessere con un'immagine uniforme e l'attribuzione Esri vera (nessuna rete). Ritorna la funzione di ripristino."""
    import edh_export as X
    orig = X._basemap_image

    def _finta(cx, provider, source, x0, x1, y0, y1):
        img = np.full((64, 64, 3), 0.55)
        img[::8, :, :] = 0.45
        return img, (x0, x1, y0, y1)
    if monkeypatch is not None:
        monkeypatch.setattr(X, "_basemap_image", _finta)
        return lambda: None
    X._basemap_image = _finta
    return lambda: setattr(X, "_basemap_image", orig)


def genera(outdir, dpi=150, basemap=True, esporta=True, **kw):
    """Genera immagini dell'elaborazione e report Word in outdir. Ritorna (percorso del docx, out, extra)."""
    import edh_export as X
    import edh_report_layout as RL
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        out, extra = dati()
        if esporta:
            X.export_images(out, outdir, dpi=dpi, basemap=basemap, html=False, max_indicators=4, n_series=2)
        png, st = _esposizione(out["zones"], outdir / "esposizione", basemap=basemap, dpi=dpi)
        p = RL.build_report(out, outdir / "report.docx", location="Area di prova (dati sintetici)", images_dir=outdir / "immagini",
                            basemap=basemap, png_dir=outdir / "report_png", png_dpi=dpi, esposizione_png=png, esposizione_strati=st,
                            indici_nuovi=extra["indici_nuovi"], mobilita=extra["mobilita"], sentinel=extra["sentinel"], cams=extra.get("cams"), erba_acqua=extra["erba_acqua"], terreno=extra["terreno"], correzione_quota=extra["correzione_quota"], sottoindici="auto", **kw)
    return p, out, extra


def ganci_notebook():
    """Installa edh_plain (nomi in chiaro) e edh_scale come la cella 1 del notebook. Ritorna la funzione che li toglie."""
    import edh_plain as PL
    import edh_scale as SC
    PL.apply()
    SC.apply()

    def togli():
        SC.restore()
        PL.restore()
    return togli


if __name__ == "__main__":
    dest = Path(sys.argv[1] if len(sys.argv) > 1 else "report_sintetico")
    rip = sfondo_simulato() if "--no-rete" in sys.argv else (lambda: None)
    togli = ganci_notebook() if "--ganci" in sys.argv else (lambda: None)
    dpi = int(next((a.split("=")[1] for a in sys.argv if a.startswith("--dpi=")), 150))
    try:
        print(genera(dest, dpi=dpi)[0])
    finally:
        togli()
        rip()
