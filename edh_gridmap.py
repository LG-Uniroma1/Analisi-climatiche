# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Mappa interattiva della griglia climatica con selettore di variabile, periodo (storico, futuro, differenza) e statistica per cella
(minimo, massimo, mediana, media).

Nomi: variabili, periodi e statistiche compaiono con il nome completo in italiano (edh_labels: 'Temperatura media' e non 'tmean'; il periodo con gli anni), la chiave tecnica resta
nei dati e nei file esportati. Scaricare la mappa visualizzata: in alto a sinistra il pulsante con la fotocamera salva un PNG della mappa (legenda compresa; plugin
leaflet-simple-map-screenshoter da unpkg: serve che i tile consentano CORS, non verificato per Esri) e i pulsanti GeoJSON e CSV salvano i valori per cella della combinazione
variabile/periodo/statistica mostrata (GeoJSON in WGS84 apribile in QGIS; CSV con ';' e decimali ','). Tutti i valori di tutte le combinazioni: export_cell_stats (GeoPackage e CSV).

Statistiche per cella: per gli indicatori annuali sono calcolate TRA GLI ANNI della finestra; per le variabili orarie (t2m_c, rh, wind10,
pr_mm_h) SUI VALORI ORARI della finestra. Differenza = statistica futura - statistica storica (la stessa statistica nei due periodi).
Pagina HTML autonoma (Leaflet da unpkg e tile Esri: serve internet; nessuna chiave API). Livello predefinito: Esri World Street Map. OpenStreetMap e solo
opzionale (puo mostrare 'Access blocked' in pagine senza Referer). Legenda dei colori in alto a sinistra su riquadro bianco semitrasparente.
Eventuali errori JavaScript sono mostrati in un riquadro in basso a sinistra invece di lasciare la mappa vuota.
Se la pagina e mostrata dentro un riquadro del notebook, il browser puo bloccare i download: in quel caso aprire il file HTML salvato in una scheda propria.
Non provata in un browser reale ne con dati EDH reali.
"""
import json
import re
from pathlib import Path
import numpy as np
import pandas as pd
import geopandas as gpd
import matplotlib
import matplotlib.pyplot as plt
import edh_climate as E
import edh_excel as X
import edh_labels as LB

STATS = ("minimo", "massimo", "mediana", "media")
PERIODS = ("storico", "futuro", "differenza")
STAT_LABELS = {"minimo": "Minimo", "massimo": "Massimo", "mediana": "Mediana", "media": "Media"}
HOURLY_VARS = ("t2m_c", "rh", "wind10", "pr_mm_h")
G_ANN, G_HOUR = "Indicatori annuali", "Valori orari"
# Famiglie degli indici aggiuntivi nel selettore della variabile (gruppi di opzioni). Gli indici Eurostat sono tra gli indicatori annuali di base, gli altri vengono da edh_indici_nuovi.
FAMIGLIE = {
    "Gradi-giorno (Eurostat)": ("HDD_eurostat", "CDD_eurostat"),
    "ETCCDI: temperatura": ("ID", "GSL", "TXn", "TX10p", "TN10p", "TX90p", "TN90p", "WSDI", "CSDI", "DTR"),
    "ETCCDI: precipitazione": ("R10mm", "SDII", "CWD", "R95pTOT", "R99pTOT"),
    "Ondate di calore: EHF": ("EHF_max", "EHF_giorni", "EHF_severi", "EHF_estremi"),
    "Ondate di calore: Lancet Countdown": ("lancet_giorni", "lancet_eventi"),
    "Aridita e bilancio idrico": ("et0_hargreaves", "aridity_index", "cwb", "aridity_class"),
    "Accumulo termico stagionale: Winkler e Huglin": ("GDD_winkler", "winkler_class", "huglin"),
    # indici bioclimatici e mensili (sviluppo_indici)
    "Variabili bioclimatiche (BIO1-BIO19)": tuple(f"BIO{i}" for i in range(1, 20)),
    "Aridità classica: De Martonne, Lang, Emberger": ("demartonne", "demartonne_class", "lang", "lang_class", "emberger_q2", "emberger_class"),
    "Precipitazione stagionale e regime pluviometrico": ("P_inverno", "P_primavera", "P_estate", "P_autunno", "regime_pluviometrico"),
    "Clima mensile: temperatura media": tuple(f"tm_mese_{m:02d}" for m in range(1, 13)),
    "Clima mensile: precipitazione": tuple(f"pr_mese_{m:02d}" for m in range(1, 13)),
    # SPI, SPEI e FWI (sviluppo_fasi_bc)
    "Siccità: SPI": tuple(f"SPI{n}_{s}" for n in (1, 3, 6, 12) for s in ("min", "mesi_secchi")),
    "Siccità: SPEI": tuple(f"SPEI{n}_{s}" for n in (1, 3, 6, 12) for s in ("min", "mesi_secchi")),
    "Pericolo di incendio: FWI": ("FFMC_max", "DMC_max", "DC_max", "ISI_max", "BUI_max", "FWI_max", "FWI_giorni_alto", "FWI_giorni_molto_alto"),
}
MENSILI_MAPPA = {"tm": ("Clima mensile: temperatura media", "°C"), "pr": ("Clima mensile: precipitazione", "mm")}   # indici bioclimatici e mensili (sviluppo_indici)
CLASSI_NOMINALI = ("regime_pluviometrico",)   # differenza futuro - storico non definita per classi non ordinate: NaN
ORDINE_GRUPPI = (G_ANN,) + tuple(FAMIGLIE) + (G_HOUR,)
_FAM_DI = {k: f for f, ks in FAMIGLIE.items() for k in ks}


def famiglia_indice(key, default=G_ANN):
    """Famiglia (gruppo del selettore) di un indicatore annuale; `default` per gli indicatori di base."""
    return _FAM_DI.get(str(key), default)


def period_labels(windows):
    """Nomi dei tre periodi con gli anni delle finestre ((h0, h1), (f0, f1))."""
    (h0, h1), (f0, f1) = windows
    return {"storico": f"Storico {h0}-{h1}", "futuro": f"Futuro {f0}-{f1} (SSP3-7.0)", "differenza": "Differenza (futuro meno storico)"}


def _stats(ds, dim):
    return {"minimo": ds.min(dim, skipna=True), "massimo": ds.max(dim, skipna=True),
            "mediana": ds.median(dim, skipna=True), "media": ds.mean(dim, skipna=True)}


def _grid(da):
    return da.transpose("latitude", "longitude").values.astype(float)


def cell_stats(res, include_hourly=True, hourly_vars=HOURLY_VARS, indici_nuovi=None):
    """Statistiche per cella da risultato di run_analysis/run_pipeline['climate'] (serve estrazione per AREA con latitude/longitude).
    Ritorna dict(lat, lon, vars=[(chiave, gruppo, unita)], data={chiave: {periodo: {statistica: 2D array lat x lon}}}, windows).
    indici_nuovi: risultato di edh_indici_nuovi.indici_nuovi_da_clim (ind_h, ind_f): i suoi indici annuali si aggiungono con le stesse statistiche tra gli anni delle finestre,
    ciascuno nella sua famiglia (FAMIGLIE). Costo in memoria: solo array annuali per cella (nessun dato orario). Le variabili sono ordinate per famiglia (ORDINE_GRUPPI)."""
    (h0, h1), (f0, f1) = res["windows"]
    ind_h, ind_f = res["ind_h"], res["ind_f"]
    if "latitude" not in ind_h.dims:
        raise ValueError("Il selettore per cella richiede un'estrazione per AREA (griglia latitude/longitude), non per punti.")
    mask = res.get("mask")
    lat, lon = ind_h["latitude"].values, ind_h["longitude"].values
    data, vars_ = {}, []

    def add(key, group, unit, sh, sf):
        per = {"storico": sh, "futuro": sf, "differenza": {s: sf[s] - sh[s] for s in STATS}}
        data[key] = {p: {s: _grid(v) for s, v in d.items()} for p, d in per.items()}
        vars_.append((key, group, unit))

    sh = _stats(ind_h.sel(year=slice(h0, h1)), "year")
    sf = _stats(ind_f.sel(year=slice(f0, f1)), "year")
    for v in ind_h.data_vars:
        if "year" in ind_h[v].dims:
            add(v, famiglia_indice(v), X.indicator_unit(v), {s: sh[s][v] for s in STATS}, {s: sf[s][v] for s in STATS})
    classi = {}
    if indici_nuovi is not None:
        import edh_indici_nuovi as IN
        nh, nf = indici_nuovi["ind_h"], indici_nuovi["ind_f"]
        for key, d in _classi_per_cella(res, indici_nuovi).items():     # regione Winkler e classe UNEP: classe sulla MEDIA di finestra della cella, mai media di classi
            ch, cf = _grid(d["mappa_h"]), _grid(d["mappa_f"])
            diff = np.full_like(ch, np.nan) if key in CLASSI_NOMINALI else cf - ch
            data[key] = {"storico": {s: ch for s in STATS}, "futuro": {s: cf for s in STATS}, "differenza": {s: diff for s in STATS}}
            vars_.append((key, famiglia_indice(key, "Indici aggiuntivi"), ""))
            classi[key] = dict(nomi=[n.split(" (")[0] for n in d["nomi"]], colori=COLORI_CLASSI[key], descr=d["nomi"],
                               freq={"storico": [_fin(x) for x in d["tabella"]["Area storico (%)"]], "futuro": [_fin(x) for x in d["tabella"]["Area futuro (%)"]]},
                               media={"storico": d["classe_media_h"], "futuro": d["classe_media_f"]})
        if "latitude" not in nh.dims:
            raise ValueError("Gli indici aggiuntivi per cella richiedono un'estrazione per AREA (griglia latitude/longitude).")
        nsh, nsf = _stats(nh.sel(year=slice(h0, h1)), "year"), _stats(nf.sel(year=slice(f0, f1)), "year")
        for v in nh.data_vars:
            if "year" in nh[v].dims and v in nf.data_vars and v not in data:
                add(v, famiglia_indice(v, "Indici aggiuntivi"), LB.unit_label(IN.UNITA.get(v, "")), {s: nsh[s][v] for s in STATS}, {s: nsf[s][v] for s in STATS})
        mh, mf = indici_nuovi.get("ind_h_mensili"), indici_nuovi.get("ind_f_mensili")   # indici bioclimatici e mensili (sviluppo_indici)
        if mh is not None and mf is not None and "latitude" in mh.dims:
            msh, msf = _stats(mh.sel(year=slice(h0, h1)), "year"), _stats(mf.sel(year=slice(f0, f1)), "year")
            for v, (gruppo, unita) in MENSILI_MAPPA.items():
                if v not in mh.data_vars or v not in mf.data_vars:
                    continue
                for mese in range(1, 13):
                    add(f"{v}_mese_{mese:02d}", gruppo, unita, {s: msh[s][v].sel(month=mese) for s in STATS}, {s: msf[s][v].sel(month=mese) for s in STATS})
    if include_hourly and res.get("raw_h") is not None and res.get("raw_f") is not None:
        import edh_raw as RAW
        lazy = RAW.e_lazy(res["raw_h"]) or RAW.e_lazy(res["raw_f"])
        if not lazy:
            dh, df_ = E.derive(res["raw_h"]), E.derive(res["raw_f"])
        for v in hourly_vars:
            if lazy:         # basso consumo: una variabile oraria alla volta (e un anno di dati grezzi), poi si libera: stesse statistiche, picco molto piu basso
                dh, df_ = RAW.serie_variabili(res["raw_h"], [v]), RAW.serie_variabili(res["raw_f"], [v])
            if v in dh and v in df_:
                add(v, G_HOUR, X.HOURLY_UNITS.get(v, ""), _stats(dh[v], "time"), _stats(df_[v], "time"))
            if lazy:
                del dh, df_
    if mask is not None:
        m = _grid(mask) > 0.5
        for k in data:
            for p in data[k]:
                for s in data[k][p]:
                    data[k][p][s] = np.where(m, data[k][p][s], np.nan)
    vars_.sort(key=lambda t: ORDINE_GRUPPI.index(t[1]) if t[1] in ORDINE_GRUPPI else len(ORDINE_GRUPPI) - 1)   # ordinamento stabile: l'ordine dentro ogni gruppo resta quello di arrivo
    return dict(lat=lat, lon=lon, vars=vars_, data=data, windows=res["windows"], classi=classi)


COLORI_CLASSI = {"winkler_class": ["#2b83ba", "#abdda4", "#ffffbf", "#fdae61", "#d7191c"],      # dal fresco al caldo
                 "aridity_class": ["#8c510a", "#d8b365", "#f6e8c3", "#80cdc1", "#01665e"]}       # da iperarido a umido
try:   # indici bioclimatici e mensili (sviluppo_indici): stessi colori del report
    import edh_report_indici_nuovi as _RN
    COLORI_CLASSI.update({k: v for k, v in _RN.COLORI_CLASSI.items() if k not in COLORI_CLASSI})
except ImportError:
    pass


def _fin(x):
    x = float(x)
    return x if np.isfinite(x) else 0.0


def _classi_per_cella(res, indici_nuovi):
    """{chiave: dict classi} per la regione Winkler e per la classe UNEP, calcolate sulla media di finestra di ogni cella (edh_report_indici_nuovi.tabella_classi).
    Chiave della classe UNEP: aridity_class. Vuoto se mancano i dati di base o se il calcolo non riesce."""
    try:
        import edh_report_indici_nuovi as RN
        out = {}
        for d in RN.tabella_classi(res, indici_nuovi):
            out["aridity_class" if d["var"] == "aridity_index" else d["var"]] = d
        return out
    except Exception:
        return {}


# ---------------------------------------------------------------- indici aggiuntivi per la mappa
STIMA_BASE_S = 45.0          # costo fisso (percentili di calendario) misurato su un banco sintetico in sandbox: non su dati EDH reali
STIMA_CELLA_ANNO_S = 0.010   # secondi per cella e anno (storico + futuro)


def stima_indici_s(clim):
    """Stima grossolana (secondi) del calcolo dei nuovi indici giornalieri per la griglia di `clim` (banco sintetico, non dati reali). None se non stimabile."""
    try:
        ind = clim["ind_h"]
        celle = int(ind.sizes["latitude"]) * int(ind.sizes["longitude"])
        (h0, h1), (f0, f1) = clim["windows"]
        return STIMA_BASE_S + STIMA_CELLA_ANNO_S * celle * ((h1 - h0 + 1) + (f1 - f0 + 1))
    except Exception:
        return None


def indici_per_mappa(clim, indici_nuovi=None, abilita=True, max_s=900.0, calcola=None, **kw):
    """Indici aggiuntivi da mostrare nella mappa per cella (7b).
    - se `indici_nuovi` e gia calcolato (cella 6c) lo riusa: nessun costo;
    - altrimenti, con abilita=True, li calcola (edh_indici_nuovi.indici_nuovi_da_clim, kw: base_inizio, base_fine, lancet_min_giorni...) salvo che la stima superi max_s secondi:
      in quel caso li salta e lo dice (alzare max_s o attivare RUN_INDICI_NUOVI);
    - con abilita=False non li calcola.
    Ritorna dict(indici, origine ('cella 6c', 'calcolati', 'non calcolati'), secondi, stima_s, avviso). Non modifica `clim` ne `indici_nuovi`; non entra nel rischio ne nel report.
    `calcola`: funzione al posto di indici_nuovi_da_clim (per i test)."""
    import time
    out = {"indici": None, "origine": "non calcolati", "secondi": 0.0, "stima_s": None, "avviso": ""}
    if indici_nuovi is not None:
        out.update(indici=indici_nuovi, origine="cella 6c")
        return out
    if not abilita:
        out["avviso"] = "INDICI_NELLA_MAPPA = False: nel selettore ci sono solo gli indicatori di base e i gradi-giorno Eurostat; per gli indici aggiuntivi attivare INDICI_NELLA_MAPPA o RUN_INDICI_NUOVI."
        return out
    out["stima_s"] = stima_indici_s(clim)
    if out["stima_s"] is not None and out["stima_s"] > max_s:
        out["avviso"] = (f"indici aggiuntivi saltati: stima {out['stima_s']:.0f} s oltre il limite di {max_s:.0f} s per questa griglia; "
                         "alzare il limite, ridurre l'area oppure calcolarli con RUN_INDICI_NUOVI.")
        return out
    t0 = time.time()
    if calcola is None:
        import edh_indici_nuovi as IN
        calcola = IN.indici_nuovi_da_clim
    try:
        out["indici"] = calcola(clim, **kw)
        out["origine"] = "calcolati"
    except Exception as ex:
        out["avviso"] = f"indici aggiuntivi non calcolati ({type(ex).__name__}: {ex}); la mappa mostra solo gli indicatori di base."
    out["secondi"] = round(time.time() - t0, 1)
    return out



def cell_stats_tables(cs):
    """(GeoDataFrame ampio con una colonna per variabile__periodo__statistica, DataFrame lungo con anche il nome completo della variabile)."""
    polys = E._cell_polys(cs["lat"], cs["lon"])
    LON, LAT = np.meshgrid(cs["lon"], cs["lat"])
    wide = {"cella": np.arange(LON.size), "latitude": LAT.ravel(), "longitude": LON.ravel()}
    rows = []
    for key, group, unit in cs["vars"]:
        for p in PERIODS:
            for s in STATS:
                arr = cs["data"][key][p][s].ravel()
                wide[f"{key}__{p}__{s}"] = arr
                rows.append(pd.DataFrame({"cella": wide["cella"], "latitude": wide["latitude"], "longitude": wide["longitude"], "variabile": key,
                                          "variabile_nome": LB.var_label(key), "gruppo": group, "unita": unit, "periodo": p, "statistica": s, "valore": arr}))
    return gpd.GeoDataFrame(pd.DataFrame(wide), geometry=polys, crs=4326), pd.concat(rows, ignore_index=True)


def export_cell_stats(cs, outdir):
    """Scrive GeoPackage (colonne variabile__periodo__statistica) e CSV lungo in formato italiano (sep ';', decimali ',')."""
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    g, long_ = cell_stats_tables(cs)
    g.to_file(out / "statistiche_per_cella.gpkg", driver="GPKG")
    csv = long_.assign(variabile=long_["variabile_nome"]).drop(columns="variabile_nome")      # nome italiano nel CSV; gli identificativi tecnici restano solo nei nomi dei campi del GeoPackage
    csv.to_csv(out / "statistiche_per_cella.csv", index=False, sep=";", decimal=",", encoding="utf-8-sig")
    return out / "statistiche_per_cella.gpkg", out / "statistiche_per_cella.csv"


def _etichetta_breve(key):
    """Nome per il selettore: breve per gli indici aggiuntivi (la definizione estesa va nella legenda), completo per gli altri."""
    try:
        import edh_indici_nuovi as IN
        if str(key) in IN.NOMI_BREVI:
            return IN.NOMI_BREVI[str(key)]
    except ImportError:
        pass
    return LB.var_label(key)


def _nota(key):
    """Descrizione in linguaggio chiaro (cosa misura, come leggerla, perche conta) dal dizionario unico edh_descrizioni; vuota se manca."""
    import edh_descrizioni as DD
    return DD.descrizione(key) or ""


def _descrizione(key):
    """Nome esteso e definizione breve degli indici aggiuntivi (vuota per gli altri): compare nella legenda."""
    try:
        import edh_indici_nuovi as IN
    except ImportError:
        return ""
    return IN.ETICHETTE.get(str(key), "")


def _num(a):
    return [None if not np.isfinite(x) else round(float(x), 4) for x in a.ravel()]


_JS = r"""
(function () {
  var DATA = __DATA__, CELLS = __CELLS__, USER = __USER__, DEF = __DEF__;
  var SEQ = __SEQ__, DIV = __DIV__, SHOT = __SHOT__, ZL = __ZL__;
  var RL = __RL__;
  var map = L.map('map', {zoomControl: true});
  map.fitBounds(DATA.bounds);
  __SCALA__.addTo(map);
  var street = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}', {attribution: 'Tiles &copy; Esri &mdash; Esri, HERE, Garmin, USGS, &copy; OpenStreetMap contributors', maxZoom: 19, crossOrigin: true}).addTo(map);
  var esri = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {attribution: 'Esri World Imagery', maxZoom: 19, crossOrigin: true});
  var gray = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}', {attribution: 'Tiles &copy; Esri', maxNativeZoom: 16, maxZoom: 19, crossOrigin: true});
  var osm = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {attribution: '&copy; OpenStreetMap contributors', maxZoom: 19, referrerPolicy: 'strict-origin-when-cross-origin'});
  function hex(h) { return [parseInt(h.substr(1, 2), 16), parseInt(h.substr(3, 2), 16), parseInt(h.substr(5, 2), 16)]; }
  function color(pal, t) {
    if (!isFinite(t)) { t = 0; }
    t = Math.max(0, Math.min(1, t)); var x = t * (pal.length - 1), i = Math.min(Math.floor(x), pal.length - 2), f = x - i;
    var a = hex(pal[i]), b = hex(pal[i + 1]);
    return 'rgb(' + [0, 1, 2].map(function (k) { return Math.round(a[k] + (b[k] - a[k]) * f); }).join(',') + ')';
  }
  var sel = {v: DEF.v, p: DEF.p, s: DEF.s}, arr = [], lo = 0, hi = 1, pal = SEQ;
  function fmt(x) { return (x === null || x === undefined || !isFinite(x)) ? 'n.d.' : (Math.abs(x) >= 100 ? x.toFixed(1) : x.toFixed(3)); }
  function unitTxt(m) { return m.unit ? ' ' + m.unit : ''; }
  function recompute() {
    arr = DATA.v[sel.v][sel.p][sel.s];
    var cm = DATA.meta[sel.v].classi;
    var vals = arr.filter(function (x) { return x !== null; });
    lo = vals.length ? Math.min.apply(null, vals) : 0; hi = vals.length ? Math.max.apply(null, vals) : 1;
    if (sel.p === 'differenza') { var m = Math.max(Math.abs(lo), Math.abs(hi)); lo = -m; hi = m; pal = DIV; } else { pal = SEQ; }
    if (hi === lo) { hi = lo + 1e-9; }
  }
  function style(f) {
    var x = arr[f.properties.i], cm = DATA.meta[sel.v].classi;
    if (x === null || x === undefined || !isFinite(x)) { return {fillOpacity: 0, color: 'none', weight: 0}; }
    if (cm && sel.p !== 'differenza') { return {fillColor: cm.colori[Math.max(0, Math.min(cm.colori.length - 1, Math.round(x)))], fillOpacity: 0.7, color: 'none', weight: 0}; }
    return {fillColor: color(pal, (x - lo) / (hi - lo)), fillOpacity: 0.65, color: 'none', weight: 0};
  }
  recompute();
  var cells = L.geoJSON(CELLS, {style: style, onEachFeature: function (f, l) {
    l.bindTooltip(function () {
      var m = DATA.meta[sel.v], x = arr[f.properties.i];
      if (m.classi) { return '<b>' + m.label + '</b><br>' + DATA.plabels[sel.p] + '<br>' + ((x === null || x === undefined || !isFinite(x)) ? 'n.d.' : (sel.p === 'differenza' ? (x > 0 ? '+' : '') + x + (Math.abs(x) === 1 ? ' classe' : ' classi') : m.classi.descr[Math.round(x)])); }
      return '<b>' + m.label + '</b><br>' + DATA.plabels[sel.p] + ' &mdash; ' + DATA.slabels[sel.s] + '<br>' + fmt(x) + unitTxt(m);
    }, {sticky: true});
  }}).addTo(map);
  var grid = L.geoJSON(CELLS, {style: {fill: false, color: 'black', weight: 0.6}}).addTo(map);
  var overlays = {'Valori per cella': cells, 'Griglia del modello': grid};
  if (USER) { overlays['Area/punti utente'] = L.geoJSON(USER, {style: {fill: false, color: 'blue', weight: 3},
      pointToLayer: function (f, ll) { return L.circleMarker(ll, {radius: 6, color: 'blue', fill: true}); }}).addTo(map); }
  if (ZL && ZL.layers.length) {
    var zoneLegend = L.control({position: 'bottomleft'});
    zoneLegend.onAdd = function () { this._div = L.DomUtil.create('div', 'legend'); this._div.style.display = 'none'; return this._div; };
    zoneLegend.addTo(map);
    ZL.layers.forEach(function (zl) {
      var lo = zl.lo, hi = zl.hi;
      var gl = L.geoJSON(ZL.geojson, {style: function (f) {
        var x = zl.values[f.properties.k];
        if (x === null || x === undefined || !isFinite(x)) { return {fillOpacity: 0, color: '#888', weight: 1, dashArray: '4'}; }
        return {fillColor: color(zl.pal, (x - lo) / ((hi - lo) || 1e-9)), fillOpacity: 0.75, color: 'black', weight: 1.2};
      }, onEachFeature: function (f, l) {
        l.bindTooltip(function () { var x = zl.values[f.properties.k]; return '<b>' + zl.label + '</b><br>' + f.properties.zona + ': ' + ((x === null || x === undefined || !isFinite(x)) ? 'n.d.' : x.toFixed(zl.nd) + (zl.unit ? ' ' + zl.unit : '')); }, {sticky: true});
      }});
      overlays['Zone: ' + zl.label] = gl;
      gl.on('add', function () {
        var stops = [0, 0.25, 0.5, 0.75, 1].map(function (t) { return color(zl.pal, t); }).join(',');
        zoneLegend._div.innerHTML = '<div><b>' + zl.label + '</b></div><div style="font-size:11px;color:#555">Osservazione satellitare, valore per zona (non per cella)</div>' +
          "<div style='height:12px;background:linear-gradient(to right," + stops + ");margin:4px 0;border:1px solid #888'></div>" +
          "<div style='display:flex;justify-content:space-between'><span>" + lo.toFixed(zl.nd) + "</span><span>" + hi.toFixed(zl.nd) + (zl.unit ? ' ' + zl.unit : '') + "</span></div>";
        zoneLegend._div.style.display = 'block';
      });
      gl.on('remove', function () { zoneLegend._div.style.display = 'none'; });
    });
  }
  var RLY = (RL && RL.layers) || [];
  if (RLY.length) {   // raster alla risoluzione nativa (PNG a tavolozza) con opacita regolabile e valore del pixel al clic
    map.createPane('raster'); map.getPane('raster').style.zIndex = 450; map.getPane('raster').style.pointerEvents = 'none';
    var rPanel = L.control({position: 'bottomleft'});
    rPanel.onAdd = function () { this._div = L.DomUtil.create('div', 'legend rlegend'); this._div.style.display = 'none'; L.DomEvent.disableClickPropagation(this._div); return this._div; };
    rPanel.addTo(map);
    var rOn = {};
    function nf(x, d) { return (x === null || x === undefined || !isFinite(x)) ? 'n.d.' : x.toFixed(d).replace('.', ','); }
    function resTxt(m) { return m >= 1000 ? nf(m / 1000, 1) + ' km' : Math.round(m) + ' m'; }
    function grid(r) {
      if (!r.arr) { var s = atob(r.grid.b64), u = new Uint8Array(s.length); for (var i = 0; i < s.length; i++) { u[i] = s.charCodeAt(i); } r.arr = new Uint16Array(u.buffer); }
      return r.arr;
    }
    function rasterValue(r, ll) {
      var b = r.bounds, g = r.grid;
      if (ll.lat > b[1][0] || ll.lat < b[0][0] || ll.lng < b[0][1] || ll.lng > b[1][1]) { return null; }
      var i = Math.min(g.w - 1, Math.floor((ll.lng - b[0][1]) / (b[1][1] - b[0][1]) * g.w)), j = Math.min(g.h - 1, Math.floor((b[1][0] - ll.lat) / (b[1][0] - b[0][0]) * g.h));
      var q = grid(r)[j * g.w + i];
      return q === 65535 ? null : g.v0 + q / 65534 * (g.v1 - g.v0);
    }
    function inRing(pt, ring) { var c = false; for (var i = 0, j = ring.length - 1; i < ring.length; j = i++) { var a = ring[i], b = ring[j]; if (((a[1] > pt[1]) !== (b[1] > pt[1])) && (pt[0] < (b[0] - a[0]) * (pt[1] - a[1]) / (b[1] - a[1]) + a[0])) { c = !c; } } return c; }
    function zoneAt(ll) {
      if (!ZL) { return -1; }
      var pt = [ll.lng, ll.lat], f = ZL.geojson.features;
      for (var k = 0; k < f.length; k++) {
        var g = f[k].geometry, polys = g.type === 'Polygon' ? [g.coordinates] : g.coordinates;
        for (var p = 0; p < polys.length; p++) { if (inRing(pt, polys[p][0])) { return k; } }
      }
      return -1;
    }
    function zoneLayerOf(r) { if (!ZL) { return null; } for (var i = 0; i < ZL.layers.length; i++) { if (ZL.layers[i].key === r.zone_key) { return ZL.layers[i]; } } return null; }
    function drawRasterPanel() {
      var h = '', any = false;
      RLY.forEach(function (r, ix) {
        if (!rOn[ix]) { return; }
        any = true;
        var stops = [0, 0.25, 0.5, 0.75, 1].map(function (t) { return color(r.pal, t); }).join(','), u = r.unit ? ' ' + r.unit : '';
        h += '<div style="margin-bottom:8px"><div><b>' + r.label + '</b></div><div style="font-size:11px;color:#555">Raster a ' + resTxt(r.res_mostrata_m) + (r.sottocampionato ? ' (sottocampionato: nativo ' + resTxt(r.res_nativa_m) + ')' : ' (risoluzione nativa)') + ' &mdash; ' + r.fonte + '</div>' +
          "<div style='height:12px;background:linear-gradient(to right," + stops + ");margin:4px 0;border:1px solid #888'></div>" +
          "<div style='display:flex;justify-content:space-between'><span>" + nf(r.lo, r.nd) + "</span><span>" + nf((r.lo + r.hi) / 2, r.nd) + "</span><span>" + nf(r.hi, r.nd) + u + "</span></div>" +
          "<label style='font-size:11px'>Opacit&agrave; <input type='range' class='rop' data-i='" + ix + "' min='10' max='100' value='" + Math.round(r.op * 100) + "' style='width:140px;vertical-align:middle'></label>";
        var zl = zoneLayerOf(r);
        if (zl) {
          h += "<div style='font-size:11px;color:#555;margin-top:3px'>Valore per zona (media della zona):</div><table style='font-size:11px;border-collapse:collapse'>";
          ZL.geojson.features.slice(0, 12).forEach(function (f) { h += '<tr><td>' + f.properties.zona + '</td><td style="padding-left:8px;text-align:right">' + nf(zl.values[f.properties.k], zl.nd) + u + '</td></tr>'; });
          h += '</table>' + (ZL.geojson.features.length > 12 ? "<div style='font-size:11px;color:#555'>... altre " + (ZL.geojson.features.length - 12) + " zone nel popup al clic</div>" : '');
        }
        h += "<div style='font-size:11px;color:#555;margin-top:3px'>Clic sulla mappa: valore del pixel" + (r.grid.k > 1 ? ' (media di blocchi di ' + r.grid.k + ' x ' + r.grid.k + ' pixel)' : '') + '.</div></div>';
      });
      rPanel._div.innerHTML = h; rPanel._div.style.display = any ? 'block' : 'none';
      Array.prototype.forEach.call(rPanel._div.querySelectorAll('.rop'), function (el) { el.oninput = function () { var r = RLY[+el.getAttribute('data-i')]; r.op = this.value / 100; r.ov.setOpacity(r.op); }; });
    }
    RLY.forEach(function (r, ix) {
      r.op = 0.65;
      r.ov = L.imageOverlay(r.png, r.bounds, {pane: 'raster', opacity: r.op, interactive: false, className: 'edh-raster'});
      overlays['Raster ' + resTxt(r.res_mostrata_m) + ': ' + r.label] = r.ov;
      r.ov.on('add', function () { rOn[ix] = true; drawRasterPanel(); });
      r.ov.on('remove', function () { delete rOn[ix]; drawRasterPanel(); });
    });
    map.on('click', function (ev) {
      var righe = [], k = zoneAt(ev.latlng), zn = k >= 0 ? ZL.geojson.features[k].properties.zona : null;
      RLY.forEach(function (r, ix) {
        if (!rOn[ix]) { return; }
        var x = rasterValue(r, ev.latlng), u = r.unit ? ' ' + r.unit : '', zl = zoneLayerOf(r);
        var t = '<b>' + r.label + '</b>: ' + (x === null ? 'n.d. (fuori dal raster o senza dato)' : nf(x, r.nd) + u);
        if (zl) { t += '<br>' + (zn === null ? 'fuori dalle zone' : 'Zona ' + zn + ' (valore per zona): ' + nf(zl.values[k], zl.nd) + u); }
        righe.push(t);
      });
      if (righe.length) { L.popup({maxWidth: 360}).setLatLng(ev.latlng).setContent(righe.join('<hr style="margin:4px 0">')).openOn(map); }
    });
  }
  L.control.layers({'Stradale (Esri World Street Map)': street, 'Satellite (Esri)': esri, 'Chiaro (Esri Light Gray)': gray, 'OpenStreetMap (puo risultare bloccato)': osm}, overlays, {collapsed: false, position: 'topright'}).addTo(map);

  var legend = L.control({position: 'topleft'});
  legend.onAdd = function () { this._div = L.DomUtil.create('div', 'legend'); return this._div; };
  legend.addTo(map);
  function drawClassLegend(m) {
    var cm = m.classi, fr = sel.p === 'differenza' ? null : cm.freq[sel.p];
    var h = '<div><b>' + m.label + '</b></div>' + (m.nota ? "<div style='font-size:11px;color:#555'>" + m.nota + '</div>' : '') + '<div>' + DATA.plabels[sel.p] + '</div>';
    if (!fr) {
      return h + "<div style='font-size:11px;color:#555'>Differenza tra la classe futura e quella storica di ogni cella, in numero di classi (positivo = classe successiva).</div>" +
        "<div style='height:12px;background:linear-gradient(to right," + [0, 0.25, 0.5, 0.75, 1].map(function (t) { return color(pal, t); }).join(',') + ");margin:4px 0;border:1px solid #888'></div>" +
        "<div style='display:flex;justify-content:space-between'><span>" + fmt(lo) + "</span><span>0</span><span>" + fmt(hi) + "</span></div>";
    }
    h += "<table style='border-collapse:collapse;font-size:12px'><tr><td></td><td></td><td style='padding-left:6px'>% celle</td></tr>";
    cm.nomi.forEach(function (n, i) {
      h += "<tr><td><span style='display:inline-block;width:14px;height:12px;background:" + cm.colori[i] + ";border:1px solid #888'></span></td><td style='padding-left:4px'>" + n + "</td><td style='text-align:right;padding-left:6px'>" + fr[i].toFixed(1) + "</td></tr>";
    });
    var k = cm.media[sel.p];
    return h + "</table><div style='font-size:11px;color:#555;margin-top:3px'>Classe calcolata sulla media di finestra di ogni cella (mai media di classi); la statistica scelta non si applica." +
      (k === null || k === undefined ? '' : " Classe sulla media d'area: " + cm.nomi[k] + '.') + '</div>';
  }
  function drawLegend() {
    var m = DATA.meta[sel.v];
    if (m.classi) { legend._div.innerHTML = drawClassLegend(m); return; }
    var stops = [0, 0.25, 0.5, 0.75, 1].map(function (t) { return color(pal, t); }).join(',');
    legend._div.innerHTML = '<div><b>' + m.label + '</b></div>' + (m.desc ? "<div style='font-size:11px;color:#555'>" + m.desc + '</div>' : '') + (m.nota ? "<div style='font-size:11px;color:#555;margin-top:3px'>" + m.nota + '</div>' : '') + '<div>' + DATA.plabels[sel.p] + ' &mdash; ' + DATA.slabels[sel.s] + (m.unit ? ' [' + m.unit + ']' : '') + '</div>' +
      "<div style='height:12px;background:linear-gradient(to right," + stops + ");margin:4px 0;border:1px solid #888'></div>" +
      "<div style='display:flex;justify-content:space-between'><span>" + fmt(lo) + "</span><span>" + fmt((lo + hi) / 2) + "</span><span>" + fmt(hi) + "</span></div>";
  }
  function refresh() { recompute(); cells.setStyle(style); drawLegend(); }

  function selFeatures() {
    var m = DATA.meta[sel.v];
    return CELLS.features.map(function (f) {
      var x = arr[f.properties.i];
      return {type: 'Feature', geometry: f.geometry, properties: {cella: f.properties.i, valore: (x === null || x === undefined || !isFinite(x)) ? null : x,
        variabile: m.label, chiave: sel.v, periodo: DATA.plabels[sel.p], statistica: DATA.slabels[sel.s], unita: m.unit}};
    });
  }
  function stem() { return (sel.v + '_' + sel.p + '_' + sel.s).replace(/[^A-Za-z0-9_-]/g, '_'); }
  function save(name, text, mime) {
    var a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([text], {type: mime})); a.download = name;
    document.body.appendChild(a); a.click(); document.body.removeChild(a);
  }
  function centre(f) {
    var ring = f.geometry.coordinates[0], xs = ring.map(function (c) { return c[0]; }), ys = ring.map(function (c) { return c[1]; });
    return [(Math.min.apply(null, ys) + Math.max.apply(null, ys)) / 2, (Math.min.apply(null, xs) + Math.max.apply(null, xs)) / 2];
  }
  function toCsv() {
    var rows = ['cella;latitudine_centro;longitudine_centro;valore;variabile;periodo;statistica;unita'];
    selFeatures().forEach(function (f) {
      var c = centre(f), p = f.properties, v = p.valore === null ? '' : String(p.valore).replace('.', ',');
      rows.push([p.cella, String(c[0].toFixed(5)).replace('.', ','), String(c[1].toFixed(5)).replace('.', ','), v, p.variabile, p.periodo, p.statistica, p.unita || ''].join(';'));
    });
    return String.fromCharCode(0xFEFF) + rows.join(String.fromCharCode(10));
  }
  var dl = L.control({position: 'topleft'});
  dl.onAdd = function () {
    var d = L.DomUtil.create('div', 'downloads');
    d.innerHTML = "<div><b>Scarica la mappa visualizzata</b></div><div style='margin-top:3px'><button id='dl-gj' type='button'>GeoJSON (GIS)</button> <button id='dl-csv' type='button'>CSV</button></div>" +
      "<div style='margin-top:3px;font-size:11px;color:#555'>PNG: pulsante con la fotocamera</div>";
    L.DomEvent.disableClickPropagation(d);
    d.querySelector('#dl-gj').onclick = function () { save(stem() + '.geojson', JSON.stringify({type: 'FeatureCollection', features: selFeatures()}), 'application/geo+json'); };
    d.querySelector('#dl-csv').onclick = function () { save(stem() + '.csv', toCsv(), 'text/csv;charset=utf-8'); };
    return d;
  };
  dl.addTo(map);
  if (L.simpleMapScreenshoter) {
    L.simpleMapScreenshoter({position: 'topleft', screenName: SHOT, cropImageByInnerWH: true,
      hideElementsWithSelectors: ['.leaflet-control-zoom', '.leaflet-control-layers', '.selector', '.downloads']}).addTo(map);
  }

  var ctl = L.control({position: 'topright'});
  ctl.onAdd = function () {
    var d = L.DomUtil.create('div', 'selector');
    var groups = {}; DATA.vars.forEach(function (k) { (groups[DATA.meta[k].group] = groups[DATA.meta[k].group] || []).push(k); });
    var h = "<label>Variabile<br><select id='selv'>";
    Object.keys(groups).forEach(function (g) {
      h += "<optgroup label='" + g + "'>" + groups[g].map(function (k) { return "<option value='" + k + "'" + (k === sel.v ? " selected" : "") + ">" + DATA.meta[k].label + "</option>"; }).join("") + "</optgroup>";
    });
    h += "</select></label><br><label>Periodo<br><select id='selp'>" + DATA.periods.map(function (p) { return "<option value='" + p + "'" + (p === sel.p ? " selected" : "") + ">" + DATA.plabels[p] + "</option>"; }).join("") + "</select></label>";
    h += "<br><label>Statistica<br><select id='sels'>" + DATA.stats.map(function (s) { return "<option value='" + s + "'" + (s === sel.s ? " selected" : "") + ">" + DATA.slabels[s] + "</option>"; }).join("") + "</select></label>";
    d.innerHTML = h; L.DomEvent.disableClickPropagation(d);
    d.querySelector('#selv').onchange = function () { sel.v = this.value; refresh(); };
    d.querySelector('#selp').onchange = function () { sel.p = this.value; refresh(); };
    d.querySelector('#sels').onchange = function () { sel.s = this.value; refresh(); };
    return d;
  };
  ctl.addTo(map);
  refresh();
  window.edhMappa = map; window.edhLivelli = overlays;   // accesso per le prove in browser
})();
"""

_HTML = """<!DOCTYPE html><html><head><meta charset="utf-8"><title>__TITLE__</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"/>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<script src="https://unpkg.com/leaflet-simple-map-screenshoter"></script>
<style>html,body,#map{height:100%;margin:0}.selector{background:#fff;padding:8px 10px;border-radius:4px;box-shadow:0 0 6px rgba(0,0,0,.3);font:13px Arial,sans-serif}
.legend,.downloads{background:rgba(255,255,255,0.85);padding:8px 10px;border-radius:4px;box-shadow:0 0 6px rgba(0,0,0,.3);font:13px Arial,sans-serif}
.selector select{max-width:300px;margin-bottom:4px}.legend{min-width:220px;max-width:320px}.edh-raster{image-rendering:pixelated}.rlegend{max-height:60vh;overflow:auto}.title{position:absolute;z-index:1000;left:50%;top:6px;transform:translateX(-50%);background:#fffc;padding:3px 10px;border-radius:4px;font:bold 14px Arial}
#edh-err{display:none;position:absolute;z-index:2000;left:8px;bottom:8px;max-width:80%;background:#fff3cd;border:1px solid #c90;padding:6px 10px;border-radius:4px;font:12px Arial}</style>
</head><body><div class="title">__TITLE__</div><div id="map"></div><div id="edh-err"></div>
<script>window.addEventListener('error', function (e) { var d = document.getElementById('edh-err'); if (d) { d.style.display = 'block'; d.textContent = 'Errore nella mappa: ' + e.message; } });
if (typeof L === 'undefined') { var d0 = document.getElementById('edh-err'); d0.style.display = 'block'; d0.textContent = 'Leaflet non caricato (da unpkg.com): controlla la connessione o i blocchi di rete.'; }</script>
<script>__JS__</script></body></html>"""


def make_stat_map_html(cs, gdf_user=None, title="Statistiche per cella", max_cells=3000, default_var=None, zone_layers=None, raster_layers=None):
    """HTML autonomo con selettore variabile/periodo/statistica (nomi completi) e download di PNG, GeoJSON e CSV. Il file cresce con celle x variabili x 12 combinazioni.
    raster_layers: strati di edh_raster_nativo.costruisci()["layers"] (PNG a risoluzione nativa, opacita regolabile, valore del pixel al clic), attivabili nel selettore dei livelli."""
    ncell = len(cs["lat"]) * len(cs["lon"])
    if ncell > max_cells:
        raise ValueError(f"{ncell} celle: troppe per il selettore (max {max_cells}); riduci l'area o aumenta max_cells.")
    keys = [k for k, _, _ in cs["vars"]]
    v0 = default_var if default_var in keys else ("tmean" if "tmean" in keys else keys[0])
    polys = E._cell_polys(cs["lat"], cs["lon"])
    cells = json.loads(gpd.GeoDataFrame({"i": np.arange(len(polys))}, geometry=polys, crs=4326).to_json())
    data = {"vars": keys, "periods": list(PERIODS), "stats": list(STATS),
            "plabels": period_labels(cs["windows"]), "slabels": dict(STAT_LABELS),
            "meta": {k: {"group": g, "unit": LB.unit_label(u), "label": _etichetta_breve(k), "desc": _descrizione(k), "nota": _nota(k), "classi": (cs.get("classi") or {}).get(k)} for k, g, u in cs["vars"]},
            "v": {k: {p: {s: _num(cs["data"][k][p][s]) for s in STATS} for p in PERIODS} for k in keys},
            "bounds": [[float(cs["lat"].min()) - 0.02, float(cs["lon"].min()) - 0.02], [float(cs["lat"].max()) + 0.02, float(cs["lon"].max()) + 0.02]]}
    user = json.loads(gdf_user[["geometry"]].to_crs(4326).to_json()) if gdf_user is not None else None
    zl = None
    if zone_layers and gdf_user is not None:   # indicatori per zona (osservazioni satellitari): strati a poligoni attivabili sopra lo sfondo Esri, valori per zona e non per cella
        g4 = gdf_user.to_crs(4326).reset_index(drop=True)
        gj = json.loads(g4[["geometry"]].assign(k=np.arange(len(g4)), zona=(g4["zone_id"].astype(str) if "zone_id" in g4.columns else g4.index.astype(str))).to_json())
        zl = {"geojson": gj, "layers": [dict(l, values=[None if (x is None or not np.isfinite(x)) else float(x) for x in l["values"]]) for l in zone_layers]}
    pal = lambda name: [matplotlib.colors.to_hex(plt.get_cmap(name)(x)) for x in np.linspace(0, 1, 9)]
    shot = re.sub(r"[^A-Za-z0-9_-]+", "_", title).strip("_") or "mappa"
    import edh_scala_grafica as SG
    js = (_JS.replace("__DATA__", json.dumps(data, allow_nan=False)).replace("__CELLS__", json.dumps(cells)).replace("__USER__", json.dumps(user)).replace("__ZL__", json.dumps(zl, allow_nan=False)).replace("__RL__", json.dumps({"layers": raster_layers} if raster_layers else None, allow_nan=False))
          .replace("__DEF__", json.dumps({"v": v0, "p": "differenza", "s": "media"})).replace("__SEQ__", json.dumps(pal("YlOrRd")))
          .replace("__DIV__", json.dumps(pal("RdBu_r"))).replace("__SHOT__", json.dumps(shot)).replace("__SCALA__", SG.JS_SCALA))
    return _HTML.replace("__TITLE__", title).replace("__JS__", js)


LIMITE_PAGINA_MB = 24.0     # limite di dimensione della pagina incorporata nel notebook (25 MB, edh_mappa_web.mostra_html), con un margine


def save_stat_map(cs, path, gdf_user=None, raster_strati=None, raster_extra=None, raster_margine_m=None, raster_bilancio_mb=None, raster_info=None, **kw):
    """Scrive la mappa HTML. raster_strati: STRATI_MAPPA (quota, pendenza, erba, acqua) e raster_extra (ndvi, lst_giorno, lst_notte) sono sovrapposti in trasparenza alla risoluzione
    nativa nel ritaglio dell'area (edh_raster_nativo); il bilancio dei raster e il minore tra raster_bilancio_mb e il limite di pagina meno la mappa senza raster.
    raster_info (dict, facoltativo) riceve layers (righe di sintesi), avvisi, byte e pagina_byte."""
    p = Path(path); p.parent.mkdir(parents=True, exist_ok=True)
    layers = None
    if (raster_strati or raster_extra) and gdf_user is not None:
        import edh_raster_nativo as RN
        base = len(make_stat_map_html(cs, gdf_user, **kw).encode("utf-8")) / 1e6
        bil = min(RN.BILANCIO_MB if raster_bilancio_mb is None else float(raster_bilancio_mb), max(LIMITE_PAGINA_MB - base, 0.5))
        ris = RN.costruisci(raster_strati, gdf_user, margine_m=RN.MARGINE_M if raster_margine_m is None else float(raster_margine_m), bilancio_mb=bil, extra=raster_extra)
        layers = ris["layers"] or None
        if raster_info is not None:
            raster_info.update({"layers": RN.sintesi(ris), "avvisi": list(ris["avvisi"]), "byte": ris["byte"], "bilancio_mb": bil, "mappa_base_mb": base})
    html = make_stat_map_html(cs, gdf_user, raster_layers=layers, **kw)
    p.write_text(html, encoding="utf-8")
    if raster_info is not None:
        raster_info["pagina_byte"] = len(html.encode("utf-8"))
    return p
