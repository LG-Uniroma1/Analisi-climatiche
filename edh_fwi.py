# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Canadian Forest Fire Weather Index System (FWI): FFMC, DMC, DC, ISI, BUI e FWI da dati orari, con indici annuali.

Equazioni: Van Wagner (1987), Forestry Technical Report 35 (https://cfs.nrcan.gc.ca/publications?id=19927) e Van Wagner e Pickett (1985), FTR 33
(https://cfs.nrcan.gc.ca/publications?id=19973), nella forma e con le costanti del codice Python pubblicato in Wang, Anderson e Suddaby (2015),
Information Report NOR-X-424, tabella 4 (https://cfs.nrcan.gc.ca/publications?id=36461). Le funzioni passo (ffmc, dmc, dc, isi, bui, fwi) seguono quel codice riga per riga.

Che cosa fa il modulo
- valori di mezzogiorno locale dai dati orari: T (degC), UR (%), vento a 10 m (km/h, dal valore in m/s), pioggia nelle 24 ore che terminano all'ora di mezzogiorno (mm);
- mezzogiorno locale = mezzogiorno solare medio, arrotondato all'ora UTC piu vicina: ora UTC = round(12 - longitudine/15). Per l'Italia (circa 7-19 gradi E) cade tra le 10 e le 11 UTC.
  Il sistema FWI usa il mezzogiorno dell'ora locale standard: la differenza e di meno di un'ora ed e una scelta di progetto;
- stagione: ogni anno i codici ripartono dai valori iniziali standard (FFMC 85, DMC 6, DC 15: Van Wagner 1987) al primo giorno della stagione di calcolo
  (predefinita 1 marzo - 31 ottobre) e sono calcolati giorno per giorno fino alla fine. Il 1 marzo i valori iniziali rappresentano il giorno precedente.
  Non c'e svernamento del DC (nessun riporto da un anno all'altro) e non c'e rilevamento della neve. Le 3-4 prime settimane di maturazione servono ai codici lenti:
  il DC ha tempo di ritardo di circa 52 giorni, il DMC circa 12 giorni, l'FFMC circa 2/3 di giorno. Avvio al 1 marzo = tre mesi di maturazione prima di giugno;
- indici annuali sulla stagione: massimo annuo di ciascun codice (FFMC_max, DMC_max, DC_max, ISI_max, BUI_max, FWI_max) e giorni con FWI >= 21,3 e >= 38,0
  (limiti delle classi di pericolo EFFIS «alto» e «molto alto»: https://forest-fire.emergency.copernicus.eu/about-effis/technical-background/fire-danger-forecast ;
  elenco dei limiti anche in https://confluence.ecmwf.int/spaces/CKB/pages/283569774/Fire+Weather+Index+FWI+%E2%80%93+Dataset+Description).
  Se manca un solo giorno di input nella stagione l'anno e NaN (la ricorsione propagherebbe il vuoto).

Limiti dichiarati
- I fattori di durata del giorno di DMC (el) e DC (fl) sono quelli standard, tarati intorno a 46 gradi N: per l'Italia (36-47 gradi N) sono un'approssimazione, piu rozza al sud;
  il codice R cffdrs prevede correzioni solo sotto i 30 gradi di latitudine.
- Il sistema e calibrato su foreste boreali canadesi (pino): per i climi mediterranei e un indice meteorologico di pericolo, non una previsione di incendio e non considera combustibile ne topografia.
- Il giorno di vento usa il vento a 10 m del modello (non in campo aperto) e la UR e quella da punto di rugiada ERA5 (edh_climate.derive).
- Il FFMC con pioggia: il codice di riferimento ammette il FFMC <= 101 e DMC >= 1 (tabella 4 di NOR-X-424).
- Non provato su dati EDH reali. Provato: i valori di riferimento pubblicati (tabella 7 di NOR-X-424, da Van Wagner e Pickett 1985) a 0,1 e un confronto con xclim.
"""
import numpy as np
import xarray as xr

# Fattori di durata del giorno per mese (gennaio-dicembre): el per il DMC (Van Wagner 1987, tab. 1), fl per il DC (tab. 2), valori di NOR-X-424 tabella 4.
LE_DMC = (6.5, 7.5, 9.0, 12.8, 13.9, 13.9, 12.4, 10.9, 9.4, 8.0, 7.0, 6.0)
LF_DC = (-1.6, -1.6, -1.6, 0.9, 3.8, 5.8, 6.4, 5.0, 2.4, 0.4, -1.6, -1.6)
FFMC_INIZIALE, DMC_INIZIALE, DC_INIZIALE = 85.0, 6.0, 15.0
INIZIO_STAGIONE = (3, 1)     # (mese, giorno)
FINE_STAGIONE = (10, 31)
SOGLIA_ALTO, SOGLIA_MOLTO_ALTO = 21.3, 38.0     # classi EFFIS «alto» e «molto alto»
CODICI = ("FFMC", "DMC", "DC", "ISI", "BUI", "FWI")
INDICI = tuple(f"{c}_max" for c in CODICI) + ("FWI_giorni_alto", "FWI_giorni_molto_alto")

ETICHETTE = {
    "FFMC_max": "FWI: massimo annuo del codice di umidità del combustibile fine (FFMC)",
    "DMC_max": "FWI: massimo annuo del codice di umidità dell'humus (DMC)",
    "DC_max": "FWI: massimo annuo del codice di siccità (DC)",
    "ISI_max": "FWI: massimo annuo dell'indice di propagazione iniziale (ISI)",
    "BUI_max": "FWI: massimo annuo dell'indice di accumulo (BUI)",
    "FWI_max": "FWI: massimo annuo dell'indice meteorologico di incendio (FWI)",
    "FWI_giorni_alto": "FWI: giorni con pericolo alto o superiore (FWI almeno 21,3)",
    "FWI_giorni_molto_alto": "FWI: giorni con pericolo molto alto o superiore (FWI almeno 38,0)",
}
NOMI_BREVI = {
    "FFMC_max": "FFMC massimo", "DMC_max": "DMC massimo", "DC_max": "DC massimo", "ISI_max": "ISI massimo", "BUI_max": "BUI massimo",
    "FWI_max": "FWI massimo", "FWI_giorni_alto": "Giorni FWI alto", "FWI_giorni_molto_alto": "Giorni FWI molto alto",
}
UNITA = {"FFMC_max": "", "DMC_max": "", "DC_max": "", "ISI_max": "", "BUI_max": "", "FWI_max": "",
         "FWI_giorni_alto": "giorni/anno", "FWI_giorni_molto_alto": "giorni/anno"}
DESCRIZIONI = {
    "FFMC_max": "Massimo, nella stagione 1 marzo - 31 ottobre, del FFMC a mezzogiorno locale (scala 0-101): umidità della lettiera superficiale e dei rametti fini, tempo di risposta di circa un giorno.",
    "DMC_max": "Massimo stagionale del DMC: umidità dello strato di humus a media profondità (tempo di risposta di circa 12 giorni).",
    "DC_max": "Massimo stagionale del DC: siccità dello strato profondo del suolo organico (tempo di risposta di circa 52 giorni).",
    "ISI_max": "Massimo stagionale dell'ISI: velocità di propagazione attesa, da FFMC e vento.",
    "BUI_max": "Massimo stagionale del BUI: combustibile disponibile, da DMC e DC.",
    "FWI_max": "Massimo stagionale dell'FWI: intensità attesa del fronte di fuoco, da ISI e BUI (indice adimensionale aperto in alto).",
    "FWI_giorni_alto": "Giorni della stagione 1 marzo - 31 ottobre con FWI a mezzogiorno di almeno 21,3 (classe EFFIS «alto» o superiore).",
    "FWI_giorni_molto_alto": "Giorni della stagione 1 marzo - 31 ottobre con FWI a mezzogiorno di almeno 38,0 (classe EFFIS «molto alto» o superiore).",
}


# ----------------------------------------------------------------------------------------------------------------------------------
# Funzioni passo (array numpy, forma qualsiasi). T degC, H % (0-100), W km/h, P mm in 24 h.
# ----------------------------------------------------------------------------------------------------------------------------------
def ffmc(T, H, W, P, F0):
    """FFMC del giorno da quello precedente F0 (eq. 1-10 di NOR-X-424)."""
    T, H, W, P, F0 = (np.asarray(x, dtype=float) for x in (T, H, W, P, F0))
    with np.errstate(all="ignore"):
        mo = 147.2 * (101.0 - F0) / (59.5 + F0)                                              # eq. 1
        rf = np.where(P > 0.5, P - 0.5, 0.0)                                                  # eq. 2
        mr = mo + 42.5 * rf * np.exp(-100.0 / (251.0 - mo)) * (1.0 - np.exp(-6.93 / np.where(rf <= 0, 1.0, rf)))   # eq. 3a
        mr = np.where(mo > 150.0, mr + 0.0015 * (mo - 150.0) ** 2 * np.sqrt(rf), mr)         # eq. 3b
        mr = np.minimum(mr, 250.0)
        mo = np.where(P > 0.5, mr, mo)
        ed = 0.942 * H ** 0.679 + 11.0 * np.exp((H - 100.0) / 10.0) + 0.18 * (21.1 - T) * (1.0 - np.exp(-0.115 * H))   # eq. 4
        ew = 0.618 * H ** 0.753 + 10.0 * np.exp((H - 100.0) / 10.0) + 0.18 * (21.1 - T) * (1.0 - np.exp(-0.115 * H))   # eq. 5
        k_sec = 0.424 * (1.0 - (H / 100.0) ** 1.7) + 0.0694 * np.sqrt(W) * (1.0 - (H / 100.0) ** 8)                   # eq. 6a
        k_umi = 0.424 * (1.0 - ((100.0 - H) / 100.0) ** 1.7) + 0.0694 * np.sqrt(W) * (1.0 - ((100.0 - H) / 100.0) ** 8)   # eq. 7a
        fk = 0.581 * np.exp(0.0365 * T)                                                       # eq. 6b, 7b
        m_sec = ed + (mo - ed) / 10.0 ** (k_sec * fk)                                         # eq. 8
        m_umi = ew - (ew - mo) / 10.0 ** (k_umi * fk)                                         # eq. 9
        m = np.where(mo > ed, m_sec, np.where(mo < ew, m_umi, mo))
        F = 59.5 * (250.0 - m) / (147.2 + m)                                                  # eq. 10
    return np.clip(F, 0.0, 101.0) + 0.0 * (T + H + W + P)


def dmc(T, H, P, D0, mese):
    """DMC del giorno da quello precedente D0 (eq. 11-17); mese 1-12 (intero o array)."""
    T, H, P, D0 = (np.asarray(x, dtype=float) for x in (T, H, P, D0))
    el = np.asarray(LE_DMC)[np.asarray(mese, dtype=int) - 1]
    with np.errstate(all="ignore"):
        t = np.maximum(T, -1.1)
        rk = 1.894 * (t + 1.1) * (100.0 - H) * (el * 0.0001)                                  # eq. 16-17
        rw = 0.92 * P - 1.27                                                                  # eq. 11
        wmi = 20.0 + 280.0 / np.exp(0.023 * D0)                                               # eq. 12
        b = np.where(D0 <= 33.0, 100.0 / (0.5 + 0.3 * D0), np.where(D0 <= 65.0, 14.0 - 1.3 * np.log(D0), 6.2 * np.log(D0) - 17.2))   # eq. 13a-c
        wmr = wmi + 1000.0 * rw / (48.77 + b * rw)                                            # eq. 14
        pr = np.where(P > 1.5, 43.43 * (5.6348 - np.log(wmr - 20.0)), D0)                     # eq. 15
        pr = np.maximum(pr, 0.0)
        D = np.maximum(pr + rk, 1.0)
    return D + 0.0 * (T + H + P)


def dc(T, P, C0, mese):
    """DC del giorno da quello precedente C0 (eq. 18-23); mese 1-12."""
    T, P, C0 = (np.asarray(x, dtype=float) for x in (T, P, C0))
    fl = np.asarray(LF_DC)[np.asarray(mese, dtype=int) - 1]
    with np.errstate(all="ignore"):
        t = np.maximum(T, -2.8)
        pe = np.maximum((0.36 * (t + 2.8) + fl) / 2.0, 0.0)                                   # eq. 22
        rw = 0.83 * P - 1.27                                                                  # eq. 18
        smi = 800.0 * np.exp(-C0 / 400.0)                                                     # eq. 19
        dr = C0 - 400.0 * np.log(1.0 + (3.937 * rw) / smi)                                    # eq. 20-21
        base = np.where(P > 2.8, np.maximum(dr, 0.0), C0)
        out = base + pe                                                                       # eq. 23
    return out + 0.0 * (T + P)


def isi(F, W):
    """ISI da FFMC e vento W (km/h) (eq. 24-26)."""
    F, W = np.asarray(F, dtype=float), np.asarray(W, dtype=float)
    mo = 147.2 * (101.0 - F) / (59.5 + F)
    ff = 19.115 * np.exp(mo * -0.1386) * (1.0 + (mo ** 5.31) / 49300000.0)
    return ff * np.exp(0.05039 * W)


def bui(D, C):
    """BUI da DMC e DC (eq. 27a-b)."""
    D, C = np.asarray(D, dtype=float), np.asarray(C, dtype=float)
    with np.errstate(all="ignore"):
        den = D + 0.4 * C
        r1 = np.where(den <= 0, 0.0, 0.8 * C * D / den)
        r2 = D - (1.0 - np.where(den <= 0, 0.0, 0.8 * C / den)) * (0.92 + (0.0114 * D) ** 1.7)
        b = np.where(D <= 0.4 * C, r1, r2)
    return np.maximum(b, 0.0)


def fwi(I, B):
    """FWI da ISI e BUI (eq. 28-30)."""
    I, B = np.asarray(I, dtype=float), np.asarray(B, dtype=float)
    with np.errstate(all="ignore"):
        bb = np.where(B <= 80.0, 0.1 * I * (0.626 * B ** 0.809 + 2.0), 0.1 * I * (1000.0 / (25.0 + 108.64 / np.exp(0.023 * B))))   # eq. 28a-b
        out = np.where(bb <= 1.0, bb, np.exp(2.72 * (0.434 * np.log(np.where(bb <= 0, 1.0, bb))) ** 0.647))                          # eq. 30a-b
    return out


def serie_codici(T, H, W, P, mese, F0=FFMC_INIZIALE, D0=DMC_INIZIALE, C0=DC_INIZIALE):
    """Serie dei sei indici. T, H, W, P: array con il tempo come primo asse (giorni consecutivi); mese: array 1-12 della stessa lunghezza.
    H oltre 100 e riportata a 100 come nel codice di riferimento. Ritorna dict nome -> array della stessa forma. Un NaN in un giorno si propaga ai giorni seguenti."""
    T, H, W, P = (np.asarray(x, dtype=float) for x in (T, H, W, P))
    H = np.minimum(H, 100.0)
    n = T.shape[0]
    mese = np.asarray(mese, dtype=int)
    if mese.shape[0] != n:
        raise ValueError("mese deve avere la stessa lunghezza del tempo")
    sh = T.shape[1:]
    f, d, c = (np.full(sh, v, dtype=float) for v in (F0, D0, C0))
    out = {k: np.empty(T.shape) for k in CODICI}
    for i in range(n):
        f = ffmc(T[i], H[i], W[i], P[i], f)
        d = dmc(T[i], H[i], P[i], d, int(mese[i]))
        c = dc(T[i], P[i], c, int(mese[i]))
        ii = isi(f, W[i])
        bb = bui(d, c)
        out["FFMC"][i], out["DMC"][i], out["DC"][i], out["ISI"][i], out["BUI"][i], out["FWI"][i] = f, d, c, ii, bb, fwi(ii, bb)
    return out


# ----------------------------------------------------------------------------------------------------------------------------------
# Dai dati orari ai valori di mezzogiorno locale
# ----------------------------------------------------------------------------------------------------------------------------------
def ora_utc_mezzogiorno(lon):
    """Ora UTC (0-23) piu vicina al mezzogiorno solare medio della longitudine (gradi E, anche array)."""
    return np.mod(np.round(12.0 - np.asarray(lon, dtype=float) / 15.0), 24).astype(int)


def valori_mezzogiorno(d, lon=None):
    """Valori di mezzogiorno locale da un Dataset orario derivato (edh_climate.derive: t2m_c, rh, wind10, pr_mm_h) con passo orario regolare.
    lon: longitudine in gradi (numero o DataArray); predefinita la coordinata 'longitude' di d. Ritorna Dataset giornaliero con T (degC), H (%), W (km/h), P (mm nelle 24 h che
    terminano al mezzogiorno; NaN se nelle 24 ore ce ne sono meno di 24 con dato)."""
    for v in ("t2m_c", "rh", "wind10", "pr_mm_h"):
        if v not in d:
            raise KeyError(f"manca la variabile oraria {v} per il FWI")
    t = d["time"]
    if t.size > 1:
        passi = np.unique(np.diff(t.values).astype("timedelta64[s]").astype(int))
        if not (passi.size == 1 and passi[0] == 3600):
            raise ValueError("il FWI richiede dati orari con passo regolare di 1 ora")
    if lon is None:
        if "longitude" not in d.coords:
            raise ValueError("serve la longitudine (argomento lon o coordinata 'longitude')")
        lon = d["longitude"]
    if not isinstance(lon, xr.DataArray):
        lon = xr.DataArray(float(lon))
    ora = xr.DataArray(ora_utc_mezzogiorno(lon.values), dims=lon.dims, coords=lon.coords) if lon.ndim else xr.DataArray(int(ora_utc_mezzogiorno(float(lon))))
    maschera = d["time"].dt.hour == ora
    pioggia24 = d["pr_mm_h"].rolling(time=24, min_periods=24).sum()
    out = xr.Dataset()
    for nome, x in (("T", d["t2m_c"]), ("H", d["rh"]), ("W", d["wind10"] * 3.6), ("P", pioggia24)):
        out[nome] = x.where(maschera).resample(time="1D").max()
    return out


def _mask_stagione(tempi, inizio, fine):
    m, g = tempi.dt.month.values, tempi.dt.day.values
    k = m * 100 + g
    return (k >= inizio[0] * 100 + inizio[1]) & (k <= fine[0] * 100 + fine[1])


def indici_annuali_anno(mz, anno=None, inizio=INIZIO_STAGIONE, fine=FINE_STAGIONE):
    """Indici annuali di un anno da valori di mezzogiorno mz (Dataset T, H, W, P giornaliero di UN anno). Ritorna Dataset con la dimensione 'year' (lunghezza 1)."""
    sel = _mask_stagione(mz["time"], inizio, fine)
    ms = mz.isel(time=np.flatnonzero(sel))
    if ms["time"].size == 0:
        raise ValueError("nessun giorno nella stagione di calcolo")
    if anno is None:
        anno = int(ms["time"].dt.year.values[0])
    dims = ms["T"].dims
    ax = dims.index("time")
    perm = [ax] + [i for i in range(len(dims)) if i != ax]
    arr = {k: ms[k].transpose(*[dims[i] for i in perm]).values for k in ("T", "H", "W", "P")}
    cod = serie_codici(arr["T"], arr["H"], arr["W"], arr["P"], ms["time"].dt.month.values)
    completo = np.isfinite(arr["T"]) & np.isfinite(arr["H"]) & np.isfinite(arr["W"]) & np.isfinite(arr["P"])
    tutto = completo.all(axis=0)
    spazio = [dims[i] for i in perm[1:]]
    coords = {k: ms.coords[k] for k in spazio if k in ms.coords}

    def _da(a, nome):
        a = np.where(tutto, a, np.nan)
        da = xr.DataArray(a[None], dims=("year", *spazio), coords={"year": [int(anno)], **coords}, name=nome)
        return da

    out = xr.Dataset()
    for c in CODICI:
        out[f"{c}_max"] = _da(np.nanmax(np.where(np.isfinite(cod[c]), cod[c], -np.inf), axis=0), f"{c}_max")
    f = cod["FWI"]
    out["FWI_giorni_alto"] = _da((f >= SOGLIA_ALTO).sum(axis=0).astype(float), "FWI_giorni_alto")
    out["FWI_giorni_molto_alto"] = _da((f >= SOGLIA_MOLTO_ALTO).sum(axis=0).astype(float), "FWI_giorni_molto_alto")
    return out


def indici_fwi_da_raw(raw, lon=None, inizio=INIZIO_STAGIONE, fine=FINE_STAGIONE):
    """Indici annuali del FWI da un Dataset orario standard (come clim['raw_h']; anche RawAnnuale, un anno alla volta). Ritorna Dataset con 'year' e gli attributi di ETICHETTE/UNITA/DESCRIZIONI."""
    import edh_climate as E
    import edh_raw as RAW
    parti = []
    for anno, g in RAW.per_anno(raw):
        d = E.derive(g)
        mz = valori_mezzogiorno(d, lon)
        parti.append(indici_annuali_anno(mz, int(anno), inizio, fine))
    if not parti:
        raise ValueError("nessun anno nei dati")
    out = xr.concat(parti, dim="year") if len(parti) > 1 else parti[0]
    for v in out.data_vars:
        out[v].attrs.update(long_name=ETICHETTE[v], units=UNITA[v], description=DESCRIZIONI[v])
    out.attrs.update(fwi_stagione=f"{inizio[0]:02d}-{inizio[1]:02d} / {fine[0]:02d}-{fine[1]:02d}", fwi_valori_iniziali=f"FFMC {FFMC_INIZIALE:g}, DMC {DMC_INIZIALE:g}, DC {DC_INIZIALE:g}",
                     fwi_mezzogiorno="mezzogiorno solare medio arrotondato all'ora UTC; pioggia = 24 ore che terminano a quell'ora",
                     fwi_fattori_giorno="standard (circa 46 gradi N): approssimazione per l'Italia")
    return out
