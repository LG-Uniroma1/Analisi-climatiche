# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Esportazione in Excel (.xlsx) dei dati estratti e calcolati: statistiche (minimo, massimo, mediana, media) per periodo di riferimento.

Fogli: LEGGIMI, Zone, Stat_indicatori (per periodo e zona/area/sito), Delta_indicatori (futuro - storico), Indicatori_annuali,
Stat_orarie (per periodo, mese e stagione), Stat_Tmin_Tmax (estremi assoluti orari e medie/mediane di Tmin e Tmax giornaliere),
Serie_orarie_* (serie oraria ridotta ad area/sito) e, se richiesto, Celle_orarie_* (valori per cella).
Excel ha un limite di 1.048.576 righe per foglio: le serie piu lunghe vengono divise in piu fogli; i dati per cella vengono scritti solo se
rientrano nel limite (altrimenti usare i file NetCDF salvati da save_outputs). Unita e semantica temporale sono ATTESE, non verificate su dati reali.
La variazione percentuale non e calcolata per indicatori in degC o in %: per le temperature in gradi Celsius la percentuale non ha significato fisico.
"""
import warnings
from datetime import datetime, timezone
import numpy as np
import pandas as pd
import xarray as xr
import edh_climate as E
import edh_raw as RAW
from edh_indici_nuovi import UNITA as _UNITA_NUOVI

MAX_ROWS = 1_000_000
STATS = ("minimo", "massimo", "mediana", "media")
HOURLY_VARS = ("t2m_c", "rh", "wind10", "pr_mm_h")
HOURLY_UNITS = {"t2m_c": "degC", "d2m_c": "degC", "rh": "%", "wind10": "m s-1", "wdir": "deg", "pr_mm_h": "mm h-1"}
SEASONS = {12: "DJF", 1: "DJF", 2: "DJF", 3: "MAM", 4: "MAM", 5: "MAM", 6: "JJA", 7: "JJA", 8: "JJA", 9: "SON", 10: "SON", 11: "SON"}
NO_PCT_UNITS = ("degC", "%")


def indicator_unit(name):
    """Unita ATTESA di un indicatore annuale dal suo nome (da verificare)."""
    if name in _UNITA_NUOVI:
        return _UNITA_NUOVI[name]
    if name.startswith("h_") or "_h_" in name or name.startswith("utci_h_"):
        return "ore/anno"
    if name in {"tmean", "TXx", "TNx", "TNn", "heat_index_max", "wbgt_shade_max"} or name.endswith("_max") and not name.startswith("wind"):
        return "degC"
    if name in {"HDD", "CDD", "HDD_eurostat", "CDD_eurostat"}:
        return "degC giorno"
    if name in {"prcptot", "prcptot_etccdi", "rx1day", "rx5day"}:
        return "mm"
    if name in {"rh_mean"}:
        return "%"
    if name in {"wind_mean", "wind_max"}:
        return "m s-1"
    if name == "heatwave_events":
        return "eventi/anno"
    if name in {"heatwave_maxlen", "cdd_dry"}:
        return "giorni"                       # durata massima di una sequenza (non un conteggio annuo)
    if name == "tropical_nights":
        return "notti/anno"
    if name in {"summer_days", "hot_days", "very_hot_days", "frost_days", "heatwave_days", "wet_days", "heavy_rain_days"}:
        return "giorni/anno"
    return ""


def _stats_frame(panel, group_cols):
    """panel: DataFrame lungo con colonne group_cols + 'valore'. Ritorna minimo, massimo, mediana, media, dev_std, n."""
    g = panel.groupby(group_cols, sort=False)["valore"]
    out = pd.DataFrame({"minimo": g.min(), "massimo": g.max(), "mediana": g.median(), "media": g.mean(),
                        "dev_std": g.std(), "n": g.count()})
    return out.reset_index()


def indicators_long(ind, window, label, zones=None, mask=None):
    """Valori annuali degli indicatori in formato lungo: periodo, tipo, unita_spaziale, anno, indicatore, valore.
    Con zone: media pesata per area dalle celle (hazard_to_zones) per ogni anno, piu la media sull'area estratta."""
    sel = ind.sel(year=slice(window[0], window[1]))
    years = [int(y) for y in sel["year"].values]
    rows = []

    def add(tipo, scope, year, ds):
        for v in ds.data_vars:
            rows.append((label, tipo, scope, year, v, float(ds[v].values) if np.ndim(ds[v].values) == 0 else np.nan))

    if "site" in sel.dims:
        for y in years:
            for s in sel["site"].values:
                add("sito", str(s), y, sel.sel(year=y, site=s))
        return pd.DataFrame(rows, columns=["periodo", "tipo", "unita_spaziale", "anno", "indicatore", "valore"])
    am = E.area_mean(sel, mask) if "latitude" in sel.dims else sel
    for y in years:
        add("area", "area estratta", y, am.sel(year=y))
    if zones is not None and "latitude" in sel.dims:
        for y in years:
            t = E.hazard_to_zones(zones, sel.sel(year=y, drop=True))
            for zid, r in t.iterrows():
                for v, val in r.items():
                    rows.append((label, "zona", str(zid), y, v, float(val)))
    return pd.DataFrame(rows, columns=["periodo", "tipo", "unita_spaziale", "anno", "indicatore", "valore"])


