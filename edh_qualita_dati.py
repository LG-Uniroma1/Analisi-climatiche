# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Qualita dei dati prima dell'aggregazione (AC-08): ore attese e disponibili, duplicati, lacune, giorni validi, copertura annua, quality flag per indice.

Principi (rapporto di revisione, sezione 6):
- Un anno senza alcun dato NON vale zero: i valori diventano NaN (maschera_anni_vuoti) e il flag e 'non_calcolabile'.
- Estremi, conteggi, somme, sequenze e medie sono trattati in modo diverso e NON si scalano proporzionalmente alla copertura:
  estremo = massimo/minimo dei dati presenti, possibile sottostima se mancano ore (il flag guarda anche se il giorno del massimo e completo);
  conteggio e somma = valore sui dati presenti, e un limite inferiore se mancano dati (nessun riproporzionamento);
  sequenza = incerta se qualche giorno manca (una lacuna puo interrompere o allungare una sequenza); media = media dei dati presenti.
- Le soglie di completezza sono parametri (SOGLIE_COMPLETEZZA), non verita scientifiche: valori di progetto da confermare, nessuna norma li impone.
  Una soglia unica non esaurisce il problema (poche ore mancanti durante un estremo hanno effetto selettivo): per questo ogni tipo ha la sua regola.
- Dati orari attesi: 24 valori per giorno UTC (stesso giorno di edh_climate.indicators_year). I duplicati di istante sono contati e scartati (si tiene il primo).
Non cambia nessun indicatore esistente se i dati sono completi (test di regressione); tutto provato solo con dati sintetici.
"""
import numpy as np
import pandas as pd
import xarray as xr

ORE_GIORNO = 24
TIPI = ("estremo", "conteggio", "somma", "sequenza", "media")
SOGLIE_COMPLETEZZA = {"estremo": 0.99, "conteggio": 0.99, "somma": 0.99, "sequenza": 1.0, "media": 0.90}   # frazione minima di ore presenti per 'ok'
FLAG = {"estremo": "possibile_sottostima_estremo", "conteggio": "limite_inferiore", "somma": "limite_inferiore",
        "sequenza": "sequenza_incerta", "media": "copertura_bassa"}
FLAG_OK, FLAG_VUOTO = "ok", "non_calcolabile"

# Tipo di ogni indicatore di edh_climate.indicators_year (prefissi: h_* = ore sopra soglia, utci_h_* = ore per classe).
TIPO_INDICATORE = {
    "tmean": "media", "rh_mean": "media", "wind_mean": "media",
    "TXx": "estremo", "TNx": "estremo", "TNn": "estremo", "rx1day": "estremo", "rx5day": "estremo", "wind_max": "estremo",
    "heat_index_max": "estremo", "wbgt_shade_max": "estremo",
    "summer_days": "conteggio", "hot_days": "conteggio", "very_hot_days": "conteggio", "tropical_nights": "conteggio", "frost_days": "conteggio",
    "wet_days": "conteggio", "heavy_rain_days": "conteggio",
    "HDD": "somma", "CDD": "somma", "HDD_eurostat": "somma", "CDD_eurostat": "somma", "prcptot": "somma", "prcptot_etccdi": "somma",
    "heatwave_events": "sequenza", "heatwave_days": "sequenza", "heatwave_maxlen": "sequenza", "cdd_dry": "sequenza",
}
_PRECIP = ("prcptot", "prcptot_etccdi", "rx1day", "rx5day", "wet_days", "heavy_rain_days", "cdd_dry")


def tipo_indicatore(nome):
    """Tipo ('estremo', 'conteggio', 'somma', 'sequenza', 'media') di un indicatore; None se non classificato."""
    if nome in TIPO_INDICATORE:
        return TIPO_INDICATORE[nome]
    if nome.startswith("h_") or nome.startswith("utci_h_"):
        return "conteggio"
    return None


def sorgenti_indicatore(nome):
    """Variabili orarie di edh_climate (raw) da cui dipende l'indicatore: la copertura e il minimo tra queste."""
    if nome in _PRECIP:
        return ("avg_tprate",)
    if nome in ("wind_mean", "wind_max"):
        return ("u10", "v10")
    if nome == "rh_mean":
        return ("t2m", "d2m")
    if nome.startswith("h_utci") or nome.startswith("utci") or nome in ("heat_index_max", "wbgt_shade_max") or nome.startswith(("h_heat", "h_wbgt")):
        return ("t2m", "d2m", "u10", "v10")
    return ("t2m",)


