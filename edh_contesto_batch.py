"""Contesto temporale ai confini dei blocchi (AC-08): calcolo di indici su serie a blocchi di anni con giorni di contesto prima e dopo, risultato uguale a quello seriale.

Gli indici con finestre mobili o sequenze non si possono calcolare un anno alla volta tagliando i dati al 31 dicembre: servono i giorni vicini.
Margini minimi per produrre un anno corretto (giorni prima, giorni dopo), da edh_registro_indici:
- Rx5day (finestra di 5 giorni attribuita all'anno dell'ultimo giorno): 4 prima, 0 dopo;
- EHF (media dei 3 giorni i, i+1, i+2 meno la media dei 30 giorni precedenti): 30 prima, 2 dopo;
- percentili di calendario (finestra centrata di 5 giorni): le soglie si stimano dalla serie storica intera (parametro rif) e non dipendono dal blocco: 0 e 0;
- sequenze (WSDI, CSDI, ondate): nessun margine fisso e sufficiente (una sequenza puo attraversare piu confini): serie continua con una regola di
  attribuzione esplicita (edh_indici_nuovi.conta_sequenze_continue); in un calcolo a blocchi il margine dopo deve superare la sequenza piu lunga attesa.
I giorni di contesto servono solo al calcolo: i risultati degli anni di contesto sono scartati. All'inizio e alla fine della serie completa non c'e contesto:
i primi giorni (Rx5day, EHF) e le sequenze troncate dalla serie vanno letti con cautela (NaN o troncamento dichiarato).
"""
import numpy as np
import pandas as pd
import xarray as xr

import edh_indici_nuovi as N

MARGINI_GIORNI = {"rx5day": (4, 0), "ehf": (30, 2), "percentili": (0, 0), "sequenze": None}


def rx5day_continuo(rr, giorni=5):
    """Rx5day su serie continua: massimo annuo della somma mobile di `giorni` giorni, attribuita all'anno dell'ULTIMO giorno della finestra
    (la finestra puo contenere i giorni a cavallo del 31 dicembre; servono giorni-1 giorni di contesto prima). I primi giorni-1 giorni della serie
    completa non hanno finestra completa: NaN. Diverso da edh_climate.indicators_year (finestre dentro l'anno): indice nuovo, non sostituisce quello."""
    N.controlla_giornaliero(rr, "rr")
    roll = rr.rolling(time=giorni).sum()
    return N._per_anno(lambda a: a.max("time"), roll).where(N._anni_con_dati(rr)).rename("Rx5day_continuo")


def fetta_con_contesto(x, anni, prima, dopo):
    """Sottoserie dei soli `anni` (consecutivi) piu `prima` giorni precedenti e `dopo` giorni successivi (limitati alla serie)."""
    anno = N._componenti(x["time"])[0]
    pos = np.where(np.isin(anno, list(anni)))[0]
    if pos.size == 0:
        raise ValueError(f"nessun dato per gli anni {list(anni)}")
    return x.isel(time=slice(max(0, int(pos[0]) - int(prima)), min(x.sizes["time"], int(pos[-1]) + 1 + int(dopo))))


def blocchi_di_anni(anni, dimensione):
    anni = [int(a) for a in sorted(set(anni))]
    return [anni[i:i + dimensione] for i in range(0, len(anni), dimensione)]


def calcola_a_blocchi(f, serie, dimensione_blocco, prima, dopo):
    """Applica f ai blocchi di `dimensione_blocco` anni con contesto e unisce i risultati (solo gli anni del blocco).
    f(*serie_del_blocco) deve ritornare DataArray o Dataset con dimensione 'year'; `serie`: DataArray o lista di DataArray sugli stessi istanti.
    Con prima/dopo sufficienti il risultato e identico a f(*serie) sull'intera serie (test seriale/batch)."""
    serie = [serie] if isinstance(serie, xr.DataArray) else list(serie)
    anni = N._anni(serie[0])
    out = []
    for blocco in blocchi_di_anni(anni, dimensione_blocco):
        parte = [fetta_con_contesto(s, blocco, prima, dopo) for s in serie]
        r = f(*parte)
        out.append(r.sel(year=blocco))
    return xr.concat(out, dim="year")
