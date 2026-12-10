# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Dati orari grezzi letti dalla cache su disco invece che tenuti in RAM (AC-11, modalita a basso consumo `retain_raw=False`).

`RawAnnuale` e un riferimento ai file annuali della cache (un file NetCDF per anno, scritti da `edh_climate.extract` / `edh_cache.extract`): conosce gli
anni e le variabili statiche, ma non tiene i valori orari. I consumatori che lavorano anno per anno (indicatori, indici con il sole, serie CMCC, indici nuovi,
statistiche per cella, Excel) usano `per_anno(raw)` e leggono UN anno alla volta; per tutti gli altri `RawAnnuale` si comporta come il Dataset di prima:
`raw["t2m"]`, `raw.sel(...)`, `E.derive(raw)` leggono l'intera serie dal disco (stesso risultato di prima, ma in quel momento la memoria torna quella legacy:
`caricamenti_completi` conta quante volte e successo). I valori sono quelli dei file di cache: per un anno non in cache l'estrazione li scrive e poi li rilegge.

Nulla cambia con `retain_raw=True` (predefinito di `run_analysis`/`run_climate`): `raw_h` e `raw_f` restano Dataset in RAM.
Provato solo con dati sintetici; non in Colab.
"""
from pathlib import Path

import xarray as xr


class RawAnnuale:
    """Riferimento ai file annuali della cache: nessun valore orario in memoria. `files`: {anno: percorso}; `static`: file delle variabili statiche (lsm, orog) o None."""

    def __init__(self, files, static=None, attrs=None, variabili=None, post=None):
        self.post = post        # funzione Dataset -> Dataset applicata a ogni anno letto (es. conversione ERA5 tp -> avg_tprate)
        self.files = {int(y): Path(f) for y, f in files.items()}
        if not self.files:
            raise ValueError("RawAnnuale senza anni")
        self.static = Path(static) if static is not None else None
        self.attrs = dict(attrs or {})
        self.variabili = list(variabili) if variabili is not None else None
        self.caricamenti_completi = 0
        self._static_ds = None

    # ------------------------------------------------------------------ anni
    @property
    def anni(self):
        return sorted(self.files)

    def anni_coperti(self):
        a = self.anni
        return a[0], a[-1]

    def _statiche(self):
        if self.static is None:
            return None
        if self._static_ds is None:
            with xr.open_dataset(self.static) as d:
                self._static_ds = d.load()
        return self._static_ds

    def anno(self, y):
        """Dataset di un solo anno (variabili orarie + statiche), letto dal disco."""
        y = int(y)
        if y not in self.files:
            raise KeyError(f"anno {y} non presente: {self.anni[0]}-{self.anni[-1]}")
        f = self.files[y]
        if not f.exists():
            raise FileNotFoundError(f"File di cache mancante: {f}. Il basso consumo legge i dati dalla cache: non cancellarla durante l'esecuzione, "
                                    "oppure riesegui la sezione 6 (o usa retain_raw=True).")
        with xr.open_dataset(f) as d:
            ds = d.load()
        if self.post is not None:
            ds = self.post(ds)
        st = self._statiche()
        if st is not None:
            ds = ds.assign({v: st[v] for v in st.data_vars})
        return ds

    def carica(self, y0=None, y1=None):
        """Dataset dell'intero periodo (o degli anni y0..y1): equivale al raw di prima. Occupa la memoria legacy finche il risultato vive."""
        anni = [y for y in self.anni if (y0 is None or y >= y0) and (y1 is None or y <= y1)]
        if not anni:
            raise ValueError("nessun anno nel periodo richiesto")
        self.caricamenti_completi += 1
        parti = []
        for y in anni:
            with xr.open_dataset(self.files[y]) as d:
                p = d.load()
            parti.append(self.post(p) if self.post is not None else p)
        raw = xr.concat(parti, dim="time")
        del parti
        st = self._statiche()
        if st is not None:
            raw = raw.assign({v: st[v] for v in st.data_vars})
        raw.attrs.update(self.attrs)
        return raw

    # ------------------------------------------------------------ compatibilita
    def __getattr__(self, nome):
        if nome.startswith("_") or nome in ("files", "static", "attrs", "variabili", "caricamenti_completi", "post"):
            raise AttributeError(nome)
        return getattr(self.carica(), nome)

    def __getitem__(self, chiave):
        return self.carica()[chiave]

    def __contains__(self, chiave):
        v = self.variabili
        if v is not None:
            st = self._statiche()
            return chiave in v or (st is not None and chiave in st.data_vars)
        return chiave in self.carica()

    def __repr__(self):
        a = self.anni
        return f"RawAnnuale({a[0]}-{a[-1]}, {len(a)} anni, {len(self.variabili or [])} variabili, dalla cache su disco)"


