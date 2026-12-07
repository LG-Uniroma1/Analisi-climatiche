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
import edh_climate as E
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
    if name in {"summer_days", "hot_days", "very_hot_days", "tropical_nights", "frost_days", "heatwave_days", "heatwave_events",
                "heatwave_maxlen", "wet_days", "heavy_rain_days", "cdd_dry"}:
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


def export_excel(out, path, include_annual=True, include_hourly=True, include_cells=False, variables=HOURLY_VARS,
                 hist_label="storico", fut_label="futuro"):
    """Scrive un file Excel dai risultati di run_pipeline (out) o da un dict con 'climate' e 'zones'. Ritorna il percorso."""
    clim, zones = out["climate"], out.get("zones")
    (h0, h1), (f0, f1) = clim["windows"]
    hl, fl = f"{hist_label} {h0}-{h1}", f"{fut_label} {f0}-{f1}"
    mask = clim.get("mask")
    long_h = indicators_long(clim["ind_h"], (h0, h1), hl, zones, mask)
    long_f = indicators_long(clim["ind_f"], (f0, f1), fl, zones, mask)
    annual = pd.concat([long_h, long_f], ignore_index=True)
    stats = indicator_stats(annual)
    delta = delta_table(stats, hl, fl)
    sheets = {}
    sheets["LEGGIMI"] = _readme({"hist": f"{h0}-{h1}", "fut": f"{f0}-{f1}"})
    if zones is not None:
        sheets["Zone"] = pd.DataFrame(zones.drop(columns="geometry", errors="ignore"))
    sheets["Stat_indicatori"] = stats
    sheets["Delta_indicatori"] = delta
    if include_annual:
        wide = annual.pivot_table(index=["periodo", "tipo", "unita_spaziale", "anno"], columns="indicatore", values="valore", sort=False).reset_index()
        sheets["Indicatori_annuali"] = wide
    risk = out.get("risk")
    if risk is not None and risk.get("risk") is not None:
        sheets["Rischio"] = pd.DataFrame(risk["risk"].drop(columns="geometry", errors="ignore")).astype({c: str for c in risk["risk"].columns if str(risk["risk"][c].dtype) == "category"})
        if risk.get("sensitivity") is not None:
            sheets["Rischio_sensibilita"] = risk["sensitivity"].reset_index()
    hourly_parts, tmm_parts = [], []
    for raw, lab in ((clim.get("raw_h"), hl), (clim.get("raw_f"), fl)):
        if raw is None:
            continue
        ser = _hourly_series(raw, mask, tuple(dict.fromkeys(("t2m_c",) + tuple(variables))))
        hourly_parts.append(hourly_stats(ser[[c for c in ser.columns if c.partition("__")[0] in variables]], lab))
        tmm_parts.append(tmin_tmax_stats(ser, lab))
        if include_hourly:
            ser_out = ser[[c for c in ser.columns if c.partition("__")[0] in variables]]
            for i, ch in enumerate(_chunks(ser_out.reset_index().rename(columns={"time": "time_utc"}))):
                key = f"Serie_orarie_{'storico' if lab == hl else 'futuro'}" + (f"_{i + 1}" if len(ser) > MAX_ROWS else "")
                sheets[key] = ch
        if include_cells:
            d = E.derive(raw)[[v for v in variables if v in E.derive(raw)]]
            if "latitude" in d.dims and d.sizes["time"] * d.sizes["latitude"] * d.sizes["longitude"] <= MAX_ROWS:
                sheets[f"Celle_orarie_{'storico' if lab == hl else 'futuro'}"] = d.to_dataframe().reset_index()
            else:
                warnings.warn("Dati per cella troppo grandi per Excel (o senza griglia): usare i file NetCDF di save_outputs")
    if hourly_parts:
        sheets["Stat_orarie"] = pd.concat(hourly_parts, ignore_index=True)
    tmm = [t for t in tmm_parts if len(t)]
    if tmm:
        sheets["Stat_Tmin_Tmax"] = pd.concat(tmm, ignore_index=True)
    engine = "xlsxwriter"
    try:
        import xlsxwriter  # noqa: F401
    except ImportError:
        engine = "openpyxl"
    with pd.ExcelWriter(path, engine=engine) as w:
        for name, df in sheets.items():
            df.to_excel(w, sheet_name=name[:31], index=False)
            _fmt(w, name[:31], df, engine)
    return path
