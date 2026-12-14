# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""WBGT (Wet Bulb Globe Temperature) con il modello fisico di Liljegren et al. (2008): temperatura di globo e di bulbo umido naturale dal bilancio di energia.

Perche: la WBGT «approssimata» del progetto (bulbo umido psicrometrico di Stull al posto del bulbo umido naturale) sottostima l'effetto del sole di circa 3-4 gradi,
quindi le soglie ISO 7243 / ACGIH (per esempio 31 °C) risultavano mai raggiunte anche con Tmr e radiazione alte. Il bilancio di energia del bulbo umido naturale e del globo
include radiazione diretta e diffusa, vento e pressione, ed e il metodo di riferimento usato da KNMI e da Kong e Huber (2022).

Fonti: Liljegren J.C., Carhart R.A., Lawday P., Tschopp S., Sharp R. (2008), Modeling the wet bulb globe temperature using standard meteorological measurements,
J. Occup. Environ. Hyg. 5(10), 645-655, https://doi.org/10.1080/15459620802310770 ; Kong Q., Huber M. (2022), Explicit calculations of wet-bulb globe temperature compared with
approximations and why it matters for labor productivity, Earth's Future 10, e2021EF002334, https://doi.org/10.1029/2021EF002334 ; ISO 7243:2017 (WBGT = 0,7 Tnw + 0,2 Tg + 0,1 Ta
all'aperto con il sole, 0,7 Tnw + 0,3 Tg senza il sole).