# ------------------------------------------------------------------------------------------------------------------
# Asse temporale: duplicati e lacune
# ------------------------------------------------------------------------------------------------------------------
def analizza_tempo(time, passo="h"):
    """Controlla un asse temporale di dati orari (passo='h') o giornalieri (passo='D'): ordine, duplicati, lacune.
    Ritorna dict(n, passo, ordinato, n_duplicati, n_mancanti, lacune=[(da, a, n_istanti_mancanti)], completo). Le date sono stringhe ISO."""
    t = pd.DatetimeIndex(np.asarray(getattr(time, "values", time)))
    ordinato = bool(t.is_monotonic_increasing)
    dup = int(t.duplicated().sum())
    u = t.drop_duplicates().sort_values()
    lacune = []
    mancanti = 0
    if len(u) > 1:
        dt = pd.Timedelta(1, passo)
        salti = np.where(np.diff(u.values) > dt.to_timedelta64())[0]
        for i in salti:
            n = int((u[i + 1] - u[i]) / dt) - 1
            mancanti += n
            lacune.append((str(u[i + 1 - 1] + dt), str(u[i + 1] - dt), n))
    return {"n": int(len(t)), "passo": passo, "ordinato": ordinato, "n_duplicati": dup, "n_mancanti": int(mancanti), "lacune": lacune,
            "completo": bool(ordinato and dup == 0 and mancanti == 0)}


def senza_duplicati(x):
    """Scarta gli istanti ripetuti (tiene il primo) e ordina; ritorna (x, numero di duplicati scartati)."""
    t = pd.DatetimeIndex(x["time"].values)
    d = t.duplicated()
    if d.any():
        x = x.isel(time=np.where(~d)[0])
    if not pd.DatetimeIndex(x["time"].values).is_monotonic_increasing:
        x = x.sortby("time")
    return x, int(d.sum())


# ------------------------------------------------------------------------------------------------------------------
# Copertura giornaliera e annua
# ------------------------------------------------------------------------------------------------------------------
def ore_per_giorno(x):
    """Ore disponibili (valore non mancante, senza duplicati) per giorno UTC e per cella: DataArray con dimensione 'time' giornaliera.
    Un giorno senza nessuna ora (lacuna) compare con 0, non scompare."""
    x, _ = senza_duplicati(x)
    return x.notnull().resample(time="1D").sum()


def giorni_validi(x, min_ore=ORE_GIORNO):
    """Maschera booleana giornaliera: il giorno ha almeno `min_ore` ore valide (predefinito tutte e 24)."""
    return ore_per_giorno(x) >= min_ore


def copertura_annuale(x):
    """Per anno e per cella: ore_disponibili, ore_attese (24 x giorni del calendario), frazione_ore, giorni_validi (24 ore su 24), giorni_attesi, anno_vuoto.
    L'anno e atteso intero (la pipeline lavora su anni solari completi): un anno parziale appare come copertura bassa, non come anno completo."""
    ore = ore_per_giorno(x)
    anno = ore["time"].dt.year.values
    out = {k: [] for k in ("ore_disponibili", "ore_attese", "frazione_ore", "giorni_validi", "giorni_attesi", "anno_vuoto")}
    anni = np.unique(anno)
    for y in anni:
        o = ore.isel(time=np.where(anno == y)[0])
        attesi = 366 if (y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)) else 365
        disp = o.sum("time")
        out["ore_disponibili"].append(disp)
        out["ore_attese"].append(xr.zeros_like(disp) + ORE_GIORNO * attesi)
        out["frazione_ore"].append(disp / (ORE_GIORNO * attesi))
        out["giorni_validi"].append((o >= ORE_GIORNO).sum("time"))
        out["giorni_attesi"].append(xr.zeros_like(disp) + attesi)
        out["anno_vuoto"].append(disp == 0)
    return xr.Dataset({k: xr.concat(v, dim=pd.Index(anni, name="year")) for k, v in out.items()})


