# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""SPI e SPEI a 1, 3, 6 e 12 mesi, con parametri della distribuzione stimati su un periodo di riferimento e applicati a tutta la serie (storico e futuro).

Metodo
- SPI (McKee, Doesken e Kleist 1993, https://climate.colostate.edu/pdfs/relationshipofdroughtfrequency.pdf): precipitazione mensile accumulata sugli ultimi n mesi
  (n = 1, 3, 6, 12), distribuzione gamma adattata separatamente per ogni mese del calendario, probabilita cumulata H(x) = q + (1 - q) G(x) con q = frazione di totali nulli,
  inversa della normale standard. Stima dei parametri gamma con l'approssimazione di massima verosimiglianza di Thom (1958): A = ln(media) - media(ln x),
  alfa = (1 + radice(1 + 4A/3)) / (4A), beta = media / alfa, sui soli totali positivi. Nessun passo di ottimizzazione.
- SPEI (Vicente-Serrano, Beguería e López-Moreno 2010, J. Climate 23, 1696, https://doi.org/10.1175/2009JCLI2909.1): bilancio idrico climatico D = P - ET0 mensile,
  accumulato su n mesi, distribuzione log-logistica a tre parametri (alfa, beta, gamma) per ogni mese del calendario, F(x) = [1 + (alfa/(x - gamma))^beta]^-1,
  parametri dai momenti pesati per probabilita (PWM) con lo stimatore non distorto raccomandato da Beguería, Vicente-Serrano, Reig e Latorre (2014, Int. J. Climatol. 34, 3001,
  https://doi.org/10.1002/joc.3887) al posto delle posizioni di tracciamento dell'articolo del 2010: beta = (2 w1 - w0) / (6 w1 - w0 - 6 w2),
  alfa = (w0 - 2 w1) beta / (Gamma(1 + 1/beta) Gamma(1 - 1/beta)), gamma = w0 - alfa Gamma(1 + 1/beta) Gamma(1 - 1/beta), con w_s = E[(1 - F)^s x].
  Il valore standardizzato e l'inversa della normale della F (identica alla formula con la approssimazione di Abramowitz e Stegun dell'articolo, senza il suo errore).
- ET0: Hargreaves-Samani gia presente nel progetto (edh_indici_nuovi.et0_hargreaves, FAO-56). Scelta motivata: usa solo Tmax, Tmin e latitudine, che ci sono sempre
  e sono coerenti tra storico e futuro, mentre Penman-Monteith FAO-56 richiede radiazione netta, umidita e vento che non sono garantiti in ogni esecuzione
  (la radiazione e opzionale) e che nel modello hanno piu bias. Beguería et al. (2014) mostrano che l'equazione di ET0 puo cambiare il SPEI in alcune regioni:
  Penman-Monteith resta preferibile se le variabili sono affidabili; non e implementato. Hargreaves rende la sensibilita alla sola temperatura: il SPEI futuro
  non risente di umidita e vento.

Periodo di riferimento e serie brevi
- I parametri sono stimati sul periodo di riferimento (predefinito: tutti gli anni della serie storica 'rif'; oppure rif_anni=(primo, ultimo)) e applicati alla serie da valutare
  (storico e futuro): il valore del futuro dice quanto e anomalo rispetto al clima storico, non rispetto al proprio. Per lo storico stesso il campione di stima e la finestra
  che si valuta (SPI di media 0 e deviazione 1 per costruzione, salvo l'effetto dei totali nulli).
- McKee et al. (1993) chiedono idealmente almeno 30 anni. Sotto i 30 anni le stime dei parametri sono instabili (per ogni mese del calendario ci sono solo tanti totali
  quanti sono gli anni): le code (SPI sotto -2) sono poco affidabili e la forma della distribuzione e incerta. Con meno di 30 anni il modulo avvisa (avvisa=True) e
  riporta nei metadati `siccita_avviso`; sotto MIN_ANNI_RIF (10) non stima nulla e restituisce NaN.
- Accumuli: il valore a n mesi del mese m e la somma dei mesi da m-n+1 a m. I primi n-1 mesi della serie sono NaN (nessun dato precedente): gli indici annuali sono NaN
  per gli anni con almeno un mese NaN, quindi il primo anno di ogni serie e perso per n >= 2. Un mese con meno giorni di quanti ne ha il calendario e NaN.
- Il futuro non riceve i mesi del passato (serie separate): il primo anno del futuro e perso per n >= 2.

Asimmetria negativa e adattamenti non riusciti
- La log-logistica a 3 parametri richiede una asimmetria L positiva del campione (tau3 = 1/beta > 0). Con 20-40 anni per ogni mese del calendario capita non di rado che il campione
  di un mese abbia asimmetria L nulla o negativa (errore di campionamento): in quel caso la log-logistica non e definita. Invece di lasciare NaN per tutti gli anni di quella cella
  (e quindi per tutti gli indici annuali della cella: e poco utile), per quel mese e quella cella si usa la logistica generalizzata di Hosking e Wallis (1997) con k = -tau3 >= 0,
  stessa famiglia della log-logistica estesa all'asimmetria negativa (coincide con la log-logistica di V-S 2010 per tau3 > 0). Questo ripiego NON e nell'articolo del SPEI:
  e una scelta di progetto, segnalata nei metadati con `siccita_ripiego_glo` (frazione di combinazioni cella-mese che lo usano). SPI: nessun ripiego.
- Restano NaN (frazione in `siccita_fit_falliti`) le combinazioni cella-mese con meno di MIN_ANNI_RIF valori o senza variabilita; per la gamma anche con meno di 3 valori positivi.

Indici annuali (per scala n)
- SPI{n}_min, SPEI{n}_min: valore minimo dell'anno (il mese piu secco secondo l'indice);
- SPI{n}_mesi_secchi, SPEI{n}_mesi_secchi: numero di mesi dell'anno con valore <= -1 (soglia di siccita di McKee et al. 1993: «moderata» o peggiore).
Entrambi richiedono tutti i 12 mesi validi.

Non provato su dati EDH reali. Confronto con xclim nei test differenziali (SPI gamma; SPEI: xclim non ha PWM senza lmoments3, confronto con la massima verosimiglianza).
"""
import warnings

import numpy as np
import xarray as xr
from scipy import special

SCALE = (1, 3, 6, 12)
MIN_ANNI_RIF = 10
ANNI_RACCOMANDATI = 30
SOGLIA_SICCITA = -1.0
EPS_PROB = 1e-6          # la probabilita e limitata a [EPS, 1 - EPS]: |indice| al massimo circa 4,75
INDICI = tuple(f"{p}{n}_{s}" for p in ("SPI", "SPEI") for n in SCALE for s in ("min", "mesi_secchi"))

ETICHETTE, NOMI_BREVI, UNITA, DESCRIZIONI = {}, {}, {}, {}
for _p, _nome, _x in (("SPI", "indice di precipitazione standardizzato (SPI)", "precipitazione"),
                      ("SPEI", "indice standardizzato di precipitazione ed evapotraspirazione (SPEI)", "bilancio idrico P − ET0")):
    for _n in SCALE:
        _scala = "1 mese" if _n == 1 else f"{_n} mesi"
        ETICHETTE[f"{_p}{_n}_min"] = f"{_p} a {_scala}: valore minimo dell'anno"
        ETICHETTE[f"{_p}{_n}_mesi_secchi"] = f"{_p} a {_scala}: mesi con siccità (valore ≤ −1)"
        NOMI_BREVI[f"{_p}{_n}_min"] = f"{_p} {_n} minimo"
        NOMI_BREVI[f"{_p}{_n}_mesi_secchi"] = f"{_p} {_n} mesi secchi"
        UNITA[f"{_p}{_n}_min"] = ""
        UNITA[f"{_p}{_n}_mesi_secchi"] = "mesi/anno"
        DESCRIZIONI[f"{_p}{_n}_min"] = (f"Minimo, nei 12 mesi dell'anno, dell'{_nome} ad accumulo di {_scala} ({_x} degli ultimi {_n} mesi standardizzata sul periodo di riferimento storico); "
                                        "valori negativi = più secco del clima di riferimento, −1 circa il 16° percentile, −2 circa il 2°.")
        DESCRIZIONI[f"{_p}{_n}_mesi_secchi"] = (f"Numero di mesi dell'anno in cui lo {_p} a {_scala} è ≤ −1 (siccità almeno moderata secondo McKee et al. 1993). "
                                                "Nel periodo di riferimento ci si aspetta circa 2 mesi all'anno in media.")


# ----------------------------------------------------------------------------------------------------------------------------------
# Serie mensili
# ----------------------------------------------------------------------------------------------------------------------------------
def mensile_da_giornaliera(x):
    """Somma mensile di una serie giornaliera (DataArray con 'time'). I mesi con meno giorni validi di quelli del calendario sono NaN."""
    if "time" not in x.dims:
        raise ValueError("serve la dimensione 'time'")
    x = x.load() if hasattr(x.data, "compute") else x
    r = x.resample(time="MS")
    somma = r.sum(skipna=False)
    n = x.notnull().resample(time="MS").sum()
    attesi = somma["time"].dt.days_in_month
    return somma.where(n >= attesi).rename(x.name)


def _griglia(m):
    """Da DataArray mensile (time continuo) ad array (anni, 12, ...) con NaN dove manca il mese; ritorna (array, primo_anno, indici anno, indici mese, dims spaziali, coords)."""
    m = m.transpose("time", ...)
    yrs, mos = m["time"].dt.year.values, m["time"].dt.month.values
    y0 = int(yrs.min())
    ny = int(yrs.max()) - y0 + 1
    sp = m.shape[1:]
    arr = np.full((ny, 12) + sp, np.nan)
    arr[yrs - y0, mos - 1] = m.values
    return arr, y0, yrs - y0, mos - 1, m.dims[1:], {k: v for k, v in m.coords.items() if k != "time" and set(v.dims) <= set(m.dims[1:])}


def accumula(arr, n):
    """Somma mobile su n mesi lungo la serie continua (anni, 12, ...) -> stessa forma; i primi n-1 mesi (e quelli con un NaN nella finestra) sono NaN."""
    ny = arr.shape[0]
    flat = arr.reshape((ny * 12,) + arr.shape[2:])
    acc = flat.copy()
    for k in range(1, n):
        acc[k:] = acc[k:] + flat[:-k]
    acc[: n - 1] = np.nan
    return acc.reshape(arr.shape)


# ----------------------------------------------------------------------------------------------------------------------------------
# Adattamento e standardizzazione (array con anni sul primo asse, per un solo mese del calendario)
# ----------------------------------------------------------------------------------------------------------------------------------
def adatta_gamma(x):
    """Parametri (q, alfa, beta) della gamma mista di McKee et al. (1993) per ogni cella: x ha gli anni sul primo asse. q = frazione di zeri tra i valori validi.
    NaN se i valori validi sono meno di MIN_ANNI_RIF o i positivi meno di 3 o non c'e variabilita."""
    x = np.asarray(x, dtype=float)
    ok = np.isfinite(x)
    n = ok.sum(axis=0)
    pos = ok & (x > 0)
    npos = pos.sum(axis=0)
    with np.errstate(all="ignore"):
        q = np.where(n > 0, (n - npos) / n, np.nan)
        media = np.where(npos > 0, np.where(pos, x, 0.0).sum(axis=0) / npos, np.nan)
        mlog = np.where(npos > 0, np.where(pos, np.log(np.where(pos, x, 1.0)), 0.0).sum(axis=0) / npos, np.nan)
        A = np.log(media) - mlog
        alfa = (1.0 + np.sqrt(1.0 + 4.0 * A / 3.0)) / (4.0 * A)
        beta = media / alfa
    bad = (n < MIN_ANNI_RIF) | (npos < 3) | ~(A > 0) | ~np.isfinite(alfa)
    return np.where(bad, np.nan, q), np.where(bad, np.nan, alfa), np.where(bad, np.nan, beta)


def _prob_a_indice(p):
    return special.ndtri(np.clip(p, EPS_PROB, 1.0 - EPS_PROB))


def gamma_a_spi(x, q, alfa, beta):
    """SPI di x con la gamma mista (q, alfa, beta): H = q + (1 - q) G(x), inversa della normale. x = 0 -> H = q."""
    x = np.asarray(x, dtype=float)
    with np.errstate(all="ignore"):
        g = special.gammainc(alfa, np.maximum(x, 0.0) / beta)
        h = q + (1.0 - q) * g
    return np.where(np.isfinite(x), _prob_a_indice(h), np.nan)


def pwm_non_distorti(x):
    """Momenti pesati per probabilita w0, w1, w2 (w_s = E[(1 - F)^s x]) con lo stimatore non distorto (Hosking 1990; Beguería et al. 2014), per cella; anni sul primo asse.
    Ritorna (w0, w1, w2, n) con n = numero di valori validi (NaN se n < 3)."""
    x = np.asarray(x, dtype=float)
    ny = x.shape[0]
    xs = np.sort(np.where(np.isfinite(x), x, np.inf), axis=0)       # ordine crescente, i non validi in fondo
    n = np.isfinite(x).sum(axis=0).astype(float)
    i = np.arange(1, ny + 1, dtype=float).reshape((ny,) + (1,) * (x.ndim - 1))
    valido = np.isfinite(xs) & (i <= n)
    xv = np.where(valido, xs, 0.0)
    with np.errstate(all="ignore"):
        w0 = xv.sum(axis=0) / n
        w1 = (xv * (n - i) / (n - 1.0)).sum(axis=0) / n
        w2 = (xv * (n - i) * (n - i - 1.0) / ((n - 1.0) * (n - 2.0))).sum(axis=0) / n
    ko = n < 3
    return np.where(ko, np.nan, w0), np.where(ko, np.nan, w1), np.where(ko, np.nan, w2), n


def adatta_loglogistica(x):
    """Parametri (alfa, beta, gamma) della log-logistica a 3 parametri con i PWM non distorti (Vicente-Serrano et al. 2010; Beguería et al. 2014), per cella; anni sul primo asse.
    NaN se i valori validi sono meno di MIN_ANNI_RIF o beta <= 1 (media non finita) o i PWM non danno una soluzione."""
    w0, w1, w2, n = pwm_non_distorti(x)
    with np.errstate(all="ignore"):
        beta = (2.0 * w1 - w0) / (6.0 * w1 - w0 - 6.0 * w2)
        g = special.gamma(1.0 + 1.0 / beta) * special.gamma(1.0 - 1.0 / beta)
        alfa = (w0 - 2.0 * w1) * beta / g
        gam = w0 - alfa * g
    bad = (n < MIN_ANNI_RIF) | ~(beta > 1.0) | ~(alfa > 0) | ~np.isfinite(gam)
    return np.where(bad, np.nan, alfa), np.where(bad, np.nan, beta), np.where(bad, np.nan, gam)


def loglogistica_a_spei(x, alfa, beta, gam):
    """Valore standardizzato di x con la log-logistica F(x) = [1 + (alfa/(x - gamma))^beta]^-1 (F = 0 per x <= gamma)."""
    x = np.asarray(x, dtype=float)
    with np.errstate(all="ignore"):
        d = x - gam
        f = np.where(d > 0, 1.0 / (1.0 + (alfa / d) ** beta), 0.0)
    return np.where(np.isfinite(x) & np.isfinite(alfa), _prob_a_indice(f), np.nan)


def adatta_spei(x):
    """Parametri della distribuzione del SPEI per ogni cella (anni sul primo asse). Con asimmetria L positiva (tau3 in (0, 1), cioe beta = 1/tau3 > 1) e la log-logistica
    a 3 parametri di Vicente-Serrano et al. (2010): ritorna (tipo 0, alfa, beta, gamma). Con asimmetria L nulla o negativa (tau3 in (-1, 0]; la log-logistica non e definita)
    ripiega sulla logistica generalizzata con k = -tau3 >= 0 (Hosking e Wallis 1997, parametri dai momenti L), che e la stessa famiglia estesa a asimmetria negativa e coincide con la
    log-logistica per k < 0: ritorna (tipo 1, xi, alfa, k). NaN (tipo -1) se i valori validi sono meno di MIN_ANNI_RIF o non c'e variabilita."""
    w0, w1, w2, n = pwm_non_distorti(x)
    with np.errstate(all="ignore"):
        l1, l2, l3 = w0, w0 - 2.0 * w1, w0 - 6.0 * w1 + 6.0 * w2
        t3 = l3 / l2
    al, be, ga = adatta_loglogistica(x)
    ll = np.isfinite(al)
    with np.errstate(all="ignore"):
        k = -t3
        ak = np.where(np.abs(k) < 1e-6, l2, l2 * np.sin(k * np.pi) / (k * np.pi))
        xi = np.where(np.abs(k) < 1e-6, l1, l1 - ak * (1.0 / k - np.pi / np.sin(k * np.pi)))
    glo_ok = ~ll & (n >= MIN_ANNI_RIF) & (l2 > 0) & np.isfinite(t3) & (t3 > -1.0) & (t3 <= 0.0) & np.isfinite(xi) & np.isfinite(ak) & (ak > 0)
    tipo = np.where(ll, 0, np.where(glo_ok, 1, -1))
    p1 = np.where(ll, al, np.where(glo_ok, xi, np.nan))
    p2 = np.where(ll, be, np.where(glo_ok, ak, np.nan))
    p3 = np.where(ll, ga, np.where(glo_ok, k, np.nan))
    return tipo, p1, p2, p3


def spei_da_parametri(x, tipo, p1, p2, p3):
    """Valore standardizzato di x con i parametri di adatta_spei (log-logistica o logistica generalizzata)."""
    x = np.asarray(x, dtype=float)
    z_ll = loglogistica_a_spei(x, p1, p2, p3)
    with np.errstate(all="ignore"):
        k = p3
        arg = 1.0 - k * (x - p1) / p2
        y = np.where(np.abs(k) < 1e-6, (x - p1) / p2, -np.log(np.where(arg > 0, arg, np.nan)) / k)
        f = np.where(np.abs(k) < 1e-6, 1.0 / (1.0 + np.exp(-y)), np.where(arg > 0, 1.0 / (1.0 + np.exp(-y)), 1.0))
    z_glo = np.where(np.isfinite(x) & np.isfinite(p1), _prob_a_indice(f), np.nan)
    return np.where(tipo == 0, z_ll, np.where(tipo == 1, z_glo, np.nan))


def _standardizza_array(acc, acc_rif, anni_rif_mask, dist):
    """acc, acc_rif: array (anni, 12, ...) accumulati; anni_rif_mask: booleano sugli anni di acc_rif usati per la stima. Ritorna lo stesso formato di acc."""
    out = np.full(acc.shape, np.nan)
    falliti = totale = glo = 0
    for mese in range(12):
        campione = acc_rif[anni_rif_mask, mese]
        if dist == "gamma":
            q, a, b = adatta_gamma(campione)
            out[:, mese] = gamma_a_spi(acc[:, mese], q, a, b)
        else:
            tipo, a, b, g = adatta_spei(campione)
            out[:, mese] = spei_da_parametri(acc[:, mese], tipo, a, b, g)
            glo += int((tipo == 1).sum())
        con_dati = np.isfinite(campione).sum(axis=0) >= MIN_ANNI_RIF       # celle con abbastanza anni: se il fit non riesce e un fallimento del metodo
        falliti += int((con_dati & ~np.isfinite(a)).sum())
        totale += int(con_dati.sum())
    return out, (falliti / totale if totale else 0.0), (glo / totale if totale else 0.0)


def standardizza(m, scala, dist, rif_m=None, rif_anni=None, avvisa=True):
    """Serie mensile standardizzata. m: DataArray mensile (precipitazione per 'gamma', bilancio P - ET0 per 'loglogistica'); scala in mesi; rif_m: serie mensile di riferimento
    (predefinita m); rif_anni = (primo, ultimo) anno del riferimento (predefinito: tutti gli anni di rif_m con 12 mesi). Ritorna DataArray con la stessa forma di m.
    Gli attributi riportano il periodo di riferimento, il numero di anni e l'eventuale avviso."""
    if dist not in ("gamma", "loglogistica"):
        raise ValueError(f"distribuzione sconosciuta: {dist!r}")
    if scala < 1 or int(scala) != scala:
        raise ValueError("scala deve essere un intero >= 1")
    scala = int(scala)
    arr, y0, iy, im, sp, co = _griglia(m)
    rm = m if rif_m is None else rif_m
    arr_r, y0r, _, _, sp_r, _ = _griglia(rm)
    if sp != sp_r:
        raise ValueError("serie e riferimento devono avere le stesse dimensioni spaziali")
    acc, acc_r = accumula(arr, scala), accumula(arr_r, scala)
    anni_r = y0r + np.arange(arr_r.shape[0])
    sel = np.ones(len(anni_r), bool) if rif_anni is None else (anni_r >= rif_anni[0]) & (anni_r <= rif_anni[1])
    # anni utilizzabili: almeno un valore accumulato valido
    sel &= np.isfinite(acc_r).any(axis=tuple(range(1, acc_r.ndim)))
    n_anni = int(sel.sum())
    avviso = ""
    if n_anni < MIN_ANNI_RIF:
        avviso = f"periodo di riferimento di {n_anni} anni (minimo {MIN_ANNI_RIF}): nessun valore stimato"
        sel[:] = False
    elif n_anni < ANNI_RACCOMANDATI:
        avviso = f"periodo di riferimento di {n_anni} anni (raccomandati almeno {ANNI_RACCOMANDATI}): parametri instabili, code poco affidabili"
    if avviso and avvisa:
        warnings.warn(avviso, stacklevel=2)
    z, frac_falliti, frac_glo = _standardizza_array(acc, acc_r, sel, dist)
    # anni del campione senza dato: se sel e tutto falso gli array sono vuoti -> NaN
    res = z[iy, im]
    out = xr.DataArray(res, dims=("time",) + tuple(sp), coords={"time": m.transpose("time", ...)["time"], **co}, name=m.name)
    ya = anni_r[sel]
    out.attrs.update(siccita_scala_mesi=scala, siccita_distribuzione=dist, siccita_rif_anni=n_anni,
                     siccita_rif_periodo=(f"{int(ya.min())}-{int(ya.max())}" if ya.size else ""), siccita_avviso=avviso,
                     siccita_fit_falliti=frac_falliti, siccita_ripiego_glo=frac_glo)
    return out.transpose(*m.dims)


def spi_mensile(rr, scala, rif_rr=None, rif_anni=None, avvisa=True):
    """SPI mensile a `scala` mesi da precipitazione giornaliera rr (mm/giorno). rif_rr: precipitazione giornaliera del periodo di riferimento (predefinita rr)."""
    return standardizza(mensile_da_giornaliera(rr), scala, "gamma", None if rif_rr is None else mensile_da_giornaliera(rif_rr), rif_anni, avvisa).rename(f"SPI{scala}")


def spei_mensile(rr, et0, scala, rif_rr=None, rif_et0=None, rif_anni=None, avvisa=True):
    """SPEI mensile a `scala` mesi dal bilancio giornaliero rr - et0 (mm/giorno). Riferimento: rif_rr e rif_et0 (entrambi o nessuno)."""
    if (rif_rr is None) != (rif_et0 is None):
        raise ValueError("rif_rr e rif_et0 vanno dati insieme")
    d = mensile_da_giornaliera(rr - et0)
    rd = None if rif_rr is None else mensile_da_giornaliera(rif_rr - rif_et0)
    return standardizza(d, scala, "loglogistica", rd, rif_anni, avvisa).rename(f"SPEI{scala}")


# ----------------------------------------------------------------------------------------------------------------------------------
# Indici annuali
# ----------------------------------------------------------------------------------------------------------------------------------
def indici_annuali_da_mensile(z, nome):
    """Dataset annuale ('year') con {nome}_min e {nome}_mesi_secchi da una serie mensile standardizzata z; NaN per gli anni con mesi mancanti."""
    arr, y0, _, _, sp, co = _griglia(z)
    completo = np.isfinite(arr).all(axis=1)
    with np.errstate(all="ignore"):
        mn = np.where(completo, np.min(np.where(np.isfinite(arr), arr, np.inf), axis=1), np.nan)
        ns = np.where(completo, (arr <= SOGLIA_SICCITA).sum(axis=1).astype(float), np.nan)
    anni = y0 + np.arange(arr.shape[0])
    ds = xr.Dataset()
    for suff, a in (("min", mn), ("mesi_secchi", ns)):
        ds[f"{nome}_{suff}"] = xr.DataArray(a, dims=("year",) + tuple(sp), coords={"year": anni, **co})
    # solo gli anni presenti nella serie
    presenti = np.unique(z["time"].dt.year.values)
    return ds.sel(year=presenti)


def indici_siccita(rr, et0=None, rif_rr=None, rif_et0=None, scale=SCALE, rif_anni=None, avvisa=True):
    """Dataset annuale degli indici SPI (e SPEI se et0 e dato) per le scale indicate. rr, et0: serie giornaliere (mm/giorno, DataArray con 'time'); rif_*: serie del periodo di
    riferimento (predefinite le stesse serie). Gli avvisi sul periodo di riferimento sono emessi una sola volta."""
    out = xr.Dataset()
    primo = True
    meta = {}
    for n in scale:
        z = spi_mensile(rr, n, rif_rr, rif_anni, avvisa and primo)
        primo = False
        out.update(indici_annuali_da_mensile(z, f"SPI{n}"))
        meta.setdefault("SPI", z.attrs)
        if et0 is not None:
            z2 = spei_mensile(rr, et0, n, rif_rr if rif_rr is not None else None, rif_et0 if rif_rr is not None else None, rif_anni, False)
            out.update(indici_annuali_da_mensile(z2, f"SPEI{n}"))
            meta.setdefault("SPEI", z2.attrs)
    for v in out.data_vars:
        out[v].attrs.update(long_name=ETICHETTE[v], units=UNITA[v], description=DESCRIZIONI[v])
    a = meta["SPI"]
    falliti = max(m["siccita_fit_falliti"] for m in meta.values())
    glo = meta["SPEI"]["siccita_ripiego_glo"] if "SPEI" in meta else 0.0
    out.attrs.update(siccita_rif_periodo=a["siccita_rif_periodo"], siccita_rif_anni=a["siccita_rif_anni"], siccita_avviso=a["siccita_avviso"], siccita_fit_falliti=falliti, siccita_ripiego_glo=glo,
                     siccita_metodo="SPI: gamma mista (Thom), SPEI: log-logistica PWM non distorti; ET0 Hargreaves-Samani; parametri per mese del calendario sul periodo di riferimento")
    return out