def indicator_stats(long_df):
    """Minimo, massimo, mediana, media (e dev. std.) tra gli anni del periodo, per unita spaziale e indicatore."""
    s = _stats_frame(long_df, ["periodo", "tipo", "unita_spaziale", "indicatore"])
    s.insert(len(s.columns) - 6, "unita", s["indicatore"].map(indicator_unit))
    return s


def delta_table(stats, hist_label, fut_label):
    """Differenza futuro - storico di media e mediana. La variazione % della media e calcolata solo se la base e diversa da zero
    e l'unita non e degC o % (percentuali su temperature in Celsius o su percentuali non hanno significato fisico)."""
    h = stats[stats["periodo"] == hist_label].set_index(["tipo", "unita_spaziale", "indicatore"])
    f = stats[stats["periodo"] == fut_label].set_index(["tipo", "unita_spaziale", "indicatore"])
    idx = h.index.intersection(f.index)
    d = pd.DataFrame(index=idx)
    d["unita"] = h.loc[idx, "unita"]
    d["media_storico"], d["media_futuro"] = h.loc[idx, "media"], f.loc[idx, "media"]
    d["delta_media"] = d["media_futuro"] - d["media_storico"]
    ok = (d["media_storico"].abs() > 1e-12) & (~d["unita"].isin(NO_PCT_UNITS))
    d["delta_media_pct"] = np.where(ok, 100 * d["delta_media"] / d["media_storico"], np.nan)
    d["mediana_storico"], d["mediana_futuro"] = h.loc[idx, "mediana"], f.loc[idx, "mediana"]
    d["delta_mediana"] = d["mediana_futuro"] - d["mediana_storico"]
    return d.reset_index()


def _hourly_series(raw, mask, variables):
    """Serie orarie ridotte (media d'area pesata cos(lat), oppure per sito): DataFrame con indice tempo e colonne variabile[__sito]."""
    import edh_raw as RAW
    if RAW.e_lazy(raw):      # basso consumo: un anno alla volta, la media d'area e per istante quindi il risultato e lo stesso
        parti = [_hourly_series(g, mask, variables) for _, g in RAW.per_anno(raw)]
        return pd.concat(parti) if len(parti) > 1 else parti[0]
    d = E.derive(raw)
    cols = {}
    for v in variables:
        if v not in d:
            continue
        x = E.area_mean(d[v], mask)
        if "site" in x.dims:
            for s in x["site"].values:
                cols[f"{v}__{s}"] = x.sel(site=s).to_series()
        else:
            cols[v] = x.to_series()
    return pd.DataFrame(cols)