def e_lazy(raw):
    return isinstance(raw, RawAnnuale)


def per_anno(raw):
    """Iteratore (anno, Dataset dell'anno): per un Dataset in RAM e raw.groupby('time.year') (come prima); per RawAnnuale legge un anno alla volta."""
    if isinstance(raw, RawAnnuale):
        return ((y, raw.anno(y)) for y in raw.anni)
    return iter(raw.groupby("time.year"))


def blocchi(raw):
    """Iteratore di (anno o None, Dataset): per un RawAnnuale un anno alla volta dal disco; per un Dataset in RAM un solo blocco (il Dataset intero, come prima).
    Per funzioni che agiscono istante per istante: il risultato e lo stesso, cambia solo la memoria."""
    if isinstance(raw, RawAnnuale):
        return per_anno(raw)
    return iter([(None, raw)])


def anni_coperti(raw):
    """(primo anno, ultimo anno) di un raw, in RAM o su disco."""
    if isinstance(raw, RawAnnuale):
        return raw.anni_coperti()
    y = raw["time"].dt.year
    return int(y.min()), int(y.max())


def primo_anno(raw):
    """Dataset con un solo anno (il primo) per leggere griglia e coordinate senza caricare tutto; per un Dataset in RAM e il Dataset stesso."""
    return raw.anno(raw.anni[0]) if isinstance(raw, RawAnnuale) else raw


def carica(raw, y0=None, y1=None):
    """Dataset in RAM (identita per un Dataset)."""
    if isinstance(raw, RawAnnuale):
        return raw.carica(y0, y1)
    return raw if y0 is None and y1 is None else raw.sel(time=slice(f"{y0}-01-01", f"{y1}-12-31 23:59"))


def riduci_per_anno(raw, fn, dim="time"):
    """Applica fn(Dataset di un anno) a ogni anno e concatena i risultati lungo `dim`. Vale solo per funzioni che agiscono istante per istante
    (derive, area_mean, indici orari, resample giornaliero): con un Dataset in RAM si applica a tutto in una volta, come prima."""
    if not isinstance(raw, RawAnnuale):
        return fn(raw)
    parti = [fn(g) for _, g in per_anno(raw)]
    return xr.concat(parti, dim=dim) if len(parti) > 1 else parti[0]


def serie_variabile(raw, nome, finestra=None):
    """DataArray della variabile derivata `nome` (t2m_c, rh, wind10, pr_mm_h, ...) per tutto il periodo, calcolata anno per anno.
    Con un raw in RAM equivale a E.derive(raw)[nome]; con RawAnnuale tiene in memoria solo quella variabile e un anno di dati grezzi.
    finestra: (anno_inizio, anno_fine) facoltativa."""
    import edh_climate as E
    if not isinstance(raw, RawAnnuale):
        r = raw if finestra is None else raw.sel(time=slice(f"{finestra[0]}-01-01", f"{finestra[1]}-12-31 23:59"))
        return E.derive(r)[nome]
    parti = []
    for y, g in per_anno(raw):
        if finestra is not None and not (finestra[0] <= y <= finestra[1]):
            continue
        parti.append(E.derive(g)[nome])
    if not parti:
        raise ValueError("nessun anno nella finestra richiesta")
    return xr.concat(parti, dim="time") if len(parti) > 1 else parti[0]


def serie_variabili(raw, nomi, finestra=None):
    """{nome: DataArray} delle variabili derivate richieste (quelle che esistono), calcolate in un solo passaggio sugli anni: in RAM restano solo
    le variabili chieste e un anno di dati grezzi. Con un Dataset in RAM equivale a {n: E.derive(raw)[n]}."""
    import edh_climate as E
    if not isinstance(raw, RawAnnuale):
        r = raw if finestra is None else raw.sel(time=slice(f"{finestra[0]}-01-01", f"{finestra[1]}-12-31 23:59"))
        d = E.derive(r)
        return {n: d[n] for n in nomi if n in d}
    parti = {}
    for y, g in per_anno(raw):
        if finestra is not None and not (finestra[0] <= y <= finestra[1]):
            continue
        d = E.derive(g)
        for n in nomi:
            if n in d:
                parti.setdefault(n, []).append(d[n].load())
        del d, g
    return {n: (xr.concat(p, dim="time") if len(p) > 1 else p[0]) for n, p in parti.items()}
