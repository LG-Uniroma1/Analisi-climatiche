# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Misura di tempo e RAM della radiazione CAMS (edh_cams) su dati SINTETICI: nessuna rete, nessuna chiave. Script, non test.

Uso:  python3 tools/bench_cams.py [--dir /tmp/bench_cams] [--punti 4] [--anni 10] [--celle 8]
Fasi: scrittura dei CSV nel formato ADS (solo per il banco di prova), lettura (leggi_csv), curva kd(kt), confronto climatologico con il modello, scomposizione
diretta/diffusa del modello su una griglia di celle x celle con Erbs e con la curva CAMS (KD_FN). Per ogni fase: secondi e picco di RAM (ru_maxrss del processo, cumulativo).
Non sostituisce una misura in Colab: nel caso reale si aggiunge l'attesa del servizio (elaborazione su richiesta), non misurabile qui.
"""
import argparse
import resource
import sys
import time
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
warnings.filterwarnings("ignore")

import numpy as np
import pandas as pd
import xarray as xr

import edh_cams as C
import edh_radiation as R
from test_cams import _csv, _serie_sintetica


def mb():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0


def fase(nome, fn, righe):
    t0 = time.perf_counter()
    r = fn()
    righe.append((nome, time.perf_counter() - t0, mb()))
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="/tmp/bench_cams"); ap.add_argument("--punti", type=int, default=4); ap.add_argument("--anni", type=int, default=10); ap.add_argument("--celle", type=int, default=8)
    a = ap.parse_args()
    d = Path(a.dir); d.mkdir(parents=True, exist_ok=True)
    anni = (2010, 2010 + a.anni - 1)
    righe = [("avvio", 0.0, mb())]
    percorsi = []
    for k in range(a.punti):
        s = _serie_sintetica(anni, seed=k + 1)
        p = d / f"p{k}.csv"
        p.write_text(_csv(s), encoding="utf-8")
        percorsi.append(p)
    del s
    righe.append(("scrittura CSV (banco)", 0.0, mb()))
    serie = fase("lettura CSV", lambda: [C.leggi_csv(p) for p in percorsi], righe)
    curva = fase("curva kd(kt)", lambda: C.curva_kd_kt(serie), righe)
    rad = _rad_griglia(anni, a.celle)
    ghi_m, _ = C.serie_modello_ghi(rad, 41.9, 12.5)
    fase("confronto climatologico", lambda: [C.confronto_climatologico(s["ghi"], ghi_m) for s in serie], righe)
    f = rad_campi(rad)
    fase("scomposizione con Erbs", lambda: R.split_direct_diffuse(f, 30)["bni"].compute(), righe)

    def con_curva():
        with R.kd_personalizzata(C.funzione_kd(curva)):
            return R.split_direct_diffuse(f, 30)["bni"].compute()
    fase("scomposizione con la curva CAMS", con_curva, righe)
    print(f"Caso sintetico: {a.punti} punti x {a.anni} anni orari ({len(serie[0])} ore per punto), griglia del modello {a.celle} x {a.celle} celle")
    print(f"{'fase':36s}{'secondi':>10s}{'picco RAM (MB)':>18s}")
    for n, t, m in righe:
        print(f"{n:36s}{t:10.2f}{m:18.0f}")


def _rad_griglia(anni, n):
    s = _serie_sintetica(anni, seed=3)
    t = s.index.to_numpy()
    mk = lambda v: (("time", "latitude", "longitude"), np.asarray(v, float)[:, None, None] * np.ones((1, n, n)))
    return xr.Dataset({"avg_sdswrf": mk(s["ghi"]), "avg_tdswrf": mk(s["toa"]), "avg_sdlwrf": mk(np.full(len(s), 330.0)), "skt": mk(np.full(len(s), 295.0))},
                      coords={"time": t, "latitude": 41.5 + 0.044 * np.arange(n), "longitude": 12.0 + 0.044 * np.arange(n)})


def rad_campi(rad):
    """Campi di radiazione (ghi, toa) su tutta la griglia, come li passa la pipeline a split_direct_diffuse."""
    return xr.Dataset({"ghi": rad["avg_sdswrf"], "toa": rad["avg_tdswrf"]})


if __name__ == "__main__":
    main()