def hourly_stats(series_df, label):
    """Minimo, massimo, mediana, media dei valori orari per periodo: intero periodo, ciascun mese e ciascuna stagione."""
    parts = []
    for col in series_df.columns:
        v, _, site = col.partition("__")
        s = series_df[col].dropna()
        frames = [("periodo", "tutto", s), ]
        frames += [("mese", f"{m:02d}", s[s.index.month == m]) for m in range(1, 13)]
        frames += [("stagione", name, s[[SEASONS[m] == name for m in s.index.month]]) for name in ("DJF", "MAM", "JJA", "SON")]
        for tipo, quale, x in frames:
            if len(x):
                parts.append(dict(periodo=label, variabile=v, unita_spaziale=site or "area estratta", suddivisione=tipo, valore_di=quale,
                                  unita=HOURLY_UNITS.get(v, ""), minimo=float(x.min()), massimo=float(x.max()),
                                  mediana=float(x.median()), media=float(x.mean()), n_ore=int(x.count())))
    return pd.DataFrame(parts)


def tmin_tmax_stats(series_df, label):
    """Per ogni serie di temperatura (t2m_c): estremi assoluti orari e minimo, massimo, mediana, media di Tmin e Tmax giornaliere.
    Le medie di Tmin/Tmax giornaliere sono la definizione usata nel notebook CMCC (alternativa agli estremi orari)."""
    parts = []
    for col in series_df.columns:
        v, _, site = col.partition("__")
        if v != "t2m_c":
            continue
        s = series_df[col].dropna()
        if s.empty:
            continue
        r = s.resample("D")
        mn, mx = r.min().dropna(), r.max().dropna()
        parts.append(dict(periodo=label, unita_spaziale=site or "area estratta", unita="degC", n_ore=int(s.size), n_giorni=int(mn.size),
                          tmedia=float(s.mean()), tmin_assoluta_oraria=float(s.min()), tmax_assoluta_oraria=float(s.max()),
                          tmin_giorn_minimo=float(mn.min()), tmin_giorn_massimo=float(mn.max()), tmin_giorn_mediana=float(mn.median()), tmin_giorn_media=float(mn.mean()),
                          tmax_giorn_minimo=float(mx.min()), tmax_giorn_massimo=float(mx.max()), tmax_giorn_mediana=float(mx.median()), tmax_giorn_media=float(mx.mean())))
    return pd.DataFrame(parts)


def _chunks(df, n=MAX_ROWS):
    return [df.iloc[i:i + n] for i in range(0, max(len(df), 1), n)]


def _fmt(writer, name, df, engine):
    if engine != "xlsxwriter":
        return
    ws = writer.sheets[name]
    bold = writer.book.add_format({"bold": True, "bg_color": "#DDEBF7", "border": 1})
    for j, c in enumerate(df.columns):
        ws.write(0, j, str(c), bold)
        width = max(10, min(40, int(max([len(str(c))] + [len(str(x)) for x in df[c].head(200)]) + 2)))
        ws.set_column(j, j, width)
    ws.freeze_panes(1, 0)


