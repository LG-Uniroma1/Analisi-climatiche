# SPDX-FileCopyrightText: 2026 Luca Gugliermetti
# SPDX-License-Identifier: EUPL-1.2
"""Valori non definiti nelle tabelle: un solo testo per la variazione percentuale quando lo storico e zero (tabelle, Excel, CSV e report).

La variazione percentuale (futuro - storico) / storico non e definita se lo storico e 0: nei dati in memoria resta NaN (nessun valore inventato), nelle tabelle mostrate
e scritte si legge «n.d. (storico = 0)»; se l'unita non ammette percentuali (gradi Celsius, percentuali) si legge «—». Nelle tabelle strette del report si usa la forma breve
«n.d.» con la nota di NOTA_BREVE. Nel report (non in CSV/Excel, dove restano i numeri) la percentuale di un conteggio (giorni, notti, eventi, ore all'anno) con storico sotto SOGLIA_BASE_PICCOLA = 5 non si mostra
(«n.d. (storico < 5)»): su basi piccole la percentuale e instabile (es. 0,04 -> 1,26 = +3051 %), il confronto resta nella differenza assoluta.
"""
import math

import numpy as np
import pandas as pd

ND_STORICO_ZERO = "n.d. (storico = 0)"
ND_BREVE = "n.d."
NON_APPLICABILE = "—"
NOTA_BREVE = ("n.d. nella variazione percentuale: non definita perché il valore storico è 0, oppure non mostrata perché il valore storico di un conteggio è sotto "
              "5 unità (percentuale instabile su base piccola); nessun valore sostitutivo; — = percentuale non applicabile all'unità.")
ND_BASE_PICCOLA = "n.d. (storico < 5)"
SOGLIA_ZERO = 1e-12
SOGLIA_BASE_PICCOLA = 5.0          # scelta di progetto: sotto 5 giorni, notti, eventi o ore all'anno la variazione percentuale non si mostra (es. 0,04 -> 1,26 = +3051 %)
UNITA_CONTEGGIO = ("giorni/anno", "ore/anno", "notti/anno", "eventi/anno", "giorni")
NO_PCT_UNITS = ("degC", "%")


def _nd(x):
    return x is None or (isinstance(x, (float, np.floating)) and not math.isfinite(float(x))) or (not isinstance(x, (str, int, float, np.number)) and pd.isna(x))


def testo_var_pct(pct, storico=None, unita=None, breve=False, no_pct_units=NO_PCT_UNITS, base_piccola=True):
    """Testo di una variazione percentuale non numerica: None se pct e un numero finito (da formattare a parte), altrimenti «—» (unita senza percentuale), «n.d. (storico = 0)»
    (storico zero; «n.d.» con breve=True), «n.d. (storico < 5)» (conteggio con storico sotto SOGLIA_BASE_PICCOLA, anche se la percentuale e un numero) oppure «n.d.» (altro motivo)."""
    if not _nd(pct):
        if (base_piccola and unita is not None and not _nd(unita) and str(unita) in UNITA_CONTEGGIO and storico is not None and not _nd(storico)
                and SOGLIA_ZERO < abs(float(storico)) < SOGLIA_BASE_PICCOLA):
            return ND_BREVE if breve else ND_BASE_PICCOLA
        return None
    if unita is not None and not _nd(unita) and str(unita) in no_pct_units:
        return NON_APPLICABILE
    if storico is not None and not _nd(storico) and abs(float(storico)) <= SOGLIA_ZERO:
        return ND_BREVE if breve else ND_STORICO_ZERO
    return ND_BREVE


DECIMALI_PCT = 1      # variazione percentuale mostrata con un decimale; lo zero non ha segno (nessun «-0»)


def zero_senza_segno(x, nd=DECIMALI_PCT):
    """x arrotondato a nd decimali; se l'arrotondamento da zero (anche -0,04 o -0.0) restituisce 0.0 senza segno."""
    r = round(float(x), nd)
    return 0.0 if r == 0 else r


def colonna_var_pct(df, col_pct, col_storico, col_unita=None, no_pct_units=NO_PCT_UNITS, base_piccola=False, decimali=DECIMALI_PCT):
    """Copia di df con col_pct di tipo object: i numeri restano numeri (arrotondati a `decimali`, zero senza segno), i non definiti diventano testo (testo_var_pct). Per notebook, Excel e CSV; i dati in memoria non cambiano."""
    out = df.copy()
    if col_pct not in out.columns:
        return out
    vals = []
    for i in range(len(out)):
        p = out[col_pct].iloc[i]
        t = testo_var_pct(p, out[col_storico].iloc[i] if col_storico in out.columns else None, out[col_unita].iloc[i] if col_unita and col_unita in out.columns else None,
                          no_pct_units=no_pct_units, base_piccola=base_piccola)
        vals.append((p if decimali is None or _nd(p) else zero_senza_segno(p, decimali)) if t is None else t)
    out[col_pct] = pd.Series(vals, index=out.index, dtype=object)
    return out


def cella_report(pct, storico, unita, fnum, nd=DECIMALI_PCT):
    """Testo della cella «Var. %» di una tabella stretta del report (forma breve); fnum = formattatore dei numeri."""
    t = testo_var_pct(pct, storico, unita, breve=True)
    return fnum(zero_senza_segno(pct, nd), nd) if t is None else t


def serve_nota(tab, col_pct="delta_pct", col_storico="h_mean", col_unita="unita"):
    """True se in tab almeno una variazione percentuale e mostrata come «n.d.» o «—» (serve NOTA_BREVE sotto la tabella)."""
    for i in range(len(tab)):
        if testo_var_pct(tab[col_pct].iloc[i], tab[col_storico].iloc[i] if col_storico in tab.columns else None, tab[col_unita].iloc[i] if col_unita in tab.columns else None):
            return True
    return False


def testo_pct(x, nd=DECIMALI_PCT):
    """Percentuale nel testo corrente: un decimale, segno solo se non nulla («0,0%», «+80,9%», «-0,1%»)."""
    v = zero_senza_segno(x, nd)
    return (f"{v:.{nd}f}%" if v == 0 else f"{v:+.{nd}f}%").replace(".", ",")