Implementazione: scritta qui dalle equazioni e dalle costanti dei lavori citati (nessun codice di terzi incluso). Il pacchetto thermofeel (ECMWF, Apache-2.0,
https://github.com/ecmwf/thermofeel) e usato SOLO nei test come riferimento indipendente (test_wbgt_liljegren.py, saltati se non installato), non e una dipendenza.

Metodo selezionabile con WBGT_METODO: «liljegren» (predefinito) oppure «approssimato» (vecchia formula, per confronto); imposta_metodo() lo cambia per l'intera esecuzione.
Il metodo e riportato in report e manifest (metodo_corrente()).

Limiti: il vento a 10 m e portato a 2 m con il profilo di potenza di Liljegren (classi di stabilita di Pasquill, terreno urbano); la pressione e stimata dalla quota se manca;
il modello non conosce ostacoli, edifici e alberi (l'«ombra» e la condizione senza radiazione solare, ISO 7243 senza carico solare); nessun dato EDH reale e stato usato per validarlo qui.
"""
import numpy as np
import xarray as xr

METODI = ("liljegren", "approssimato")
_STATO = {"metodo": "liljegren", "albedo_suolo": True}

# costanti fisiche (Liljegren et al. 2008)
SIGMA = 5.6696e-8          # Stefan-Boltzmann (W m-2 K-4)
CP = 1003.5                # calore specifico dell'aria secca (J kg-1 K-1)
M_ARIA, M_H2O = 28.97, 18.015
R_GAS = 8314.34
R_ARIA = R_GAS / M_ARIA
PR = CP / (CP + 1.25 * R_ARIA)
RAPPORTO = CP * M_ARIA / M_H2O
EMIS_STOPPINO, ALB_STOPPINO, D_STOPPINO, L_STOPPINO = 0.95, 0.4, 0.007, 0.0254
EMIS_GLOBO, ALB_GLOBO, D_GLOBO = 0.95, 0.05, 0.0508
EMIS_SUOLO, ALB_SUOLO = 0.999, 0.45
COS_MIN = 0.00873          # cos(89,5 gradi): sotto, il sole e considerato tramontato
VENTO_MIN = 0.13           # m/s, minimo nel numero di Reynolds
TOLLERANZA, ITER_MAX = 0.02, 500
VENTO10_MIN = 0.62         # m/s: minimo del vento a 10 m (circa 0,5 m/s a 2 m)
FDIR_MAX = 0.9
ESP_NEUTRO = 0.25          # esponente del profilo di vento urbano in condizioni neutre (classe D)

# classi di stabilita (righe: velocita del vento; colonne: radiazione 925/675/175/meno o notte) ed esponente del profilo di potenza urbano
_CLASSI = np.array([[1, 1, 2, 4, 0, 5, 6, 0], [1, 2, 3, 4, 0, 5, 6, 0], [2, 2, 3, 4, 0, 4, 4, 0], [3, 3, 4, 4, 0, 0, 0, 0], [3, 4, 4, 4, 0, 0, 0, 0]])
_ESP_URBANO = np.array([0.15, 0.15, 0.20, 0.25, 0.30, 0.30])


def imposta_metodo(metodo):
    """Imposta il metodo WBGT per l'intera esecuzione: «liljegren» o «approssimato»."""
    if metodo not in METODI:
        raise ValueError(f"WBGT_METODO deve essere uno tra {METODI} (ricevuto {metodo!r})")
    _STATO["metodo"] = metodo
    return metodo


def imposta_albedo_suolo(attivo):
    """WBGT_ALBEDO_SUOLO: True (predefinito) = la WBGT al sole usa l'albedo di zona (Sentinel-2, tabella) dove c'e; False = sempre ALB_SUOLO = 0,45 (risultati precedenti al 14/12/2026)."""
    if not isinstance(attivo, (bool, np.bool_)):
        raise ValueError(f"WBGT_ALBEDO_SUOLO deve essere True o False (ricevuto {attivo!r})")
    _STATO["albedo_suolo"] = bool(attivo)


def albedo_suolo_attiva():
    return bool(_STATO["albedo_suolo"])


def _alb(a):
    """Albedo del suolo come array con ALB_SUOLO dove manca (None o NaN)."""
    a = np.float64(ALB_SUOLO) if a is None else np.asarray(a, dtype=float)
    return np.where(np.isfinite(a), a, ALB_SUOLO)


def metodo_corrente():
    return _STATO["metodo"]


def pressione_da_quota(quota_m):
    """Pressione in hPa dalla quota (atmosfera standard ISA); 1013,25 hPa a quota 0 o ignota."""
    z = np.nan_to_num(np.asarray(quota_m, dtype=float), nan=0.0)
    return 1013.25 * (1.0 - 2.25577e-5 * z) ** 5.25588


# ------------------------------------------------------------------ proprieta dell'aria
def _esat(tk):
    """Pressione di vapore saturo sull'acqua (hPa), Buck (1981)."""
    return 1.004 * 6.1121 * np.exp(17.502 * (tk - 273.15) / (tk - 32.18))


def _t_rugiada(e):
    z = np.log(e / (6.1121 * 1.004))
    return 273.15 + 240.97 * z / (17.502 - z)


def _viscosita(tk):
    om = (tk / 97.0 - 2.9) / 0.4 * (-0.034) + 1.048
    return 2.6693e-6 * np.sqrt(M_ARIA * tk) / (3.617 * 3.617 * om)


def _conducibilita(tk):
    return (CP + 1.25 * R_ARIA) * _viscosita(tk)


def _diffusivita(tk, p):
    pc13 = (36.4 * 218.0) ** (1 / 3)
    tc512 = (132.0 * 647.3) ** (5 / 12)
    tc12 = np.sqrt(132.0 * 647.3)
    mmix = np.sqrt(1 / M_ARIA + 1 / M_H2O)
    return 3.640e-4 * (tk / tc12) ** 2.334 * pc13 * tc512 * mmix / (p / 1013.25) * 1e-4


def _calore_latente(tk):
    return (313.15 - tk) / 30.0 * (-71100.0) + 2.4073e6


def _emis_atm(tk, rh):
    return 0.575 * (rh * _esat(tk)) ** 0.143


def _h_sfera(tk, p, v):
    rho = p * 100.0 / (R_ARIA * tk)
    re = np.maximum(v, VENTO_MIN) * rho * D_GLOBO / _viscosita(tk)
    return (2.0 + 0.6 * np.sqrt(re) * PR ** 0.3333) * _conducibilita(tk) / D_GLOBO


def _h_cilindro(tk, p, v):
    rho = p * 100.0 / (R_ARIA * tk)
    re = np.maximum(v, VENTO_MIN) * rho * D_STOPPINO / _viscosita(tk)
    return 0.281 * re ** 0.6 * PR ** 0.44 * _conducibilita(tk) / D_STOPPINO


# ------------------------------------------------------------------ bilanci di energia (iterazione di punto fisso sui soli elementi non ancora convergenti)
def _iterazione(passo, x0):
    """Itera x <- 0,9 x + 0,1 passo(x) finche |passo(x) - x| < TOLLERANZA su ogni elemento; ritorna x (K) con NaN dove non converge. Lavora sui soli elementi attivi."""
    x = np.array(x0, dtype=float, copy=True)
    out = np.full(x.shape, np.nan)
    attivi = np.arange(x.size)
    flat = x.ravel()
    for _ in range(ITER_MAX):
        nuovo = passo(attivi, flat[attivi])
        fatto = np.abs(nuovo - flat[attivi]) < TOLLERANZA
        out.ravel()[attivi[fatto]] = nuovo[fatto]
        flat[attivi] = 0.9 * flat[attivi] + 0.1 * nuovo
        attivi = attivi[~fatto]
        if not attivi.size:
            break
    return out


def temperatura_globo(ta_k, rh, p, v, sw, fdir, cosz, alb_suolo=None):
    """Temperatura del globo nero (K) dal bilancio di energia. rh frazione (0-1), p hPa, v m/s a 2 m, sw radiazione globale orizzontale (W m-2), fdir quota diretta.
    alb_suolo (facoltativo): albedo del suolo, scalare o array (NaN = predefinito); None o NaN usano ALB_SUOLO = 0,45 (Liljegren et al. 2008). Non e l'albedo del globo (ALB_GLOBO = 0,05)."""
    ta_k, rh, p, v, sw, fdir, cosz, alb = (np.broadcast_arrays(*[np.asarray(a, dtype=float) for a in (ta_k, rh, p, v, sw, fdir, cosz, _alb(alb_suolo))]))
    alb_ = alb.ravel()
    forma = ta_k.shape
    ta, rh_, p_, v_, sw_, cosz_ = (a.ravel() for a in (ta_k, rh, p, v, sw, cosz))
    fd = fdir.ravel()
    emis = _emis_atm(ta, rh_)
    csz = np.where(cosz_ > COS_MIN, cosz_, 1.0)
    fascio = np.where(fd > 0.0, fd * (1.0 / (2.0 * csz) - 1.0), 0.0)

    def passo(i, tg):
        h = _h_sfera(0.5 * (tg + ta[i]), p_[i], v_[i])
        base = (0.5 * (emis[i] * ta[i] ** 4 + EMIS_SUOLO * ta[i] ** 4) - h / (SIGMA * EMIS_GLOBO) * (tg - ta[i])
                + sw_[i] / (2.0 * SIGMA * EMIS_GLOBO) * (1.0 - ALB_GLOBO) * (fascio[i] + 1.0 + alb_[i]))
        return np.maximum(base, 1.0) ** 0.25
    return _iterazione(passo, ta).reshape(forma)


def bulbo_umido_naturale(ta_k, rh, p, v, sw, fdir, cosz, radiazione=True, alb_suolo=None):
    """Temperatura di bulbo umido naturale (K) dal bilancio di energia del stoppino; radiazione=False da il bulbo umido psicrometrico ventilato naturalmente.
    alb_suolo: come in temperatura_globo (albedo del suolo; None o NaN = 0,45; non e l'albedo dello stoppino, ALB_STOPPINO = 0,4)."""
    ta_k, rh, p, v, sw, fdir, cosz, alb = (np.broadcast_arrays(*[np.asarray(a, dtype=float) for a in (ta_k, rh, p, v, sw, fdir, cosz, _alb(alb_suolo))]))
    alb_ = alb.ravel()
    forma = ta_k.shape
    ta, rh_, p_, v_, sw_, cosz_ = (a.ravel() for a in (ta_k, rh, p, v, sw, cosz))
    fd = fdir.ravel()
    emis = _emis_atm(ta, rh_)
    e_aria = rh_ * _esat(ta)
    csz = np.where(cosz_ > COS_MIN, cosz_, 1.0)
    tan_sza = np.tan(np.arccos(np.clip(csz, -1.0, 1.0)))
    k = 1.0 if radiazione else 0.0

    def passo(i, tw):
        tref = 0.5 * (tw + ta[i])
        h = _h_cilindro(tref, p_[i], v_[i])
        f_atm = (SIGMA * EMIS_STOPPINO * (0.5 * (emis[i] * ta[i] ** 4 + EMIS_SUOLO * ta[i] ** 4) - tw ** 4)
                 + (1.0 - ALB_STOPPINO) * sw_[i] * ((1.0 - fd[i]) * (1.0 + 0.25 * D_STOPPINO / L_STOPPINO)
                                                    + fd[i] * (tan_sza[i] / np.pi + 0.25 * D_STOPPINO / L_STOPPINO) + alb_[i]))
        e_stop = _esat(tw)
        rho = p_[i] * 100.0 / (R_ARIA * tref)
        sc = _viscosita(tref) / (rho * _diffusivita(tref, p_[i]))
        return ta[i] - _calore_latente(tref) / RAPPORTO * (e_stop - e_aria[i]) / (p_[i] - e_stop) * (PR / sc) ** 0.56 + (f_atm / h) * k
    return _iterazione(passo, _t_rugiada(e_aria)).reshape(forma)


def vento_2m(v10, cosz, sw):
    """Vento a 2 m (m/s) dal vento a 10 m con il profilo di potenza di Liljegren: esponente da classe di stabilita (Pasquill) da altezza del sole, radiazione e vento."""
    v10, cosz, sw = (np.asarray(a, dtype=float) for a in np.broadcast_arrays(v10, cosz, sw))
    giorno = cosz > 0.0
    col = np.where(sw >= 925.0, 0, np.where(sw >= 675.0, 1, np.where(sw >= 175.0, 2, 3)))
    col = np.where(giorno, col, 5)
    riga_g = np.where(v10 >= 6.0, 4, np.where(v10 >= 5.0, 3, np.where(v10 >= 3.0, 2, np.where(v10 >= 2.0, 1, 0))))
    riga_n = np.where(v10 >= 2.5, 2, np.where(v10 >= 2.0, 1, 0))
    classe = _CLASSI[np.where(giorno, riga_g, riga_n), col]
    return np.maximum(np.maximum(v10, VENTO10_MIN) * (2.0 / 10.0) ** _ESP_URBANO[classe - 1], VENTO_MIN)


def wbgt_np(t_c, rh_pct, v10, pressione_hpa, sw, dirh, cosz, con_sole=True, alb_suolo=None):
    """WBGT (°C) con il sole (ISO 7243: 0,7 Tnw + 0,2 Tg + 0,1 Ta) oppure senza carico solare (0,7 Tnw + 0,3 Ta, con_sole=False).
    t_c °C, rh_pct %, v10 m/s a 10 m, sw radiazione globale orizzontale W m-2, dirh radiazione diretta sul piano orizzontale W m-2, cosz coseno dello zenit.
    alb_suolo (facoltativo): albedo del suolo per la radiazione riflessa (scalare o array; None o NaN = 0,45); ignorata senza sole.
    NaN dove l'iterazione non converge."""
    t_c, rh_pct, v10, p, sw, dirh, cosz, alb = np.broadcast_arrays(*[np.asarray(a, dtype=float) for a in (t_c, rh_pct, v10, pressione_hpa, sw, dirh, cosz, _alb(alb_suolo))])
    ta = t_c + 273.15
    rh = np.clip(rh_pct / 100.0, 0.01, 1.0)
    if not con_sole:
        sw = np.zeros_like(ta); fd = np.zeros_like(ta)
        v2 = np.maximum(np.maximum(v10, VENTO10_MIN) * (2.0 / 10.0) ** ESP_NEUTRO, VENTO_MIN)    # senza radiazione la classe di stabilita non e nota: profilo neutro
    else:
        sw = np.clip(sw, 0.0, None)
        fd = np.where(sw > 0.0, np.clip(dirh / np.where(sw > 0.0, sw, 1.0), 0.0, FDIR_MAX), 0.0)
        fd = np.where(cosz < COS_MIN, 0.0, fd)
        v2 = vento_2m(v10, cosz, sw)
    tnw = bulbo_umido_naturale(ta, rh, p, v2, sw, fd, cosz, alb_suolo=alb) - 273.15
    if con_sole:
        tg = temperatura_globo(ta, rh, p, v2, sw, fd, cosz, alb_suolo=alb) - 273.15
        return 0.7 * tnw + 0.2 * tg + 0.1 * t_c
    return 0.7 * tnw + 0.3 * t_c


def _pressione(da, quota=None, pressione=None):
    if pressione is not None:
        return pressione
    if quota is not None:
        return xr.apply_ufunc(pressione_da_quota, quota)
    return xr.zeros_like(da) + 1013.25


def wbgt_xr(t_c, rh, wind10, ghi=None, dirh=None, cosz=None, quota=None, pressione=None, nome="wbgt", alb_suolo=None):
    """Versione xarray (ogni dimensione e conservata; funziona anche su dask con blocchi). Senza ghi: WBGT senza carico solare (ombra). Con ghi, dirh e cosz: WBGT al sole.
    alb_suolo (facoltativo, DataArray o scalare, NaN = 0,45): albedo del suolo nella radiazione riflessa del globo e dello stoppino; None = 0,45 (Liljegren et al. 2008)."""
    p = _pressione(t_c, quota, pressione)
    if ghi is None:
        f = lambda t, r, v, pp: wbgt_np(t, r, v, pp, 0.0, 0.0, 0.0, con_sole=False)
        out = xr.apply_ufunc(f, t_c, rh, wind10, p, dask="parallelized", output_dtypes=[np.float32])
    else:
        if alb_suolo is None:
            f = lambda t, r, v, pp, g, d, c: wbgt_np(t, r, v, pp, g, d, c, con_sole=True)
            out = xr.apply_ufunc(f, t_c, rh, wind10, p, ghi, dirh, cosz, dask="parallelized", output_dtypes=[np.float32])
        else:
            f = lambda t, r, v, pp, g, d, c, a: wbgt_np(t, r, v, pp, g, d, c, con_sole=True, alb_suolo=a)
            out = xr.apply_ufunc(f, t_c, rh, wind10, p, ghi, dirh, cosz, alb_suolo, dask="parallelized", output_dtypes=[np.float32])
    return out.astype("float32").rename(nome)
