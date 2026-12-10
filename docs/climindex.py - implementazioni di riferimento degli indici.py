# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""
climindex.py - implementazioni di riferimento (NumPy) di indici climatici, di comfort, salute,
agro-climatici e di bias adjustment, calcolabili da variabili CMIP6 / NEX-GDDP / ERA5.

Convenzioni
-----------
- Tutte le funzioni sono vettorializzate: accettano scalari, ndarray o xarray.DataArray
  (si usano solo operatori e ufuncs NumPy).
- Temperature in gradi Celsius, salvo indicazione diversa. CMIP6 fornisce tas/tasmax/tasmin in K,
  pr in kg m-2 s-1, huss in kg/kg, hurs in %, ps in Pa, sfcWind in m/s, rsds/rlds in W m-2.
  Usare le funzioni di conversione `k_to_c`, `pr_to_mm_day`, ... prima degli indici.
- Le serie temporali giornaliere sono array con asse 0 = tempo, salvo indicazione.

Le formule sono documentate nel report (file .md) con le relative fonti.
"""
from __future__ import annotations

import math
from typing import Iterable, Tuple

import numpy as np

# ----------------------------------------------------------------------------------------------
# 1. Conversioni di unita e grandezze psicrometriche di base
# ----------------------------------------------------------------------------------------------


def k_to_c(t_k):
    """Kelvin -> Celsius (CMIP6 tas, tasmax, tasmin)."""
    return np.asarray(t_k, dtype=float) - 273.15


def pr_to_mm_day(pr_kg_m2_s):
    """Flusso di precipitazione CMIP6 (kg m-2 s-1) -> mm/giorno."""
    return np.asarray(pr_kg_m2_s, dtype=float) * 86400.0


def rsds_to_mj_m2_day(rsds_w_m2):
    """Radiazione media giornaliera (W m-2) -> MJ m-2 giorno-1."""
    return np.asarray(rsds_w_m2, dtype=float) * 0.0864


def wind10_to_2m(u10):
    """Conversione FAO-56 (eq. 47) del vento da 10 m a 2 m: u2 = u10 * 4.87/ln(67.8*z - 5.42), z = 10 m (~0.748)."""
    return np.asarray(u10, dtype=float) * 4.87 / math.log(67.8 * 10.0 - 5.42)


def es_hpa(t_c):
    """Pressione di vapore saturo (hPa), formula di Bolton: 6.112 exp(17.67 T / (T + 243.5))."""
    t_c = np.asarray(t_c, dtype=float)
    return 6.112 * np.exp(17.67 * t_c / (t_c + 243.5))


def vapour_pressure_from_huss(huss, ps_pa):
    """Pressione di vapore e (hPa) da umidita specifica (kg/kg) e pressione di superficie (Pa)."""
    huss = np.asarray(huss, dtype=float)
    p_hpa = np.asarray(ps_pa, dtype=float) / 100.0
    return huss * p_hpa / (0.622 + 0.378 * huss)


def rh_from_t_e(t_c, e_hpa):
    """Umidita relativa (%) da temperatura (C) e pressione di vapore (hPa), limitata a [0, 100]."""
    return np.clip(100.0 * np.asarray(e_hpa, dtype=float) / es_hpa(t_c), 0.0, 100.0)


def e_from_t_rh(t_c, rh_pct):
    """Pressione di vapore e (hPa) da T (C) e UR (%)."""
    return np.asarray(rh_pct, dtype=float) / 100.0 * es_hpa(t_c)


def dewpoint_from_e(e_hpa):
    """Temperatura di rugiada (C) da e (hPa), inversione della formula di Bolton."""
    x = np.log(np.asarray(e_hpa, dtype=float) / 6.112)
    return 243.5 * x / (17.67 - x)


def ps_from_psl(psl_pa, orog_m, tas_k):
    """Pressione di superficie da pressione al livello del mare (approssimazione ISIMIP3b): ps = psl exp(-g z / (R T))."""
    g, r = 9.80665, 287.04
    return np.asarray(psl_pa, dtype=float) * np.exp(-g * np.asarray(orog_m, dtype=float) / (r * np.asarray(tas_k, dtype=float)))


def sfcwind_from_uv(uas, vas):
    """Velocita del vento da componenti: sqrt(uas^2 + vas^2)."""
    return np.hypot(uas, vas)


# ----------------------------------------------------------------------------------------------
# 2. Comfort e stress termico (all'aperto e meteo-clinici)
# ----------------------------------------------------------------------------------------------


def heat_index_nws(t_c, rh_pct):
    """Heat Index NWS (Steadman + regressione di Rothfusz con correzioni). Input C e %, output C.

    Algoritmo: stima semplice; se la media con T e >= 80 F si usa la regressione completa con
    correzioni per UR < 13 % (80-112 F) e UR > 85 % (80-87 F). Vedi NOAA/WPC.
    """
    t_c = np.asarray(t_c, dtype=float)
    rh = np.asarray(rh_pct, dtype=float)
    t = t_c * 9.0 / 5.0 + 32.0
    simple = 0.5 * (t + 61.0 + (t - 68.0) * 1.2 + rh * 0.094)
    simple = (simple + t) / 2.0
    hi = (
        -42.379 + 2.04901523 * t + 10.14333127 * rh - 0.22475541 * t * rh
        - 0.00683783 * t * t - 0.05481717 * rh * rh + 0.00122874 * t * t * rh
        + 0.00085282 * t * rh * rh - 0.00000199 * t * t * rh * rh
    )
    low = (rh < 13) & (t >= 80) & (t <= 112)
    adj_low = ((13 - rh) / 4.0) * np.sqrt(np.clip((17 - np.abs(t - 95.0)) / 17.0, 0, None))
    hi = np.where(low, hi - adj_low, hi)
    high = (rh > 85) & (t >= 80) & (t <= 87)
    adj_high = ((rh - 85) / 10.0) * ((87 - t) / 5.0)
    hi = np.where(high, hi + adj_high, hi)
    out_f = np.where(simple < 80, simple, hi)
    return (out_f - 32.0) * 5.0 / 9.0


def humidex(t_c, td_c):
    """Humidex di Environment Canada: T + 0.5555 (e - 10), con e = 6.11 exp(5417.7530 (1/273.15 - 1/Td_K))."""
    td_k = np.asarray(td_c, dtype=float) + 273.15
    e = 6.11 * np.exp(5417.7530 * (1.0 / 273.15 - 1.0 / td_k))
    return np.asarray(t_c, dtype=float) + 0.5555 * (e - 10.0)


def wind_chill_ec(t_c, v_kmh):
    """Wind chill di Environment Canada (T <= 0 C, V >= 5 km/h; per 0<V<5 km/h formula lineare)."""
    t = np.asarray(t_c, dtype=float)
    v = np.asarray(v_kmh, dtype=float)
    w1 = 13.12 + 0.6215 * t - 11.37 * np.power(np.maximum(v, 1e-9), 0.16) + 0.3965 * t * np.power(np.maximum(v, 1e-9), 0.16)
    w2 = t + ((-1.59 + 0.1345 * t) / 5.0) * v
    out = np.where(v >= 5.0, w1, w2)
    return np.where(t <= 0.0, out, np.nan)


def apparent_temperature_steadman(t_c, e_hpa, ws_ms, q_wm2=None):
    """Temperatura apparente (Steadman, versione BoM). Senza radiazione: T + 0.33 e - 0.70 ws - 4.00.
    Con radiazione netta Q (W m-2): T + 0.348 e - 0.70 ws + 0.70 Q/(ws+10) - 4.25. ws a 10 m."""
    t_c = np.asarray(t_c, dtype=float)
    if q_wm2 is None:
        return t_c + 0.33 * e_hpa - 0.70 * ws_ms - 4.00
    return t_c + 0.348 * e_hpa - 0.70 * ws_ms + 0.70 * q_wm2 / (ws_ms + 10.0) - 4.25


def wet_bulb_stull(t_c, rh_pct):
    """Temperatura di bulbo umido (C), Stull (2011). Valida a 101.325 kPa, UR 5-99 %, T -20..50 C, errore medio assoluto 0.28 C."""
    t = np.asarray(t_c, dtype=float)
    rh = np.asarray(rh_pct, dtype=float)
    return (
        t * np.arctan(0.151977 * np.sqrt(rh + 8.313659))
        + np.arctan(t + rh) - np.arctan(rh - 1.676331)
        + 0.00391838 * np.power(rh, 1.5) * np.arctan(0.023101 * rh)
        - 4.686035
    )


def wbgt_bom_simple(t_c, e_hpa):
    """WBGT semplificato BoM: 0.567 Ta + 0.393 e + 3.94 (radiazione medio-alta, vento debole; sovrastima con nuvole/vento)."""
    return 0.567 * np.asarray(t_c, dtype=float) + 0.393 * np.asarray(e_hpa, dtype=float) + 3.94


def wbgt_iso7243(tnw, tg, ta=None):
    """WBGT ISO 7243: esterno con sole 0.7 tnw + 0.2 tg + 0.1 ta; interno/ombra 0.7 tnw + 0.3 tg."""
    if ta is None:
        return 0.7 * np.asarray(tnw, dtype=float) + 0.3 * np.asarray(tg, dtype=float)
    return 0.7 * np.asarray(tnw, dtype=float) + 0.2 * np.asarray(tg, dtype=float) + 0.1 * np.asarray(ta, dtype=float)


_UTCI_BINS = [-40.0, -27.0, -13.0, 0.0, 9.0, 26.0, 32.0, 38.0, 46.0]
_UTCI_LABELS = [
    "extreme cold stress", "very strong cold stress", "strong cold stress", "moderate cold stress",
    "slight cold stress", "no thermal stress", "moderate heat stress", "strong heat stress",
    "very strong heat stress", "extreme heat stress",
]


def utci_category(utci_c):
    """Categoria di stress UTCI (soglie standard 10 classi: -40, -27, -13, 0, 9, 26, 32, 38, 46)."""
    idx = np.digitize(np.asarray(utci_c, dtype=float), _UTCI_BINS, right=True)
    return np.array(_UTCI_LABELS, dtype=object)[idx]


def mrt_from_fluxes(lw_down, lw_up, sw_direct_normal, sw_diffuse, sw_reflected, cos_zenith,
                    alpha_ir=0.7, eps_p=0.97, angle_factor=0.5):
    """Mean radiant temperature (C) da componenti di radiazione (forma Staiger/Di Napoli, coefficienti ERA5-HEAT).

    Tmrt = [ (1/(eps_p sigma)) * ( 0.5*(LW_down + LW_up) + alpha_ir*( 0.5*(SW_diff + SW_refl) + fp * SW_dir_normal ) ) ]^(1/4) - 273.15
    con fp = 0.308 cos(pi/180 * gamma * (0.998 - gamma^2/50000)) e gamma = elevazione solare (gradi).
    angle_factor e' 0.5 (corpo tra emisfero cielo ed emisfero suolo).
    ATTENZIONE: con dati giornalieri CMIP6 l'elevazione solare e le componenti dirette/diffuse non sono note;
    usare dati orari (ERA5, 3hr CMIP6/CORDEX) o scomposizioni empiriche (Erbs, DISC) e un ciclo diurno ricostruito.
    """
    sigma = 5.670374419e-8
    cz = np.clip(np.asarray(cos_zenith, dtype=float), -1.0, 1.0)
    gamma = 90.0 - np.degrees(np.arccos(cz))
    fp = np.where(gamma > 0, 0.308 * np.cos(np.radians(gamma * (0.998 - gamma ** 2 / 50000.0))), 0.0)
    s_str = angle_factor * (lw_down + lw_up) + (alpha_ir / eps_p) * (angle_factor * (sw_diffuse + sw_reflected) + fp * sw_direct_normal)
    return np.power(s_str / sigma, 0.25) - 273.15


# ----------------------------------------------------------------------------------------------
# 3. Edifici: gradi giorno, comfort adattivo, surriscaldamento, morphing dei file climatici
# ----------------------------------------------------------------------------------------------


def hdd_eurostat(tmean_daily, base=18.0, cutoff=15.0):
    """Gradi giorno di riscaldamento (Eurostat): somma (base - Tm) per i giorni con Tm <= cutoff (15 C), base 18 C."""
    t = np.asarray(tmean_daily, dtype=float)
    return np.where(t <= cutoff, base - t, 0.0)


def cdd_eurostat(tmean_daily, base=21.0, cutoff=24.0):
    """Gradi giorno di raffrescamento (Eurostat): somma (Tm - base) per i giorni con Tm >= cutoff (24 C), base 21 C."""
    t = np.asarray(tmean_daily, dtype=float)
    return np.where(t >= cutoff, t - base, 0.0)


def degree_days(tmean_daily, base, kind="heating"):
    """Gradi giorno generici rispetto a una temperatura base arbitraria (EN ISO 15927-6 usa varie basi)."""
    t = np.asarray(tmean_daily, dtype=float)
    d = base - t if kind == "heating" else t - base
    return np.clip(d, 0.0, None)


def running_mean_en16798(tdaily_previous_7):
    """Media mobile esterna EN 16798-1 (approssimazione a 7 giorni): (T-1 + 0.8 T-2 + 0.6 T-3 + 0.5 T-4 + 0.4 T-5 + 0.3 T-6 + 0.2 T-7)/3.8.
    tdaily_previous_7: array [..., 7] con T-1 (ieri) in posizione 0."""
    w = np.array([1.0, 0.8, 0.6, 0.5, 0.4, 0.3, 0.2])
    return (np.asarray(tdaily_previous_7, dtype=float) * w).sum(axis=-1) / w.sum()


def running_mean_exponential(tdaily, alpha=0.8):
    """Running mean esponenziale (EN 15251 / EN 16798-1): Trm_d = (1-alpha) T_{d-1} + alpha Trm_{d-1}. Serie 1D giornaliera."""
    t = np.asarray(tdaily, dtype=float)
    out = np.empty_like(t)
    out[0] = t[0]
    for i in range(1, len(t)):
        out[i] = (1 - alpha) * t[i - 1] + alpha * out[i - 1]
    return out


def adaptive_en16798(trm):
    """Comfort adattivo EN 16798-1: T_comf = 0.33 Trm + 18.8; limiti +2/-3 (Cat I), +3/-4 (Cat II), +4/-5 (Cat III).
    Valido per 10 <= Trm <= 30 C (fuori range NaN)."""
    trm = np.asarray(trm, dtype=float)
    tc = 0.33 * trm + 18.8
    valid = (trm >= 10) & (trm <= 30)
    f = lambda x: np.where(valid, x, np.nan)
    return {
        "t_comf": f(tc),
        "cat1": (f(tc - 3), f(tc + 2)), "cat2": (f(tc - 4), f(tc + 3)), "cat3": (f(tc - 5), f(tc + 4)),
    }


def adaptive_ashrae55(tpma):
    """Comfort adattivo ASHRAE 55: T_comf = 0.31 Tpma + 17.8; accettabilita 80 % +/-3.5 K, 90 % +/-2.5 K. Valido 10 < Tpma < 33.5 C."""
    tpma = np.asarray(tpma, dtype=float)
    tc = 0.31 * tpma + 17.8
    valid = (tpma > 10) & (tpma < 33.5)
    f = lambda x: np.where(valid, x, np.nan)
    return {"t_comf": f(tc), "acc80": (f(tc - 3.5), f(tc + 3.5)), "acc90": (f(tc - 2.5), f(tc + 2.5))}


def tm52_tmax(trm, category=2):
    """Limite superiore di comfort adattivo usato da CIBSE TM52 (formulazione EN 15251): Tmax = 0.33 Trm + 21.8 (categoria II);
    categoria I = 0.33 Trm + 20.8; categoria III = 0.33 Trm + 22.8. Da verificare sul testo normativo prima di un uso in conformita."""
    base = 0.33 * np.asarray(trm, dtype=float) + 21.8
    return base + {1: -1.0, 2: 0.0, 3: 1.0}[category]


def tm52_criteria(top_hourly, trm_hourly, occupied_mask, date_index):
    """Criteri TM52: (1) ore con Top - Tmax >= 1 K <= 3 % delle ore occupate; (2) esuberi pesati giornalieri We <= 6;
    (3) max(Top - Tmax) <= 4 K. Restituisce dict con i tre risultati.
    date_index: array di interi (id giorno) uguale in lunghezza alle serie orarie."""
    top = np.asarray(top_hourly, dtype=float)
    dt = top - tm52_tmax(trm_hourly)
    occ = np.asarray(occupied_mask, dtype=bool)
    exceed = (dt >= 1.0) & occ
    c1_frac = exceed.sum() / max(occ.sum(), 1)
    wf = np.where(dt > 0, np.round(dt), 0.0)  # fattore di peso = esuberanza arrotondata (K)
    days = np.unique(np.asarray(date_index)[occ])
    we_max = max((wf[(np.asarray(date_index) == d) & occ].sum() for d in days), default=0.0)
    c3 = float(np.max(np.where(occ, dt, -np.inf)))
    return {"c1_fraction": c1_frac, "c1_pass": c1_frac <= 0.03, "c2_we_max": we_max, "c2_pass": we_max <= 6, "c3_dt_max": c3, "c3_pass": c3 <= 4.0}


def morph_shift_stretch(x0, month_idx, delta_mean, scale):
    """Morphing di Belcher et al. (2005), shift e stretch combinati per mese: x = <x0>_m + dx_m + A_m (x0 - <x0>_m).
    x0: serie oraria baseline; month_idx: mese 0..11 di ciascun valore; delta_mean, scale: array(12)."""
    x0 = np.asarray(x0, dtype=float)
    m = np.asarray(month_idx, dtype=int)
    out = np.empty_like(x0)
    for k in range(12):
        sel = m == k
        if sel.any():
            mu = x0[sel].mean()
            out[sel] = mu + delta_mean[k] + scale[k] * (x0[sel] - mu)
    return out


def morph_a_factor_dbt(d_tmax, d_tmin, dbt0_max_mean, dbt0_min_mean):
    """Fattore di stretch per la temperatura: A = 1 + (dTmax - dTmin)/(<dbt0,max>_m - <dbt0,min>_m)."""
    return 1.0 + (np.asarray(d_tmax) - np.asarray(d_tmin)) / (np.asarray(dbt0_max_mean) - np.asarray(dbt0_min_mean))


def morph_stretch(x0, month_idx, scale):
    """Morphing per stretch puro (es. radiazione solare, per mantenere zero la notte): x = A_m x0."""
    x0 = np.asarray(x0, dtype=float)
    return x0 * np.asarray(scale, dtype=float)[np.asarray(month_idx, dtype=int)]


# ----------------------------------------------------------------------------------------------
# 4. Salute: ondate di calore, EHF, indicatore Lancet Countdown, rischio attribuibile
# ----------------------------------------------------------------------------------------------


def excess_heat_factor(dmt, t95):
    """Excess Heat Factor (Nairn e Fawcett). dmt: serie giornaliera di temperatura media giornaliera (tmax+tmin)/2.
    EHI_sig = media(T_i..T_i+2) - T95; EHI_accl = media(T_i..T_i+2) - media(T_i-30..T_i-1); EHF = EHI_sig * max(1, EHI_accl).
    Restituisce serie allineata al primo giorno del triplete (NaN dove mancano dati)."""
    t = np.asarray(dmt, dtype=float)
    n = len(t)
    ehf = np.full(n, np.nan)
    c = np.concatenate([[0.0], np.cumsum(t)])
    for i in range(30, n - 2):
        m3 = (c[i + 3] - c[i]) / 3.0
        m30 = (c[i] - c[i - 30]) / 30.0
        ehf[i] = (m3 - t95) * max(1.0, m3 - m30)
    return ehf


def ehf_severity(ehf, ehf85):
    """Classi EHF: 0 nessuna; 1 bassa intensita (0<EHF<EHF85); 2 severa (EHF85<=EHF<3EHF85); 3 estrema (>=3 EHF85)."""
    e = np.asarray(ehf, dtype=float)
    return np.select([e <= 0, e < ehf85, e < 3 * ehf85], [0, 1, 2], default=3)


def heatwave_days_lancet(tmax, tmin, tmax_p95, tmin_p95, min_len=2):
    """Giorni di ondata di calore (Lancet Countdown): >= 2 giorni consecutivi con Tmin e Tmax sopra il 95 percentile
    climatologico locale del periodo 1986-2005. Input: serie giornaliere 1D e soglie scalari o array giornaliero."""
    hot = (np.asarray(tmax) > tmax_p95) & (np.asarray(tmin) > tmin_p95)
    return _runs_mask(hot, min_len)


def attributable_fraction(rr):
    """Frazione attribuibile AF = (RR - 1)/RR da rischio relativo (curva esposizione-risposta DLNM)."""
    rr = np.asarray(rr, dtype=float)
    return (rr - 1.0) / rr


def mmt_percentile_threshold(t_baseline, pct=84.5):
    """Minimum mortality temperature convenzionale (Lancet Countdown): 84.5 percentile della T media giornaliera 1986-2005."""
    return np.percentile(np.asarray(t_baseline, dtype=float), pct)


def vectorial_capacity(m, a, b, p, n):
    """Capacita vettoriale classica (Macdonald/Garrett-Jones): VC = m a^2 b p^n / (-ln p). Parametri dipendenti da T (es. funzioni di Briere).
    m densita vettori per ospite, a tasso di morso, b competenza, p sopravvivenza giornaliera, n periodo di incubazione estrinseco (giorni)."""
    return m * a ** 2 * b * np.power(p, n) / (-np.log(p))


# ----------------------------------------------------------------------------------------------
# 5. Estremi ETCCDI e utilita per serie giornaliere
# ----------------------------------------------------------------------------------------------


def _runs_mask(flag, min_len):
    flag = np.asarray(flag, dtype=bool)
    out = np.zeros_like(flag)
    start = None
    for i, f in enumerate(np.append(flag, False)):
        if f and start is None:
            start = i
        elif not f and start is not None:
            if i - start >= min_len:
                out[start:i] = True
            start = None
    return out


def max_run_length(flag):
    """Lunghezza massima di una sequenza di True (per CDD, CWD)."""
    best = cur = 0
    for f in np.asarray(flag, dtype=bool):
        cur = cur + 1 if f else 0
        best = max(best, cur)
    return best


def fd(tn_c): return int(np.sum(np.asarray(tn_c) < 0))
def su(tx_c): return int(np.sum(np.asarray(tx_c) > 25))
def idays(tx_c): return int(np.sum(np.asarray(tx_c) < 0))
def tr(tn_c): return int(np.sum(np.asarray(tn_c) > 20))
def txx(tx_c): return float(np.max(tx_c))
def tnn(tn_c): return float(np.min(tn_c))
def dtr(tx_c, tn_c): return float(np.mean(np.asarray(tx_c) - np.asarray(tn_c)))
def prcptot(pr_mm): p = np.asarray(pr_mm); return float(p[p >= 1.0].sum())
def sdii(pr_mm): p = np.asarray(pr_mm); w = p[p >= 1.0]; return float(w.mean()) if w.size else 0.0
def r10mm(pr_mm): return int(np.sum(np.asarray(pr_mm) >= 10))
def r20mm(pr_mm): return int(np.sum(np.asarray(pr_mm) >= 20))
def cdd(pr_mm): return max_run_length(np.asarray(pr_mm) < 1.0)
def cwd(pr_mm): return max_run_length(np.asarray(pr_mm) >= 1.0)


def rx1day(pr_mm): return float(np.max(pr_mm))


def rx5day(pr_mm):
    p = np.asarray(pr_mm, dtype=float)
    return float(np.max(np.convolve(p, np.ones(5), mode="valid")))


def r95p(pr_mm, wet_day_p95):
    """Precipitazione annua nei giorni molto piovosi: somma delle precipitazioni > 95 percentile dei giorni umidi (>=1 mm) del periodo di riferimento 1961-1990."""
    p = np.asarray(pr_mm, dtype=float)
    return float(p[p > wet_day_p95].sum())


def wsdi(tx_c, tx_p90, min_len=6):
    """Warm spell duration index: giorni in sequenze di almeno 6 giorni con TX > 90 percentile calendario."""
    return int(_runs_mask(np.asarray(tx_c) > tx_p90, min_len).sum())


def csdi(tn_c, tn_p10, min_len=6):
    """Cold spell duration index: giorni in sequenze di almeno 6 giorni con TN < 10 percentile calendario."""
    return int(_runs_mask(np.asarray(tn_c) < tn_p10, min_len).sum())


# ----------------------------------------------------------------------------------------------
# 6. Evapotraspirazione, aridita, siccita
# ----------------------------------------------------------------------------------------------


def extraterrestrial_radiation(lat_deg, doy):
    """Radiazione extraterrestre giornaliera Ra (MJ m-2 giorno-1), FAO-56 eq. 21."""
    gsc = 0.0820
    phi = np.radians(lat_deg)
    dr = 1 + 0.033 * np.cos(2 * np.pi * doy / 365.0)
    delta = 0.409 * np.sin(2 * np.pi * doy / 365.0 - 1.39)
    ws = np.arccos(np.clip(-np.tan(phi) * np.tan(delta), -1, 1))
    return (24 * 60 / np.pi) * gsc * dr * (ws * np.sin(phi) * np.sin(delta) + np.cos(phi) * np.cos(delta) * np.sin(ws))


def et0_hargreaves_samani(tmean, tmax, tmin, lat_deg, doy):
    """ET0 Hargreaves-Samani (mm/giorno): 0.0023 * 0.408 Ra * (Tmean + 17.8) * sqrt(Tmax - Tmin). Richiede solo temperature (disponibili in CMIP6 e NEX-GDDP)."""
    ra = extraterrestrial_radiation(lat_deg, doy)
    return 0.0023 * 0.408 * ra * (np.asarray(tmean) + 17.8) * np.sqrt(np.clip(np.asarray(tmax) - np.asarray(tmin), 0, None))


def _es_kpa(t_c):
    t_c = np.asarray(t_c, dtype=float)
    return 0.6108 * np.exp(17.27 * t_c / (t_c + 237.3))


def et0_fao56_pm(tmax, tmin, ea_kpa, rs_mj, u2, z_m, lat_deg, doy, g=0.0):
    """ET0 FAO-56 Penman-Monteith giornaliera (mm/giorno).
    ET0 = [0.408 D (Rn - G) + gamma 900/(T+273) u2 (es - ea)] / [D + gamma (1 + 0.34 u2)]."""
    tmax = np.asarray(tmax, dtype=float)
    tmin = np.asarray(tmin, dtype=float)
    tmean = (tmax + tmin) / 2.0
    es = (_es_kpa(tmax) + _es_kpa(tmin)) / 2.0
    delta = 4098.0 * _es_kpa(tmean) / (tmean + 237.3) ** 2
    pressure = 101.3 * ((293.0 - 0.0065 * z_m) / 293.0) ** 5.26
    gamma = 0.000665 * pressure
    ra = extraterrestrial_radiation(lat_deg, doy)
    rso = (0.75 + 2e-5 * z_m) * ra
    rns = (1 - 0.23) * rs_mj
    sigma = 4.903e-9
    rnl = sigma * ((tmax + 273.16) ** 4 + (tmin + 273.16) ** 4) / 2.0 * (0.34 - 0.14 * np.sqrt(ea_kpa)) * (1.35 * np.minimum(rs_mj / rso, 1.0) - 0.35)
    rn = rns - rnl
    num = 0.408 * delta * (rn - g) + gamma * 900.0 / (tmean + 273.0) * u2 * (es - ea_kpa)
    return num / (delta + gamma * (1 + 0.34 * u2))


def aridity_index_unep(p_annual, pet_annual):
    """UNEP: AI = P/PET. Classi: <0.05 iperarido; 0.05-0.2 arido; 0.2-0.5 semiarido; 0.5-0.65 subumido secco."""
    return np.asarray(p_annual, dtype=float) / np.asarray(pet_annual, dtype=float)


def aridity_class(ai):
    return np.select([ai < 0.05, ai < 0.2, ai < 0.5, ai < 0.65], ["hyper-arid", "arid", "semi-arid", "dry sub-humid"], default="humid/sub-humid")


def de_martonne(p_mm, t_c): return np.asarray(p_mm, dtype=float) / (np.asarray(t_c, dtype=float) + 10.0)


def lang_rain_factor(p_mm, t_c): return np.asarray(p_mm, dtype=float) / np.asarray(t_c, dtype=float)


def emberger_q(p_mm, t_max_warmest_month_c, t_min_coldest_month_c):
    """Quoziente pluviotermico di Emberger: Q = 2000 P / (M^2 - m^2), M e m in Kelvin."""
    M = np.asarray(t_max_warmest_month_c, dtype=float) + 273.15
    m = np.asarray(t_min_coldest_month_c, dtype=float) + 273.15
    return 2000.0 * np.asarray(p_mm, dtype=float) / (M ** 2 - m ** 2)


def modified_fournier_index(p_monthly_mm):
    """MFI = sum(p_i^2) / P (p_i precipitazione mensile, P annua)."""
    p = np.asarray(p_monthly_mm, dtype=float)
    return (p ** 2).sum(axis=-1) / p.sum(axis=-1)


def climatic_water_balance(p_mm, pet_mm): return np.asarray(p_mm, dtype=float) - np.asarray(pet_mm, dtype=float)


def accumulate(series, window):
    """Somma mobile su `window` passi (per SPI/SPEI-k): NaN per i primi window-1 passi."""
    x = np.asarray(series, dtype=float)
    c = np.cumsum(np.insert(x, 0, 0.0))
    out = np.full(x.shape, np.nan)
    out[window - 1:] = c[window:] - c[:-window]
    return out


def spi_gamma(x_acc, ref_slice=None):
    """SPI: adatta una gamma ai valori positivi della scala cumulata (per mese di calendario, a cura del chiamante),
    gestisce gli zeri con q = P(x=0), H(x) = q + (1-q) G(x) e trasforma con la normale inversa."""
    from scipy import stats
    x = np.asarray(x_acc, dtype=float)
    ref = x if ref_slice is None else x[ref_slice]
    ref = ref[~np.isnan(ref)]
    q = np.mean(ref == 0)
    pos = ref[ref > 0]
    a, loc, scale = stats.gamma.fit(pos, floc=0)
    cdf = np.where(x > 0, q + (1 - q) * stats.gamma.cdf(np.where(x > 0, x, 1.0), a, loc=0, scale=scale), q)
    cdf = np.clip(cdf, 1e-6, 1 - 1e-6)
    return np.where(np.isnan(x), np.nan, stats.norm.ppf(cdf))


def spei_loglogistic(d_acc, ref_slice=None):
    """SPEI: adatta una log-logistica a tre parametri (L-momenti/PWM, Vicente-Serrano et al. 2010; Copernicus GDO) al bilancio idrico cumulato
    D = P - PET e standardizza: SPEI = Phi^-1(F(D))."""
    from scipy import stats
    from scipy.special import gamma as G
    d = np.asarray(d_acc, dtype=float)
    ref = d if ref_slice is None else d[ref_slice]
    ref = np.sort(ref[~np.isnan(ref)])
    n = len(ref)
    f = (np.arange(1, n + 1) - 0.35) / n
    w0, w1, w2 = [np.mean((1 - f) ** s * ref) for s in (0, 1, 2)]
    beta = (2 * w1 - w0) / (6 * w1 - w0 - 6 * w2)
    alpha = (w0 - 2 * w1) * beta / (G(1 + 1 / beta) * G(1 - 1 / beta))
    gam = w0 - alpha * G(1 + 1 / beta) * G(1 - 1 / beta)
    with np.errstate(all="ignore"):
        cdf = 1.0 / (1.0 + (alpha / (d - gam)) ** beta)
    cdf = np.clip(cdf, 1e-6, 1 - 1e-6)
    return np.where(np.isnan(d), np.nan, stats.norm.ppf(cdf))


def drought_class(spi):
    """Classi SPI/SPEI: <=-2 estremamente secco; -2..-1.5 molto secco; -1.5..-1 moderatamente secco; |x|<1 normale; positivi analoghi."""
    s = np.asarray(spi, dtype=float)
    return np.select([s <= -2, s <= -1.5, s <= -1, s < 1, s < 1.5, s < 2], ["extremely dry", "very dry", "moderately dry", "near normal", "moderately wet", "very wet"], default="extremely wet")


# ----------------------------------------------------------------------------------------------
# 7. Agro-bioclima e uso del suolo
# ----------------------------------------------------------------------------------------------


def gdd(tmean_daily, base=10.0, upper=None):
    """Growing degree days (metodo semplice): somma max(Tm - base, 0), con soglia superiore opzionale."""
    t = np.asarray(tmean_daily, dtype=float)
    if upper is not None:
        t = np.minimum(t, upper)
    return np.clip(t - base, 0, None)


def huglin_k(lat_deg):
    """Coefficiente di durata del giorno K di Huglin (tabella classica a gradini di 2 gradi: 40-42 N 1.02 ... 48-50 N 1.06; sotto 40 N = 1.0 per prudenza)."""
    a = abs(lat_deg)
    if a < 40:
        return 1.0
    return [1.02, 1.03, 1.04, 1.05, 1.06][min(int((a - 40) // 2), 4)]


def huglin_index(tmean_daily, tmax_daily, lat_deg):
    """Indice di Huglin: K * sum_{1 aprile..30 settembre} max(((Tm - 10) + (Tx - 10))/2, 0). Le serie devono coprire solo il semestre."""
    d = np.clip(((np.asarray(tmean_daily) - 10.0) + (np.asarray(tmax_daily) - 10.0)) / 2.0, 0, None)
    return huglin_k(lat_deg) * d.sum()


def winkler_class(gdd_sum):
    """Classi di Winkler (GDD base 10 C, apr-ott): <850 troppo freddo; 850-1389 I; 1389-1667 II; 1667-1944 III; 1944-2222 IV; 2222-2700 V; >2700 troppo caldo."""
    return np.select([gdd_sum < 850, gdd_sum < 1389, gdd_sum < 1667, gdd_sum < 1944, gdd_sum < 2222, gdd_sum <= 2700],
                     ["too cool", "I", "II", "III", "IV", "V"], default="too hot")


def growing_season_length(tmean_daily):
    """GSL ETCCDI (emisfero nord): dal primo episodio >=6 giorni con Tm>5 C al primo episodio >=6 giorni con Tm<5 C dopo il 1 luglio. Serie anno solare."""
    t = np.asarray(tmean_daily, dtype=float)
    warm = np.convolve((t > 5).astype(int), np.ones(6, dtype=int), mode="valid") == 6
    cold = np.convolve((t < 5).astype(int), np.ones(6, dtype=int), mode="valid") == 6
    if not warm.any():
        return 0
    s = int(np.argmax(warm))
    jul1 = 181 if len(t) < 366 else 182
    cs = np.where(cold[jul1:])[0]
    e = jul1 + int(cs[0]) if cs.size else len(t)
    return max(e - s, 0)


def bioclim(tas_m, tmax_m, tmin_m, pr_m):
    """Variabili bioclimatiche WorldClim BIO1-BIO19 da 12 medie mensili (array di 12). Restituisce dict."""
    tas, tx, tn, pr = (np.asarray(a, dtype=float) for a in (tas_m, tmax_m, tmin_m, pr_m))
    q = lambda a: np.array([a[(i + np.arange(3)) % 12].mean() for i in range(12)])
    qs = lambda a: np.array([a[(i + np.arange(3)) % 12].sum() for i in range(12)])
    tq, pq = q(tas), qs(pr)
    wet, dry, warm, cold = np.argmax(pq), np.argmin(pq), np.argmax(tq), np.argmin(tq)
    b2 = np.mean(tx - tn)
    b5, b6 = tx.max(), tn.min()
    return {
        "BIO1": tas.mean(), "BIO2": b2, "BIO3": b2 / (b5 - b6) * 100, "BIO4": tas.std(ddof=1) * 100,
        "BIO5": b5, "BIO6": b6, "BIO7": b5 - b6, "BIO8": tq[wet], "BIO9": tq[dry], "BIO10": tq[warm], "BIO11": tq[cold],
        "BIO12": pr.sum(), "BIO13": pr.max(), "BIO14": pr.min(), "BIO15": pr.std(ddof=1) / pr.mean() * 100,
        "BIO16": pq[wet], "BIO17": pq[dry], "BIO18": pq[warm], "BIO19": pq[cold],
    }


def luh2_cropland_fraction(c3ann, c4ann, c3per, c4per, c3nfx):
    """Frazione di suolo coltivato in LUH2 = somma dei cinque stati colturali (c3ann, c4ann, c3per, c4per, c3nfx)."""
    return c3ann + c4ann + c3per + c4per + c3nfx


# ----------------------------------------------------------------------------------------------
# 8. Bias adjustment (Quantile Delta Mapping, Cannon et al. 2015) e delta change
# ----------------------------------------------------------------------------------------------


def quantile_delta_mapping(obs_hist, sim_hist, sim_fut, kind="+", n_quantiles=100):
    """Quantile Delta Mapping: preserva i segnali di cambiamento dei quantili del modello.
    tau(t) = F_sim_fut(x_fut(t));  additivo: x = Q_obs_hist(tau) + [x_fut - Q_sim_hist(tau)];  moltiplicativo: x = Q_obs_hist(tau) * [x_fut / Q_sim_hist(tau)].
    kind '+' per la temperatura, '*' per precipitazione e vento. Applicare per mese/stagione di calendario."""
    sim_fut = np.asarray(sim_fut, dtype=float)
    ranks = np.argsort(np.argsort(sim_fut))
    tau = (ranks + 0.5) / len(sim_fut)
    q_oh = np.quantile(obs_hist, tau)
    q_sh = np.quantile(sim_hist, tau)
    q_sf = np.quantile(sim_fut, tau)
    if kind == "+":
        return q_oh + (q_sf - q_sh)
    eps = 1e-9
    return q_oh * (q_sf / np.maximum(q_sh, eps))


def delta_change(hist_mean, fut_mean, kind="+"):
    """Delta change: differenza (T) o rapporto (P) tra clima futuro e storico, per mese/stagione, da applicare a serie osservate (cfr. morphing)."""
    return fut_mean - hist_mean if kind == "+" else fut_mean / hist_mean