def _readme(meta):
    rows = [("Generato il (UTC)", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")),
            ("Periodo storico (anni)", meta["hist"]), ("Periodo futuro (anni)", meta["fut"]),
            ("Fonte", "Earth Data Hub / DestinE Climate DT (IFS-NEMO, storico e SSP3-7.0); eventuale ERA5 separato"),
            ("Statistiche degli indicatori", "minimo, massimo, mediana, media e dev. std. TRA GLI ANNI del periodo, per zona/area/sito"),
            ("Statistiche orarie", "minimo, massimo, mediana, media dei valori ORARI (media d'area pesata cos(lat) o per sito) per periodo, mese, stagione"),
            ("Tmin/Tmax", "foglio Stat_Tmin_Tmax: estremi assoluti orari e statistiche di Tmin e Tmax giornaliere (definizione del notebook CMCC). La media d'area attenua i picchi rispetto a un punto"),
            ("Variazione percentuale", "non calcolata per indicatori in degC o %: usare la differenza assoluta"),
            ("Zone", "media pesata per area delle celle del modello intersecate; 'area estratta' = media sull'intera estrazione"),
            ("Tempo", "UTC; semantica del timestamp (fine intervallo) ASSUNTA e non verificata"),
            ("Unita", "attese dai nomi degli indicatori e dalle variabili: non verificate sui dati reali"),
            ("Stato", "Risultati non validati con dati reali Earth Data Hub; un solo modello/scenario, nessuna stima di incertezza climatica")]
    rows += [(k, v) for k, v in meta.get("extra", {}).items()]
    return pd.DataFrame(rows, columns=["voce", "valore"])


SOGLIA_CELLE_STREAMING = 2_000_000       # oltre questo numero di celle totali il file e scritto riga per riga (xlsxwriter constant_memory)
SOGLIA_RIGHE_ORARIE = 100_000            # include_hourly="auto": oltre queste righe orarie totali i fogli orari sono omessi (avviso)


def _valore_cella(v):
    """Stesso trattamento di pandas.to_excel per i valori scritti riga per riga: mancanti = cella vuota, inf come testo, tipi numpy -> Python."""
    if v is None or v is pd.NaT or v is pd.NA:
        return None
    if isinstance(v, (float, np.floating)):
        if np.isnan(v):
            return None
        if np.isinf(v):
            return "inf" if v > 0 else "-inf"
        return float(v)
    if isinstance(v, (bool, np.bool_)):
        return bool(v)
    if isinstance(v, (int, np.integer)):
        return int(v)
    return v


def _scrivi_foglio_streaming(w, name, df):
    """Scrive `df` riga per riga (compatibile con constant_memory: nessuna riga e riscritta dopo). Intestazione in grassetto e colonne come _fmt."""
    ws = w.book.add_worksheet(name)
    w.sheets[name] = ws
    bold = w.book.add_format({"bold": True, "bg_color": "#DDEBF7", "border": 1})
    datefmt = w.book.add_format({"num_format": "yyyy-mm-dd hh:mm:ss"})
    for j, c in enumerate(df.columns):
        ws.write(0, j, str(c), bold)
        ws.set_column(j, j, max(10, min(40, int(max([len(str(c))] + [len(str(x)) for x in df[c].head(200)]) + 2))))
    ws.freeze_panes(1, 0)
    r = 1
    for a in range(0, len(df), 20_000):
        blocco = df.iloc[a:a + 20_000]
        for row in blocco.itertuples(index=False, name=None):
            for j, v in enumerate(row):
                v = _valore_cella(v)
                if v is None:
                    continue
                if isinstance(v, (pd.Timestamp, datetime)):
                    ws.write_datetime(r, j, v.to_pydatetime() if isinstance(v, pd.Timestamp) else v, datefmt)
                else:
                    ws.write(r, j, v)
            r += 1
        del blocco


def _scrivi_foglio(w, name, df, engine, streaming):
    name = name[:31]
    if streaming and engine == "xlsxwriter":
        _scrivi_foglio_streaming(w, name, df)
    else:
        df.to_excel(w, sheet_name=name, index=False)
        _fmt(w, name, df, engine)


def _nomi(df, colonna):
    """Copia di df con i valori della colonna sostituiti dai nomi italiani e le unita in forma leggibile."""
    import edh_labels as LB
    d = df.copy()
    d[colonna] = d[colonna].map(LB.var_label)
    if "unita" in d.columns:
        d["unita"] = d["unita"].map(LB.unit_label)
    return d


def _colonne(df):
    """Rinomina le colonne note (indicatori, mobilita, rischio, orarie con suffisso __sito) con il nome italiano; le altre restano com'e."""
    import edh_labels as LB
    nuovi = {}
    for c in df.columns:
        base, sep, sito = str(c).partition("__")
        nome = LB.var_label(base)
        if nome != base and nome not in nuovi.values():
            nuovi[c] = nome + (f" ({sito})" if sep else "")
    return df.rename(columns=nuovi)


def tabella_codici(chiavi):
    """Foglio di corrispondenza tra nome italiano e identificativo tecnico (nota secondaria per chi riusa i dati)."""
    import edh_labels as LB
    righe = [{"nome": LB.var_label(k), "unita": LB.unit_label(indicator_unit(k) or HOURLY_UNITS.get(k, "")), "identificativo_tecnico": LB.indicator_tech(k)} for k in chiavi]
    return pd.DataFrame(righe, columns=["nome", "unita", "identificativo_tecnico"])


# indici bioclimatici e mensili (sviluppo_indici)
def fogli_indici_nuovi(clim, indici_nuovi, hl="storico", fl="futuro", nomi_leggibili=True):
    """Fogli degli indici aggiuntivi (edh_indici_nuovi.indici_nuovi_da_clim): valori annui d'area, indici mensili d'area (anno, mese),
    climatologia mensile d'area e classi climatiche di finestra (classe d'area e frequenza per cella). Medie d'area con la maschera dei centri (E.area_mean)."""
    import edh_report_indici_nuovi as RN
    import edh_indici_clima as CL
    import edh_labels as LB
    (h0, h1), (f0, f1) = clim["windows"]
    mask = clim.get("mask")
    fogli = {}
    ann = pd.concat([indicators_long(indici_nuovi["ind_h"], (h0, h1), hl, None, mask), indicators_long(indici_nuovi["ind_f"], (f0, f1), fl, None, mask)], ignore_index=True)
    if len(ann):
        ann["unita"] = [LB.unit_label(_UNITA_NUOVI.get(v, "")) for v in ann["indicatore"]]
        if nomi_leggibili:
            ann["indicatore"] = [LB.var_label(v) for v in ann["indicatore"]]
        fogli["Indici_aggiuntivi"] = ann.drop(columns=["tipo"])
    righe = []
    for k, lab, (a0, a1) in (("ind_h_mensili", hl, (h0, h1)), ("ind_f_mensili", fl, (f0, f1))):
        ds = indici_nuovi.get(k)
        if ds is None:
            continue
        sel = ds.sel(year=slice(a0, a1))
        am = E.area_mean(sel, mask) if "latitude" in sel.dims else sel.mean([d for d in sel.dims if d not in ("year", "month")])
        for v in am.data_vars:
            nome = CL.MENSILI[v][0] if (nomi_leggibili and v in CL.MENSILI) else v
            unita = LB.unit_label(CL.MENSILI[v][1]) if v in CL.MENSILI else ""
            df = am[v].to_dataframe(name="valore").reset_index()
            for y, m, val in zip(df["year"], df["month"], df["valore"]):
                righe.append((lab, int(y), int(m), CL.NOMI_MESI[int(m) - 1], nome, unita, float(val)))
    if righe:
        fogli["Indici_mensili"] = pd.DataFrame(righe, columns=["periodo", "anno", "mese", "nome_mese", "indicatore", "unita", "valore"])
    tm = RN.tabella_mensile(clim, indici_nuovi)
    if tm is not None:
        fogli["Clima_mensile"] = tm
    cl = RN.tabella_classi_lunga(clim, indici_nuovi)
    if cl is not None and len(cl):
        fogli["Classi_climatiche"] = cl
    return fogli


def export_excel(out, path, include_annual=True, include_hourly=True, include_cells=False, variables=HOURLY_VARS,
                 hist_label="storico", fut_label="futuro", streaming="auto", nomi_leggibili=True, indici_nuovi=None):
    """Scrive un file Excel dai risultati di run_pipeline (out) o da un dict con 'climate' e 'zones'. Ritorna il percorso.
    AC-11: i fogli sono scritti UNO alla volta nell'ordine di sempre e ciascun DataFrame orario e rilasciato (del + gc) subito dopo la scrittura.
    include_hourly: True | False | "auto" (omette i fogli orari, con avviso, oltre SOGLIA_RIGHE_ORARIE righe totali).
    streaming: False | True | "auto" (True oltre SOGLIA_CELLE_STREAMING celle totali): scrittura riga per riga con xlsxwriter constant_memory, contenuto dei fogli identico.
    indici_nuovi: risultato della sezione 6c (opzionale): aggiunge i fogli Indici_aggiuntivi, Indici_mensili, Clima_mensile e Classi_climatiche."""
    import gc
    clim, zones = out["climate"], out.get("zones")
    (h0, h1), (f0, f1) = clim["windows"]
    hl, fl = f"{hist_label} {h0}-{h1}", f"{fut_label} {f0}-{f1}"
    mask = clim.get("mask")
    long_h = indicators_long(clim["ind_h"], (h0, h1), hl, zones, mask)
    long_f = indicators_long(clim["ind_f"], (f0, f1), fl, zones, mask)
    annual = pd.concat([long_h, long_f], ignore_index=True)
    del long_h, long_f
    stats = indicator_stats(annual)
    delta = delta_table(stats, hl, fl)
    chiavi = list(dict.fromkeys(annual["indicatore"]))
    if nomi_leggibili:      # nomi italiani al posto degli identificativi tecnici (elencati nel foglio Codici_indicatori)
        stats, delta = _nomi(stats, "indicatore"), _nomi(delta, "indicatore")
    sheets = {}
    sheets["LEGGIMI"] = _readme({"hist": f"{h0}-{h1}", "fut": f"{f0}-{f1}"})
    if zones is not None:
        sheets["Zone"] = pd.DataFrame(zones.drop(columns="geometry", errors="ignore"))
        if nomi_leggibili:
            sheets["Zone"] = _colonne(sheets["Zone"])
    sheets["Stat_indicatori"] = stats
    import edh_nd as ND      # variazione % non definita: testo («n.d. (storico = 0)», «—») al posto della cella vuota
    sheets["Delta_indicatori"] = ND.colonna_var_pct(delta, "delta_media_pct", "media_storico", "unita", NO_PCT_UNITS)
    if include_annual:
        wide = annual.pivot_table(index=["periodo", "tipo", "unita_spaziale", "anno"], columns="indicatore", values="valore", sort=False).reset_index()
        if nomi_leggibili:
            import edh_labels as LB
            wide = wide.rename(columns={c: LB.var_label(c) for c in chiavi})
        sheets["Indicatori_annuali"] = wide
    del annual
    if nomi_leggibili:
        sheets["Codici_indicatori"] = tabella_codici(chiavi)
    if indici_nuovi is not None:   # indici bioclimatici e mensili (sviluppo_indici): fogli degli indici aggiuntivi della sezione 6c
        sheets.update(fogli_indici_nuovi(clim, indici_nuovi, hl, fl, nomi_leggibili))
    risk = out.get("risk")
    if risk is not None and risk.get("risk") is not None:
        sheets["Rischio"] = pd.DataFrame(risk["risk"].drop(columns="geometry", errors="ignore")).astype({c: str for c in risk["risk"].columns if str(risk["risk"][c].dtype) == "category"})
        if risk.get("sensitivity") is not None:
            sheets["Rischio_sensibilita"] = risk["sensitivity"].reset_index()
        if nomi_leggibili:
            sheets["Rischio"] = _colonne(sheets["Rischio"])
    if include_hourly == "auto":
        ore = 0
        for raw in (clim.get("raw_h"), clim.get("raw_f")):
            if raw is not None:
                ore += (int(raw.sizes["time"]) if not RAW.e_lazy(raw) else int(len(raw.anni)) * 8760)
        include_hourly = ore <= SOGLIA_RIGHE_ORARIE
        if not include_hourly:
            warnings.warn(f"Fogli orari omessi: {ore:,} righe > {SOGLIA_RIGHE_ORARIE:,} (include_hourly='auto'). Usa include_hourly=True per forzarli o i file NetCDF.")
    engine = "xlsxwriter"
    try:
        import xlsxwriter  # noqa: F401
    except ImportError:
        engine = "openpyxl"
    celle_tot = sum(int(df.shape[0]) * int(df.shape[1]) for df in sheets.values())
    if include_cells:
        celle_tot += SOGLIA_CELLE_STREAMING + 1       # fogli per cella: potenzialmente enormi, scrittura riga per riga
    path = str(path)
    w = None

    def apri(stream):
        kw = {"engine_kwargs": {"options": {"constant_memory": True}}} if (stream and engine == "xlsxwriter") else {}
        return pd.ExcelWriter(path, engine=engine, **kw)

    pending = []        # fogli gia pronti ma non ancora scritti (piccoli); i fogli orari sono scritti appena costruiti
    hourly_parts, tmm_parts = [], []
    stream = None

    def scrivi(name, df):
        nonlocal w, stream
        if w is None:
            stream = (celle_tot > SOGLIA_CELLE_STREAMING) if streaming == "auto" else bool(streaming)
            w = apri(stream)
            for n, d in pending:
                _scrivi_foglio(w, n, d, engine, stream)
            pending.clear()
        _scrivi_foglio(w, name, df, engine, stream)

    try:
        # i fogli piccoli gia pronti sono accodati; la modalita (streaming) si decide quando si conosce la dimensione dei fogli orari
        for n, d in sheets.items():
            pending.append((n, d))
        sheets.clear()
        for raw, lab in ((clim.get("raw_h"), hl), (clim.get("raw_f"), fl)):
            if raw is None:
                continue
            ser = _hourly_series(raw, mask, tuple(dict.fromkeys(("t2m_c",) + tuple(variables))))
            hourly_parts.append(hourly_stats(ser[[c for c in ser.columns if c.partition("__")[0] in variables]], lab))
            tmm_parts.append(tmin_tmax_stats(ser, lab))
            if include_hourly:
                if streaming == "auto" and w is None:
                    celle_tot += int(ser.shape[0]) * (int(ser.shape[1]) + 1) * 2       # stima: storico + futuro
                ser_out = ser[[c for c in ser.columns if c.partition("__")[0] in variables]]
                for i, ch in enumerate(_chunks((_colonne(ser_out) if nomi_leggibili else ser_out).reset_index().rename(columns={"time": "time_utc"}))):
                    key = f"Serie_orarie_{'storico' if lab == hl else 'futuro'}" + (f"_{i + 1}" if len(ser) > MAX_ROWS else "")
                    scrivi(key, ch)
                    del ch
                del ser_out
                gc.collect()
            if include_cells:
                if RAW.e_lazy(raw):     # basso consumo: stima la dimensione dal primo anno prima di leggere tutto
                    p1 = RAW.primo_anno(raw)
                    ok = "latitude" in p1.dims and p1.sizes["time"] * len(raw.anni) * p1.sizes["latitude"] * p1.sizes["longitude"] <= MAX_ROWS
                    d = xr.Dataset(RAW.serie_variabili(raw, list(variables))) if ok else None
                    del p1
                    ok = ok and d.sizes["time"] * d.sizes["latitude"] * d.sizes["longitude"] <= MAX_ROWS
                else:
                    d = E.derive(raw)[[v for v in variables if v in E.derive(raw)]]
                    ok = "latitude" in d.dims and d.sizes["time"] * d.sizes["latitude"] * d.sizes["longitude"] <= MAX_ROWS
                if ok:
                    celle_df = d.to_dataframe().reset_index()
                    if nomi_leggibili:
                        celle_df = _colonne(celle_df)
                    del d
                    scrivi(f"Celle_orarie_{'storico' if lab == hl else 'futuro'}", celle_df)
                    del celle_df
                else:
                    warnings.warn("Dati per cella troppo grandi per Excel (o senza griglia): usare i file NetCDF di save_outputs")
            del ser
            gc.collect()
        if hourly_parts:
            st_or = pd.concat(hourly_parts, ignore_index=True)
            scrivi("Stat_orarie", _nomi(st_or, "variabile") if nomi_leggibili else st_or)
        tmm = [t for t in tmm_parts if len(t)]
        if tmm:
            scrivi("Stat_Tmin_Tmax", pd.concat(tmm, ignore_index=True))
    finally:
        if w is None and pending:        # nessun foglio orario: scrive i fogli rimasti
            stream = (celle_tot > SOGLIA_CELLE_STREAMING) if streaming == "auto" else bool(streaming)
            w = apri(stream)
            for n, d in pending:
                _scrivi_foglio(w, n, d, engine, stream)
            pending.clear()
        if w is not None:
            w.close()
    return path