def maschera_anni_vuoti(ind, raw):
    """Rende NaN gli indicatori annui (Dataset con dimensione 'year') degli anni/celle in cui la variabile sorgente non ha alcun dato:
    un anno senza dati non vale zero. Gli altri valori restano identici."""
    cov = {}
    out = ind.copy()
    for nome in ind.data_vars:
        if "year" not in ind[nome].dims:
            continue
        ok = None
        for v in sorgenti_indicatore(nome):
            if v not in raw or "time" not in raw[v].dims:
                continue
            if v not in cov:
                cov[v] = ~copertura_annuale(raw[v])["anno_vuoto"]
            ok = cov[v] if ok is None else (ok & cov[v])
        if ok is not None:
            ok = ok.reindex(year=ind["year"], fill_value=True)
            out[nome] = ind[nome].where(ok.transpose(*[d for d in ind[nome].dims if d in ok.dims]))
    return out


# ------------------------------------------------------------------------------------------------------------------
# Quality flag per indice
# ------------------------------------------------------------------------------------------------------------------
def flag_qualita(tipo, frazione_ore, anno_vuoto, giorni_mancanti=None, estremo_completo=None, soglie=None):
    """Quality flag (stringhe) di un indice di un certo tipo, dato per anno e cella: 'ok', il flag del tipo (vedi FLAG) o 'non_calcolabile'.
    frazione_ore: frazione di ore presenti; anno_vuoto: nessun dato; giorni_mancanti: giorni non completi (per le sequenze);
    estremo_completo: bool, il giorno dell'estremo ha tutte le ore (per gli estremi; None = non verificato, vale solo la copertura).
    Nessun valore viene scalato: il flag descrive l'affidabilita, non corregge il numero."""
    if tipo not in TIPI:
        raise ValueError(f"tipo sconosciuto: {tipo!r} (ammessi: {TIPI})")
    soglia = (soglie or SOGLIE_COMPLETEZZA)[tipo]
    ok = frazione_ore >= soglia
    if tipo == "sequenza" and giorni_mancanti is not None:
        ok = ok & (giorni_mancanti == 0)
    if tipo == "estremo" and estremo_completo is not None:
        ok = ok & estremo_completo
    f = xr.where(ok, FLAG_OK, FLAG[tipo])
    return xr.where(anno_vuoto, FLAG_VUOTO, f)


def estremo_giorno_completo(x, modo="max"):
    """Per anno e cella: il giorno (UTC) che contiene il massimo (modo='max') o il minimo ('min') orario ha tutte le 24 ore? Se manca anche un'ora
    nel giorno dell'estremo il valore potrebbe essere sottostimato: e il caso che una soglia unica di copertura non vede. Cella senza dati: False."""
    x, _ = senza_duplicati(x)
    x = x.transpose("time", ...)
    giorni_ok = (x.notnull().resample(time="1D").sum() >= ORE_GIORNO).transpose("time", ...)
    d0 = pd.Timestamp(giorni_ok["time"].values[0])
    t = pd.DatetimeIndex(x["time"].values)
    anni = np.unique(t.year)
    res = []
    for y in anni:
        sel = np.where(t.year == y)[0]
        a = x.values[sel].astype(float)
        vuoto = np.isnan(a).all(axis=0)
        b = np.where(np.isnan(a), -np.inf if modo == "max" else np.inf, a)
        k = b.argmax(axis=0) if modo == "max" else b.argmin(axis=0)
        giorno = ((t[sel].normalize() - d0) / pd.Timedelta(days=1)).astype(int).values[k]
        completo = np.take_along_axis(giorni_ok.values, giorno[None], axis=0)[0] & ~vuoto
        res.append(xr.DataArray(completo, dims=x.dims[1:], coords={c: v for c, v in x.coords.items() if c != "time" and "time" not in v.dims}))
    return xr.concat(res, dim=pd.Index(anni, name="year"))


