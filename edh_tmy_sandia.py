# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Anno tipo con persistenza e raccordo dei mesi (stile Sandia) sopra edh_weather_years.

INTERPRETAZIONE documentata del metodo Sandia/TMY2-TMY3 e ISO 15927-4, NON una reimplementazione validata:
- punteggio dei mesi: FS pesata di edh_weather_years (T, UR, GHI giornalieri), non i nove indici Sandia;
- persistenza: serie di giorni sopra il 67 percentile / sotto il 33 percentile della T media giornaliera e sotto il
  33 percentile della GHI giornaliera, sui 5 mesi candidati (percentili sul mese di calendario di tutti gli anni);
- raccordo: rampa di offset su +/- 6 h attorno alle giunzioni (non il 'curve fitting' originale).
"""
import csv
import numpy as np
import pandas as pd
import edh_weather_years as W


def run_stats(flag, min_run=1):
    """(numero di sequenze, lunghezza massima) di True consecutivi con lunghezza >= min_run."""
    runs, n = [], 0
    for v in np.asarray(flag, bool):
        if v:
            n += 1
        else:
            if n >= min_run:
                runs.append(n)
            n = 0
    if n >= min_run:
        runs.append(n)
    return len(runs), (max(runs) if runs else 0)


def choose_by_persistence(cands):
    """cands: dict con 'runs_total' e 'max_len', ordinati dal miglior punteggio. Ritorna (indice, log).
    Passi: scarta i mesi senza sequenze, poi quelli con la sequenza piu lunga, poi quelli con piu sequenze
    (ogni criterio solo se i valori non sono tutti uguali, quindi non puo svuotare l'elenco); sceglie il primo rimasto."""
    keep, log = list(range(len(cands))), []
    zero = [i for i in keep if cands[i]["runs_total"] == 0]
    if zero and len(zero) < len(keep):
        keep = [i for i in keep if i not in zero]
        log.append(("senza sequenze", [cands[i]["year"] for i in zero]))
    for key, label in (("max_len", "sequenza piu lunga"), ("runs_total", "piu sequenze")):
        vals = [cands[i][key] for i in keep]
        if max(vals) != min(vals):
            drop = [i for i in keep if cands[i][key] == max(vals)]
            keep = [i for i in keep if i not in drop]
            log.append((label, [cands[i]["year"] for i in drop]))
    return keep[0], log


def _es(t):
    return 6.112 * np.exp(17.62 * t / (243.12 + t))


def _excess(a, i, circular=False):
    """Salto in eccesso alla giunzione i: passo osservato meno il passo orario 'naturale' (media dei due passi adiacenti)."""
    n = len(a)
    prev = (i - 1) % n
    def step(x, y):
        d = x - y
        return ((d + 180) % 360) - 180 if circular else d
    return step(a[i], a[prev]) - 0.5 * (step(a[(i + 1) % n], a[i]) + step(a[prev], a[(prev - 1) % n]))


def smooth_junctions(frame, hours=6, linear=("temp_air", "temp_dew", "pressure", "wind_speed"),
                     circular=("wind_direction",), wrap=False):
    """Rampa di offset attorno alle giunzioni di mese: x(i+k) -= D*w_k, x(i-1-k) += D*w_k, w_k = 0.5*(hours-k)/hours,
    con D = salto in eccesso rispetto al passo orario naturale. Il ciclo giornaliero resta intatto e il passo alla
    giunzione diventa quello naturale; fuori dalla finestra nulla cambia. Radiazione e infrarosso NON vengono modificati.
    UR ricalcolata da T e Td nelle sole ore toccate. Con una sola serie e un tipo di dato per variabile la correzione e indicativa."""
    out = frame.copy()
    n = len(out)
    idx = out.index
    junctions = [i for i in range(1, n) if idx[i].day == 1 and idx[i].hour == 0 and idx[i - 1].month != idx[i].month]
    if wrap:
        junctions.append(0)
    arrays = {c: out[c].to_numpy(float).copy() for c in list(linear) + list(circular)}
    touched, report = set(), []
    for i in junctions:
        before = float(_excess(arrays["temp_air"], i))
        ta0 = arrays["temp_air"]
        natural = 0.5 * ((ta0[(i + 1) % n] - ta0[i]) + (ta0[(i - 1) % n] - ta0[(i - 2) % n]))
        for c in list(linear) + list(circular):
            circ = c in circular
            d = _excess(arrays[c], i, circ)
            for k in range(hours):
                w = 0.5 * (hours - k) / hours
                arrays[c][(i + k) % n] -= d * w
                arrays[c][(i - 1 - k) % n] += d * w
                if circ:
                    arrays[c][(i + k) % n] %= 360
                    arrays[c][(i - 1 - k) % n] %= 360
        for k in range(hours):
            touched.update([(i + k) % n, (i - 1 - k) % n])
        report.append({"giunzione": str(idx[i]), "salto_T_prima_C": round(before, 3), "_i": i, "_nat": float(natural)})
    for c, a in arrays.items():
        out[c] = a
    out["wind_speed"] = out["wind_speed"].clip(lower=0)
    out["temp_dew"] = np.minimum(out["temp_dew"], out["temp_air"])
    if touched:
        pos = np.array(sorted(touched))
        t, td = out["temp_air"].to_numpy()[pos], out["temp_dew"].to_numpy()[pos]
        rh = out["relative_humidity"].to_numpy().copy()
        rh[pos] = np.clip(100 * _es(td) / _es(t), 0, 100)
        out["relative_humidity"] = rh
    ta = out["temp_air"].to_numpy(float)
    for r in report:
        i, nat = r.pop("_i"), r.pop("_nat")
        r["salto_T_dopo_C"] = round(float(ta[i] - ta[(i - 1) % n] - nat), 3)
    return out, report


def typical_year_sandia(frame, weights=None, min_years=10, n_candidates=5, min_run=1, smooth_hours=6, wrap=False):
    """Anno tipo con persistenza e raccordo. Ritorna (frame 2001 di 8760 ore, info)."""
    years = W.complete_years(frame)
    _, base = W.typical_year(frame, weights, min_years)
    scores = pd.DataFrame(base["scores"])
    f = W._noleap(frame.loc[frame.index.year.isin(years)])
    daily = pd.DataFrame({"temp_air": f.temp_air.resample("D").mean(), "ghi": f.ghi.resample("D").sum(min_count=24)}).dropna()
    parts, selected, detail = [], [], []
    for m in range(1, 13):
        pool = daily[daily.index.month == m]
        q33t, q67t = np.percentile(pool.temp_air, [33, 67])
        q33g = np.percentile(pool.ghi, 33)
        top = scores[scores.month == m].sort_values(["fs_score", "year"]).head(n_candidates)
        cands = []
        for _, r in top.iterrows():
            s = pool[pool.index.year == int(r.year)]
            w_n, w_l = run_stats(s.temp_air > q67t, min_run)
            c_n, c_l = run_stats(s.temp_air < q33t, min_run)
            d_n, d_l = run_stats(s.ghi < q33g, min_run)
            cands.append(dict(year=int(r.year), fs_score=round(float(r.fs_score), 5), runs_warm=w_n, len_warm=w_l,
                              runs_cool=c_n, len_cool=c_l, runs_dull=d_n, len_dull=d_l,
                              runs_total=w_n + c_n + d_n, max_len=max(w_l, c_l, d_l)))
        k, log = choose_by_persistence(cands)
        year = cands[k]["year"]
        parts.append(f[(f.index.month == m) & (f.index.year == year)])
        selected.append({"month": m, "year": year})
        detail.append({"month": m, "candidates": cands, "selected_year": year, "exclusions": log})
    out = pd.concat(parts).copy()
    out["source_timestamp"] = out.index.astype(str)
    out.index = pd.date_range("2001-01-01", periods=8760, freq="h")
    smoothed, junctions = smooth_junctions(out, smooth_hours, wrap=wrap)
    W.validate(smoothed)
    info = {"method": "FS pesata + persistenza (T alta/bassa, GHI bassa) + raccordo a rampa; interpretazione, non TMY certificato",
            "years": years, "selected_months": selected, "persistence": detail, "junctions": junctions,
            "wrap": wrap, "smooth_hours": smooth_hours, "min_run": min_run,
            "not_smoothed": ["ghi", "dni", "dhi", "infrared"]}
    return smoothed, info


EPW_MISSING = {10: "9999", 11: "9999", 16: "999999", 17: "999999", 18: "999999", 19: "9999", 22: "99", 23: "99",
               24: "9999", 25: "99999", 26: "9", 27: "999999999", 28: "999", 29: ".999", 30: "999", 31: "99",
               32: "999", 33: "999", 34: "99"}
EPW_RANGES = {6: (-70, 70), 7: (-70, 70), 8: (0, 110), 9: (31000, 120000), 12: (0, 1500), 13: (0, 2000),
              14: (0, 2000), 15: (0, 2000), 20: (0, 360), 21: (0, 40)}


def check_epw(path):
    """Lettore di controllo del file EPW (codice indipendente da export_epw, NON EnergyPlus): intestazione, 8760 righe x 35 campi,
    sequenza di data/ora, intervalli dei campi dell'EPW data dictionary, codici 'missing' dei campi opzionali, T/Td/UR coerenti."""
    rows = list(csv.reader(open(path, encoding="utf-8")))
    problems = []
    keys = ["LOCATION", "DESIGN CONDITIONS", "TYPICAL/EXTREME PERIODS", "GROUND TEMPERATURES",
            "HOLIDAYS/DAYLIGHT SAVINGS", "COMMENTS 1", "COMMENTS 2", "DATA PERIODS"]
    if [r[0] for r in rows[:8]] != keys:
        problems.append("intestazione: record o ordine diversi dal previsto")
    data = rows[8:]
    if len(data) != 8760:
        problems.append(f"righe dati {len(data)} != 8760")
    bad_len = [i for i, r in enumerate(data) if len(r) != 35]
    if bad_len:
        problems.append(f"{len(bad_len)} righe con campi != 35 (prima: {bad_len[0]})")
    if problems:
        return {"ok": False, "problems": problems}
    exp = pd.date_range("2001-01-01", periods=8760, freq="h")
    got = [(int(r[1]), int(r[2]), int(r[3]), int(r[4])) for r in data]
    want = [(t.month, t.day, t.hour + 1, 60) for t in exp]
    seq_bad = [i for i, (a, b) in enumerate(zip(got, want)) if a != b]
    if seq_bad:
        problems.append(f"{len(seq_bad)} righe con data/ora/minuto non attesi (prima: {seq_bad[0]})")
    for col, miss in EPW_MISSING.items():
        vals = {r[col] for r in data}
        if vals != {miss}:
            problems.append(f"campo {col}: valori {sorted(vals)[:3]} invece del codice missing '{miss}'")
    for col, (lo, hi) in EPW_RANGES.items():
        a = np.array([float(r[col]) for r in data])
        if not np.isfinite(a).all() or a.min() < lo or a.max() > hi:
            problems.append(f"campo {col} fuori dall'intervallo [{lo}, {hi}]: min {a.min():.2f} max {a.max():.2f}")
    t, td, rh = (np.array([float(r[c]) for r in data]) for c in (6, 7, 8))
    err = np.abs(100 * _es(td) / _es(t) - rh)
    if np.quantile(err, 0.99) > 1.0:
        problems.append(f"UR incoerente con T e Td (99 percentile dell'errore {np.quantile(err, .99):.2f} punti %)")
    if (td > t + 0.1).any():
        problems.append("Td maggiore di T")
    return {"ok": not problems, "problems": problems, "rh_err_p99": float(np.quantile(err, .99))}
