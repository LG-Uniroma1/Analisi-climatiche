# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Grafici e tabelle con la configurazione originale del notebook CMCC (DDS_CMCC_RCP_4_5_8_5): font, dimensioni, colori, soglie, titoli,
legende, PNG 300 dpi + SVG con testo modificabile, CSV italiano. Le serie annuali usano l'intero arco continuo (storico + scenario) e
le serie sono per SCENARIO (qui SSP3-7.0, aggiungibili altri). Differenze note: scenario SSP invece di RCP; periodi dalle finestre della pipeline;
temperatura apparente = Steadman/BoM (l'originale usa un proxy UTCI semplificato con umidita specifica e pressione). Non validato su dati EDH reali."""
import calendar
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap, BoundaryNorm
from matplotlib.patches import Patch
from matplotlib.ticker import MultipleLocator
import edh_climate as E

FONT_FAMILY = "Liberation Sans Narrow"
FONT_SIZE = 16
SC = dict(tick=1.0, label=1.0, legenda=1.0, titolo=1.1, valori=0.7, stat=0.75)
LEGEND_POS = "sotto"
THR = dict(frost=0.0, tropical=20.0, summer=25.0)
HI_CLASSES = ((26.7, 32.2, "Cautela"), (32.2, 40.6, "Estrema cautela"), (40.6, np.inf, "Pericolo"))
HX_CLASSES = ((30.0, 40.0, "Disagio leggero-moderato"), (40.0, 45.0, "Grande disagio"), (45.0, 54.0, "Pericolo"), (54.0, np.inf, "Pericolo estremo"))
CLASS_COLORS = ["#F9C74F", "#F9844A", "#D00000", "#7209B7"]
BAND_COLORS = ["yellow", "orange", "red", "purple"]
BAND_ALPHA = [0.14, 0.18, 0.16, 0.16]
STRIPES = ["#08306b", "#08519c", "#2171b5", "#4292c6", "#6baed6", "#9ecae1", "#c6dbef", "#deebf7", "#ffffff", "#fee0d2", "#fcbba1", "#fc9272", "#fb6a4a", "#ef3b2c", "#cb181d", "#a50f15", "#67000d"]
COL_HIST = ["#0055ff", "#4376ce", "#859bb4", "#b1bab8", "#d3d7b2", "#f2eaa3", "#fff29e", "#fee996", "#fed383", "#ffb369", "#ff8949", "#ff4e21", "#ff0000"]
COL_FUT = ["#006400", "#228b22", "#32cd32", "#7cfc00", "#adff2f", "#9acd32", "#bdb76b", "#daa520", "#ff8c00", "#ffa500", "#ff6347", "#ff4500", "#dc143c"]
WIND_COLORS = {"rcp85": (["#FF9B00", "#FFC900", "#FFE100", "#EBE389"], ["#006400", "#228B22", "#32CD32", "#7CFC00"]),
               "rcp45": (["#1CA3DE", "#0D85D8", "#0160C9", "#0041C7"], ["#DC143C", "#C71585", "#8B008B", "#4B0082"])}
DIR_LABELS = ["Nord", "N-E", "Est", "S-E", "Sud", "S-O", "Ovest", "N-O"]
MIN_BIN_MMH, EXTRA_DECADES = 0.01, 1


def set_style(size=FONT_SIZE, family=FONT_FAMILY):
    matplotlib.rcParams.update({"font.family": "sans-serif", "font.sans-serif": [family, "Arial", "Liberation Sans Narrow", "DejaVu Sans"],
                                "font.size": size, "axes.titlesize": size, "axes.labelsize": size, "xtick.labelsize": size,
                                "ytick.labelsize": size, "svg.fonttype": "none"})


def fs(size=FONT_SIZE):
    return {k: size * v for k, v in SC.items()}


def save(fig, base, transparent=False, extra=None):
    out = []
    for ext in ("png", "svg"):
        p = Path(f"{base}.{ext}")
        p.parent.mkdir(parents=True, exist_ok=True)
        kw = dict(dpi=300, bbox_inches="tight", facecolor="none" if transparent else "white", transparent=transparent)
        if extra:
            kw["bbox_extra_artists"] = extra
        fig.savefig(p, format=ext, **kw)
        out.append(p)
    plt.close(fig)
    return out


def save_csv_it(df, path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, sep=";", decimal=",", encoding="utf-8-sig")
    return Path(path)


def _legend(ax, pos, size, ncol=2, frame=True, below=(0.5, -0.18)):
    prop = {"family": FONT_FAMILY, "size": size}
    kw = dict(frameon=frame, facecolor="white", framealpha=0.92, borderaxespad=0.0, prop=prop)
    if pos == "destra":
        return ax.legend(loc="upper left", bbox_to_anchor=(1.02, 1.0), **kw)
    return ax.legend(loc="upper center", bbox_to_anchor=below, ncol=ncol, **kw)


def build_series(raw_list, mask=None, site=None):
    """Serie orarie continue (media d'area pesata cos(lat), indici calcolati cella per cella) da una lista di raw consecutivi."""
    parts = {}
    import edh_raw as RAW
    blocchi = (r for raw_all in raw_list for _, r in RAW.blocchi(raw_all))   # RawAnnuale (basso consumo): un anno alla volta; Dataset: un blocco come prima
    for raw in blocchi:
        d = E.compute_bio(E.derive(raw))
        for v in ("t2m_c", "d2m_c", "rh", "heat_index", "humidex", "apparent_t", "wind10", "pr_mm_h"):
            if v in d:
                x = E.area_mean(d[v], mask)
                if "site" in x.dims:
                    x = x.sel(site=site) if site is not None else x.isel(site=0)
                parts.setdefault(v, []).append(x.to_series())
        for v in ("u10", "v10"):
            x = E.area_mean(raw[v], mask)
            if "site" in x.dims:
                x = x.sel(site=site) if site is not None else x.isel(site=0)
            parts.setdefault(v, []).append(x.to_series())
        del d
    return {k: pd.concat(v).sort_index().loc[lambda s: ~s.index.duplicated()] for k, v in parts.items()}


def per(s, y0, y1):
    return s[(s.index.year >= y0) & (s.index.year <= y1)]


def daily(s):
    r = s.resample("D")
    return r.min().dropna(), r.max().dropna()


def pct_change(a, b):
    return np.nan if (not np.isfinite(a)) or a == 0 else 100.0 * (b - a) / a


# ---------- radar (conforme all'originale) ----------
def clim_daily(s, y0, y1):
    mn, mx = daily(per(s, y0, y1))
    df = pd.DataFrame({"daily_min": mn, "daily_max": mx})
    return df.groupby([df.index.month, df.index.day]).mean()


def to_366(c):
    mins, maxs = [], []
    for d in pd.date_range("2020-01-01", "2020-12-31"):
        k = (d.month, d.day)
        if k in c.index:
            mins.append(c.loc[k, "daily_min"]); maxs.append(c.loc[k, "daily_max"])
        else:
            mins.append((c.loc[(2, 28), "daily_min"] + c.loc[(3, 1), "daily_min"]) / 2)
            maxs.append((c.loc[(2, 28), "daily_max"] + c.loc[(3, 1), "daily_max"]) / 2)
    return np.array(mins, float), np.array(maxs, float)


def _colors(values, palette):
    cmap = ListedColormap(palette)
    lo, hi = np.nanmin(values), np.nanmax(values)
    if np.isclose(lo, hi):
        return np.tile(cmap(0.5), (len(values), 1))
    norm = BoundaryNorm(np.linspace(lo - 0.01, hi + 0.01, len(palette) + 1), ncolors=len(palette), clip=True)
    return cmap(norm(np.clip(values, lo, hi)))


def plot_radar(ch, cf, title, lh, lf, base, size=18):
    set_style(size)
    mnh, mxh = to_366(ch); mnf, mxf = to_366(cf)
    n = 366
    ang = np.linspace(0, 2 * np.pi, n, endpoint=False)
    y0 = np.floor(min(np.nanmin(mnh), np.nanmin(mnf)) - 2); y1 = np.ceil(max(np.nanmax(mxh), np.nanmax(mxf)) + 2)
    fig, ax = plt.subplots(figsize=(12, 12), subplot_kw={"projection": "polar"})
    ax.set_frame_on(False); ax.set_theta_direction(-1); ax.set_ylim(y0, y1); ax.set_xticks([])
    yt = np.arange(int(np.floor(y0 / 5) * 5), int(np.ceil(y1 / 5) * 5) + 1, 5)
    ax.set_yticks(yt); ax.set_yticklabels([f"{int(t)} °C" for t in yt], fontsize=size * 0.6); ax.grid(axis="y", ls="-", alpha=0.3, color="gray", lw=0.5)
    d0 = 0
    for i, g in enumerate((31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)):
        ac = 2 * np.pi * d0 / n + np.pi * g / n
        if i % 2 == 0:
            ax.bar(ac - np.pi / 2, y1 - y0, bottom=y0, width=2 * np.pi * g / n, color="lightgray", alpha=0.25, lw=0)
        ax.text(ac - np.pi / 2, y1 - 0.03 * (y1 - y0), calendar.month_abbr[i + 1], ha="center", va="center", fontsize=size)
        d0 += g
    ax.bar(ang - np.pi / 2, mxh - mnh, width=2 * np.pi / n, bottom=mnh, color=_colors(mxh, COL_HIST), alpha=0.4, lw=0)
    ax.bar(ang - np.pi / 2, mxf - mnf, width=2 * np.pi / n, bottom=mnf, color=_colors(mxf, COL_FUT), alpha=0.6, lw=0)
    ax.legend(handles=[Patch(facecolor="#4376ce", alpha=0.6, label=lh), Patch(facecolor="#ff6347", alpha=0.7, label=lf)],
              loc="lower right", bbox_to_anchor=(1.16, 1.0), frameon=False, fontsize=size * 0.75)
    ax.set_title(title, fontsize=size * 1.1, pad=25)
    return save(fig, base, transparent=True)


# ---------- soglie di temperatura mensili ----------
def threshold_climatology(s, y0, y1):
    mn, mx = daily(per(s, y0, y1))
    fl = pd.DataFrame({"gelo": mn < THR["frost"], "caldi": mx > THR["summer"], "tropicali": mn > THR["tropical"]}).astype(float)
    mon = fl.resample("MS").mean() * 100
    clim = mon.groupby(mon.index.month).mean().reindex(range(1, 13))
    tot = fl.resample("MS").sum().sum() / max(len(np.unique(fl.index.year)), 1)
    return clim, tot


def plot_thresholds(s, scenario, scheme, p1, p2, location, outdir, size=FONT_SIZE):
    set_style(size); f = fs(size)
    c1, t1 = threshold_climatology(s, *p1); c2, t2 = threshold_climatology(s, *p2)
    cf, cs, ct = ("#000080", "#8B0000", "#C71585") if scheme == "blues" else ("#006400", "#B8860B", "#8B008B")
    lw, ms = 4, 10
    lab1, lab2 = f"{p1[0]}-{p1[1]}", f"{p2[0]}-{p2[1]}"
    fig, ax = plt.subplots(figsize=(12, 6))
    for col, name, c in (("gelo", "Giorni di gelo (< 0 °C)", cf), ("caldi", "Giorni caldi (> 25 °C)", cs), ("tropicali", "Notti tropicali (> 20 °C)", ct)):
        ax.plot(c1.index, c1[col], marker="o", ms=ms, mec="white", mew=1.8, label=f"{name} {lab1}", color=c, lw=lw, ls="--", alpha=0.70)
        ax.plot(c2.index, c2[col], marker="o", ms=ms, mec="white", mew=1.8, label=f"{name} {lab2}", color=c, lw=lw, ls="-", alpha=1.0)
    ax.legend(framealpha=0, loc="upper left", prop={"family": FONT_FAMILY, "size": f["legenda"] * 0.75})
    ax.set_xlabel("Mese", fontsize=f["label"]); ax.set_ylabel("Percentuale di giorni [%]", fontsize=f["label"])
    ax.set_xticks(range(1, 13)); ax.set_xticklabels([calendar.month_abbr[i] for i in range(1, 13)], fontsize=f["tick"])
    ax.set_ylim(0, 100)
    ax.set_title(f"{location}: soglie di temperatura — {scenario}\nConfronto {lab1} vs {lab2}", fontsize=f["titolo"], pad=18)
    fig.tight_layout()
    files = save(fig, outdir / "Grafici" / f"soglie_temperatura_{scenario}_{lab1}_vs_{lab2}")
    rows = [dict(scenario=scenario, indicatore=n, periodo_storico=lab1, periodo_futuro=lab2, valore_storico_medio_annuo=a, valore_futuro_medio_annuo=b,
                 differenza_assoluta_giorni_anno=b - a, differenza_percentuale=pct_change(a, b))
            for n, a, b in (("Giorni di gelo (Tmin < 0 °C)", t1["gelo"], t2["gelo"]), ("Giorni caldi (Tmax > 25 °C)", t1["caldi"], t2["caldi"]),
                            ("Notti tropicali (Tmin > 20 °C)", t1["tropicali"], t2["tropicali"]))]
    return files, pd.DataFrame(rows)


# ---------- massimi annui con trend, giorni per classe ----------
def class_days(dmax, classes):
    yrs = sorted(set(dmax.index.year))
    out = {"anno": yrs}
    for lo, hi, lab in classes:
        out[lab] = [int(((dmax[dmax.index.year == y] >= lo) & (dmax[dmax.index.year == y] < hi)).sum()) for y in yrs]
    return pd.DataFrame(out)


def _trend(s):
    y, v = s.index.year.to_numpy(), s.to_numpy(float)
    ok = np.isfinite(v)
    k = np.polyfit(y[ok], v[ok], 1) if ok.sum() > 2 else (np.nan, np.nan)
    return float(k[0]), float(k[1])


def plot_annual_max(series_by_scen, classes, label, location, outdir, size=FONT_SIZE, pos=LEGEND_POS, key="annual"):
    set_style(size); f = fs(size)
    pal = {0: ("#00A6A6", "#007A7A"), 1: ("#FF4D6D", "#C1121F")}
    mx = {k: v.resample("YE").max().dropna() for k, v in series_by_scen.items()}
    top = max(float(m.max()) for m in mx.values()); yup = max(top + 2, classes[-1][0] + 2)
    fig, ax = plt.subplots(figsize=(12, 8))
    for (lo, hi, lab), c, a in zip(classes, BAND_COLORS, BAND_ALPHA):
        rng = f"{lo:g}–{hi:g}" if np.isfinite(hi) else f"≥ {lo:g}"
        ax.axhspan(lo, min(hi, yup), color=c, alpha=a, label=f"{lab} ({rng} °C)")
    slopes = {}
    for i, (name, m) in enumerate(mx.items()):
        c1, c2 = pal[min(i, 1)] if len(mx) > 1 else pal[1]
        yrs = m.index.year.to_numpy(); k, b = _trend(m); slopes[name] = k
        ax.plot(yrs, m.values, label=f"{name} massimo annuo", color=c1, alpha=0.8, ls="-", lw=1.8)
        ax.plot(yrs, k * yrs + b, label=f"Trend {name} ({k:+.3f} °C/anno)", color=c2, ls="-.", lw=2.4)
    miny = min(m.index.year.min() for m in mx.values()); maxy = max(m.index.year.max() for m in mx.values())
    ax.set_title(f"Andamento indice {label} — {location} {miny}–{maxy}\nMassimi annuali, trend lineari e fasce di rischio", fontsize=f["titolo"], fontweight="bold", pad=15)
    ax.set_xlabel("Anno", fontsize=f["label"]); ax.set_ylabel(f"Indice {label} [°C]", fontsize=f["label"])
    ax.grid(True, linestyle=":", alpha=0.6); ax.set_ylim(top=yup)
    ax.set_xlim(min(1980, miny - 1), max(2070, maxy)); ax.xaxis.set_major_locator(MultipleLocator(10)); ax.tick_params(axis="both", labelsize=f["tick"])
    leg = _legend(ax, pos, f["legenda"])
    fig.tight_layout()
    return save(fig, outdir / "Grafici" / f"{key}_massimi_annui_trend", extra=(leg,)), slopes


def plot_class_bars(df_annual, classes, label, location, outdir, size=FONT_SIZE, pos=LEGEND_POS, key="annual"):
    set_style(size); f = fs(size)
    scen = list(df_annual["scenario"].unique()); n = len(scen)
    fig, axes = plt.subplots(n, 1, figsize=(13, 4.5 * n + (0 if n > 1 else 1)), sharex=True, sharey=True, squeeze=False)
    axes = axes[:, 0]
    for ax, sc in zip(axes, scen):
        d = df_annual[df_annual["scenario"] == sc].sort_values("anno"); bottom = np.zeros(len(d))
        for (lo, hi, lab), c in zip(classes, CLASS_COLORS):
            rng = f"{lo:g}–{hi:g}" if np.isfinite(hi) else f"≥ {lo:g}"
            ax.bar(d["anno"], d[lab], bottom=bottom, color=c, width=0.85, label=f"{lab} ({rng} °C)", alpha=0.88)
            bottom += d[lab].to_numpy()
        ax.set_title(sc, fontsize=f["titolo"], fontweight="bold"); ax.set_ylabel("Giorni/anno", fontsize=f["label"])
        ax.grid(True, axis="y", linestyle=":", alpha=0.5); ax.xaxis.set_major_locator(MultipleLocator(10)); ax.tick_params(axis="both", labelsize=f["tick"])
    axes[-1].set_xlabel("Anno", fontsize=f["label"])
    h, l = axes[0].get_legend_handles_labels()
    leg = fig.legend(h, l, loc="upper center", bbox_to_anchor=(0.5, 0.01), ncol=2, frameon=True, facecolor="white", framealpha=0.92, prop={"family": FONT_FAMILY, "size": f["legenda"]})
    fig.suptitle(f"{location}: giorni annui di superamento delle soglie {label}", fontsize=f["titolo"], fontweight="bold", y=0.98)
    fig.tight_layout(rect=(0, 0.16 if n > 1 else 0.22, 1, 0.95))
    return save(fig, outdir / "Grafici" / f"{key}_giorni_superamento", extra=(leg,))


# ---------- warming stripes ----------
def stripes_values(s):
    ann = s.resample("YE").mean(); years = ann.index.year.tolist()
    y0 = years[0]; norm = ann[(ann.index.year >= y0) & (ann.index.year <= y0 + 9)]
    clim = ann[(ann.index.year >= y0 + 10)].mean()
    return years, ((ann - clim) / (norm.std() * 3.0)).to_numpy(), (y0, y0 + 9)


def plot_stripes(s, scenario, location, outdir, giorno="", size=FONT_SIZE):
    set_style(size); f = fs(size)
    years, vals, norm = stripes_values(s)
    cmap = ListedColormap(STRIPES); norm_ = BoundaryNorm(np.linspace(-1.01, 1.01, len(STRIPES) + 1), ncolors=len(STRIPES), clip=True)
    cols = cmap(norm_(np.clip(vals, -1, 1)))
    fig = plt.figure(figsize=(8, 4)); ax = plt.gca()
    ax.bar(years, height=1, width=1.0, color=cols, align="center", edgecolor="none")
    ax.set_xticks(np.arange(1940, 2100, 5)); ax.set_xticklabels([str(x) for x in np.arange(1940, 2100, 5)], rotation=90, fontsize=f["tick"])
    ax.set_xlim(years[0] - 0.5, years[-1] + 0.5); ax.yaxis.set_visible(False); ax.set_xlabel("Anno", fontsize=f["label"])
    ax.set_title(f"{location}: Anomalia Termica {giorno} [°C]\n  {scenario} ({years[0]}-{years[-1]})\n", fontsize=f["titolo"])
    ax.xaxis.set_minor_locator(MultipleLocator(1))
    for sp in ax.spines.values():
        sp.set_visible(False)
    fig.tight_layout()
    return save(fig, outdir / "Grafici" / f"Anomalia_T_{scenario}_{years[0]}-{years[-1]}", transparent=True), norm


# ---------- rosa dei venti ----------
def _wind_df(u, v, y0, y1):
    d = pd.DataFrame({"u": per(u, y0, y1), "v": per(v, y0, y1)}).dropna()
    d["kmh"] = np.hypot(d.u, d.v) * 3.6
    d["dir"] = (np.degrees(np.arctan2(-d.u, -d.v)) + 360) % 360
    return d


def wind_cutoffs(d):
    ev = max(2, int(np.round(float(np.nanmedian(d["kmh"])) / 2.0) * 2))
    return [0, max(1, int(ev / 2)), ev, int(ev * 1.5)]


def _wind_pct(d, cut, nb=16):
    sect = (np.floor(((d["dir"] + 180 / nb) % 360) / (360 / nb))).astype(int)
    labs = [f"< {cut[1]:.0f}", f"{cut[1]:.0f} - < {cut[2]:.0f}", f"{cut[2]:.0f} - < {cut[3]:.0f}", f"≥ {cut[3]:.0f}"]
    cls = np.select([d["kmh"] < cut[1], d["kmh"] < cut[2], d["kmh"] < cut[3]], [0, 1, 2], 3)
    t = pd.crosstab(sect, cls).reindex(index=range(nb), columns=range(4), fill_value=0)
    return 100.0 * t / len(d), labs


def plot_wind_rose(u, v, scenario, scheme, p1, p2, location, outdir, size=FONT_SIZE, pos=LEGEND_POS):
    set_style(size); f = fs(size)
    d1, d2 = _wind_df(u, v, *p1), _wind_df(u, v, *p2)
    cut = wind_cutoffs(pd.concat([_wind_df(u, v, *p1)[["kmh"]], _wind_df(u, v, *p2)[["kmh"]]]))
    b1, labs = _wind_pct(d1, cut); b2, _ = _wind_pct(d2, cut)
    nb = 16; width = 0.90 * 2 * np.pi / nb; ang = np.linspace(0, 2 * np.pi, nb, endpoint=False) - np.pi / 2
    ylim = max(b1.sum(axis=1).max(), b2.sum(axis=1).max()) + 2
    ch, cfu = WIND_COLORS[scheme]
    fig, ax = plt.subplots(figsize=(11, 11), subplot_kw={"projection": "polar"})
    ax.set_theta_direction(-1); ax.set_ylim(0, ylim); ax.set_xticks([]); ax.grid(alpha=0.45, linestyle=":"); ax.tick_params(axis="y", labelsize=f["tick"])
    for i, a in enumerate(np.arange(0, 360, 45)):
        ax.text(np.deg2rad(a) - np.pi / 2, ylim * 0.95, DIR_LABELS[i], ha="center", va="center", fontsize=f["tick"], fontweight="bold")
    for i in range(4):
        ax.bar(ang - 0.15, b1[i].values, width=width * 0.40, bottom=b1.iloc[:, :i].sum(axis=1).values, color=ch[i], alpha=0.82, label=f"{p1[0]}-{p1[1]}: {labs[i]} km/h")
    for i in range(4):
        ax.bar(ang + 0.15, b2[i].values, width=width * 0.40, bottom=b2.iloc[:, :i].sum(axis=1).values, color=cfu[i], alpha=0.82, label=f"{p2[0]}-{p2[1]}: {labs[i]} km/h")
    ax.set_title(f"{location}: rosa dei venti — {scenario}\nConfronto {p1[0]}-{p1[1]} vs {p2[0]}-{p2[1]}", fontsize=f["titolo"], pad=22)
    leg = _legend(ax, pos, f["legenda"], below=(0.5, -0.10)); fig.tight_layout()
    return save(fig, outdir / "Grafici" / f"rosa_venti_{scenario}_{p1[0]}_{p1[1]}_vs_{p2[0]}_{p2[1]}", extra=(leg,))


# ---------- precipitazioni ----------
def precip_monthly(pr, y0, y1):
    m = per(pr, y0, y1).resample("ME").sum()
    return m.groupby(m.index.month).mean().reindex(range(1, 13)), float(per(pr, y0, y1).resample("YE").sum().mean())


def plot_precip_monthly(pr, scenario, p1, p2, location, outdir, size=18, pos=LEGEND_POS):
    set_style(size); f = fs(size)
    c1, a1 = precip_monthly(pr, *p1); c2, a2 = precip_monthly(pr, *p2)
    ylim = max(1.0, float(np.nanmax(np.r_[c1.values, c2.values])) * 1.15)
    fig, ax = plt.subplots(figsize=(12, 7)); mth = np.arange(1, 13); bw = 0.38
    b1 = ax.bar(mth - bw / 2, c1.values, width=bw, color="#596CAA", label=f"{p1[0]}-{p1[1]}", edgecolor="white", alpha=0.85, clip_on=False)
    b2 = ax.bar(mth + bw / 2, c2.values, width=bw, color="#DC143C", label=f"{p2[0]}-{p2[1]}", edgecolor="white", alpha=0.85, clip_on=False)
    off = max(ylim * 0.012, 0.5)
    for bars, col in ((b1, "#3E4E82"), (b2, "#A50E2A")):
        for b in bars:
            if np.isfinite(b.get_height()):
                ax.text(b.get_x() + b.get_width() / 2, b.get_height() + off, f"{b.get_height():.0f}", ha="center", va="bottom", fontsize=f["valori"], color=col, fontweight="bold")
    leg = _legend(ax, pos, f["legenda"], frame=False, below=(0.5, -0.13))
    ax.set_xlabel("Mese", fontsize=f["label"]); ax.set_ylabel("Precipitazioni [mm]", fontsize=f["label"])
    ax.set_xticks(mth); ax.set_xticklabels([calendar.month_abbr[i] for i in mth], fontsize=f["tick"]); ax.set_ylim(0, ylim)
    ax.grid(axis="y", linestyle=":", alpha=0.45); ax.set_axisbelow(True)
    ax.set_title(f"{location}: precipitazioni totali medie mensili — {scenario}\nConfronto {p1[0]}-{p1[1]} vs {p2[0]}-{p2[1]}", fontsize=f["titolo"], pad=15)
    fig.tight_layout()
    return save(fig, outdir / "Grafici" / f"precipitazioni_medie_mensili_{scenario}_{p1[0]}_{p1[1]}_vs_{p2[0]}_{p2[1]}", extra=(leg,)), (a1, a2)


def log10_bins(mx, mn=MIN_BIN_MMH, extra=EXTRA_DECADES):
    if not np.isfinite(mx) or mx <= mn:
        return np.array([0.0, mn, mn * 10, mn * 100])
    return np.unique(np.concatenate(([0.0], 10.0 ** np.arange(int(np.floor(np.log10(mn))), int(np.ceil(np.log10(mx))) + extra + 1))))


def _filter3(s):
    m, sd = s.mean(), s.std()
    return s.copy() if (not np.isfinite(sd) or sd == 0) else s.where((s >= m - 3 * sd) & (s <= m + 3 * sd))


def intensity_stats(pr, y0, y1):
    h = per(pr, y0, y1).resample("h").sum(min_count=1).dropna(); rain = h[h >= MIN_BIN_MMH]; flt = _filter3(h)
    return dict(h=h, media_tutte=float(h.mean()), media_piovose=float(rain.mean()) if len(rain) else 0.0, max_filtrato=float(flt.max()))


def plot_intensity(pr, scenario, p1, p2, location, outdir, size=18, pos=LEGEND_POS):
    set_style(size); f = fs(size)
    r1, r2 = intensity_stats(pr, *p1), intensity_stats(pr, *p2)
    edges = log10_bins(max(r1["h"].max(), r2["h"].max()))
    h1 = 100.0 * np.histogram(r1["h"].values, bins=edges)[0] / len(r1["h"]); h2 = 100.0 * np.histogram(r2["h"].values, bins=edges)[0] / len(r2["h"])
    labels = [(f"0–{edges[1]:g}\nmm/h" if edges[i] == 0 else (f"≥ {edges[i]:g}\nmm/h" if i == len(edges) - 2 else f"{edges[i]:g}–{edges[i + 1]:g}\nmm/h")) for i in range(len(edges) - 1)]
    x = np.arange(len(labels)); bw = 0.38
    fig, ax = plt.subplots(figsize=(14, 8))
    b1 = ax.bar(x - bw / 2, h1, width=bw, color="#596DAB", edgecolor="white", linewidth=0.8, alpha=0.90, label=f"{p1[0]}-{p1[1]}")
    b2 = ax.bar(x + bw / 2, h2, width=bw, color="#DC143C", edgecolor="white", linewidth=0.8, alpha=0.85, label=f"{p2[0]}-{p2[1]}")
    off = max(max(h1.max(), h2.max()) * 0.012, 0.05)
    for bars, vals, col in ((b1, h1, "#263A74"), (b2, h2, "#8F1428")):
        for b, v in zip(bars, vals):
            if v > 0:
                ax.text(b.get_x() + b.get_width() / 2, v + off, f"{v:.2f}%", ha="center", va="bottom", rotation=90, fontsize=f["valori"] * 8 / 7, color=col, fontweight="bold", clip_on=False)
    ax.set_xticks(x); ax.set_xticklabels(labels, fontsize=f["tick"]); ax.grid(axis="y", linestyle="--", alpha=0.35); ax.set_axisbelow(True)
    ax.set_xlabel("Classi di intensità di precipitazione [mm/h]", fontsize=f["label"]); ax.set_ylabel("Frequenza [% delle ore]", fontsize=f["label"])
    leg = _legend(ax, pos, f["legenda"], frame=False, below=(0.5, -0.30))
    txt = "\n".join(f"{n}: media tutte le ore = {r['media_tutte']:.3f} mm/h | media ore piovose = {r['media_piovose']:.2f} mm/h | max filtrato = {r['max_filtrato']:.2f} mm/h" for n, r in (("Storico", r1), ("Futuro", r2)))
    ax.text(0.5, -0.46, txt, transform=ax.transAxes, ha="center", va="top", fontsize=f["stat"])
    ax.set_title(f"{location}: distribuzione dell'intensità di precipitazione — {scenario}\nConfronto {p1[0]}-{p1[1]} vs {p2[0]}-{p2[1]}", fontsize=f["titolo"], pad=15)
    fig.tight_layout()
    return save(fig, outdir / "Grafici" / f"intensita_precipitazioni_{scenario}_{p1[0]}_{p1[1]}_vs_{p2[0]}_{p2[1]}", extra=(leg,))


def plot_apparent(series_by_scen, location, outdir, size=FONT_SIZE, pos=LEGEND_POS):
    set_style(size); f = fs(size)
    mx = {k: v.resample("YE").max().dropna() for k, v in series_by_scen.items()}
    fig, ax = plt.subplots(figsize=(12, 7))
    for i, (name, m) in enumerate(mx.items()):
        yrs = m.index.year.to_numpy(); k, b = _trend(m); c = ("limegreen", "salmon")[min(i, 1)] if len(mx) > 1 else "salmon"
        ax.plot(yrs, m.values, label=f"{name} — massima annuale", color=c, alpha=0.8, lw=1.8)
        ax.plot(yrs, k * yrs + b, label=f"Trend {name} ({k:+.3f} °C/anno)", color=c, ls="-.", lw=2.4)
    miny = min(m.index.year.min() for m in mx.values()); maxy = max(m.index.year.max() for m in mx.values())
    ax.set_title(f"{location}: temperatura apparente — massimi annuali e trend", fontsize=f["titolo"], fontweight="bold", pad=15)
    ax.set_xlabel("Anno", fontsize=f["label"]); ax.set_ylabel("Temperatura apparente [°C]", fontsize=f["label"]); ax.grid(True, linestyle=":", alpha=0.6)
    ax.set_xlim(min(1980, miny - 1), max(2070, maxy)); ax.xaxis.set_major_locator(MultipleLocator(10)); ax.tick_params(axis="both", labelsize=f["tick"])
    leg = _legend(ax, pos, f["legenda"], below=(0.5, -0.15)); fig.tight_layout()
    return save(fig, outdir / "Grafici" / "temperatura_apparente_massimi_trend", extra=(leg,))


# ---------- orchestrazione ----------
def run_cmcc(series_by_scen, p1, p2, outdir, location="area", scheme_t="blues", scheme_w="rcp85", size=FONT_SIZE):
    """series_by_scen: {nome_scenario: dict di serie orarie da build_series}. p1, p2: (anno_inizio, anno_fine) storico e futuro."""
    outdir = Path(outdir) / "cmcc"; files, diff = [], []
    for name, S in series_by_scen.items():
        lab1, lab2 = f"{p1[0]}-{p1[1]}", f"{p2[0]}-{p2[1]}"
        files += plot_radar(clim_daily(S["t2m_c"], *p1), clim_daily(S["t2m_c"], *p2), f"{location}: temperature dell'aria — {name}\nStorico {lab1} · Scenario {lab2}", f"Storico {lab1}", f"{name} {lab2}", outdir / "Grafici" / f"radar_T_{name}_{lab1}_vs_{lab2}")
        fl, d = plot_thresholds(S["t2m_c"], name, scheme_t, p1, p2, location, outdir, size); files += fl; diff.append(d)
        f2, _ = plot_stripes(S["t2m_c"], name, location, outdir, size=size); files += f2
        files += plot_wind_rose(S["u10"], S["v10"], name, scheme_w, p1, p2, location, outdir, size)
        if "pr_mm_h" in S:
            f3, _ = plot_precip_monthly(S["pr_mm_h"], name, p1, p2, location, outdir, 18); files += f3
            files += plot_intensity(S["pr_mm_h"], name, p1, p2, location, outdir, 18)
    for key, var, classes, label in (("heat_index", "heat_index", HI_CLASSES, "Heat Index"), ("humidex", "humidex", HX_CLASSES, "Humidex")):
        ann = []
        for name, S in series_by_scen.items():
            dm = S[var].resample("D").max().dropna(); d = class_days(dm, classes); d.insert(0, "scenario", name); ann.append(d)
        dfa = pd.concat(ann, ignore_index=True)
        fl, sl = plot_annual_max({n: S[var] for n, S in series_by_scen.items()}, classes, label, location, outdir, size, key=key); files += fl
        files += plot_class_bars(dfa, classes, label, location, outdir, size, key=key)
        files.append(save_csv_it(dfa, outdir / "Tabelle" / f"{key}_serie_annuali.csv"))
    files += plot_apparent({n: S["apparent_t"] for n, S in series_by_scen.items()}, location, outdir, size)
    dd = pd.concat(diff, ignore_index=True)
    files.append(save_csv_it(dd, outdir / "Tabelle" / "differenze_soglie_temperatura.csv"))
    return files