def qualita_indicatori(ind, raw):
    """Dataset di quality flag con le stesse variabili e dimensioni di `ind` (output di compute_indicators) per gli indicatori classificati.
    Usa la copertura oraria delle variabili sorgente (minimo tra queste) del Dataset orario `raw`. Gli indicatori non classificati sono omessi."""
    cov = {}
    out = {}
    for nome in ind.data_vars:
        tipo = tipo_indicatore(nome)
        if tipo is None or "year" not in ind[nome].dims:
            continue
        fr = vuoto = gm = None
        for v in sorgenti_indicatore(nome):
            if v not in raw or "time" not in raw[v].dims:
                continue
            if v not in cov:
                cov[v] = copertura_annuale(raw[v])
            c = cov[v]
            fr = c["frazione_ore"] if fr is None else xr.where(c["frazione_ore"] < fr, c["frazione_ore"], fr)
            vuoto = c["anno_vuoto"] if vuoto is None else (vuoto | c["anno_vuoto"])
            m = c["giorni_attesi"] - c["giorni_validi"]
            gm = m if gm is None else xr.where(m > gm, m, gm)
        if fr is None:
            continue
        eg = None
        if tipo == "estremo" and nome in ("TXx", "TNn") and "t2m" in raw:
            eg = estremo_giorno_completo(raw["t2m"], "max" if nome == "TXx" else "min")
        fl = flag_qualita(tipo, fr, vuoto, gm, eg)
        out[nome] = fl.reindex(year=ind["year"], fill_value=FLAG_OK).broadcast_like(ind[nome]).transpose(*ind[nome].dims)
    return xr.Dataset(out)


def riepilogo(ind, raw):
    """Riepilogo serializzabile (JSON) della qualita: tempo, copertura annua e conteggio dei flag per indicatore. Nessun NaN."""
    rep = {"schema_version": 1, "variabili": {}}
    for v in raw.data_vars:
        if "time" not in raw[v].dims:
            continue
        t = analizza_tempo(raw["time"].values, "h")
        c = copertura_annuale(raw[v])
        rep["variabili"][v] = {"istanti": t["n"], "duplicati": t["n_duplicati"], "istanti_mancanti": t["n_mancanti"], "lacune": t["lacune"][:20],
                               "frazione_ore_minima": float(c["frazione_ore"].min()), "anni_vuoti": [int(y) for y in c["year"].values if bool(c["anno_vuoto"].sel(year=y).any())]}
    q = qualita_indicatori(ind, raw)
    rep["flag_per_indicatore"] = {n: {k: int((q[n] == k).sum()) for k in np.unique(q[n].values)} for n in q.data_vars}
    rep["soglie_completezza"] = dict(SOGLIE_COMPLETEZZA)
    rep["nota"] = "I flag descrivono l'affidabilita, nessun valore e scalato per la copertura."
    return rep


# ------------------------------------------------------------------------------------------------------------------
# Unita sospette
# ------------------------------------------------------------------------------------------------------------------
INTERVALLI_UNITA = {   # (min, max) plausibili nell'unita attesa; servono a intercettare K al posto di degC, mm/h al posto di mm/giorno ecc., non a validare i dati
    "t2m": (170.0, 340.0, "K"), "d2m": (170.0, 340.0, "K"), "u10": (-120.0, 120.0, "m/s"), "v10": (-120.0, 120.0, "m/s"),
    "avg_tprate": (0.0, 0.05, "kg m-2 s-1"),
    "tx": (-90.0, 65.0, "degC"), "tn": (-90.0, 65.0, "degC"), "tmedia": (-90.0, 65.0, "degC"), "rr": (0.0, 2000.0, "mm/giorno"),
}


def controlla_unita(dati, nomi=None):
    """Errore (ValueError) se i valori di una variabile cadono fuori dall'intervallo fisicamente plausibile della sua unita attesa
    (INTERVALLI_UNITA: orarie EDH in K, kg m-2 s-1, m/s; giornaliere in degC e mm/giorno). `dati`: Dataset o dict di DataArray; nomi: sottoinsieme.
    Solo un controllo di plausibilita: non converte nulla."""
    problemi = []
    chiavi = list(dati.keys()) if hasattr(dati, "keys") else list(dati.data_vars)
    for k in chiavi:
        if k not in INTERVALLI_UNITA or (nomi is not None and k not in nomi) or dati[k] is None:
            continue
        lo, hi, u = INTERVALLI_UNITA[k]
        v = np.asarray(dati[k].values if hasattr(dati[k], "values") else dati[k], dtype=float)
        v = v[np.isfinite(v)]
        if v.size and (v.min() < lo or v.max() > hi):
            problemi.append(f"{k}: valori da {v.min():.4g} a {v.max():.4g} fuori dall'intervallo plausibile [{lo:g}, {hi:g}] {u}; unita sbagliata?")
    if problemi:
        raise ValueError("; ".join(problemi))
    return True
